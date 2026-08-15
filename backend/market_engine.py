"""Market Foundation V1.5 — regional gameplay helpers.

This module is intentionally framework-free: no FastAPI, no database handle and
no import from ``server.py``. Routers/world systems call these pure helpers so
regional logic can grow without turning server.py or one giant module into the
whole game.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

import game_core

OFFICIAL_MARKETS: List[str] = list(game_core.OFFICIAL_MARKETS)

# Genre/scene affinity. These are soft nudges, not hard locks. They make a
# release feel like it has a natural starting geography before marketing kicks in.
GENRE_MARKET_AFFINITY: Dict[str, Dict[str, float]] = {
    "Latin": {"Latin America": 2.4, "Brazil": 1.5, "USA": 1.2, "Europe": 1.1},
    "Reggaeton": {"Latin America": 2.8, "USA": 1.35, "Brazil": 1.15, "Europe": 1.05},
    "Funk": {"Brazil": 2.7, "Latin America": 1.45, "Europe": 1.05},
    "Afrobeat": {"Africa": 2.8, "UK": 1.35, "Europe": 1.2, "USA": 1.1},
    "Country": {"USA": 2.8, "Canada": 1.35, "Oceania": 1.1},
    "Dance": {"Europe": 1.9, "UK": 1.35, "Oceania": 1.15, "USA": 1.1},
    "Electronic": {"Europe": 2.0, "UK": 1.25, "Japan": 1.1, "USA": 1.05},
    "K-Pop": {"South Korea": 3.0, "Japan": 1.75, "Asia": 1.55, "USA": 1.15},
    "J-Pop": {"Japan": 3.0, "Asia": 1.5, "South Korea": 1.15},
    "Pop": {"USA": 1.35, "UK": 1.25, "Europe": 1.2, "Canada": 1.1, "Oceania": 1.05},
    "R&B": {"USA": 1.6, "UK": 1.25, "Canada": 1.1, "Africa": 1.05},
    "Hip-Hop": {"USA": 1.75, "Canada": 1.15, "UK": 1.15, "Latin America": 1.05},
    "Rap": {"USA": 1.75, "Canada": 1.15, "UK": 1.15, "Latin America": 1.05},
    "Trap": {"USA": 1.55, "Latin America": 1.45, "Brazil": 1.2, "Europe": 1.05},
    "Rock": {"USA": 1.3, "UK": 1.3, "Europe": 1.25, "Brazil": 1.1, "Oceania": 1.1},
    "Alternative": {"USA": 1.25, "UK": 1.3, "Europe": 1.25, "Canada": 1.1},
    "Soul": {"USA": 1.55, "UK": 1.2, "Europe": 1.05, "Africa": 1.05},
}

MARKET_BREAKTHROUGH_THRESHOLDS: Tuple[float, ...] = (1.0, 5.0, 10.0, 25.0, 50.0)


def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    try:
        v = float(value)
        if v != v:  # NaN
            v = 0.0
    except Exception:
        v = 0.0
    return max(lo, min(hi, v))


def clean_market_map(existing: Optional[Dict[str, Any]] = None, *, default: float = 0.0) -> Dict[str, float]:
    """Return a map containing every official market and no legacy/invalid keys."""
    out: Dict[str, float] = {}
    existing = existing or {}
    for market in OFFICIAL_MARKETS:
        out[market] = round(clamp(existing.get(market, default)), 4)
    return out


def clean_count_market_map(existing: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    """Return every official market as a non-negative integer count map."""
    out: Dict[str, int] = {}
    existing = existing or {}
    for market in OFFICIAL_MARKETS:
        try:
            v = int(float(existing.get(market, 0) or 0))
        except Exception:
            v = 0
        out[market] = max(0, v)
    return out


def normalize_markets(values: Iterable[Any] | None) -> List[str]:
    return game_core.normalize_markets(values or [])


def market_for_country_or_region(country: Optional[str], region: Optional[str] = None) -> Optional[str]:
    raw = (country or "").strip()
    if raw in OFFICIAL_MARKETS:
        return raw
    if raw in ("United States", "US", "U.S."):
        return "USA"
    if raw in ("England", "Scotland", "Wales"):
        return "UK"
    if raw in ("South Korea", "Korea"):
        return "South Korea"
    if raw in ("Australia", "New Zealand"):
        return "Oceania"
    if raw in ("Mexico", "Puerto Rico", "Colombia", "Argentina", "Chile", "Peru", "Dominican Republic", "Cuba"):
        return "Latin America"
    if raw in ("Nigeria", "South Africa", "Ghana", "Kenya", "Egypt"):
        return "Africa"
    if raw in ("France", "Germany", "Spain", "Italy", "Sweden", "Netherlands", "Portugal"):
        return "Europe"
    if raw in ("Indonesia", "Philippines", "India", "Thailand", "China"):
        return "Asia"
    if raw == "Barbados":
        # Caribbean artists usually start near the US/UK/Latin axis; choose USA as
        # the strongest single official market while affinity/reach fills the rest.
        return "USA"
    if region:
        expanded = normalize_markets([region])
        if expanded:
            return expanded[0]
    return None


def _genre_affinity(genre: Optional[str]) -> Dict[str, float]:
    g = (genre or "Pop").strip()
    # Handle broad roster strings such as "Latin Urban" or "Hip-Hop/Rap".
    for key, value in GENRE_MARKET_AFFINITY.items():
        if key.lower() == g.lower() or key.lower() in g.lower():
            return value
    if "k-pop" in g.lower() or "kpop" in g.lower():
        return GENRE_MARKET_AFFINITY["K-Pop"]
    if "j-pop" in g.lower() or "jpop" in g.lower():
        return GENRE_MARKET_AFFINITY["J-Pop"]
    if "latin" in g.lower():
        return GENRE_MARKET_AFFINITY["Latin"]
    return GENRE_MARKET_AFFINITY.get("Pop", {})


def _reach_map(entity: Dict[str, Any]) -> Dict[str, float]:
    """Return a 0..100-ish reach map from an artist/NPC document."""
    reach = entity.get("market_reach_initial") or entity.get("regional_popularity") or {}
    clean = clean_market_map(reach)
    if any(v > 0 for v in clean.values()):
        return clean

    # Player at career start has all-zero regional_popularity. Keep them tiny,
    # but use home market as context so their first local movement feels local.
    home = entity.get("home_market") or market_for_country_or_region(entity.get("country"), entity.get("region")) or "USA"
    clean[home] = 12.0
    for market, mult in _genre_affinity(entity.get("primary_genre") or entity.get("main_genre") or entity.get("genre")).items():
        clean[market] = max(clean.get(market, 0.0), 6.0 * float(mult))
    return clean


def build_market_weights(
    artist: Dict[str, Any],
    release: Optional[Dict[str, Any]] = None,
    *,
    marketing_regions: Optional[Iterable[Any]] = None,
    marketing_market_multipliers: Optional[Dict[str, Any]] = None,
    featured_market_reaches: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, float]:
    """Build soft market weights for a release.

    Inputs intentionally mirror existing game documents. The output is not a
    percentage yet; call ``normalize_weights`` or a distribute function next.
    """
    release = release or {}
    weights: Dict[str, float] = {m: 1.0 for m in OFFICIAL_MARKETS}
    reach = _reach_map(artist)
    home = artist.get("home_market") or market_for_country_or_region(artist.get("country"), artist.get("region")) or "USA"
    genre = release.get("genre") or artist.get("primary_genre") or artist.get("main_genre") or artist.get("genre") or "Pop"

    for m in OFFICIAL_MARKETS:
        # Reach/popularity drives baseline. 0 -> still a tiny long tail; 100 -> strong base.
        weights[m] += (reach.get(m, 0.0) / 16.0)

    if home in weights:
        weights[home] += 2.5

    for market, mult in _genre_affinity(genre).items():
        if market in weights:
            weights[market] *= float(mult)

    paid_multipliers = {
        market: max(1.0, float(value or 1.0))
        for market, value in (marketing_market_multipliers or {}).items()
        if market in OFFICIAL_MARKETS
    }
    targets = normalize_markets(marketing_regions if marketing_regions is not None else release.get("marketing_regions"))
    if paid_multipliers:
        # Canonical campaign model: the market share follows this week's paid
        # reach, not every market that was ever selected on the release.
        for m in list(weights):
            if m in paid_multipliers:
                weights[m] *= paid_multipliers[m]
            else:
                weights[m] *= 0.72
    elif targets:
        # Legacy D5.4 saves keep their historical regional weighting.
        target_count = max(1, len(targets))
        for m in list(weights):
            if m in targets:
                weights[m] *= 2.35 + min(0.55, 1.0 / target_count)
            else:
                weights[m] *= 0.62

    # Feats open markets. Their reach is additive so a strong K-pop/Latin/Afro
    # feature can pull a player into markets they have not built yet.
    for feat_reach in featured_market_reaches or []:
        clean = clean_market_map(feat_reach)
        if not any(clean.values()):
            continue
        for m, v in clean.items():
            weights[m] += (float(v) / 18.0)

    # Safety floor.
    return {m: max(0.05, float(weights.get(m, 0.05))) for m in OFFICIAL_MARKETS}


def normalize_weights(weights: Dict[str, Any]) -> Dict[str, float]:
    cleaned = {m: max(0.0, float((weights or {}).get(m, 0.0) or 0.0)) for m in OFFICIAL_MARKETS}
    total = sum(cleaned.values())
    if total <= 0:
        return {m: 1.0 / len(OFFICIAL_MARKETS) for m in OFFICIAL_MARKETS}
    return {m: cleaned[m] / total for m in OFFICIAL_MARKETS}


def distribute_streams(total_streams: float, weights: Dict[str, Any]) -> Dict[str, int]:
    total = max(0, int(round(float(total_streams or 0))))
    if total <= 0:
        return {m: 0 for m in OFFICIAL_MARKETS}
    norm = normalize_weights(weights)
    out = {m: int(total * norm[m]) for m in OFFICIAL_MARKETS}
    # Preserve exact total after integer rounding by giving remainder to top weights.
    diff = total - sum(out.values())
    if diff:
        ranked = sorted(OFFICIAL_MARKETS, key=lambda m: norm[m], reverse=True)
        step = 1 if diff > 0 else -1
        for idx in range(abs(diff)):
            m = ranked[idx % len(ranked)]
            out[m] = max(0, out[m] + step)
    return out


def distribute_player_release_streams(
    release: Dict[str, Any],
    artist: Dict[str, Any],
    weekly_streams: int,
    *,
    marketing_regions: Optional[Iterable[Any]] = None,
    marketing_market_multipliers: Optional[Dict[str, Any]] = None,
    featured_market_reaches: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, int]:
    weights = build_market_weights(
        artist,
        release,
        marketing_regions=(release.get("marketing_regions") if marketing_regions is None else marketing_regions),
        marketing_market_multipliers=marketing_market_multipliers,
        featured_market_reaches=featured_market_reaches,
    )
    return distribute_streams(weekly_streams, weights)


def distribute_npc_release_streams(npc: Dict[str, Any], weekly_streams: int, *, release: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    weights = build_market_weights(npc, release or {"genre": npc.get("main_genre") or npc.get("genre")})
    return distribute_streams(weekly_streams, weights)


def merge_market_totals(existing: Optional[Dict[str, Any]], weekly: Dict[str, Any]) -> Dict[str, int]:
    prev = {m: int(float((existing or {}).get(m, 0) or 0)) for m in OFFICIAL_MARKETS}
    for m in OFFICIAL_MARKETS:
        prev[m] = max(0, prev[m] + int(float((weekly or {}).get(m, 0) or 0)))
    return prev


def top_markets(streams_by_market: Dict[str, Any], *, limit: int = 5) -> List[Dict[str, Any]]:
    pairs = []
    total = sum(max(0, float(v or 0)) for v in (streams_by_market or {}).values())
    for market in OFFICIAL_MARKETS:
        streams = int(float((streams_by_market or {}).get(market, 0) or 0))
        if streams > 0:
            pairs.append({
                "market": market,
                "streams": streams,
                "share": round(streams / total, 4) if total else 0.0,
            })
    pairs.sort(key=lambda x: x["streams"], reverse=True)
    return pairs[:limit]


def estimate_regional_listeners(
    existing: Optional[Dict[str, Any]],
    weekly_streams_by_market: Dict[str, Any],
    *,
    replay_value: float = 1.0,
) -> Dict[str, int]:
    """Update market listeners conservatively from weekly market streams.

    This is not displayed as a final Streamify stats UI yet; it gives future
    Streamify/Billbowl/Space systems a stable market-aware audience base.
    """
    rv = max(0.6, min(1.8, float(replay_value or 1.0)))
    out: Dict[str, int] = {}
    existing = existing or {}
    for market in OFFICIAL_MARKETS:
        prev = max(0.0, float(existing.get(market, 0) or 0))
        streams = max(0.0, float((weekly_streams_by_market or {}).get(market, 0) or 0))
        # Weekly streams roughly convert to unique listeners, then old temporary
        # attention fades. Local audience should grow slowly, not jump globally.
        new_unique = streams / (2.4 * rv)
        out[market] = int(max(0.0, prev * 0.86 + new_unique))
    return out



def distribute_canonical_listeners(
    total_listeners: int,
    weekly_streams_by_market: Dict[str, Any],
    *,
    previous_listeners: Optional[Dict[str, Any]] = None,
    regional_popularity: Optional[Dict[str, Any]] = None,
    home_market: Optional[str] = None,
) -> Dict[str, int]:
    """Distribute the Listener Agent's one global audience total.

    The Market Engine no longer creates a second independent listener count.
    It only allocates the canonical global number using current consumption,
    prior market audience and regional popularity, with exact reconciliation.
    """
    total = max(0, int(total_listeners or 0))
    if total <= 0:
        return {m: 0 for m in OFFICIAL_MARKETS}
    streams = clean_count_market_map(weekly_streams_by_market)
    previous = clean_count_market_map(previous_listeners)
    popularity = clean_market_map(regional_popularity)
    stream_total = sum(streams.values())
    previous_total = sum(previous.values())
    weights: Dict[str, float] = {}
    for market in OFFICIAL_MARKETS:
        current_share = streams[market] / stream_total if stream_total else 0.0
        prior_share = previous[market] / previous_total if previous_total else 0.0
        popularity_share = popularity[market] / max(1.0, sum(popularity.values()))
        weight = current_share * 0.62 + prior_share * 0.26 + popularity_share * 0.10
        if market == (home_market or ""):
            weight += 0.02
        weights[market] = max(0.0001, weight)
    return distribute_streams(total, weights)

def apply_market_performance(
    artist: Dict[str, Any],
    weekly_streams_by_market: Dict[str, Any],
    *,
    marketing_regions: Optional[Iterable[Any]] = None,
    home_market: Optional[str] = None,
    canonical_monthly_listeners: Optional[int] = None,
) -> Dict[str, Any]:
    """Update regional popularity/listeners maps from one week of performance."""
    prev_pop = clean_market_map(artist.get("regional_popularity") or {})
    previous_listeners = artist.get("regional_listeners") or artist.get("listeners_by_market") or {}
    total = sum(max(0.0, float(v or 0)) for v in (weekly_streams_by_market or {}).values())
    targets = set(normalize_markets(marketing_regions))
    home = home_market or artist.get("home_market") or "USA"

    new_pop = dict(prev_pop)
    deltas: Dict[str, float] = {m: 0.0 for m in OFFICIAL_MARKETS}
    for market in OFFICIAL_MARKETS:
        streams = max(0.0, float((weekly_streams_by_market or {}).get(market, 0) or 0))
        share = streams / total if total else 0.0
        current = prev_pop.get(market, 0.0)
        if streams > 0:
            abs_gain = min(1.45, math.log10(streams + 10) / 4.6)
            share_gain = min(0.65, share * max(0.10, min(0.65, total / 220_000.0)))
            targeted = 0.10 if market in targets else 0.0
            home_lift = 0.05 if market == home else 0.0
            gain = (abs_gain * 0.34) + share_gain + targeted + home_lift
            # Diminishing returns as the market gets saturated.
            gain *= max(0.25, 1.0 - (current / 135.0))
        else:
            # Gentle decay: markets do not vanish quickly, they cool down.
            gain = -0.025 if current > 0.35 else 0.0
        new_val = round(clamp(current + gain), 4)
        deltas[market] = round(new_val - current, 4)
        new_pop[market] = new_val

    if canonical_monthly_listeners is None:
        regional_listeners = estimate_regional_listeners(previous_listeners, weekly_streams_by_market)
    else:
        regional_listeners = distribute_canonical_listeners(
            int(canonical_monthly_listeners),
            weekly_streams_by_market,
            previous_listeners=previous_listeners,
            regional_popularity=new_pop,
            home_market=home,
        )
    top = top_markets(weekly_streams_by_market, limit=5)
    return {
        "regional_popularity": new_pop,
        "regional_popularity_delta": deltas,
        "regional_listeners": regional_listeners,
        "regional_weekly_streams": {m: int(float((weekly_streams_by_market or {}).get(m, 0) or 0)) for m in OFFICIAL_MARKETS},
        "top_markets": top,
        "primary_market": top[0]["market"] if top else None,
    }


def breakthrough_events(
    previous_popularity: Dict[str, Any],
    updated_popularity: Dict[str, Any],
    weekly_streams_by_market: Dict[str, Any],
    *,
    total_weekly_streams: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Return compact market event descriptors for event_logs/weekly reports."""
    events: List[Dict[str, Any]] = []
    prev = clean_market_map(previous_popularity)
    curr = clean_market_map(updated_popularity)
    total = int(total_weekly_streams if total_weekly_streams is not None else sum(weekly_streams_by_market.values()))
    tops = top_markets(weekly_streams_by_market, limit=5)
    if tops:
        top = tops[0]
        if total >= 1_500 and top["share"] >= 0.45:
            events.append({"kind": "local_buzz", "market": top["market"], "streams": top["streams"], "share": top["share"]})
        if top["streams"] >= 30_000 and top["share"] >= 0.25:
            events.append({"kind": "regional_hit", "market": top["market"], "streams": top["streams"], "share": top["share"]})
    active_markets = sum(1 for m in OFFICIAL_MARKETS if int(float((weekly_streams_by_market or {}).get(m, 0) or 0)) >= max(2500, total * 0.05))
    if total >= 100_000 and active_markets >= 4:
        events.append({"kind": "global_breakout", "market": "Global", "streams": total, "active_markets": active_markets})
    for market in OFFICIAL_MARKETS:
        for threshold in MARKET_BREAKTHROUGH_THRESHOLDS:
            if prev.get(market, 0.0) < threshold <= curr.get(market, 0.0):
                events.append({"kind": "market_breakthrough", "market": market, "threshold": threshold})
                break
    # Avoid flooding event_logs; one or two market events per week is enough.
    priority = {"global_breakout": 0, "market_breakthrough": 1, "regional_hit": 2, "local_buzz": 3}
    events.sort(key=lambda e: priority.get(e["kind"], 9))
    return events[:2]


def market_summary_payload(weekly_streams_by_market: Dict[str, Any], artist: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    total = int(sum(max(0, int(float(v or 0))) for v in (weekly_streams_by_market or {}).values()))
    return {
        "global_streams": total,
        "top_markets": top_markets(weekly_streams_by_market, limit=5),
        "regional_popularity": clean_market_map((artist or {}).get("regional_popularity") or {}) if artist else None,
        "regional_listeners": clean_count_market_map((artist or {}).get("regional_listeners") or {}) if artist else None,
    }
