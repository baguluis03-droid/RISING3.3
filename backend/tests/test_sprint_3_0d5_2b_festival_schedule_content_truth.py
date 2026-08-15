from __future__ import annotations

import hashlib
import json
from pathlib import Path

import festival_identity
import festival_truth_contract as truth

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
BRAND_IDS = {
    "coachella",
    "lollapalooza",
    "lollapalooza-brasil",
    "rock-in-rio",
    "glastonbury",
    "primavera-sound",
    "rolling-loud",
    "summer-sonic",
    "tomorrowland",
}


def _catalog() -> dict:
    return json.loads((BACKEND / "data/festival_brands_v1.json").read_text(encoding="utf-8"))


def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _row(name: str, npc_id: str, slot: str, duration: int | None = None) -> dict:
    row = {
        "artist_type": "npc",
        "npc_id": npc_id,
        "artist_name": name,
        "slot": slot,
    }
    if duration is not None:
        row["duration_minutes"] = duration
    return row


def test_all_nine_brands_publish_unique_backend_owned_content():
    payload = _catalog()
    assert payload["content_contract_version"] == truth.FESTIVAL_CONTENT_VERSION
    brands = [row for row in payload["brands"] if row["id"] in BRAND_IDS]
    assert {row["id"] for row in brands} == BRAND_IDS
    for brand in brands:
        presentation = brand.get("presentation") or {}
        info = brand.get("institutional_info") or {}
        history = brand.get("institutional_history") or {}
        assert presentation.get("version") == truth.FESTIVAL_CONTENT_VERSION
        assert presentation.get("content_source") == "festival_brand_catalog"
        assert presentation.get("frontend_fallback_policy") == "explicit_unavailable_only"
        assert presentation.get("subtitle")
        assert len(str(presentation.get("description"))) >= 120
        assert len(presentation.get("highlights") or []) == 4
        assert (presentation.get("official_media") or {}).get("video_available") is False
        assert len(info.get("experiences") or []) == 4
        assert len(history.get("moments") or []) >= 5
        assert history.get("content_source") == "festival_brand_catalog"
    assert len({_hash(row["presentation"]) for row in brands}) == 9
    assert len({_hash(row["institutional_info"]["experiences"]) for row in brands}) == 9
    assert len({_hash(row["institutional_history"]["moments"]) for row in brands}) == 9


def test_every_official_brand_has_a_local_hero_and_visual_mapping():
    payload = _catalog()
    visuals = (FRONTEND / "src/festivalVisuals.ts").read_text(encoding="utf-8")
    for brand in payload["brands"]:
        brand_id = brand["id"]
        identity = brand.get("identity") or {}
        assert identity.get("local_asset_ready") is True
        if brand_id == "monument-music-festival":
            assert identity.get("local_hero_key") == "monumentum-music-festival"
            assert brand_id in visuals
            continue
        assert identity.get("local_hero_key") == brand_id
        suffix = ".png" if brand_id == "coachella" else ".jpg"
        asset = FRONTEND / "assets/festivals/heroes" / f"{brand_id}{suffix}"
        assert asset.exists(), brand_id
        assert asset.stat().st_size > 25_000, brand_id
        assert brand_id in visuals


def test_dense_real_lineups_have_no_stage_interval_conflicts_for_all_brands():
    roster = festival_identity.roster()
    for brand in festival_identity.brands():
        lineup = festival_identity.build_lineup(brand, year=2026, artists=roster)
        schedule = truth.build_schedule(
            brand,
            lineup,
            year=2026,
            event_week=int((brand.get("week_window") or [20])[0]),
        )
        report = truth.schedule_integrity_report(schedule)
        assert report["ok"] is True, (brand["id"], report)
        assert report["conflicts"] == []
        assert report["duplicate_artists"] == []
        assert schedule["version"] == truth.FESTIVAL_SCHEDULE_VERSION
        assert schedule["integrity"]["ok"] is True
        for entry in schedule["entries"]:
            assert entry["end_minutes"] == entry["start_minutes"] + entry["duration_minutes"]
            assert entry["changeover_minutes"] == truth.SCHEDULE_CHANGEOVER_MINUTES
            assert entry["end_time"]


def test_legacy_overlapping_schedule_is_repaired_but_valid_slots_are_preserved():
    brand = festival_identity.brand_by_id("rolling-loud")
    lineup = {
        "featured": [
            _row("Alpha", "alpha", "featured", 60),
            _row("Beta", "beta", "featured", 60),
            _row("Gamma", "gamma", "featured", 45),
        ]
    }
    stages = truth.brand_stages(brand)
    existing = {
        "version": "3.0D1-persisted-schedule-v1",
        "entries": [
            {
                "artist_key": "npc:alpha",
                "day_index": 0,
                "stage_id": stages[1]["id"],
                "start_minutes": 18 * 60,
                "duration_minutes": 60,
            },
            {
                "artist_key": "npc:beta",
                "day_index": 0,
                "stage_id": stages[1]["id"],
                "start_minutes": 18 * 60 + 30,
                "duration_minutes": 60,
            },
            {
                "artist_key": "npc:gamma",
                "day_index": 1,
                "stage_id": stages[2]["id"],
                "start_minutes": 17 * 60,
                "duration_minutes": 45,
            },
        ],
    }
    schedule = truth.build_schedule(brand, lineup, year=2026, event_week=28, existing_schedule=existing)
    by_key = {row["artist_key"]: row for row in schedule["entries"]}
    assert (by_key["npc:alpha"]["day_index"], by_key["npc:alpha"]["stage_id"], by_key["npc:alpha"]["start_minutes"]) == (0, stages[1]["id"], 18 * 60)
    assert (by_key["npc:gamma"]["day_index"], by_key["npc:gamma"]["stage_id"], by_key["npc:gamma"]["start_minutes"]) == (1, stages[2]["id"], 17 * 60)
    assert by_key["npc:beta"]["start_minutes"] != 18 * 60 + 30
    assert truth.schedule_integrity_report(schedule)["ok"] is True


def test_negotiated_player_duration_is_written_into_the_canonical_schedule():
    brand = festival_identity.brand_by_id("summer-sonic")
    lineup = {"headliner": [_row("NPC Headliner", "npc-head", "headliner", 90)]}
    base = truth.build_schedule(brand, lineup, year=2026, event_week=33)
    event = {
        "id": "summer-player",
        "event_week": 33,
        "set_duration_minutes": 77,
        "billing": "Main Stage",
        "festival": {
            "brand_id": "summer-sonic",
            "edition_year": 2026,
            "lineup": lineup,
            "schedule": base,
        },
        "lineup": lineup,
        "schedule": base,
    }
    updated = festival_identity.add_player_to_lineup(
        event,
        {"id": "player", "stage_name": "Player", "home_market": "Japan"},
    )
    player = next(row for row in updated["schedule"]["entries"] if row["is_player"])
    assert player["duration_minutes"] == 77
    assert truth.schedule_integrity_report(updated["schedule"])["ok"] is True


def test_brand_migration_and_read_contract_include_content_truth():
    brand = festival_identity.brand_by_id("lollapalooza-brasil")
    patch = festival_identity.festival_brand_truth_migration({}, brand)
    assert patch["festival_content_migrated"] is True
    assert patch["festival_content_version"] == truth.FESTIVAL_CONTENT_VERSION
    view = truth.institutional_brand_view(brand)
    assert view["presentation"]["content_source"] == "festival_brand_catalog"
    assert view["presentation"]["description"] == brand["presentation"]["description"]


def test_frontend_consumes_canonical_copy_and_has_no_cenographic_history_controls():
    detail = (FRONTEND / "app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "canonicalFestivalCopy(festivalBrand.presentation)" in detail
    assert "const FESTIVAL_COPY: Record<string, FestivalCopy> = {};" in detail
    assert "const FESTIVAL_HISTORY_PROFILES: Record<string, FestivalHistoryProfile> = {};" in detail
    assert "const FESTIVAL_INFO_PROFILES: Record<string, FestivalInfoProfile> = {};" in detail
    assert "frontend never" not in detail.lower()  # guard against placeholder comments replacing behavior
    assert "setSelectedEdition(edition)" in detail
    assert "SNAPSHOT IMUTÁVEL DA EDIÇÃO" in detail
    assert "MÍDIA INSTITUCIONAL INDISPONÍVEL" in detail
    assert 'Alert.alert("Vídeo oficial", "O player de vídeo será ativado' not in detail
    assert "editionYear - profile.foundedYear + 1" not in detail
    assert "SNAPSHOT PERSISTIDO" in detail


def test_version_and_documentation_are_current_without_removing_history():
    backend_version = (BACKEND / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (FRONTEND / "src/version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D5.2B"' in backend_version
    assert 'APP_VERSION = "3.0D5.2B"' in frontend_version
    assert 'APP_VERSION = "3.0D5.2A"' in backend_version
    assert 'APP_VERSION = "3.0D5.2A"' in frontend_version
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D5.2B-festival-truth-contract-v2"' in backend_version
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D5.2B-festival-truth-contract-v2"' in frontend_version
    assert (ROOT / "docs/SPRINT_3_0D5_2B_FESTIVAL_SCHEDULE_CONTENT_TRUTH_CLOSURE.md").exists()
    assert (ROOT / "docs/qa/QA_3_0D5_2B_FESTIVAL_SCHEDULE_CONTENT_TRUTH.md").exists()
