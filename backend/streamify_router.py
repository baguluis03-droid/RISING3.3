"""FastAPI router for Streamify/world music endpoints.

Streamify and world-music HTTP routes live here. Core streaming/listener
logic remains in `streamify_world_v1.py`; `server.py` only binds shared
context and includes this router.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, List, Optional
import os
import random
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import cover_resolver
import market_engine
import streamify_regional_stats
import npc_tracklist_v1
import streamify_world_v1
import background_artists
import core_reality_engine
import economy_catalog
import economy_service
from system_agents import streamify_agent, release_catalog_agent
import streamify_playlist_lifecycle
import streamify_playlist_impact
import streamify_playlist_truth
import streamify_playlist_integrity
import world_engine
import npc_world_consistency
from collab_utils import format_feat_title, release_display_title, track_display_title
from performance_runtime import AsyncTTLCache, StageTimer

_db = None
db = None  # Backward-compatible alias used by moved route code.
_get_artist = None
_get_game_state = None
_add_finance = None
REGIONS: List[str] = []
PLATFORMS: List[str] = []

EDITORIAL_PLAYLISTS = streamify_world_v1.EDITORIAL_PLAYLISTS_V1
PITCH_COST_PER_REACH_M = int(economy_catalog.pricing_value(("playlist_pitch", "cost_per_million_reach"), 60000))

_PLAYLIST_LIBRARY_CACHE = AsyncTTLCache(ttl_seconds=45.0, max_entries=64)
_PLAYLIST_SOURCE_CACHE = AsyncTTLCache(ttl_seconds=12.0, max_entries=64)
_PLAYLIST_DETAIL_CACHE = AsyncTTLCache(ttl_seconds=45.0, max_entries=128)
_POPULAR_SONGS_CACHE = AsyncTTLCache(ttl_seconds=180.0, max_entries=64)
_TOP_ARTISTS_CACHE = AsyncTTLCache(ttl_seconds=90.0, max_entries=64)
_NEW_RELEASES_CACHE = AsyncTTLCache(ttl_seconds=90.0, max_entries=64)
_STREAMIFY_HOME_CACHE = AsyncTTLCache(ttl_seconds=45.0, max_entries=64)


def bind_context(
    db,
    *,
    get_artist=None,
    get_game_state=None,
    add_finance=None,
    regions: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
) -> None:
    """Bind shared app context. Called once from server.py at startup."""
    global _db, _get_artist, _get_game_state, _add_finance, REGIONS, PLATFORMS
    globals()["db"] = db
    _db = db
    economy_service.bind_db(db)
    _get_artist = get_artist
    _get_game_state = get_game_state
    _add_finance = add_finance
    REGIONS = list(regions or [])
    PLATFORMS = list(platforms or [])


def strip_id(doc):
    if doc is None:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def now_utc():
    return datetime.now(timezone.utc).isoformat()


async def get_artist(artist_id: str) -> Optional[dict]:
    if _get_artist:
        return await _get_artist(artist_id)
    return strip_id(await _db.artists.find_one({"id": artist_id}, {"_id": 0}))


async def get_game_state(artist_id: str) -> Optional[dict]:
    if _get_game_state:
        return await _get_game_state(artist_id)
    return strip_id(await _db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}))


async def add_finance(*args, **kwargs):
    if not _add_finance:
        raise HTTPException(500, "Streamify router finance helper is not bound")
    return await _add_finance(*args, **kwargs)


router = APIRouter(prefix="/api", tags=["streamify-world"])


def _player_track_stream_metrics(
    track: Dict[str, Any],
    release: Dict[str, Any],
    track_count: int,
) -> tuple[int, int]:
    """Return canonical player-song total/weekly streams with legacy fallback.

    F3 release rows embed exact song truth. Saves created before F3 may not, so
    an equal project split remains a migration-only fallback instead of the
    primary authority. Explicit zeroes are preserved.
    """
    count = max(1, int(track_count or 1))
    total_fallback = max(0, int(release.get("total_streams") or 0) // count)
    weekly_fallback = max(0, int(release.get("weekly_streams") or 0) // count)

    total_value = None
    for key in ("total_streams", "streams"):
        if track.get(key) is not None:
            total_value = track.get(key)
            break
    weekly_value = track.get("weekly_streams") if track.get("weekly_streams") is not None else None
    try:
        total = max(0, int(total_value)) if total_value is not None else total_fallback
    except (TypeError, ValueError):
        total = total_fallback
    try:
        weekly = max(0, int(weekly_value)) if weekly_value is not None else weekly_fallback
    except (TypeError, ValueError):
        weekly = weekly_fallback
    return total, weekly


def _stable_int(value: Any, *, salt: str = "") -> int:
    """Deterministic integer for UI/gameplay seeds across Python restarts."""
    seed = f"{salt}|{value or ''}".encode("utf-8", errors="ignore")
    return int(hashlib.sha256(seed).hexdigest()[:12], 16)


def _duration_seconds(title: Any) -> int:
    """Stable pseudo-duration used by playlist rows when no real duration exists."""
    return 180 + (_stable_int(title, salt="duration") % 90)


def _color_from_id(*parts) -> str:
    """Stable deterministic hex color from arbitrary string parts.
    Used so fallback cover/letter art keeps the same color across renders.
    """
    import hashlib
    seed = "|".join([str(p or "") for p in parts]) or "default"
    h = hashlib.md5(seed.encode("utf-8")).hexdigest()
    # Use a saturated palette by shifting brightness floor.
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    # Push each channel up a bit so we don't get muddy near-black colors.
    r = min(255, 60 + int(r * 0.75))
    g = min(255, 60 + int(g * 0.75))
    b = min(255, 60 + int(b * 0.75))
    return f"#{r:02X}{g:02X}{b:02X}"


def _npc_cover_fields(r: Dict[str, Any]) -> Dict[str, Any]:
    """Canonical asset-pool cover payload for NPC releases.

    Existing saved asset fields win. Legacy NPC releases get a deterministic
    lazy asset based on release id/title so they also render as normal images.
    """
    return streamify_world_v1.ensure_npc_cover_asset_fields(r, artist_id=r.get("npc_id"))




def _truthy_env(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _test_hooks_enabled() -> bool:
    """Private QA hooks are disabled by default.

    Emergent/local test runs can opt in with RISING_TEST_HOOKS=1. This keeps
    deterministic resolve endpoints out of normal mobile gameplay.
    """
    return _truthy_env(os.environ.get("RISING_TEST_HOOKS"))

def _merge_cover_fields(base: Dict[str, Any], cover_fields: Dict[str, Any]) -> Dict[str, Any]:
    for k, v in (cover_fields or {}).items():
        if v is not None and base.get(k) in (None, ""):
            base[k] = v
    return base


def _public_release_doc(r: Dict[str, Any], *, player_name: Optional[str] = None) -> Dict[str, Any]:
    """Return a response-safe release copy with feat display title.

    Stored titles remain clean in Mongo; public Streamify surfaces can show
    `Song (feat. Guest)` for collaborations.
    """
    out = dict(r or {})
    display = release_display_title(out, player_name=player_name)
    out["display_title"] = display
    if out.get("featured_player"):
        out["title"] = display
    return out


def _cover_payload_from_release(
    r: Dict[str, Any],
    *,
    track: Optional[Dict[str, Any]] = None,
    artist_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Canonical release/track cover payload for Streamify surfaces.

    Sprint 1.3 keeps cover behavior in one place: singles use their release
    cover, album/EP tracks use the parent project cover, and extracted singles
    may use explicit track single-cover fields when they exist.
    """
    payload = cover_resolver.resolve_cover_payload(
        r or {},
        track=track,
        artist_name=artist_name,
        fallback_genre=(r or {}).get("genre"),
        build_template=streamify_world_v1.build_template_cover,
    )
    payload.update({
        "genre": (r or {}).get("genre"),
        "release_id": (r or {}).get("id"),
        "release_type": (r or {}).get("release_type"),
    })
    return payload


def _release_with_cover_payload(
    r: Dict[str, Any],
    *,
    track: Optional[Dict[str, Any]] = None,
    artist_name: Optional[str] = None,
) -> Dict[str, Any]:
    out = dict(r or {})
    out.update(_cover_payload_from_release(out, track=track, artist_name=artist_name))
    return out


def _matches_public_title(query: str, *candidates: Any) -> bool:
    q = str(query or "").strip().lower()
    if not q:
        return False
    return any(str(c or "").strip().lower() == q for c in candidates if c is not None)


async def _resolve_chart_entry_release_cover(
    artist_id: str,
    entry: Dict[str, Any],
    *,
    player_artist: Optional[Dict[str, Any]] = None,
    player_releases: Optional[List[Dict[str, Any]]] = None,
    npc_releases: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Resolve real cover art for a chart song entry.

    After the Hot 100 fix, album/EP *tracks* can chart instead of the album
    project title. The old lookup only matched release titles, so album tracks
    fell back to generic gradients. This checks both release titles and track
    titles, preserving the album/single artwork everywhere in Streamify.
    """
    title = entry.get("title")
    artist_name = entry.get("artist_name") or entry.get("artist")
    if entry.get("is_player"):
        rels = player_releases
        if rels is None:
            rels = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).to_list(250)
        song_ids = [
            t.get("song_id")
            for r in rels
            for t in (r.get("tracks") or [])
            if t.get("song_id")
        ]
        songs_by_id: Dict[str, Dict[str, Any]] = {}
        if song_ids:
            song_docs = await db.songs.find({"id": {"$in": song_ids}}, {"_id": 0}).to_list(400)
            songs_by_id = {s.get("id"): s for s in song_docs}
        for r in rels:
            if _matches_public_title(title, r.get("title"), release_display_title(r)):
                return _cover_payload_from_release(r)
            for t in (r.get("tracks") or []):
                sdoc = songs_by_id.get(t.get("song_id")) or {}
                merged_t = {**sdoc, **t}
                if _matches_public_title(
                    title,
                    t.get("title"),
                    sdoc.get("title"),
                    track_display_title(merged_t),
                ):
                    return _cover_payload_from_release(r, track=merged_t, artist_name=artist_name)
        return {}

    rels = npc_releases
    if rels is None:
        rels = await db.npc_releases.find({"artist_id": artist_id, "npc_name": artist_name}, {"_id": 0}).to_list(250)
    for raw in rels:
        if artist_name and str(raw.get("npc_name") or "").strip().lower() != str(artist_name).strip().lower():
            continue
        r = _public_release_doc(
            _merge_cover_fields(dict(raw), _npc_cover_fields(raw)),
            player_name=(player_artist or {}).get("stage_name"),
        )
        if _matches_public_title(title, raw.get("title"), r.get("title"), r.get("display_title")):
            return _cover_payload_from_release(r)

        tracks = r.get("tracks") or []
        if not tracks and (r.get("release_type") or "single").lower() in ("ep", "album"):
            try:
                tracks = await npc_tracklist_v1.ensure_npc_tracklist(db, r)
            except Exception:
                tracks = []
        fallback_feats = []
        if r.get("featured_player") and r.get("player_stage_name"):
            fallback_feats.append(r.get("player_stage_name"))
        for t in tracks:
            if _matches_public_title(
                title,
                t.get("title"),
                t.get("display_title"),
                track_display_title(t, fallback_feat_names=fallback_feats),
            ):
                return _cover_payload_from_release(r, track=t, artist_name=artist_name)
    return {}



# Legacy playlist ids now resolve to the 22 official Streamify editorial
# playlists, so Streamify does not expose old ranking surfaces while keeping
# old saved links safe.
STREAMIFY_PLAYLIST_ID_ALIASES = {
    "pl-global-hot-100": "ed-todays-top",
    "pl-brazil-top-100": "ed-top-brasil",
    "pl-latin-top-100": "ed-viva-latino",
    "pl-viral-songs": "ed-viral-hits",
    "pl-streaming-songs": "ed-pop-rising",
    "pl-new-releases": "ed-new-music-friday",
}


# Sprint 1.2D — official Streamify editorial playlist logic.
# Keep playlist curation in Streamify, not Billbowl: these are listener/editorial
# surfaces, not official chart rankings. Playlist covers must be the artist image
# of the #1 track returned for that playlist.
PREMIUM_EDITORIAL_PLAYLIST_IDS = {
    "ed-todays-top",
    "ed-rap-caviar",
    "ed-new-music-friday",
    "ed-pop-hits",
    "ed-viva-latino",
    "ed-baila-reggaeton",
}
DISCOVERY_EDITORIAL_PLAYLIST_IDS = {"ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"}
BROAD_GLOBAL_PLAYLIST_IDS = {"ed-todays-top", "ed-global-hits", "ed-viral-hits", "ed-new-music-friday"}

_RELATED_GENRE_GROUPS = [
    {"pop", "dance", "r&b", "soul"},
    {"hip-hop", "hip hop", "rap", "trap"},
    {"latin", "reggaeton", "funk"},
    {"dance", "electronic", "afrobeat", "afro house"},
    {"rock", "alternative", "indie"},
    {"k-pop", "kpop", "pop", "dance"},
]


def _genre_tokens(*values: Any) -> set:
    # Sprint 1.4: use roster-aware genre expansion so composite real-artist
    # genres fit the right playlists (Hip-Hop/Rap, Latin Urban, Electronic/Dance,
    # Brazilian Pop, Funk Brasileiro, J-Pop/K-Pop, etc.).
    return npc_world_consistency.expand_genre_tokens(*values)


def _has_related_genre(a: set, b: set) -> bool:
    if not a or not b:
        return False
    if a & b:
        return True
    for group in _RELATED_GENRE_GROUPS:
        if (a & group) and (b & group):
            return True
    return False


def _npc_market_tokens(npc: Dict[str, Any]) -> set:
    vals = [
        npc.get("region"), npc.get("market_group"), npc.get("home_market"),
        npc.get("country"), npc.get("primary_market"),
    ]
    for tm in npc.get("top_markets") or []:
        if isinstance(tm, dict):
            vals.append(tm.get("market") or tm.get("name"))
        else:
            vals.append(tm)
    return {str(v or "").strip().lower() for v in vals if v}


def _playlist_market_boost(playlist_id: str, npc: Dict[str, Any]) -> float:
    pid = str(playlist_id or "").lower()
    markets = _npc_market_tokens(npc)
    if "asia" in pid:
        return 1.55 if markets & {"asia", "japan", "south korea", "korea", "china", "india", "thailand", "philippines", "indonesia"} else 0.55
    if "afro" in pid:
        return 1.45 if markets & {"africa", "nigeria", "south africa", "ghana", "kenya"} else 0.70
    if "brasil" in pid:
        return 1.45 if markets & {"brazil", "brasil"} else 0.78
    if "latino" in pid or "reggaeton" in pid:
        return 1.45 if markets & {"latin america", "latin", "mexico", "colombia", "puerto rico", "dominican republic", "argentina", "spain"} else 0.78
    return 1.0


def _playlist_fit_multiplier(playlist: Dict[str, Any], release_genres: set, npc: Optional[Dict[str, Any]] = None) -> float:
    """Editorial fit multiplier for Streamify playlists.

    This intentionally does NOT read Billbowl positions. It keeps playlist
    ranking organic to Streamify: genre fit + market fit + listeners/streams.
    """
    pid = str(playlist.get("id") or "").lower()
    pgenres = _genre_tokens(playlist.get("genres") or [])
    exact = bool(pgenres and release_genres and (pgenres & release_genres))
    related = _has_related_genre(pgenres, release_genres)

    if not pgenres:
        fit = 1.0
    elif exact:
        fit = 2.15 if pid in PREMIUM_EDITORIAL_PLAYLIST_IDS else 1.85
    elif related:
        fit = 1.05 if pid in BROAD_GLOBAL_PLAYLIST_IDS else 0.82
    else:
        fit = 0.38 if pid in BROAD_GLOBAL_PLAYLIST_IDS else 0.12

    if npc:
        fit *= _playlist_market_boost(pid, npc)
    return max(0.03, fit)


def _playlist_recency_multiplier(playlist: Dict[str, Any], release_week: int, current_week: int, *, weekly_streams: float = 0.0) -> float:
    """Compatibility wrapper for older tests/callers.

    Sprint 1.4A moved the real lifecycle policy into
    ``streamify_playlist_lifecycle`` so Streamify playlist rotation can evolve
    without bloating this router.
    """
    policy = streamify_playlist_lifecycle.playlist_policy(playlist)
    age = streamify_playlist_lifecycle.release_age_weeks(release_week, current_week)
    return streamify_playlist_lifecycle.recency_multiplier(age, policy, weekly_streams=weekly_streams)


def _playlist_tier_multiplier(playlist: Dict[str, Any], npc: Optional[Dict[str, Any]], *, is_player: bool = False) -> float:
    return float(_playlist_artist_context(
        playlist, npc or {}, is_player=is_player,
    ).get("multiplier") or 1.0)


def _release_week_value(release: Dict[str, Any], current_week: int) -> int:
    """Return release_week without treating week 0 as missing.

    Seeded NPC releases often use week 0. Using ``or current_week`` makes them
    look brand-new forever, which freezes New Music Friday and other fast
    rotation playlists.
    """
    if not isinstance(release, dict):
        return int(current_week or 0)
    value = release.get("release_week")
    if value is None:
        value = release.get("week")
    try:
        return int(value)
    except Exception:
        return int(current_week or 0)


def _npc_career_tier(npc: Optional[Dict[str, Any]]) -> str:
    npc = npc or {}
    return npc_world_consistency.career_tier_for(
        npc.get("base_tier") or npc.get("career_tier") or npc.get("tier")
    )


def _npc_reality(npc: Optional[Dict[str, Any]], *, market: Optional[str] = None) -> Dict[str, Any]:
    if not npc:
        return {}
    return core_reality_engine.get_npc_artist_reality_profile(npc, market=market)


def _playlist_artist_context(
    playlist: Dict[str, Any],
    artist: Dict[str, Any],
    *,
    is_player: bool,
) -> Dict[str, Any]:
    """Translate Core facts into one shared, non-blocking editorial weight."""
    if is_player:
        player_reality = core_reality_engine.get_artist_reality_profile(artist or {})
        stage = player_reality.get("stage") or "unknown"
        return streamify_playlist_lifecycle.editorial_artist_context(
            str(playlist.get("id") or ""),
            base_tier=stage,
            commercial_tier=stage,
            is_player=True,
        )
    reality = _npc_reality(artist, market=str(playlist.get("market") or ""))
    return streamify_playlist_lifecycle.editorial_artist_context(
        str(playlist.get("id") or ""),
        base_tier=reality.get("base_tier") or "mid",
        commercial_tier=(reality.get("commercial_power") or {}).get("tier") or "mid",
        is_player=False,
    )


def _playlist_candidate_allowed(
    playlist: Dict[str, Any],
    release_genres: set,
    npc: Optional[Dict[str, Any]],
    *,
    is_player: bool = False,
) -> bool:
    """Hard eligibility guard for editorial playlist identity.

    Only strict genre/market identity can reject a candidate here. Artist
    stature is always handled as a soft score in the song-centric policy.
    """
    pid = str((playlist or {}).get("id") or "").lower()
    rg = set(release_genres or set())
    markets = _npc_market_tokens(npc or {})
    def has(*tokens: str) -> bool:
        return bool(rg & set(tokens))

    # 3.0D1.4: artist stature never hard-blocks a song. Discovery identity is
    # protected by song velocity, saturation, soft visibility weights,
    # rotation and artist diversity in the shared scoring layer below.

    # Strict genre/editorial identity.
    if pid in {"ed-rap-caviar", "ed-most-necessary"}:
        return has("hip-hop", "hip hop", "rap", "trap")
    if pid == "ed-viva-latino":
        return has("latin", "reggaeton", "urban", "funk") or bool(markets & {"latin america", "latin", "mexico", "colombia", "puerto rico", "dominican republic", "argentina", "spain", "brazil", "brasil"})
    if pid == "ed-baila-reggaeton":
        return has("reggaeton", "latin", "urban") or bool(markets & {"latin america", "latin", "puerto rico", "dominican republic", "colombia"})
    if pid == "ed-top-brasil":
        if is_player:
            return has("funk", "brazil", "brasil", "sertanejo", "forró", "forro", "piseiro", "pop", "hip-hop", "rap")
        return has("funk", "brazil", "brasil", "sertanejo", "forró", "forro", "piseiro", "pop", "hip-hop", "rap") and (has("brazil", "brasil", "funk", "sertanejo", "forró", "forro", "piseiro") or bool(markets & {"brazil", "brasil"}))
    if pid == "ed-asia-rising":
        return has("asia", "k-pop", "kpop", "j-pop", "jpop", "pop", "dance") and bool(markets & {"asia", "japan", "south korea", "korea", "china", "india", "thailand", "philippines", "indonesia"} or has("k-pop", "kpop", "j-pop", "jpop", "asia"))
    if pid == "ed-afrohouse":
        return has("afrobeat", "afrobeats", "afro house", "amapiano", "electronic", "dance") or bool(markets & {"africa", "nigeria", "south africa", "ghana", "kenya"})
    if pid == "ed-rnb-now":
        return has("r&b", "rb", "soul")
    if pid == "ed-rock-this":
        return has("rock", "alternative", "indie")

    return True


def _playlist_editorial_score(
    *,
    playlist: Dict[str, Any],
    weekly_streams: int,
    total_streams: int,
    release_genres: set,
    release_week: int,
    current_week: int,
    release_id: Any,
    artist_name: Any,
    npc: Optional[Dict[str, Any]] = None,
    is_player: bool = False,
    active_pitch_map: Optional[Dict[Any, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    # Sprint 1.4A: playlist ranking is weekly/momentum-first, not total-stream
    # frozen. Total streams still matter as proof, but age/rotation/pitch now
    # decide whether a song stays, rises, falls or leaves.
    base_nudge = 0.94 + ((_stable_int(f"{playlist.get('id')}|{artist_name}|{release_id}", salt="playlist-editorial") % 15) / 100.0)
    policy = streamify_playlist_lifecycle.playlist_policy(playlist)
    # 2.1E: discovery/viral playlists need more week-to-week texture than
    # premium hit shelves, otherwise one strong seeded release can camp #1.
    pid = str(playlist.get("id") or "").lower()
    if pid == "ed-viral-hits":
        jitter_span = 0.42
    elif pid in {"ed-on-the-rise", "ed-fresh-finds", "ed-pop-rising"}:
        jitter_span = 0.32
    else:
        jitter_span = 0.18 if policy.get("rotation") in {"rápida", "média"} else 0.08
    jitter_raw = (_stable_int(f"{playlist.get('id')}|{release_id}|week:{current_week}", salt="playlist-week-jitter") % 1000) / 999.0
    week_jitter = 1.0 + ((jitter_raw - 0.5) * 2.0 * jitter_span)
    nudge = base_nudge * week_jitter
    pitch_mult, pitch_doc = streamify_playlist_lifecycle.pitch_multiplier(
        str(playlist.get("id") or ""), release_id, active_pitch_map
    )
    result = streamify_playlist_lifecycle.playlist_score(
        playlist=playlist,
        weekly_streams=weekly_streams,
        total_streams=total_streams,
        release_week=release_week,
        current_week=current_week,
        fit_multiplier=_playlist_fit_multiplier(playlist, release_genres, npc),
        tier_multiplier=_playlist_tier_multiplier(playlist, npc, is_player=is_player),
        editorial_nudge=nudge,
        is_player=is_player,
        pitch_mult=pitch_mult,
        release_id=release_id,
    )
    artist_context = _playlist_artist_context(
        playlist, npc or {}, is_player=is_player,
    )
    # ``playlist_score`` received this exact multiplier through the wrapper;
    # retain the full reasons for QA and player-facing explanations.
    result["artist_editorial_context"] = artist_context
    result["song_centric_editorial_policy_version"] = (
        streamify_playlist_lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION
    )
    result["accepted_pitch"] = bool(pitch_doc)
    if pitch_doc:
        result["pitch_id"] = pitch_doc.get("id")
        result["accepted_pitch_active_age"] = pitch_doc.get("active_pitch_age")
        result["accepted_pitch_duration"] = pitch_doc.get("active_pitch_duration")
        result["accepted_pitch_result_week"] = pitch_doc.get("result_week")
        result["accepted_pitch_reason"] = "active_editorial_placement_window"
    return result


def _playlist_artist_key(track: Dict[str, Any]) -> str:
    if track.get("is_player"):
        return "player"
    return str(track.get("npc_id") or track.get("artist") or track.get("artist_name") or "unknown").strip().lower()


def _diversify_playlist_tracks(tracks: List[Dict[str, Any]], playlist: Dict[str, Any], *, limit: int = 45) -> List[Dict[str, Any]]:
    """Soft artist diversity for editorial playlists.

    A superstar can appear multiple times, but no playlist should casually look
    like a single-artist page unless the source pool is genuinely tiny.
    """
    pid = str(playlist.get("id") or "").lower()
    top_cap = 3 if pid in PREMIUM_EDITORIAL_PLAYLIST_IDS else 2 if pid in DISCOVERY_EDITORIAL_PLAYLIST_IDS else 4
    selected: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    skipped: List[Dict[str, Any]] = []
    for tr in tracks:
        key = _playlist_artist_key(tr)
        cap = top_cap if len(selected) < 24 else top_cap + 2
        if counts.get(key, 0) < cap:
            selected.append(tr)
            counts[key] = counts.get(key, 0) + 1
        else:
            skipped.append(tr)
        if len(selected) >= limit:
            break
    if len(selected) < limit:
        for tr in skipped:
            selected.append(tr)
            if len(selected) >= limit:
                break
    return selected[:limit]

def _apply_headline_rotation_hardening(
    tracks: List[Dict[str, Any]],
    playlist: Dict[str, Any],
    *,
    current_week: int,
) -> List[Dict[str, Any]]:
    """Rotate the lead slot for viral/discovery playlists without randomness.

    Sprint 2.3A: QA began catching frozen #1 tracks in Viral Hits and Fresh
    Finds.  This policy only considers credible top candidates, then moves one
    eligible candidate to the headline slot based on a deterministic week bucket.
    It keeps the same result for a given save/week, but the lead can change as
    the game advances.
    """
    if not tracks:
        return tracks
    policy = streamify_playlist_lifecycle.headline_rotation_policy(playlist)
    if not policy.get("enabled"):
        return tracks

    pid = str(policy.get("playlist_id") or playlist.get("id") or "")

    # The 920 lightweight artists remain valid candidates, but no source pool
    # owns the headline. Main-roster NPCs, the player and background releases
    # now compete in the same credible-song rotation.

    top_score = max(1.0, float(tracks[0].get("_score") or 1.0))
    pool_size = max(2, int(policy.get("candidate_pool") or 6))
    tolerance = max(0.05, float(policy.get("score_tolerance") or 0.25))
    max_age = int(policy.get("max_age_weeks") or 999)
    credible: List[Dict[str, Any]] = []
    for tr in tracks[: max(pool_size * 2, 12)]:
        score = float(tr.get("_score") or 0.0)
        age = int(tr.get("playlist_age_weeks") or 0)
        # Keep the head slot credible: the selected song cannot be tiny compared
        # with the actual winner, and very old songs should not be headline for
        # discovery/viral shelves unless they are still scoring near the top.
        if score >= top_score * tolerance and age <= max_age:
            credible.append(tr)
        if len(credible) >= pool_size:
            break
    if len(credible) < 2:
        return tracks

    window = max(1, int(policy.get("window_weeks") or 3))
    bucket = int(current_week or 0) // window
    # 2.6A: the old bucket hash could coincidentally select the same candidate
    # across every checkpoint. Keep credibility score-gated, then use a stable
    # identity order plus round-robin bucket progression. Same save/week stays
    # deterministic, while a multi-week discovery headline cannot freeze.
    credible = sorted(
        credible,
        key=lambda row: _stable_int(
            f"{pid}|{row.get('release_id')}|{row.get('title')}|{row.get('artist')}",
            salt="streamify-2.6a-headline-order",
        ),
    )
    base_offset = _stable_int(f"{pid}|headline-base", salt="streamify-2.6a-headline") % len(credible)
    offset = (base_offset + bucket) % len(credible)
    chosen = credible[offset]
    if chosen is tracks[0]:
        tracks[0]["headline_rotation_model"] = policy.get("model")
        return tracks

    chosen_key = (chosen.get("release_id"), chosen.get("title"), chosen.get("artist"))
    reordered: List[Dict[str, Any]] = []
    chosen_copy = dict(chosen)
    chosen_copy["headline_rotation_model"] = policy.get("model")
    chosen_copy["headline_rotation_reason"] = "deterministic_round_robin_bucket"
    chosen_copy["headline_rotation_bucket"] = bucket
    reordered.append(chosen_copy)
    for tr in tracks:
        key = (tr.get("release_id"), tr.get("title"), tr.get("artist"))
        if key != chosen_key:
            reordered.append(tr)
    return reordered


async def _resolve_playlist_cover_artist_fields(
    artist_id: str,
    top_track: Optional[Dict[str, Any]],
    *,
    player_artist: Optional[Dict[str, Any]] = None,
    npc_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
    npc_by_name: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Cover authority: playlist cover artist == artist of playlist track #1."""
    if not top_track:
        return {
            "cover_b64": None,
            "cover_artist_id": None,
            "cover_artist_name": None,
            "cover_artist_avatar_url": None,
            "cover_artist_bio_image_url": None,
            "cover_artist_banner_url": None,
        }
    if top_track.get("is_player"):
        player = player_artist or await get_artist(artist_id)
        return {
            "cover_b64": (player or {}).get("profile_image_b64") or (player or {}).get("bio_image_b64"),
            "cover_artist_id": artist_id,
            "cover_artist_name": (player or {}).get("stage_name") or top_track.get("artist") or "Você",
            "cover_artist_avatar_url": None,
            "cover_artist_bio_image_url": None,
            "cover_artist_banner_url": None,
        }

    if top_track.get("is_background_artist"):
        return {
            "cover_b64": None,
            "cover_artist_id": top_track.get("background_artist_id") or top_track.get("npc_id"),
            "cover_artist_name": top_track.get("artist") or top_track.get("artist_name"),
            "cover_artist_avatar_url": None,
            "cover_artist_bio_image_url": None,
            "cover_artist_banner_url": None,
        }

    npc_id = top_track.get("npc_id")
    artist_name = top_track.get("artist") or top_track.get("artist_name")
    npc_doc = None
    if npc_id and npc_by_id:
        npc_doc = npc_by_id.get(npc_id)
    if not npc_doc and artist_name and npc_by_name:
        npc_doc = npc_by_name.get(str(artist_name).strip().lower())
    if not npc_doc and artist_name:
        npc_doc = await db.npc_artists.find_one({"artist_id": artist_id, "name": artist_name}, {"_id": 0})
    if npc_doc:
        world_engine.enrich_legacy_npc(npc_doc)
    return {
        "cover_b64": None,
        "cover_artist_id": (npc_doc or {}).get("id") or npc_id,
        "cover_artist_name": (npc_doc or {}).get("display_name") or (npc_doc or {}).get("name") or artist_name,
        "cover_artist_avatar_url": (npc_doc or {}).get("avatar_external_url"),
        "cover_artist_bio_image_url": (npc_doc or {}).get("bio_image_external_url"),
        "cover_artist_banner_url": (npc_doc or {}).get("banner_external_url"),
    }


async def _build_editorial_playlist_tracks(
    artist_id: str,
    playlist: Dict[str, Any],
    *,
    current_week: int = 0,
    player_artist: Optional[Dict[str, Any]] = None,
    player_releases: Optional[List[Dict[str, Any]]] = None,
    npc_releases: Optional[List[Dict[str, Any]]] = None,
    npc_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
    active_pitch_map: Optional[Dict[Any, Dict[str, Any]]] = None,
    cover_payload_cache: Optional[Dict[tuple, Dict[str, Any]]] = None,
    player_candidates: Optional[List[Dict[str, Any]]] = None,
    npc_candidates: Optional[List[Dict[str, Any]]] = None,
    npc_releases_normalized: bool = False,
    limit: int = 45,
    include_player_visibility: bool = True,
) -> List[Dict[str, Any]]:
    """Build official Streamify editorial playlist tracks.

    Source of truth for both playlist detail and playlist cover selection.
    It uses Streamify release/stream data, not Billbowl chart entries.
    """
    playlist = playlist or {}
    player_artist = player_artist if player_artist is not None else await get_artist(artist_id)
    if player_releases is None:
        player_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).to_list(250)
    if npc_releases is None:
        npc_releases = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).to_list(300)
    if npc_by_id is None:
        npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(300)
        for n in npcs:
            world_engine.enrich_legacy_npc(n)
        npc_by_id = {n.get("id"): n for n in npcs if n.get("id")}

    items: List[Dict[str, Any]] = []
    current_week = int(current_week or 0)
    cover_payload_cache = cover_payload_cache if cover_payload_cache is not None else {}

    def _memoized_cover_payload(
        release: Dict[str, Any],
        *,
        track: Optional[Dict[str, Any]],
        artist_name: str,
    ) -> Dict[str, Any]:
        track_key = None
        if isinstance(track, dict):
            track_key = track.get("song_id") or track.get("id") or track.get("title")
        key = ("cover", release.get("id"), track_key, artist_name)
        cached = cover_payload_cache.get(key)
        if cached is None:
            cached = _cover_payload_from_release(release, track=track, artist_name=artist_name)
            cover_payload_cache[key] = cached
        return dict(cached)

    def _memoized_npc_template(release: Dict[str, Any], npc: Dict[str, Any]) -> Dict[str, Any]:
        artist_name = release.get("npc_name") or npc.get("name") or "—"
        key = ("npc-template", release.get("id"), artist_name)
        cached = cover_payload_cache.get(key)
        if cached is None:
            cached = release.get("cover_template") or streamify_world_v1.build_template_cover(
                release.get("id"), title=release.get("title"),
                artist_name=artist_name,
                genre=release.get("genre") or npc.get("genre") or "global",
                release_type=release.get("release_type") or "single",
            )
            cover_payload_cache[key] = cached
        return dict(cached)

    if active_pitch_map is None:
        accepted_pitch_rows = await db.playlist_pitches.find(
            {"artist_id": artist_id, "status": "accepted"},
            {"_id": 0},
        ).to_list(500)
        active_pitch_map = streamify_playlist_lifecycle.build_accepted_pitch_map(
            accepted_pitch_rows, current_week
        )


    if player_candidates is not None and npc_candidates is not None:
        for candidate in [*(player_candidates or []), *(npc_candidates or [])]:
            is_player = bool(candidate.get("is_player"))
            genres = set(candidate.get("genres") or [])
            npc = dict(candidate.get("npc") or {})
            if not _playlist_candidate_allowed(playlist, genres, npc if not is_player else None, is_player=is_player):
                continue
            score_info = _playlist_editorial_score(
                playlist=playlist,
                weekly_streams=int(candidate.get("weekly_streams") or 0),
                total_streams=int(candidate.get("total_streams") or 0),
                release_genres=genres,
                release_week=int(candidate.get("release_week") or 0),
                current_week=current_week,
                release_id=candidate.get("release_id"),
                artist_name=candidate.get("artist_name"),
                npc=npc,
                is_player=is_player,
                active_pitch_map=active_pitch_map if is_player else None,
            )
            score = float(score_info.get("score") or 0)
            item = dict(candidate.get("payload") or {})
            item.update({
                "playlist_fit_score": round(score, 2),
                "playlist_lifecycle": {k: v for k, v in score_info.items() if k not in {"score"}},
                "playlist_age_weeks": score_info.get("age_weeks"),
                "playlist_stage": score_info.get("stage"),
                "accepted_pitch": bool(score_info.get("accepted_pitch")) if is_player else False,
                "_score": score,
            })
            items.append(item)

        items.sort(key=lambda x: (-(x.get("_score") or 0), -(x.get("streams") or 0), str(x.get("title") or "")))
        public_limit = streamify_playlist_truth.public_track_limit(playlist, requested=limit)
        out_items = _diversify_playlist_tracks(items, playlist, limit=public_limit)
        out_items = _apply_headline_rotation_hardening(out_items, playlist, current_week=current_week)
        return streamify_playlist_truth.finalize_visible_tracks(out_items, items, limit=public_limit)

    for r in player_releases or []:
        rel_genres = _genre_tokens(r.get("genre"), r.get("genres"))
        if not _playlist_candidate_allowed(playlist, rel_genres, None, is_player=True):
            continue
        track_streams = int(r.get("total_streams") or r.get("weekly_streams") or 0)
        tracks = r.get("tracks") or []
        if not tracks:
            tracks = [{"title": r.get("title")}]
        for t in tracks:
            title = track_display_title(t) if isinstance(t, dict) else str(t or r.get("title") or "Untitled")
            track_row = t if isinstance(t, dict) else {}
            per, weekly_per = _player_track_stream_metrics(track_row, r, len(tracks))
            score_info = _playlist_editorial_score(
                playlist=playlist,
                weekly_streams=weekly_per,
                total_streams=per,
                release_genres=rel_genres,
                release_week=_release_week_value(r, current_week),
                current_week=current_week,
                release_id=r.get("id"),
                artist_name=(player_artist or {}).get("stage_name") or "Você",
                npc=player_artist or {},
                is_player=True,
                active_pitch_map=active_pitch_map,
            )
            score = float(score_info.get("score") or 0)
            items.append({
                "title": title,
                "artist": (player_artist or {}).get("stage_name") or "Você",
                "artist_id": artist_id,
                "is_player": True,
                "release_id": r.get("id"),
                "track_id": (t.get("song_id") or t.get("id") or title) if isinstance(t, dict) else title,
                "catalog_source": "player_releases",
                "catalog_release_canonical": True,
                "catalog_owner_id": artist_id,
                "cover_b64": r.get("cover_b64"),
                "cover_color": r.get("cover_color"),
                "cover_template": r.get("cover_template") or streamify_world_v1.build_template_cover(
                    r.get("id"), title=title,
                    artist_name=(player_artist or {}).get("stage_name"),
                    genre=r.get("genre") or "global",
                    release_type=r.get("release_type") or "single",
                ),
                "cover_source": r.get("cover_source"),
                "cover_asset_id": r.get("cover_asset_id"),
                "cover_image_url": r.get("cover_image_url"),
                "cover_asset": r.get("cover_asset"),
                **_memoized_cover_payload(
                    r, track=t, artist_name=(player_artist or {}).get("stage_name") or "Você",
                ),
                "streams": per,
                "duration_seconds": _duration_seconds(title),
                "playlist_fit_score": round(score, 2),
                "playlist_lifecycle": {k: v for k, v in score_info.items() if k not in {"score"}},
                "playlist_age_weeks": score_info.get("age_weeks"),
                "playlist_stage": score_info.get("stage"),
                "accepted_pitch": bool(score_info.get("accepted_pitch")),
                "_score": score,
            })

    for raw in npc_releases or []:
        r = dict(raw) if npc_releases_normalized else _merge_cover_fields(dict(raw), _npc_cover_fields(raw))
        npc = (npc_by_id or {}).get(r.get("npc_id")) or {}
        rel_genres = _genre_tokens(r.get("genre"), r.get("genres"), npc.get("genre"), npc.get("main_genre"), npc.get("secondary_genres"), npc.get("normalized_genres"))
        if not _playlist_candidate_allowed(playlist, rel_genres, npc, is_player=False):
            continue
        weekly = int(r.get("weekly_streams") or 0)
        total = int(r.get("total_streams") or weekly * 4 or 0)
        title = release_display_title(r, player_name=(player_artist or {}).get("stage_name"))
        score_info = _playlist_editorial_score(
            playlist=playlist,
            weekly_streams=weekly,
            total_streams=total,
            release_genres=rel_genres,
            # 2.1E: preserve seeded week 0.  Using ``or current_week`` here
            # makes old NPC releases brand-new forever and freezes viral/rising
            # playlists.
            release_week=_release_week_value(r, current_week),
            current_week=current_week,
            release_id=r.get("id"),
            artist_name=r.get("npc_name") or npc.get("name"),
            npc=npc,
            is_player=False,
            active_pitch_map=None,
        )
        score = float(score_info.get("score") or 0)
        items.append({
            "title": title,
            "artist": r.get("npc_name") or npc.get("name") or "—",
            "artist_id": npc.get("id") or r.get("npc_id"),
            "npc_id": r.get("npc_id") or npc.get("id"),
            "is_player": False,
            "release_id": r.get("id"),
            "track_id": r.get("lead_track_id") or r.get("id"),
            "catalog_source": "npc_releases",
            "catalog_release_canonical": True,
            "catalog_owner_id": r.get("npc_id") or npc.get("id"),
            "cover_b64": r.get("cover_b64"),
            "cover_color": r.get("cover_color") or npc.get("cover_color") or "#7B3CFF",
            "cover_template": _memoized_npc_template(r, npc),
            "cover_source": r.get("cover_source"),
            "cover_asset_id": r.get("cover_asset_id"),
            "cover_image_url": r.get("cover_image_url"),
            "cover_asset": r.get("cover_asset"),
            "streams": total,
            "duration_seconds": _duration_seconds(r.get("title") or title),
            "playlist_fit_score": round(score, 2),
            "playlist_lifecycle": {k: v for k, v in score_info.items() if k not in {"score"}},
            "playlist_age_weeks": score_info.get("age_weeks"),
            "playlist_stage": score_info.get("stage"),
            "accepted_pitch": False,
            "_score": score,
        })

    items.sort(key=lambda x: (-(x.get("_score") or 0), -(x.get("streams") or 0), str(x.get("title") or "")))
    public_limit = streamify_playlist_truth.public_track_limit(playlist, requested=limit)
    out_items = _diversify_playlist_tracks(items, playlist, limit=public_limit)
    out_items = _apply_headline_rotation_hardening(
        out_items,
        playlist,
        current_week=current_week,
    )

    # ``include_player_visibility`` remains in the signature for compatibility.
    # Player stature never hard-blocks a song, but only an active accepted pitch
    # owns a guaranteed public slot. Ordinary player songs keep score truth.
    return streamify_playlist_truth.finalize_visible_tracks(
        out_items,
        items,
        limit=public_limit,
    )


def _streamify_song_score(total_streams: int, weekly_streams: int, release_week: int, current_week: int) -> float:
    """Streamify popularity score for listener-facing music surfaces.

    This is intentionally not a chart formula. It powers Streamify sections like
    "Mais tocadas agora" from real saved streams/releases, while Billbowl remains
    the only official chart system.
    """
    age = max(0, int(current_week or 0) - int(release_week or 0))
    recency_bonus = max(0, 10 - age) * 750
    return float(max(0, weekly_streams) * 6 + max(0, total_streams) * 0.08 + recency_bonus)


async def _streamify_listener_rank(artist_id: str, *, npc_id: Optional[str] = None) -> Optional[int]:
    """Rank artists by monthly listeners for Streamify-only badges.

    This replaces old official-chart lookups on Streamify pages. It is a
    listener ranking, not an official chart position.
    """
    player = await get_artist(artist_id)
    rows: List[Dict[str, Any]] = []
    if player:
        rows.append({
            "is_player": True,
            "id": artist_id,
            "listeners": int(player.get("current_monthly_listeners") or player.get("monthly_listeners") or 0),
        })
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(500)
    for n in npcs:
        rows.append({
            "is_player": False,
            "id": n.get("id"),
            "listeners": int(n.get("current_monthly_listeners") or n.get("monthly_listeners") or n.get("fanbase") or 0),
        })
    for bg in background_artists.top_global_barrier_rows(artist_id):
        rows.append({
            "is_player": False,
            "id": bg.get("id"),
            "listeners": int(bg.get("current_monthly_listeners") or bg.get("monthly_listeners") or 0),
            "is_background_artist": True,
        })
    rows.sort(key=lambda r: r["listeners"], reverse=True)
    for i, r in enumerate(rows, start=1):
        if npc_id:
            if not r.get("is_player") and r.get("id") == npc_id:
                return i
        elif r.get("is_player"):
            return i
    return None


async def _build_streamify_popular_song_rows(
    artist_id: str,
    *,
    limit: int = 15,
    genres: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Build Streamify popular-song rows from real player/NPC releases.

    Uses saved release streams only: this is a streaming surface, not a chart.
    """
    state, artist, p_rel, npc_docs, npc_rel = await asyncio.gather(
        get_game_state(artist_id),
        get_artist(artist_id),
        db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).to_list(500),
        db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(500),
        db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(700).to_list(700),
    )
    week = int((state or {}).get("week") or 0)
    artist_name = (artist or {}).get("stage_name") or "Você"
    wanted_genres = {str(g).lower() for g in (genres or []) if g}

    rows: List[Dict[str, Any]] = []

    song_ids = [
        t.get("song_id")
        for r in p_rel
        for t in (r.get("tracks") or [])
        if t.get("song_id")
    ]
    song_docs = await db.songs.find({"id": {"$in": song_ids}}, {"_id": 0}).to_list(800) if song_ids else []
    songs_by_id = {s.get("id"): s for s in song_docs}

    for r in p_rel:
        tracks = r.get("tracks") or []
        n = max(1, len(tracks))
        genre = r.get("genre") or (artist or {}).get("primary_genre") or "global"
        genre_fit = (not wanted_genres) or (str(genre).lower() in wanted_genres)
        for i, t in enumerate(tracks):
            sdoc = songs_by_id.get(t.get("song_id")) or {}
            merged_t = {**sdoc, **t}
            total_per, weekly_per = _player_track_stream_metrics(merged_t, r, n)
            title = track_display_title(merged_t)
            score = _streamify_song_score(total_per, weekly_per, int(r.get("release_week") or 0), week)
            if not genre_fit:
                score *= 0.35
            rel_tpl = r.get("cover_template") or streamify_world_v1.build_template_cover(
                r.get("id"), title=title, artist_name=artist_name,
                genre=genre, release_type=r.get("release_type") or "single",
            )
            rows.append({
                "position": 0,
                "title": title,
                "artist": artist_name,
                "is_player": True,
                "release_id": r.get("id"),
                "song_id": t.get("song_id") or r.get("id"),
                "streams": weekly_per if weekly_per > 0 else total_per,
                "weekly_streams": weekly_per,
                "total_streams": total_per,
                "cover_b64": r.get("cover_b64"),
                "cover_color": r.get("cover_color") or rel_tpl.get("primary") or "#1DB954",
                "cover_template": rel_tpl,
                "cover_source": r.get("cover_source"),
                "cover_asset_id": r.get("cover_asset_id"),
                "cover_image_url": r.get("cover_image_url"),
                "cover_asset": r.get("cover_asset"),
                **_cover_payload_from_release(r, track=merged_t, artist_name=artist_name),
                "genre": genre,
                "duration_seconds": _duration_seconds(title),
                "source": "streamify_streams",
                "_score": score,
            })

    npc_by_id = {n.get("id"): n for n in npc_docs}
    for raw in npc_rel:
        r = _public_release_doc(
            _merge_cover_fields(dict(raw), _npc_cover_fields(raw)),
            player_name=artist_name,
        )
        npc = npc_by_id.get(r.get("npc_id")) or {}
        genre = r.get("genre") or npc.get("genre") or npc.get("main_genre") or "global"
        genre_fit = (not wanted_genres) or (str(genre).lower() in wanted_genres)
        tracks = list(r.get("tracks") or [])
        if not tracks and (r.get("release_type") or "single").lower() in {"album", "ep"}:
            try:
                tracks = await npc_tracklist_v1.ensure_npc_tracklist(db, r)
            except Exception:
                tracks = []
        if not tracks:
            tracks = [{"title": r.get("display_title") or r.get("title"), "song_id": r.get("id"), "order": 1}]
        n = max(1, len(tracks))
        total = int(r.get("total_streams") or int(r.get("weekly_streams") or 0) * max(4, min(12, week or 4)))
        weekly = int(r.get("weekly_streams") or 0)
        total_per = int(total / n)
        weekly_per = int(weekly / n)
        base_score = _streamify_song_score(total_per, weekly_per, int(r.get("release_week") or 0), week)
        if not genre_fit:
            base_score *= 0.35
        fallback_feats = []
        if r.get("featured_player") and artist_name:
            fallback_feats.append(artist_name)
        for t in tracks[:30]:
            title = track_display_title(t, fallback_feat_names=fallback_feats)
            tpl = r.get("cover_template") or streamify_world_v1.build_template_cover(
                r.get("id"), title=title,
                artist_name=r.get("npc_name") or npc.get("name"),
                genre=genre, release_type=r.get("release_type") or "single",
            )
            rows.append({
                "position": 0,
                "title": title,
                "artist": r.get("npc_name") or npc.get("name") or "—",
                "npc_id": r.get("npc_id"),
                "is_player": False,
                "release_id": r.get("id"),
                "song_id": t.get("song_id") or r.get("id"),
                "streams": weekly_per if weekly_per > 0 else total_per,
                "weekly_streams": weekly_per,
                "total_streams": total_per,
                "cover_b64": r.get("cover_b64"),
                "cover_color": r.get("cover_color") or tpl.get("primary") or "#7B3CFF",
                "cover_template": tpl,
                "cover_source": r.get("cover_source"),
                "cover_asset_id": r.get("cover_asset_id"),
                "cover_image_url": r.get("cover_image_url"),
                "cover_asset": r.get("cover_asset"),
                **_cover_payload_from_release(
                    r, track=t, artist_name=r.get("npc_name") or npc.get("name") or "—",
                ),
                "genre": genre,
                "duration_seconds": _duration_seconds(title),
                "source": "streamify_streams",
                "_score": base_score,
            })

    rows.sort(key=lambda x: (x.get("_score", 0), x.get("total_streams", 0)), reverse=True)
    return _dedupe_ranked_song_rows(rows, limit=limit)


def _dedupe_ranked_song_rows(rows: List[Dict[str, Any]], *, limit: int) -> List[Dict[str, Any]]:
    """Keep the strongest visible row for each exact song title.

    Catalog ownership is not changed; this is only a ranking-surface guard so
    two artists with the same exact title do not appear together in one Top
    Songs list.
    """
    out: List[Dict[str, Any]] = []
    seen = set()
    for row in rows:
        # The same exact song title should not appear twice on one visible
        # Streamify ranking, even when two different artists own it. Keep the
        # stronger row and let the lower-scoring duplicate fall below the
        # surface. The catalog remains untouched.
        key = " ".join(str(row.get("title") or "").strip().casefold().split())
        if key in seen:
            continue
        seen.add(key)
        row = dict(row)
        row.pop("_score", None)
        row["position"] = len(out) + 1
        out.append(row)
        if len(out) >= max(1, min(100, int(limit or 15))):
            break
    return out


async def _cached_streamify_popular_song_rows(artist_id: str) -> List[Dict[str, Any]]:
    state = await get_game_state(artist_id)
    week = int((state or {}).get("week") or 0)
    key = f"popular-songs:{artist_id}:{week}"

    async def _build() -> Dict[str, Any]:
        return {"rows": await _build_streamify_popular_song_rows(artist_id, limit=100)}

    payload, _cache_hit, _coalesced = await _POPULAR_SONGS_CACHE.get_or_create(key, _build)
    return list(payload.get("rows") or [])




def _prepare_playlist_source_candidates(
    artist_id: str,
    *,
    artist: Dict[str, Any],
    player_releases: List[Dict[str, Any]],
    npc_releases: List[Dict[str, Any]],
    npc_by_id: Dict[str, Dict[str, Any]],
    current_week: int,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Normalize playlist candidates once instead of 22 times per library build.

    Playlist-specific eligibility and scoring remain inside
    ``_build_editorial_playlist_tracks``. Only stable release/track formatting,
    genre tokenization and cover payload work are shared.
    """
    player_name = str((artist or {}).get("stage_name") or "Você")
    cover_payload_cache: Dict[tuple, Dict[str, Any]] = {}
    player_candidates: List[Dict[str, Any]] = []
    npc_candidates: List[Dict[str, Any]] = []

    for release in player_releases or []:
        genres = _genre_tokens(release.get("genre"), release.get("genres"))
        tracks = release.get("tracks") or [{"title": release.get("title")}]
        release_week = _release_week_value(release, current_week)
        for track in tracks:
            track_row = track if isinstance(track, dict) else {}
            total_per_track, weekly_per_track = _player_track_stream_metrics(track_row, release, len(tracks))
            title = track_display_title(track) if isinstance(track, dict) else str(track or release.get("title") or "Untitled")
            track_key = (track.get("song_id") or track.get("id") or title) if isinstance(track, dict) else title
            cover_key = ("cover", release.get("id"), track_key, player_name)
            cover_payload = cover_payload_cache.get(cover_key)
            if cover_payload is None:
                cover_payload = _cover_payload_from_release(release, track=track, artist_name=player_name)
                cover_payload_cache[cover_key] = cover_payload
            payload = {
                "title": title,
                "artist": player_name,
                "artist_id": artist_id,
                "is_player": True,
                "release_id": release.get("id"),
                "track_id": track_key,
                "catalog_source": "player_releases",
                "catalog_release_canonical": True,
                "catalog_owner_id": artist_id,
                "cover_b64": release.get("cover_b64"),
                "cover_color": release.get("cover_color"),
                "cover_template": release.get("cover_template") or streamify_world_v1.build_template_cover(
                    release.get("id"), title=title, artist_name=player_name,
                    genre=release.get("genre") or "global",
                    release_type=release.get("release_type") or "single",
                ),
                "cover_source": release.get("cover_source"),
                "cover_asset_id": release.get("cover_asset_id"),
                "cover_image_url": release.get("cover_image_url"),
                "cover_asset": release.get("cover_asset"),
                **dict(cover_payload),
                "streams": total_per_track,
                "duration_seconds": _duration_seconds(title),
            }
            player_candidates.append({
                "genres": genres,
                "weekly_streams": weekly_per_track,
                "total_streams": total_per_track,
                "release_week": release_week,
                "release_id": release.get("id"),
                "artist_name": player_name,
                "npc": artist or {},
                "is_player": True,
                "payload": payload,
            })

    for release in npc_releases or []:
        npc = (npc_by_id or {}).get(release.get("npc_id")) or {}
        genres = _genre_tokens(
            release.get("genre"), release.get("genres"), npc.get("genre"),
            npc.get("main_genre"), npc.get("secondary_genres"), npc.get("normalized_genres"),
        )
        weekly = int(release.get("weekly_streams") or 0)
        total = int(release.get("total_streams") or weekly * 4 or 0)
        title = release_display_title(release, player_name=player_name)
        npc_name = str(release.get("npc_name") or npc.get("name") or "—")
        template_key = ("npc-template", release.get("id"), npc_name)
        template = cover_payload_cache.get(template_key)
        if template is None:
            template = release.get("cover_template") or streamify_world_v1.build_template_cover(
                release.get("id"), title=release.get("title"), artist_name=npc_name,
                genre=release.get("genre") or npc.get("genre") or "global",
                release_type=release.get("release_type") or "single",
            )
            cover_payload_cache[template_key] = template
        payload = {
            "title": title,
            "artist": npc_name,
            "artist_id": npc.get("id") or release.get("npc_id"),
            "npc_id": release.get("npc_id") or npc.get("id"),
            "is_player": False,
            "release_id": release.get("id"),
            "track_id": release.get("lead_track_id") or release.get("id"),
            "catalog_source": "npc_releases",
            "catalog_release_canonical": True,
            "catalog_owner_id": release.get("npc_id") or npc.get("id"),
            "cover_b64": release.get("cover_b64"),
            "cover_color": release.get("cover_color") or npc.get("cover_color") or "#7B3CFF",
            "cover_template": dict(template),
            "cover_source": release.get("cover_source"),
            "cover_asset_id": release.get("cover_asset_id"),
            "cover_image_url": release.get("cover_image_url"),
            "cover_asset": release.get("cover_asset"),
            "streams": total,
            "duration_seconds": _duration_seconds(release.get("title") or title),
        }
        npc_candidates.append({
            "genres": genres,
            "weekly_streams": weekly,
            "total_streams": total,
            "release_week": _release_week_value(release, current_week),
            "release_id": release.get("id"),
            "artist_name": npc_name,
            "npc": npc,
            "is_player": False,
            "payload": payload,
        })

    return player_candidates, npc_candidates


async def _playlist_source_snapshot(
    artist_id: str,
    *,
    artist: Optional[Dict[str, Any]] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Load the shared Streamify playlist source set once per save/week.

    Playlist library and playlist detail previously repeated the same four
    Mongo reads and normalized every NPC release independently. A short-lived,
    week-keyed snapshot preserves source truth while coalescing adjacent reads.
    """
    if artist is None or state is None:
        loaded_artist, loaded_state = await asyncio.gather(
            get_artist(artist_id),
            get_game_state(artist_id),
        )
        artist = artist if artist is not None else loaded_artist
        state = state if state is not None else loaded_state
    week = int((state or {}).get("week") or 0)
    primary_genre = str((artist or {}).get("primary_genre") or "Pop")
    key = f"playlist-sources:{artist_id}:{week}"

    async def _build() -> Dict[str, Any]:
        player_releases, raw_npc_releases, npcs, accepted_pitch_rows = await asyncio.gather(
            db.releases.find(
                {"artist_id": artist_id, "status": "released"}, {"_id": 0}
            ).to_list(250),
            db.npc_releases.find(
                {"artist_id": artist_id}, {"_id": 0}
            ).sort("release_week", -1).to_list(300),
            db.npc_artists.find(
                {"artist_id": artist_id}, {"_id": 0}
            ).to_list(300),
            db.playlist_pitches.find(
                {"artist_id": artist_id, "status": "accepted"}, {"_id": 0}
            ).to_list(500),
        )
        for npc in npcs:
            world_engine.enrich_legacy_npc(npc)
        npc_releases = [
            _merge_cover_fields(dict(raw), _npc_cover_fields(raw))
            for raw in raw_npc_releases
        ]
        npc_by_id = {npc.get("id"): npc for npc in npcs if npc.get("id")}
        npc_by_name = {
            str(npc.get("name") or npc.get("display_name") or "").strip().lower(): npc
            for npc in npcs
            if npc.get("name") or npc.get("display_name")
        }
        active_pitch_map = streamify_playlist_lifecycle.build_accepted_pitch_map(
            accepted_pitch_rows, week
        )
        player_candidates, npc_candidates = _prepare_playlist_source_candidates(
            artist_id,
            artist=artist or {},
            player_releases=player_releases,
            npc_releases=npc_releases,
            npc_by_id=npc_by_id,
            current_week=week,
        )
        return {
            "artist": artist or {},
            "state": state or {},
            "week": week,
            "primary_genre": primary_genre,
            "player_releases": player_releases,
            "npc_releases": npc_releases,
            "npcs": npcs,
            "npc_by_id": npc_by_id,
            "npc_by_name": npc_by_name,
            "active_pitch_map": active_pitch_map,
            "player_playlist_candidates": player_candidates,
            "npc_playlist_candidates": npc_candidates,
        }

    payload, cache_hit, coalesced = await _PLAYLIST_SOURCE_CACHE.get_or_create(key, _build)
    payload["source_cache"] = {
        "model": "3.0D5.4-playlist-source-prepared-v2",
        "cache_hit": cache_hit,
        "coalesced": coalesced,
    }
    return payload


def invalidate_streamify_read_models(artist_id: Optional[str] = None) -> None:
    """Invalidate derived Streamify caches without touching authoritative data."""
    if artist_id:
        prefixes = (
            f"playlist-library:{artist_id}:",
            f"playlist-sources:{artist_id}:",
            f"playlist-detail:{artist_id}:",
            f"popular-songs:{artist_id}:",
            f"top-artists:{artist_id}:",
            f"new-releases:{artist_id}:",
            f"streamify-home:{artist_id}:",
        )
        for cache, prefix in (
            (_PLAYLIST_LIBRARY_CACHE, prefixes[0]),
            (_PLAYLIST_SOURCE_CACHE, prefixes[1]),
            (_PLAYLIST_DETAIL_CACHE, prefixes[2]),
            (_POPULAR_SONGS_CACHE, prefixes[3]),
            (_TOP_ARTISTS_CACHE, prefixes[4]),
            (_NEW_RELEASES_CACHE, prefixes[5]),
            (_STREAMIFY_HOME_CACHE, prefixes[6]),
        ):
            cache.invalidate(prefix=prefix)
        return
    for cache in (
        _PLAYLIST_LIBRARY_CACHE, _PLAYLIST_SOURCE_CACHE, _PLAYLIST_DETAIL_CACHE,
        _POPULAR_SONGS_CACHE, _TOP_ARTISTS_CACHE, _NEW_RELEASES_CACHE,
        _STREAMIFY_HOME_CACHE,
    ):
        cache.invalidate()


def _normalize_search(s: str) -> str:
    """Lowercase + strip accents/diacritics for accent-insensitive matching."""
    import unicodedata
    s = (s or "").strip().lower()
    nfkd = unicodedata.normalize("NFD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


class PromoteRequest(BaseModel):
    artist_id: str
    release_id: str
    playlist_id: str
    pitch_note: Optional[str] = ""
    request_id: Optional[str] = None


@router.get("/world/editorial-playlists")
async def editorial_playlists():
    return {"playlists": EDITORIAL_PLAYLISTS, "cost_factor": PITCH_COST_PER_REACH_M, "organic_curation_cost": 0, "paid_pitch_guarantees_acceptance": False, "paid_pitch_model": "expensive_paid_consideration"}


@router.post("/world/promote")
async def world_promote(payload: PromoteRequest):
    artist = await get_artist(payload.artist_id)
    state = await get_game_state(payload.artist_id)
    if not artist or not state:
        raise HTTPException(404, "Artist not found")
    release = await db.releases.find_one({"id": payload.release_id, "artist_id": payload.artist_id}, {"_id": 0})
    if not release:
        raise HTTPException(404, "Release not found")
    pl = next((p for p in EDITORIAL_PLAYLISTS if p["id"] == payload.playlist_id), None)
    if not pl:
        raise HTTPException(404, "Playlist not found")

    explicit_request_id = str(payload.request_id or "").strip()
    request_id = explicit_request_id[:96] if explicit_request_id else hashlib.sha256(
        f"playlist-pitch|{payload.artist_id}|{payload.release_id}|{payload.playlist_id}|{int(state.get('week', 1))}".encode("utf-8")
    ).hexdigest()[:24]
    existing_pitch = await db.playlist_pitches.find_one(
        {"artist_id": payload.artist_id, "request_id": request_id}, {"_id": 0}
    )
    if not existing_pitch:
        # A pitch to the same release/playlist in the same week is one business
        # action. This also protects manual retries made after a lost response.
        existing_pitch = await db.playlist_pitches.find_one(
            {
                "artist_id": payload.artist_id,
                "release_id": payload.release_id,
                "playlist_id": payload.playlist_id,
                "pitched_week": int(state.get("week", 1)),
            },
            {"_id": 0},
        )
    if existing_pitch:
        return {"ok": True, "replayed": True, "pitch": strip_id(existing_pitch)}

    payment_key = f"playlist-pitch:{payload.artist_id}:{request_id}"
    existing_payment = await db.finance_transactions.find_one(
        {"artist_id": payload.artist_id, "idempotency_key": payment_key, "status": "completed"},
        {"_id": 0, "id": 1, "status": 1},
    )
    cost = int(pl["reach"] / 1_000_000 * PITCH_COST_PER_REACH_M)
    if state["money"] < cost and not existing_payment:
        raise HTTPException(400, f"Saldo insuficiente: precisa ${cost}")

    # Playlist Pitching V1 — quality + hype + fame + momentum + genre fit
    # with NPC competition pressure for big playlists.
    pending_for_pl = await db.playlist_pitches.count_documents(
        {"playlist_id": payload.playlist_id, "status": "pending"}
    )
    npc_comp = streamify_world_v1.npc_competition_for_playlist(
        pl, pending_pitches_for_playlist=pending_for_pl, week=state.get("week", 1)
    )
    score = streamify_world_v1.compute_pitch_acceptance(
        release=release, artist=artist, playlist=pl,
        npc_competition_score=npc_comp, current_week=state.get("week", 1),
    )
    chance = score["chance"]

    pitch = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"rising-star-playlist-pitch:{payload.artist_id}:{request_id}")),
        "request_id": request_id,
        "artist_id": payload.artist_id,
        "release_id": payload.release_id,
        "release_title": release["title"],
        "playlist_id": payload.playlist_id,
        "playlist_name": pl["name"],
        "playlist_reach": pl["reach"],
        "playlist_color": pl["color"],
        "cost": cost,
        "chance": chance,
        "fit_score": score.get("score", 0),
        "genre_fit": score.get("genre_fit", 0),
        "selectivity": score.get("selectivity", 0),
        "npc_competition": score.get("npc_competition", 0),
        "difficulty": score.get("difficulty", "Médio"),
        "reasons": score.get("reasons", []),
        "release_age_weeks": score.get("release_age_weeks"),
        "playlist_rotation": score.get("playlist_rotation"),
        "open_slots": score.get("open_slots"),
        "pitch_truth_signal": score.get("pitch_truth_signal"),
        "pitch_truth_multiplier": score.get("pitch_truth_multiplier"),
        "pitch_truth_cap": score.get("pitch_truth_cap"),
        "pitch_truth_model": score.get("pitch_truth_model"),
        "streamify_agent_version": score.get("streamify_agent_version"),
        "streamify_agent_decision": score.get("streamify_agent_decision"),
        "streamify_agent_metrics": score.get("streamify_agent_metrics"),
        "streamify_agent_warnings": score.get("streamify_agent_warnings"),
        "placement_duration_weeks": streamify_playlist_lifecycle.pitch_duration_for_playlist(pl["id"]),
        "status": "pending",
        "pitched_week": state["week"],
        "result_week": None,
        "streams_boost": 0,
        "note": (payload.pitch_note or "")[:200],
        "created_at": now_utc(),
    }
    # Central economy authority owns the debit + ledger. A bad but affordable
    # pitch remains allowed; the player assumes the consequence of low odds.
    try:
        tx = await economy_service.apply_transaction(
            payload.artist_id,
            int(state["week"]),
            "expense",
            cost,
            f"Pitch: {pl['name']}",
            category="promoted_pitch",
            related_release_id=payload.release_id,
            metadata={
                "source_system": "streamify",
                "playlist_id": payload.playlist_id,
                "playlist_name": pl["name"],
                "acceptance_chance": chance,
                "fit_score": score.get("score", 0),
                "request_id": request_id,
                "integrity_version": "3.0D5.5F5C",
            },
            idempotency_key=payment_key,
            domain="playlist",
            action="editorial_pitch",
            release=release,
        )
    except economy_service.InsufficientFunds as exc:
        raise HTTPException(400, str(exc))
    pitch["economy_transaction_id"] = tx.get("id")
    pitch["economy_integrity_version"] = "3.0D5.5F5C"
    # Forward-recovery saga: if persistence fails after the debit, retrying the
    # same request reuses the canonical transaction and the deterministic pitch
    # id, then completes this upsert without a second charge.
    pitch_insert = {
        key: value
        for key, value in pitch.items()
        if key != "economy_transaction_id"
    }
    await db.playlist_pitches.update_one(
        {"artist_id": payload.artist_id, "request_id": request_id},
        {
            "$setOnInsert": pitch_insert,
            "$set": {"economy_transaction_id": tx.get("id")},
        },
        upsert=True,
    )
    persisted = await db.playlist_pitches.find_one(
        {"artist_id": payload.artist_id, "request_id": request_id}, {"_id": 0}
    ) or pitch

    invalidate_streamify_read_models(payload.artist_id)
    return {"ok": True, "replayed": False, "pitch": strip_id(persisted)}


@router.get("/world/promotions/{artist_id}")
async def world_promotions(artist_id: str):
    pitches = await db.playlist_pitches.find({"artist_id": artist_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"pitches": [strip_id(p) for p in pitches]}


class _TestPitchResolveRequest(BaseModel):
    artist_id: str
    pitch_id: str
    outcome: str  # "accept" | "reject"


@router.post("/_test/playlist-pitch/resolve")
async def _test_playlist_pitch_resolve(req: _TestPitchResolveRequest):
    if req.outcome not in ("accept", "reject"):
        raise HTTPException(400, "outcome must be 'accept' or 'reject'")
    # Full local QA creates explicitly isolated test saves. Those saves may use
    # deterministic hooks even when the developer's normal .env keeps global
    # test hooks disabled; real player saves remain unreachable.
    hook_artist = await db.artists.find_one(
        {"id": req.artist_id},
        {"_id": 0, "is_test": 1, "source": 1},
    )
    isolated_test_save = bool(
        hook_artist
        and (
            hook_artist.get("is_test") is True
            or hook_artist.get("source") == "automated_test"
        )
    )
    if not _test_hooks_enabled() and not isolated_test_save:
        raise HTTPException(404, "Not found")
    p = await db.playlist_pitches.find_one({"id": req.pitch_id, "artist_id": req.artist_id}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Pitch not found")
    if p.get("status") != "pending":
        raise HTTPException(400, f"Pitch already resolved: {p.get('status')}")
    state = await get_game_state(req.artist_id) or {"week": 1}
    week = state["week"]
    if req.outcome == "reject":
        await db.playlist_pitches.update_one(
            {"id": req.pitch_id},
            {"$set": {"status": "rejected", "result_week": week, "streams_boost": 0}},
        )
        invalidate_streamify_read_models(req.artist_id)
        return {"ok": True, "status": "rejected"}
    # Accept path — same math as process_pitches.
    rel = await db.releases.find_one({"id": p["release_id"]}, {"_id": 0}) or {}
    prev_pitches = int(rel.get("playlist_boost_pitches", 0))
    diminish = max(0.35, 0.7 ** prev_pitches)
    reach_factor = min(0.40, p["playlist_reach"] / 30_000_000.0)
    mult_gain = round(max(0.04, reach_factor * 0.6) * diminish, 4)
    new_mult = round(float(rel.get("playlist_boost_multiplier", 1.0) or 1.0) + mult_gain, 4)
    new_mult = min(new_mult, 1.8)
    duration = streamify_playlist_lifecycle.pitch_duration_for_playlist(p.get("playlist_id"))
    placement = streamify_playlist_impact.make_pitch_placement(
        p, week=week, duration_weeks=duration, multiplier_gain=mult_gain
    )
    lump = int(p["playlist_reach"] * 0.0035)  # deterministic lump (no random)
    await db.releases.update_one(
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
    await db.playlist_pitches.update_one(
        {"id": req.pitch_id},
        {"$set": {
            "status": "accepted", "result_week": week,
            "streams_boost": lump,
            "multiplier_gain": mult_gain,
            "placement_duration_weeks": duration,
            "placement_active_until": week + duration,
            "placement_impact_model": "streamify_playlist_impact_v1_4b",
        }},
    )
    invalidate_streamify_read_models(req.artist_id)
    return {"ok": True, "status": "accepted", "multiplier_gain": mult_gain, "streams_boost": lump}


@router.get("/world/search/{artist_id}")
async def world_search(artist_id: str, q: str = "", limit: int = 25):
    """Global Streamify search.

    Matches against the player + every NPC in this save's full roster
    (not only Top 100). Case- and accent-insensitive.
    """
    needle = _normalize_search(q)
    if not needle:
        return {"artists": [], "playlists": [], "query": q}

    out: List[Dict[str, Any]] = []

    # Player
    player = await get_artist(artist_id)
    if player:
        for field in (player.get("stage_name", ""),):
            if needle in _normalize_search(field):
                out.append({
                    "is_player": True,
                    "id": player["id"],
                    "npc_id": None,
                    "name": player.get("stage_name"),
                    "display_name": player.get("stage_name"),
                    "main_genre": player.get("primary_genre"),
                    "home_market": player.get("home_market"),
                    "monthly_listeners": int(player.get("monthly_listeners") or 0),
                    "tier": "player",
                    "avatar_external_url": None,
                    "bio_image_external_url": None,
                    "cover_color": "#1DB954",
                    "profile_b64": player.get("profile_image_b64"),
                })
                break

    # NPCs — pull all 230 once; the corpus is small.
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(500)
    for n in npcs:
        candidates = [
            n.get("name"),
            n.get("display_name"),
            n.get("slug"),
            n.get("dev_name"),
        ]
        if not any(needle in _normalize_search(c) for c in candidates if c):
            continue
        out.append({
            "is_player": False,
            "id": n.get("id"),
            "npc_id": n.get("id"),
            "name": n.get("display_name") or n.get("name"),
            "display_name": n.get("display_name") or n.get("name"),
            "main_genre": n.get("main_genre") or n.get("genre"),
            "home_market": n.get("home_market"),
            "monthly_listeners": int(n.get("monthly_listeners") or 0),
            "tier": _npc_career_tier(n),
            "base_tier": _npc_career_tier(n),
            "commercial_tier": str((_npc_reality(n).get("commercial_power") or {}).get("tier") or "mid"),
            "raw_tier": n.get("tier"),
            "tier_weight": n.get("base_tier_weight") or n.get("tier_weight") or npc_world_consistency.tier_weight_for(n.get("tier"), n.get("career_tier")),
            "avatar_external_url": n.get("avatar_external_url"),
            "bio_image_external_url": n.get("bio_image_external_url"),
            "cover_color": n.get("cover_color"),
            "profile_b64": None,
        })

    # Rank: exact-startswith first, then by tier importance, then listeners.
    tier_rank = {"legend": 0, "superstar": 1, "established": 2, "big": 3,
                 "mid": 4, "emerging": 5, "player": 6}

    def _key(r: Dict[str, Any]):
        nm = _normalize_search(r.get("name", ""))
        starts = 0 if nm.startswith(needle) else 1
        tier_key = r.get("tier", "mid")
        return (starts, tier_rank.get(tier_key, 9),
                -int(r.get("tier_weight") or 0),
                -int(r.get("monthly_listeners") or 0))

    out.sort(key=_key)

    # Streamify V1.2 — playlists are searchable too. Match by name, genre tag,
    # category, mood. Returns up to 10 playlist results separately so the
    # client can render them in their own section.
    playlists: List[Dict[str, Any]] = []
    for p in EDITORIAL_PLAYLISTS:
        bag = [p.get("name", ""), p.get("description", ""), p.get("mood", ""),
               p.get("market") or "", *(p.get("genres") or [])]
        if any(needle in _normalize_search(str(x)) for x in bag if x):
            playlists.append({
                "id": p["id"],
                "slug": p["id"],
                "name": p["name"],
                "description": p.get("description"),
                "color": p.get("color"),
                "genres": p.get("genres", []),
                "genre_tags": p.get("genres", []),
                "followers": p.get("followers"),
                "reach": p.get("reach"),
                "mood": p.get("mood"),
                "difficulty": p.get("difficulty"),
                "market": p.get("market"),
                "result_type": "playlist",
            })
    # Stable order: bigger reach first.
    playlists.sort(key=lambda p: -(p.get("reach") or 0))

    return {
        "artists": out[: max(1, min(50, limit))],
        "playlists": playlists[:10],
        "query": q,
    }


@router.get("/world/playlists/{artist_id}")
async def world_playlists(artist_id: str):
    """Streamify Home playlists.

    This surface is no longer chart-backed. It returns the 22 official
    Streamify editorial playlists with representative artist-photo covers.
    Every playlist preserves the canonical cover contract fields
    cover_artist_id, cover_artist_name, cover_artist_avatar_url and
    cover_artist_bio_image_url produced by world_playlist_library.
    Billbowl remains the only official chart app.
    """
    library = await world_playlist_library(artist_id)
    playlists = list(library.get("playlists") or [])
    return {
        "playlists": playlists,
        "week": int(library.get("week") or 0),
        "source": "editorial_playlists_v1",
        "performance": library.get("performance"),
    }


@router.get("/world/artist-page/{artist_id}")
async def world_artist_page(artist_id: str, npc_id: Optional[str] = None):
    """Aggregated data for the Streamify-style public artist profile.
    If npc_id is provided, returns the NPC's public page; otherwise returns the PLAYER's."""
    artist = await get_artist(artist_id)
    if not artist:
        raise HTTPException(404, "Artist not found")
    state = await get_game_state(artist_id)
    _state_week = state["week"] if state else 0  # noqa: F841 (kept for parity)

    # NPC PUBLIC PAGE branch
    if npc_id:
        npc = await db.npc_artists.find_one({"id": npc_id, "artist_id": artist_id}, {"_id": 0})
        if not npc:
            raise HTTPException(404, "NPC artist not found")
        # Enrich legacy NPCs with roster-driven fields (images, defaults).
        world_engine.enrich_legacy_npc(npc)
        rels = await db.npc_releases.find({"artist_id": artist_id, "npc_id": npc_id}, {"_id": 0}).sort("release_week", -1).to_list(50)
        # Legacy NPC releases may not have saved asset-pool covers yet; attach
        # deterministic asset fields for all outgoing artist-page release cards.
        rels = [
            _public_release_doc(_merge_cover_fields(r, _npc_cover_fields(r)), player_name=artist.get("stage_name"))
            for r in rels
        ]
        # Streamify listener rank, not a Billbowl/chart position.
        rank_now = await _streamify_listener_rank(artist_id, npc_id=npc_id)
        movement = "="
        # Popular songs (NPC) — canonical cover identity using release_id.
        songs = []
        for r in rels:
            tpl = r.get("cover_template") or streamify_world_v1.build_template_cover(
                r["id"], title=r["title"], artist_name=npc.get("name"),
                genre=r.get("genre") or npc.get("genre") or "global",
                release_type=r.get("release_type") or "single",
            )
            item = {
                "title": r.get("display_title") or r["title"],
                "release_id": r["id"],
                "song_id": r["id"],
                "release_title": r.get("display_title") or r["title"],
                "release_type": r.get("release_type", "single"),
                "streams": r.get("weekly_streams", 0) * 6 + r.get("total_streams", 0),
                "cover_b64": r.get("cover_b64"),
                "cover_color": r.get("cover_color") or tpl["primary"],
                "cover_template": tpl,
                **_cover_payload_from_release(r, artist_name=npc.get("name")),
                "genre": r.get("genre") or npc.get("genre"),
                "artist": npc.get("name"),
                "explicit": False,
                "week": r.get("release_week", 0),
            }
            songs.append(_merge_cover_fields(item, _npc_cover_fields(r)))
        songs.sort(key=lambda x: x["streams"], reverse=True)
        # Similar (other npcs)
        all_npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(50)
        similar = []
        for n in all_npcs:
            if n.get("id") == npc_id:
                continue
            world_engine.enrich_legacy_npc(n)
            similar.append(n)
        similar = similar[:8]
        npc_streams_total = sum(r.get("total_streams", r.get("weekly_streams", 0) * 8) for r in rels)

        # Player-owned songs where this NPC is credited as featured artist.
        player_owned_feats = []
        p_rel_for_feats = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).to_list(200)
        song_ids_for_feats = [
            t.get("song_id")
            for r0 in p_rel_for_feats
            for t in (r0.get("tracks") or [])
            if t.get("song_id")
        ]
        song_docs_for_feats = await db.songs.find({"id": {"$in": song_ids_for_feats}}, {"_id": 0}).to_list(300) if song_ids_for_feats else []
        song_by_id_for_feats = {s0.get("id"): s0 for s0 in song_docs_for_feats}
        npc_name_key = str(npc.get("name") or "").lower()
        for r0 in p_rel_for_feats:
            rel_tpl0 = r0.get("cover_template") or streamify_world_v1.build_template_cover(
                r0.get("id"), title=r0.get("title"), artist_name=artist.get("stage_name"),
                genre=r0.get("genre") or artist.get("primary_genre") or "global",
                release_type=r0.get("release_type") or "single",
            )
            for t0 in r0.get("tracks") or []:
                song_doc0 = song_by_id_for_feats.get(t0.get("song_id")) or {}
                feat_entries = t0.get("featured_artists") or song_doc0.get("featured_artists") or []
                matched = False
                for f0 in feat_entries:
                    if isinstance(f0, dict):
                        if f0.get("npc_id") == npc_id or str(f0.get("npc_name") or "").lower() == npc_name_key:
                            matched = True
                            break
                    elif str(f0 or "").lower() == npc_name_key:
                        matched = True
                        break
                if not matched:
                    continue
                t_for_display = dict(t0)
                t_for_display["featured_artists"] = feat_entries
                player_owned_feats.append({
                    "id": f"{r0.get('id')}:{t0.get('song_id') or t0.get('title')}",
                    "release_id": r0.get("id"),
                    "title": track_display_title(t_for_display),
                    "artist": artist.get("stage_name") or "Você",
                    "release_week": r0.get("release_week"),
                    "streams": int((r0.get("total_streams") or 0) / max(1, len(r0.get("tracks") or []))),
                    "cover_b64": r0.get("cover_b64"),
                    "cover_color": r0.get("cover_color") or rel_tpl0.get("primary"),
                    "cover_template": rel_tpl0,
                    **_cover_payload_from_release(r0, track=t_for_display, artist_name=artist.get("stage_name") or "Você"),
                })

        # PART 4 — Listener consistency: surface the NPC's canonical
        # monthly_listeners (set on seed from roster + bumped each week by
        # world_engine_sim). Falling back to fanbase*0.4 used to disagree
        # with /world/top-artists which always reads npc.monthly_listeners.
        npc_monthly = int(npc.get("monthly_listeners") or 0)
        if npc_monthly <= 0:
            # Defensive backfill: very old NPC docs from pre-v2 saves may not
            # carry monthly_listeners — derive once from fanbase.
            npc_monthly = int(npc.get("fanbase", 0) * 0.4)
        return {
            "is_npc": True,
            "artist": {
                "id": npc.get("id"),
                "slug": npc.get("slug"),
                "stage_name": npc["name"],
                "display_name": npc.get("display_name") or npc["name"],
                "primary_genre": npc.get("genre"),
                "main_genre": npc.get("main_genre") or npc.get("genre"),
                "normalized_genres": npc.get("normalized_genres") or npc_world_consistency.normalized_genres_for_artist(npc),
                "tier": npc.get("tier"),
                "base_tier": _npc_career_tier(npc),
                "career_tier": _npc_career_tier(npc),
                "commercial_tier": str((_npc_reality(npc).get("commercial_power") or {}).get("tier") or "mid"),
                "tier_weight": npc.get("base_tier_weight") or npc.get("tier_weight") or npc_world_consistency.tier_weight_for(npc.get("tier"), npc.get("career_tier")),
                "tier_rank": npc.get("tier_rank"),
                "home_market": npc.get("home_market"),
                "market_reach_initial": npc.get("market_reach_initial") or {},
                "fans": npc.get("fanbase", 0),
                "monthly_listeners": npc_monthly,
                "label": npc.get("label") or f"{npc.get('genre','Music')} Records",
                "debut_year": 2024 - max(0, 8 - (npc.get("popularity", 50) // 12)),
                # ---- Visual fields (roster-driven) ----
                "avatar_external_url": npc.get("avatar_external_url"),
                "banner_external_url": npc.get("banner_external_url"),
                "bio_image_external_url": npc.get("bio_image_external_url"),
                "avatar_asset": npc.get("avatar_asset"),
                "banner_asset": npc.get("banner_asset"),
                "default_cover_asset": npc.get("default_cover_asset"),
                "visual_palette": npc.get("visual_palette"),
                "cover_color": npc.get("cover_color"),
            },
            "total_streams": npc_streams_total,
            "monthly_listeners": npc_monthly,
            "popular_songs": songs[:5],
            "latest_release": rels[0] if rels else None,
            "albums": [r for r in rels if r.get("release_type") == "album"][:8],
            "singles_eps": [r for r in rels if r.get("release_type") in ("single", "ep")][:12],
            "similar_artists": similar,
            "appears_on": [],
            "featuring": player_owned_feats[:20],
            "verified": npc.get("popularity", 0) >= 60,
            "world_rank": rank_now,
            "country_rank": rank_now,  # approx
            "movement": movement,
            "country": npc.get("country") or npc.get("home_market") or "Global",
            "awards": [],
            "achievements": [],
            "peak_position": rank_now,
            # Image fields surfaced at top level for cards that don't dig into `artist`.
            "avatar_external_url": npc.get("avatar_external_url"),
            "banner_external_url": npc.get("banner_external_url"),
            "bio_image_external_url": npc.get("bio_image_external_url"),
            "avatar_asset": npc.get("avatar_asset"),
            "banner_asset": npc.get("banner_asset"),
            "default_cover_asset": npc.get("default_cover_asset"),
        }

    # PLAYER PAGE
    p_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).to_list(500)

    # Popular songs (player) — canonical cover identity using release_id.
    songs = []
    for r in p_releases:
        n = max(1, len(r.get("tracks", [])))
        rel_tpl = r.get("cover_template") or streamify_world_v1.build_template_cover(
            r["id"], title=r["title"], artist_name=artist.get("stage_name"),
            genre=r.get("genre") or artist.get("primary_genre") or "global",
            release_type=r.get("release_type") or "single",
        )
        for i, t in enumerate(r.get("tracks", [])):
            per, weekly_per = _player_track_stream_metrics(t, r, n)
            songs.append({
                "title": track_display_title(t),
                "release_id": r["id"],
                "song_id": t.get("song_id") or r["id"],
                "release_title": r["title"],
                "release_type": r.get("release_type", "single"),
                "streams": per,
                "weekly_streams": weekly_per,
                "cover_b64": r.get("cover_b64"),
                "cover_color": r.get("cover_color") or rel_tpl["primary"],
                "cover_template": rel_tpl,
                **_cover_payload_from_release(r, track=t, artist_name=artist.get("stage_name") or "Você"),
                "genre": r.get("genre"),
                "artist": artist.get("stage_name"),
                "explicit": r.get("explicit", False),
                "week": r.get("release_week", 0),
            })
    songs.sort(key=lambda s: s["streams"], reverse=True)

    albums = [r for r in p_releases if r.get("release_type") == "album"]
    singles_eps = [r for r in p_releases if r.get("release_type") in ("single", "ep")]
    latest = p_releases[0] if p_releases else None

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(50)
    enriched_npcs = []
    for n in npcs:
        world_engine.enrich_legacy_npc(n)
        enriched_npcs.append(n)
    same_genre = [n for n in enriched_npcs if n.get("genre") == artist.get("primary_genre")]
    other = [n for n in enriched_npcs if n.get("genre") != artist.get("primary_genre")]
    similar = (same_genre + other)[:8]

    accepted = await db.playlist_pitches.find({"artist_id": artist_id, "status": "accepted"}, {"_id": 0}).to_list(50)
    appears_on = [{"id": p["playlist_id"], "name": p["playlist_name"], "color": p["playlist_color"]} for p in accepted]

    # Streamify listener rank, not a Billbowl/chart position.
    world_rank = await _streamify_listener_rank(artist_id)
    movement = "="

    # Featured appearances: NPC-owned releases where the player is credited as feat.
    feat_rels_raw = await db.npc_releases.find({
        "artist_id": artist_id,
        "featured_player": True,
    }, {"_id": 0}).sort("release_week", -1).to_list(50)
    featuring = []
    for fr in feat_rels_raw:
        rr = _public_release_doc(_merge_cover_fields(fr, _npc_cover_fields(fr)), player_name=artist.get("stage_name"))
        featuring.append({
            "id": rr.get("id"),
            "release_id": rr.get("id"),
            "title": rr.get("display_title") or rr.get("title"),
            "artist": rr.get("npc_name") or "—",
            "release_week": rr.get("release_week"),
            "streams": int(rr.get("total_streams") or rr.get("weekly_streams") or 0),
            "cover_b64": rr.get("cover_b64"),
            "cover_color": rr.get("cover_color"),
            "cover_template": rr.get("cover_template"),
            "cover_source": rr.get("cover_source"),
            "cover_asset_id": rr.get("cover_asset_id"),
            "cover_image_url": rr.get("cover_image_url"),
            "cover_asset": rr.get("cover_asset"),
            **_cover_payload_from_release(rr, artist_name=rr.get("npc_name") or "—"),
        })

    # Achievements
    achievements = []
    if artist.get("fans", 0) >= 100_000:
        achievements.append({"title": "100K fãs", "icon": "trophy"})
    if artist.get("fans", 0) >= 1_000_000:
        achievements.append({"title": "1M fãs", "icon": "trophy"})
    if sum(r.get("total_streams", 0) for r in p_releases) >= 1_000_000:
        achievements.append({"title": "1M streams", "icon": "play-circle"})
    if sum(r.get("total_streams", 0) for r in p_releases) >= 10_000_000:
        achievements.append({"title": "10M streams", "icon": "star"})
    if world_rank and world_rank <= 10:
        achievements.append({"title": "Top 10 mundial", "icon": "medal"})
    awards = []
    if len(p_releases) >= 1:
        awards.append({"name": "Debut Release", "year": 2026})

    bio = artist.get("bio_custom") or f"{artist['stage_name']} é um artista de {artist.get('primary_genre','música')} que está construindo um império musical desde 2026. Já acumula {sum(r.get('total_streams', 0) for r in p_releases):,} streams e {artist.get('fans', 0):,} fãs ao redor do mundo."

    # Resolve artist pick: use chosen release if set, else latest
    pick_id = artist.get("artist_pick_release_id")
    artist_pick = None
    if pick_id:
        pr = next((r for r in p_releases if r.get("id") == pick_id), None)
        if pr:
            artist_pick = strip_id(pr)
    if artist_pick is None and latest:
        artist_pick = strip_id(latest)

    # Clips
    clips_raw = await db.clips.find({"artist_id": artist_id}, {"_id": 0}).sort("created_at", -1).to_list(12)

    return {
        "is_npc": False,
        "artist": strip_id(artist),
        "total_streams": sum(r.get("total_streams", 0) for r in p_releases),
        "monthly_listeners": artist.get("monthly_listeners", 0),
        "popular_songs": songs[:5],
        "latest_release": strip_id(latest) if latest else None,
        "albums": [strip_id(r) for r in albums[:12]],
        "singles_eps": [strip_id(r) for r in singles_eps[:20]],
        "similar_artists": [strip_id(n) for n in similar],
        "appears_on": appears_on[:12],
        "featuring": featuring,
        "verified": (artist.get("fans", 0) >= 1000) or (artist.get("fame", 0) >= 10),
        "peak_position": None,
        "world_rank": world_rank,
        "country_rank": world_rank,
        "movement": movement,
        "label": "Independent",
        "debut_year": 2026,
        "country": "Brasil",
        "bio": bio,
        "achievements": achievements,
        "awards": awards,
        "profile_image_b64": artist.get("profile_image_b64"),
        "banner_image_b64": artist.get("banner_image_b64"),
        "bio_image_b64": artist.get("bio_image_b64"),
        "social_links": artist.get("social_links") or {},
        "artist_pick": artist_pick,
        "clips": [strip_id(c) for c in clips_raw],
    }


@router.get("/world/release-detail/{release_id}")
async def world_release_detail(release_id: str):
    r = await db.releases.find_one({"id": release_id}, {"_id": 0})
    is_npc = False
    if not r:
        r = await db.npc_releases.find_one({"id": release_id}, {"_id": 0})
        is_npc = bool(r)
    if not r:
        raise HTTPException(404, "Release not found")
    if is_npc:
        r = _merge_cover_fields(r, _npc_cover_fields(r))

    artist = await get_artist(r["artist_id"])
    if is_npc:
        artist_name = r.get("npc_name") or "—"
    else:
        artist_name = artist["stage_name"] if artist else "—"

    # Resolve song titles (player releases only; NPC release stores its own title).
    song_ids = [t.get("song_id") for t in (r.get("tracks") or []) if t.get("song_id")]
    songs = await db.songs.find({"id": {"$in": song_ids}}, {"_id": 0}).to_list(50)
    songs_by_id = {s["id"]: s for s in songs}

    total_streams = int(r.get("total_streams") or 0)
    weekly = int(r.get("weekly_streams") or 0)
    n = max(1, len(r.get("tracks") or []))
    per = total_streams // n
    enriched_tracks: List[Dict[str, Any]] = []
    if is_npc:
        # Ensure NPC releases have a proper tracklist (lazy repair for legacy).
        import npc_tracklist_v1
        npc_tracks = await npc_tracklist_v1.ensure_npc_tracklist(db, r)
        for t in npc_tracks:
            enriched_tracks.append({
                "order": t["order"],
                "title": t["title"],
                "duration": t.get("duration") or "3:30",
                "streams": int(t.get("streams") or 0),
                "explicit": bool(t.get("explicit") or False),
                "featured_artists": t.get("featured_artists") or [],
                "display_title": t["title"],
                "replay_value": float(t.get("replay_value") or 1.0),
                **_cover_payload_from_release(r, track=t, artist_name=artist_name),
            })
    else:
        for i, t in enumerate(sorted(r.get("tracks") or [], key=lambda x: x.get("order", 0))):
            s = songs_by_id.get(t.get("song_id")) or {}
            featured = s.get("featured_artists") or []
            feat_names = [f.get("npc_name") for f in featured if f.get("npc_name")]
            track_total = int(t.get("total_streams") or s.get("total_streams") or per)
            track_weekly = int(t.get("weekly_streams") or s.get("weekly_streams") or 0)
            enriched_tracks.append({
                "song_id": t.get("song_id") or s.get("id"),
                "order": t.get("order", i + 1),
                "title": s.get("title") or t.get("title") or f"Track {i+1}",
                "duration": s.get("duration") or "3:30",
                "streams": track_total,
                "total_streams": track_total,
                "weekly_streams": track_weekly,
                "stream_share": float(t.get("stream_share") or 0.0),
                "explicit": r.get("explicit", False),
                "featured_artists": feat_names,
                "display_title": (s.get("title") or t.get("title") or f"Track {i+1}")
                                  + (f" (feat. {', '.join(feat_names)})" if feat_names else ""),
                "replay_value": float(t.get("replay_value") or s.get("replay_value") or 1.0),
                "quality_score": float(t.get("quality_score") or s.get("final_quality") or s.get("quality") or 0.0),
                "replay_score": float(t.get("replay_score") or 0.0),
                "hook_strength": float(t.get("hook_strength") or s.get("hook_strength") or 0.0),
                "skip_rate_estimate": float(t.get("skip_rate_estimate") or s.get("skip_rate_estimate") or 0.0),
                "completion_rate_estimate": float(t.get("completion_rate_estimate") or s.get("completion_rate_estimate") or 0.0),
                "is_lead": bool(t.get("is_lead")),
                "is_focus": bool(t.get("is_focus")),
                "prior_single": bool(t.get("prior_single")),
                "canonical_primary_release_id": t.get("canonical_primary_release_id") or s.get("canonical_primary_release_id"),
                "linked_release_ids": t.get("linked_release_ids") or s.get("linked_release_ids") or [],
                **_cover_payload_from_release(r, track={**s, **t}, artist_name=artist_name),
            })

    # Per-market revenue (gross) — gameplay rate, indie 88% net.
    region_breakdown = r.get("region_breakdown") or {}
    streams_by_market = {m: float(v or 0) for m, v in region_breakdown.items()}
    net_rev, gross_by_market = streamify_world_v1.compute_streaming_revenue(streams_by_market)

    # Accepted playlist placements (player releases only).
    placements: List[Dict[str, Any]] = []
    if not is_npc:
        async for p in db.playlist_pitches.find(
            {"release_id": release_id, "status": "accepted"},
            {"_id": 0, "playlist_id": 1, "playlist_name": 1, "playlist_color": 1,
             "playlist_reach": 1, "streams_boost": 1, "result_week": 1,
             "placement_duration_weeks": 1, "placement_active_until": 1,
             "multiplier_gain": 1, "placement_impact_model": 1},
        ):
            placements.append(p)

    # Ensure cover_template exists in payload.
    cover_template = r.get("cover_template") or streamify_world_v1.build_template_cover(
        r["id"], title=r.get("title"), artist_name=artist_name,
        genre=r.get("genre") or "global",
        release_type=r.get("release_type") or "single",
    )

    state = await get_game_state(r["artist_id"])
    cur_week = (state or {}).get("week", 0)
    weeks_since = max(0, cur_week - int(r.get("release_week") or cur_week))

    release_classification = release_catalog_agent.classify_release(
        r,
        current_week=int(cur_week or 0),
    )

    return {
        "release": strip_id(r),
        "artist_name": artist_name,
        "is_player": not is_npc,
        "tracks": enriched_tracks,
        "total_streams": total_streams,
        "weekly_streams": weekly,
        "peak_streams": int(r.get("peak_streams") or weekly),
        "weeks_since_release": weeks_since,
        "weeks_charted": int(r.get("weeks_charted") or 0),
        "revenue": round(float(r.get("revenue") or 0), 2),
        "net_revenue_estimate": net_rev,
        "revenue_by_market": gross_by_market,
        "playlist_placements": placements,
        "playlist_impact_multiplier": r.get("playlist_impact_multiplier", 1.0),
        "playlist_impact_streams": int(r.get("playlist_impact_streams") or 0),
        "playlist_impact_breakdown": r.get("playlist_impact_breakdown") or [],
        "cover_template": cover_template,
        "cover_source": r.get("cover_source"),
        "cover_asset_id": r.get("cover_asset_id"),
        "cover_image_url": r.get("cover_image_url"),
        "cover_asset": r.get("cover_asset"),
        "release_classification": release_classification,
        "release_catalog_agent_version": release_classification.get("release_catalog_agent_version"),
        **_cover_payload_from_release(r, artist_name=artist_name),
        # Future-ready optional fields (read by upcoming Billbowl pass).
        "chart_eligible": True,
        "streamify_rank": int(r.get("streamify_rank") or 0),
    }


def _top_artists_payload_for_limit(payload: Dict[str, Any], limit: int) -> Dict[str, Any]:
    """Slice a shared ranked payload while preserving the player visibility contract."""
    rows = list(payload.get("artists") or [])
    selected = rows[:limit]
    player = next((row for row in rows if row.get("is_player")), None)
    if player and not any(row.get("is_player") for row in selected):
        selected.append(player)
    result = dict(payload)
    result["artists"] = selected
    return result


@router.get("/world/top-artists/{artist_id}")
async def world_top_artists(artist_id: str, limit: int = 10):
    """Most-listened artists on Streamify, sorted by monthly listeners.

    This is a streaming popularity surface, not a Billbowl chart.
    """
    artist, state = await asyncio.gather(get_artist(artist_id), get_game_state(artist_id))
    week = state["week"] if state else 0
    cap = max(1, min(1000, int(limit or 10)))
    cache_cap = 100 if cap <= 100 else 1000
    cache_key = f"top-artists:{artist_id}:{int(week or 0)}:{cache_cap}"
    cache_hit, cached = _TOP_ARTISTS_CACHE.get(cache_key)
    if cache_hit:
        cached["performance"] = {"model": "3.0D5.2F-top-artists-cache-v2", "cache_hit": True, "shared_rank_depth": cache_cap}
        return _top_artists_payload_for_limit(cached, cap)

    # Streamify ranks are listener-based, not chart-based. We keep movement
    # neutral until listener-history snapshots exist.
    prev_by_name: Dict[str, int] = {}

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    for n in npcs:
        world_engine.enrich_legacy_npc(n)

    # Build the unified list keyed on current monthly listeners.
    rows: List[Dict[str, Any]] = []
    for n in npcs:
        ml = int(n.get("current_monthly_listeners")
                  or n.get("monthly_listeners") or 0)
        rows.append({"_ml": ml, "is_player": False, "npc": n, "is_background_artist": False})

    # Sprint 2.3B — Streamify Top Global Artists is a listener-depth surface.
    # It can include static fictional background artists as numeric barriers,
    # while Billbowl official charts remain real-roster/player only.
    background_rows = background_artists.top_global_barrier_rows(artist_id)
    for bg in background_rows:
        ml = int(bg.get("current_monthly_listeners") or bg.get("monthly_listeners") or 0)
        rows.append({"_ml": ml, "is_player": False, "npc": bg, "is_background_artist": True})

    if artist:
        ml = int(artist.get("current_monthly_listeners")
                  or artist.get("monthly_listeners") or 0)
        rows.append({"_ml": ml, "is_player": True, "npc": None, "is_background_artist": False})

    rows.sort(key=lambda r: r["_ml"], reverse=True)

    out: List[Dict[str, Any]] = []
    for idx, r in enumerate(rows[:cache_cap]):
        pos = idx + 1
        is_player = r["is_player"]
        n = r["npc"] or {}
        is_background = bool(r.get("is_background_artist") or n.get("is_background_artist"))
        nm = (artist or {}).get("stage_name") if is_player else n.get("name")
        prv = prev_by_name.get(nm)
        delta = 0 if prv is None else prv - pos
        mv = "up" if delta > 0 else ("down" if delta < 0 else "=")
        out.append({
            "position": pos,
            "name": nm,
            "is_player": is_player,
            "monthly_listeners": r["_ml"],
            "fans": int((artist or {}).get("fans", 0)) if is_player else int(n.get("fanbase", 0)),
            "genre": (artist or {}).get("primary_genre", "Pop") if is_player else (n.get("main_genre") or n.get("genre")),
            "main_genre": (artist or {}).get("primary_genre", "Pop") if is_player else (n.get("main_genre") or n.get("genre")),
            "tier": None if is_player else _npc_career_tier(n),
            "base_tier": None if is_player else _npc_career_tier(n),
            "commercial_tier": None if is_player else str((_npc_reality(n).get("commercial_power") or {}).get("tier") or "mid"),
            "raw_tier": None if is_player else n.get("tier"),
            "tier_weight": None if is_player else (n.get("base_tier_weight") or n.get("tier_weight") or npc_world_consistency.tier_weight_for(n.get("tier"), n.get("career_tier"))),
            "rating": None if is_player else n.get("rating"),
            "hype": int((artist or {}).get("hype", 0)) if is_player else int(n.get("hype", 0)),
            "cover_color": "#1DB954" if is_player else (n.get("cover_color") or "#7B3CFF"),
            "profile_b64": (artist or {}).get("profile_image_b64") if is_player else None,
            "npc_id": None if (is_player or is_background) else n.get("id"),
            "background_artist_id": n.get("id") if is_background else None,
            "profile_disabled_reason": "background_artist_lite" if is_background else None,
            "movement": mv,
            "delta": abs(delta) if delta else 0,
            "is_real_artist": False if (is_player or is_background) else bool(n.get("is_real_artist")),
            "is_background_artist": is_background,
            "public_profile_available": False if is_background else (None if is_player else True),
            "career_mode": n.get("career_mode") if is_background else None,
            "rank_band": n.get("rank_band") if is_background else None,
            "source": n.get("source") if is_background else "main_roster",
            "background_artist_model": n.get("model_version") if is_background else None,
            "avatar_external_url": None if is_player else (None if is_background else n.get("avatar_external_url")),
            "bio_image_external_url": None if is_player else (None if is_background else n.get("bio_image_external_url")),
            "banner_external_url": None if is_player else (None if is_background else n.get("banner_external_url")),
            "avatar_asset": None if is_player else (None if is_background else n.get("avatar_asset")),
            "banner_asset": None if is_player else (None if is_background else n.get("banner_asset")),
            "default_cover_asset": None if is_player else (None if is_background else n.get("default_cover_asset")),
        })

    # Always ensure the player appears somewhere in the response (cap+player).
    if artist and not any(o.get("is_player") for o in out):
        ml = int(artist.get("current_monthly_listeners")
                  or artist.get("monthly_listeners") or 0)
        # Real position in the full sorted list.
        player_pos = next((i + 1 for i, r in enumerate(rows) if r["is_player"]),
                          len(rows))
        out.append({
            "position": player_pos,
            "name": artist.get("stage_name"),
            "is_player": True,
            "monthly_listeners": ml,
            "fans": int(artist.get("fans", 0)),
            "genre": artist.get("primary_genre", "Pop"),
            "tier": None,
            "rating": None,
            "hype": int(artist.get("hype", 0)),
            "cover_color": "#1DB954",
            "profile_b64": artist.get("profile_image_b64"),
            "npc_id": None,
            "movement": "=",
            "delta": 0,
            "is_real_artist": False,
        })

    payload = {
        "artists": out,
        "week": week,
        "source": "monthly_listeners_desc",
        "surface": "streamify_top_global_artists",
        "background_artist_pool": background_artists.background_pool_summary(artist_id),
        "main_roster_count": len(npcs),
        "full_ranked_count": len(rows),
        "billbowl_usage": "background_artists_not_used_for_official_charts",
        "performance": {"model": "3.0D5.2F-top-artists-cache-v2", "cache_hit": False, "shared_rank_depth": cache_cap},
    }
    _TOP_ARTISTS_CACHE.set(cache_key, payload)
    return _top_artists_payload_for_limit(payload, cap)


@router.get("/world/top-songs/{artist_id}")
async def world_top_songs(artist_id: str, limit: int = 15):
    """Most-played Streamify songs from real release streams.

    This is not a chart endpoint and does not compete with Billbowl.
    """
    state = await get_game_state(artist_id)
    week = int((state or {}).get("week") or 0)
    cap = max(1, min(100, int(limit or 15)))
    songs = (await _cached_streamify_popular_song_rows(artist_id))[:cap]
    return {"songs": songs, "week": week, "source": "streamify_streams", "cache_model": "3.0D2-shared-home-song-cache"}


@router.get("/world/new-releases/{artist_id}")
async def world_new_releases(artist_id: str):
    """Recent player + NPC releases for the New Releases home section.

    PART 7.2 — Albums and Singles each get an independent fallback window.
    If the current week has 0 albums, we widen the window so the section
    never starves (and vice-versa for singles). A truly empty state only
    appears when the entire DB has zero releases of that type.
    """
    state, artist = await asyncio.gather(get_game_state(artist_id), get_artist(artist_id))
    week = state["week"] if state else 0
    cache_key = f"new-releases:{artist_id}:{int(week or 0)}"
    cache_hit, cached = _NEW_RELEASES_CACHE.get(cache_key)
    if cache_hit:
        cached["performance"] = {"model": "3.0D5.2F-new-releases-parallel-cache-v1", "cache_hit": True}
        return cached

    # Pull independent pools for albums/EPs and singles.
    # SPRINT 2.1D-QA2: the Home sections must behave like real shelves, not
    # "only this week" feeds. If this week has no new album, the most recent
    # album/EP history stays visible until newer albums enter ahead of it.
    album_types = ["album", "ep", "Album", "EP"]
    album_floor = int(week) - 20
    single_floor = int(week) - 14
    p_albums, npc_albums, p_singles, npc_singles = await asyncio.gather(
        db.releases.find(
            {"artist_id": artist_id, "status": "released", "release_type": {"$in": album_types}}, {"_id": 0}
        ).sort("release_week", -1).limit(60).to_list(60),
        db.npc_releases.find(
            {
                "artist_id": artist_id,
                "release_type": {"$in": album_types},
                "release_week": {"$gte": album_floor},
                "catalog_role": {"$ne": "historical"},
            },
            {"_id": 0},
        ).sort("release_week", -1).limit(180).to_list(180),
        db.releases.find(
            {"artist_id": artist_id, "status": "released", "release_type": {"$nin": album_types}}, {"_id": 0}
        ).sort("release_week", -1).limit(60).to_list(60),
        db.npc_releases.find(
            {
                "artist_id": artist_id,
                "release_type": {"$nin": album_types},
                "release_week": {"$gte": single_floor},
                "catalog_role": {"$ne": "historical"},
            },
            {"_id": 0},
        ).sort("release_week", -1).limit(180).to_list(180),
    )

    def _build_item(r: Dict[str, Any], is_player: bool) -> Dict[str, Any]:
        if not is_player:
            r = _public_release_doc(_merge_cover_fields(dict(r), _npc_cover_fields(r)), player_name=(artist or {}).get("stage_name"))
        classification = release_catalog_agent.classify_release(r, current_week=int(week or 0))
        ct = r.get("cover_template")
        # Lazy-synth a cover_template for legacy releases created pre-V1.
        if ct is None and not r.get("cover_b64"):
            ct = streamify_world_v1.build_template_cover(
                r.get("id"), title=r.get("title"),
                artist_name=(artist["stage_name"] if (is_player and artist) else r.get("npc_name")),
                genre=r.get("genre") or "global",
                release_type=r.get("release_type") or "single",
            )
        return {
            "id": r["id"],
            "title": r.get("display_title") or r["title"],
            "artist": (artist["stage_name"] if (is_player and artist) else r.get("npc_name", "—")),
            "npc_id": r.get("npc_id"),
            "is_player": is_player,
            "release_type": r.get("release_type", "single"),
            "cover_b64": r.get("cover_b64") if is_player else None,
            "cover_color": r.get("cover_color") or (ct or {}).get("primary") or _color_from_id(r.get("id"), r.get("title"), r.get("npc_name", "")),
            "cover_template": ct,
            "cover_source": r.get("cover_source"),
            "cover_asset_id": r.get("cover_asset_id"),
            "cover_image_url": r.get("cover_image_url"),
            "cover_asset": r.get("cover_asset"),
            **_cover_payload_from_release(
                r,
                artist_name=(artist["stage_name"] if (is_player and artist) else r.get("npc_name", "—")),
            ),
            "genre": r.get("genre"),
            "week": r.get("release_week", 0),
            "timeline_status": r.get("timeline_status"),
            "era_id": r.get("era_id"),
            "era_role": r.get("era_role"),
            "catalog_role": r.get("catalog_role"),
            "surface_state": classification.get("surface_state"),
            "new_release_eligible": classification.get("new_release_eligible"),
            "release_catalog_agent_version": classification.get("release_catalog_agent_version"),
            "total_streams": (r.get("total_streams", 0) if is_player else (r.get("weekly_streams", 0) * 6)),
        }

    def _sort_recent(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(items, key=lambda x: int(x.get("week") or 0), reverse=True)

    def _dedupe_npc_major_projects(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        seen_npcs: set[str] = set()
        for item in _sort_recent(items):
            if item.get("is_player"):
                out.append(item)
                continue
            npc_id = str(item.get("npc_id") or item.get("artist") or "")
            if npc_id in seen_npcs:
                continue
            seen_npcs.add(npc_id)
            out.append(item)
        return out

    album_candidates = [_build_item(r, True) for r in p_albums] + [_build_item(r, False) for r in npc_albums]
    single_candidates = [_build_item(r, True) for r in p_singles] + [_build_item(r, False) for r in npc_singles]
    albums = _dedupe_npc_major_projects(
        [item for item in album_candidates if item.get("new_release_eligible")]
    )[:12]
    singles = _sort_recent(
        [item for item in single_candidates if item.get("new_release_eligible")]
    )[:12]

    # Compose `items` for legacy/frontend compatibility (still ordered by week).
    legacy_items = []
    seen_ids = set()
    for it in _sort_recent(albums + singles):
        rid = it.get("id")
        if rid in seen_ids:
            continue
        seen_ids.add(rid)
        legacy_items.append(it)

    payload = {
        "items": legacy_items[:18],
        "albums": albums,
        "singles": singles,
        "week": week,
        "performance": {"model": "3.0D5.2F-new-releases-parallel-cache-v1", "cache_hit": False},
    }
    _NEW_RELEASES_CACHE.set(cache_key, payload)
    return payload


@router.get("/world/trending-this-week/{artist_id}")
async def world_trending_this_week(artist_id: str):
    """Streamify trends from listener activity, not chart positions."""
    state = await get_game_state(artist_id)
    week = int((state or {}).get("week") or 0)

    top_artists = await world_top_artists(artist_id, limit=20)
    rising_artists = [
        {
            "name": a.get("name"),
            "position": a.get("position"),
            "delta": 0,
            "is_player": a.get("is_player", False),
            "monthly_listeners": a.get("monthly_listeners", 0),
        }
        for a in (top_artists.get("artists") or [])[:6]
    ]

    popular_songs = (await _cached_streamify_popular_song_rows(artist_id))[:12]
    rising_songs = [
        {
            "title": s.get("title"),
            "artist": s.get("artist"),
            "position": s.get("position"),
            "delta": 0,
            "is_player": s.get("is_player", False),
            "streams": s.get("streams", 0),
        }
        for s in popular_songs[:6]
    ]

    rels = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).to_list(100)
    npc_rels = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).to_list(200)
    albums: List[Dict[str, Any]] = []
    player = await get_artist(artist_id)
    for r in rels:
        if (r.get("release_type") or "single") in {"album", "ep"}:
            albums.append({
                "title": r.get("title"),
                "artist": (player or {}).get("stage_name") or "Você",
                "position": 0,
                "is_player": True,
                "streams": int(r.get("weekly_streams") or r.get("total_streams") or 0),
            })
    for r in npc_rels:
        if (r.get("release_type") or "single") in {"album", "ep"}:
            albums.append({
                "title": r.get("title"),
                "artist": r.get("npc_name") or "—",
                "position": 0,
                "is_player": False,
                "streams": int(r.get("weekly_streams") or r.get("total_streams") or 0),
            })
    albums.sort(key=lambda a: a.get("streams", 0), reverse=True)
    for i, a in enumerate(albums[:5], start=1):
        a["position"] = i

    return {
        "rising_artists": rising_artists,
        "rising_songs": rising_songs,
        "rising_albums": albums[:5],
        "week": week,
        "source": "streamify_activity",
    }


def _home_trending_from_loaded_surfaces(
    *,
    top_artists: Dict[str, Any],
    top_songs: Dict[str, Any],
    new_releases: Dict[str, Any],
    week: int,
) -> Dict[str, Any]:
    """Build the existing trending contract from already-loaded Home data.

    Sprint 3.0D5 removes the duplicate artist/song/release reads that used to
    run inside ``world_trending_this_week`` during a cold Home build.  The
    standalone trending endpoint remains available; only the consolidated Home
    path reuses its canonical surfaces in memory.
    """
    artist_rows = list(top_artists.get("artists") or [])
    song_rows = list(top_songs.get("songs") or [])
    album_rows = list(new_releases.get("albums") or [])

    rising_artists = [
        {
            "name": row.get("name"),
            "position": row.get("position"),
            "delta": row.get("delta", 0),
            "is_player": row.get("is_player", False),
            "monthly_listeners": row.get("monthly_listeners", 0),
        }
        for row in artist_rows[:6]
    ]
    rising_songs = [
        {
            "title": row.get("title"),
            "artist": row.get("artist"),
            "position": row.get("position"),
            "delta": row.get("delta", 0),
            "is_player": row.get("is_player", False),
            "streams": row.get("streams", 0),
        }
        for row in song_rows[:6]
    ]
    ranked_albums = sorted(
        (
            {
                "title": row.get("title"),
                "artist": row.get("artist"),
                "position": 0,
                "is_player": row.get("is_player", False),
                "streams": int(row.get("weekly_streams") or row.get("total_streams") or 0),
            }
            for row in album_rows
        ),
        key=lambda row: int(row.get("streams") or 0),
        reverse=True,
    )[:5]
    for position, row in enumerate(ranked_albums, start=1):
        row["position"] = position

    return {
        "rising_artists": rising_artists,
        "rising_songs": rising_songs,
        "rising_albums": ranked_albums,
        "week": int(week),
        "source": "streamify_activity",
        "build_mode": "reused_home_surfaces",
    }


@router.get("/world/home/{artist_id}")
async def world_streamify_home(artist_id: str):
    """Consolidated Streamify Home read model.

    The previous implementation launched a fifth trending task that repeated
    artist, song and release reads already running in the same cold request.
    D5 keeps every visual section and payload key, but derives trending from the
    four canonical Home surfaces after they finish in parallel.
    """
    state = await get_game_state(artist_id)
    week = int((state or {}).get("week") or 0)
    key = f"streamify-home:{artist_id}:{week}"
    read_model = "3.0D5.4-streamify-home-prepared-cache-v3"
    # Historical marker retained for QA lineage: 3.0D2-streamify-home-consolidated-v1

    async def _build() -> Dict[str, Any]:
        timer = StageTimer()
        playlists, top_artists, top_songs, new_releases = await asyncio.gather(
            world_playlists(artist_id),
            world_top_artists(artist_id, limit=10),
            world_top_songs(artist_id, limit=15),
            world_new_releases(artist_id),
        )
        timer.mark("home_surfaces_parallel")
        trending = _home_trending_from_loaded_surfaces(
            top_artists=top_artists,
            top_songs=top_songs,
            new_releases=new_releases,
            week=week,
        )
        timer.mark("home_trending_reused")
        return {
            "week": week,
            "playlists": list(playlists.get("playlists") or []),
            "top_artists": list(top_artists.get("artists") or []),
            "top_songs": list(top_songs.get("songs") or []),
            "new_releases": list(new_releases.get("items") or []),
            "albums": list(new_releases.get("albums") or []),
            "singles": list(new_releases.get("singles") or []),
            "trending": trending,
            "read_model_version": read_model,
            "_build_performance": timer.payload(model=read_model),
        }

    payload, cache_hit, coalesced = await _STREAMIFY_HOME_CACHE.get_or_create(key, _build)
    build_performance = payload.pop("_build_performance", None)
    payload["performance"] = {
        "model": read_model,
        "cache_hit": cache_hit,
        "coalesced": coalesced,
        "build": build_performance if not cache_hit else None,
        "duplicate_trending_reads": 0,
    }
    return payload


@router.get("/world/playlist/{playlist_id}")
async def world_playlist_detail(playlist_id: str, artist_id: str):
    """Single-playlist page for official Streamify editorial playlists.

    Legacy chart playlist ids are redirected to editorial equivalents so old
    links stay safe without exposing chart-backed Streamify surfaces.
    """
    playlist_id = STREAMIFY_PLAYLIST_ID_ALIASES.get(playlist_id, playlist_id)
    ed = next((p for p in EDITORIAL_PLAYLISTS if p["id"] == playlist_id), None)
    if not ed:
        raise HTTPException(404, "Playlist not found")

    snapshot = await _playlist_source_snapshot(artist_id)
    week = int(snapshot.get("week") or 0)
    cache_key = f"playlist-detail:{artist_id}:{week}:{playlist_id}"

    async def _build() -> Dict[str, Any]:
        timer = StageTimer()
        artist = snapshot.get("artist") or {}
        tracks = await _build_editorial_playlist_tracks(
            artist_id,
            ed,
            current_week=week,
            player_artist=artist,
            player_releases=list(snapshot.get("player_releases") or []),
            npc_releases=list(snapshot.get("npc_releases") or []),
            npc_by_id=dict(snapshot.get("npc_by_id") or {}),
            active_pitch_map=dict(snapshot.get("active_pitch_map") or {}),
            cover_payload_cache={},
            player_candidates=list(snapshot.get("player_playlist_candidates") or []),
            npc_candidates=list(snapshot.get("npc_playlist_candidates") or []),
            npc_releases_normalized=True,
            limit=streamify_playlist_truth.public_track_limit(ed),
            include_player_visibility=True,
        )
        timer.mark("tracks")
        cover_fields = await _resolve_playlist_cover_artist_fields(
            artist_id,
            tracks[0] if tracks else None,
            player_artist=artist,
            npc_by_id=dict(snapshot.get("npc_by_id") or {}),
            npc_by_name=dict(snapshot.get("npc_by_name") or {}),
        )
        timer.mark("cover")
        playlist_out = {
            **ed,
            **cover_fields,
            "playlist_template_id": ed["id"],
            "playlist_display_name": ed["name"],
        }
        return {
            "playlist": playlist_out,
            "tracks": tracks,
            "playlist_integrity": streamify_playlist_integrity.audit_visible_tracks(
                tracks,
                max_tracks=streamify_playlist_truth.public_track_limit(ed),
            ),
            "duration_minutes": sum(t.get("duration_seconds", 180) for t in tracks) // 60,
            "is_editorial": True,
            "cover_authority": "track_1_artist",
            "_build_performance": timer.payload(model="3.0D5.2F-playlist-detail-v1"),
        }

    payload, cache_hit, coalesced = await _PLAYLIST_DETAIL_CACHE.get_or_create(cache_key, _build)
    build_performance = payload.pop("_build_performance", None)
    payload["performance"] = {
        "model": "3.0D5.2F-playlist-detail-cache-v1",
        "cache_hit": cache_hit,
        "coalesced": coalesced,
        "source_cache": snapshot.get("source_cache"),
        "build": build_performance if not cache_hit else None,
    }
    return payload


@router.get("/world/playlist-library/{artist_id}")
async def world_playlist_library(artist_id: str):
    """Full editorial library with a bounded derived-read cache.

    Sprint 2.4A removes the old 22-query pitch waterfall: accepted placements
    are loaded once, all source collections are fetched in parallel, and every
    playlist reuses the same in-memory candidate snapshot. The result is cached
    briefly per save/week/genre to make repeated app navigation instant while
    preserving weekly rotation truth.
    """
    timer = StageTimer()
    snapshot = await _playlist_source_snapshot(artist_id)
    timer.mark("source_snapshot")
    artist = snapshot.get("artist") or {}
    primary_genre = str(snapshot.get("primary_genre") or "Pop")
    week = int(snapshot.get("week") or 0)
    cache_key = f"playlist-library:{artist_id}:{week}:{primary_genre.lower()}"

    async def _build_payload() -> Dict[str, Any]:
        build_timer = StageTimer()
        player_releases = list(snapshot.get("player_releases") or [])
        npc_releases = list(snapshot.get("npc_releases") or [])
        npcs = list(snapshot.get("npcs") or [])
        npc_by_id = dict(snapshot.get("npc_by_id") or {})
        npc_by_name = dict(snapshot.get("npc_by_name") or {})
        active_pitch_map = dict(snapshot.get("active_pitch_map") or {})
        cover_payload_cache: Dict[tuple, Dict[str, Any]] = {}
        build_timer.mark("source_snapshot_copy")

        def _category(playlist: Dict[str, Any]) -> str:
            pid = playlist["id"]
            genres = [g.lower() for g in (playlist.get("genres") or [])]
            if any(k in pid for k in ("mood-booster", "chill-hits", "beast-mode")):
                return "Mood"
            if any(k in pid for k in ("fresh-finds", "on-the-rise")):
                return "Descobrir"
            if any(k in pid for k in ("todays-top", "new-music-friday", "global-hits", "viral")):
                return "Global"
            if "brasil" in pid or "latino" in pid or any(k in genres for k in ("latin", "reggaeton", "funk")):
                return "Latin / Brasil"
            if any(k in pid for k in ("pop-hits", "pop-rising", "dance-pop")):
                return "Pop"
            if any(k in genres for k in ("hip-hop", "rap", "trap")):
                return "Hip-Hop / Rap"
            if "r&b" in genres or "soul" in genres:
                return "R&B"
            if any(k in genres for k in ("dance", "electronic")) or pid == "ed-dance-hits":
                return "Dance / Electronic"
            if any(k in genres for k in ("rock", "k-pop", "afrobeat")):
                return "Rock / Country / Outros"
            return "Outros"

        async def _playlist_card(playlist: Dict[str, Any]) -> Dict[str, Any]:
            tracks = await _build_editorial_playlist_tracks(
                artist_id,
                playlist,
                current_week=week,
                player_artist=artist,
                player_releases=player_releases,
                npc_releases=npc_releases,
                npc_by_id=npc_by_id,
                active_pitch_map=active_pitch_map,
                cover_payload_cache=cover_payload_cache,
                player_candidates=list(snapshot.get("player_playlist_candidates") or []),
                npc_candidates=list(snapshot.get("npc_playlist_candidates") or []),
                npc_releases_normalized=True,
                limit=12,
                include_player_visibility=False,
            )
            cover_fields = await _resolve_playlist_cover_artist_fields(
                artist_id,
                tracks[0] if tracks else None,
                player_artist=artist,
                npc_by_id=npc_by_id,
                npc_by_name=npc_by_name,
            )
            return {
                **playlist,
                "category": _category(playlist),
                "genre_tags": playlist.get("genres", []),
                "slug": playlist["id"],
                "playlist_template_id": playlist["id"],
                "playlist_display_name": playlist.get("name"),
                "cover_authority": "track_1_artist",
                "cover_track_title": (tracks[0] or {}).get("title") if tracks else None,
                "cover_track_artist": (tracks[0] or {}).get("artist") if tracks else None,
                "track_count": len(tracks),
                "tracks_preview": tracks[:3],
                **cover_fields,
            }

        catalog = list(await asyncio.gather(*[_playlist_card(p) for p in EDITORIAL_PLAYLISTS]))
        build_timer.mark("playlist_cards_parallel")
        items_by_category: Dict[str, List[Dict[str, Any]]] = {}
        for playlist in catalog:
            items_by_category.setdefault(playlist["category"], []).append(playlist)

        genre_key = primary_genre.lower()
        genre_matches = [
            p for p in catalog
            if genre_key in [g.lower() for g in (p.get("genres") or [])]
        ]
        global_matches = [p for p in catalog if p["id"] in (
            "ed-todays-top", "ed-new-music-friday", "ed-global-hits",
            "ed-viral-hits", "ed-mood-booster", "ed-chill-hits",
        )]
        seen: set[str] = set()
        for_you: List[Dict[str, Any]] = []
        for playlist in genre_matches + global_matches:
            if playlist["id"] in seen:
                continue
            seen.add(playlist["id"])
            for_you.append({**playlist, "category": "Para você"})
            if len(for_you) >= 8:
                break

        groups = [{"category": "Para você", "playlists": for_you}]
        for category in (
            "Global", "Pop", "Hip-Hop / Rap", "Latin / Brasil", "R&B",
            "Dance / Electronic", "Descobrir", "Mood",
            "Rock / Country / Outros", "Outros",
        ):
            if items_by_category.get(category):
                groups.append({"category": category, "playlists": items_by_category[category]})
        build_timer.mark("grouping")
        return {
            "total": len(catalog),
            "groups": groups,
            "playlists": catalog,
            "week": week,
            "source_cache": snapshot.get("source_cache"),
            # 3.0D5.2F-playlist-library lineage retained; D5.4 only optimizes preparation.
        "_build_performance": build_timer.payload(model="3.0D5.4-playlist-library-prepared-v3"),
        }

    payload, cache_hit, coalesced = await _PLAYLIST_LIBRARY_CACHE.get_or_create(
        cache_key, _build_payload
    )
    timer.mark("derived_read_model")
    build_perf = payload.pop("_build_performance", None)
    payload["performance"] = timer.payload(
        model="3.0D5.4-playlist-library-cache-v3",
        cache_hit=cache_hit,
        coalesced=coalesced,
        cache_stats=_PLAYLIST_LIBRARY_CACHE.stats(),
        build=build_perf if not cache_hit else None,
    )
    return payload


@router.get("/world/promote-info/{artist_id}")
async def world_promote_info(artist_id: str, release_id: Optional[str] = None):
    """Returns extended pitch info per editorial playlist: cost, chance, expected streams/followers, difficulty."""
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Artist not found")
    release = None
    if release_id:
        release = await db.releases.find_one({"id": release_id, "artist_id": artist_id}, {"_id": 0})
    quality = (release or {}).get("quality", 60)
    fame = artist.get("fame", 0)
    state_week = state.get("week", 1)
    items = []
    for pl in EDITORIAL_PLAYLISTS:
        cost = int(pl["reach"] / 1_000_000 * PITCH_COST_PER_REACH_M)
        if release:
            pending_for_pl = await db.playlist_pitches.count_documents(
                {"playlist_id": pl["id"], "status": "pending"}
            )
            npc_comp = streamify_world_v1.npc_competition_for_playlist(
                pl, pending_pitches_for_playlist=pending_for_pl, week=state_week
            )
            score = streamify_world_v1.compute_pitch_acceptance(
                release=release, artist=artist, playlist=pl,
                npc_competition_score=npc_comp, current_week=state_week,
            )
            chance = score["chance"]
            extra = {
                "fit_score": score["score"],
                "genre_fit": score["genre_fit"],
                "selectivity": score["selectivity"],
                "npc_competition": score["npc_competition"],
                "difficulty_label": score["difficulty"],
                "reasons": score["reasons"],
                "release_age_weeks": score.get("release_age_weeks"),
                "playlist_rotation": score.get("playlist_rotation"),
                "open_slots": score.get("open_slots"),
                "pitch_truth_signal": score.get("pitch_truth_signal"),
                "pitch_truth_multiplier": score.get("pitch_truth_multiplier"),
                "pitch_truth_cap": score.get("pitch_truth_cap"),
                "pitch_truth_model": score.get("pitch_truth_model"),
                "streamify_agent_version": score.get("streamify_agent_version"),
                "streamify_agent_decision": score.get("streamify_agent_decision"),
                "streamify_agent_metrics": score.get("streamify_agent_metrics"),
                "streamify_agent_warnings": score.get("streamify_agent_warnings"),
                "pitch_duration_weeks": streamify_playlist_lifecycle.pitch_duration_for_playlist(pl["id"]),
            }
        else:
            base = (quality * 0.6 + fame * 0.4) / 100.0
            reach_factor = max(0.15, 1.0 - (pl["reach"] / 35_000_000))
            chance = max(0.04, min(0.85, base * reach_factor * 1.1))
            extra = {
                "playlist_rotation": streamify_playlist_lifecycle.playlist_policy(pl).get("rotation"),
                "open_slots": streamify_playlist_lifecycle.estimate_open_slots(pl, week=state_week),
                "pitch_duration_weeks": streamify_playlist_lifecycle.pitch_duration_for_playlist(pl["id"]),
            }
        exp_low = int(pl["reach"] * 0.0025)
        exp_high = int(pl["reach"] * 0.012)
        exp_followers = int(pl["followers"] * 0.0008)
        items.append({**pl, "cost": cost, "chance": chance,
                      "expected_streams_low": exp_low, "expected_streams_high": exp_high,
                      "expected_followers": exp_followers, "waiting_weeks": 1,
                      **extra})
    return {"playlists": items, "release_id": release_id, "money": state["money"], "organic_curation_cost": 0, "paid_pitch_guarantees_acceptance": False, "paid_pitch_model": "expensive_paid_consideration"}


@router.get("/world/for-artists/{artist_id}")
async def world_for_artists(artist_id: str):
    """Complete analytics dashboard for the For Artists screen."""
    artist = await get_artist(artist_id)
    if not artist:
        raise HTTPException(404, "Artist not found")
    state = await get_game_state(artist_id)
    week = state["week"] if state else 0
    releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).to_list(500)

    total_streams = int(artist.get("total_streams") or sum(r.get("total_streams", 0) for r in releases))
    weekly_streams = int(
        artist.get("weekly_streams")
        or artist.get("streams_this_week")
        or sum(r.get("weekly_streams", 0) for r in releases)
    )
    daily_streams = weekly_streams // 7

    # Audience growth: weekly_reports for the last 8 weeks
    reports = await db.weekly_reports.find({"artist_id": artist_id}, {"_id": 0}).sort("week", -1).limit(8).to_list(8)
    growth = [{"week": r["week"], "streams": r.get("total_streams", 0), "fans": r.get("fans_gained", 0)} for r in reversed(reports)]

    # Top songs by Streamify streams only. Billbowl/chart positions live in Billbowl.
    top_song_by_id: Dict[str, Dict[str, Any]] = {}
    for r in releases:
        tracks = list(r.get("tracks") or [])
        fallback = int(r.get("total_streams", 0) or 0) // max(1, len(tracks))
        for index, t in enumerate(tracks):
            song_id = str(t.get("song_id") or t.get("id") or f"{r.get('id')}:{index}")
            row = {
                "song_id": song_id,
                "title": track_display_title(t),
                "release": r["title"],
                "streams": int(t.get("total_streams") or t.get("streams") or fallback),
                "weekly_streams": int(t.get("weekly_streams") or 0),
                "is_focus": bool(t.get("is_focus")),
                "prior_single": bool(t.get("prior_single")),
                "skip_rate_estimate": t.get("skip_rate_estimate"),
                "completion_rate_estimate": t.get("completion_rate_estimate"),
            }
            previous = top_song_by_id.get(song_id)
            if previous is None or (row["streams"], row["weekly_streams"]) > (previous["streams"], previous["weekly_streams"]):
                top_song_by_id[song_id] = row
    top_songs = sorted(
        top_song_by_id.values(),
        key=lambda row: (row["streams"], row["weekly_streams"]),
        reverse=True,
    )

    # Streamify Regional Stats V1.1: keep regional analytics inside the
    # existing For Artists dashboard. This does not create regional charts yet.
    regional_payload = streamify_regional_stats.build_for_artists_regional_payload(artist, releases)
    regional_popularity = market_engine.clean_market_map(artist.get("regional_popularity") or {})
    regional_listeners = market_engine.clean_count_market_map(artist.get("regional_listeners") or {})

    # Platform breakdown
    plat_sum = {p: 0 for p in PLATFORMS}
    for r in releases:
        for p, v in (r.get("platform_breakdown") or {}).items():
            plat_sum[p] = plat_sum.get(p, 0) + v

    # Billbowl chart positions intentionally stay inside the Billbowl app.

    # Playlist placements (accepted pitches). Sprint 1.4B keeps the one-shot
    # acceptance boost for history, and also exposes the latest real playlist
    # stream impact written during advance-week.
    accepted = await db.playlist_pitches.find({"artist_id": artist_id, "status": "accepted"}, {"_id": 0}).sort("result_week", -1).to_list(50)
    release_by_id = {r.get("id"): r for r in releases if r.get("id")}
    placements = []
    for p in accepted:
        rel = release_by_id.get(p.get("release_id")) or {}
        impact_rows = [
            row for row in (rel.get("playlist_impact_breakdown") or [])
            if row.get("playlist_id") == p.get("playlist_id")
        ]
        current_impact = impact_rows[0] if impact_rows else {}
        placements.append({
            "playlist": p.get("playlist_name"),
            "release": p.get("release_title"),
            "boost": p.get("streams_boost", 0),
            "week": p.get("result_week"),
            "placement_active_until": p.get("placement_active_until"),
            "placement_duration_weeks": p.get("placement_duration_weeks"),
            "current_stream_impact": current_impact.get("estimated_streams") or 0,
            "current_impact_gain": current_impact.get("gain") or 0,
        })

    # Audience demographics (synthetic)
    demographics = {
        "age": [
            {"label": "13-17", "pct": 12},
            {"label": "18-24", "pct": 34},
            {"label": "25-34", "pct": 28},
            {"label": "35-44", "pct": 14},
            {"label": "45-59", "pct": 8},
            {"label": "60+", "pct": 4},
        ],
        "gender": [
            {"label": "Mulheres", "pct": 54},
            {"label": "Homens", "pct": 43},
            {"label": "Outros", "pct": 3},
        ],
    }

    # Top playlists (from placements)
    top_playlists = sorted(placements, key=lambda x: x["boost"], reverse=True)[:8]

    streamify_agent_payload = streamify_agent.build_for_artists_platform_insights(
        artist=artist,
        releases=releases,
        placements=placements,
    )

    listener_agent_metrics = artist.get("listener_agent_metrics") or {}
    listener_agent_decision = artist.get("listener_agent_decision") or {}
    audience_breakdown = {
        "current_monthly_listeners": int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners") or 0),
        "loyal_monthly_listeners": int(artist.get("loyal_monthly_listeners") or 0),
        "temporary_release_audience": int(artist.get("temporary_release_audience") or 0),
        "listener_momentum": float(artist.get("listener_momentum") or 0.0),
        "agent_version": artist.get("listener_agent_version") or "legacy-listener-model",
        "agent_metrics": listener_agent_metrics,
    }
    audience_insights = []
    if audience_breakdown["current_monthly_listeners"] <= 0:
        audience_insights.append("Sem ouvintes mensais ainda: construa alcance com shows, marketing, playlists ou press real.")
    if audience_breakdown["temporary_release_audience"] > audience_breakdown["loyal_monthly_listeners"]:
        audience_insights.append("A audiência atual é mais temporária do que fiel; retenção e catálogo precisam converter curiosos.")
    if audience_breakdown["loyal_monthly_listeners"] > 0:
        audience_insights.append("Sua base fiel já está segurando parte dos ouvintes mesmo fora da semana de lançamento.")
    if audience_breakdown["listener_momentum"] > 40:
        audience_insights.append("Momentum de ouvintes alto: novos lançamentos e playlists podem converter melhor agora.")
    if listener_agent_decision.get("reasons"):
        audience_insights.extend(listener_agent_decision.get("reasons", [])[:2])
    audience_insights = audience_insights[:4]

    return {
        "monthly_listeners": artist.get("monthly_listeners", 0),
        "current_monthly_listeners": audience_breakdown["current_monthly_listeners"],
        "loyal_monthly_listeners": audience_breakdown["loyal_monthly_listeners"],
        "temporary_release_audience": audience_breakdown["temporary_release_audience"],
        "listener_momentum": audience_breakdown["listener_momentum"],
        "listener_agent_version": audience_breakdown["agent_version"],
        "audience_breakdown": audience_breakdown,
        "audience_insights": audience_insights,
        "streamify_agent_version": streamify_agent_payload.get("streamify_agent_version"),
        "streamify_agent_decision": streamify_agent_payload.get("streamify_agent_decision"),
        "streamify_agent_metrics": streamify_agent_payload.get("streamify_agent_metrics"),
        "streamify_agent_warnings": streamify_agent_payload.get("streamify_agent_warnings"),
        "platform_insights": streamify_agent_payload.get("platform_insights", []),
        "followers": artist.get("fans", 0),
        "total_streams": total_streams,
        "weekly_streams": weekly_streams,
        "daily_streams": daily_streams,
        "growth": growth,
        "top_songs": top_songs[:10],
        "countries": regional_payload["countries"],
        "top_markets": regional_payload["top_markets"],
        "top_weekly_markets": regional_payload["top_weekly_markets"],
        "market_breakdown": regional_payload["market_breakdown"],
        "market_insights": regional_payload["market_insights"],
        "regional_summary": regional_payload["regional_summary"],
        "regional_popularity": regional_popularity,
        "regional_listeners": regional_listeners,
        "primary_market": regional_payload["regional_summary"].get("primary_market"),
        "platform_breakdown": plat_sum,
        "playlist_placements": placements,
        "top_playlists": top_playlists,
        "demographics": demographics,
        "latest_releases": regional_payload["release_market_performance"],
        "release_market_performance": regional_payload["release_market_performance"],
        "week": week,
    }


@router.get("/streamify/release/{release_id}")
async def streamify_public_release(release_id: str):
    """Public listener-facing release page for Streamify.

    Returns cover, tracklist, artist, total streams — WITHOUT analytics fields
    like royalties, revenue_by_market, replay_value, or chart_eligible. That
    data stays in /api/world/release-detail for Releases/Career analytics.
    """
    r = await db.releases.find_one({"id": release_id}, {"_id": 0})
    is_npc = False
    if not r:
        r = await db.npc_releases.find_one({"id": release_id}, {"_id": 0})
        is_npc = bool(r)
    if not r:
        raise HTTPException(404, "Release not found")
    if is_npc:
        r = _merge_cover_fields(r, _npc_cover_fields(r))

    if is_npc:
        player_art = await get_artist(r.get("artist_id"))
        r = _public_release_doc(r, player_name=(player_art or {}).get("stage_name"))
        artist_name = r.get("npc_name") or "—"
        artist_id_for_page = r.get("npc_id")
    else:
        art = await get_artist(r["artist_id"])
        artist_name = art.get("stage_name") if art else "—"
        artist_id_for_page = r.get("artist_id")

    song_ids = [t.get("song_id") for t in (r.get("tracks") or []) if t.get("song_id")]
    songs = await db.songs.find({"id": {"$in": song_ids}}, {"_id": 0}).to_list(50)
    songs_by_id = {s["id"]: s for s in songs}

    total_streams = int(r.get("total_streams") or 0)
    n = max(1, len(r.get("tracks") or []))
    per = total_streams // n
    tracks: List[Dict[str, Any]] = []
    if is_npc:
        # Ensure NPC releases have a proper tracklist (lazy repair for legacy).
        import npc_tracklist_v1
        npc_tracks = await npc_tracklist_v1.ensure_npc_tracklist(db, r)
        fallback_feats = [str(x) for x in (r.get("featured_artists") or []) if isinstance(x, str)]
        if r.get("featured_player") and r.get("player_stage_name"):
            fallback_feats.append(r.get("player_stage_name"))
        for t in npc_tracks:
            display_t = track_display_title(t, fallback_feat_names=fallback_feats)
            tracks.append({
                "order": t["order"],
                "title": t["title"],
                "duration": t.get("duration") or "3:30",
                "streams": int(t.get("streams") or 0),
                "explicit": bool(t.get("explicit") or False),
                "featured_artists": t.get("featured_artists") or fallback_feats,
                "display_title": display_t,
                **_cover_payload_from_release(r, track=t, artist_name=artist_name),
            })
    else:
        for i, t in enumerate(sorted(r.get("tracks") or [], key=lambda x: x.get("order", 0))):
            s = songs_by_id.get(t.get("song_id")) or {}
            featured = s.get("featured_artists") or []
            feat_names = [f.get("npc_name") for f in featured if f.get("npc_name")]
            track_total = int(t.get("total_streams") or s.get("total_streams") or per)
            tracks.append({
                "song_id": t.get("song_id") or s.get("id"),
                "order": t.get("order", i + 1),
                "title": s.get("title") or t.get("title") or f"Track {i+1}",
                "duration": s.get("duration") or "3:30",
                "streams": track_total,
                "weekly_streams": int(t.get("weekly_streams") or s.get("weekly_streams") or 0),
                "explicit": r.get("explicit", False),
                "featured_artists": feat_names,
                "is_focus": bool(t.get("is_focus")),
                "is_lead": bool(t.get("is_lead")),
                "display_title": (s.get("title") or t.get("title") or f"Track {i+1}")
                                 + (f" (feat. {', '.join(feat_names)})" if feat_names else ""),
                **_cover_payload_from_release(r, track={**s, **t}, artist_name=artist_name),
            })

    cover_template = r.get("cover_template") or streamify_world_v1.build_template_cover(
        r["id"], title=r.get("title"), artist_name=artist_name,
        genre=r.get("genre") or "global",
        release_type=r.get("release_type") or "single",
    )

    release_classification = release_catalog_agent.classify_release(
        r,
        current_week=int((await get_game_state(r.get("artist_id")) or {}).get("week") or r.get("release_week") or 0),
    )

    return {
        "release_id": r["id"],
        "title": r.get("display_title") or r.get("title"),
        "artist_name": artist_name,
        "artist_id": artist_id_for_page,
        "is_player": not is_npc,
        "release_type": r.get("release_type") or "single",
        "genre": r.get("genre"),
        "release_week": int(r.get("release_week") or 0),
        "release_date": r.get("release_date"),
        "total_streams": total_streams,
        "tracks": tracks,
        "cover_b64": r.get("cover_b64"),
        "cover_asset_id": r.get("cover_asset_id"),
        "cover_image_url": r.get("cover_image_url"),
        "cover_asset": r.get("cover_asset"),
        "cover_template": cover_template,
        "cover_color": r.get("cover_color"),
        "release_classification": release_classification,
        "release_catalog_agent_version": release_classification.get("release_catalog_agent_version"),
        **_cover_payload_from_release(r, artist_name=artist_name),
    }
