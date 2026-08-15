from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import game_loop_router as loop  # noqa: E402
import core_reality_engine as core  # noqa: E402


def zero_artist():
    return {
        "id": "player-zero",
        "stage_name": "Player Zero",
        "fans": 0,
        "followers": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "weekly_streams": 0,
        "streams_this_week": 0,
        "total_streams": 0,
        "fame": 0,
        "hype": 0,
        "reputation": 0,
        "home_market": "USA",
        "regional_popularity": {"USA": 0, "Brazil": 0},
        "skills": {"songwriting": 10, "vocals": 10, "production": 10, "performance": 10},
    }


def base_release(**extra):
    data = {
        "id": "rel-zero",
        "title": "First Song",
        "release_week": 1,
        "status": "released",
        "genre": "Pop",
        "avg_quality": 95,
        "marketing_channels": [],
        "marketing_regions": [],
        "marketing_cost": 0,
        "weekly_streams": 0,
        "total_streams": 0,
        "active_playlist_placements": [],
    }
    data.update(extra)
    return data


def setup_module(_module):
    loop.MARKETING_CHANNELS = {
        "social_campaign": {"name": "Social Campaign", "cost": 800, "boost": 1.12},
        "radio_push": {"name": "Radio Push", "cost": 3000, "boost": 1.30},
    }


def test_calc_streams_no_longer_uses_quality_times_800_for_player_zero():
    release = base_release(avg_quality=100)
    streams = loop.calc_streams(release, zero_artist(), 0, release_songs=[{"replay_value": 1.55}], return_details=True)
    assert streams["streams"] < 200
    assert streams["base_streams"] < 200
    assert streams["core_reality"]["stage"] == "unknown"
    assert streams["core_reality"]["reach_profile"]["total_potential_reach"] <= 220


def test_marketing_creates_reach_but_not_superstar_streams():
    no_marketing = loop.calc_streams(base_release(avg_quality=92), zero_artist(), 0, release_songs=[{"replay_value": 1.45}], return_details=True)
    with_marketing = loop.calc_streams(
        base_release(avg_quality=92, marketing_channels=["social_campaign"], marketing_regions=["USA"], marketing_cost=5000),
        zero_artist(),
        0,
        release_songs=[{"replay_value": 1.45}],
        return_details=True,
    )
    assert with_marketing["streams"] > no_marketing["streams"]
    assert with_marketing["streams"] < 700
    assert with_marketing["core_reality"]["reach_profile"]["marketing_reach"] > 0


def test_bad_song_with_marketing_converts_worse_than_great_song():
    bad = loop.calc_streams(
        base_release(id="bad", avg_quality=18, marketing_channels=["radio_push"], marketing_regions=["USA"], marketing_cost=5000),
        zero_artist(),
        0,
        release_songs=[{"replay_value": 0.78}],
        return_details=True,
    )
    great = loop.calc_streams(
        base_release(id="great", avg_quality=96, marketing_channels=["radio_push"], marketing_regions=["USA"], marketing_cost=5000),
        zero_artist(),
        0,
        release_songs=[{"replay_value": 1.55}],
        return_details=True,
    )
    assert great["streams"] > bad["streams"]
    assert great["core_reality"]["release_quality"]["retention_rate"] > bad["core_reality"]["release_quality"]["retention_rate"]
    assert bad["core_reality"]["release_quality"]["flop_risk"] > great["core_reality"]["release_quality"]["flop_risk"]


def test_core_stream_debug_is_returned_for_release_updates():
    out = loop.calc_streams(base_release(), zero_artist(), 0, return_details=True)
    core_payload = out["core_reality"]
    assert core_payload["version"] == core.CORE_REALITY_VERSION
    assert core_payload["stream_funnel"]["formula"].startswith("reach")
    assert "conversion_rate" in core_payload["release_quality"]
    assert "retention_rate" in core_payload["release_quality"]
