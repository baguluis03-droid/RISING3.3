from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from collab_economy_reality import (  # noqa: E402
    calculate_current_heat,
    calculate_legacy_status,
    can_receive_inbound_invite,
    evaluate_player_feat_ask,
    get_inbound_appearance_offer,
    get_npc_outbound_asking_price,
)


def test_unknown_player_inbound_offer_is_tiny_even_from_legend_npc():
    player = {
        "id": "p1", "stage_name": "New Artist", "primary_genre": "Pop",
        "fans": 0, "monthly_listeners": 0, "current_monthly_listeners": 0,
        "weekly_streams": 0, "hype": 0, "reputation": 0,
    }
    legend = {
        "id": "n1", "name": "Rihanna", "career_tier": "legend", "tier": "legend",
        "monthly_listeners": 75_000_000, "legacy_score": 190, "catalog_strength": 95,
        "hype": 45, "rating": 96, "fan_loyalty": 96,
    }
    offer = get_inbound_appearance_offer(player, legend, context={"weekly_streams": 0})
    assert offer["appearance_fee"] <= 2_000
    assert offer["profile"]["stage"] in {"unknown", "local"}
    assert offer["npc_legacy"]["legacy_tier"] == "legend"


def test_unknown_player_cannot_receive_inbound_invite_without_real_signal():
    player = {
        "id": "p1", "stage_name": "New Artist", "primary_genre": "Pop",
        "fans": 0, "monthly_listeners": 0, "weekly_streams": 0,
        "hype": 5, "reputation": 50,
    }
    npc = {"career_tier": "big", "monthly_listeners": 2_000_000, "hype": 50}
    gate = can_receive_inbound_invite(player, npc, context={"has_recent_release": True, "weekly_streams": 14})
    assert gate["allowed"] is False
    assert "not_enough_real_player_value" in gate["reason"]


def test_player_with_real_traction_can_receive_small_or_mid_invites():
    player = {
        "id": "p1", "stage_name": "Growing Artist", "primary_genre": "Pop",
        "fans": 850, "monthly_listeners": 3800, "current_monthly_listeners": 3800,
        "weekly_streams": 5200, "hype": 24, "reputation": 25,
        "regional_popularity": {"USA": 42},
    }
    npc = {"career_tier": "big", "monthly_listeners": 1_500_000, "hype": 42}
    gate = can_receive_inbound_invite(player, npc, context={"weekly_streams": 5200, "has_recent_release": True})
    assert gate["allowed"] is True


def test_player_feat_ask_rejects_absurd_early_fee_and_counters_reasonably():
    player = {
        "id": "p1", "stage_name": "Unknown", "primary_genre": "Pop",
        "fans": 0, "monthly_listeners": 0, "weekly_streams": 0,
        "hype": 0, "reputation": 0,
    }
    npc = {"career_tier": "superstar", "monthly_listeners": 40_000_000, "hype": 60}
    result = evaluate_player_feat_ask(player, 1_000_000, npc_artist=npc, context={"weekly_streams": 0})
    assert result["decision"] == "reject"
    assert result["counter_offer"] <= 1_000
    assert result["profile"]["player_value_ceiling"] <= 1_500


def test_legend_has_legacy_floor_even_when_current_heat_quiet():
    beyonce_like = {
        "name": "Beyoncé", "career_tier": "legend", "tier": "legend",
        "monthly_listeners": 40_000_000, "legacy_score": 195, "catalog_strength": 96,
        "hype": 12, "popularity": 25, "weekly_streams": 0,
    }
    legacy = calculate_legacy_status(beyonce_like)
    heat = calculate_current_heat(beyonce_like, context={"weekly_streams": 0})
    ask = get_npc_outbound_asking_price(beyonce_like, context={"weekly_streams": 0})
    assert legacy.legacy_tier == "legend"
    assert heat.current_heat in {"quiet", "stable", "rising"} or heat.current_heat == "cold"
    assert ask["asking_price"] >= 250_000
    assert ask["legacy"]["protected_legacy"] is True


def test_emerging_hot_artist_can_have_momentary_value_without_legend_floor():
    viral_new = {
        "name": "Viral Newcomer", "career_tier": "emerging", "monthly_listeners": 75_000,
        "fans": 20_000, "hype": 85, "popularity": 72, "weekly_streams": 120_000,
        "legacy_score": 10,
    }
    legacy = calculate_legacy_status(viral_new)
    heat = calculate_current_heat(viral_new, context={"weekly_streams": 120_000})
    ask = get_npc_outbound_asking_price(viral_new, context={"weekly_streams": 120_000})
    assert legacy.legacy_index < 5
    assert heat.current_heat in {"hot", "dominant"}
    assert ask["asking_price"] < 250_000
