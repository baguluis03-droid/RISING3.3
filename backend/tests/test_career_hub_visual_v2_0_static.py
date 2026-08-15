from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAREER = ROOT / "frontend" / "app" / "(tabs)" / "career.tsx"
APP_VERSION = ROOT / "backend" / "app_version.py"


def _career_text() -> str:
    return CAREER.read_text(encoding="utf-8")


def test_v2_0_version_metadata():
    text = APP_VERSION.read_text(encoding="utf-8")
    # Career Hub remains required after later roadmap version bumps.
    assert 'APP_VERSION = "2.' in text or 'APP_VERSION = "3.' in text or 'APP_VERSION = "4.' in text
    assert "APP_BUILD_LABEL" in text


def test_career_has_card_based_hub_sections():
    text = _career_text()
    assert "CAREER HUB" in text
    assert "OverviewPanel" in text
    assert "OpportunitiesPanel" in text
    assert "SkillsPanel" in text
    assert "MarketsPanel" in text
    assert "ProgressPanel" in text
    for tab in ["Visão", "Oportunidades", "Skills", "Mercados", "Progresso"]:
        assert tab in text


def test_skills_training_lives_inside_skills_panel():
    text = _career_text()
    assert "Skills & Training" in text
    assert "Treino de Skills" in text
    assert "skill-train-${opt.id}" in text
    assert "api.skillsTrain" in text
    assert "career-panel-skills" in text


def test_public_career_press_agent_integration_exists():
    text = _career_text()
    assert "Public Career" in text
    assert "Press & Media" in text
    assert "PRESS AGENT · 2.7" in text
    assert "Press Calendar & Media" in text
    assert "career-open-public-career" in text
    # Later sprints preserve the public-career entry while exposing the real Press Agent.
    assert "api.pressAccept" in text
    assert "api.pressDecline" in text


def test_career_keeps_work_and_blocks_future_systems_as_placeholders():
    text = _career_text()
    assert 'router.push("/work")' in text
    for future in ["Events", "Label", "Tour", "Manager"]:
        assert future in text
    # Charts must not come back to Career.
    forbidden = ["Hot 100", "Global Albums 200", "Artist 100", "chart position"]
    for item in forbidden:
        assert item not in text
