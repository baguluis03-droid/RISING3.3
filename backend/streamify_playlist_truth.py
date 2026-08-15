"""Final visible-track contract for Streamify editorial playlists.

The router owns candidate scoring and source composition.  This module owns
the last-mile invariants shared by playlist detail and previews:

* an active accepted pitch receives exactly one visible slot;
* that guarantee never promotes the song to #1 by itself;
* distinct canonical releases may legitimately share a title or title family;
* only the same stable track identity is removed as a technical duplicate;
* final positions are sequential and private ranking fields are removed.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from system_agents import title_agent


PLAYLIST_VISIBLE_TRUTH_VERSION = "3.0D1.7.1-streamify-visible-playlist-truth-v2"
EDITORIAL_PUBLIC_TRACK_LIMIT = 45


def public_track_limit(
    playlist: Optional[Dict[str, Any]] = None,
    *,
    requested: Optional[int] = None,
) -> int:
    """Return the one public cap used by detail, previews and QA.

    Individual niche playlists may expose fewer rows when their canonical
    catalog pool is smaller. They can never be padded above the global cap.
    """
    if requested is not None:
        try:
            if int(requested) <= 0:
                return 0
        except (TypeError, ValueError):
            pass
    configured = (playlist or {}).get("max_tracks")
    values = [EDITORIAL_PUBLIC_TRACK_LIMIT]
    for value in (configured, requested):
        try:
            parsed = int(value) if value is not None else 0
        except (TypeError, ValueError):
            parsed = 0
        if parsed > 0:
            values.append(parsed)
    return max(0, min(values))


def track_key(track: Dict[str, Any]) -> Tuple[str, str, str]:
    release_id = str(track.get("release_id") or "")
    track_identity = str(
        track.get("track_id")
        or track.get("song_id")
        or track.get("title")
        or ""
    ).strip().casefold()
    owner_identity = str(
        track.get("artist_id")
        or track.get("npc_id")
        or track.get("artist")
        or track.get("artist_name")
        or ""
    ).strip().casefold()
    return (
        release_id,
        track_identity,
        owner_identity,
    )


def title_family(track: Dict[str, Any]) -> str:
    title = str(track.get("title") or "").strip()
    return title_agent.title_family_key(title) or title.casefold()


def _score(track: Dict[str, Any]) -> float:
    try:
        return float(track.get("_score") or track.get("playlist_fit_score") or 0.0)
    except Exception:
        return 0.0


def _unique_candidates(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for row in rows:
        key = track_key(row)
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _accepted_representatives(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return the strongest song row for each accepted release."""
    by_release: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if not row.get("accepted_pitch"):
            continue
        release_id = str(row.get("release_id") or "")
        if not release_id:
            continue
        previous = by_release.get(release_id)
        if previous is None or _score(row) > _score(previous):
            by_release[release_id] = row
    return sorted(
        by_release.values(),
        key=lambda row: (-_score(row), -int(row.get("streams") or 0), str(row.get("title") or "")),
    )


def _insertion_index(selected: List[Dict[str, Any]], row: Dict[str, Any]) -> int:
    """Score-derived insertion that reserves #1 for ordinary ranking truth."""
    if not selected:
        return 0
    score = _score(row)
    for index, current in enumerate(selected[1:], start=1):
        if score > _score(current):
            return index
    return len(selected)


def _remove_for_guarantee(selected: List[Dict[str, Any]], guaranteed: Dict[str, Any]) -> Optional[int]:
    """Replace the weakest ordinary tail row, preserving other paid slots."""
    for index in range(len(selected) - 1, -1, -1):
        if not selected[index].get("accepted_pitch"):
            return index
    return None


def finalize_visible_tracks(
    ranked_tracks: Iterable[Dict[str, Any]],
    candidate_tracks: Iterable[Dict[str, Any]],
    *,
    limit: int,
) -> List[Dict[str, Any]]:
    """Apply the public playlist truth contract without recalculating scores."""
    public_limit = public_track_limit(requested=limit)
    if public_limit == 0:
        return []

    ranked = _unique_candidates(list(ranked_tracks))
    candidates = _unique_candidates(list(candidate_tracks))
    accepted = _accepted_representatives(candidates)
    accepted_keys = {track_key(row) for row in accepted}

    # Ranked rows keep their established order (including legitimate headline
    # rotation). Candidate rows only backfill technical-identity holes.
    selection_pool = _unique_candidates([*ranked, *candidates])
    selected: List[Dict[str, Any]] = []
    seen_accepted_releases = set()
    for row in selection_pool:
        key = track_key(row)
        release_id = str(row.get("release_id") or "")

        # The strongest row represents an accepted album/release. Other tracks
        # from the same accepted release may still rank in future weeks after
        # the placement window, but never multiply one active paid slot.
        if row.get("accepted_pitch") and key not in accepted_keys:
            continue
        if row.get("accepted_pitch") and release_id in seen_accepted_releases:
            continue

        selected.append(dict(row))
        if row.get("accepted_pitch") and release_id:
            seen_accepted_releases.add(release_id)
        if len(selected) >= public_limit:
            break

    # Ordinary ranking can move a low-scoring player row below the public cut.
    # An accepted pitch is the one exception: inject it by its composite score,
    # never directly into position #1.
    for guaranteed in accepted:
        release_id = str(guaranteed.get("release_id") or "")
        if release_id in seen_accepted_releases:
            continue
        row = dict(guaranteed)
        row["accepted_pitch_slot_guaranteed"] = True
        row["playlist_selection_reason"] = "active_accepted_pitch_slot"
        insert_at = _insertion_index(selected, row)
        if len(selected) >= public_limit:
            remove_at = _remove_for_guarantee(selected, row)
            if remove_at is None:
                continue
            selected.pop(remove_at)
            if remove_at < insert_at:
                insert_at -= 1
        selected.insert(min(insert_at, len(selected)), row)
        seen_accepted_releases.add(release_id)

    # A replacement can leave the shelf short. Refill from the full scored
    # source while retaining every public invariant.
    selected_keys = {track_key(row) for row in selected}
    for candidate in candidates:
        if len(selected) >= public_limit:
            break
        key = track_key(candidate)
        release_id = str(candidate.get("release_id") or "")
        if key in selected_keys:
            continue
        if candidate.get("accepted_pitch") and key not in accepted_keys:
            continue
        if candidate.get("accepted_pitch") and release_id in seen_accepted_releases:
            continue
        selected.append(dict(candidate))
        selected_keys.add(key)
        if candidate.get("accepted_pitch") and release_id:
            seen_accepted_releases.add(release_id)

    final: List[Dict[str, Any]] = []
    for index, row in enumerate(selected[:public_limit], start=1):
        clean = dict(row)
        clean.pop("_score", None)
        clean["position"] = index
        clean["visible_title_family"] = title_family(clean)
        clean["playlist_visible_truth_version"] = PLAYLIST_VISIBLE_TRUTH_VERSION
        clean.setdefault("accepted_pitch_slot_guaranteed", False)
        clean.setdefault("playlist_selection_reason", "composite_song_score")
        final.append(clean)
    return final


__all__ = [
    "PLAYLIST_VISIBLE_TRUTH_VERSION",
    "EDITORIAL_PUBLIC_TRACK_LIMIT",
    "finalize_visible_tracks",
    "public_track_limit",
    "title_family",
    "track_key",
]
