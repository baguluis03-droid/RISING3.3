from __future__ import annotations

import asyncio
import json
from pathlib import Path

import artist_reality_long_run_qa
import streamify_playlist_lifecycle as lifecycle
import streamify_router
import streamify_world_v1


ROOT = Path(__file__).resolve().parents[2]


def _playlist(playlist_id: str) -> dict:
    playlist = streamify_world_v1.find_playlist(playlist_id)
    assert playlist is not None
    return playlist


def test_cumulative_streams_are_bounded_proof_not_linear_rank_mass() -> None:
    policy = lifecycle.playlist_policy(_playlist("ed-todays-top"))
    twenty_million = lifecycle.momentum_profile(
        weekly_streams=20_000, total_streams=20_000_000, age=1, policy=policy
    )
    two_hundred_million = lifecycle.momentum_profile(
        weekly_streams=20_000, total_streams=200_000_000, age=1, policy=policy
    )
    assert twenty_million["cumulative_stream_mass_bounded"] is True
    assert two_hundred_million["cumulative_proof_component"] <= 300_000
    assert two_hundred_million["score"] < twenty_million["score"] * 1.25


def test_20m_catalog_song_does_not_auto_beat_a_smaller_live_breakout() -> None:
    playlist = _playlist("ed-fresh-finds")
    common = dict(
        playlist=playlist, release_week=10, current_week=11,
        fit_multiplier=1.0, tier_multiplier=1.0,
        release_id="same-editorial-pulse",
    )
    catalog = lifecycle.playlist_score(
        weekly_streams=20_000, total_streams=20_000_000, **common
    )
    breakout = lifecycle.playlist_score(
        weekly_streams=100_000, total_streams=500_000, **common
    )
    assert breakout["score"] > catalog["score"]
    assert catalog["cumulative_stream_mass_bounded"] is True
    assert catalog["momentum_components"]["cumulative_proof"] <= 18_000


def test_discovery_runtime_has_no_virtual_source_balance_layer() -> None:
    source = Path(streamify_router.__file__).read_text(encoding="utf-8")
    assert "def _apply_discovery_source_balance" not in source
    assert "playlist_background_candidates" not in source
    assert "catalog_release_canonical" in source


def test_public_playlist_limit_is_canonical_45() -> None:
    import streamify_playlist_truth
    assert streamify_playlist_truth.EDITORIAL_PUBLIC_TRACK_LIMIT == 45
    assert streamify_playlist_truth.public_track_limit({"max_tracks": 60}, requested=60) == 45
    assert streamify_playlist_truth.public_track_limit({"max_tracks": 30}, requested=60) == 30


def test_real_playlist_build_exposes_bounded_canonical_catalog_debug() -> None:
    npc = {
        "id": "npc-main", "name": "Main Artist", "base_tier": "legend",
        "career_tier": "legend", "commercial_tier": "headliner",
        "main_genre": "Pop", "genre": "Pop", "current_heat": 90,
    }
    releases = [{
        "id": f"main-release-{idx}", "npc_id": "npc-main", "npc_name": "Main Artist",
        "title": f"Still Eligible {idx}", "genre": "Pop", "release_week": 10,
        "weekly_streams": 100_000 - idx, "total_streams": 20_000_000 - idx,
    } for idx in range(50)]
    rows = asyncio.run(streamify_router._build_editorial_playlist_tracks(
        "qa-3.0d1.5", _playlist("ed-fresh-finds"), current_week=11,
        player_artist={}, player_releases=[], npc_releases=releases,
        npc_by_id={"npc-main": npc}, active_pitch_map={}, limit=60,
    ))
    assert len(rows) == 45
    assert not any(row.get("is_background_artist") for row in rows)
    assert any(str(row.get("release_id") or "").startswith("main-release-") for row in rows)
    assert all(row.get("catalog_source") == "npc_releases" for row in rows)
    assert all(row.get("catalog_release_canonical") is True for row in rows)
    main = next(row for row in rows if str(row.get("release_id") or "").startswith("main-release-"))
    assert main["playlist_lifecycle"]["cumulative_stream_mass_bounded"] is True


def test_stale_space_and_rising_watch_qa_contracts_were_removed() -> None:
    source = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    live_space_block = source[source.index('feed = api.get(f"/space/'):source.index('status = api.get(f"/space/', source.index('feed = api.get(f"/space/'))]
    assert '!= "2.6A-space-agent-v1.6"' not in live_space_block
    rising_block = source[source.index('rising_payload = api.get'):source.index('home = api.get', source.index('rising_payload = api.get'))]
    assert 'row.get("base_tier") or row.get("career_tier")' in rising_block
    assert 'row.get("roster_tier") or row.get("career_tier")' not in rising_block


def test_1_3_10_100_year_artist_reality_audit_passes() -> None:
    report = artist_reality_long_run_qa.run_long_run_audit()
    assert report["checkpoint_years"] == [1, 3, 10, 100]
    assert report["roster_count"] == 230
    assert report["maximum_consecutive_inactive_years"] <= 2
    assert report["passed"] is True, report["checks"]


def test_version_surfaces_keep_3_0d1_5_history_and_preserve_festival_contract() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D1.5"' in backend_version
    assert 'APP_VERSION = "3.0D1.5"' in frontend_version
    assert tuple(map(int, app_json["expo"]["version"].split("."))) >= (3, 0, 15)
    assert tuple(map(int, package["version"].split("."))) >= (3, 0, 15)
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D1-festival-truth-contract-v1"' in backend_version
