import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamify_playlist_impact as impact
import streamify_world_v1


def _pl(pid):
    return next(p for p in streamify_world_v1.EDITORIAL_PLAYLISTS_V1 if p["id"] == pid)


def test_accepted_pitch_creates_controlled_stream_impact():
    release = {
        "id": "rel1",
        "title": "Big Pop Song",
        "genre": "Pop",
        "release_week": 4,
        "weekly_streams": 120_000,
        "total_streams": 600_000,
        "avg_quality": 86,
        "active_playlist_placements": [
            {"playlist_id": "ed-todays-top", "playlist_name": "Today's Top Hits", "start_week": 5, "end_week": 10, "source": "pitch"}
        ],
    }
    artist = {"primary_genre": "Pop", "career_tier": "big", "home_market": "USA"}
    result = impact.calculate_playlist_stream_impact(
        release=release,
        artist=artist,
        playlists=[_pl("ed-todays-top")],
        current_week=6,
        base_weekly_streams=100_000,
        is_player=True,
    )
    assert result["multiplier"] > 1.0
    assert result["bonus_streams"] > 0
    assert result["has_pitch_placement"] is True
    assert result["multiplier"] <= impact.MAX_TOTAL_PLAYLIST_MULTIPLIER


def test_new_music_friday_impact_fades_fast_for_old_release():
    nmf = _pl("ed-new-music-friday")
    artist = {"primary_genre": "Pop", "career_tier": "big"}
    new_release = {"id": "new", "genre": "Pop", "release_week": 10, "weekly_streams": 90_000, "total_streams": 100_000, "avg_quality": 82}
    old_release = {"id": "old", "genre": "Pop", "release_week": 1, "weekly_streams": 90_000, "total_streams": 2_000_000, "avg_quality": 82}
    new_res = impact.calculate_playlist_stream_impact(
        release=new_release, artist=artist, playlists=[nmf], current_week=11, base_weekly_streams=80_000, is_player=False
    )
    old_res = impact.calculate_playlist_stream_impact(
        release=old_release, artist=artist, playlists=[nmf], current_week=11, base_weekly_streams=80_000, is_player=False
    )
    assert new_res["bonus_streams"] >= old_res["bonus_streams"]


def test_wrong_genre_does_not_get_premium_rap_boost():
    rap = _pl("ed-rap-caviar")
    artist = {"primary_genre": "Pop", "career_tier": "superstar"}
    release = {"id": "rel", "genre": "Pop", "release_week": 3, "weekly_streams": 250_000, "total_streams": 1_000_000, "avg_quality": 90}
    result = impact.calculate_playlist_stream_impact(
        release=release, artist=artist, playlists=[rap], current_week=4, base_weekly_streams=200_000, is_player=False
    )
    assert result["active_playlist_count"] == 0 or all(p["fit"] < 0.5 for p in result["placements"])


def test_pitch_placement_prunes_expired_rows():
    release = {
        "active_playlist_placements": [
            {"playlist_id": "ed-pop-hits", "start_week": 4, "end_week": 6},
            {"playlist_id": "ed-todays-top", "start_week": 8, "end_week": 12},
        ]
    }
    active = impact.prune_active_placements(release, current_week=9)
    assert [p["playlist_id"] for p in active] == ["ed-todays-top"]
