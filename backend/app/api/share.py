from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import api_error
from app.db.models import Connection, GameAccount, ShareLink, User
from app.db.session import get_db
from app.services import wish_import

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/share/{token}")
async def view_share(token: str, db: AsyncSession = Depends(get_db)) -> dict:
    link = await db.scalar(select(ShareLink).where(ShareLink.token == token, ShareLink.kind == "wishes"))
    if link is None:
        raise api_error(404, "share_not_found", "Tautan berbagi tidak ditemukan atau sudah dihapus.")

    owner = await db.get(User, link.user_id)
    uid: str | None = None
    if link.connection_id is not None:
        conn = await db.scalar(
            select(Connection)
            .options(selectinload(Connection.game_accounts))
            .where(Connection.id == link.connection_id)
        )
        if conn is not None:
            accounts = [a for a in conn.game_accounts if a.game == link.game]
            accounts.sort(key=lambda a: (not a.selected, a.id))
            if accounts:
                uid = accounts[0].uid
    if uid is None:
        uid = await db.scalar(
            select(GameAccount.uid)
            .where(GameAccount.connection_id == link.connection_id, GameAccount.game == link.game)
            .order_by(GameAccount.selected.desc(), GameAccount.id.asc())
            .limit(1)
        )

    stats = await wish_import.get_stats(
        db,
        user_id=link.user_id,
        game=link.game,
        uid=uid,
        include_uid=link.include_uid,
    )
    pulls = await wish_import.list_wishes(db, user_id=link.user_id, game=link.game, uid=uid, limit=300)
    return {
        "token": link.token,
        "game": link.game,
        "owner_name": owner.display_name if owner else "Traveler",
        "created_at": link.created_at.isoformat(),
        "stats": stats,
        "pulls": pulls["items"],
    }
