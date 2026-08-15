"""Canonical per-track truth for player singles, EPs and albums.

The release document remains the project/read-model authority, while songs are
canonical for individual consumption.  A track can appear on more than one
project (for example, a prior single included on an album), but its streams,
audience and royalty contribution are counted only once for the artist.

This module is pure and deterministic.  It never writes to MongoDB and never
calls an LLM.  The weekly game loop owns persistence and the Listener Agent,
Market Engine and economy ledger remain the authorities for their domains.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Optional, Sequence
import math

PROJECT_TRACK_TRUTH_VERSION = "3.0D5.5F3-project-track-truth-v1"

FOCUS_TRACK_LIMITS: Dict[str, int] = {
    "single": 1,
    "ep": 1,
    "album": 2,
    "deluxe": 2,
}

_PROJECT_TYPE_PRIORITY = {
    "single": 1,
    "ep": 2,
    "album": 3,
    "deluxe": 4,
}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value if value is not None else default)
        if not math.isfinite(number):
            return float(default)
        return number
    except (TypeError, ValueError):
        return float(default)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(round(_safe_float(value, float(default))))
    except (TypeError, ValueError):
        return int(default)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _normalized_release_type(value: Any) -> str:
    release_type = str(value or "single").strip().lower()
    return release_type if release_type in _PROJECT_TYPE_PRIORITY else "single"


def focus_limit(release_type: Any) -> int:
    return int(FOCUS_TRACK_LIMITS.get(_normalized_release_type(release_type), 1))


def allocate_exact(total: int, weights: Sequence[float]) -> List[int]:
    """Allocate an integer total exactly using largest remainders.

    The result is deterministic, non-negative and always sums to ``total``.
    """
    target = max(0, _safe_int(total))
    if not weights:
        return []
    normalized = [max(0.0, _safe_float(weight)) for weight in weights]
    denominator = sum(normalized)
    if denominator <= 0:
        normalized = [1.0 for _ in normalized]
        denominator = float(len(normalized))
    raw = [target * weight / denominator for weight in normalized]
    floors = [int(math.floor(value)) for value in raw]
    missing = target - sum(floors)
    order = sorted(
        range(len(raw)),
        key=lambda index: (-(raw[index] - floors[index]), index),
    )
    for index in order[:missing]:
        floors[index] += 1
    return floors


def _replay_score(multiplier: Any, quality: float) -> float:
    value = _safe_float(multiplier, 0.0)
    if value <= 0:
        return _clamp(quality, 1.0, 100.0)
    # Songs use roughly 0.75..1.60.  Map to a readable 1..100 score while
    # preserving meaningful separation between weak and highly replayable songs.
    return _clamp(38.0 + ((value - 0.75) / 0.85) * 58.0, 12.0, 100.0)


def _has_prior_single(song: Mapping[str, Any], current_release_id: str) -> bool:
    for row in song.get("release_history") or []:
        if not isinstance(row, Mapping):
            continue
        if str(row.get("release_id") or "") == current_release_id:
            continue
        if str(row.get("release_type") or "").strip().lower() == "single":
            return True
    return False


def _song_by_id(songs: Iterable[Mapping[str, Any]]) -> Dict[str, Mapping[str, Any]]:
    out: Dict[str, Mapping[str, Any]] = {}
    for song in songs or []:
        song_id = str(song.get("id") or song.get("song_id") or "")
        if song_id:
            out[song_id] = song
    return out


def build_release_track_candidates(
    release: Mapping[str, Any],
    songs: Sequence[Mapping[str, Any]],
    *,
    weekly_streams: int,
    market_weekly_streams: Optional[Mapping[str, Any]] = None,
    processing_week: int = 0,
) -> List[Dict[str, Any]]:
    """Return exact per-track proposals for one project.

    Quality, replay, completion, declared focus and prior-single familiarity
    influence distribution.  They do not create new streams; they only divide
    the project total already produced by the Core Reality Engine funnel.
    """
    release_id = str(release.get("id") or "")
    release_type = _normalized_release_type(release.get("release_type"))
    release_week = _safe_int(release.get("release_week"), processing_week)
    age_weeks = max(0, _safe_int(processing_week) - release_week)
    song_map = _song_by_id(songs)
    tracks = [dict(row) for row in (release.get("tracks") or []) if isinstance(row, Mapping)]
    tracks.sort(key=lambda row: (_safe_int(row.get("order"), 999), str(row.get("song_id") or row.get("id") or "")))
    if not tracks:
        return []

    max_focus = focus_limit(release_type)
    explicit_focus = [
        str(track.get("song_id") or track.get("id") or "")
        for track in tracks
        if bool(track.get("is_focus"))
    ][:max_focus]
    if not explicit_focus:
        explicit_focus = [str(tracks[0].get("song_id") or tracks[0].get("id") or "")]

    profiles: List[Dict[str, Any]] = []
    weights: List[float] = []
    for index, track in enumerate(tracks):
        song_id = str(track.get("song_id") or track.get("id") or "")
        song = dict(song_map.get(song_id) or {})
        quality = _clamp(
            _safe_float(song.get("final_quality") or track.get("quality") or release.get("avg_quality"), 50.0),
            1.0,
            100.0,
        )
        replay_value = _clamp(
            _safe_float(song.get("replay_value") or track.get("replay_value"), 1.0),
            0.55,
            1.90,
        )
        replay_score = _replay_score(replay_value, quality)
        hook_strength = _clamp(
            _safe_float(song.get("hook_strength") or track.get("hook_strength"), quality * 0.56 + replay_score * 0.44),
            1.0,
            100.0,
        )
        # The rate is an explainable estimate for simulation/UI, not a claim
        # about any real platform.  Better quality/replay/hook reduces skips.
        skip_rate = _clamp(
            0.43
            - quality * 0.00175
            - replay_score * 0.00125
            - hook_strength * 0.00075
            + min(0.035, index * 0.003),
            0.045,
            0.42,
        )
        completion_rate = _clamp(1.0 - skip_rate * 0.86, 0.58, 0.97)
        is_lead = bool(track.get("is_lead")) or index == 0
        is_focus = song_id in explicit_focus
        prior_single = _has_prior_single(song, release_id)

        quality_factor = 0.62 + (quality / 100.0) ** 1.35 * 0.66
        replay_factor = 0.76 + ((replay_value - 0.55) / 1.35) * 0.48
        completion_factor = 0.72 + completion_rate * 0.38
        role_factor = 1.0
        if is_lead:
            role_factor *= 1.12
        if is_focus:
            role_factor *= 1.10
        if prior_single:
            # Familiarity helps early project discovery, but it is not a second
            # audience pool and therefore stays modest and decays with age.
            role_factor *= 1.0 + max(0.0, 0.08 - min(age_weeks, 16) * 0.003)
        position_factor = max(0.86, 1.04 - index * 0.012)
        weight = max(0.05, quality_factor * replay_factor * completion_factor * role_factor * position_factor)
        weights.append(weight)
        profiles.append({
            "song_id": song_id,
            "title": str(track.get("title") or song.get("title") or f"Track {index + 1}"),
            "order": _safe_int(track.get("order"), index + 1),
            "quality_score": round(quality, 3),
            "replay_value": round(replay_value, 4),
            "replay_score": round(replay_score, 3),
            "hook_strength": round(hook_strength, 3),
            "skip_rate_estimate": round(skip_rate, 5),
            "completion_rate_estimate": round(completion_rate, 5),
            "is_lead": bool(is_lead),
            "is_focus": bool(is_focus),
            "prior_single": bool(prior_single),
            "featured_artists": track.get("featured_artists") or song.get("featured_artists") or [],
            "confirmed_feat_negotiations": track.get("confirmed_feat_negotiations") or song.get("confirmed_feat_negotiations") or [],
            "release_id": release_id,
            "release_type": release_type,
            "release_week": release_week,
            "project_age_weeks": age_weeks,
            "distribution_weight": round(weight, 8),
            "song_existing_total_streams": max(0, _safe_int(song.get("total_streams"))),
            "song_existing_revenue": max(0.0, _safe_float(song.get("revenue") or song.get("total_revenue"))),
            "song_existing_market_totals": dict(song.get("market_total_streams") or {}),
            "song_last_stream_week": _safe_int(song.get("last_stream_week"), -1),
        })

    track_streams = allocate_exact(max(0, _safe_int(weekly_streams)), weights)
    markets = {
        str(market): max(0, _safe_int(value))
        for market, value in (market_weekly_streams or {}).items()
        if str(market)
    }
    market_allocations: Dict[str, List[int]] = {
        market: allocate_exact(total, weights)
        for market, total in markets.items()
    }

    for index, profile in enumerate(profiles):
        profile["proposed_weekly_streams"] = track_streams[index]
        profile["proposed_market_weekly_streams"] = {
            market: allocation[index]
            for market, allocation in market_allocations.items()
        }
        profile["project_stream_share"] = round(
            track_streams[index] / max(1, sum(track_streams)),
            8,
        )
        profile["project_track_truth_version"] = PROJECT_TRACK_TRUTH_VERSION
    return profiles


def _primary_candidate(candidates: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    return max(
        candidates,
        key=lambda row: (
            _safe_int(row.get("release_week")),
            _PROJECT_TYPE_PRIORITY.get(_normalized_release_type(row.get("release_type")), 0),
            _safe_int(row.get("proposed_weekly_streams")),
            -_safe_int(row.get("order"), 999),
            str(row.get("release_id") or ""),
        ),
    )


def _combine_market_maps(candidates: Sequence[Mapping[str, Any]], total: int) -> Dict[str, int]:
    weights: Dict[str, float] = defaultdict(float)
    for candidate in candidates:
        for market, value in (candidate.get("proposed_market_weekly_streams") or {}).items():
            # The proposal is already expressed in streams. Summing the market
            # proposals preserves the combined regional shape; multiplying by
            # proposal size again would square the strongest project's weight.
            weights[str(market)] += max(0.0, _safe_float(value))
    if not weights:
        return {}
    markets = sorted(weights)
    allocated = allocate_exact(total, [weights[market] for market in markets])
    return {market: allocated[index] for index, market in enumerate(markets)}


def reconcile_project_catalog(
    release_records: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Reconcile project proposals into one canonical weekly result per song.

    Reusing a prior single on an EP/album must not create two independent songs.
    Multiple project contexts can add a bounded discovery lift, but the artist,
    Listener Agent and ledger consume only the deduplicated song totals.
    """
    grouped: MutableMapping[str, List[Dict[str, Any]]] = defaultdict(list)
    releases_by_id: Dict[str, Dict[str, Any]] = {}
    for record in release_records or []:
        release = dict(record.get("release") or {})
        release_id = str(release.get("id") or record.get("release_id") or "")
        if not release_id:
            continue
        releases_by_id[release_id] = dict(record)
        for candidate in record.get("track_candidates") or []:
            if not isinstance(candidate, Mapping):
                continue
            song_id = str(candidate.get("song_id") or "")
            if song_id:
                grouped[song_id].append(dict(candidate))

    songs: Dict[str, Dict[str, Any]] = {}
    total_proposed = 0
    total_canonical = 0
    for song_id, candidates in grouped.items():
        proposals = [max(0, _safe_int(row.get("proposed_weekly_streams"))) for row in candidates]
        proposal_sum = sum(proposals)
        total_proposed += proposal_sum
        strongest = max(proposals) if proposals else 0
        if len(candidates) <= 1 or strongest <= 0:
            canonical = proposal_sum
        else:
            # Project overlap can expose the song to some new listeners, but
            # cannot multiply the same plays.  The bounded union suppresses the
            # duplicate pool while retaining a modest new-project discovery lift.
            secondary = max(0, proposal_sum - strongest)
            canonical = strongest + min(int(round(secondary * 0.18)), int(round(strongest * 0.22)))
        canonical = max(0, canonical)
        total_canonical += canonical
        primary = dict(_primary_candidate(candidates))
        market_weekly = _combine_market_maps(candidates, canonical)
        existing_total = max(max(0, _safe_int(row.get("song_existing_total_streams"))) for row in candidates)
        existing_revenue = max(max(0.0, _safe_float(row.get("song_existing_revenue"))) for row in candidates)
        existing_market_totals: Dict[str, int] = {}
        for candidate in candidates:
            for market, value in (candidate.get("song_existing_market_totals") or {}).items():
                existing_market_totals[str(market)] = max(
                    existing_market_totals.get(str(market), 0),
                    max(0, _safe_int(value)),
                )
        songs[song_id] = {
            "song_id": song_id,
            "title": primary.get("title") or song_id,
            "weekly_streams": canonical,
            "market_weekly_streams": market_weekly,
            "primary_release_id": str(primary.get("release_id") or ""),
            "primary_release_type": _normalized_release_type(primary.get("release_type")),
            "linked_release_ids": sorted({str(row.get("release_id") or "") for row in candidates if row.get("release_id")}),
            "proposal_count": len(candidates),
            "proposed_streams_sum": proposal_sum,
            "overlap_suppressed_streams": max(0, proposal_sum - canonical),
            "quality_score": _safe_float(primary.get("quality_score"), 50.0),
            "replay_value": _safe_float(primary.get("replay_value"), 1.0),
            "replay_score": _safe_float(primary.get("replay_score"), 50.0),
            "hook_strength": _safe_float(primary.get("hook_strength"), 50.0),
            "skip_rate_estimate": _safe_float(primary.get("skip_rate_estimate"), 0.25),
            "completion_rate_estimate": _safe_float(primary.get("completion_rate_estimate"), 0.75),
            "prior_single": any(bool(row.get("prior_single")) for row in candidates),
            "is_focus": any(bool(row.get("is_focus")) for row in candidates),
            "existing_total_streams": existing_total,
            "existing_revenue": existing_revenue,
            "existing_market_totals": existing_market_totals,
            "last_stream_week": max(_safe_int(row.get("song_last_stream_week"), -1) for row in candidates),
            "project_track_truth_version": PROJECT_TRACK_TRUTH_VERSION,
        }

    projects: Dict[str, Dict[str, Any]] = {}
    for release_id, record in releases_by_id.items():
        release = dict(record.get("release") or {})
        updated_tracks: List[Dict[str, Any]] = []
        project_markets: Dict[str, int] = defaultdict(int)
        project_weekly = 0
        catalog_reference_weekly = 0
        project_overlap_reference = 0
        attributed_song_ids: List[str] = []
        for candidate in record.get("track_candidates") or []:
            song_id = str(candidate.get("song_id") or "")
            song_result = songs.get(song_id)
            if not song_result:
                continue
            weekly = max(0, _safe_int(song_result.get("weekly_streams")))
            catalog_reference_weekly += weekly
            is_primary_project = song_result.get("primary_release_id") == release_id
            attributed_weekly = weekly if is_primary_project else 0
            project_weekly += attributed_weekly
            if len(song_result.get("linked_release_ids") or []) > 1:
                project_overlap_reference += weekly
            if is_primary_project:
                attributed_song_ids.append(song_id)
                for market, value in (song_result.get("market_weekly_streams") or {}).items():
                    project_markets[str(market)] += max(0, _safe_int(value))
            existing_track = next(
                (
                    dict(track)
                    for track in (release.get("tracks") or [])
                    if str(track.get("song_id") or track.get("id") or "") == song_id
                ),
                {},
            )
            updated_tracks.append({
                **existing_track,
                "song_id": song_id,
                "title": candidate.get("title") or existing_track.get("title"),
                "order": _safe_int(candidate.get("order"), len(updated_tracks) + 1),
                "weekly_streams": weekly,
                "canonical_song_weekly_streams": weekly,
                "project_attributed_weekly_streams": attributed_weekly,
                "total_streams": max(0, _safe_int(song_result.get("existing_total_streams"))) + weekly,
                "market_weekly_streams": dict(song_result.get("market_weekly_streams") or {}),
                "project_attributed_market_weekly_streams": (
                    dict(song_result.get("market_weekly_streams") or {}) if is_primary_project else {}
                ),
                "stream_share": round(attributed_weekly / max(1, project_weekly), 8),
                "quality_score": round(_safe_float(candidate.get("quality_score"), 50.0), 3),
                "replay_value": round(_safe_float(candidate.get("replay_value"), 1.0), 4),
                "replay_score": round(_safe_float(candidate.get("replay_score"), 50.0), 3),
                "hook_strength": round(_safe_float(candidate.get("hook_strength"), 50.0), 3),
                "skip_rate_estimate": round(_safe_float(candidate.get("skip_rate_estimate"), 0.25), 5),
                "completion_rate_estimate": round(_safe_float(candidate.get("completion_rate_estimate"), 0.75), 5),
                "is_lead": bool(candidate.get("is_lead")),
                "is_focus": bool(candidate.get("is_focus")),
                "prior_single": bool(candidate.get("prior_single")),
                "canonical_primary_release_id": song_result.get("primary_release_id"),
                "linked_release_ids": song_result.get("linked_release_ids") or [],
                "overlap_suppressed_streams": _safe_int(song_result.get("overlap_suppressed_streams")),
                "project_track_truth_version": PROJECT_TRACK_TRUTH_VERSION,
            })

        # Recalculate shares after the final attributed project total is known.
        for track in updated_tracks:
            track["stream_share"] = round(
                _safe_int(track.get("project_attributed_weekly_streams")) / max(1, project_weekly),
                8,
            )

        projects[release_id] = {
            "release_id": release_id,
            "weekly_streams": project_weekly,
            "catalog_reference_weekly_streams": catalog_reference_weekly,
            "market_weekly_streams": dict(project_markets),
            "tracks": sorted(updated_tracks, key=lambda row: (_safe_int(row.get("order"), 999), str(row.get("song_id") or ""))),
            "attributed_song_ids": attributed_song_ids,
            "project_overlap_reference_streams": project_overlap_reference,
            "project_track_truth_version": PROJECT_TRACK_TRUTH_VERSION,
        }

    market_totals: Dict[str, int] = defaultdict(int)
    for song in songs.values():
        for market, value in (song.get("market_weekly_streams") or {}).items():
            market_totals[str(market)] += max(0, _safe_int(value))

    return {
        "version": PROJECT_TRACK_TRUTH_VERSION,
        "songs": songs,
        "projects": projects,
        "total_weekly_streams": total_canonical,
        "total_proposed_streams": total_proposed,
        "overlap_suppressed_streams": max(0, total_proposed - total_canonical),
        "market_weekly_streams": dict(market_totals),
        "song_count": len(songs),
        "project_count": len(projects),
    }


__all__ = [
    "PROJECT_TRACK_TRUTH_VERSION",
    "FOCUS_TRACK_LIMITS",
    "allocate_exact",
    "build_release_track_candidates",
    "focus_limit",
    "reconcile_project_catalog",
]
