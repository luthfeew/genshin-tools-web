"""Game registry and normalisers for genshin.py responses.

Everything the frontend consumes is normalised here into small, stable DTOs so
that the UI does not depend on genshin.py's internal pydantic models. Only
overseas (HoYoLAB global) endpoints are supported by design.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Mapping

import genshin
from genshin import Game

from app.services.errors import GatewayError


def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return to_jsonable(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, timedelta):
        return int(value.total_seconds())
    if hasattr(value, "model_dump"):
        return to_jsonable(value.model_dump(mode="json"))
    if isinstance(value, Mapping):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(v) for v in value]
    return str(value)


def _enum_str(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value) if value is not None else ""


def _td_seconds(value: Any) -> int:
    if isinstance(value, timedelta):
        return int(value.total_seconds())
    if isinstance(value, (int, float)):
        return int(value)
    return 0


@dataclass(frozen=True)
class GameSpec:
    key: str
    name: str
    short_name: str
    accent: str
    game: Game
    biz: str
    supports_wishes: bool = False
    wish_label: str | None = None
    supports_diary: bool = False
    supports_notes: bool = False
    supports_endgame: bool = False
    endgame_label: str | None = None

    def as_public(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "short_name": self.short_name,
            "accent": self.accent,
            "supports_wishes": self.supports_wishes,
            "wish_label": self.wish_label,
            "supports_diary": self.supports_diary,
            "supports_notes": self.supports_notes,
            "supports_endgame": self.supports_endgame,
            "endgame_label": self.endgame_label,
        }


GAMES: dict[str, GameSpec] = {
    "genshin": GameSpec(
        key="genshin",
        name="Genshin Impact",
        short_name="Genshin",
        accent="#e7bd62",
        game=Game.GENSHIN,
        biz="hk4e_global",
        supports_wishes=True,
        wish_label="Wish",
        supports_diary=True,
        supports_notes=True,
        supports_endgame=True,
        endgame_label="Spiral Abyss",
    ),
    "hsr": GameSpec(
        key="hsr",
        name="Honkai: Star Rail",
        short_name="Star Rail",
        accent="#9d8cf5",
        game=Game.STARRAIL,
        biz="hkrpg_global",
        supports_wishes=True,
        wish_label="Warp",
        supports_diary=True,
        supports_notes=True,
        supports_endgame=True,
        endgame_label="Memory of Chaos",
    ),
    "hi3": GameSpec(
        key="hi3",
        name="Honkai Impact 3rd",
        short_name="Honkai 3rd",
        accent="#ef7a5a",
        game=Game.HONKAI,
        biz="bh3_os",
        supports_wishes=False,
        supports_diary=False,
        supports_notes=True,
        supports_endgame=True,
        endgame_label="Abyss",
    ),
    "zzz": GameSpec(
        key="zzz",
        name="Zenless Zone Zero",
        short_name="ZZZ",
        accent="#56c7b8",
        game=Game.ZZZ,
        biz="nap_global",
        supports_wishes=True,
        wish_label="Signal Search",
        supports_diary=True,
        supports_notes=True,
        supports_endgame=False,
        endgame_label=None,
    ),
}

GAME_BY_BIZ: dict[str, GameSpec] = {spec.biz: spec for spec in GAMES.values()}


def get_game(key: str) -> GameSpec:
    spec = GAMES.get(key)
    if spec is None:
        raise GatewayError(404, "unknown_game", f"Game tidak dikenal: {key}")
    return spec


def recognize_game_biz(game_biz: str | None) -> GameSpec | None:
    if not game_biz:
        return None
    return GAME_BY_BIZ.get(game_biz)


def _character(
    *,
    id_: Any,
    name: Any,
    element: Any = "",
    rarity: Any = 0,
    icon: Any = "",
    level: Any = 0,
    extra: str = "",
) -> dict[str, Any]:
    return {
        "id": int(id_) if id_ is not None else 0,
        "name": str(name or "Unknown"),
        "element": _enum_str(element),
        "rarity": int(rarity or 0),
        "icon": str(icon or ""),
        "level": int(level or 0),
        "extra": extra,
    }


# --------------------------------------------------------------------------- summary


async def _summary(client: genshin.Client, spec: GameSpec, uid: str, lang: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "game": spec.key,
        "nickname": None,
        "level": None,
        "server": None,
        "avatar": None,
        "stats": [],
        "characters": [],
        "character_count": None,
    }

    if spec.key == "genshin":
        user = await client.get_genshin_user(uid=int(uid), lang=lang)
        info, stats = user.info, user.stats
        result.update(
            nickname=info.nickname,
            level=info.level,
            server=info.server,
            avatar=info.icon,
            stats=[
                {"label": "Achievements", "value": str(stats.achievements)},
                {"label": "Days Active", "value": str(stats.days_active)},
                {"label": "Characters", "value": str(stats.characters)},
                {"label": "Spiral Abyss", "value": str(stats.spiral_abyss)},
                {"label": "Waypoints", "value": str(stats.unlocked_waypoints)},
                {"label": "Max Friendship", "value": str(stats.max_friendship_characters)},
            ],
            characters=[
                _character(
                    id_=c.id,
                    name=c.name,
                    element=c.element,
                    rarity=c.rarity,
                    icon=c.icon,
                    level=c.level,
                    extra=f"C{c.constellation} · F{c.friendship}",
                )
                for c in user.characters
            ],
            character_count=stats.characters,
        )
    elif spec.key == "hsr":
        user = await client.get_starrail_user(uid=int(uid), lang=lang)
        info, stats = user.info, user.stats
        result.update(
            nickname=info.nickname,
            level=info.level,
            server=info.server,
            avatar=info.avatar,
            stats=[
                {"label": "Active Days", "value": str(stats.active_days)},
                {"label": "Characters", "value": str(stats.avatar_num)},
                {"label": "Achievements", "value": str(stats.achievement_num)},
                {"label": "Chests", "value": str(stats.chest_num)},
                {"label": "Memory of Chaos", "value": str(stats.abyss_process)},
                {"label": "Dreamscape Pass", "value": str(stats.dreamscape_pass_sticker)},
            ],
            characters=[
                _character(
                    id_=c.id,
                    name=c.name,
                    element=c.element,
                    rarity=c.rarity,
                    icon=c.icon,
                    level=c.level,
                    extra=f"E{c.rank}",
                )
                for c in user.characters
            ],
            character_count=stats.avatar_num,
        )
    elif spec.key == "hi3":
        user = await client.get_honkai_user(uid=int(uid), lang=lang)
        info, stats = user.info, user.stats
        result.update(
            nickname=info.nickname,
            level=info.level,
            server=info.server,
            avatar=info.icon,
            stats=[
                {"label": "Active Days", "value": str(stats.active_days)},
                {"label": "Achievements", "value": str(stats.achievements)},
                {"label": "Battlesuits", "value": str(stats.battlesuits)},
                {"label": "SSS Battlesuits", "value": str(stats.battlesuits_SSS)},
                {"label": "5★ Weapons", "value": str(stats.weapons_5star)},
                {"label": "5★ Stigmata", "value": str(stats.stigmata_5star)},
                {"label": "Outfits", "value": str(stats.outfits)},
            ],
            character_count=stats.battlesuits,
        )
    elif spec.key == "zzz":
        user = await client.get_zzz_user(uid=int(uid), lang=lang)
        stats = user.stats
        result.update(
            avatar=user.in_game_avatar,
            stats=[
                {"label": "Active Days", "value": str(stats.active_days)},
                {"label": "Agents", "value": str(stats.character_num)},
                {"label": "Bangboo", "value": str(stats.bangboo_obtained)},
                {"label": "Achievements", "value": str(stats.achievement_count)},
                {"label": "Inter-Knot Rep", "value": str(stats.inter_knot_reputation)},
                {"label": "Shiyu Frontiers", "value": str(stats.shiyu_defense_frontiers)},
            ],
            characters=[
                _character(
                    id_=a.id,
                    name=a.name,
                    element=a.element,
                    rarity=5 if str(a.rarity) == "S" else 4,
                    icon=a.square_icon or a.rectangle_icon,
                    level=a.level,
                    extra=_enum_str(a.specialty).title(),
                )
                for a in user.agents
            ],
            character_count=stats.character_num,
        )

    return result


# --------------------------------------------------------------------------- characters


async def _characters(client: genshin.Client, spec: GameSpec, uid: str, lang: str) -> list[dict[str, Any]]:
    if spec.key == "genshin":
        chars = await client.get_genshin_characters(uid=int(uid), lang=lang)
        return [
            _character(
                id_=c.id,
                name=c.name,
                element=c.element,
                rarity=c.rarity,
                icon=c.icon,
                level=c.level,
                extra=f"C{c.constellation} · F{c.friendship}",
            )
            for c in chars
        ]
    if spec.key == "hsr":
        response = await client.get_starrail_characters(uid=int(uid), lang=lang)
        avatars = getattr(response, "avatar_list", response) or []
        out = []
        for a in avatars:
            rank = getattr(a, "rank", None) or getattr(a, "eidolon", 0) or 0
            out.append(
                _character(
                    id_=getattr(a, "id", 0),
                    name=getattr(a, "name", "Unknown"),
                    element=getattr(a, "element", ""),
                    rarity=getattr(a, "rarity", 0),
                    icon=getattr(a, "icon", ""),
                    level=getattr(a, "level", 0),
                    extra=f"E{rank}",
                )
            )
        return out
    if spec.key == "hi3":
        suits = await client.get_honkai_battlesuits(uid=int(uid), lang=lang)
        out = []
        for s in suits:
            weapon = getattr(s, "weapon", None)
            weapon_name = getattr(weapon, "name", "") if weapon is not None else ""
            out.append(
                _character(
                    id_=s.id,
                    name=s.name,
                    rarity=s.rarity,
                    icon=getattr(s, "tall_icon", "") or "",
                    level=s.level,
                    extra=weapon_name,
                )
            )
        return out
    if spec.key == "zzz":
        agents = await client.get_zzz_agents(uid=int(uid), lang=lang)
        return [
            _character(
                id_=a.id,
                name=a.name,
                element=a.element,
                rarity=5 if str(a.rarity) == "S" else 4,
                icon=a.square_icon or a.rectangle_icon,
                level=a.level,
                extra=_enum_str(a.specialty).title(),
            )
            for a in agents
        ]
    raise GatewayError(400, "unsupported", "Fitur ini tidak tersedia untuk game tersebut.")


# --------------------------------------------------------------------------- notes


async def _notes(client: genshin.Client, spec: GameSpec, uid: str, lang: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "game": spec.key,
        "energy_label": "Stamina",
        "current": 0,
        "max": 0,
        "recover_seconds": 0,
        "extras": [],
        "raw": {},
    }

    if spec.key == "genshin":
        notes = await client.get_genshin_notes(uid=int(uid), lang=lang)
        result.update(
            energy_label="Resin",
            current=notes.current_resin,
            max=notes.max_resin,
            recover_seconds=_td_seconds(notes.remaining_resin_recovery_time),
            extras=[
                {
                    "label": "Realm Currency",
                    "value": f"{notes.current_realm_currency}/{notes.max_realm_currency}",
                },
                {
                    "label": "Commissions",
                    "value": f"{notes.completed_commissions}/{notes.max_commissions}",
                },
                {
                    "label": "Weekly Boss Discounts",
                    "value": f"{notes.remaining_resin_discounts}/{notes.max_resin_discounts}",
                },
                {"label": "Expeditions", "value": f"{len(notes.expeditions)}/{notes.max_expeditions}"},
            ],
            raw=to_jsonable(notes),
        )
    elif spec.key == "hsr":
        notes = await client.get_starrail_notes(uid=int(uid), lang=lang)
        result.update(
            energy_label="Trailblaze Power",
            current=notes.current_stamina,
            max=notes.max_stamina,
            recover_seconds=_td_seconds(notes.stamina_recover_time),
            extras=[
                {
                    "label": "Reserved Stamina",
                    "value": f"{notes.current_reserve_stamina}/{getattr(notes, 'max_reserve_stamina', 2400)}",
                },
                {
                    "label": "Weekly Discounts",
                    "value": f"{notes.remaining_weekly_discounts}/{notes.max_weekly_discounts}",
                },
                {"label": "Expeditions", "value": f"{notes.accepted_expedition_num}/{notes.total_expedition_num}"},
                {"label": "Rogue Score", "value": f"{notes.current_rogue_score}/{notes.max_rogue_score}"},
            ],
            raw=to_jsonable(notes),
        )
    elif spec.key == "hi3":
        notes = await client.get_honkai_notes(uid=int(uid), lang=lang)
        result.update(
            energy_label="Stamina",
            current=notes.current_stamina,
            max=notes.max_stamina,
            recover_seconds=_td_seconds(notes.stamina_recover_time),
            extras=[
                {"label": "Train Score", "value": str(notes.current_train_score)},
                {"label": "Greedy Endless", "value": str(getattr(notes.greedy_endless, "score", "-"))},
                {"label": "Ultra Endless", "value": str(getattr(notes.ultra_endless, "score", "-"))},
            ],
            raw=to_jsonable(notes),
        )
    elif spec.key == "zzz":
        notes = await client.get_zzz_notes(uid=int(uid), lang=lang)
        battery = notes.battery_charge
        result.update(
            energy_label="Battery Charge",
            current=battery.current,
            max=battery.max,
            recover_seconds=int(battery.seconds_till_full),
            extras=[
                {"label": "Engagement", "value": f"{notes.engagement.current}/{notes.engagement.max}"},
                {
                    "label": "Scratch Card",
                    "value": "Completed" if notes.scratch_card_completed else "Not completed",
                },
                {"label": "Member Card", "value": str(getattr(notes.member_card, "level", "-"))},
            ],
            raw=to_jsonable(notes),
        )
    return result


# --------------------------------------------------------------------------- endgame


async def _endgame(
    client: genshin.Client, spec: GameSpec, uid: str, lang: str, previous: bool
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "game": spec.key,
        "label": spec.endgame_label or "Endgame",
        "has_data": False,
        "title": None,
        "season": None,
        "max_floor": None,
        "total_stars": None,
        "total_battles": None,
        "total_wins": None,
        "start_time": None,
        "end_time": None,
        "floors": [],
        "highlights": [],
        "raw": {},
    }

    if spec.key == "genshin":
        abyss = await client.get_genshin_spiral_abyss(uid=int(uid), previous=previous, lang=lang)
        result.update(
            has_data=bool(abyss.unlocked),
            title="Spiral Abyss",
            season=abyss.season,
            max_floor=str(abyss.max_floor or "-"),
            total_stars=abyss.total_stars,
            total_battles=abyss.total_battles,
            total_wins=abyss.total_wins,
            start_time=to_jsonable(abyss.start_time),
            end_time=to_jsonable(abyss.end_time),
            floors=[
                {"floor": str(getattr(f, "floor", "-")), "stars": int(f.stars), "max_stars": int(f.max_stars)}
                for f in (abyss.floors or [])
            ],
            raw=to_jsonable(abyss),
        )
    elif spec.key == "hsr":
        challenge = await client.get_starrail_challenge(uid=int(uid), previous=previous, lang=lang)
        result.update(
            has_data=bool(challenge.has_data),
            title=challenge.name or "Memory of Chaos",
            season=challenge.season,
            max_floor=str(challenge.max_floor or "-"),
            total_stars=challenge.total_stars,
            total_battles=challenge.total_battles,
            start_time=to_jsonable(challenge.begin_time),
            end_time=to_jsonable(challenge.end_time),
            floors=[
                {
                    "floor": str(getattr(f, "name", None) or getattr(f, "floor", "-")),
                    "stars": int(getattr(f, "stars", 0) or 0),
                    "max_stars": int(getattr(f, "max_stars", 3) or 3),
                }
                for f in (challenge.floors or [])
            ],
            raw=to_jsonable(challenge),
        )
    elif spec.key == "hi3":
        runs = await client.get_honkai_abyss(uid=int(uid), lang=lang)
        latest = runs[0] if runs else None
        result.update(has_data=latest is not None, title="Abyss", raw=to_jsonable(runs))
        if latest is not None:
            result["highlights"] = [
                {"label": "Score", "value": str(getattr(latest, "score", "-"))},
                {"label": "Tier", "value": str(getattr(latest, "raw_tier", "-"))},
                {"label": "Ended", "value": str(getattr(latest, "end_time", "-"))},
            ]
    else:
        raise GatewayError(400, "unsupported", "Endgame belum didukung untuk game ini.")

    return result


# --------------------------------------------------------------------------- diary


_ZZZ_INCOME_NAMES = {
    "daily_activity_rewards": "Daily Activity",
    "growth_rewards": "Growth",
    "shiyu_rewards": "Shiyu Defense",
    "mail_rewards": "Mail",
    "hollow_rewards": "Hollow Zero",
    "event_rewards": "Events",
    "other_rewards": "Other",
}


async def _diary(
    client: genshin.Client, spec: GameSpec, uid: str, lang: str, month: int | str | None
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "game": spec.key,
        "month": None,
        "nickname": None,
        "uid": uid,
        "primary": {"label": "Currency", "amount": 0},
        "secondary": None,
        "categories": [],
        "raw": {},
    }

    if spec.key == "genshin":
        diary = await client.get_genshin_diary(uid=int(uid), month=month if isinstance(month, int) else None, lang=lang)
        data = diary.data
        result.update(
            month=str(diary.month),
            nickname=diary.nickname,
            primary={"label": "Primogems", "amount": data.current_primogems},
            secondary={"label": "Mora", "amount": data.current_mora},
            categories=[
                {"name": c.name, "amount": c.amount, "percentage": c.percentage}
                for c in data.categories
            ],
            raw=to_jsonable(diary),
        )
    elif spec.key == "hsr":
        diary = await client.get_starrail_diary(
            uid=int(uid), month=str(month) if month is not None else None, lang=lang
        )
        data = diary.data
        result.update(
            month=str(diary.month),
            nickname=diary.nickname,
            primary={"label": "Stellar Jade", "amount": data.current_hcoin},
            secondary={"label": "Oneiric Shard", "amount": data.current_rails_pass},
            categories=[
                {"name": c.name, "amount": c.amount, "percentage": c.percentage}
                for c in data.categories
            ],
            raw=to_jsonable(diary),
        )
    elif spec.key == "zzz":
        diary = await client.get_zzz_diary(uid=int(uid), lang=lang)
        currencies = diary.income.currencies
        primary_currency = next(
            (c for c in currencies if _enum_str(c.type).lower().startswith("polychrome")), None
        )
        other_currency = next((c for c in currencies if c is not primary_currency), None)
        result.update(
            month=str(diary.data_month),
            nickname=getattr(diary.player, "nickname", None),
            primary={
                "label": primary_currency.name if primary_currency else "Polychrome",
                "amount": primary_currency.num if primary_currency else 0,
            },
            secondary=(
                {"label": other_currency.name, "amount": other_currency.num}
                if other_currency
                else None
            ),
            categories=[
                {
                    "name": _ZZZ_INCOME_NAMES.get(_enum_str(item.source), _enum_str(item.source)),
                    "amount": item.num,
                    "percentage": item.percent,
                }
                for item in diary.income.polychrome_incomes
            ],
            raw=to_jsonable(diary),
        )
    else:
        raise GatewayError(400, "unsupported", "Diary tidak tersedia untuk game ini.")

    return result


# --------------------------------------------------------------------------- dispatcher


async def fetch_section(
    client: genshin.Client,
    spec: GameSpec,
    section: str,
    *,
    uid: str,
    lang: str,
    previous: bool = False,
    month: int | str | None = None,
) -> Any:
    if section == "summary":
        return await _summary(client, spec, uid, lang)
    if section == "characters":
        characters = await _characters(client, spec, uid, lang)
        return {"items": characters, "count": len(characters)}
    if section == "notes":
        if not spec.supports_notes:
            raise GatewayError(400, "unsupported", "Real-time notes tidak tersedia untuk game ini.")
        return await _notes(client, spec, uid, lang)
    if section == "endgame":
        if not spec.supports_endgame:
            raise GatewayError(400, "unsupported", "Endgame belum didukung untuk game ini.")
        return await _endgame(client, spec, uid, lang, previous)
    if section == "diary":
        if not spec.supports_diary:
            raise GatewayError(400, "unsupported", "Diary tidak tersedia untuk game ini.")
        return await _diary(client, spec, uid, lang, month)
    raise GatewayError(404, "unknown_section", f"Section tidak dikenal: {section}")


# TTL (seconds) per cached section.
SECTION_TTL: dict[str, int] = {
    "summary": 900,
    "characters": 1800,
    "notes": 300,
    "endgame": 1800,
    "diary": 3600,
}
