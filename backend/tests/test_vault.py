from __future__ import annotations

import uuid
from datetime import timedelta

from app.core.security import utcnow_naive
from app.db.models import Connection, User
from app.db.session import SessionLocal
from app.services import vault


async def _make_connection(mode: str) -> tuple[int, int]:
    async with SessionLocal() as db:
        user = User(
            email=f"vault-{uuid.uuid4().hex[:10]}@example.com",
            password_hash="x",
            display_name="Vault",
        )
        db.add(user)
        await db.flush()
        conn = Connection(user_id=user.id, storage_mode=mode, label="test")
        db.add(conn)
        await db.commit()
        return user.id, conn.id


async def test_cookies_and_authkeys_session_mode() -> None:
    _, conn_id = await _make_connection("session")
    async with SessionLocal() as db:
        conn = await db.get(Connection, conn_id)
        cookies = {"ltuid": "1", "ltoken": "secret"}
        await vault.save_cookies(db, conn, cookies)
        await db.commit()
        assert conn.cookies_enc is None  # nothing sensitive in the DB
        assert await vault.has_cookies(conn) is True
        assert await vault.load_cookies(conn) == cookies

        expires = await vault.save_authkey(db, conn, "genshin", "800000001", "a2V5" * 40)
        await db.commit()
        assert await vault.load_authkey(db, conn, "genshin") == "a2V5" * 40
        infos = await vault.list_authkeys(db, conn)
        assert len(infos) == 1 and infos[0]["game"] == "genshin" and infos[0]["uid"] == "800000001"


async def test_switch_modes_moves_credentials() -> None:
    _, conn_id = await _make_connection("persistent")
    async with SessionLocal() as db:
        conn = await db.get(Connection, conn_id)
        cookies = {"ltuid": "2", "ltoken": "secret2"}
        await vault.save_cookies(db, conn, cookies)
        await vault.save_authkey(db, conn, "hsr", "100000001", "a2V5" * 40)
        await db.commit()
        assert conn.cookies_enc is not None
        assert "secret2" not in conn.cookies_enc

        # persistent -> session: DB cleared, cache still works
        await vault.set_storage_mode(db, conn, "session")
        await db.commit()
        assert conn.cookies_enc is None
        assert await vault.list_authkeys(db, conn) != []
        assert await vault.load_cookies(conn) == cookies
        assert await vault.load_authkey(db, conn, "hsr") == "a2V5" * 40

        # session -> persistent: DB repopulated, cache cleared
        await vault.set_storage_mode(db, conn, "persistent")
        await db.commit()
        assert conn.cookies_enc is not None
        assert await vault.load_cookies(conn) == cookies
        assert await vault.load_authkey(db, conn, "hsr") == "a2V5" * 40
        assert [i["game"] for i in await vault.list_authkeys(db, conn)] == ["hsr"]


async def test_expired_authkey_is_not_returned() -> None:
    _, conn_id = await _make_connection("persistent")
    async with SessionLocal() as db:
        conn = await db.get(Connection, conn_id)
        await vault.save_authkey(
            db, conn, "genshin", "1", "a2V5" * 40, expires_at=utcnow_naive() - timedelta(hours=1)
        )
        await db.commit()
        assert await vault.load_authkey(db, conn, "genshin") is None
        assert await vault.list_authkeys(db, conn) == []


async def test_clear_all_credentials() -> None:
    _, conn_id = await _make_connection("session")
    async with SessionLocal() as db:
        conn = await db.get(Connection, conn_id)
        await vault.save_cookies(db, conn, {"ltuid": "1", "ltoken": "x"})
        await vault.save_authkey(db, conn, "genshin", "1", "a2V5" * 40)
        await db.commit()
        await vault.clear_all_credentials(db, conn)
        await db.commit()
        assert await vault.has_cookies(conn) is False
        assert await vault.load_authkey(db, conn, "genshin") is None
        assert await vault.list_authkeys(db, conn) == []
