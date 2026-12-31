from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CheckinSetting, Connection, DailyClaimLog, GameAccount, WishImport
from app.services import vault


def iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def serialize_account(account: GameAccount) -> dict[str, Any]:
    return {
        "id": account.id,
        "game": account.game,
        "uid": account.uid,
        "nickname": account.nickname,
        "level": account.level,
        "server": account.server,
        "selected": account.selected,
    }


def serialize_checkin(setting: CheckinSetting) -> dict[str, Any]:
    return {
        "game": setting.game,
        "enabled": setting.enabled,
        "last_run_at": iso(setting.last_run_at),
        "last_status": setting.last_status,
        "last_message": setting.last_message,
    }


def serialize_claim_log(log: DailyClaimLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "game": log.game,
        "status": log.status,
        "message": log.message,
        "reward_name": log.reward_name,
        "reward_amount": log.reward_amount,
        "claimed_at": iso(log.claimed_at),
    }


def serialize_import(imp: WishImport) -> dict[str, Any]:
    return {
        "id": imp.id,
        "connection_id": imp.connection_id,
        "game": imp.game,
        "status": imp.status,
        "total_fetched": imp.total_fetched,
        "error": imp.error,
        "created_at": iso(imp.created_at),
        "finished_at": iso(imp.finished_at),
    }


async def serialize_connection(db: AsyncSession, conn: Connection) -> dict[str, Any]:
    accounts = sorted(conn.game_accounts, key=lambda a: (a.game, not a.selected, a.id))
    checkins = sorted(conn.checkin_settings, key=lambda c: c.game)
    authkeys = await vault.list_authkeys(db, conn)
    return {
        "id": conn.id,
        "label": conn.label,
        "hoyolab_uid": conn.hoyolab_uid,
        "storage_mode": conn.storage_mode,
        "cookie_status": conn.cookie_status,
        "has_cookies": await vault.has_cookies(conn),
        "authkeys": [
            {
                "game": info["game"],
                "uid": info["uid"],
                "expires_at": iso(info["expires_at"]),
                "expired": info["expired"],
            }
            for info in authkeys
        ],
        "last_verified_at": iso(conn.last_verified_at),
        "last_error": conn.last_error,
        "created_at": iso(conn.created_at),
        "accounts": [serialize_account(a) for a in accounts],
        "checkins": [serialize_checkin(c) for c in checkins],
    }
