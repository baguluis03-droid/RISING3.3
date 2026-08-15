"""Active-world title registry and migration helpers.

The 230 main NPCs, Streamify shelves and Billbowl snapshots share one title
namespace per save.  This module prevents active exact/family duplicates and
performs a one-time migration of NPC-generated titles from legacy generators.
Player-entered release/song titles are read as protected reservations and are
never changed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional

import title_bank_v2_3c as title_bank
from system_agents import title_agent

TITLE_REGISTRY_VERSION = title_agent.TITLE_SYSTEM_VERSION
DEFAULT_LOOKBACK_WEEKS = 52


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _title(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def title_audit(values: Iterable[Any]) -> Dict[str, Any]:
    rows = [_title(v) for v in values if _title(v)]
    exact: Dict[str, List[str]] = {}
    families: Dict[str, List[str]] = {}
    for value in rows:
        exact.setdefault(value.casefold(), []).append(value)
        family = title_agent.title_family_key(value)
        if family:
            families.setdefault(family, []).append(value)
    exact_dupes = {k: v for k, v in exact.items() if len(v) > 1}
    family_dupes = {k: v for k, v in families.items() if len(v) > 1}
    modifiers = [v for v in rows if title_agent.has_version_marker(v)]
    return {
        "title_count": len(rows),
        "unique_exact_count": len(exact),
        "unique_family_count": len(families),
        "exact_duplicate_groups": exact_dupes,
        "family_duplicate_groups": family_dupes,
        "exact_duplicate_count": sum(len(v) - 1 for v in exact_dupes.values()),
        "family_duplicate_count": sum(len(v) - 1 for v in family_dupes.values()),
        "version_marker_count": len(modifiers),
        "version_marker_rate": round(len(modifiers) / max(1, len(rows)), 4),
    }


async def _current_week(db: Any, artist_id: str) -> int:
    try:
        state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "week": 1})
        return max(1, int((state or {}).get("week") or 1))
    except Exception:
        return 1


async def collect_recent_titles(
    db: Any,
    artist_id: str,
    *,
    current_week: Optional[int] = None,
    lookback_weeks: int = DEFAULT_LOOKBACK_WEEKS,
    include_player: bool = True,
    include_charts: bool = True,
) -> List[str]:
    """Collect protected active titles for one save/world.

    This is deliberately bounded.  Old catalog names may eventually be reused,
    but titles visible in current shelves, playlists and chart windows may not.
    """
    week = int(current_week or await _current_week(db, artist_id))
    floor = max(0, week - max(8, int(lookback_weeks or DEFAULT_LOOKBACK_WEEKS)))
    out: List[str] = []

    try:
        rows = await db.npc_releases.find(
            {"artist_id": artist_id, "release_week": {"$gte": floor}},
            {"_id": 0, "title": 1},
        ).sort("release_week", -1).limit(2500).to_list(2500)
        for row in rows:
            if row.get("title"):
                out.append(row["title"])
    except Exception:
        pass

    if include_player:
        try:
            rows = await db.releases.find(
                {"artist_id": artist_id, "status": "released"},
                {"_id": 0, "title": 1},
            ).sort("release_week", -1).limit(500).to_list(500)
            for row in rows:
                if row.get("title"):
                    out.append(row["title"])
        except Exception:
            pass

    if include_charts:
        try:
            rows = await db.billbowl_chart_entries.find(
                {"artist_id": artist_id, "week": {"$gte": max(0, week - 2)}},
                {"_id": 0, "title": 1},
            ).limit(600).to_list(600)
            out.extend(row.get("title") for row in rows if row.get("title"))
        except Exception:
            pass

    # Stable order + exact de-duplication. Family handling happens in the agent.
    seen: set[str] = set()
    clean: List[str] = []
    for value in out:
        title = _title(value)
        key = title.casefold()
        if not title or key in seen:
            continue
        seen.add(key)
        clean.append(title)
    return clean


async def _safe_update_many(collection: Any, query: Dict[str, Any], update: Dict[str, Any]) -> int:
    try:
        result = await collection.update_many(query, update)
        return int(getattr(result, "modified_count", 0) or 0)
    except Exception:
        return 0


async def migrate_npc_release_titles(
    db: Any,
    artist_id: str,
    *,
    current_week: Optional[int] = None,
    max_releases: int = 3000,
) -> Dict[str, Any]:
    """Migrate legacy NPC-generated release/track titles in place.

    The migration is idempotent through ``title_system_version``.  It protects
    every player-authored title, rebuilds NPC tracklists from the coherent song
    bank, and refreshes active chart title copies by release id.
    """
    week = int(current_week or await _current_week(db, artist_id))
    try:
        total_count = int(await db.npc_releases.count_documents({"artist_id": artist_id}))
        pending_count = int(await db.npc_releases.count_documents({
            "artist_id": artist_id,
            "title_system_version": {"$ne": TITLE_REGISTRY_VERSION},
        }))
        if total_count and pending_count == 0:
            return {
                "version": TITLE_REGISTRY_VERSION,
                "migrated": 0,
                "renamed": 0,
                "skipped": total_count,
                "total": total_count,
                "already_current": True,
            }
    except Exception:
        total_count = 0

    try:
        rows = await db.npc_releases.find(
            {"artist_id": artist_id}, {"_id": 0}
        ).sort("release_week", -1).limit(max_releases).to_list(max_releases)
    except Exception as exc:
        return {"version": TITLE_REGISTRY_VERSION, "migrated": 0, "skipped": 0, "error": str(exc)}

    if not rows:
        return {"version": TITLE_REGISTRY_VERSION, "migrated": 0, "skipped": 0, "total": 0}

    protected: List[str] = []
    try:
        player_rows = await db.releases.find(
            {"artist_id": artist_id}, {"_id": 0, "title": 1, "tracks.title": 1}
        ).limit(800).to_list(800)
        for row in player_rows:
            if row.get("title"):
                protected.append(row["title"])
            protected.extend(
                track.get("title") for track in (row.get("tracks") or [])
                if isinstance(track, Mapping) and track.get("title")
            )
    except Exception:
        pass

    # Keep already-migrated newest rows as reservations. If an old duplicate is
    # encountered later, it receives a new title rather than displacing the
    # current visible release.
    reservations = list(protected)
    family_seen = {title_agent.title_family_key(t) for t in reservations if title_agent.title_family_key(t)}
    exact_seen = {_title(t).casefold() for t in reservations if _title(t)}
    migration_candidates: List[Dict[str, Any]] = []
    skipped = 0
    for row in rows:
        title = _title(row.get("title"))
        family = title_agent.title_family_key(title)
        latest = row.get("title_system_version") == TITLE_REGISTRY_VERSION
        collision = bool(title and (title.casefold() in exact_seen or (family and family in family_seen)))
        if latest and not collision:
            reservations.append(title)
            exact_seen.add(title.casefold())
            if family:
                family_seen.add(family)
            skipped += 1
        else:
            migration_candidates.append(row)

    npc_ids = {row.get("npc_id") for row in rows if row.get("npc_id")}
    npc_map: Dict[str, Dict[str, Any]] = {}
    if npc_ids:
        try:
            npc_rows = await db.npc_artists.find(
                {"artist_id": artist_id, "id": {"$in": list(npc_ids)}}, {"_id": 0}
            ).to_list(len(npc_ids) + 5)
            npc_map = {str(row.get("id")): row for row in npc_rows if row.get("id")}
        except Exception:
            npc_map = {}

    migrated = 0
    renamed = 0
    chart_refs_updated = 0
    event_refs_updated = 0
    samples: List[Dict[str, str]] = []

    try:
        import npc_tracklist_v1
    except Exception:
        npc_tracklist_v1 = None  # type: ignore

    for row in migration_candidates:
        release_id = str(row.get("id") or "")
        old_title = _title(row.get("title")) or "Untitled"
        rtype = str(row.get("release_type") or "single").strip().lower()
        npc = npc_map.get(str(row.get("npc_id") or ""), {})
        decision = title_agent.choose_title(
            release_type=rtype,
            title_kind="release" if rtype in {"album", "ep"} else "song",
            recent_titles=reservations,
            artist=npc or {"id": row.get("npc_id"), "name": row.get("npc_name")},
            release_context={
                "id": release_id,
                "release_id": release_id,
                "allow_version_title": False,
                "migration": True,
            },
            current_week=int(row.get("release_week") or week),
            deterministic_seed=f"2.3D-migrate|{artist_id}|{release_id}|{rtype}",
        )
        payload = decision.get("payload") or {}
        new_title = _title(payload.get("title")) or old_title

        tracks = row.get("tracks") or []
        if npc_tracklist_v1 is not None:
            try:
                tracks = npc_tracklist_v1.build_tracklist(
                    release_id=release_id,
                    release_type=rtype,
                    release_title=new_title,
                    genre=row.get("genre") or npc.get("main_genre") or "Pop",
                    total_streams=int(row.get("total_streams") or row.get("weekly_streams") or 0),
                )
            except Exception:
                tracks = row.get("tracks") or []
        elif rtype == "single" and tracks:
            tracks = [dict(track, title=new_title) if isinstance(track, Mapping) else track for track in tracks]

        update_doc = {
            "title": new_title,
            "tracks": tracks,
            "title_family": payload.get("title_family") or title_agent.title_family_key(new_title),
            "title_agent_version": title_agent.TITLE_AGENT_VERSION,
            "title_bank_version": title_bank.TITLE_BANK_VERSION,
            "title_system_version": TITLE_REGISTRY_VERSION,
            "title_generated": True,
            "title_migrated_at": _now_iso(),
        }
        if old_title != new_title:
            update_doc["title_migrated_from"] = old_title
        try:
            result = await db.npc_releases.update_one({"artist_id": artist_id, "id": release_id}, {"$set": update_doc})
            changed = int(getattr(result, "modified_count", 0) or 0)
        except Exception:
            changed = 0
        if not changed:
            continue

        migrated += 1
        if old_title != new_title:
            renamed += 1
            if len(samples) < 12:
                samples.append({"from": old_title, "to": new_title})

        reservations.append(new_title)
        exact_seen.add(new_title.casefold())
        family = title_agent.title_family_key(new_title)
        if family:
            family_seen.add(family)

        # Refresh active/current snapshots that copy release titles. Historical
        # editorial prose is intentionally not rewritten.
        chart_query = {
            "artist_id": artist_id,
            "$or": [
                {"release_id": release_id},
                {"entity_id": release_id},
            ],
        }
        chart_refs_updated += await _safe_update_many(db.billbowl_chart_entries, chart_query, {"$set": {"title": new_title}})
        chart_refs_updated += await _safe_update_many(db.chart_entries, chart_query, {"$set": {"title": new_title}})
        event_refs_updated += await _safe_update_many(
            db.event_logs,
            {"artist_id": artist_id, "npc_id": row.get("npc_id"), "title": old_title},
            {"$set": {"title": new_title}},
        )

    final_titles = list(protected)
    try:
        fresh_rows = await db.npc_releases.find(
            {"artist_id": artist_id}, {"_id": 0, "title": 1}
        ).limit(max_releases).to_list(max_releases)
        final_titles.extend(row.get("title") for row in fresh_rows if row.get("title"))
    except Exception:
        pass

    return {
        "version": TITLE_REGISTRY_VERSION,
        "total": len(rows),
        "migrated": migrated,
        "renamed": renamed,
        "skipped": skipped,
        "chart_refs_updated": chart_refs_updated,
        "event_refs_updated": event_refs_updated,
        "samples": samples,
        "audit": title_audit(final_titles),
    }
