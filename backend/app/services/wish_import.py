"""Wish/warp/signal history import and queries."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cache import CacheClient
from app.core.security import utcnow_naive
from app.db.models import Connection, Wish, WishImport
from app.db.session import SessionLocal
from app.services.errors import GatewayError
from app.services.games import GAMES, get_game
from app.services.gateway import ensure_authkey, make_client, map_error, selected_account
from app.services.wish_stats import compute_wish_stats

logger = logging.getLogger(__name__)
cache = CacheClient()

# Safety cap so a single import can never run away.
MAX_PULLS_PER_IMPORT = 30000
BATCH_SIZE = 200
KNOWN_STREAK_BREAK = 20

_running_imports: set[int] = set()


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _history_paginator(client, game: str, authkey: str):
    if game == "genshin":
        return client.wish_history(authkey=authkey)
    if game == "hsr":
        return client.warp_history(authkey=authkey)
    if game == "zzz":
        return client.signal_history(authkey=authkey)
    raise GatewayError(400, "unsupported", "Riwayat gacha tidak tersedia untuk game ini.")


async def start_import(db: AsyncSession, conn: Connection, game_key: str) -> WishImport:
    spec = get_game(game_key)
    if not spec.supports_wishes:
        raise GatewayError(400, "unsupported", f"{spec.name} tidak memiliki riwayat {spec.wish_label}.")
    account = selected_account(conn, spec.key)
    if account is None:
        raise GatewayError(400, "no_account", f"Belum ada akun {spec.name} di koneksi ini.")

    existing = await db.scalar(
        select(WishImport)
        .where(
            WishImport.connection_id == conn.id,
            WishImport.game == spec.key,
            WishImport.status.in_(("pending", "running")),
        )
        .order_by(WishImport.id.desc())
    )
    if existing is not None:
        # If no task is driving it in this process (e.g. previous run was
        # interrupted by a restart), resume it.
        if existing.id not in _running_imports:
            existing.status = "pending"
            await db.commit()
        return existing

    imp = WishImport(connection_id=conn.id, game=spec.key, status="pending")
    db.add(imp)
    await db.commit()
    await db.refresh(imp)
    return imp


def schedule_import(import_id: int) -> None:
    """Run an import as a detached asyncio task (local / long-lived server)."""
    if import_id in _running_imports:
        return
    _running_imports.add(import_id)
    asyncio.create_task(_run_and_cleanup(import_id))


async def _run_and_cleanup(import_id: int) -> None:
    try:
        await run_import(import_id)
    except Exception:  # pragma: no cover - defensive
        logger.exception("Wish import %s crashed", import_id)
    finally:
        _running_imports.discard(import_id)


async def run_import(import_id: int) -> None:
    """Execute an import. Safe to call from an API request or an ARQ worker."""
    async with SessionLocal() as db:
        imp = await db.get(WishImport, import_id)
        if imp is None or imp.status in ("done", "failed"):
            return
        conn = await db.scalar(
            select(Connection)
            .options(selectinload(Connection.game_accounts))
            .where(Connection.id == imp.connection_id)
        )
        if conn is None:
            imp.status = "failed"
            imp.error = "Koneksi tidak ditemukan."
            await db.commit()
            return
        spec = GAMES.get(imp.game)
        if spec is None or not spec.supports_wishes:
            imp.status = "failed"
            imp.error = "Game tidak didukung."
            await db.commit()
            return
        account = selected_account(conn, spec.key)
        if account is None:
            imp.status = "failed"
            imp.error = "Akun game tidak ditemukan."
            await db.commit()
            return

        imp.status = "running"
        imp.error = None
        await db.commit()

        try:
            async with cache.lock(f"conn:{conn.id}", timeout=180):
                await _do_import(db, conn, imp, spec.key, account.uid)
        except Exception as exc:
            mapped = await map_error(exc, db, conn, spec.key)
            imp.status = "failed"
            imp.error = mapped.message
            imp.finished_at = utcnow_naive()
            await db.commit()


async def _do_import(db: AsyncSession, conn: Connection, imp: WishImport, game: str, uid: str) -> None:
    authkey = await ensure_authkey(db, conn, GAMES[game], uid)
    await db.commit()

    known_rows = (
        await db.scalars(
            select(Wish.wish_id).where(
                Wish.user_id == conn.user_id, Wish.game == game, Wish.uid == uid
            )
        )
    ).all()
    known = set(known_rows)

    completed_before = await db.scalar(
        select(func.count(WishImport.id)).where(
            WishImport.connection_id == conn.id,
            WishImport.game == game,
            WishImport.status == "done",
        )
    )

    client = await make_client(db, conn, game=GAMES[game], uid=uid, authkey=authkey)
    paginator = _history_paginator(client, game, authkey)

    new_rows: list[Wish] = []
    fetched_new = 0
    known_streak = 0
    total_seen = 0

    async for wish in paginator:
        total_seen += 1
        wish_id = str(wish.id)
        if wish_id in known:
            known_streak += 1
            if completed_before and known_streak >= KNOWN_STREAK_BREAK:
                break
            continue
        known_streak = 0
        known.add(wish_id)
        new_rows.append(
            Wish(
                user_id=conn.user_id,
                connection_id=conn.id,
                game=game,
                uid=uid,
                wish_id=wish_id,
                banner_type=int(getattr(wish.banner_type, "value", wish.banner_type)),
                name=str(wish.name),
                item_type=str(getattr(wish.type, "value", wish.type) or ""),
                rarity=int(wish.rarity),
                time=_to_naive_utc(wish.time),
            )
        )
        if len(new_rows) >= BATCH_SIZE:
            db.add_all(new_rows)
            fetched_new += len(new_rows)
            new_rows = []
            imp.total_fetched = fetched_new
            await db.commit()
        if total_seen >= MAX_PULLS_PER_IMPORT:
            break

    if new_rows:
        db.add_all(new_rows)
        fetched_new += len(new_rows)
        imp.total_fetched = fetched_new
        await db.commit()

    imp.status = "done"
    imp.finished_at = utcnow_naive()
    imp.total_fetched = fetched_new
    await db.commit()


# --------------------------------------------------------------------------- queries


def _row_to_dict(w: Wish) -> dict[str, Any]:
    return {
        "wish_id": w.wish_id,
        "banner_type": w.banner_type,
        "name": w.name,
        "item_type": w.item_type,
        "rarity": w.rarity,
        "time": w.time.isoformat() if w.time else None,
    }


async def get_stats(
    db: AsyncSession,
    *,
    user_id: int,
    game: str,
    uid: str | None = None,
    include_uid: bool = False,
) -> dict[str, Any]:
    get_game(game)
    stmt = select(Wish).where(Wish.user_id == user_id, Wish.game == game)
    if uid:
        stmt = stmt.where(Wish.uid == uid)
    rows = (await db.scalars(stmt.order_by(Wish.time.asc(), Wish.wish_id.asc()))).all()
    stats = compute_wish_stats(
        game,
        (
            {
                "wish_id": w.wish_id,
                "banner_type": w.banner_type,
                "name": w.name,
                "item_type": w.item_type,
                "rarity": w.rarity,
                "time": w.time,
            }
            for w in rows
        ),
        uid=uid,
        include_uid=include_uid,
    )
    stats["updated_at"] = utcnow_naive().isoformat()
    return stats


async def list_wishes(
    db: AsyncSession,
    *,
    user_id: int,
    game: str,
    uid: str | None = None,
    banner_types: list[int] | None = None,
    rarity: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    conditions = [Wish.user_id == user_id, Wish.game == game]
    if uid:
        conditions.append(Wish.uid == uid)
    if banner_types:
        conditions.append(Wish.banner_type.in_(banner_types))
    if rarity:
        conditions.append(Wish.rarity == rarity)

    total = await db.scalar(select(func.count(Wish.id)).where(*conditions)) or 0
    rows = (
        await db.scalars(
            select(Wish)
            .where(*conditions)
            .order_by(Wish.time.desc(), Wish.wish_id.desc())
            .limit(min(limit, 200))
            .offset(offset)
        )
    ).all()
    return {"total": int(total), "items": [_row_to_dict(w) for w in rows]}


async def delete_wishes(db: AsyncSession, conn: Connection, game: str) -> int:
    result = await db.execute(
        delete(Wish).where(Wish.connection_id == conn.id, Wish.game == game)
    )
    await db.commit()
    return int(result.rowcount or 0)
