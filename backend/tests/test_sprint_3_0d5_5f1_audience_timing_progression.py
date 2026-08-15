from pathlib import Path

import core_reality_engine as core
import market_engine
import release_marketing
from system_agents import listener_agent


ROOT = Path(__file__).resolve().parents[2]


def _contribution(*, streams=10_000, first=True, release_type="single", release_id="r1"):
    return {
        "release_id": release_id,
        "release_type": release_type,
        "weekly_streams": streams,
        "quality": 70,
        "replay_value": 1.2,
        "is_first_release_period": first,
    }


def test_player_listener_agent_uses_aggregate_four_week_cohorts() -> None:
    out = listener_agent.evaluate_listener_dynamics(
        {"id": "player", "fans": 0, "listener_cohorts_4w": []},
        weekly_streams=10_000,
        has_release_this_week=True,
        is_player=True,
        week=21,
        release_contributions=[_contribution()],
    )
    assert 0 < out["weekly_unique_listeners"] <= 10_000
    assert out["current_monthly_listeners"] == out["weekly_unique_listeners"]
    assert out["repeat_streams"] == 10_000 - out["weekly_unique_listeners"]
    assert out["new_weekly_listeners"] > 0
    assert out["new_fans"] >= 0
    assert len(out["listener_cohorts_4w"]) == 1
    assert out["global_listener_cap"] == 8_000_000_000
    assert "individual" not in str(out["listener_cohorts_4w"]).lower()


def test_catalog_streams_still_create_and_return_listeners() -> None:
    artist = {"id": "player", "fans": 0, "listener_cohorts_4w": []}
    first = listener_agent.evaluate_listener_dynamics(
        artist,
        weekly_streams=10_000,
        has_release_this_week=True,
        is_player=True,
        week=21,
        release_contributions=[_contribution()],
    )
    artist = {**artist, **first}
    catalog = listener_agent.evaluate_listener_dynamics(
        artist,
        weekly_streams=10_000,
        has_release_this_week=False,
        is_player=True,
        week=22,
        release_contributions=[_contribution(first=False)],
    )
    assert catalog["weekly_unique_listeners"] > 0
    assert catalog["returning_weekly_listeners"] > 0
    assert catalog["new_weekly_listeners"] > 0
    assert catalog["current_monthly_listeners"] > first["current_monthly_listeners"]


def test_listener_storage_remains_fixed_size_at_large_scale() -> None:
    artist = {"id": "player", "fans": 1_000_000}
    for week in range(1, 11):
        out = listener_agent.evaluate_listener_dynamics(
            artist,
            weekly_streams=2_000_000_000,
            has_release_this_week=week == 1,
            is_player=True,
            week=week,
            release_contributions=[_contribution(streams=2_000_000_000, first=week == 1)],
        )
        artist = {**artist, **out}
        assert len(out["listener_cohorts_4w"]) <= 4
        assert out["current_monthly_listeners"] <= 8_000_000_000


def test_multiple_project_rows_do_not_manufacture_unique_people() -> None:
    one = listener_agent._aggregate_release_audience([
        _contribution(streams=20_000, release_type="album"),
    ])
    many = listener_agent._aggregate_release_audience([
        _contribution(streams=10_000, release_type="album", release_id="a"),
        _contribution(streams=10_000, release_type="album", release_id="b"),
    ])
    assert many["weekly_streams"] == one["weekly_streams"]
    assert many["weekly_unique"] < sum(
        listener_agent._aggregate_release_audience([row])["weekly_unique"]
        for row in [
            _contribution(streams=10_000, release_type="album", release_id="a"),
            _contribution(streams=10_000, release_type="album", release_id="b"),
        ]
    )


def test_market_engine_only_distributes_canonical_global_total() -> None:
    distributed = market_engine.distribute_canonical_listeners(
        1_234_567,
        {"USA": 50_000, "Brazil": 25_000, "UK": 10_000},
        previous_listeners={"USA": 200_000, "Brazil": 100_000},
        regional_popularity={"USA": 30, "Brazil": 25, "UK": 10},
        home_market="Brazil",
    )
    assert sum(distributed.values()) == 1_234_567
    assert set(distributed) == set(market_engine.OFFICIAL_MARKETS)


def test_regional_listener_counts_cannot_create_superstar() -> None:
    stage, score, _ = core.calculate_artist_stage({
        "fans": 54,
        "current_monthly_listeners": 0,
        "total_streams": 11_000,
        "weekly_streams": 1_000,
        "regional_listeners": {"USA": 2_800},
        "regional_popularity": {"USA": 5},
        "fame": 10,
        "reputation": 10,
    })
    assert stage in {core.ArtistStage.UNKNOWN, core.ArtistStage.LOCAL}
    assert score < 500


def test_superstar_requires_hard_gates_and_consistency() -> None:
    qualified = {
        "fans": 3_000_000,
        "current_monthly_listeners": 25_000_000,
        "loyal_monthly_listeners": 3_000_000,
        "total_streams": 500_000_000,
        "weekly_streams": 8_000_000,
        "fame": 90,
        "reputation": 80,
        "regional_popularity": {
            "USA": 80, "Brazil": 72, "UK": 70, "Europe": 68, "Latin America": 60,
        },
        "core_reality_stage": "mainstream",
        "core_stage_progression_version": core.CORE_STAGE_PROGRESSION_VERSION,
        "core_stage_candidate": "superstar",
        "core_stage_candidate_weeks": 10,
    }
    candidate, _, _ = core.calculate_artist_stage(qualified)
    assert candidate == core.ArtistStage.SUPERSTAR
    pending = core.resolve_stage_progression(qualified, candidate)
    assert pending["stage"] == "mainstream"
    qualified["core_stage_candidate_weeks"] = 11
    promoted = core.resolve_stage_progression(qualified, candidate)
    assert promoted["stage"] == "superstar"


def test_legend_is_permanent() -> None:
    result = core.resolve_stage_progression(
        {"core_reality_stage": "legend", "core_legend_locked": True},
        core.ArtistStage.LOCAL,
    )
    assert result["stage"] == "legend"
    assert result["reason"] == "legend_status_locked"


def test_campaign_first_commercial_period_uses_index_zero() -> None:
    release = {
        "id": "release-1", "artist_id": "artist-1", "title": "Single",
        "status": "released", "release_week": 20,
    }
    campaign = release_marketing.build_campaign_record(
        release=release,
        artist={"id": "artist-1"},
        level="light",
        markets=["USA"],
        current_week=20,
    )
    assert campaign["start_week"] == 20
    assert campaign["end_week"] == 20
    effect = release_marketing.active_campaign_effect(
        {**release, "campaigns": [campaign]}, {"id": "artist-1"}, current_week=20,
    )
    assert campaign["id"] in effect["active_campaign_ids"]
    after = release_marketing.active_campaign_effect(
        {**release, "campaigns": [campaign]}, {"id": "artist-1"}, current_week=21,
    )
    assert campaign["id"] not in after["active_campaign_ids"]


def test_scheduled_campaign_waits_for_release_period() -> None:
    release = {
        "id": "release-2", "artist_id": "artist-1", "title": "Album",
        "status": "scheduled", "release_week": 24,
    }
    campaign = release_marketing.build_campaign_record(
        release=release,
        artist={"id": "artist-1"},
        level="targeted",
        markets=["USA"],
        current_week=20,
    )
    assert campaign["start_week"] == 24
    assert campaign["end_week"] == 25


def test_week_contract_separates_age_from_performance_index() -> None:
    source = (ROOT / "backend/game_loop_router.py").read_text(encoding="utf-8")
    assert "processing_week = current_week" in source
    assert "result_week = new_week" in source
    assert "performance_period_index = max(0, processing_week - release_week)" in source
    assert "age_weeks_at_result = max(0, result_week - release_week)" in source
    assert "is_first_release_period = release_week == processing_week" in source


def test_weekly_summary_supports_complete_chart_movement_facts() -> None:
    billbowl = (ROOT / "backend/billbowl_v1.py").read_text(encoding="utf-8")
    weekly_summary = (ROOT / "frontend/components/home/WeeklySummaryModal.tsx").read_text(encoding="utf-8")
    for kind in ("chart_debut", "chart_reentry", "chart_number_one", "chart_climb", "chart_decline", "chart_new_peak", "chart_hold", "chart_exit"):
        assert kind in billbowl
        assert kind in weekly_summary


def test_release_metadata_is_d5_5f1_1_build_51() -> None:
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


def test_weekly_report_exposes_canonical_audience_breakdown() -> None:
    source = (ROOT / "backend/game_loop_router.py").read_text(encoding="utf-8")
    for field in (
        "current_monthly_listeners", "weekly_unique_listeners", "new_weekly_listeners",
        "returning_weekly_listeners", "reactivated_weekly_listeners", "repeat_streams",
    ):
        assert field in source
    assert '"audience": audience_summary' in source
    assert "fan_cap" in source
