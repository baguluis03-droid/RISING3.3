from __future__ import annotations

from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_negotiation_sheet_tracks_live_viewport() -> None:
    screen = read("frontend/app/festival-contract.tsx")
    portal = read("frontend/components/festival/FestivalNegotiationPortal.web.tsx")
    assert 'position: "fixed"' in portal
    assert 'width: "100vw"' in portal
    assert 'height: "100dvh"' in portal
    assert '<FestivalNegotiationPortal>{sheet}</FestivalNegotiationPortal>' in screen
    assert 'style={[s.guidedSheet, WEB_NEGOTIATION_SHEET]}' in screen
    assert 'maxWidth: 560' in screen


def test_stepper_is_bounded_and_only_buttons_receive_touches() -> None:
    screen = read("frontend/app/festival-contract.tsx")
    assert 'testID="festival-negotiation-stepper"' in screen
    assert 'style={s.progressCell}' in screen
    assert 'paddingHorizontal: 8' in screen
    assert 'paddingVertical: 6' in screen
    block = screen[screen.index("progressTrack:"):screen.index("progressStepOn:")]
    assert 'position: "absolute"' not in block
    assert 'transform' not in block
    assert 'zIndex' not in block
    assert 'overflow: "hidden"' not in block


def test_visual_qa_reopens_modal_per_width_and_covers_every_page() -> None:
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert "def open_negotiation(viewport_width: int):" in qa
    assert 'for viewport_width in (320, 390, 430)' in qa
    assert 'inside_track = bool(track)' in qa
    assert 'trial=True' in qa
    for label in ("Summary", "Money", "Show", "Logistics", "Rights", "Review"):
        assert f"Festival Negotiation {label}" in qa


def test_top_songs_cache_spans_client_stale_window() -> None:
    router = read("backend/streamify_router.py")
    assert "_POPULAR_SONGS_CACHE = AsyncTTLCache(ttl_seconds=180.0" in router
    assert 'key = f"popular-songs:{artist_id}:{week}"' in router


def test_versions_and_docs_are_current() -> None:
    assert 'APP_VERSION = "3.0F1.5.5"' in read("backend/app_version.py")
    assert 'APP_VERSION = "3.0F1.5.5"' in read("frontend/src/version.ts")
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/sprints/3.0F1.5.2/SPRINT_3_0F1_5_2.md").exists()
