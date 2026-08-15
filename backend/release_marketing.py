"""Canonical release marketing model.

Sprint 3.0D5.5A separates three concepts that used to overlap:

* release campaigns buy paid reach in selected markets;
* playlist pitches remain owned by Streamify;
* promoted Space posts remain post-level social actions.

The model deliberately buys exposure, not success. Conversion and retention stay
under the Core Reality Engine, so a weak release can waste a large budget while
a strong unknown release can use paid discovery to establish a new market.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional
import hashlib
import math
import uuid

import game_core
import economy_catalog

MARKETING_MODEL_VERSION = "3.0D5.5D-release-marketing-v3"
OFFICIAL_MARKETS: List[str] = list(game_core.OFFICIAL_MARKETS)

# Cost of a STANDARD campaign in one market. These values are intentionally
# market-specific: USA is more expensive than Canada/Oceania, while Brazil is
# exactly 30k so Brazil + USA quotes 67k at the standard tier.
STANDARD_MARKET_COSTS: Dict[str, int] = {
    key: int(value)
    for key, value in (
        economy_catalog.pricing_value(("release_marketing", "standard_market_costs"), {}) or {}
    ).items()
}

# Paid reach per currency unit before tier efficiency and saturation. Expensive
# markets generally buy fewer impressions per dollar because competition is
# higher; this does not change the release's organic conversion quality.
MARKET_REACH_PER_DOLLAR: Dict[str, float] = {
    "USA": 8.5,
    "Canada": 10.5,
    "UK": 9.5,
    "Brazil": 14.0,
    "Latin America": 13.0,
    "Europe": 9.2,
    "Africa": 15.0,
    "Asia": 10.0,
    "Japan": 8.8,
    "South Korea": 9.0,
    "Oceania": 10.8,
}

CAMPAIGN_LEVELS: Dict[str, Dict[str, Any]] = {
    "none": {
        "id": "none",
        "label": "Sem campanha",
        "cost_multiplier": 0.0,
        "reach_efficiency": 0.0,
        "duration_weeks": 0,
        "saturation_gain": 0.0,
        "conversion_multiplier": 1.0,
        "risk": "Sem investimento pago. O lançamento depende do alcance orgânico.",
    },
    "light": {
        "id": "light",
        "label": "Campanha Light",
        "cost_multiplier": 0.15,
        "reach_efficiency": 0.92,
        "duration_weeks": 1,
        "saturation_gain": 4.0,
        "conversion_multiplier": 1.00,
        "risk": "Baixo alcance e baixo risco financeiro. Útil para testar um mercado.",
    },
    "targeted": {
        "id": "targeted",
        "label": "Campanha Direcionada",
        "cost_multiplier": 0.45,
        "reach_efficiency": 1.04,
        "duration_weeks": 2,
        "saturation_gain": 7.0,
        "conversion_multiplier": 1.015,
        "risk": "Investimento focado. O retorno depende do fit e da qualidade do lançamento.",
    },
    "standard": {
        "id": "standard",
        "label": "Campanha Padrão",
        "cost_multiplier": 1.0,
        "reach_efficiency": 1.00,
        "duration_weeks": 3,
        "saturation_gain": 12.0,
        "conversion_multiplier": 1.025,
        "risk": "Alcance relevante. Uma faixa fraca pode gerar pico pago e queda rápida.",
    },
    "heavy": {
        "id": "heavy",
        "label": "Campanha Pesada",
        "cost_multiplier": 2.0,
        "reach_efficiency": 0.92,
        "duration_weeks": 4,
        "saturation_gain": 19.0,
        "conversion_multiplier": 1.04,
        "risk": "Alto investimento. Repetição excessiva aumenta saturação e reduz eficiência.",
    },
    "massive": {
        "id": "massive",
        "label": "Campanha Massiva",
        "cost_multiplier": 5.0,
        "reach_efficiency": 0.78,
        "duration_weeks": 5,
        "saturation_gain": 32.0,
        "conversion_multiplier": 1.055,
        "risk": "Escala máxima e risco financeiro extremo. Não compra viralização nem retenção.",
    },
}

# The catalog owns shared price multipliers; reach/conversion behavior remains
# in this domain module. This keeps economy balancing centralized without
# moving marketing gameplay into a giant generic service.
_CATALOG_LEVEL_MULTIPLIERS = economy_catalog.pricing_value(
    ("release_marketing", "level_cost_multipliers"), {}
) or {}
for _level_id, _multiplier in _CATALOG_LEVEL_MULTIPLIERS.items():
    if _level_id in CAMPAIGN_LEVELS:
        CAMPAIGN_LEVELS[_level_id]["cost_multiplier"] = float(_multiplier)

# Old clients/saves can still send these IDs. They are normalized into the new
# intensity model instead of recreating the old permanent stream multiplier.
LEGACY_LEVEL_ALIASES: Dict[str, str] = {
    "viral_push": "heavy",
    "major": "massive",
}


def clamp(value: Any, low: float = 0.0, high: float = 100.0) -> float:
    try:
        number = float(value or 0.0)
    except Exception:
        number = 0.0
    return max(low, min(high, number))


def normalize_level(level: Any) -> str:
    key = str(level or "none").strip().lower()
    key = LEGACY_LEVEL_ALIASES.get(key, key)
    return key if key in CAMPAIGN_LEVELS else "none"


def normalize_markets(values: Iterable[Any]) -> List[str]:
    return game_core.normalize_markets(values)


def market_familiarity(artist: Optional[Mapping[str, Any]], market: str) -> float:
    artist = artist or {}
    regional = artist.get("regional_popularity") or artist.get("market_strength") or {}
    value = 0.0
    if isinstance(regional, Mapping):
        value = clamp(regional.get(market), 0.0, 100.0)
    home = str(artist.get("home_market") or "")
    if market == home:
        value = max(value, 12.0)
    return round(value, 2)


def _campaign_curve(duration: int) -> List[float]:
    if duration <= 0:
        return []
    # Front-loaded but never one-and-done. Normalized to exactly 1.0.
    raw = [math.exp(-0.52 * index) for index in range(duration)]
    total = sum(raw) or 1.0
    return [value / total for value in raw]


def _saturation_factor(saturation: Any) -> float:
    # 0 saturation = full efficiency. 100 still leaves a discovery floor so a
    # campaign never produces literal zero reach, but it can become wasteful.
    sat = clamp(saturation, 0.0, 100.0)
    return round(max(0.30, 1.0 - sat / 125.0), 4)


def campaign_quote(
    *,
    level: Any,
    markets: Iterable[Any],
    artist: Optional[Mapping[str, Any]] = None,
    release: Optional[Mapping[str, Any]] = None,
    balance: Optional[float] = None,
) -> Dict[str, Any]:
    normalized_level = normalize_level(level)
    cfg = dict(CAMPAIGN_LEVELS[normalized_level])
    normalized_markets = normalize_markets(markets)
    if normalized_level == "none":
        normalized_markets = []

    saturation_map = dict((release or {}).get("marketing_saturation_by_market") or {})
    market_rows: List[Dict[str, Any]] = []
    total_cost = 0
    total_reach = 0
    weighted_familiarity = 0.0

    for market in normalized_markets:
        standard_cost = int(STANDARD_MARKET_COSTS[market])
        cost = int(round(standard_cost * float(cfg["cost_multiplier"])))
        saturation_before = clamp(saturation_map.get(market), 0.0, 100.0)
        saturation_factor = _saturation_factor(saturation_before)
        paid_reach = int(round(
            cost
            * float(MARKET_REACH_PER_DOLLAR[market])
            * float(cfg["reach_efficiency"])
            * saturation_factor
        ))
        familiarity = market_familiarity(artist, market)
        # Awareness helps conversion but never blocks discovery. The Core will
        # still apply release quality, replay, hook and fit later.
        discovery_factor = round(0.62 + (familiarity / 100.0) * 0.38, 4)
        projected_trials = int(round(paid_reach * discovery_factor * 0.12))
        saturation_after = clamp(
            saturation_before + float(cfg["saturation_gain"]), 0.0, 100.0
        )
        market_rows.append({
            "market": market,
            "standard_cost": standard_cost,
            "cost": cost,
            "paid_reach": paid_reach,
            "familiarity": familiarity,
            "discovery_factor": discovery_factor,
            "projected_trials": projected_trials,
            "saturation_before": round(saturation_before, 2),
            "saturation_after": round(saturation_after, 2),
        })
        total_cost += cost
        total_reach += paid_reach
        weighted_familiarity += familiarity * max(1, paid_reach)

    if total_reach > 0:
        average_familiarity = weighted_familiarity / total_reach
    else:
        average_familiarity = 0.0

    if not normalized_markets and normalized_level != "none":
        risk_code = "markets_required"
    elif average_familiarity < 8 and normalized_level in {"heavy", "massive"}:
        risk_code = "high_discovery_risk"
    elif any(row["saturation_before"] >= 55 for row in market_rows):
        risk_code = "saturation_risk"
    elif normalized_level in {"heavy", "massive"}:
        risk_code = "high_financial_risk"
    else:
        risk_code = "balanced"

    affordable = None if balance is None else float(balance) >= float(total_cost)
    return {
        "version": MARKETING_MODEL_VERSION,
        "campaign_level": normalized_level,
        "campaign": cfg,
        "selected_markets": normalized_markets,
        "market_costs": market_rows,
        "total_cost": int(total_cost),
        "duration_weeks": int(cfg["duration_weeks"]),
        "estimated_paid_reach": int(total_reach),
        "average_familiarity": round(average_familiarity, 2),
        "risk_code": risk_code,
        "risk": cfg["risk"],
        "can_afford": affordable,
        "balance_after": None if balance is None else round(float(balance) - total_cost, 2),
    }


def build_campaign_record(
    *,
    release: Mapping[str, Any],
    artist: Mapping[str, Any],
    level: Any,
    markets: Iterable[Any],
    current_week: int,
    request_id: Optional[str] = None,
    funding_source: str = "artist",
) -> Dict[str, Any]:
    quote = campaign_quote(level=level, markets=markets, artist=artist, release=release)
    if quote["campaign_level"] == "none":
        raise ValueError("Selecione uma campanha paga.")
    if not quote["selected_markets"]:
        raise ValueError("Selecione ao menos um mercado para a campanha.")

    release_week = int(release.get("release_week") or current_week)
    status = str(release.get("status") or "released")
    if status == "scheduled" and current_week < release_week:
        # Campaigns selected for a scheduled project begin with the release's
        # first commercial period. Separate pre-release campaigns can be added
        # later without letting a launch campaign expire before music exists.
        phase = "launch"
        effective_start_week = release_week
    elif current_week <= release_week:
        phase = "launch"
        effective_start_week = current_week
    else:
        phase = "post_release"
        effective_start_week = current_week

    duration = int(quote["duration_weeks"])
    normalized_request_id = str(request_id or "").strip()
    campaign_id = (
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"rising-star-campaign:{normalized_request_id}"))
        if normalized_request_id
        else str(uuid.uuid4())
    )
    curve = _campaign_curve(duration)
    reach_by_market = {
        row["market"]: int(row["paid_reach"])
        for row in quote["market_costs"]
    }
    saturation_before = {
        row["market"]: float(row["saturation_before"])
        for row in quote["market_costs"]
    }
    saturation_after = {
        row["market"]: float(row["saturation_after"])
        for row in quote["market_costs"]
    }
    return {
        "id": campaign_id,
        "request_id": str(normalized_request_id or campaign_id),
        "artist_id": str(release.get("artist_id") or artist.get("id") or ""),
        "release_id": str(release.get("id") or ""),
        "release_title": str(release.get("title") or ""),
        "model_version": MARKETING_MODEL_VERSION,
        "level": quote["campaign_level"],
        "label": quote["campaign"]["label"],
        "phase": phase,
        "selected_markets": list(quote["selected_markets"]),
        "market_costs": list(quote["market_costs"]),
        "cost": int(quote["total_cost"]),
        "artist_funding": int(quote["total_cost"]) if funding_source == "artist" else 0,
        "label_funding": 0,
        "funding_source": funding_source,
        "start_week": int(effective_start_week),
        "end_week": int(effective_start_week + max(0, duration - 1)),
        "duration_weeks": duration,
        "reach_curve": curve,
        "paid_reach_total": int(quote["estimated_paid_reach"]),
        "paid_reach_by_market": reach_by_market,
        "conversion_multiplier": float(quote["campaign"]["conversion_multiplier"]),
        "saturation_before": saturation_before,
        "saturation_after": saturation_after,
        "risk_code": quote["risk_code"],
        "risk": quote["risk"],
        "status": "active",
        "attributed_streams": 0,
        "attributed_listeners": 0,
        "weekly_reports": [],
    }


def active_campaign_effect(
    release: Mapping[str, Any],
    artist: Optional[Mapping[str, Any]],
    current_week: int,
) -> Dict[str, Any]:
    campaigns = [
        dict(item) for item in (release.get("campaigns") or [])
        if isinstance(item, Mapping) and item.get("model_version") == MARKETING_MODEL_VERSION
    ]
    active: List[Dict[str, Any]] = []
    market_reach: Dict[str, float] = {market: 0.0 for market in OFFICIAL_MARKETS}
    total_reach = 0.0
    weighted_conversion = 0.0

    for campaign in campaigns:
        start = int(campaign.get("start_week") or 0)
        duration = max(1, int(campaign.get("duration_weeks") or 1))
        index = int(current_week) - start
        if index < 0 or index >= duration:
            continue
        curve = list(campaign.get("reach_curve") or _campaign_curve(duration))
        share = float(curve[index] if index < len(curve) else 0.0)
        campaign_reach = 0.0
        for market, raw_reach in dict(campaign.get("paid_reach_by_market") or {}).items():
            if market not in market_reach:
                continue
            weekly_reach = max(0.0, float(raw_reach or 0.0) * share)
            market_reach[market] += weekly_reach
            campaign_reach += weekly_reach
        if campaign_reach <= 0:
            continue
        total_reach += campaign_reach
        weighted_conversion += campaign_reach * float(campaign.get("conversion_multiplier") or 1.0)
        active.append({
            "id": campaign.get("id"),
            "level": campaign.get("level"),
            "phase": campaign.get("phase"),
            "week_index": index,
            "weekly_reach": int(round(campaign_reach)),
            "share": round(share, 5),
        })

    if total_reach > 0:
        conversion_multiplier = weighted_conversion / total_reach
    else:
        conversion_multiplier = 1.0

    # Backward compatibility for D5.4 and older saves. Old campaigns used one
    # permanent spend/multiplier. We keep a bounded, decaying fallback rather
    # than deleting their effect or allowing an infinite permanent boost.
    legacy = False
    if total_reach <= 0 and not campaigns:
        old_spend = float(release.get("marketing_cost") or release.get("marketing_spend") or 0.0)
        old_regions = normalize_markets(release.get("marketing_regions") or [])
        age = max(0, int(current_week) - int(release.get("release_week") or current_week))
        if old_spend > 0 and age <= 5:
            legacy = True
            decay = max(0.18, 1.0 / (1.0 + age * 0.72))
            total_reach = min(45_000.0, old_spend * 0.65) * decay
            if not old_regions:
                old_regions = [str(artist.get("home_market") or "USA")] if artist else ["USA"]
            per_market = total_reach / max(1, len(old_regions))
            for market in old_regions:
                if market in market_reach:
                    market_reach[market] += per_market
            conversion_multiplier = min(1.18, float(release.get("campaign_stream_multiplier") or 1.0))

    clean_market_reach = {
        market: int(round(value)) for market, value in market_reach.items() if value > 0
    }
    return {
        "version": MARKETING_MODEL_VERSION,
        "active_campaigns": active,
        "active_campaign_ids": [str(item.get("id")) for item in active if item.get("id")],
        "paid_reach": int(round(total_reach)),
        "market_reach": clean_market_reach,
        "active_markets": list(clean_market_reach.keys()),
        "conversion_multiplier": round(max(0.85, min(1.10, conversion_multiplier)), 4),
        "legacy_fallback": legacy,
    }


def market_weight_multipliers(effect: Mapping[str, Any]) -> Dict[str, float]:
    reaches = dict(effect.get("market_reach") or {})
    total = sum(max(0.0, float(value or 0.0)) for value in reaches.values())
    if total <= 0:
        return {}
    out: Dict[str, float] = {}
    for market, raw in reaches.items():
        if market not in OFFICIAL_MARKETS:
            continue
        share = max(0.0, float(raw or 0.0)) / total
        # Paid reach concentrates distribution but retains a global tail.
        out[market] = round(1.0 + min(3.2, 0.8 + share * 4.2), 4)
    return out


def decayed_saturation(
    current: Mapping[str, Any],
    *,
    active_markets: Iterable[str],
) -> Dict[str, float]:
    active_set = set(normalize_markets(active_markets))
    out: Dict[str, float] = {}
    for market in OFFICIAL_MARKETS:
        value = clamp(current.get(market), 0.0, 100.0)
        decay = 0.94 if market in active_set else 0.86
        next_value = value * decay
        if next_value >= 0.25:
            out[market] = round(next_value, 2)
    return out


def campaign_result_report(
    *,
    effect: Mapping[str, Any],
    reach_profile: Mapping[str, Any],
    weekly_streams: int,
    streams_by_market: Mapping[str, Any],
    current_week: int,
) -> Dict[str, Any]:
    paid_reach = max(0.0, float(effect.get("paid_reach") or 0.0))
    total_reach = max(1.0, float(reach_profile.get("total_potential_reach") or paid_reach or 1.0))
    attribution_share = min(0.92, paid_reach / total_reach)
    attributed_streams = int(round(max(0, weekly_streams) * attribution_share))
    estimated_listeners = int(round(attributed_streams / 2.6))
    conversion = attributed_streams / max(1.0, paid_reach)
    if paid_reach <= 0:
        outcome = "inactive"
    elif conversion >= 0.12:
        outcome = "breakout"
    elif conversion >= 0.065:
        outcome = "promising"
    elif conversion >= 0.03:
        outcome = "mixed"
    else:
        outcome = "below_expectations"
    return {
        "week": int(current_week),
        "campaign_ids": list(effect.get("active_campaign_ids") or []),
        "paid_reach": int(round(paid_reach)),
        "attributed_streams": attributed_streams,
        "estimated_new_listeners": estimated_listeners,
        "conversion_rate": round(conversion, 5),
        "outcome": outcome,
        "streams_by_market": {
            market: int(float(value or 0))
            for market, value in (streams_by_market or {}).items()
            if market in set(effect.get("active_markets") or [])
        },
    }


def deterministic_request_id(*parts: Any) -> str:
    raw = "|".join(str(part or "") for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
