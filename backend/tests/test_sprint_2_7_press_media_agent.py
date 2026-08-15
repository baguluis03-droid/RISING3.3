from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from system_agents import press_agent  # noqa: E402
import press_media_system as press  # noqa: E402


def zero_artist(**extra):
    data = {
        "id": "player",
        "stage_name": "Player",
        "fame": 0,
        "hype": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "home_market": "USA",
    }
    data.update(extra)
    return data


def base_release(**extra):
    data = {
        "id": "rel-1",
        "title": "First Signal",
        "release_week": 1,
        "weekly_streams": 500,
        "playlist_impact_streams": 0,
    }
    data.update(extra)
    return data


def core_profile(stage="local", stage_index=1):
    gates = {
        "can_get_obscure_blog": True,
        "can_get_niche_podcast": stage_index >= 1,
        "can_get_regional_radio": stage_index >= 2,
        "can_get_national_media": stage_index >= 3,
        "can_get_premium_global_media": stage_index >= 4,
    }
    return {
        "stage": stage,
        "stage_index": stage_index,
        "eligibility_gates": gates,
        "hype_rules": {"stage_cap": 30, "current_clamped": 0},
        "model_version": "test-core",
    }


def test_press_agent_stage_limits_and_relationship_states():
    assert press_agent.stage_limits("unknown")["max_tier"] == 1
    assert press_agent.stage_limits("local")["max_tier"] == 2
    assert press_agent.stage_limits("superstar")["max_tier"] == 5
    assert press_agent.relationship_state(-25) == "strained"
    assert press_agent.relationship_state(0) == "unknown"
    assert press_agent.relationship_state(30) == "interested"
    assert press_agent.relationship_state(75) == "trusted"


def test_press_agent_blocks_premium_media_for_local_artist():
    item = next(row for row in press.MEDIA_CATALOG if row["tier"] == 5)
    decision = press_agent.evaluate_opportunity(
        artist_id="player",
        week=4,
        artist=zero_artist(),
        release=base_release(weekly_streams=200_000),
        catalog_item=item,
        core_profile=core_profile("local", 1),
        recent_press=[],
        relationship={},
        press_fatigue=0,
        has_chart_highlight=True,
    )
    assert decision["allowed"] is False
    assert "outlet_tier_above_core_stage" in decision["payload"]["blockers"]
    assert decision["press_agent_version"].startswith("2.7-")


def test_press_agent_respects_outlet_and_format_cooldown():
    item = press.MEDIA_CATALOG[0]
    recent = [{
        "outlet_id": item["id"],
        "media_kind": item["kind"],
        "created_week": 7,
        "status": "completed",
    }]
    decision = press_agent.evaluate_opportunity(
        artist_id="player",
        week=8,
        artist=zero_artist(fame=5),
        release=base_release(weekly_streams=2000),
        catalog_item=item,
        core_profile=core_profile("local", 1),
        recent_press=recent,
        relationship={"score": 15, "cooldown_until": 10},
        press_fatigue=12,
    )
    assert decision["allowed"] is False
    blockers = decision["payload"]["blockers"]
    assert "outlet_cooldown_active" in blockers
    assert "same_outlet_recently_used" in blockers
    assert "format_cooldown_active" in blockers


def test_press_fatigue_reduces_impact_without_negative_values():
    fresh = press_agent.impact_multiplier(fatigue=0, relationship_score=20, tier=3, stage="emerging")
    tired = press_agent.impact_multiplier(fatigue=85, relationship_score=20, tier=3, stage="emerging")
    assert 0.48 <= tired < fresh <= 1.16


def test_press_calendar_audit_detects_duplicate_offer_keys():
    rows = [
        {"id": "a", "artist_id": "p", "outlet_id": "x", "related_release_id": "r", "created_week": 2, "status": "pending", "expires_week": 4},
        {"id": "b", "artist_id": "p", "outlet_id": "x", "related_release_id": "r", "created_week": 2, "status": "pending", "expires_week": 4},
    ]
    audit = press_agent.audit_press_state(opportunities=rows, current_week=2)
    assert audit["ok"] is False
    assert audit["duplicate_offer_keys"]
    assert audit["schedule_conflicts"] == {}



def test_press_calendar_audit_detects_schedule_conflicts():
    rows = [
        {"id": "a", "artist_id": "p", "outlet_id": "x", "related_release_id": "r1", "created_week": 2, "status": "scheduled", "expires_week": 4, "scheduled_week": 3},
        {"id": "b", "artist_id": "p", "outlet_id": "y", "related_release_id": "r2", "created_week": 2, "status": "scheduled", "expires_week": 4, "scheduled_week": 3},
    ]
    audit = press_agent.audit_press_state(opportunities=rows, current_week=2)
    assert audit["ok"] is False
    assert audit["schedule_conflicts"] == {3: 2}

def test_press_system_and_routes_use_agent_calendar_without_server_growth():
    src = (BACKEND_DIR / "press_media_system.py").read_text(encoding="utf-8")
    router = (BACKEND_DIR / "career_actions_router.py").read_text(encoding="utf-8")
    server = (BACKEND_DIR / "server.py").read_text(encoding="utf-8")
    assert "from system_agents import press_agent" in src
    assert "PRESS_STATUS_SCHEDULED" in src
    assert "press_outlet_relationships" in src
    assert "press_fatigue" in src
    assert '@router.get("/press/{artist_id}/audit")' in router
    assert "press_media_system" not in server


def test_frontend_exposes_press_calendar_fatigue_and_relationships():
    src = (ROOT / "frontend" / "app" / "(tabs)" / "career.tsx").read_text(encoding="utf-8")
    assert "PRESS AGENT · 2.7" in src
    assert "Press Calendar & Media" in src
    assert "Fatigue" in src
    assert "Outlets" in src
    assert "reach_level" in src
    assert "risk_level" in src


def test_space_dynamic_fallback_exists_for_text_reservoir_carryover():
    src = (BACKEND_DIR / "space_module.py").read_text(encoding="utf-8")
    assert "def _dynamic_reaction_fallback" in src
    assert "recent_body_hashes" in src
    assert "The update is tied to" in src



def test_space_dynamic_fallback_reservoir_remains_unique_after_collisions():
    import hashlib
    import space_module

    event = {
        "id": "evt-press-1",
        "kind": "press_completed",
        "press_outlet": "Indie Wave Blog",
        "market": "USA",
    }
    first = space_module._dynamic_reaction_fallback(
        author_type="critic",
        target_name="Player",
        title="First Signal",
        event=event,
        current_week=8,
        hashtags=["#FirstSignal"],
        recent_body_hashes=set(),
    )
    assert first is not None
    body1, hash1 = first

    # Reserve both the default and event-kind variants so the final dispatch
    # reservoir must create a third, still grounded, visible body.
    base = "Indie Wave Blog puts Player's First Signal campaign in focus in USA during the Week 8 media cycle."
    second_body = base + " The update is tied to press completed. #FirstSignal"
    second_hash = hashlib.sha256(" ".join(second_body.lower().split()).encode("utf-8")).hexdigest()[:20]
    fallback = space_module._dynamic_reaction_fallback(
        author_type="critic",
        target_name="Player",
        title="First Signal",
        event=event,
        current_week=8,
        hashtags=["#FirstSignal"],
        recent_body_hashes={hash1, second_hash},
    )
    assert fallback is not None
    body3, hash3 = fallback
    assert hash3 not in {hash1, second_hash}
    assert "dispatch" in body3.lower()

def test_local_qa_has_press_agent_runtime_audit():
    src = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_backend_qa.py").read_text(encoding="utf-8")
    assert "def run_press_media_agent_qa" in src
    assert "Press Calendar / Media Agent QA V1" in src
    assert "Press Agent — stage/tier gate" in src
    assert "Press Agent — schedule conflicts" in src

import copy
import pytest


class _Result:
    def __init__(self, modified_count=0):
        self.modified_count = modified_count


def _get_nested(doc, key):
    cur = doc
    for part in str(key).split('.'):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _set_nested(doc, key, value):
    parts = str(key).split('.')
    cur = doc
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = copy.deepcopy(value)


def _matches(doc, query):
    for key, cond in (query or {}).items():
        if key == '$or':
            if not any(_matches(doc, branch) for branch in cond):
                return False
            continue
        actual = _get_nested(doc, key)
        if isinstance(cond, dict):
            if '$in' in cond and actual not in cond['$in']:
                return False
            if '$gte' in cond and not (actual is not None and actual >= cond['$gte']):
                return False
            if '$lte' in cond and not (actual is not None and actual <= cond['$lte']):
                return False
            if '$lt' in cond and not (actual is not None and actual < cond['$lt']):
                return False
            if '$ne' in cond and actual == cond['$ne']:
                return False
            continue
        if actual != cond:
            return False
    return True


class _Cursor:
    def __init__(self, rows):
        self.rows = [copy.deepcopy(row) for row in rows]
        self._idx = 0

    def sort(self, key, direction=None):
        if isinstance(key, list):
            for field, dr in reversed(key):
                self.rows.sort(key=lambda row: _get_nested(row, field) or 0, reverse=dr < 0)
        else:
            self.rows.sort(key=lambda row: _get_nested(row, key) or 0, reverse=(direction or 1) < 0)
        return self

    def limit(self, value):
        self.rows = self.rows[:value]
        return self

    async def to_list(self, value):
        return [copy.deepcopy(row) for row in self.rows[:value]]

    def __aiter__(self):
        self._idx = 0
        return self

    async def __anext__(self):
        if self._idx >= len(self.rows):
            raise StopAsyncIteration
        row = copy.deepcopy(self.rows[self._idx])
        self._idx += 1
        return row


class _Collection:
    def __init__(self, rows=None):
        self.rows = [copy.deepcopy(row) for row in (rows or [])]

    async def find_one(self, query, projection=None, sort=None):
        rows = [row for row in self.rows if _matches(row, query)]
        if sort:
            for field, dr in reversed(sort):
                rows.sort(key=lambda row: _get_nested(row, field) or 0, reverse=dr < 0)
        return copy.deepcopy(rows[0]) if rows else None

    def find(self, query, projection=None):
        return _Cursor([row for row in self.rows if _matches(row, query)])

    async def count_documents(self, query):
        return sum(1 for row in self.rows if _matches(row, query))

    async def insert_one(self, doc):
        self.rows.append(copy.deepcopy(doc))
        return _Result(1)

    async def update_one(self, query, update):
        for row in self.rows:
            if _matches(row, query):
                for key, value in (update.get('$set') or {}).items():
                    _set_nested(row, key, value)
                for key, value in (update.get('$inc') or {}).items():
                    _set_nested(row, key, (_get_nested(row, key) or 0) + value)
                return _Result(1)
        return _Result(0)

    async def update_many(self, query, update):
        modified = 0
        for row in self.rows:
            if _matches(row, query):
                for key, value in (update.get('$set') or {}).items():
                    _set_nested(row, key, value)
                for key, value in (update.get('$inc') or {}).items():
                    _set_nested(row, key, (_get_nested(row, key) or 0) + value)
                modified += 1
        return _Result(modified)


class _PressDB:
    def __init__(self):
        self.artists = _Collection([{
            'id': 'player', 'stage_name': 'Player', 'fame': 5, 'hype': 5, 'reputation': 50,
            'fans': 100, 'monthly_listeners': 1200, 'current_monthly_listeners': 1200,
            'home_market': 'USA', 'primary_market': 'USA', 'regional_popularity': {'USA': 2},
            'press_fatigue': 0, 'press_outlet_relationships': {},
        }])
        self.game_states = _Collection([{'artist_id': 'player', 'week': 4, 'energy': 100}])
        self.releases = _Collection([{
            'id': 'rel-1', 'artist_id': 'player', 'title': 'First Signal', 'status': 'released',
            'release_week': 3, 'weekly_streams': 3000, 'total_streams': 9000,
            'avg_quality': 75, 'market_weekly_streams': {'USA': 3000},
        }])
        self.press_opportunities = _Collection()
        self.career_messages = _Collection()
        self.event_logs = _Collection()


@pytest.mark.asyncio
async def test_press_calendar_accept_complete_updates_fatigue_relationship_and_audit(monkeypatch):
    db = _PressDB()
    artist = await db.artists.find_one({'id': 'player'})
    state = await db.game_states.find_one({'artist_id': 'player'})
    release = await db.releases.find_one({'id': 'rel-1'})
    profile = press._reality_profile_for_press(artist, release, [release], 4)
    item = press.MEDIA_CATALOG[0]
    decision = press_agent.evaluate_opportunity(
        artist_id='player', week=4, artist=artist, release=release,
        catalog_item=item, core_profile=profile, recent_press=[], relationship={},
        press_fatigue=0,
    )
    # The Core may label this artist unknown/local; tier 1 remains valid either way.
    assert decision['allowed'] is True
    doc = press._build_opportunity_doc(
        artist_id='player', artist=artist, state=state, release=release,
        catalog_item=item, week=4, salt='test', reality_profile=profile,
        agent_decision=decision,
    )
    await db.press_opportunities.insert_one(doc)

    # Avoid coupling this persistence test to the full career message formatter.
    async def _noop_sync(*args, **kwargs):
        return None
    async def _noop_message(*args, **kwargs):
        return {'ok': True}
    monkeypatch.setattr(press, '_sync_message_status', _noop_sync)
    monkeypatch.setattr(press.career_messages, 'create_career_message', _noop_message)

    accepted = await press.accept_opportunity(db, 'player', doc['id'])
    assert accepted['status'] == 'scheduled'
    scheduled_week = accepted['opportunity']['scheduled_week']
    assert scheduled_week >= 5

    completed = await press.process_accepted_opportunities(db, 'player', week=scheduled_week)
    assert completed['completed'] == 1
    fresh_artist = await db.artists.find_one({'id': 'player'})
    assert fresh_artist['press_fatigue'] > 0
    relationship = fresh_artist['press_outlet_relationships'][item['id']]
    assert relationship['completed_count'] == 1
    assert relationship['score'] > 0

    overview = await press.list_press(db, 'player', include_debug=True)
    assert overview['press_agent_version'].startswith('2.7-')
    assert overview['summary']['completed_count'] == 1
    assert overview['audit']['ok'] is True

@pytest.mark.asyncio
async def test_press_generation_is_idempotent_and_pending_invites_expire(monkeypatch):
    db = _PressDB()

    async def _noop_message(*args, **kwargs):
        return {"ok": True}

    monkeypatch.setattr(press, "_create_message_for_opportunity", _noop_message)
    monkeypatch.setattr(press, "_stable_float", lambda *args, **kwargs: float(kwargs.get("low", 0.0)))

    first = await press.generate_weekly_opportunities(db, "player", week=4)
    assert first["created"] == 1
    assert await db.press_opportunities.count_documents({"artist_id": "player"}) == 1

    second = await press.generate_weekly_opportunities(db, "player", week=4)
    assert second["created"] == 0
    assert await db.press_opportunities.count_documents({"artist_id": "player"}) == 1

    expired = await press.expire_old_opportunities(db, "player", week=20)
    assert expired == 1
    row = await db.press_opportunities.find_one({"artist_id": "player"})
    assert row["status"] == "expired"
    assert row["expired_week"] == 20


@pytest.mark.asyncio
async def test_press_calendar_spaces_multiple_accepted_appearances(monkeypatch):
    db = _PressDB()
    artist = await db.artists.find_one({"id": "player"})
    state = await db.game_states.find_one({"artist_id": "player"})
    release = await db.releases.find_one({"id": "rel-1"})
    profile = press._reality_profile_for_press(artist, release, [release], 4)

    async def _noop_sync(*args, **kwargs):
        return None

    monkeypatch.setattr(press, "_sync_message_status", _noop_sync)

    docs = []
    for index, item in enumerate(press.MEDIA_CATALOG[:2], start=1):
        decision = press_agent.evaluate_opportunity(
            artist_id="player",
            week=4,
            artist=artist,
            release=release,
            catalog_item=item,
            core_profile=profile,
            recent_press=[],
            relationship={},
            press_fatigue=0,
        )
        assert decision["allowed"] is True
        doc = press._build_opportunity_doc(
            artist_id="player",
            artist=artist,
            state=state,
            release=release,
            catalog_item=item,
            week=4,
            salt=f"test-{index}",
            reality_profile=profile,
            agent_decision=decision,
        )
        docs.append(doc)
        await db.press_opportunities.insert_one(doc)

    first = await press.accept_opportunity(db, "player", docs[0]["id"])
    second = await press.accept_opportunity(db, "player", docs[1]["id"])
    assert first["opportunity"]["scheduled_week"] != second["opportunity"]["scheduled_week"]
