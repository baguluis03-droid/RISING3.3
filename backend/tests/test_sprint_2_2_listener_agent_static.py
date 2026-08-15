from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_version_history_keeps_2_2_listener_agent_entry():
    # Later sprints may bump app metadata, but the Listener Agent sprint entry
    # must remain documented and the current app metadata must still exist.
    assert 'Sprint 2.2: Monthly Listener Dynamics / Listener Agent V1' in read("docs/VERSION_HISTORY.md")
    assert 'APP_VERSION = ' in read("backend/app_version.py")
    assert 'export const APP_VERSION' in read("frontend/src/version.ts")
    assert '"version": ' in read("frontend/package.json")


def test_listener_agent_exists_and_uses_contract():
    agent = read("backend/system_agents/listener_agent.py")
    assert "LISTENER_AGENT_VERSION" in agent
    assert "evaluate_listener_dynamics" in agent
    assert "AgentInputContext" in agent
    assert "build_agent_decision" in agent
    assert "validate_agent_decision" in agent
    assert "never calls online/LLM" in agent


def test_streamify_world_delegates_monthly_listener_logic():
    world = read("backend/streamify_world_v1.py")
    assert "from system_agents import listener_agent" in world
    assert "listener_agent.evaluate_listener_dynamics" in world
    assert "listener_agent_*" in world


def test_for_artists_exposes_audience_breakdown():
    router = read("backend/streamify_router.py")
    assert "audience_breakdown" in router
    assert "audience_insights" in router
    assert "listener_agent_version" in router


def test_server_py_not_used_for_listener_agent():
    server = read("backend/server.py")
    assert "listener_agent" not in server
    assert "evaluate_listener_dynamics" not in server
