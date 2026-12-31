"""Thin service layer around genshin.py.

Responsibilities:
* build a ``genshin.Client`` per request from the encrypted vault,
* serialise access per connection (HoYoLAB rate limits),
* cache normalised responses in Redis/memory,
* translate genshin.py errors into ``GatewayError`` with HTTP semantics.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import urllib.parse
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import genshin
from genshin import errors as gerrors
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import CacheClient
from app.core.config import settings
from app.core.security import utcnow_naive
from app.db.models import Connection, GameAccount
from app.db.session import SessionLocal
from app.services import vault
from app.services.errors import GatewayError
from app.services.games import (
    SECTION_TTL,
    GameSpec,
    fetch_section,
    get_game,
    to_jsonable,
)

logger = logging.getLogger(__name__)
cache = CacheClient()

DEFAULT_LANG = "en-us"


# --------------------------------------------------------------------------- helpers


def selected_account(conn: Connection, game_key: str) -> GameAccount | None:
    accounts = [a for a in conn.game_accounts if a.game == game_key]
    if not accounts:
        return None
    for account in accounts:
        if account.selected:
            return account
    return accounts[0]


def account_uid(conn: Connection, game_key: str) -> str | None:
    account = selected_account(conn, game_key)
    return account.uid if account else None


def extract_cookies(client: genshin.Client) -> dict[str, str]:
    try:
        cookies = client.cookie_manager.cookies
    except Exception:  # pragma: no cover - defensive
        return {}
    if not cookies:
        return {}
    return {str(k): str(getattr(v, "value", v)) for k, v in cookies.items()}


def _cookie_hook(connection_id: int):
    async def hook(cookies: Mapping[str, str]) -> None:
        # genshin.py rotated/minted cookies; persist them so the next request
        # (or the worker) keeps working.
        try:
            async with SessionLocal() as db:
                conn = await db.get(Connection, connection_id)
                if conn is None:
                    return
                await vault.save_cookies(db, conn, cookies)
                conn.updated_at = utcnow_naive()
                await db.commit()
        except Exception:  # pragma: no cover - never break a request for this
            logger.exception("Failed to persist rotated cookies")

    return hook


def normalize_authkey(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise GatewayError(400, "invalid_authkey", "Authkey kosong.")
    if "authkey=" in value:
        parsed = urllib.parse.urlparse(value)
        query = urllib.parse.parse_qs(parsed.query)
        if "authkey" in query:
            value = query["authkey"][0]
        else:
            value = value.split("authkey=", 1)[1].split("&", 1)[0]
    if "%" in value:
        value = urllib.parse.unquote(value)
    value = value.strip()
    try:
        decoded = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise GatewayError(
            400,
            "invalid_authkey",
            "Format authkey tidak valid: harus berupa string base64 (biasanya ±1000 karakter).",
        ) from exc
    if len(decoded) < 64:
        raise GatewayError(400, "invalid_authkey", "Authkey terlalu pendek untuk valid.")
    return value


# --------------------------------------------------------------------------- client factory


async def make_client(
    db: AsyncSession,
    conn: Connection,
    *,
    game: GameSpec | None = None,
    uid: str | None = None,
    lang: str | None = None,
    cookies: Mapping[str, str] | None = None,
    authkey: str | None = None,
    allow_missing_credentials: bool = False,
    on_cookie_update: Any = None,
) -> genshin.Client:
    if cookies is None:
        cookies = await vault.load_cookies(conn)
    if authkey is None and game is not None:
        authkey = await vault.load_authkey(db, conn, game.key)

    if not cookies and not authkey and not allow_missing_credentials:
        if conn.cookie_status == "authkey_only":
            message = "Authkey untuk game ini belum diatur atau sudah kedaluwarsa."
            code = "authkey_required"
        elif conn.storage_mode == "session":
            message = "Sesi kredensial sudah berakhir. Hubungkan ulang akun atau tempel cookie baru."
            code = "session_expired"
        else:
            message = "Cookie HoYoLAB tidak tersedia. Hubungkan ulang akun."
            code = "credentials_missing"
        raise GatewayError(400, code, message)

    hook = on_cookie_update if on_cookie_update is not None else _cookie_hook(conn.id)
    try:
        client = genshin.Client(
            cookies=dict(cookies) if cookies else {},
            lang=lang or DEFAULT_LANG,
            region=genshin.Region.OVERSEAS,
            game=game.game if game else None,
            uid=int(uid) if uid else None,
            on_cookie_update=hook,
        )
    except Exception as exc:
        raise GatewayError(400, "invalid_credentials", f"Kredensial tidak dapat diproses: {exc}") from exc

    if authkey and game is not None:
        client.authkeys[game.game] = authkey
    elif authkey:
        client.authkey = authkey
    return client


async def ensure_authkey(
    db: AsyncSession,
    conn: Connection,
    spec: GameSpec,
    uid: str,
    lang: str | None = None,
) -> str:
    """Return a valid authkey for (connection, game, uid), minting one if possible."""
    existing = await vault.list_authkeys(db, conn)
    for info in existing:
        if info["game"] == spec.key and info["uid"] == str(uid):
            key = await vault.load_authkey(db, conn, spec.key)
            if key:
                return key
    # A stale authkey bound to an older uid must not be reused.
    await vault.revoke_authkey_everywhere(db, conn, spec.key)

    cookies = await vault.load_cookies(conn)
    if not cookies:
        raise GatewayError(
            401,
            "authkey_required",
            "Authkey belum diatur untuk game ini. Tempel authkey (berlaku 24 jam) terlebih dahulu.",
        )

    client = await make_client(db, conn, game=spec, uid=uid, lang=lang, cookies=cookies)
    try:
        authkey = await client.fetch_authkey(uid=int(uid), game=spec.game, auth_appid="webview_gacha")
    except Exception as exc:
        mapped = await map_error(exc, db, conn, spec.key)
        if mapped.code in {"invalid_cookies", "rate_limited"}:
            raise mapped from exc
        raise GatewayError(
            400,
            "authkey_unavailable",
            "Tidak bisa membuat authkey otomatis dari cookie ini. Tempel authkey secara manual.",
        ) from exc

    # Persist any cookies minted during fetch_authkey.
    fresh = extract_cookies(client)
    if fresh:
        await vault.save_cookies(db, conn, fresh)
    await vault.save_authkey(db, conn, spec.key, uid, authkey)
    conn.updated_at = utcnow_naive()
    return authkey


# --------------------------------------------------------------------------- error mapping


async def map_error(
    exc: Exception, db: AsyncSession, conn: Connection | None, game_key: str | None = None
) -> GatewayError:
    if isinstance(exc, GatewayError):
        return exc

    if isinstance(exc, gerrors.InvalidCookies):
        if conn is not None:
            conn.cookie_status = "invalid"
            conn.last_error = "Cookie tidak valid atau kedaluwarsa"
            conn.updated_at = utcnow_naive()
            await db.commit()
        return GatewayError(
            401,
            "invalid_cookies",
            "Cookie HoYoLAB tidak valid atau sudah kedaluwarsa. Perbarui koneksi dengan cookie baru.",
        )
    if isinstance(exc, gerrors.AuthkeyTimeout):
        if conn is not None and game_key:
            await vault.revoke_authkey_everywhere(db, conn, game_key)
            conn.updated_at = utcnow_naive()
            await db.commit()
        return GatewayError(
            401,
            "authkey_expired",
            "Authkey sudah kedaluwarsa (masa berlaku 24 jam). Impor ulang authkey.",
        )
    if isinstance(exc, gerrors.InvalidAuthkey):
        if conn is not None and game_key:
            await vault.revoke_authkey_everywhere(db, conn, game_key)
            conn.updated_at = utcnow_naive()
            await db.commit()
        return GatewayError(401, "invalid_authkey", "Authkey tidak valid untuk akun ini.")
    if isinstance(exc, (gerrors.TooManyRequests, gerrors.VisitsTooFrequently)):
        return GatewayError(
            429, "rate_limited", "HoYoLAB membatasi permintaan. Coba lagi dalam beberapa saat."
        )
    if isinstance(exc, gerrors.DailyGeetestTriggered):
        return GatewayError(
            409,
            "needs_verification",
            "HoYoLAB meminta verifikasi captcha untuk klaim ini. Klaim manual lewat situs HoYoLAB.",
        )
    if isinstance(exc, gerrors.GeetestError):
        return GatewayError(
            409, "needs_verification", "HoYoLAB meminta verifikasi captcha. Coba lagi nanti."
        )
    if isinstance(exc, gerrors.DataNotPublic):
        return GatewayError(
            403,
            "data_not_public",
            "Data Battle Chronicle tidak publik. Aktifkan 'Battle Chronicle' ke publik di pengaturan HoYoLAB.",
        )
    if isinstance(exc, gerrors.AccountNotFound):
        return GatewayError(
            404,
            "account_not_found",
            "Akun game tidak ditemukan di HoYoLAB. Pastikan UID benar dan tercatat di Battle Chronicle.",
        )
    if isinstance(exc, gerrors.UserNotesAccessDenied):
        return GatewayError(403, "notes_denied", "Akses Real-time Notes ditolak untuk akun ini.")
    if isinstance(exc, gerrors.AlreadyClaimed):
        return GatewayError(409, "already_claimed", "Hadiah harian sudah diklaim.")
    if isinstance(exc, gerrors.RedemptionException):
        return GatewayError(400, "redemption_error", _redemption_message(exc))
    if isinstance(exc, gerrors.GenshinException):
        retcode = getattr(exc, "retcode", None)
        return GatewayError(
            502,
            "hoyolab_error",
            f"HoYoLAB mengembalikan error{f' ({retcode})' if retcode else ''}: {str(exc)[:160]}",
        )
    if isinstance(exc, ValueError):
        return GatewayError(400, "invalid_credentials", str(exc)[:200])
    if isinstance(exc, (asyncio.TimeoutError, OSError)):
        return GatewayError(
            504, "hoyolab_unreachable", "Tidak dapat terhubung ke HoYoLAB. Coba lagi nanti."
        )
    logger.exception("Unexpected error while talking to HoYoLAB")
    return GatewayError(500, "internal_error", "Terjadi kesalahan saat memproses permintaan.")


def _redemption_message(exc: gerrors.RedemptionException) -> str:
    if isinstance(exc, gerrors.RedemptionInvalid):
        return "Kode redeem tidak valid atau sudah tidak berlaku."
    if isinstance(exc, gerrors.RedemptionClaimed):
        return "Kode redeem sudah pernah diklaim untuk akun ini."
    if isinstance(exc, gerrors.RedemptionCooldown):
        return "Terlalu cepat: tunggu sebentar sebelum redeem lagi."
    if isinstance(exc, gerrors.RedemptionRegionLock):
        return "Kode tidak tersedia untuk region akun ini."
    if isinstance(exc, gerrors.RedeemGameLevelTooLow):
        return "Level akun belum cukup untuk redeem kode ini."
    return f"Redeem gagal: {str(exc)[:160]}"


# --------------------------------------------------------------------------- cached chronicle fetch


def _cache_epoch(conn: Connection) -> int:
    return int(conn.updated_at.timestamp()) if conn.updated_at else 0


async def get_section(
    db: AsyncSession,
    conn: Connection,
    *,
    game_key: str,
    section: str,
    lang: str | None = None,
    previous: bool = False,
    month: int | str | None = None,
) -> Any:
    spec = get_game(game_key)
    if section == "notes" and not spec.supports_notes:
        raise GatewayError(400, "unsupported", "Real-time notes tidak tersedia untuk game ini.")
    if section == "endgame" and not spec.supports_endgame:
        raise GatewayError(400, "unsupported", "Endgame belum didukung untuk game ini.")
    if section == "diary" and not spec.supports_diary:
        raise GatewayError(400, "unsupported", "Diary tidak tersedia untuk game ini.")
    account = selected_account(conn, spec.key)
    if account is None:
        raise GatewayError(
            400,
            "no_account",
            f"Belum ada akun {spec.name} yang terhubung di koneksi ini.",
        )
    lang = lang or DEFAULT_LANG
    ttl = SECTION_TTL.get(section, 600)
    cache_key = (
        f"resp:{conn.id}:{_cache_epoch(conn)}:{spec.key}:{account.uid}:"
        f"{section}:{lang}:{int(bool(previous))}:{month}"
    )

    cached = await cache.get_json(cache_key)
    if cached is not None:
        return cached

    async with cache.lock(f"conn:{conn.id}"):
        cached = await cache.get_json(cache_key)
        if cached is not None:
            return cached
        try:
            client = await make_client(db, conn, game=spec, uid=account.uid, lang=lang)
            data = await fetch_section(
                client,
                spec,
                section,
                uid=account.uid,
                lang=lang,
                previous=previous,
                month=month,
            )
            payload = to_jsonable(data)
        except Exception as exc:
            raise await map_error(exc, db, conn, spec.key) from exc

        await cache.set_json(cache_key, payload, ttl)
        if conn.cookie_status == "unverified":
            conn.cookie_status = "ok"
            conn.last_verified_at = utcnow_naive()
            conn.updated_at = utcnow_naive()
            await db.commit()
        return payload


# --------------------------------------------------------------------------- stateless client (tools)


async def get_public_client(conn: Connection | None, game: GameSpec | None = None, lang: str | None = None) -> genshin.Client:
    """Client without credentials for endpoints that do not need an account."""
    async with SessionLocal() as db:
        if conn is not None:
            return await make_client(
                db, conn, game=game, lang=lang, allow_missing_credentials=True
            )
    return genshin.Client(lang=lang or DEFAULT_LANG, region=genshin.Region.OVERSEAS, game=game.game if game else None)
