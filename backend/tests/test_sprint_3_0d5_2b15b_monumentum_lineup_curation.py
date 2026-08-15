from __future__ import annotations

import festival_identity
import festival_legacy_runtime


def _brand_for(year: int):
    base = festival_identity.brand_by_id("monument-music-festival")
    return festival_identity.materialize_brand_for_year(base, year)


def test_monumentum_normal_lineup_respects_roster_safe_curation_policy():
    brand = _brand_for(2028)
    lineup = festival_identity.build_lineup(
        brand,
        year=2028,
        event_week=120,
        artists=festival_identity.roster(),
        edition_id="monumentum-2028",
        lineup_memory={},
    )
    audit = festival_identity.monumentum_lineup_audit(brand, lineup)
    assert audit["ok"] is True
    assert audit["selected"] == 24
    assert 3 <= audit["host_count"] <= 6
    assert audit["debut_count"] >= 8
    assert max(audit["genre_counts"].values()) <= 8
    assert len(lineup["headliner"]) == 5


def test_monumentum_awards_lineup_is_smaller_and_keeps_diversity():
    brand = _brand_for(2032)
    lineup = festival_identity.build_lineup(
        brand,
        year=2032,
        event_week=328,
        artists=festival_identity.roster(),
        edition_id="monumentum-2032",
        lineup_memory={},
    )
    audit = festival_identity.monumentum_lineup_audit(brand, lineup)
    assert audit["ok"] is True
    assert audit["selected"] == 12
    assert 2 <= audit["host_count"] <= 4
    assert audit["debut_count"] >= 4
    assert max(audit["genre_counts"].values()) <= 4
    assert len(lineup["vanguard"]) == 1
    assert len(lineup["headliner"]) == 2


def test_previous_headliners_do_not_repeat_in_the_next_monumentum_edition():
    artists = festival_identity.roster()
    first_brand = _brand_for(2028)
    first_lineup = festival_identity.build_lineup(
        first_brand,
        year=2028,
        event_week=120,
        artists=artists,
        edition_id="monumentum-2028",
        lineup_memory={},
    )
    memory = festival_legacy_runtime.build_lineup_memory(
        [{"year": 2028, "lineup": first_lineup}],
        current_year=2032,
    )
    second_brand = _brand_for(2032)
    second_lineup = festival_identity.build_lineup(
        second_brand,
        year=2032,
        event_week=328,
        artists=artists,
        edition_id="monumentum-2032",
        lineup_memory=memory,
    )
    previous = {row["npc_id"] for row in first_lineup["headliner"]}
    current = {row["npc_id"] for row in second_lineup["headliner"]}
    assert previous.isdisjoint(current)


def test_vanguard_is_one_time_per_artist():
    artist = festival_identity.roster()[0]
    npc_id = str(artist["id"])
    memory = {
        "artists": {
            npc_id: {
                "appearances": 1,
                "slots": ["vanguard"],
                "latest_slot": "vanguard",
                "latest_year": 2032,
            }
        },
        "editions": [],
    }
    score = festival_identity.monumentum_score_breakdown(
        artist,
        _brand_for(2040),
        slot="vanguard",
        year=2040,
        lineup_memory=memory,
    )
    assert score["blocked"] is True
    assert any("não se repete" in reason for reason in score["reasons"])
