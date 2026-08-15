from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_web_portal_host_is_backdrop_and_sheet_is_direct_interactive_child() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    portal = read("frontend/components/festival/FestivalNegotiationPortal.web.tsx")
    assert '<FestivalNegotiationPortal>{sheet}</FestivalNegotiationPortal>' in contract
    assert 'testID="festival-negotiation-sheet"' in contract
    assert 'testID="festival-negotiation-overlay" style={[s.negBackdrop' not in contract
    assert 'background: "rgba(0, 0, 0, 0.72)"' in portal
    assert 'padding: "8px"' in portal
    assert 'overflow: "hidden"' in portal
    assert 'pointerEvents: "auto"' in portal
    assert 'touchAction: "none"' in portal


def test_stepper_and_body_are_bounded_above_scroll_content() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    assert 'style={[s.progressTrack, WEB_INTERACTIVE_LAYER]}' in contract
    assert 'style={[s.progressStep, WEB_INTERACTIVE_LAYER' in contract
    assert 'stepScroll: { flex: 1, minHeight: 0 }' in contract
    assert 'guidedBody: { flex: 1, minHeight: 0, overflow: "hidden" }' in contract
    assert contract.count('style={s.stepScroll}') == 6
    assert 'height: "100%"' in contract
    assert 'pointerEvents: "auto"' in contract


def test_negotiation_cards_have_explicit_spacing_and_overlap_qa() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    visual_qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert 'testID={negotiationCardId(title)}' in contract
    assert 'testID="festival-negotiation-risk-banner"' in contract
    assert 'guidedFieldControl: { marginTop: 16, gap: 14' in contract
    assert 'riskBanner:{marginHorizontal:16,marginTop:14,marginBottom:12' in contract
    assert 'dualRiskRow:{flexDirection:"row",gap:12' in contract
    assert 'style={s.exclusivityStack}' in contract
    assert 'Festival negotiation — card spacing and overlap' in visual_qa
    assert 'all(gap >= 18' in visual_qa
    assert 'risk_to_first_gap' in visual_qa


def test_new_save_streamify_home_is_prewarmed_without_blocking_init() -> None:
    core = read("backend/game_core_router.py")
    assert 'async def _prewarm_new_save_read_models' in core
    assert 'await streamify_router.world_streamify_home(artist_id)' in core
    assert 'background_tasks.add_task(_prewarm_new_save_read_models, artist_id)' in core
    assert 'async def init_game(payload: ArtistCreate, background_tasks: BackgroundTasks)' in core


def test_versions_and_package_metadata_are_current() -> None:
    assert 'APP_VERSION = "3.0F1.5.5"' in read("backend/app_version.py")
    assert 'APP_VERSION = "3.0F1.5.5"' in read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    app = json.loads(read("frontend/app.json"))
    lock = json.loads(read("frontend/package-lock.json"))
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/sprints/3.0F1.5.5/SPRINT_3_0F1_5_5.md").exists()
