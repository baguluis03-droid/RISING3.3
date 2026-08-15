from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_local_starter_env_defaults_are_safe():
    bat = read("start_rising_local.bat")
    marker = r'if not exist "%BACKEND%\.env"'
    assert marker in bat
    creation_block = bat.split(marker, 1)[1].split("REM 2)", 1)[0]
    assert "BILLBOWL_ENABLE_DEV_TOOLS=false" in creation_block
    assert "RISING_TEST_HOOKS=0" in creation_block
    assert "BILLBOWL_ENABLE_DEV_TOOLS=true" not in creation_block


def test_env_examples_document_safe_defaults_and_optional_llm():
    backend_env = read("backend/.env.example")
    assert "BILLBOWL_ENABLE_DEV_TOOLS=false" in backend_env
    assert "RISING_TEST_HOOKS=0" in backend_env
    assert "Optional online LLM" in backend_env
    assert "EXPO_PUBLIC_BACKEND_URL" in read("frontend/.env.example")


def test_career_stage_uses_core_and_player_zero_is_not_emerging_default():
    career = read("frontend/app/(tabs)/career.tsx")
    assert "truth?.career?.diagnosis" in career
    assert "summary?.career_stage_hint" in career
    assert "Leitura canônica indisponível." in career
    assert "frontend não calcula elegibilidade" in career
    assert "if (listeners <= 0" not in career


def test_world_brain_architecture_doc_exists():
    doc = read("docs/WORLD_BRAIN_ARCHITECTURE.md")
    assert "Core Reality Engine = central truth" in doc
    assert "Optional LLM" in doc
    assert "Touch Streamify -> improve Streamify Agent" in doc
    assert "backend/server.py" in doc


def test_version_metadata_still_exists_after_2_1f():
    assert 'APP_VERSION = ' in read("backend/app_version.py")
    assert 'APP_VERSION' in read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    lock = json.loads(read("frontend/package-lock.json"))
    assert package["version"]
    assert lock["version"]
    assert lock["packages"][""]["version"] == lock["version"]


def test_pytest_markers_documented():
    pytest_ini = read("pytest.ini")
    for marker in ["unit", "static", "local_http", "integration", "preview", "requires_mongo", "visual"]:
        assert marker in pytest_ini


def test_version_history_has_single_top_level_title():
    history = read("docs/VERSION_HISTORY.md")
    assert history.count("# Rising Star: Music Mogul — Version History") == 1
    assert "# Version History" not in history
    assert "## v2.1F" in history
    assert "\n# " not in history
