"""FastAPI router for studio, songs, releases and release campaigns.

Release/studio HTTP routes live here so `server.py` can stay a bootstrap /
router hub. Core world/streaming logic remains in the existing engine modules.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional
import asyncio
import hashlib
import logging
import random
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import career_messages
import economy_service
import market_engine
import notifications_service
import release_marketing
import project_track_truth
import space_module
import streamify_world_v1
import world_engine_sim

logger = logging.getLogger(__name__)

_db = None
_get_artist: Optional[Callable[..., Any]] = None
_get_game_state: Optional[Callable[..., Any]] = None
_add_finance: Optional[Callable[..., Any]] = None
_ai_text: Optional[Callable[..., Any]] = None
_ai_generate_cover: Optional[Callable[..., Any]] = None
_now_utc: Optional[Callable[[], Any]] = None
_safe_num: Optional[Callable[..., Any]] = None
_strip_id: Optional[Callable[[Any], Any]] = None
_normalize_markets: Optional[Callable[..., Any]] = None
_color_from_id_func: Optional[Callable[..., str]] = None

STUDIOS: Dict[str, Dict[str, Any]] = {}
PRODUCERS: Dict[str, Dict[str, Any]] = {}
MARKETING_CHANNELS: Dict[str, Dict[str, Any]] = {}
PLATFORMS: List[str] = []
REGIONS: List[str] = []


def _stable_int(value: Any, *, salt: str = "") -> int:
    """Deterministic integer for gameplay seeds.

    Python's built-in hash() is randomized between interpreter restarts, which
    can make mobile/dev-preview behavior drift. Use this for persistent-ish
    gameplay seeds that should stay stable in Expo/Emergent/local runs.
    """
    seed = f"{salt}|{value or ''}".encode("utf-8", errors="ignore")
    return int(hashlib.sha256(seed).hexdigest()[:12], 16)


RELEASE_COMMERCE_TRUTH_VERSION = "3.0D5.2C-release-commerce-truth-v1"


RELEASE_CAMPAIGN_LEVELS = release_marketing.CAMPAIGN_LEVELS


def _integrity_request_id(value: Optional[str], *parts: Any) -> str:
    """Return a bounded retry identity for player mutations.

    Clients may provide a request id. Legacy clients get a deterministic fallback
    derived from the operation inputs so interrupted requests can be resumed
    without charging twice.
    """
    explicit = str(value or "").strip()
    if explicit:
        return explicit[:96]
    return release_marketing.deterministic_request_id(*parts)


def _release_request_fingerprint(req: "ReleaseCreate", current_week: int) -> str:
    tracks = ",".join(
        f"{t.song_id}:{int(t.order)}:{int(bool(t.is_lead))}:{int(bool(t.is_focus))}"
        for t in sorted(req.tracks, key=lambda row: int(row.order))
    )
    markets = ",".join(sorted(release_marketing.normalize_markets(req.marketing_regions)))
    return release_marketing.deterministic_request_id(
        "release-create", req.artist_id, current_week, req.release_type, req.title,
        req.genre, req.schedule_week or "now", req.campaign_level or "none",
        markets, tracks, int(bool(req.is_draft)),
    )


async def _recording_energy_once(artist_id: str, request_id: str, *, amount: int = 15) -> None:
    marker = f"recording:{request_id}"
    await _db.game_states.update_one(
        {
            "artist_id": artist_id,
            "energy": {"$gte": amount},
            "_recording_energy_keys": {"$ne": marker},
        },
        {
            "$inc": {"energy": -amount},
            "$addToSet": {"_recording_energy_keys": marker},
        },
    )
    current = await _db.game_states.find_one(
        {"artist_id": artist_id}, {"_id": 0, "energy": 1, "_recording_energy_keys": 1}
    ) or {}
    if marker not in set(current.get("_recording_energy_keys") or []):
        raise HTTPException(400, "Energia insuficiente para gravar (mínimo 15).")


async def _restore_recording_energy(artist_id: str, request_id: str, *, amount: int = 15) -> None:
    marker = f"recording:{request_id}"
    await _db.game_states.update_one(
        {"artist_id": artist_id, "_recording_energy_keys": marker},
        {"$inc": {"energy": amount}, "$pull": {"_recording_energy_keys": marker}},
    )


async def _ensure_campaign_attached_to_release(
    *, release_id: str, campaign: Dict[str, Any], current_week: int
) -> Dict[str, Any]:
    """Attach one paid campaign exactly once to the release read model."""
    current = await _db.releases.find_one({"id": release_id}, {"_id": 0}) or {}
    campaign_id = str(campaign.get("id") or "")
    known_ids = {str(value) for value in (current.get("marketing_campaign_ids") or []) if value}
    known_ids.update(
        str(row.get("id")) for row in (current.get("campaigns") or [])
        if isinstance(row, dict) and row.get("id")
    )
    previous_regions = release_marketing.normalize_markets(current.get("marketing_regions") or [])
    all_regions = list(dict.fromkeys([*previous_regions, *(campaign.get("selected_markets") or [])]))
    saturation = dict(current.get("marketing_saturation_by_market") or {})
    saturation.update(campaign.get("saturation_after") or {})
    common_set = {
        "marketing_model_version": release_marketing.MARKETING_MODEL_VERSION,
        "campaign_level": campaign.get("level"),
        "marketing_regions": all_regions,
        "marketing_channels": [],
        "marketing_saturation_by_market": saturation,
        "marketing_last_campaign_week": int(current_week),
    }
    if campaign_id in known_ids:
        await _db.releases.update_one(
            {"id": release_id},
            {
                "$set": common_set,
                "$addToSet": {"marketing_campaign_ids": campaign_id},
            },
        )
    else:
        await _db.releases.update_one(
            {"id": release_id, "marketing_campaign_ids": {"$ne": campaign_id}},
            {
                "$set": common_set,
                "$inc": {"marketing_spend": int(campaign.get("cost") or 0)},
                "$addToSet": {
                    "campaigns": campaign,
                    "marketing_campaign_ids": campaign_id,
                },
            },
        )
    return await _db.releases.find_one({"id": release_id}, {"_id": 0}) or current


class ComposeRequest(BaseModel):
    artist_id: str
    title: str
    genre: str
    concept: Optional[str] = ""


class RecordRequest(BaseModel):
    artist_id: str
    song_id: str
    studio: str
    producer: str
    collab_npc_id: Optional[str] = None
    request_id: Optional[str] = None


class ReleaseTrack(BaseModel):
    song_id: str
    order: int
    is_lead: bool = False
    is_focus: bool = False


class ReleaseCreate(BaseModel):
    artist_id: str
    release_type: str  # single, ep, album
    title: str
    genre: str
    description: Optional[str] = ""
    explicit: bool = False
    tracks: List[ReleaseTrack]
    platforms: List[str]
    schedule_week: Optional[int] = None  # if None, release now
    marketing_regions: List[str] = []
    marketing_channels: List[str] = []  # legacy clients only; ignored by the new model
    campaign_level: str = "none"
    cover_prompt: Optional[str] = ""
    cover_b64: Optional[str] = None  # user-provided cover (from gallery); when set, skip AI gen
    is_draft: bool = False
    request_id: Optional[str] = None


class CoverPreviewRequest(BaseModel):
    artist_id: str
    prompt: str


class ReleaseCampaignRequest(BaseModel):
    artist_id: str
    level: str  # see RELEASE_CAMPAIGN_LEVELS keys
    selected_markets: List[str] = []
    request_id: Optional[str] = None


def bind_context(
    db,
    *,
    get_artist=None,
    get_game_state=None,
    add_finance=None,
    ai_text=None,
    ai_generate_cover=None,
    now_utc=None,
    safe_num=None,
    strip_id=None,
    normalize_markets=None,
    color_from_id=None,
    studios: Optional[Dict[str, Dict[str, Any]]] = None,
    producers: Optional[Dict[str, Dict[str, Any]]] = None,
    marketing_channels: Optional[Dict[str, Dict[str, Any]]] = None,
    platforms: Optional[List[str]] = None,
    regions: Optional[List[str]] = None,
) -> None:
    """Bind shared app context. Called once from server.py at startup."""
    global _db, _get_artist, _get_game_state, _add_finance
    global _ai_text, _ai_generate_cover, _now_utc, _safe_num, _strip_id
    global _normalize_markets, _color_from_id_func
    global STUDIOS, PRODUCERS, MARKETING_CHANNELS, PLATFORMS, REGIONS
    _db = db
    economy_service.bind_db(db)
    _get_artist = get_artist
    _get_game_state = get_game_state
    _add_finance = add_finance
    _ai_text = ai_text
    _ai_generate_cover = ai_generate_cover
    _now_utc = now_utc
    _safe_num = safe_num
    _strip_id = strip_id
    _normalize_markets = normalize_markets
    _color_from_id_func = color_from_id
    STUDIOS = dict(studios or {})
    PRODUCERS = dict(producers or {})
    MARKETING_CHANNELS = dict(marketing_channels or {})
    PLATFORMS = list(platforms or [])
    REGIONS = list(regions or [])


def _require_db():
    if _db is None:
        raise HTTPException(500, "Releases router database is not bound")
    return _db


def now_utc():
    if _now_utc:
        return _now_utc()
    return datetime.now(timezone.utc).isoformat()


def strip_id(doc):
    if _strip_id:
        return _strip_id(doc)
    if doc is None:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def safe_num(x, default=0):
    if _safe_num:
        return _safe_num(x, default)
    try:
        if x is None:
            return default
        v = float(x)
        if v != v:  # NaN
            return default
        return v
    except Exception:
        return default


def normalize_markets(values) -> List[str]:
    if _normalize_markets:
        return list(_normalize_markets(values))
    out = []
    seen = set()
    for v in values or []:
        s = str(v).strip()
        if s in REGIONS and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _color_from_id(*parts) -> str:
    if _color_from_id_func:
        return _color_from_id_func(*parts)
    seed = "|".join([str(p or "") for p in parts]) or "default"
    h = hashlib.md5(seed.encode("utf-8")).hexdigest()
    r = min(255, 60 + int(int(h[0:2], 16) * 0.75))
    g = min(255, 60 + int(int(h[2:4], 16) * 0.75))
    b = min(255, 60 + int(int(h[4:6], 16) * 0.75))
    return f"#{r:02X}{g:02X}{b:02X}"


async def get_artist(artist_id: str) -> Optional[dict]:
    _require_db()
    if _get_artist:
        return await _get_artist(artist_id)
    return strip_id(await _db.artists.find_one({"id": artist_id}, {"_id": 0}))


async def get_game_state(artist_id: str) -> Optional[dict]:
    _require_db()
    if _get_game_state:
        return await _get_game_state(artist_id)
    return strip_id(await _db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}))


async def add_finance(*args, **kwargs):
    if not _add_finance:
        raise HTTPException(500, "Finance helper is not bound")
    return await _add_finance(*args, **kwargs)


async def ai_text(system: str, prompt: str, session_id: Optional[str] = None) -> str:
    if not _ai_text:
        return ""
    return await _ai_text(system, prompt, session_id)


async def ai_generate_cover(prompt: str) -> Optional[str]:
    if not _ai_generate_cover:
        return None
    return await _ai_generate_cover(prompt)


def release_marketing_cost(
    marketing_regions: List[str],
    marketing_channels: Optional[List[str]] = None,
    campaign_level: str = "none",
    *,
    artist: Optional[Dict[str, Any]] = None,
    release: Optional[Dict[str, Any]] = None,
) -> tuple[int, List[str], List[str]]:
    """Backward-compatible wrapper around the canonical campaign quote.

    ``marketing_channels`` is accepted only so old clients/saves do not crash.
    New gameplay never prices or applies channels in the Release Wizard.
    """
    quote = release_marketing.campaign_quote(
        level=campaign_level,
        markets=marketing_regions,
        artist=artist,
        release=release,
    )
    return int(quote["total_cost"]), list(quote["selected_markets"]), []


router = APIRouter(prefix="/api", tags=["releases"])


@router.get("/releases/config")
async def release_frontend_config():
    """Canonical release options and marketing truth for the frontend."""
    return {
        "version": release_marketing.MARKETING_MODEL_VERSION,
        "platforms": list(PLATFORMS),
        "regions": list(REGIONS),
        "marketing_channels": [],
        "campaign_levels": [dict(value) for value in RELEASE_CAMPAIGN_LEVELS.values()],
        "standard_market_costs": dict(release_marketing.STANDARD_MARKET_COSTS),
        "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
        "focus_track_limits": dict(project_track_truth.FOCUS_TRACK_LIMITS),
        "specialized_actions": {
            "playlist_pitch": "streamify",
            "promoted_post": "space",
            "press_opportunities": "press",
        },
    }


@router.get("/releases/quote/{artist_id}")
async def release_frontend_quote(
    artist_id: str,
    marketing_regions: str = "",
    marketing_channels: str = "",
    campaign_level: str = "none",
):
    """Read-only campaign preview. Channels are ignored for legacy compatibility."""
    state = await get_game_state(artist_id)
    artist = await get_artist(artist_id)
    if not state or not artist:
        raise HTTPException(404, "Artist not found")
    regions = [value for value in marketing_regions.split(",") if value]
    normalized_level = release_marketing.normalize_level(campaign_level)
    if campaign_level and normalized_level == "none" and str(campaign_level).lower() != "none":
        raise HTTPException(400, "Invalid campaign level")
    quote = release_marketing.campaign_quote(
        level=normalized_level,
        markets=regions,
        artist=artist,
        balance=safe_num(state.get("money")),
    )
    return {
        **quote,
        "read_only": True,
        "marketing_regions": quote["selected_markets"],
        "marketing_channels": [],
        "marketing_cost": quote["total_cost"],
        "campaign_cost": quote["total_cost"],
        "total_cost": quote["total_cost"],
        "current_balance": int(round(safe_num(state.get("money")))),
        "legacy_channels_ignored": bool(marketing_channels),
    }


@router.post("/songs/compose")
async def compose_song(req: ComposeRequest):
    artist = await get_artist(req.artist_id)
    state = await get_game_state(req.artist_id)
    if not artist or not state:
        raise HTTPException(404, "Artist not found")
    # PART 5.1 — Songwriting requires both Energy AND Inspiration.
    # Hard requirements protect against negative values / NaN exploits.
    insp = safe_num(state.get("inspiration"))
    energy = safe_num(state.get("energy"))
    if energy < 10:
        raise HTTPException(400, "Energia insuficiente para compor (mínimo 10).")
    if insp < 8:
        raise HTTPException(400, "Inspiração insuficiente para compor (mínimo 8).")

    skill = artist["skills"].get("songwriting", 10)
    luck = random.randint(-10, 15)
    quality = max(5, min(100, int(skill * 0.6 + insp * 0.3 + energy * 0.1 + luck)))

    # Replay Value V1 — how repeatable / catchy the track feels. Depends on
    # songwriting + a small deterministic seed so a single track has a
    # consistent multiplier across weeks. Stored on the song doc; used by
    # listener realism conversion + stream model.
    replay_seed = (_stable_int(req.title, salt="replay") % 100) / 100.0  # 0..1
    base_rv = 0.85 + (skill / 100.0) * 0.30 + (quality / 100.0) * 0.20
    replay_value = round(max(0.75, min(1.60, base_rv + (replay_seed - 0.5) * 0.20)), 3)

    song = {
        "id": str(uuid.uuid4()),
        "artist_id": req.artist_id,
        "title": req.title[:60],
        "genre": req.genre,
        "concept": req.concept[:200],
        "stage": "composed",
        "composition_quality": quality,
        "recording_quality": 0,
        "production_quality": 0,
        "final_quality": 0,
        "replay_value": replay_value,
        "created_week": state["week"],
        "release_history": [],
        "is_deleted": False,
        "created_at": now_utc()
    }
    await _db.songs.insert_one(song.copy())

    # Notification Reality Pass — informational studio receipt goes to the
    # notification center, not the actionable Messages inbox.
    await notifications_service.create_notification(
        _db,
        artist_id=req.artist_id,
        event_key="first_song_composed",
        created_week=int(state["week"]),
        title="Música composta",
        body=(
            f"'{song['title']}' foi composta e entrou no seu catálogo. "
            "O próximo passo real é gravar a faixa no Studio."
        ),
        category="studio",
        source_app="notifications",
        metadata={
            "source_system": "studio",
            "event_type": "song_composed",
            "related_song_id": song["id"],
        },
    )

    # Spend energy and inspiration — clamp non-negative on read; the $inc keeps
    # the math fast and atomic. Floors are enforced by /game/state read.
    await _db.game_states.update_one(
        {"artist_id": req.artist_id},
        {"$inc": {"energy": -10, "inspiration": -8}}
    )
    # Tiny xp bump
    await _db.artists.update_one(
        {"id": req.artist_id},
        {"$inc": {"skills.songwriting": 1}}
    )
    # Clamp negative values (defensive).
    fresh = await get_game_state(req.artist_id)
    fixes = {}
    if safe_num(fresh.get("energy")) < 0:
        fixes["energy"] = 0
    if safe_num(fresh.get("inspiration")) < 0:
        fixes["inspiration"] = 0
    if fixes:
        await _db.game_states.update_one({"artist_id": req.artist_id}, {"$set": fixes})
    return strip_id(song)


@router.get("/songs/title-suggest")
async def title_suggest(genre: str = "Pop"):
    txt = await ai_text(
        "Você cria títulos curtos de músicas em português ou inglês, criativos e modernos.",
        f"Sugira UM título curto (1-4 palavras) para uma música de gênero {genre}. Apenas o título, sem aspas."
    )
    title = (txt or "Midnight Echo").strip().strip('"').strip("'").split("\n")[0][:40]
    return {"title": title}


@router.post("/songs/record")
async def record_song(req: RecordRequest):
    artist = await get_artist(req.artist_id)
    state = await get_game_state(req.artist_id)
    song = strip_id(await _db.songs.find_one({"id": req.song_id}, {"_id": 0}))
    if not all([artist, state, song]):
        raise HTTPException(404, "Not found")

    prepared_id = None
    if (
        song.get("recording_integrity_status") == "prepared"
        and song.get("recording_prepared_studio") == req.studio
        and song.get("recording_prepared_producer") == req.producer
    ):
        prepared_id = str(song.get("recording_request_id") or "").strip() or None
    request_id = prepared_id or _integrity_request_id(
        req.request_id, "record-song", req.artist_id, req.song_id, req.studio, req.producer
    )

    if song.get("stage") != "composed":
        # Recording is a one-shot domain action. Returning the already-recorded
        # song makes a lost HTTP response safe without opening a second charge.
        if song.get("stage") in {"recorded", "released"}:
            return song
        raise HTTPException(400, "Música já gravada")
    # BUG FIX: do not let the player record a song while a feat negotiation
    # is pending. The song stays in the vault until they confirm/cancel.
    if song.get("collaboration_status") in ("pending", "feat_pending"):
        raise HTTPException(
            400,
            "Feat pendente: aguarde a resposta do artista ou cancele a negociação antes de gravar."
        )

    studio = STUDIOS.get(req.studio, STUDIOS.get("home", {"cost": 0, "quality_mult": 0.7}))
    producer = PRODUCERS.get(req.producer, PRODUCERS.get("self", {"cost": 0, "quality_mult": 0.8}))
    cost = studio["cost"] + producer["cost"]
    money = safe_num(state.get("money"))
    if money < cost and not prepared_id:
        raise HTTPException(400, f"Saldo insuficiente. Custo: ${cost:.0f}")
    if safe_num(state.get("energy")) < 15 and not prepared_id:
        raise HTTPException(400, "Energia insuficiente para gravar (mínimo 15).")

    # F5B: claim the song before any economic side effect. If an interrupted
    # request is retried, the same prepared operation is resumed instead of
    # creating a second charge.
    await _db.songs.update_one(
        {
            "id": req.song_id,
            "artist_id": req.artist_id,
            "stage": "composed",
            "$or": [
                {"recording_request_id": {"$exists": False}},
                {"recording_request_id": request_id},
            ],
        },
        {"$set": {
            "recording_request_id": request_id,
            "recording_integrity_status": "prepared",
            "recording_prepared_studio": req.studio,
            "recording_prepared_producer": req.producer,
            "recording_prepared_week": int(state["week"]),
        }},
    )
    claimed = strip_id(await _db.songs.find_one({"id": req.song_id}, {"_id": 0})) or {}
    if str(claimed.get("recording_request_id") or "") != request_id:
        raise HTTPException(409, "Outra gravação desta música já está em processamento.")

    base_q = song["composition_quality"]
    prod_skill = artist["skills"].get("production", 5)
    vocals = artist["skills"].get("vocals", 10)
    recording_q = max(10, min(100, int(base_q * studio["quality_mult"] * (0.7 + vocals / 200))))
    production_q = max(10, min(100, int(base_q * producer["quality_mult"] * (0.7 + prod_skill / 200))))
    feat_modifier = int(song.get("feature_quality_modifier", 0) or 0)
    final_q = max(10, min(100, int(0.4 * base_q + 0.3 * recording_q + 0.3 * production_q) + feat_modifier))

    try:
        await _recording_energy_once(req.artist_id, request_id, amount=15)
        tx = await economy_service.apply_transaction(
            req.artist_id,
            int(state["week"]),
            "expense",
            cost,
            f"Gravação: {song['title']}",
            category="recording_cost",
            related_song_id=req.song_id,
            metadata={
                "source_system": "recording",
                "studio_id": req.studio,
                "studio_cost": int(studio.get("cost") or 0),
                "producer_id": req.producer,
                "producer_cost": int(producer.get("cost") or 0),
                "request_id": request_id,
                "integrity_version": "3.0D5.5F5B",
            },
            idempotency_key=f"record-song:{req.artist_id}:{req.song_id}:{request_id}",
            domain="recording",
            action="record_song",
        )
    except economy_service.InsufficientFunds as exc:
        await _restore_recording_energy(req.artist_id, request_id, amount=15)
        await _db.songs.update_one(
            {"id": req.song_id, "recording_request_id": request_id, "stage": "composed"},
            {"$unset": {
                "recording_request_id": "",
                "recording_integrity_status": "",
                "recording_prepared_studio": "",
                "recording_prepared_producer": "",
                "recording_prepared_week": "",
            }},
        )
        raise HTTPException(400, str(exc))

    # Finalize only after the energy reservation and canonical economy debit are
    # known. A process crash before this write is forward-recoverable by retry.
    await _db.songs.update_one(
        {"id": req.song_id, "stage": "composed", "recording_request_id": request_id},
        {"$set": {
            "stage": "recorded",
            "recording_quality": recording_q,
            "production_quality": production_q,
            "final_quality": final_q,
            "recorded_week": state["week"],
            "studio_used": req.studio,
            "producer_used": req.producer,
            "recording_integrity_status": "completed",
            "recording_transaction_id": tx.get("id"),
        }}
    )

    # Notification Reality Pass — event_key makes this receipt retry-safe.
    await notifications_service.create_notification(
        _db,
        artist_id=req.artist_id,
        event_key=f"song_recorded:{req.song_id}",
        created_week=int(state["week"]),
        title="Gravação finalizada",
        body=(
            f"A gravação de '{song['title']}' foi finalizada. "
            "Agora ela já pode entrar em um single, EP ou álbum."
        ),
        category="studio",
        source_app="notifications",
        metadata={
            "source_system": "studio",
            "event_type": "song_recorded",
            "related_song_id": req.song_id,
            "recording_cost": cost,
            "request_id": request_id,
        },
    )

    # Feat history is also keyed by the recording operation, preventing a retry
    # from producing duplicate collaboration history rows.
    confirmed_feats = song.get("featured_artists") or []
    for f in confirmed_feats:
        feat_event_id = str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"rising-star-feat-recorded:{request_id}:{f.get('npc_id') or f.get('npc_name') or ''}",
        ))
        await _db.event_logs.update_one(
            {"id": feat_event_id},
            {"$setOnInsert": {
                "id": feat_event_id, "artist_id": req.artist_id,
                "week": int(state["week"]),
                "year": world_engine_sim.year_and_week_of_year(state["week"])[0],
                "kind": "feat_recorded",
                "npc_id": f.get("npc_id"), "npc_name": f.get("npc_name"),
                "title": song.get("title"),
                "description": f"Faixa '{song.get('title','')}' gravada com feat de {f.get('npc_name')}",
                "hype_impact": int(song.get("feature_hype_bonus", 0) or 0),
                "related_song_id": song.get("id"),
                "recording_request_id": request_id,
                "created_at": now_utc().isoformat() if hasattr(now_utc(), 'isoformat') else str(now_utc()),
            }},
            upsert=True,
        )

    updated = strip_id(await _db.songs.find_one({"id": req.song_id}, {"_id": 0}))
    return updated


@router.get("/songs/{artist_id}")
async def list_songs(artist_id: str):
    songs = await _db.songs.find({"artist_id": artist_id, "is_deleted": False}, {"_id": 0}).to_list(500)
    return [strip_id(s) for s in songs]


@router.post("/releases/create")
async def create_release(req: ReleaseCreate):
    state = await get_game_state(req.artist_id)
    artist = await get_artist(req.artist_id)
    if not state or not artist:
        raise HTTPException(404, "Artist not found")

    # Validate track count and supported project types.
    if req.release_type not in {"single", "ep", "album"}:
        raise HTTPException(400, "Tipo de release inválido")
    n = len(req.tracks)
    if req.release_type == "single" and n != 1:
        raise HTTPException(400, "Single requer exatamente 1 faixa")
    if req.release_type == "ep" and not (2 <= n <= 6):
        raise HTTPException(400, "EP requer 2 a 6 faixas")
    if req.release_type == "album" and not (7 <= n <= 30):
        raise HTTPException(400, "Álbum requer 7 a 30 faixas")

    orders = [int(track.order) for track in req.tracks]
    if any(order <= 0 for order in orders) or len(set(orders)) != len(orders):
        raise HTTPException(400, "A ordem das faixas deve ser positiva e sem duplicações")
    if sorted(orders) != list(range(1, n + 1)):
        raise HTTPException(400, "A ordem das faixas deve ser contínua a partir de 1")
    focus_count = sum(1 for track in req.tracks if bool(track.is_focus))
    focus_limit = project_track_truth.focus_limit(req.release_type)
    if focus_count > focus_limit:
        raise HTTPException(400, f"{req.release_type.upper()} permite no máximo {focus_limit} faixa(s) foco")
    lead_count = sum(1 for track in req.tracks if bool(track.is_lead))
    if lead_count > 1:
        raise HTTPException(400, "O projeto permite apenas uma faixa principal")

    ordered_request_tracks = sorted(req.tracks, key=lambda track: int(track.order))
    explicit_lead = next((track.song_id for track in ordered_request_tracks if bool(track.is_lead)), None)
    normalized_lead_song_id = explicit_lead or ordered_request_tracks[0].song_id
    normalized_focus_song_ids = {
        track.song_id for track in ordered_request_tracks if bool(track.is_focus)
    }
    if not normalized_focus_song_ids:
        normalized_focus_song_ids = {normalized_lead_song_id}

    # Validate song eligibility
    track_song_ids = [t.song_id for t in req.tracks]
    if len(set(track_song_ids)) != len(track_song_ids):
        raise HTTPException(400, "Faixas duplicadas no release")
    songs = await _db.songs.find({"id": {"$in": track_song_ids}, "artist_id": req.artist_id}, {"_id": 0}).to_list(50)
    if len(songs) != len(track_song_ids):
        raise HTTPException(400, "Algumas faixas não foram encontradas")
    songs_by_id = {s["id"]: s for s in songs}
    creation_request_id = _release_request_fingerprint(req, int(state["week"]))
    existing_release = await _db.releases.find_one(
        {"artist_id": req.artist_id, "creation_request_id": creation_request_id}, {"_id": 0}
    )
    if existing_release and existing_release.get("creation_integrity_status") == "completed":
        return strip_id(existing_release)
    rid = str(uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"rising-star-release:{req.artist_id}:{creation_request_id}",
    ))

    for sid in track_song_ids:
        s = songs_by_id[sid]
        hist = s.get("release_history", [])
        # Single can't reappear as single
        if req.release_type == "single" and any(h.get("release_type") == "single" for h in hist):
            raise HTTPException(400, f"'{s['title']}' já foi single")
        # Not recorded yet? must be recorded
        if s["stage"] not in ("recorded", "released"):
            raise HTTPException(400, f"'{s['title']}' ainda não foi gravada")

    # Determine status before quoting the campaign because scheduled releases
    # create a pre-release phase while immediate releases start at launch.
    if req.is_draft:
        status = "draft"
    elif req.schedule_week and req.schedule_week > state["week"]:
        status = "scheduled"
    else:
        status = "released"
    release_week = req.schedule_week if status == "scheduled" else state["week"]

    normalized_level = release_marketing.normalize_level(req.campaign_level)
    if req.campaign_level and normalized_level == "none" and str(req.campaign_level).lower() != "none":
        raise HTTPException(400, "Nível de campanha inválido.")
    if req.is_draft:
        normalized_level = "none"
    campaign_quote = release_marketing.campaign_quote(
        level=normalized_level,
        markets=req.marketing_regions,
        artist=artist,
        balance=safe_num(state.get("money")),
    )
    marketing_cost = int(campaign_quote["total_cost"])
    normalized_regions = list(campaign_quote["selected_markets"])
    normalized_channels: List[str] = []
    if normalized_level != "none" and not normalized_regions:
        raise HTTPException(400, "Selecione ao menos um mercado para a campanha.")
    launch_campaign_request_id = (
        release_marketing.deterministic_request_id(
            "release-create-campaign", creation_request_id, rid, normalized_level,
            ",".join(normalized_regions),
        )
        if normalized_level != "none"
        else None
    )
    launch_payment_key = (
        f"release-campaign:{req.artist_id}:{rid}:{launch_campaign_request_id}"
        if launch_campaign_request_id
        else None
    )
    existing_launch_payment = None
    if launch_payment_key:
        existing_launch_payment = await _db.finance_transactions.find_one(
            {"artist_id": req.artist_id, "idempotency_key": launch_payment_key, "status": "completed"},
            {"_id": 0, "id": 1, "status": 1, "idempotency_key": 1},
        )
    if (
        not req.is_draft
        and not bool(campaign_quote.get("can_afford"))
        and not existing_launch_payment
    ):
        raise HTTPException(400, f"Saldo insuficiente para a campanha: ${marketing_cost:,}")

    # Cover: prefer user-provided base64, then AI, else placeholder color seed.
    # PART 0.5 — cover_color is now DETERMINISTIC from release identity so it
    # doesn't flicker between renders/refreshes.
    cover_b64 = (existing_release or {}).get("cover_b64")
    cover_color = (existing_release or {}).get("cover_color") or _color_from_id(rid, req.title, req.genre)
    if req.cover_b64:
        cover_b64 = req.cover_b64
    elif not req.is_draft and not cover_b64:
        try:
            cover_b64 = await asyncio.wait_for(
                ai_generate_cover(req.cover_prompt or f"{req.title}, {req.genre}, {req.description}"),
                timeout=25
            )
        except Exception:
            cover_b64 = None

    avg_q = sum(s.get("final_quality", 50) for s in songs) / max(1, len(songs))
    release_stub = {
        "id": rid,
        "artist_id": req.artist_id,
        "title": req.title[:60],
        "status": status,
        "release_week": release_week,
        "marketing_saturation_by_market": {},
    }
    campaign_record = None
    if normalized_level != "none":
        try:
            campaign_record = release_marketing.build_campaign_record(
                release=release_stub,
                artist=artist,
                level=normalized_level,
                markets=normalized_regions,
                current_week=int(state["week"]),
                request_id=launch_campaign_request_id,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc))

    release = {
        "id": rid,
        "artist_id": req.artist_id,
        "release_type": req.release_type,
        "title": req.title[:60],
        "genre": req.genre,
        "description": req.description[:300],
        "explicit": req.explicit,
        "tracks": [
            {
                "song_id": t.song_id,
                "order": t.order,
                "title": songs_by_id[t.song_id]["title"],
                "quality_score": float(songs_by_id[t.song_id].get("final_quality") or 50),
                "replay_value": float(songs_by_id[t.song_id].get("replay_value") or 1.0),
                "is_lead": t.song_id == normalized_lead_song_id,
                "is_focus": t.song_id in normalized_focus_song_ids,
                "prior_single": any(
                    str(history.get("release_type") or "").lower() == "single"
                    for history in (songs_by_id[t.song_id].get("release_history") or [])
                ),
                "featured_artists": songs_by_id[t.song_id].get("featured_artists") or [],
                "confirmed_feat_negotiations": songs_by_id[t.song_id].get("confirmed_feat_negotiations") or [],
                "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
            }
            for t in req.tracks
        ],
        "lead_track_id": normalized_lead_song_id,
        "focus_track_ids": sorted(normalized_focus_song_ids),
        "platforms": req.platforms or PLATFORMS,
        "status": status,
        "release_week": release_week,
        "release_date": now_utc(),
        "marketing_model_version": release_marketing.MARKETING_MODEL_VERSION,
        "marketing_regions": normalized_regions,
        "marketing_channels": normalized_channels,
        "campaign_level": normalized_level,
        "marketing_cost": marketing_cost,
        "marketing_spend": marketing_cost,
        "campaigns": [campaign_record] if campaign_record else [],
        "marketing_saturation_by_market": dict((campaign_record or {}).get("saturation_after") or {}),
        "marketing_last_report": None,
        "marketing_campaign_ids": [campaign_record["id"]] if campaign_record else [],
        "creation_request_id": creation_request_id,
        "creation_integrity_status": "pending",
        "economy_integrity_version": "3.0D5.5F5B",
        "cover_b64": cover_b64,
        "cover_color": cover_color,
        "cover_template": streamify_world_v1.build_template_cover(
            rid, title=req.title, artist_name=(artist or {}).get("stage_name"),
            genre=req.genre, release_type=req.release_type,
        ),
        "avg_quality": round(avg_q, 1),
        "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
        "total_streams": 0,
        "weekly_streams": 0,
        "revenue": 0.0,
        "peak_position": None,
        "weeks_charted": 0,
        "platform_breakdown": {p: 0 for p in PLATFORMS},
        "region_breakdown": {r: 0 for r in REGIONS},
        "market_weekly_streams": {r: 0 for r in REGIONS},
        "market_total_streams": {r: 0 for r in REGIONS},
        "primary_market": None,
        "top_markets": [],
        "global_streams": 0,
        "market_context": {
            "home_market": artist.get("home_market"),
            "marketing_regions": normalized_regions,
            "campaign_level": normalized_level,
            "source_system": release_marketing.MARKETING_MODEL_VERSION,
        },
        "created_at": now_utc(),
    }
    campaign_tx = None
    if status in ("released", "scheduled") and campaign_record and marketing_cost > 0:
        # F5B: reserve the campaign through the canonical economy authority
        # before the release becomes visible. The request/campaign ids are
        # deterministic, so an interrupted request resumes without a second debit.
        try:
            campaign_tx = await economy_service.apply_transaction(
                req.artist_id,
                int(state["week"]),
                "expense",
                marketing_cost,
                f"Campanha: {campaign_record['label']} ({req.title})",
                linked_release_id=rid,
                category="marketing_campaign",
                related_release_id=rid,
                metadata={
                    "source_system": "release_marketing",
                    "campaign_id": campaign_record["id"],
                    "request_id": campaign_record.get("request_id"),
                    "creation_request_id": creation_request_id,
                    "level": campaign_record["level"],
                    "markets": campaign_record["selected_markets"],
                    "model_version": release_marketing.MARKETING_MODEL_VERSION,
                    "integrity_version": "3.0D5.5F5B",
                },
                idempotency_key=launch_payment_key,
                domain="release_marketing",
                action="launch_campaign",
                release=release,
            )
        except economy_service.InsufficientFunds as exc:
            raise HTTPException(400, str(exc))
        release["marketing_transaction_id"] = campaign_tx.get("id")
        release["marketing_charged_week"] = int(state["week"])

    # Idempotent release creation: a retry of the same wizard request reuses the
    # same canonical release id instead of creating another catalog object.
    await _db.releases.update_one(
        {"artist_id": req.artist_id, "creation_request_id": creation_request_id},
        {"$setOnInsert": release.copy()},
        upsert=True,
    )
    release = await _db.releases.find_one({"id": rid, "artist_id": req.artist_id}, {"_id": 0}) or release

    # Living Messages V1 — real release/update notice. This is backed by the
    # existing Releases system, not by a fake manager/team.
    if status == "draft":
        release_msg = f"O draft de '{req.title}' foi salvo. Você pode finalizar o lançamento quando estiver pronto."
    elif status == "scheduled":
        release_msg = (
            f"'{req.title}' foi agendado para a semana {release_week}. "
            "Quando chegar a semana do lançamento, o jogo vai processar streams e charts."
        )
    else:
        release_msg = (
            f"'{req.title}' foi lançado. Avance a semana para ver os primeiros "
            "streams, charts e relatórios."
        )
    await notifications_service.create_notification(
        _db,
        artist_id=req.artist_id,
        event_key=f"release_created:{rid}",
        created_week=int(state["week"]),
        title="Release atualizado",
        body=release_msg,
        category="release",
        source_app="notifications",
        metadata={
            "source_system": "release",
            "event_type": "release_created",
            "related_release_id": rid,
            "release_title": req.title,
            "release_status": status,
            "release_week": int(release_week),
            "release_type": req.release_type,
        },
    )

    # Space Reactions V1 — only log a public reaction event when the release is
    # actually live. Scheduled releases are logged by advance-week when they
    # activate, so Space never reacts to a future release as if it already came out.
    if status == "released":
        try:
            await space_module.log_player_release_event_once(
                _db, artist_id=req.artist_id, release=release,
                week=int(state["week"]), source="release_create",
            )
        except Exception as e:
            logger.warning(f"space release event log failed: {e}")

    # Update song release_history idempotently. A retry cannot append the same
    # release twice or create a second stream source for a reused single.
    history_row = {
        "release_id": rid,
        "release_type": req.release_type,
        "title": req.title,
        "week": release_week,
    }
    for sid in track_song_ids:
        await _db.songs.update_one(
            {"id": sid},
            {
                "$addToSet": {"release_history": history_row},
                "$set": {"stage": "released" if status == "released" else songs_by_id[sid]["stage"]},
            },
        )

    if status in ("released", "scheduled") and campaign_record and marketing_cost > 0:
        campaign_doc = {
            **campaign_record,
            "economy_transaction_id": (campaign_tx or {}).get("id"),
            "created_at": now_utc(),
        }
        await _db.marketing_campaigns.update_one(
            {
                "artist_id": req.artist_id,
                "release_id": rid,
                "request_id": campaign_record["request_id"],
            },
            {"$setOnInsert": campaign_doc},
            upsert=True,
        )

    await _db.releases.update_one(
        {"id": rid, "artist_id": req.artist_id},
        {"$set": {
            "creation_integrity_status": "completed",
            "creation_completed_week": int(state["week"]),
            **({"marketing_transaction_id": (campaign_tx or {}).get("id"), "marketing_charged_week": int(state["week"])} if campaign_tx else {}),
        }},
    )

    try:
        import streamify_router
        streamify_router.invalidate_streamify_read_models(req.artist_id)
    except Exception:
        logger.exception("Streamify read-model invalidation failed after release create")
    fresh_release = await _db.releases.find_one({"id": rid, "artist_id": req.artist_id}, {"_id": 0}) or release
    return strip_id(fresh_release)


@router.get("/releases/{artist_id}")
async def list_releases(artist_id: str):
    rs = await _db.releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).to_list(500)
    return [strip_id(r) for r in rs]


@router.get("/release/{release_id}")
async def get_release(release_id: str):
    r = await _db.releases.find_one({"id": release_id}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Release not found")
    return strip_id(r)


@router.post("/release/cover-preview")
async def release_cover_preview(payload: CoverPreviewRequest):
    """Generate an AI cover preview (Gemini Nano Banana) on demand from the release wizard."""
    artist = await get_artist(payload.artist_id)
    if not artist:
        raise HTTPException(404, "Artist not found")
    try:
        cover = await asyncio.wait_for(ai_generate_cover(payload.prompt), timeout=25)
        return {"cover_b64": cover}
    except Exception:
        return {"cover_b64": None}


@router.get("/release-campaign/levels")
async def release_campaign_levels():
    return {
        "version": release_marketing.MARKETING_MODEL_VERSION,
        "levels": list(RELEASE_CAMPAIGN_LEVELS.values()),
        "standard_market_costs": dict(release_marketing.STANDARD_MARKET_COSTS),
    }


@router.get("/releases/{release_id}/campaign/quote")
async def release_campaign_quote(
    release_id: str,
    artist_id: str,
    marketing_regions: str = "",
    campaign_level: str = "none",
):
    state = await get_game_state(artist_id)
    artist = await get_artist(artist_id)
    rel = await _db.releases.find_one({"id": release_id, "artist_id": artist_id}, {"_id": 0})
    if not state or not artist:
        raise HTTPException(404, "Save not found")
    if not rel:
        raise HTTPException(404, "Release not found")
    normalized_level = release_marketing.normalize_level(campaign_level)
    raw_level = str(campaign_level or "none").strip().lower()
    if normalized_level == "none" and raw_level not in {"", "none"}:
        raise HTTPException(400, "Nível de campanha inválido.")
    regions = [value for value in marketing_regions.split(",") if value]
    return {
        **release_marketing.campaign_quote(
            level=normalized_level,
            markets=regions,
            artist=artist,
            release=rel,
            balance=safe_num(state.get("money")),
        ),
        "read_only": True,
        "release_id": release_id,
    }


@router.post("/releases/{release_id}/campaign")
async def release_campaign(release_id: str, payload: ReleaseCampaignRequest):
    normalized_level = release_marketing.normalize_level(payload.level)
    raw_level = str(payload.level or "none").strip().lower()
    if normalized_level == "none" and raw_level not in {"", "none"}:
        raise HTTPException(400, "Nível de campanha inválido.")
    if normalized_level == "none":
        raise HTTPException(400, "Selecione uma campanha paga.")

    state = await get_game_state(payload.artist_id)
    artist = await get_artist(payload.artist_id)
    if not state or not artist:
        raise HTTPException(404, "Save not found")
    rel = await _db.releases.find_one({"id": release_id, "artist_id": payload.artist_id}, {"_id": 0})
    if not rel:
        raise HTTPException(404, "Release not found")
    if rel.get("status") not in ("scheduled", "released"):
        raise HTTPException(400, "Só é possível aplicar campanha em releases agendados ou lançados.")

    normalized_markets = release_marketing.normalize_markets(payload.selected_markets)
    if not normalized_markets:
        raise HTTPException(400, "Selecione ao menos um mercado para a campanha.")

    current_week = int(state.get("week") or 1)
    request_id = str(payload.request_id or release_marketing.deterministic_request_id(
        "post-campaign", release_id, payload.artist_id, current_week,
        normalized_level, ",".join(normalized_markets),
    ))
    campaign_payment_key = f"release-campaign:{payload.artist_id}:{release_id}:{request_id}"
    existing_campaign_payment = await _db.finance_transactions.find_one(
        {"artist_id": payload.artist_id, "idempotency_key": campaign_payment_key, "status": "completed"},
        {"_id": 0, "id": 1, "status": 1},
    )
    existing = await _db.marketing_campaigns.find_one({
        "artist_id": payload.artist_id,
        "release_id": release_id,
        "request_id": request_id,
    }, {"_id": 0})
    if existing:
        # Forward recovery: if the campaign row survived but the release read
        # model did not finish updating, replay repairs that projection without
        # charging again.
        rel = await _ensure_campaign_attached_to_release(
            release_id=release_id,
            campaign=existing,
            current_week=current_week,
        )
        return {
            "ok": True,
            "replayed": True,
            "campaign": strip_id(existing),
            "release": strip_id(rel),
            "balance": round(safe_num((await get_game_state(payload.artist_id)).get("money")), 2),
        }

    campaign_start_week = (
        int(rel.get("release_week") or current_week)
        if rel.get("status") == "scheduled" and int(rel.get("release_week") or current_week) > current_week
        else current_week
    )
    same_week = await _db.marketing_campaigns.find_one({
        "artist_id": payload.artist_id,
        "release_id": release_id,
        "start_week": campaign_start_week,
        "model_version": release_marketing.MARKETING_MODEL_VERSION,
    }, {"_id": 0})
    if same_week:
        rel = await _ensure_campaign_attached_to_release(
            release_id=release_id,
            campaign=same_week,
            current_week=current_week,
        )
        return {
            "ok": True,
            "replayed": True,
            "campaign": strip_id(same_week),
            "release": strip_id(rel),
            "balance": round(safe_num((await get_game_state(payload.artist_id)).get("money")), 2),
        }

    quote = release_marketing.campaign_quote(
        level=normalized_level,
        markets=normalized_markets,
        artist=artist,
        release=rel,
        balance=safe_num(state.get("money")),
    )
    cost = int(quote["total_cost"])
    if not bool(quote.get("can_afford")) and not existing_campaign_payment:
        raise HTTPException(400, f"Saldo insuficiente. Campanha custa ${cost:,}.")

    try:
        new_campaign = release_marketing.build_campaign_record(
            release=rel,
            artist=artist,
            level=normalized_level,
            markets=normalized_markets,
            current_week=current_week,
            request_id=request_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    previous_regions = release_marketing.normalize_markets(rel.get("marketing_regions") or [])
    all_regions = list(dict.fromkeys([*previous_regions, *new_campaign["selected_markets"]]))
    new_marketing_spend = int(rel.get("marketing_spend") or 0) + cost
    new_saturation = dict(rel.get("marketing_saturation_by_market") or {})
    new_saturation.update(new_campaign.get("saturation_after") or {})

    try:
        tx = await economy_service.apply_transaction(
            payload.artist_id,
            current_week,
            "expense",
            cost,
            f"Campanha: {new_campaign['label']} ({rel['title']})",
            category="marketing_campaign",
            related_release_id=release_id,
            metadata={
                "source_system": "release_marketing",
                "campaign_id": new_campaign["id"],
                "level": new_campaign["level"],
                "markets": new_campaign["selected_markets"],
                "phase": new_campaign["phase"],
                "model_version": release_marketing.MARKETING_MODEL_VERSION,
            },
            idempotency_key=campaign_payment_key,
            domain="release_marketing",
            action="post_release_campaign",
            release=rel,
        )
    except economy_service.InsufficientFunds as exc:
        raise HTTPException(400, str(exc))
    campaign_doc = {
        **new_campaign,
        "economy_transaction_id": tx.get("id"),
        "economy_integrity_version": "3.0D5.5F5B",
        "created_at": now_utc(),
    }
    await _db.marketing_campaigns.update_one(
        {
            "artist_id": payload.artist_id,
            "release_id": release_id,
            "request_id": request_id,
        },
        {"$setOnInsert": campaign_doc},
        upsert=True,
    )
    fresh = await _ensure_campaign_attached_to_release(
        release_id=release_id,
        campaign=campaign_doc,
        current_week=current_week,
    )
    try:
        import streamify_router
        streamify_router.invalidate_streamify_read_models(payload.artist_id)
    except Exception:
        logger.exception("Streamify read-model invalidation failed after campaign")
    return {
        "ok": True,
        "replayed": False,
        "campaign": new_campaign,
        "quote": quote,
        "release": strip_id(fresh),
        "balance": round(safe_num((await get_game_state(payload.artist_id)).get("money")), 2),
    }

