from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import artist_reality_contract as reality
import billbowl_v1
import collab_economy_reality
import core_reality_engine as core
import festival_identity
import roster_loader
import streamify_playlist_impact
import world_engine
import world_engine_sim
from system_agents import billbowl_agent, listener_agent, npc_agent


ROOT = Path(__file__).resolve().parents[2]


def test_all_230_main_npcs_have_one_locked_base_tier() -> None:
    audit = npc_agent.audit_profiles(roster_loader.get_artists())
    assert audit["ok"] is True
    assert audit["artist_reality_contract_version"] == reality.ARTIST_REALITY_CONTRACT_VERSION
    assert audit["base_tier_counts"] == {
        "legend": 24,
        "superstar": 23,
        "established": 27,
        "big": 46,
        "mid": 68,
        "emerging": 42,
    }


def test_world_seed_persists_canonical_aliases_without_listener_classification() -> None:
    npcs = world_engine.build_world_npcs("qa-save", "__qa_player__")
    assert len(npcs) == 230
    assert Counter(row["base_tier"] for row in npcs) == Counter({
        "mid": 68, "big": 46, "emerging": 42,
        "established": 27, "legend": 24, "superstar": 23,
    })
    for npc in npcs:
        assert npc["base_tier_locked"] is True
        assert npc["career_tier"] == npc["base_tier"]
        assert npc["tier_weight"] == npc["base_tier_weight"]
    chappell = next(row for row in npcs if row["name"] == "Chappell Roan")
    assert chappell["base_tier"] == "emerging"
    assert chappell["current_monthly_listeners"] > 1_000_000


def test_base_tier_does_not_move_but_current_power_can_reach_headliner() -> None:
    npc = {
        "base_tier": "emerging",
        "base_tier_locked": True,
        "current_monthly_listeners": 120_000_000,
        "current_heat": 100,
        "popularity": 100,
        "listener_momentum": 100,
        "legacy_score_seed": 30,
        "home_market": "USA",
        "regional_popularity": {"USA": 100},
    }
    profile = core.get_npc_artist_reality_profile(npc, market="USA")
    assert profile["base_tier"] == "emerging"
    assert profile["commercial_power"]["tier"] == "headliner"


def test_negative_legacy_momentum_cannot_increase_current_power() -> None:
    base = {
        "base_tier": "mid",
        "current_monthly_listeners": 1_000_000,
        "current_heat": 50,
        "popularity": 50,
        "legacy_score_seed": 40,
    }
    cooling = reality.calculate_commercial_power({**base, "release_momentum": -0.5})
    neutral = reality.calculate_commercial_power({**base, "release_momentum": 0})
    assert cooling.momentum == 0
    assert cooling.score == neutral.score


def test_streamify_discovery_uses_soft_context_instead_of_tier_vetoes() -> None:
    fresh_finds = {"id": "ed-fresh-finds"}
    hot_emerging = {
        "base_tier": "emerging",
        "current_monthly_listeners": 120_000_000,
        "current_heat": 100,
        "popularity": 100,
        "listener_momentum": 100,
        "legacy_score_seed": 20,
    }
    assert streamify_playlist_impact._organic_candidate_allowed(
        fresh_finds, hot_emerging, is_player=False
    ) is True

    cold_emerging = {
        "base_tier": "emerging",
        "current_monthly_listeners": 20_000,
        "current_heat": 20,
        "popularity": 20,
        "listener_momentum": 0,
        "legacy_score_seed": 20,
    }
    assert streamify_playlist_impact._organic_candidate_allowed(
        fresh_finds, cold_emerging, is_player=False
    ) is True
    hot_context = streamify_playlist_impact._artist_editorial_context(
        "ed-fresh-finds", hot_emerging, is_player=False
    )
    cold_context = streamify_playlist_impact._artist_editorial_context(
        "ed-fresh-finds", cold_emerging, is_player=False
    )
    assert 0 < hot_context["multiplier"] < cold_context["multiplier"]
    assert hot_context["hard_blocked"] is False


def test_billbowl_and_roster_share_the_same_raw_compatibility_fallback() -> None:
    for raw in ("AAA+++", "AAA++", "AAA+", "AAA", "BBB+++", "BBB++", "BBB+"):
        assert billbowl_agent.normalize_tier(raw) == roster_loader.career_tier_for(raw)
        expected = reality.BASE_TIER_WEIGHTS[reality.normalize_base_tier(raw)]
        assert roster_loader.tier_weight_for(raw) == expected


def test_billbowl_preserves_only_the_labeled_pre_contract_bbb_discovery_case() -> None:
    old_row = {
        "career_tier": "big",
        "roster_tier": "BBB+",
        "movement": "up",
        "weekly_streams": 5_000,
    }
    allowed, reasons = billbowl_agent.rising_watch_eligibility(old_row)
    assert allowed is True
    assert "legacy_pre_contract_chart_row" in reasons

    new_row = {
        **old_row,
        "base_tier": "big",
        "artist_reality_contract_version": reality.ARTIST_REALITY_CONTRACT_VERSION,
    }
    allowed, reasons = billbowl_agent.rising_watch_eligibility(new_row)
    assert allowed is False
    assert reasons == ["already_established_tier"]


def test_collab_cannot_promote_npc_base_tier_from_dynamic_audience() -> None:
    hot_emerging = {
        "base_tier": "emerging",
        "base_tier_locked": True,
        "current_monthly_listeners": 120_000_000,
        "fans": 20_000_000,
        "legacy_score": 250,
        "catalog_strength": 100,
    }
    legacy = collab_economy_reality.calculate_legacy_status(hot_emerging)
    assert legacy.legacy_tier == "emerging"
    assert legacy.legacy_index == collab_economy_reality.LEGACY_INDEX["emerging"]


def test_listener_gains_can_cool_but_never_cross_real_baseline() -> None:
    npc = {
        "id": "npc-baseline",
        "base_tier": "legend",
        "career_tier": "legend",
        "immutable_real_listener_base": 100_000_000,
        "earned_loyal_listeners": 10_000_000,
        "loyal_monthly_listeners": 110_000_000,
        "current_monthly_listeners": 110_000_000,
        "listener_momentum": 0,
    }
    out = listener_agent.evaluate_listener_dynamics(
        npc,
        weekly_streams=0,
        has_release_this_week=False,
        is_player=False,
    )
    assert out["earned_listener_decay"] > 0
    assert 100_000_000 <= out["current_monthly_listeners"] < 110_000_000
    assert out["immutable_real_listener_base"] == 100_000_000


def test_player_can_earn_legend_and_never_fall_from_it() -> None:
    earned = {
        "id": "player",
        "fans": 12_000_000,
        "current_monthly_listeners": 65_000_000,
        "loyal_monthly_listeners": 15_000_000,
        "weekly_streams": 12_000_000,
        "total_streams": 3_500_000_000,
        "fame": 98,
        "reputation": 95,
        "week": 650,
        "legacy_score": 92,
        "major_awards": 5,
        "number_one_hits": 14,
        "regional_popularity": {
            "USA": 92, "Brazil": 88, "UK": 86, "Europe": 84,
            "Latin America": 82, "Canada": 78,
        },
    }
    assert core.calculate_artist_stage(earned)[0] == core.ArtistStage.LEGEND
    cold_legend = {
        "id": "player",
        "core_reality_stage": "legend",
        "fans": 0,
        "current_monthly_listeners": 0,
        "fame": 0,
        "reputation": 0,
    }
    assert core.calculate_artist_stage(cold_legend)[0] == core.ArtistStage.LEGEND


def test_player_stage_is_initialized_and_legend_lock_is_persisted() -> None:
    create_source = (ROOT / "backend/game_core_router.py").read_text(encoding="utf-8")
    loop_source = (ROOT / "backend/game_loop_router.py").read_text(encoding="utf-8")
    assert '"core_reality_stage": "unknown"' in create_source
    assert '"core_legend_locked": False' in create_source
    assert 'update["core_legend_locked"] = True' in loop_source


def test_billbowl_player_rows_consume_the_core_stage() -> None:
    fields = billbowl_v1._player_reality_fields({
        "id": "player",
        "core_reality_stage": "legend",
        "core_legend_locked": True,
        "career_tier": "emerging",
    })
    assert fields["career_tier"] == "legend"
    assert fields["player_stage"] == "legend"
    assert fields["core_reality_version"] == core.CORE_REALITY_VERSION


def test_billbowl_never_applies_npc_legacy_compatibility_to_the_player() -> None:
    allowed, reasons = billbowl_agent.rising_watch_eligibility({
        "is_player": True,
        "career_tier": "unknown",
        "roster_tier": "BBB+",
        "legacy_score": 100,
        "weekly_streams": 5_000,
        "movement": "up",
    })
    assert allowed is True
    assert "legacy_pre_contract_chart_row" not in reasons
    assert "historical_legacy_not_discovery" not in reasons


def test_forced_activity_year_cannot_be_empty() -> None:
    npc = next(
        row for row in world_engine.build_world_npcs("qa-save", "__qa_player__")
        if row["name"] == "Rihanna"
    )
    plan = world_engine_sim.generate_annual_plan(npc, 3, force_active=True)
    assert plan["activity_guard_forced"] is True
    assert plan["hiatus"] is False
    assert plan["weeks"]


def test_new_festival_lineups_use_canonical_metadata_and_no_background_artist() -> None:
    brand = festival_identity.brand_by_id("coachella")
    lineup = festival_identity.build_lineup(brand, year=2026)
    entries = [entry for rows in lineup.values() for entry in rows]
    assert entries
    assert all(entry["artist_reality_contract_version"] == reality.ARTIST_REALITY_CONTRACT_VERSION for entry in entries)
    assert all(not entry.get("is_background_artist") for entry in entries)
    assert all(entry.get("base_tier") in reality.BASE_TIERS for entry in entries)
    assert all(entry.get("commercial_tier") in reality.COMMERCIAL_TIERS for entry in entries)
    assert all(entry["base_tier"] in {"emerging", "mid"} for entry in lineup["discovery"])


def test_version_surfaces_are_aligned_and_festival_frontend_was_not_changed() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D1.3"' in backend_version
    assert 'APP_VERSION = "3.0D1.3"' in frontend_version
    assert str(app_json["expo"]["version"]).startswith("3.0.")
    assert str(package["version"]).startswith("3.0.")
    assert (ROOT / "frontend/app/festival-detail.tsx").exists()


def test_unreachable_random_npc_factory_was_removed() -> None:
    source = (ROOT / "backend/world_engine.py").read_text(encoding="utf-8")
    for dead_symbol in (
        "REAL_ARTISTS_ROSTER", "FICTIONAL_FIRSTNAMES", "FICTIONAL_LASTNAMES",
        "FICTIONAL_MONIKERS", "def _build_npc(", "def _sample_fictional_name(",
    ):
        assert dead_symbol not in source
