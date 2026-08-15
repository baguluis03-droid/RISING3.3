from __future__ import annotations

import asyncio
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import npc_tracklist_v1


class _UpdateSpy:
    def __init__(self) -> None:
        self.calls = []

    async def update_one(self, filt, update):
        self.calls.append((filt, update))


class _DB:
    def __init__(self) -> None:
        self.npc_releases = _UpdateSpy()


def _album(*, tracks=None, total=1_000_000):
    return {
        "id": "npc-album-1",
        "artist_id": "save-1",
        "npc_id": "npc-1",
        "release_type": "album",
        "title": "City Lights",
        "genre": "Pop",
        "total_streams": total,
        "tracks": tracks or [],
    }


def test_readonly_fallback_keeps_legacy_npc_album_chartable_without_db_write():
    release = _album(tracks=[])
    tracks = npc_tracklist_v1.get_npc_tracklist_readonly(release)
    assert 8 <= len(tracks) <= 22
    assert sum(int(t.get("streams") or 0) for t in tracks) == release["total_streams"]
    assert release["tracks"] == []  # pure/read-only contract
    assert tracks == npc_tracklist_v1.get_npc_tracklist_readonly(release)


def test_readonly_valid_tracklist_preserves_identity_and_reconciles_project_total():
    original = npc_tracklist_v1.build_tracklist(
        release_id="npc-album-1",
        release_type="album",
        release_title="City Lights",
        genre="Pop",
        total_streams=500_000,
    )
    release = _album(tracks=original, total=2_000_000)
    resolved = npc_tracklist_v1.get_npc_tracklist_readonly(release)
    assert [t["id"] for t in resolved] == [t["id"] for t in original]
    assert [t["title"] for t in resolved] == [t["title"] for t in original]
    assert sum(int(t.get("streams") or 0) for t in resolved) == 2_000_000
    # Original persisted object is not mutated by a chart read.
    assert sum(int(t.get("streams") or 0) for t in original) == 500_000


def test_single_readonly_track_is_one_song_not_a_second_project_stream_source():
    release = {
        "id": "npc-single-1",
        "artist_id": "save-1",
        "release_type": "single",
        "title": "Signal",
        "total_streams": 777_777,
        "tracks": [],
    }
    tracks = npc_tracklist_v1.get_npc_tracklist_readonly(release)
    assert len(tracks) == 1
    assert tracks[0]["streams"] == 777_777
    assert sum(t["streams"] for t in tracks) == release["total_streams"]


def test_compatibility_repair_is_save_scoped_by_artist_and_release_id():
    db = _DB()
    release = _album(tracks=[])
    tracks = asyncio.run(npc_tracklist_v1.ensure_npc_tracklist(db, release))
    assert tracks
    assert len(db.npc_releases.calls) == 1
    filt, update = db.npc_releases.calls[0]
    assert filt == {"artist_id": "save-1", "id": "npc-album-1"}
    assert "$set" in update and update["$set"]["tracks"]


def test_billbowl_is_readonly_against_npc_catalog_and_scopes_history_to_candidates():
    source = (BACKEND / "billbowl_v1.py").read_text(encoding="utf-8")
    assert "npc_tracklist_v1.get_npc_tracklist_readonly(rr)" in source
    assert "await npc_tracklist_v1.ensure_npc_tracklist(db, rr)" not in source
    assert 'history_query_scope="current_chart_candidates"' in source
    assert 'history_filter["entity_id"] = {"$in": history_entity_ids}' in source
    assert '"rank_history": 1' not in source[source.index("history_projection = {"):source.index("hist_docs = await", source.index("history_projection = {"))]


def test_billbowl_hot_path_indexes_cover_history_and_npc_release_identity():
    source = (BACKEND / "world_engine_sim.py").read_text(encoding="utf-8")
    assert 'db.npc_releases.create_index([("artist_id", 1), ("id", 1)])' in source
    assert 'db.billbowl_chart_history.create_index(' in source
    assert '[("artist_id", 1), ("chart_id", 1), ("entity_id", 1), ("entity_type", 1)]' in source


def test_f3_song_project_dedup_contract_remains_present():
    source = (BACKEND / "project_track_truth.py").read_text(encoding="utf-8")
    # Protect the F3 invariant while Billbowl is optimized: one canonical song
    # may appear in multiple catalog projects, but weekly attribution has one
    # primary project and does not create another stream source.
    assert "primary_release" in source
    assert "canonical_song" in source or "song_id" in source
