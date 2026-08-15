from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import space_social_logic  # noqa: E402


def test_npc_viral_event_targets_npc_not_player():
    ctx = space_social_logic.target_context(
        event={"kind": "viral", "npc_id": "npc-rihanna", "title": "Viral Hour"},
        player_name="ZAHARA",
        npc_name="Rihanna",
        player_event=False,
    )
    assert ctx["target_name"] == "Rihanna"
    assert ctx["target_is_player"] is False

    body = space_social_logic.format_event_body(
        "{name} has the algorithm in a CHOKEHOLD right now",
        target_name=ctx["target_name"],
        player_name="ZAHARA",
        npc_name="Rihanna",
        title="Viral Hour",
    )
    assert body.startswith("Rihanna has")
    assert "ZAHARA" not in body


def test_player_fanbase_is_gated_at_career_start():
    assert not space_social_logic.player_fanbase_unlocked(
        fans=900,
        monthly_listeners=2_000,
        current_week=4,
        kind="player_release_single",
    )
    assert space_social_logic.player_fanbase_unlocked(
        fans=18_000,
        monthly_listeners=20_000,
        current_week=8,
        kind="player_release_single",
    )


def test_early_author_pool_removes_player_fanbase_but_keeps_media():
    pool = space_social_logic.filter_author_pool(
        ["fanbase", "chart_account", "critic", "fan"],
        player_event=True,
        target_is_player=True,
        player_fanbase_allowed=False,
    )
    assert "fanbase" not in pool
    assert "chart_account" in pool
    assert "critic" in pool
    assert "fan" in pool


def test_npc_hashtags_use_npc_target_not_unrelated_player():
    tags = space_social_logic.build_hashtags(
        title="Viral Hour",
        target_name="Rihanna",
        player_name="ZAHARA",
        npc_name="Rihanna",
        kind="viral",
        player_event=False,
    )
    assert "#rihanna" in tags
    assert "#zahara" not in tags
    assert "#ViralHit" in tags

class _FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    async def find_one(self, query, projection=None, sort=None):
        for doc in self.docs:
            if self._matches(doc, query):
                out = dict(doc)
                if projection and projection.get("_id") == 0:
                    out.pop("_id", None)
                return out
        return None

    async def insert_one(self, doc):
        self.docs.append(dict(doc))
        return type("InsertResult", (), {"inserted_id": "fake"})()

    async def update_one(self, query, update):
        return type("UpdateResult", (), {"modified_count": 0})()

    def _matches(self, doc, query):
        for k, v in query.items():
            actual = doc.get(k)
            if isinstance(v, dict):
                if "$in" in v and actual not in v["$in"]:
                    return False
                if "$gte" in v and not (actual is not None and actual >= v["$gte"]):
                    return False
                continue
            if k == "tracks.song_id":
                if not any(t.get("song_id") == v for t in doc.get("tracks", [])):
                    return False
                continue
            if actual != v:
                return False
        return True


class _ProcessDb:
    def __init__(self):
        self.artists = _FakeCollection([{"id": "player-1", "stage_name": "ZAHARA", "fans": 900, "monthly_listeners": 2000}])
        self.npc_artists = _FakeCollection([{"artist_id": "player-1", "id": "npc-rihanna", "name": "Rihanna", "career_tier": "legend", "fanbase": 86600000}])
        self.npc_releases = _FakeCollection([{"artist_id": "player-1", "id": "rel-r", "npc_id": "npc-rihanna", "npc_name": "Rihanna", "title": "Viral Hour", "release_type": "single", "cover_image_url": "/assets/covers/r.png", "cover_color": "#111111"}])
        self.releases = _FakeCollection()
        self.songs = _FakeCollection()
        self.space_posts = _FakeCollection()
        self.space_trends = _FakeCollection()
        self.space_notifications = _FakeCollection()


@pytest.mark.asyncio
async def test_process_npc_event_uses_npc_fanpage_and_real_music_card():
    import space_module

    db = _ProcessDb()
    event = {"id": "ev-1", "kind": "viral", "npc_id": "npc-rihanna", "npc_name": "Rihanna", "title": "Viral Hour"}
    count = await space_module._process_event(db, artist_id="player-1", event=event, current_week=4)
    assert count >= 1
    bodies = " ".join(p["body"] for p in db.space_posts.docs)
    assert "ZAHARA has the algorithm" not in bodies
    assert all(p.get("target_artist_name") == "Rihanna" for p in db.space_posts.docs)
    assert any((p.get("attached_music_card") or {}).get("cover_image_url") == "/assets/covers/r.png" for p in db.space_posts.docs)
