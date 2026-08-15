import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_catalog_has_one_featured_hero_and_compact_cards():
    source = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    assert 'testID="festival-featured-hero"' in source
    assert 'testID="festival-horizontal-list"' in source
    assert 'festival-compact-' in source
    assert "FeaturedFestivalCard" in source
    assert "CompactFestivalCard" in source
    assert "VER DETALHES" in source
    assert "Explorar festival" not in source


def test_remote_test_assets_are_config_driven_and_replaceable():
    payload = json.loads((ROOT / "backend/data/festival_brands_v1.json").read_text(encoding="utf-8"))
    assert payload["remote_asset_policy"] == "local_illustrated_assets_for_featured_and_detail_remote_photo_fallback_for_compact_cards"
    brands = {row["id"]: row for row in payload["brands"]}
    for key in ("coachella", "rock-in-rio", "tomorrowland"):
        identity = brands[key]["identity"]
        assert identity["hero_url"].startswith("https://")
        assert identity["asset_mode"] in {"remote_test_url", "local_illustrated_hero"}
        if identity["asset_mode"] == "local_illustrated_hero":
            assert identity.get("local_asset_ready") is True
            assert identity.get("local_hero_key")
    assert brands["coachella"]["identity"]["logo_url"].startswith("https://")


def test_current_catalog_assets_override_old_saved_edition_brand():
    source = (ROOT / "backend/festival_identity.py").read_text(encoding="utf-8")
    assert "current_brand_base = next" in source
    assert 'brand["identity"] = {' in source
    assert '"visual": visual' in source


def test_visual_qa_targets_new_catalog_copy():
    qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert '"Todos os festivais"' in qa
    assert '"VER DETALHES"' in qa
