"""Credential vault: encrypted storage for HoYoLAB cookies and authkeys.

Two storage modes are supported per connection:

* ``persistent`` – encrypted blobs live in the database (needed for automation).
* ``session``    – encrypted blobs live in the TTL cache, nothing sensitive is
  written to the database. Connections stop working after logout/TTL.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import CacheClient
from app.core.config import settings
from app.core.crypto import decrypt_json, encrypt_json
from app.core.security import utcnow_naive
from app.db.models import Authkey, Connection

cache = CacheClient()


def _cookies_key(connection_id: int) -> str:
    return f"vault:cookies:{connection_id}"


def _authkeys_key(connection_id: int) -> str:
    return f"vault:authkeys:{connection_id}"


def _session_ttl() -> int:
    return settings.session_vault_ttl_hours * 3600


# --------------------------------------------------------------------------- cookies


async def save_cookies(db: AsyncSession, conn: Connection, cookies: Mapping[str, Any]) -> None:
    clean = {str(k): str(v) for k, v in cookies.items()}
    if not clean:
        return
    if conn.storage_mode == "persistent":
        conn.cookies_enc = encrypt_json(clean)
        await db.flush()
    else:
        await cache.backend.set(_cookies_key(conn.id), encrypt_json(clean), _session_ttl())


async def load_cookies(conn: Connection) -> dict[str, str] | None:
    if conn.storage_mode == "persistent":
        if not conn.cookies_enc:
            return None
        return decrypt_json(conn.cookies_enc)
    raw = await cache.backend.get(_cookies_key(conn.id))
    if not raw:
        return None
    return decrypt_json(raw)


async def has_cookies(conn: Connection) -> bool:
    if conn.storage_mode == "persistent":
        return bool(conn.cookies_enc)
    return await cache.backend.get(_cookies_key(conn.id)) is not None


# --------------------------------------------------------------------------- authkeys


def _default_expiry() -> datetime:
    return utcnow_naive() + timedelta(hours=settings.authkey_ttl_hours)


def _iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat()


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "")).replace(tzinfo=None)


async def _session_authkeys(conn_id: int) -> dict[str, dict[str, str]]:
    raw = await cache.backend.get(_authkeys_key(conn_id))
    if not raw:
        return {}
    return decrypt_json(raw)


async def _set_session_authkeys(conn_id: int, data: dict[str, dict[str, str]]) -> None:
    if not data:
        await cache.backend.delete(_authkeys_key(conn_id))
        return
    await cache.backend.set(_authkeys_key(conn_id), encrypt_json(data), _session_ttl())


async def save_authkey(
    db: AsyncSession,
    conn: Connection,
    game: str,
    uid: str,
    authkey: str,
    expires_at: datetime | None = None,
) -> datetime:
    expires = expires_at or _default_expiry()
    if conn.storage_mode == "persistent":
        row = await db.scalar(
            select(Authkey).where(Authkey.connection_id == conn.id, Authkey.game == game)
        )
        if row is None:
            row = Authkey(connection_id=conn.id, game=game)
            db.add(row)
        row.uid = str(uid)
        row.key_enc = encrypt_json({"authkey": authkey})
        row.expires_at = expires
        await db.flush()
    else:
        data = await _session_authkeys(conn.id)
        data[game] = {"uid": str(uid), "authkey": authkey, "expires_at": _iso(expires)}
        await _set_session_authkeys(conn.id, data)
    return expires


async def load_authkey(db: AsyncSession, conn: Connection, game: str) -> str | None:
    now = utcnow_naive()
    if conn.storage_mode == "persistent":
        row = await db.scalar(
            select(Authkey).where(Authkey.connection_id == conn.id, Authkey.game == game)
        )
        if row is None:
            return None
        if row.expires_at <= now:
            await db.delete(row)
            await db.flush()
            return None
        return decrypt_json(row.key_enc)["authkey"]
    data = await _session_authkeys(conn.id)
    entry = data.get(game)
    if not entry:
        return None
    if _parse_iso(entry["expires_at"]) <= now:
        data.pop(game, None)
        await _set_session_authkeys(conn.id, data)
        return None
    return entry["authkey"]


async def delete_authkey(db: AsyncSession, conn: Connection, game: str) -> None:
    if conn.storage_mode == "persistent":
        await db.execute(
            delete(Authkey).where(Authkey.connection_id == conn.id, Authkey.game == game)
        )
        await db.flush()
    else:
        data = await _session_authkeys(conn.id)
        data.pop(game, None)
        await _set_session_authkeys(conn.id, data)


async def revoke_authkey_everywhere(db: AsyncSession, conn: Connection, game: str) -> None:
    """Remove an authkey regardless of mode (e.g. when HoYoLAB says it expired)."""
    await db.execute(delete(Authkey).where(Authkey.connection_id == conn.id, Authkey.game == game))
    data = await _session_authkeys(conn.id)
    if game in data:
        data.pop(game, None)
        await _set_session_authkeys(conn.id, data)
    await db.flush()


async def list_authkeys(db: AsyncSession, conn: Connection) -> list[dict[str, Any]]:
    now = utcnow_naive()
    result: list[dict[str, Any]] = []
    if conn.storage_mode == "persistent":
        rows = (
            await db.scalars(select(Authkey).where(Authkey.connection_id == conn.id))
        ).all()
        for row in rows:
            if row.expires_at <= now:
                continue
            result.append(
                {"game": row.game, "uid": row.uid, "expires_at": row.expires_at, "expired": False}
            )
    else:
        for game, entry in (await _session_authkeys(conn.id)).items():
            expires = _parse_iso(entry["expires_at"])
            if expires <= now:
                continue
            result.append(
                {"game": game, "uid": entry["uid"], "expires_at": expires, "expired": False}
            )
    result.sort(key=lambda item: item["game"])
    return result


# --------------------------------------------------------------------------- lifecycle


async def purge_cache(connection_id: int) -> None:
    await cache.backend.delete(_cookies_key(connection_id))
    await cache.backend.delete(_authkeys_key(connection_id))


async def clear_all_credentials(db: AsyncSession, conn: Connection) -> None:
    conn.cookies_enc = None
    await db.execute(delete(Authkey).where(Authkey.connection_id == conn.id))
    await purge_cache(conn.id)
    await db.flush()


async def set_storage_mode(db: AsyncSession, conn: Connection, new_mode: str) -> None:
    if new_mode == conn.storage_mode:
        return
    if new_mode not in {"session", "persistent"}:
        raise ValueError("Invalid storage mode")

    cookies = await load_cookies(conn)
    authkeys = await list_authkeys(db, conn)
    with_data: list[tuple[str, str, str, datetime]] = []
    for info in authkeys:
        key = await load_authkey(db, conn, info["game"])
        if key:
            with_data.append((info["game"], info["uid"], key, info["expires_at"]))

    old_mode = conn.storage_mode
    conn.storage_mode = new_mode
    # Persist/clear DB pieces first, then rewrite cache pieces for the new mode.
    if new_mode == "persistent":
        conn.cookies_enc = encrypt_json(cookies) if cookies else None
        for game, uid, key, expires in with_data:
            row = await db.scalar(
                select(Authkey).where(Authkey.connection_id == conn.id, Authkey.game == game)
            )
            if row is None:
                row = Authkey(connection_id=conn.id, game=game)
                db.add(row)
            row.uid = uid
            row.key_enc = encrypt_json({"authkey": key})
            row.expires_at = expires
        await purge_cache(conn.id)
    else:
        conn.cookies_enc = None
        await db.execute(delete(Authkey).where(Authkey.connection_id == conn.id))
        await purge_cache(conn.id)
        if cookies:
            await cache.backend.set(
                _cookies_key(conn.id), encrypt_json(cookies), _session_ttl()
            )
        if with_data:
            await _set_session_authkeys(
                conn.id,
                {
                    game: {"uid": uid, "authkey": key, "expires_at": _iso(expires)}
                    for game, uid, key, expires in with_data
                },
            )
    await db.flush()
    _ = old_mode


async def purge_expired_authkeys(db: AsyncSession) -> int:
    result = await db.execute(delete(Authkey).where(Authkey.expires_at <= utcnow_naive()))
    await db.flush()
    return int(result.rowcount or 0)
