from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_current_version_is_at_least_2_1g_contract_era():
    # This regression test belongs to Sprint 2.1G, but later sprints should
    # not fail just because app metadata moved forward.
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    assert "APP_VERSION" in backend_version
    assert "APP_VERSION" in frontend_version
    assert "2.1G" in read("docs/VERSION_HISTORY.md")


def test_system_agents_contract_files_exist():
    assert (ROOT / "backend/system_agents/__init__.py").exists()
    contract = read("backend/system_agents/agent_contract.py")
    for token in [
        "CONTRACT_VERSION = \"2.1G-agent-contract\"",
        "class AgentAuthority",
        "class AgentInputContext",
        "class AgentDebugTrace",
        "class AgentDecision",
        "def build_agent_decision",
        "def validate_agent_decision",
    ]:
        assert token in contract


def test_agent_docs_define_core_agent_llm_boundaries():
    doc = read("docs/AGENT_CONTRACT_FOUNDATION.md")
    for token in [
        "Core Reality Engine",
        "System Agent",
        "Router/API",
        "Optional LLM",
        "Core decides what is true.",
        "Agent decides what happened.",
        "LLM writes the natural text.",
        "backend/system_agents/agent_contract.py",
    ]:
        assert token in doc
    assert "LLM must never become authority" in doc


def test_world_brain_doc_mentions_2_1g_contract():
    doc = read("docs/WORLD_BRAIN_ARCHITECTURE.md")
    assert "Sprint 2.1G agent contract" in doc
    assert "AgentInputContext" in doc
    assert "AgentDecision" in doc
    assert "AgentAuthority" in doc


def test_integration_checklist_has_2_1g_addendum():
    checklist = read("docs/SPRINT_2_1F_CORE_AI_INTEGRATION_CHECKLIST.md")
    assert "Sprint 2.1G addendum" in checklist
    assert "Does the agent receive a Core snapshot" in checklist
    assert "avoid online LLM calls inside balance logic" in checklist


def test_server_py_not_used_for_agent_contract():
    server = read("backend/server.py")
    assert "AgentInputContext" not in server
    assert "AgentDecision" not in server
    assert "system_agents" not in server


def test_version_history_has_2_1g_at_top():
    history = read("docs/VERSION_HISTORY.md")
    assert history.count("# Rising Star: Music Mogul — Version History") == 1
    assert "## v2.1G" in history
    assert "Kept `server.py` untouched." in history.split("## v2.1F", 1)[0]
