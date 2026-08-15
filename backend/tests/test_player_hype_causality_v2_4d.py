import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import streamify_router
import world_engine_sim


class _UpdateResult:
    modified_count = 1


class _Artists:
    def __init__(self, doc):
        self.doc = dict(doc)

    async def find_one(self, query, projection=None):
        if query.get("id") != self.doc.get("id"):
            return None
        return dict(self.doc)

    async def update_one(self, query, update):
        assert query.get("id") == self.doc.get("id")
        self.doc.update((update or {}).get("$set") or {})
        return _UpdateResult()


class _Events:
    def __init__(self):
        self.rows = []

    async def insert_one(self, doc):
        self.rows.append(dict(doc))
        return _UpdateResult()


class _DB:
    def __init__(self, doc):
        self.artists = _Artists(doc)
        self.event_logs = _Events()


def _run_update(doc, **kwargs):
    db = _DB(doc)
    result = asyncio.run(
        world_engine_sim.update_player_hype(
            db,
            doc["id"],
            kwargs.pop("new_week", 2),
            weekly_streams=kwargs.pop("weekly_streams", 0),
            hits=kwargs.pop("hits", []),
            flops=kwargs.pop("flops", []),
            chart_top10=kwargs.pop("chart_top10", False),
            season_bonus=kwargs.pop("season_bonus", 0),
        )
    )
    return db.artists.doc, result


def test_zero_state_inactivity_never_creates_hype_or_popularity():
    artist = {"id": "player-1", "hype": 0, "fame": 0, "monthly_listeners": 0}
    for week in range(2, 10):
        artist, result = _run_update(artist, new_week=week)
        assert artist["hype"] == 0
        assert artist["popularity"] == 0
        assert result["delta"] == 0
        assert artist["player_hype_last_reason"] == "inactive_zero_hold"


def test_tiny_release_without_reach_does_not_create_fixed_hype_floor():
    artist, result = _run_update(
        {"id": "player-2", "hype": 0, "fame": 0, "monthly_listeners": 0},
        weekly_streams=3,
    )
    assert artist["hype"] == 0
    assert artist["popularity"] == 0
    assert result["reasons"] == ["low_reach_no_hype"]


def test_real_public_signal_can_raise_hype():
    artist, result = _run_update(
        {"id": "player-3", "hype": 0, "fame": 0, "monthly_listeners": 0},
        weekly_streams=150_000,
        hits=["Breakout"],
        chart_top10=True,
    )
    assert artist["hype"] > 0
    assert result["delta"] > 0
    assert "hit_release" in result["reasons"]
    assert "chart_top10" in result["reasons"]


def test_existing_hype_decays_toward_zero_when_quiet():
    artist, result = _run_update(
        {"id": "player-4", "hype": 20, "fame": 0, "monthly_listeners": 0},
        weekly_streams=0,
    )
    assert 0 <= artist["hype"] < 20
    assert result["delta"] < 0


def test_streamify_top_songs_hides_exact_title_collision_across_artists():
    rows = [
        {"title": "Moonlight Over You", "artist": "Artist A", "_score": 100, "total_streams": 1000},
        {"title": "Moonlight Over You", "artist": "Artist B", "_score": 90, "total_streams": 900},
        {"title": "Different Song", "artist": "Artist C", "_score": 80, "total_streams": 800},
    ]
    out = streamify_router._dedupe_ranked_song_rows(rows, limit=100)
    assert [row["title"] for row in out] == ["Moonlight Over You", "Different Song"]
    assert out[0]["artist"] == "Artist A"
    assert [row["position"] for row in out] == [1, 2]
