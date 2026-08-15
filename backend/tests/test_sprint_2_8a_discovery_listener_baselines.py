from __future__ import annotations

import json
from pathlib import Path

import background_artists
import listener_baseline
import roster_loader
import streamify_world_v1
import world_engine
import world_bootstrap
from system_agents import listener_agent

ROOT = Path(__file__).resolve().parents[2]


def test_static_listener_snapshot_covers_exactly_the_main_roster() -> None:
    roster = roster_loader.get_artists()
    audit = listener_baseline.audit_baseline(roster)
    assert audit["ok"] is True
    assert audit["artist_count"] == 230
    assert audit["runtime_external_sync"] is False
    assert audit["policy"] == "frozen_static_no_runtime_sync"
    assert not audit["identity_mismatches"]
    assert not audit["missing_values"]


def test_snapshot_is_project_data_not_runtime_network_code() -> None:
    source = Path(listener_baseline.__file__).read_text(encoding="utf-8")
    assert "requests" not in source
    assert "httpx" not in source
    assert "aiohttp" not in source
    assert "open.spotify.com" not in source
    payload = json.loads((ROOT / "backend/data/npc_listener_baseline_v1.json").read_text(encoding="utf-8"))
    assert payload["update_rule"].startswith("Only an explicitly authored baseline V2")
    assert all(row["runtime_sync"] is False for row in payload["artists"])


def test_recognizable_static_baselines_are_frozen_in_builder() -> None:
    rihanna = world_engine._build_npc_from_roster("save-r", roster_loader.get_artist_by_id("npc_006"))
    taylor = world_engine._build_npc_from_roster("save-t", roster_loader.get_artist_by_id("npc_001"))
    assert rihanna["immutable_real_listener_base"] == 110_385_776
    assert rihanna["current_monthly_listeners"] == 110_385_776
    assert rihanna["earned_loyal_listeners"] == 0
    assert rihanna["temporary_release_audience"] == 0
    assert taylor["immutable_real_listener_base"] == 101_786_244
    assert rihanna["listener_baseline_policy"] == "frozen_static_no_runtime_sync"


def test_seventeen_identity_mapping_was_corrected_without_changing_artist_identity() -> None:
    seventeen = roster_loader.get_artist_by_id("npc_054")
    assert seventeen["display_name"] == "SEVENTEEN"
    assert seventeen["spotify_artist_id"] == "7nqOGRxlXj7N2JYbgNEjYH"
    assert listener_baseline.get_baseline("npc_054") == 4_891_575


def test_listener_agent_never_drops_below_immutable_plus_earned_floor() -> None:
    npc = {
        "id": "npc_006",
        "career_tier": "legend",
        "hype": 60,
        "followers": 110_000_000,
        "immutable_real_listener_base": 110_385_776,
        "earned_loyal_listeners": 4_000_000,
        "loyal_monthly_listeners": 114_385_776,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }
    out = listener_agent.evaluate_listener_dynamics(
        npc,
        weekly_streams=0,
        has_release_this_week=False,
        quality_hint={"avg_quality": 70},
        hype=45,
    )
    assert out["protected_listener_floor"] == 114_385_776
    assert out["current_monthly_listeners"] >= 114_385_776
    assert out["immutable_real_listener_base"] == 110_385_776
    assert out["earned_loyal_listeners"] == 4_000_000


def test_release_adds_temporary_and_bounded_permanent_listener_growth() -> None:
    npc = {
        "id": "npc_006",
        "career_tier": "legend",
        "hype": 88,
        "followers": 110_000_000,
        "immutable_real_listener_base": 110_385_776,
        "earned_loyal_listeners": 0,
        "loyal_monthly_listeners": 110_385_776,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }
    release = listener_agent.evaluate_listener_dynamics(
        npc,
        weekly_streams=50_000_000,
        has_release_this_week=True,
        quality_hint={"avg_quality": 92},
        hype=88,
    )
    assert release["temporary_release_audience"] > 0
    assert 0 < release["earned_loyal_listeners"] < release["temporary_release_audience"]
    assert release["current_monthly_listeners"] == (
        release["protected_listener_floor"] + release["temporary_release_audience"]
    )
    state = {**npc, **release}
    for _ in range(52):
        state = {
            **state,
            **listener_agent.evaluate_listener_dynamics(
                state,
                weekly_streams=0,
                has_release_this_week=False,
                quality_hint={"avg_quality": 92},
                hype=70,
            ),
        }
    assert state["temporary_release_audience"] < release["temporary_release_audience"]
    assert state["earned_loyal_listeners"] == release["earned_loyal_listeners"]
    assert state["current_monthly_listeners"] >= (
        110_385_776 + release["earned_loyal_listeners"]
    )


def test_top100_smoothing_cannot_erase_protected_listener_floor() -> None:
    assert streamify_world_v1.apply_top100_smoothing(
        20_000_000,
        10_000_000,
        "legend",
        protected_floor=114_000_000,
    ) == 114_000_000


def test_listener_floor_is_deterministic_and_never_materializes_releases() -> None:
    first = background_artists.top_global_barrier_rows("save-a")
    second = background_artists.top_global_barrier_rows("save-a")
    assert first == second
    assert len(first) == 920
    assert not hasattr(background_artists, "playlist_background_candidates")
    assert not hasattr(background_artists, "active_discovery_cohort")
    assert all(row["career_mode"] == "static_listener_floor" for row in first)


def test_bootstrap_and_readiness_versions_lock_listener_baselines() -> None:
    assert listener_baseline.LISTENER_BASELINE_VERSION in world_engine.WORLD_READINESS_VERSION
    assert listener_baseline.LISTENER_BASELINE_VERSION in world_bootstrap.WORLD_BOOTSTRAP_VERSION
    assert background_artists.DISCOVERY_RESERVOIR_VERSION in world_bootstrap.WORLD_BOOTSTRAP_VERSION
    assert world_bootstrap.WORLD_BOOTSTRAP_MODEL == "2.8A1-pre-game-world-bootstrap-v6"


def test_space_uses_global_rolling_body_memory() -> None:
    source = (ROOT / "backend/space_module.py").read_text(encoding="utf-8")
    assert "global_recent_memory" in source
    assert "Body uniqueness is global to the save/feed" in source
    assert ".limit(600).to_list(600)" in source


def test_version_and_documentation_mark_2_8a() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in backend_version
    assert 'APP_VERSION = "3.0C2"' in frontend_version
    assert (ROOT / "docs/STREAMIFY_DISCOVERY_RESERVOIR_IMMUTABLE_LISTENER_BASELINES_2_8A.md").exists()
