"""Canonical artist reality contract shared by Core and every system agent.

This module owns facts, not app-specific decisions:

* Main NPC identity and ``base_tier`` are immutable inside a save.
* Player career stage remains progressive and is owned by Core Reality Engine.
* Current commercial power is dynamic and may exceed an NPC's fixed base tier.
* Raw AAA/BBB roster labels are migration metadata only.

Streamify, Billbowl, Space, Events and other consumers may apply different
editorial rules, but they must start from the same canonical facts produced
here.  The module is pure and database-free so it cannot mutate a save.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, Mapping, Optional, Tuple


ARTIST_REALITY_CONTRACT_VERSION = "3.0D1.3-canonical-artist-reality-v1"

BASE_TIERS: Tuple[str, ...] = (
    "emerging",
    "mid",
    "big",
    "established",
    "superstar",
    "legend",
)

BASE_TIER_LABELS: Dict[str, str] = {
    "emerging": "Emerging",
    "mid": "Mid",
    "big": "Big",
    "established": "Established",
    "superstar": "Superstar",
    "legend": "Legend",
}

BASE_TIER_WEIGHTS: Dict[str, int] = {
    "emerging": 20,
    "mid": 38,
    "big": 55,
    "established": 72,
    "superstar": 86,
    "legend": 100,
}

# Compatibility only. New runtime code persists ``base_tier`` and must not
# infer career truth independently from these raw roster labels.
RAW_TIER_COMPATIBILITY: Dict[str, str] = {
    "AAA+++": "legend",
    "AAA++": "legend",
    "AAA+": "superstar",
    "AAA": "superstar",
    "BBB+++": "established",
    "BBB++": "big",
    "BBB+": "big",
    "AA": "mid",
    "A": "mid",
    "B": "emerging",
    "C": "emerging",
}

ALIASES: Dict[str, str] = {
    "icon": "legend",
    "legendary": "legend",
    "star": "superstar",
    "mainstream": "established",
    "major": "big",
    "rising": "mid",
    "breakthrough": "mid",
    "local": "emerging",
    "unknown": "emerging",
}

# The profile's legacy score is a frozen, curated historical-career seed. Heat,
# listeners and charts are intentionally absent from these thresholds.
LEGACY_SCORE_BANDS: Tuple[Tuple[int, str], ...] = (
    (90, "legend"),
    (80, "superstar"),
    (65, "established"),
    (50, "big"),
    (35, "mid"),
    (0, "emerging"),
)

COMMERCIAL_TIERS: Tuple[str, ...] = (
    "emerging",
    "mid",
    "big",
    "established",
    "superstar",
    "headliner",
)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        result = float(value)
        if math.isnan(result) or math.isinf(result):
            return default
        return result
    except Exception:
        return default


def _clamp(value: Any, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, _safe_float(value)))


def normalize_base_tier(value: Any, default: str = "mid") -> str:
    """Normalize canonical names and legacy raw labels through one table."""
    text = str(value or "").strip()
    if not text:
        return default
    upper = text.upper()
    if upper in RAW_TIER_COMPATIBILITY:
        return RAW_TIER_COMPATIBILITY[upper]
    lower = text.lower().replace(" ", "_")
    if lower in BASE_TIERS:
        return lower
    return ALIASES.get(lower, default)


def base_tier_from_legacy_score(value: Any) -> str:
    """Convert the immutable historical seed into the six fixed NPC tiers."""
    score = _clamp(value)
    for minimum, tier in LEGACY_SCORE_BANDS:
        if score >= minimum:
            return tier
    return "emerging"


def canonical_base_tier(entity: Mapping[str, Any]) -> str:
    """Return one fixed base tier for an NPC, with explicit migration order.

    New saves persist ``base_tier``. Older saves are healed from the immutable
    ``legacy_score_seed`` supplied by the NPC profile. Dynamic ``legacy_score``
    is only a final defensive fallback and must never override a persisted base.
    """
    for key in ("base_tier", "canonical_base_tier"):
        if entity.get(key):
            return normalize_base_tier(entity.get(key))

    if entity.get("legacy_score_seed") is not None:
        return base_tier_from_legacy_score(entity.get("legacy_score_seed"))

    if entity.get("legacy_tier"):
        return normalize_base_tier(entity.get("legacy_tier"))

    if entity.get("career_tier"):
        return normalize_base_tier(entity.get("career_tier"))

    if entity.get("tier"):
        return normalize_base_tier(entity.get("tier"))

    if entity.get("legacy_score") is not None:
        return base_tier_from_legacy_score(entity.get("legacy_score"))
    return "mid"


def classification_source(entity: Mapping[str, Any]) -> str:
    if entity.get("base_tier") or entity.get("canonical_base_tier"):
        return "persisted_canonical_base_tier"
    if entity.get("legacy_score_seed") is not None:
        return "immutable_legacy_score_seed"
    if entity.get("legacy_tier"):
        return "legacy_tier_compatibility"
    if entity.get("career_tier"):
        return "career_tier_compatibility"
    if entity.get("tier"):
        return "raw_roster_tier_compatibility"
    if entity.get("legacy_score") is not None:
        return "dynamic_legacy_score_last_resort"
    return "safe_mid_fallback"


def canonical_npc_fields(entity: Mapping[str, Any]) -> Dict[str, Any]:
    """Fields persisted on every main NPC and reused by legacy consumers."""
    base_tier = canonical_base_tier(entity)
    weight = BASE_TIER_WEIGHTS[base_tier]
    return {
        "base_tier": base_tier,
        "base_tier_label": BASE_TIER_LABELS[base_tier],
        "base_tier_locked": True,
        "base_tier_weight": weight,
        # Backward-compatible aliases. They now carry canonical facts and no
        # consumer is allowed to remap them independently.
        "career_tier": base_tier,
        "tier_weight": weight,
        "artist_reality_contract_version": ARTIST_REALITY_CONTRACT_VERSION,
        "artist_classification_source": classification_source(entity),
    }


def _market_strength(entity: Mapping[str, Any], market: Optional[str]) -> float:
    values = entity.get("regional_popularity") or entity.get("market_reach_initial") or {}
    if not isinstance(values, Mapping):
        return 0.0
    if market:
        requested = str(market).strip().lower()
        for key, value in values.items():
            if str(key).strip().lower() == requested:
                score = _clamp(value)
                home = str(entity.get("home_market") or "").strip().lower()
                return _clamp(score + (8.0 if home == requested else 0.0))
    return max((_clamp(value) for value in values.values()), default=0.0)


@dataclass(frozen=True)
class CommercialPowerProfile:
    tier: str
    score: float
    base_tier: str
    monthly_listeners: int
    current_heat: float
    momentum: float
    market_strength: float
    reasons: Tuple[str, ...]


def calculate_commercial_power(
    entity: Mapping[str, Any],
    *,
    market: Optional[str] = None,
) -> CommercialPowerProfile:
    """Calculate current power without rewriting an NPC's immutable base tier.

    This is intentionally a smooth present-tense signal. A hot Emerging NPC can
    reach headliner power; a quiet Legend retains audience/legacy weight without
    receiving artificial current heat.
    """
    base_tier = canonical_base_tier(entity)
    base_weight = float(BASE_TIER_WEIGHTS[base_tier])
    listeners = max(
        0.0,
        _safe_float(entity.get("current_monthly_listeners") or entity.get("monthly_listeners")),
    )
    current_heat = _clamp(entity.get("current_heat") if entity.get("current_heat") is not None else entity.get("hype"), 0, 100)
    popularity = _clamp(entity.get("popularity"), 0, 100)
    momentum_raw = _safe_float(entity.get("listener_momentum") or entity.get("release_momentum"))
    # Listener Agent owns a 0..100 momentum scale. Legacy negative release
    # values mean cooling and must not accidentally become a neutral/high score.
    momentum = _clamp(momentum_raw)
    legacy = _clamp(entity.get("legacy_score_seed") if entity.get("legacy_score_seed") is not None else entity.get("legacy_score"))
    market_strength = _market_strength(entity, market)
    audience_signal = _clamp((math.log10(max(1.0, listeners)) - 3.0) * 16.0)

    score = (
        base_weight * 0.16
        + current_heat * 0.25
        + popularity * 0.16
        + audience_signal * 0.27
        + momentum * 0.06
        + legacy * 0.05
        + market_strength * 0.05
    )
    score = _clamp(score)

    if score < 32:
        tier = "emerging"
    elif score < 43:
        tier = "mid"
    elif score < 55:
        tier = "big"
    elif score < 66:
        tier = "established"
    elif score < 75:
        tier = "superstar"
    else:
        tier = "headliner"

    reasons = (
        f"base_tier={base_tier}",
        f"listeners={int(listeners)}",
        f"current_heat={round(current_heat, 2)}",
        f"momentum={round(momentum, 2)}",
        f"market_strength={round(market_strength, 2)}",
    )
    return CommercialPowerProfile(
        tier=tier,
        score=round(score, 3),
        base_tier=base_tier,
        monthly_listeners=int(round(listeners)),
        current_heat=round(current_heat, 2),
        momentum=round(momentum, 2),
        market_strength=round(market_strength, 2),
        reasons=reasons,
    )


def canonical_reality_snapshot(
    entity: Mapping[str, Any],
    *,
    market: Optional[str] = None,
) -> Dict[str, Any]:
    """Serializable Core-owned NPC truth consumed by system agents."""
    fixed = canonical_npc_fields(entity)
    commercial = calculate_commercial_power({**dict(entity), **fixed}, market=market)
    return {
        "version": ARTIST_REALITY_CONTRACT_VERSION,
        **fixed,
        "commercial_power": asdict(commercial),
        "current_heat": _clamp(entity.get("current_heat") if entity.get("current_heat") is not None else entity.get("hype")),
        "career_state": entity.get("career_state") or entity.get("career_state_seed") or "stable",
        "listener_momentum": _safe_float(entity.get("listener_momentum")),
        "immutable_real_listener_base": max(0, int(_safe_float(entity.get("immutable_real_listener_base")))),
        "current_monthly_listeners": max(0, int(_safe_float(entity.get("current_monthly_listeners") or entity.get("monthly_listeners")))),
    }


__all__ = [
    "ARTIST_REALITY_CONTRACT_VERSION",
    "BASE_TIERS",
    "BASE_TIER_LABELS",
    "BASE_TIER_WEIGHTS",
    "COMMERCIAL_TIERS",
    "CommercialPowerProfile",
    "base_tier_from_legacy_score",
    "calculate_commercial_power",
    "canonical_base_tier",
    "canonical_npc_fields",
    "canonical_reality_snapshot",
    "normalize_base_tier",
]
