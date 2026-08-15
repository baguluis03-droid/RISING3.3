from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_application_qa_follows_canonical_offer_group() -> None:
    qa = read("dev_tools/local_qa/scripts/local_backend_qa.py")
    assert 'after.get("offers") or []' in qa
    assert 'application_decision = (resolved or {}).get("application_status")' in qa
    assert 'application_decision in {"approved", "rejected"}' in qa
    assert '/detail/{candidate.get(\'id\')}' in qa


def test_runtime_persists_explicit_application_decision() -> None:
    system = read("backend/events_system.py")
    assert '"application_decision_week": week + 1' in system
    assert '"application_status": "pending"' in system
    assert '"application_status": "approved"' in system
    assert '"application_status": "rejected"' in system
    assert '"status": "offer_pending"' in system
    assert '"offers": offers' in system


def test_stepper_has_non_overlapping_fixed_hit_targets() -> None:
    screen = read("frontend/app/festival-contract.tsx")
    assert 'style={s.progressCell}' in screen
    assert 'flex: 1' in screen
    assert 'minWidth: 0' in screen
    assert 'width: 36' in screen
    assert 'position: "absolute"' not in screen[screen.index("progressTrack:"):screen.index("progressStepOn:")]
    assert '<View style={POINTER_EVENTS_NONE}>' in screen
    assert 'accessibilityLabel={`Abrir etapa ${index + 1}: ${item.title}`}' in screen


def test_visual_qa_checks_stepper_geometry_at_three_widths() -> None:
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert 'for viewport_width in (320, 390, 430)' in qa
    assert 'Festival negotiation stepper — 320/390/430px hit targets' in qa
    assert 'not row["overlaps"]' in qa
    assert 'position={"x": 18, "y": 15}' in qa
    for label in ("Summary", "Money", "Show", "Logistics", "Rights", "Review"):
        assert f"Festival Negotiation {label}" in qa


def test_shadow_props_are_isolated_to_platform_adapter() -> None:
    pattern = re.compile(r"\b(?:shadowColor|shadowOpacity|shadowRadius|shadowOffset|textShadowColor|textShadowRadius|textShadowOffset)\s*:")
    adapter = ROOT / "frontend/src/utils/platformStyles.ts"
    offenders = []
    for path in (ROOT / "frontend").rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or path == adapter or "node_modules" in path.parts:
            continue
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{line_no}")
    assert offenders == []


def test_navigation_pointer_patch_runs_in_all_local_entrypoints() -> None:
    patch = read("frontend/scripts/patch-react-navigation-web.js")
    assert "@react-navigation/elements/lib/module/ResourceSavingView.js" in patch
    assert "@react-navigation/bottom-tabs/lib/module/views/BottomTabBar.js" in patch
    assert "pointerEvents: visible ? 'auto' : 'none'" in patch
    assert "pointerEvents: isTabBarHidden ? 'none' : 'auto'" in patch
    package = read("frontend/package.json")
    assert "patch-metro-windows-config.js" in package
    assert "patch-react-navigation-web.js" in package
    assert "patch-react-navigation-web.js" in read("start_rising_local.bat")
    assert "patch-react-navigation-web.js" in read("QA_PRINCIPAL.bat")


def test_3_0f1_5_1_history_and_docs_are_preserved() -> None:
    assert (ROOT / "docs/sprints/3.0F1.5.1/SPRINT_3_0F1_5_1.md").exists()
    assert "3.0F1.5.1" in read("docs/project/VERSION_HISTORY.md")
