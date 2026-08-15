"""FastAPI router for the weekly game loop / advance-week flow.

This module owns the `/api/game/advance-week/{artist_id}` endpoint and the
helper functions that only exist to process the weekly simulation. Keeping this
out of `server.py` preserves the existing behavior while letting `server.py`
stay a bootstrap/router hub.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional
import asyncio
import contextvars
import hashlib
import logging
import math
import random
import time
import uuid

from fastapi import APIRouter, HTTPException

import billbowl_v1
import career_actions_router
import core_reality_engine
import career_messages
import notifications_service
import press_media_system
import project_track_truth
import release_marketing
import events_system
import economy_service
import charts_router
import feat_system
import market_engine
import space_module
import streamify_world_v1
import streamify_playlist_lifecycle
import streamify_playlist_impact
import world_engine_sim
from performance_runtime import StageTimer

try:
    from pymongo import UpdateOne  # type: ignore
except ImportError:  # pragma: no cover - production requirements include pymongo
    UpdateOne = None  # type: ignore

logger = logging.getLogger(__name__)

_db = None
_get_artist: Optional[Callable[..., Any]] = None
_get_game_state: Optional[Callable[..., Any]] = None
_add_finance: Optional[Callable[..., Any]] = None
_ai_json: Optional[Callable[..., Any]] = None
_now_utc: Optional[Callable[[], Any]] = None
_safe_num: Optional[Callable[..., Any]] = None
_normalize_markets: Optional[Callable[..., Any]] = None

MARKETING_CHANNELS: Dict[str, Dict[str, Any]] = {}
PLATFORMS: List[str] = []
REGIONS: List[str] = []

router = APIRouter(prefix="/api", tags=["game-loop"])

CATALOG_ACTIVE_CYCLE_WEEKS = 20
CATALOG_TAIL_VERSION = "3.0D5.5F1.1-evergreen-catalog-tail-v1"



async def _apply_update_batch(collection: Any, updates: List[tuple[Dict[str, Any], Dict[str, Any]]]) -> str:
    """Apply independent updates in one round-trip when pymongo is available.

    Tests and lightweight tooling can run without pymongo, so the deterministic
    sequential fallback is intentionally retained. Production installs use the
    declared pymongo dependency and therefore take the bulk-write path.
    """
    if not updates:
        return "none"
    if UpdateOne is not None and hasattr(collection, "bulk_write"):
        operations = [UpdateOne(filt, update) for filt, update in updates]
        await collection.bulk_write(operations, ordered=False)
        return "bulk_write"
    for filt, update in updates:
        await collection.update_one(filt, update)
    return "sequential_fallback"


def bind_context(
    db,
    *,
    get_artist: Callable[..., Any],
    get_game_state: Callable[..., Any],
    add_finance: Callable[..., Any],
    ai_json: Callable[..., Any],
    now_utc: Callable[[], Any],
    safe_num: Callable[..., Any],
    normalize_markets: Callable[..., Any],
    marketing_channels: Dict[str, Dict[str, Any]],
    platforms: List[str],
    regions: List[str],
) -> None:
    """Bind shared app context. Called once from server.py at startup."""
    global _db, _get_artist, _get_game_state, _add_finance
    global _ai_json, _now_utc, _safe_num, _normalize_markets
    global MARKETING_CHANNELS, PLATFORMS, REGIONS
    _db = db
    economy_service.bind_db(db)
    _get_artist = get_artist
    _get_game_state = get_game_state
    _add_finance = add_finance
    _ai_json = ai_json
    _now_utc = now_utc
    _safe_num = safe_num
    _normalize_markets = normalize_markets
    MARKETING_CHANNELS = marketing_channels or {}
    PLATFORMS = list(platforms or [])
    REGIONS = list(regions or [])


def _require_bound() -> None:
    if (
        _db is None
        or _get_artist is None
        or _get_game_state is None
        or _add_finance is None
        or _ai_json is None
        or _now_utc is None
        or _safe_num is None
        or _normalize_markets is None
    ):
        raise RuntimeError("game_loop_router context is not bound")


def fictional_date_for_week(week: int) -> str:
    base = datetime(2026, 1, 5)
    d = base + timedelta(weeks=week - 1)
    return d.strftime("%Y-%m-%d")


def _stable_unit_interval(*parts: Any, salt: str = "stream") -> float:
    """Deterministic 0..1 helper for seeded weekly simulation variance."""
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return int(digest, 16) / float(0xFFFFFFFFFFFF)


def _release_replay_score(release: Dict[str, Any], release_songs: Optional[List[Dict[str, Any]]] = None) -> float:
    """Convert project replay values into the 1..100 score expected by Core.

    Songs store replay_value roughly in a 0.75..1.60 multiplier range. Core's
    quality profile expects human-readable 1..100 scores, so this helper maps
    the average replay multiplier to a conservative replay score.
    """
    explicit = release.get("core_replay_score")
    if explicit is not None:
        try:
            return max(1.0, min(100.0, float(explicit)))
        except Exception:
            pass
    values: List[float] = []
    for item in release_songs or []:
        try:
            values.append(float(item.get("replay_value") or 0))
        except Exception:
            continue
    try:
        rv = float(release.get("replay_value") or 0)
        if rv:
            values.append(rv)
    except Exception:
        pass
    if not values:
        return float(release.get("avg_quality") or 50)
    avg = sum(values) / len(values)
    # 0.75 -> 38, 1.00 -> 55, 1.60 -> 96 (clamped). This keeps weak replay
    # meaningfully weak while allowing great songs to retain listeners.
    score = 38.0 + ((avg - 0.75) / max(0.01, 1.60 - 0.75)) * 58.0
    return max(12.0, min(100.0, score))



def _release_replay_multiplier(release: Dict[str, Any], release_songs: Optional[List[Dict[str, Any]]] = None) -> float:
    """Return the stored replay multiplier used for unique-listener estimates."""
    values: List[float] = []
    for item in release_songs or []:
        try:
            value = float(item.get("replay_value") or 0)
            if value > 0:
                values.append(value)
        except Exception:
            continue
    try:
        value = float(release.get("replay_value") or 0)
        if value > 0:
            values.append(value)
    except Exception:
        pass
    if not values:
        score = _release_replay_score(release, release_songs)
        return max(0.60, min(1.90, 0.75 + ((score - 38.0) / 58.0) * 0.85))
    return max(0.60, min(1.90, sum(values) / len(values)))

def _catalog_tail_timing_profile(
    release: Dict[str, Any],
    artist: Dict[str, Any],
    weeks_since_release: int,
    release_songs: Optional[List[Dict[str, Any]]] = None,
    *,
    has_active_reactivation: bool = False,
) -> Dict[str, Any]:
    """Return one bounded timing curve for active-cycle and evergreen catalog.

    Releases remain in the canonical stream pipeline after week 20. They do not
    receive a permanent flat stream floor: a natural tail keeps cooling, while
    a small evergreen floor is earned from quality, replay, lifetime traction
    and the artist's existing catalog strength. Campaigns/playlists may revive
    an old release through the same reach systems, never by writing listeners.
    """
    age = max(0, int(weeks_since_release or 0))
    active_cycle_timing = max(0.14, 1.0 / (1.0 + age * 0.46))
    if age <= CATALOG_ACTIVE_CYCLE_WEEKS:
        return {
            "version": CATALOG_TAIL_VERSION,
            "mode": "active_cycle",
            "age_weeks": age,
            "evergreen_score": 0.0,
            "natural_tail": round(active_cycle_timing, 6),
            "evergreen_floor": 0.0,
            "reactivated": False,
            "timing_multiplier": round(active_cycle_timing, 6),
        }

    quality = max(0.0, min(1.0, float(release.get("avg_quality") or release.get("quality") or 50) / 100.0))
    replay_score = max(0.0, min(1.0, _release_replay_score(release, release_songs) / 100.0))
    lifetime_streams = max(0.0, float(release.get("total_streams") or 0.0))
    traction = max(0.0, min(1.0, math.log10(lifetime_streams + 1.0) / 8.0))
    catalog_strength = max(0.0, min(1.0, float(artist.get("catalog_strength") or 0.0) / 700.0))
    evergreen = max(0.0, min(1.0, quality * 0.36 + replay_score * 0.30 + traction * 0.24 + catalog_strength * 0.10))

    tail_age = age - CATALOG_ACTIVE_CYCLE_WEEKS
    natural_tail = 0.14 * (0.985 ** min(tail_age, 520))
    evergreen_floor = 0.0035 + (evergreen ** 2.2) * 0.050
    if lifetime_streams < 10_000 and quality < 0.55:
        evergreen_floor *= 0.55

    timing = max(0.0025, natural_tail, evergreen_floor)
    reactivated = bool(has_active_reactivation)
    if reactivated:
        # Paid/editorial reach can revive an old song, but the campaign or
        # playlist remains the source of reach and Listener Agent remains the
        # only authority that turns resulting streams into audience.
        timing = max(timing, min(0.14, 0.065 + evergreen * 0.045))
    timing = min(0.14, timing)
    return {
        "version": CATALOG_TAIL_VERSION,
        "mode": "evergreen_catalog",
        "age_weeks": age,
        "evergreen_score": round(evergreen, 6),
        "natural_tail": round(natural_tail, 6),
        "evergreen_floor": round(evergreen_floor, 6),
        "reactivated": reactivated,
        "timing_multiplier": round(timing, 6),
    }


def _core_active_playlist_context(release: Dict[str, Any], current_week: int) -> List[Dict[str, Any]]:
    """Return accepted active pitch placements as Core reach sources."""
    playlist_by_id = {str(p.get("id") or "").lower(): p for p in streamify_world_v1.EDITORIAL_PLAYLISTS_V1}
    out: List[Dict[str, Any]] = []
    for placement in release.get("active_playlist_placements") or []:
        if not isinstance(placement, dict):
            continue
        end_week = int(placement.get("end_week") or placement.get("placement_active_until") or 0)
        start_week = int(placement.get("start_week") or placement.get("result_week") or current_week)
        if end_week and int(current_week or 0) > end_week:
            continue
        pid = str(placement.get("playlist_id") or "").lower()
        if not pid:
            continue
        playlist = playlist_by_id.get(pid, {})
        raw_reach = float(placement.get("playlist_reach") or playlist.get("reach") or 0)
        age = max(0, int(current_week or 0) - start_week)
        # A playlist's headline reach is not the number of people who hear a
        # brand-new unknown player. We expose a conservative weekly slice that
        # decays over the accepted window; playlist impact module can still add
        # controlled extra streams afterward.
        effective = raw_reach * 0.0045 * (0.82 ** min(age, 10))
        out.append({
            "id": pid,
            "name": playlist.get("name") or placement.get("playlist_name") or pid,
            "effective_reach": max(350.0, min(120000.0, effective)),
            "source": placement.get("source") or "pitch",
            "age_weeks": age,
        })
    return out


def _core_stream_context(
    release: Dict[str, Any],
    artist: Dict[str, Any],
    weeks_since_release: int,
    release_songs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    current_week = int(release.get("release_week") or 0) + int(weeks_since_release or 0)
    marketing_effect = release_marketing.active_campaign_effect(release, artist, current_week)
    active_playlists = _core_active_playlist_context(release, current_week)
    has_marketing = bool(marketing_effect.get("paid_reach"))
    return {
        "current_week": current_week,
        "has_recent_release": int(weeks_since_release or 0) <= 4,
        "current_release": release,
        "recent_releases": [release],
        # Campaigns buy reach. They no longer create a permanent stream bonus.
        "marketing_reach": float(marketing_effect.get("paid_reach") or 0),
        "marketing_spend": 0.0,
        "has_marketing": has_marketing,
        "marketing_effect": marketing_effect,
        "active_playlists": active_playlists,
        "press_reach": float(release.get("press_reach") or release.get("last_press_impact_streams") or 0) * 1.8,
        "space_reach": float(release.get("space_reach") or 0),
        "space_buzz": float(release.get("space_buzz") or release.get("space_awareness") or 0),
        "weekly_streams": float(artist.get("weekly_streams") or artist.get("streams_this_week") or 0),
    }


def calc_streams(
    release: dict,
    artist: dict,
    weeks_since_release: int,
    release_songs: Optional[List[Dict[str, Any]]] = None,
    *,
    return_details: bool = False,
) -> Any:
    """Calculate player release streams with Core Reality Engine funnel math.

    Sprint 2.1C replaces the old `quality × 800` model. Reach now comes from
    real exposure sources (fanbase, marketing, playlist, press, gigs/collab in
    future integrations). Song quality controls conversion and retention; it no
    longer summons large audiences by itself.
    """
    current_week = int(release.get("release_week") or 0) + int(weeks_since_release or 0)
    core_release = dict(release or {})
    avg_quality = float(core_release.get("avg_quality") or core_release.get("quality") or 50)
    replay_score = _release_replay_score(core_release, release_songs)
    core_release["replay_value"] = replay_score
    core_release["hook_strength"] = core_release.get("hook_strength") or round(avg_quality * 0.58 + replay_score * 0.42, 2)

    core_context = _core_stream_context(core_release, artist, weeks_since_release, release_songs)
    snapshot = core_reality_engine.get_artist_reality_snapshot(artist, context=core_context)
    quality_profile = core_reality_engine.calculate_release_quality_profile(core_release, artist_skills=artist.get("skills") or {})

    tail_profile = _catalog_tail_timing_profile(
        core_release,
        artist,
        weeks_since_release,
        release_songs,
        has_active_reactivation=bool(
            (core_context.get("marketing_effect") or {}).get("paid_reach")
            or core_context.get("active_playlists")
        ),
    )
    timing = float(tail_profile["timing_multiplier"])

    # New campaigns buy reach. A small professional-efficiency factor is allowed,
    # but quality/fit/retention still decide whether that reach converts.
    marketing_effect = core_context.get("marketing_effect") or {}
    if release.get("marketing_model_version") == release_marketing.MARKETING_MODEL_VERSION:
        marketing_efficiency = float(marketing_effect.get("conversion_multiplier") or 1.0)
    else:
        # Backward compatibility for old saves containing channel multipliers.
        channel_boost = 1.0
        for ch in release.get("marketing_channels", []) or []:
            channel_boost *= float(MARKETING_CHANNELS.get(ch, {}).get("boost", 1.0) or 1.0)
        campaign_mult = min(1.18, float(release.get("campaign_stream_multiplier", 1.0) or 1.0))
        marketing_efficiency = max(0.55, min(1.30, channel_boost * campaign_mult))

    # Feature bonus now modestly improves conversion/timing instead of creating
    # superstar-scale streams for unknown players.
    feat_mult = 1.0
    if release_songs:
        bonuses = [float(s.get("feature_stream_bonus", 1.0) or 1.0) for s in release_songs]
        if bonuses:
            avg_bonus = sum(bonuses) / len(bonuses)
            taper = max(0.45, 1.0 - max(0, int(weeks_since_release or 0)) * 0.05)
            feat_mult = 1.0 + max(0.0, (avg_bonus - 1.0)) * 0.45 * taper
            feat_mult = min(feat_mult, 1.28)
    timing *= feat_mult

    # Deterministic bounded luck so local QA can reproduce results.
    luck = 0.88 + _stable_unit_interval(release.get("id"), artist.get("id"), current_week, salt="stream_luck") * 0.24

    funnel = core_reality_engine.calculate_streams_from_funnel(
        snapshot.reach_profile,
        quality_profile,
        stage=core_reality_engine.ArtistStage(snapshot.stage),
        timing_multiplier=timing,
        luck_multiplier=luck,
        marketing_efficiency=marketing_efficiency,
    )
    base_streams = int(funnel.get("expected") or 0)

    impact = streamify_playlist_impact.calculate_playlist_stream_impact(
        release=release,
        artist=artist,
        playlists=streamify_world_v1.EDITORIAL_PLAYLISTS_V1,
        current_week=current_week,
        base_weekly_streams=base_streams,
        is_player=True,
    )
    streams = int(base_streams * float(impact.get("multiplier") or 1.0))
    # Keep true-zero possible for malformed/empty reach, but released tracks get
    # a tiny discoverability floor from organic background if the Core produced one.
    streams = max(0, streams)

    if return_details:
        return {
            "streams": streams,
            "base_streams": max(0, base_streams),
            "playlist_impact": impact,
            "core_reality": {
                "version": core_reality_engine.CORE_REALITY_VERSION,
                "stage": snapshot.stage,
                "stage_score": snapshot.stage_score,
                "reach_profile": snapshot.reach_profile,
                "release_quality": quality_profile.__dict__,
                "stream_funnel": funnel,
                "timing_multiplier": round(timing, 4),
                "luck_multiplier": round(luck, 4),
                "marketing_efficiency": round(marketing_efficiency, 4),
                "catalog_tail": tail_profile,
            },
            "marketing_effect": marketing_effect,
        }
    return streams


async def _apply_weekly_core_hype_decay(artist_id: str, week: int) -> Dict[str, Any]:
    """Cool hype once without changing the durable career stage."""
    artist = await _get_artist(artist_id) if _get_artist else {}
    if not artist:
        return {}
    candidate_profile = core_reality_engine.get_artist_reality_profile(
        artist, context={"current_week": int(week)}
    )
    try:
        persisted_stage = core_reality_engine.ArtistStage(
            str(artist.get("core_reality_stage") or "unknown")
        )
    except Exception:
        persisted_stage = core_reality_engine.ArtistStage.UNKNOWN
    rules_obj = core_reality_engine.get_hype_rules(persisted_stage, artist.get("hype", 0))
    raw = float(rules_obj.current_raw)
    cap = float(rules_obj.stage_cap)
    target = min(raw, cap)
    if target > 0:
        target = round(max(0.0, target * float(rules_obj.decay_rate_per_week)), 2)
    update = {
        "core_reality_stage_score": candidate_profile.get("stage_score"),
        "core_stage_last_candidate": candidate_profile.get("stage"),
        "core_hype_cap": cap,
        "core_hype_last_decay_week": int(week),
        "core_reality_version": core_reality_engine.CORE_REALITY_VERSION,
    }
    if abs(target - raw) >= 0.01:
        update["hype"] = target
    await _db.artists.update_one({"id": artist_id}, {"$set": update})
    return await _get_artist(artist_id) if _get_artist else artist


async def _clamp_hype_to_core_cap(artist_id: str, week: int, *, reason: str = "weekly_core_clamp") -> Dict[str, Any]:
    """Persist one consistency-checked career stage and clamp hype to it."""
    artist = await _get_artist(artist_id) if _get_artist else {}
    if not artist:
        return {}
    profile = core_reality_engine.get_artist_reality_profile(
        artist, context={"current_week": int(week), "total_streams": artist.get("total_streams")}
    )
    progression = core_reality_engine.resolve_stage_progression(artist, profile.get("stage"))
    resolved_stage = core_reality_engine.ArtistStage(progression["stage"])
    rules_obj = core_reality_engine.get_hype_rules(resolved_stage, artist.get("hype", 0))
    raw = float(rules_obj.current_raw)
    cap = float(rules_obj.stage_cap)
    target = min(max(0.0, raw), cap)
    update = {
        "core_reality_stage": resolved_stage.value,
        "core_reality_stage_score": profile.get("stage_score"),
        "core_stage_candidate": progression.get("candidate"),
        "core_stage_candidate_weeks": progression.get("candidate_weeks", 0),
        "core_stage_decline_weeks": progression.get("decline_weeks", 0),
        "core_stage_peak": progression.get("peak_stage"),
        "core_stage_progression_version": progression.get("model_version"),
        "core_stage_last_change_reason": progression.get("reason"),
        "core_stage_last_evaluated_week": int(week),
        "core_hype_cap": cap,
        "core_hype_last_clamp_week": int(week),
        "core_hype_last_clamp_reason": reason,
        "core_reality_version": core_reality_engine.CORE_REALITY_VERSION,
    }
    if resolved_stage == core_reality_engine.ArtistStage.LEGEND:
        update["core_legend_locked"] = True
    if abs(target - raw) >= 0.01:
        update["hype"] = round(target, 2)
    await _db.artists.update_one({"id": artist_id}, {"$set": update})
    return await _get_artist(artist_id) if _get_artist else artist


async def _featured_market_reaches_for_songs(artist_id: str, songs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return market reach maps for confirmed NPC features on release songs.

    Kept local to the game loop because it needs the bound DB, while the actual
    market math lives in market_engine.py.
    """
    if _db is None or not songs:
        return []
    npc_ids = set()
    for song in songs:
        for feat in song.get("featured_artists") or []:
            npc_id = feat.get("npc_id") or feat.get("id")
            if npc_id:
                npc_ids.add(str(npc_id))
    if not npc_ids:
        return []
    docs = await _db.npc_artists.find(
        {"artist_id": artist_id, "id": {"$in": list(npc_ids)}},
        {"_id": 0, "id": 1, "name": 1, "home_market": 1, "country": 1,
         "region": 1, "main_genre": 1, "genre": 1, "market_reach_initial": 1,
         "regional_popularity": 1},
    ).to_list(20)
    out: List[Dict[str, Any]] = []
    for npc in docs:
        out.append(npc.get("market_reach_initial") or npc.get("regional_popularity") or {})
    return out


async def _log_market_events(
    artist_id: str,
    week: int,
    events: List[Dict[str, Any]],
    *,
    top_release_title: Optional[str] = None,
) -> None:
    """Persist compact market events for future Space/Billbowl/Press hooks."""
    if _db is None or not events:
        return
    for ev in events[:2]:
        kind = ev.get("kind") or "market_update"
        market = ev.get("market") or "Global"
        event_key = f"market:{kind}:{market}:{week}"
        exists = await _db.event_logs.find_one(
            {"artist_id": artist_id, "event_key": event_key}, {"_id": 0, "id": 1}
        )
        if exists:
            continue
        if kind == "global_breakout":
            desc = f"Global breakout: {ev.get('streams', 0):,} streams across {ev.get('active_markets', 0)} active markets"
        elif kind == "regional_hit":
            desc = f"Regional hit in {market}: {ev.get('streams', 0):,} weekly streams"
        elif kind == "local_buzz":
            desc = f"Local buzz in {market}: {ev.get('streams', 0):,} weekly streams"
        elif kind == "market_breakthrough":
            desc = f"Market breakthrough in {market}: popularity crossed {ev.get('threshold')}"
        else:
            desc = f"Market movement in {market}"
        await _db.event_logs.insert_one({
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "event_key": event_key,
            "week": int(week),
            "year": int((week - 1) // 52 + 1),
            "kind": kind,
            "title": top_release_title,
            "description": desc[:300],
            "market": market,
            "source_system": "market_foundation_v1_5",
            "hype_impact": 0,
            "created_at": _now_utc() if _now_utc else datetime.utcnow().isoformat(),
            **{k: v for k, v in ev.items() if k not in {"kind", "market"}},
        })


_ADVANCE_WEEK_STAGE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "advance_week_stage",
    default="not_started",
)
_ADVANCE_WEEK_PROGRESS: Dict[str, Dict[str, Any]] = {}
_ADVANCE_WEEK_PROGRESS_TTL_SECONDS = 300.0


def _set_advance_week_stage(stage: str) -> None:
    """Record the current weekly-pipeline stage for deterministic crash logs."""
    _ADVANCE_WEEK_STAGE.set(str(stage or "unknown"))


def _set_advance_week_progress(
    artist_id: str,
    *,
    status: str,
    progress: int,
    stage: str,
    label: str,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Publish truthful process-local progress for the loading experience.

    The weekly POST remains authoritative. This read model is intentionally
    best-effort: a multi-worker deployment may miss an in-memory update, and
    the frontend falls back to elapsed time instead of inventing progress.
    """
    now = time.monotonic()
    for key, payload in list(_ADVANCE_WEEK_PROGRESS.items()):
        if now - float(payload.get("updated_monotonic") or now) > _ADVANCE_WEEK_PROGRESS_TTL_SECONDS:
            _ADVANCE_WEEK_PROGRESS.pop(key, None)
    previous = _ADVANCE_WEEK_PROGRESS.get(str(artist_id)) or {}
    started_monotonic = float(previous.get("started_monotonic") or now)
    _ADVANCE_WEEK_PROGRESS[str(artist_id)] = {
        "artist_id": str(artist_id),
        "status": str(status),
        "progress": max(0, min(100, int(progress))),
        "stage": str(stage or "unknown"),
        "label": str(label or "Processando semana"),
        "elapsed_seconds": round(max(0.0, now - started_monotonic), 1),
        "started_monotonic": started_monotonic,
        "updated_monotonic": now,
        **dict(extra or {}),
    }


@router.get("/game/advance-week-progress/{artist_id}")
async def advance_week_progress(artist_id: str):
    payload = dict(_ADVANCE_WEEK_PROGRESS.get(str(artist_id)) or {})
    if not payload:
        return {
            "artist_id": str(artist_id),
            "status": "idle",
            "progress": 0,
            "stage": "idle",
            "label": "Pronto para avançar",
            "elapsed_seconds": 0.0,
        }
    now = time.monotonic()
    payload["elapsed_seconds"] = round(
        max(0.0, now - float(payload.get("started_monotonic") or now)), 1
    )
    payload.pop("started_monotonic", None)
    payload.pop("updated_monotonic", None)
    return payload


@router.post("/game/advance-week/{artist_id}")
async def advance_week(artist_id: str):
    """Execute one game week and log the exact pipeline stage on unexpected failure."""
    stage_token = _ADVANCE_WEEK_STAGE.set("bootstrap")
    _ADVANCE_WEEK_PROGRESS.pop(str(artist_id), None)
    _set_advance_week_progress(
        artist_id, status="running", progress=1, stage="bootstrap",
        label="Preparando a simulação semanal",
    )
    try:
        result = await _advance_week_impl(artist_id)
        _set_advance_week_progress(
            artist_id, status="completed", progress=100, stage="completed",
            label="Resumo semanal pronto",
            extra={"week": result.get("week"), "performance": result.get("performance") or {}},
        )
        return result
    except HTTPException as exc:
        _set_advance_week_progress(
            artist_id, status="failed", progress=100, stage=_ADVANCE_WEEK_STAGE.get(),
            label="Não foi possível concluir a semana",
            extra={"status_code": getattr(exc, "status_code", 500)},
        )
        if int(getattr(exc, "status_code", 500) or 500) >= 500:
            logger.exception(
                "advance_week HTTP failure artist_id=%s stage=%s status=%s",
                artist_id,
                _ADVANCE_WEEK_STAGE.get(),
                getattr(exc, "status_code", "unknown"),
            )
        raise
    except Exception:
        _set_advance_week_progress(
            artist_id, status="failed", progress=100, stage=_ADVANCE_WEEK_STAGE.get(),
            label="Não foi possível concluir a semana",
        )
        logger.exception(
            "advance_week unexpected failure artist_id=%s stage=%s",
            artist_id,
            _ADVANCE_WEEK_STAGE.get(),
        )
        raise
    finally:
        _ADVANCE_WEEK_STAGE.reset(stage_token)


async def _advance_week_impl(artist_id: str):
    _require_bound()
    timer = StageTimer()
    artist, state = await asyncio.gather(
        _get_artist(artist_id),
        _get_game_state(artist_id),
    )
    if not artist or not state:
        raise HTTPException(404, "Artist not found")
    timer.mark("state_load")
    _set_advance_week_progress(
        artist_id, status="running", progress=5, stage="state_load",
        label="Carregando carreira e calendário",
    )

    current_week = int(state["week"])
    new_week = current_week + 1
    # D5.5F1 temporal contract:
    # processing_week is the period that just elapsed; result_week is the week
    # opened after the simulation. A release can be one week old on the result
    # screen while still having completed performance-period index zero.
    processing_week = current_week
    result_week = new_week
    _set_advance_week_stage("core_hype_decay")

    # Core Reality V2.1B — cool old hype before this week's simulation.
    # New events later in this same advance-week can still add capped buzz.
    artist = await _apply_weekly_core_hype_decay(artist_id, current_week) or artist
    timer.mark("core_hype_decay")
    _set_advance_week_progress(
        artist_id, status="running", progress=10, stage="core_hype_decay",
        label="Atualizando momento e progressão",
    )

    # 1) Activate scheduled releases — temporal contract keeps future projects
    # closed until result_week and only recovers projects already due.
    # 1) Recover/activate releases that were already due at the start of the
    # period. Future scheduled releases are activated only when result_week
    # opens, and receive their first performance result on the following tick.
    _set_advance_week_stage("scheduled_release_activation_due")
    scheduled_due = await _db.releases.find(
        {"artist_id": artist_id, "status": "scheduled", "release_week": {"$lte": processing_week}},
        {"_id": 0},
    ).to_list(50)
    await _db.releases.update_many(
        {"artist_id": artist_id, "status": "scheduled", "release_week": {"$lte": processing_week}},
        {"$set": {"status": "released", "activated_week": processing_week}},
    )
    for rel_due in scheduled_due:
        rel_due["status"] = "released"
        track_ids = [t.get("song_id") for t in (rel_due.get("tracks") or []) if t.get("song_id")]
        if track_ids:
            await _db.songs.update_many({"id": {"$in": track_ids}}, {"$set": {"stage": "released"}})
        try:
            await space_module.log_player_release_event_once(
                _db, artist_id=artist_id, release=rel_due, week=processing_week,
                source="scheduled_release_activation_recovery",
            )
        except Exception as e:
            logger.warning(f"space scheduled release event failed: {e}")
    timer.mark("scheduled_release_activation")
    _set_advance_week_progress(
        artist_id, status="running", progress=14, stage="release_activation",
        label="Abrindo lançamentos programados",
    )

    # 2) Process the catalog that was publicly available during processing_week.
    _set_advance_week_stage("released_catalog_load")
    releases = await _db.releases.find(
        {"artist_id": artist_id, "status": "released", "release_week": {"$lte": processing_week}},
        {"_id": 0},
    ).to_list(500)

    # F3 performance contract: hydrate the complete player-song catalog and all
    # confirmed feature reach maps once. Albums/EPs must not re-query MongoDB for
    # every project, otherwise deeper per-track truth would undo the F2 gains.
    catalog_song_ids = sorted({
        str(track.get("song_id"))
        for release in releases
        for track in (release.get("tracks") or [])
        if track.get("song_id")
    })
    catalog_songs = (
        await _db.songs.find({"id": {"$in": catalog_song_ids}}, {"_id": 0}).to_list(max(50, len(catalog_song_ids)))
        if catalog_song_ids
        else []
    )
    catalog_songs_by_id = {str(song.get("id")): song for song in catalog_songs if song.get("id")}
    catalog_feature_ids = sorted({
        str(feat.get("npc_id") or feat.get("id"))
        for song in catalog_songs
        for feat in (song.get("featured_artists") or [])
        if feat.get("npc_id") or feat.get("id")
    })
    feature_docs = (
        await _db.npc_artists.find(
            {"artist_id": artist_id, "id": {"$in": catalog_feature_ids}},
            {"_id": 0, "id": 1, "market_reach_initial": 1, "regional_popularity": 1},
        ).to_list(max(20, len(catalog_feature_ids)))
        if catalog_feature_ids
        else []
    )
    feature_reach_by_id = {
        str(npc.get("id")): (npc.get("market_reach_initial") or npc.get("regional_popularity") or {})
        for npc in feature_docs
        if npc.get("id")
    }
    timer.mark("released_catalog_hydration")
    total_weekly_streams = 0
    total_revenue = 0.0
    streaming_revenue_breakdown: List[Dict[str, Any]] = []
    streams_by_market_total: Dict[str, float] = {m: 0.0 for m in REGIONS}
    market_targets_this_week = set()
    previous_regional_popularity = market_engine.clean_market_map(artist.get("regional_popularity") or {})
    hits, flops = [], []
    fresh_release_this_week = False
    best_release_quality = 0.0
    audience_contributions: List[Dict[str, Any]] = []
    project_runtime_records: List[Dict[str, Any]] = []
    for r in releases:
        release_debug_id = str(r.get("id") or r.get("title") or "unknown")
        _set_advance_week_stage(f"release:{release_debug_id}:prepare")
        release_week = int(r.get("release_week") if r.get("release_week") is not None else processing_week)
        performance_period_index = max(0, processing_week - release_week)
        age_weeks_at_result = max(0, result_week - release_week)
        weeks_since = performance_period_index
        # D5.5F1.1: releases older than 20 weeks remain in the canonical
        # streaming pipeline in bounded evergreen-catalog mode. Weak songs may
        # cool close to zero; strong catalogs can retain or regain consumption.
        # Load songs of this release once (for feature/replay truth).
        track_song_ids = [str(t["song_id"]) for t in r.get("tracks", []) if t.get("song_id")]
        rel_songs: List[Dict[str, Any]] = [
            catalog_songs_by_id[song_id]
            for song_id in track_song_ids
            if song_id in catalog_songs_by_id
        ]
        _set_advance_week_stage(f"release:{release_debug_id}:stream_calculation")
        stream_calc = calc_streams(r, artist, weeks_since, release_songs=rel_songs, return_details=True)
        weekly = int(stream_calc.get("streams") or 0)
        playlist_impact = stream_calc.get("playlist_impact") or {}
        marketing_effect = stream_calc.get("marketing_effect") or {}
        catalog_tail = ((stream_calc.get("core_reality") or {}).get("catalog_tail") or {})
        marketing_market_multipliers = release_marketing.market_weight_multipliers(marketing_effect)
        featured_market_reaches = [
            feature_reach_by_id[str(feat.get("npc_id") or feat.get("id"))]
            for song in rel_songs
            for feat in (song.get("featured_artists") or [])
            if str(feat.get("npc_id") or feat.get("id")) in feature_reach_by_id
        ]
        # Market Foundation V1.5: streams are now distributed by market using
        # artist regional popularity, home market context, release marketing
        # targets, genre affinity and confirmed feat market reach. Global is the
        # aggregate of these markets, not an invented standalone region.
        _set_advance_week_stage(f"release:{release_debug_id}:market_distribution")
        rel_streams_by_market = market_engine.distribute_player_release_streams(
            r,
            artist,
            weekly,
            marketing_regions=(marketing_effect.get("active_markets") or None),
            marketing_market_multipliers=marketing_market_multipliers,
            featured_market_reaches=featured_market_reaches,
        )
        # D5.5E runtime closure: materialize the canonical market split before
        # any revenue report consumes it. This does not recalculate or mutate
        # streams; it only normalizes the already-computed distribution.
        reg_share = {reg: int(rel_streams_by_market.get(reg, 0) or 0) for reg in REGIONS}
        track_candidates = project_track_truth.build_release_track_candidates(
            r,
            rel_songs,
            weekly_streams=weekly,
            market_weekly_streams=reg_share,
            processing_week=processing_week,
        )
        market_targets_this_week.update(marketing_effect.get("active_markets") or [])
        _set_advance_week_stage(f"release:{release_debug_id}:streaming_revenue")
        rev_net, _gross = streamify_world_v1.compute_streaming_revenue(rel_streams_by_market)
        revenue = round(rev_net, 2)
        total_weekly_streams += weekly
        total_revenue += revenue
        if revenue > 0:
            _set_advance_week_stage(f"release:{release_debug_id}:streaming_revenue_report")
            streaming_revenue_breakdown.append({
                "release_id": r.get("id"),
                "title": r.get("title"),
                "weekly_streams": int(weekly),
                "revenue": round(float(revenue), 2),
                "market_weekly_streams": reg_share,
            })
        for m, s in rel_streams_by_market.items():
            streams_by_market_total[m] = streams_by_market_total.get(m, 0.0) + float(s or 0)
        is_first_release_period = release_week == processing_week
        if is_first_release_period:
            fresh_release_this_week = True
        rq = float(r.get("avg_quality") or r.get("quality") or 50)
        if rq > best_release_quality:
            best_release_quality = rq
        audience_contributions.append({
            "release_id": r.get("id"),
            "release_type": r.get("release_type") or "single",
            "track_count": len(r.get("tracks") or []),
            "weekly_streams": int(weekly),
            "quality": rq,
            "replay_value": _release_replay_multiplier(r, rel_songs),
            "is_first_release_period": bool(is_first_release_period),
            "performance_period_index": int(performance_period_index),
            "age_weeks_at_result": int(age_weeks_at_result),
            "marketing_paid_reach": int(marketing_effect.get("paid_reach") or 0),
            "playlist_bonus_streams": int(playlist_impact.get("bonus_streams") or 0),
            "catalog_stream_mode": catalog_tail.get("mode") or "active_cycle",
            "catalog_evergreen_score": float(catalog_tail.get("evergreen_score") or 0.0),
        })

        # Platform/region distribution
        platforms = r.get("platforms") or PLATFORMS
        if not platforms:
            platforms = PLATFORMS
        plat_share = {p: 0 for p in PLATFORMS}
        for p in platforms:
            plat_share[p] = int(weekly * (1.0 / len(platforms)))
        # Keep legacy `region_breakdown` alive for existing UI, but feed it from
        # the new market-aware split. Also write explicit market_* fields for
        # upcoming Streamify/Billbowl regional dashboards.
        _set_advance_week_stage(f"release:{release_debug_id}:release_persistence")

        new_total = r.get("total_streams", 0) + weekly
        new_plats = {p: r.get("platform_breakdown", {}).get(p, 0) + plat_share[p] for p in PLATFORMS}
        new_regs = {reg: r.get("region_breakdown", {}).get(reg, 0) + reg_share[reg] for reg in REGIONS}
        new_market_totals = market_engine.merge_market_totals(r.get("market_total_streams") or r.get("region_breakdown") or {}, reg_share)
        release_top_markets = market_engine.top_markets(reg_share, limit=5)
        marketing_report = release_marketing.campaign_result_report(
            effect=marketing_effect,
            reach_profile=((stream_calc.get("core_reality") or {}).get("reach_profile") or {}),
            weekly_streams=weekly,
            streams_by_market=reg_share,
            current_week=result_week,
        )
        next_marketing_saturation = release_marketing.decayed_saturation(
            r.get("marketing_saturation_by_market") or {},
            active_markets=marketing_effect.get("active_markets") or [],
        )
        release_set = {
            "weekly_streams": weekly,
            "total_streams": new_total,
            "revenue": round(r.get("revenue", 0) + revenue, 2),
            "platform_breakdown": new_plats,
            "region_breakdown": new_regs,
            "market_weekly_streams": reg_share,
            "market_total_streams": new_market_totals,
            "primary_market": release_top_markets[0]["market"] if release_top_markets else None,
            "top_markets": release_top_markets,
            "global_streams": new_total,
            "weeks_charted": int(r.get("weeks_charted", 0) or 0)
            if int(r.get("last_processed_period_week") or -1) == int(processing_week)
            else int(r.get("weeks_charted", 0) or 0) + 1,
            "playlist_impact_week": result_week,
            "last_processed_period_week": processing_week,
            "last_result_week": result_week,
            "performance_period_index": int(performance_period_index),
            "age_weeks_at_result": int(age_weeks_at_result),
            "catalog_stream_mode": catalog_tail.get("mode") or "active_cycle",
            "catalog_tail_version": catalog_tail.get("version") or CATALOG_TAIL_VERSION,
            "catalog_evergreen_score": float(catalog_tail.get("evergreen_score") or 0.0),
            "catalog_tail_timing_multiplier": float(catalog_tail.get("timing_multiplier") or 0.0),
            "catalog_tail_reactivated": bool(catalog_tail.get("reactivated")),
            "playlist_impact_multiplier": playlist_impact.get("multiplier", 1.0),
            "playlist_impact_streams": int(playlist_impact.get("bonus_streams") or 0),
            "playlist_impact_breakdown": playlist_impact.get("placements") or [],
            "active_playlist_count": int(playlist_impact.get("active_playlist_count") or 0),
            "active_playlist_placements": streamify_playlist_impact.prune_active_placements(r, current_week=new_week),
            "core_stream_model_version": (stream_calc.get("core_reality") or {}).get("version"),
            "core_stream_stage": (stream_calc.get("core_reality") or {}).get("stage"),
            "core_stream_reach": ((stream_calc.get("core_reality") or {}).get("reach_profile") or {}).get("total_potential_reach"),
            "core_stream_reach_sources": ((stream_calc.get("core_reality") or {}).get("reach_profile") or {}).get("reach_sources_active"),
            "core_stream_conversion": ((stream_calc.get("core_reality") or {}).get("release_quality") or {}).get("conversion_rate"),
            "core_stream_retention": ((stream_calc.get("core_reality") or {}).get("release_quality") or {}).get("retention_rate"),
            "core_stream_expected_range": ((stream_calc.get("core_reality") or {}).get("stream_funnel") or {}),
            "marketing_active_campaign_ids": marketing_effect.get("active_campaign_ids") or [],
            "marketing_paid_reach_week": int(marketing_effect.get("paid_reach") or 0),
            "marketing_saturation_by_market": next_marketing_saturation,
        }
        # Preserve the last meaningful campaign report after a campaign ends.
        # An inactive week must not erase the player's most recent ROI result.
        if int(marketing_effect.get("paid_reach") or 0) > 0:
            release_set["marketing_last_report"] = marketing_report
        project_runtime_records.append({
            "release": dict(r),
            "track_candidates": track_candidates,
            "marketing_effect": dict(marketing_effect),
            "playlist_impact": dict(playlist_impact),
            "catalog_tail": dict(catalog_tail),
            "reach_profile": dict(((stream_calc.get("core_reality") or {}).get("reach_profile") or {})),
            "performance_period_index": int(performance_period_index),
            "age_weeks_at_result": int(age_weeks_at_result),
            "weeks_since": int(weeks_since),
            "preliminary_weekly_streams": int(weekly),
            "preliminary_market_weekly_streams": dict(reg_share),
            "preliminary_marketing_report": dict(marketing_report),
            "next_marketing_saturation": dict(next_marketing_saturation),
            "release_set": dict(release_set),
        })

    # F3 project truth: reconcile all project proposals into one canonical
    # result per song before the Listener Agent, Market Engine or ledger sees
    # the week. Prior singles included on EPs/albums therefore remain the same
    # songs instead of manufacturing duplicate streams, listeners or revenue.
    catalog_truth = project_track_truth.reconcile_project_catalog(project_runtime_records)
    total_weekly_streams = int(catalog_truth.get("total_weekly_streams") or 0)
    streams_by_market_total = {
        market: float(value or 0)
        for market, value in (catalog_truth.get("market_weekly_streams") or {}).items()
    }
    total_revenue = 0.0
    streaming_revenue_breakdown = []
    audience_contributions = []
    hits, flops = [], []
    song_weekly_revenue: Dict[str, float] = {}

    for song_id, song_result in (catalog_truth.get("songs") or {}).items():
        song_market_weekly = dict(song_result.get("market_weekly_streams") or {})
        song_revenue, _song_gross = streamify_world_v1.compute_streaming_revenue(song_market_weekly)
        song_weekly_revenue[str(song_id)] = round(float(song_revenue), 2)
        total_revenue += float(song_revenue)
        streaming_revenue_breakdown.append({
            "song_id": str(song_id),
            "title": song_result.get("title"),
            "primary_release_id": song_result.get("primary_release_id"),
            "linked_release_ids": song_result.get("linked_release_ids") or [],
            "weekly_streams": int(song_result.get("weekly_streams") or 0),
            "revenue": round(float(song_revenue), 2),
            "market_weekly_streams": song_market_weekly,
            "overlap_suppressed_streams": int(song_result.get("overlap_suppressed_streams") or 0),
        })
        audience_contributions.append({
            "release_id": song_result.get("primary_release_id"),
            "song_id": str(song_id),
            "release_type": "song",
            "track_count": 1,
            "weekly_streams": int(song_result.get("weekly_streams") or 0),
            "quality": float(song_result.get("quality_score") or 50.0),
            "replay_value": float(song_result.get("replay_value") or 1.0),
            "is_first_release_period": any(
                int(record.get("performance_period_index") or 0) == 0
                and str(song_id) in {
                    str(candidate.get("song_id") or "")
                    for candidate in (record.get("track_candidates") or [])
                }
                for record in project_runtime_records
            ),
            "performance_period_index": min(
                [
                    int(record.get("performance_period_index") or 0)
                    for record in project_runtime_records
                    if str(song_id) in {
                        str(candidate.get("song_id") or "")
                        for candidate in (record.get("track_candidates") or [])
                    }
                ] or [0]
            ),
            "marketing_paid_reach": 0,
            "playlist_bonus_streams": 0,
            "catalog_stream_mode": "canonical_song",
            "catalog_evergreen_score": 0.0,
        })

    total_revenue = round(total_revenue, 2)

    # Persist canonical song counters first. Retry safety comes from the stored
    # result week: rerunning the same completed period rewrites the weekly value
    # but does not add lifetime streams/revenue twice. Production uses one bulk
    # round-trip; tests can take the dependency-free sequential fallback.
    song_update_specs: List[tuple[Dict[str, Any], Dict[str, Any]]] = []
    for song_id, song_result in (catalog_truth.get("songs") or {}).items():
        already_processed = int(song_result.get("last_stream_week") or -1) == int(result_week)
        weekly_song_streams = int(song_result.get("weekly_streams") or 0)
        existing_total = int(song_result.get("existing_total_streams") or 0)
        existing_revenue = float(song_result.get("existing_revenue") or 0.0)
        existing_market_totals = dict(song_result.get("existing_market_totals") or {})
        next_song_total = existing_total if already_processed else existing_total + weekly_song_streams
        next_song_revenue = existing_revenue if already_processed else existing_revenue + float(song_weekly_revenue.get(str(song_id), 0.0))
        next_song_markets = existing_market_totals if already_processed else market_engine.merge_market_totals(
            existing_market_totals,
            song_result.get("market_weekly_streams") or {},
        )
        song_result["new_total_streams"] = int(next_song_total)
        song_result["new_total_revenue"] = round(float(next_song_revenue), 2)
        song_result["new_market_total_streams"] = dict(next_song_markets)
        update_doc: Dict[str, Any] = {
            "$set": {
                "weekly_streams": weekly_song_streams,
                "total_streams": int(next_song_total),
                "weekly_revenue": round(float(song_weekly_revenue.get(str(song_id), 0.0)), 2),
                "revenue": round(float(next_song_revenue), 2),
                "market_weekly_streams": dict(song_result.get("market_weekly_streams") or {}),
                "market_total_streams": dict(next_song_markets),
                "canonical_primary_release_id": song_result.get("primary_release_id"),
                "linked_release_ids": song_result.get("linked_release_ids") or [],
                "overlap_suppressed_streams": int(song_result.get("overlap_suppressed_streams") or 0),
                "skip_rate_estimate": float(song_result.get("skip_rate_estimate") or 0.0),
                "completion_rate_estimate": float(song_result.get("completion_rate_estimate") or 0.0),
                "last_stream_week": int(result_week),
                "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
            },
        }
        if not already_processed:
            update_doc["$push"] = {
                "stream_history": {
                    "$each": [{
                        "week": int(result_week),
                        "weekly_streams": weekly_song_streams,
                        "weekly_revenue": round(float(song_weekly_revenue.get(str(song_id), 0.0)), 2),
                        "primary_release_id": song_result.get("primary_release_id"),
                        "overlap_suppressed_streams": int(song_result.get("overlap_suppressed_streams") or 0),
                    }],
                    "$slice": -104,
                }
            }
        song_update_specs.append(({"id": str(song_id)}, update_doc))

    song_write_mode = await _apply_update_batch(_db.songs, song_update_specs)

    # Rewrite each project from canonical song truth. Project totals may overlap
    # when the same song belongs to a prior single and a later album, but artist
    # totals, audience and money above remain deduplicated by song.
    runtime_by_release = {
        str((record.get("release") or {}).get("id") or ""): record
        for record in project_runtime_records
    }
    release_update_specs: List[tuple[Dict[str, Any], Dict[str, Any]]] = []
    for release_id, project_result in (catalog_truth.get("projects") or {}).items():
        record = runtime_by_release.get(str(release_id)) or {}
        release_doc = dict(record.get("release") or {})
        final_weekly = int(project_result.get("weekly_streams") or 0)
        final_markets = {reg: int((project_result.get("market_weekly_streams") or {}).get(reg, 0) or 0) for reg in REGIONS}
        already_processed = int(release_doc.get("last_processed_period_week") or -1) == int(processing_week)
        final_total = int(release_doc.get("total_streams") or 0) if already_processed else int(release_doc.get("total_streams") or 0) + final_weekly
        final_market_totals = (
            dict(release_doc.get("market_total_streams") or release_doc.get("region_breakdown") or {})
            if already_processed
            else market_engine.merge_market_totals(
                release_doc.get("market_total_streams") or release_doc.get("region_breakdown") or {},
                final_markets,
            )
        )
        final_regions = dict(final_market_totals)
        platforms = release_doc.get("platforms") or PLATFORMS
        platforms = list(platforms or PLATFORMS)
        platform_weekly_values = project_track_truth.allocate_exact(final_weekly, [1.0 for _ in platforms])
        platform_weekly = {platform: platform_weekly_values[index] for index, platform in enumerate(platforms)}
        final_platforms = dict(release_doc.get("platform_breakdown") or {})
        if not already_processed:
            for platform, value in platform_weekly.items():
                final_platforms[platform] = int(final_platforms.get(platform, 0) or 0) + int(value)
        attributed_song_ids = set(project_result.get("attributed_song_ids") or [])
        attributed_revenue = round(sum(song_weekly_revenue.get(str(song_id), 0.0) for song_id in attributed_song_ids), 2)
        final_revenue = float(release_doc.get("revenue") or 0.0) if already_processed else float(release_doc.get("revenue") or 0.0) + attributed_revenue
        final_tracks = []
        for track in project_result.get("tracks") or []:
            track_row = dict(track)
            song_result = (catalog_truth.get("songs") or {}).get(str(track_row.get("song_id") or ""), {})
            track_row["total_streams"] = int(song_result.get("new_total_streams") or track_row.get("total_streams") or 0)
            track_row["market_total_streams"] = dict(song_result.get("new_market_total_streams") or {})
            track_row["revenue"] = round(float(song_result.get("new_total_revenue") or 0.0), 2)
            final_tracks.append(track_row)
        final_top_markets = market_engine.top_markets(final_markets, limit=5)
        final_marketing_report = release_marketing.campaign_result_report(
            effect=record.get("marketing_effect") or {},
            reach_profile=record.get("reach_profile") or {},
            weekly_streams=final_weekly,
            streams_by_market=final_markets,
            current_week=result_week,
        )
        release_update = {
            **dict(record.get("release_set") or {}),
            "weekly_streams": final_weekly,
            "total_streams": final_total,
            "revenue": round(final_revenue, 2),
            "weekly_revenue_attributed": attributed_revenue,
            "platform_breakdown": final_platforms,
            "platform_weekly_streams": platform_weekly,
            "region_breakdown": final_regions,
            "market_weekly_streams": final_markets,
            "market_total_streams": final_market_totals,
            "primary_market": final_top_markets[0]["market"] if final_top_markets else None,
            "top_markets": final_top_markets,
            "global_streams": final_total,
            "tracks": final_tracks,
            "track_count": len(final_tracks),
            "lead_track_id": next((track.get("song_id") for track in final_tracks if track.get("is_lead")), None),
            "focus_track_ids": [track.get("song_id") for track in final_tracks if track.get("is_focus")],
            "track_weekly_streams_total": sum(int(track.get("project_attributed_weekly_streams") or 0) for track in final_tracks),
            "track_truth_reconciles": sum(int(track.get("project_attributed_weekly_streams") or 0) for track in final_tracks) == final_weekly,
            "catalog_reference_weekly_streams": int(project_result.get("catalog_reference_weekly_streams") or 0),
            "project_overlap_reference_streams": int(project_result.get("project_overlap_reference_streams") or 0),
            "catalog_overlap_suppressed_streams": int(catalog_truth.get("overlap_suppressed_streams") or 0),
            "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
            "last_processed_period_week": int(processing_week),
            "last_result_week": int(result_week),
        }
        if int((record.get("marketing_effect") or {}).get("paid_reach") or 0) > 0:
            release_update["marketing_last_report"] = final_marketing_report
        release_update_specs.append(({"id": str(release_id)}, {"$set": release_update}))

        for campaign_id in (record.get("marketing_effect") or {}).get("active_campaign_ids") or []:
            campaign_row = next(
                (row for row in (release_doc.get("campaigns") or []) if str(row.get("id")) == str(campaign_id)),
                {},
            )
            attribution_denominator = max(1, len((record.get("marketing_effect") or {}).get("active_campaign_ids") or []))
            attributed_streams = int(final_marketing_report.get("attributed_streams") or 0) // attribution_denominator
            attributed_listeners = int(final_marketing_report.get("estimated_new_listeners") or 0) // attribution_denominator
            await _db.marketing_campaigns.update_one(
                {"id": campaign_id, "last_reported_week": {"$ne": result_week}},
                {
                    "$inc": {
                        "attributed_streams": attributed_streams,
                        "attributed_listeners": attributed_listeners,
                    },
                    "$push": {"weekly_reports": final_marketing_report},
                    "$set": {
                        "last_reported_week": result_week,
                        "last_outcome": final_marketing_report.get("outcome"),
                        "status": "completed" if processing_week >= int(campaign_row.get("end_week") or processing_week) else "active",
                    },
                },
            )

        if final_weekly > 50_000:
            hits.append(str(release_doc.get("title") or release_id))
        if int(record.get("weeks_since") or 0) >= 2 and final_weekly < 1_000:
            flops.append(str(release_doc.get("title") or release_id))

    release_write_mode = await _apply_update_batch(_db.releases, release_update_specs)
    timer.mark("catalog_streaming")
    _set_advance_week_progress(
        artist_id, status="running", progress=38, stage="catalog_streaming",
        label="Calculando streams, playlists e mercados",
    )

    # 3) Streaming royalties through the central economy authority.
    # The idempotency key keeps retries from paying the same week twice.
    if total_revenue > 0:
        await economy_service.apply_transaction(
            artist_id,
            new_week,
            "income",
            total_revenue,
            "Royalties de streaming",
            category="streaming_revenue",
            idempotency_key=f"streaming-revenue:{artist_id}:{new_week}",
            domain="streaming",
            action="weekly_royalties",
            metadata={
                "source_system": "game_loop",
                "release_breakdown": streaming_revenue_breakdown,
                "total_weekly_streams": int(total_weekly_streams),
            },
        )

    # 4) Audience authority — Listener Agent owns global monthly listeners,
    # replay/unique estimates, four-week cohorts and fan conversion. Marketing,
    # playlists and markets provide reach/streams but never create a parallel
    # monthly-listener total.
    listener_update = streamify_world_v1.apply_listener_realism(
        artist,
        weekly_streams=total_weekly_streams,
        has_release_this_week=fresh_release_this_week,
        quality_hint={"avg_quality": best_release_quality or artist.get("avg_quality", 50)},
        hype=float(artist.get("hype", 0)),
        replay_value=1.0,
        followers=int(artist.get("fans") or 0),
        is_player=True,
        week=result_week,
        release_contributions=audience_contributions,
    )
    listeners = int(listener_update["current_monthly_listeners"] or 0)
    requested_fans_growth = max(0, int(listener_update.get("new_fans") or 0))
    fan_cap = max(0, int(listener_update.get("global_listener_cap") or 8_000_000_000))
    previous_fans = max(0, int(artist.get("fans") or 0))
    new_fans = min(fan_cap, previous_fans + requested_fans_growth)
    fans_growth = max(0, new_fans - previous_fans)
    fame_growth = int(total_weekly_streams / 25000)
    new_total_streams = int(artist.get("total_streams") or 0) + total_weekly_streams

    # Market Engine distributes the one canonical global audience. Its regional
    # map must reconcile exactly with Listener Agent current_monthly_listeners.
    market_update = market_engine.apply_market_performance(
        artist,
        streams_by_market_total,
        marketing_regions=market_targets_this_week,
        home_market=artist.get("home_market") or "USA",
        canonical_monthly_listeners=listeners,
    )
    market_events = market_engine.breakthrough_events(
        previous_regional_popularity,
        market_update["regional_popularity"],
        streams_by_market_total,
        total_weekly_streams=total_weekly_streams,
    )

    await _db.artists.update_one(
        {"id": artist_id},
        {"$set": {
            "fans": new_fans,
            "monthly_listeners": listeners,
            "current_monthly_listeners": listeners,
            "earned_loyal_listeners": listener_update.get("earned_loyal_listeners", 0),
            "loyal_monthly_listeners": listener_update["loyal_monthly_listeners"],
            "temporary_release_audience": listener_update["temporary_release_audience"],
            "listener_momentum": listener_update["listener_momentum"],
            "listener_cohorts_4w": listener_update.get("listener_cohorts_4w", []),
            "historical_unique_listeners": listener_update.get("historical_unique_listeners", 0),
            "weekly_unique_listeners": listener_update.get("weekly_unique_listeners", 0),
            "new_weekly_listeners": listener_update.get("new_weekly_listeners", 0),
            "returning_weekly_listeners": listener_update.get("returning_weekly_listeners", 0),
            "reactivated_weekly_listeners": listener_update.get("reactivated_weekly_listeners", 0),
            "repeat_streams": listener_update.get("repeat_streams", 0),
            "listener_agent_version": listener_update.get("listener_agent_version"),
            "listener_agent_decision": listener_update.get("listener_agent_decision"),
            "listener_agent_metrics": listener_update.get("listener_agent_metrics"),
            "listener_agent_warnings": listener_update.get("listener_agent_warnings", []),
            "regional_popularity": market_update["regional_popularity"],
            "regional_popularity_delta": market_update["regional_popularity_delta"],
            "regional_listeners": market_update["regional_listeners"],
            "regional_weekly_streams": market_update["regional_weekly_streams"],
            "primary_market": market_update.get("primary_market"),
            "market_profile_updated_week": int(result_week),
            "weekly_streams": int(total_weekly_streams),
            "streams_this_week": int(total_weekly_streams),
            "total_streams": new_total_streams,
            "catalog_overlap_suppressed_streams": int(catalog_truth.get("overlap_suppressed_streams") or 0),
            "canonical_song_count_this_week": int(catalog_truth.get("song_count") or 0),
            "project_track_truth_version": project_track_truth.PROJECT_TRACK_TRUTH_VERSION,
            "project_track_song_write_mode": song_write_mode,
            "project_track_release_write_mode": release_write_mode,
            "fame": min(100, float(artist.get("fame") or 0) + fame_growth),
        }},
    )
    signal_title = hits[0] if hits else (releases[0]["title"] if releases else None)
    await _log_market_events(
        artist_id, new_week, market_events,
        top_release_title=signal_title,
    )
    try:
        await space_module.log_listener_signal_events(
            _db,
            artist_id=artist_id,
            week=new_week,
            previous_listeners=int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners") or 0),
            current_listeners=int(listeners or 0),
            previous_momentum=float(artist.get("listener_momentum") or 0),
            current_momentum=float(listener_update.get("listener_momentum") or 0),
            title=signal_title,
        )
    except Exception as e:
        logger.warning(f"space listener signal logging failed: {e}")

    timer.mark("economy_audience_markets")
    _set_advance_week_progress(
        artist_id, status="running", progress=50, stage="economy_audience",
        label="Fechando royalties, ouvintes e fãs",
    )

    # Open releases scheduled for result_week only after processing_week has
    # closed. They are now visible to the player, but their first streams and
    # listeners will be calculated when result_week itself is advanced.
    _set_advance_week_stage("scheduled_release_opening")
    opening_releases = await _db.releases.find(
        {"artist_id": artist_id, "status": "scheduled", "release_week": {"$lte": result_week}},
        {"_id": 0},
    ).to_list(50)
    if opening_releases:
        opening_ids = [row.get("id") for row in opening_releases if row.get("id")]
        await _db.releases.update_many(
            {"id": {"$in": opening_ids}},
            {"$set": {"status": "released", "activated_week": result_week}},
        )
        opening_song_ids = [
            track.get("song_id")
            for row in opening_releases
            for track in (row.get("tracks") or [])
            if track.get("song_id")
        ]
        if opening_song_ids:
            await _db.songs.update_many(
                {"id": {"$in": opening_song_ids}},
                {"$set": {"stage": "released"}},
            )
        for opening in opening_releases:
            opening["status"] = "released"
            try:
                await space_module.log_player_release_event_once(
                    _db, artist_id=artist_id, release=opening, week=result_week,
                    source="scheduled_release_opening",
                )
            except Exception as e:
                logger.warning(f"space scheduled opening event failed: {e}")

    timer.mark("scheduled_release_opening")
    _set_advance_week_progress(
        artist_id, status="running", progress=54, stage="scheduled_opening",
        label="Atualizando o calendário de lançamentos",
    )

    # 5) WORLD ENGINE PART 2 — weekly simulation: NPC annual plans,
    # releases, hype/trend, player participation, event log. The player's
    # `chart_top10` flag is approximated from hits (avoids running
    # update_charts twice; charts are rebuilt below after NPC drops).
    player_top10 = bool(hits)
    await world_engine_sim.simulate_week(
        _db, artist_id, current_week, new_week,
        player_weekly_streams=total_weekly_streams,
        player_hits=hits, player_flops=flops,
        player_chart_top10=player_top10,
    )
    timer.mark("world_engine")
    _set_advance_week_progress(
        artist_id, status="running", progress=64, stage="world_engine",
        label="Simulando artistas, mercado e mundo musical",
    )

    # 6) Feats — drive pending negotiations and materialize accepted
    # NPC-owned collaboration projects BEFORE charts are rebuilt, so a collab
    # released this week can appear on Streamify/charts immediately.
    await feat_system.process_pending_negotiations(_db, artist_id, new_week)
    await feat_system.generate_incoming_feat_invites(_db, artist_id, new_week)
    await feat_system.process_accepted_npc_feat_projects(_db, artist_id, new_week)
    timer.mark("features_and_collaborations")

    # 6.1) Charts are now canonical in Billbowl V2.
    # Do not rebuild the legacy `chart_entries` surface here, because doing so
    # before Billbowl would create two competing chart snapshots. After
    # Billbowl generates below, charts_router mirrors canonical rows into
    # `chart_entries` only for old Streamify/Career readers.

    # 6.5) Process pending playlist pitches → accept/reject
    await process_pitches(artist_id, new_week)
    timer.mark("playlist_pitch_resolution")

    # 6.8) PART 2/3/4/5 — Resolve active job/gig for THIS save (energy/money
    # were spent at scheduling; rewards land now).
    work_summary = {}
    try:
        work_summary = await career_actions_router.resolve_active_work(artist_id, current_week, new_week) or {}
    except Exception as e:
        logger.warning(f"work resolve failed: {e}")

    # 6.85) Events / Festival Foundation — resolve applications and live
    # performances before Billbowl/Space so real outcomes can feed the same
    # weekly world reaction pipeline. The player can apply directly or accept
    # organic invitations; manager sourcing remains a future channel.
    events_summary: Dict[str, Any] = {}
    try:
        events_summary = await events_system.process_week(
            _db, artist_id, week=new_week, add_finance=_add_finance
        ) or {}
    except Exception as e:
        logger.warning(f"events weekly processing failed: {e}")

    # 6.9) Press / Media V1 — complete accepted media opportunities before
    # Billbowl snapshot so controlled press stream impact can be reflected by
    # charts through the same weekly_streams fields, not direct chart points.
    press_summary: Dict[str, Any] = {}
    try:
        press_summary = await press_media_system.process_accepted_opportunities(
            _db, artist_id, week=new_week
        ) or {}
    except Exception as e:
        logger.warning(f"press completion failed: {e}")

    # Core Reality V2.1B — after work/press/world effects, enforce the visible
    # hype cap for the artist's real career stage.
    try:
        await _clamp_hype_to_core_cap(artist_id, new_week, reason="post_press_work_clamp")
    except Exception as e:
        logger.warning(f"core hype clamp failed: {e}")

    timer.mark("work_events_press")
    _set_advance_week_progress(
        artist_id, status="running", progress=73, stage="career_events",
        label="Resolvendo trabalhos, eventos e imprensa",
    )

    # 7) Generate AI content in background (fire and wait briefly)
    ai_tasks = []
    if hits:
        ai_tasks.append(generate_news(artist_id, new_week, "hit", artist["stage_name"], hits[0]))
    if flops:
        ai_tasks.append(generate_news(artist_id, new_week, "flop", artist["stage_name"], flops[0]))
    if not hits and not flops and releases:
        ai_tasks.append(generate_news(artist_id, new_week, "steady", artist["stage_name"], releases[0]["title"]))
    ai_tasks.append(generate_social_reactions(artist_id, new_week, artist["stage_name"], releases, hits, flops))
    try:
        await asyncio.wait_for(asyncio.gather(*ai_tasks, return_exceptions=True), timeout=30)
    except Exception as e:
        logger.warning(f"AI batch timeout: {e}")
    timer.mark("news_and_social")
    _set_advance_week_progress(
        artist_id, status="running", progress=79, stage="news_and_social",
        label="Gerando notícias e reações da semana",
    )

    # 8) Update game state
    await _db.game_states.update_one(
        {"artist_id": artist_id},
        {"$set": {
            "week": new_week,
            "fictional_date": fictional_date_for_week(new_week),
            "last_advanced_at": _now_utc(),
        },
         "$inc": {"energy": 35, "inspiration": 15}},
    )
    # Clamp
    fresh = await _get_game_state(artist_id)
    energy = min(100, max(0, _safe_num(fresh.get("energy"))))
    insp = min(100, max(0, _safe_num(fresh.get("inspiration"))))
    await _db.game_states.update_one({"artist_id": artist_id}, {"$set": {"energy": energy, "inspiration": insp}})
    timer.mark("game_state_persistence")
    _set_advance_week_progress(
        artist_id, status="running", progress=83, stage="state_persistence",
        label="Salvando recursos e calendário",
    )

    # Press invite generation happens after Billbowl below; initialize the
    # summary now so the pre-Billbowl weekly report never hits an unbound name.
    press_generation_summary: Dict[str, Any] = {}

    # 9) Weekly report — includes detailed streaming royalties line for the
    # UI summary modal.
    best_release_doc = None
    if total_weekly_streams > 0:
        # Already-updated releases collection — find the highest weekly_streams.
        br = await _db.releases.find(
            {"artist_id": artist_id, "status": "released"},
            {"_id": 0, "id": 1, "title": 1, "weekly_streams": 1, "cover_color": 1,
             "cover_template": 1, "release_type": 1, "genre": 1},
        ).sort("weekly_streams", -1).limit(1).to_list(1)
        if br:
            best_release_doc = br[0]
    audience_summary = {
        "current_monthly_listeners": int(listeners),
        "previous_monthly_listeners": int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners") or 0),
        "listener_change": int(listeners) - int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners") or 0),
        "weekly_unique_listeners": int(listener_update.get("weekly_unique_listeners") or 0),
        "new_weekly_listeners": int(listener_update.get("new_weekly_listeners") or 0),
        "returning_weekly_listeners": int(listener_update.get("returning_weekly_listeners") or 0),
        "reactivated_weekly_listeners": int(listener_update.get("reactivated_weekly_listeners") or 0),
        "repeat_streams": int(listener_update.get("repeat_streams") or 0),
        "loyal_monthly_listeners": int(listener_update.get("loyal_monthly_listeners") or 0),
        "temporary_release_audience": int(listener_update.get("temporary_release_audience") or 0),
        "fans_gained": int(fans_growth),
        "average_streams_per_listener": float((listener_update.get("listener_agent_metrics") or {}).get("average_streams_per_listener") or 0.0),
        "window_weeks": int(listener_update.get("monthly_listener_window_weeks") or 4),
        "global_cap": int(listener_update.get("global_listener_cap") or 8_000_000_000),
    }
    streaming_summary = {
        "total_streams": total_weekly_streams,
        "royalties": round(total_revenue, 2),
        "audience": audience_summary,
        "best_release": ({
            "id": best_release_doc["id"],
            "title": best_release_doc["title"],
            "weekly_streams": best_release_doc.get("weekly_streams", 0),
            "cover_color": best_release_doc.get("cover_color"),
            "cover_template": best_release_doc.get("cover_template"),
            "release_type": best_release_doc.get("release_type"),
        }) if best_release_doc else None,
        "by_market": {m: round(v, 2) for m, v in streams_by_market_total.items() if v > 0},
        "market_summary": market_engine.market_summary_payload(streams_by_market_total, {**artist, **market_update}),
    }
    report = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": new_week,
        "total_streams": total_weekly_streams,
        "revenue": round(total_revenue, 2),
        "streaming_summary": streaming_summary,
        "audience": audience_summary,
        "fans_gained": fans_growth,
        "hits": hits,
        "flops": flops,
        "work": work_summary or None,
        "press": press_summary or None,
        "press_generation": press_generation_summary or None,
        "events": events_summary or None,
        "created_at": _now_utc(),
    }
    await _db.weekly_reports.insert_one(report.copy())
    timer.mark("weekly_report_base")
    _set_advance_week_progress(
        artist_id, status="running", progress=86, stage="weekly_report",
        label="Montando o resumo semanal",
    )

    # ── Billbowl Charts V1 — generate chart snapshot + magazine articles ──
    # Runs AFTER Streamify simulation so it consumes freshly updated
    # weekly_streams / listeners. Failures never break advance_week.
    billbowl_summary: Dict[str, Any] = {}
    try:
        billbowl_summary = await billbowl_v1.generate_weekly_snapshot(
            _db, artist_id, new_week
        )
    except Exception as e:
        logger.warning(f"Billbowl snapshot failed: {e}")
    timer.mark("billbowl_snapshot")
    _set_advance_week_progress(
        artist_id, status="running", progress=94, stage="billbowl",
        label="Atualizando charts e destaques Billbowl",
    )

    # 7.1) Legacy chart bridge — Billbowl is the single official source.
    # Old Streamify/Career/API readers still expect `chart_entries`, so mirror
    # Billbowl rows after the canonical snapshot is ready. If Billbowl failed,
    # charts_router can fall back to the old calculation to keep dev saves open.
    try:
        await charts_router.update_charts(artist_id, new_week)
    except Exception as e:
        logger.warning(f"legacy chart bridge failed: {e}")

    # Space Reactions V1 — after world simulation + charts + Billbowl, mirror
    # real chart highlights into event_logs and generate a controlled public
    # reaction feed. This keeps Space public while Messages stays private.
    try:
        await space_module.log_billbowl_highlights(
            _db, artist_id=artist_id, week=new_week,
            highlights=(billbowl_summary or {}).get("player_highlights") or [],
        )
        await space_module.log_billbowl_world_highlights(
            _db, artist_id=artist_id, week=new_week,
            highlights=(billbowl_summary or {}).get("world_highlights") or [],
            limit=3,
        )
        await space_module.generate_space_posts_from_event_logs(_db, artist_id, new_week)
    except Exception as e:
        logger.warning(f"space reaction generator failed: {e}")

    # 7.3) Press / Media V1 — generate new invites after the week has real
    # Streamify/Billbowl context. These are pending requests for the player,
    # not auto-completed boosts.
    try:
        fresh_artist_for_press = await _get_artist(artist_id) or {}
        fresh_state_for_press = await _get_game_state(artist_id) or {}
        press_generation_summary = await press_media_system.generate_weekly_opportunities(
            _db, artist_id, week=new_week, artist=fresh_artist_for_press,
            state=fresh_state_for_press, billbowl_summary=billbowl_summary,
        ) or {}
    except Exception as e:
        logger.warning(f"press opportunity generation failed: {e}")
    timer.mark("chart_bridge_space_press_generation")
    _set_advance_week_progress(
        artist_id, status="running", progress=97, stage="world_reactions",
        label="Finalizando reações e oportunidades",
    )

    # ── Weekly summary payload (used by home modal) ──
    # Format main market as streams, never money.
    main_market = None
    if streams_by_market_total:
        pairs = sorted(
            ((m, s) for m, s in streams_by_market_total.items() if s > 0),
            key=lambda p: -p[1],
        )
        if pairs:
            m, s = pairs[0]
            rate = streamify_world_v1.MARKET_EFFECTIVE_RATE.get(
                m, streamify_world_v1.DEFAULT_RATE
            )
            est_roy = float(s) * rate * streamify_world_v1.INDIE_KEEP_PCT
            main_market = {
                "market": m,
                "streams": int(round(s)),
                "estimated_royalties": round(est_roy, 2),
            }

    # Listener/hype deltas since last week
    prev_listeners = int(artist.get("current_monthly_listeners")
                         or artist.get("monthly_listeners") or 0)
    listener_delta = int(listeners) - int(prev_listeners)
    prev_hype = float(artist.get("hype") or 0)
    # Note: hype adjustments happen in world_engine_sim/other paths; we read
    # the fresh artist for delta.
    fresh_artist = await _get_artist(artist_id) or {}
    new_hype = float(fresh_artist.get("hype") or 0)
    hype_delta = round(new_hype - prev_hype, 2)

    weekly_summary_payload = {
        "week": new_week,
        "streaming": streaming_summary,
        "main_market": main_market,
        "listener_change": listener_delta,
        "current_monthly_listeners": int(listeners),
        "audience": audience_summary,
        "hype_change": hype_delta,
        "fans_gained": fans_growth,
        "hits": hits,
        "flops": flops,
        "work": work_summary or None,
        "press": press_summary or None,
        "press_generation": press_generation_summary or None,
        "events": events_summary or None,
        "billbowl_highlights": (billbowl_summary or {}).get("player_highlights") or [],
        "market_events": market_events,
        "top_markets": market_update.get("top_markets") or [],
    }

    # The report is created before Billbowl for resilience, then finalized
    # with canonical charts, audience and press facts once those systems finish.
    await _db.weekly_reports.update_one(
        {"id": report["id"]},
        {"$set": {
            "audience": audience_summary,
            "streaming_summary": streaming_summary,
            "billbowl_highlights": weekly_summary_payload["billbowl_highlights"],
            "weekly_summary": weekly_summary_payload,
            "press_generation": press_generation_summary or None,
            "finalized_at": _now_utc(),
        }},
    )
    timer.mark("weekly_report_finalize")

    # Living Messages V1 — weekly follow-up from real processed systems only.
    # No manager/team fiction: this is an honest system report generated after
    # streams/charts/Billbowl/work have actually been processed.
    if total_weekly_streams > 0 or work_summary or weekly_summary_payload.get("billbowl_highlights"):
        parts = [f"Semana {new_week} processada."]
        if total_weekly_streams > 0:
            parts.append(
                f"Seus lançamentos fizeram {int(total_weekly_streams):,} streams "
                f"e geraram ${round(total_revenue, 2):,.2f} em royalties."
            )
        if fans_growth > 0:
            parts.append(f"Você ganhou aproximadamente {int(fans_growth):,} fãs.")
        if hits:
            parts.append(f"Destaque positivo: {hits[0]}.")
        elif flops:
            parts.append(f"Atenção: {flops[0]} teve desempenho fraco esta semana.")
        if work_summary:
            parts.append("Seu trabalho/atividade semanal também foi processado.")
        parts.append("Confira Streamify, Charts e Billbowl para os detalhes.")
        await notifications_service.create_notification(
            _db,
            artist_id=artist_id,
            event_key=f"weekly_results:{new_week}",
            created_week=int(new_week),
            title=f"Semana {new_week} processada",
            body=" ".join(parts),
            category="weekly_report",
            source_app="notifications",
            priority="normal",
            metadata={
                "source_system": "weekly_report",
                "event_type": "advance_week_summary",
                "weekly_report_id": report["id"],
                "report_week": int(new_week),
                "weekly_streams": int(total_weekly_streams),
                "royalties": round(total_revenue, 2),
                "fans_gained": int(fans_growth),
                "monthly_listeners": int(listeners),
                "listener_change": int(listener_delta),
                "weekly_unique_listeners": int(listener_update.get("weekly_unique_listeners") or 0),
                "new_weekly_listeners": int(listener_update.get("new_weekly_listeners") or 0),
                "returning_weekly_listeners": int(listener_update.get("returning_weekly_listeners") or 0),
                "reactivated_weekly_listeners": int(listener_update.get("reactivated_weekly_listeners") or 0),
                "repeat_streams": int(listener_update.get("repeat_streams") or 0),
                "hits": hits[:3],
                "flops": flops[:3],
                "best_release": streaming_summary.get("best_release"),
                "top_markets": market_update.get("top_markets") or [],
                "market_events": market_events,
            },
        )

    try:
        import streamify_router
        streamify_router.invalidate_streamify_read_models(artist_id)
    except Exception:
        logger.exception("Streamify read-model invalidation failed after advance-week")

    timer.mark("notifications_and_cache")
    performance = timer.payload(
        version="3.0D5.5F4-billbowl-readonly-performance-v1",
        slow_threshold_ms=20_000,
        billbowl=(billbowl_summary or {}).get("performance") or {},
    )
    if float(performance.get("server_elapsed_ms") or 0) >= 20_000:
        slowest = sorted(
            (performance.get("stages_ms") or {}).items(),
            key=lambda item: float(item[1] or 0),
            reverse=True,
        )[:5]
        logger.warning(
            "advance_week slow artist_id=%s week=%s elapsed_ms=%s slowest=%s",
            artist_id, new_week, performance.get("server_elapsed_ms"), slowest,
        )
    await _db.weekly_reports.update_one(
        {"id": report["id"]},
        {"$set": {
            "runtime_performance": performance,
            "weekly_summary.runtime_performance": performance,
        }},
    )

    return {
        "week": new_week,
        "weekly_streams": total_weekly_streams,
        "revenue": round(total_revenue, 2),
        "streaming_summary": streaming_summary,
        "fans_gained": fans_growth,
        "hits": hits,
        "flops": flops,
        "work": work_summary or None,
        "press": press_summary or None,
        "press_generation": press_generation_summary or None,
        "events": events_summary or None,
        "weekly_summary": weekly_summary_payload,
        "billbowl": billbowl_summary,
        "performance": performance,
    }


async def generate_news(artist_id: str, week: int, kind: str, artist_name: str, release_title: str):
    _require_bound()
    sys = "Você é um jornalista musical. Escreva manchete e corpo curto (2 frases) em português brasileiro. Retorne JSON {\"headline\":\"...\",\"body\":\"...\"}."
    prompts = {
        "hit": f"O artista {artist_name} acabou de viralizar com '{release_title}'. Faça uma manchete empolgante.",
        "flop": f"O lançamento '{release_title}' de {artist_name} teve desempenho fraco. Faça uma manchete crítica mas profissional.",
        "steady": f"O artista {artist_name} mantém presença com '{release_title}'. Manchete neutra sobre carreira em construção.",
    }
    data = await _ai_json(sys, prompts.get(kind, prompts["steady"]))
    if not data or "headline" not in data:
        data = {"headline": f"{artist_name}: nova semana, mesma trajetória", "body": "Semana de números regulares para o artista."}
    await _db.news_articles.insert_one({
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "headline": data.get("headline", "")[:120],
        "body": data.get("body", "")[:400],
        "category": kind,
        "week": week,
        "created_at": _now_utc(),
    })


async def generate_social_reactions(artist_id: str, week: int, artist_name: str, releases, hits, flops):
    """Generate 3-6 social posts/comments quickly."""
    _require_bound()
    if not releases:
        return
    context = f"hits: {hits[:2]}, flops: {flops[:2]}" if hits or flops else "carreira regular"
    sys = "Você gera comentários curtos de fãs em redes sociais musicais. Retorne array JSON de objetos {\"platform\":\"pulse|lens|toktok|videotube\",\"type\":\"fan|hater|critic\",\"content\":\"texto curto\"}. 4 itens."
    prompt = f"Artista: {artist_name}. Contexto: {context}. Releases recentes: {[r['title'] for r in releases[:3]]}. Gere 4 comentários curtos em português."
    arr = await _ai_json(sys, prompt)
    if not isinstance(arr, list):
        arr = [
            {"platform": "pulse", "type": "fan", "content": f"o novo som de {artist_name} é viciante!"},
            {"platform": "lens", "type": "fan", "content": "obcecada com essa era ✨"},
            {"platform": "toktok", "type": "fan", "content": "fazendo dance challenge hoje"},
            {"platform": "videotube", "type": "critic", "content": "produção limpa, vocais firmes"},
        ]
    for it in arr[:6]:
        await _db.social_comments.insert_one({
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "platform": (it.get("platform") or "pulse").lower(),
            "type": it.get("type", "fan"),
            "content": (it.get("content") or "")[:200],
            "week": week,
            "username": f"@{random.choice(['fan', 'star', 'music', 'vibes', 'beat'])}{random.randint(10,9999)}",
            "created_at": _now_utc(),
        })


async def process_pitches(artist_id: str, week: int):
    """Decide accept/reject of pending pitches. Apply a sustained (decaying)
    stream multiplier on the linked release so future weeks reflect the boost,
    not just a one-shot lump.
    """
    _require_bound()
    pending = await _db.playlist_pitches.find({"artist_id": artist_id, "status": "pending"}, {"_id": 0}).to_list(100)
    for p in pending:
        roll = random.random()
        accepted = roll < p.get("chance", 0)
        if accepted:
            # Sustained multiplier — scaled by playlist reach, with diminishing
            # returns the more pitches a release already has.
            rel = await _db.releases.find_one({"id": p["release_id"]}, {"_id": 0}) or {}
            prev_pitches = int(rel.get("playlist_boost_pitches", 0))
            diminish = max(0.35, 0.7 ** prev_pitches)
            reach_factor = min(0.40, p["playlist_reach"] / 30_000_000.0)
            mult_gain = round(max(0.04, reach_factor * 0.6) * diminish, 4)
            new_mult = round(float(rel.get("playlist_boost_multiplier", 1.0) or 1.0) + mult_gain, 4)
            new_mult = min(new_mult, 1.8)  # legacy safety clamp
            duration = streamify_playlist_lifecycle.pitch_duration_for_playlist(p.get("playlist_id"))
            placement = streamify_playlist_impact.make_pitch_placement(
                p, week=week, duration_weeks=duration, multiplier_gain=mult_gain
            )
            # Also keep a one-shot streams_boost for the analytics card. The
            # real recurring effect is now the active placement handled by
            # streamify_playlist_impact during weekly stream calculation.
            lump = int(p["playlist_reach"] * random.uniform(0.0015, 0.006))
            await _db.releases.update_one(
                {"id": p["release_id"]},
                {
                    "$set": {
                        "playlist_boost_multiplier": new_mult,
                        "playlist_boost_applied_week": week,
                        "playlist_placement_active_until": week + duration,
                    },
                    "$inc": {
                        "total_streams": lump,
                        "weekly_streams": lump,
                        "playlist_boost_pitches": 1,
                    },
                    "$push": {
                        "active_playlist_placements": placement,
                    },
                },
            )
            await _db.playlist_pitches.update_one(
                {"id": p["id"]},
                {"$set": {
                    "status": "accepted", "result_week": week,
                    "streams_boost": lump,
                    "multiplier_gain": mult_gain,
                    "placement_duration_weeks": duration,
                    "placement_active_until": week + duration,
                    "placement_impact_model": "streamify_playlist_impact_v1_4b",
                }},
            )
            try:
                await space_module.log_playlist_placement_event_once(
                    _db,
                    artist_id=artist_id,
                    pitch={**p, "streams_boost": lump},
                    week=week,
                )
            except Exception as e:
                logger.warning(f"space playlist event logging failed: {e}")
        else:
            await _db.playlist_pitches.update_one(
                {"id": p["id"]},
                {"$set": {"status": "rejected", "result_week": week, "streams_boost": 0}},
            )
