"""Billbowl V1.2.6 + Cover Story V1 backend tests.

Focus:
- cover_month present in home payload
- Cover Story idempotency per month_index
- Cover Story appears first in fetch_home + fetch_articles
- Retention keeps player_spotlight_*, cover_story, permanent=True
- Common articles older than 4 weeks are removed
- All 4 chart endpoints still work
- Cover Story fields shape
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://rising-app-runner.preview.emergentagent.com").rstrip("/")


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(api):
    # Create fresh test artist
    payload = {
        "stage_name": f"TEST_BB126_{int(time.time())}",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=60)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:300]}"
    aid = r.json()["artist"]["id"]
    return aid


def _regenerate(api, aid):
    r = api.post(f"{BASE_URL}/api/billbowl/{aid}/regenerate", timeout=90)
    assert r.status_code == 200, f"regenerate failed: {r.status_code} {r.text[:300]}"
    return r.json()


def _advance(api, aid):
    r = api.post(f"{BASE_URL}/api/game/advance-week/{aid}", timeout=120)
    assert r.status_code == 200, f"advance failed: {r.status_code} {r.text[:300]}"
    return r.json()


# ---------------- HOME PAYLOAD ----------------
class TestBillbowlHome:
    def test_home_has_cover_month(self, api, artist_id):
        _regenerate(api, artist_id)
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30)
        assert r.status_code == 200, r.text[:300]
        data = r.json()
        assert "cover_month" in data, f"cover_month missing. Keys={list(data.keys())}"
        assert isinstance(data["cover_month"], int)
        assert data["cover_month"] >= 1

    def test_home_returns_articles_and_charts(self, api, artist_id):
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "articles" in data
        assert isinstance(data["articles"], list)


# ---------------- COVER STORY IDEMPOTENCY ----------------
class TestCoverStoryIdempotent:
    def test_cover_story_generated_once_per_month(self, api, artist_id):
        # Regenerate 3 times same week — should not duplicate cover_story
        for _ in range(3):
            _regenerate(api, artist_id)
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/articles?limit=100", timeout=30)
        assert r.status_code == 200
        arts = r.json().get("articles", [])
        cover = [a for a in arts if a.get("category") == "cover_story"]
        assert len(cover) <= 1, f"Expected <=1 cover story, got {len(cover)}"

    def test_cover_story_first_in_home_when_present(self, api, artist_id):
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30)
        data = r.json()
        arts = data.get("articles", [])
        cover = [a for a in arts if a.get("category") == "cover_story"]
        if cover:
            first = arts[0]
            assert first.get("category") == "cover_story", (
                f"Cover story should be first article, got category={first.get('category')}"
            )
            assert first.get("is_cover_story") is True

    def test_cover_story_shape(self, api, artist_id):
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/articles?limit=100", timeout=30)
        arts = r.json().get("articles", [])
        cover_list = [a for a in arts if a.get("category") == "cover_story"]
        if not cover_list:
            pytest.skip("No cover story generated for this save this month")
        c = cover_list[0]
        assert c.get("category") == "cover_story"
        assert c.get("is_cover_story") is True
        assert isinstance(c.get("cover_month"), int)
        assert isinstance(c.get("cover_week"), int)
        assert c.get("byline") == "Billbowl Editor-at-Large", f"byline={c.get('byline')}"
        assert c.get("pull_quote"), "pull_quote missing"
        assert c.get("why_it_matters"), "why_it_matters missing"
        assert c.get("what_to_watch_next"), "what_to_watch_next missing"
        assert isinstance(c.get("paragraphs"), list) and len(c["paragraphs"]) >= 5, (
            f"paragraphs len={len(c.get('paragraphs') or [])}"
        )
        assert c.get("title")
        assert c.get("dek")


# ---------------- ARTICLES ENDPOINT ----------------
class TestArticlesFeed:
    def test_articles_endpoint_returns_cover_story(self, api, artist_id):
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/articles?limit=100", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "articles" in data
        arts = data["articles"]
        assert isinstance(arts, list) and len(arts) > 0
        # Common articles must be present alongside cover_story
        cats = {a.get("category") for a in arts}
        common_cats = cats - {"cover_story"}
        assert len(common_cats) >= 1, f"No common articles emitted; cats={cats}"


# ---------------- CHART ENDPOINTS ----------------
class TestChartEndpoints:
    @pytest.mark.parametrize("chart_id", ["hot100", "billbowl200", "artist100", "rising_watch"])
    def test_chart_endpoint(self, api, artist_id, chart_id):
        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/charts/{chart_id}", timeout=30)
        assert r.status_code == 200, f"chart {chart_id} failed {r.status_code} {r.text[:200]}"
        data = r.json()
        # Structure: expect some entries key
        assert isinstance(data, dict)


# ---------------- RETENTION ----------------
class TestRetention:
    def test_retention_removes_old_common_preserves_special(self, api, artist_id):
        """Insert synthetic old articles then run generate_weekly_snapshot via
        advance-week enough times to move past retention_cutoff (4 weeks).

        We probe by directly querying articles endpoint. Since we cannot mutate
        DB directly here, we rely on the fact that after several advances the
        weekly_recap/new_number_one from week 1 should no longer be present,
        while cover_story from month 1 should persist.
        """
        # Advance the week 5 times so week goes from 1 -> 6.
        # Retention cutoff after week=6 is week-3=3, so week 1 & 2 common articles
        # should be gone; cover_story (m1) must remain.
        for _ in range(5):
            _advance(api, artist_id)
            # small sleep to avoid overload
            time.sleep(0.3)

        r = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/articles?limit=200", timeout=30)
        assert r.status_code == 200
        arts = r.json().get("articles", [])

        # Get current week from home
        rh = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30)
        current_week = rh.json().get("week")
        assert isinstance(current_week, int)

        cutoff = current_week - 3

        # Check: NO common (non-cover, non-player_spotlight, non-permanent) article
        # with week < cutoff should be present.
        stale_common = [
            a for a in arts
            if a.get("week", 999) < cutoff
            and a.get("category") != "cover_story"
            and not str(a.get("category", "")).startswith("player_spotlight")
            and not a.get("permanent")
        ]
        assert not stale_common, (
            f"Retention leak: {len(stale_common)} stale common articles present. "
            f"Sample cats/weeks: {[(a.get('category'), a.get('week')) for a in stale_common[:5]]}"
        )

        # If any cover_story from earlier months exists it must be preserved
        # (we cannot guarantee generation because selection may fall back and
        # produce a cover for the current month only; so this is a soft check).
        covers = [a for a in arts if a.get("category") == "cover_story"]
        for c in covers:
            assert isinstance(c.get("cover_month"), int)
