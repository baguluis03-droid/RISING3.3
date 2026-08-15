"""Smoke tests for Rising Star backend after repo clone."""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or "https://31e23387-017f-476c-9b85-b464b15b323e.preview.emergentagent.com"
BASE_URL = BASE_URL.rstrip("/")


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# Health / root
def test_api_root(api):
    r = api.get(f"{BASE_URL}/api/", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert "app" in data


# Public/simple GET
def test_title_suggest(api):
    r = api.get(f"{BASE_URL}/api/songs/title-suggest?genre=Pop", timeout=30)
    assert r.status_code == 200
    assert "title" in r.json()


# Mongo write+read via game/init -> game/state
@pytest.fixture(scope="module")
def created_artist(api):
    payload = {"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["artist"]["stage_name"] == payload["stage_name"]
    assert data["state"]["week"] == 1
    yield data["artist"]["id"]
    # Cleanup
    api.post(f"{BASE_URL}/api/game/reset/{data['artist']['id']}", timeout=30)


def test_game_state_persisted(api, created_artist):
    r = api.get(f"{BASE_URL}/api/game/state/{created_artist}", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert data["artist"]["id"] == created_artist
    assert data["state"]["money"] == 5000


def test_list_npcs_seeded(api, created_artist):
    r = api.get(f"{BASE_URL}/api/npcs/{created_artist}", timeout=15)
    assert r.status_code == 200
    npcs = r.json()
    assert isinstance(npcs, list)
    assert len(npcs) > 0


def test_world_engine_stats(api, created_artist):
    r = api.get(f"{BASE_URL}/api/world/engine/stats/{created_artist}", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert data["total_npcs"] > 0


def test_finances(api, created_artist):
    r = api.get(f"{BASE_URL}/api/finances/{created_artist}", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert data["balance"] == 5000
    assert data["total_income"] >= 5000


def test_messages_seeded(api, created_artist):
    r = api.get(f"{BASE_URL}/api/messages/{created_artist}", timeout=15)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_news_seeded(api, created_artist):
    r = api.get(f"{BASE_URL}/api/news/{created_artist}", timeout=15)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_analytics(api, created_artist):
    r = api.get(f"{BASE_URL}/api/analytics/{created_artist}", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert "total_streams" in data


def test_invalid_artist_404(api):
    r = api.get(f"{BASE_URL}/api/game/state/{uuid.uuid4()}", timeout=15)
    assert r.status_code == 404
