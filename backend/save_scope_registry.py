"""Canonical registry and deletion helpers for save-scoped Mongo collections.

Sprint 3.0D5.2A removes duplicated reset lists from HTTP routes. Every
collection listed here stores documents owned by one player save through the
``artist_id`` field. Global bootstrap/template collections are intentionally
excluded.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

SAVE_SCOPED_COLLECTIONS: tuple[str, ...] = (
    "game_states",
    "songs",
    "releases",
    "release_history",
    "social_posts",
    "social_comments",
    "platform_stats",
    "chart_entries",
    "npc_artists",
    "npc_releases",
    "finance_transactions",
    "career_events",
    "marketing_campaigns",
    "messages",
    "notifications",  # legacy notification surface
    "news_articles",
    "event_logs",
    "weekly_reports",
    "npc_annual_plans",
    "career_messages",
    "feat_negotiations",
    "npc_feat_projects",
    "clips",
    "playlist_pitches",
    "press_opportunities",
    "space_posts",
    "space_notifications",
    "space_trends",
    "space_follows",
    "space_post_interactions",
    "space_reaction_memory",
    "game_notifications",
    "billbowl_chart_entries",
    "billbowl_chart_history",
    "billbowl_articles",
    "billbowl_cover_invites",
    "festival_editions",
    "festival_profiles",
    "festival_booking_calendars",
    "festival_edition_history",
    "festival_performance_executions",
)

# ``artists`` is save-owned too, but its key is ``id`` instead of ``artist_id``.
ARTIST_COLLECTION = "artists"
SAVE_SCOPE_REGISTRY_VERSION = "3.0D5.2A-save-scope-registry-v1"


def _normalize_artist_ids(artist_ids: Iterable[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for value in artist_ids:
        artist_id = str(value or "").strip()
        if artist_id and artist_id not in seen:
            seen.add(artist_id)
            out.append(artist_id)
    return out


async def delete_save_scoped_data(db: Any, artist_ids: Sequence[str]) -> Dict[str, Any]:
    """Delete one or more saves from every canonical save-scoped collection.

    The helper is deliberately shared by player reset and automated-test
    cleanup. It is retry-safe: repeating it only produces zero additional
    deletions. Global world-template collections are never touched.
    """
    aids = _normalize_artist_ids(artist_ids)
    if not aids:
        return {
            "artist_ids": [],
            "deleted_by_collection": {},
            "registry_version": SAVE_SCOPE_REGISTRY_VERSION,
        }

    artist_filter: Dict[str, Any]
    save_filter: Dict[str, Any]
    if len(aids) == 1:
        artist_filter = {"id": aids[0]}
        save_filter = {"artist_id": aids[0]}
    else:
        artist_filter = {"id": {"$in": aids}}
        save_filter = {"artist_id": {"$in": aids}}

    deleted_by_collection: Dict[str, int] = {}
    for collection_name in SAVE_SCOPED_COLLECTIONS:
        result = await db[collection_name].delete_many(save_filter)
        deleted_by_collection[collection_name] = int(getattr(result, "deleted_count", 0) or 0)

    result = await db[ARTIST_COLLECTION].delete_many(artist_filter)
    deleted_by_collection[ARTIST_COLLECTION] = int(getattr(result, "deleted_count", 0) or 0)
    return {
        "artist_ids": aids,
        "deleted_by_collection": deleted_by_collection,
        "registry_version": SAVE_SCOPE_REGISTRY_VERSION,
    }
