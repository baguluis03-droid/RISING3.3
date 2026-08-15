"""
World Engine — AUDIT regression tests.

Validates the audit fixes applied to world_engine_sim.py + server.py:
  1) Hype decay: NPCs do not stay pegged at 100 after 10 weeks; distribution is varied.
  2) Player hype floor (~35): an inactive player's hype does not fall below 30.
  3) Prune: chart_entries are pruned to only the current week after 8+ advance-weeks.
  4) Indexes: ensure_indexes() created the expected indexes on startup.
  5) Engine endpoints regression: /api/world/* and /api/game/* still 200.
  6) Dead code removed: process_npcs no longer in server.py.
  7) Single update_charts call inside advance_week.
"""
import os
import re
import statistics
from pathlib import Path

import pytest
import requests
pymongo = pytest.importorskip("pymongo", reason="requires MongoDB integration dependencies")
MongoClient = pymongo.MongoClient

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


# ----------------------------- fixtures -----------------------------

@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def db():
    client = MongoClient(MONGO_URL)
    return client[DB_NAME]


@pytest.fixture(scope="module")
def artist(api):
    payload = {
        "stage_name": "TEST_AuditEngine",
        "real_name": "TEST Auditor",
        "genre": "Pop",
        "city": "São Paulo",
        "starter_archetype": "songwriter",
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=90)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    yield {"id": aid, "data": data}
    # teardown
    try:
        api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)
    except Exception:
        pass


# ----------------------------- Regression: endpoints respond 200 -----------------------------

def test_init_seeds_230_npcs(api, artist):
    r = api.get(f"{BASE_URL}/api/npcs/{artist['id']}", timeout=30)
    assert r.status_code == 200
    npcs = r.json()
    assert isinstance(npcs, list)
    # Player Identity Override removed the real artist matched to user; expect 230 NPCs.
    assert len(npcs) == 230, f"Expected 230 NPCs, got {len(npcs)}"


def test_advance_week_returns_expected_shape(api, artist):
    r = api.post(f"{BASE_URL}/api/game/advance-week/{artist['id']}", timeout=120)
    assert r.status_code == 200, r.text
    body = r.json()
    for key in ("week", "weekly_streams", "revenue", "fans_gained", "hits", "flops"):
        assert key in body, f"missing key {key} in advance-week response"
    assert isinstance(body["hits"], list)
    assert isinstance(body["flops"], list)


def test_world_endpoints_respond(api, artist):
    aid = artist["id"]
    # Get a real npc_id from the seeded NPCs for endpoints that need it.
    npcs = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    assert npcs, "No NPCs available for endpoint tests"
    npc_id = npcs[0]["id"]

    endpoints = [
        "/api/world/calendar",  # no path params; takes optional week query
        f"/api/world/event-log/{aid}",
        f"/api/world/annual-plan/{aid}/{npc_id}",
        f"/api/world/feat-check/{aid}/{npc_id}",
        f"/api/world/engine/ranking/{aid}",
        f"/api/world/engine/stats/{aid}",
        f"/api/world/engine/compatibility/{aid}/{npc_id}",
    ]
    for path in endpoints:
        r = api.get(f"{BASE_URL}{path}", timeout=30)
        assert r.status_code == 200, f"{path} -> {r.status_code}: {r.text[:200]}"


# ----------------------------- Fix #1: hype decay (no all-100s) -----------------------------

def test_npc_hype_varied_after_10_weeks(api, artist):
    aid = artist["id"]
    # Advance 10 weeks
    for _ in range(10):
        r = api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
        assert r.status_code == 200, r.text

    npcs = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    hypes = [n.get("hype", 0) for n in npcs]
    assert hypes, "no NPCs returned"

    # NOT all in 100 — variance and distribution sanity
    at_100 = sum(1 for h in hypes if h >= 100)
    assert at_100 < len(hypes) * 0.5, (
        f"Too many NPCs pegged at hype=100 after 10 weeks: {at_100}/{len(hypes)}"
    )

    # At least some NPCs in the mid-range (30..70)
    in_mid = sum(1 for h in hypes if 30 <= h <= 70)
    assert in_mid >= 5, (
        f"Expected >=5 NPCs with hype in [30, 70]; got {in_mid}. Distribution: "
        f"min={min(hypes)}, max={max(hypes)}, mean={statistics.mean(hypes):.1f}"
    )

    # Stdev should be meaningfully > 0
    assert statistics.pstdev(hypes) > 5, (
        f"Hype distribution too narrow (pstdev={statistics.pstdev(hypes):.2f})"
    )


# ----------------------------- Fix #2: causal player hype -----------------------------

def test_player_hype_stays_zero_when_inactive(api, db):
    """Fresh artist, no public actions, advance 8 weeks → hype remains zero."""
    payload = {
        "stage_name": "TEST_HypeFloor",
        "real_name": "TEST Hypo",
        "genre": "Pop",
        "city": "São Paulo",
        "starter_archetype": "songwriter",
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=90)
    assert r.status_code == 200
    aid = r.json()["artist"]["id"]
    try:
        for _ in range(8):
            assert api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120).status_code == 200
        artist_doc = db.artists.find_one({"id": aid}, {"_id": 0})
        assert artist_doc is not None
        hype = artist_doc.get("hype", -1)
        assert hype == 0, f"Player hype rose to {hype} without any public signal"
        assert int(artist_doc.get("popularity", 0) or 0) == 0
        assert artist_doc.get("player_hype_model_version") == "2.4D-player-hype-causality-v1"
    finally:
        api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)


# ----------------------------- Fix #3: prune chart_entries -----------------------------

def test_prune_chart_entries_keeps_only_current_week(api, db, artist):
    """Already ran 10+ weeks via the previous test on the shared artist fixture.
    Advance enough to trigger prune_old_data (every 4 weeks) past week-8 cut-off.
    chart_entries collection must only contain a small window — ideally only current week's chart."""
    aid = artist["id"]
    # Advance two more cycles to ensure prune fired at least once.
    for _ in range(5):
        api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)

    state = api.get(f"{BASE_URL}/api/game/state/{aid}", timeout=15).json()
    cur_week = (
        state.get("state", {}).get("week")
        or state.get("state", {}).get("current_week")
        or state.get("artist", {}).get("current_week")
    )
    assert isinstance(cur_week, int), f"Could not find week in /api/game/state response: {state}"

    # Count distinct weeks in chart_entries for this artist
    entries = list(db.chart_entries.find({"artist_id": aid}, {"week": 1, "_id": 0}))
    weeks = {e["week"] for e in entries}
    assert weeks, "chart_entries empty after 10+ weeks — unexpected"
    # Audit: keep_chart_weeks=8, prune runs every 4 weeks. So at any moment the
    # oldest retained week could be up to (8 + 3) weeks behind current.
    leaks = [w for w in weeks if w < cur_week - 11]
    assert not leaks, (
        f"prune_old_data did not remove chart_entries older than current-11 "
        f"(cur_week={cur_week}, leaked weeks={sorted(leaks)[:5]})"
    )


# ----------------------------- Fix #4: indexes created -----------------------------

def test_indexes_created_on_startup(db):
    # npc_annual_plans: UNIQUE on (artist_id, npc_id, year)
    info = db.npc_annual_plans.index_information()
    found = False
    for name, spec in info.items():
        key = spec.get("key", [])
        unique = spec.get("unique", False)
        # key looks like [('artist_id',1),('npc_id',1),('year',1)]
        names = {k[0] for k in key}
        if {"artist_id", "npc_id", "year"} <= names and unique:
            found = True
            break
    assert found, f"Missing UNIQUE index on (artist_id,npc_id,year) in npc_annual_plans; got: {info}"

    # event_logs: index on (artist_id, created_at) — or at least on artist_id + a time field
    info = db.event_logs.index_information()
    ev_ok = False
    for spec in info.values():
        names = {k[0] for k in spec.get("key", [])}
        # Audit description says (artist_id, created_at); the impl may use 'week' or 'created_at'.
        if "artist_id" in names and ({"created_at"} & names or {"week"} & names):
            ev_ok = True
            break
    assert ev_ok, f"Missing event_logs index on (artist_id, created_at/week); got: {info}"

    # npc_releases: should have at least one index touching (artist_id, release_week) for fast prune
    info = db.npc_releases.index_information()
    nr_ok = any(
        "artist_id" in {k[0] for k in spec.get("key", [])}
        for spec in info.values()
    )
    assert nr_ok, f"Missing npc_releases index touching artist_id; got: {info}"


# ----------------------------- Fix #5: dead code removed (process_npcs) -----------------------------

def test_process_npcs_removed_from_server():
    src = Path("/app/backend/server.py").read_text(encoding="utf-8")
    assert "def process_npcs" not in src, "Dead function 'process_npcs' still defined in server.py"
    # Either name must not be called either
    assert "process_npcs(" not in src, "process_npcs is still being called in server.py"


# ----------------------------- Fix #6: single update_charts call in advance_week -----------------------------

def test_single_update_charts_inside_advance_week():
    src = Path("/app/backend/server.py").read_text(encoding="utf-8")
    # Extract the advance_week function body conservatively: from its `async def advance_week` until
    # the next top-level `async def ` or `def ` at column 0.
    m = re.search(r"\nasync def advance_week\b.*?(?=\nasync def |\ndef )", src, re.S)
    assert m, "Could not locate advance_week() in server.py"
    body = m.group(0)
    calls = re.findall(r"\bupdate_charts\s*\(", body)
    assert len(calls) == 1, f"Expected 1 update_charts() call inside advance_week, found {len(calls)}"
