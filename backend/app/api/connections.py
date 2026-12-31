from __future__ import annotations

from typing import Any, Literal

import genshin
from fastapi import APIRouter, Depends, Request
from genshin import errors as gerrors
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import api_error, enforce_rate_limit, get_current_user, get_owned_connection
from app.api.serializers import serialize_connection
from app.core.security import utcnow_naive
from app.db.models import (
    Connection,
    DailyClaimLog,
    GameAccount,
    ShareLink,
    User,
    Wish,
    WishImport,
)
from app.db.session import get_db
from app.services import vault
from app.services.errors import GatewayError
from app.services.gateway import (
    extract_cookies,
    map_error,
    normalize_authkey,
    selected_account,
)
from app.services.games import GAMES, GameSpec, get_game, recognize_game_biz

router = APIRouter(prefix="/connections", tags=["connections"])


class ConnectionCreatePayload(BaseModel):
    cookie: str | None = None
    authkey: str | None = None
    uid: str | None = None
    game: str | None = None
    storage_mode: Literal["session", "persistent"] = "session"
    label: str | None = None


class ConnectionUpdatePayload(BaseModel):
    label: str | None = None
    storage_mode: Literal["session", "persistent"] | None = None


class AuthkeyPayload(BaseModel):
    authkey: str
    game: str = "genshin"
    uid: str | None = None


class AccountSelectPayload(BaseModel):
    selected: bool = True


def _hoyolab_uid_from_cookies(cookies: dict[str, str]) -> str | None:
    for key in ("ltuid_v2", "ltuid", "account_id_v2", "account_id", "ltmid_v2", "mid"):
        value = cookies.get(key)
        if value:
            return str(value)
    return None


def _validate_uid(uid: str) -> int:
    value = str(uid).strip()
    if not value.isdigit():
        raise api_error(400, "invalid_uid", "UID game harus berupa angka.")
    return int(value)


async def _validate_authkey(spec: GameSpec, uid: str, authkey: str) -> None:
    """Check that an authkey can actually read the first history page."""
    uid_int = _validate_uid(uid)
    if not spec.supports_wishes:
        raise api_error(400, "unsupported", f"{spec.name} tidak memiliki riwayat {spec.wish_label}.")
    try:
        client = genshin.Client(
            authkey=authkey,
            lang="en-us",
            region=genshin.Region.OVERSEAS,
            game=spec.game,
            uid=uid_int,
        )
        client.authkeys[spec.game] = authkey
        if spec.key == "genshin":
            paginator = client.wish_history(authkey=authkey, limit=1)
        elif spec.key == "hsr":
            paginator = client.warp_history(authkey=authkey, limit=1)
        else:
            paginator = client.signal_history(authkey=authkey, limit=1)
        try:
            await paginator.next()
        except StopAsyncIteration:
            # A valid authkey on an account without pulls is still valid.
            pass
    except gerrors.AuthkeyTimeout as exc:
        raise api_error(
            400, "authkey_expired", "Authkey sudah kedaluwarsa (berlaku 24 jam). Ambil authkey baru."
        ) from exc
    except gerrors.InvalidAuthkey as exc:
        raise api_error(400, "invalid_authkey", "Authkey tidak valid untuk UID/game tersebut.") from exc
    except gerrors.GenshinException as exc:
        raise api_error(
            400,
            "authkey_validation_failed",
            f"Authkey tidak dapat diverifikasi: {str(exc)[:140]}",
        ) from exc
    except (OSError, TimeoutError) as exc:
        raise api_error(504, "hoyolab_unreachable", "Tidak dapat terhubung ke HoYoLAB. Coba lagi.") from exc


async def _load_owned(db: AsyncSession, connection_id: int, user_id: int) -> Connection:
    conn = await db.scalar(
        select(Connection)
        .options(selectinload(Connection.game_accounts), selectinload(Connection.checkin_settings))
        .where(Connection.id == connection_id, Connection.user_id == user_id)
    )
    if conn is None:
        raise api_error(404, "connection_not_found", "Koneksi tidak ditemukan.")
    return conn


async def _connection_accounts(db: AsyncSession, connection_id: int) -> list[GameAccount]:
    return list(
        (
            await db.scalars(
                select(GameAccount)
                .where(GameAccount.connection_id == connection_id)
                .order_by(GameAccount.id)
            )
        ).all()
    )


async def _sync_game_accounts(db: AsyncSession, conn: Connection, hoYo_accounts: list[Any]) -> None:
    rows = await _connection_accounts(db, conn.id)
    existing = {(a.game, a.uid): a for a in rows}
    selected_games = {a.game for a in rows if a.selected}
    seen_games = {a.game for a in rows}

    for account in hoYo_accounts:
        spec = recognize_game_biz(getattr(account, "game_biz", "") or "")
        if spec is None:
            continue
        uid = str(account.uid)
        row = existing.get((spec.key, uid))
        if row is not None:
            row.nickname = getattr(account, "nickname", row.nickname)
            row.level = getattr(account, "level", row.level)
            row.server = getattr(account, "server_name", None) or getattr(account, "server", row.server)
            continue
        is_first_for_game = spec.key not in seen_games
        row = GameAccount(
            connection_id=conn.id,
            game=spec.key,
            uid=uid,
            nickname=getattr(account, "nickname", None),
            level=getattr(account, "level", None),
            server=getattr(account, "server_name", None) or getattr(account, "server", None),
            selected=is_first_for_game and spec.key not in selected_games,
        )
        db.add(row)
        existing[(spec.key, uid)] = row
        seen_games.add(spec.key)
        if row.selected:
            selected_games.add(spec.key)
    await db.flush()


def _default_label(
    accounts: list[GameAccount], hoyolab_uid: str | None, spec: GameSpec | None = None
) -> str:
    named = [a for a in accounts if a.nickname]
    if spec is not None:
        named.sort(key=lambda a: a.game != spec.key)
    else:
        named.sort(key=lambda a: a.game != "genshin")
    if named:
        return f"{named[0].nickname} · {GAMES[named[0].game].short_name}"
    if hoyolab_uid:
        return f"HoYoLAB {hoyolab_uid}"
    return "Koneksi HoYoLAB"


@router.get("")
async def list_connections(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    rows = (
        await db.scalars(
            select(Connection)
            .options(selectinload(Connection.game_accounts), selectinload(Connection.checkin_settings))
            .where(Connection.user_id == user.id)
            .order_by(Connection.created_at.desc())
        )
    ).all()
    return [await serialize_connection(db, conn) for conn in rows]


@router.post("", status_code=201)
async def create_connection(
    payload: ConnectionCreatePayload,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "connection_create", limit=15, ttl=600)

    cookie_raw = (payload.cookie or "").strip()
    authkey_raw = (payload.authkey or "").strip()
    if not cookie_raw and not authkey_raw:
        raise api_error(
            400, "cookie_or_authkey_required", "Tempel cookie HoYoLAB atau authkey terlebih dahulu."
        )
    if payload.storage_mode == "persistent" and not cookie_raw and not authkey_raw:
        raise api_error(400, "credentials_required", "Kredensial tidak boleh kosong.")

    captured: dict[str, str] = {}

    def _capture(cookies: Any) -> None:
        captured.update({str(k): str(v) for k, v in cookies.items()})

    spec: GameSpec | None = None
    cookie_accounts: list[Any] = []
    client_cookies: dict[str, str] = {}

    if cookie_raw:
        try:
            client = genshin.Client(
                cookies=cookie_raw,
                lang="en-us",
                region=genshin.Region.OVERSEAS,
                on_cookie_update=_capture,
            )
        except Exception as exc:
            raise api_error(
                400, "invalid_cookie_format", f"Format cookie tidak dapat dibaca: {str(exc)[:120]}"
            ) from exc
        try:
            cookie_accounts = list(await client.get_game_accounts(lang="en-us"))
        except gerrors.InvalidCookies as exc:
            raise api_error(
                401, "invalid_cookies", "Cookie HoYoLAB tidak valid atau sudah kedaluwarsa."
            ) from exc
        except (gerrors.TooManyRequests, gerrors.VisitsTooFrequently) as exc:
            raise api_error(
                429, "rate_limited", "HoYoLAB membatasi permintaan. Coba lagi beberapa saat lagi."
            ) from exc
        except gerrors.GenshinException as exc:
            raise api_error(
                502, "hoyolab_error", f"HoYoLAB mengembalikan error: {str(exc)[:140]}"
            ) from exc
        except (OSError, TimeoutError) as exc:
            raise api_error(504, "hoyolab_unreachable", "Tidak dapat terhubung ke HoYoLAB.") from exc
        client_cookies = extract_cookies(client)
        if not client_cookies:
            client_cookies = captured
        if not any(recognize_game_biz(getattr(a, "game_biz", "") or "") for a in cookie_accounts):
            raise api_error(
                400,
                "no_game_accounts",
                "Cookie valid, tetapi tidak ada akun Genshin / Star Rail / Honkai 3rd / ZZZ yang tertaut di HoYoLAB.",
            )

    authkey_value: str | None = None
    authkey_uid: str | None = None
    if authkey_raw:
        authkey_value = normalize_authkey(authkey_raw)
        if payload.game:
            spec = get_game(payload.game)
        elif cookie_raw:
            spec = GAMES["genshin"]
        else:
            raise api_error(400, "game_required", "Sertakan game untuk koneksi berbasis authkey.")
        if not spec.supports_wishes:
            raise api_error(400, "unsupported", f"{spec.name} tidak memiliki riwayat {spec.wish_label}.")
        if payload.uid:
            authkey_uid = str(payload.uid).strip()
            _validate_uid(authkey_uid)
        elif cookie_raw:
            match = next(
                (
                    a
                    for a in cookie_accounts
                    if recognize_game_biz(getattr(a, "game_biz", "") or "") is spec
                ),
                None,
            )
            if match is None:
                raise api_error(
                    400,
                    "uid_required",
                    f"Akun {spec.name} tidak ditemukan di cookie ini. Sertakan UID secara manual.",
                )
            authkey_uid = str(match.uid)
        else:
            raise api_error(
                400, "uid_required", "Sertakan UID game untuk koneksi berbasis authkey."
            )
        await _validate_authkey(spec, authkey_uid, authkey_value)

    conn = Connection(
        user_id=user.id,
        storage_mode=payload.storage_mode,
        region="os",
        label=(payload.label or "").strip()[:80],
        cookie_status="ok" if cookie_raw else "authkey_only",
        last_verified_at=utcnow_naive(),
    )
    db.add(conn)
    await db.flush()

    if cookie_raw:
        await _sync_game_accounts(db, conn, cookie_accounts)
        conn.hoyolab_uid = _hoyolab_uid_from_cookies(client_cookies)
        await vault.save_cookies(db, conn, client_cookies)

    accounts = await _connection_accounts(db, conn.id)

    if authkey_value is not None and spec is not None and authkey_uid:
        uid = authkey_uid
        # Make sure a game account row exists for this authkey.
        existing = next((a for a in accounts if a.game == spec.key and a.uid == uid), None)
        if existing is None:
            has_selected = any(a.game == spec.key and a.selected for a in accounts)
            account_row = GameAccount(
                connection_id=conn.id,
                game=spec.key,
                uid=uid,
                nickname=None,
                level=None,
                server=None,
                selected=not has_selected,
            )
            db.add(account_row)
            await db.flush()
            accounts = await _connection_accounts(db, conn.id)
        await vault.save_authkey(db, conn, spec.key, uid, authkey_value)

    if not conn.label:
        conn.label = _default_label(accounts, conn.hoyolab_uid, spec)

    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)


@router.get("/{connection_id}")
async def get_connection(
    connection_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    conn = await _load_owned(db, connection_id, user.id)
    return await serialize_connection(db, conn)


@router.patch("/{connection_id}")
async def update_connection(
    connection_id: int,
    payload: ConnectionUpdatePayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await _load_owned(db, connection_id, user.id)
    if payload.label is not None:
        conn.label = payload.label.strip()[:80]
    if payload.storage_mode is not None and payload.storage_mode != conn.storage_mode:
        try:
            await vault.set_storage_mode(db, conn, payload.storage_mode)
        except ValueError as exc:
            raise api_error(400, "invalid_storage_mode", str(exc)) from exc
        if payload.storage_mode == "session":
            # Automation needs persistent credentials; disable it when leaving persistent mode.
            for setting in conn.checkin_settings:
                setting.enabled = False
    conn.updated_at = utcnow_naive()
    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)


@router.delete("/{connection_id}", status_code=204)
async def delete_connection(
    connection_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> None:
    conn = await _load_owned(db, connection_id, user.id)
    await db.execute(delete(ShareLink).where(ShareLink.connection_id == conn.id))
    await db.execute(delete(Wish).where(Wish.connection_id == conn.id))
    await db.execute(delete(WishImport).where(WishImport.connection_id == conn.id))
    await db.execute(delete(DailyClaimLog).where(DailyClaimLog.connection_id == conn.id))
    await vault.clear_all_credentials(db, conn)
    await db.delete(conn)
    await db.commit()


@router.post("/{connection_id}/refresh")
async def refresh_connection(
    connection_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "connection_refresh", limit=20, ttl=600)
    conn = await _load_owned(db, connection_id, user.id)
    cookies = await vault.load_cookies(conn)
    if not cookies:
        raise api_error(
            400,
            "cookies_required",
            "Koneksi ini tidak memiliki cookie (mungkin sesi sudah berakhir). Tempel cookie baru.",
        )
    try:
        client = genshin.Client(
            cookies=cookies, lang="en-us", region=genshin.Region.OVERSEAS
        )
        accounts = list(await client.get_game_accounts(lang="en-us"))
    except Exception as exc:
        mapped = await map_error(exc, db, conn)
        raise api_error(mapped.status, mapped.code, mapped.message) from exc

    await _sync_game_accounts(db, conn, accounts)
    fresh = extract_cookies(client)
    if fresh:
        await vault.save_cookies(db, conn, fresh)
        conn.hoyolab_uid = _hoyolab_uid_from_cookies(fresh) or conn.hoyolab_uid
    conn.cookie_status = "ok"
    conn.last_error = None
    conn.last_verified_at = utcnow_naive()
    conn.updated_at = utcnow_naive()
    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)


@router.post("/{connection_id}/authkey")
async def set_authkey(
    connection_id: int,
    payload: AuthkeyPayload,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "authkey_set", limit=20, ttl=600)
    conn = await _load_owned(db, connection_id, user.id)
    spec = get_game(payload.game)
    authkey = normalize_authkey(payload.authkey)
    uid = (payload.uid or "").strip()
    if not uid:
        account = selected_account(conn, spec.key)
        if account is None:
            raise api_error(
                400, "uid_required", f"Belum ada akun {spec.name} di koneksi ini. Sertakan UID manual."
            )
        uid = account.uid
    _validate_uid(uid)
    await _validate_authkey(spec, uid, authkey)

    if selected_account(conn, spec.key) is None:
        db.add(
            GameAccount(
                connection_id=conn.id,
                game=spec.key,
                uid=uid,
                nickname=None,
                selected=True,
            )
        )
        await db.flush()

    await vault.save_authkey(db, conn, spec.key, uid, authkey)
    if conn.cookie_status == "unverified":
        conn.cookie_status = "ok" if await vault.has_cookies(conn) else "authkey_only"
    conn.last_error = None
    conn.updated_at = utcnow_naive()
    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)


@router.delete("/{connection_id}/authkey/{game}")
async def remove_authkey(
    connection_id: int,
    game: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await _load_owned(db, connection_id, user.id)
    spec = get_game(game)
    await vault.revoke_authkey_everywhere(db, conn, spec.key)
    conn.updated_at = utcnow_naive()
    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)


@router.patch("/{connection_id}/accounts/{account_id}")
async def select_account(
    connection_id: int,
    account_id: int,
    payload: AccountSelectPayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await _load_owned(db, connection_id, user.id)
    target = next((a for a in conn.game_accounts if a.id == account_id), None)
    if target is None:
        raise api_error(404, "account_not_found", "Akun game tidak ditemukan di koneksi ini.")
    if payload.selected:
        for account in conn.game_accounts:
            if account.game == target.game:
                account.selected = account.id == target.id
    conn.updated_at = utcnow_naive()
    await db.commit()
    conn = await _load_owned(db, conn.id, user.id)
    return await serialize_connection(db, conn)
