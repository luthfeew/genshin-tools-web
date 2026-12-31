from __future__ import annotations

import genshin
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import api_error, get_current_user, get_owned_connection
from app.cache import CacheClient
from app.db.models import User
from app.db.session import get_db
from app.services import gateway
from app.services.errors import GatewayError
from app.services.games import GAMES, get_game, to_jsonable

router = APIRouter(tags=["tools"])
cache = CacheClient()


class RedeemPayload(BaseModel):
    code: str
    game: str = "genshin"
    lang: str | None = None


@router.get("/tools/games")
async def list_games() -> list[dict]:
    return [spec.as_public() for spec in GAMES.values()]


@router.get("/tools/banners")
async def get_banners(
    game: str = Query(default="genshin"),
    lang: str = Query(default="en-us"),
    connection_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    spec = get_game(game)
    if lang not in genshin.LANGS:
        raise api_error(400, "invalid_lang", "Kode bahasa tidak didukung.")
    conn = None
    if connection_id is not None:
        conn = await get_owned_connection(connection_id, user, db)

    cache_key = f"tools:banners:{spec.key}:{lang}"
    cached = await cache.get_json(cache_key)
    if cached is not None:
        return cached

    try:
        client = await gateway.get_public_client(conn, spec, lang)
        try:
            ids = list(await client.get_banner_ids())
        except Exception:
            ids = []
        if not ids:
            raise GatewayError(
                502, "banner_ids_unavailable", "Daftar banner aktif sedang tidak dapat dimuat."
            )
        details = await client.get_banner_details(ids, game=spec.game, lang=lang)
        payload = [
            {
                "id": d.banner_id,
                "name": d.title,
                "banner_type": str(d.banner_type),
                "date_range": d.date_range,
                "featured_five_stars": [
                    {"name": i.name, "type": i.type, "element": i.element, "icon": i.icon}
                    for i in d.r5_up_items
                ],
                "featured_four_stars": [
                    {"name": i.name, "type": i.type, "element": i.element, "icon": i.icon}
                    for i in d.r4_up_items
                ],
            }
            for d in details
        ]
    except Exception as exc:
        mapped = await gateway.map_error(exc, db, conn, spec.key)
        raise api_error(mapped.status, mapped.code, mapped.message) from exc

    await cache.set_json(cache_key, payload, 6 * 3600)
    return payload


@router.get("/tools/gacha-items")
async def get_gacha_items(
    game: str = Query(default="genshin"),
    lang: str = Query(default="en-us"),
    connection_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    spec = get_game(game)
    if lang not in genshin.LANGS:
        raise api_error(400, "invalid_lang", "Kode bahasa tidak didukung.")
    conn = None
    if connection_id is not None:
        conn = await get_owned_connection(connection_id, user, db)

    cache_key = f"tools:gacha-items:{spec.key}:{lang}"
    cached = await cache.get_json(cache_key)
    if cached is not None:
        return cached

    try:
        client = await gateway.get_public_client(conn, spec, lang)
        items = await client.get_gacha_items(server="os_asia", lang=lang)
        payload = [
            {"id": i.id, "name": i.name, "type": i.type, "rarity": i.rarity} for i in items
        ]
    except Exception as exc:
        mapped = await gateway.map_error(exc, db, conn, spec.key)
        raise api_error(mapped.status, mapped.code, mapped.message) from exc

    await cache.set_json(cache_key, payload, 12 * 3600)
    return payload


@router.get("/tools/record-card/{hoyolab_id}")
async def get_record_card(
    hoyolab_id: int,
    lang: str = Query(default="en-us"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if lang not in genshin.LANGS:
        raise api_error(400, "invalid_lang", "Kode bahasa tidak didukung.")
    try:
        client = await gateway.get_public_client(None, None, lang)
        card = await client.get_record_card(hoyolab_id=hoyolab_id, lang=lang)
    except Exception as exc:
        mapped = await gateway.map_error(exc, db, None)
        raise api_error(mapped.status, mapped.code, mapped.message) from exc
    raw = to_jsonable(card)
    return {
        "hoyolab_id": hoyolab_id,
        "nickname": raw.get("nickname"),
        "level": raw.get("level"),
        "uid": raw.get("uid"),
        "game_name": raw.get("game_name"),
        "public": raw.get("public"),
        "url": raw.get("url"),
        "data": raw.get("data") or [],
    }


@router.post("/connections/{connection_id}/redeem")
async def redeem_code(
    connection_id: int,
    payload: RedeemPayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = await get_owned_connection(connection_id, user, db)
    spec = get_game(payload.game)
    account = gateway.selected_account(conn, spec.key)
    if account is None:
        raise api_error(400, "no_account", f"Belum ada akun {spec.name} di koneksi ini.")
    code = payload.code.strip().upper()
    if not code or len(code) > 32:
        raise api_error(400, "invalid_code", "Kode redeem tidak valid.")
    try:
        client = await gateway.make_client(db, conn, game=spec, uid=account.uid)
        await client.redeem_code(
            code, uid=int(account.uid), game=spec.game, lang=payload.lang or "en-us"
        )
    except Exception as exc:
        mapped = await gateway.map_error(exc, db, conn, spec.key)
        raise api_error(mapped.status, mapped.code, mapped.message) from exc
    return {
        "ok": True,
        "message": f"Kode {code} berhasil di-redeem untuk UID {account.uid}.",
    }
