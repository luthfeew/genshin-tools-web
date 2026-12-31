from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import api_error, enforce_rate_limit, get_admin_user, get_current_user
from app.cache import CacheClient
from app.db.models import Connection, User
from app.db.session import get_db
from app.services import public_search
from app.services.errors import GatewayError
from app.services.games import GAMES

router = APIRouter(tags=["public-search"])
cache = CacheClient()

# Defence in depth against UID enumeration: per-IP burst + global budget.
PUBLIC_IP_LIMIT = 30
PUBLIC_IP_TTL = 60
PUBLIC_GLOBAL_LIMIT = 600
PUBLIC_GLOBAL_TTL = 600


class ServiceCookiePayload(BaseModel):
    cookie: str
    enabled: bool = True


class ServiceTogglePayload(BaseModel):
    enabled: bool


async def _run(coro: Any) -> Any:
    try:
        return await coro
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc


# --------------------------------------------------------------------------- public endpoints


@router.get("/public/search/status")
async def public_search_status(db: AsyncSession = Depends(get_db)) -> dict:
    status = await public_search.get_status(db)
    return {
        "enabled": status["available"],
        "status": status["status"],
        "games": [spec.as_public() for spec in GAMES.values()],
        "sections": status["allowed_sections"],
    }


@router.get("/public/uid/{game}/{uid}/{section}")
async def public_uid_lookup(
    game: str,
    uid: str,
    section: str,
    request: Request,
    lang: str | None = Query(default=None),
    previous: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "public_uid_ip", limit=PUBLIC_IP_LIMIT, ttl=PUBLIC_IP_TTL)
    global_count = await cache.incr("rl:public_uid_global", PUBLIC_GLOBAL_TTL)
    if global_count > PUBLIC_GLOBAL_LIMIT:
        raise api_error(
            429, "rate_limited", "Pencarian publik sedang ramai. Coba lagi beberapa saat lagi."
        )
    payload = await _run(
        public_search.public_lookup(
            db,
            game_key=game,
            uid=uid,
            section=section,
            lang=lang,
            previous=previous,
        )
    )
    # Keep the response shape consistent with the chronicle endpoints.
    return {
        "section": section,
        "game": game,
        "uid": payload["uid"],
        "data": payload["data"],
    }


# --------------------------------------------------------------------------- admin endpoints


@router.get("/admin/public-search")
async def admin_get_public_search(
    admin: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return await public_search.get_status(db)


@router.put("/admin/public-search")
async def admin_save_public_search(
    payload: ServiceCookiePayload,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "admin_service_save", limit=20, ttl=600)
    await _run(public_search.save_cookie(db, admin.id, payload.cookie, payload.enabled))
    return await public_search.get_status(db)


@router.post("/admin/public-search/from-connection/{connection_id}")
async def admin_use_connection_cookie(
    connection_id: int,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Promote the cookie of an admin-owned connection to the site-wide search cookie."""
    conn = await db.scalar(
        select(Connection)
        .options(selectinload(Connection.game_accounts))
        .where(Connection.id == connection_id)
    )
    if conn is None:
        raise api_error(404, "connection_not_found", "Koneksi tidak ditemukan.")
    if conn.user_id != admin.id:
        raise api_error(
            403, "not_owner", "Hanya koneksi milik admin yang bisa dijadikan cookie layanan."
        )
    await _run(public_search.use_connection_cookie(db, conn, True))
    return await public_search.get_status(db)


@router.patch("/admin/public-search")
async def admin_toggle_public_search(
    payload: ServiceTogglePayload,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _run(public_search.set_enabled(db, payload.enabled))
    return await public_search.get_status(db)


@router.delete("/admin/public-search", status_code=204)
async def admin_delete_public_search(
    admin: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)
) -> None:
    await public_search.delete_credential(db)
