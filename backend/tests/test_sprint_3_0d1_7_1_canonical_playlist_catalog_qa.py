from __future__ import annotations

import asyncio
import json
from pathlib import Path

import background_artists
import streamify_playlist_integrity as integrity
import streamify_playlist_truth as truth
import streamify_router
import streamify_world_v1


ROOT = Path(__file__).resolve().parents[2]


def _canonical_row(index: int, *, title: str | None = None, release_id: str | None = None) -> dict:
    return {
        "title": title or f"Song {index}",
        "artist": f"Artist {index}",
        "artist_id": f"npc-{index}",
        "npc_id": f"npc-{index}",
        "release_id": release_id or f"release-{index}",
        "track_id": f"track-{index}",
        "catalog_source": "npc_releases",
        "catalog_release_canonical": True,
        "position": index,
        "_score": 10_000 - index,
    }


def test_integrity_allows_same_title_but_rejects_same_track_identity() -> None:
    distinct = [
        _canonical_row(1, title="Say So"),
        _canonical_row(2, title="Say So"),
    ]
    assert integrity.audit_visible_tracks(distinct)["ok"] is True
    duplicated = [distinct[0], {**distinct[0], "position": 2}]
    audit = integrity.audit_visible_tracks(duplicated)
    assert audit["ok"] is False
    assert audit["technical_duplicate_count"] == 1


def test_public_finalizer_caps_60_requested_rows_at_45() -> None:
    rows = [_canonical_row(index) for index in range(1, 61)]
    visible = truth.finalize_visible_tracks(rows, rows, limit=60)
    assert len(visible) == 45
    assert [row["position"] for row in visible] == list(range(1, 46))


def test_runtime_builder_emits_only_real_save_catalog_sources() -> None:
    playlist = streamify_world_v1.find_playlist("ed-fresh-finds")
    npc = {"id": "npc-real", "name": "Real NPC", "main_genre": "Pop", "genre": "Pop"}
    releases = [
        {
            "id": f"canonical-{index}",
            "npc_id": npc["id"],
            "npc_name": npc["name"],
            "title": f"Released Song {index}",
            "genre": "Pop",
            "release_week": 10,
            "weekly_streams": 200_000 - index,
            "total_streams": 1_000_000 - index,
        }
        for index in range(50)
    ]
    rows = asyncio.run(
        streamify_router._build_editorial_playlist_tracks(
            "qa-canonical-catalog",
            playlist,
            current_week=11,
            player_artist={},
            player_releases=[],
            npc_releases=releases,
            npc_by_id={npc["id"]: npc},
            active_pitch_map={},
            limit=60,
        )
    )
    assert len(rows) == 45
    assert integrity.audit_visible_tracks(rows)["ok"] is True
    assert {row["release_id"] for row in rows}.issubset({row["id"] for row in releases})


def test_920_lightweight_artists_remain_listener_barriers_only() -> None:
    rows = background_artists.top_global_barrier_rows("qa-listener-floor")
    summary = background_artists.background_pool_summary("qa-listener-floor")
    assert len(rows) == 920
    assert summary["playlist_usage"] == "not_used_without_canonical_catalog_releases"
    assert summary["billbowl_usage"] == "not_used_for_official_charts"
    assert summary["festival_usage"] == "not_used_for_official_bookings"


def test_visual_qa_waits_for_streamify_data_readiness() -> None:
    frontend = (ROOT / "frontend/app/social/streamify.tsx").read_text(encoding="utf-8")
    qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert 'testID="streamify-home-ready"' in frontend
    assert 'testID="streamify-search-data-ready"' in frontend
    assert 'testID="streamify-promote-ready"' in frontend
    assert '"Streamify Home": "streamify-home-ready"' in qa
    assert '"Streamify Promote": "streamify-promote-ready"' in qa


def test_local_qa_always_exercises_an_accepted_pitch_on_isolated_test_save() -> None:
    qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    router = Path(streamify_router.__file__).read_text(encoding="utf-8")
    assert '"outcome": "accept"' in qa
    assert "Deterministic accepted-pitch QA setup" in qa
    assert "isolated_test_save" in router
    assert "catalog_release_canonical" in router


def test_version_and_build_label_mark_3_0d1_7_1() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D1.7.2"' in backend_version
    assert 'APP_VERSION = "3.0D1.7.2"' in frontend_version
    assert "Canonical Playlist Catalog & QA Truth Closure" in backend_version
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 20)
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 20)
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D1-festival-truth-contract-v1"' in backend_version


def test_server_remains_thin_and_festival_contract_untouched() -> None:
    server = (ROOT / "backend/server.py").read_text(encoding="utf-8")
    assert len(server.splitlines()) <= 260
    assert "streamify_playlist_integrity" not in server
    assert "@app.get(" not in server

