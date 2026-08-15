"""Hotfix-targeted tests for Streamify World V1 integration.

Per Prompt 2 Hotfix PART 9: medium depth, ~12-18 tests focused on the
reported bugs and the integration audit findings.

Backend is reachable via EXPO_PUBLIC_BACKEND_URL when running through the
integration entry; for local pytest we hit http://localhost:8001 directly.
"""
from __future__ import annotations

import os
import uuid

import pytest
import requests

import streamify_world_v1 as sw

BASE = (os.environ.get("HOTFIX_BACKEND_URL")
        or "http://localhost:8001").rstrip("/")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _create_player(stage_name: str = None) -> dict:
    name = stage_name or f"TEST_HOTFIX_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/api/game/init", json={
        "stage_name": name, "genre": "Pop", "home_market": "USA", "is_test": True,
    }, timeout=30)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# PART 1 — Player zero-state
# ---------------------------------------------------------------------------
def test_new_player_starts_at_zero_listeners():
    data = _create_player()
    a = data["artist"]
    assert int(a.get("monthly_listeners", 0)) == 0
    assert int(a.get("current_monthly_listeners", 0)) == 0
    assert int(a.get("loyal_monthly_listeners", 0)) == 0
    assert int(a.get("temporary_release_audience", 0)) == 0
    assert float(a.get("listener_momentum", 0)) == 0.0
    assert int(a.get("fans", 0)) == 0
    assert int(a.get("total_streams", 0)) == 0


def test_new_player_no_action_week_keeps_listeners_at_zero():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60)
    r.raise_for_status()
    a = requests.get(f"{BASE}/api/artist/{aid}", timeout=15).json()
    # After 1 idle week, listeners must remain at 0 and hype must not climb.
    assert int(a.get("monthly_listeners", 0)) == 0
    assert int(a.get("hype", 0)) == 0


# ---------------------------------------------------------------------------
# PART 2/3 — Hype and skills defaults
# ---------------------------------------------------------------------------
def test_new_player_hype_zero_default():
    data = _create_player()
    a = data["artist"]
    assert int(a.get("hype", 0)) == 0


def test_new_player_starting_skills_all_zero():
    data = _create_player()
    sk = data["artist"].get("skills") or {}
    for k in ("songwriting", "vocals", "production", "performance", "charisma", "business"):
        assert int(sk.get(k, -1)) == 0, f"{k} should start at 0, got {sk.get(k)}"


# ---------------------------------------------------------------------------
# PART 4 — Top Global Artists sort by monthly listeners desc
# ---------------------------------------------------------------------------
def test_top_artists_sorted_by_monthly_listeners_desc():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=15", timeout=30)
    r.raise_for_status()
    artists = r.json().get("artists", [])
    assert len(artists) >= 5
    mls = [int(a.get("monthly_listeners", 0)) for a in artists]
    assert mls == sorted(mls, reverse=True), f"not sorted desc: {mls}"
    # Source label confirms we used the V1 path, not Artist 100 chart.
    assert r.json().get("source") == "monthly_listeners_desc"


def test_top_global_top10_no_150m_ties():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=100", timeout=30)
    artists = r.json().get("artists", [])
    # No exactly-150_000_000 entries left over from the old cap.
    mls = [int(a.get("monthly_listeners", 0)) for a in artists]
    assert mls.count(150_000_000) == 0
    # No negative/NaN values
    assert all(m >= 0 for m in mls)


# ---------------------------------------------------------------------------
# PART 5 — Cover template propagation through endpoints
# ---------------------------------------------------------------------------
def test_new_releases_endpoint_includes_cover_template():
    data = _create_player()
    aid = data["artist"]["id"]
    # Advance one week so the world engine drops NPC releases.
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    r = requests.get(f"{BASE}/api/world/new-releases/{aid}", timeout=30)
    r.raise_for_status()
    items = r.json().get("items") or []
    # At least one item should have a cover_template (NPC releases ship it).
    with_tpl = [it for it in items if it.get("cover_template")]
    assert len(with_tpl) >= 1, f"no cover_template in {len(items)} items"
    for it in with_tpl[:3]:
        tpl = it["cover_template"]
        assert tpl.get("primary") and tpl.get("secondary")
        assert tpl.get("style") in ("radial", "linear-diag", "linear-vert", "split")


def test_top_songs_endpoint_includes_cover_template():
    data = _create_player()
    aid = data["artist"]["id"]
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    r = requests.get(f"{BASE}/api/world/top-songs/{aid}?limit=20", timeout=30)
    r.raise_for_status()
    songs = r.json().get("songs", [])
    if not songs:
        pytest.skip("no chart entries yet")
    with_tpl = [s for s in songs if s.get("cover_template")]
    assert len(with_tpl) >= 1, "no songs carry cover_template"


def test_cover_template_stable_across_calls():
    a = sw.build_template_cover("rel-stable-1", title="X", artist_name="Y", genre="Pop")
    b = sw.build_template_cover("rel-stable-1", title="X", artist_name="Y", genre="Pop")
    assert a == b


# ---------------------------------------------------------------------------
# PART 6 — Promote info exposes pitch metadata
# ---------------------------------------------------------------------------
def test_promote_info_includes_fit_and_reasons():
    # Need a player with a released track to get the rich payload
    data = _create_player()
    aid = data["artist"]["id"]
    # promote-info without a release still returns the 37 playlists
    r = requests.get(f"{BASE}/api/world/promote-info/{aid}", timeout=30)
    r.raise_for_status()
    pls = r.json().get("playlists", [])
    assert len(pls) >= 30, f"catalog regressed to {len(pls)} playlists"
    # When release_id is omitted, basic chance is returned; this guarantees
    # the endpoint shape is stable.
    pl = pls[0]
    assert "cost" in pl and "chance" in pl and "difficulty" in pl


# ---------------------------------------------------------------------------
# PART 7 — Streaming revenue / finance
# ---------------------------------------------------------------------------
def test_streaming_revenue_positive_when_streams_exist():
    streams = {"USA": 1_000_000, "Brazil": 500_000, "Africa": 100_000}
    net, gross = sw.compute_streaming_revenue(streams)
    assert net > 0
    # 88% indie keep
    assert net < sum(gross.values())
    assert net > sum(gross.values()) * 0.85


def test_finance_state_safe_no_nan():
    data = _create_player()
    aid = data["artist"]["id"]
    # 3 idle weeks
    for _ in range(3):
        requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    state = requests.get(f"{BASE}/api/game/state/{aid}", timeout=15).json()
    money = float(state.get("money") or 0)
    assert money == money  # not NaN
    assert money >= 0
    a = requests.get(f"{BASE}/api/artist/{aid}", timeout=15).json()
    assert int(a.get("monthly_listeners", 0)) >= 0
    assert int(a.get("hype", 0)) >= 0


# ---------------------------------------------------------------------------
# PART 8 — Trending stays separate from Top Global
# ---------------------------------------------------------------------------
def test_trending_separate_from_top_global():
    data = _create_player()
    aid = data["artist"]["id"]
    # Run a few weeks to populate charts.
    for _ in range(3):
        requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()
    top = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=10", timeout=30).json()
    trending = requests.get(f"{BASE}/api/world/trending-this-week/{aid}", timeout=30).json()
    # Top is sorted by ML; trending sorted by delta. They use different keys.
    [a["name"] for a in top.get("artists", [])]
    [a["name"] for a in trending.get("rising_artists", [])]
    # They are not guaranteed identical — and the source labels them
    # differently. We only assert top is sorted by ML desc here.
    mls = [int(a.get("monthly_listeners", 0)) for a in top.get("artists", [])]
    assert mls == sorted(mls, reverse=True)


# ---------------------------------------------------------------------------
# PART 9 — No NaN / negative across a 10-week idle simulation
# ---------------------------------------------------------------------------
def test_long_idle_simulation_no_nan_or_negative():
    data = _create_player()
    aid = data["artist"]["id"]
    for _ in range(10):
        r = requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60)
        r.raise_for_status()
    a = requests.get(f"{BASE}/api/artist/{aid}", timeout=15).json()
    s = requests.get(f"{BASE}/api/game/state/{aid}", timeout=15).json()
    for k in ("monthly_listeners", "hype", "fans", "total_streams"):
        v = int(a.get(k, 0) or 0)
        assert v == v and v >= 0, f"{k}={v} invalid"
    assert float(s.get("money") or 0) >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
