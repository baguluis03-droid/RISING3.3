from __future__ import annotations

from pathlib import Path

import project_track_truth


ROOT = Path(__file__).resolve().parents[2]


def _song(song_id: str, *, quality: int, replay: float, prior_single: bool = False):
    history = []
    if prior_single:
        history.append({"release_id": f"old-{song_id}", "release_type": "single", "week": 1})
    return {
        "id": song_id,
        "title": song_id.upper(),
        "final_quality": quality,
        "replay_value": replay,
        "release_history": history,
        "total_streams": 1000,
        "market_total_streams": {"USA": 700, "Brazil": 300},
    }


def test_allocate_exact_never_loses_or_creates_streams():
    result = project_track_truth.allocate_exact(1001, [1.0, 2.0, 3.0])
    assert sum(result) == 1001
    assert result == [167, 334, 500]
    assert project_track_truth.allocate_exact(0, [1, 1]) == [0, 0]


def test_track_distribution_uses_individual_quality_replay_and_focus():
    release = {
        "id": "album-1",
        "release_type": "album",
        "release_week": 10,
        "tracks": [
            {"song_id": "a", "title": "A", "order": 1, "is_lead": True, "is_focus": True},
            {"song_id": "b", "title": "B", "order": 2},
            {"song_id": "c", "title": "C", "order": 3},
        ],
    }
    candidates = project_track_truth.build_release_track_candidates(
        release,
        [
            _song("a", quality=92, replay=1.50),
            _song("b", quality=70, replay=1.05),
            _song("c", quality=35, replay=0.78),
        ],
        weekly_streams=10_000,
        market_weekly_streams={"USA": 7000, "Brazil": 3000},
        processing_week=10,
    )
    assert sum(row["proposed_weekly_streams"] for row in candidates) == 10_000
    assert sum(row["proposed_market_weekly_streams"]["USA"] for row in candidates) == 7000
    assert candidates[0]["proposed_weekly_streams"] > candidates[1]["proposed_weekly_streams"] > candidates[2]["proposed_weekly_streams"]
    assert candidates[0]["skip_rate_estimate"] < candidates[2]["skip_rate_estimate"]
    assert candidates[0]["is_focus"] is True


def test_prior_single_and_album_are_one_canonical_song_for_artist_money_and_audience():
    song = _song("lead", quality=88, replay=1.42, prior_single=True)
    single = {
        "id": "single-old",
        "release_type": "single",
        "release_week": 5,
        "tracks": [{"song_id": "lead", "title": "Lead", "order": 1, "is_lead": True, "is_focus": True}],
    }
    album = {
        "id": "album-new",
        "release_type": "album",
        "release_week": 10,
        "tracks": [
            {"song_id": "lead", "title": "Lead", "order": 1, "is_lead": True, "is_focus": True},
            {"song_id": "new", "title": "New", "order": 2, "is_focus": True},
        ],
    }
    single_candidates = project_track_truth.build_release_track_candidates(
        single, [song], weekly_streams=6000, market_weekly_streams={"USA": 6000}, processing_week=10,
    )
    album_candidates = project_track_truth.build_release_track_candidates(
        album, [song, _song("new", quality=75, replay=1.15)], weekly_streams=10_000,
        market_weekly_streams={"USA": 7000, "Brazil": 3000}, processing_week=10,
    )
    truth = project_track_truth.reconcile_project_catalog([
        {"release": single, "track_candidates": single_candidates},
        {"release": album, "track_candidates": album_candidates},
    ])
    lead = truth["songs"]["lead"]
    proposal_sum = sum(row["proposed_weekly_streams"] for row in single_candidates + album_candidates if row["song_id"] == "lead")
    assert 0 < lead["weekly_streams"] < proposal_sum
    assert lead["overlap_suppressed_streams"] == proposal_sum - lead["weekly_streams"]
    assert lead["primary_release_id"] == "album-new"
    assert set(lead["linked_release_ids"]) == {"single-old", "album-new"}
    assert truth["total_weekly_streams"] == sum(row["weekly_streams"] for row in truth["songs"].values())
    assert sum(project["weekly_streams"] for project in truth["projects"].values()) == truth["total_weekly_streams"]
    assert truth["projects"]["album-new"]["catalog_reference_weekly_streams"] >= truth["projects"]["album-new"]["weekly_streams"]
    assert truth["projects"]["single-old"]["tracks"][0]["canonical_song_weekly_streams"] == lead["weekly_streams"]
    assert truth["projects"]["single-old"]["tracks"][0]["project_attributed_weekly_streams"] == 0
    assert truth["overlap_suppressed_streams"] > 0


def test_every_project_reconciles_to_its_embedded_track_rows():
    songs = [_song("a", quality=90, replay=1.5), _song("b", quality=60, replay=1.0)]
    release = {
        "id": "ep-1",
        "release_type": "ep",
        "release_week": 3,
        "tracks": [
            {"song_id": "a", "title": "A", "order": 1, "is_focus": True},
            {"song_id": "b", "title": "B", "order": 2},
        ],
    }
    candidates = project_track_truth.build_release_track_candidates(
        release, songs, weekly_streams=4444, market_weekly_streams={"USA": 2222, "Brazil": 2222}, processing_week=3,
    )
    truth = project_track_truth.reconcile_project_catalog([{"release": release, "track_candidates": candidates}])
    project = truth["projects"]["ep-1"]
    assert project["weekly_streams"] == 4444
    assert sum(track["weekly_streams"] for track in project["tracks"]) == project["weekly_streams"]
    assert sum(project["market_weekly_streams"].values()) == 4444


def test_integration_uses_canonical_song_truth_before_listener_and_ledger():
    source = (ROOT / "backend" / "game_loop_router.py").read_text(encoding="utf-8")
    reconcile_pos = source.index("reconcile_project_catalog(project_runtime_records)")
    ledger_pos = source.index("# 3) Streaming royalties through the central economy authority")
    listener_pos = source.index("# 4) Audience authority")
    assert reconcile_pos < ledger_pos < listener_pos
    assert '"weekly_streams": int(total_weekly_streams)' in source
    assert '"project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION' in source


def test_billbowl_prefers_exact_track_weekly_streams_and_deduplicates_song_rows():
    source = (ROOT / "backend" / "billbowl_v1.py").read_text(encoding="utf-8")
    assert 'explicit_weekly_total = sum(_safe_float(t.get("weekly_streams")) for t in tracks)' in source
    assert 'canonical_song_id' in source
    assert 'deduped_hot100' in source


def test_catalog_hydration_and_persistence_preserve_f2_round_trip_budget():
    source = (ROOT / "backend" / "game_loop_router.py").read_text(encoding="utf-8")
    assert "catalog_songs_by_id" in source
    assert "feature_reach_by_id" in source
    assert "song_write_mode = await _apply_update_batch(_db.songs" in source
    assert "release_write_mode = await _apply_update_batch(_db.releases" in source
    assert "collection.bulk_write(operations, ordered=False)" in source
    loop_start = source.index("for r in releases:")
    reconcile = source.index("reconcile_project_catalog(project_runtime_records)")
    catalog_loop = source[loop_start:reconcile]
    assert "_db.songs.find(" not in catalog_loop
    assert "_db.releases.update_one(" not in catalog_loop


def test_release_detail_and_streamify_surface_use_canonical_track_truth():
    backend = (ROOT / "backend" / "streamify_router.py").read_text(encoding="utf-8")
    detail = (ROOT / "frontend" / "app" / "release-detail.tsx").read_text(encoding="utf-8")
    public = (ROOT / "frontend" / "app" / "streamify-release.tsx").read_text(encoding="utf-8")
    assert 'track_total = int(t.get("total_streams") or s.get("total_streams") or per)' in backend
    assert '"weekly_streams": track_weekly' in backend
    assert '"is_focus": bool(t.get("is_focus"))' in backend
    assert "t.total_streams ?? t.streams" in detail
    assert "completion_rate_estimate" in detail and "skip_rate_estimate" in detail
    assert "★ foco" in public


def test_release_wizard_declares_lead_and_focus_roles_under_backend_limits():
    backend = (ROOT / "backend" / "releases_router.py").read_text(encoding="utf-8")
    wizard = (ROOT / "frontend" / "app" / "release-wizard.tsx").read_text(encoding="utf-8")
    assert "focus_track_limits" in backend
    assert "Faixas duplicadas no release" in backend
    assert "A ordem das faixas deve ser contínua a partir de 1" in backend
    assert "focusTrackIds" in wizard
    assert "is_lead: i === 0" in wizard
    assert "is_focus: focusTrackIds.includes(id) || i === 0" in wizard


def test_release_metadata_is_f3_build_53():
    import json

    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    expo = json.loads((ROOT / "frontend" / "app.json").read_text(encoding="utf-8"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
