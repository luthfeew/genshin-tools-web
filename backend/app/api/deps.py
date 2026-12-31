from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cache import CacheClient
from app.core.config import settings
from app.core.security import hash_session_token, utcnow_naive
from app.db.models import Connection, User, UserSession
from app.db.session import get_db

cache = CacheClient()


def api_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise api_error(401, "not_authenticated", "Kamu belum login.")
    session = await db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_session_token(token))
    )
    if session is None or session.expires_at <= utcnow_naive():
        raise api_error(401, "session_expired", "Sesi kamu sudah berakhir. Silakan login kembali.")
    user = await db.get(User, session.user_id)
    if user is None:
        raise api_error(401, "not_authenticated", "Kamu belum login.")
    return user


async def get_owned_connection(
    connection_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Connection:
    conn = await db.scalar(
        select(Connection)
        .options(selectinload(Connection.game_accounts), selectinload(Connection.checkin_settings))
        .where(Connection.id == connection_id, Connection.user_id == user.id)
    )
    if conn is None:
        raise api_error(404, "connection_not_found", "Koneksi tidak ditemukan.")
    return conn


async def enforce_rate_limit(request: Request, bucket: str, limit: int, ttl: int) -> None:
    """Simple fixed-window limiter keyed by client IP + bucket."""
    ip = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    key = f"rl:{bucket}:{ip}"
    count = await cache.incr(key, ttl)
    if count > limit:
        raise api_error(429, "rate_limited", "Terlalu banyak percobaan. Coba lagi beberapa saat lagi.")


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def is_admin_user(db: AsyncSession, user: User) -> bool:
    admins = settings.admin_email_list
    if admins:
        return user.email.lower() in admins
    # Bootstrap: without an explicit ADMIN_EMAILS list, the first registered user is admin.
    first_id = await db.scalar(select(func.min(User.id)))
    return first_id is not None and user.id == first_id


async def get_admin_user(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> User:
    if not await is_admin_user(db, user):
        raise api_error(403, "admin_only", "Halaman ini khusus admin situs.")
    return user


async def serialize_user(db: AsyncSession, user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "is_admin": await is_admin_user(db, user),
    }
