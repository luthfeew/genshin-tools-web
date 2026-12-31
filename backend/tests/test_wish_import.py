from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Connection, GameAccount, User, Wish, WishImport
from app.db.session import SessionLocal
from app.services import wish_import
from app.services.wish_stats import compute_wish_stats


@dataclass
class FakeWish:
    id: int
    uid: int
    name: str
    rarity: int
    type: str
    banner_type: int
    time: datetime


class FakePaginator:
    def __init__(self, wishes: list[FakeWish]) -> None:
        self._wishes = wishes

    def __aiter__(self):
        self._iter = iter(self._wishes)
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration


def _make_wishes(uid: int, count: int) -> list[FakeWish]:
    base = datetime(2026, 6, 1, tzinfo=timezone(timedelta(hours=8)))
    wishes: list[FakeWish] = []
    for i in range(count):
        rarity = 5 if i % 10 == 9 else (4 if i % 10 == 4 else 3)
        wishes.append(
            FakeWish(
                id=10_000_000 + i,
                uid=uid,
                name="Diluc" if rarity == 5 else ("Fischl" if rarity == 4 else "Filler"),
                rarity=rarity,
                type="Character",
                banner_type=301,
                time=base + timedelta(minutes=i),
            )
        )
    # Newest first, like HoYoLAB pagination.
    wishes.reverse()
    return wishes


async def _connection() -> tuple[int, int, str]:
    uid = f"8{uuid.uuid4().int % 100_000_000:08d}"
    async with SessionLocal() as db:
        user = User(
            email=f"import-{uuid.uuid4().hex[:10]}@example.com",
            password_hash="x",
            display_name="Importer",
        )
        db.add(user)
        await db.flush()
        conn = Connection(user_id=user.id, label="import", cookie_status="ok")
        db.add(conn)
        await db.flush()
        db.add(GameAccount(connection_id=conn.id, game="genshin", uid=uid, selected=True))
        await db.commit()
        return user.id, conn.id, uid


async def test_import_saves_and_reimport_is_incremental(monkeypatch) -> None:
    user_id, conn_id, uid = await _connection()

    async def fake_ensure_authkey(db, conn, spec, uid, lang=None):
        return "a2V5" * 40

    async def fake_make_client(db, conn, **kwargs):
        return object()

    current_wishes = _make_wishes(int(uid), 25)

    def fake_paginator(client, game, authkey):
        return FakePaginator(current_wishes)

    monkeypatch.setattr(wish_import, "ensure_authkey", fake_ensure_authkey)
    monkeypatch.setattr(wish_import, "make_client", fake_make_client)
    monkeypatch.setattr(wish_import, "_history_paginator", fake_paginator)

    async with SessionLocal() as db:
        conn = await db.scalar(select(Connection).options(selectinload(Connection.game_accounts)).where(Connection.id == conn_id))
        imp = await wish_import.start_import(db, conn, "genshin")
        await wish_import.run_import(imp.id)
        await db.refresh(imp)
        assert imp.status == "done", imp.error
        assert imp.total_fetched == 25

        rows = (await db.scalars(select(Wish).where(Wish.connection_id == conn_id))).all()
        assert len(rows) == 25
        assert all(row.time.tzinfo is None for row in rows)

    # Timezone-aware +8 midnight (2026-06-01 00:00+08:00) must be stored as UTC.
    assert min(row.time for row in rows) == datetime(2026, 5, 31, 16, 0)

    stats = await wish_import.get_stats(db, user_id=user_id, game="genshin", uid=uid)
    assert stats["total"] == 25
    assert stats["five_star_count"] == 2
    assert stats["five_stars"][0]["pulls"] == 10

    # Re-import after 3 new pulls (3★ at 02:00, 5★ at 02:01, 3★ at 02:02):
    # only these are added and the newest 5★ sits at pity position 2.
    current_wishes[:0] = [
        FakeWish(
            id=10_000_025 + i,
            uid=int(uid),
            name="Nahida" if i == 1 else "Filler",
            rarity=5 if i == 1 else 3,
            type="Character",
            banner_type=301,
            time=datetime(2026, 6, 2, tzinfo=timezone(timedelta(hours=8))) + timedelta(minutes=i),
        )
        for i in range(3)
    ]
    async with SessionLocal() as db:
        conn = await db.scalar(select(Connection).options(selectinload(Connection.game_accounts)).where(Connection.id == conn_id))
        imp2 = await wish_import.start_import(db, conn, "genshin")
        await wish_import.run_import(imp2.id)
        await db.refresh(imp2)
        assert imp2.status == "done"
        assert imp2.total_fetched == 3

    async with SessionLocal() as db:
        rows = (await db.scalars(select(Wish).where(Wish.connection_id == conn_id))).all()
        assert len(rows) == 28
        stats = await wish_import.get_stats(db, user_id=user_id, game="genshin", uid=uid)
        assert stats["total"] == 28
        assert stats["five_stars"][0]["name"] == "Nahida"
        assert stats["five_stars"][0]["pulls"] == 7  # 5 tail pulls from the first import + 2 new ones
        assert [b["pity"] for b in stats["banners"] if b["banner_type"] == 301] == [1]
        listed = await wish_import.list_wishes(
            db, user_id=user_id, game="genshin", limit=10, rarity=5
        )
        assert listed["total"] == stats["five_star_count"]
        deleted = await wish_import.delete_wishes(db, conn, "genshin")
        assert deleted == 28


async def test_import_failure_is_recorded(monkeypatch) -> None:
    _, conn_id, _ = await _connection()

    async def fake_ensure_authkey(db, conn, spec, uid, lang=None):
        raise wish_import.GatewayError(401, "authkey_required", "Authkey belum diatur.")

    monkeypatch.setattr(wish_import, "ensure_authkey", fake_ensure_authkey)

    async with SessionLocal() as db:
        conn = await db.scalar(select(Connection).options(selectinload(Connection.game_accounts)).where(Connection.id == conn_id))
        imp = await wish_import.start_import(db, conn, "genshin")
        await wish_import.run_import(imp.id)
        await db.refresh(imp)
        assert imp.status == "failed"
        assert imp.error == "Authkey belum diatur."
        assert imp.finished_at is not None


async def test_import_rejects_unsupported_game() -> None:
    _, conn_id, _ = await _connection()
    async with SessionLocal() as db:
        conn = await db.scalar(select(Connection).options(selectinload(Connection.game_accounts)).where(Connection.id == conn_id))
        try:
            await wish_import.start_import(db, conn, "hi3")
        except wish_import.GatewayError as exc:
            assert exc.code == "unsupported"
        else:  # pragma: no cover
            raise AssertionError("expected unsupported error")


def test_reimport_edge_is_sorted_and_counted() -> None:
    """Sanity check for pull-position counting with 5★ at the top of history."""
    wishes = [
        {"wish_id": str(i), "banner_type": 301, "name": "X" if i == 3 else "F", "rarity": 5 if i == 3 else 3,
         "time": datetime(2026, 1, 1) + timedelta(minutes=i)}
        for i in range(5)
    ]
    stats = compute_wish_stats("genshin", wishes)
    assert stats["five_stars"][0]["pulls"] == 4  # pulls at minutes 0..3 precede and include the 5★
    assert stats["banners"][0]["pity"] == 1
