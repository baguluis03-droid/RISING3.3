"""
Rising Star 3.2 — Iteration 19 Runtime Validation Pass

Focus areas of THIS pass (do not duplicate iter18):
1) Hotfix regression: /api/work/options + /api/work/start must NOT crash with
   NameError (`init_regional_popularity_safe`).
2) Messages quick-reply persistence across advance-week.
3) Space Edit Profile PATCH persistence (name/handle/bio/website/avatar/banner).
4) Space post creation uses saved avatar.
5) Space feed loads and does not include fake manager/label/festival copy.
6) Welcome message author must be Rising Star Guide / System (not Manager/Label).
"""
import os
import time
import base64

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL") or "http://localhost:8001"
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    return sess


@pytest.fixture(scope="module")
def aid(s):
    ts = int(time.time())
    payload = {"stage_name": f"TEST_RS32I19_{ts}", "genre": "Pop", "home_market": "USA", "country": "USA"}
    r = s.post(f"{API}/game/init", json=payload, timeout=30)
    assert r.status_code == 200, r.text[:400]
    j = r.json()
    _id = (j.get("artist") or {}).get("id") or j.get("artist_id")
    assert _id
    return _id


# ------------------- HOTFIX: init_regional_popularity_safe ------------------
class TestWorkHotfix:
    def test_work_options_returns_200(self, s, aid):
        r = s.get(f"{API}/work/options/{aid}", timeout=20)
        assert r.status_code == 200, r.text[:500]
        j = r.json()
        assert "jobs" in j and "gigs" in j
        assert isinstance(j["jobs"], list) and isinstance(j["gigs"], list)
        assert "home_market_popularity" in j

    def test_work_start_no_name_error(self, s, aid):
        # Pick any jobs entry that is not locked; else expect 400 (rule) but NOT 500 NameError.
        r = s.get(f"{API}/work/options/{aid}", timeout=20)
        assert r.status_code == 200
        j = r.json()
        target = None
        for o in j.get("jobs", []) + j.get("gigs", []):
            if not o.get("locked") and o.get("can_afford_energy", True):
                target = o
                break
        if not target:
            pytest.skip("No unlocked/affordable work option at week 1 — hotfix path can't be exercised via start.")
        kind = "job" if target in j.get("jobs", []) else "gig"
        r2 = s.post(f"{API}/work/start", json={"artist_id": aid, "kind": kind, "id": target["id"]}, timeout=20)
        assert r2.status_code != 500, f"NameError/500 crash regression: {r2.status_code} {r2.text[:400]}"
        assert r2.status_code in (200, 400), r2.text[:400]


# --------------------------- MESSAGES REALITY ------------------------------
BANNED_AUTHORS = {"manager", "empresário", "empresario", "label", "gravadora"}


class TestMessagesWelcome:
    def test_welcome_from_guide_or_system(self, s, aid):
        r = s.get(f"{API}/messages/career/{aid}/messages", timeout=20)
        assert r.status_code == 200
        msgs = r.json().get("messages") or []
        assert msgs, "expected welcome message"
        # newest-first: welcome is usually last or first — check every unread message author
        for m in msgs:
            author = (m.get("from") or m.get("author") or m.get("sender_name") or "").lower()
            for banned in BANNED_AUTHORS:
                assert banned not in author, f"Manager/Label author detected in inbox: {author!r} — msg={m}"


class TestQuickReplyPersistence:
    def test_quick_reply_survives_advance_week(self, s, aid):
        # 1) get inbox
        r = s.get(f"{API}/messages/career/{aid}/messages", timeout=20)
        msgs = r.json().get("messages") or []
        assert msgs, "no messages"
        target = msgs[0]
        mid = target.get("id") or target.get("_id") or target.get("message_id")
        assert mid, f"message has no id: {target}"

        # 2) mark read (best-effort)
        s.post(f"{API}/messages/career/{aid}/message/{mid}/read", json={}, timeout=15)

        # 3) send a quick reply action
        action_payload = {
            "action": "quick_reply",
            "payload": {"quick_reply_text": "TEST_QR_iter19"},
        }
        ra = s.post(
            f"{API}/messages/career/{aid}/message/{mid}/action",
            json=action_payload,
            timeout=20,
        )
        # if this specific message doesn't accept quick_reply, try another
        if ra.status_code >= 400:
            for m in msgs[1:6]:
                mid2 = m.get("id") or m.get("message_id")
                if not mid2:
                    continue
                ra = s.post(
                    f"{API}/messages/career/{aid}/message/{mid2}/action",
                    json=action_payload,
                    timeout=20,
                )
                if ra.status_code < 400:
                    mid = mid2
                    break
        assert ra.status_code < 400, f"quick reply failed on all sampled messages: {ra.status_code} {ra.text[:300]}"

        # 4) re-GET inbox: reply must be present in the target message metadata/thread
        r2 = s.get(f"{API}/messages/career/{aid}/messages", timeout=20)
        found = False
        for m in r2.json().get("messages") or []:
            if (m.get("id") or m.get("message_id")) == mid:
                blob = str(m).lower()
                if "test_qr_iter19" in blob:
                    found = True
                break
        assert found, "Quick reply text not persisted in message doc"

        # 5) advance a week
        rw = s.post(f"{API}/game/advance-week/{aid}", timeout=60)
        assert rw.status_code == 200, rw.text[:300]

        # 6) re-check reply is still there
        r3 = s.get(f"{API}/messages/career/{aid}/messages", timeout=20)
        still_found = False
        for m in r3.json().get("messages") or []:
            if (m.get("id") or m.get("message_id")) == mid:
                if "test_qr_iter19" in str(m).lower():
                    still_found = True
                break
        assert still_found, "Quick reply text LOST after advance-week"


class TestNoFakeAutoMessages:
    """Advance a few weeks and verify no fake manager/label/festival/tour/awards
    messages appeared."""

    def test_no_fake_industry_actors_over_weeks(self, s, aid):
        forbidden = ["manager", "empresário", "empresario", "gravadora", "label agent",
                     "festival organizer", "tour promoter", "awards committee",
                     "social media team"]
        for _ in range(3):
            s.post(f"{API}/game/advance-week/{aid}", timeout=60)
        r = s.get(f"{API}/messages/career/{aid}/messages", timeout=20)
        msgs = r.json().get("messages") or []
        for m in msgs:
            author = (m.get("from") or m.get("author") or m.get("sender_name") or "").lower()
            for bad in forbidden:
                assert bad not in author, f"forbidden auto actor spawned: {author!r} — {m}"


# --------------------------- SPACE PROFILE PATCH ---------------------------
_1x1_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"
    "DwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


class TestSpaceProfilePatch:
    def test_get_profile_ok(self, s, aid):
        r = s.get(f"{API}/space/{aid}/profile", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_patch_profile_persists(self, s, aid):
        body = {
            "display_name": "TEST_UPDATED_NAME",
            "handle": f"test_h_{int(time.time())}",
            "bio": "TEST_BIO_iter19",
            "website": "https://example.com/artist",
            "country": "BR",
            "avatar_b64": _1x1_PNG_B64,
            "banner_b64": _1x1_PNG_B64,
        }
        r = s.patch(f"{API}/space/{aid}/profile", json=body, timeout=25)
        assert r.status_code == 200, r.text[:400]

        # Re-GET and verify persistence
        r2 = s.get(f"{API}/space/{aid}/profile", timeout=20)
        assert r2.status_code == 200
        prof = r2.json()
        # Profile could be nested — flatten to string
        blob = str(prof).lower()
        assert "test_updated_name" in blob, f"display_name not persisted. Profile: {prof}"
        assert "test_bio_iter19" in blob, "bio not persisted"
        assert "example.com/artist" in blob, "website not persisted"


class TestSpacePostUsesAvatar:
    def test_post_creates_and_carries_avatar(self, s, aid):
        # Ensure avatar was set (previous test), else set here.
        s.patch(f"{API}/space/{aid}/profile", json={"avatar_b64": _1x1_PNG_B64}, timeout=20)
        r = s.post(f"{API}/space/{aid}/posts", json={"body": "TEST_POST_iter19"}, timeout=20)
        assert r.status_code == 200, r.text[:400]
        # feed should contain post
        fr = s.get(f"{API}/space/{aid}/feed", timeout=20)
        assert fr.status_code == 200
        feed_data = fr.json()
        posts = feed_data.get("items") or feed_data.get("posts") if isinstance(feed_data, dict) else feed_data
        found = False
        for p in (posts or []):
            if "TEST_POST_iter19" in str(p.get("body", "")):
                # avatar should be non-empty string
                if p.get("author_avatar"):
                    found = True
                    break
        assert found, f"player post did not surface with avatar in feed. Posts sample: {[{'body': p.get('body'), 'avatar_len': len(p.get('author_avatar') or '')} for p in (posts or [])[:5]]}"


# --------------------------- SPACE FEED CLEANLINESS ------------------------
class TestSpaceFeedCoherent:
    def test_no_fake_industry_actors_in_feed(self, s, aid):
        r = s.get(f"{API}/space/{aid}/feed", timeout=20)
        assert r.status_code == 200
        blob = str(r.json()).lower()
        # very light heuristic — fake manager/label posts shouldn't be present
        for bad in ("your manager posted", "seu empresário postou", "your label posted", "sua gravadora postou"):
            assert bad not in blob, f"fake industry actor detected in space feed: {bad!r}"
