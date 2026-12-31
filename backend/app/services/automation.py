"""Daily HoYoLAB check-in automation."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from genshin import errors as gerrors
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import CacheClient
from app.core.security import utcnow_naive
from app.db.models import CheckinSetting, Connection, DailyClaimLog
from app.db.session import SessionLocal
from app.services import vault
from app.services.errors import GatewayError
from app.services.games import GAMES, get_game
from app.services.gateway import make_client, map_error

logger = logging.getLogger(__name__)
cache = CacheClient()

# HoYoLAB daily reset happens at 04:00 UTC+8; using UTC+8 dates is a close
# enough approximation for "already claimed today".
_RESET_TZ = timezone(timedelta(hours=8))

CLAIMED_STATUSES = {"claimed", "already_claimed"}


def _today() -> Any:
    return datetime.now(_RESET_TZ).date()


def _run_date(value: datetime | None) -> Any:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).astimezone(_RESET_TZ).date()


async def _set_setting(
    db: AsyncSession, conn: Connection, game: str, status: str, message: str
) -> CheckinSetting:
    setting = await db.scalar(
        select(CheckinSetting).where(
            CheckinSetting.connection_id == conn.id, CheckinSetting.game == game
        )
    )
    if setting is None:
        setting = CheckinSetting(connection_id=conn.id, game=game, enabled=False)
        db.add(setting)
    setting.last_run_at = utcnow_naive()
    setting.last_status = status
    setting.last_message = message[:240]
    return setting


async def _log(
    db: AsyncSession,
    conn: Connection,
    game: str,
    status: str,
    message: str,
    reward_name: str | None = None,
    reward_amount: int | None = None,
) -> DailyClaimLog:
    log = DailyClaimLog(
        connection_id=conn.id,
        game=game,
        status=status,
        message=message[:240],
        reward_name=reward_name,
        reward_amount=reward_amount,
    )
    db.add(log)
    return log


async def claim_for_game(db: AsyncSession, conn: Connection, game_key: str) -> dict[str, Any]:
    """Claim the daily reward once, recording the outcome. Raises GatewayError on hard failures."""
    spec = get_game(game_key)
    if not await vault.has_cookies(conn):
        raise GatewayError(
            400,
            "cookies_required",
            "Klaim harian membutuhkan cookie HoYoLAB. Koneksi ini hanya memiliki authkey.",
        )

    try:
        async with cache.lock(f"conn:{conn.id}", timeout=90):
            client = await make_client(db, conn, game=spec)
            reward = await client.claim_daily_reward(game=spec.game, lang="en-us")
            name = getattr(reward, "name", None)
            amount = getattr(reward, "amount", None)
            message = f"Berhasil klaim {amount}x {name}" if name else "Berhasil klaim hadiah harian"
            await _log(db, conn, spec.key, "claimed", message, name, amount)
            await _set_setting(db, conn, spec.key, "claimed", message)
            await db.commit()
            return {
                "status": "claimed",
                "message": message,
                "reward_name": name,
                "reward_amount": amount,
                "claimed_at": utcnow_naive().isoformat(),
            }
    except gerrors.AlreadyClaimed:
        message = "Hadiah harian sudah diklaim hari ini"
        await _log(db, conn, spec.key, "already_claimed", message)
        await _set_setting(db, conn, spec.key, "already_claimed", message)
        await db.commit()
        return {
            "status": "already_claimed",
            "message": message,
            "reward_name": None,
            "reward_amount": None,
            "claimed_at": utcnow_naive().isoformat(),
        }
    except (gerrors.DailyGeetestTriggered, gerrors.GeetestError):
        message = "HoYoLAB meminta verifikasi captcha. Klaim manual lewat situs HoYoLAB."
        await _log(db, conn, spec.key, "needs_verification", message)
        await _set_setting(db, conn, spec.key, "needs_verification", message)
        await db.commit()
        return {
            "status": "needs_verification",
            "message": message,
            "reward_name": None,
            "reward_amount": None,
            "claimed_at": utcnow_naive().isoformat(),
        }
    except Exception as exc:
        mapped = await map_error(exc, db, conn, spec.key)
        await _log(db, conn, spec.key, "failed", mapped.message)
        await _set_setting(db, conn, spec.key, "failed", mapped.message)
        await db.commit()
        raise mapped from exc


async def set_auto_checkin(db: AsyncSession, conn: Connection, game_key: str, enabled: bool) -> CheckinSetting:
    spec = get_game(game_key)
    if enabled:
        if conn.storage_mode != "persistent":
            raise GatewayError(
                400,
                "persistent_required",
                "Otomatis klaim harian membutuhkan mode penyimpanan 'persistent'. Ubah mode penyimpanan koneksi terlebih dahulu.",
            )
        if not await vault.has_cookies(conn):
            raise GatewayError(
                400, "cookies_required", "Koneksi ini tidak memiliki cookie HoYoLAB."
            )
    setting = await db.scalar(
        select(CheckinSetting).where(
            CheckinSetting.connection_id == conn.id, CheckinSetting.game == spec.key
        )
    )
    if setting is None:
        setting = CheckinSetting(connection_id=conn.id, game=spec.key, enabled=enabled)
        db.add(setting)
    setting.enabled = enabled
    await db.commit()
    await db.refresh(setting)
    return setting


async def run_due_checkins() -> int:
    """Sweep all enabled check-ins and claim the ones not yet claimed today."""
    today = _today()
    processed = 0
    async with SessionLocal() as db:
        settings = (
            await db.scalars(select(CheckinSetting).where(CheckinSetting.enabled.is_(True)))
        ).all()
        for setting in settings:
            if setting.game not in GAMES:
                continue
            if setting.last_status in CLAIMED_STATUSES and _run_date(setting.last_run_at) == today:
                continue
            conn = await db.get(Connection, setting.connection_id)
            if conn is None:
                continue
            try:
                await claim_for_game(db, conn, setting.game)
            except GatewayError as exc:
                logger.info("Check-in failed for connection %s (%s): %s", conn.id, setting.game, exc.message)
            except Exception:  # pragma: no cover - keep the sweep alive
                logger.exception("Unexpected check-in error for connection %s", conn.id)
                await db.rollback()
            processed += 1
            await asyncio.sleep(0.5)
        await vault.purge_expired_authkeys(db)
        await db.commit()
    return processed


async def cleanup_authkeys() -> int:
    async with SessionLocal() as db:
        count = await vault.purge_expired_authkeys(db)
        await db.commit()
        return count


async def scheduler_loop(stop_event: asyncio.Event, tick_seconds: int) -> None:
    """Lightweight in-process scheduler used when running without a separate worker."""
    logger.info("Background scheduler started (tick=%ss)", tick_seconds)
    while not stop_event.is_set():
        try:
            await run_due_checkins()
        except Exception:  # pragma: no cover
            logger.exception("Check-in sweep failed")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(30, tick_seconds))
        except asyncio.TimeoutError:
            continue
    logger.info("Background scheduler stopped")
