from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import billbowl_chart_engine as engine  # noqa: E402


def test_hot100_prefers_market_sum_and_exposes_regional_components():
    release = {
        "id": "single-1",
        "release_type": "single",
        "market_weekly_streams": {"Brazil": 70_000, "USA": 25_000, "UK": 5_000},
        "weekly_streams": 1,  # legacy stale value should not win over market split
        "song_sales": 400,
        "radio_impressions": 250_000,
        "avg_quality": 80,
    }
    artist = {"tier": "mid", "regional_popularity": {"Brazil": 12, "USA": 4}}

    c = engine.hot100_components(release, artist, weeks_since=0, strength=1.0)

    assert c["formula_version"] == engine.FORMULA_VERSION
    assert c["global_weekly_streams"] == 100_000
    assert c["primary_market"] == "Brazil"
    assert c["song_sales"] == 400
    assert c["sales_score"] > 0
    assert c["radio_score"] > 0
    assert c["regional_score"] > 0
    assert c["points"] > 0


def test_billbowl200_is_future_ready_for_physical_sales_and_merch_album_copies():
    album = {
        "id": "album-1",
        "release_type": "album",
        "market_weekly_streams": {"USA": 1_250_000},
        "physical_album_sales": 2_000,
        "vinyl_sales": 500,
        "merch_bundle_album_sales": 300,
        "digital_track_sales": 100,
        "tracks": [{"title": "A"}, {"title": "B"}, {"title": "C"}],
    }

    c = engine.billbowl200_components(album, {"tier": "mid"}, weeks_since=0, strength=1.0)

    # SEA: 1,250,000 / 1,250 = 1,000. Pure sales: 2,800. TEA: 10.
    assert c["eligible"] is True
    assert c["streaming_equivalent_album_units"] == 1000
    assert c["pure_album_sales"] == 2800
    assert c["track_equivalent_album_units"] == 10
    assert c["album_units"] == 3810
    assert c["points"] > 0


def test_single_is_not_eligible_for_billbowl200():
    c = engine.billbowl200_components({"release_type": "single", "weekly_streams": 999_999}, {}, weeks_since=0)

    assert c["eligible"] is False
    assert c["points"] == 0


def test_track_market_streams_follow_album_track_share():
    split = engine.derive_track_market_streams({"Brazil": 1000, "USA": 500}, 0.25)

    assert split["Brazil"] == 250
    assert split["USA"] == 125


def test_artist100_uses_regional_footprint_without_requiring_charts():
    artist = {
        "monthly_listeners": 25_000,
        "regional_popularity": {"Brazil": 5, "USA": 2, "Latin America": 2},
        "regional_weekly_streams": {"Brazil": 10_000, "USA": 5_000},
    }
    releases = [{"release_type": "single", "market_weekly_streams": {"Brazil": 10_000, "USA": 5_000}}]

    c = engine.artist100_components(artist, releases)

    assert c["active_markets"] >= 2
    assert c["primary_market"] == "Brazil"
    assert c["regional_score"] > 0
    assert c["points"] > 0
