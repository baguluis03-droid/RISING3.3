from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import frontend_truth
import feat_system
import pytest


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_frontend_truth_contract_marks_missing_metrics_unavailable():
    payload = frontend_truth.build_frontend_truth(
        artist={
            "id": "player-1",
            "stage_name": "Truth Artist",
            "fans": 0,
            "monthly_listeners": 0,
            "hype": 0,
            "reputation": 50,
            "regional_popularity": {"USA": 0},
        },
        state={"week": 1},
        releases=[{
            "id": "release-1",
            "title": "Canonical Song",
            "status": "released",
            "weekly_streams": 7,
            "total_streams": 21,
            "platform_breakdown": {"Streamify": 12, "Apple Sound": 5, "VideoTube Music": 4},
            "region_breakdown": {"USA": 21},
        }],
        clips=[],
    )

    assert payload["version"] == "3.0D5.2C-frontend-canonical-truth-v1"
    assert payload["read_only"] is True
    assert payload["career"]["stage"] == "local"
    assert payload["audience"]["weekly_streams"]["value"] == 7
    assert payload["platforms"]["apple_sound"]["plays"]["value"] == 5
    assert payload["platforms"]["streamify"]["plays"]["value"] == 12
    assert payload["platforms"]["toktok"]["sound_uses"]["status"] == "unavailable"
    assert payload["platforms"]["radio"]["weekly_spins"]["status"] == "unavailable"
    assert payload["platforms"]["videotube"]["retention_pct"]["status"] == "unavailable"

    missing_breakdown = frontend_truth.build_frontend_truth(
        artist={"id": "player-2", "stage_name": "Legacy Truth", "fans": 0},
        state={"week": 1},
        releases=[{"id": "legacy-release", "title": "Legacy", "status": "released"}],
        clips=[],
    )
    assert missing_breakdown["platforms"]["streamify"]["plays"]["status"] == "unavailable"
    assert missing_breakdown["platforms"]["apple_sound"]["plays"]["status"] == "unavailable"


def test_frontend_truth_endpoint_is_get_only_and_read_only():
    router = read("backend/profile_router.py")
    assert '@router.get("/frontend-truth/{artist_id}")' in router
    endpoint = router.split('@router.get("/frontend-truth/{artist_id}")', 1)[1].split('@router.get("/weekly-reports/{artist_id}")', 1)[0]
    assert "update_one" not in endpoint
    assert "insert_one" not in endpoint
    assert "delete_one" not in endpoint
    assert "frontend_truth.build_frontend_truth" in endpoint


def test_career_stage_no_longer_has_frontend_threshold_fallback():
    career = read("frontend/app/(tabs)/career.tsx")
    assert "api.frontendTruth(id)" in career
    assert 'truthData?.career?.stage_label || "Indisponível"' in career
    assert "listeners < 5000" not in career
    assert "fame >= 80" not in career
    assert "streams < 25000" not in career
    assert "function getCareerStage" not in career


def test_social_creator_metrics_use_canonical_truth_or_unavailable():
    targets = [
        "frontend/components/social/apps/RadioApp.tsx",
        "frontend/components/social/apps/AppleSoundApp.tsx",
        "frontend/components/social/apps/VideoTubeStudioApp.tsx",
        "frontend/components/social/apps/TokTokCenterApp.tsx",
        "frontend/components/social/apps/FanbaseApp.tsx",
        "frontend/components/social/apps/LensApp.tsx",
        "frontend/components/social/apps/TokTokApp.tsx",
        "frontend/app/social/toktok.tsx",
    ]
    merged = "\n".join(read(path) for path in targets)
    assert "frontendTruth" in merged
    forbidden = [
        "(a.weekly_streams || 0) * 0.01",
        "(a.total_streams || 0) * 0.8",
        "(a.total_streams || 0) * 0.02",
        "(a.total_streams || 0) * 0.03",
        "(state?.artist?.fans || 0) * 0.4",
        "(artist?.fans || 0) * 0.05",
        "(artist?.fans || 0) * 0.02",
        "totalLikes * 27",
        "62% — bom para o gênero",
        "Math.floor(it.likes / 4) + 120",
        "fmt.num(sound.streams || 0)} usos",
    ]
    for token in forbidden:
        assert token not in merged
    assert "Indisponível" in merged


def test_release_wizard_options_and_quote_are_backend_authoritative():
    wizard = read("frontend/app/release-wizard.tsx")
    api = read("frontend/src/api.ts")
    releases = read("backend/releases_router.py")

    assert "api.releaseConfig()" in wizard
    assert "api.releaseQuote(aid, regions, campaign)" in wizard
    assert "PLATFORMS" not in wizard
    assert "REGIONS" not in wizard
    assert "MARKETING_CHANNELS" not in wizard
    assert "adjustedMarketing" not in wizard
    assert "marketingCost = channels.reduce" not in wizard
    assert 'releaseConfig: () => req<ReleaseRuntimeConfig>("/releases/config"' in api
    assert "releases/quote/${artist_id}" in api
    assert '@router.get("/releases/config")' in releases
    assert '@router.get("/releases/quote/{artist_id}")' in releases
    assert "release_marketing.campaign_quote(" in releases
    assert '"marketing_channels": []' in releases
    assert "Playlist Pitching" not in wizard



def test_festival_negotiation_preview_is_backend_authoritative():
    events = read("backend/events_system.py")
    contract = read("frontend/app/festival-contract.tsx")

    assert 'FRONTEND_CONTRACT_PREVIEW_VERSION = "3.0D5.2C-frontend-contract-preview-v1"' in events
    assert '"read_only": True' in events
    assert "api.eventCounterPreview" in contract
    assert 'canonicalPreview?.read_only !== true' in contract
    assert 'disabled={busy || !previewReady}' in contract
    forbidden = [
        "fallback_moneyRisk",
        "fallback_showRisk",
        "fallback_logisticsRisk",
        "fallback_rightsAcceptanceRisk",
        "originalGuarantee / 0.82",
        "marketValue * 0.95",
        "marketValue * 1.18",
        "acceptance_chance ??",
        "production_cost ?? Math.round",
        "estimated_net_after_production ?? guarantee",
    ]
    for token in forbidden:
        assert token not in contract


def test_feat_negotiation_quote_is_backend_authoritative():
    feat_system = read("backend/feat_system.py")
    feat_router = read("backend/feat_router.py")
    messages = read("frontend/components/social/messages/MessagesApp.tsx")
    api = read("frontend/src/api.ts")

    assert 'FRONTEND_FEAT_QUOTE_VERSION = "3.0D5.2C-frontend-feat-quote-v1"' in feat_system
    assert "quote = await _prepare_feat_quote(" in feat_system
    assert '"read_only": True' in feat_system
    assert '@router.get("/negotiations/feat/{artist_id}/quote")' in feat_router
    assert "feat_system.preview_negotiation(" in feat_router
    assert "api.featQuote(aid, pickedSong.id, pickedNpc.npc_id, offerTier, parsedCustom)" in messages
    assert "Cotação oficial do backend" in messages
    assert "Math.round(asking *" not in messages
    assert "factor: 0.65" not in messages
    assert "featQuote:" in api


@pytest.mark.asyncio
async def test_feat_quote_returns_canonical_backend_values(monkeypatch):
    class FindCollection:
        def __init__(self, value):
            self.value = value

        async def find_one(self, *args, **kwargs):
            return self.value

    class DB:
        songs = FindCollection({"id": "song", "artist_id": "player", "title": "Canonical Song", "stage": "composed"})
        npc_artists = FindCollection({"id": "npc", "artist_id": "player", "name": "Canonical NPC"})
        game_states = FindCollection({"artist_id": "player", "week": 4, "money": 2000})
        artists = FindCollection({"id": "player", "stage_name": "Player", "primary_genre": "Pop"})
        feat_negotiations = FindCollection(None)
        npc_annual_plans = FindCollection(None)

    monkeypatch.setattr(feat_system, "enrich_legacy_npc", lambda npc: npc)
    monkeypatch.setattr(feat_system, "year_and_week_of_year", lambda week: (2026, 4))
    monkeypatch.setattr(
        feat_system,
        "get_npc_outbound_asking_price",
        lambda *args, **kwargs: {"asking_price": 1000, "source": "test"},
    )
    monkeypatch.setattr(feat_system, "would_accept_feat", lambda *args, **kwargs: {"score": 60})
    monkeypatch.setattr(feat_system, "acceptance_chance", lambda *args, **kwargs: 72)
    monkeypatch.setattr(feat_system, "availability_for", lambda *args, **kwargs: ("available", None))

    quote = await feat_system.preview_negotiation(
        DB(), artist_id="player", song_id="song", npc_id="npc", offer_tier="premium"
    )

    assert quote["read_only"] is True
    assert quote["song_title"] == "Canonical Song"
    assert quote["npc_name"] == "Canonical NPC"
    assert quote["asking_price"] == 1000
    assert quote["offered_fee"] == 1450
    assert quote["acceptance_chance"] == 72
    assert quote["can_afford"] is True
    assert [row["offered_fee"] for row in quote["tier_quotes"]] == [650, 1000, 1450]


@pytest.mark.asyncio
async def test_feat_create_reuses_the_exact_read_only_quote(monkeypatch):
    quote = {
        "version": "3.0D5.2C-frontend-feat-quote-v1",
        "read_only": True,
        "asking_price": 1000,
        "offered_fee": 1450,
        "acceptance_chance": 72,
        "world_engine_decision": {"score": 61},
        "economy_profile": {"source": "test"},
        "current_week": 4,
        "npc_name": "Canonical NPC",
        "song_title": "Canonical Song",
        "artist_stage_name": "Player",
    }

    async def fake_quote(*args, **kwargs):
        return dict(quote)

    async def noop(*args, **kwargs):
        return None

    class Collection:
        def __init__(self):
            self.inserted = []
            self.updated = []

        async def insert_one(self, row):
            self.inserted.append(dict(row))

        async def update_one(self, query, update):
            self.updated.append((query, update))

    class DB:
        def __init__(self):
            self.feat_negotiations = Collection()
            self.songs = Collection()

    db = DB()
    monkeypatch.setattr(feat_system, "_prepare_feat_quote", fake_quote)
    monkeypatch.setattr(feat_system, "_post_message", noop)
    monkeypatch.setattr(feat_system, "_log_feat_event", noop)

    result = await feat_system.create_negotiation(
        db, artist_id="player", song_id="song", npc_id="npc", offer_tier="premium"
    )

    assert result["offered_fee"] == quote["offered_fee"]
    assert result["asking_price"] == quote["asking_price"]
    assert result["acceptance_chance"] == quote["acceptance_chance"]
    assert result["song_title"] == quote["song_title"]
    assert result["target_npc_name"] == quote["npc_name"]
    assert len(db.feat_negotiations.inserted) == 1


def test_current_sprint_version_files_remain_aligned_after_truth_closure():
    import json
    import re

    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    app = json.loads(read("frontend/app.json"))
    package_lock = json.loads(read("frontend/package-lock.json"))
    backend_match = re.search(r'^APP_VERSION = "([^"]+)"', backend_version, re.MULTILINE)
    frontend_match = re.search(r'^export const APP_VERSION = "([^"]+)"', frontend_version, re.MULTILINE)
    assert backend_match and frontend_match
    assert backend_match.group(1) == frontend_match.group(1)
    assert package["version"] == app["expo"]["version"]
    assert package["version"] == package_lock["version"]
    assert package["version"] == package_lock["packages"][""]["version"]
