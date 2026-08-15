"""HTTP-based regression for the Player/UX Foundation pass.

Mirrors /app/backend/tests/test_player_ux_foundation.py but targets the
public preview URL so we exercise the same routing as the mobile app.
"""
from __future__ import annotations

import os
import time

import pytest
import requests

BASE = os.environ.get("EXPO_BACKEND_URL", "https://rising-three.preview.emergentagent.com").rstrip("/")
API = f"{BASE}/api"

TIMEOUT = 30


def _init(stage_name: str, **extra):
    payload = {"stage_name": stage_name, "genre": "Pop"}
    payload.update(extra)
    r = requests.post(f"{API}/game/init", json=payload, timeout=TIMEOUT)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:200]}"
    return r.json()


def _reset(aid: str):
    try:
        requests.post(f"{API}/game/reset/{aid}", timeout=TIMEOUT)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# PART 2 — Creation UX
# ---------------------------------------------------------------------------
def test_init_persists_extended_fields_and_zero_stats():
    body = _init(
        "HttpFoundationStar",
        home_market="Brazil",
        age=22,
        gender="Feminino",
    )
    aid = body["artist"]["id"]
    try:
        a = body["artist"]
        assert a["stage_name"] == "HttpFoundationStar"
        assert a["primary_genre"] == "Pop"
        assert a["home_market"] == "Brazil"
        assert a["age"] == 22
        assert a["gender"] == "Feminino"
        assert a["monthly_listeners"] == 0
        assert a["fans"] == 0
        rp = a.get("regional_popularity") or {}
        assert rp, "regional_popularity missing"
        expected = {
            "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
            "Africa", "Asia", "Japan", "South Korea", "Oceania",
        }
        assert expected.issubset(rp.keys()), f"missing markets: {expected - set(rp.keys())}"
        assert all(int(v) == 0 for v in rp.values()), f"non-zero region: {rp}"
    finally:
        _reset(aid)


def test_init_falls_back_to_usa_for_invalid_home_market():
    body = _init("HttpDrifter", home_market="Atlantis")
    aid = body["artist"]["id"]
    try:
        assert body["artist"]["home_market"] == "USA"
    finally:
        _reset(aid)


# ---------------------------------------------------------------------------
# PART 1 — Multi-save listing
# ---------------------------------------------------------------------------
def test_saves_listing_returns_each_save_independently():
    # Use unique names to avoid colliding with prior runs / external state.
    suffix = str(int(time.time() * 1000))[-6:]
    n1 = f"HttpSlotOne_{suffix}"
    n2 = f"HttpSlotTwo_{suffix}"
    a1 = _init(n1, home_market="USA")["artist"]["id"]
    a2 = _init(n2, home_market="UK", genre="Rock")["artist"]["id"]
    try:
        r = requests.get(f"{API}/saves", timeout=TIMEOUT)
        assert r.status_code == 200, r.text[:200]
        saves = r.json()["saves"]
        by_aid = {s["artist_id"]: s for s in saves}
        assert a1 in by_aid and a2 in by_aid, "freshly-created saves missing from listing"
        s1, s2 = by_aid[a1], by_aid[a2]
        assert s1["stage_name"] == n1
        assert s2["stage_name"] == n2
        assert s1["home_market"] == "USA"
        assert s2["home_market"] == "UK"
        assert s1["money"] == 5000.0, f"slot1 money={s1['money']}"
        assert s2["money"] == 5000.0, f"slot2 money={s2['money']}"
        assert s1["artist_id"] != s2["artist_id"]
    finally:
        _reset(a1)
        _reset(a2)


# ---------------------------------------------------------------------------
# PART 4 — Listener consistency
# ---------------------------------------------------------------------------
def test_monthly_listeners_match_between_top_artists_and_artist_page():
    body = _init("HttpListenerProbe", home_market="USA")
    aid = body["artist"]["id"]
    try:
        adv = requests.post(f"{API}/game/advance-week/{aid}", timeout=60)
        assert adv.status_code == 200, adv.text[:200]
        top = requests.get(
            f"{API}/world/top-artists/{aid}", params={"limit": 10}, timeout=TIMEOUT
        ).json()
        sample = next(
            (a for a in top["artists"] if not a.get("is_player") and a.get("npc_id")),
            None,
        )
        assert sample, "No NPC in top artists"
        page = requests.get(
            f"{API}/world/artist-page/{aid}",
            params={"npc_id": sample["npc_id"]},
            timeout=TIMEOUT,
        )
        assert page.status_code == 200, page.text[:200]
        pa = page.json()["artist"]
        assert int(pa["monthly_listeners"]) == int(sample["monthly_listeners"]), (
            f"Inconsistent listeners for {sample.get('name')}: "
            f"top={sample['monthly_listeners']} page={pa['monthly_listeners']}"
        )
    finally:
        _reset(aid)


# ---------------------------------------------------------------------------
# PART 5 — Full 230 NPC roster
# ---------------------------------------------------------------------------
def test_fresh_save_has_full_roster():
    body = _init("HttpRosterProbe", home_market="USA")
    aid = body["artist"]["id"]
    try:
        npcs = requests.get(f"{API}/npcs/{aid}", timeout=TIMEOUT).json()
        # Player Identity Override: HttpRosterProbe doesn't collide with any
        # roster NPC, so the full 230 is expected.
        assert len(npcs) == 230, f"Expected 230 NPCs, got {len(npcs)}"
        slugs = [n.get("slug") for n in npcs if n.get("slug")]
        assert len(set(slugs)) == len(slugs), "Duplicate slugs in roster"
    finally:
        _reset(aid)


# ---------------------------------------------------------------------------
# PART 6 — Accent-insensitive search across the full roster
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def search_aid():
    body = _init("HttpSearchProbe", home_market="USA")
    aid = body["artist"]["id"]
    yield aid
    _reset(aid)


@pytest.mark.parametrize("q,expected_substr", [
    ("tayl", "Taylor"),
    ("beyonce", "Beyonc"),  # accent-insensitive
    ("jao", "J"),          # Jão
    ("gusttavo", "Gusttavo Lima"),
])
def test_world_search_finds_artists_case_and_accent_insensitively(search_aid, q, expected_substr):
    r = requests.get(f"{API}/world/search/{search_aid}", params={"q": q}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:200]
    payload = r.json()
    artists = payload["artists"]
    names = [a["name"] for a in artists]
    assert any(expected_substr in n for n in names), \
        f"Search '{q}' did not return any artist containing '{expected_substr}': {names}"
    # Result shape check (avatar_external_url + monthly_listeners present)
    sample = artists[0]
    assert "avatar_external_url" in sample
    assert "monthly_listeners" in sample
    assert "main_genre" in sample
    assert "tier" in sample


def test_world_search_finds_player_by_stage_name(search_aid):
    r = requests.get(f"{API}/world/search/{search_aid}", params={"q": "HttpSearch"}, timeout=TIMEOUT)
    assert r.status_code == 200
    out = r.json()["artists"]
    assert any(a.get("is_player") and a["name"] == "HttpSearchProbe" for a in out), \
        f"Player not found in search results: {[a['name'] for a in out]}"


def test_world_search_empty_query_returns_empty(search_aid):
    r = requests.get(f"{API}/world/search/{search_aid}", params={"q": ""}, timeout=TIMEOUT)
    assert r.status_code == 200
    assert r.json()["artists"] == []
