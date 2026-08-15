from __future__ import annotations

from pathlib import Path

import release_marketing

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_campaign_identity_is_deterministic_for_retry_request() -> None:
    artist = {
        "id": "artist-1",
        "home_market": "Brazil",
        "fans": 1_000,
        "monthly_listeners": 1_000,
    }
    release = {
        "id": "release-1",
        "artist_id": "artist-1",
        "title": "Retry Me",
        "status": "released",
        "release_week": 1,
        "marketing_saturation_by_market": {},
    }
    first = release_marketing.build_campaign_record(
        release=release,
        artist=artist,
        level="standard",
        markets=["Brazil"],
        current_week=1,
        request_id="same-request",
    )
    replay = release_marketing.build_campaign_record(
        release=release,
        artist=artist,
        level="standard",
        markets=["Brazil"],
        current_week=1,
        request_id="same-request",
    )
    other = release_marketing.build_campaign_record(
        release=release,
        artist=artist,
        level="standard",
        markets=["Brazil"],
        current_week=1,
        request_id="other-request",
    )
    assert first["id"] == replay["id"]
    assert first["request_id"] == replay["request_id"] == "same-request"
    assert first["id"] != other["id"]


def test_recording_is_claimed_and_idempotent_before_finalization() -> None:
    source = read("backend/releases_router.py")
    block = source[source.index('@router.post("/songs/record")'):source.index('@router.get("/songs/{artist_id}")')]
    assert 'recording_integrity_status": "prepared"' in block
    assert '_recording_energy_once(req.artist_id, request_id' in block
    assert 'idempotency_key=f"record-song:{req.artist_id}:{req.song_id}:{request_id}"' in block
    assert 'recording_integrity_status": "completed"' in block
    assert 'recording_transaction_id": tx.get("id")' in block
    assert block.index('idempotency_key=f"record-song:') < block.index('"stage": "recorded"')


def test_release_creation_has_deterministic_request_identity_and_recovery() -> None:
    source = read("backend/releases_router.py")
    block = source[source.index('@router.post("/releases/create")'):source.index('@router.get("/releases/{artist_id}")')]
    assert 'creation_request_id = _release_request_fingerprint' in block
    assert 'rising-star-release:{req.artist_id}:{creation_request_id}' in block
    assert 'creation_integrity_status": "pending"' in block
    assert 'creation_integrity_status": "completed"' in block
    assert 'launch_payment_key = (' in block
    assert 'idempotency_key=launch_payment_key' in block
    assert 'existing_launch_payment' in block
    assert '"$addToSet": {"release_history": history_row}' in block
    assert '"$setOnInsert": release.copy()' in block
    assert block.index('idempotency_key=launch_payment_key') < block.index('"$setOnInsert": release.copy()')


def test_post_release_campaign_replay_repairs_release_projection_without_recharge() -> None:
    source = read("backend/releases_router.py")
    block = source[source.index('@router.post("/releases/{release_id}/campaign")'):]
    assert '_ensure_campaign_attached_to_release(' in block
    assert 'campaign_payment_key = f"release-campaign:{payload.artist_id}:{release_id}:{request_id}"' in block
    assert 'idempotency_key=campaign_payment_key' in block
    assert 'existing_campaign_payment' in block
    assert '"$setOnInsert": campaign_doc' in block
    helper = source[source.index('async def _ensure_campaign_attached_to_release'):source.index('class ComposeRequest')]
    assert 'marketing_campaign_ids' in helper
    assert '"$inc": {"marketing_spend": int(campaign.get("cost") or 0)}' in helper


def test_space_boost_has_request_identity_and_per_effect_markers() -> None:
    source = read("backend/space_module.py")
    block = source[source.index('async def promote_post('):source.index('async def delete_player_post')]
    assert 'promotion_pending' in block
    assert 'idempotency_key=f"space-boost:{artist_id}:{post_id}:{operation_id}"' in block
    assert 'promoted_request_ids' in block
    assert 'space_promotion_request_ids' in block
    assert 'random.Random(' in block
    assert 'integrity_version": "3.0D5.5F5B"' in block


def test_playlist_pitch_uses_request_identity_and_forward_recovery_upsert() -> None:
    source = read("backend/streamify_router.py")
    block = source[source.index('@router.post("/world/promote")'):source.index('@router.get("/world/promotions/{artist_id}")')]
    assert 'request_id = explicit_request_id' in block
    assert 'rising-star-playlist-pitch:' in block
    assert 'payment_key = f"playlist-pitch:{payload.artist_id}:{request_id}"' in block
    assert 'idempotency_key=payment_key' in block
    assert 'existing_payment' in block
    assert '"$setOnInsert": pitch_insert' in block
    assert 'if key != "economy_transaction_id"' in block
    assert 'replayed": True' in block
    assert 'pitch-refund:' not in block


def test_retry_identity_indexes_are_created() -> None:
    source = read("backend/world_engine_sim.py")
    assert 'name="uniq_release_creation_request"' in source
    assert '[("artist_id", 1), ("creation_request_id", 1)], unique=True, sparse=True' in source
    assert 'name="uniq_playlist_pitch_request"' in source
    assert '[("artist_id", 1), ("request_id", 1)], unique=True, sparse=True' in source


def test_frontend_sends_request_identity_for_paid_mutations() -> None:
    api = read("frontend/src/api.ts")
    contracts = read("frontend/src/contracts/releases.ts")
    assert 'const mutationRequestId = (scope: string)' in api
    assert 'request_id: mutationRequestId("record")' in api
    assert 'payload.request_id || mutationRequestId("release")' in api
    assert 'request_id: mutationRequestId("pitch")' in api
    assert 'request_id: request_id || mutationRequestId("space-boost")' in api
    space_ui = read("frontend/components/social/apps/SpaceApp.tsx")
    assert 'pendingRequestIds' in space_ui
    assert 'api.spacePromote(aid, post.id, tier, requestId)' in space_ui
    assert 'request_id: request_id || mutationRequestId("campaign")' in api
    assert 'request_id?: string;' in contracts

class _Result:
    def __init__(self, modified_count: int = 0):
        self.modified_count = modified_count
        self.matched_count = modified_count


class _TinyCollection:
    def __init__(self, rows=None):
        self.rows = [dict(row) for row in (rows or [])]

    @staticmethod
    def _match(row, query):
        for key, expected in (query or {}).items():
            actual = row.get(key)
            if isinstance(expected, dict):
                if "$gte" in expected and not (float(actual or 0) >= float(expected["$gte"])):
                    return False
                if "$ne" in expected:
                    ne = expected["$ne"]
                    if isinstance(actual, list):
                        if ne in actual:
                            return False
                    elif actual == ne:
                        return False
                if "$exists" in expected:
                    if bool(key in row) != bool(expected["$exists"]):
                        return False
            elif actual != expected:
                return False
        return True

    async def find_one(self, query, projection=None):
        for row in self.rows:
            if self._match(row, query):
                if not projection:
                    return dict(row)
                include = {k for k, v in projection.items() if v and k != "_id"}
                if include:
                    return {k: row.get(k) for k in include if k in row}
                # Mongo exclusion-only projection (for example {"_id": 0})
                # returns all other fields instead of an empty document.
                return {
                    k: v
                    for k, v in row.items()
                    if not (k == "_id" and projection.get("_id") == 0)
                }
        return None

    async def update_one(self, query, update, upsert=False):
        row = next((item for item in self.rows if self._match(item, query)), None)
        if row is None and upsert:
            row = {k: v for k, v in query.items() if not isinstance(v, dict)}
            self.rows.append(row)
        if row is None:
            return _Result(0)
        for key, value in (update.get("$inc") or {}).items():
            row[key] = float(row.get(key) or 0) + float(value)
        for key, value in (update.get("$set") or {}).items():
            row[key] = value
        for key, value in (update.get("$setOnInsert") or {}).items():
            row.setdefault(key, value)
        for key, value in (update.get("$addToSet") or {}).items():
            arr = row.setdefault(key, [])
            if value not in arr:
                arr.append(value)
        for key, value in (update.get("$pull") or {}).items():
            row[key] = [item for item in (row.get(key) or []) if item != value]
        for key in (update.get("$unset") or {}):
            row.pop(key, None)
        return _Result(1)

    async def insert_one(self, row):
        self.rows.append(dict(row))
        return _Result(1)


class _TinyDB:
    def __init__(self):
        self.artists = _TinyCollection([{
            "id": "artist-1", "fans": 100, "current_monthly_listeners": 50,
            "skills": {},
        }])
        self.game_states = _TinyCollection([{
            "artist_id": "artist-1", "week": 3, "money": 5_000, "energy": 50,
        }])
        self.finance_transactions = _TinyCollection()


def test_canonical_transaction_retry_debits_only_once_without_find_one_and_update() -> None:
    import asyncio
    import economy_service

    async def run():
        db = _TinyDB()
        economy_service.bind_db(db)
        first = await economy_service.apply_transaction(
            "artist-1", 3, "expense", 500, "Retry-safe test",
            category="promoted_post",
            idempotency_key="f5b:test:once",
            domain="qa", action="retry",
        )
        second = await economy_service.apply_transaction(
            "artist-1", 3, "expense", 500, "Retry-safe test",
            category="promoted_post",
            idempotency_key="f5b:test:once",
            domain="qa", action="retry",
        )
        state = await db.game_states.find_one({"artist_id": "artist-1"})
        assert state["money"] == 4_500
        assert first["id"] == second["id"]
        assert len(db.finance_transactions.rows) == 1

    asyncio.run(run())
