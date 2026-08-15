from pathlib import Path

import game_loop_router as loop
from system_agents import listener_agent


ROOT = Path(__file__).resolve().parents[2]


def _release(*, quality=82, replay=1.35, total_streams=2_000_000):
    return {
        "id": "catalog-release",
        "release_week": 1,
        "release_type": "single",
        "avg_quality": quality,
        "replay_value": replay,
        "total_streams": total_streams,
        "tracks": [],
    }


def _artist():
    return {
        "id": "player",
        "fans": 250_000,
        "loyal_monthly_listeners": 300_000,
        "current_monthly_listeners": 1_200_000,
        "total_streams": 80_000_000,
        "fame": 55,
        "reputation": 60,
        "regional_popularity": {"USA": 42, "Brazil": 55, "UK": 35, "Europe": 32},
        "core_reality_stage": "breakthrough",
        "catalog_strength": 280,
        "skills": {},
    }


def _catalog_contribution(streams: int, *, quality: int = 82, replay: float = 1.35):
    return {
        "release_id": "catalog-release",
        "release_type": "single",
        "weekly_streams": streams,
        "quality": quality,
        "replay_value": replay,
        "is_first_release_period": False,
        "performance_period_index": 104,
        "catalog_stream_mode": "evergreen_catalog",
    }


def test_catalog_is_not_deleted_after_twenty_weeks() -> None:
    source = (ROOT / "backend/game_loop_router.py").read_text(encoding="utf-8")
    assert "if weeks_since > 20" not in source
    assert "CATALOG_ACTIVE_CYCLE_WEEKS = 20" in source
    assert "evergreen_catalog" in source


def test_catalog_tail_cools_and_strong_catalog_earns_a_larger_floor() -> None:
    week_21 = loop._catalog_tail_timing_profile(_release(), _artist(), 21)
    week_52 = loop._catalog_tail_timing_profile(_release(), _artist(), 52)
    weak_long = loop._catalog_tail_timing_profile(
        _release(quality=35, replay=0.75, total_streams=2_000),
        {**_artist(), "catalog_strength": 0},
        260,
    )
    strong_long = loop._catalog_tail_timing_profile(
        _release(quality=94, replay=1.58, total_streams=200_000_000),
        {**_artist(), "catalog_strength": 600},
        260,
    )
    assert week_21["mode"] == week_52["mode"] == "evergreen_catalog"
    assert week_21["timing_multiplier"] > week_52["timing_multiplier"] > 0
    assert strong_long["evergreen_floor"] > weak_long["evergreen_floor"] > 0
    assert strong_long["timing_multiplier"] > weak_long["timing_multiplier"]


def test_old_release_still_uses_the_canonical_stream_pipeline() -> None:
    out = loop.calc_streams(
        _release(quality=90, replay=1.50, total_streams=100_000_000),
        {**_artist(), "fans": 2_000_000, "loyal_monthly_listeners": 3_000_000,
         "current_monthly_listeners": 20_000_000, "catalog_strength": 500,
         "core_reality_stage": "mainstream"},
        104,
        release_songs=[{"replay_value": 1.50}],
        return_details=True,
    )
    assert out["streams"] > 0
    tail = out["core_reality"]["catalog_tail"]
    assert tail["mode"] == "evergreen_catalog"
    assert tail["version"] == loop.CATALOG_TAIL_VERSION


def test_catalog_consumption_refreshes_monthly_audience_without_fresh_release() -> None:
    out = listener_agent.evaluate_listener_dynamics(
        {"id": "player", "fans": 0, "listener_cohorts_4w": []},
        weekly_streams=25_000,
        has_release_this_week=False,
        is_player=True,
        week=104,
        release_contributions=[_catalog_contribution(25_000)],
    )
    assert out["weekly_unique_listeners"] > 0
    assert out["new_weekly_listeners"] > 0
    assert out["current_monthly_listeners"] > 0
    assert len(out["listener_cohorts_4w"]) == 1


def test_quiet_period_expires_temporary_audience_but_keeps_earned_loyal_base() -> None:
    artist = {"id": "player", "fans": 0, "listener_cohorts_4w": []}
    for week in range(1, 7):
        out = listener_agent.evaluate_listener_dynamics(
            artist,
            weekly_streams=20_000,
            has_release_this_week=week == 1,
            is_player=True,
            week=week,
            release_contributions=[_catalog_contribution(20_000)],
        )
        artist = {**artist, **out}
    peak = artist["current_monthly_listeners"]
    loyal = artist["earned_loyal_listeners"]
    assert peak > loyal > 0

    for week in range(7, 13):
        out = listener_agent.evaluate_listener_dynamics(
            artist,
            weekly_streams=0,
            has_release_this_week=False,
            is_player=True,
            week=week,
            release_contributions=[],
        )
        artist = {**artist, **out}

    assert artist["current_monthly_listeners"] < peak
    assert artist["current_monthly_listeners"] == artist["earned_loyal_listeners"] == loyal
    assert len(artist["listener_cohorts_4w"]) == 0


def test_release_metadata_is_f1_1_build_51() -> None:
    import json

    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == app["version"] == "3.0.67"
    assert app["ios"]["buildNumber"] == "67"
    assert app["android"]["versionCode"] == 67
