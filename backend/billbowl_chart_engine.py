"""Billbowl Charts Foundation V2 pure scoring helpers.

This module keeps chart math outside ``server.py`` and outside the large
Billbowl router file. It is intentionally framework-free and database-free.

Design notes:
- Billbowl Hot 100 is still the main global song chart in this game. It uses
  global activity derived from market streams, then adds small bonuses for
  sales/radio/playlist/momentum when those systems exist.
- Billbowl 200 is a project chart only. It is future-ready for physical/digital
  album sales, TEA and SEA without requiring the Merch/physical sales systems
  to exist yet.
- Regional data influences charts as reach/momentum; it does not create
  regional charts here.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

try:  # Keep tests/imports resilient if market_engine changes later.
    import market_engine
    OFFICIAL_MARKETS = list(market_engine.OFFICIAL_MARKETS)
    market_top_markets = market_engine.top_markets
except Exception:  # pragma: no cover - defensive fallback only
    OFFICIAL_MARKETS = [
        "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
        "Africa", "Asia", "Japan", "South Korea", "Oceania",
    ]

    def market_top_markets(streams_by_market: Dict[str, Any], *, limit: int = 5) -> List[Dict[str, Any]]:
        total = sum(max(0, float(v or 0)) for v in (streams_by_market or {}).values())
        rows = []
        for m in OFFICIAL_MARKETS:
            streams = int(float((streams_by_market or {}).get(m, 0) or 0))
            if streams > 0:
                rows.append({"market": m, "streams": streams, "share": round(streams / total, 4) if total else 0.0})
        rows.sort(key=lambda r: r["streams"], reverse=True)
        return rows[:limit]

FORMULA_VERSION = "billbowl_charts_v3"

# A transparent game approximation inspired by common chart-industry ideas.
# We intentionally keep this centralized so merch/physical sales can plug in
# later without rewriting Billbowl charts.
STREAMS_PER_ALBUM_UNIT = 1250.0
TRACK_SALES_PER_ALBUM_UNIT = 10.0


def _safe_int(x: Any, d: int = 0) -> int:
    try:
        return max(0, int(float(x or 0)))
    except Exception:
        return d


def _safe_float(x: Any, d: float = 0.0) -> float:
    try:
        v = float(x or 0.0)
        if v != v:
            return d
        return max(0.0, v)
    except Exception:
        return d


def _log_points(value: float, *, scale: float, offset: float = 10.0) -> float:
    return math.log10(max(0.0, float(value)) + offset) * scale


def clean_market_streams(raw: Optional[Dict[str, Any]]) -> Dict[str, int]:
    return {m: _safe_int((raw or {}).get(m)) for m in OFFICIAL_MARKETS}


def weekly_streams(release: Dict[str, Any]) -> int:
    """Return global weekly streams, preferring the market-aware split."""
    market_streams = clean_market_streams(release.get("market_weekly_streams"))
    total = sum(market_streams.values())
    if total > 0:
        return total
    return _safe_int(release.get("weekly_streams") or release.get("streams_weekly"))


def total_streams(release: Dict[str, Any]) -> int:
    market_streams = clean_market_streams(release.get("market_total_streams"))
    total = sum(market_streams.values())
    if total > 0:
        return total
    return _safe_int(release.get("total_streams"))


def derive_track_market_streams(parent_market_streams: Optional[Dict[str, Any]], share: float) -> Dict[str, int]:
    """Derive a track-level market split from a project-level split."""
    s = max(0.0, min(1.0, float(share or 0.0)))
    return {m: int(_safe_int((parent_market_streams or {}).get(m)) * s) for m in OFFICIAL_MARKETS}


def sales_count(release: Dict[str, Any], *keys: str) -> int:
    return sum(_safe_int(release.get(k)) for k in keys)


def song_sales_units(release: Dict[str, Any]) -> int:
    """Song-level sales that can help Hot 100.

    Future systems may populate these keys. If they do not exist, the score is
    unchanged except for streaming/regional behavior.
    """
    return sales_count(
        release,
        "song_sales", "digital_song_sales", "physical_song_sales",
        "download_sales", "single_sales",
    )


def album_pure_sales(release: Dict[str, Any]) -> int:
    """Pure album/project sales for Billbowl 200.

    ``merch_bundle_album_sales`` is intentionally album-copy-only. Future merch
    may add value only when it represents an eligible album copy, not merch alone.
    """
    return sales_count(
        release,
        "album_sales", "physical_album_sales", "digital_album_sales",
        "vinyl_sales", "cd_sales", "cassette_sales", "direct_album_sales",
        "merch_bundle_album_sales",
    )


def track_equivalent_album_units(release: Dict[str, Any]) -> float:
    track_sales = sales_count(release, "track_sales", "digital_track_sales", "song_sales")
    return track_sales / TRACK_SALES_PER_ALBUM_UNIT


def streaming_equivalent_album_units(release: Dict[str, Any]) -> float:
    return weekly_streams(release) / STREAMS_PER_ALBUM_UNIT


def regional_components(release: Dict[str, Any], artist_ent: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    market_weekly = clean_market_streams(release.get("market_weekly_streams"))
    weekly = sum(market_weekly.values()) or weekly_streams(release)
    top = market_top_markets(market_weekly, limit=5) if any(market_weekly.values()) else []
    primary = top[0]["market"] if top else (release.get("primary_market") or (artist_ent or {}).get("primary_market"))
    active_markets = 0
    if weekly > 0 and any(market_weekly.values()):
        active_markets = sum(1 for v in market_weekly.values() if v >= max(750, weekly * 0.04))

    primary_share = float(top[0]["share"]) if top else 0.0
    # This is a modest chart nudge. A song can be regional-first, but the global
    # chart is still driven mostly by global consumption.
    local_heat = min(6.0, primary_share * 5.0) if weekly >= 1500 else 0.0
    global_footprint = min(8.0, active_markets * 0.9)
    regional_pop = (artist_ent or {}).get("regional_popularity") or {}
    reach_bonus = min(5.0, sum(_safe_float(regional_pop.get(m)) for m in OFFICIAL_MARKETS) / 80.0)

    return {
        "primary_market": primary,
        "top_markets": top,
        "active_markets": active_markets,
        "regional_score": round(local_heat + global_footprint + reach_bonus, 4),
        "primary_market_share": round(primary_share, 4),
    }


def hot100_components(release: Dict[str, Any], artist_ent: Dict[str, Any], *, weeks_since: int = 0, strength: float = 1.0) -> Dict[str, Any]:
    weekly = weekly_streams(release)
    total = total_streams(release)
    quality = _safe_float(release.get("avg_quality") or release.get("quality") or 55, 55.0)
    hype = _safe_float((artist_ent or {}).get("hype") or 0)
    momentum = _safe_float(release.get("listener_momentum") or (artist_ent or {}).get("listener_momentum") or 0)
    replay = _safe_float(release.get("replay_value") or 1.0, 1.0)
    placements = _safe_int(release.get("playlist_placements_count") or 0)
    loyal = _safe_float((artist_ent or {}).get("loyal_monthly_listeners") or (artist_ent or {}).get("monthly_listeners") or 0)

    stream_score = _log_points(weekly, scale=41.0)
    catalog_score = _log_points(total, scale=3.0, offset=100.0)
    sales = song_sales_units(release)
    sales_score = min(32.0, _log_points(sales, scale=7.5, offset=1.0)) if sales else 0.0
    radio_impressions = _safe_float(release.get("radio_impressions") or release.get("airplay_impressions") or 0)
    radio_score = min(30.0, _log_points(radio_impressions / 1000.0, scale=5.6, offset=1.0)) if radio_impressions else 0.0
    regional = regional_components(release, artist_ent)
    regional_score = _safe_float(regional.get("regional_score"))

    age_weeks = max(0, int(weeks_since))
    if age_weeks <= 8:
        recency = 1.28 - age_weeks * 0.035
    else:
        recency = max(0.78, 1.0 - (age_weeks - 8) * 0.009)
    quality_score = (quality / 100.0) * 11.0
    replay_score = (min(1.6, replay) - 1.0) * 5.0
    momentum_score = min(1.0, momentum / 100.0) * 6.0
    hype_score = min(1.0, hype / 100.0) * 4.0
    playlist_score = min(18.0, placements * 1.45)
    awareness_score = _log_points(loyal, scale=0.55)

    points = (
        stream_score * max(0.25, strength) * recency
        + catalog_score
        + sales_score
        + radio_score
        + regional_score
        + quality_score
        + replay_score
        + momentum_score
        + hype_score
        + playlist_score
        + awareness_score
    )
    return {
        "formula_version": FORMULA_VERSION,
        "points": round(max(0.0, points), 4),
        "global_weekly_streams": weekly,
        "global_total_streams": total,
        "song_sales": sales,
        "radio_impressions": int(radio_impressions),
        "stream_score": round(stream_score, 4),
        "sales_score": round(sales_score, 4),
        "radio_score": round(radio_score, 4),
        "regional_score": round(regional_score, 4),
        "quality_score": round(quality_score, 4),
        "momentum_score": round(momentum_score, 4),
        "playlist_score": round(playlist_score, 4),
        "release_age_weeks": age_weeks,
        "release_age_factor": round(recency, 4),
        "primary_market": regional.get("primary_market"),
        "top_markets": regional.get("top_markets") or [],
        "active_markets": regional.get("active_markets") or 0,
    }


def billbowl200_components(release: Dict[str, Any], artist_ent: Dict[str, Any], *, weeks_since: int = 0, strength: float = 1.0) -> Dict[str, Any]:
    release_type = str(release.get("release_type") or "single").lower()
    if release_type not in {"ep", "album"}:
        return {"formula_version": FORMULA_VERSION, "points": 0.0, "eligible": False}

    pure_sales = album_pure_sales(release)
    tea = track_equivalent_album_units(release)
    sea = streaming_equivalent_album_units(release)
    weekly_units = pure_sales + tea + sea
    weekly = weekly_streams(release)
    total = total_streams(release)
    quality = _safe_float(release.get("avg_quality") or release.get("quality") or 55, 55.0)
    momentum = _safe_float((artist_ent or {}).get("listener_momentum") or release.get("listener_momentum") or 0)
    track_count = max(1, len(release.get("tracks") or []))
    regional = regional_components(release, artist_ent)

    units_score = _log_points(weekly_units, scale=55.0)
    stream_score = _log_points(weekly, scale=7.0)
    catalog_score = _log_points(total, scale=4.6, offset=100.0)
    sales_mix_bonus = min(10.0, pure_sales / max(1.0, weekly_units) * 8.0) if weekly_units else 0.0
    age_weeks = max(0, int(weeks_since))
    is_catalog_anchor = bool(release.get("catalog_anchor") or release.get("chart_only"))
    if is_catalog_anchor:
        age_factor = max(0.72, 1.0 - age_weeks * 0.0045)
    else:
        age_factor = max(0.60, 1.0 - age_weeks * 0.014)
    track_bonus = 1.0 + min(0.22, (track_count - 1) * 0.018)
    quality_score = (quality / 100.0) * 9.0
    momentum_score = min(1.0, momentum / 100.0) * 5.0
    regional_score = min(8.0, _safe_float(regional.get("regional_score")) * 0.75)

    points = (
        (units_score + stream_score) * max(0.25, strength) * age_factor * track_bonus
        + catalog_score
        + sales_mix_bonus
        + quality_score
        + momentum_score
        + regional_score
    )
    return {
        "formula_version": FORMULA_VERSION,
        "points": round(max(0.0, points), 4),
        "eligible": True,
        "album_units": round(weekly_units, 4),
        "pure_album_sales": pure_sales,
        "track_equivalent_album_units": round(tea, 4),
        "streaming_equivalent_album_units": round(sea, 4),
        "global_weekly_streams": weekly,
        "global_total_streams": total,
        "units_score": round(units_score, 4),
        "stream_score": round(stream_score, 4),
        "sales_mix_bonus": round(sales_mix_bonus, 4),
        "regional_score": round(regional_score, 4),
        "release_age_weeks": age_weeks,
        "release_age_factor": round(age_factor, 4),
        "primary_market": regional.get("primary_market"),
        "top_markets": regional.get("top_markets") or [],
        "active_markets": regional.get("active_markets") or 0,
    }


def artist100_components(artist_ent: Dict[str, Any], recent_releases: List[Dict[str, Any]], *, strength: float = 1.0) -> Dict[str, Any]:
    artist_ent = artist_ent or {}
    listeners = _safe_float(artist_ent.get("current_monthly_listeners") or artist_ent.get("monthly_listeners") or 0)
    momentum = _safe_float(artist_ent.get("listener_momentum") or 0)
    hype = _safe_float(artist_ent.get("hype") or 0)
    fame = _safe_float(artist_ent.get("fame") or 0)
    weekly_total = sum(weekly_streams(r) for r in (recent_releases or []))
    total_sales = sum(song_sales_units(r) + album_pure_sales(r) for r in (recent_releases or []))
    regional_pop = artist_ent.get("regional_popularity") or {}
    active_markets = sum(1 for m in OFFICIAL_MARKETS if _safe_float(regional_pop.get(m)) >= 1.0)
    primary = artist_ent.get("primary_market")
    regional_weekly = artist_ent.get("regional_weekly_streams") or {}
    top = market_top_markets(regional_weekly, limit=5) if any(clean_market_streams(regional_weekly).values()) else []

    has_recent = any(str(r.get("release_type") or "").lower() in {"single", "ep", "album"} and weekly_streams(r) > 0 for r in (recent_releases or [])[:8])
    listeners_score = _log_points(listeners, scale=20.0)
    weekly_score = _log_points(weekly_total, scale=15.5)
    sales_score = min(15.0, _log_points(total_sales, scale=5.0, offset=1.0)) if total_sales else 0.0
    regional_score = min(10.0, active_markets * 0.9 + sum(_safe_float(regional_pop.get(m)) for m in OFFICIAL_MARKETS) / 120.0)
    momentum_score = min(1.0, momentum / 100.0) * 10.0
    hype_score = min(1.0, hype / 100.0) * 6.0
    fame_score = min(1.0, fame / 100.0) * 5.0
    activity_bonus = 4.0 if has_recent else 0.0
    points = (listeners_score + weekly_score) * max(0.25, strength) + sales_score + regional_score + momentum_score + hype_score + fame_score + activity_bonus
    return {
        "formula_version": FORMULA_VERSION,
        "points": round(max(0.0, points), 4),
        "monthly_listeners": int(listeners),
        "global_weekly_streams": int(weekly_total),
        "sales_activity": int(total_sales),
        "active_markets": active_markets,
        "primary_market": primary or (top[0]["market"] if top else None),
        "top_markets": top,
        "listeners_score": round(listeners_score, 4),
        "weekly_score": round(weekly_score, 4),
        "sales_score": round(sales_score, 4),
        "regional_score": round(regional_score, 4),
    }
