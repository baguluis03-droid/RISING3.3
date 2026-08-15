from __future__ import annotations

from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_web_negotiation_bypasses_stale_rnw_modal_host() -> None:
    screen = read("frontend/app/festival-contract.tsx")
    portal = read("frontend/components/festival/FestivalNegotiationPortal.web.tsx")
    assert 'position: "fixed"' in portal
    assert 'width: "100vw"' in portal
    assert 'height: "100dvh"' in portal
    assert '<FestivalNegotiationPortal>{sheet}</FestivalNegotiationPortal>' in screen
    assert '<Modal visible transparent' in screen


def test_stepper_is_plain_normal_flow() -> None:
    screen = read("frontend/app/festival-contract.tsx")
    block = screen[screen.index("progressTrack:"):screen.index("progressStepOn:")]
    assert 'style={s.progressCell}' in screen
    assert 'flex: 1' in block
    assert 'minWidth: 0' in block
    assert 'width: 36' in block
    assert 'height: 30' in block
    assert 'position: "absolute"' not in block
    assert 'transform' not in block
    assert 'zIndex' not in block
    assert 'overflow: "hidden"' not in block


def test_visual_qa_requires_same_axis_and_all_six_clicks() -> None:
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert 'same_axis' in qa
    assert 'max(y_centers) - min(y_centers) <= 1.0' in qa
    assert 'trial=True' in qa
    for label in ("Summary", "Money", "Show", "Logistics", "Rights", "Review"):
        assert f"Festival Negotiation {label}" in qa


def test_versions_and_documentation() -> None:
    assert 'APP_VERSION = "3.0F1.5.5"' in read("backend/app_version.py")
    assert 'APP_VERSION = "3.0F1.5.5"' in read("frontend/src/version.ts")
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/sprints/3.0F1.5.3/SPRINT_3_0F1_5_3.md").exists()
