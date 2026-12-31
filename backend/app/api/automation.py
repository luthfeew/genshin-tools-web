from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    api_error,
    enforce_rate_limit,
    get_current_user,
    get_owned_connection,
)
from app.api.serializers import serialize_checkin, serialize_claim_log
from app.db.models import DailyClaimLog, User
from app.db.session import get_db
from app.services import automation, vault
from app.services.errors import GatewayError
from app.services.games import GAMES, get_game

router = APIRouter(prefix="/connections/{connection_id}/automation", tags=["automation"])


class TogglePayload(BaseModel):
    enabled: bool


@router.get("")
async def get_automation(
    connection_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    conn = await get_owned_connection(connection_id, user, db)
    by_game = {s.game: s for s in conn.checkin_settings}
    games = []
    for key, spec in GAMES.items():
        setting = by_game.get(key)
        if setting is not None:
            games.append(serialize_checkin(setting))
        else:
            games.append(
                {
                    "game": key,
                    "enabled": False,
                    "last_run_at": None,
                    "last_status": None,
                    "last_message": None,
                }
            )
    logs = (
        await db.scalars(
            select(DailyClaimLog)
            .where(DailyClaimLog.connection_id == conn.id)
            .order_by(DailyClaimLog.id.desc())
            .limit(40)
        )
    ).all()
    return {
        "connection_id": conn.id,
        "games": games,
        "logs": [serialize_claim_log(log) for log in logs],
        "can_automate": conn.storage_mode == "persistent" and await vault.has_cookies(conn),
        "storage_mode": conn.storage_mode,
    }


@router.put("/{game}")
async def toggle_automation(
    connection_id: int,
    game: str,
    payload: TogglePayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await get_owned_connection(connection_id, user, db)
    spec = get_game(game)
    try:
        setting = await automation.set_auto_checkin(db, conn, spec.key, payload.enabled)
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc
    return serialize_checkin(setting)


@router.post("/{game}/run")
async def run_claim(
    connection_id: int,
    game: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await enforce_rate_limit(request, "claim_now", limit=12, ttl=300)
    conn = await get_owned_connection(connection_id, user, db)
    spec = get_game(game)
    try:
        result = await automation.claim_for_game(db, conn, spec.key)
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc
    return result


@router.get("/logs")
async def get_logs(
    connection_id: int,
    game: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    conn = await get_owned_connection(connection_id, user, db)
    stmt = select(DailyClaimLog).where(DailyClaimLog.connection_id == conn.id)
    if game:
        stmt = stmt.where(DailyClaimLog.game == get_game(game).key)
    rows = (await db.scalars(stmt.order_by(DailyClaimLog.id.desc()).limit(limit))).all()
    return [serialize_claim_log(row) for row in rows]
