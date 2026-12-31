"""Pure wish/warp/signal statistics engine.

The engine is intentionally free of I/O so it can be unit tested with fixture
data and reused by both the API and the share pages.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class BannerGroup:
    name: str
    banner_types: tuple[int, ...]
    hard_pity: int
    soft_pity: int
    # When set, 5★ items whose name is in this pool are treated as losses on the
    # 50/50; any other 5★ is treated as the featured item.
    standard_pool: frozenset[str] | None = None

    @property
    def primary_type(self) -> int:
        return self.banner_types[0]

    @property
    def tracks_featured(self) -> bool:
        return self.standard_pool is not None


GENSHIN_STANDARD = frozenset(
    {"Diluc", "Jean", "Mona", "Qiqi", "Keqing", "Tighnari", "Dehya", "Yumemizuki Mizuki"}
)
HSR_STANDARD = frozenset({"Bronya", "Gepard", "Yanqing", "Welt", "Clara", "Bailu", "Himeko"})
ZZZ_STANDARD = frozenset({"Koleda", "Lycaon", "Rina", "Grace", "Soldier 11", "Nekomata"})


def banner_groups(game: str) -> list[BannerGroup]:
    if game == "genshin":
        return [
            BannerGroup("Character Event Wish", (301, 400), 90, 74, GENSHIN_STANDARD),
            BannerGroup("Weapon Event Wish", (302,), 80, 63),
            BannerGroup("Chronicled Wish", (500,), 90, 74),
            BannerGroup("Standard Wish", (200,), 90, 74),
            BannerGroup("Novice Wishes", (100,), 90, 74),
        ]
    if game == "hsr":
        return [
            BannerGroup("Character Event Warp", (11,), 90, 74, HSR_STANDARD),
            BannerGroup("Fate Character Warp", (21,), 90, 74, HSR_STANDARD),
            BannerGroup("Light Cone Event Warp", (12,), 80, 65),
            BannerGroup("Fate Light Cone Warp", (22,), 80, 65),
            BannerGroup("Stellar Warp", (1,), 90, 74),
            BannerGroup("Departure Warp", (2,), 90, 74),
        ]
    if game == "zzz":
        return [
            BannerGroup("Exclusive Channel", (2, 102), 90, 74, ZZZ_STANDARD),
            BannerGroup("W-Engine Channel", (3, 103), 80, 65),
            BannerGroup("Bangboo Channel", (5,), 80, 65),
            BannerGroup("Stable Channel", (1,), 90, 74),
        ]
    raise ValueError(f"Unsupported wish game: {game}")


def _as_int(value: Any) -> int:
    if hasattr(value, "value"):
        value = value.value
    return int(value)


def _iso_time(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def compute_wish_stats(
    game: str, wishes: Iterable[Mapping[str, Any]], *, uid: str | None = None, include_uid: bool = False
) -> dict[str, Any]:
    normalized: list[dict[str, Any]] = []
    for wish in wishes:
        normalized.append(
            {
                "wish_id": str(wish.get("wish_id", wish.get("id", ""))),
                "banner_type": _as_int(wish["banner_type"]),
                "name": str(wish["name"]),
                "item_type": str(wish.get("item_type", wish.get("type", "")) or ""),
                "rarity": int(wish["rarity"]),
                "time": _iso_time(wish["time"]),
            }
        )
    normalized.sort(key=lambda w: (w["time"], w["wish_id"]))

    groups = banner_groups(game)
    known_types = {bt for g in groups for bt in g.banner_types}
    extra_types = sorted({w["banner_type"] for w in normalized} - known_types)
    for banner_type in extra_types:
        groups.append(BannerGroup(f"Banner {banner_type}", (banner_type,), 90, 74))

    banners: list[dict[str, Any]] = []
    all_five_stars: list[dict[str, Any]] = []

    for group in groups:
        items = [w for w in normalized if w["banner_type"] in group.banner_types]
        if not items:
            # Hide banner groups without any pulls.
            continue

        pity = 0
        four_star_count = 0
        wins = 0
        losses = 0
        guaranteed = False
        five_stars: list[dict[str, Any]] = []

        for wish in items:
            if wish["rarity"] == 5:
                pity += 1
                featured: bool | None = None
                if group.tracks_featured:
                    is_standard = wish["name"] in (group.standard_pool or frozenset())
                    if is_standard:
                        featured = False
                        guaranteed = True
                        losses += 1
                    else:
                        featured = True
                        if not guaranteed:
                            wins += 1
                        guaranteed = False
                five_stars.append(
                    {
                        "id": wish["wish_id"],
                        "name": wish["name"],
                        "pulls": pity,
                        "time": wish["time"],
                        "featured": featured,
                        "banner_name": group.name,
                    }
                )
                all_five_stars.append(five_stars[-1])
                pity = 0
            else:
                pity += 1
                if wish["rarity"] == 4:
                    four_star_count += 1

        average = (
            round(sum(f["pulls"] for f in five_stars) / len(five_stars), 1) if five_stars else None
        )
        decided = wins + losses
        banners.append(
            {
                "banner_type": group.primary_type,
                "banner_types": list(group.banner_types),
                "banner_name": group.name,
                "total": len(items),
                "pity": pity,
                "pity_soft_threshold": group.soft_pity,
                "hard_pity": group.hard_pity,
                "five_stars": five_stars,
                "four_star_count": four_star_count,
                "featured_wins": wins,
                "featured_losses": losses,
                "featured_win_rate": round(wins / decided * 100, 1) if decided else None,
                "average_five_star_pulls": average,
            }
        )

    banners.sort(key=lambda b: (-b["total"], b["banner_type"]))
    all_five_stars.sort(key=lambda f: (f["time"], f["id"]), reverse=True)
    four_stars = [
        {
            "wish_id": w["wish_id"],
            "banner_type": w["banner_type"],
            "name": w["name"],
            "item_type": w["item_type"],
            "rarity": w["rarity"],
            "time": w["time"],
        }
        for w in reversed(normalized)
        if w["rarity"] == 4
    ]

    return {
        "game": game,
        "uid": uid if include_uid else None,
        "include_uid": include_uid,
        "total": len(normalized),
        "five_star_count": len(all_five_stars),
        "four_star_count": len(four_stars),
        "banners": banners,
        "five_stars": all_five_stars,
        "four_stars": four_stars[:300],
    }


def banner_name_map(game: str) -> dict[int, str]:
    """Map banner type -> group name, for display in pull tables."""
    result: dict[int, str] = {}
    for group in banner_groups(game):
        for banner_type in group.banner_types:
            result[banner_type] = group.name
    return result
