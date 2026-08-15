"""Billbowl Charts V1.2 — editorial-first chart + magazine module.

V1.2 upgrades:
  - Global 200 removed (was duplicate of Hot 100). Replaced by Rising Watch
    as a first-class discovery chart.
  - Artist 100 gains editorial subtitle (peak / weeks / momentum).
  - Rising Watch upgraded: emerging + climbing + player milestones.
  - Deep magazine templates: dek, byline, paragraphs, stats_context,
    why_it_matters, what_to_watch_next, pull_quote.
  - More player article variants (first chart, first top10, first #1, ...).
  - Stable hashlib-based seeds (Python hash() removed).

Public surface used by server.py stays the same:
  - generate_weekly_snapshot(db, artist_id, week) -> summary dict
  - fetch_home / fetch_chart / fetch_all_charts_summary
  - fetch_articles / fetch_article_detail

Design rules:
  - Chart data is SAVE-SCOPED (artist_id + week).
  - Formulas are deterministic (stable seed).
  - Fresh saves with no releases produce empty song charts. NPCs always
    compete.
  - Persist current + previous only; keep compact per-entity metadata.
"""
from __future__ import annotations

import asyncio
import hashlib
import math
import random

try:
    from pymongo import UpdateOne
except ImportError:  # Offline/static QA can import the module without Mongo deps.
    class UpdateOne:  # pragma: no cover - runtime uses pymongo.UpdateOne
        def __init__(self, filter_doc, update_doc, *, upsert=False):
            self._filter = filter_doc
            self._doc = update_doc
            self._upsert = upsert

from collab_utils import release_display_title, track_display_title
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import career_messages
import billbowl_chart_engine
import billbowl_catalog_bridge
import cover_resolver
import core_reality_engine
from performance_runtime import StageTimer
from system_agents import billbowl_agent


def _npc_reality_fields(npc: Dict[str, Any], *, market: Optional[str] = None) -> Dict[str, Any]:
    reality = core_reality_engine.get_npc_artist_reality_profile(npc or {}, market=market)
    commercial = reality.get("commercial_power") or {}
    return {
        "base_tier": reality.get("base_tier") or "mid",
        "base_tier_locked": bool(reality.get("base_tier_locked", True)),
        "commercial_tier": commercial.get("tier") or "mid",
        "commercial_power_score": _safe_float(commercial.get("score")),
        "artist_reality_contract_version": reality.get("version"),
    }


def _player_reality_fields(player: Dict[str, Any]) -> Dict[str, Any]:
    """Expose the player's Core-owned career stage to every Billbowl row."""
    reality = core_reality_engine.get_artist_reality_profile(player or {})
    return {
        "career_tier": reality.get("stage") or "unknown",
        "player_stage": reality.get("stage") or "unknown",
        "core_reality_version": reality.get("version"),
    }


def _player_display_name(player: Optional[Dict[str, Any]]) -> str:
    """Canonical public name for the playable artist.

    The artists collection stores the player's name as stage_name. Some older
    Billbowl code looked for artist_name and fell back to "Player", which made
    Cover Story templates render PLAYER/ARTISTA even when the real stage name
    existed.
    """
    player = player or {}
    for key in ("stage_name", "display_name", "artist_name", "name"):
        value = str(player.get(key) or "").strip()
        if value and value.lower() not in ("player", "artista", "—", "-"):
            return value[:80]
    return "Artista"


def _stable_seed(text: str) -> int:
    """Stable deterministic seed from a string. Replaces Python hash() which
    varies per-process because of PYTHONHASHSEED. Same input across restarts
    → same output.
    """
    h = hashlib.sha256((text or "").encode("utf-8")).hexdigest()
    return int(h[:12], 16)


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------
CHART_IDS = ["hot100", "billbowl200", "artist100", "rising_watch"]
CHART_META: Dict[str, Dict[str, Any]] = {
    "hot100": {
        "id": "hot100",
        "name": "Billbowl Hot 100",
        "kind": "song",
        "size": 100,
        "tagline": "As 100 músicas mais quentes da semana",
        "accent": "#FF3DA5",
    },
    "billbowl200": {
        "id": "billbowl200",
        "name": "Billbowl 200",
        "kind": "album",
        "size": 200,
        "tagline": "Os 200 maiores projetos do momento",
        "accent": "#7B3CFF",
    },
    "artist100": {
        "id": "artist100",
        "name": "Billbowl Artist 100",
        "kind": "artist",
        "size": 100,
        "tagline": "Os 100 artistas mais influentes da semana",
        "accent": "#00E5FF",
    },
    "rising_watch": {
        "id": "rising_watch",
        "name": "Billbowl Rising Watch",
        "kind": "rising",
        "size": 25,
        "tagline": "Nomes em ascensão no radar Billbowl",
        "accent": "#00E5FF",
    },
}

TIER_STRENGTH = {
    "legend":      1.35,
    "superstar":   1.20,
    "big":         1.05,
    "established": 1.00,
    "mid":         0.85,
    "emerging":    0.65,
    "player":      1.00,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(x, d=0) -> int:
    try:
        v = int(x or 0)
        return max(0, v)
    except Exception:
        return d


def _safe_float(x, d=0.0) -> float:
    try:
        v = float(x or 0.0)
        if v != v:
            return d
        return max(0.0, v)
    except Exception:
        return d


# ---------------------------------------------------------------------------
# FORMULAS
# ---------------------------------------------------------------------------
def _artist_strength(entity: Dict[str, Any]) -> float:
    tier = (entity.get("base_tier") or entity.get("career_tier") or entity.get("tier") or "mid").lower()
    return TIER_STRENGTH.get(tier, 1.0)


def _song_chart_components(*, release: Dict[str, Any], artist_ent: Dict[str, Any],
                           weeks_since: int) -> Dict[str, Any]:
    """Billbowl Hot 100 V2 scoring components.

    The heavy chart math lives in ``billbowl_chart_engine.py`` so future
    sales/radio/physical/merch logic can grow without inflating server.py or
    this already-large Billbowl module.
    """
    components = billbowl_chart_engine.hot100_components(
        release, artist_ent or {}, weeks_since=weeks_since, strength=_artist_strength(artist_ent or {})
    )
    # Small controlled jitter for stability (stable across restarts). Keep it
    # outside the pure formula so tests can inspect deterministic components.
    seed_source = f"song|{release.get('id')}|{weeks_since}|v2"
    rng = random.Random(_stable_seed(seed_source))
    points = _safe_float(components.get("points")) * (1.0 + (rng.random() - 0.5) * 0.025)
    components["points"] = max(0.0, points)
    return components


def _song_points(*, release: Dict[str, Any], artist_ent: Dict[str, Any],
                 weeks_since: int) -> float:
    """Billbowl Hot 100 song scoring."""
    return _safe_float(_song_chart_components(
        release=release, artist_ent=artist_ent, weeks_since=weeks_since
    ).get("points"))


def _album_chart_components(*, release: Dict[str, Any], artist_ent: Dict[str, Any],
                            weeks_since: int) -> Dict[str, Any]:
    """Billbowl 200 V2 project scoring components.

    Billbowl 200 is a projects chart only. Singles and individual songs must
    never enter here; they belong to Hot 100. Future physical/merch album
    copies can feed the pure-sales fields handled by billbowl_chart_engine.
    """
    return billbowl_chart_engine.billbowl200_components(
        release, artist_ent or {}, weeks_since=weeks_since, strength=_artist_strength(artist_ent or {})
    )


def _album_points(*, release: Dict[str, Any], artist_ent: Dict[str, Any],
                  weeks_since: int) -> float:
    """Billbowl 200 album/project scoring."""
    return _safe_float(_album_chart_components(
        release=release, artist_ent=artist_ent, weeks_since=weeks_since
    ).get("points"))


def _artist_chart_components(*, artist_ent: Dict[str, Any],
                             recent_releases: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Billbowl Artist 100 V2 scoring components."""
    return billbowl_chart_engine.artist100_components(
        artist_ent or {}, recent_releases or [], strength=_artist_strength(artist_ent or {})
    )


def _artist_points(*, artist_ent: Dict[str, Any],
                   recent_releases: List[Dict[str, Any]]) -> float:
    """Billbowl Artist 100 scoring."""
    return _safe_float(_artist_chart_components(
        artist_ent=artist_ent, recent_releases=recent_releases
    ).get("points"))


def _global_song_points(*, release: Dict[str, Any], artist_ent: Dict[str, Any],
                        weeks_since: int) -> float:
    """DEPRECATED — Global 200 was removed in V1.2. Kept for legacy imports.
    Returns 0.0 so it's a no-op if accidentally called.
    """
    return 0.0


# ---------------------------------------------------------------------------
# ENTITY GATHERING
# ---------------------------------------------------------------------------
async def _gather_player_releases(db, artist_id: str) -> List[Dict[str, Any]]:
    return await db.releases.find(
        {"artist_id": artist_id, "status": "released"}, {"_id": 0}
    ).to_list(500)


async def _gather_npc_releases(db, artist_id: str) -> List[Dict[str, Any]]:
    return await db.npc_releases.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("release_week", -1).to_list(1500)


async def _gather_npcs(db, artist_id: str) -> Dict[str, Dict[str, Any]]:
    npcs = await db.npc_artists.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).to_list(500)
    return {n["id"]: n for n in npcs if n.get("id")}


# ---------------------------------------------------------------------------
# GENERATOR
# ---------------------------------------------------------------------------
async def generate_weekly_snapshot(db, artist_id: str, week: int) -> Dict[str, Any]:
    """Generate Billbowl charts + magazine feed for one save at a given week.

    Returns a summary dict with player-relevant highlights for the weekly
    summary modal.
    """
    timer = StageTimer()
    # These four reads are independent. Running them concurrently removes the
    # old loading waterfall without changing any chart formula or source data.
    player, player_releases, npc_releases, npcs = await asyncio.gather(
        db.artists.find_one({"id": artist_id}, {"_id": 0}),
        _gather_player_releases(db, artist_id),
        _gather_npc_releases(db, artist_id),
        _gather_npcs(db, artist_id),
    )
    timer.mark("source_load")

    # Build song/album lists with points
    hot100_rows: List[Dict[str, Any]] = []
    album_rows: List[Dict[str, Any]] = []
    # Billbowl is a read-only consumer of NPC catalog truth. Legacy saves may
    # still need an in-memory deterministic tracklist fallback, but chart
    # calculation must never repair/persist npc_releases.
    npc_tracklist_readonly_fallbacks = 0

    def _cover_payload(r: Dict[str, Any], track: Optional[Dict[str, Any]] = None, artist_name: Optional[str] = None) -> Dict[str, Any]:
        payload = cover_resolver.resolve_cover_payload(
            r or {},
            track=track,
            artist_name=artist_name or r.get("artist_name") or r.get("npc_name"),
            fallback_genre=r.get("genre"),
            build_template=None,
        )
        if not payload.get("cover_color"):
            payload["cover_color"] = r.get("cover_color") or "#7B3CFF"
        return payload

    def _sorted_tracks(r: Dict[str, Any]) -> List[Dict[str, Any]]:
        tracks = [t for t in (r.get("tracks") or []) if isinstance(t, dict)]
        return sorted(tracks, key=lambda t: _safe_int(t.get("order"), 999))

    def _track_stream_share(track: Dict[str, Any], tracks: List[Dict[str, Any]], index: int) -> float:
        """Return a stable share of release streams for one track.

        Player releases often only store release-level weekly streams, while NPC
        tracklists store per-track totals. We use per-track stream share when it
        exists; otherwise use a deterministic editorial distribution with a
        lead-track bias so album tracks can compete on Hot 100 without showing
        the album itself there.
        """
        explicit_weekly_total = sum(_safe_float(t.get("weekly_streams")) for t in tracks)
        if explicit_weekly_total > 0:
            return max(0.0, _safe_float(track.get("weekly_streams")) / explicit_weekly_total)
        explicit_total = sum(_safe_float(t.get("total_streams") or t.get("streams")) for t in tracks)
        if explicit_total > 0:
            return max(0.0, _safe_float(track.get("total_streams") or track.get("streams")) / explicit_total)
        weights: List[float] = []
        for i, t in enumerate(tracks):
            if bool(t.get("is_lead")) or i == 0:
                weights.append(1.35)
            elif i < 3:
                weights.append(1.12)
            else:
                weights.append(max(0.58, 1.0 - i * 0.035))
        denom = sum(weights) or 1.0
        return max(0.0, weights[index] / denom)

    def _hot100_rows_from_release(
        *,
        release: Dict[str, Any],
        artist_ent: Dict[str, Any],
        weeks_since: int,
        row_base: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Build Hot 100 song rows from a release.

        Rules:
        - singles chart as the single title;
        - EP/album titles never chart on Hot 100;
        - individual EP/album tracks may chart on Hot 100.
        """
        release_type = (release.get("release_type") or "single").lower()
        tracks = _sorted_tracks(release)
        out: List[Dict[str, Any]] = []

        if release_type == "single":
            song_doc = dict(release)
            song_doc["id"] = release.get("id") or row_base.get("release_id")
            lead_track = tracks[0] if tracks else {}
            display_title = (
                release_display_title(release, player_name=artist_ent.get("stage_name") or artist_ent.get("name"))
                if release.get("featured_player")
                else track_display_title(lead_track) if lead_track else str(release.get("title") or "Untitled")
            )
            song_doc["title"] = display_title
            song_doc["weekly_streams"] = _safe_int(release.get("weekly_streams"))
            song_doc["total_streams"] = _safe_int(release.get("total_streams"))
            components = _song_chart_components(release=song_doc, artist_ent=artist_ent, weeks_since=weeks_since)
            pts = _safe_float(components.get("points"))
            out.append({
                **row_base,
                **_cover_payload(release, lead_track, row_base.get("artist_name")),
                "title": display_title,
                "release_type": "single",
                "entity_type": "release",
                "entity_id": str(release.get("id") or row_base.get("release_id") or ""),
                "canonical_song_id": str(lead_track.get("song_id") or lead_track.get("id") or release.get("id") or ""),
                "track_id": str(lead_track.get("song_id") or lead_track.get("id") or release.get("id") or ""),
                "weekly_streams": _safe_int(song_doc.get("weekly_streams")),
                "total_streams": _safe_int(song_doc.get("total_streams")),
                "global_weekly_streams": _safe_int(components.get("global_weekly_streams")),
                "chart_formula_version": components.get("formula_version"),
                "chart_components": components,
                "primary_market": components.get("primary_market"),
                "top_markets": components.get("top_markets") or [],
                "active_markets": components.get("active_markets") or 0,
                "points": pts,
            })
            return out

        # EP/album: only tracks enter Hot 100. If a legacy project has no
        # tracklist, skip Hot 100 rather than showing the project title as a
        # song. Billbowl 200 will still show the project.
        if release_type not in ("ep", "album") or not tracks:
            return out

        rel_weekly = _safe_float(release.get("weekly_streams"))
        rel_total = _safe_float(release.get("total_streams"))
        for idx, track in enumerate(tracks):
            base_title = (track.get("title") or f"Track {idx + 1}").strip()
            title = track_display_title(track)
            track_id = str(track.get("song_id") or track.get("id") or f"t{idx + 1}")
            entity_id = f"{release.get('id')}::track::{track_id}"
            share = _track_stream_share(track, tracks, idx)
            weekly = int(max(0, rel_weekly * share))
            total = int(max(0, rel_total * share))
            # If NPC track totals exist but release total is stale/missing, let
            # the track totals carry a small weekly signal.
            if total <= 0 and _safe_int(track.get("streams")) > 0:
                total = _safe_int(track.get("streams"))
            if weekly <= 0 and total > 0:
                weekly = max(1, int(total * 0.08))
            if weekly <= 0 and total <= 0:
                continue
            song_doc = dict(release)
            song_doc.update({
                "id": entity_id,
                "title": title,
                "release_type": "song",
                "weekly_streams": weekly,
                "total_streams": total,
                "market_weekly_streams": billbowl_chart_engine.derive_track_market_streams(
                    release.get("market_weekly_streams"), share
                ),
                "market_total_streams": billbowl_chart_engine.derive_track_market_streams(
                    release.get("market_total_streams"), share
                ),
                "song_sales": int(_safe_int(release.get("song_sales")) * share),
                "digital_song_sales": int(_safe_int(release.get("digital_song_sales")) * share),
                "physical_song_sales": int(_safe_int(release.get("physical_song_sales")) * share),
                "radio_impressions": int(_safe_float(release.get("radio_impressions")) * share),
                "replay_value": track.get("replay_value") or release.get("replay_value") or 1.0,
                "tracks": [track],
            })
            components = _song_chart_components(release=song_doc, artist_ent=artist_ent, weeks_since=weeks_since)
            pts = _safe_float(components.get("points"))
            out.append({
                **row_base,
                **_cover_payload(release, track, row_base.get("artist_name")),
                "title": title,
                "release_type": "song",
                "parent_release_type": release_type,
                "parent_release_title": release.get("title"),
                "track_id": track_id,
                "canonical_song_id": track_id,
                "entity_type": "track",
                "entity_id": entity_id,
                "weekly_streams": weekly,
                "total_streams": total,
                "global_weekly_streams": _safe_int(components.get("global_weekly_streams")),
                "chart_formula_version": components.get("formula_version"),
                "chart_components": components,
                "primary_market": components.get("primary_market"),
                "top_markets": components.get("top_markets") or [],
                "active_markets": components.get("active_markets") or 0,
                "points": pts,
            })
        return out

    # PLAYER releases
    for r in player_releases:
        weeks_since = max(0, int(week) - int(r.get("release_week") or week))
        # For fresh player: only chart if release has real streams
        if _safe_int(r.get("weekly_streams") or r.get("total_streams")) <= 0:
            continue
        release_type = (r.get("release_type") or "single").lower()
        row_common = {
            "release_id": r["id"],
            "artist_id": r["artist_id"],
            "artist_name": (player or {}).get("stage_name") or "—",
            "npc_id": None,
            "is_player": True,
            "title": r.get("title"),
            "release_type": release_type,
            "genre": r.get("genre"),
            **_player_reality_fields(player or {}),
            # Players have no immutable NPC roster class. Their only formal
            # career classification is the Core-owned progressive stage above.
            "roster_tier": None,
            "legacy_status": (player or {}).get("legacy_status"),
            "legacy_score": _safe_float((player or {}).get("legacy_score") or (player or {}).get("legacy_score_seed")),
            "legacy_floor": _safe_float((player or {}).get("legacy_floor")),
            "current_heat": _safe_float((player or {}).get("current_heat") or (player or {}).get("hype")),
            "fame": _safe_float((player or {}).get("fame")),
            "listener_momentum": _safe_float((player or {}).get("listener_momentum")),
            "release_week": int(r.get("release_week") or week),
            "release_age_weeks": weeks_since,
            "weekly_streams": _safe_int(r.get("weekly_streams")),
            "total_streams": _safe_int(r.get("total_streams")),
            **_cover_payload(r, artist_name=(player or {}).get("stage_name") or "—"),
        }
        hot100_rows.extend(_hot100_rows_from_release(
            release=r, artist_ent=player or {}, weeks_since=weeks_since, row_base=row_common,
        ))
        if release_type in ("ep", "album"):
            alb_components = _album_chart_components(release=r, artist_ent=player or {}, weeks_since=weeks_since)
            alb_pts = _safe_float(alb_components.get("points"))
            if alb_pts > 0:
                album_rows.append({
                    **row_common,
                    "global_weekly_streams": _safe_int(alb_components.get("global_weekly_streams")),
                    "chart_formula_version": alb_components.get("formula_version"),
                    "chart_components": alb_components,
                    "chart_units": alb_components.get("album_units"),
                    "primary_market": alb_components.get("primary_market"),
                    "top_markets": alb_components.get("top_markets") or [],
                    "active_markets": alb_components.get("active_markets") or 0,
                    "points": alb_pts,
                })

    # NPC releases — synthesize weekly_streams if missing (from listeners)
    from streamify_world_v1 import ensure_npc_cover_asset_fields  # local dep
    import npc_tracklist_v1  # local dep

    def _synthesize_weekly(npc: Dict[str, Any], r: Dict[str, Any],
                           weeks_since: int) -> int:
        # Simple stream model for NPCs whose npc_releases don't track streams:
        # scale listeners by tier/momentum with age decay.
        listeners = _safe_float(npc.get("current_monthly_listeners")
                                or npc.get("monthly_listeners") or 0)
        if listeners <= 0:
            return 0
        tier_mult = _artist_strength(npc)
        quality = _safe_float(r.get("avg_quality") or 60, 60.0) / 100.0
        age = max(0.25, 1.0 / (1.0 + weeks_since * 0.5))
        base = listeners * 0.30 * tier_mult * (0.5 + quality) * age
        # jitter (stable across restarts)
        rng = random.Random(_stable_seed(f"npc-weekly|{r.get('id')}|{week}"))
        base *= 0.85 + rng.random() * 0.30
        return int(max(0, base))

    for r in npc_releases[:1200]:
        weeks_since = max(0, int(week) - int(r.get("release_week") or week))
        if weeks_since > 26:
            continue
        npc = npcs.get(r.get("npc_id")) or {}
        weekly = _safe_int(r.get("weekly_streams"))
        if weekly <= 0:
            weekly = _synthesize_weekly(npc, r, weeks_since)
            if weekly <= 0:
                continue
        # Merge cover asset for NPC
        cover_fields = ensure_npc_cover_asset_fields(r, artist_id=r.get("npc_id"))
        rr = dict(r)
        for k, v in cover_fields.items():
            if v is not None and rr.get(k) in (None, ""):
                rr[k] = v
        rr["weekly_streams"] = weekly
        # Chart Foundation V2: NPC releases generated before Market Foundation
        # may not have a market split. Derive one locally so Billbowl can still
        # apply regional reach without mutating historical release documents here.
        if not any(billbowl_chart_engine.clean_market_streams(rr.get("market_weekly_streams")).values()):
            try:
                import market_engine  # local pure helper; keeps server.py untouched
                rr["market_weekly_streams"] = market_engine.distribute_npc_release_streams(npc, weekly, release=rr)
            except Exception:
                rr["market_weekly_streams"] = rr.get("market_weekly_streams") or {}
        release_type = (rr.get("release_type") or "single").lower()
        if release_type in ("ep", "album"):
            try:
                if not npc_tracklist_v1.tracklist_structure_valid(rr):
                    npc_tracklist_readonly_fallbacks += 1
                rr["tracks"] = npc_tracklist_v1.get_npc_tracklist_readonly(rr)
            except Exception:
                rr["tracks"] = rr.get("tracks") or []

        row_common = {
            "release_id": rr["id"],
            "artist_id": artist_id,
            "artist_name": npc.get("display_name") or npc.get("name") or "—",
            "npc_id": npc.get("id"),
            "is_player": False,
            "title": rr.get("title"),
            "release_type": release_type,
            "genre": rr.get("genre") or npc.get("main_genre"),
            "career_tier": npc.get("base_tier") or npc.get("career_tier") or npc.get("tier") or "mid",
            "roster_tier": npc.get("tier"),
            "legacy_status": npc.get("legacy_status") or (npc.get("career_history") or {}).get("legacy_status"),
            "legacy_score": _safe_float(npc.get("legacy_score") or npc.get("legacy_score_seed")),
            "legacy_floor": _safe_float(npc.get("legacy_floor")),
            "current_heat": _safe_float(npc.get("current_heat") or npc.get("hype")),
            "fame": _safe_float(npc.get("fame") or npc.get("rating")),
            "listener_momentum": _safe_float(npc.get("listener_momentum")),
            **_npc_reality_fields(npc, market=str((rr.get("primary_market") or npc.get("primary_market") or ""))),
            "release_week": int(rr.get("release_week") or week),
            "release_age_weeks": weeks_since,
            "weekly_streams": weekly,
            "total_streams": _safe_int(rr.get("total_streams")),
            **_cover_payload(rr, artist_name=npc.get("display_name") or npc.get("name") or "—"),
        }
        hot100_rows.extend(_hot100_rows_from_release(
            release=rr, artist_ent=npc, weeks_since=weeks_since, row_base=row_common,
        ))
        if release_type in ("ep", "album"):
            alb_components = _album_chart_components(release=rr, artist_ent=npc, weeks_since=weeks_since)
            alb_pts = _safe_float(alb_components.get("points"))
            if alb_pts > 0:
                album_rows.append({
                    **row_common,
                    "global_weekly_streams": _safe_int(alb_components.get("global_weekly_streams")),
                    "chart_formula_version": alb_components.get("formula_version"),
                    "chart_components": alb_components,
                    "chart_units": alb_components.get("album_units"),
                    "primary_market": alb_components.get("primary_market"),
                    "top_markets": alb_components.get("top_markets") or [],
                    "active_markets": alb_components.get("active_markets") or 0,
                    "points": alb_pts,
                })

    # F3 project truth: the same canonical song can exist as a prior single
    # and later as an album/EP track. Keep only the strongest Hot 100 candidate
    # for that song and artist; project charts remain separate.
    deduped_hot100: Dict[str, Dict[str, Any]] = {}
    for row in hot100_rows:
        artist_key = "player" if row.get("is_player") else str(row.get("npc_id") or row.get("artist_name") or "")
        song_key = str(row.get("canonical_song_id") or "").strip()
        if not song_key:
            song_key = " ".join(str(row.get("title") or "").strip().casefold().split())
        key = f"{artist_key}|{song_key}"
        previous = deduped_hot100.get(key)
        if previous is None or _safe_float(row.get("points")) > _safe_float(previous.get("points")):
            deduped_hot100[key] = row
    hot100_rows = list(deduped_hot100.values())

    # Billbowl 200 catalog-depth bridge. Historical NPC catalogs remain
    # aggregate-only in saves, but durable catalog listening can still occupy
    # the projects chart. These chart-only anchors never become Streamify
    # releases and never consume annual release plans.
    catalog_anchor_rows = billbowl_catalog_bridge.fill_billbowl200_rows(
        save_artist_id=artist_id,
        current_week=int(week),
        npcs=npcs,
        existing_rows=album_rows,
        target_size=CHART_META["billbowl200"]["size"],
    )
    for catalog_row in catalog_anchor_rows:
        anchor_release = dict(catalog_row.pop("catalog_anchor_release", {}) or {})
        npc = npcs.get(catalog_row.get("npc_id")) or {}
        cover_fields = ensure_npc_cover_asset_fields(
            anchor_release,
            artist_id=catalog_row.get("npc_id"),
        )
        anchor_release.update({k: v for k, v in cover_fields.items() if v is not None})
        catalog_row.update(_cover_payload(
            anchor_release,
            artist_name=npc.get("display_name") or npc.get("name") or "—",
        ))
        album_rows.append(catalog_row)

    # ARTIST 100
    artist_rows: List[Dict[str, Any]] = []
    # Player
    if player:
        recent_p = [r for r in player_releases if int(week) - int(r.get("release_week") or 0) < 8]
        artist_components = _artist_chart_components(artist_ent=player, recent_releases=recent_p)
        pts = _safe_float(artist_components.get("points"))
        if pts > 0:
            artist_rows.append({
                "release_id": None,
                "artist_id": artist_id,
                "artist_name": player.get("stage_name") or "—",
                "npc_id": None,
                "is_player": True,
                "title": player.get("stage_name"),
                "genre": player.get("primary_genre"),
                **_player_reality_fields(player),
                "roster_tier": None,
                "legacy_status": player.get("legacy_status"),
                "legacy_score": _safe_float(player.get("legacy_score") or player.get("legacy_score_seed")),
                "legacy_floor": _safe_float(player.get("legacy_floor")),
                "current_heat": _safe_float(player.get("current_heat") or player.get("hype")),
                "fame": _safe_float(player.get("fame")),
                "listener_momentum": _safe_float(player.get("listener_momentum")),
                "weekly_streams": _safe_int(
                    player.get("weekly_streams")
                    or player.get("streams_this_week")
                    or sum(billbowl_chart_engine.weekly_streams(r) for r in recent_p)
                ),
                "total_streams": _safe_int(player.get("total_streams")),
                "monthly_listeners": _safe_int(
                    player.get("current_monthly_listeners") or player.get("monthly_listeners")
                ),
                "cover_b64": player.get("profile_image_b64"),
                "cover_asset_id": None,
                "cover_image_url": None,
                "cover_asset": None,
                "cover_template": None,
                "cover_color": "#1DB954",
                "chart_formula_version": artist_components.get("formula_version"),
                "chart_components": artist_components,
                "primary_market": artist_components.get("primary_market"),
                "top_markets": artist_components.get("top_markets") or [],
                "active_markets": artist_components.get("active_markets") or 0,
                "points": pts,
            })
    # NPCs — build the 12-week release window once. The previous code scanned
    # the full npc_releases list for every NPC (O(N_artists * N_releases)).
    npc_recent_releases: Dict[str, List[Dict[str, Any]]] = {}
    for release in npc_releases:
        npc_id = str(release.get("npc_id") or "")
        if not npc_id:
            continue
        if int(week) - int(release.get("release_week") or 0) < 12:
            npc_recent_releases.setdefault(npc_id, []).append(release)

    for nid, n in npcs.items():
        recent_n = npc_recent_releases.get(str(nid), [])
        artist_components = _artist_chart_components(artist_ent=n, recent_releases=recent_n)
        pts = _safe_float(artist_components.get("points"))
        if pts <= 0:
            continue
        artist_rows.append({
            "release_id": None,
            "artist_id": artist_id,
            "artist_name": n.get("display_name") or n.get("name") or "—",
            "npc_id": nid,
            "is_player": False,
            "title": n.get("display_name") or n.get("name"),
            "genre": n.get("main_genre") or n.get("genre"),
            "career_tier": n.get("base_tier") or n.get("career_tier") or n.get("tier") or "mid",
            "roster_tier": n.get("tier"),
            "legacy_status": n.get("legacy_status") or (n.get("career_history") or {}).get("legacy_status"),
            "legacy_score": _safe_float(n.get("legacy_score") or n.get("legacy_score_seed")),
            "legacy_floor": _safe_float(n.get("legacy_floor")),
            "current_heat": _safe_float(n.get("current_heat") or n.get("hype")),
            "fame": _safe_float(n.get("fame") or n.get("rating")),
            "listener_momentum": _safe_float(n.get("listener_momentum")),
            **_npc_reality_fields(n, market=str(n.get("primary_market") or "")),
            "weekly_streams": _safe_int(
                sum(billbowl_chart_engine.weekly_streams(r) for r in recent_n)
            ),
            "total_streams": _safe_int(n.get("total_streams") or 0),
            "monthly_listeners": _safe_int(
                n.get("current_monthly_listeners") or n.get("monthly_listeners")
            ),
            "cover_b64": None,
            "cover_asset_id": None,
            "cover_image_url": n.get("avatar_external_url"),
            "cover_asset": n.get("avatar_external_url"),
            "cover_template": None,
            "cover_color": n.get("cover_color") or "#7B3CFF",
            "chart_formula_version": artist_components.get("formula_version"),
            "chart_components": artist_components,
            "primary_market": artist_components.get("primary_market"),
            "top_markets": artist_components.get("top_markets") or [],
            "active_markets": artist_components.get("active_markets") or 0,
            "points": pts,
        })

    # Sprint 2.6 — Artist 100 consumes current Billbowl performance instead
    # of leaning mainly on lifetime audience. Legacy can stabilize an artist,
    # but active songs/projects decide the weekly order.
    preliminary_hot = sorted(hot100_rows, key=lambda x: -_safe_float(x.get("points")))[:100]
    preliminary_albums = sorted(album_rows, key=lambda x: -_safe_float(x.get("points")))[:200]
    presence_by_artist: Dict[str, Dict[str, float]] = {}

    def _presence_key(row: Dict[str, Any]) -> str:
        return "player" if row.get("is_player") else str(row.get("npc_id") or "")

    for idx, row in enumerate(preliminary_hot, start=1):
        key = _presence_key(row)
        if not key:
            continue
        bucket = presence_by_artist.setdefault(key, {"hot100": 0.0, "billbowl200": 0.0})
        bucket["hot100"] += max(0.0, (101 - idx) * 0.55)
    for idx, row in enumerate(preliminary_albums, start=1):
        key = _presence_key(row)
        if not key:
            continue
        bucket = presence_by_artist.setdefault(key, {"hot100": 0.0, "billbowl200": 0.0})
        bucket["billbowl200"] += max(0.0, (201 - idx) * 0.18)

    for row in artist_rows:
        key = _presence_key(row)
        presence = presence_by_artist.get(key) or {"hot100": 0.0, "billbowl200": 0.0}
        song_presence = min(65.0, _safe_float(presence.get("hot100")))
        project_presence = min(45.0, _safe_float(presence.get("billbowl200")))
        current_presence = min(85.0, song_presence + project_presence)
        row["points"] = _safe_float(row.get("points")) + current_presence
        components = dict(row.get("chart_components") or {})
        components.update({
            "hot100_presence_score": round(song_presence, 4),
            "billbowl200_presence_score": round(project_presence, 4),
            "current_chart_presence_score": round(current_presence, 4),
            "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
        })
        row["chart_components"] = components

    # ---- Sort + rank + prev-rank merge ----
    charts_final: Dict[str, List[Dict[str, Any]]] = {}
    charts_full: Dict[str, List[Dict[str, Any]]] = {
        "hot100": sorted(hot100_rows, key=lambda x: -x["points"]),
        "billbowl200": sorted(album_rows, key=lambda x: -x["points"]),
        "artist100": sorted(artist_rows, key=lambda x: -x["points"]),
    }

    timer.mark("candidate_build")

    # Load previous week snapshot (for movement)
    prev_snapshot = await db.billbowl_chart_entries.find(
        {"artist_id": artist_id, "week": int(week) - 1}, {"_id": 0}
    ).to_list(3000)
    # V1.2 — only iterate over persisted chart ids (excludes rising_watch,
    # which is now derived from live artist100 + hot100 data on read).
    PERSISTED_CHART_IDS = ["hot100", "billbowl200", "artist100"]
    prev_by_chart: Dict[str, Dict[str, Dict[str, Any]]] = {c: {} for c in PERSISTED_CHART_IDS}
    for e in prev_snapshot:
        cid = e.get("chart_id")
        if cid in prev_by_chart:
            key = _entity_key(e)
            if key:
                prev_by_chart[cid][key] = e

    # Sprint 2.6 — support-aware chart memory. Previous rank can stabilize a
    # title only while its underlying points are holding; sharp consumption
    # declines remove the boost instead of freezing the chart.
    for cid in PERSISTED_CHART_IDS:
        chart_size = CHART_META[cid]["size"]
        prev_map = prev_by_chart.get(cid, {})
        for row in charts_full[cid]:
            key = _entity_key(row)
            prev = prev_map.get(key) if key else None
            memory = billbowl_agent.bounded_chart_memory(
                chart_id=cid,
                base_points=_safe_float(row.get("points")),
                previous=prev,
                chart_size=chart_size,
                release_age_weeks=_safe_int(row.get("release_age_weeks")),
            )
            row["points"] = _safe_float(memory.get("points"))
            row["chart_memory"] = memory
        charts_full[cid] = sorted(charts_full[cid], key=lambda x: -_safe_float(x.get("points")))

    # Load only history needed by entities that can actually enter this
    # edition. Long saves can accumulate thousands of historical chart rows;
    # reading the whole save every week made runtime grow with save age.
    history_entity_ids = sorted({
        _entity_id(row)
        for cid in PERSISTED_CHART_IDS
        for row in (charts_full.get(cid) or [])[: CHART_META[cid]["size"]]
        if _entity_id(row)
    })
    history_filter: Dict[str, Any] = {
        "artist_id": artist_id,
        "chart_id": {"$in": PERSISTED_CHART_IDS},
    }
    if history_entity_ids:
        history_filter["entity_id"] = {"$in": history_entity_ids}
    else:
        history_filter["entity_id"] = {"$in": []}
    history_projection = {
        "_id": 0,
        "chart_id": 1,
        "entity_type": 1,
        "entity_id": 1,
        "peak": 1,
        "debut_position": 1,
        "first_week": 1,
        "last_seen_week": 1,
        "weeks_on_chart": 1,
        "current_chart_run": 1,
    }
    hist_docs = await db.billbowl_chart_history.find(
        history_filter, history_projection
    ).to_list(max(500, len(history_entity_ids) * 4))
    hist_by_key: Dict[str, Dict[str, Any]] = {}
    for h in hist_docs:
        k = f"{h.get('chart_id')}|{h.get('entity_type')}|{h.get('entity_id')}"
        hist_by_key[k] = h

    player_highlights: List[Dict[str, Any]] = []
    articles: List[Dict[str, Any]] = []

    # Clear old current week (idempotent)
    await db.billbowl_chart_entries.delete_many(
        {"artist_id": artist_id, "week": int(week)}
    )
    # V1.2 migration: nuke legacy global200 entries and history so the old
    # tab data doesn't leak into the new Rising Watch UI.
    await db.billbowl_chart_entries.delete_many(
        {"artist_id": artist_id, "chart_id": "global200"}
    )
    await db.billbowl_chart_history.delete_many(
        {"artist_id": artist_id, "chart_id": "global200"}
    )
    timer.mark("history_load_and_cleanup")

    # We'll batch-insert entries at the end
    all_new_entries: List[Dict[str, Any]] = []
    all_history_updates: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

    for cid, rows in charts_full.items():
        meta = CHART_META[cid]
        size = meta["size"]
        trimmed = rows[:size]
        prev_map = prev_by_chart.get(cid, {})

        for i, row in enumerate(trimmed):
            rank = i + 1
            key = _entity_key(row)
            prev = prev_map.get(key) if key else None
            prev_rank = int(prev.get("rank")) if prev else None
            # History
            hist_key = f"{cid}|{_entity_type(row)}|{_entity_id(row)}"
            hist = hist_by_key.get(hist_key) or {}
            peak = min(rank, int(hist.get("peak") or rank))
            first_week = int(hist.get("first_week") or week)
            debut_position = int(hist.get("debut_position") or rank)
            last_charted_week = int(hist.get("last_seen_week") or 0) or None
            # weeks_on_chart is cumulative across exits/re-entries; chart_run is
            # consecutive tenure in the current run. Regenerating the same week
            # must be idempotent and cannot add a phantom extra chart week.
            already_counted_this_week = int(hist.get("last_seen_week") or 0) == int(week)
            weeks_on_chart = int(hist.get("weeks_on_chart") or 0) + (0 if already_counted_this_week else 1)
            if already_counted_this_week:
                current_chart_run = max(1, int(hist.get("current_chart_run") or 1))
            else:
                current_chart_run = int(hist.get("current_chart_run") or 0) + 1 if prev_rank is not None else 1
            # Movement
            if prev_rank is None:
                movement = "new" if int(hist.get("weeks_on_chart") or 0) == 0 else "re"
            elif prev_rank == rank:
                movement = "same"
            elif prev_rank > rank:
                movement = "up"
            else:
                movement = "down"
            delta = None
            if isinstance(prev_rank, int):
                delta = prev_rank - rank  # +5 means climbed 5

            # Chart status badges (multiple can co-exist)
            statuses: List[str] = []
            is_new_peak = (peak == rank) and (prev_rank is None or prev_rank > rank)
            if rank == 1:
                statuses.append("number_one")
            if rank <= 10:
                statuses.append("top_10")
            if movement == "new":
                statuses.append("new")
            if movement == "re":
                statuses.append("re_entry")
            if is_new_peak and movement in ("up", "new"):
                statuses.append("new_peak")
            if isinstance(delta, int) and delta >= 10:
                statuses.append("biggest_gainer")
            if isinstance(delta, int) and delta <= -10:
                statuses.append("falling_fast")
            if weeks_on_chart >= 10 and movement == "same":
                statuses.append("steady_hit")

            # V1.2 — editorial momentum + subtitle. Purely computed from
            # chart position/movement, never from streaming dashboard metrics.
            momentum_label = _compute_momentum_label(
                movement=movement, delta=delta, rank=rank,
                peak=peak, weeks_on_chart=weeks_on_chart,
            )
            editorial_subtitle = _compute_editorial_subtitle(
                kind=meta["kind"], rank=rank, peak=peak,
                weeks_on_chart=weeks_on_chart,
                delta=delta, movement=movement,
                is_new_peak=is_new_peak,
            )
            # Chart Influence score (0..100) — Billbowl-branded metric.
            # It's a normalized version of `points`, shifted by peak. This is
            # what Artist 100 leads with (not monthly listeners).
            chart_influence = _compute_chart_influence(
                points=_safe_float(row.get("points")),
                rank=rank, peak=peak, weeks_on_chart=weeks_on_chart,
            )

            explanation = billbowl_agent.movement_reasons(
                current={**row, "points": _safe_float(row.get("points"))},
                previous=prev,
                movement=movement,
                delta=delta,
            )

            entry = {
                "artist_id": artist_id,
                "chart_id": cid,
                "chart_name": meta["name"],
                "kind": meta["kind"],
                "week": int(week),
                "rank": rank,
                "previous_rank": prev_rank,
                "delta": delta,
                "movement": movement,
                "statuses": statuses,
                "peak_position": peak,
                "debut_position": debut_position,
                "first_week": first_week,
                "last_charted_week": last_charted_week,
                "weeks_on_chart": weeks_on_chart,
                "current_chart_run": current_chart_run,
                "is_player": bool(row.get("is_player")),
                "release_id": row.get("release_id"),
                "npc_id": row.get("npc_id"),
                "entity_type": _entity_type(row),
                "entity_id": _entity_id(row),
                "artist_name": row.get("artist_name"),
                "title": row.get("title"),
                "release_type": row.get("release_type"),
                "genre": row.get("genre"),
                "career_tier": row.get("career_tier"),
                "roster_tier": row.get("roster_tier"),
                "legacy_status": row.get("legacy_status"),
                "legacy_score": _safe_float(row.get("legacy_score")),
                "legacy_floor": _safe_float(row.get("legacy_floor")),
                "current_heat": _safe_float(row.get("current_heat")),
                "fame": _safe_float(row.get("fame")),
                "listener_momentum": _safe_float(row.get("listener_momentum")),
                "release_week": row.get("release_week"),
                "release_age_weeks": _safe_int(row.get("release_age_weeks")),
                "points": round(_safe_float(row.get("points")), 2),
                "previous_points": round(_safe_float((prev or {}).get("points")), 2) if prev else None,
                "points_change": round(_safe_float(row.get("points")) - _safe_float((prev or {}).get("points")), 2) if prev else None,
                "movement_reasons": explanation,
                "chart_memory": row.get("chart_memory") or {},
                "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
                "chart_influence": chart_influence,
                "chart_formula_version": row.get("chart_formula_version") or billbowl_chart_engine.FORMULA_VERSION,
                "chart_components": row.get("chart_components") or {},
                "chart_units": row.get("chart_units"),
                "primary_market": row.get("primary_market"),
                "top_markets": row.get("top_markets") or [],
                "active_markets": row.get("active_markets") or 0,
                "momentum_label": momentum_label,
                "editorial_subtitle": editorial_subtitle,
                "weekly_streams": _safe_int(row.get("weekly_streams")),
                "global_weekly_streams": _safe_int(row.get("global_weekly_streams") or row.get("weekly_streams")),
                "total_streams": _safe_int(row.get("total_streams")),
                "monthly_listeners": _safe_int(row.get("monthly_listeners") or 0),
                "cover_b64": row.get("cover_b64"),
                "cover_asset_id": row.get("cover_asset_id"),
                "cover_image_url": row.get("cover_image_url"),
                "cover_asset": row.get("cover_asset"),
                "cover_template": row.get("cover_template"),
                "cover_color": row.get("cover_color"),
                "cover_rule": row.get("cover_rule"),
                "cover_owner": row.get("cover_owner"),
                "cover_identity_key": row.get("cover_identity_key"),
                "release_catalog_agent_version": row.get("release_catalog_agent_version"),
                "chart_only": bool(row.get("chart_only")),
                "catalog_anchor": bool(row.get("catalog_anchor")),
                "catalog_role": row.get("catalog_role"),
                "billbowl_catalog_bridge_version": row.get("billbowl_catalog_bridge_version"),
                "_delta_this_week": delta,
                "created_at": _now(),
            }
            all_new_entries.append(entry)

            history_update: Dict[str, Any] = {"$set": {
                "artist_id": artist_id,
                "chart_id": cid,
                "entity_type": _entity_type(row),
                "entity_id": _entity_id(row),
                "peak": peak,
                "debut_position": debut_position,
                "first_week": first_week,
                "last_seen_week": int(week),
                "last_rank": rank,
                "weeks_on_chart": weeks_on_chart,
                "current_chart_run": current_chart_run,
                "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
                "updated_at": _now(),
            }}
            if not already_counted_this_week:
                history_update["$push"] = {
                    "rank_history": {"$each": [{
                        "week": int(week), "rank": rank,
                        "points": round(_safe_float(row.get("points")), 2),
                    }], "$slice": -52}
                }
            all_history_updates.append((
                {"artist_id": artist_id, "chart_id": cid,
                 "entity_type": _entity_type(row), "entity_id": _entity_id(row)},
                history_update,
            ))

            # Player highlights collector. Facts are independent: a debut at
            # #1 can correctly report both events instead of losing one to elif.
            if entry["is_player"]:
                base = {
                    "chart_id": cid,
                    "chart_name": meta["name"],
                    "rank": rank,
                    "previous_rank": prev_rank,
                    "title": row.get("title"),
                    "entity_type": entry.get("entity_type"),
                    "entity_id": entry.get("entity_id"),
                }
                if movement == "new":
                    player_highlights.append({"kind": "chart_debut", **base})
                if movement == "re":
                    player_highlights.append({"kind": "chart_reentry", **base})
                if rank == 1 and (prev_rank or 0) != 1:
                    player_highlights.append({"kind": "chart_number_one", **base})
                if isinstance(delta, int) and delta >= 5:
                    player_highlights.append({"kind": "chart_climb", "delta": delta, **base})
                if isinstance(delta, int) and delta <= -5:
                    player_highlights.append({"kind": "chart_decline", "delta": delta, **base})
                if is_new_peak:
                    player_highlights.append({"kind": "chart_new_peak", **base})
                if movement == "same" and rank <= 10:
                    player_highlights.append({"kind": "chart_hold", **base})

        current_keys = {_entity_key(row) for row in trimmed if _entity_key(row)}
        for previous_key, previous_entry in prev_map.items():
            if previous_key in current_keys or not bool(previous_entry.get("is_player")):
                continue
            player_highlights.append({
                "kind": "chart_exit",
                "chart_id": cid,
                "chart_name": meta["name"],
                "rank": None,
                "previous_rank": previous_entry.get("rank"),
                "title": previous_entry.get("title"),
                "entity_type": previous_entry.get("entity_type"),
                "entity_id": previous_entry.get("entity_id"),
            })

        charts_final[cid] = trimmed

    # Sprint 2.6 — badges with chart-wide meaning are assigned only after the
    # full edition exists. This guarantees one Hot Shot Debut and one Biggest
    # Gainer per chart instead of labeling every large movement the same way.
    for cid in PERSISTED_CHART_IDS:
        chart_entries = [e for e in all_new_entries if e.get("chart_id") == cid]
        billbowl_agent.assign_chart_wide_badges(chart_entries, cid)

    if all_new_entries:
        await db.billbowl_chart_entries.insert_many([dict(e) for e in all_new_entries])
    if all_history_updates:
        # Before F2 this loop issued up to 400 sequential update_one network
        # round-trips every week. bulk_write preserves every independent upsert
        # and rank-history rule in one Mongo command.
        history_ops = [
            UpdateOne(filt, upd, upsert=True)
            for filt, upd in all_history_updates
        ]
        await db.billbowl_chart_history.bulk_write(history_ops, ordered=False)

    # Trim old chart snapshots (keep only current + previous week)
    keep_weeks = [int(week), int(week) - 1]
    await db.billbowl_chart_entries.delete_many(
        {"artist_id": artist_id, "week": {"$nin": keep_weeks}}
    )
    timer.mark("chart_persistence")

    # ---- Rising Watch (derived from live entries; not persisted separately)
    # Keep the official Artist 100 at 100 positions, but let Rising Watch
    # inspect lower main-roster signals as well. This prevents established acts
    # from filling a discovery chart merely because the top 100 is dominated by
    # superstars. These extra candidates are not persisted as Artist 100 rows.
    artist_watch_pool: List[Dict[str, Any]] = [
        e for e in all_new_entries if e["chart_id"] == "artist100"
    ]
    for watch_rank, raw_row in enumerate(charts_full.get("artist100", [])[100:230], start=101):
        watch_row = dict(raw_row)
        watch_row.update({
            "artist_id": artist_id,
            "chart_id": "artist100",
            "chart_name": CHART_META["artist100"]["name"],
            "kind": "artist",
            "rank": watch_rank,
            "previous_rank": None,
            "delta": 0,
            "movement": "watch",
            "statuses": [],
            "peak_position": None,
            "weeks_on_chart": 0,
            "entity_type": _entity_type(raw_row),
            "entity_id": _entity_id(raw_row),
            "chart_influence": _compute_chart_influence(
                points=_safe_float(raw_row.get("points")),
                rank=watch_rank,
                peak=watch_rank,
                weeks_on_chart=1,
            ),
            "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
        })
        artist_watch_pool.append(watch_row)

    rising_rows = _build_rising_watch(
        week=int(week),
        artist_entries=artist_watch_pool,
        hot_entries=[e for e in all_new_entries if e["chart_id"] == "hot100"],
        album_entries=[e for e in all_new_entries if e["chart_id"] == "billbowl200"],
    )
    # Persist to its own chart_id so fetch_chart can serve it via the same
    # /billbowl/{aid}/charts/{chart_id} endpoint.
    if rising_rows:
        for r in rising_rows:
            r["chart_id"] = "rising_watch"
            r["chart_name"] = CHART_META["rising_watch"]["name"]
        await db.billbowl_chart_entries.insert_many([dict(r) for r in rising_rows])

    # Billbowl Agent V2 causal event layer. These are bounded facts derived
    # from the persisted edition and can be reused by Magazine, Radar and Space.
    event_charts = {
        "hot100": [e for e in all_new_entries if e.get("chart_id") == "hot100"],
        "billbowl200": [e for e in all_new_entries if e.get("chart_id") == "billbowl200"],
        "artist100": [e for e in all_new_entries if e.get("chart_id") == "artist100"],
        "rising_watch": list(rising_rows or []),
    }
    editorial_events = billbowl_agent.select_editorial_events(event_charts, limit=8)
    agent_audit = billbowl_agent.audit_snapshot(event_charts)
    timer.mark("rising_watch_and_editorial_events")

    # ---- Magazine articles (templates) ----
    # Pass entries with movement info so articles can identify biggest gainers etc.
    charts_with_movement: Dict[str, List[Dict[str, Any]]] = {c: [] for c in PERSISTED_CHART_IDS}
    for e in all_new_entries:
        cid = e.get("chart_id")
        if cid in charts_with_movement:
            charts_with_movement[cid].append(e)
    # Rising Watch entries were persisted separately above; include them in
    # the articles input so we can build a Rising Watch Spotlight story.
    charts_with_movement["rising_watch"] = list(rising_rows or [])
    articles = _build_magazine_articles(
        week=int(week), charts=charts_with_movement,
        artist_id=artist_id, player_highlights=player_highlights,
    )
    # V1.3/F2 — enrich Chart Battle collage entries with artist avatars.
    # Resolve every required NPC in one query instead of one find_one per card.
    related_npc_ids = {
        str(ra.get("npc_id"))
        for article in articles
        if article.get("category") == "chart_battle"
        for ra in (article.get("related_artists") or [])
        if ra.get("npc_id")
    }
    avatar_by_npc: Dict[str, Dict[str, Any]] = {}
    if related_npc_ids:
        avatar_rows = await db.npc_artists.find(
            {"artist_id": artist_id, "id": {"$in": list(related_npc_ids)}},
            {"_id": 0, "id": 1, "profile_b64": 1, "avatar_external_url": 1,
             "bio_image_external_url": 1, "avatar_url": 1},
        ).to_list(len(related_npc_ids))
        avatar_by_npc = {str(row.get("id")): row for row in avatar_rows if row.get("id")}
    for article in articles:
        if article.get("category") != "chart_battle" or not article.get("related_artists"):
            continue
        for ra in article["related_artists"]:
            if ra.get("npc_id"):
                npc = avatar_by_npc.get(str(ra.get("npc_id")))
                if npc:
                    ra["avatar_b64"] = npc.get("profile_b64")
                    ra["avatar_url"] = (npc.get("avatar_external_url")
                                        or npc.get("bio_image_external_url")
                                        or npc.get("avatar_url"))
            elif ra.get("is_player") and player:
                ra["avatar_b64"] = (player.get("cover_photo_b64")
                                    or player.get("profile_image_b64"))
    # Clear current-week articles before regen, but PRESERVE cover_story
    # (monthly, generated in a specific week of the month) and any article
    # explicitly marked permanent=True.
    await db.billbowl_articles.delete_many({
        "artist_id": artist_id,
        "week": int(week),
        "category": {"$ne": "cover_story"},
        "permanent": {"$ne": True},
    })
    if articles:
        await db.billbowl_articles.insert_many([dict(a) for a in articles])

    # Cover Story V1 — monthly (4-week window). One per artist_id + month_index.
    await _maybe_generate_cover_story(
        db,
        artist_id=artist_id,
        week=int(week),
        charts_by_id=charts_with_movement,
        player_highlights=player_highlights,
        player=player,
    )

    # Retention: keep only the last 4 weeks of common Billbowl articles.
    # Preserve player_spotlight_* (player history), cover_story (monthly),
    # and anything flagged permanent=True.
    retention_cutoff = int(week) - 3  # keep weeks [week-3 .. week] = 4 weeks
    await db.billbowl_articles.delete_many({
        "artist_id": artist_id,
        "week": {"$lt": retention_cutoff},
        "$and": [
            {"category": {"$ne": "cover_story"}},
            {"category": {"$not": {"$regex": "^player_spotlight"}}},
            {"permanent": {"$ne": True}},
        ],
    })

    # Cover Story V2 retention:
    # - Player covers (permanent=True) stay in the archive forever.
    # - NPC / editorial covers from prior cycles are removed so they don't
    #   pile up as clutter after their 4-week active window expires.
    current_cycle = _cycle_index(int(week))
    await db.billbowl_articles.delete_many({
        "artist_id": artist_id,
        "category": "cover_story",
        "permanent": {"$ne": True},
        "cover_cycle": {"$lt": current_cycle},
    })
    timer.mark("magazine_and_retention")

    # Weekly summary prioritizes decisive movements while preserving multiple
    # independent facts (for example: debut + #1 + new peak).
    highlight_priority = {
        "chart_number_one": 0,
        "chart_debut": 1,
        "chart_reentry": 2,
        "chart_exit": 3,
        "chart_new_peak": 4,
        "chart_climb": 5,
        "chart_decline": 6,
        "chart_hold": 7,
    }
    deduped_highlights: List[Dict[str, Any]] = []
    seen_highlights = set()
    for item in sorted(
        player_highlights,
        key=lambda row: (
            highlight_priority.get(str(row.get("kind") or ""), 99),
            _safe_int(row.get("rank"), 9999),
            str(row.get("chart_id") or ""),
            str(row.get("entity_id") or row.get("title") or ""),
        ),
    ):
        key = (
            str(item.get("kind") or ""),
            str(item.get("chart_id") or ""),
            str(item.get("entity_type") or ""),
            str(item.get("entity_id") or item.get("title") or ""),
        )
        if key in seen_highlights:
            continue
        seen_highlights.add(key)
        deduped_highlights.append(item)

    return {
        "week": int(week),
        "chart_totals": {c: len(charts_final.get(c, [])) for c in PERSISTED_CHART_IDS},
        "player_highlights": deduped_highlights[:12],
        "world_highlights": editorial_events,
        "billbowl_agent": agent_audit,
        "article_count": len(articles),
        "performance": timer.payload(
            history_updates=len(all_history_updates),
            persisted_entries=len(all_new_entries),
            history_write_mode="bulk_write",
            source_reads_parallel=True,
            history_query_scope="current_chart_candidates",
            history_entities_requested=len(history_entity_ids),
            history_documents_loaded=len(hist_docs),
            npc_tracklist_mode="read_only",
            npc_tracklist_readonly_fallbacks=npc_tracklist_readonly_fallbacks,
        ),
    }


def _entity_type(row: Dict[str, Any]) -> str:
    explicit = row.get("entity_type")
    if explicit:
        return str(explicit)
    if row.get("release_id"):
        return "release"
    if row.get("npc_id"):
        return "npc"
    return "player"


def _entity_id(row: Dict[str, Any]) -> str:
    explicit = row.get("entity_id")
    if explicit:
        return str(explicit)
    return str(row.get("release_id") or row.get("npc_id") or row.get("artist_id") or "")


def _entity_key(entry: Dict[str, Any]) -> Optional[str]:
    et = entry.get("entity_type") or _entity_type(entry)
    eid = entry.get("entity_id") or _entity_id(entry)
    if not eid:
        return None
    return f"{et}|{eid}"


# ---------------------------------------------------------------------------
# EDITORIAL LANGUAGE — Billbowl-branded copy for chart rows/details
# ---------------------------------------------------------------------------
def _compute_momentum_label(*, movement: str, delta: Optional[int], rank: int,
                            peak: int, weeks_on_chart: int) -> str:
    """Chart-first momentum label. NO streaming dashboard vocabulary."""
    if movement == "new":
        return "New Entry"
    if movement == "re":
        return "Re-Entry"
    if peak == rank and (delta or 0) > 0:
        return "New Peak"
    if isinstance(delta, int) and delta >= 10:
        return "Surging"
    if isinstance(delta, int) and delta >= 3:
        return "Rising"
    if isinstance(delta, int) and delta <= -10:
        return "Falling Fast"
    if isinstance(delta, int) and delta <= -3:
        return "Falling"
    if weeks_on_chart >= 10 and movement == "same":
        return "Steady Hit"
    if movement == "same":
        return "Holding"
    return "Steady"


def _compute_editorial_subtitle(*, kind: str, rank: int, peak: int,
                                weeks_on_chart: int, delta: Optional[int],
                                movement: str, is_new_peak: bool) -> str:
    """Chart-first subtitle for a row. Reads like editorial context, not
    Streamify analytics. Examples:
      - "Peak #2 · 6 weeks · Rising"
      - "New Entry at #14"
      - "6 weeks on chart · New Peak"
    """
    if movement == "new":
        return f"New Entry at #{rank}"
    if movement == "re":
        return f"Re-Entry · #{rank}"
    parts: List[str] = [f"Peak #{peak}"]
    parts.append(f"{weeks_on_chart}w")
    if is_new_peak:
        parts.append("New Peak")
    elif isinstance(delta, int) and delta >= 3:
        parts.append(f"+{delta} this week")
    elif isinstance(delta, int) and delta <= -3:
        parts.append(f"{delta} this week")
    elif movement == "same":
        parts.append("Holding")
    return " · ".join(parts)


def _compute_chart_influence(*, points: float, rank: int, peak: int,
                             weeks_on_chart: int) -> float:
    """A 0..100 Billbowl-branded 'chart influence' score. Purely derived from
    chart position, not from raw platform metrics — this is the number Artist
    100 leads with.
    """
    # Base weight from rank (1 → high, 100 → low), log-scaled a bit so top
    # positions don't dominate the whole scale linearly.
    rank_weight = max(0.0, 100.0 - math.log10(max(1, rank)) * 45.0)
    peak_bonus = max(0.0, 10.0 - math.log10(max(1, peak)) * 4.5)
    tenure_bonus = min(15.0, math.log10(max(1, weeks_on_chart) + 1) * 8.0)
    # Slight points normalization so higher-scoring rows nudge above lower
    pts_norm = min(15.0, math.log10(max(1.0, points) + 1) * 3.0)
    score = rank_weight + peak_bonus + tenure_bonus + pts_norm
    return round(max(0.0, min(100.0, score / 1.4)), 1)


# ---------------------------------------------------------------------------
# RISING WATCH — editorial discovery list (derived, not persisted)
# ---------------------------------------------------------------------------
def _build_rising_watch(
    *, week: int,
    artist_entries: List[Dict[str, Any]],
    hot_entries: List[Dict[str, Any]],
    album_entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Rising Watch is derived every week from live chart entries. It is NOT
    a duplicate of monthly-listener rankings. Blends:
      - Artist 100 climbers (mid/low chart with real movement)
      - Hot 100 new debuts and biggest gainers
      - Album/EP fresh drops with traction
      - Player growth milestones

    Returns up to 25 rows sorted by momentum score.
    """
    out: List[Dict[str, Any]] = []
    seen_keys: set = set()

    def _mk(row: Dict[str, Any], *, reason: str, tag: str, blurb: str,
            source_chart: str, order_hint: float) -> Dict[str, Any]:
        rid = f"{source_chart}|{row.get('entity_type') or ''}|{row.get('entity_id') or row.get('artist_id') or ''}|{row.get('title') or row.get('artist_name') or ''}"
        return {
            "id": rid,
            "artist_id": row.get("artist_id"),
            "chart_id": "rising_watch",
            "kind": "rising",
            "week": int(week),
            "rank": 0,  # filled in after sort
            "artist_name": row.get("artist_name"),
            "title": row.get("title") or row.get("artist_name"),
            "release_id": row.get("release_id"),
            "npc_id": row.get("npc_id"),
            "is_player": bool(row.get("is_player")),
            "release_type": row.get("release_type"),
            "genre": row.get("genre"),
            "entity_type": row.get("entity_type"),
            "entity_id": row.get("entity_id"),
            "base_tier": row.get("base_tier") or row.get("career_tier"),
            "career_tier": row.get("career_tier"),
            "commercial_tier": row.get("commercial_tier"),
            "roster_tier": row.get("roster_tier"),
            "artist_reality_contract_version": row.get("artist_reality_contract_version"),
            "legacy_status": row.get("legacy_status"),
            "legacy_score": _safe_float(row.get("legacy_score")),
            "legacy_floor": _safe_float(row.get("legacy_floor")),
            "current_heat": _safe_float(row.get("current_heat")),
            "fame": _safe_float(row.get("fame")),
            "monthly_listeners": _safe_int(row.get("monthly_listeners")),
            "listener_momentum": _safe_float(row.get("listener_momentum")),
            "statuses": list(row.get("statuses") or []),
            "movement_reasons": row.get("movement_reasons") or {"up": [], "down": []},
            "reason": reason,
            "momentum_tag": tag,
            "blurb": blurb,
            "source_chart": source_chart,
            "editorial_subtitle": f"{reason} · {tag}",
            "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
            "rising_watch_model": billbowl_agent.RISING_WATCH_MODEL,
            "eligibility_reasons": row.get("_rising_eligibility_reasons") or [],
            "cover_b64": row.get("cover_b64"),
            "cover_asset_id": row.get("cover_asset_id"),
            "cover_image_url": row.get("cover_image_url"),
            "cover_asset": row.get("cover_asset"),
            "cover_template": row.get("cover_template"),
            "cover_color": row.get("cover_color") or "#00E5FF",
            "chart_influence": row.get("chart_influence"),
            "peak_position": row.get("peak_position"),
            "weeks_on_chart": row.get("weeks_on_chart"),
            "delta": row.get("delta") or row.get("_delta_this_week"),
            "movement": row.get("movement"),
            "_order": order_hint,
            "created_at": _now(),
        }

    def _push(entry: Dict[str, Any]):
        out.append(entry)

    # 1. Artist 100 climbers in the mid-chart region (real acceleration, not
    #    already-superstars).
    for e in artist_entries:
        eligible, eligibility_reasons = billbowl_agent.rising_watch_eligibility(e)
        if not eligible:
            continue
        e["_rising_eligibility_reasons"] = eligibility_reasons
        rank = int(e.get("rank") or 999)
        movement = e.get("movement")
        delta = e.get("delta") or 0
        if e.get("is_player") and int(e.get("weekly_streams") or 0) > 0:
            _push(_mk(
                e, reason="Player Momentum",
                tag=e.get("momentum_label") or "Rising",
                blurb="Sua carreira acelera no radar Billbowl nesta semana.",
                source_chart="artist100",
                order_hint=100 - rank + 40,  # player always front-loaded
            ))
            continue
        if 20 <= rank <= 100 and movement in ("new", "re", "up") and (delta >= 2 or movement == "new"):
            tag = e.get("momentum_label") or "Rising"
            if movement == "new":
                blurb = (f"{e.get('artist_name')} entra no Artist 100 com sinal público real "
                         f"e passa a ser acompanhado pelo radar de descoberta.")
                reason = "Artist Debut"
                order_hint = max(0, 115 - rank)
            else:
                blurb = (f"{e.get('artist_name')} sobe {delta} posições no Artist 100 "
                         f"e entra no radar de novos ouvintes globais.")
                reason = "Artist Climb"
                order_hint = delta * 2 + max(0, 60 - rank)
            _push(_mk(
                e, reason=reason,
                tag=tag, blurb=blurb, source_chart="artist100",
                order_hint=order_hint,
            ))
        elif rank > 100 and "current_discovery_signal" in eligibility_reasons:
            momentum = _safe_float(e.get("listener_momentum"))
            weekly = _safe_int(e.get("weekly_streams"))
            blurb = (f"{e.get('artist_name')} ainda está fora do Artist 100, mas mostra "
                     f"atividade suficiente para entrar no radar editorial da semana.")
            _push(_mk(
                e, reason="Discovery Signal",
                tag="On The Radar", blurb=blurb, source_chart="artist100",
                order_hint=24 + min(16.0, math.log10(max(1, weekly)) * 2.2) + momentum,
            ))

    # 2. Hot 100 new debuts and biggest gainers (breakout tracks)
    for e in hot_entries:
        eligible, eligibility_reasons = billbowl_agent.rising_watch_eligibility(e)
        if not eligible:
            continue
        e["_rising_eligibility_reasons"] = eligibility_reasons
        movement = e.get("movement")
        delta = e.get("delta") or 0
        rank = int(e.get("rank") or 999)
        if movement == "new" and rank <= 40:
            blurb = (f"'{e.get('title')}' de {e.get('artist_name')} estreia no "
                     f"top {min(40, rank+10)} da Hot 100 e mostra tração real na primeira semana.")
            _push(_mk(
                e, reason="Hot Shot Debut",
                tag="New Entry", blurb=blurb, source_chart="hot100",
                order_hint=80 - rank,
            ))
        elif delta >= 8 and rank <= 60:
            blurb = (f"'{e.get('title')}' pula {delta} posições e vira uma das faixas "
                     f"mais comentadas do momento.")
            _push(_mk(
                e, reason="Breakthrough Track",
                tag="Surging", blurb=blurb, source_chart="hot100",
                order_hint=delta * 1.6,
            ))

    # 3. Album/EP fresh drops with early traction
    for e in album_entries:
        eligible, eligibility_reasons = billbowl_agent.rising_watch_eligibility(e)
        if not eligible:
            continue
        e["_rising_eligibility_reasons"] = eligibility_reasons
        movement = e.get("movement")
        rank = int(e.get("rank") or 999)
        rtype = (e.get("release_type") or "single").lower()
        if rtype not in ("ep", "album"):
            continue
        if movement == "new" and rank <= 180:
            blurb = (f"O projeto '{e.get('title')}' de {e.get('artist_name')} estreia no "
                     f"Billbowl 200 com força — sustentação nas próximas semanas define "
                     f"se vira era.")
            _push(_mk(
                e, reason="Fresh Drop",
                tag="New Entry", blurb=blurb, source_chart="billbowl200",
                order_hint=50 - rank * 0.3,
            ))

    # Sort first, then keep the strongest qualifying story per artist.
    # Rising Watch is an artist-discovery surface, not a second songs chart.
    out.sort(key=lambda r: -_safe_float(r.get("_order")))
    deduped: List[Dict[str, Any]] = []
    for candidate in out:
        key = (
            "player" if candidate.get("is_player")
            else str(candidate.get("npc_id") or candidate.get("artist_name") or "").strip().lower()
        )
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(candidate)
        if len(deduped) >= 25:
            break
    out = deduped
    for i, r in enumerate(out):
        r["rank"] = i + 1
        r.pop("_order", None)
    return out



def _build_magazine_articles(*, week: int, charts: Dict[str, List[Dict[str, Any]]],
                             artist_id: str,
                             player_highlights: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Editorial magazine templates. Every article carries the full V1.2 shape:
        dek, byline, paragraphs[], stats_context, why_it_matters,
        what_to_watch_next, pull_quote, related_release_id, cover_*
    Not every field applies to every article — unused fields are None so the
    frontend can render conditionally.
    """
    out: List[Dict[str, Any]] = []
    hot = charts.get("hot100", [])
    alb = charts.get("billbowl200", [])
    art = charts.get("artist100", [])
    player_highlights = player_highlights or []

    BYLINE_STAFF = "Billbowl Staff"

    def _mk_article(*, category: str,
                    title: str, dek: str,
                    paragraphs: List[str],
                    row: Optional[Dict[str, Any]] = None,
                    chart_id: Optional[str] = None,
                    stats_context: Optional[List[Dict[str, str]]] = None,
                    why_it_matters: Optional[str] = None,
                    what_to_watch_next: Optional[str] = None,
                    pull_quote: Optional[str] = None,
                    byline: str = BYLINE_STAFF) -> Dict[str, Any]:
        row = row or {}
        body_joined = " ".join(paragraphs)
        # Deterministic-ish unique id (index-based) — no duplicate ids even
        # if category repeats (e.g. multiple player_spotlight_debut).
        aid = f"bb-art-{artist_id}-{week}-{category}-{len(out)}"
        return {
            "id": aid,
            "artist_id": artist_id,
            "week": int(week),
            "category": category,
            "title": title,
            "subtitle": dek,       # legacy field kept for older UI
            "dek": dek,
            "byline": byline,
            "body": body_joined,   # legacy body kept
            "paragraphs": paragraphs,
            "stats_context": stats_context or [],
            "why_it_matters": why_it_matters,
            "what_to_watch_next": what_to_watch_next,
            "pull_quote": pull_quote,
            "chart_id": chart_id,
            "related_release_id": row.get("release_id"),
            "related_artist_name": row.get("artist_name"),
            "related_npc_id": row.get("npc_id"),
            "cover_b64": row.get("cover_b64"),
            "cover_asset_id": row.get("cover_asset_id"),
            "cover_image_url": row.get("cover_image_url"),
            "cover_asset": row.get("cover_asset"),
            "cover_color": row.get("cover_color") or "#7B3CFF",
            "editorial_trigger": {
                "movement": row.get("movement"),
                "delta": row.get("delta"),
                "rank": row.get("rank"),
                "statuses": row.get("statuses") or [],
                "movement_reasons": row.get("movement_reasons") or {},
            },
            "editorial_truth": "derived_from_persisted_chart_event",
            "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
            "editorial_model": billbowl_agent.EDITORIAL_MODEL,
            "created_at": _now(),
        }

    def _fmt(n: int) -> str:
        if n >= 1_000_000_000:
            return f"{n/1e9:.1f}B"
        if n >= 1_000_000:
            return f"{n/1e6:.1f}M"
        if n >= 1_000:
            return f"{n/1e3:.1f}K"
        return str(int(n))

    # =====================================================================
    # 1. NEW #1 — Hot 100 (whenever the #1 changed vs previous week)
    # =====================================================================
    if hot:
        top = hot[0]
        peak = top.get("peak_position") or 1
        weeks_on = top.get("weeks_on_chart") or 1
        movement = top.get("movement")
        is_new_top = movement in ("new", "up") or (top.get("previous_rank") or 999) != 1
        if is_new_top:
            paras = [
                f"{top['artist_name']} chega ao topo da Billbowl Hot 100 esta semana com "
                f"'{top.get('title')}', assumindo a posição mais disputada da parada e "
                f"redesenhando a conversa do mainstream.",
                "O #1 da Hot 100 quase nunca é acidente. Costuma refletir três coisas ao "
                "mesmo tempo: força de catálogo, retenção real de público e um momento "
                "comercial em que tudo se alinha — imprensa, playlists e conversa pública.",
                f"Depois de {weeks_on} semana{'s' if weeks_on != 1 else ''} de estrada, a "
                f"faixa entra numa janela decisiva. Chegar ao topo é uma coisa; sustentar é "
                f"o que define a narrativa da era.",
                "Editorialmente, o mercado passa a operar em outra régua a partir daqui. "
                "Convites de colaboração começam a chegar em outra frequência, curadoria "
                "editorial de topo abre portas, e o próximo release já nasce com peso.",
                "A pressão editorial agora se inverte: quem estava perseguindo passa a ser "
                "perseguido. O próximo ciclo será decisivo — sustentação vale mais do que "
                "estreia forte.",
            ]
            out.append(_mk_article(
                category="new_number_one",
                title=f"Novo #1: '{top.get('title')}' domina a Hot 100",
                dek=f"{top['artist_name']} assume o topo da Billbowl Hot 100 na semana {week}.",
                paragraphs=paras,
                row=top, chart_id="hot100",
                stats_context=[
                    {"label": "POSIÇÃO", "value": "#1"},
                    {"label": "PEAK", "value": f"#{peak}"},
                    {"label": "WEEKS", "value": str(weeks_on)},
                    {"label": "STATUS", "value": top.get("momentum_label") or "New Peak"},
                ],
                why_it_matters=(
                    "Chegar ao #1 da Hot 100 muda a percepção do artista fora do círculo "
                    "de fãs. Passa a existir uma nova referência comercial, editorial e "
                    "criativa — a régua sobe para tudo que vier depois."
                ),
                what_to_watch_next=(
                    "Duas semanas em #1 costumam definir a diferença entre pico isolado e "
                    "início de era. Se a faixa sustentar top 5 por mais 14 dias, entra na "
                    "conversa de música do ano."
                ),
                pull_quote="Não foi sorte — foi peso de catálogo, retenção e timing.",
            ))

    # =====================================================================
    # 2. ALBUM OF THE WEEK — Billbowl 200 leader
    # =====================================================================
    if alb:
        top_a = alb[0]
        peak = top_a.get("peak_position") or 1
        weeks_on = top_a.get("weeks_on_chart") or 1
        rtype = (top_a.get("release_type") or "album").lower()
        rtype_pt = "álbum" if rtype == "album" else ("EP" if rtype == "ep" else "projeto")
        paras = [
            f"O projeto '{top_a.get('title')}' de {top_a['artist_name']} lidera o Billbowl 200 "
            f"esta semana e se firma como o {rtype_pt} do momento.",
            f"Consistência faixa a faixa é o que separa um lançamento com um ou dois singles "
            f"fortes de uma obra que se sustenta como conjunto. Depois de {weeks_on} semana"
            f"{'s' if weeks_on != 1 else ''} entre os principais, o projeto continua provando "
            f"força de catálogo, não apenas curiosidade de estreia.",
            "A audiência escuta o projeto inteiro, e não só o hit — algo cada vez mais raro num "
            "ambiente dominado por singles descartáveis. É esse tipo de comportamento que dá "
            "prova de consistência e transforma um lançamento em era.",
            "A liderança do Billbowl 200 costuma abrir portas específicas: reissues, edições "
            "especiais, entrada em conversas de fim de ano e maior peso em negociações de "
            "planejamento. O momento comercial se estende.",
            "A pergunta que fica agora é sobre sustentação. Se o próximo single do projeto "
            "encontrar público, a permanência no topo deixa de ser semanal e vira mensal.",
        ]
        out.append(_mk_article(
            category="album_of_the_week",
            title=f"Álbum da Semana: '{top_a.get('title')}'",
            dek=f"{top_a['artist_name']} lidera o Billbowl 200 com consistência que raros projetos entregam.",
            paragraphs=paras,
            row=top_a, chart_id="billbowl200",
            stats_context=[
                {"label": "POSIÇÃO", "value": "#1"},
                {"label": "PEAK", "value": f"#{peak}"},
                {"label": "WEEKS", "value": str(weeks_on)},
                {"label": "TIPO", "value": rtype.upper()},
            ],
            why_it_matters=(
                "Liderar o Billbowl 200 diz mais do que um hit isolado consegue dizer. É prova "
                "de que a audiência tratou o projeto como obra, e isso costuma expandir o valor "
                "comercial do artista por meses."
            ),
            what_to_watch_next=(
                "O próximo single do projeto define se estamos falando de reinado longo ou de "
                "ciclo natural de topo. Um segundo hit forte pode manter o álbum no topo por "
                "mais um mês inteiro."
            ),
            pull_quote="Não é hit — é obra. E o mercado ainda escuta obra.",
        ))

    # =====================================================================
    # 3. ARTIST ON THE RISE — Artist 100 leader (chart-first language)
    # =====================================================================
    if art:
        top_ar = art[0]
        peak = top_ar.get("peak_position") or 1
        weeks_on = top_ar.get("weeks_on_chart") or 1
        infl = top_ar.get("chart_influence") or 0
        paras = [
            f"{top_ar['artist_name']} lidera o Billbowl Artist 100 esta semana. É a posição "
            f"que resume o momento cultural — não um hit isolado, mas a soma do que o artista "
            f"tem no ar agora.",
            "O Artist 100 pondera catálogo ativo, movimento de releases recentes, força de "
            "curadoria editorial e sustentação ao longo das semanas. Chegar em #1 aqui é "
            "assinar a semana como suas.",
            f"Depois de {weeks_on} semana{'s' if weeks_on != 1 else ''} entre os principais e "
            f"com influência editorial de {infl:.1f} pontos, a liderança vem com base. Não é "
            f"lampejo — é narrativa da era em construção.",
            "É o tipo de momento em que a indústria começa a operar em torno do artista, não "
            "atrás dele. Convites, colaborações e pautas se realinham em função do que ele "
            "escolher fazer a seguir.",
            "O próximo movimento — single, colaboração ou álbum — define se essa liderança "
            "vira reinado ou se assenta como um capítulo de destaque. O próximo ciclo será "
            "decisivo.",
        ]
        out.append(_mk_article(
            category="artist_on_the_rise",
            title=f"{top_ar['artist_name']} é o artista da semana",
            dek=f"{top_ar['artist_name']} lidera o Billbowl Artist 100 com influência sustentada.",
            paragraphs=paras,
            row=top_ar, chart_id="artist100",
            stats_context=[
                {"label": "POSIÇÃO", "value": "#1"},
                {"label": "PEAK", "value": f"#{peak}"},
                {"label": "WEEKS", "value": str(weeks_on)},
                {"label": "INFLUENCE", "value": f"{infl:.1f}"},
            ],
            why_it_matters=(
                "Artist 100 é o único chart que mede o artista, não a faixa. Liderar aqui "
                "significa que o público não está atrás de um hit — está atrás do que vem "
                "depois. É credencial de era, não de semana."
            ),
            what_to_watch_next=(
                "O calendário dos próximos 30 dias dirá tudo. Um álbum forte confirma o "
                "reinado; um vazio prolongado abre janela para o próximo nome ocupar a "
                "conversa."
            ),
            pull_quote="O topo do Artist 100 não é sobre uma faixa — é sobre uma presença.",
        ))

    # =====================================================================
    # 4. HOT SHOT DEBUT — best new entry in Hot 100 top 20
    # =====================================================================
    hot_shot = next(
        (e for e in hot if "hot_shot_debut" in (e.get("statuses") or [])),
        None,
    )
    if hot_shot:
        rank = hot_shot.get("rank") or 20
        paras = [
            f"'{hot_shot.get('title')}' de {hot_shot['artist_name']} estreia direto em "
            f"#{rank} da Billbowl Hot 100. É a definição de Hot Shot Debut: chegar já "
            f"entre os principais, sem período de aquecimento.",
            "Estreias assim raramente são coincidência. Costumam vir apoiadas em curadoria "
            "editorial cirúrgica, timing de release inteligente e uma base de público que "
            "já estava aquecida antes do drop.",
            "Debut alto muda o cardápio de possibilidades para o próximo trimestre: "
            "convites de colaboração começam a chegar em outro nível, editorial de "
            "playlist maior abre porta e a imprensa passa a considerar o artista com peso.",
            "Mas o trabalho pesado começa exatamente agora. A primeira semana bota no "
            "mapa; a segunda testa se a faixa tem sustentação real ou se era pico de "
            "curiosidade. O próximo ciclo será decisivo.",
        ]
        out.append(_mk_article(
            category="hot_shot_debut",
            title=f"Hot Shot Debut: '{hot_shot.get('title')}' entra em #{rank}",
            dek=f"{hot_shot['artist_name']} estreia direto entre os principais da Hot 100.",
            paragraphs=paras,
            row=hot_shot, chart_id="hot100",
            stats_context=[
                {"label": "DEBUT", "value": f"#{rank}"},
                {"label": "STATUS", "value": "New Entry"},
            ],
            why_it_matters=(
                "Debut alto na Hot 100 pauta o próximo ciclo do artista — imprensa, "
                "playlists editoriais de topo e propostas de colaboração passam a ligar "
                "quase automaticamente."
            ),
            what_to_watch_next=(
                "Se a faixa sustentar top 20 na semana 2, vira briga de longo prazo. "
                "Queda abrupta sinaliza pico artificial e testa a próxima jogada da "
                "equipe."
            ),
            pull_quote="Chegar alto é caro; ficar alto é o que assinala carreira.",
        ))

    # =====================================================================
    # 5. BIGGEST GAINER — largest upward delta in Hot 100
    # =====================================================================
    biggest = next(
        (e for e in hot if "biggest_gainer" in (e.get("statuses") or [])),
        None,
    )
    biggest_delta = int((biggest or {}).get("delta") or (biggest or {}).get("_delta_this_week") or 0)
    if biggest and biggest_delta >= 3:
        paras = [
            f"'{biggest.get('title')}' de {biggest['artist_name']} é o Biggest Gainer da "
            f"semana, subindo {biggest_delta} posições na Billbowl Hot 100.",
            "Saltos deste tamanho costumam sinalizar duas coisas ao mesmo tempo: um "
            "catálogo redescoberto pelo público e um gatilho cultural externo — viral, "
            "participação em evento, contexto de mídia — puxando a faixa de volta ao "
            "centro da conversa.",
            "Independente do estopim, o dado importa. O público voltou a apertar play, "
            "e curadoria editorial passa a reconsiderar a faixa em playlists de topo. "
            "É uma janela de crescimento pouco frequente na vida de qualquer release.",
            "Recuperações desse porte também alteram a matemática do próximo trimestre "
            "do artista: negociações abrem, cachês reagem e o time editorial da Billbowl "
            "passa a acompanhar a curva com atenção.",
            "A pergunta agora é se o movimento é retorno permanente ou pico secundário. "
            "Uma segunda semana de crescimento confirma; queda abrupta sinaliza spike "
            "isolado.",
        ]
        out.append(_mk_article(
            category="biggest_gainer",
            title=f"Biggest Gainer: '{biggest.get('title')}' cresce {biggest_delta} posições",
            dek=f"{biggest['artist_name']} tem uma das maiores altas da semana no Billbowl Hot 100.",
            paragraphs=paras,
            row=biggest, chart_id="hot100",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{biggest.get('rank')}"},
                {"label": "GAIN", "value": f"+{biggest_delta}"},
                {"label": "PEAK", "value": f"#{biggest.get('peak_position')}"},
            ],
            why_it_matters=(
                "Movimento de recuperação como esse ativa gatilhos editoriais e "
                "algorítmicos ao mesmo tempo — curadorias tendem a reincluir a faixa "
                "na sequência da subida."
            ),
            what_to_watch_next=(
                "Se o crescimento se mantiver por duas semanas, a faixa pode superar "
                "o próprio peak. Se cair, marca gatilho isolado."
            ),
            pull_quote="Segunda vida na Hot 100 é quase sempre catálogo se firmando.",
        ))

    # =====================================================================
    # 6. CHART BATTLE — top 3 fight
    # =====================================================================
    if len(hot) >= 3:
        r1, r2, r3 = hot[0], hot[1], hot[2]
        paras = [
            f"A disputa pelo topo da Hot 100 esta semana envolve '{r1.get('title')}' "
            f"({r1['artist_name']}), '{r2.get('title')}' ({r2['artist_name']}) e "
            f"'{r3.get('title')}' ({r3['artist_name']}) — três nomes que dividem a "
            f"conversa mainstream em partes quase iguais.",
            "O top 3 desta semana é particularmente competitivo. Diferenças pequenas em "
            "pontos podem inverter posições no próximo ciclo, e cada uma das faixas "
            "carrega uma narrativa diferente: catálogo, drop novo e recuperação.",
            "A retenção vai importar mais do que picos isolados. Quem sustentar audiência "
            "recorrente sem depender de gatilhos externos ganha a semana seguinte.",
            "Editorial da Billbowl observa três variáveis principais: força de curadoria, "
            "sustentação em playlists de topo e presença cultural fora do release. Nenhum "
            "dos três nomes ainda tem esse tripé completo.",
            "A resposta virá em sete dias. O próximo ciclo será decisivo — e provavelmente "
            "define não só o #1, mas quem sai do top 3 nas semanas seguintes.",
        ]
        battle = _mk_article(
            category="chart_battle",
            title="Chart Battle: quem fica com o #1 na Hot 100?",
            dek="Três nomes disputam o topo da Billbowl Hot 100 nesta semana.",
            paragraphs=paras,
            row=r1, chart_id="hot100",
            stats_context=[
                {"label": "#1", "value": r1['artist_name']},
                {"label": "#2", "value": r2['artist_name']},
                {"label": "#3", "value": r3['artist_name']},
            ],
            why_it_matters=(
                "Trocas de #1 acirradas costumam gerar semanas históricas — os três nomes "
                "disputam espaço editorial, curadoria de topo e audiência simultaneamente. "
                "Quem vence redesenha a próxima onda."
            ),
            what_to_watch_next=(
                "Qualquer movimento dos três nas próximas 48 horas — performance ao vivo, "
                "clipe, teaser — pode decidir. Vale acompanhar sinais fora do release."
            ),
        )
        # V1.3 — collage data: the 2–3 artists fighting for #1. Avatars are
        # enriched later in generate_weekly_snapshot (needs db access).
        battle["related_artists"] = [
            {
                "artist_name": r.get("artist_name"),
                "npc_id": r.get("npc_id"),
                "is_player": bool(r.get("is_player")),
                "cover_b64": r.get("cover_b64"),
                "cover_image_url": r.get("cover_image_url"),
                "cover_asset": r.get("cover_asset"),
                "cover_color": r.get("cover_color") or "#7B3CFF",
            }
            for r in (r1, r2, r3)
        ]
        out.append(battle)

    # =====================================================================
    # 7. COMEBACK WATCH — falling entries with big peak history
    # =====================================================================
    comeback = None
    for e in hot[:60]:
        peak = int(e.get("peak_position") or 0)
        weeks_on = int(e.get("weeks_on_chart") or 0)
        if peak <= 3 and weeks_on >= 6 and (e.get("delta") or 0) >= 3:
            comeback = e
            break
    if comeback:
        paras = [
            f"'{comeback.get('title')}' de {comeback['artist_name']} mostra sinais claros "
            f"de recuperação depois de sair do topo.",
            f"O peak de #{comeback.get('peak_position')} conquistado nas primeiras semanas "
            f"parecia encerrado. A subida atual sugere o contrário — o público não "
            f"terminou com a faixa.",
            "É esse tipo de curva que separa hits de temporada de faixas que viram "
            "catálogo permanente. Segunda vida no chart costuma coincidir com uma "
            "curadoria editorial que reabre portas antes fechadas.",
            "Movimentos de retorno também expandem o valor comercial da obra por meses. "
            "A janela de crescimento se estende sem depender de novo release.",
        ]
        out.append(_mk_article(
            category="comeback_watch",
            title=f"Comeback Watch: '{comeback.get('title')}' volta a subir",
            dek=f"{comeback['artist_name']} mostra sinais de recuperação após queda.",
            paragraphs=paras,
            row=comeback, chart_id="hot100",
            stats_context=[
                {"label": "PEAK", "value": f"#{comeback.get('peak_position')}"},
                {"label": "AGORA", "value": f"#{comeback.get('rank')}"},
                {"label": "WEEKS", "value": str(comeback.get('weeks_on_chart'))},
            ],
            why_it_matters=(
                "Recuperação após peak alto amplia o catálogo comercial da faixa por "
                "meses. Curadorias secundárias tendem a reabrir portas quase "
                "automaticamente."
            ),
            what_to_watch_next=(
                "Se voltar ao top 10, marca uma segunda vida rara — quase sempre puxa "
                "edição especial, reissue ou performance de destaque."
            ),
        ))

    # =====================================================================
    # 8. MOMENTUM REPORT — Artist 100 climbers (10..40 with real gain)
    # =====================================================================
    climbers = [e for e in art if 10 <= int(e.get("rank") or 0) <= 40
                and (e.get("delta") or 0) >= 3][:3]
    if climbers:
        names = ", ".join(c["artist_name"] for c in climbers)
        paras = [
            f"Nomes em movimento no Artist 100 esta semana: {names}.",
            "O Momentum Report acompanha quem sobe no ranking sem estar necessariamente "
            "no topo. É a lista onde muitas vezes nascem os próximos #1s — antes da "
            "conversa mainstream reconhecer o nome.",
            "Cada movimento carrega um contexto diferente. Força de catálogo, "
            "colaboração estratégica, curadoria editorial ganhando corpo — o resultado "
            "é o mesmo: pressão editorial subindo, disputa pelo topo se aproximando.",
            "Historicamente, artistas que sustentam três semanas seguidas de subida no "
            "Artist 100 tendem a romper o próximo teto. É comportamento previsível — e "
            "por isso digno de atenção.",
        ]
        out.append(_mk_article(
            category="momentum_report",
            title=f"Momentum Report — Semana {week}",
            dek="Os nomes que sobem no Billbowl Artist 100 nesta semana.",
            paragraphs=paras,
            row=climbers[0], chart_id="artist100",
            why_it_matters=(
                "Momentum sustentado no Artist 100 costuma anteceder o primeiro #1 de "
                "um artista em outras charts do ecossistema Billbowl. É onde a próxima "
                "onda começa."
            ),
            what_to_watch_next=(
                "O próximo release de qualquer um destes nomes tende a valer mais que "
                "os anteriores. Um single forte pode romper o top 10 no ciclo seguinte."
            ),
        ))

    # =====================================================================
    # 9. PLAYER SPOTLIGHT — deeper templates for player achievements
    # Tone is CALIBRATED to the player's current standing:
    #   rank <= 10   → superstar-tier coverage
    #   rank 11..40  → mid-tier coverage
    #   rank 41..100 → Rising Watch / early momentum tone (no premature crowning)
    # =====================================================================
    if player_highlights:
        # Take the most impactful highlight
        h = player_highlights[0]
        _stage_title = h.get("title") or "seu lançamento"
        rank = int(h.get("rank") or 0)
        cn = h.get("chart_name") or "Billbowl"
        # Early-career throttle so small wins aren't oversold as superstar coverage.
        is_early = rank == 0 or rank > 40
        is_mid = 11 <= rank <= 40
        _tier = "early" if is_early else ("mid" if is_mid else "top")

        if h.get("kind") == "chart_number_one":
            paras = [
                f"Semana histórica: '{_stage_title}' chega ao #1 do {cn}.",
                "Chegar ao topo em um ecossistema dominado por superstars é uma "
                "conquista rara. Cada semana entre os primeiros passa a valer muito "
                "mais do que uma semana normal — a régua da carreira sobe permanentemente.",
                "O time editorial da Billbowl coloca essa conquista no radar de "
                "imprensa parceira e curadoria de topo. A janela agora está aberta e o "
                "mercado passa a operar com outra régua.",
                "Historicamente, o primeiro #1 de um artista redesenha tudo: parcerias "
                "começam a chegar, propostas se multiplicam e o próximo lançamento "
                "nasce com peso comercial diferente.",
                "A pergunta que fica não é mais 'se chega' — é 'quanto tempo fica'. "
                "Sustentar #1 por duas semanas transforma a curva de longo prazo.",
            ]
            cat = "player_spotlight_number_one"
            why = ("Um #1 na carreira separa o artista em antes e depois. Imprensa, "
                   "curadoria editorial e a indústria em geral passam a operar em "
                   "outro grau de atenção — a narrativa da era começa aqui.")
            watch = ("Duas semanas em #1 mudam completamente a curva de longo prazo. "
                     "O próximo ciclo será decisivo para transformar semana em era.")
            pq = "O primeiro #1 é o momento em que a carreira deixa de ser promessa."
        elif h.get("kind") == "chart_debut":
            if is_early:
                paras = [
                    f"'{_stage_title}' estreia no {cn} em #{rank}. É a primeira "
                    f"aparição em um chart Billbowl — um marco importante, ainda que "
                    f"discreto.",
                    "Debut em chart significa que a faixa passou pelo teste inicial de "
                    "audiência. Streams se espalharam, retenção mínima foi batida, "
                    "curadoria editorial reconheceu presença. Nada trivial.",
                    "Neste ponto da carreira, ainda estamos falando de janela de "
                    "crescimento, não de reinado. O editorial da Billbowl observa como "
                    "Rising Watch: nome novo entrando na conversa, momento comercial "
                    "começando.",
                    "O trabalho de sustentar começa agora. A segunda semana é sempre a "
                    "mais importante para um debut — decide se o nome entra no radar "
                    "por meses ou vira semana única.",
                ]
                pq = "Todo primeiro chart é discreto. Nenhum é pequeno."
            else:
                paras = [
                    f"'{_stage_title}' estreia no {cn} em #{rank}. Uma primeira "
                    f"aparição forte em um chart Billbowl é sempre credencial.",
                    "Debut válido significa que a faixa passou pelos filtros de "
                    "audiência inicial — spread de streams, retenção real, curadoria "
                    "editorial reconhecendo presença. É prova de consistência precoce.",
                    "Neste ponto, agentes, sub-labels e curadoria de médio porte "
                    "começam a considerar o artista como candidato real para próximos "
                    "ciclos. A conversa muda de tom.",
                    "O trabalho de sustentar começa agora. A segunda semana testa se o "
                    "debut era pico ou base — sustentar o rank por três semanas "
                    "consolida a entrada.",
                ]
                pq = "Debut é convite. Sustentação é resposta."
            cat = "player_spotlight_debut"
            why = ("Debut válido em chart Billbowl vira credencial: agentes, sub-labels "
                   "e curadoria de médio porte começam a considerar o artista como "
                   "candidato real para o próximo ciclo.")
            watch = ("Se sustentar entrada por três semanas, a faixa pode virar "
                     "catalisador para convites de colaboração e ampliação da base.")
        elif h.get("kind") == "chart_new_peak":
            paras = [
                f"Novo pico da carreira: '{_stage_title}' atinge posição #{rank} no {cn}.",
                "Cada novo peak é uma marca objetiva — não é opinião de crítico nem "
                "sensação de release week. É o chart dizendo que o público foi mais "
                "longe desta vez. Prova de consistência acumulando.",
                "Peaks novos também alteram contratos futuros: cachês, splits e "
                "prioridades editoriais passam a considerar o histórico consolidado "
                "do artista, não mais só o release atual.",
                "Manter momentum agora estende a janela de crescimento. Atividade "
                "consistente — snippets, teasers, presença ativa — costuma prolongar "
                "a curva sem depender de novo drop.",
            ]
            cat = "player_spotlight_new_peak"
            why = ("Peaks servem como referência interna e externa. O artista sabe do "
                   "que consegue quando executa bem, e o mercado passa a operar sob "
                   "essa nova régua de resultado.")
            watch = ("Se o próximo release chegar próximo desse peak, começa a se "
                     "formar uma tendência consistente na carreira — deixa de ser "
                     "episódio e vira padrão.")
            pq = "Peak novo é a régua da carreira subindo."
        elif h.get("kind") == "chart_climb":
            delta = int(h.get("delta") or 3)
            paras = [
                f"'{_stage_title}' sobe {delta} posições no {cn} nesta semana, chegando "
                f"em #{rank}.",
                "Subidas consistentes contam mais que picos isolados. Elas mostram que "
                "o público está voltando à faixa sem depender de gatilho externo — "
                "prova de retenção real.",
                "O editorial da Billbowl observa esse tipo de comportamento com "
                "atenção. Costuma anteceder movimentos maiores no chart, seja "
                "expansão para top 10, seja quebra de barreira em outra chart.",
                "Continuar postando, respondendo comentários e mantendo presença "
                "ativa costuma sustentar a curva. O próximo ciclo será decisivo para "
                "confirmar padrão ou tratar como movimento pontual.",
            ]
            cat = "player_spotlight_climb"
            why = ("Subidas sustentadas empurram a faixa para curadoria de médio "
                   "alcance, o que amplia a base de escuta orgânica sem depender "
                   "de novo release.")
            watch = ("Mais uma semana forte na mesma direção pode consolidar top 20 "
                     "e virar case de retenção da temporada.")
            pq = "Retenção pesa mais que estreia forte."
        else:
            paras = [
                f"'{_stage_title}' teve destaque no {cn} esta semana.",
                "Manter presença consistente nas charts Billbowl é o que constrói "
                "carreira sólida no longo prazo — não apenas hits isolados. Cada "
                "semana entre os principais é referência acumulada.",
                "A régua interna do artista sobe a cada aparição. O editorial da "
                "Billbowl acompanha esse tipo de sustentação com atenção.",
            ]
            cat = "player_spotlight"
            why = ("Presença consistente pauta o próximo ciclo de negociação e "
                   "planejamento — cada semana acumulada vale mais que a anterior.")
            watch = ("Continuar aparecendo nas charts é o que gera longevidade. O "
                     "próximo release pode consolidar padrão.")
            pq = "Consistência é a carreira construída em silêncio."

        # Titles calibrated to tier so early-career player doesn't get crowned prematurely.
        if is_early and cat in ("player_spotlight_debut", "player_spotlight_climb"):
            spotlight_title = f"Rising Watch: {_stage_title}"
        else:
            spotlight_title = f"Player Spotlight: {_stage_title}"

        out.append(_mk_article(
            category=cat,
            title=spotlight_title,
            dek=f"Destaque no {cn}: {_stage_title} no radar Billbowl.",
            paragraphs=paras,
            chart_id=h.get("chart_id"),
            stats_context=[
                {"label": "CHART", "value": cn},
                {"label": "POSIÇÃO", "value": f"#{rank}" if rank else "—"},
                {"label": "TIER", "value": _tier.upper()},
            ],
            why_it_matters=why,
            what_to_watch_next=watch,
            pull_quote=pq,
        ))

    # =====================================================================
    # 10. STREAMING SURGE — top 10 Hot 100 not featured elsewhere yet
    # =====================================================================
    used_release_ids = {a.get("related_release_id") for a in out if a.get("related_release_id")}
    surge_pick = None
    for e in hot[:10]:
        if e.get("release_id") and e["release_id"] in used_release_ids:
            continue
        surge_pick = e
        break
    if surge_pick:
        surge_title = surge_pick.get("title") or "—"
        surge_artist = surge_pick.get("artist_name") or "—"
        surge_rank = surge_pick.get("rank") or 10
        weeks_on = surge_pick.get("weeks_on_chart") or 1
        paras = [
            f"'{surge_title}' de {surge_artist} entra na semana com força de streaming "
            f"consistente e sustenta a posição #{surge_rank} da Hot 100.",
            "Streaming Surge acompanha faixas que continuam ganhando play sem depender "
            "de lançamento novo. É a métrica que separa hit efêmero de faixa de catálogo.",
            f"Depois de {weeks_on} semana{'s' if weeks_on != 1 else ''} entre os "
            f"principais, o comportamento do público começa a virar padrão — retenção "
            f"real, não pico artificial.",
            "Editorialmente, esse tipo de sustentação abre portas em playlists "
            "secundárias e mantém a faixa relevante além do ciclo inicial de release.",
        ]
        out.append(_mk_article(
            category="streaming_surge",
            title=f"Streaming Surge: {surge_artist} cresce nas plataformas",
            dek=f"'{surge_title}' sustenta streaming e presença editorial.",
            paragraphs=paras,
            row=surge_pick, chart_id="hot100",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{surge_rank}"},
                {"label": "WEEKS", "value": str(weeks_on)},
            ],
            why_it_matters=(
                "Sustentação de streaming pesa mais que pico isolado. O público "
                "voltando semana após semana é o que consolida uma faixa como "
                "referência do ano."
            ),
            what_to_watch_next=(
                "Se a curva se mantiver estável por mais duas semanas, a faixa "
                "vira candidata natural a expansão para curadoria de topo."
            ),
        ))
        used_release_ids.add(surge_pick.get("release_id"))

    # =====================================================================
    # 11. BREAKOUT MOMENT — Hot 100 rank 15–50 with positive momentum
    # =====================================================================
    breakout = None
    for e in hot:
        rank = int(e.get("rank") or 0)
        delta = int(e.get("delta") or 0)
        if 15 <= rank <= 50 and delta >= 2:
            if e.get("release_id") in used_release_ids:
                continue
            breakout = e
            break
    if breakout:
        bo_artist = breakout.get("artist_name") or "—"
        bo_title = breakout.get("title") or "—"
        bo_rank = breakout.get("rank") or 20
        bo_delta = int(breakout.get("delta") or 0)
        paras = [
            f"'{bo_title}' de {bo_artist} entra no radar da semana com movimento de "
            f"+{bo_delta} posições, chegando em #{bo_rank}.",
            "Breakouts na faixa 15–50 são o coração da conversa editorial. É a zona "
            "onde a próxima onda de hits nasce, ainda antes do mainstream reconhecer.",
            "Movimentos assim costumam ser sustentados por curadoria emergente e "
            "boca-a-boca real — não pico de gatilho externo.",
            "O próximo ciclo dirá se o breakout tem gordura para chegar ao top 10, "
            "ou se cristaliza como uma virada pontual.",
        ]
        out.append(_mk_article(
            category="breakout_moment",
            title=f"Breakout Moment: {bo_artist} entra no radar da semana",
            dek=f"'{bo_title}' sobe {bo_delta} posições e desafia a próxima onda.",
            paragraphs=paras,
            row=breakout, chart_id="hot100",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{bo_rank}"},
                {"label": "GAIN", "value": f"+{bo_delta}"},
            ],
            why_it_matters=(
                "A zona 15–50 da Hot 100 é onde a próxima onda nasce. Curadoria "
                "de topo passa a acompanhar a faixa com atenção redobrada."
            ),
            what_to_watch_next=(
                "Mais uma semana de subida sustentada e a faixa entra no top 15 — "
                "onde a atenção editorial vira consenso."
            ),
        ))
        used_release_ids.add(breakout.get("release_id"))

    # =====================================================================
    # 12. RISING WATCH SPOTLIGHT — always if rising watch has data
    # =====================================================================
    rw = charts.get("rising_watch", []) or []
    if rw:
        rw_top = rw[0]
        rw_artist = rw_top.get("artist_name") or "—"
        rw_title = rw_top.get("title") or rw_top.get("release_title") or ""
        rank = rw_top.get("rank") or 1
        paras = [
            f"Rising Watch destaca {rw_artist} nesta semana. A curadoria da Billbowl "
            f"acompanha os nomes em ascensão antes do reconhecimento mainstream se "
            f"consolidar.",
            "O Rising Watch é onde as próximas quebras costumam nascer. Movimento "
            "orgânico, curadoria emergente e retenção real — os três pilares "
            "estão em jogo aqui.",
            f"{rw_artist} entra com posição #{rank} e sinaliza uma janela de "
            f"crescimento que a semana seguinte dirá se vira padrão consolidado.",
            "Editorialmente, esse é o momento em que agentes, playlists de médio "
            "porte e imprensa especializada começam a operar em torno do nome.",
        ]
        out.append(_mk_article(
            category="rising_watch_feature",
            title=f"Rising Watch: {rw_artist} entra no radar Billbowl",
            dek=(
                f"{rw_artist} lidera o Rising Watch — os próximos nomes do momento."
                if not rw_title else
                f"'{rw_title}' coloca {rw_artist} no radar Billbowl da semana."
            ),
            paragraphs=paras,
            row=rw_top, chart_id="rising_watch",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{rank}"},
                {"label": "STATUS", "value": "RISING"},
            ],
            why_it_matters=(
                "Rising Watch antecipa a próxima onda. Nomes que sustentam três "
                "semanas seguidas no radar tendem a romper barreiras nas charts "
                "principais no ciclo seguinte."
            ),
            what_to_watch_next=(
                "Se o próximo release chegar com peso, o artista pode saltar "
                "direto para a Hot 100 e Artist 100."
            ),
        ))

    # =====================================================================
    # 13. CATALOG RESURGENCE — old track (weeks_on ≥ 12) with positive delta
    # =====================================================================
    resurgence = None
    for e in hot[:60]:
        weeks_on = int(e.get("weeks_on_chart") or 0)
        delta = int(e.get("delta") or 0)
        if weeks_on >= 12 and delta >= 2:
            if e.get("release_id") in used_release_ids:
                continue
            resurgence = e
            break
    if resurgence:
        rs_artist = resurgence.get("artist_name") or "—"
        rs_title = resurgence.get("title") or "—"
        rs_rank = resurgence.get("rank") or 30
        rs_weeks = int(resurgence.get("weeks_on_chart") or 12)
        paras = [
            f"'{rs_title}' de {rs_artist} volta a se mexer depois de {rs_weeks} "
            f"semanas no chart — sinal de que o catálogo continua ativo mesmo "
            f"passado o ciclo inicial de release.",
            "Catálogo que renasce costuma vir apoiado por curadoria editorial "
            "secundária, sync em contexto cultural ou um momento em que a "
            "audiência simplesmente redescobre a faixa.",
            f"Ficar #{rs_rank} depois de {rs_weeks} semanas mostra retenção "
            f"real — é o tipo de curva que separa hit sazonal de faixa que "
            f"vira era.",
            "Editorialmente, movimentos de catálogo alteram a matemática de "
            "longo prazo do artista: negociações de sync, prioridade em edições "
            "especiais e visão de reissue passam a fazer sentido.",
        ]
        out.append(_mk_article(
            category="catalog_resurgence",
            title=f"Catalog Resurgence: '{rs_title}' volta a subir",
            dek=f"{rs_artist} mostra força de catálogo depois de {rs_weeks} semanas.",
            paragraphs=paras,
            row=resurgence, chart_id="hot100",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{rs_rank}"},
                {"label": "WEEKS", "value": str(rs_weeks)},
            ],
            why_it_matters=(
                "Faixas que voltam depois de 12+ semanas raramente são acidente. "
                "Costumam sinalizar renascimento de catálogo — o tipo de curva "
                "que expande valor comercial por meses."
            ),
            what_to_watch_next=(
                "Se sustentar o movimento por mais duas semanas, entra na "
                "conversa de reissue, edições especiais ou performance de "
                "destaque."
            ),
        ))
        used_release_ids.add(resurgence.get("release_id"))

    # =====================================================================
    # 14. MILESTONE ALERT — round-number weeks_on_chart (10/20/30)
    # =====================================================================
    milestone = None
    for e in hot[:40]:
        weeks_on = int(e.get("weeks_on_chart") or 0)
        if weeks_on in (10, 20, 30, 40, 52):
            if e.get("release_id") in used_release_ids:
                continue
            milestone = e
            break
    if milestone:
        ms_artist = milestone.get("artist_name") or "—"
        ms_title = milestone.get("title") or "—"
        ms_weeks = int(milestone.get("weeks_on_chart") or 10)
        ms_rank = milestone.get("rank") or 30
        paras = [
            f"Milestone Alert: '{ms_title}' de {ms_artist} completa {ms_weeks} "
            f"semanas na Billbowl Hot 100 nesta semana.",
            f"Marca redonda na Hot 100 é evento editorial. Nem toda faixa que "
            f"entra chega a completar {ms_weeks} semanas — a curva média é bem "
            f"menor, e sustentar tempo assim vira credencial permanente.",
            "Editorialmente, marcas assim ativam retrospectivas, coberturas de "
            "aniversário do release e novas oportunidades de sync/publicidade.",
            "O time da Billbowl destaca esses marcos como forma de contar a "
            "história completa da faixa, não apenas o pico. Sustentação vale "
            "mais que estreia.",
        ]
        out.append(_mk_article(
            category="milestone_alert",
            title=f"Milestone Alert: {ms_artist} completa {ms_weeks} semanas na Hot 100",
            dek=f"'{ms_title}' celebra {ms_weeks} semanas de presença no chart.",
            paragraphs=paras,
            row=milestone, chart_id="hot100",
            stats_context=[
                {"label": "WEEKS", "value": str(ms_weeks)},
                {"label": "POSIÇÃO", "value": f"#{ms_rank}"},
            ],
            why_it_matters=(
                "Marcas redondas na Hot 100 são referência de longevidade — "
                "o tipo de credencial que fica no histórico do artista pelo "
                "resto da carreira."
            ),
            what_to_watch_next=(
                "Faixas que passam de 20 semanas na Hot 100 tendem a virar "
                "catalisadores permanentes de catálogo do artista."
            ),
        ))
        used_release_ids.add(milestone.get("release_id"))

    # =====================================================================
    # 15. BIGGEST DROP — largest downward delta in Hot 100 (narrative variety)
    # =====================================================================
    drop = None
    drop_delta = 0
    for e in hot[:30]:
        d = int(e.get("delta") or 0)
        if d < drop_delta:
            drop_delta = d
            drop = e
    if drop and drop_delta <= -5:
        d_artist = drop.get("artist_name") or "—"
        d_title = drop.get("title") or "—"
        d_rank = drop.get("rank") or 20
        paras = [
            f"'{d_title}' de {d_artist} cai {abs(drop_delta)} posições esta "
            f"semana na Hot 100, chegando em #{d_rank}.",
            "Quedas fortes no top 30 raramente são coincidência. Costumam "
            "sinalizar esgotamento do gatilho inicial de release, saída de "
            "playlists de topo ou entrada de faixas concorrentes.",
            "O importante agora é o próximo movimento — segunda semana "
            "confirmando queda vira sinal claro; estabilização mostra que a "
            "base de público real ainda está firme.",
            "Editorialmente, quedas assim abrem espaço para novos entrantes. "
            "A curva do próximo ciclo dirá se estamos falando de correção "
            "natural ou fim de temporada da faixa.",
        ]
        out.append(_mk_article(
            category="biggest_drop",
            title=f"Biggest Drop: '{d_title}' cai {abs(drop_delta)} posições",
            dek=f"{d_artist} enfrenta uma das maiores quedas da semana.",
            paragraphs=paras,
            row=drop, chart_id="hot100",
            stats_context=[
                {"label": "POSIÇÃO", "value": f"#{d_rank}"},
                {"label": "DROP", "value": f"{drop_delta}"},
            ],
            why_it_matters=(
                "Quedas fortes abrem espaço para faixas de outros nichos. "
                "A movimentação testa a real base de público da faixa."
            ),
            what_to_watch_next=(
                "Estabilização na semana seguinte mostra base sólida; queda "
                "continuada sinaliza fim de ciclo do release."
            ),
        ))
        used_release_ids.add(drop.get("release_id"))

    # =====================================================================
    # 16. WEEKLY RECAP — always present (last article, tail of feed)
    # =====================================================================
    if hot and len(hot) >= 5:
        top5 = hot[:5]
        names = ", ".join(f"{e['artist_name']}" for e in top5)
        paras = [
            f"Weekly Recap da semana {week}: {names} formam o topo da Billbowl Hot 100.",
            "A disputa pelo topo continua acirrada. Alguns nomes seguem firmes por força "
            "de catálogo e retenção; outros pressionam com lançamentos novos e curadoria "
            "editorial abrindo espaço.",
            "A Billbowl 200 e o Artist 100 também mostraram movimentação relevante. "
            "Sustentação é a palavra da semana — mais do que picos, o que interessa é "
            "quem consegue manter presença semana após semana.",
            "O próximo ciclo será decisivo para vários nomes. Quem entrar na semana "
            "seguinte com momentum sustentado tende a virar pauta editorial de destaque.",
        ]
        out.append(_mk_article(
            category="weekly_recap",
            title=f"Weekly Recap — Semana {week}",
            dek="Panorama das charts Billbowl nesta semana.",
            paragraphs=paras,
            row=hot[0], chart_id="hot100",
            why_it_matters=(
                "O recap serve de bússola: mostra onde estão os pontos de pressão "
                "editorial e quem está desafiando os líderes atuais."
            ),
            what_to_watch_next=(
                "A próxima semana repete os testes. Quem sustentar top 5 mostra que "
                "estamos falando de era, não de semana."
            ),
        ))

    return out


def _is_new_number_one(_row: Dict[str, Any]) -> bool:
    return False


# ---------------------------------------------------------------------------
# COVER STORY V2 — bimonthly premium magazine cover (8-week cycle)
# ---------------------------------------------------------------------------
# 4 weeks = 1 in-game month. Cover Story now follows an 8-week cycle:
#   - weeks 1–4 of the cycle: Cover Story is ACTIVE on the Home.
#   - weeks 5–8 of the cycle: no active Cover Story (cooldown).
# One cover_story per artist_id + cycle_index. Player covers are preserved
# (permanent=True) so they show up in the archive after the active window;
# NPC covers are transient and removed once the cycle rolls over.
# Cover cadence knobs — change these to move to 12- or 16-week cycles later
# (3 or 4 covers per year) without rewriting the cycle math.
BILLBOWL_COVER_ACTIVE_WEEKS = 4
BILLBOWL_COVER_CYCLE_WEEKS = 8


def _month_index(week: int) -> int:
    return ((int(week) - 1) // 4) + 1


def _cycle_index(week: int) -> int:
    return ((int(week) - 1) // BILLBOWL_COVER_CYCLE_WEEKS) + 1


def _week_in_cycle(week: int) -> int:
    return ((int(week) - 1) % BILLBOWL_COVER_CYCLE_WEEKS) + 1


def _is_cover_active_week(week: int) -> bool:
    return _week_in_cycle(week) <= BILLBOWL_COVER_ACTIVE_WEEKS


def _cover_active_range(week: int) -> tuple[int, int]:
    """Return (active_from_week, active_until_week) for the cycle of `week`."""
    ci = _cycle_index(week)
    start = (ci - 1) * BILLBOWL_COVER_CYCLE_WEEKS + 1
    return start, start + BILLBOWL_COVER_ACTIVE_WEEKS - 1


# ---------------------------------------------------------------------------
# COVER THEMES + TEMPLATES (V1.3 premium cover polish)
# ---------------------------------------------------------------------------
COVER_THEMES: Dict[str, Dict[str, Any]] = {
    "classic_black_gold": {"border": "#D6B35A", "accent": "#D6B35A", "masthead": "#FFFFFF", "headline": "#FFFFFF", "line": "#E8D9A8", "barcode": "#FFFFFF", "overlay": 0.55},
    "clean_white":        {"border": "#F4F4F5", "accent": "#FFFFFF", "masthead": "#FFFFFF", "headline": "#FFFFFF", "line": "#E4E4E7", "barcode": "#FFFFFF", "overlay": 0.45},
    "neon_magenta":       {"border": "#FF2D95", "accent": "#FF2D95", "masthead": "#FFFFFF", "headline": "#FFE1F0", "line": "#FF8AC2", "barcode": "#FFFFFF", "overlay": 0.5},
    "cyan_industry":      {"border": "#00E5FF", "accent": "#00E5FF", "masthead": "#FFFFFF", "headline": "#E0FBFF", "line": "#7FEFFF", "barcode": "#FFFFFF", "overlay": 0.5},
    "red_heat":           {"border": "#E63030", "accent": "#E63030", "masthead": "#FFFFFF", "headline": "#FFE3E3", "line": "#FF8A8A", "barcode": "#FFFFFF", "overlay": 0.55},
    "monochrome":         {"border": "#D4D4D8", "accent": "#A1A1AA", "masthead": "#FFFFFF", "headline": "#F4F4F5", "line": "#A1A1AA", "barcode": "#FFFFFF", "overlay": 0.6},
    "luxury_gold":        {"border": "#C9A227", "accent": "#D6B35A", "masthead": "#F5E9C9", "headline": "#F5E9C9", "line": "#D6B35A", "barcode": "#F5E9C9", "overlay": 0.6},
    "dark_editorial":     {"border": "#3F3F46", "accent": "#FFE600", "masthead": "#FFFFFF", "headline": "#FFFFFF", "line": "#FFE600", "barcode": "#FFFFFF", "overlay": 0.65},
}

COVER_TEMPLATES = (
    "billbowl_top_logo",
    "vertical_logo_editorial",
    "luxury_frame",
    "minimal",
    "split_cover",
    "poster_editorial",
)

# V1.4 — Typography styles (primary + secondary can be chosen separately).
# Legacy keys remain accepted for old saves/invites.
COVER_TYPOGRAPHY_STYLES = (
    "editorial_serif",
    "newspaper_serif",
    "fashion_luxe",
    "modern_pop",
    "condensed_charts",
    "clean_sans",
    "industrial_mono",
    "soft_magazine",
    "classic_roman",
    "street_bold",
    # legacy aliases
    "classic_editorial",
    "bold_pop",
    "condensed_industry",
    "minimal_clean",
)
COVER_PUBLIC_TYPOGRAPHY_STYLES = (
    "editorial_serif",
    "newspaper_serif",
    "fashion_luxe",
    "modern_pop",
    "condensed_charts",
    "clean_sans",
    "industrial_mono",
    "soft_magazine",
    "classic_roman",
    "street_bold",
)

# V1.3.3 — Text color palettes (separate control from theme).
# V1.3.4 — each palette is a TEMPLATE built from PRIMARY + SECONDARY colors:
#   • primary   → artist name, main headline, main title.
#   • secondary → issue label, cover lines, bottom line, side labels
#                  ("THE CHARTS ISSUE", "EXCLUSIVE"), editorial captions.
def _make_text_palette(primary: str, secondary: str,
                       accent: Optional[str] = None,
                       barcode: Optional[str] = None) -> Dict[str, str]:
    accent = accent or primary
    barcode = barcode or secondary
    return {
        "primary": primary,
        "secondary": secondary,
        "artistName": primary,
        "headline": primary,
        "mainTitle": primary,
        "subheadline": secondary,
        "coverLines": secondary,
        "issueLabel": secondary,
        "bottomLine": secondary,
        "sideLabel": secondary,
        "exclusiveLabel": secondary,
        "barcode": barcode,
        "accent": accent,
    }


COVER_TEXT_COLOR_STYLES: Dict[str, Dict[str, str]] = {
    "champagne_gold":   _make_text_palette("#F5E9C9", "#D6B35A", "#D6B35A", "#F5E9C9"),
    "silver_black":     _make_text_palette("#FFFFFF", "#D4D4D8", "#D4D4D8", "#FFFFFF"),
    "deep_burgundy":    _make_text_palette("#FFF3E4", "#B93A4A", "#B93A4A", "#FFF3E4"),
    "royal_blue":       _make_text_palette("#FFFFFF", "#5C7BFF", "#3B5FE0", "#DDE7FF"),
    "emerald_luxury":   _make_text_palette("#F5E9C9", "#2FA46D", "#2FA46D", "#F5E9C9"),
    "hot_pink_pop":     _make_text_palette("#FF2D95", "#FFFFFF", "#FF2D95", "#FFFFFF"),
    "ice_blue":         _make_text_palette("#E0FBFF", "#7FEFFF", "#00E5FF", "#E0FBFF"),
    "cream_editorial":  _make_text_palette("#FFFDF5", "#C2A667", "#C2A667", "#FFFDF5"),
    "violet_neon":      _make_text_palette("#F0E1FF", "#9F5BFF", "#9F5BFF", "#F0E1FF"),
    "red_heat":         _make_text_palette("#FF3B3B", "#FFF3E4", "#FF3B3B", "#FFF3E4"),
    "monochrome_white": _make_text_palette("#FFFFFF", "#D4D4D8", "#FFFFFF", "#FFFFFF"),
    "black_ink":        _make_text_palette("#0A0A0A", "#3F3F46", "#0A0A0A", "#0A0A0A"),
}

COVER_TEXT_COLOR_CHOICES: Dict[str, Dict[str, str]] = {
    "white": {"label": "WHITE", "value": "#F7F7F2"},
    "cream": {"label": "CREAM", "value": "#FFF6E0"},
    "black": {"label": "BLACK", "value": "#0A0A0A"},
    "ink": {"label": "INK", "value": "#2A2A2A"},
    "gold": {"label": "GOLD", "value": "#D6B35A"},
    "champagne": {"label": "CHAMPAGNE", "value": "#F5E4B0"},
    "rose": {"label": "ROSE", "value": "#E8A9BA"},
    "hot_pink": {"label": "PINK", "value": "#FF2D95"},
    "red": {"label": "RED", "value": "#FF2C2C"},
    "burgundy": {"label": "BURGUNDY", "value": "#B93A4A"},
    "blue": {"label": "BLUE", "value": "#8FB0FF"},
    "cyan": {"label": "CYAN", "value": "#00E5FF"},
    "emerald": {"label": "EMERALD", "value": "#8AE0B0"},
    "violet": {"label": "VIOLET", "value": "#E9CBFF"},
}


def _safe_cover_hex(value: Optional[str], fallback: Optional[str] = None) -> Optional[str]:
    if not value:
        return fallback
    v = str(value).strip()
    if len(v) == 7 and v.startswith("#"):
        try:
            int(v[1:], 16)
            return v.upper()
        except ValueError:
            return fallback
    return fallback


def _auto_cover_theme(artist_name: str, cycle_index: int) -> str:
    names = list(COVER_THEMES.keys())
    return names[_stable_seed(f"theme-{artist_name}-c{cycle_index}") % len(names)]


def _auto_cover_template(theme: str, artist_name: str, cycle_index: int) -> str:
    if theme in ("luxury_gold", "classic_black_gold"):
        return "luxury_frame"
    # Rotate across the six templates for NPC covers to keep the feed varied.
    return COVER_TEMPLATES[_stable_seed(f"tpl-{artist_name}-c{cycle_index}") % len(COVER_TEMPLATES)]


async def _maybe_generate_cover_story(
    db,
    *,
    artist_id: str,
    week: int,
    charts_by_id: Dict[str, List[Dict[str, Any]]],
    player_highlights: List[Dict[str, Any]],
    player: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Emit at most one Cover Story per (artist_id, cycle_index). Idempotent.

    V2 cadence: only emit during weeks 1–4 of the current 8-week cycle. During
    weeks 5–8 the cooldown holds and no cover is generated or shown as active.
    """
    if not _is_cover_active_week(week):
        return None

    cycle_index = _cycle_index(week)
    month_index = _month_index(week)
    active_from, active_until = _cover_active_range(week)

    existing = await db.billbowl_articles.find_one(
        {
            "artist_id": artist_id,
            "category": "cover_story",
            "cover_cycle": cycle_index,
        },
        {"_id": 0, "id": 1},
    )
    if existing:
        return None

    hot = charts_by_id.get("hot100") or []
    alb = charts_by_id.get("billbowl200") or []
    art = charts_by_id.get("artist100") or []

    def _player_candidate() -> Optional[Dict[str, Any]]:
        if not player:
            return None
        # Player #1 Hot 100
        if hot and hot[0].get("is_player"):
            return {"kind": "player_cover", "achievement": "no_1_hot_100",
                    "row": hot[0], "chart_id": "hot100"}
        # Player #1 Billbowl 200
        if alb and alb[0].get("is_player"):
            return {"kind": "player_cover", "achievement": "no_1_billbowl_200",
                    "row": alb[0], "chart_id": "billbowl200"}
        # Player Top 10 Artist 100
        for a in art[:10]:
            if a.get("is_player"):
                return {"kind": "player_cover", "achievement": "top10_artist_100",
                        "row": a, "chart_id": "artist100"}
        # Player big highlight (new peak, chart_number_one)
        for hl in player_highlights:
            k = hl.get("kind")
            if k in ("chart_number_one", "chart_new_peak", "chart_top10_debut"):
                return {"kind": "player_cover", "achievement": k,
                        "row": hl, "chart_id": hl.get("chart_id")}
        return None

    def _npc_candidate() -> Optional[Dict[str, Any]]:
        if hot and not hot[0].get("is_player"):
            return {"kind": "npc_cover", "achievement": "no_1_hot_100",
                    "row": hot[0], "chart_id": "hot100"}
        if alb and not alb[0].get("is_player"):
            return {"kind": "npc_cover", "achievement": "no_1_billbowl_200",
                    "row": alb[0], "chart_id": "billbowl200"}
        if art and not art[0].get("is_player"):
            return {"kind": "npc_cover", "achievement": "no_1_artist_100",
                    "row": art[0], "chart_id": "artist100"}
        return None

    def _fallback_candidate() -> Optional[Dict[str, Any]]:
        row = (art[0] if art else None) or (hot[0] if hot else None)
        if not row:
            return None
        return {"kind": "editorial_cover", "achievement": "editorial_pick",
                "row": row, "chart_id": "artist100" if art else "hot100"}

    # ── Cover Story V3 invite gating ──
    # If the player qualifies, do NOT auto-publish: send a Messages invite
    # from "Billbowl Editorial" and wait for the player to accept + prepare
    # the cover. NPC covers only publish when the player is not qualified,
    # declined, or let the invite expire.
    player_cand = _player_candidate()
    invite = await db.billbowl_cover_invites.find_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
    )

    if invite:
        st = invite.get("status")
        if st in ("invited", "accepted"):
            if int(week) > int(invite.get("expires_week") or active_until):
                await db.billbowl_cover_invites.update_one(
                    {"artist_id": artist_id, "cover_cycle": cycle_index},
                    {"$set": {"status": "expired"}},
                )
                # fall through to NPC fallback below
            else:
                return None  # waiting for the player's flow
        # declined / expired / published → NPC fallback path below
    elif player_cand:
        await _create_cover_invite(
            db, artist_id=artist_id, week=week, cycle_index=cycle_index,
            active_until=active_until, candidate=player_cand,
        )
        return None

    candidate = _npc_candidate() or _fallback_candidate()
    if not candidate:
        return None

    # NPC/editorial cover: prefer the artist's avatar photo over release art.
    avatar_b64, avatar_url = await _npc_avatar(
        db, artist_id, (candidate.get("row") or {}).get("npc_id"))

    article = _build_cover_story_article(
        candidate=candidate,
        artist_id=artist_id,
        week=week,
        cycle_index=cycle_index,
        month_index=month_index,
        active_from=active_from,
        active_until=active_until,
        player=player,
        avatar_b64=avatar_b64,
        avatar_url=avatar_url,
    )
    if not article:
        return None

    await db.billbowl_articles.insert_one(dict(article))
    return article


async def _npc_avatar(db, artist_id: str, npc_id: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Best available artist photo for an NPC: (b64, url)."""
    if not npc_id:
        return None, None
    npc = await db.npc_artists.find_one(
        {"artist_id": artist_id, "id": npc_id},
        {"_id": 0, "profile_b64": 1, "avatar_external_url": 1,
         "bio_image_external_url": 1, "avatar_url": 1},
    )
    if not npc:
        return None, None
    return (
        npc.get("profile_b64"),
        (npc.get("avatar_external_url") or npc.get("bio_image_external_url")
         or npc.get("avatar_url")),
    )


def _build_cover_story_article(
    *,
    candidate: Dict[str, Any],
    artist_id: str,
    week: int,
    cycle_index: int,
    month_index: int,
    active_from: int,
    active_until: int,
    player: Optional[Dict[str, Any]],
    selected_theme: Optional[str] = None,
    selected_template: Optional[str] = None,
    selected_photo_b64: Optional[str] = None,
    selected_typography_style: Optional[str] = None,
    selected_primary_typography_style: Optional[str] = None,
    selected_secondary_typography_style: Optional[str] = None,
    selected_text_color_style: Optional[str] = None,
    selected_primary_text_color: Optional[str] = None,
    selected_secondary_text_color: Optional[str] = None,
    interview_answers: Optional[Dict[str, str]] = None,
    avatar_b64: Optional[str] = None,
    avatar_url: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Build a full cover_story article payload with magazine_cover data."""
    row = candidate.get("row") or {}
    kind = candidate.get("kind") or "editorial_cover"
    achievement = candidate.get("achievement") or "editorial_pick"
    chart_id = candidate.get("chart_id")
    is_player_cover = kind == "player_cover"

    artist_name = row.get("artist_name") or (
        _player_display_name(player) if is_player_cover else "—"
    ) or "—"

    if achievement == "no_1_hot_100":
        title = f"Cover Story: {artist_name} assume o centro da semana"
        dek = (f"Do topo da Hot 100 ao centro da conversa cultural: "
               f"{artist_name} assina a capa do mês na Billbowl.")
        main_headline = f"{artist_name}\nASSUME O CENTRO\nDA SEMANA"
        subheadline = "Do topo da Hot 100 à conversa cultural"
    elif achievement == "no_1_billbowl_200":
        title = f"A nova capa da Billbowl pertence a {artist_name}"
        dek = (f"{artist_name} lidera o Billbowl 200 e vira o assunto "
               f"principal do mês.")
        main_headline = f"{artist_name}\nLIDERA O\nBILLBOWL 200"
        subheadline = "O projeto que redefine o mês"
    elif achievement in ("no_1_artist_100", "top10_artist_100"):
        title = f"A semana em que {artist_name} virou o assunto principal"
        dek = (f"Entre charts, narrativa e pressão cultural, {artist_name} "
               f"assina a capa do mês.")
        main_headline = f"{artist_name}\nDOMINA O\nARTIST 100"
        subheadline = "A curva de poder do mês"
    elif achievement in ("chart_number_one", "chart_new_peak", "chart_top10_debut"):
        title = f"Cover Story: {artist_name} conquista o mês"
        dek = (f"O feito da semana consolida {artist_name} como o nome de "
               f"peso do mês na Billbowl.")
        main_headline = f"{artist_name}\nCONQUISTA\nO MÊS"
        subheadline = "O feito que virou capa"
    else:
        title = f"Cover Story: {artist_name} — a escolha editorial do mês"
        dek = (f"{artist_name} é a escolha da redação Billbowl para a capa "
               f"do mês.")
        main_headline = f"{artist_name}\nA ESCOLHA\nDA REDAÇÃO"
        subheadline = "Cover Issue — escolha editorial"

    paragraphs = [
        (f"{artist_name} chega à capa da Billbowl num momento em que os "
         f"números e a narrativa se encaixam. A semana {week} marca um "
         f"recorte em que a presença nas charts se transformou em conversa "
         f"cultural de peso."),
        ("Cover Stories da Billbowl não são premiação — são fotografia do "
         "momento em que um artista deixa de ser tendência para se tornar "
         "assunto obrigatório. É a semana em que o mercado inteiro precisa "
         "parar para discutir o que ele está fazendo."),
        (f"Editorialmente, a capa condensa três leituras: catálogo em alta, "
         f"retenção real de audiência e uma janela em que rádio, streaming e "
         f"curadoria se movem juntos. {artist_name} entrega os três nesta "
         f"semana."),
        ("Nas próximas semanas, a régua sobe. Cover Story vira ponto de "
         "referência para leitura de mercado — quem chegou aqui precisa "
         "manter a tensão dramática das próximas escolhas."),
        (f"Não é só sobre estar no topo esta semana. É sobre o que a próxima "
         f"decisão de {artist_name} vai significar para o resto do ciclo. A "
         f"pressão editorial agora se inverte: quem estava correndo atrás "
         f"passa a ser perseguido."),
        ("A Billbowl seguirá acompanhando de perto. A capa do mês é um "
         "retrato que a mídia especializada tende a olhar com lupa nas "
         "semanas seguintes."),
    ]

    pull_quote = (
        f"“{artist_name} não está apenas no topo desta semana — está no "
        f"centro da conversa cultural do mês.”"
    )
    why_it_matters = (
        "Cover Story é o momento em que os números viram narrativa. A capa "
        "não reflete só performance — reflete o que o mercado escolheu "
        "comentar."
    )
    what_to_watch_next = (
        "Sustentação. Cover Stories bem-sucedidas são as que se transformam "
        "em era — e não em pico. As próximas 3 semanas dirão."
    )

    # Cover lines — max 3 short callouts, cleaner modern-Billbowl look.
    cover_lines = [
        "A semana nas charts",
        "Streaming surge",
        "O futuro do pop",
    ]

    # ── Cover photo priority (V1.3 / PART 6) ──
    # Player: selected photo > player cover_photo_b64 > profile image > row art.
    # NPC: artist avatar > row (release) art > editorial fallback.
    cover_b64 = row.get("cover_b64")
    cover_asset = row.get("cover_asset")
    cover_image_url = row.get("cover_image_url")
    cover_color = row.get("cover_color") or "#7B3CFF"

    if is_player_cover and player:
        cover_b64 = (
            selected_photo_b64
            or player.get("cover_photo_b64")
            or player.get("profile_image_b64")
            or cover_b64
        )
        cover_image_url = cover_image_url or player.get("cover_image_url")
    else:
        if avatar_b64:
            cover_b64 = avatar_b64
        elif avatar_url:
            cover_image_url = avatar_url
            cover_b64 = None

    # ── Theme + template (V1.3) ──
    theme = selected_theme if selected_theme in COVER_THEMES else None
    if not theme:
        theme = ("classic_black_gold" if is_player_cover
                 else _auto_cover_theme(artist_name, cycle_index))
    template = selected_template if selected_template in COVER_TEMPLATES else None
    if not template:
        template = ("billbowl_top_logo" if is_player_cover
                    else _auto_cover_template(theme, artist_name, cycle_index))

    # ── Interview enrichment (V1.3 / Cover Story V3) ──
    answers = {
        k: str(v).strip()[:280]
        for k, v in (interview_answers or {}).items()
        if str(v or "").strip()
    }
    if is_player_cover and answers:
        if answers.get("q3"):
            pull_quote = f"“{answers['q3']}”"
        elif answers.get("q2"):
            pull_quote = f"“{answers['q2']}”"
        if answers.get("q1"):
            paragraphs.insert(
                1,
                (f"Sobre o momento que definiu essa era, {artist_name} não "
                 f"hesita: “{answers['q1']}”."),
            )
        if answers.get("q4"):
            paragraphs.append(
                f"Sobre o som e o visual desta fase: “{answers['q4']}”.")
        qa_map = [
            ("q1", "Qual foi o momento que definiu essa era?"),
            ("q2", "O que essa conquista representa para você?"),
            ("q3", "Qual mensagem você quer passar para seus fãs?"),
            ("q4", "Como você descreveria o som/visual desta fase?"),
            ("q5", "O que vem depois dessa capa?"),
        ]
        qa_paras: List[str] = []
        for key, q in qa_map:
            if answers.get(key):
                qa_paras.append(f"BILLBOWL: {q}")
                qa_paras.append(f"{artist_name}: “{answers[key]}”")
        if qa_paras:
            paragraphs.append("— ENTREVISTA BILLBOWL —")
            paragraphs.extend(qa_paras)
        if answers.get("q5"):
            what_to_watch_next = (
                f"Nas palavras do próprio artista: “{answers['q5']}”")

    issue_label = f"SEMANA {int(week)} · ED. {int(cycle_index)}"

    magazine_cover = {
        "artist_name": artist_name,
        "issue_label": issue_label,
        "cover_kicker": "COVER STORY",
        "main_headline": main_headline,
        "subheadline": subheadline,
        "cover_lines": cover_lines[:3],
        "bottom_line": "BILLBOWL COVER ISSUE",
        "cover_image_b64": cover_b64,
        "cover_image_url": cover_image_url,
        "cover_asset": cover_asset,
        "cover_color": cover_color,
        "cycle_index": int(cycle_index),
        "active_from_week": int(active_from),
        "active_until_week": int(active_until),
        "is_player_cover": bool(is_player_cover),
        # V1.3 premium cover polish
        "theme": theme,
        "theme_colors": COVER_THEMES[theme],
        "template": template,
        # V1.4 — typography + independent primary/secondary text colors.
        "typography_style": (
            selected_typography_style
            if selected_typography_style in COVER_TYPOGRAPHY_STYLES
            else "editorial_serif"
        ),
        "primary_typography_style": (
            selected_primary_typography_style
            if selected_primary_typography_style in COVER_TYPOGRAPHY_STYLES
            else (
                selected_typography_style
                if selected_typography_style in COVER_TYPOGRAPHY_STYLES
                else "editorial_serif"
            )
        ),
        "secondary_typography_style": (
            selected_secondary_typography_style
            if selected_secondary_typography_style in COVER_TYPOGRAPHY_STYLES
            else "clean_sans"
        ),
        "text_color_style": (
            selected_text_color_style
            if selected_text_color_style in COVER_TEXT_COLOR_STYLES
            else None
        ),
        "primary_text_color": _safe_cover_hex(
            selected_primary_text_color,
            (COVER_TEXT_COLOR_STYLES.get(selected_text_color_style) or {}).get("primary", "#F7F7F2"),
        ),
        "secondary_text_color": _safe_cover_hex(
            selected_secondary_text_color,
            (COVER_TEXT_COLOR_STYLES.get(selected_text_color_style) or {}).get("secondary", "#E8A9BA"),
        ),
        "text_color_palette": _make_text_palette(
            _safe_cover_hex(selected_primary_text_color, (COVER_TEXT_COLOR_STYLES.get(selected_text_color_style) or {}).get("primary", "#F7F7F2")),
            _safe_cover_hex(selected_secondary_text_color, (COVER_TEXT_COLOR_STYLES.get(selected_text_color_style) or {}).get("secondary", "#E8A9BA")),
            _safe_cover_hex(selected_secondary_text_color, (COVER_TEXT_COLOR_STYLES.get(selected_text_color_style) or {}).get("accent", "#E8A9BA")),
            "#0A0A0A",
        ),
        "barcode": {"label": "BILLBOWL", "issue": f"ISSUE {int(cycle_index):02d}"},
    }

    article = {
        "id": f"bb-cover-{artist_id}-c{cycle_index}",
        "artist_id": artist_id,
        "week": int(week),
        "cover_week": int(week),
        "cover_month": int(month_index),
        "cover_cycle": int(cycle_index),
        "cover_active_from_week": int(active_from),
        "cover_active_until_week": int(active_until),
        "is_cover_story": True,
        "is_player_cover": bool(is_player_cover),
        "cover_story_kind": kind,
        "cover_story_achievement": achievement,
        "category": "cover_story",
        "title": title,
        "subtitle": dek,
        "dek": dek,
        "byline": "Billbowl Editor-at-Large",
        "body": " ".join(paragraphs),
        "paragraphs": paragraphs,
        "stats_context": [],
        "why_it_matters": why_it_matters,
        "what_to_watch_next": what_to_watch_next,
        "pull_quote": pull_quote,
        "chart_id": chart_id,
        "related_release_id": row.get("release_id"),
        "related_artist_name": artist_name,
        "related_npc_id": row.get("npc_id"),
        "cover_b64": cover_b64,
        "cover_asset_id": row.get("cover_asset_id"),
        "cover_image_url": cover_image_url,
        "cover_asset": cover_asset,
        "cover_color": cover_color,
        "magazine_cover": magazine_cover,
        "interview_answers": answers or None,
        # Player covers are archived permanently. NPC covers rotate out at
        # the end of the active window (retention pass removes them).
        "permanent": bool(is_player_cover),
        "created_at": _now(),
    }
    return article


async def dev_force_player_cover(db, artist_id: str) -> Optional[Dict[str, Any]]:
    """DEV helper: force-create a Cover Story for the player in the current
    cycle. Overwrites any existing cover_story for the same cycle. Meant to be
    hidden behind a __DEV__ / debug UI toggle and removed for release."""
    st = await db.game_states.find_one(
        {"artist_id": artist_id}, {"_id": 0, "week": 1}
    )
    week = int((st or {}).get("week") or 1)
    cycle_index = _cycle_index(week)
    month_index = _month_index(week)
    active_from, active_until = _cover_active_range(week)

    player = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    if not player:
        return None

    # Try to use the player's #1 chart position from this week; fall back to
    # a synthetic row so DEV testing works even without chart data.
    row: Dict[str, Any] = {
        "artist_name": _player_display_name(player),
        "release_id": None,
        "npc_id": None,
        "cover_b64": player.get("cover_photo_b64") or player.get("profile_image_b64"),
        "cover_image_url": player.get("cover_image_url"),
        "cover_asset": None,
        "cover_color": player.get("cover_color") or "#7B3CFF",
        "is_player": True,
    }
    hot = await db.billbowl_chart_entries.find(
        {"artist_id": artist_id, "chart_id": "hot100", "week": week,
         "is_player": True},
        {"_id": 0},
    ).sort("rank", 1).limit(1).to_list(1)
    if hot:
        r = hot[0]
        row.update({
            "release_id": r.get("release_id"),
            "cover_b64": row["cover_b64"] or r.get("cover_b64"),
            "cover_image_url": row["cover_image_url"] or r.get("cover_image_url"),
            "cover_asset": r.get("cover_asset"),
            "cover_color": r.get("cover_color") or row["cover_color"],
        })

    candidate = {
        "kind": "player_cover",
        "achievement": "no_1_hot_100",
        "row": row,
        "chart_id": "hot100",
    }
    article = _build_cover_story_article(
        candidate=candidate,
        artist_id=artist_id,
        week=week,
        cycle_index=cycle_index,
        month_index=month_index,
        active_from=active_from,
        active_until=active_until,
        player=player,
    )
    if not article:
        return None

    # Overwrite any existing cover_story for the cycle (DEV mode only).
    await db.billbowl_articles.delete_many(
        {"artist_id": artist_id, "category": "cover_story",
         "cover_cycle": cycle_index}
    )
    await db.billbowl_articles.insert_one(dict(article))
    return article


# ---------------------------------------------------------------------------
# COVER STORY V3 — interactive invite → interview → photo → publish flow
# ---------------------------------------------------------------------------
COVER_INTERVIEW_QUESTIONS = [
    {"key": "q1", "question": "Qual foi o momento que definiu essa era?"},
    {"key": "q2", "question": "O que essa conquista representa para você?"},
    {"key": "q3", "question": "Qual mensagem você quer passar para seus fãs?"},
    {"key": "q4", "question": "Como você descreveria o som/visual desta fase?"},
    {"key": "q5", "question": "O que vem depois dessa capa?"},
]

# V1.3.2 — contextual pools. The picker composes 5 questions per invite by
# mixing context-specific prompts (Hot 100, Album, Artist 100, breakthrough)
# with general ones so the interview never feels canned across cycles.
COVER_INTERVIEW_POOLS: Dict[str, List[str]] = {
    "hot100": [
        "O que essa música representa dentro da sua era atual?",
        "Quando você percebeu que esse single poderia disputar o topo?",
        "Qual foi o maior desafio para transformar essa faixa em hit?",
        "Como esse single dialoga com o resto do seu catálogo?",
    ],
    "album": [
        "Qual foi a ideia central por trás desse projeto?",
        "Que faixa melhor representa o coração do álbum?",
        "O que você queria provar com essa era?",
        "Qual decisão criativa mudou o rumo desse disco?",
    ],
    "artist100": [
        "Como você explica o crescimento da sua influência nesta fase?",
        "O que mudou na sua relação com o público?",
        "Como você lida com a pressão de estar no centro da indústria?",
        "Que espaço da cultura você quer ocupar a seguir?",
    ],
    "breakthrough": [
        "Qual foi o momento em que você sentiu que tudo virou?",
        "O que essa nova atenção muda na sua carreira?",
        "Que parte da sua história o público ainda não conhece?",
        "Como você mantém a cabeça quando tudo acelera?",
    ],
    "comeback": [
        "O que você trouxe de novo depois do hiato?",
        "Que aprendizado dessa pausa aparece no som atual?",
        "Como você reencontrou seu público?",
    ],
    "debut": [
        "Como foi montar essa apresentação para o mundo?",
        "Qual medo você tinha antes desse lançamento?",
        "Que promessa você faz para essa primeira era?",
    ],
    "new_peak": [
        "O que muda quando você bate seu maior número até aqui?",
        "Qual escolha foi decisiva para chegar nesse patamar?",
        "Como fica a régua daqui pra frente?",
    ],
    "general": [
        "Qual foi o momento que definiu essa era?",
        "O que essa conquista representa para você?",
        "Qual mensagem você quer passar para seus fãs?",
        "Como você descreveria o som/visual desta fase?",
        "O que vem depois dessa capa?",
        "Se essa semana virasse uma faixa, como ela soaria?",
        "Que verdade você só percebeu quando chegou aqui?",
    ],
}


def _pick_interview_questions(candidate: Dict[str, Any],
                              artist_id: str,
                              cycle_index: int) -> List[Dict[str, str]]:
    """Deterministic per (artist, cycle) selection of 5 interview prompts.

    Mixes a context-specific pool with the general pool so different cycles
    produce different sets (stable within the cycle so refreshing the sheet
    doesn't scramble answers).
    """
    achievement = str((candidate or {}).get("achievement") or "").lower()
    chart_id = str((candidate or {}).get("chart_id") or "").lower()

    context_key = "general"
    if "billbowl_200" in achievement or chart_id in ("billbowl200", "bb200"):
        context_key = "album"
    elif "artist_100" in achievement or chart_id == "artist100":
        context_key = "artist100"
    elif "hot_100" in achievement or chart_id == "hot100":
        context_key = "hot100"
    elif "breakthrough" in achievement or "rising" in achievement:
        context_key = "breakthrough"
    elif "comeback" in achievement:
        context_key = "comeback"
    elif "debut" in achievement:
        context_key = "debut"
    elif "new_peak" in achievement or "peak" in achievement:
        context_key = "new_peak"

    context_pool = list(COVER_INTERVIEW_POOLS.get(context_key, []))
    general_pool = list(COVER_INTERVIEW_POOLS["general"])

    seed_ctx = _stable_seed(f"iq-ctx-{artist_id}-c{cycle_index}-{context_key}")
    seed_gen = _stable_seed(f"iq-gen-{artist_id}-c{cycle_index}")

    # Deterministic shuffles (simple rotation + interleave).
    if context_pool:
        rot = seed_ctx % len(context_pool)
        context_pool = context_pool[rot:] + context_pool[:rot]
    rot_g = seed_gen % len(general_pool)
    general_pool = general_pool[rot_g:] + general_pool[:rot_g]

    picked: List[str] = []
    # 3 contextual + 2 general, dedup by normalized text.
    for src, take in ((context_pool, 3), (general_pool, 2)):
        for q in src:
            if len(picked) >= 5:
                break
            norm = q.strip().lower()
            if not any(norm == p.strip().lower() for p in picked):
                picked.append(q)
                if picked.count(q) >= take + 5:
                    break
    # Top up if a pool was short.
    for q in general_pool + context_pool:
        if len(picked) >= 5:
            break
        norm = q.strip().lower()
        if not any(norm == p.strip().lower() for p in picked):
            picked.append(q)

    return [{"key": f"q{i+1}", "question": q} for i, q in enumerate(picked[:5])]


BILLBOWL_COVER_CONGRATS_MESSAGES = [
    "A redação acabou de fechar sua capa. Parabéns — essa edição vai ficar marcada.",
    "Obrigado pela entrevista. A Billbowl já está preparando sua matéria de capa.",
    "Sua Cover Story foi aprovada pela equipe editorial. Agora é oficial: você está na capa.",
    "A capa está pronta. Poucos artistas chegam nesse espaço — aproveite o momento.",
    "Entrevista recebida. A equipe amou o tom da sua era. Sua edição já está no ar.",
    "Parabéns. Sua trajetória virou pauta principal na Billbowl desta temporada.",
    "A redação fechou o material. Sua capa foi publicada com destaque especial.",
    "Você entregou a entrevista. Agora a indústria vai ler a sua versão da história.",
    "Cover Story publicada. A Billbowl considera essa uma das histórias centrais do ciclo.",
    "Obrigado por abrir sua era para a nossa equipe. Sua capa já está circulando.",
]

# V1.3.4 — buzz repercussion messages, played back after the congrats note so
# the player feels the world reacting to the cover.
BILLBOWL_COVER_BUZZ_MESSAGES_MAJOR = [
    "A capa já está circulando e a indústria começou a reagir.",
    "Sua capa está gerando conversa nas redações e nas plataformas.",
    "A repercussão começou forte — a Billbowl colocou você no centro do ciclo.",
    "As páginas de música já pautaram sua capa. O buzz é real.",
    "A capa saiu e o mercado já está falando — sua semana virou pauta principal.",
]
BILLBOWL_COVER_BUZZ_MESSAGES_MODERATE = [
    "A capa saiu, mas a reação é mais contida — o mercado já viu você recentemente.",
    "Repercussão moderada: o público reconhece, mas espera algo novo depois desta capa.",
    "A capa gerou conversa, ainda que menor do que a primeira. A indústria acompanha.",
    "Buzz constante: sua capa reforça a era, mesmo sem o impacto de uma estreia.",
    "A Billbowl repete a aposta em você — o buzz vem, mas com menos surpresa.",
]


def _pick_cover_congrats_message(artist_id: str, cover_cycle: int) -> str:
    """Pick a stable variation per (artist, cover_cycle) so retries don't shuffle."""
    seed = _stable_seed(f"bbcover-congrats::{artist_id}::c{int(cover_cycle)}")
    return BILLBOWL_COVER_CONGRATS_MESSAGES[seed % len(BILLBOWL_COVER_CONGRATS_MESSAGES)]


def _pick_cover_buzz_message(artist_id: str, cover_cycle: int, buzz_level: str) -> str:
    pool = (BILLBOWL_COVER_BUZZ_MESSAGES_MAJOR if buzz_level == "major"
            else BILLBOWL_COVER_BUZZ_MESSAGES_MODERATE)
    seed = _stable_seed(f"bbcover-buzz::{artist_id}::c{int(cover_cycle)}::{buzz_level}")
    return pool[seed % len(pool)]


async def _apply_cover_buzz_impact(db, *, artist_id: str, week: int,
                                   cycle_index: int, article_id: str) -> Dict[str, Any]:
    """Apply an in-world buzz impact when the player publishes their cover.

    Scale rules (V1.3.4):
      • First (or non-repeated recent) player cover -> buzz_level='major'
        with a strong hype/reputation boost.
      • Any player cover in the last 2 cover cycles counts as recent — the
        second cover in a row gets buzz_level='moderate' with a reduced boost
        so the mechanic can't be exploited by repeating covers.

    Effects (deterministic, additive, capped):
      • hype       += 12 (major) / 5 (moderate)   — capped at 100
      • reputation += 4  (major) / 2 (moderate)   — capped at 100

    Idempotent per (artist_id, cover_cycle) — controlled by the invite status
    which is 'published' after the first publish call. If the caller invokes
    this helper again for the same cycle, the buzz metadata already stamped
    on the article causes it to short-circuit.
    """
    # Idempotency: if the article already carries buzz metadata, do nothing.
    existing_article = await db.billbowl_articles.find_one(
        {"id": article_id}, {"_id": 0, "buzz_applied": 1}
    )
    if existing_article and existing_article.get("buzz_applied"):
        return {"applied": False, "reason": "already_applied"}

    # Count prior player covers within the last 2 cycles (not including this
    # cycle) — repeated recent player covers reduce the impact.
    prior_recent = await db.billbowl_articles.count_documents({
        "artist_id": artist_id,
        "category": "cover_story",
        "is_player_cover": True,
        "cover_cycle": {"$in": [int(cycle_index) - 1, int(cycle_index) - 2]},
    })
    repeated = prior_recent >= 1
    buzz_level = "moderate" if repeated else "major"
    hype_gain = 5 if repeated else 12
    reputation_gain = 2 if repeated else 4

    artist_doc = await db.artists.find_one({"id": artist_id},
                                           {"_id": 0, "hype": 1, "reputation": 1})
    if artist_doc is not None:
        cur_hype = float(artist_doc.get("hype") or 0)
        cur_rep = float(artist_doc.get("reputation") or 0)
        new_hype = round(min(100.0, cur_hype + hype_gain), 2)
        new_rep = round(min(100.0, cur_rep + reputation_gain), 2)
        await db.artists.update_one(
            {"id": artist_id},
            {"$set": {"hype": new_hype, "reputation": new_rep}},
        )

    buzz_meta = {
        "buzz_applied": True,
        "buzz_level": buzz_level,
        "buzz_reason": ("repeated_recent_cover" if repeated
                        else "first_recent_cover"),
        "buzz_cycle": int(cycle_index),
        "repeated_cover_penalty": bool(repeated),
        "buzz_hype_gain": int(hype_gain),
        "buzz_reputation_gain": int(reputation_gain),
        "buzz_applied_week": int(week),
    }
    await db.billbowl_articles.update_one(
        {"id": article_id},
        {"$set": buzz_meta},
    )
    # Deduped buzz message — one per cover_cycle.
    existing_buzz = await db.career_messages.find_one({
        "artist_id": artist_id,
        "message_type": "billbowl_cover_buzz",
        "metadata.cover_cycle": int(cycle_index),
    })
    if not existing_buzz:
        buzz_body = _pick_cover_buzz_message(artist_id, cycle_index, buzz_level)
        await _post_cover_message(
            db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
            body=buzz_body,
            message_type="billbowl_cover_buzz",
            metadata={
                "article_id": article_id,
                "buzz_level": buzz_level,
                "repeated_cover_penalty": bool(repeated),
                "hype_gain": int(hype_gain),
                "reputation_gain": int(reputation_gain),
            },
        )
    return {"applied": True, **buzz_meta}


async def _post_cover_message(db, *, artist_id: str, week: int, cover_cycle: int,
                              body: str, message_type: str = "billbowl_cover_invite",
                              sender_type: str = "npc_team",
                              metadata: Optional[Dict[str, Any]] = None) -> None:
    """Post a message from 'Billbowl Editorial' into the Messages app
    (career_messages collection — same source the modern Messages UI reads)."""
    await career_messages.create_career_message(
        db,
        artist_id=artist_id,
        thread_id=f"bbcover-{artist_id}-c{int(cover_cycle)}",
        message_type=message_type,
        sender_type=sender_type,  # npc_team | system | player
        sender_name="Billbowl Editorial",
        body=body,
        created_week=int(week),
        metadata={"cover_cycle": int(cover_cycle), **(metadata or {})},
    )


async def _create_cover_invite(db, *, artist_id: str, week: int, cycle_index: int,
                               active_until: int, candidate: Dict[str, Any],
                               reason: Optional[str] = None) -> Dict[str, Any]:
    questions = _pick_interview_questions(candidate or {}, artist_id, cycle_index)
    invite = {
        "id": f"bb-invite-{artist_id}-c{int(cycle_index)}",
        "artist_id": artist_id,
        "cover_cycle": int(cycle_index),
        "status": "invited",
        "candidate_reason": reason or candidate.get("achievement") or "editorial_pick",
        "achievement": candidate.get("achievement") or "editorial_pick",
        "chart_id": candidate.get("chart_id") or "hot100",
        "created_week": int(week),
        "expires_week": int(min(int(active_until), int(week) + 2)),
        "declined": False,
        "selected_photo_b64": None,
        "selected_theme": None,
        "selected_template": None,
        "interview_answers": {},
        "questions": questions,
        "created_at": _now(),
    }
    await db.billbowl_cover_invites.insert_one(dict(invite))
    await _post_cover_message(
        db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
        body=("Billbowl quer você na capa. Sua semana virou assunto — a equipe "
              "editorial da Billbowl quer preparar uma Cover Story especial "
              "sobre sua ascensão. Aceite para escolher foto, tema e responder "
              "à entrevista de capa."),
        metadata={"invite_id": invite["id"], "invite_status": "invited"},
    )
    return invite


def _invite_public(invite: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Strip heavy fields for API payloads."""
    if not invite:
        return None
    out = {k: v for k, v in invite.items() if k != "selected_photo_b64"}
    out["has_photo"] = bool(invite.get("selected_photo_b64"))
    return out


async def get_cover_invite(db, artist_id: str) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)
    cycle_index = _cycle_index(week)
    inv = await db.billbowl_cover_invites.find_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
    )
    invite_questions = (inv or {}).get("questions") or COVER_INTERVIEW_QUESTIONS
    return {
        "week": week,
        "cover_cycle": cycle_index,
        "invite": _invite_public(inv),
        "questions": invite_questions,
        "themes": list(COVER_THEMES.keys()),
        "theme_colors": COVER_THEMES,
        "templates": list(COVER_TEMPLATES),
        "typography_styles": list(COVER_PUBLIC_TYPOGRAPHY_STYLES),
        "primary_typography_styles": list(COVER_PUBLIC_TYPOGRAPHY_STYLES),
        "secondary_typography_styles": list(COVER_PUBLIC_TYPOGRAPHY_STYLES),
        "text_color_styles": list(COVER_TEXT_COLOR_STYLES.keys()),
        "text_color_palettes": COVER_TEXT_COLOR_STYLES,
        "text_color_choices": COVER_TEXT_COLOR_CHOICES,
        "text_color_choice_keys": list(COVER_TEXT_COLOR_CHOICES.keys()),
    }


async def respond_cover_invite(db, artist_id: str, accept: bool) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)
    cycle_index = _cycle_index(week)
    inv = await db.billbowl_cover_invites.find_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
    )
    if not inv or inv.get("status") != "invited":
        raise ValueError("Nenhum convite de capa pendente neste ciclo.")
    new_status = "accepted" if accept else "declined"
    await db.billbowl_cover_invites.update_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index},
        {"$set": {"status": new_status, "declined": not accept,
                  "responded_week": int(week)}},
    )
    if accept:
        await _post_cover_message(
            db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
            body=("Ótima notícia! Abra a Billbowl para preparar sua capa: "
                  "escolha a foto, o modelo, o tema e responda à entrevista. "
                  "Quando estiver pronto, publique sua Cover Story."),
            message_type="billbowl_cover_update",
            metadata={"invite_status": "accepted"},
        )
    else:
        await _post_cover_message(
            db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
            body=("Sem problemas — a redação seguirá com outra escolha "
                  "editorial para a capa deste ciclo. A porta segue aberta "
                  "para a próxima."),
            message_type="billbowl_cover_update",
            metadata={"invite_status": "declined"},
        )
        # Editorial fallback: publish an NPC cover for the cycle right away.
        await _publish_npc_cover_for_week(db, artist_id, week)
    inv["status"] = new_status
    return _invite_public(inv) or {}


async def update_pending_cover(db, artist_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)
    cycle_index = _cycle_index(week)
    inv = await db.billbowl_cover_invites.find_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
    )
    if not inv or inv.get("status") != "accepted":
        raise ValueError("Nenhuma capa em preparação neste ciclo.")
    updates: Dict[str, Any] = {}
    if "selected_photo_b64" in payload:
        v = payload.get("selected_photo_b64")
        updates["selected_photo_b64"] = str(v) if v else None
    if payload.get("selected_theme") in COVER_THEMES:
        updates["selected_theme"] = payload["selected_theme"]
    if payload.get("selected_template") in COVER_TEMPLATES:
        updates["selected_template"] = payload["selected_template"]
    if payload.get("selected_typography_style") in COVER_TYPOGRAPHY_STYLES:
        updates["selected_typography_style"] = payload["selected_typography_style"]
    if payload.get("selected_primary_typography_style") in COVER_TYPOGRAPHY_STYLES:
        updates["selected_primary_typography_style"] = payload["selected_primary_typography_style"]
    if payload.get("selected_secondary_typography_style") in COVER_TYPOGRAPHY_STYLES:
        updates["selected_secondary_typography_style"] = payload["selected_secondary_typography_style"]
    if payload.get("selected_text_color_style") in COVER_TEXT_COLOR_STYLES:
        updates["selected_text_color_style"] = payload["selected_text_color_style"]
    primary_hex = _safe_cover_hex(payload.get("selected_primary_text_color"))
    if primary_hex:
        updates["selected_primary_text_color"] = primary_hex
    secondary_hex = _safe_cover_hex(payload.get("selected_secondary_text_color"))
    if secondary_hex:
        updates["selected_secondary_text_color"] = secondary_hex
    if isinstance(payload.get("interview_answers"), dict):
        invite_qs = inv.get("questions") or COVER_INTERVIEW_QUESTIONS
        valid_keys = {q["key"] for q in invite_qs}
        answers = {
            k: str(v).strip()[:280]
            for k, v in payload["interview_answers"].items()
            if k in valid_keys and str(v or "").strip()
        }
        updates["interview_answers"] = answers
    if updates:
        await db.billbowl_cover_invites.update_one(
            {"artist_id": artist_id, "cover_cycle": cycle_index},
            {"$set": updates},
        )
    inv.update(updates)
    return _invite_public(inv) or {}


async def _player_cover_row(db, artist_id: str, week: int,
                            player: Dict[str, Any]) -> Dict[str, Any]:
    """Best chart row for the player this week (synthetic fallback)."""
    row: Dict[str, Any] = {
        "artist_name": _player_display_name(player),
        "release_id": None,
        "npc_id": None,
        "cover_b64": player.get("cover_photo_b64") or player.get("profile_image_b64"),
        "cover_image_url": player.get("cover_image_url"),
        "cover_asset": None,
        "cover_color": player.get("cover_color") or "#7B3CFF",
        "is_player": True,
    }
    hot = await db.billbowl_chart_entries.find(
        {"artist_id": artist_id, "chart_id": "hot100", "week": int(week),
         "is_player": True},
        {"_id": 0},
    ).sort("rank", 1).limit(1).to_list(1)
    if hot:
        r = hot[0]
        row.update({
            "release_id": r.get("release_id"),
            "cover_b64": row["cover_b64"] or r.get("cover_b64"),
            "cover_image_url": row["cover_image_url"] or r.get("cover_image_url"),
            "cover_asset": r.get("cover_asset"),
            "cover_color": r.get("cover_color") or row["cover_color"],
        })
    return row


async def publish_player_cover(db, artist_id: str) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)
    cycle_index = _cycle_index(week)
    month_index = _month_index(week)
    active_from, active_until = _cover_active_range(week)
    inv = await db.billbowl_cover_invites.find_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
    )
    if not inv or inv.get("status") != "accepted":
        raise ValueError("Nenhuma capa em preparação para publicar.")

    # V1.3.2 — publish requires template + theme + the full interview.
    if inv.get("selected_template") not in COVER_TEMPLATES:
        raise ValueError("Escolha um modelo de capa antes de publicar.")
    if inv.get("selected_theme") not in COVER_THEMES:
        raise ValueError("Escolha um tema visual antes de publicar.")
    invite_qs = inv.get("questions") or COVER_INTERVIEW_QUESTIONS
    required_keys = [q["key"] for q in invite_qs]
    answers = inv.get("interview_answers") or {}
    missing = [
        k for k in required_keys
        if len(str(answers.get(k) or "").strip()) < 1
    ]
    if missing:
        raise ValueError(
            "Responda todas as perguntas para publicar a capa."
        )

    player = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    if not player:
        raise ValueError("Artista não encontrado.")

    row = await _player_cover_row(db, artist_id, week, player)
    candidate = {
        "kind": "player_cover",
        "achievement": inv.get("achievement") or "editorial_pick",
        "row": row,
        "chart_id": inv.get("chart_id") or "hot100",
    }
    article = _build_cover_story_article(
        candidate=candidate,
        artist_id=artist_id,
        week=week,
        cycle_index=cycle_index,
        month_index=month_index,
        active_from=active_from,
        active_until=active_until,
        player=player,
        selected_theme=inv.get("selected_theme"),
        selected_template=inv.get("selected_template"),
        selected_photo_b64=inv.get("selected_photo_b64"),
        selected_typography_style=inv.get("selected_typography_style"),
        selected_primary_typography_style=inv.get("selected_primary_typography_style"),
        selected_secondary_typography_style=inv.get("selected_secondary_typography_style"),
        selected_text_color_style=inv.get("selected_text_color_style"),
        selected_primary_text_color=inv.get("selected_primary_text_color"),
        selected_secondary_text_color=inv.get("selected_secondary_text_color"),
        interview_answers=inv.get("interview_answers") or {},
    )
    if not article:
        raise ValueError("Falha ao montar a Cover Story.")
    await db.billbowl_articles.delete_many(
        {"artist_id": artist_id, "category": "cover_story",
         "cover_cycle": cycle_index}
    )
    await db.billbowl_articles.insert_one(dict(article))
    await db.billbowl_cover_invites.update_one(
        {"artist_id": artist_id, "cover_cycle": cycle_index},
        {"$set": {"status": "published", "published_week": int(week)}},
    )
    await _post_cover_message(
        db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
        body=("Sua Cover Story está no ar! A capa desta edição da Billbowl é "
              "sua — confira na Home e na Magazine."),
        message_type="billbowl_cover_update",
        metadata={"invite_status": "published", "article_id": article["id"]},
    )
    # Surprise editorial congrats (one per cover_cycle, player only)
    existing_congrats = await db.career_messages.find_one({
        "artist_id": artist_id,
        "message_type": "billbowl_cover_congrats",
        "metadata.cover_cycle": int(cycle_index),
    })
    if not existing_congrats:
        congrats_body = _pick_cover_congrats_message(artist_id, cycle_index)
        await _post_cover_message(
            db, artist_id=artist_id, week=week, cover_cycle=cycle_index,
            body=congrats_body,
            message_type="billbowl_cover_congrats",
            metadata={"article_id": article["id"], "surprise": True},
        )
    # Space Reactions V1 — mirror the real published Cover Story into the
    # public event log. Space owns the reaction generation; Billbowl only logs
    # that its real system event happened.
    try:
        import space_module  # local import avoids a hard module-level coupling
        await space_module.log_billbowl_cover_published(
            db, artist_id=artist_id, week=week,
            article_id=article["id"], cover_cycle=cycle_index,
        )
    except Exception:
        pass

    # V1.3.4 — Cover Buzz Impact (player-only, one per cover_cycle).
    buzz_result = await _apply_cover_buzz_impact(
        db, artist_id=artist_id, week=week,
        cycle_index=cycle_index, article_id=article["id"],
    )
    if buzz_result.get("applied"):
        # Re-read the article so the returned payload reflects the buzz stamp.
        refreshed = await db.billbowl_articles.find_one(
            {"id": article["id"]}, {"_id": 0}
        )
        if refreshed:
            article = refreshed
    return article


async def _publish_npc_cover_for_week(db, artist_id: str, week: int) -> Optional[Dict[str, Any]]:
    """Editorial fallback cover (NPC or editorial pick) for the current cycle.
    Used when the player declines the invite or lets it expire."""
    if not _is_cover_active_week(week):
        return None
    cycle_index = _cycle_index(week)
    month_index = _month_index(week)
    active_from, active_until = _cover_active_range(week)
    existing = await db.billbowl_articles.find_one(
        {"artist_id": artist_id, "category": "cover_story",
         "cover_cycle": cycle_index},
        {"_id": 0, "id": 1},
    )
    if existing:
        return None
    charts: Dict[str, List[Dict[str, Any]]] = {}
    for cid in ("hot100", "billbowl200", "artist100"):
        charts[cid] = await db.billbowl_chart_entries.find(
            {"artist_id": artist_id, "chart_id": cid, "week": int(week)},
            {"_id": 0},
        ).sort("rank", 1).limit(3).to_list(3)

    candidate: Optional[Dict[str, Any]] = None
    for cid, ach in (("hot100", "no_1_hot_100"),
                     ("billbowl200", "no_1_billbowl_200"),
                     ("artist100", "no_1_artist_100")):
        rows = charts.get(cid) or []
        if rows and not rows[0].get("is_player"):
            candidate = {"kind": "npc_cover", "achievement": ach,
                         "row": rows[0], "chart_id": cid}
            break
    if not candidate:
        rows = (charts.get("artist100") or charts.get("hot100") or [])
        npc_rows = [r for r in rows if not r.get("is_player")]
        if not npc_rows:
            return None
        candidate = {"kind": "editorial_cover", "achievement": "editorial_pick",
                     "row": npc_rows[0], "chart_id": "artist100"}

    avatar_b64, avatar_url = await _npc_avatar(
        db, artist_id, (candidate.get("row") or {}).get("npc_id"))
    article = _build_cover_story_article(
        candidate=candidate,
        artist_id=artist_id,
        week=week,
        cycle_index=cycle_index,
        month_index=month_index,
        active_from=active_from,
        active_until=active_until,
        player=None,
        avatar_b64=avatar_b64,
        avatar_url=avatar_url,
    )
    if not article:
        return None
    await db.billbowl_articles.insert_one(dict(article))
    return article


async def dev_force_cover_invite(db, artist_id: str) -> Dict[str, Any]:
    """DEV helper: force-create a cover invite for the current cycle so the
    full V3 flow (Messages → accept → prepare → publish) can be tested."""
    week = await _current_week(db, artist_id)
    cycle_index = _cycle_index(week)
    _, active_until = _cover_active_range(week)
    await db.billbowl_cover_invites.delete_many(
        {"artist_id": artist_id, "cover_cycle": cycle_index}
    )
    invite = await _create_cover_invite(
        db, artist_id=artist_id, week=week, cycle_index=cycle_index,
        active_until=max(active_until, week),
        candidate={"achievement": "editorial_pick", "chart_id": "hot100"},
        reason="dev_test",
    )
    return _invite_public(invite) or {}


# Legacy scaffolding kept for reference / API compatibility. V2 will use this
# to select a candidate for the interactive invite flow.
def _select_cover_story_candidate(  # noqa: ARG001
    *,
    week: int,
    charts: Dict[str, List[Dict[str, Any]]],
    artist_id: str,
    player_highlights: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """Stub kept for backward compatibility. Cover Story V1 is emitted by
    _maybe_generate_cover_story during generate_weekly_snapshot.
    """
    return None


# ---------------------------------------------------------------------------
# READ HELPERS (used by API endpoints)
# ---------------------------------------------------------------------------
async def _current_week(db, artist_id: str) -> int:
    st = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "week": 1})
    return int((st or {}).get("week") or 1)


async def fetch_chart(db, artist_id: str, chart_id: str,
                      limit: int = 100) -> Dict[str, Any]:
    if chart_id not in CHART_META:
        return {"chart": None, "entries": []}
    week = await _current_week(db, artist_id)
    entries = await db.billbowl_chart_entries.find(
        {"artist_id": artist_id, "chart_id": chart_id, "week": week}, {"_id": 0}
    ).sort("rank", 1).to_list(limit)
    meta = CHART_META[chart_id]
    return {
        "chart": meta,
        "week": week,
        "entries": entries,
    }


async def fetch_all_charts_summary(db, artist_id: str) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)

    async def _top(cid: str) -> List[Dict[str, Any]]:
        return await db.billbowl_chart_entries.find(
            {"artist_id": artist_id, "chart_id": cid, "week": week}, {"_id": 0}
        ).sort("rank", 1).limit(10).to_list(10)

    # These four reads are independent. Running them concurrently avoids the
    # old N+1 sequential latency on the Charts landing page without changing
    # persistence, ranking or response order.
    rows = await asyncio.gather(*(_top(cid) for cid in CHART_IDS))
    return {
        "week": week,
        "charts": [
            {"chart": CHART_META[cid], "top": entries}
            for cid, entries in zip(CHART_IDS, rows)
        ],
    }


def _cover_story_with_player_display_name(
    article: Optional[Dict[str, Any]],
    player: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Fix old/current player cover payloads that still say Player/Artista.

    This is applied at read time for active Cover Stories so an already-created
    DEV cover immediately shows the real playable artist name without requiring
    the user to delete and recreate the save.
    """
    if not article:
        return article
    mc0 = dict(article.get("magazine_cover") or {})
    if not (article.get("is_player_cover") or mc0.get("is_player_cover")):
        return article
    display = _player_display_name(player)
    if not display or display.lower() in ("player", "artista"):
        return article

    def repl(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        out = value.replace("PLAYER", display.upper())
        out = out.replace("Player", display)
        out = out.replace("ARTISTA", display.upper())
        out = out.replace("Artista", display)
        out = re.sub(rf"Cover Story:\s*{re.escape(display)}\s*[—-]\s*a escolha editorial do mês", f"Cover Story: {display} no centro do pop", out, flags=re.I)
        out = re.sub(rf"{re.escape(display)}\s+é a escolha da redação Billbowl para a capa do mês\.?", f"{display} assume a capa da Billbowl em uma semana em que imagem, números e conversa cultural se encontram.", out, flags=re.I)
        out = re.sub(r"A ESCOLHA\s+DA REDAÇÃO", "NO CENTRO\nDO POP", out, flags=re.I)
        out = re.sub(r"Cover Issue\s*[—-]\s*escolha editorial", "O momento que virou capa", out, flags=re.I)
        return out

    out = dict(article)
    for key in ("title", "subtitle", "dek", "body", "related_artist_name"):
        if key in out:
            out[key] = repl(out.get(key))
    out["related_artist_name"] = display
    mc = dict(mc0)
    for key in ("artist_name", "main_headline", "subheadline", "bottom_line"):
        if key in mc:
            mc[key] = repl(mc.get(key))
    mc["artist_name"] = display
    out["magazine_cover"] = mc
    return out



def _cover_compact_key(value: Any) -> str:
    text = str(value or "").lower()
    # Accent-insensitive enough for internal dedupe without importing unicodedata.
    repl = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüçñ", "aaaaaeeeeiiiiooooouuuucn")
    return "".join(ch for ch in text.translate(repl) if ch.isalnum())[:52]


def _cover_article_artist_hint(text: str, article: Dict[str, Any]) -> str:
    explicit = article.get("artist_name") or article.get("related_artist_name") or ""
    if explicit:
        return str(explicit).strip()
    clean = re.sub(r"^(Weekly Recap|Rising Watch|Streaming Surge|Chart Battle|Hot 100)\s*[—:-]\s*", "", text, flags=re.I).strip()
    m = re.match(r"^([A-ZÀ-Ý][\wÀ-ÿ'’.-]+(?:\s+[A-ZÀ-Ý][\wÀ-ÿ'’.-]+){0,2})\b", clean)
    return (m.group(1) if m else "").strip()


def _cover_article_line(article: Dict[str, Any]) -> Optional[str]:
    """Return a real-story-based but polished cover callout.

    The cover should not copy raw article titles such as "Weekly Recap —
    Semana 1" or "X — a escolha da redação". It should translate current
    Billbowl stories into short magazine cover lines.
    """
    if not article or article.get("category") == "cover_story" or article.get("is_cover_story"):
        return None
    raw = (
        article.get("side_title") or
        article.get("title") or
        article.get("sub_headline") or
        article.get("dek") or
        article.get("subtitle") or
        ""
    )
    text = " ".join(str(raw).replace("\n", " ").split()).strip()
    if not text:
        return None
    category = str(article.get("category") or article.get("type") or "").lower()
    for prefix in ("Cover Story:", "Billbowl:", "ANÁLISE DE DADOS:"):
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip(" —:-")
    text = re.sub(r"\bBillbowl\b", "", text, flags=re.I)
    text = " ".join(text.split()).strip()
    if not text or text.lower() in ("player", "artista"):
        return None
    if re.search(r"escolha da redação|escolha editorial|cover issue", text, flags=re.I):
        return None

    artist = _cover_article_artist_hint(text, article)
    first = (str(artist).split()[0].strip().upper() if artist else "")
    if re.search(r"weekly recap", text, flags=re.I) or re.search(r"weekly[_\s-]?recap", category, flags=re.I):
        return "A semana nas charts"
    if re.search(r"rising watch", text, flags=re.I) or re.search(r"rising[_\s-]?watch", category, flags=re.I):
        return f"Rising Watch: {first}" if first else "Rising Watch"
    if re.search(r"streaming surge", text, flags=re.I) or re.search(r"streaming[_\s-]?surge|playlist", category, flags=re.I):
        return f"Streaming Surge: {first}" if first else "Streaming Surge"
    if re.search(r"chart battle", text, flags=re.I) or re.search(r"chart[_\s-]?battle", category, flags=re.I):
        return "Chart Battle"
    if re.search(r"hot\s*100|#\s*1|n[ºo]?\s*1|topo da hot", text, flags=re.I):
        return "Do topo da Hot 100"
    if re.search(r"billbowl\s*200|album|álbum|\bep\b", text, flags=re.I):
        return "Billbowl 200 em foco"

    return text[:48].rstrip(" ,;:-")


def _attach_real_cover_lines(
    active_cover_story: Optional[Dict[str, Any]],
    articles: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Surface real current Billbowl news as polished, non-repetitive cover callouts."""
    if not active_cover_story:
        return active_cover_story
    lines: List[str] = []
    seen: set = set()
    seen_artists: set = set()
    for article in articles or []:
        line = _cover_article_line(article)
        if not line:
            continue
        artist_key = _cover_compact_key(_cover_article_artist_hint(str(article.get("title") or line), article))
        if artist_key and artist_key in seen_artists:
            continue
        norm = _cover_compact_key(line)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        if artist_key:
            seen_artists.add(artist_key)
        lines.append(line)
        if len(lines) >= 3:
            break
    out = dict(active_cover_story)
    mc = dict(out.get("magazine_cover") or {})
    fallback = list(mc.get("cover_lines") or [])
    merged: List[str] = []
    for line in lines + fallback + ["A semana nas charts", "Streaming Surge", "O futuro do pop"]:
        if not line:
            continue
        if re.search(r"escolha da redação|escolha editorial|cover issue", str(line), flags=re.I):
            continue
        key = _cover_compact_key(line)
        if key and key not in seen:
            seen.add(key)
            merged.append(str(line))
        elif line in lines:
            merged.append(str(line))
    mc["cover_lines"] = merged[:3]
    out["magazine_cover"] = mc
    return out


async def fetch_home(db, artist_id: str) -> Dict[str, Any]:
    week = await _current_week(db, artist_id)
    month_index = _month_index(week)
    cycle_index = _cycle_index(week)
    week_in_cycle = _week_in_cycle(week)
    cover_active = _is_cover_active_week(week)
    active_from, active_until = _cover_active_range(week)

    async def _chart_top(chart_id: str, limit: int) -> List[Dict[str, Any]]:
        return await db.billbowl_chart_entries.find(
            {"artist_id": artist_id, "chart_id": chart_id, "week": week},
            {"_id": 0},
        ).sort("rank", 1).limit(limit).to_list(limit)

    async def _active_cover() -> Optional[Dict[str, Any]]:
        if not cover_active:
            return None
        return await db.billbowl_articles.find_one(
            {
                "artist_id": artist_id,
                "category": "cover_story",
                "cover_cycle": cycle_index,
            },
            {"_id": 0},
        )

    # Home previously issued its article, cover, chart and invite reads one by
    # one. They all depend only on the resolved week/cycle, so execute them as
    # one bounded batch. This removes the slow-endpoint warning at the source
    # while preserving the exact payload contract and deterministic ordering.
    (
        week_articles,
        active_cover_story,
        hot_top,
        album_top,
        artist_top,
        rising,
        raw_cover_invite,
    ) = await asyncio.gather(
        db.billbowl_articles.find(
            {"artist_id": artist_id, "week": week}, {"_id": 0}
        ).sort("created_at", -1).to_list(20),
        _active_cover(),
        _chart_top("hot100", 3),
        _chart_top("billbowl200", 3),
        _chart_top("artist100", 3),
        _chart_top("rising_watch", 6),
        db.billbowl_cover_invites.find_one(
            {"artist_id": artist_id, "cover_cycle": cycle_index}, {"_id": 0}
        ),
    )

    if active_cover_story:
        mc_for_name = active_cover_story.get("magazine_cover") or {}
        if active_cover_story.get("is_player_cover") or mc_for_name.get("is_player_cover"):
            player_doc = await db.artists.find_one({"id": artist_id}, {"_id": 0})
            active_cover_story = _cover_story_with_player_display_name(active_cover_story, player_doc)

    # The Home articles feed never renders the active cover as a normal card.
    if active_cover_story:
        cover_id = active_cover_story.get("id")
        articles = [a for a in week_articles if a.get("id") != cover_id]
        active_cover_story = _attach_real_cover_lines(active_cover_story, articles)
    else:
        articles = [a for a in week_articles if a.get("category") != "cover_story"]

    highlights: Dict[str, List[Dict[str, Any]]] = {
        "hot100": hot_top,
        "billbowl200": album_top,
        "artist100": artist_top,
    }

    radar_headlines = _build_radar_headlines(
        week=week,
        articles=articles,
        active_cover_story=active_cover_story,
        highlights=highlights,
        rising=rising,
    )
    cover_invite = _invite_public(raw_cover_invite)

    return {
        "week": week,
        "cover_month": month_index,
        "cover_cycle": cycle_index,
        "week_in_cycle": week_in_cycle,
        "cover_active": cover_active,
        "cover_active_from_week": active_from,
        "cover_active_until_week": active_until,
        "articles": articles,
        "active_cover_story": active_cover_story,
        "cover_invite": cover_invite,
        "highlights": highlights,
        "rising_watch": rising,
        "radar_headlines": radar_headlines,
        "radar_model": "2.6-live-on-the-radar-v1",
        "radar_cycle_key": f"{week}:" + "|".join(radar_headlines[:3]),
        "billbowl_agent_version": billbowl_agent.BILLBOWL_AGENT_VERSION,
        "charts_meta": [CHART_META[c] for c in CHART_IDS],
    }


def _build_radar_headlines(
    *,
    week: int,
    articles: List[Dict[str, Any]],
    active_cover_story: Optional[Dict[str, Any]],
    highlights: Dict[str, List[Dict[str, Any]]],
    rising: List[Dict[str, Any]],
) -> List[str]:
    """Build 6–8 short editorial headlines for the ON THE RADAR ticker.

    Each headline is a full, readable sentence (roughly 40–95 chars) —
    no truncation with ellipsis. Priority:
      1) active_cover_story
      2) #1 Hot 100
      3) #1 Billbowl 200
      4) #1 Artist 100
      5) Rising Watch top
      6) top articles this week (translated into short callouts)
    """
    raw: List[str] = []
    target_min = 6
    target_max = 8

    def _short_artist(name: Optional[str]) -> str:
        return (name or "—").strip()

    def _short_title(t: Optional[str]) -> str:
        return (t or "").strip()

    def _clip_sentence(text: str, max_len: int = 95) -> Optional[str]:
        text = (text or "").replace("\n", " ").strip()
        if not text:
            return None
        # If short enough, keep as-is.
        if len(text) <= max_len:
            return text
        # Otherwise, cut at last full word before max_len — no mid-word cuts,
        # no ellipsis. If we cannot produce a clean cut, drop the headline.
        cut = text[:max_len]
        space = cut.rfind(" ")
        if space > 40:
            return cut[:space].rstrip(",;:—-")
        return None

    # 1) Active Cover Story
    if active_cover_story:
        ca = _short_artist(active_cover_story.get("related_artist_name")
                          or (active_cover_story.get("magazine_cover") or {}).get("artist_name"))
        if ca:
            raw.append(f"{ca} assina a nova Cover Story da Billbowl")

    # 2) #1 Hot 100
    hot_top = (highlights.get("hot100") or [None])[0]
    if hot_top:
        artist = _short_artist(hot_top.get("artist_name"))
        title = _short_title(hot_top.get("title"))
        movement = hot_top.get("movement")
        weeks_on = int(hot_top.get("weeks_on_chart") or 0)
        if title:
            if movement == "new":
                raw.append(f"{artist} estreia em #1 com ‘{title}’")
            elif weeks_on >= 2 and movement in (None, "flat", "same", "up"):
                raw.append(f"‘{title}’ segue em #1 na Hot 100")
            else:
                raw.append(f"‘{title}’ de {artist} lidera a Hot 100")
        else:
            raw.append(f"{artist} lidera a Billbowl Hot 100")

    # 3) #1 Billbowl 200
    alb_top = (highlights.get("billbowl200") or [None])[0]
    if alb_top:
        artist = _short_artist(alb_top.get("artist_name"))
        title = _short_title(alb_top.get("title"))
        if title:
            raw.append(f"‘{title}’ domina o Billbowl 200")
        else:
            raw.append(f"{artist} lidera o Billbowl 200")

    # 4) #1 Artist 100
    art_top = (highlights.get("artist100") or [None])[0]
    if art_top:
        artist = _short_artist(art_top.get("artist_name"))
        weeks_on = int(art_top.get("weeks_on_chart") or 0)
        if weeks_on >= 2:
            raw.append(f"{artist} lidera o Artist 100 pela {weeks_on}ª semana")
        else:
            raw.append(f"{artist} lidera o Artist 100 nesta semana")

    # 5) Rising Watch top
    if rising:
        rw = rising[0]
        artist = _short_artist(rw.get("artist_name"))
        if artist and artist != "—":
            raw.append(f"Rising Watch destaca {artist} nesta semana")

    # 6) Editorial articles → short callouts
    seen_norm = {r.lower().strip() for r in raw}

    def _article_to_headline(a: Dict[str, Any]) -> Optional[str]:
        cat = (a.get("category") or "").lower()
        artist = _short_artist(a.get("related_artist_name"))
        raw_title = a.get("title") or ""
        # Extract the release title after the colon "Category: 'Title' ..."
        # to build a shorter, cleaner ticker sentence.
        if cat == "new_number_one":
            m = artist and artist != "—"
            title = _short_title(_extract_quoted(raw_title))
            if m and title:
                return f"{artist} chega ao #1 da Hot 100 com ‘{title}’"
            if m:
                return f"{artist} chega ao #1 da Hot 100"
        elif cat == "hot_shot_debut":
            title = _short_title(_extract_quoted(raw_title))
            if artist and title:
                return f"{artist} estreia forte na Hot 100 com ‘{title}’"
        elif cat == "album_of_the_week":
            title = _short_title(_extract_quoted(raw_title))
            if title:
                return f"‘{title}’ é o álbum da semana na Billbowl"
        elif cat == "artist_on_the_rise":
            if artist and artist != "—":
                return f"{artist} é o artista da semana na Billbowl"
        elif cat == "chart_battle":
            return "Chart Battle acompanha a disputa pelo topo da Hot 100"
        elif cat == "biggest_gainer":
            if artist and artist != "—":
                return f"{artist} é o Biggest Gainer da semana"
        elif cat == "biggest_drop":
            if artist and artist != "—":
                return f"{artist} enfrenta a maior queda da semana"
        elif cat == "streaming_surge":
            if artist and artist != "—":
                return f"Streaming Surge acompanha {artist} nesta semana"
        elif cat == "breakout_moment":
            if artist and artist != "—":
                return f"{artist} entra no radar Billbowl da semana"
        elif cat == "rising_watch_feature":
            if artist and artist != "—":
                return f"Rising Watch acompanha {artist} nesta semana"
        elif cat == "catalog_resurgence":
            title = _short_title(_extract_quoted(raw_title))
            if title:
                return f"‘{title}’ volta a subir na Hot 100"
        elif cat == "milestone_alert":
            if artist and artist != "—":
                return f"Milestone: {artist} soma semanas na Hot 100"
        elif cat == "momentum_report":
            return f"Momentum Report acompanha a semana {week}"
        elif cat == "comeback_watch":
            if artist and artist != "—":
                return f"Comeback Watch acompanha {artist} nesta semana"
        elif cat == "weekly_recap":
            return f"Weekly Recap fecha a semana {week} na Billbowl"
        elif cat.startswith("player_spotlight"):
            if artist and artist != "—":
                return f"{artist} vira destaque na Billbowl"
        return None

    for a in articles:
        if len(raw) >= target_max:
            break
        h = _article_to_headline(a)
        if not h:
            continue
        clipped = _clip_sentence(h)
        if not clipped:
            continue
        norm = clipped.lower().strip()
        if norm in seen_norm:
            continue
        seen_norm.add(norm)
        raw.append(clipped)

    # Fallback if we came up empty (very fresh save with no data).
    if not raw:
        raw.append(f"Billbowl — edição da semana {week}")

    # Final dedup + clip + cap to target_max.
    out: List[str] = []
    seen: set[str] = set()
    for r in raw:
        clipped = _clip_sentence(r)
        if not clipped:
            continue
        norm = clipped.lower().strip()
        if norm in seen:
            continue
        seen.add(norm)
        out.append(clipped)
        if len(out) >= target_max:
            break
    # Try to guarantee target_min by filling with generic beats built from data.
    if len(out) < target_min:
        beats = [
            f"Weekly Recap da semana {week} disponível na Billbowl",
            "Charts da Billbowl atualizadas nesta semana",
            "Rising Watch acompanha os próximos nomes do momento",
        ]
        for b in beats:
            if len(out) >= target_min:
                break
            norm = b.lower().strip()
            if norm not in seen:
                seen.add(norm)
                out.append(b)
    return out


def _extract_quoted(text: str) -> str:
    """Pull the title inside single/curly quotes from an article title like
    'Novo #1: '\u2018Crown\u2019 domina a Hot 100'. Falls back to '' if not found."""
    if not text:
        return ""
    # Curly quotes first
    for open_q, close_q in (("\u2018", "\u2019"), ("\u201c", "\u201d"), ("'", "'"), ('"', '"')):
        i = text.find(open_q)
        if i < 0:
            continue
        j = text.find(close_q, i + 1)
        if j > i:
            return text[i + 1:j]
    return ""


async def fetch_articles(db, artist_id: str, limit: int = 30) -> Dict[str, Any]:
    articles = await db.billbowl_articles.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort([("week", -1), ("created_at", -1)]).to_list(limit)
    return {"articles": articles}


async def fetch_article_detail(db, artist_id: str, article_id: str) -> Optional[Dict[str, Any]]:
    a = await db.billbowl_articles.find_one(
        {"artist_id": artist_id, "id": article_id}, {"_id": 0}
    )
    return a
