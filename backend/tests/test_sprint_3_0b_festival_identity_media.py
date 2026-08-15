from __future__ import annotations

import json
from pathlib import Path

import festival_identity
import events_system

ROOT = Path(__file__).resolve().parents[1]


def test_festival_brand_catalog_contains_real_major_festivals():
    ids = {b["id"] for b in festival_identity.brands()}
    expected = {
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
    assert expected <= ids
    assert festival_identity.catalog()["language_policy"] == "pt_br_primary_with_industry_terms"


def test_lineup_and_poster_are_persistent_and_use_real_roster_names():
    brand = next(b for b in festival_identity.brands() if b["id"] == "rock-in-rio")
    lineup = festival_identity.build_lineup(brand, year=2026)
    assert len(lineup["headliner"]) >= 2
    assert len(lineup["subheadliner"]) >= 4
    assert all(row["artist_name"] for rows in lineup.values() for row in rows)
    poster = festival_identity.poster_from_lineup(brand, year=2026, event_week=38, lineup=lineup)
    assert poster["version"] == "3.0B-festival-poster-v1"
    assert poster["headliners"] == [row["artist_name"] for row in lineup["headliner"][:3]]
    assert poster["brand_note"].startswith("Identidade visual original")


def test_edition_event_carries_profile_lineup_poster_and_ptbr_policy():
    brand = next(b for b in festival_identity.brands() if b["id"] == "lollapalooza-brasil")
    lineup = festival_identity.build_lineup(brand, year=2026)
    poster = festival_identity.poster_from_lineup(brand, year=2026, event_week=13, lineup=lineup)
    edition = {
        "id": "festival-edition:lollapalooza-brasil:2026",
        "brand": brand,
        "profile": {"id": "festival:lollapalooza-brasil", "handle": "@lollabr"},
        "year": 2026,
        "event_week": 13,
        "lineup": lineup,
        "poster": poster,
    }
    event = festival_identity.edition_to_event(edition, "artist_1", current_week=1)
    assert event["annual_festival"] is True
    assert event["festival"]["profile_id"] == "festival:lollapalooza-brasil"
    assert event["poster"]["headliners"]
    assert event["lineup"]["headliner"]
    assert event["accepts_applications"] is True


def test_player_booking_enters_correct_lineup_bucket_and_refreshes_poster():
    brand = next(b for b in festival_identity.brands() if b["id"] == "primavera-sound")
    lineup = festival_identity.build_lineup(brand, year=2026)
    event = festival_identity.edition_to_event({
        "id": "festival-edition:primavera-sound:2026",
        "brand": brand,
        "profile": {"id": "festival:primavera-sound", "handle": "@primaverasound"},
        "year": 2026,
        "event_week": 23,
        "lineup": lineup,
        "poster": festival_identity.poster_from_lineup(brand, year=2026, event_week=23, lineup=lineup),
    }, "artist_1", current_week=1)
    event["billing"] = "Rising Stage"
    festival = festival_identity.add_player_to_lineup(event, {"id": "artist_1", "stage_name": "Mateus Star", "primary_genre": "Pop", "home_market": "Brazil"})
    assert any(row.get("is_player") and row.get("artist_name") == "Mateus Star" for row in festival["lineup"]["featured"])
    assert "Mateus Star" in festival["poster"]["featured"]


def test_events_system_version_and_language_contract():
    assert events_system.EVENTS_SYSTEM_VERSION.startswith("3.0D")
    assert "3.0B-festival-identity-lineup-media-v1" in Path("docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    source = Path("backend/events_system.py").read_text(encoding="utf-8")
    assert "Inscrições abertas" in source
    assert "cachê" in source
    assert "lineup" in source
    assert "manager_pitch_enabled" in source
