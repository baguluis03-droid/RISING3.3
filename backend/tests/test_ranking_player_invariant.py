"""Focused test: GET /api/world/engine/ranking/{artist_id} must ALWAYS include
the player record (`is_player: true`) regardless of limit (10, 100, 300),
even on a fresh save where the player would naturally rank > 200.

Player should be appended at the end of the slice with correct `global_rank`
reflecting their true rank in the full sorted list.
"""
import os
import uuid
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


@pytest.fixture(scope="module")
def fresh_artist(api):
    payload = {"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=90)
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    yield aid
    api.post(f"{BASE_URL}/api/game/reset/{aid}", timeout=60)


@pytest.mark.parametrize("limit", [10, 100, 300])
def test_ranking_always_includes_player(api, fresh_artist, limit):
    aid = fresh_artist
    r = api.get(
        f"{BASE_URL}/api/world/engine/ranking/{aid}?limit={limit}", timeout=30
    )
    assert r.status_code == 200, r.text
    body = r.json()
    arts = body.get("artists", [])
    total = body.get("total")
    assert isinstance(total, int) and total > 0, f"bad total: {total}"

    players = [a for a in arts if a.get("is_player")]
    assert len(players) == 1, (
        f"limit={limit}: expected exactly 1 player record, got {len(players)}; "
        f"arts_len={len(arts)} total={total}"
    )
    p = players[0]
    assert p.get("id") == aid, f"player id mismatch: {p.get('id')} vs {aid}"
    assert isinstance(p.get("global_rank"), int) and p["global_rank"] >= 1, (
        f"player.global_rank invalid: {p.get('global_rank')}"
    )
    # global_rank must reflect true rank, not be capped to limit
    assert p["global_rank"] <= total, (
        f"player.global_rank {p['global_rank']} > total {total}"
    )


def test_ranking_player_position_and_rank_consistency(api, fresh_artist):
    """If player ranks > cap, they should be appended at the END of artists[]
    with global_rank > cap. If they rank within cap, they should be in their
    natural sorted position (no duplicate)."""
    aid = fresh_artist
    # cap is min(200, limit). With limit=10 cap=10
    r = api.get(f"{BASE_URL}/api/world/engine/ranking/{aid}?limit=10", timeout=30)
    assert r.status_code == 200
    arts = r.json()["artists"]
    players = [a for a in arts if a.get("is_player")]
    assert len(players) == 1
    p = players[0]
    if p["global_rank"] > 10:
        # Appended after the cap slice — must be the last entry
        assert arts[-1].get("is_player") is True, (
            f"Player ranked {p['global_rank']} > cap 10 but not appended at end; "
            f"last entry is_player={arts[-1].get('is_player')}"
        )
        # And no other duplicates of player id in the slice
        dup = [a for a in arts[:-1] if a.get("id") == aid]
        assert not dup, "Player appears twice in artists[]"


def test_ranking_limit_cap_is_200(api, fresh_artist):
    """limit param is clamped to max 200 by spec; player append is in addition."""
    aid = fresh_artist
    r = api.get(f"{BASE_URL}/api/world/engine/ranking/{aid}?limit=300", timeout=30)
    assert r.status_code == 200
    arts = r.json()["artists"]
    # cap=200 + (possible 1 appended player) => <=201
    assert len(arts) <= 201, f"artists length {len(arts)} exceeds cap+player"
    players = [a for a in arts if a.get("is_player")]
    assert len(players) == 1
