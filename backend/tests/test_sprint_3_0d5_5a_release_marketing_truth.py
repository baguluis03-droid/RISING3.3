from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import game_loop_router
import release_marketing


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _artist(**overrides):
    base = {
        "id": "player-1",
        "stage_name": "New Artist",
        "fans": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "regional_popularity": {},
        "home_market": "Brazil",
        "skills": {},
    }
    base.update(overrides)
    return base


def _release(**overrides):
    base = {
        "id": "release-1",
        "artist_id": "player-1",
        "title": "Discovery Song",
        "status": "released",
        "release_week": 10,
        "marketing_model_version": release_marketing.MARKETING_MODEL_VERSION,
        "marketing_regions": [],
        "marketing_channels": [],
        "marketing_saturation_by_market": {},
        "campaigns": [],
        "avg_quality": 60,
    }
    base.update(overrides)
    return base


def test_campaign_catalog_has_five_paid_intensities_plus_no_campaign():
    levels = release_marketing.CAMPAIGN_LEVELS
    assert set(levels) == {"none", "light", "targeted", "standard", "heavy", "massive"}
    assert len([row for row in levels.values() if row["id"] != "none"]) == 5
    assert levels["massive"]["risk"].lower().find("não compra viralização") >= 0


def test_standard_campaign_cost_matches_brazil_and_usa_product_truth():
    brazil = release_marketing.campaign_quote(
        level="standard", markets=["Brazil"], artist=_artist(), balance=100_000
    )
    brazil_usa = release_marketing.campaign_quote(
        level="standard", markets=["Brazil", "USA"], artist=_artist(), balance=100_000
    )
    assert brazil["total_cost"] == 65_000
    assert brazil_usa["total_cost"] == 150_000
    assert [row["cost"] for row in brazil_usa["market_costs"]] == [65_000, 85_000]


def test_unknown_artist_can_buy_discovery_but_does_not_receive_guaranteed_success():
    quote = release_marketing.campaign_quote(
        level="standard", markets=["USA"], artist=_artist(), balance=100_000
    )
    assert quote["estimated_paid_reach"] > 0
    assert quote["average_familiarity"] == 0
    assert quote["market_costs"][0]["projected_trials"] > 0

    campaign = release_marketing.build_campaign_record(
        release=_release(), artist=_artist(), level="standard", markets=["USA"], current_week=10
    )
    bad = _release(avg_quality=25, campaigns=[campaign])
    good = _release(avg_quality=85, campaigns=[campaign])
    bad_streams = game_loop_router.calc_streams(bad, _artist(), 0, return_details=True)["streams"]
    good_streams = game_loop_router.calc_streams(good, _artist(), 0, return_details=True)["streams"]
    assert bad_streams > 0
    assert good_streams > bad_streams


def test_repeated_campaigns_lose_efficiency_from_saturation():
    first = release_marketing.campaign_quote(
        level="heavy", markets=["Brazil"], artist=_artist(), release=_release()
    )
    saturated_release = _release(
        marketing_saturation_by_market={"Brazil": first["market_costs"][0]["saturation_after"]}
    )
    second = release_marketing.campaign_quote(
        level="heavy", markets=["Brazil"], artist=_artist(), release=saturated_release
    )
    assert second["total_cost"] == first["total_cost"]
    assert second["estimated_paid_reach"] < first["estimated_paid_reach"]
    assert second["market_costs"][0]["saturation_before"] > 0


def test_post_release_campaign_has_duration_and_expires():
    release = _release(release_week=3)
    campaign = release_marketing.build_campaign_record(
        release=release, artist=_artist(), level="targeted", markets=["Brazil"], current_week=10
    )
    assert campaign["phase"] == "post_release"
    assert campaign["duration_weeks"] == 2
    active = release_marketing.active_campaign_effect({**release, "campaigns": [campaign]}, _artist(), 10)
    ended = release_marketing.active_campaign_effect({**release, "campaigns": [campaign]}, _artist(), 12)
    assert active["paid_reach"] > 0
    assert ended["paid_reach"] == 0


def test_specialized_actions_remain_in_their_own_systems():
    wizard = read("frontend/app/release-wizard.tsx")
    detail = read("frontend/app/release-detail.tsx")
    streamify = read("frontend/app/social/streamify.tsx")
    space = read("backend/space_module.py")
    releases = read("backend/releases_router.py")

    assert "Plano de divulgação" in wizard
    assert "Playlist Pitch continua no Streamify" in wizard
    assert "marketing_channels: []" in wizard
    assert "Playlist Pitching" not in wizard
    assert "Radio Push" not in wizard
    assert "Influencer Challenge" not in wizard
    assert "Iniciar nova campanha" in detail
    assert "releaseCampaignQuote" in detail
    assert "PromoteTab" in streamify and "onPitch" in streamify
    assert '"space_promotion_spend": cost' in space
    assert '"marketing_spend": cost' not in space
    assert '"marketing_channels": []' in releases


def test_press_uses_active_weekly_reach_not_permanent_cumulative_spend():
    press = read("backend/press_media_system.py")
    assert 'release.get("marketing_paid_reach_week")' in press
    assert '"marketing_spend": 0.0' in press


def test_inactive_week_does_not_erase_last_meaningful_campaign_report():
    loop = read("backend/game_loop_router.py")
    assert 'if int(marketing_effect.get("paid_reach") or 0) > 0:' in loop
    assert 'release_set["marketing_last_report"] = marketing_report' in loop


def test_marketing_campaigns_have_save_scoped_indexes_and_unique_request_key():
    world = read("backend/world_engine_sim.py")
    registry = read("backend/save_scope_registry.py")
    assert 'db.marketing_campaigns.create_index(' in world
    assert '[("artist_id", 1), ("release_id", 1), ("request_id", 1)], unique=True' in world
    assert '"marketing_campaigns"' in registry
