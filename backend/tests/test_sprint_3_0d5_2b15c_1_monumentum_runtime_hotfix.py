from pathlib import Path

import festival_identity


ROOT = Path(__file__).resolve().parents[2]


def _edition(year: int = 2028):
    brand = festival_identity.materialize_brand_for_year(
        festival_identity.brand_by_id("monument-music-festival"), year
    )
    return {
        "id": f"festival-edition:monument-music-festival:{year}",
        "brand": brand,
        "profile": {"id": "festival:monument-music-festival", "handle": "@monumentumfestival"},
        "year": year,
        "event_week": 120,
        "lineup": {
            "headliner": [{"npc_id": "npc-a", "artist_name": "Artist A", "slot": "headliner"}],
            "featured": [{"npc_id": "npc-b", "artist_name": "Artist B", "slot": "featured"}],
        },
        "schedule": {},
        "poster": {},
    }


def test_monumentum_edition_can_be_converted_to_catalog_event_without_http_500_nameerror():
    event = festival_identity.edition_to_event(_edition(), "player-hotfix", current_week=2)

    assert event["special_event_type"] == "monumentum"
    assert event["festival"]["brand_id"] == "monument-music-festival"
    assert event["festival"]["lineup"]["headliner"][0]["artist_name"] == "Artist A"
    assert isinstance(event["festival"]["monumentum_lineup_audit"], dict)
    assert event["lineup"] == event["festival"]["lineup"]


def test_monumentum_event_conversion_is_defensive_against_malformed_saved_lineup():
    edition = _edition()
    edition["lineup"] = ["legacy-invalid-shape"]

    event = festival_identity.edition_to_event(edition, "player-hotfix", current_week=2)

    assert event["lineup"] == {}
    assert event["festival"]["lineup"] == {}
    assert event["festival"]["monumentum_lineup_audit"]["selected"] == 0


def test_full_qa_preserves_frontend_report_and_visual_qa_has_events_preflight():
    bat = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8")
    visual = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")

    assert bat.index("local_visual_qa.py") < bat.index("local_backend_qa.py")
    assert "goto RUN_BACKEND" in bat
    assert 'set "VISUAL_EXIT=!ERRORLEVEL!"' in bat
    assert 'set "BACKEND_EXIT=!ERRORLEVEL!"' in bat
    assert 'api.get(f"/events/{artist_id}")' in visual
    assert "Events API preflight" in visual
    assert "fatal_patterns" in visual


def test_awards_runtime_is_exposed_and_uses_the_curated_vanguard_artist():
    import monumentum_awards

    brand = festival_identity.materialize_brand_for_year(
        festival_identity.brand_by_id("monument-music-festival"), 2032
    )
    artists = [
        {
            "id": "npc-vanguard",
            "stage_name": "Vanguard Star",
            "popularity": 95,
            "reputation": 96,
            "cultural_impact": 94,
            "quality": 93,
            "live_score": 95,
            "legacy_score": 97,
        },
        {
            "id": "npc-other",
            "stage_name": "Other Star",
            "popularity": 90,
            "reputation": 89,
            "cultural_impact": 88,
            "quality": 87,
            "live_score": 86,
            "legacy_score": 85,
        },
    ]
    awards = monumentum_awards.build_awards_edition(
        brand,
        edition_year=2032,
        artists=artists,
        preferred_vanguard_artist_id="npc-vanguard",
    )
    edition = _edition(2032)
    edition["lineup"]["vanguard"] = [
        {"npc_id": "npc-vanguard", "artist_name": "Vanguard Star", "slot": "vanguard"}
    ]
    edition["monumentum_awards"] = awards

    event = festival_identity.edition_to_event(edition, "player-hotfix", current_week=2)

    assert awards["active"] is True
    assert awards["vanguard"]["artist_id"] == "npc-vanguard"
    assert awards["vanguard"]["artist_name"] == "Vanguard Star"
    assert event["monumentum_awards"]["vanguard"]["artist_id"] == "npc-vanguard"
    assert event["festival"]["monumentum_awards"] == event["monumentum_awards"]


def test_vanguard_is_persisted_in_multi_edition_memory_and_cannot_repeat():
    import festival_legacy_runtime

    memory = festival_legacy_runtime.build_lineup_memory(
        [
            {
                "year": 2032,
                "lineup": {
                    "vanguard": [
                        {"npc_id": "npc-vanguard", "artist_name": "Vanguard Star", "slot": "vanguard"}
                    ]
                },
            }
        ],
        current_year=2040,
    )
    brand = festival_identity.materialize_brand_for_year(
        festival_identity.brand_by_id("monument-music-festival"), 2040
    )
    candidate = {
        "id": "npc-vanguard",
        "display_name": "Vanguard Star",
        "main_genre": "Pop",
        "home_market": "USA",
        "base_tier": "legend",
        "popularity_base": 99,
        "monthly_listeners_base": 100_000_000,
        "legacy_score_seed": 99,
        "current_heat_seed": 90,
        "reputation": 99,
    }

    score = festival_identity.monumentum_score_breakdown(
        candidate,
        brand,
        slot="vanguard",
        year=2040,
        lineup_memory=memory,
    )

    assert "vanguard" in memory["artists"]["npc-vanguard"]["slots"]
    assert memory["editions"][0]["vanguard_ids"] == ["npc-vanguard"]
    assert score["blocked"] is True


def test_curated_vanguard_remains_the_awards_vanguard_even_outside_top_five_artist_nominees():
    import monumentum_awards

    brand = festival_identity.materialize_brand_for_year(
        festival_identity.brand_by_id("monument-music-festival"), 2032
    )
    artists = [
        {
            "id": f"npc-elite-{index}",
            "stage_name": f"Elite {index}",
            "popularity": 100 - index,
            "reputation": 100 - index,
            "cultural_impact": 100 - index,
            "quality": 100 - index,
            "live_score": 100 - index,
            "legacy_score": 100 - index,
        }
        for index in range(7)
    ]
    artists.append({
        "id": "npc-curated-vanguard",
        "stage_name": "Curated Vanguard",
        "popularity": 55,
        "reputation": 58,
        "cultural_impact": 60,
        "quality": 62,
        "live_score": 64,
        "legacy_score": 66,
    })

    awards = monumentum_awards.build_awards_edition(
        brand,
        edition_year=2032,
        artists=artists,
        nominee_count=5,
        preferred_vanguard_artist_id="npc-curated-vanguard",
    )

    artist_nominee_ids = {
        row["artist_id"]
        for row in next(category for category in awards["categories"] if category["id"] == "artist-of-the-era")["nominees"]
    }
    assert "npc-curated-vanguard" not in artist_nominee_ids
    assert awards["vanguard"]["artist_id"] == "npc-curated-vanguard"


def test_fictitious_progression_catalog_keeps_monumentum_outside_regular_ladder():
    catalog = festival_identity._load_json(
        ROOT / "backend/data/events_catalog_v1.json", {}
    )
    progression = catalog["progression_contract"]

    assert progression["fictitious_festival_count"] == 4
    assert progression["regular_fictitious_festival_count"] == 4
    assert progression["canonical_special_event"] == "monument-music-festival"
    assert progression["canonical_special_event_profile"]["regular_ladder_member"] is False
    assert [row["name"] for row in progression["ladder"]] == [
        "Future Sound Weekender",
        "Pulse District",
        "New Horizon Festival",
        "Skyline Live",
    ]
