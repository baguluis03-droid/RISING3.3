"""Canonical read model for frontend-only presentation.

Sprint 3.0D5.2C establishes one explicit contract between the Core/backend and
UI surfaces.  The frontend may format these values, but must not manufacture
followers, views, radio spins, Shazams, retention, demand or career stage.

Every metric is tagged as ``canonical`` or ``unavailable``.  Missing data stays
missing instead of being fabricated from streams/fans with local multipliers.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional

import core_reality_engine

FRONTEND_CANONICAL_TRUTH_VERSION = "3.0D5.2C-frontend-canonical-truth-v1"


def _number(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
        if out != out:
            return default
        return out
    except Exception:
        return default


def _metric(
    value: Any,
    *,
    source: str,
    unit: str = "count",
    status: str = "canonical",
) -> Dict[str, Any]:
    return {
        "value": value,
        "status": status,
        "source": source,
        "unit": unit,
    }


def _unavailable(*, source: str, unit: str = "count") -> Dict[str, Any]:
    return _metric(None, source=source, unit=unit, status="unavailable")


def _first_present(row: Mapping[str, Any], *keys: str, default: Any = None) -> Any:
    """Return the first explicitly present value, preserving canonical zeroes."""
    for key in keys:
        if key in row and row.get(key) is not None:
            return row.get(key)
    return default


def _sum_field(rows: Iterable[Mapping[str, Any]], keys: Iterable[str]) -> Optional[int]:
    keys = tuple(keys)
    found = False
    total = 0.0
    for row in rows:
        for key in keys:
            if key in row and row.get(key) is not None:
                found = True
                total += _number(row.get(key))
                break
    return int(round(total)) if found else None


def _sum_platform(rows: Iterable[Mapping[str, Any]], platform: str) -> Optional[int]:
    total = 0.0
    found = False
    for row in rows:
        breakdown = row.get("platform_breakdown") or {}
        if isinstance(breakdown, Mapping) and platform in breakdown and breakdown.get(platform) is not None:
            found = True
            total += _number(breakdown.get(platform))
    return int(round(total)) if found else None


def _sum_regions(rows: Iterable[Mapping[str, Any]]) -> Dict[str, int]:
    totals: Dict[str, float] = {}
    for row in rows:
        breakdown = row.get("region_breakdown") or row.get("market_total_streams") or {}
        if not isinstance(breakdown, Mapping):
            continue
        for region, value in breakdown.items():
            totals[str(region)] = totals.get(str(region), 0.0) + _number(value)
    return {key: int(round(value)) for key, value in totals.items()}


def _top_releases(rows: List[Mapping[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    out = [
        {
            "release_id": str(row.get("id") or ""),
            "title": str(row.get("title") or "Untitled"),
            "total_streams": int(round(_number(row.get("total_streams")))),
            "weekly_streams": int(round(_number(row.get("weekly_streams")))),
        }
        for row in rows
    ]
    out.sort(key=lambda row: (row["total_streams"], row["weekly_streams"]), reverse=True)
    return out[:limit]


def build_frontend_truth(
    *,
    artist: Mapping[str, Any],
    state: Mapping[str, Any],
    releases: List[Mapping[str, Any]],
    clips: Optional[List[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build a mutation-free truth payload for frontend rendering."""
    clips = list(clips or [])
    released = [row for row in releases if str(row.get("status") or "released") == "released"]
    release_weekly_sum = int(sum(_number(row.get("weekly_streams")) for row in released))
    release_total_sum = int(sum(_number(row.get("total_streams")) for row in released))
    # Project totals can intentionally overlap when a prior single is included
    # on an EP/album. Artist counters are the canonical deduplicated song totals.
    weekly_streams = int(_first_present(artist, "weekly_streams", "streams_this_week", default=release_weekly_sum) or 0)
    total_streams = int(_first_present(artist, "total_streams", default=release_total_sum) or 0)

    reality_artist = dict(artist)
    reality_artist.setdefault("name", artist.get("stage_name") or artist.get("artist_name"))
    reality = core_reality_engine.get_artist_reality_profile(
        reality_artist,
        context={
            "current_week": int(_number(state.get("week"), 1)),
            "weekly_streams": weekly_streams,
            "recent_releases": released[-3:],
            "regional_popularity": artist.get("regional_popularity") or {},
        },
    )

    regions = _sum_regions(released)
    top_regions = [
        {"region": name, "streams": value}
        for name, value in sorted(regions.items(), key=lambda item: item[1], reverse=True)
        if value > 0
    ][:8]

    video_views = _sum_field(clips, ("views", "view_count"))
    video_likes = _sum_field(clips, ("likes", "like_count"))
    video_subscribers = _sum_field([artist], ("videotube_subscribers", "youtube_subscribers"))
    video_retention = _sum_field([artist], ("videotube_retention_pct", "youtube_retention_pct"))

    toktok_views = _sum_field(released, ("toktok_video_views", "short_video_views"))
    toktok_uses = _sum_field(released, ("toktok_sound_uses", "sound_uses"))
    toktok_shares = _sum_field(released, ("toktok_shares", "short_video_shares"))
    toktok_followers = _sum_field([artist], ("toktok_followers",))
    toktok_following = _sum_field([artist], ("toktok_following",))

    lens_followers = _sum_field([artist], ("lens_followers", "instagram_followers"))
    lens_following = _sum_field([artist], ("lens_following", "instagram_following"))

    radio_spins = _sum_field(released, ("weekly_radio_spins", "radio_spins_week", "radio_spins"))
    radio_impressions = _sum_field(released, ("weekly_radio_impressions", "radio_impressions", "airplay_impressions"))
    shazams = _sum_field(released, ("shazams", "weekly_shazams"))

    fan_loyalty = _sum_field([artist], ("fan_loyalty", "fan_loyalty_score"))
    release_demand = _sum_field([artist], ("release_demand", "new_music_demand"))

    def present_or_unavailable(value: Optional[int], source: str, unit: str = "count") -> Dict[str, Any]:
        return _metric(value, source=source, unit=unit) if value is not None else _unavailable(source=source, unit=unit)

    return {
        "version": FRONTEND_CANONICAL_TRUTH_VERSION,
        "artist_id": str(artist.get("id") or artist.get("artist_id") or ""),
        "week": int(_number(state.get("week"), 1)),
        "read_only": True,
        "career": {
            "stage": reality.get("stage"),
            "stage_label": reality.get("stage_label"),
            "stage_score": reality.get("stage_score"),
            "stage_reasons": reality.get("stage_reasons") or [],
            "diagnosis": reality.get("diagnosis"),
            "source": reality.get("version"),
        },
        "audience": {
            "fans": (
                _metric(int(_number(artist.get("fans"))), source="artist.fans")
                if "fans" in artist and artist.get("fans") is not None
                else _unavailable(source="artist.fans")
            ),
            "monthly_listeners": _metric(int(_number(_first_present(artist, "current_monthly_listeners", "monthly_listeners", default=0))), source="artist.current_monthly_listeners"),
            "total_streams": _metric(total_streams, source="artist.total_streams.canonical_songs"),
            "weekly_streams": _metric(weekly_streams, source="artist.weekly_streams.canonical_songs"),
            "hype": _metric(round(_number(artist.get("hype")), 2), source="artist.hype", unit="percent"),
            "reputation": _metric(round(_number(artist.get("reputation")), 2), source="artist.reputation", unit="percent"),
        },
        "platforms": {
            "streamify": {
                "plays": present_or_unavailable(_sum_platform(released, "Streamify"), "release.platform_breakdown.Streamify"),
            },
            "apple_sound": {
                "plays": present_or_unavailable(_sum_platform(released, "Apple Sound"), "release.platform_breakdown.Apple Sound"),
                "shazams": present_or_unavailable(shazams, "release.shazams"),
                "top_regions": top_regions,
            },
            "videotube": {
                "music_plays": present_or_unavailable(_sum_platform(released, "VideoTube Music"), "release.platform_breakdown.VideoTube Music"),
                "published_clips": _metric(len(clips), source="clips.count"),
                "views": present_or_unavailable(video_views, "clips.views"),
                "likes": present_or_unavailable(video_likes, "clips.likes"),
                "subscribers": present_or_unavailable(video_subscribers, "artist.videotube_subscribers"),
                "retention_pct": present_or_unavailable(video_retention, "artist.videotube_retention_pct", unit="percent"),
            },
            "toktok": {
                "video_views": present_or_unavailable(toktok_views, "release.toktok_video_views"),
                "sound_uses": present_or_unavailable(toktok_uses, "release.toktok_sound_uses"),
                "shares": present_or_unavailable(toktok_shares, "release.toktok_shares"),
                "followers": present_or_unavailable(toktok_followers, "artist.toktok_followers"),
                "following": present_or_unavailable(toktok_following, "artist.toktok_following"),
            },
            "lens": {
                "followers": present_or_unavailable(lens_followers, "artist.lens_followers"),
                "following": present_or_unavailable(lens_following, "artist.lens_following"),
            },
            "radio": {
                "weekly_spins": present_or_unavailable(radio_spins, "release.weekly_radio_spins"),
                "weekly_impressions": present_or_unavailable(radio_impressions, "release.weekly_radio_impressions"),
                "stations": [],
            },
        },
        "fanbase": {
            "excitement": _metric(round(_number(artist.get("hype")), 2), source="artist.hype", unit="percent"),
            "loyalty": present_or_unavailable(fan_loyalty, "artist.fan_loyalty", unit="percent"),
            "new_music_demand": present_or_unavailable(release_demand, "artist.release_demand", unit="percent"),
            "top_regions": top_regions,
        },
        "top_releases": _top_releases(released),
    }
