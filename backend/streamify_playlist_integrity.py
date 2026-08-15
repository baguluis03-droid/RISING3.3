"""Referential-integrity audit for public Streamify playlist rows.

The runtime playlist builder may only emit releases already read from the
save-scoped ``releases`` or ``npc_releases`` collections.  This module keeps
that boundary explicit and gives local QA a stable summary to assert.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List

import streamify_playlist_truth


PLAYLIST_CATALOG_INTEGRITY_VERSION = "3.0D1.7.1-canonical-playlist-catalog-v1"
CANONICAL_CATALOG_SOURCES = {"player_releases", "npc_releases"}


def audit_visible_tracks(
    tracks: Iterable[Dict[str, Any]],
    *,
    max_tracks: int = streamify_playlist_truth.EDITORIAL_PUBLIC_TRACK_LIMIT,
) -> Dict[str, Any]:
    rows = [dict(row) for row in tracks if isinstance(row, dict)]
    identity_counts = Counter(streamify_playlist_truth.track_key(row) for row in rows)
    duplicate_identities: List[Dict[str, Any]] = [
        {"release_id": key[0], "track_identity": key[1], "owner_identity": key[2], "count": count}
        for key, count in identity_counts.items()
        if count > 1
    ]
    missing_release_ids = [index for index, row in enumerate(rows, start=1) if not row.get("release_id")]
    noncanonical_sources = [
        {
            "position": row.get("position") or index,
            "release_id": row.get("release_id"),
            "catalog_source": row.get("catalog_source"),
        }
        for index, row in enumerate(rows, start=1)
        if row.get("catalog_source") not in CANONICAL_CATALOG_SOURCES
        or row.get("catalog_release_canonical") is not True
    ]
    background_rows = [
        {"position": row.get("position") or index, "release_id": row.get("release_id")}
        for index, row in enumerate(rows, start=1)
        if row.get("is_background_artist")
    ]
    source_counts = Counter(str(row.get("catalog_source") or "missing") for row in rows)
    sequential_positions = [int(row.get("position") or 0) for row in rows] == list(range(1, len(rows) + 1))
    over_limit = len(rows) > max(0, int(max_tracks or 0))
    ok = not any(
        (
            over_limit,
            duplicate_identities,
            missing_release_ids,
            noncanonical_sources,
            background_rows,
            not sequential_positions,
        )
    )
    return {
        "version": PLAYLIST_CATALOG_INTEGRITY_VERSION,
        "ok": ok,
        "track_count": len(rows),
        "max_tracks": int(max_tracks),
        "over_limit": over_limit,
        "technical_duplicate_count": len(duplicate_identities),
        "technical_duplicate_identities": duplicate_identities,
        "missing_release_id_positions": missing_release_ids,
        "noncanonical_sources": noncanonical_sources,
        "background_track_count": len(background_rows),
        "background_rows": background_rows,
        "sequential_positions": sequential_positions,
        "catalog_source_counts": dict(sorted(source_counts.items())),
        "title_collisions_allowed_across_distinct_releases": True,
    }


__all__ = [
    "CANONICAL_CATALOG_SOURCES",
    "PLAYLIST_CATALOG_INTEGRITY_VERSION",
    "audit_visible_tracks",
]
