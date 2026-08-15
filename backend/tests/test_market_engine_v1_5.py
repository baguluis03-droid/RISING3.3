from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import market_engine  # noqa: E402


def test_marketing_region_concentrates_release_without_zeroing_global_tail():
    artist = {
        "stage_name": "ZAHARA",
        "home_market": "Brazil",
        "primary_genre": "Funk",
        "regional_popularity": {m: 0 for m in market_engine.OFFICIAL_MARKETS},
    }
    release = {"genre": "Funk", "marketing_regions": ["Brazil"]}
    split = market_engine.distribute_player_release_streams(release, artist, 100_000)

    assert sum(split.values()) == 100_000
    assert split["Brazil"] == max(split.values())
    # The market push is strong, but the release still has a global long tail.
    assert split["USA"] > 0
    assert split["Europe"] > 0


def test_confirmed_feat_market_reach_can_open_new_market():
    artist = {
        "stage_name": "ZAHARA",
        "home_market": "Brazil",
        "primary_genre": "Pop",
        "regional_popularity": {m: 0 for m in market_engine.OFFICIAL_MARKETS},
    }
    release = {"genre": "Pop", "marketing_regions": ["Brazil"]}
    no_feat = market_engine.distribute_player_release_streams(release, artist, 80_000)
    with_feat = market_engine.distribute_player_release_streams(
        release,
        artist,
        80_000,
        featured_market_reaches=[{"South Korea": 98, "Japan": 72, "Asia": 70}],
    )

    assert with_feat["South Korea"] > no_feat["South Korea"]
    assert with_feat["Japan"] > no_feat["Japan"]
    assert sum(with_feat.values()) == 80_000


def test_market_performance_updates_popularity_and_regional_listeners():
    artist = {
        "home_market": "Brazil",
        "regional_popularity": {m: 0 for m in market_engine.OFFICIAL_MARKETS},
        "regional_listeners": {},
    }
    weekly = {m: 0 for m in market_engine.OFFICIAL_MARKETS}
    weekly["Brazil"] = 40_000
    weekly["Latin America"] = 10_000

    update = market_engine.apply_market_performance(
        artist, weekly, marketing_regions=["Brazil"], home_market="Brazil"
    )

    assert update["regional_popularity"]["Brazil"] > 0
    assert update["regional_popularity"]["Brazil"] > update["regional_popularity"]["USA"]
    assert update["regional_listeners"]["Brazil"] > update["regional_listeners"].get("USA", 0)
    assert update["primary_market"] == "Brazil"


def test_npc_market_reach_initial_drives_npc_release_split():
    npc = {
        "name": "K-Star",
        "home_market": "South Korea",
        "main_genre": "K-Pop",
        "market_reach_initial": {"South Korea": 99, "Japan": 80, "Asia": 72, "USA": 42},
    }
    split = market_engine.distribute_npc_release_streams(npc, 120_000)

    assert sum(split.values()) == 120_000
    assert split["South Korea"] == max(split.values())
    assert split["Japan"] > split["Brazil"]
