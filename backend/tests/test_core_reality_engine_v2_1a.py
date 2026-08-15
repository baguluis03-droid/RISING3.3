from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core_reality_engine import (  # noqa: E402
    ArtistStage,
    calculate_release_quality_profile,
    calculate_streams_from_funnel,
    evaluate_feat_ask,
    get_artist_reality_profile,
    get_artist_reality_snapshot,
    get_hype_rules,
    get_realistic_feat_fee_range,
)


def zero_artist():
    return {
        "id": "player-zero",
        "name": "Player Zero",
        "fans": 0,
        "followers": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "weekly_streams": 0,
        "fame": 0,
        "hype": 0,
        "reputation": 0,
        "home_market": "Brazil",
        "regional_popularity": {"Brazil": 0, "USA": 0},
    }


def test_zero_artist_snapshot_is_unknown_and_low_reach():
    snap = get_artist_reality_snapshot(zero_artist())
    assert snap.stage == "unknown"
    assert snap.hype_rules["stage_cap"] <= 15
    assert snap.reach_profile["total_potential_reach"] <= 220
    assert snap.eligibility_gates["can_get_local_blog"] is False
    assert snap.eligibility_gates["can_pitch_premium_playlists"] is False
    assert snap.commercial_value["feat_fee_max"] <= 2000


def test_quality_does_not_create_large_streams_without_reach():
    artist = zero_artist()
    release = {"avg_quality": 98, "replay_value": 96, "hook_strength": 94}
    snap = get_artist_reality_snapshot(artist, release=release)
    profile = calculate_release_quality_profile(release)
    streams = calculate_streams_from_funnel(
        snap.reach_profile,
        profile,
        stage=ArtistStage.UNKNOWN,
    )
    assert streams["high"] <= 150
    assert snap.release_quality["hit_potential"] > 0.8


def test_marketing_adds_reach_but_bad_song_converts_poorly():
    artist = zero_artist()
    release_bad = {"avg_quality": 18, "replay_value": 12, "hook_strength": 20}
    release_good = {"avg_quality": 92, "replay_value": 88, "hook_strength": 90}
    bad = get_artist_reality_snapshot(artist, context={"marketing_spend": 1000}, release=release_bad)
    good = get_artist_reality_snapshot(artist, context={"marketing_spend": 1000}, release=release_good)
    bad_streams = calculate_streams_from_funnel(bad.reach_profile, calculate_release_quality_profile(release_bad), stage=ArtistStage.UNKNOWN)
    good_streams = calculate_streams_from_funnel(good.reach_profile, calculate_release_quality_profile(release_good), stage=ArtistStage.UNKNOWN)
    assert bad.reach_profile["marketing_reach"] > 0
    assert good_streams["expected"] > bad_streams["expected"]
    assert bad.release_quality["flop_risk"] > good.release_quality["flop_risk"]


def test_local_press_requires_real_signal_not_release_alone():
    artist = zero_artist()
    no_signal = get_artist_reality_profile(artist, {"has_recent_release": True})
    with_home_market = dict(artist)
    with_home_market["regional_popularity"] = {"Brazil": 36}
    signal = get_artist_reality_profile(with_home_market, {"has_recent_release": True})
    assert no_signal["eligibility_gates"]["can_get_local_blog"] is False
    assert signal["eligibility_gates"]["can_get_local_blog"] is True


def test_hype_is_clamped_by_stage():
    rules = get_hype_rules(ArtistStage.UNKNOWN, 100)
    assert rules.current_clamped == 15
    assert rules.overflow == 85
    assert rules.recommended_next_week <= 15


def test_emerging_artist_unlocks_mid_tier_gates_without_premium_overreach():
    artist = {
        "id": "emerging",
        "name": "Emerging Artist",
        "fans": 1800,
        "current_monthly_listeners": 9000,
        "loyal_monthly_listeners": 2200,
        "weekly_streams": 18000,
        "fame": 22,
        "hype": 42,
        "reputation": 20,
        "home_market": "Brazil",
        "regional_popularity": {"Brazil": 58, "USA": 9},
    }
    snap = get_artist_reality_snapshot(artist, context={"weekly_streams": 18000, "has_recent_release": True})
    assert snap.stage in {"emerging", "rising"}
    assert snap.eligibility_gates["can_get_regional_radio"] is True
    assert snap.eligibility_gates["can_pitch_fresh_finds"] is True or snap.stage == "rising"
    assert snap.eligibility_gates["can_pitch_today_top_hits"] is False


def test_feat_fee_range_is_anchored_to_player_value_not_npc_value():
    player = zero_artist()
    superstar_npc = {
        "id": "npc-superstar",
        "name": "Superstar NPC",
        "fans": 2000000,
        "current_monthly_listeners": 50000000,
        "weekly_streams": 12000000,
        "fame": 98,
        "reputation": 95,
    }
    fee = get_realistic_feat_fee_range(player, npc_artist=superstar_npc)
    assert fee["max_reasonable_ask"] <= 2000
    decision = evaluate_feat_ask(player, 1_000_000, npc_artist=superstar_npc)
    assert decision["decision"] == "reject"
    assert decision["reason"] == "ask_exceeds_player_commercial_value"


def test_snapshot_is_deterministic_read_only():
    artist = zero_artist()
    before = dict(artist)
    a = get_artist_reality_profile(artist)
    b = get_artist_reality_profile(artist)
    assert a == b
    assert artist == before
