from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_streamify_agent_files_and_docs_exist():
    assert (ROOT / "backend/system_agents/streamify_agent.py").exists()
    assert (ROOT / "docs/STREAMIFY_AGENT_V1.md").exists()
    assert "Streamify Agent" in read("docs/STREAMIFY_AGENT_V1.md")
    assert "streamify_agent.py" in read("backend/system_agents/README.md")


def test_versions_bumped_to_2_3_or_later():
    # This Sprint 2.3 regression test must remain valid for later roadmap
    # versions instead of failing every legitimate version bump.
    backend = read("backend/app_version.py")
    frontend = read("frontend/src/version.ts")
    package = read("frontend/package.json")
    assert any(f'APP_VERSION = "{v}' in backend for v in ("2.3", "2.4", "2.5", "2.6", "2.7", "2.8", "3.", "4."))
    assert any(f'APP_VERSION = "{v}' in frontend for v in ("2.3", "2.4", "2.5", "2.6", "2.7", "2.8", "3.", "4."))
    assert any(f'"version": "{v}' in package for v in ("2.3", "2.4", "2.5", "2.6", "2.7", "2.8", "3.", "4."))


def test_server_py_still_does_not_import_streamify_agent():
    server = read("backend/server.py")
    assert "streamify_agent" not in server


def test_qa_03_runs_backend_stress_mode():
    bat = read("QA_PRINCIPAL.bat")
    assert "--rotation --stress" in bat


def test_streamify_router_exposes_agent_fields():
    router = read("backend/streamify_router.py")
    for token in ("streamify_agent_version", "streamify_agent_decision", "platform_insights"):
        assert token in router
