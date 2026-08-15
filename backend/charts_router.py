"""Compatibility bridge for the old `/api/charts` surface.

Billbowl V2 is the canonical chart system. Some older frontend/world flows
still read the `chart_entries` collection through `/api/charts/{artist_id}`.
This module now mirrors Billbowl entries into that legacy collection instead
of running a competing chart calculation when a Billbowl snapshot exists.

Keep this file as a compatibility layer until every consumer has migrated to
Billbowl endpoints. Do not add new public charts here.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional
import random
import uuid

from collab_utils import release_display_title, track_display_title

from fastapi import APIRouter

_db = None
_get_artist: Optional[Callable[..., Any]] = None
_strip_id: Optional[Callable[[Any], Any]] = None

# Public compatibility names kept for older screens. These map one-to-one to
# Billbowl V2 canonical chart ids and should be the only charts shown to the
# player outside the Billbowl app while migration is in progress.
CHARTS = [
    "Global Hot 100",
    "Global Albums 200",
    "Artist 100",
]

BILLBOWL_TO_LEGACY_CHART = {
    "hot100": "Global Hot 100",
    "billbowl200": "Global Albums 200",
    "artist100": "Artist 100",
}
LEGACY_TO_BILLBOWL_CHART = {v: k for k, v in BILLBOWL_TO_LEGACY_CHART.items()}

RETIRED_PUBLIC_CHARTS = {
    "US Hot 100",
    "UK Top 100",
    "Brazil Top 100",
    "Latin Top 100",
    "Europe Top 100",
    "Streaming Songs",
    "Radio Songs",
    "Viral Songs",
}

# Only used if Billbowl is unavailable. These are not shown as official tabs.
FALLBACK_LEGACY_CHARTS = [
    "Global Hot 100",
    "Global Albums 200",
    "US Hot 100",
    "UK Top 100",
    "Brazil Top 100",
    "Latin Top 100",
    "Europe Top 100",
    "Streaming Songs",
    "Radio Songs",
    "Viral Songs",
    "Artist 100",
]

router = APIRouter(prefix="/api", tags=["charts"])


def bind_context(db, *, get_artist_func: Callable[..., Any], strip_id_func: Callable[[Any], Any]) -> None:
    """Bind database and shared helpers. Called once from server.py."""
    global _db, _get_artist, _strip_id
    _db = db
    _get_artist = get_artist_func
    _strip_id = strip_id_func


def _require_bound() -> None:
    if _db is None or _get_artist is None or _strip_id is None:
        raise RuntimeError("charts_router context is not bound")


def _legacy_id_from_billbowl(entry: Dict[str, Any], legacy_chart: str) -> str:
    base = entry.get("id") or entry.get("entity_id") or f"{entry.get('chart_id')}:{entry.get('rank')}"
    return f"bbv2:{legacy_chart}:{base}"


def _billbowl_entry_to_legacy(entry: Dict[str, Any], legacy_chart: str) -> Dict[str, Any]:
    """Convert one canonical Billbowl row into the old chart row shape."""
    position = int(entry.get("rank") or entry.get("position") or 0)
    points = entry.get("points")
    return {
        "id": _legacy_id_from_billbowl(entry, legacy_chart),
        "artist_id": entry.get("artist_id"),
        "chart": legacy_chart,
        "week": int(entry.get("week") or 0),
        "position": position,
        "title": entry.get("title") or entry.get("artist_name") or "Untitled",
        "artist_name": entry.get("artist_name") or "Artist",
        "is_player": bool(entry.get("is_player")),
        "points": int(float(points or entry.get("chart_influence") or 0)),
        "release_id": entry.get("release_id"),
        "npc_id": entry.get("npc_id"),
        "release_type": entry.get("release_type"),
        "movement": entry.get("movement"),
        "delta": entry.get("delta"),
        "peak_position": entry.get("peak_position"),
        "weeks_on_chart": entry.get("weeks_on_chart"),
        "cover_b64": entry.get("cover_b64"),
        "cover_image_url": entry.get("cover_image_url"),
        "cover_asset": entry.get("cover_asset"),
        "cover_template": entry.get("cover_template"),
        "cover_color": entry.get("cover_color"),
        "source": "billbowl_v2_bridge",
        "source_chart_id": entry.get("chart_id"),
        "chart_formula_version": entry.get("chart_formula_version"),
        "chart_components": entry.get("chart_components") or {},
        "chart_units": entry.get("chart_units"),
        "primary_market": entry.get("primary_market"),
        "top_markets": entry.get("top_markets") or [],
        "active_markets": entry.get("active_markets") or 0,
        "global_weekly_streams": entry.get("global_weekly_streams"),
        "canonical_chart": True,
    }


async def _fetch_billbowl_compat_entries(artist_id: str, week: Optional[int] = None, chart: Optional[str] = None) -> Dict[str, Any]:
    """Read canonical Billbowl rows and expose them in legacy `/api/charts` shape."""
    _require_bound()
    if chart and chart in RETIRED_PUBLIC_CHARTS:
        return {
            "week": int(week or 0),
            "entries": [],
            "chart_source": "billbowl_v2",
            "legacy_status": "retired",
            "detail": "This legacy chart was retired from the public UI. Billbowl is the canonical chart source.",
        }
    chart_ids: List[str]
    if chart:
        cid = LEGACY_TO_BILLBOWL_CHART.get(chart)
        if not cid:
            return {"week": int(week or 0), "entries": [], "chart_source": "billbowl_v2", "legacy_status": "unknown_chart"}
        chart_ids = [cid]
    else:
        chart_ids = list(BILLBOWL_TO_LEGACY_CHART.keys())

    q: Dict[str, Any] = {"artist_id": artist_id, "chart_id": {"$in": chart_ids}}
    if week is not None:
        q["week"] = int(week)
    latest = await _db.billbowl_chart_entries.find(q, {"_id": 0}).sort("week", -1).limit(1).to_list(1)
    if not latest:
        return {"week": int(week or 0), "entries": [], "chart_source": "billbowl_v2", "legacy_status": "empty"}
    resolved_week = int(latest[0].get("week") or week or 0)
    q["week"] = resolved_week
    rows = await _db.billbowl_chart_entries.find(q, {"_id": 0}).sort([("chart_id", 1), ("rank", 1)]).to_list(2000)
    mapped: List[Dict[str, Any]] = []
    for row in rows:
        legacy_name = BILLBOWL_TO_LEGACY_CHART.get(row.get("chart_id"))
        if not legacy_name:
            continue
        mapped.append(_billbowl_entry_to_legacy(row, legacy_name))
    if chart:
        mapped = [e for e in mapped if e.get("chart") == chart]
    mapped.sort(key=lambda e: (CHARTS.index(e["chart"]) if e.get("chart") in CHARTS else 999, int(e.get("position") or 0)))
    return {
        "week": resolved_week,
        "entries": [_strip_id(e) for e in mapped],
        "chart_source": "billbowl_v2",
        "legacy_status": "bridged",
    }


async def sync_legacy_chart_entries_from_billbowl(artist_id: str, week: int) -> Dict[str, Any]:
    """Mirror canonical Billbowl V2 rows into `chart_entries` for old readers."""
    payload = await _fetch_billbowl_compat_entries(artist_id, int(week))
    entries = payload.get("entries") or []
    if not entries:
        return {"synced": 0, "week": int(week), "source": "billbowl_v2", "status": payload.get("legacy_status") or "empty"}
    # Clear the whole current-week legacy surface so old random chart rows do
    # not sit beside canonical Billbowl rows.
    await _db.chart_entries.delete_many({"artist_id": artist_id, "week": int(week)})
    await _db.chart_entries.insert_many([dict(e) for e in entries])
    return {"synced": len(entries), "week": int(week), "source": "billbowl_v2", "status": "bridged"}


async def update_charts(artist_id: str, week: int):
    """Compatibility updater used by advance-week and older tests.\n\n    Prefer Billbowl V2 rows. Fall back to the old calculation only if a\n    Billbowl snapshot does not exist yet, so the app remains usable during\n    dev/setup failures without exposing two competing official systems.\n    """
    sync = await sync_legacy_chart_entries_from_billbowl(artist_id, int(week))
    if int(sync.get("synced") or 0) > 0:
        return sync
    fallback = await _rebuild_legacy_chart_entries_fallback(artist_id, int(week))
    return {"synced": 0, "fallback": True, "source": "legacy_fallback", "result": fallback}


async def _rebuild_legacy_chart_entries_fallback(artist_id: str, week: int):
    """Last-resort old chart rebuild used only when Billbowl is unavailable.

    This keeps old saves/dev flows alive, but it is no longer the canonical
    chart source. Normal advance-week runs generate Billbowl first, then mirror
    those entries into `chart_entries` for compatibility.
    """
    _require_bound()

    # Build pool: artist releases + npc releases
    p_releases = await _db.releases.find(
        {"artist_id": artist_id, "status": "released"}, {"_id": 0}
    ).to_list(500)
    npc_releases = await _db.npc_releases.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).to_list(500)
    artist_doc = await _get_artist(artist_id)

    # Clear current chart entries for this week
    await _db.chart_entries.delete_many({"artist_id": artist_id, "week": week})

    entries_by_chart: Dict[str, List[Dict[str, Any]]] = {c: [] for c in FALLBACK_LEGACY_CHARTS}
    # Songs charts: singles and individual tracks only. Album/EP projects do
    # not enter song charts as projects; their tracks can chart.
    songs_pool: List[Dict[str, Any]] = []
    for r in p_releases:
        tracks = r.get("tracks", []) or []
        per_score = int(r.get("weekly_streams", 0) / max(1, len(tracks) or 1))
        for t in tracks:
            songs_pool.append({"title": track_display_title(t), "artist": "you", "score": per_score})
    try:
        import npc_tracklist_v1
    except Exception:  # pragma: no cover
        npc_tracklist_v1 = None
    for r in npc_releases:
        rtype = (r.get("release_type") or "single").lower()
        if rtype == "single":
            songs_pool.append({
                "title": release_display_title(r, player_name=(artist_doc or {}).get("stage_name")),
                "artist": r.get("npc_name"),
                "score": r.get("weekly_streams", 0),
            })
            continue
        if rtype not in ("ep", "album"):
            continue
        tracks = r.get("tracks") or []
        if not tracks and npc_tracklist_v1 is not None:
            try:
                tracks = await npc_tracklist_v1.ensure_npc_tracklist(_db, r)
            except Exception:
                tracks = []
        per_score = int(r.get("weekly_streams", 0) / max(1, len(tracks) or 1))
        for t in tracks:
            songs_pool.append({
                "title": track_display_title(t),
                "artist": r.get("npc_name"),
                "score": int(t.get("streams") or per_score or 0),
            })

    songs_pool.sort(key=lambda x: x["score"], reverse=True)
    for chart in [
        "Global Hot 100",
        "US Hot 100",
        "UK Top 100",
        "Brazil Top 100",
        "Latin Top 100",
        "Europe Top 100",
        "Streaming Songs",
        "Radio Songs",
        "Viral Songs",
    ]:
        random.shuffle(songs_pool)
        sorted_pool = sorted(
            songs_pool,
            key=lambda x: x["score"] * random.uniform(0.7, 1.3),
            reverse=True,
        )
        for i, s in enumerate(sorted_pool[:50]):
            entries_by_chart[chart].append(
                {
                    "id": str(uuid.uuid4()),
                    "artist_id": artist_id,
                    "chart": chart,
                    "week": week,
                    "position": i + 1,
                    "title": s["title"],
                    "artist_name": "Você" if s["artist"] == "you" else s["artist"],
                    "is_player": s["artist"] == "you",
                    "points": int(s["score"]),
                }
            )

    # Albums charts
    albums_pool = [r for r in p_releases if r.get("release_type") in ("album", "ep")]
    for r in npc_releases:
        if r.get("release_type") in ("album", "ep"):
            albums_pool.append(
                {
                    "title": r["title"],
                    "artist": r["npc_name"],
                    "weekly_streams": r.get("weekly_streams", 0),
                    "release_type": r["release_type"],
                }
            )
    albums_pool.sort(key=lambda x: x.get("weekly_streams", 0), reverse=True)
    for i, a in enumerate(albums_pool[:50]):
        entries_by_chart["Global Albums 200"].append(
            {
                "id": str(uuid.uuid4()),
                "artist_id": artist_id,
                "chart": "Global Albums 200",
                "week": week,
                "position": i + 1,
                "title": a["title"],
                "artist_name": "Você"
                if a.get("artist_id") == artist_id
                else a.get("artist", a.get("npc_name", "Artist")),
                "is_player": a.get("artist_id") == artist_id,
                "points": a.get("weekly_streams", 0),
            }
        )

    # Artist 100 — must consider ALL NPCs in the world (not just first 50).
    npcs = await _db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(500)
    artist_scores = [
        {
            "name": artist_doc["stage_name"],
            "score": artist_doc["fans"] + artist_doc["fame"] * 500,
            "is_player": True,
        }
    ]
    for n in npcs:
        artist_scores.append(
            {"name": n["name"], "score": n["fanbase"] * n["chart_power"] * 0.05, "is_player": False}
        )
    artist_scores.sort(key=lambda x: x["score"], reverse=True)
    for i, a in enumerate(artist_scores[:100]):
        entries_by_chart["Artist 100"].append(
            {
                "id": str(uuid.uuid4()),
                "artist_id": artist_id,
                "chart": "Artist 100",
                "week": week,
                "position": i + 1,
                "title": a["name"],
                "artist_name": a["name"],
                "is_player": a["is_player"],
                "points": int(a["score"]),
            }
        )

    all_entries: List[Dict[str, Any]] = []
    for arr in entries_by_chart.values():
        all_entries.extend(arr)
    if all_entries:
        await _db.chart_entries.insert_many([e.copy() for e in all_entries])


@router.get("/charts/{artist_id}")
async def get_charts(artist_id: str, chart: Optional[str] = None):
    _require_bound()
    # Billbowl V2 is the canonical chart source. Serve old callers from the
    # bridge shape first; only use persisted chart_entries as a fallback for
    # very old/dev saves that predate Billbowl snapshots.
    bridged = await _fetch_billbowl_compat_entries(artist_id, chart=chart)
    if bridged.get("entries") or bridged.get("legacy_status") in ("retired", "unknown_chart"):
        return bridged

    q = {"artist_id": artist_id}
    if chart:
        q["chart"] = chart
    latest = await _db.chart_entries.find(q, {"_id": 0}).sort("week", -1).limit(1).to_list(1)
    if not latest:
        return {"week": 0, "entries": [], "chart_source": "legacy_fallback", "legacy_status": "empty"}
    week = latest[0]["week"]
    q["week"] = week
    entries = await _db.chart_entries.find(q, {"_id": 0}).sort("position", 1).to_list(2000)
    return {
        "week": week,
        "entries": [_strip_id(e) for e in entries],
        "chart_source": "legacy_fallback",
        "legacy_status": "fallback",
    }
