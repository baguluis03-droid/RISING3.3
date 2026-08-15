import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import charts_router


def test_billbowl_entry_maps_to_legacy_chart_shape():
    entry = {
        "artist_id": "artist-1",
        "chart_id": "hot100",
        "week": 12,
        "rank": 3,
        "title": "Night Drive",
        "artist_name": "Zahara",
        "is_player": True,
        "points": 1234.5,
        "chart_formula_version": "billbowl_charts_v2",
        "primary_market": "Brazil",
        "top_markets": [{"market": "Brazil", "streams": 1000, "share": 0.5}],
        "active_markets": 4,
        "global_weekly_streams": 2000,
    }
    row = charts_router._billbowl_entry_to_legacy(entry, "Global Hot 100")
    assert row["chart"] == "Global Hot 100"
    assert row["position"] == 3
    assert row["title"] == "Night Drive"
    assert row["artist_name"] == "Zahara"
    assert row["source"] == "billbowl_v2_bridge"
    assert row["source_chart_id"] == "hot100"
    assert row["canonical_chart"] is True
    assert row["primary_market"] == "Brazil"


def test_only_three_public_compat_charts_are_exposed():
    assert charts_router.CHARTS == ["Global Hot 100", "Global Albums 200", "Artist 100"]
    assert "Brazil Top 100" in charts_router.RETIRED_PUBLIC_CHARTS
    assert "Streaming Songs" in charts_router.RETIRED_PUBLIC_CHARTS
