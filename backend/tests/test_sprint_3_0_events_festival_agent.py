from __future__ import annotations

import json
from pathlib import Path

from system_agents import events_agent

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def _catalog():
    return json.loads((BACKEND / "data/events_catalog_v1.json").read_text(encoding="utf-8"))


def test_unknown_player_can_apply_to_local_showcase_without_manager():
    player = {
        "id": "player-1",
        "home_market": "USA",
        "core_reality_stage": "unknown",
        "reputation": 50,
        "skills": {"performance": 0, "charisma": 0, "vocals": 0, "business": 0},
        "regional_popularity": {"USA": 0},
    }
    event = {**_catalog()["templates"][0], "id": "local-test", "market": "USA"}
    result = events_agent.evaluate_opportunity(player, event, week=1, core_snapshot={"stage": "unknown"})
    assert result["can_apply"] is True
    assert result["invited"] is False
    assert result["manager_ready"]["manager_pitch_enabled"] is False
    assert result["decision"]["debug"]["authority"] == "core_required"


def test_top_fictitious_festival_is_core_gated_but_still_application_based():
    unknown = {"id": "u", "home_market": "USA", "reputation": 50, "skills": {}, "regional_popularity": {}}
    superstar = {
        "id": "star", "home_market": "USA", "reputation": 100, "fame": 100, "hype": 100,
        "current_monthly_listeners": 100_000_000, "fans": 20_000_000, "weekly_streams": 20_000_000,
        "skills": {"performance": 100, "charisma": 100, "vocals": 100, "business": 100},
        "regional_popularity": {"USA": 100},
    }
    event = {**_catalog()["templates"][-1], "id": "global-test", "market": "USA"}
    locked = events_agent.evaluate_opportunity(unknown, event, week=1, core_snapshot={"stage": "unknown"})
    invited = events_agent.evaluate_opportunity(superstar, event, week=1, core_snapshot={"stage": "superstar"})
    assert locked["can_apply"] is False and locked["invited"] is False
    assert invited["can_apply"] is True and invited["invited"] is True
    assert invited["billing"] in {"Main Stage", "Headliner"}


def test_application_and_live_outcome_are_deterministic_and_bounded():
    player = {
        "id": "player-2", "home_market": "USA", "core_reality_stage": "rising",
        "reputation": 65, "fame": 35, "hype": 30, "current_monthly_listeners": 250_000,
        "fans": 25_000, "weekly_streams": 100_000,
        "skills": {"performance": 60, "charisma": 55, "vocals": 50, "business": 30},
        "regional_popularity": {"USA": 45},
    }
    event = {**_catalog()["templates"][2], "id": "festival-test", "market": "USA", "billing": "Featured Set", "applied_week": 4}
    eligibility = events_agent.evaluate_opportunity(player, event, week=4, core_snapshot={"stage": "rising"})
    event["eligibility"] = eligibility
    assert events_agent.resolve_application(player, event, week=5) == events_agent.resolve_application(player, event, week=5)
    a = events_agent.calculate_performance_outcome(player, event, week=10)
    b = events_agent.calculate_performance_outcome(player, event, week=10)
    assert a == b
    assert 20 <= a["attendance"] <= a["capacity"]
    assert 0 < a["occupancy_rate"] <= 1
    assert a["total_payout"] >= a["guarantee"]
    assert a["temporary_listener_gain"] >= 0


def test_catalog_has_two_showcases_and_five_festival_progression_steps():
    catalog = _catalog()
    templates = catalog["templates"]
    assert [row["event_type"] for row in templates[:2]] == ["showcase", "showcase"]
    festival_rows = templates[2:]
    assert [row["name_pool"][0] for row in festival_rows] == [
        "Future Sound Weekender", "Pulse District", "New Horizon Festival", "Skyline Live",
    ]
    brand_catalog = json.loads((ROOT / "backend" / "data" / "festival_brands_v1.json").read_text(encoding="utf-8"))
    monumentum = next(row for row in brand_catalog["brands"] if row["id"] == "monument-music-festival")
    assert monumentum["special_event_type"] == "monumentum"
    assert [row["capacity"] for row in festival_rows] == [6500, 15000, 30000, 55000]
    assert all(row["event_type"] == "festival" for row in festival_rows)
    assert all(row["accepts_applications"] is True and row["invite_only"] is False for row in festival_rows)
    assert all(row["official_festival"] is False for row in festival_rows)
    assert catalog["manager_bridge"] == events_agent.MANAGER_BRIDGE_VERSION


def test_events_routes_loop_messages_and_reset_are_integrated():
    server = (BACKEND / "server.py").read_text(encoding="utf-8")
    loop = (BACKEND / "game_loop_router.py").read_text(encoding="utf-8")
    messages = (BACKEND / "career_messages.py").read_text(encoding="utf-8")
    message_types = (BACKEND / "message_types.py").read_text(encoding="utf-8")
    reset = (BACKEND / "game_core_router.py").read_text(encoding="utf-8")
    assert "app.include_router(events_router.router)" in server
    assert "events_system.ensure_indexes" in server
    assert "events_system.process_week" in loop
    assert 'result["next_route"] = "events"' in messages
    assert "FESTIVAL_INVITE" in message_types and "EVENT_INVITE" in message_types
    dormant_block = message_types.split("DORMANT_FUTURE_MESSAGE_TYPES", 1)[1].split("}", 1)[0]
    assert "FESTIVAL_INVITE" not in dormant_block and "EVENT_INVITE" not in dormant_block
    assert '"career_events"' in reset


def test_frontend_has_premium_events_surface_and_career_entry():
    events = (FRONTEND / "app/events.tsx").read_text(encoding="utf-8")
    detail = (FRONTEND / "app/festival-detail.tsx").read_text(encoding="utf-8")
    career = (FRONTEND / "app/(tabs)/career.tsx").read_text(encoding="utf-8")
    api = (FRONTEND / "src/api.ts").read_text(encoding="utf-8")
    assert "Todos os festivais" in events
    assert "VER DETALHES" in events
    assert "Minha carreira ao vivo" in events
    assert "Lineup oficial" in detail
    assert "Fit de booking" in detail
    assert 'router.push("/events")' in career
    assert "career-open-events" in career
    assert "eventsOverview" in api and "eventDetail" in api and "eventApply" in api and "eventAccept" in api


def test_streamify_search_carryover_uses_explicit_rn_tree():
    search = (FRONTEND / "app/social/streamify.tsx").read_text(encoding="utf-8")
    block = search.split("function SearchTab", 1)[1].split("// PROMOTE TAB", 1)[0]
    assert 'testID="streamify-search-ready"' in block
    assert "function SearchSafeView" not in search
    assert "normalizeViewChildren" not in search
    assert "<SearchSectionTitle>" in block
    assert "<SearchArtwork" in block


def test_qa_covers_events_and_version_is_3_0a():
    backend_qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    visual_qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert "run_events_festival_agent_qa" in backend_qa
    assert 'Career events' in backend_qa
    assert '("Events", "/events"' in visual_qa
    assert "Festival Line-up Tab" in visual_qa
    assert "festival-tab-lineup" in visual_qa
    assert 'APP_VERSION = "3.0C2"' in (BACKEND / "app_version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in (FRONTEND / "src/version.ts").read_text(encoding="utf-8")
    history = (ROOT / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert history.startswith("# Rising Star: Music Mogul — Version History")
    assert "## 3.0A" in history
    assert (ROOT / "docs/SPRINT_3_0_EVENTS_FESTIVAL_FOUNDATION.md").exists()
    assert (ROOT / "docs/SPRINT_3_0A_EVENTS_INTEGRATION_VISUAL_COMPLETION.md").exists()
