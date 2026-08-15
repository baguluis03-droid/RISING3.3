"""Verification: POST /api/game/reset/{artist_id} now also deletes the
artist document so /api/saves no longer lists the artist after reset.

Covers iteration_4 fix-verification cases:
1) init + reset → /api/saves drops the artist_id
2) 5x init+reset cycle → no orphans
3) Independent saves A and B; reset A only → B remains, A gone
"""
import os
import time
import uuid
import requests
import pytest

BASE = os.environ.get(
    "EXPO_BACKEND_URL",
    "https://rising-three.preview.emergentagent.com",
).rstrip("/") + "/api"


def _init(stage_name: str) -> str:
    r = requests.post(
        f"{BASE}/game/init",
        json={"stage_name": stage_name, "genre": "Pop"},
        timeout=60,
    )
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:200]}"
    artist_id = r.json()["artist"]["id"]
    assert artist_id
    return artist_id


def _reset(artist_id: str) -> dict:
    r = requests.post(f"{BASE}/game/reset/{artist_id}", timeout=60)
    assert r.status_code == 200, f"reset failed: {r.status_code} {r.text[:200]}"
    body = r.json()
    return body


def _saves_artist_ids() -> set:
    r = requests.get(f"{BASE}/saves", timeout=30)
    assert r.status_code == 200, f"saves failed: {r.status_code}"
    return {s["artist_id"] for s in r.json().get("saves", [])}


# ---- Tag every save with a unique suffix to avoid cross-run noise. ----
TAG = uuid.uuid4().hex[:8]


def test_reset_removes_artist_from_saves():
    aid = _init(f"FixVerifyA_{TAG}")
    assert aid in _saves_artist_ids(), "newly-init artist must appear in /saves"

    body = _reset(aid)
    assert body.get("ok") is True
    assert "artists" in body.get("cleared", []), (
        "reset response must declare 'artists' was cleared"
    )

    # Eventual-consistency safety: tiny wait then assert removal.
    time.sleep(0.5)
    assert aid not in _saves_artist_ids(), (
        "artist_id still appears in /saves after reset — orphan bug regressed"
    )


def test_reset_cycle_no_orphans():
    created = []
    for i in range(5):
        aid = _init(f"FixVerifyCycle_{TAG}_{i}")
        created.append(aid)
        _reset(aid)

    time.sleep(0.5)
    current = _saves_artist_ids()
    leaked = [a for a in created if a in current]
    assert not leaked, f"orphan artists after 5-cycle reset: {leaked}"


def test_independent_saves_isolated_on_reset():
    aid_a = _init(f"FixVerifySoloA_{TAG}")
    aid_b = _init(f"FixVerifySoloB_{TAG}")

    saves_before = _saves_artist_ids()
    assert aid_a in saves_before
    assert aid_b in saves_before

    _reset(aid_a)
    time.sleep(0.5)
    saves_after = _saves_artist_ids()

    assert aid_a not in saves_after, "A should be gone after its own reset"
    assert aid_b in saves_after, "B should still exist (reset A only)"

    # cleanup B so we don't leave permanent test data
    _reset(aid_b)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
