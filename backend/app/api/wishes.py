from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    api_error,
    enforce_rate_limit,
    get_current_user,
    get_owned_connection,
)
from app.api.serializers import serialize_import
from app.db.models import ShareLink, User, WishImport
from app.db.session import get_db
from app.services import gateway, wish_import
from app.services.errors import GatewayError
from app.services.games import get_game

router = APIRouter(prefix="/connections/{connection_id}/wishes", tags=["wishes"])


class ImportPayload(BaseModel):
    game: str = "genshin"


class SharePayload(BaseModel):
    game: str = "genshin"
    include_uid: bool = False


def _check_game(game: str) -> None:
    try:
        get_game(game)
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc


@router.post("/import", status_code=202)
async def start_import(
    connection_id: int,
    payload: ImportPayload,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "wish_import", limit=10, ttl=600)
    conn = await get_owned_connection(connection_id, user, db)
    try:
        imp = await wish_import.start_import(db, conn, payload.game)
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc
    wish_import.schedule_import(imp.id)
    return serialize_import(imp)


@router.get("/imports")
async def list_imports(
    connection_id: int,
    game: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    conn = await get_owned_connection(connection_id, user, db)
    stmt = select(WishImport).where(WishImport.connection_id == conn.id)
    if game:
        stmt = stmt.where(WishImport.game == game)
    rows = (await db.scalars(stmt.order_by(WishImport.id.desc()).limit(20))).all()
    return [serialize_import(row) for row in rows]


@router.get("/imports/{import_id}")
async def get_import(
    connection_id: int,
    import_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await get_owned_connection(connection_id, user, db)
    imp = await db.scalar(
        select(WishImport).where(WishImport.id == import_id, WishImport.connection_id == conn.id)
    )
    if imp is None:
        raise api_error(404, "import_not_found", "Proses impor tidak ditemukan.")
    return serialize_import(imp)


@router.post("/imports/{import_id}/run")
async def run_import_step(
    connection_id: int,
    import_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run/continue an import inside the request (useful for serverless setups)."""
    conn = await get_owned_connection(connection_id, user, db)
    imp = await db.scalar(
        select(WishImport).where(WishImport.id == import_id, WishImport.connection_id == conn.id)
    )
    if imp is None:
        raise api_error(404, "import_not_found", "Proses impor tidak ditemukan.")
    await wish_import.run_import(imp.id)
    await db.refresh(imp)
    return serialize_import(imp)


@router.get("/stats")
async def get_stats(
    connection_id: int,
    game: str = Query(default="genshin"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _check_game(game)
    conn = await get_owned_connection(connection_id, user, db)
    account = gateway.selected_account(conn, game)
    stats = await wish_import.get_stats(
        db, user_id=user.id, game=game, uid=account.uid if account else None, include_uid=False
    )
    return stats


@router.get("")
async def list_wishes(
    connection_id: int,
    game: str = Query(default="genshin"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    banner_type: list[int] | None = Query(default=None),
    rarity: int | None = Query(default=None, ge=1, le=5),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _check_game(game)
    conn = await get_owned_connection(connection_id, user, db)
    account = gateway.selected_account(conn, game)
    return await wish_import.list_wishes(
        db,
        user_id=user.id,
        game=game,
        uid=account.uid if account else None,
        banner_types=banner_type,
        rarity=rarity,
        limit=limit,
        offset=offset,
    )


@router.delete("")
async def clear_wishes(
    connection_id: int,
    game: str = Query(default="genshin"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _check_game(game)
    conn = await get_owned_connection(connection_id, user, db)
    deleted = await wish_import.delete_wishes(db, conn, game)
    return {"deleted": deleted}


# --------------------------------------------------------------------------- share links


def _share_url(token: str) -> str:
    return f"/s/{token}"


def _serialize_share(link: ShareLink) -> dict:
    return {
        "id": link.id,
        "token": link.token,
        "kind": link.kind,
        "game": link.game,
        "include_uid": link.include_uid,
        "url": _share_url(link.token),
        "created_at": link.created_at.isoformat(),
    }


@router.get("/shares")
async def list_shares(
    connection_id: int,
    game: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    conn = await get_owned_connection(connection_id, user, db)
    stmt = select(ShareLink).where(ShareLink.connection_id == conn.id)
    if game:
        stmt = stmt.where(ShareLink.game == game)
    rows = (await db.scalars(stmt.order_by(ShareLink.id.desc()))).all()
    return [_serialize_share(row) for row in rows]


@router.post("/shares", status_code=201)
async def create_share(
    connection_id: int,
    payload: SharePayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _check_game(payload.game)
    conn = await get_owned_connection(connection_id, user, db)
    link = ShareLink(
        token=secrets.token_urlsafe(12),
        user_id=user.id,
        connection_id=conn.id,
        kind="wishes",
        game=payload.game,
        include_uid=payload.include_uid,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return _serialize_share(link)


@router.delete("/shares/{share_id}", status_code=204)
async def delete_share(
    connection_id: int,
    share_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    conn = await get_owned_connection(connection_id, user, db)
    await db.execute(
        delete(ShareLink).where(ShareLink.id == share_id, ShareLink.connection_id == conn.id)
    )
    await db.commit()
