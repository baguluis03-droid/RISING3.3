"""World Engine Part 2 — weekly simulation + annual timeline tests.

Covers:
  - /api/game/init seeds NPCs (regression with World Engine)
  - /api/game/advance-week/{artist_id} runs simulate_week
  - /api/world/calendar (with/without ?week=)
  - /api/world/event-log/{artist_id}
  - /api/world/annual-plan/{artist_id}/{npc_id}
  - /api/world/feat-check/{artist_id}/{npc_id}
  - NPC hype shifts week-over-week, npc_releases populated,
    /api/world/new-releases reflects them
  - Player participates: artist.hype + appears in /api/world/engine/ranking
  - Reset wipes npc_annual_plans + event_logs
  - Regression: /api/, /api/charts, /api/world/top-artists,
    /api/world/playlists, /api/world/trending, /api/finances
"""
import os
import uuid
import time
import pytest
import requests

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- shared artist fixture (init + advance several weeks) ----------
@pytest.fixture(scope="module")
def artist(api):
    payload = {"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=90)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    # capture initial NPC hype snapshot (top 5 by id-sort)
    npcs0 = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    assert isinstance(npcs0, list) and len(npcs0) >= 200, f"Expected >=200 NPCs, got {len(npcs0)}"
    initial_hype = {n["id"]: n.get("hype") for n in npcs0}
    yield {"id": aid, "initial_hype": initial_hype, "npc_count": len(npcs0)}
    api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)


@pytest.fixture(scope="module")
def advanced_artist(api, artist):
    """Advance 6 weeks so simulator has produced visible state."""
    aid = artist["id"]
    for i in range(6):
        r = api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
        assert r.status_code == 200, f"advance-week {i} failed: {r.status_code} {r.text[:200]}"
        time.sleep(0.2)
    # confirm state.week == 7
    s = api.get(f"{BASE_URL}/api/game/state/{aid}", timeout=15).json()
    assert s["state"]["week"] == 7, f"Expected week 7, got {s['state']['week']}"
    return artist


# ---------- init / seeding regression ----------
def test_init_seeds_230_npcs(api, artist):
    # Spec says ~230 NPCs (current world_engine roster)
    assert artist["npc_count"] >= 200, f"NPC count {artist['npc_count']} below threshold"


# ---------- /api/world/calendar ----------
def test_calendar_without_week(api):
    r = api.get(f"{BASE_URL}/api/world/calendar", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert data["weeks_per_year"] == 52
    cal = data["calendar"]
    # known industry weeks per spec
    assert cal.get("5") == "grammy_nominations"
    assert cal.get("7") == "grammy_awards"
    assert cal.get("52") == "year_end_charts"
    # festival_season window 22-30
    for w in range(22, 31):
        assert cal.get(str(w)) == "festival_season", f"week {w} missing festival_season"


def test_calendar_with_week_parses_year_and_season(api):
    # absolute week 60 -> year 2, wy 8 (no season). Week 7 -> grammy_awards
    r = api.get(f"{BASE_URL}/api/world/calendar?week=7", timeout=15)
    assert r.status_code == 200
    q = r.json()["query"]
    assert q == {"absolute_week": 7, "year": 1, "week_of_year": 7, "season": "grammy_awards"}

    r2 = api.get(f"{BASE_URL}/api/world/calendar?week=60", timeout=15).json()["query"]
    assert r2["year"] == 2 and r2["week_of_year"] == 8


# ---------- advance-week: simulator works, hype shifts ----------
def test_advance_week_changes_npc_hype(api, advanced_artist):
    aid = advanced_artist["id"]
    initial = advanced_artist["initial_hype"]
    npcs_now = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    changed = 0
    for n in npcs_now:
        if n["id"] in initial and initial[n["id"]] is not None:
            if n.get("hype") != initial[n["id"]]:
                changed += 1
    # After 6 weeks of simulation a meaningful share of NPCs must have shifted hype
    pct = changed / max(1, len(npcs_now))
    assert pct >= 0.30, f"Only {pct:.0%} NPCs have hype change after 6 weeks (expected >=30%)"


def test_advance_week_assigns_release_behavior(api, advanced_artist):
    aid = advanced_artist["id"]
    npcs = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    with_beh = [n for n in npcs if n.get("release_behavior")]
    assert len(with_beh) == len(npcs), f"Only {len(with_beh)}/{len(npcs)} NPCs got release_behavior"
    valid = {"album_focused", "single_machine", "viral_artist", "legacy_act",
             "indie_slow_burn", "rapper_mixtape_mode", "kpop_campaign",
             "latin_single_cycle", "comeback_artist", "experimental_artist"}
    for n in with_beh[:20]:
        assert n["release_behavior"] in valid, f"Unknown behavior {n['release_behavior']}"


# ---------- event log ----------
def test_event_log_populated_and_chronological(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/event-log/{aid}?limit=200", timeout=20)
    assert r.status_code == 200
    data = r.json()
    events = data.get("events", [])
    assert len(events) > 0, "event_logs collection is empty after 6 weeks"
    # Spec kinds — at least one of NPC release kinds must be present
    kinds = {e.get("kind") for e in events}
    expected_any = {"npc_release_single", "npc_release_ep", "npc_release_album",
                    "viral", "flop", "comeback", "industry_season",
                    "player_hit", "player_flop"}
    assert kinds & expected_any, f"No expected event kinds found, got: {kinds}"
    # Industry season at week 5 and 7 must have been logged
    assert "industry_season" in kinds, "industry_season event missing (weeks 5 and 7 should trigger)"
    # Chronological: server returns sorted by created_at desc; verify monotonic non-increasing
    created = [e.get("created_at") for e in events if e.get("created_at")]
    assert created == sorted(created, reverse=True), "event_log not in chronological order"


# ---------- annual plan ----------
def test_annual_plan_lazy_and_shape(api, advanced_artist):
    aid = advanced_artist["id"]
    npcs = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()
    npc_id = npcs[0]["id"]
    r = api.get(f"{BASE_URL}/api/world/annual-plan/{aid}/{npc_id}?year=1", timeout=20)
    assert r.status_code == 200, r.text
    plan = r.json()
    for k in ("behavior", "hiatus", "comeback", "era", "weeks", "year",
              "singles_target", "ep_target", "album_target"):
        assert k in plan, f"annual_plan missing field {k}"
    assert plan["year"] == 1
    assert isinstance(plan["weeks"], dict)
    assert plan["era"] in ("active", "cold", "comeback")


def test_annual_plan_404_for_unknown_npc(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/annual-plan/{aid}/{uuid.uuid4()}?year=1", timeout=15)
    assert r.status_code == 404


# ---------- feat-check ----------
def test_feat_check_shape(api, advanced_artist):
    aid = advanced_artist["id"]
    npc_id = api.get(f"{BASE_URL}/api/npcs/{aid}", timeout=30).json()[0]["id"]
    r = api.get(f"{BASE_URL}/api/world/feat-check/{aid}/{npc_id}", timeout=20)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "decision" in data and "npc" in data
    dec = data["decision"]
    for k in ("accept", "score", "reasons", "ask_price"):
        assert k in dec, f"decision missing {k}"
    assert isinstance(dec["accept"], bool)
    assert isinstance(dec["score"], int) and 0 <= dec["score"] <= 100
    assert isinstance(dec["reasons"], list)
    assert isinstance(dec["ask_price"], int) and dec["ask_price"] >= 0
    npc = data["npc"]
    for k in ("id", "name", "career_tier", "hype", "release_behavior"):
        assert k in npc, f"npc payload missing {k}"


# ---------- NPC releases + new-releases ----------
def test_npc_releases_created_and_in_new_releases(api, advanced_artist):
    aid = advanced_artist["id"]
    # check new-releases feed has NPC items dated within current week range
    r = api.get(f"{BASE_URL}/api/world/new-releases/{aid}", timeout=20)
    assert r.status_code == 200
    payload = r.json()
    items = payload.get("items", [])
    npc_items = [i for i in items if not i.get("is_player")]
    assert len(npc_items) > 0, "no NPC items in /world/new-releases after 6 weeks"
    # release_week values should be recent (<= current week)
    current_week = payload.get("week", 7)
    for it in npc_items:
        assert it["week"] <= current_week
    # at least one release dated in last 2 weeks
    recent = [it for it in npc_items if it["week"] >= max(1, current_week - 1)]
    assert len(recent) > 0, "no NPC releases in the last 2 weeks (sim not dropping music)"


# ---------- Player participates ----------
def test_player_has_hype_field(api, advanced_artist):
    aid = advanced_artist["id"]
    s = api.get(f"{BASE_URL}/api/game/state/{aid}", timeout=15).json()
    assert "hype" in s["artist"], "artist.hype field missing from /api/game/state"
    assert isinstance(s["artist"]["hype"], int)


def test_player_appears_in_engine_ranking(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/engine/ranking/{aid}?limit=300", timeout=30)
    assert r.status_code == 200
    arts = r.json()["artists"]
    player = [a for a in arts if a.get("is_player")]
    assert len(player) == 1, f"Player not present in engine ranking (found {len(player)})"
    assert player[0].get("id") == aid


# ---------- Reset wipes event_logs + npc_annual_plans ----------
def test_reset_clears_event_logs_and_annual_plans(api):
    payload = {"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=90)
    assert r.status_code == 200
    aid = r.json()["artist"]["id"]
    api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
    api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
    # Confirm there is data
    before = api.get(f"{BASE_URL}/api/world/event-log/{aid}?limit=5", timeout=15).json()
    assert before["count"] > 0
    # Reset
    rr = api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)
    assert rr.status_code == 200 and rr.json().get("ok") is True
    # After reset, event-log should be empty
    after = api.get(f"{BASE_URL}/api/world/event-log/{aid}?limit=5", timeout=15).json()
    assert after["count"] == 0, "event_logs not wiped on reset"
    # game/state should 404 (artist gone)
    s = api.get(f"{BASE_URL}/api/game/state/{aid}", timeout=15)
    assert s.status_code == 404


# ---------- regression on existing endpoints ----------
def test_regression_api_root(api):
    r = api.get(f"{BASE_URL}/api/", timeout=15)
    assert r.status_code == 200 and "app" in r.json()


def test_regression_charts(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/charts/{aid}", timeout=20)
    assert r.status_code == 200


def test_regression_top_artists(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/top-artists/{aid}", timeout=20)
    assert r.status_code == 200


def test_regression_playlists(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/playlists/{aid}", timeout=20)
    assert r.status_code == 200
    assert "playlists" in r.json()


def test_regression_trending(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/world/trending/{aid}", timeout=20)
    assert r.status_code == 200


def test_regression_finances(api, advanced_artist):
    aid = advanced_artist["id"]
    r = api.get(f"{BASE_URL}/api/finances/{aid}", timeout=20)
    assert r.status_code == 200
    data = r.json()
    assert "balance" in data and "total_income" in data
