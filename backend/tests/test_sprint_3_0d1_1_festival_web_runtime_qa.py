from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"
QA = ROOT / "dev_tools" / "local_qa" / "scripts"


def test_festival_detail_does_not_use_native_only_asset_resolution():
    source = (FRONTEND / "app" / "festival-detail.tsx").read_text(encoding="utf-8")
    assert "Image.resolveAssetSource" not in source
    assert 'brandId === "coachella" ? 3 / 2 : 1154 / 572' in source
    assert 'testID="festival-detail-ready"' in source


def test_all_premium_festival_tabs_have_stable_qa_ids():
    source = (FRONTEND / "app" / "festival-detail.tsx").read_text(encoding="utf-8")
    assert 'testID={`festival-tab-${tab.id}`}' in source
    for tab in ("overview", "lineup", "info", "history", "rewards"):
        assert f"festival-tab-content-{tab}" in source


def test_visual_qa_targets_current_premium_festival_ui():
    source = (QA / "local_visual_qa.py").read_text(encoding="utf-8")
    assert "events-tab-applications" not in source
    assert "events-tab-schedule" not in source
    assert "events-tab-history" not in source
    for tab in ("lineup", "info", "history", "rewards", "overview"):
        assert f"festival-tab-{tab}" in source
    assert "Festival detail visual world" in source


def test_backend_qa_verifies_recap_on_official_festival_profile():
    source = (QA / "local_backend_qa.py").read_text(encoding="utf-8")
    assert "festival_profile_id" in source
    assert 'profile/{festival_profile_id}' in source
    assert 'recap_key = f"{accepted_event.get(\'id\')}:recap"' in source


def test_patch_version_metadata():
    source = (BACKEND / "app_version.py").read_text(encoding="utf-8")
    # Historical regression: the runtime must remain on the 3.0D1 patch line
    # after later QA-closure patches.
    assert 'APP_VERSION = "3.0D1.' in source
    assert "APP_BUILD_LABEL" in source
