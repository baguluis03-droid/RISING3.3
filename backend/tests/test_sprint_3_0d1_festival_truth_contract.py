from __future__ import annotations

import json
from pathlib import Path

import festival_identity
import festival_truth_contract
from system_agents import events_agent

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def _catalog():
    return json.loads((BACKEND / "data/festival_brands_v1.json").read_text(encoding="utf-8"))


def _lineup():
    return {
        "headliner": [{"artist_type": "npc", "npc_id": "npc-a", "artist_name": "Artist A", "slot": "headliner"}],
        "subheadliner": [{"artist_type": "npc", "npc_id": "npc-b", "artist_name": "Artist B", "slot": "subheadliner"}],
        "featured": [{"artist_type": "npc", "npc_id": "npc-c", "artist_name": "Artist C", "slot": "featured"}],
        "discovery": [{"artist_type": "npc", "npc_id": "npc-d", "artist_name": "Artist D", "slot": "discovery"}],
    }


def test_all_festival_brands_have_backend_owned_truth_data():
    payload = _catalog()
    assert payload["truth_contract_version"] == festival_truth_contract.FESTIVAL_TRUTH_VERSION
    assert len(payload["brands"]) == 10
    for brand in payload["brands"]:
        assert brand["institutional_info"]["founded_year"] > 1900
        assert brand["institutional_info"]["climate"]["condition"].startswith("Média histórica")
        assert brand["institutional_history"]["moments"]
        assert len(brand["stages"]) >= 3
        assert (brand.get("audience_truth") or {}).get("projected_attendance")


def test_schedule_is_deterministic_persistable_and_complete():
    brand = festival_identity.brand_by_id("coachella")
    a = festival_truth_contract.build_schedule(brand, _lineup(), year=2026, event_week=15)
    b = festival_truth_contract.build_schedule(brand, _lineup(), year=2026, event_week=15)
    assert a == b
    assert a["version"] == festival_truth_contract.FESTIVAL_SCHEDULE_VERSION
    assert len(a["entries"]) == 4
    assert len({row["id"] for row in a["entries"]}) == 4
    assert all(row["stage_id"] and row["day_label"] and row["start_time"] for row in a["entries"])


def test_player_lineup_regenerates_schedule_with_player_entry():
    event = {
        "id": "evt-player-coachella-2026",
        "name": "Coachella",
        "event_week": 15,
        "market": "USA",
        "billing": "Main Stage",
        "festival": {"brand_id": "coachella", "display_name": "Coachella", "edition_year": 2026, "lineup": _lineup()},
        "lineup": _lineup(),
    }
    festival = festival_identity.add_player_to_lineup(event, {"id": "player", "stage_name": "Player", "home_market": "USA"})
    assert festival["schedule"]["version"] == festival_truth_contract.FESTIVAL_SCHEDULE_VERSION
    player = next(row for row in festival["schedule"]["entries"] if row["is_player"])
    assert player["artist_key"] == "player:player"
    assert player["stage_name"]


def test_adding_player_preserves_existing_artist_schedule_slots():
    brand = festival_identity.brand_by_id("coachella")
    lineup = _lineup()
    original = festival_truth_contract.build_schedule(brand, lineup, year=2026, event_week=15)
    event = {
        "id": "evt-player-coachella-2026", "name": "Coachella", "event_week": 15, "market": "USA", "billing": "Opening Slot",
        "festival": {"brand_id": "coachella", "display_name": "Coachella", "edition_year": 2026, "lineup": lineup, "schedule": original},
        "lineup": lineup, "schedule": original,
    }
    updated = festival_identity.add_player_to_lineup(event, {"id": "player", "stage_name": "Player", "home_market": "USA"})["schedule"]
    before = {row["artist_key"]: (row["day_index"], row["stage_id"], row["start_minutes"]) for row in original["entries"]}
    after = {row["artist_key"]: (row["day_index"], row["stage_id"], row["start_minutes"]) for row in updated["entries"]}
    assert all(after[key] == slot for key, slot in before.items())
    assert "player:player" in after


def test_reward_preview_uses_supported_outcome_fields_and_same_model():
    artist = {
        "id": "player", "home_market": "USA", "current_energy": 100,
        "reputation": 70, "hype": 60, "current_monthly_listeners": 3_000_000,
        "fans": 500_000, "weekly_streams": 1_000_000,
        "skills": {"performance": 80, "charisma": 75, "vocals": 70, "business": 40},
        "regional_popularity": {"USA": 70},
    }
    event = {
        "id": "evt-player-coachella-2026", "event_week": 15, "tier": 5, "market": "USA",
        "capacity": 125000, "guarantee": 220000, "energy_cost": 42, "billing": "Headliner",
    }
    preview = events_agent.build_reward_preview(artist, event, week=10)
    assert preview["supported_effects_only"] is True
    assert preview["outcome_model"] == events_agent.EVENTS_OUTCOME_MODEL
    assert [row["id"] for row in preview["tiers"]] == ["headliner", "main", "secondary", "emerging"]
    projection = preview["current_tier"]["projection"]
    for key in ("total_payout", "fans_gained", "temporary_listener_gain", "hype_gain", "reputation_gain", "market_popularity_gain", "energy_cost"):
        assert key in projection
    assert "vip" not in json.dumps(preview).lower()


def test_detail_read_model_exposes_single_truth_contract():
    text = (BACKEND / "events_system.py").read_text(encoding="utf-8")
    for key in ("festival_brand", "edition", "schedule", "player_booking", "reward_preview", "institutional_history", "edition_history", "player_festival_history"):
        assert f'"{key}"' in text
    assert "festival_truth_contract.FESTIVAL_TRUTH_VERSION" in text


def test_frontend_prefers_backend_truth_without_changing_visual_structure():
    text = (FRONTEND / "app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "persistedSchedule" in text
    assert "persistedScheduleFor" in text
    assert "institutionalInfo" in text
    assert "institutionalHistory" in text
    assert "editionHistory" in text
    assert "rewardPreview" in text
    assert "supported backend effects only" in text
    assert "NENHUMA EDIÇÃO CONCLUÍDA NESTE SAVE" in text
    for label in ("VISÃO GERAL", "LINE-UP", "INFORMAÇÕES", "HISTÓRICO", "RECOMPENSAS"):
        assert label in text
