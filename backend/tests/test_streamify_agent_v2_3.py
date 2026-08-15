from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from system_agents.streamify_agent import (
    STREAMIFY_AGENT_VERSION,
    build_for_artists_platform_insights,
    evaluate_playlist_pitch,
)


def test_streamify_agent_wraps_premium_pitch_with_core_trace():
    artist = {
        "id": "artist-1",
        "core_reality_stage": "local",
        "core_hype_cap": 30,
        "hype": 5,
        "fame": 0,
        "monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "listener_momentum": 0,
    }
    release = {"id": "rel-1", "genre": "Pop", "weekly_streams": 4, "total_streams": 18}
    playlist = {"id": "ed-todays-top", "name": "Today's Top Hits", "genres": ["Pop"], "reach": 30_000_000}
    payload = evaluate_playlist_pitch(
        artist=artist,
        release=release,
        playlist=playlist,
        base_result={"chance": 0.02, "genre_fit": 1.0, "release_age_weeks": 1},
        current_week=3,
    )
    assert payload["streamify_agent_version"] == STREAMIFY_AGENT_VERSION
    assert payload["streamify_agent_decision"]["debug"]["authority"] == "core_derived"
    assert payload["streamify_agent_metrics"]["playlist_identity"] == "premium_hits"
    assert payload["streamify_agent_metrics"]["core_stage"] == "local"
    assert not payload["streamify_agent_warnings"]


def test_streamify_agent_warns_for_unrealistic_viral_chance():
    artist = {"id": "artist-1", "core_reality_stage": "local", "hype": 0, "fame": 0, "listener_momentum": 0}
    release = {"id": "rel-1", "genre": "Pop", "weekly_streams": 0, "total_streams": 0}
    playlist = {"id": "ed-viral-hits", "name": "Viral Hits", "genres": ["Pop"]}
    payload = evaluate_playlist_pitch(
        artist=artist,
        release=release,
        playlist=playlist,
        base_result={"chance": 0.5, "genre_fit": 1.0, "release_age_weeks": 1},
    )
    assert "viral_pitch_chance_too_high_without_momentum" in payload["streamify_agent_warnings"]


def test_for_artists_platform_insights_payload_shape():
    artist = {
        "id": "artist-1",
        "core_reality_stage": "local",
        "current_monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }
    releases = [{"id": "rel-1", "weekly_streams": 4, "total_streams": 18, "active_playlist_count": 0}]
    payload = build_for_artists_platform_insights(artist=artist, releases=releases)
    assert payload["streamify_agent_version"] == STREAMIFY_AGENT_VERSION
    assert payload["streamify_agent_decision"]["decision_type"] == "for_artists_platform_summary"
    assert payload["streamify_agent_metrics"]["weekly_streams"] == 4
    assert payload["platform_insights"]
