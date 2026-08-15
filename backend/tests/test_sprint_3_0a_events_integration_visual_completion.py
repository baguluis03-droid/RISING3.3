from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
QA = ROOT / "dev_tools/local_qa/scripts"


def test_version_and_documentation_are_3_0a():
    assert 'APP_VERSION = "3.0C2"' in (BACKEND / "app_version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in (FRONTEND / "src/version.ts").read_text(encoding="utf-8")
    history = (ROOT / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert history.startswith("# Rising Star: Music Mogul — Version History")
    assert "## 3.0A" in history
    assert (ROOT / "docs/SPRINT_3_0A_EVENTS_INTEGRATION_VISUAL_COMPLETION.md").exists()


def test_events_route_has_loading_error_and_ready_contracts():
    events = (FRONTEND / "app/events.tsx").read_text(encoding="utf-8")
    assert 'testID="events-screen-loading"' in events
    assert 'testID="events-screen-error"' in events
    assert 'testID="festival-catalog-ready"' in events
    assert 'testID="events-retry"' in events
    assert "Montando seu circuito ao vivo" in events


def test_visual_qa_requires_events_ready_marker_and_rejects_loading_only():
    qa = (QA / "local_visual_qa.py").read_text(encoding="utf-8")
    assert '"Events": "festival-catalog-ready"' in qa
    assert "ready_testid" in qa
    assert "loading_only" in qa
    assert "Montando seu circuito ao vivo" in qa
    assert "VER DETALHES" in qa


def test_streamify_search_uses_explicit_tree_and_ready_marker():
    streamify = (FRONTEND / "app/social/streamify.tsx").read_text(encoding="utf-8")
    block = streamify.split("function SearchTab", 1)[1].split("// PROMOTE TAB", 1)[0]
    assert 'testID="streamify-search-ready"' in block
    assert "function SearchSafeView" not in streamify
    assert "normalizeViewChildren" not in streamify
    assert "<SearchSectionTitle>" in block
    assert "<SearchArtwork" in block


def test_backend_qa_covers_complete_events_lifecycle():
    qa = (QA / "local_backend_qa.py").read_text(encoding="utf-8")
    for marker in (
        "_seed_high_demand_event_artist",
        "application decision next week",
        "organic invitations",
        "invitations in Messages",
        "invite accept/decline",
        "completed performance consequences",
        "completion notification",
        "festival recap on Space",
    ):
        assert marker in qa
    assert "3.0A end-to-end Events" in qa


def test_events_system_integration_version_bumped_without_manager_activation():
    system = (BACKEND / "events_system.py").read_text(encoding="utf-8")
    agent = (BACKEND / "system_agents/events_agent.py").read_text(encoding="utf-8")
    assert 'EVENTS_SYSTEM_VERSION = "3.0D3-festival-performance-annual-lifecycle-v1"' in system
    assert '3.0B-festival-identity-lineup-media-v1' in (Path('docs/VERSION_HISTORY.md').read_text(encoding='utf-8'))
    assert 'EVENTS_AGENT_VERSION = "3.0D3-events-festival-agent-v2"' in agent
    assert '"manager_pitch_enabled": False' in agent
