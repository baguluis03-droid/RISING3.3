from __future__ import annotations

import json
from pathlib import Path

import roster_loader
import world_engine
import world_engine_sim
from system_agents import npc_agent

ROOT = Path(__file__).resolve().parents[2]


def test_profile_snapshot_covers_full_real_roster() -> None:
    audit = npc_agent.audit_profiles(roster_loader.get_artists())
    assert audit["ok"] is True
    assert audit["roster_count"] == 230
    assert audit["profile_count"] == 230
    assert audit["identity_policy"] == "preserve_real_artist_names_and_existing_profile_images"
    assert len(audit["archetype_counts"]) >= 10
    assert len(audit["release_behavior_counts"]) >= 6


def test_real_names_and_existing_images_are_preserved() -> None:
    roster = roster_loader.get_artists()
    assert all(row.get("display_name") for row in roster)
    assert all(row.get("avatar_external_url") or row.get("avatar_asset") for row in roster)
    assert all(npc_agent.get_profile(npc_id=row["id"])["display_name"] == row["display_name"] for row in roster)


def test_legacy_and_current_heat_are_separate_for_recognizable_cases() -> None:
    rihanna = npc_agent.get_profile(display_name="Rihanna")
    mariah = npc_agent.get_profile(display_name="Mariah Carey")
    sabrina = npc_agent.get_profile(display_name="Sabrina Carpenter")
    kendrick = npc_agent.get_profile(display_name="Kendrick Lamar")
    assert rihanna["legacy_score_seed"] >= 95
    assert rihanna["legacy_floor"] >= 75
    assert mariah["legacy_score_seed"] >= 95
    assert mariah["legacy_floor"] >= 75
    assert mariah["current_heat_seed"] < mariah["legacy_floor"]
    assert sabrina["current_heat_seed"] > sabrina["legacy_floor"]
    assert kendrick["primary_archetype"] == "prestige_album_artist"
    assert kendrick["release_behavior"] == "experimental_artist"


def test_release_archetypes_correct_old_generic_misclassifications() -> None:
    assert npc_agent.get_profile(display_name="Morgan Wallen")["release_behavior"] == "album_focused"
    assert npc_agent.get_profile(display_name="Future")["release_behavior"] == "rapper_mixtape_mode"
    assert npc_agent.get_profile(display_name="Metro Boomin")["primary_archetype"] == "producer_hitmaker"
    assert npc_agent.get_profile(display_name="Stray Kids")["release_behavior"] == "kpop_campaign"
    assert npc_agent.get_profile(display_name="Mariah Carey")["release_behavior"] == "comeback_artist"


def test_world_builder_applies_profile_without_renaming_or_replacing_avatar() -> None:
    roster_artist = roster_loader.get_artist_by_id("npc_006")
    npc = world_engine._build_npc_from_roster("save-x", roster_artist)
    assert npc["name"] == "Rihanna"
    assert npc["avatar_external_url"] == roster_artist["avatar_external_url"]
    assert npc["npc_agent_version"] == npc_agent.NPC_AGENT_VERSION
    assert npc["legacy_score"] >= npc["legacy_floor"]
    assert 0 <= npc["current_heat"] <= 100
    assert npc["release_behavior"] == "comeback_artist"


def test_profile_aware_annual_plan_preserves_npc_album_cap() -> None:
    for name in ("Rihanna", "Future", "Stray Kids", "Anitta", "Kendrick Lamar"):
        roster_artist = next(row for row in roster_loader.get_artists() if row["display_name"] == name)
        npc = world_engine._build_npc_from_roster("save-y", roster_artist)
        for year in range(1, 8):
            plan = world_engine_sim.generate_annual_plan(npc, year, force_active=True)
            albums = sum(1 for kinds in plan["weeks"].values() for kind in kinds if kind == "album")
            assert albums <= 3
            assert plan["behavior"] == npc["release_behavior"]


def test_current_heat_moves_without_collapsing_legacy() -> None:
    profile = npc_agent.get_profile(display_name="Mariah Carey")
    artist = {"id": "npc_171", "name": "Mariah Carey", "hype": 35, "current_heat": 45, "legacy_score": 96}
    heat = npc_agent.compute_current_heat(artist, hype=38, weekly_streams=5000, listener_momentum=-0.2, has_release=False)
    state = npc_agent.interpret_career_state(artist, current_heat=heat, previous_heat=45)
    assert 0 <= heat <= 100
    assert artist["legacy_score"] == 96
    assert state in npc_agent.VALID_CAREER_STATES
    assert profile["legacy_score_seed"] >= 95
    assert profile["legacy_floor"] >= 75


def test_collab_profile_modifiers_are_explainable() -> None:
    selective = npc_agent.collaboration_score_modifier({"id": "npc_005", "name": "Beyoncé", "career_state": "quiet_period"})
    open_artist = npc_agent.collaboration_score_modifier({"id": "npc_003", "name": "Drake", "career_state": "active_era"})
    assert selective["score_delta"] < open_artist["score_delta"]
    assert selective["npc_collab_model"] == npc_agent.NPC_COLLAB_MODEL
    assert open_artist["npc_collab_model"] == npc_agent.NPC_COLLAB_MODEL


def test_version_and_docs_mark_2_8() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in backend_version
    assert 'APP_VERSION = "3.0C2"' in frontend_version
    assert "Sprint 3.0" in backend_version
    assert (ROOT / "docs/NPC_WORLD_IDENTITY_BEHAVIOR_AGENT_2_8.md").exists()
    assert (ROOT / "docs/SPRINT_3_0_EVENTS_FESTIVAL_FOUNDATION.md").exists()


def test_world_bootstrap_and_readiness_include_behavior_profile_version() -> None:
    import world_bootstrap
    assert npc_agent.NPC_BEHAVIOR_PROFILE_VERSION in world_bootstrap.WORLD_BOOTSTRAP_VERSION
    assert npc_agent.NPC_BEHAVIOR_PROFILE_VERSION in world_engine.WORLD_READINESS_VERSION


def test_legacy_calibration_does_not_rank_recent_breakouts_above_icons() -> None:
    taylor = npc_agent.get_profile(display_name="Taylor Swift")
    dua = npc_agent.get_profile(display_name="Dua Lipa")
    sabrina = npc_agent.get_profile(display_name="Sabrina Carpenter")
    chappell = npc_agent.get_profile(display_name="Chappell Roan")
    assert taylor["legacy_score_seed"] > dua["legacy_score_seed"]
    assert dua["legacy_score_seed"] > sabrina["legacy_score_seed"]
    assert sabrina["legacy_score_seed"] > chappell["legacy_score_seed"]
    assert sabrina["current_heat_seed"] > sabrina["legacy_score_seed"]


def test_official_space_posting_reflects_artist_cadence_deterministically() -> None:
    reserved = {"id": "npc_006", "name": "Rihanna", "career_state": "comeback_window"}
    active = {"id": "npc_035", "name": "Cardi B", "career_state": "active_era"}
    reserved_probability = npc_agent.official_space_post_probability(
        reserved, event_kind="chart_climb", importance=3
    )
    active_probability = npc_agent.official_space_post_probability(
        active, event_kind="chart_climb", importance=3
    )
    assert active_probability > reserved_probability
    # Own releases are always announced by the official account, even for a
    # selective artist; secondary chart chatter remains profile-dependent.
    assert npc_agent.official_space_post_probability(
        reserved, event_kind="npc_release_album", importance=4
    ) == 1.0
    first = npc_agent.should_use_official_space_account(
        active,
        event_kind="chart_climb",
        event_fingerprint="stable-event",
        importance=3,
    )
    second = npc_agent.should_use_official_space_account(
        active,
        event_kind="chart_climb",
        event_fingerprint="stable-event",
        importance=3,
    )
    assert first is second
