from __future__ import annotations

import festival_identity
import monumentum_awards


def _brand(year: int):
    return festival_identity.materialize_brand_for_year(
        festival_identity.brand_by_id("monument-music-festival"), year
    )


def _artists():
    rows = festival_identity.roster()[:40]
    for index, row in enumerate(rows):
        row = dict(row)
        row.update({
            "cultural_impact": 55 + (index % 40),
            "quality_score": 60 + (index % 35),
            "live_score": 58 + (index % 38),
            "era_consistency": 50 + (index % 45),
            "era_momentum": 52 + (index % 43),
        })
        rows[index] = row
    return rows


def test_awards_only_activate_on_every_second_monumentum_edition():
    normal = monumentum_awards.build_awards_edition(_brand(2028), edition_year=2028, artists=_artists())
    special = monumentum_awards.build_awards_edition(_brand(2032), edition_year=2032, artists=_artists())
    assert normal["active"] is False
    assert special["active"] is True
    assert special["era_window"] == {"start_year": 2024, "end_year": 2031, "years": 8}
    assert special["ceremony_day"] == 3


def test_release_categories_do_not_fabricate_missing_albums_or_songs():
    result = monumentum_awards.build_awards_edition(_brand(2032), edition_year=2032, artists=_artists(), era_records=[])
    categories = {row["id"]: row for row in result["categories"]}
    assert categories["artist-of-the-era"]["available"] is True
    assert categories["album-of-the-era"]["available"] is False
    assert categories["song-of-the-era"]["available"] is False
    assert categories["performance-of-the-era"]["available"] is False


def test_real_era_records_create_deterministic_release_and_performance_winners():
    artists = _artists()
    owner = artists[0]
    records = [
        {"id": "album-a", "record_type": "release", "release_type": "album", "title": "Era One", "artist_id": owner["id"], "artist_name": owner.get("display_name"), "year": 2029, "quality_score": 97, "cultural_impact": 96, "commercial_score": 92},
        {"id": "song-a", "record_type": "release", "release_type": "single", "title": "World Song", "artist_id": owner["id"], "artist_name": owner.get("display_name"), "year": 2030, "quality_score": 96, "cultural_impact": 98, "commercial_score": 95},
        {"id": "show-a", "record_type": "performance", "performance_title": "Global Stadium Night", "artist_id": owner["id"], "artist_name": owner.get("display_name"), "year": 2031, "live_score": 100, "cultural_impact": 95, "quality_score": 97},
    ]
    one = monumentum_awards.build_awards_edition(_brand(2032), edition_year=2032, artists=artists, era_records=records)
    two = monumentum_awards.build_awards_edition(_brand(2032), edition_year=2032, artists=artists, era_records=records)
    categories = {row["id"]: row for row in one["categories"]}
    assert categories["album-of-the-era"]["winner"]["candidate_id"] == "album-a"
    assert categories["song-of-the-era"]["winner"]["candidate_id"] == "song-a"
    assert categories["performance-of-the-era"]["winner"]["candidate_id"] == "show-a"
    assert one == two


def test_vanguard_is_unique_and_show_is_full_original_60_to_75_minutes():
    first = monumentum_awards.build_awards_edition(_brand(2032), edition_year=2032, artists=_artists())
    vanguard = first["vanguard"]
    assert vanguard is not None
    assert 60 <= vanguard["show"]["duration_minutes"] <= 75
    assert vanguard["show"]["is_full_show"] is True
    assert vanguard["show"]["is_tour_set"] is False
    prior = [{"vanguard": {"artist_id": vanguard["artist_id"]}}]
    second = monumentum_awards.build_awards_edition(_brand(2040), edition_year=2040, artists=_artists(), prior_awards=prior)
    assert second["vanguard"]["artist_id"] != vanguard["artist_id"]
    assert second["integrity"]["ok"] is True


def test_materialized_awards_edition_exposes_modular_program_truth():
    special = _brand(2032)
    assert special["awards_program"]["enabled"] is True
    assert special["awards_program"]["separate_from_general_awards"] is True
    assert special["awards_program"]["vanguard_show_minutes"] == [60, 75]
    normal = _brand(2028)
    assert normal["awards_program"] == {"enabled": False}


def test_career_impacts_keep_vanguard_above_regular_award():
    award = monumentum_awards.career_impacts_for_award("artist-of-the-era")
    vanguard = monumentum_awards.career_impacts_for_award("monumentum-vanguard", is_vanguard=True)
    assert vanguard["legacy"] > award["legacy"]
    assert vanguard["prestige"] > award["prestige"]
