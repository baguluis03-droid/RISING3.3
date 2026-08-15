from __future__ import annotations

import json
from pathlib import Path

import collab_economy_reality
import economy_catalog
import festival_contract_runtime
import release_marketing
import streamify_router
from system_agents.economy_agent import assess_transaction

ROOT = Path(__file__).resolve().parents[2]
CANONICAL_STAGES = [
    "unknown", "local", "emerging", "rising", "breakthrough",
    "mainstream", "superstar", "legend",
]


def _catalog() -> dict:
    economy_catalog.reload_economy_catalog()
    return economy_catalog.get_economy_catalog()


def test_f5c_has_all_eight_core_stages_and_no_paid_stage_unlocks():
    catalog = _catalog()
    assert list(catalog["career_stage_bands"].keys()) == CANONICAL_STAGES
    policy = catalog["availability_policy"]
    assert policy["paid_options_visible_at_all_stages"] is True
    assert policy["stage_unlocks_paid_options"] is False
    assert policy["store_cash_bypasses_cash_shortage_only"] is True
    assert policy["store_cash_does_not_bypass_quality_fit_demand_or_booking_rules"] is True
    for domain in ("recording", "playlist_pitch", "space_boost", "release_marketing"):
        pricing = catalog["domain_pricing"][domain]
        assert "min_stage" not in json.dumps(pricing).lower()


def test_wealth_compounding_reference_windows_are_progressive_not_guaranteed():
    milestones = _catalog()["wealth_milestones"]
    assert milestones["100k_to_1m"]["from_cash"] == 100_000
    assert milestones["100k_to_1m"]["to_cash"] == 1_000_000
    assert milestones["1m_to_10m"]["to_cash"] == 10_000_000
    assert milestones["10m_to_100m"]["to_cash"] == 100_000_000
    assert milestones["100m_to_1b"]["to_cash"] == 1_000_000_000
    assert "not guaranteed" in milestones["policy"].lower()


def test_recording_price_ladder_makes_premium_and_legendary_meaningful():
    rec = _catalog()["domain_pricing"]["recording"]
    s, p = rec["studios"], rec["producers"]
    assert s["home"]["cost"] + p["self"]["cost"] == 0
    assert s["local"]["cost"] + p["local"]["cost"] == 4_000
    assert s["premium"]["cost"] + p["hitmaker"]["cost"] == 50_000
    assert s["legendary"]["cost"] + p["legendary"]["cost"] == 250_000
    assert s["legendary"]["cost"] > s["premium"]["cost"] > s["local"]["cost"]
    assert p["legendary"]["cost"] > p["hitmaker"]["cost"] > p["local"]["cost"]


def test_paid_playlist_pitch_is_expensive_while_organic_curation_is_free():
    pricing = _catalog()["domain_pricing"]["playlist_pitch"]
    assert pricing["organic_curation_cost"] == 0
    assert pricing["payment_guarantees_acceptance"] is False
    assert pricing["cost_per_million_reach"] >= 50_000
    assert streamify_router.PITCH_COST_PER_REACH_M == pricing["cost_per_million_reach"]
    playlists = {p["id"]: p for p in streamify_router.EDITORIAL_PLAYLISTS}
    fresh = int(playlists["ed-fresh-finds"]["reach"] / 1_000_000 * streamify_router.PITCH_COST_PER_REACH_M)
    flagship = int(playlists["ed-todays-top"]["reach"] / 1_000_000 * streamify_router.PITCH_COST_PER_REACH_M)
    assert fresh >= 50_000
    assert flagship >= 1_500_000


def test_release_marketing_has_real_escalation_without_buying_success():
    pricing = _catalog()["domain_pricing"]["release_marketing"]
    assert pricing["standard_market_costs"]["USA"] == 85_000
    assert pricing["standard_market_costs"]["Brazil"] == 65_000
    mult = pricing["level_cost_multipliers"]
    assert mult == {"none": 0.0, "light": 0.1, "targeted": 0.35, "standard": 1.0, "heavy": 3.0, "massive": 8.0}
    assert release_marketing.CAMPAIGN_LEVELS["massive"]["conversion_multiplier"] < 1.10
    assert "não compra" in release_marketing.CAMPAIGN_LEVELS["massive"]["risk"].lower()
    global_massive = sum(pricing["standard_market_costs"].values()) * mult["massive"]
    assert 4_000_000 <= global_massive <= 6_000_000


def test_space_is_tactical_and_cheaper_than_full_scale_marketing():
    tiers = _catalog()["domain_pricing"]["space_boost"]["tiers"]
    assert tiers["small"]["cost"] == 2_000
    assert tiers["standard"]["cost"] == 10_000
    assert tiers["major"]["cost"] == 40_000
    assert tiers["major"]["cost"] < _catalog()["domain_pricing"]["release_marketing"]["standard_market_costs"]["USA"]


def test_early_career_keeps_survival_income_but_live_can_overtake_small_jobs():
    early = _catalog()["domain_pricing"]["early_career"]
    avg_job = sum(early["jobs"]["studio_assistant"]) / 2
    avg_local_festival = sum(early["gigs"]["local_festival"]) / 2
    assert 900 <= avg_job <= 1_600
    assert avg_local_festival > avg_job
    # Starting cash still lets the player make at least one credible local recording decision.
    local_recording = _catalog()["domain_pricing"]["recording"]["studios"]["local"]["cost"] + _catalog()["domain_pricing"]["recording"]["producers"]["local"]["cost"]
    assert local_recording <= 5_000


def test_economy_agent_warns_about_stage_scale_but_does_not_stage_block_affordable_spend():
    quote = assess_transaction(
        balance=1_000_000,
        amount=250_000,
        category="recording_cost",
        income=False,
        context={"career_stage": "unknown"},
    )
    assert quote["affordable"] is True
    assert quote["stage"] == "unknown"
    assert quote["stage_scale"] == "transformational_for_stage"
    assert any("não bloqueia" in reason.lower() for reason in quote["reasons"])


def test_collab_fees_scale_to_modern_ladder_without_transferring_npc_fame_to_unknown_player():
    legend = {"career_tier": "legend", "hype": 20, "monthly_listeners": 50_000_000}
    legacy = collab_economy_reality.calculate_legacy_status(legend)
    assert legacy.legacy_floor_value >= 900_000
    unknown = {"fans": 0, "monthly_listeners": 0, "weekly_streams": 0, "hype": 0, "reputation": 0}
    inbound = collab_economy_reality.get_inbound_appearance_offer(unknown, legend, context={"weekly_streams": 0})
    assert inbound["appearance_fee"] <= 2_000


def test_festival_economy_keeps_monument_as_exceptional_festival_and_excludes_special_global_events():
    pricing = _catalog()["domain_pricing"]["festival"]
    assert set(pricing["special_global_events_excluded"]) == {"todo-mundo-no-rio", "halftime-show"}
    artist = {"hype": 100, "legacy": 100}
    def offer(brand: str, base: int, tier: int = 5) -> int:
        return festival_contract_runtime.intelligent_offer_guarantee({
            "festival_brand_id": brand,
            "festival": {"brand_id": brand},
            "billing": "Headliner",
            "tier": tier,
            "guarantee": base,
        }, artist)
    monument = offer("monument-music-festival", 500_000)
    coachella = offer("coachella", 300_000)
    lolla_br = offer("lollapalooza-brasil", 160_000, tier=4)
    assert monument >= 12_000_000
    assert coachella >= 7_500_000
    assert monument > coachella > lolla_br
    brands = json.loads((ROOT / "backend/data/festival_brands_v1.json").read_text(encoding="utf-8"))["brands"]
    ids = {b["id"] for b in brands}
    assert "todo-mundo-no-rio" not in ids
    assert "halftime-show" not in ids


def test_generic_festival_templates_have_more_meaningful_midgame_money():
    events = json.loads((ROOT / "backend/data/events_catalog_v1.json").read_text(encoding="utf-8"))["templates"]
    by_id = {row["id"]: row for row in events}
    assert by_id["future-sound-weekender"]["guarantee"] == 10_000
    assert by_id["new-horizon-festival"]["guarantee"] == 60_000
    assert by_id["skyline-live"]["guarantee"] == 150_000
    assert by_id["skyline-live"]["production_cost"] == 50_000


def test_version_bumped_for_gameplay_balance_change():
    backend = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    expo = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend
    assert expo["version"] == "3.0.67"
    assert expo["android"]["versionCode"] == 67
