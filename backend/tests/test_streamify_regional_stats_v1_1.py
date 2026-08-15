from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import streamify_regional_stats as stats


def test_regional_payload_uses_existing_release_market_streams():
    artist = {
        "home_market": "Brazil",
        "regional_popularity": {"Brazil": 3.2, "USA": 1.0},
        "regional_popularity_delta": {"Brazil": 0.8, "USA": 0.1},
        "regional_listeners": {"Brazil": 1200, "USA": 300},
    }
    releases = [
        {
            "id": "rel-1",
            "title": "Rio Lights",
            "release_type": "single",
            "release_week": 4,
            "total_streams": 16000,
            "weekly_streams": 4000,
            "market_total_streams": {"Brazil": 12000, "USA": 4000},
            "market_weekly_streams": {"Brazil": 3000, "USA": 1000},
        }
    ]

    payload = stats.build_for_artists_regional_payload(artist, releases)

    assert payload["regional_summary"]["primary_market"] == "Brazil"
    assert payload["regional_summary"]["charts_created"] is False
    assert payload["top_markets"][0]["market"] == "Brazil"
    assert payload["market_breakdown"][0]["market"] == "Brazil"
    assert payload["market_breakdown"][0]["listeners"] == 1200
    assert payload["release_market_performance"][0]["primary_market"] == "Brazil"
    assert any(c["country"] == "Brasil" for c in payload["countries"])


def test_empty_regional_payload_has_safe_early_stage_insight():
    artist = {"home_market": "USA", "regional_popularity": {}, "regional_listeners": {}}
    payload = stats.build_for_artists_regional_payload(artist, [])

    assert payload["regional_summary"]["primary_market"] == "USA"
    assert payload["regional_summary"]["active_markets"] == 0
    assert payload["market_breakdown"] == []
    assert payload["countries"] == []
    assert payload["market_insights"][0]["kind"] == "early_stage"
