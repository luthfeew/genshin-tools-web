from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="genshin-tools-tests-"))
os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["ENABLE_BACKGROUND_JOBS"] = "false"
os.environ["SECRET_KEY"] = "unit-test-secret-key"
os.environ["REDIS_URL"] = ""
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["ADMIN_EMAILS"] = "admin@example.com"

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.session import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    import asyncio

    from app.db.session import engine

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(init_db())
        # Release pooled connections tied to this bootstrap loop.
        loop.run_until_complete(engine.dispose())
    finally:
        loop.close()


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
