"""Billbowl V1.3.3 — Typography styles + Text color palettes.

Coverage:
- GET /api/billbowl/{aid}/cover-invite (even without invite) returns
  typography_styles (>=5), text_color_styles (==9), text_color_palettes dict.
- POST /api/billbowl/{aid}/cover-pending persists selected_typography_style and
  selected_text_color_style, and silently ignores invalid values.
- POST /api/billbowl/{aid}/cover-pending/publish echoes them into the article's
  magazine_cover with typography_style / text_color_style / text_color_palette.
- With no typography/color selected, magazine_cover.typography_style defaults
  to 'classic_editorial' and text_color_style is None (or missing).
"""
import os
import sys
import time
import pytest
import requests
pymongo = pytest.importorskip("pymongo", reason="requires MongoDB integration dependencies")
MongoClient = pymongo.MongoClient
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")

from billbowl_v1 import (  # noqa: E402
    COVER_TYPOGRAPHY_STYLES,
    COVER_TEXT_COLOR_STYLES,
)

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").strip('"').rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)

MONGO_URL = os.environ["MONGO_URL"].strip('"')
DB_NAME = os.environ["DB_NAME"].strip('"')

REQUIRED_TYPO = {
    "classic_editorial", "bold_pop", "condensed_industry",
    "minimal_clean", "fashion_luxe",
}
REQUIRED_PALETTES = {
    "champagne_gold", "silver_black", "deep_burgundy", "royal_blue",
    "emerald_luxury", "hot_pink_pop", "ice_blue", "cream_editorial",
    "violet_neon",
}
REQUIRED_PALETTE_KEYS = {
    "artistName", "headline", "coverLines", "issueLabel",
    "bottomLine", "barcode", "accent",
}


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def mongo():
    client = MongoClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


@pytest.fixture(scope="module")
def artist_id(api, mongo):
    payload = {
        "stage_name": f"TEST_BB_V133_{int(time.time())}",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=60)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:300]}"
    aid = r.json()["artist"]["id"]
    yield aid


def _cleanup_bb(mongo, aid):
    mongo.billbowl_cover_invites.delete_many({"artist_id": aid})
    mongo.billbowl_articles.delete_many({"artist_id": aid})
    mongo.career_messages.delete_many({"artist_id": aid})


def _set_week(mongo, aid, week):
    mongo.game_states.update_one(
        {"artist_id": aid}, {"$set": {"week": int(week)}}
    )


def _bootstrap_invite(api, mongo, aid):
    _cleanup_bb(mongo, aid)
    _set_week(mongo, aid, 2)
    r = api.post(f"{BASE_URL}/api/billbowl/{aid}/dev/cover-invite", timeout=60)
    assert r.status_code == 200, f"dev invite failed: {r.text[:300]}"
    r = api.post(
        f"{BASE_URL}/api/billbowl/{aid}/cover-invite/respond",
        json={"accept": True}, timeout=30,
    )
    assert r.status_code == 200, f"accept failed: {r.text[:300]}"


# ---------------------------------------------------------------------------
# 1. GET /cover-invite exposes typography + text color options (even w/o invite)
# ---------------------------------------------------------------------------
class TestGetInviteOptions:
    def test_options_present_without_invite(self, api, mongo, artist_id):
        # Ensure NO invite exists at all
        mongo.billbowl_cover_invites.delete_many({"artist_id": artist_id})
        r = api.get(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-invite", timeout=30
        )
        assert r.status_code == 200, f"GET failed: {r.status_code} {r.text[:300]}"
        body = r.json()

        # typography_styles
        typo = body.get("typography_styles")
        assert isinstance(typo, list) and len(typo) >= 5, f"typo list bad: {typo}"
        for k in REQUIRED_TYPO:
            assert k in typo, f"missing typography style: {k}"

        # text_color_styles
        colors = body.get("text_color_styles")
        assert isinstance(colors, list), f"text_color_styles not list: {colors}"
        assert len(colors) == 9, f"expected exactly 9 palettes, got {len(colors)}"
        for k in REQUIRED_PALETTES:
            assert k in colors, f"missing palette key: {k}"

        # text_color_palettes (dict with required keys per palette)
        palettes = body.get("text_color_palettes")
        assert isinstance(palettes, dict), f"palettes not dict: {type(palettes)}"
        for k in REQUIRED_PALETTES:
            assert k in palettes, f"palette {k} missing from dict"
            palette = palettes[k]
            assert isinstance(palette, dict)
            missing = REQUIRED_PALETTE_KEYS - set(palette.keys())
            assert not missing, f"{k} missing keys: {missing}"

    def test_backend_constants_align_with_response(self):
        # Sanity: backend constants match the required sets.
        assert set(COVER_TYPOGRAPHY_STYLES) >= REQUIRED_TYPO
        assert set(COVER_TEXT_COLOR_STYLES.keys()) == REQUIRED_PALETTES


# ---------------------------------------------------------------------------
# 2. POST /cover-pending persists selected typography + color
# ---------------------------------------------------------------------------
class TestPendingPersistsSelection:
    def test_valid_selection_saved(self, api, mongo, artist_id):
        _bootstrap_invite(api, mongo, artist_id)
        payload = {
            "selected_theme": "classic_black_gold",
            "selected_template": "billbowl_top_logo",
            "selected_typography_style": "bold_pop",
            "selected_text_color_style": "champagne_gold",
            "interview_answers": {
                "q1": "a", "q2": "b", "q3": "c", "q4": "d", "q5": "e"
            },
        }
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending",
            json=payload, timeout=30,
        )
        assert r.status_code == 200, f"pending failed: {r.text[:300]}"

        # Verify via GET
        r = api.get(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-invite", timeout=30
        )
        inv = r.json().get("invite") or {}
        assert inv.get("selected_typography_style") == "bold_pop"
        assert inv.get("selected_text_color_style") == "champagne_gold"

        # And directly in mongo
        doc = mongo.billbowl_cover_invites.find_one({"artist_id": artist_id})
        assert doc is not None
        assert doc.get("selected_typography_style") == "bold_pop"
        assert doc.get("selected_text_color_style") == "champagne_gold"

    def test_invalid_selection_silently_ignored(self, api, mongo, artist_id):
        # Prior test set bold_pop + champagne_gold; now try to overwrite w/ junk
        payload = {
            "selected_typography_style": "not_a_real_style",
            "selected_text_color_style": "not_a_real_color",
        }
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending",
            json=payload, timeout=30,
        )
        assert r.status_code == 200, f"pending failed: {r.text[:300]}"
        # Values should NOT have changed — invalid inputs silently ignored.
        doc = mongo.billbowl_cover_invites.find_one({"artist_id": artist_id})
        assert doc.get("selected_typography_style") == "bold_pop"
        assert doc.get("selected_text_color_style") == "champagne_gold"


# ---------------------------------------------------------------------------
# 3. Publish → article.magazine_cover carries typography + color palette
# ---------------------------------------------------------------------------
class TestPublishEchoesTypographyColor:
    def test_publish_returns_typography_and_palette(self, api, mongo, artist_id):
        # State from prior test class is preserved (bold_pop + champagne_gold).
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=60,
        )
        assert r.status_code == 200, f"publish failed: {r.status_code} {r.text[:400]}"
        body = r.json()
        art = body.get("article")
        assert art, "no article in publish response"
        mc = art.get("magazine_cover")
        assert isinstance(mc, dict), f"magazine_cover missing: {mc}"

        assert mc.get("typography_style") == "bold_pop"
        assert mc.get("text_color_style") == "champagne_gold"

        palette = mc.get("text_color_palette")
        assert isinstance(palette, dict), f"palette missing: {palette}"
        expected = COVER_TEXT_COLOR_STYLES["champagne_gold"]
        # Every key from the source palette should be present with same value.
        for k, v in expected.items():
            assert palette.get(k) == v, f"palette[{k}] {palette.get(k)} != {v}"

    def test_defaults_when_no_typography_or_color(self, api, mongo, artist_id):
        # Fresh invite, DO NOT set typography or color.
        _bootstrap_invite(api, mongo, artist_id)
        payload = {
            "selected_theme": "classic_black_gold",
            "selected_template": "billbowl_top_logo",
            "interview_answers": {
                "q1": "a", "q2": "b", "q3": "c", "q4": "d", "q5": "e"
            },
        }
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending",
            json=payload, timeout=30,
        )
        assert r.status_code == 200
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=60,
        )
        assert r.status_code == 200, f"publish failed: {r.text[:400]}"
        mc = r.json()["article"]["magazine_cover"]
        assert mc.get("typography_style") == "classic_editorial"
        # text_color_style may be None or missing entirely
        assert mc.get("text_color_style") in (None,), (
            f"expected None text_color_style, got {mc.get('text_color_style')}"
        )
        assert mc.get("text_color_palette") in (None,), (
            f"expected None text_color_palette, got {mc.get('text_color_palette')}"
        )


# ---------------------------------------------------------------------------
# 4. Regression: publish still fails 400 on empty answers
# ---------------------------------------------------------------------------
class TestPublishStillValidates:
    def test_empty_answers_still_400(self, api, mongo, artist_id):
        _bootstrap_invite(api, mongo, artist_id)
        payload = {
            "selected_theme": "classic_black_gold",
            "selected_template": "billbowl_top_logo",
            "interview_answers": {
                "q1": "", "q2": "  ", "q3": "", "q4": "", "q5": ""
            },
        }
        # server allows saving pending even with empty answers, but publish blocks
        api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending",
            json=payload, timeout=30,
        )
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=30,
        )
        assert r.status_code == 400
        detail = r.json().get("detail", "")
        assert "Responda todas as perguntas para publicar a capa." in detail
