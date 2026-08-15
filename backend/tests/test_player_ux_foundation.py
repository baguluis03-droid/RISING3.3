"""Player/UX Foundation + Data Consistency Cleanup — backend tests.

Covers Parts 1, 2, 4, 5, 6 of the foundation-cleanup pass.
"""
from __future__ import annotations

import os
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient
pytest.importorskip("motor", reason="requires Motor/MongoDB integration dependencies")

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "test_database")

from server import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fresh(client):
    r = client.post(
        "/api/game/init",
        json={
            "stage_name": "FoundationStar",
            "genre": "Pop",
            "home_market": "Brazil",
            "age": 22,
            "gender": "Feminino",
        },
    )
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    yield aid, r.json()
    client.post(f"/api/game/reset/{aid}")


# ---------------------------------------------------------------------------
# PART 2 — Creation UX: home_market, age, gender accepted; zero stats start.
# ---------------------------------------------------------------------------
def test_init_persists_extended_fields_and_zero_stats(fresh):
    aid, body = fresh
    a = body["artist"]
    assert a["stage_name"] == "FoundationStar"
    assert a["primary_genre"] == "Pop"
    assert a["home_market"] == "Brazil"
    assert a["age"] == 22
    assert a["gender"] == "Feminino"
    # Zero monthly listeners on fresh save.
    assert a["monthly_listeners"] == 0
    assert a["fans"] == 0
    # Regional popularity dict starts at 0 for every market.
    rp = a.get("regional_popularity") or {}
    assert rp, "regional_popularity missing"
    assert all(int(v) == 0 for v in rp.values()), f"non-zero region: {rp}"
    assert set(rp.keys()) >= {"USA", "Brazil", "Japan", "South Korea"}


def test_init_falls_back_to_usa_for_invalid_home_market(client):
    r = client.post("/api/game/init", json={
        "stage_name": "Drifter", "genre": "Pop", "home_market": "Atlantis"
    })
    assert r.status_code == 200
    aid = r.json()["artist"]["id"]
    try:
        assert r.json()["artist"]["home_market"] == "USA"
    finally:
        client.post(f"/api/game/reset/{aid}")


# ---------------------------------------------------------------------------
# PART 1 — Multi-save listing
# ---------------------------------------------------------------------------
def test_saves_listing_returns_each_save_independently(client):
    a1 = client.post("/api/game/init", json={
        "stage_name": "SlotOneArtist", "genre": "Pop", "home_market": "USA"
    }).json()["artist"]["id"]
    a2 = client.post("/api/game/init", json={
        "stage_name": "SlotTwoArtist", "genre": "Rock", "home_market": "UK"
    }).json()["artist"]["id"]
    try:
        r = client.get("/api/saves")
        assert r.status_code == 200
        saves = r.json()["saves"]
        names = {s["stage_name"]: s for s in saves}
        assert "SlotOneArtist" in names and "SlotTwoArtist" in names
        assert names["SlotOneArtist"]["home_market"] == "USA"
        assert names["SlotTwoArtist"]["home_market"] == "UK"
        # Each save has its own monetary state, not leaked.
        assert names["SlotOneArtist"]["money"] == 5000.0
        assert names["SlotTwoArtist"]["money"] == 5000.0
        # Distinct artist_ids
        assert names["SlotOneArtist"]["artist_id"] != names["SlotTwoArtist"]["artist_id"]
    finally:
        client.post(f"/api/game/reset/{a1}")
        client.post(f"/api/game/reset/{a2}")


# ---------------------------------------------------------------------------
# PART 4 — Listener consistency across ranking and artist page
# ---------------------------------------------------------------------------
def test_monthly_listeners_match_between_top_artists_and_artist_page(client, fresh):
    aid, _ = fresh
    # Make sure top-artists/chart entries exist.
    client.post(f"/api/game/advance-week/{aid}")
    top = client.get(f"/api/world/top-artists/{aid}?limit=10").json()
    sample = next(
        (a for a in top["artists"] if not a.get("is_player") and a.get("npc_id")),
        None,
    )
    assert sample, "No NPC in top artists"
    page = client.get(
        f"/api/world/artist-page/{aid}",
        params={"npc_id": sample["npc_id"]},
    )
    assert page.status_code == 200
    page_artist = page.json()["artist"]
    # The canonical monthly_listeners value must agree between ranking and
    # profile for the same NPC/save/week.
    assert int(page_artist["monthly_listeners"]) == int(sample["monthly_listeners"]), (
        f"Inconsistent listeners for {sample['name']}: "
        f"top={sample['monthly_listeners']} page={page_artist['monthly_listeners']}"
    )


# ---------------------------------------------------------------------------
# PART 5 — Every save gets the full 230 NPC roster
# ---------------------------------------------------------------------------
def test_fresh_save_has_full_roster(client, fresh):
    aid, _ = fresh
    npcs = client.get(f"/api/npcs/{aid}").json()
    # Player Identity Override may remove one NPC if name matches; FoundationStar
    # does not match — expect the full 230.
    assert len(npcs) == 230, f"Expected 230 NPCs, got {len(npcs)}"
    # No duplicates
    slugs = [n.get("slug") for n in npcs if n.get("slug")]
    assert len(set(slugs)) == len(slugs), "Duplicate slugs in roster"


# ---------------------------------------------------------------------------
# PART 6 — Search hits the full roster, accent-insensitive
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("q,expected_substr", [
    ("tayl", "Taylor"),
    ("beyonce", "Beyonc"),     # accent-insensitive
    ("jao", "J"),              # Jão
    ("gusttavo", "Gusttavo Lima"),
])
def test_world_search_finds_artists_case_and_accent_insensitively(client, fresh, q, expected_substr):
    aid, _ = fresh
    r = client.get(f"/api/world/search/{aid}", params={"q": q})
    assert r.status_code == 200
    names = [a["name"] for a in r.json()["artists"]]
    assert any(expected_substr in n for n in names), \
        f"Search '{q}' did not return any artist containing '{expected_substr}': {names}"


def test_world_search_finds_player_by_stage_name(client, fresh):
    aid, body = fresh
    name = body["artist"]["stage_name"]
    r = client.get(f"/api/world/search/{aid}", params={"q": name[:5]})
    assert r.status_code == 200
    out = r.json()["artists"]
    assert any(a.get("is_player") and a["name"] == name for a in out), \
        f"Player not found in search results: {[a['name'] for a in out]}"


def test_world_search_empty_query_returns_empty(client, fresh):
    aid, _ = fresh
    r = client.get(f"/api/world/search/{aid}", params={"q": ""})
    assert r.status_code == 200
    assert r.json()["artists"] == []
