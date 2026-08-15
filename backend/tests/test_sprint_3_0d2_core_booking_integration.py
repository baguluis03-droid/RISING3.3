from __future__ import annotations

import json
from pathlib import Path

import festival_booking_engine
import festival_identity

ROOT = Path(__file__).resolve().parents[2]


def _npc(npc_id: str = "npc-test", *, tier: str = "legend"):
    return {
        "id": npc_id,
        "display_name": f"Artist {npc_id}",
        "main_genre": "Pop",
        "secondary_genres": ["Dance"],
        "home_market": "USA",
        "base_tier": tier,
        "legacy_score_seed": 95 if tier == "legend" else 55,
        "current_monthly_listeners": 50_000_000,
        "current_heat": 85,
        "popularity": 90,
        "listener_momentum": 70,
        "regional_popularity": {"USA": 90, "Europe": 70},
    }


def test_booking_state_blocks_same_week_and_bounded_annual_load():
    state = festival_booking_engine.new_booking_state(2026)
    festival_booking_engine.register_booking(
        state, npc_id="npc-1", festival_id="a", edition_id="a-2026",
        event_week=15, slot="headliner",
    )
    same_week = festival_booking_engine.booking_constraints(
        state, npc_id="npc-1", event_week=15, slot="featured",
    )
    assert same_week["allowed"] is False
    assert "same_week_calendar_conflict" in same_week["blockers"]

    for week in (20, 25, 30):
        festival_booking_engine.register_booking(
            state, npc_id="npc-1", festival_id=f"f-{week}", edition_id=str(week),
            event_week=week, slot="featured",
        )
    capped = festival_booking_engine.booking_constraints(
        state, npc_id="npc-1", event_week=35, slot="featured",
    )
    assert capped["allowed"] is False
    assert "annual_festival_load_cap" in capped["blockers"]


def test_headliner_load_is_capped_without_erasing_legend_status():
    state = festival_booking_engine.new_booking_state(2026)
    for index, week in enumerate((15, 25), start=1):
        festival_booking_engine.register_booking(
            state, npc_id="legend", festival_id=f"festival-{index}", edition_id=str(index),
            event_week=week, slot="headliner",
        )
    result = festival_booking_engine.booking_constraints(
        state, npc_id="legend", event_week=35, slot="headliner",
    )
    assert result["allowed"] is False
    assert "annual_headliner_load_cap" in result["blockers"]
    snap = festival_booking_engine.core_booking_snapshot(
        _npc("legend", tier="legend"), festival_identity.brand_by_id("coachella"),
        slot="headliner", year=2026, event_week=15, booking_number=1,
    )
    assert snap["base_tier"] == "legend"
    assert snap["legacy_floor_preserved"] is True
    assert snap["snapshot_locked"] is True


def test_lineup_entries_persist_core_snapshots_and_calendar_audit_passes():
    artists = [_npc(f"npc-{index}", tier="legend" if index < 8 else "established") for index in range(80)]
    state = festival_booking_engine.new_booking_state(2026)
    editions = []
    for index, brand in enumerate(festival_identity.brands()[:3], start=1):
        week = 10 + index * 8
        lineup = festival_identity.build_lineup(
            brand,
            year=2026,
            event_week=week,
            booking_state=state,
            artists=artists,
            edition_id=f"edition-{index}",
        )
        editions.append({"id": f"edition-{index}", "year": 2026, "event_week": week, "brand": brand, "lineup": lineup})
        npc_rows = [row for rows in lineup.values() for row in rows]
        assert npc_rows
        assert all((row.get("booking_snapshot") or {}).get("version") == festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION for row in npc_rows)
        assert all(row.get("calendar_conflict_checked") is True for row in npc_rows)
    audit = festival_booking_engine.audit_booking_calendar(editions)
    assert audit["ok"] is True
    assert audit["missing_snapshot_count"] == 0
    assert audit["same_week_conflicts"] == {}
    assert audit["annual_load_violations"] == {}


def test_existing_lineup_backfill_preserves_membership_and_order():
    brand = festival_identity.brand_by_id("coachella")
    original = {
        "headliner": [
            {"npc_id": "npc-a", "artist_name": "A", "order": 1, "slot": "headliner", "is_player": False},
            {"npc_id": "npc-b", "artist_name": "B", "order": 2, "slot": "headliner", "is_player": False},
        ]
    }
    state = festival_booking_engine.new_booking_state(2026)
    enriched = festival_booking_engine.enrich_existing_lineup(
        original,
        brand=brand,
        year=2026,
        event_week=15,
        npc_by_id={"npc-a": _npc("npc-a"), "npc-b": _npc("npc-b")},
        booking_state=state,
        edition_id="coachella-2026",
    )
    assert [row["artist_name"] for row in enriched["headliner"]] == ["A", "B"]
    assert [row["order"] for row in enriched["headliner"]] == [1, 2]
    assert all(row.get("booking_snapshot") for row in enriched["headliner"])


def test_events_player_calendar_and_cross_system_contract_are_integrated():
    events = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    messages = (ROOT / "backend/career_messages.py").read_text(encoding="utf-8")
    assert "_player_schedule_conflicts" in events
    assert "one_confirmed_live_booking_per_week" in events
    assert "player_calendar_conflict" in events
    assert "booking_integration" in events
    assert "events_system.accept_invite" in messages
    assert "next_route\"] = \"events\"" in messages


def test_streamify_home_is_consolidated_and_shared_cache_is_used():
    backend = (ROOT / "backend/streamify_router.py").read_text(encoding="utf-8")
    api = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    home = (ROOT / "frontend/app/social/streamify.tsx").read_text(encoding="utf-8")
    assert '@router.get("/world/home/{artist_id}")' in backend
    assert "_POPULAR_SONGS_CACHE" in backend
    assert "_STREAMIFY_HOME_CACHE" in backend
    assert "worldStreamifyHome" in api
    home_block = home.split("function HomeTab", 1)[1].split("const artist = state?.artist", 1)[0]
    assert "api.worldStreamifyHome(aid)" in home_block
    assert "Promise.allSettled" not in home_block


def test_residual_warning_sources_are_closed_without_visual_redesign():
    phone = (ROOT / "frontend/src/phone.tsx").read_text(encoding="utf-8")
    social = (ROOT / "frontend/app/(tabs)/social.tsx").read_text(encoding="utf-8")
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    billbowl = (ROOT / "frontend/app/social/billbowl.tsx").read_text(encoding="utf-8")
    assert "POINTER_EVENTS_NONE" not in phone
    assert "POINTER_EVENTS_BOX_NONE" not in social
    assert "crown-outline" not in detail
    assert "trophy-outline" in detail
    assert "ON THE RADAR" in billbowl
    assert "Billbowl" in billbowl


def test_versions_docs_and_qa_are_current():
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    backend_qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    visual_qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D2"' in backend_version
    assert 'APP_VERSION = "3.0D2"' in frontend_version
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 20)
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 20)
    assert "Festival Booking D2 — Core snapshots and calendar audit" in backend_qa
    assert "Streamify Home consolidated" in backend_qa
    assert '"[api slow]"' in visual_qa
    assert (ROOT / "docs/SPRINT_3_0D2_CORE_BOOKING_INTEGRATION_RESIDUAL_QA_CLOSURE.md").exists()
