from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import press_media_system as press  # noqa: E402
import core_reality_engine as core  # noqa: E402


def zero_artist():
    return {
        "id": "player-zero",
        "name": "Player Zero",
        "fans": 0,
        "followers": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "weekly_streams": 0,
        "fame": 0,
        "hype": 0,
        "reputation": 0,
        "home_market": "Brazil",
        "regional_popularity": {"Brazil": 0, "USA": 0},
    }


def base_release(**extra):
    data = {
        "id": "rel-1",
        "title": "First Song",
        "status": "released",
        "release_week": 1,
        "weekly_streams": 0,
        "total_streams": 0,
        "avg_quality": 70,
        "replay_value": 65,
    }
    data.update(extra)
    return data


def test_release_alone_does_not_unlock_press_spam():
    artist = zero_artist()
    release = base_release()
    profile = press._reality_profile_for_press(artist, release, [release], 1)
    eligible = press._eligible_catalog_items(artist, release, 1, releases=[release], reality_profile=profile)
    assert profile["stage"] == "unknown"
    assert profile["eligibility_gates"]["can_get_obscure_blog"] is False
    assert eligible == []


def test_real_reach_signal_can_unlock_only_tiny_press_early():
    artist = zero_artist()
    release = base_release(marketing_paid_reach_week=650)
    profile = press._reality_profile_for_press(artist, release, [release], 1)
    eligible = press._eligible_catalog_items(artist, release, 1, releases=[release], reality_profile=profile)
    assert profile["eligibility_gates"]["can_get_obscure_blog"] is True
    assert all(int(item.get("tier") or 1) <= 1 for item in eligible)


def test_press_impact_is_stage_capped_for_unknown_artist():
    artist = zero_artist()
    profile = core.get_artist_reality_profile(artist, context={"current_week": 1})
    item = press.MEDIA_CATALOG[0]
    adjusted = press._adjust_press_impact_for_reality(item, profile)
    assert adjusted["hype"] <= 1
    assert adjusted["fame"] == 0
    assert adjusted["stream_pct"] <= 0.006
    assert adjusted["market_pop"] <= 0.04
    assert adjusted["core_stage"] == "unknown"


def test_stage_limits_throttle_pending_press():
    unknown_profile = core.get_artist_reality_profile(zero_artist(), context={"current_week": 1})
    assert press._press_limits(unknown_profile)["pending"] == 1
    assert press._press_limits(unknown_profile)["new_per_week"] == 1
    assert press._press_limits(unknown_profile)["cooldown_weeks"] >= 4


def test_game_loop_uses_core_hype_decay_and_clamp():
    src = (BACKEND_DIR / "game_loop_router.py").read_text(encoding="utf-8")
    assert "import core_reality_engine" in src
    assert "_apply_weekly_core_hype_decay" in src
    assert "_clamp_hype_to_core_cap" in src
    assert src.index("_apply_weekly_core_hype_decay") < src.index("# 1) Activate scheduled releases")
    assert "post_press_work_clamp" in src
