from __future__ import annotations

import json
from pathlib import Path

import festival_identity
import festival_performance_runtime as runtime
import festival_truth_contract
from system_agents import events_agent

ROOT = Path(__file__).resolve().parents[2]


def _artist(**overrides):
    row = {
        "id": "player-d3",
        "stage_name": "D3 Player",
        "home_market": "USA",
        "regional_popularity": {"USA": 72},
        "fans": 1_500_000,
        "current_monthly_listeners": 7_500_000,
        "weekly_streams": 1_100_000,
        "hype": 78,
        "reputation": 82,
        "skills": {"performance": 86, "vocals": 81, "charisma": 79, "business": 55},
        "current_energy": 100,
    }
    row.update(overrides)
    return row


def _releases():
    return [
        {
            "id": "release-1", "status": "released", "release_type": "album",
            "tracks": [{} for _ in range(12)], "avg_quality": 84,
            "weekly_streams": 1_200_000, "total_streams": 42_000_000,
        },
        {
            "id": "release-2", "status": "released", "release_type": "single",
            "avg_quality": 78, "weekly_streams": 250_000, "total_streams": 9_000_000,
        },
    ]


def _event(billing: str = "Headliner"):
    brand = festival_identity.brand_by_id("coachella")
    slot = {
        "Headliner": "headliner",
        "Main Stage": "subheadliner",
        "Featured Set": "subheadliner",
        "Rising Stage": "featured",
        "Opening Slot": "discovery",
    }[billing]
    lineup = {
        slot: [{
            "artist_id": "player-d3", "artist_name": "D3 Player",
            "artist_type": "player", "is_player": True,
        }]
    }
    schedule = festival_truth_contract.build_schedule(brand, lineup, year=2026, event_week=15)
    return {
        "id": f"event-{billing.lower().replace(' ', '-')}",
        "artist_id": "player-d3",
        "festival_edition_id": "festival-edition:coachella:2026",
        "annual_festival": True,
        "festival": {"brand_id": "coachella", "display_name": "Coachella", "schedule": schedule},
        "schedule": schedule,
        "billing": billing,
        "market": "USA",
        "tier": 5,
        "capacity": brand["capacity"],
        "guarantee": 50_000,
        "energy_cost": 35,
        "accepted_week": 5,
        "event_week": 15,
    }


def test_stage_time_billing_and_artist_strength_drive_real_audience():
    artist = _artist()
    releases = _releases()
    headliner_event = _event("Headliner")
    opener_event = _event("Opening Slot")
    headliner = runtime.calculate_festival_performance(artist, headliner_event, week=15, releases=releases)
    opener = runtime.calculate_festival_performance(artist, opener_event, week=15, releases=releases)
    assert headliner["stage_context"]["stage_name"] == "COACHELLA STAGE"
    assert headliner["capacity"] > opener["capacity"]
    assert headliner["attendance"] > opener["attendance"]
    assert headliner["total_payout"] > opener["total_payout"]
    assert headliner["billing_contract"]["id"] == "headliner"
    assert opener["billing_contract"]["id"] == "emerging"


def test_show_quality_uses_performance_vocals_repertoire_energy_and_preparation():
    event = _event("Main Stage")
    releases = _releases()
    strong_artist = _artist()
    strong_prep = runtime.build_preparation_plan(strong_artist, event, current_week=5, releases=releases)
    strong = runtime.calculate_festival_performance(strong_artist, event, week=15, releases=releases, preparation=strong_prep)

    weak_artist = _artist(
        current_energy=12,
        skills={"performance": 8, "vocals": 5, "charisma": 6, "business": 3},
        hype=5,
        reputation=35,
    )
    weak_prep = {
        "version": runtime.FESTIVAL_PREPARATION_MODEL,
        "score": 8,
        "rehearsal_sessions": 0,
        "production_readiness": 10,
        "setlist_locked": False,
        "repertoire": runtime.build_repertoire_snapshot([]),
    }
    weak = runtime.calculate_festival_performance(weak_artist, event, week=15, releases=[], preparation=weak_prep)
    assert strong["quality_score"] > weak["quality_score"]
    assert strong["attendance"] > weak["attendance"]
    assert strong["stream_boost"] > weak["stream_boost"]
    assert weak["fatigue_penalty"] > 0
    assert strong["preparation"]["repertoire"]["setlist_tracks"] >= 12


def test_events_agent_uses_d3_runtime_and_rewards_differ_by_billing():
    artist = _artist()
    event = _event("Rising Stage")
    event["performance_releases"] = _releases()
    event["preparation"] = runtime.build_preparation_plan(artist, event, current_week=5, releases=_releases())
    outcome = events_agent.calculate_performance_outcome(artist, event, week=15)
    assert outcome["events_agent_version"].startswith("3.0D")
    assert outcome["festival_performance_runtime_version"] == runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION
    assert outcome["stream_boost"] > 0
    assert outcome["fans_gained"] > 0
    assert outcome["market_popularity_gain"] > 0
    preview = events_agent.build_reward_preview(artist, event, week=5)
    tiers = {row["id"]: row for row in preview["tiers"]}
    assert tiers["headliner"]["icon"] == "trophy-outline"
    assert tiers["headliner"]["projection"]["attendance"] > tiers["emerging"]["projection"]["attendance"]
    assert tiers["headliner"]["projection"]["total_payout"] > tiers["emerging"]["projection"]["total_payout"]


def test_edition_closure_freezes_lineup_audience_highlights_and_player_result():
    event = _event("Headliner")
    brand = festival_identity.brand_by_id("coachella")
    outcome = runtime.calculate_festival_performance(_artist(), event, week=15, releases=_releases())
    edition = {
        "id": "festival-edition:coachella:2026",
        "year": 2026,
        "event_week": 15,
        "brand": brand,
        "lineup": {"headliner": [{"artist_id": "player-d3", "artist_name": "D3 Player", "is_player": True, "slot": "headliner"}]},
        "schedule": event["schedule"],
        "player_result": {"artist_id": "player-d3", "billing": "Headliner", "outcome": outcome},
    }
    closure = runtime.build_edition_closure(edition, closed_week=15)
    assert closure["immutable_history"] is True
    assert closure["status"] == "completed"
    assert closure["final_lineup"] == edition["lineup"]
    assert closure["total_attendance"] > 0
    assert closure["headliners"] == ["D3 Player"]
    assert closure["player_result"]["outcome"]["grade"] == outcome["grade"]
    assert runtime.lifecycle_state({**edition, "edition_result": closure}, current_week=80) == "archived"


def test_next_edition_is_not_created_early_during_live_week():
    brand = festival_identity.brand_by_id("coachella")
    year, event_week = festival_identity._event_week_for_brand(brand, current_week=15)
    assert year == 2026
    assert event_week == 15
    next_year, next_week = festival_identity._event_week_for_brand(brand, current_week=16)
    assert next_year == 2027
    assert next_week > 52



def test_multiseason_calendar_rolls_52_104_and_156_weeks_without_freezing():
    brand = festival_identity.brand_by_id("coachella")
    checkpoints = []
    for year_index, season_start in enumerate((1, 53, 105)):
        year, event_week = festival_identity._event_week_for_brand(brand, current_week=season_start)
        checkpoints.append((year, event_week))
        assert year == 2026 + year_index
        assert season_start <= event_week <= season_start + 51
        live_year, live_event_week = festival_identity._event_week_for_brand(brand, current_week=event_week)
        assert (live_year, live_event_week) == (year, event_week)
        next_year, next_event_week = festival_identity._event_week_for_brand(brand, current_week=event_week + 1)
        assert next_year == year + 1
        assert event_week < next_event_week <= event_week + 53
    assert len(set(checkpoints)) == 3
    assert checkpoints[-1][1] <= 156

def test_runtime_is_integrated_with_streamify_billbowl_space_notifications_and_lifecycle():
    events = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    loop = (ROOT / "backend/game_loop_router.py").read_text(encoding="utf-8")
    billbowl = (ROOT / "frontend/app/social/billbowl.tsx").read_text(encoding="utf-8")
    assert "_apply_festival_stream_boost" in events
    assert "_write_billbowl_festival_article" in events
    assert "_festival_space_post" in events
    assert "event_completed:" in events
    assert "advance_festival_annual_lifecycle" in events
    assert "festival_edition_history" in events
    assert "events_system.process_week" in loop
    assert "festival_performance" in billbowl


def test_versions_docs_qa_and_manager_boundary_are_current():
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package_lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    events = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D3"' in backend_version
    assert 'APP_VERSION = "3.0D3"' in frontend_version
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 21)
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 21)
    assert tuple(int(part) for part in package_lock["version"].split(".")) >= (3, 0, 21)
    assert tuple(int(part) for part in package_lock["packages"][""]["version"].split(".")) >= (3, 0, 21)
    assert "manager_system_active\": False" in events or '"manager_system_active": False' in events
    assert "Festival Performance D3" in qa
    assert (ROOT / "docs/SPRINT_3_0D3_FESTIVAL_PERFORMANCE_RUNTIME_CONSEQUENCES_ANNUAL_LIFECYCLE.md").exists()
