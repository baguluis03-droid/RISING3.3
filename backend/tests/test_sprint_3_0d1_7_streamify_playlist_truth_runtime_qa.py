from __future__ import annotations

import json
from pathlib import Path

import streamify_playlist_truth as truth


ROOT = Path(__file__).resolve().parents[2]


def row(
    index: int,
    *,
    title: str | None = None,
    score: float | None = None,
    streams: int | None = None,
    accepted: bool = False,
    release_id: str | None = None,
) -> dict:
    return {
        "title": title or f"Song {index}",
        "artist": f"Artist {index}",
        "release_id": release_id or f"release-{index}",
        "_score": float(score if score is not None else 1000 - index),
        "streams": int(streams if streams is not None else index * 1000),
        "accepted_pitch": accepted,
        "playlist_lifecycle": {
            "pitch_id": "pitch-accepted" if accepted else None,
            "accepted_pitch_reason": "active_editorial_placement_window" if accepted else None,
        },
    }


def test_active_accepted_pitch_below_cut_gets_one_non_headline_slot() -> None:
    ranked = [row(index) for index in range(60)]
    accepted = row(
        999,
        title="Accepted Song",
        score=950.5,
        streams=20_000_000,
        accepted=True,
        release_id="accepted-release",
    )

    visible = truth.finalize_visible_tracks(ranked, [*ranked, accepted], limit=60)
    matches = [item for item in visible if item["release_id"] == "accepted-release"]

    assert len(visible) == 45
    assert len(matches) == 1
    assert matches[0]["position"] > 1
    assert matches[0]["accepted_pitch_slot_guaranteed"] is True
    assert matches[0]["playlist_selection_reason"] == "active_accepted_pitch_slot"
    assert [item["position"] for item in visible] == list(range(1, 46))


def test_twenty_million_streams_do_not_override_composite_song_score() -> None:
    old_massive = row(1, title="Massive Catalog Song", score=120, streams=20_000_000)
    current_heat = row(2, title="Current Momentum Song", score=280, streams=900_000)

    visible = truth.finalize_visible_tracks(
        [current_heat, old_massive],
        [old_massive, current_heat],
        limit=2,
    )

    assert visible[0]["title"] == "Current Momentum Song"
    assert visible[1]["title"] == "Massive Catalog Song"


def test_distinct_releases_may_share_a_visible_title_family() -> None:
    ranked = [
        row(1, title="Electric Lightning", score=300),
        row(2, title="Electric Lightning (Live)", score=290),
        row(3, title="Different Sky", score=280),
    ]
    fallback = row(4, title="Midnight Hotel", score=270)

    visible = truth.finalize_visible_tracks(ranked, [*ranked, fallback], limit=3)

    assert len(visible) == 3
    assert [item["title"] for item in visible] == [
        "Electric Lightning",
        "Electric Lightning (Live)",
        "Different Sky",
    ]
    assert visible[0]["release_id"] != visible[1]["release_id"]
    assert visible[0]["visible_title_family"] == visible[1]["visible_title_family"]


def test_same_track_identity_is_removed_as_a_technical_duplicate() -> None:
    original = row(1, title="Same Song", release_id="release-same")
    duplicate = dict(original)
    visible = truth.finalize_visible_tracks([original, duplicate], [original, duplicate], limit=10)
    assert len(visible) == 1


def test_one_accepted_release_cannot_multiply_album_tracks() -> None:
    first = row(1, title="Lead Single", score=250, accepted=True, release_id="album-1")
    second = row(2, title="Album Cut", score=240, accepted=True, release_id="album-1")

    visible = truth.finalize_visible_tracks([first, second], [first, second], limit=10)

    assert len([item for item in visible if item["release_id"] == "album-1"]) == 1


def test_runtime_host_is_resolved_before_route_gets() -> None:
    source = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    init_index = source.index("let resolvedBase = initialApiBase()")
    api_export_index = source.index("export const api =")

    assert init_index < api_export_index
    assert 'Platform.OS === "web"' in source
    assert "webDevelopmentBase()" in source
    assert "expoDevelopmentBase()" in source
    assert "developmentHostFallback: true" in source


def test_visual_qa_blocks_real_connection_warnings() -> None:
    source = (
        ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py"
    ).read_text(encoding="utf-8")
    assert "blocking_connection_warnings" in source
    assert "Frontend API connectivity warnings" in source
    assert '"fail"' in source
    assert "reanimated" not in source.casefold() or "technical warnings" in source.casefold()


def test_server_remains_a_thin_composition_root() -> None:
    source = (ROOT / "backend/server.py").read_text(encoding="utf-8")
    assert len(source.splitlines()) <= 260
    assert "async def ai_text(" not in source
    assert "async def ai_generate_cover(" not in source
    assert "@app.get(" not in source
    assert source.count("app.include_router(") >= 15
    assert (ROOT / "backend/ai_generation_runtime.py").exists()


def test_version_surfaces_keep_3_0d1_7_history_and_festival_contract() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))

    assert 'Previous playlist truth closure: APP_VERSION = "3.0D1.7"' in backend_version
    assert 'Previous playlist truth closure: APP_VERSION = "3.0D1.7"' in frontend_version
    assert "Streamify Playlist Truth & Runtime Host QA Closure" in backend_version
    assert tuple(map(int, app_json["expo"]["version"].split("."))) >= (3, 0, 17)
    assert tuple(map(int, package["version"].split("."))) >= (3, 0, 17)
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D1-festival-truth-contract-v1"' in backend_version
