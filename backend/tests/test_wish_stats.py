from __future__ import annotations

from datetime import datetime, timedelta

from app.services.wish_stats import banner_groups, compute_wish_stats


def _wish(i: int, rarity: int, name: str, banner_type: int = 301) -> dict:
    return {
        "wish_id": str(1_000_000 + i),
        "banner_type": banner_type,
        "name": name,
        "item_type": "Character" if rarity < 5 or banner_type in (301, 400, 200, 100, 500) else "Weapon",
        "rarity": rarity,
        "time": datetime(2026, 1, 1) + timedelta(minutes=i),
    }


def _pulls(count: int, start: int = 0, name: str = "Filler", rarity: int = 3, banner_type: int = 301) -> list[dict]:
    return [_wish(start + i, rarity, name, banner_type) for i in range(count)]


def test_character_banner_pity_and_5050() -> None:
    wishes: list[dict] = []
    i = 0
    # 8 three-stars, 1 four-star, then Diluc at pull 10 (loss)
    wishes += _pulls(8, i)
    i += 8
    wishes.append(_wish(i, 4, "Fischl"))
    i += 1
    wishes.append(_wish(i, 5, "Diluc"))
    i += 1
    # Guaranteed featured after 9 pulls
    wishes += _pulls(9, i)
    i += 9
    wishes.append(_wish(i, 5, "Raiden Shogun"))
    i += 1
    # 50/50 win after 10 pulls
    wishes += _pulls(9, i)
    i += 9
    wishes.append(_wish(i, 5, "Nahida"))
    i += 1
    # 5 pulls into the next pity
    wishes += _pulls(5, i)
    i += 5
    # Standard banner wishes must not affect character pity
    wishes += [_wish(i + k, 3, "Filler", banner_type=200) for k in range(12)]

    stats = compute_wish_stats("genshin", wishes)

    character = next(b for b in stats["banners"] if b["banner_type"] == 301)
    assert character["total"] == 35
    assert character["four_star_count"] == 1
    assert [f["pulls"] for f in character["five_stars"]] == [10, 10, 10]
    assert [f["featured"] for f in character["five_stars"]] == [False, True, True]
    assert character["featured_wins"] == 1
    assert character["featured_losses"] == 1
    assert character["featured_win_rate"] == 50.0
    assert character["average_five_star_pulls"] == 10.0
    assert character["pity"] == 5

    standard = next(b for b in stats["banners"] if b["banner_type"] == 200)
    assert standard["total"] == 12
    assert standard["pity"] == 12
    assert standard["featured_win_rate"] is None

    assert stats["total"] == 47
    assert stats["five_star_count"] == 3
    assert stats["five_stars"][0]["name"] == "Nahida"  # newest first
    assert stats["uid"] is None


def test_pity_groups_share_counter_for_dual_banners() -> None:
    # Genshin 301 and 400 are dual character banners sharing pity.
    wishes = _pulls(8, 0, banner_type=301)
    wishes += _pulls(1, 100, banner_type=400)
    wishes.append(_wish(200, 5, "Furina", banner_type=400))
    stats = compute_wish_stats("genshin", wishes)
    character = next(b for b in stats["banners"] if b["banner_type"] == 301)
    assert character["total"] == 10
    assert character["five_stars"][0]["pulls"] == 10
    assert character["pity"] == 0


def test_uid_only_exposed_when_enabled() -> None:
    wishes = _pulls(3)
    hidden = compute_wish_stats("genshin", wishes, uid="800000001", include_uid=False)
    shown = compute_wish_stats("genshin", wishes, uid="800000001", include_uid=True)
    assert hidden["uid"] is None
    assert shown["uid"] == "800000001"


def test_hsr_loss_and_win_tracking() -> None:
    wishes = _pulls(5, 0, banner_type=11)
    wishes.append(_wish(10, 5, "Bronya", banner_type=11))  # standard -> loss
    wishes += _pulls(5, 11, banner_type=11)
    wishes.append(_wish(20, 5, "Acheron", banner_type=11))  # guaranteed featured
    wishes += _pulls(5, 21, banner_type=11)
    wishes.append(_wish(30, 5, "Firefly", banner_type=11))  # 50/50 win
    stats = compute_wish_stats("hsr", wishes)
    char = next(b for b in stats["banners"] if b["banner_type"] == 11)
    assert [f["pulls"] for f in char["five_stars"]] == [6, 6, 6]
    assert char["featured_losses"] == 1
    assert char["featured_wins"] == 1
    assert char["featured_win_rate"] == 50.0
    assert char["pity"] == 0


def test_zzz_groups_and_unknown_banner() -> None:
    wishes = [
        _wish(1, 5, "Grace", banner_type=2),
        _wish(2, 3, "Filler", banner_type=2),
        _wish(3, 3, "Filler", banner_type=2),
        _wish(4, 3, "Filler", banner_type=3),
        _wish(5, 3, "Filler", banner_type=999),
    ]
    stats = compute_wish_stats("zzz", wishes)
    exclusive = next(b for b in stats["banners"] if b["banner_type"] == 2)
    assert exclusive["five_stars"][0]["featured"] is False
    assert exclusive["pity"] == 2
    unknown = next(b for b in stats["banners"] if b["banner_type"] == 999)
    assert unknown["banner_name"] == "Banner 999"


def test_banner_groups_defined_for_all_wish_games() -> None:
    for game in ("genshin", "hsr", "zzz"):
        assert banner_groups(game)


def test_empty_history() -> None:
    stats = compute_wish_stats("genshin", [])
    assert stats["total"] == 0
    assert stats["five_star_count"] == 0
    assert stats["five_stars"] == []
    assert stats["banners"] == []
