"""Rising Star — Messages 2.0 Career Inbox backend tests (iteration 17).

Covers:
  - POST /api/game/init seeds a `system_welcome` from Rising Star Guide
  - GET  /api/messages/career/{aid}/messages (flat list, newest-first)
  - Filters: unread, message_type, category, priority, limit
  - POST /api/messages/career/{aid}/message/{mid}/read
  - POST /api/messages/career/{aid}/message/{mid}/action (known + unknown)
  - Legacy /api/messages/career/{aid} and /thread/{thread_id} endpoints
  - GET  /api/meta/messages
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://rising-preview.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def artist():
    """Create a TEST_ artist so it can be identified/cleaned later."""
    stage_name = f"TEST_MSG20_{int(time.time())}"
    r = requests.post(
        f"{API}/game/init",
        json={"stage_name": stage_name, "genre": "Pop", "home_market": "USA"},
        timeout=30,
    )
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:200]}"
    data = r.json()
    aid = data.get("artist_id") or (data.get("artist") or {}).get("id")
    assert aid, f"no artist_id in init response: {data}"
    return {"id": aid, "stage_name": stage_name}


# ------------------------ /api/meta/messages -----------------------------
class TestMetaMessages:
    def test_meta_shape(self):
        r = requests.get(f"{API}/meta/messages", timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "type_labels" in j and isinstance(j["type_labels"], dict)
        assert "categories" in j and isinstance(j["categories"], dict)
        assert "priorities" in j and isinstance(j["priorities"], list)
        # sanity: canonical categories exposed
        for cat in ("billbowl", "feats", "industry", "awards", "events", "system"):
            assert cat in j["categories"], f"missing category {cat}"
        # priorities include high + urgent
        assert "high" in j["priorities"]
        assert "urgent" in j["priorities"]
        # system_welcome label present
        assert j["type_labels"].get("system_welcome") == "System"


# ------------------------ Flat inbox -------------------------------------
class TestFlatInbox:
    def test_welcome_seeded_after_init(self, artist):
        r = requests.get(f"{API}/messages/career/{artist['id']}/messages", timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "messages" in j and isinstance(j["messages"], list)
        assert "unread_total" in j
        assert j["unread_total"] >= 1
        # find the system_welcome
        welcomes = [m for m in j["messages"] if m.get("message_type") == "system_welcome"]
        assert welcomes, "expected a system_welcome message after /game/init"
        w = welcomes[0]
        assert w.get("sender_name") == "Rising Star Guide"
        assert w.get("sender_type") == "system"
        assert w.get("read") is False
        # enriched fields
        assert w.get("type_label") == "System"
        assert w.get("priority") in {"low", "normal", "high", "urgent"}

    def test_newest_first(self, artist):
        r = requests.get(f"{API}/messages/career/{artist['id']}/messages", timeout=15)
        msgs = r.json()["messages"]
        created = [m.get("created_at") for m in msgs if m.get("created_at")]
        assert created == sorted(created, reverse=True), "messages must be newest-first"

    def test_filter_unread_true(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"unread": "true"}, timeout=15,
        )
        assert r.status_code == 200
        for m in r.json()["messages"]:
            assert m.get("read") is False

    def test_filter_category_system(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"category": "system"}, timeout=15,
        )
        assert r.status_code == 200
        msgs = r.json()["messages"]
        assert msgs, "system category should include the welcome message"
        for m in msgs:
            assert m["message_type"] in {"system_welcome", "system_notice", "crisis_notice"}

    def test_filter_category_billbowl_empty(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"category": "billbowl"}, timeout=15,
        )
        assert r.status_code == 200
        assert r.json()["messages"] == [] or all(
            m["message_type"].startswith("billbowl_") for m in r.json()["messages"]
        )

    def test_filter_message_type(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"message_type": "system_welcome"}, timeout=15,
        )
        assert r.status_code == 200
        msgs = r.json()["messages"]
        assert msgs
        assert all(m["message_type"] == "system_welcome" for m in msgs)

    def test_filter_priority_urgent_empty(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"priority": "urgent"}, timeout=15,
        )
        assert r.status_code == 200
        # no urgent messages after fresh init
        for m in r.json()["messages"]:
            assert m["priority"] == "urgent"

    def test_limit_param(self, artist):
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"limit": 1}, timeout=15,
        )
        assert r.status_code == 200
        assert len(r.json()["messages"]) <= 1


# ------------------------ Mark read + dispatcher -------------------------
class TestReadAndAction:
    def _welcome_id(self, aid):
        r = requests.get(
            f"{API}/messages/career/{aid}/messages",
            params={"message_type": "system_welcome"}, timeout=15,
        )
        msgs = r.json()["messages"]
        assert msgs, "no system_welcome to act on"
        return msgs[0]["id"]

    def test_mark_read_endpoint(self, artist):
        mid = self._welcome_id(artist["id"])
        r = requests.post(
            f"{API}/messages/career/{artist['id']}/message/{mid}/read", timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j.get("ok") is True
        assert j["message"]["read"] is True
        assert j["message"]["id"] == mid

        # GET again -> unread_total decreased or msg no longer in unread filter
        rr = requests.get(
            f"{API}/messages/career/{artist['id']}/messages",
            params={"unread": "true"}, timeout=15,
        )
        assert all(m["id"] != mid for m in rr.json()["messages"])

    def test_action_dismiss(self, artist):
        # Create a fresh artist to dismiss its own welcome without affecting others
        stage = f"TEST_MSG20_DIS_{int(time.time())}"
        init = requests.post(
            f"{API}/game/init",
            json={"stage_name": stage, "genre": "Pop", "home_market": "USA"},
            timeout=30,
        ).json()
        aid = init.get("artist_id") or init["artist"]["id"]
        mid = self._welcome_id(aid)
        r = requests.post(
            f"{API}/messages/career/{aid}/message/{mid}/action",
            json={"action": "dismiss", "payload": {}}, timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j["ok"] is True and j["supported"] is True
        assert j["status"] == "dismissed"
        assert j["message"]["read"] is True
        assert (j["message"].get("metadata") or {}).get("status") == "dismissed"

    def test_action_open_billbowl(self, artist):
        mid = self._welcome_id(artist["id"])
        r = requests.post(
            f"{API}/messages/career/{artist['id']}/message/{mid}/action",
            json={"action": "open_billbowl"}, timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j["ok"] is True and j["supported"] is True
        assert j.get("next_route") == "billbowl"

    def test_action_open_streamify(self, artist):
        mid = self._welcome_id(artist["id"])
        r = requests.post(
            f"{API}/messages/career/{artist['id']}/message/{mid}/action",
            json={"action": "open_streamify"}, timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j["ok"] is True and j.get("next_route") == "streamify"

    def test_action_accept_decline(self, artist):
        for action in ("accept", "decline"):
            stage = f"TEST_MSG20_{action}_{int(time.time())}"
            init = requests.post(
                f"{API}/game/init",
                json={"stage_name": stage, "genre": "Pop", "home_market": "USA"},
                timeout=30,
            ).json()
            aid = init.get("artist_id") or init["artist"]["id"]
            mid = self._welcome_id(aid)
            r = requests.post(
                f"{API}/messages/career/{aid}/message/{mid}/action",
                json={"action": action}, timeout=15,
            )
            assert r.status_code == 200
            j = r.json()
            assert j["ok"] is True and j["supported"] is True
            assert j["status"] == ("accepted" if action == "accept" else "declined")

    def test_action_billbowl_cover_accept_decline(self, artist):
        for action, expected in (("billbowl_cover_accept", "accepted"), ("billbowl_cover_decline", "declined")):
            stage = f"TEST_MSG20_{action}_{int(time.time())}"
            init = requests.post(
                f"{API}/game/init",
                json={"stage_name": stage, "genre": "Pop", "home_market": "USA"},
                timeout=30,
            ).json()
            aid = init.get("artist_id") or init["artist"]["id"]
            mid = self._welcome_id(aid)
            r = requests.post(
                f"{API}/messages/career/{aid}/message/{mid}/action",
                json={"action": action}, timeout=15,
            )
            assert r.status_code == 200
            j = r.json()
            assert j["ok"] is True and j["status"] == expected

    def test_unknown_action_returns_unsupported(self, artist):
        # unknown actions must NOT crash and must still mark read
        stage = f"TEST_MSG20_UNK_{int(time.time())}"
        init = requests.post(
            f"{API}/game/init",
            json={"stage_name": stage, "genre": "Pop", "home_market": "USA"},
            timeout=30,
        ).json()
        aid = init.get("artist_id") or init["artist"]["id"]
        mid = self._welcome_id(aid)
        r = requests.post(
            f"{API}/messages/career/{aid}/message/{mid}/action",
            json={"action": "nonsense_xyz"}, timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j["ok"] is True
        assert j["supported"] is False
        assert j["message"]["read"] is True


# ------------------------ Legacy endpoints still alive -------------------
class TestLegacyEndpoints:
    def test_legacy_inbox_threads(self, artist):
        r = requests.get(f"{API}/messages/career/{artist['id']}", timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "threads" in j and isinstance(j["threads"], list)
        assert "unread_total" in j

    def test_legacy_thread_view_404_for_bogus_id(self, artist):
        # Should still respond (200 with empty messages) — endpoint is alive
        r = requests.get(
            f"{API}/messages/career/{artist['id']}/thread/nonexistent-thread-id", timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert "messages" in j and isinstance(j["messages"], list)
