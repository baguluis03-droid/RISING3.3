"""Backend regression tests for the Billbowl DEV Cover Invite flow after
the Billbuzz→Billbowl refactor."""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://rising-mobile-app-6.preview.emergentagent.com").rstrip("/")


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(api):
    r = api.get(f"{BASE_URL}/api/saves", timeout=30)
    assert r.status_code == 200, r.text
    saves = r.json().get("saves") or r.json() or []
    if saves:
        aid = saves[0].get("artist_id") or saves[0].get("id")
        if aid:
            return aid
    r = api.post(f"{BASE_URL}/api/game/init", json={
        "stage_name": "TEST_Zahara",
        "genre": "Pop",
        "home_market": "USA",
        "age": 24,
        "gender": "Feminino",
    }, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    return data.get("artist_id") or data.get("save", {}).get("artist_id")


# ---- /api/config flag exposure ----
def test_config_exposes_billbowl_dev_flag(api):
    r = api.get(f"{BASE_URL}/api/config", timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("billbowl_dev_tools_enabled") is True, data


# ---- billbowl home ----
def test_billbowl_home_reachable(api, artist_id):
    r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30)
    assert r.status_code == 200, r.text


# ---- DEV cover invite ----
def test_dev_cover_invite_creates_invited_state(api, artist_id):
    r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("ok") is True
    invite = data.get("invite") or {}
    assert invite.get("status") == "invited", invite

    # home should show the invite in cover_invite section
    home = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
    ci = home.get("cover_invite") or {}
    assert ci.get("status") == "invited", ci


# ---- cover-invite GET returns questions/themes/templates ----
def test_cover_invite_returns_questions_themes_templates(api, artist_id):
    # ensure an invite exists
    api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/cover-invite", timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    # Accept either top-level or nested invite structure
    payload = data.get("invite") or data
    keys = set(payload.keys())
    # At least one of these editorial fields should be present
    assert keys & {"questions", "themes", "templates", "interview_questions"}, data


# ---- accept response ----
def test_respond_accept(api, artist_id):
    api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    r = api.post(
        f"{BASE_URL}/api/billbowl/{artist_id}/cover-invite/respond",
        json={"accept": True}, timeout=30,
    )
    assert r.status_code == 200, r.text
    invite = (r.json().get("invite") or {})
    assert invite.get("status") == "accepted", invite


# ---- decline response ----
def test_respond_decline(api, artist_id):
    api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    r = api.post(
        f"{BASE_URL}/api/billbowl/{artist_id}/cover-invite/respond",
        json={"accept": False}, timeout=30,
    )
    assert r.status_code == 200, r.text
    invite = (r.json().get("invite") or {})
    assert invite.get("status") == "declined", invite


# ---- dev player cover ----
def test_dev_player_cover(api, artist_id):
    r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/player-cover", timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("ok") is True
    assert data.get("article"), data


# ---- 403 message shape when disabled (code-only check) ----
def test_disabled_message_defined_as_403():
    with open("/app/backend/billbowl_router.py", "r", encoding="utf-8") as f:
        code = f.read()
    assert "403" in code and "Billbowl DEV tools are disabled" in code


# ---- messages integration: DEV invite -> find message -> accept via messages ----
def test_messages_billbowl_cover_accept_syncs_invite(api, artist_id):
    # create fresh invite (which posts a message)
    r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    assert r.status_code == 200, r.text
    time.sleep(0.5)

    msgs = api.get(f"{BASE_URL}/api/messages/career/{artist_id}/messages", timeout=30).json()
    items = msgs.get("messages") or msgs if isinstance(msgs, list) else msgs.get("messages") or []
    if isinstance(msgs, dict) and "messages" in msgs:
        items = msgs["messages"]
    invite_msgs = [m for m in items if m.get("message_type") == "billbowl_cover_invite"]
    assert invite_msgs, f"no billbowl_cover_invite in messages: sample={items[:2]}"
    mid = invite_msgs[0].get("id")
    assert mid

    r2 = api.post(
        f"{BASE_URL}/api/messages/career/{artist_id}/message/{mid}/action",
        json={"action": "billbowl_cover_accept"}, timeout=45,
    )
    assert r2.status_code == 200, r2.text

    home = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
    assert (home.get("cover_invite") or {}).get("status") == "accepted", home.get("cover_invite")


def test_messages_billbowl_cover_decline_syncs_invite(api, artist_id):
    r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/dev/cover-invite", timeout=45)
    assert r.status_code == 200, r.text
    time.sleep(0.5)
    msgs = api.get(f"{BASE_URL}/api/messages/career/{artist_id}/messages", timeout=30).json()
    items = msgs["messages"] if isinstance(msgs, dict) and "messages" in msgs else (msgs if isinstance(msgs, list) else [])
    invite_msgs = [m for m in items if m.get("message_type") == "billbowl_cover_invite"]
    assert invite_msgs
    mid = invite_msgs[0]["id"]
    r2 = api.post(
        f"{BASE_URL}/api/messages/career/{artist_id}/message/{mid}/action",
        json={"action": "billbowl_cover_decline"}, timeout=45,
    )
    assert r2.status_code == 200, r2.text
    home = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
    assert (home.get("cover_invite") or {}).get("status") == "declined", home.get("cover_invite")


# ---- regression: no /api/billbuzz used in backend ----
def test_no_billbuzz_route_leftover(api):
    r = api.get(f"{BASE_URL}/api/billbuzz/dummy/home", timeout=10)
    # Should be 404 (route absent) — must NOT be 200
    assert r.status_code in (404, 405), r.status_code
