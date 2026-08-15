from __future__ import annotations

import json
from pathlib import Path

import festival_identity
import festival_truth_contract
from system_agents import events_agent

ROOT = Path(__file__).resolve().parents[2]


def _brands():
    return json.loads((ROOT / "backend" / "data" / "festival_brands_v1.json").read_text(encoding="utf-8"))["brands"]


def _catalog():
    return json.loads((ROOT / "backend" / "data" / "events_catalog_v1.json").read_text(encoding="utf-8"))["templates"]


def test_monumentum_is_canonical_quadrennial_brand_not_regular_template():
    brand = next(row for row in _brands() if row["id"] == "monument-music-festival")
    assert brand["special_event_type"] == "monumentum"
    assert brand["canonical_event"] is True
    assert brand["cadence_years"] == 4
    assert brand["planning_years"] == 3
    assert brand["invite_only"] is True
    assert brand["accepts_applications"] is False
    assert all(row["id"] != "monument-music-festival" for row in _catalog())


def test_monumentum_roster_budget_is_safe_for_230_npcs():
    brand = next(row for row in _brands() if row["id"] == "monument-music-festival")
    normal = festival_identity.materialize_brand_for_year(brand, 2028)
    awards = festival_identity.materialize_brand_for_year(brand, 2032)
    assert normal["lineup_size_target"] == 24
    assert normal["duration_days"] == 5
    assert normal["awards_edition"] is False
    assert awards["lineup_size_target"] == 12
    assert awards["duration_days"] == 3
    assert awards["awards_edition"] is True
    assert normal["lineup_size_target"] <= 25
    assert awards["lineup_size_target"] <= 15


def test_monumentum_host_rotates_and_cadence_skips_non_edition_years():
    brand = next(row for row in _brands() if row["id"] == "monument-music-festival")
    first = festival_identity.materialize_brand_for_year(brand, 2028)
    second = festival_identity.materialize_brand_for_year(brand, 2032)
    assert first["host"]["country"] != second["host"]["country"]
    year, _ = festival_identity._event_week_for_brand(brand, current_week=1)
    assert year == 2028


def test_vanguard_slot_is_schedulable_only_in_awards_edition():
    brand = next(row for row in _brands() if row["id"] == "monument-music-festival")
    awards = festival_identity.materialize_brand_for_year(brand, 2032)
    lineup = {
        "vanguard": [{"npc_id": "v1", "artist_name": "Vanguard", "slot": "vanguard"}],
        "headliner": [{"npc_id": "h1", "artist_name": "H1", "slot": "headliner"}, {"npc_id": "h2", "artist_name": "H2", "slot": "headliner"}],
    }
    schedule = festival_truth_contract.build_schedule(awards, lineup, year=2032, event_week=320)
    assert schedule["integrity"]["ok"] is True
    assert any(row["slot"] == "vanguard" and row["duration_minutes"] == 70 for row in schedule["entries"])


def test_monumentum_never_accepts_self_application_but_exceptional_artist_can_be_invited():
    brand = next(row for row in _brands() if row["id"] == "monument-music-festival")
    edition = festival_identity.materialize_brand_for_year(brand, 2028)
    event = {
        "id": "evt-monumentum-2028", "event_type": "festival", "tier": 5,
        "market": edition["market"], "min_stage_index": 4, "application_threshold": 100,
        "invite_threshold": 86, "accepts_applications": False, "invite_only": True,
        "special_event_type": "monumentum", "festival": {"brand_id": brand["id"], "special_event_type": "monumentum"},
    }
    artist = {
        "id": "player", "career_stage": "Superstar", "home_market": edition["market"],
        "fame": 100, "reputation": 100, "hype": 100, "legacy_score": 100,
        "monthly_listeners": 100_000_000,
        "skills": {"performance": 100, "charisma": 100, "vocals": 100, "business": 100},
        "regional_popularity": {edition["market"]: 100},
    }
    result = events_agent.evaluate_opportunity(artist, event, week=1, core_snapshot={"stage": "Superstar"})
    assert result["can_apply"] is False
    assert result["is_monumentum"] is True
    assert result["monumentum_score"] is not None
    assert result["invited"] is True
