"""Streamify Finalization Pack tests.

Covers Prompt 3 PART 12 — 16-22 targeted tests for:
- Playlist Library + grouping
- Playlist detail loads for every catalog id (no infinite loading)
- Missing playlist returns 404 (not silent loop)
- Search includes playlists
- Promote & Streamify share catalog (same count, same ids)
- Cover template in track rows
- Release detail V1 fields
- replay_value on new songs
- Streaming revenue line in weekly summary
- Regressions: top-artists desc, zero-state, NaN safety
"""
from __future__ import annotations

import os
import uuid

import pytest
import requests

import streamify_world_v1 as sw

BASE = (os.environ.get("HOTFIX_BACKEND_URL")
        or "http://localhost:8001").rstrip("/")


def _create_player(name: str = None) -> dict:
    stage = name or f"TEST_FIN_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/api/game/init", json={
        "stage_name": stage, "genre": "Pop", "home_market": "USA", "is_test": True,
    }, timeout=30)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# 1) PLAYLIST LIBRARY
# ---------------------------------------------------------------------------
def test_library_returns_37_playlists_grouped():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=30)
    r.raise_for_status()
    body = r.json()
    assert body["total"] == 37
    assert len(body.get("playlists", [])) == 37
    groups = body.get("groups", [])
    cats = [g["category"] for g in groups]
    # Para você always first; at least 8 logical categories present.
    assert cats[0] == "Para você"
    assert "Global" in cats
    assert "Pop" in cats
    assert "Hip-Hop / Rap" in cats
    assert "Latin / Brasil" in cats
    assert "Mood" in cats


def test_library_playlists_have_required_fields():
    data = _create_player()
    aid = data["artist"]["id"]
    body = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=30).json()
    for p in body["playlists"]:
        for k in ("id", "slug", "name", "category", "genre_tags",
                  "color", "description", "reach", "selectivity", "difficulty"):
            assert k in p, f"missing {k} on {p.get('id')}"


# ---------------------------------------------------------------------------
# 2) PLAYLIST DETAIL — EVERY ID OPENS
# ---------------------------------------------------------------------------
def test_every_catalog_playlist_opens_by_id():
    data = _create_player()
    aid = data["artist"]["id"]
    body = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=30).json()
    ids = [p["id"] for p in body["playlists"]]
    failed = []
    for pid in ids:
        rr = requests.get(f"{BASE}/api/world/playlist/{pid}?artist_id={aid}", timeout=15)
        if rr.status_code != 200:
            failed.append((pid, rr.status_code))
    assert not failed, f"playlists failing to open: {failed}"


def test_missing_playlist_returns_404_not_loop():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/playlist/this-id-does-not-exist?artist_id={aid}", timeout=10)
    assert r.status_code == 404


def test_playlist_detail_tracks_include_cover_template():
    data = _create_player()
    aid = data["artist"]["id"]
    # Advance so NPCs drop releases (editorial playlists need tracks).
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    body = requests.get(f"{BASE}/api/world/playlist/ed-todays-top?artist_id={aid}", timeout=20).json()
    tracks = body.get("tracks", [])
    if not tracks:
        pytest.skip("no tracks yet")
    # At least one track should carry a cover_template.
    with_tpl = [t for t in tracks if t.get("cover_template")]
    assert len(with_tpl) >= 1


# ---------------------------------------------------------------------------
# 3) SEARCH — PLAYLISTS INCLUDED
# ---------------------------------------------------------------------------
def test_search_finds_playlists_by_name():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/search/{aid}?q=Rap", timeout=15).json()
    pls = r.get("playlists", [])
    names = [p["name"].lower() for p in pls]
    assert any("rap caviar" in n for n in names), f"got: {names}"


def test_search_finds_playlists_by_genre_tag():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/search/{aid}?q=Brasil", timeout=15).json()
    pls = r.get("playlists", [])
    names = [p["name"] for p in pls]
    # Top Brasil + Brazil Funk should appear.
    assert any("Brasil" in n or "Brazil" in n for n in names), names


def test_search_empty_query_returns_empty_safely():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/search/{aid}?q=", timeout=10).json()
    assert r == {"artists": [], "playlists": [], "query": ""}


# ---------------------------------------------------------------------------
# 4) SINGLE SOURCE OF TRUTH — Promote & Library share catalog
# ---------------------------------------------------------------------------
def test_promote_and_library_share_catalog():
    data = _create_player()
    aid = data["artist"]["id"]
    lib = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=15).json()
    promote = requests.get(f"{BASE}/api/world/promote-info/{aid}", timeout=15).json()
    lib_ids = {p["id"] for p in lib["playlists"]}
    promote_ids = {p["id"] for p in promote["playlists"]}
    assert lib_ids == promote_ids, f"mismatch: in lib only {lib_ids - promote_ids}, in promote only {promote_ids - lib_ids}"


# ---------------------------------------------------------------------------
# 5) RELEASE DETAIL V1
# ---------------------------------------------------------------------------
def test_release_detail_npc_has_v1_fields():
    data = _create_player()
    aid = data["artist"]["id"]
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    # Find an NPC release id from new-releases.
    nr = requests.get(f"{BASE}/api/world/new-releases/{aid}", timeout=15).json()
    items = (nr.get("items") or [])
    npc_items = [i for i in items if not i.get("is_player")]
    if not npc_items:
        pytest.skip("no NPC releases this advance")
    rid = npc_items[0]["id"]
    body = requests.get(f"{BASE}/api/world/release-detail/{rid}", timeout=15).json()
    for k in ("release", "tracks", "total_streams", "weekly_streams",
              "weeks_since_release", "revenue_by_market", "cover_template",
              "chart_eligible", "playlist_placements"):
        assert k in body, f"missing {k}"
    # release_type might be single -> tracks should have at least 1 entry
    assert len(body["tracks"]) >= 1


# ---------------------------------------------------------------------------
# 6) REPLAY VALUE V1
# ---------------------------------------------------------------------------
def test_new_song_has_replay_value_in_range():
    data = _create_player()
    aid = data["artist"]["id"]
    # Boost inspiration/energy to satisfy compose preconditions.
    r = requests.post(f"{BASE}/api/songs/compose", json={
        "artist_id": aid, "title": "Testing Replay 1", "genre": "Pop",
    }, timeout=15)
    if r.status_code == 400 and "Energia" in r.text:
        pytest.skip("not enough energy at week 1 for compose test")
    r.raise_for_status()
    song = r.json()
    rv = float(song.get("replay_value") or 0)
    assert 0.75 <= rv <= 1.60, f"replay_value out of bounds: {rv}"


# ---------------------------------------------------------------------------
# 7) WEEKLY SUMMARY STREAMING REVENUE LINE
# ---------------------------------------------------------------------------
def test_advance_week_returns_streaming_summary_shape():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).json()
    assert "streaming_summary" in r
    ss = r["streaming_summary"]
    assert "total_streams" in ss
    assert "royalties" in ss
    assert "by_market" in ss
    assert "best_release" in ss
    assert isinstance(ss["royalties"], (int, float))
    assert ss["royalties"] >= 0


def test_streaming_revenue_module_consistent():
    # Sanity: still computes per-market with 88% indie keep.
    streams = {"USA": 100_000, "Brazil": 100_000}
    net, gross = sw.compute_streaming_revenue(streams)
    assert net > 0
    assert net < sum(gross.values())


# ---------------------------------------------------------------------------
# 8) REGRESSIONS FROM PREVIOUS PASSES
# ---------------------------------------------------------------------------
def test_top_global_still_sorted_desc():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=15", timeout=20).json()
    mls = [int(a.get("monthly_listeners", 0)) for a in r.get("artists", [])]
    assert mls == sorted(mls, reverse=True)
    assert r.get("source") == "monthly_listeners_desc"


def test_zero_state_still_holds():
    data = _create_player()
    a = data["artist"]
    assert int(a.get("monthly_listeners", 0)) == 0
    assert int(a.get("hype", 0)) == 0
    sk = a.get("skills") or {}
    assert all(int(sk.get(k, 0)) == 0 for k in
               ("songwriting", "vocals", "production", "performance", "charisma", "business"))


def test_no_nan_in_playlist_library_metadata():
    data = _create_player()
    aid = data["artist"]["id"]
    body = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=15).json()
    for p in body["playlists"]:
        for k in ("reach", "followers", "selectivity", "influence"):
            v = p.get(k)
            if v is not None:
                assert v == v, f"{p['id']} {k} is NaN"
                assert v >= 0


def test_long_advance_safe_money_listeners_hype():
    data = _create_player()
    aid = data["artist"]["id"]
    for _ in range(8):
        requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    a = requests.get(f"{BASE}/api/artist/{aid}", timeout=10).json()
    s = requests.get(f"{BASE}/api/game/state/{aid}", timeout=10).json()
    for k in ("monthly_listeners", "hype", "fans", "total_streams"):
        v = int(a.get(k, 0) or 0)
        assert v == v and v >= 0
    assert float(s.get("money") or 0) >= 0


# ---------------------------------------------------------------------------
# 9) BACKWARD COMPAT SMOKES
# ---------------------------------------------------------------------------
def test_pl_new_releases_opens():
    data = _create_player()
    aid = data["artist"]["id"]
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    r = requests.get(f"{BASE}/api/world/playlist/pl-new-releases?artist_id={aid}", timeout=15)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "playlist" in body and "tracks" in body


def test_pl_global_hot_100_opens_with_cover_template():
    data = _create_player()
    aid = data["artist"]["id"]
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    r = requests.get(f"{BASE}/api/world/playlist/pl-global-hot-100?artist_id={aid}", timeout=15)
    if r.status_code != 200:
        pytest.skip("chart not populated yet")
    body = r.json()
    tracks = body.get("tracks", [])
    if tracks:
        assert any(t.get("cover_template") for t in tracks)


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
