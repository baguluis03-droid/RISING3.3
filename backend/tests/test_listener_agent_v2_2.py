from system_agents.listener_agent import evaluate_listener_dynamics, LISTENER_AGENT_VERSION
import streamify_world_v1 as sw


def test_listener_agent_player_zero_has_no_artificial_floor():
    artist = {
        "id": "player-zero",
        "core_reality_stage": "local",
        "hype": 0,
        "followers": 0,
        "monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }
    out = evaluate_listener_dynamics(
        artist,
        weekly_streams=0,
        has_release_this_week=False,
        quality_hint={"avg_quality": 20},
        hype=0,
        is_player=True,
    )
    assert out["monthly_listeners"] == 0
    assert out["loyal_monthly_listeners"] == 0
    assert out["listener_agent_version"] == LISTENER_AGENT_VERSION
    assert out["listener_agent_decision"]["agent_name"] == "listener_agent"
    assert out["listener_agent_decision"]["debug"]["authority"] == "core_derived"
    assert out["listener_agent_warnings"] == []


def test_listener_agent_converts_real_release_signal_without_hit_explosion():
    artist = {
        "id": "small-player",
        "core_reality_stage": "local",
        "hype": 5,
        "followers": 25,
        "monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }
    out = evaluate_listener_dynamics(
        artist,
        weekly_streams=120,
        has_release_this_week=True,
        quality_hint={"avg_quality": 76},
        hype=5,
        replay_value=1.2,
        followers=25,
        is_player=True,
    )
    assert 0 < out["current_monthly_listeners"] < 150
    assert out["temporary_release_audience"] >= out["loyal_monthly_listeners"]
    assert out["listener_momentum"] > 0
    assert "new_temp_from_release" in out["listener_agent_metrics"]


def test_streamify_legacy_listener_function_delegates_to_agent():
    artist = {"id": "delegated", "core_reality_stage": "local", "hype": 5}
    out = sw.apply_listener_realism(
        artist,
        weekly_streams=12,
        has_release_this_week=True,
        quality_hint={"avg_quality": 45},
        hype=5,
        is_player=True,
    )
    assert out["listener_agent_version"] == LISTENER_AGENT_VERSION
    assert out["listener_agent_decision"]["decision_type"] == "monthly_listener_update"
    assert "monthly_listeners" in out
