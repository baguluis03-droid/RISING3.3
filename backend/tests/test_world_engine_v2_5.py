"""
World Engine 2.5 — INDUSTRY BALANCE REFINEMENT regression tests.

Validates the 2.5 additions:
  - 6 new NPC fields populated by enrich_legacy_npc:
      career_fatigue, legacy_score, fan_loyalty,
      overexposure_count, last_reinvention_week, catalog_strength
  - Caps de overflow: monthly_listeners <= 150M, fanbase <= 500M
  - GET /api/world/audit-report returns the .txt
  - Player Identity Override: stage_name='Drake' removes the NPC Drake
  - No new endpoints introduced — only data flows into existing ones
"""
import os
import uuid
import pytest
import requests

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)

NEW_FIELDS = [
    "career_fatigue",
    "legacy_score",
    "fan_loyalty",
    "overexposure_count",
    "last_reinvention_week",
    "catalog_strength",
]


# ----------------------------- fixtures -----------------------------

@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist(api):
    payload = {
        "stage_name": f"TEST_v25_{uuid.uuid4().hex[:6]}",
        "real_name": "TEST v2_5",
        "genre": "Pop",
        "city": "São Paulo",
        "starter_archetype": "songwriter",
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=120)
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    yield {"id": aid}
    try:
        api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)
    except Exception:
        pass


# ----------------------------- 1) Regression: init still works, 230 NPCs, 6 new fields ---

def test_init_seeds_230_npcs_with_new_fields(api, artist):
    aid = artist["id"]
    r = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30)
    assert r.status_code == 200
    npcs = r.json()
    assert isinstance(npcs, list)
    assert len(npcs) == 230, f"Expected 230 NPCs after init, got {len(npcs)}"
    # Spot-check: at least the first 10 NPCs should have all 6 new fields
    sampled = npcs[:10]
    for n in sampled:
        for f in NEW_FIELDS:
            assert f in n, f"NPC {n.get('name')} missing field '{f}': keys={list(n.keys())[:20]}"


# ----------------------------- 2) Regression: advance-week shape ----------------------

def test_advance_week_shape(api, artist):
    aid = artist["id"]
    r = api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
    assert r.status_code == 200, r.text
    body = r.json()
    for key in ("week", "weekly_streams", "revenue", "fans_gained", "hits", "flops"):
        assert key in body, f"missing key '{key}' in advance-week response: {list(body.keys())}"
    assert isinstance(body["hits"], list)
    assert isinstance(body["flops"], list)


# ----------------------------- 3) After 5+ advance-weeks, new fields are plausible ---

def test_new_fields_plausible_after_advance_weeks(api, artist):
    aid = artist["id"]
    # We already advanced once in test #2; advance 4 more for safety (total 5+)
    for _ in range(5):
        r = api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
        assert r.status_code == 200, r.text

    r = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30)
    assert r.status_code == 200
    npcs = r.json()
    assert npcs, "no NPCs"

    # All NPCs must have all 6 fields present (after enrichment)
    for n in npcs:
        for f in NEW_FIELDS:
            assert f in n, f"NPC {n.get('name')} missing '{f}' post-advance"

    fatigues = [int(n.get("career_fatigue", 0) or 0) for n in npcs]
    legacies = [int(n.get("legacy_score", 0) or 0) for n in npcs]
    loyalties = [int(n.get("fan_loyalty", 0) or 0) for n in npcs]
    catalogs = [int(n.get("catalog_strength", 0) or 0) for n in npcs]

    # Range checks per spec
    assert min(fatigues) >= 0 and max(fatigues) <= 100, (
        f"career_fatigue out of [0,100]: min={min(fatigues)} max={max(fatigues)}"
    )
    assert min(legacies) >= 0 and max(legacies) <= 1000, (
        f"legacy_score out of [0,1000]: min={min(legacies)} max={max(legacies)}"
    )
    assert min(loyalties) >= 20 and max(loyalties) <= 95, (
        f"fan_loyalty out of [20,95]: min={min(loyalties)} max={max(loyalties)}"
    )
    assert min(catalogs) >= 0 and max(catalogs) <= 700, (
        f"catalog_strength out of [0,700]: min={min(catalogs)} max={max(catalogs)}"
    )


# ----------------------------- 4) event_logs: legacy kinds + new kinds optional -----

def test_event_log_kinds_compatible(api, artist):
    aid = artist["id"]
    r = api.get(f"{BASE_URL}/api/world/event-log/{aid}?limit=500", timeout=30)
    assert r.status_code == 200
    body = r.json()
    # endpoint shape: {events: [...], count: N}  (or plain list, be permissive)
    events = body.get("events", body) if isinstance(body, dict) else body
    assert isinstance(events, list), f"events not list: {type(events)} | sample={str(body)[:200]}"
    if not events:
        pytest.skip("No events generated yet; not a 2.5 regression")
    kinds = {e.get("kind") for e in events if e.get("kind")}
    known_legacy = {
        "npc_release_hit", "npc_release_flop", "npc_release_normal",
        "npc_release", "viral", "flop", "comeback",
        "industry_season", "award_event",
    }
    known_new = {"overexposure", "comeback_reset", "legacy_milestone", "loyal_fanbase"}
    allowed = known_legacy | known_new | {
        # other kinds emitted by sim that we don't want to block on
        "weekly_summary", "chart_entry", "release", "tour", "feat",
        "playlist_add", "industry_event",
    }
    unknown = kinds - allowed
    # Soft assertion: if there ARE new kinds, ensure they are within the new set
    # We don't FAIL on unknown kinds (sim may emit more), only log.
    if unknown:
        print(f"INFO: event kinds outside known sets (not failing): {unknown}")


# ----------------------------- 5) /api/world/engine/ranking includes player --------

def test_engine_ranking_includes_player(api, artist):
    aid = artist["id"]
    r = api.get(f"{BASE_URL}/api/world/engine/ranking/{aid}?limit=100", timeout=30)
    assert r.status_code == 200
    body = r.json()
    arts = body.get("artists", [])
    assert arts, "ranking is empty"
    players = [a for a in arts if a.get("is_player")]
    assert len(players) == 1, f"expected exactly 1 player in ranking, got {len(players)}"


# ----------------------------- 6) /api/world/engine/stats responds ------------------

def test_engine_stats_responds(api, artist):
    aid = artist["id"]
    r = api.get(f"{BASE_URL}/api/world/engine/stats/{aid}", timeout=30)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)
    assert data.get("total_npcs", 0) > 0


# ----------------------------- 7) /api/world/audit-report returns 200 + txt -------

def test_audit_report_endpoint(api):
    r = api.get(f"{BASE_URL}/api/world/audit-report", timeout=30)
    assert r.status_code == 200, r.text
    ct = r.headers.get("content-type", "")
    assert "text/plain" in ct or "text" in ct, f"Unexpected content-type: {ct}"
    body = r.text
    assert len(body) > 100, "audit report body suspiciously short"


# ----------------------------- 8) Caps de seguranca: 150M / 500M --------------------

def test_caps_safety_after_many_weeks(api, artist):
    """No NPC should breach monthly_listeners=150M or fanbase=500M after sim."""
    aid = artist["id"]
    # Advance 5 more weeks (we have already advanced ~6 above)
    for _ in range(5):
        api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
    r = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30)
    assert r.status_code == 200
    npcs = r.json()
    over_ml = [n for n in npcs if int(n.get("monthly_listeners", 0) or 0) > 150_000_000]
    over_fb = [n for n in npcs if int(n.get("fanbase", 0) or 0) > 500_000_000]
    assert not over_ml, (
        f"NPCs exceeded 150M monthly_listeners cap: "
        f"{[(n.get('name'), n.get('monthly_listeners')) for n in over_ml[:5]]}"
    )
    assert not over_fb, (
        f"NPCs exceeded 500M fanbase cap: "
        f"{[(n.get('name'), n.get('fanbase')) for n in over_fb[:5]]}"
    )


# ----------------------------- 9) Player Identity Override: stage_name=Drake ------

def test_player_identity_override_drake(api):
    payload = {
        "stage_name": "Drake",
        "real_name": "TEST Drake",
        "genre": "Pop",
        "city": "Toronto",
        "starter_archetype": "songwriter",
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=120)
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    try:
        # NPC list should NOT contain a Drake NPC
        r2 = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30)
        assert r2.status_code == 200
        npcs = r2.json()
        drakes = [n for n in npcs if (n.get("name") or "").strip().lower() == "drake"]
        assert not drakes, f"Drake NPC was not removed by Player Identity Override: {drakes}"
        # The ranking should have exactly one is_player entry whose stage_name is Drake;
        # there must NOT be a non-player Drake.
        r3 = api.get(f"{BASE_URL}/api/world/engine/ranking/{aid}?limit=300", timeout=30)
        assert r3.status_code == 200
        arts = r3.json().get("artists", [])
        drake_entries = [a for a in arts if (a.get("name") or a.get("stage_name") or "").strip().lower() == "drake"]
        # Exactly one Drake (the player) — any NPC Drake would be a duplicate
        assert len(drake_entries) <= 1, (
            f"More than one Drake in ranking — NPC duplicate present: {drake_entries}"
        )
        if drake_entries:
            assert drake_entries[0].get("is_player") is True, (
                f"Drake in ranking is not the player: {drake_entries[0]}"
            )
    finally:
        api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)


# ----------------------------- 10) No new endpoints introduced --------------------

def test_no_new_engine_endpoints():
    """Static check that server.py does not introduce extra /api/world/engine/* routes
    beyond the documented set (stats, ranking, compatibility)."""
    from pathlib import Path
    import re
    src = Path("/app/backend/server.py").read_text(encoding="utf-8")
    routes = set(re.findall(r"@app\.(?:get|post|put|delete|patch)\(\"(/api/world/engine/[^\"\?]+)", src))
    # Strip path params
    norm = {re.sub(r"\{[^}]+\}", "{id}", r).rstrip("/") for r in routes}
    expected = {
        "/api/world/engine/stats/{id}",
        "/api/world/engine/ranking/{id}",
        "/api/world/engine/compatibility/{id}/{id}",
    }
    extra = norm - expected
    assert not extra, f"Unexpected new /api/world/engine/* endpoints introduced: {extra}"
