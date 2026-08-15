from pathlib import Path

import streamify_playlist_lifecycle as life
import streamify_world_v1 as sw


def _playlist(pid: str):
    return next(p for p in sw.EDITORIAL_PLAYLISTS_V1 if p["id"] == pid)


def test_viral_hits_pitch_requires_real_momentum_for_early_unknown_artist():
    pl = _playlist("ed-viral-hits")
    artist = {
        "hype": 5,
        "fame": 0,
        "monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "primary_genre": "Pop",
    }
    release = {
        "avg_quality": 36,
        "weekly_streams": 8,
        "total_streams": 8,
        "release_week": 5,
        "genre": "Pop",
    }
    result = sw.compute_pitch_acceptance(
        release=release,
        artist=artist,
        playlist=pl,
        current_week=6,
        npc_competition_score=0.5,
    )
    assert result["chance"] <= 0.14
    assert result["pitch_truth_model"] == "2.1E-playlist-pitch-truth"
    assert any("Viral Hits exige momentum real" in r for r in result["reasons"])


def test_viral_hits_pitch_opens_when_track_has_real_signal():
    pl = _playlist("ed-viral-hits")
    artist = {
        "hype": 50,
        "fame": 18,
        "monthly_listeners": 120_000,
        "loyal_monthly_listeners": 60_000,
        "listener_momentum": 42,
        "primary_genre": "Pop",
    }
    release = {
        "avg_quality": 76,
        "weekly_streams": 72_000,
        "total_streams": 180_000,
        "release_week": 8,
        "genre": "Pop",
    }
    result = sw.compute_pitch_acceptance(
        release=release,
        artist=artist,
        playlist=pl,
        current_week=9,
        npc_competition_score=0.45,
    )
    assert result["chance"] > 0.14
    assert "Viral Hits exige momentum real" not in result["reasons"]


def test_rotation_freshness_penalizes_old_viral_tracks_even_with_large_total_streams():
    pl = {"id": "ed-viral-hits", "reach": 6_300_000, "genres": ["Pop"], "selectivity": 0.21}
    fresh = life.playlist_score(
        playlist=pl,
        weekly_streams=90_000,
        total_streams=140_000,
        release_week=20,
        current_week=21,
        fit_multiplier=1.0,
        tier_multiplier=1.0,
        release_id="fresh-viral",
    )
    old = life.playlist_score(
        playlist=pl,
        weekly_streams=90_000,
        total_streams=6_000_000,
        release_week=1,
        current_week=21,
        fit_multiplier=1.0,
        tier_multiplier=1.0,
        release_id="old-viral",
    )
    assert fresh["score"] > old["score"]
    assert old["rotation_freshness_multiplier"] < fresh["rotation_freshness_multiplier"]


def test_streamify_router_preserves_npc_release_week_zero_for_playlist_rotation():
    source = Path("backend/streamify_router.py").read_text(encoding="utf-8")
    assert "release_week=_release_week_value(r, current_week)" in source
    assert "release_week=int(r.get(\"release_week\") or current_week or 0)" not in source
