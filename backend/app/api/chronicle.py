from __future__ import annotations

import genshin
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import api_error, get_current_user, get_owned_connection
from app.db.models import User
from app.db.session import get_db
from app.services import gateway
from app.services.errors import GatewayError

router = APIRouter(prefix="/connections/{connection_id}/chronicle", tags=["chronicle"])

SECTIONS = {"summary", "characters", "notes", "endgame", "diary"}


@router.get("/{game}/{section}")
async def get_section(
    connection_id: int,
    game: str,
    section: str,
    lang: str | None = Query(default=None),
    previous: bool = Query(default=False),
    month: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await get_owned_connection(connection_id, user, db)
    if section not in SECTIONS:
        raise api_error(404, "unknown_section", f"Section tidak dikenal: {section}")
    if lang is not None and lang not in genshin.LANGS:
        raise api_error(400, "invalid_lang", "Kode bahasa tidak didukung.")

    month_value: int | str | None = None
    if month is not None and month != "":
        if game == "genshin" or game == "hsr":
            if not month.isdigit() or not (1 <= int(month) <= 12):
                raise api_error(400, "invalid_month", "Parameter bulan harus 1–12.")
            month_value = int(month) if game == "genshin" else f"{int(month):02d}"
        else:
            month_value = month

    try:
        data = await gateway.get_section(
            db,
            conn,
            game_key=game,
            section=section,
            lang=lang,
            previous=previous,
            month=month_value,
        )
    except GatewayError as exc:
        raise api_error(exc.status, exc.code, exc.message) from exc
    return {"section": section, "game": game, "data": data}
