"""ARQ worker entry point for running automation outside the API process.

Usage (requires Redis)::

    arq app.workers.WorkerSettings

When REDIS_URL is not set the API falls back to its lightweight in-process
scheduler, which is convenient for local development.
"""

from __future__ import annotations

from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.services.automation import run_due_checkins
from app.services.wish_import import run_import


async def task_import(ctx: dict[str, Any], import_id: int) -> None:
    await run_import(import_id)


async def task_checkins(ctx: dict[str, Any]) -> int:
    return await run_due_checkins()


def _redis_settings() -> RedisSettings:
    if not settings.redis_url:
        raise RuntimeError("REDIS_URL harus diatur untuk menjalankan worker ARQ.")
    return RedisSettings.from_dsn(settings.redis_url)


class WorkerSettings:
    functions = [task_import]
    cron_jobs = [cron(task_checkins, minute=set(range(0, 60, 5)), run_at_startup=True)]
    redis_settings = _redis_settings()
    job_timeout = 600
    max_jobs = 10
