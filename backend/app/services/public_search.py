"""Public player lookup powered by a site-wide (owner-provided) HoYoLAB cookie.

Security model
--------------
* Only public Battle Chronicle sections are reachable through this path:
  ``summary``, ``characters`` and ``endgame``. Private endpoints (real-time
  notes, diary, wish history, daily check-in, redeem, transactions) are never
  exposed through the shared credential.
* The cookie is stored encrypted with the same vault key as user credentials
  and is never returned by any API response.
* Requests are serialised, cached per (uid, section) and rate limited; a
  HoYoLAB rate-limit response triggers a cooldown so the shared account is not
  hammered.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import genshin
from genshin import errors as gerrors
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import CacheClient
from app.core.crypto import decrypt_json, encrypt_json
from app.core.security import utcnow_naive
from app.db.models import ServiceCredential
from app.db.session import SessionLocal
from app.services import vault
from app.services.errors import GatewayError
from app.services.games import fetch_section, get_game, to_jsonable
from app.services.gateway import DEFAULT_LANG, extract_cookies, map_error

logger = logging.getLogger(__name__)
cache = CacheClient()

SERVICE_KEY = "public_search"
ALLOWED_SECTIONS = frozenset({"summary", "characters", "endgame"})
SECTION_TTL: dict[str, int] = {"summary": 900, "characters": 1800, "endgame": 900}
PREVIOUS_ENDGAME_TTL = 3600
ERROR_CACHE_TTL = 120
COOLDOWN_KEY = "service:public_search:cooldown"
RATE_LIMIT_COOLDOWN_SECONDS = 300
LOOKUP_TIMEOUT_SECONDS = 30


# --------------------------------------------------------------------------- credential management


def _hoyolab_uid_from_cookies(cookies: dict[str, str]) -> str | None:
    for key in ("ltuid_v2", "ltuid", "account_id_v2", "account_id", "ltmid_v2", "mid"):
        value = cookies.get(key)
        if value:
            return str(value)
    return None


def _epoch(cred: ServiceCredential) -> int:
    return int(cred.updated_at.timestamp() * 1000) if cred.updated_at else 0


def _status_dict(cred: ServiceCredential | None) -> dict[str, Any]:
    configured = bool(cred and cred.cookie_enc)
    status = cred.status if cred is not None else "unconfigured"
    available = bool(configured and cred and cred.enabled and cred.status == "ok")
    return {
        "configured": configured,
        "enabled": bool(cred.enabled) if cred is not None else False,
        "status": status,
        "hoyolab_uid": cred.hoyolab_uid if cred is not None else None,
        "last_error": cred.last_error if cred is not None else None,
        "updated_at": cred.updated_at.isoformat() if cred and cred.updated_at else None,
        "available": available,
        "allowed_sections": sorted(ALLOWED_SECTIONS),
    }


async def get_credential(db: AsyncSession) -> ServiceCredential | None:
    return await db.get(ServiceCredential, SERVICE_KEY)


async def get_status(db: AsyncSession) -> dict[str, Any]:
    return _status_dict(await get_credential(db))


async def validate_service_cookie(cookie_raw: str) -> tuple[dict[str, str], str | None]:
    """Check a cookie against HoYoLAB and return (cleaned cookies, hoyolab uid)."""
    captured: dict[str, str] = {}

    def _capture(cookies: Any) -> None:
        captured.update({str(k): str(v) for k, v in cookies.items()})

    try:
        client = genshin.Client(
            cookies=cookie_raw,
            lang=DEFAULT_LANG,
            region=genshin.Region.OVERSEAS,
            on_cookie_update=_capture,
        )
    except Exception as exc:
        raise GatewayError(
            400, "invalid_cookie_format", f"Format cookie tidak dapat dibaca: {str(exc)[:120]}"
        ) from exc

    try:
        await client.get_game_accounts(lang=DEFAULT_LANG)
    except gerrors.InvalidCookies as exc:
        raise GatewayError(
            401, "invalid_cookies", "Cookie HoYoLAB tidak valid atau sudah kedaluwarsa."
        ) from exc
    except (gerrors.TooManyRequests, gerrors.VisitsTooFrequently) as exc:
        raise GatewayError(
            429, "rate_limited", "HoYoLAB membatasi permintaan. Coba lagi beberapa saat lagi."
        ) from exc
    except gerrors.GenshinException as exc:
        raise GatewayError(
            502, "hoyolab_error", f"HoYoLAB mengembalikan error: {str(exc)[:140]}"
        ) from exc
    except (OSError, TimeoutError) as exc:
        raise GatewayError(504, "hoyolab_unreachable", "Tidak dapat terhubung ke HoYoLAB.") from exc

    cookies = extract_cookies(client) or captured
    if not cookies:
        raise GatewayError(
            400,
            "invalid_cookie_format",
            "Cookie tidak berisi kredensial yang dikenali. Tempel cookie dari header Cookie HoYoLAB.",
        )
    return cookies, _hoyolab_uid_from_cookies(cookies)


async def _store_cookies(
    db: AsyncSession,
    user_id: int,
    cookies: dict[str, str],
    hoyolab_uid: str | None,
    enabled: bool,
) -> ServiceCredential:
    cred = await db.get(ServiceCredential, SERVICE_KEY)
    if cred is None:
        cred = ServiceCredential(key=SERVICE_KEY)
        db.add(cred)
    cred.cookie_enc = encrypt_json(cookies)
    cred.enabled = enabled
    cred.status = "ok"
    cred.hoyolab_uid = hoyolab_uid
    cred.last_error = None
    cred.updated_by = user_id
    cred.updated_at = utcnow_naive()
    await db.commit()
    await db.refresh(cred)
    await cache.backend.delete(COOLDOWN_KEY)
    return cred


async def save_cookie(
    db: AsyncSession, user_id: int, cookie_raw: str, enabled: bool = True
) -> ServiceCredential:
    raw = (cookie_raw or "").strip()
    if not raw:
        raise GatewayError(
            400, "cookie_required", "Tempel cookie HoYoLAB (ltuid dan ltoken) terlebih dahulu."
        )
    cookies, hoyolab_uid = await validate_service_cookie(raw)
    return await _store_cookies(db, user_id, cookies, hoyolab_uid, enabled)


async def use_connection_cookie(
    db: AsyncSession, connection: Any, enabled: bool = True
) -> ServiceCredential:
    """Promote the (already verified) cookie of an admin-owned connection."""
    cookies = await vault.load_cookies(connection)
    if not cookies:
        raise GatewayError(
            400,
            "cookies_required",
            "Koneksi ini tidak punya cookie aktif (mode sesi bisa hilang setelah server restart). "
            "Tempel ulang cookie di halaman koneksi, atau tempel langsung di formulir cookie layanan.",
        )
    return await _store_cookies(
        db,
        connection.user_id,
        cookies,
        connection.hoyolab_uid or _hoyolab_uid_from_cookies(cookies),
        enabled,
    )


async def set_enabled(db: AsyncSession, enabled: bool) -> ServiceCredential:
    cred = await db.get(ServiceCredential, SERVICE_KEY)
    if cred is None or not cred.cookie_enc:
        raise GatewayError(
            400, "not_configured", "Simpan cookie pencarian publik terlebih dahulu."
        )
    cred.enabled = enabled
    if enabled and cred.status == "invalid":
        # Let the next lookup re-validate instead of refusing forever.
        cred.status = "unverified"
    cred.updated_at = utcnow_naive()
    await db.commit()
    await db.refresh(cred)
    await cache.backend.delete(COOLDOWN_KEY)
    return cred


async def delete_credential(db: AsyncSession) -> None:
    cred = await db.get(ServiceCredential, SERVICE_KEY)
    if cred is not None:
        await db.delete(cred)
        await db.commit()
    await cache.backend.delete(COOLDOWN_KEY)


async def _persist_rotated_cookie(cookies: Any) -> None:
    try:
        async with SessionLocal() as db:
            cred = await db.get(ServiceCredential, SERVICE_KEY)
            if cred is None:
                return
            clean = {str(k): str(v) for k, v in cookies.items()}
            if not clean:
                return
            cred.cookie_enc = encrypt_json(clean)
            cred.updated_at = utcnow_naive()
            await db.commit()
    except Exception:  # pragma: no cover - never fail a lookup because of this
        logger.exception("Failed to persist rotated service cookie")


# --------------------------------------------------------------------------- public lookup


def _cache_key(spec_key: str, epoch: int, uid: str, section: str, lang: str, previous: bool) -> str:
    return f"public:search:{epoch}:{spec_key}:{uid}:{section}:{lang}:{int(previous)}"


def _raise_cached_error(cached: Any) -> None:
    err = cached["__error"]
    raise GatewayError(int(err["status"]), str(err["code"]), str(err["message"]))


async def _cookie_still_valid(cookies: dict[str, str]) -> bool:
    """Distinguish an expired cookie from a UID-specific HoYoLAB 10001 response.

    HoYoLAB answers retcode 10001 ("Please login") for some unknown/foreign
    UIDs even when the cookie is perfectly valid, so we verify the cookie with
    an independent authenticated call before disabling public search site-wide.
    """
    try:
        client = genshin.Client(
            cookies=cookies, lang=DEFAULT_LANG, region=genshin.Region.OVERSEAS
        )
        await client.get_game_accounts(lang=DEFAULT_LANG)
        return True
    except gerrors.InvalidCookies:
        return False
    except Exception:
        # Network / rate-limit / maintenance errors must not disable the service.
        return True


async def _handle_lookup_error(
    db: AsyncSession,
    cred: ServiceCredential,
    exc: Exception,
    game_key: str,
    cookies: dict[str, str] | None = None,
) -> GatewayError:
    mapped = await map_error(exc, db, None, game_key)

    if mapped.code == "invalid_cookies":
        if cookies and await _cookie_still_valid(cookies):
            return GatewayError(
                404,
                "account_not_found",
                "Akun tidak ditemukan atau belum tercatat di HoYoLAB (pastikan UID dan region benar).",
            )
        cred.status = "invalid"
        cred.last_error = "Cookie tidak valid atau kedaluwarsa"
        cred.updated_at = utcnow_naive()
        await db.commit()
        return GatewayError(
            503,
            "search_unavailable",
            "Kredensial pencarian publik tidak valid. Pemilik situs perlu memperbarui cookie.",
        )
    if mapped.code == "hoyolab_error":
        # HoYoLAB returns retcode 1005 ("missing info / system error") for UIDs whose
        # Battle Chronicle has never been enabled. Make sure that does not trip the
        # service cookie health check and disable public search site-wide.
        retcode = getattr(exc, "retcode", None)
        if retcode in (1005, 1013, 1006):
            return GatewayError(
                404,
                "account_not_found",
                "Akun tidak ditemukan atau Battle Chronicle-nya belum pernah diaktifkan.",
            )
    if mapped.code == "rate_limited":
        await cache.set_json(COOLDOWN_KEY, {"active": True}, RATE_LIMIT_COOLDOWN_SECONDS)
        return GatewayError(
            429,
            "rate_limited",
            "Pencarian publik sedang dibatasi oleh HoYoLAB. Coba lagi beberapa menit lagi.",
        )
    if mapped.code == "needs_verification":
        return GatewayError(
            503,
            "search_unavailable",
            "Pencarian publik sementara tidak tersedia karena HoYoLAB meminta verifikasi.",
        )
    return mapped


def _validate_uid(uid: str) -> str:
    value = str(uid).strip()
    if not value.isdigit() or not (5 <= len(value) <= 20):
        raise GatewayError(400, "invalid_uid", "UID harus berupa angka (5–20 digit).")
    return value


async def public_lookup(
    db: AsyncSession,
    *,
    game_key: str,
    uid: str,
    section: str,
    lang: str | None = None,
    previous: bool = False,
) -> dict[str, Any]:
    if section not in ALLOWED_SECTIONS:
        raise GatewayError(404, "unknown_section", "Section tidak tersedia untuk pencarian publik.")
    spec = get_game(game_key)
    uid = _validate_uid(uid)
    if section == "endgame" and not spec.supports_endgame:
        raise GatewayError(400, "unsupported", "Endgame belum didukung untuk game ini.")
    lang = lang or DEFAULT_LANG
    if lang not in genshin.LANGS:
        raise GatewayError(400, "invalid_lang", "Kode bahasa tidak didukung.")

    cred = await get_credential(db)
    if cred is None or not cred.cookie_enc or not cred.enabled:
        raise GatewayError(
            503,
            "search_disabled",
            "Pencarian pemain publik belum diaktifkan oleh pemilik situs.",
        )

    if await cache.get_json(COOLDOWN_KEY):
        raise GatewayError(
            429,
            "rate_limited",
            "Pencarian publik sedang dibatasi oleh HoYoLAB. Coba lagi beberapa menit lagi.",
        )

    key = _cache_key(spec.key, _epoch(cred), uid, section, lang, previous)
    cached = await cache.get_json(key)
    if cached is not None:
        if isinstance(cached, dict) and "__error" in cached:
            _raise_cached_error(cached)
        return cached

    async with cache.lock("service:public_search", timeout=90):
        cached = await cache.get_json(key)
        if cached is not None:
            if isinstance(cached, dict) and "__error" in cached:
                _raise_cached_error(cached)
            return cached

        # Re-read the credential inside the lock: another request may have marked
        # it invalid (or an admin may have just replaced it) while we were waiting.
        cred = await get_credential(db)
        if cred is None or not cred.cookie_enc or not cred.enabled:
            raise GatewayError(
                503,
                "search_disabled",
                "Pencarian pemain publik belum diaktifkan oleh pemilik situs.",
            )
        if cred.status == "invalid":
            raise GatewayError(
                503,
                "search_unavailable",
                "Kredensial pencarian publik sedang tidak valid. Pemilik situs perlu memperbarui cookie.",
            )

        try:
            cookies = decrypt_json(cred.cookie_enc)
        except Exception as exc:
            raise GatewayError(
                503,
                "search_unavailable",
                "Kredensial pencarian publik tidak dapat didekripsi (SECRET_KEY berubah?). Pemilik situs perlu menyimpan ulang cookie.",
            ) from exc

        # Bound how long a single HoYoLAB call may hang while holding the lock.
        try:
            client = genshin.Client(
                cookies=cookies,
                lang=lang,
                region=genshin.Region.OVERSEAS,
                game=spec.game,
                uid=int(uid),
                on_cookie_update=_persist_rotated_cookie,
            )
            data = await asyncio.wait_for(
                fetch_section(client, spec, section, uid=uid, lang=lang, previous=previous),
                timeout=LOOKUP_TIMEOUT_SECONDS,
            )
            payload = {"game": spec.key, "uid": uid, "section": section, "data": to_jsonable(data)}
        except GatewayError as exc:
            raise exc
        except Exception as exc:
            mapped = await _handle_lookup_error(db, cred, exc, spec.key, cookies)
            # Only cache "public" outcomes (account not public / unknown UID). Auth
            # and rate-limit failures must never poison the cache for everyone.
            if mapped.code in {"data_not_public", "account_not_found"}:
                await cache.set_json(
                    key,
                    {"__error": {"status": mapped.status, "code": mapped.code, "message": mapped.message}},
                    ERROR_CACHE_TTL,
                )
            raise mapped from exc

        # A successful lookup proves the service cookie is healthy again (for
        # example after a transient error was resolved). Clear stale error flags.
        if cred.status != "ok" or cred.last_error is not None:
            cred.status = "ok"
            cred.last_error = None
            cred.updated_at = utcnow_naive()
            await db.commit()

        ttl = PREVIOUS_ENDGAME_TTL if (section == "endgame" and previous) else SECTION_TTL.get(section, 900)
        await cache.set_json(key, payload, ttl)
        return payload
