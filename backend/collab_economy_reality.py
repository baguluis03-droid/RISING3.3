"""Rising Star — Collab & Economy Reality helpers.

Sprint 2.1D.

This module keeps feat/collab money realistic by separating:

- legacy/status floor: who the artist is historically;
- current heat: how hot the current era/week is;
- real commercial value: what another artist should actually pay today.

It is intentionally pure/read-only. Routers/systems pass artist/NPC dictionaries
and receive suggested fees, gates and reasons. No database writes happen here.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Mapping, Optional
import math

from core_reality_engine import (
    ArtistStage,
    calculate_artist_stage,
    get_artist_reality_snapshot,
)
import artist_reality_contract
import economy_catalog

COLLAB_ECONOMY_VERSION = "3.0D5.5F5C-canonical-artist-collab-economy-v2"


LEGACY_INDEX = {
    "unknown": 0,
    "local": 1,
    "emerging": 2,
    "mid": 2,
    "big": 3,
    "established": 4,
    "mainstream": 4,
    "superstar": 5,
    "legend": 6,
    "majesty": 6,
}

LEGACY_LABEL = {
    0: "unknown",
    1: "local",
    2: "emerging",
    3: "big",
    4: "established",
    5: "superstar",
    6: "legend",
}

PLAYER_STAGE_TO_LEGACY = {
    ArtistStage.UNKNOWN: "unknown",
    ArtistStage.LOCAL: "local",
    ArtistStage.EMERGING: "emerging",
    ArtistStage.RISING: "mid",
    ArtistStage.BREAKTHROUGH: "big",
    ArtistStage.MAINSTREAM: "established",
    ArtistStage.SUPERSTAR: "superstar",
    ArtistStage.LEGEND: "legend",
}

HEAT_MULTIPLIER = {
    "cold": 0.58,
    "quiet": 0.74,
    "stable": 0.92,
    "rising": 1.10,
    "hot": 1.32,
    "dominant": 1.55,
}


@dataclass(frozen=True)
class LegacyStatusProfile:
    legacy_tier: str
    legacy_index: int
    legacy_floor_value: int
    protected_legacy: bool
    reasons: list[str]


@dataclass(frozen=True)
class CurrentHeatProfile:
    current_heat: str
    heat_score: float
    demand_multiplier: float
    reasons: list[str]


@dataclass(frozen=True)
class CollabCommercialProfile:
    legacy: Dict[str, Any]
    current_heat: Dict[str, Any]
    stage: str
    stage_index: int
    player_value_floor: int
    player_value_recommended: int
    player_value_ceiling: int
    inbound_offer_min: int
    inbound_offer_recommended: int
    inbound_offer_max: int
    economy_guard: str
    reasons: list[str]
    version: str = COLLAB_ECONOMY_VERSION


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    return int(round(_safe_float(value, default)))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _norm_tier(value: Any) -> str:
    return str(value or "").strip().lower().replace(" ", "_")


def _primary_tier(artist: Mapping[str, Any], *, fallback_stage: Optional[ArtistStage] = None) -> str:
    for raw in (
        artist.get("base_tier"),
        artist.get("career_tier"),
        artist.get("legacy_tier"),
        artist.get("tier"),
        artist.get("artist_tier"),
    ):
        if not raw:
            continue
        tier = artist_reality_contract.normalize_base_tier(raw, default="")
        if tier in LEGACY_INDEX:
            return tier
    if fallback_stage:
        return PLAYER_STAGE_TO_LEGACY[fallback_stage]
    return "unknown"


def calculate_legacy_status(artist: Mapping[str, Any], *, fallback_stage: Optional[ArtistStage] = None) -> LegacyStatusProfile:
    """Historical status / catalog floor from one authoritative identity.

    A legacy artist can have a weak current era without becoming an unknown.
    NPC status comes only from the canonical fixed base tier. Player status
    comes from the Core's progressive stage. Listeners, fans, heat and catalog
    performance can change present commercial value, but never rewrite this
    historical identity inside the collaboration system.
    """
    tier = _primary_tier(artist, fallback_stage=fallback_stage)
    idx = int(LEGACY_INDEX.get(tier, 0))
    reasons: list[str] = []
    if tier != "unknown":
        reasons.append(f"tier={tier}")
    reasons.append(
        "player_core_stage_identity" if fallback_stage is not None
        else "canonical_npc_base_tier_identity"
    )

    collab_pricing = economy_catalog.domain_pricing("collaboration")
    raw_floors = collab_pricing.get("legacy_floor_by_index") or {}
    floor_by_index = {idx: int(raw_floors.get(str(idx), 0)) for idx in range(7)}
    protected = idx >= 5
    return LegacyStatusProfile(
        legacy_tier=LEGACY_LABEL.get(idx, "unknown"),
        legacy_index=idx,
        legacy_floor_value=floor_by_index.get(idx, 0),
        protected_legacy=protected,
        reasons=reasons or ["no_legacy_floor"],
    )


def calculate_current_heat(artist: Mapping[str, Any], *, context: Optional[Mapping[str, Any]] = None) -> CurrentHeatProfile:
    """How hot the current era/week feels.

    This can fall quickly without erasing legacy. It modifies demand, but does
    not rewrite historical status.
    """
    context = context or {}
    hype = _safe_float(artist.get("hype"), 0)
    popularity = _safe_float(artist.get("popularity"), 0)
    weekly_streams = _safe_float(context.get("weekly_streams") or artist.get("weekly_streams") or artist.get("streams_this_week"), 0)
    # Current heat should not treat catalog/listener floor as a hot era.
    # Monthly listeners are handled by legacy/commercial value; heat only gets
    # a tiny listener signal so a dormant legend stays protected but not "hot".
    current_listeners = _safe_float(artist.get("current_monthly_listeners"), 0)
    playlist_count = len(context.get("active_playlists") or []) if isinstance(context.get("active_playlists"), list) else 0
    billbowl = _safe_float(context.get("billbowl_presence"), 0)
    press = _safe_float(context.get("completed_press_recent"), 0)

    score = 0.0
    score += hype * 0.42
    score += popularity * 0.18
    score += math.sqrt(max(0, weekly_streams)) * 0.23
    score += math.sqrt(max(0, current_listeners)) * 0.025
    score += playlist_count * 6.0
    score += billbowl * 9.0
    score += press * 2.0

    if score < 14:
        heat = "cold"
    elif score < 28:
        heat = "quiet"
    elif score < 47:
        heat = "stable"
    elif score < 70:
        heat = "rising"
    elif score < 102:
        heat = "hot"
    else:
        heat = "dominant"

    reasons: list[str] = []
    if hype:
        reasons.append(f"hype={int(hype)}")
    if weekly_streams:
        reasons.append(f"weekly_streams={int(weekly_streams)}")
    if playlist_count:
        reasons.append(f"playlists={playlist_count}")
    if billbowl:
        reasons.append(f"billbowl={int(billbowl)}")
    return CurrentHeatProfile(
        current_heat=heat,
        heat_score=round(score, 2),
        demand_multiplier=HEAT_MULTIPLIER[heat],
        reasons=reasons or ["no_current_heat_signal"],
    )


def get_collab_commercial_profile(
    player_artist: Mapping[str, Any],
    *,
    npc_artist: Optional[Mapping[str, Any]] = None,
    context: Optional[Mapping[str, Any]] = None,
) -> CollabCommercialProfile:
    """Realistic player-side commercial value for feat/collab economy.

    The range is anchored to the player, not to the NPC. A legendary NPC can
    add a small strategic premium, but cannot turn an unknown player into a
    million-dollar feature.
    """
    context = dict(context or {})
    snapshot = get_artist_reality_snapshot(player_artist, context=context)
    stage = ArtistStage(snapshot.stage)
    legacy = calculate_legacy_status(player_artist, fallback_stage=stage)
    heat = calculate_current_heat(player_artist, context=context)

    fans = _safe_float(player_artist.get("fans") or player_artist.get("followers"), 0)
    listeners = _safe_float(player_artist.get("current_monthly_listeners") or player_artist.get("monthly_listeners"), 0)
    weekly = _safe_float(context.get("weekly_streams") or player_artist.get("weekly_streams") or player_artist.get("streams_this_week"), 0)
    reputation = _safe_float(player_artist.get("reputation") or player_artist.get("career_reputation"), 0)

    score_value = (
        snapshot.stage_index * 650
        + legacy.legacy_floor_value
        + math.sqrt(max(0, fans)) * 80
        + math.sqrt(max(0, listeners)) * 36
        + math.sqrt(max(0, weekly)) * 26
        + reputation * 42
    )
    score_value *= heat.demand_multiplier

    # Early guard: real signals must exist before money becomes meaningful.
    has_real_signal = bool(
        fans >= 80 or listeners >= 500 or weekly >= 1200 or snapshot.stage_index >= 2 or legacy.legacy_index >= 3
    )
    if not has_real_signal:
        score_value = min(score_value, 650)

    # Big NPCs can justify a small premium, but exposure is the main payment.
    npc_legacy = calculate_legacy_status(npc_artist or {}, fallback_stage=None) if npc_artist else None
    strategic_mult = 1.0
    if npc_legacy and npc_legacy.legacy_index >= legacy.legacy_index + 3:
        strategic_mult = 1.08
    score_value *= strategic_mult

    # F5C: early/mid stage bands calibrate commercial value, but never lock a
    # collaboration solely because of price. Eligibility remains a separate Core rule.
    stage_key = snapshot.stage
    stage_caps = (economy_catalog.domain_pricing("collaboration").get("player_stage_caps") or {}).get(stage_key)
    if stage_caps and snapshot.stage_index <= 3 and legacy.legacy_index <= 3:
        floor = int(stage_caps.get("floor", 0))
        rec = min(int(stage_caps.get("recommended_cap", 0)), max(floor, int(score_value * 0.95)))
        ceiling = min(int(stage_caps.get("ceiling_cap", 0)), max(rec, int(score_value * 1.9 + floor)))
        guard = f"{stage_key}_calibrated_cap"
    else:
        # Breakthrough+ keeps a meaningful identity floor while current heat moves value.
        floor = max(legacy.legacy_floor_value, int(score_value * 0.28))
        rec = max(floor, int(score_value * 0.85))
        ceiling = max(rec, int(score_value * 2.2))
        guard = "legacy_or_breakthrough_value"

    rec = max(floor, rec)
    ceiling = max(rec, ceiling)
    reasons = [
        f"stage={snapshot.stage}",
        f"legacy={legacy.legacy_tier}",
        f"heat={heat.current_heat}",
        f"guard={guard}",
    ]
    if strategic_mult > 1.0:
        reasons.append("small_large_npc_premium")

    inbound_min = max(0, int(round(floor * 0.70)))
    inbound_rec = max(inbound_min, int(round(rec * 0.82)))
    inbound_max = max(inbound_rec, int(round(min(ceiling, rec * 1.28))))

    return CollabCommercialProfile(
        legacy=asdict(legacy),
        current_heat=asdict(heat),
        stage=snapshot.stage,
        stage_index=snapshot.stage_index,
        player_value_floor=int(floor),
        player_value_recommended=int(rec),
        player_value_ceiling=int(ceiling),
        inbound_offer_min=inbound_min,
        inbound_offer_recommended=inbound_rec,
        inbound_offer_max=inbound_max,
        economy_guard=guard,
        reasons=reasons,
    )


def get_inbound_appearance_offer(
    player_artist: Mapping[str, Any],
    npc_artist: Mapping[str, Any],
    *,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    profile = get_collab_commercial_profile(player_artist, npc_artist=npc_artist, context=context)
    npc_legacy = calculate_legacy_status(npc_artist)
    heat = profile.current_heat["current_heat"]
    # Start with recommendation; cold/quiet player gets lower offer because exposure carries value.
    offer = profile.inbound_offer_recommended
    if profile.stage_index <= 1 and profile.legacy["legacy_index"] <= 1:
        offer = min(offer, 3_500)
    if npc_legacy.legacy_index >= 5 and profile.stage_index <= 1:
        # Superstar collab is already massive exposure. Do not pay big cash.
        offer = min(offer, 2_000)
    return {
        "appearance_fee": int(max(0, offer)),
        "min_fee": profile.inbound_offer_min,
        "recommended_fee": profile.inbound_offer_recommended,
        "max_fee": profile.inbound_offer_max,
        "profile": asdict(profile),
        "npc_legacy": asdict(npc_legacy),
        "current_heat": heat,
        "version": COLLAB_ECONOMY_VERSION,
    }


def evaluate_player_feat_ask(
    player_artist: Mapping[str, Any],
    requested_fee: Any,
    *,
    npc_artist: Optional[Mapping[str, Any]] = None,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    profile = get_collab_commercial_profile(player_artist, npc_artist=npc_artist, context=context)
    requested = max(0, _safe_int(requested_fee, 0))
    accept_below = int(profile.player_value_recommended * 1.18)
    counter = int(profile.player_value_recommended)
    if requested <= accept_below:
        decision = "accept"
        reason = "ask_within_player_commercial_value"
        counter_offer = requested
    elif requested <= profile.player_value_ceiling:
        decision = "counter"
        reason = "ask_high_but_counterable"
        counter_offer = counter
    else:
        decision = "reject"
        reason = "ask_exceeds_player_commercial_value"
        counter_offer = counter
    return {
        "decision": decision,
        "requested_fee": requested,
        "counter_offer": int(counter_offer),
        "profile": asdict(profile),
        "reason": reason,
        "version": COLLAB_ECONOMY_VERSION,
    }


def can_receive_inbound_invite(
    player_artist: Mapping[str, Any],
    npc_artist: Optional[Mapping[str, Any]] = None,
    *,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    context = dict(context or {})
    snapshot = get_artist_reality_snapshot(player_artist, context=context)
    gates = snapshot.eligibility_gates
    profile = get_collab_commercial_profile(player_artist, npc_artist=npc_artist, context=context)
    npc_legacy = calculate_legacy_status(npc_artist or {}) if npc_artist else None

    small_ok = bool(gates.get("can_receive_inbound_collab_small"))
    mid_ok = bool(gates.get("can_receive_inbound_collab_mid"))
    major_ok = bool(gates.get("can_receive_inbound_collab_major"))
    npc_idx = npc_legacy.legacy_index if npc_legacy else 2

    if npc_idx >= 5:
        allowed = major_ok or profile.stage_index >= 3 or profile.legacy["legacy_index"] >= 3
        tier_gate = "major"
    elif npc_idx >= 3:
        allowed = mid_ok or profile.stage_index >= 2 or profile.legacy["legacy_index"] >= 2
        tier_gate = "mid"
    else:
        allowed = small_ok
        tier_gate = "small"

    # A real release alone is not enough if it had no listeners/streams/reach.
    weekly = _safe_float(context.get("weekly_streams") or player_artist.get("weekly_streams") or player_artist.get("streams_this_week"), 0)
    fans = _safe_float(player_artist.get("fans") or player_artist.get("followers"), 0)
    listeners = _safe_float(player_artist.get("current_monthly_listeners") or player_artist.get("monthly_listeners"), 0)
    has_signal = weekly >= 1000 or fans >= 80 or listeners >= 500 or profile.stage_index >= 2 or profile.legacy["legacy_index"] >= 2
    allowed = bool(allowed and has_signal)
    reason = "eligible" if allowed else f"not_enough_real_player_value_for_{tier_gate}_npc_collab"
    return {
        "allowed": allowed,
        "tier_gate": tier_gate,
        "reason": reason,
        "profile": asdict(profile),
        "snapshot_stage": snapshot.stage,
        "version": COLLAB_ECONOMY_VERSION,
    }


def get_npc_outbound_asking_price(
    npc_artist: Mapping[str, Any],
    *,
    player_artist: Optional[Mapping[str, Any]] = None,
    context: Optional[Mapping[str, Any]] = None,
    relationship: Optional[str] = None,
    cold_era: bool = False,
) -> Dict[str, Any]:
    """Price for player-owned song → NPC as a guest feature.

    This is the NPC's value. It preserves legend floors while letting current
    heat/fatigue/relationship modify the asking price. It replaces raw
    `compute_market_value(npc)` for feat negotiations so not-so-famous NPCs do
    not ask absurd prices while legends keep high floors.
    """
    legacy = calculate_legacy_status(npc_artist)
    heat = calculate_current_heat(npc_artist, context=context)
    monthly = _safe_float(npc_artist.get("monthly_listeners") or npc_artist.get("current_monthly_listeners"), 0)
    rating = _safe_float(npc_artist.get("rating"), 70)
    hype = _safe_float(npc_artist.get("hype"), 0)
    fatigue = _safe_float(npc_artist.get("career_fatigue"), 20)
    loyalty = _safe_float(npc_artist.get("fan_loyalty"), 60)

    # Legacy floor + current demand; monthly listeners matter but are compressed.
    base = legacy.legacy_floor_value
    base += math.sqrt(max(0, monthly)) * (42 + legacy.legacy_index * 6)
    base += max(0, rating - 55) * (550 + legacy.legacy_index * 85)
    base += hype * (95 + legacy.legacy_index * 30)
    base += max(0, loyalty - 50) * 180
    base *= heat.demand_multiplier

    # Career fatigue lowers current price, but never deletes legacy floor.
    fatigue_penalty = _clamp((fatigue - 35) / 250, 0.0, 0.28)
    base *= (1 - fatigue_penalty)
    base = max(legacy.legacy_floor_value, base)

    rel = (relationship or npc_artist.get("relationship_with_player") or "stranger").lower()
    rel_mult = {
        "enemy": 1.65,
        "rival": 1.35,
        "stranger": 1.0,
        "friendly": 0.86,
        "friend": 0.82,
        "fan": 0.72,
        "collaborator": 0.68,
        "mentor": 0.62,
    }.get(rel, 1.0)
    if cold_era:
        rel_mult *= 1.22
    asking = int(round(max(250, base * rel_mult) / 50) * 50)

    return {
        "asking_price": asking,
        "legacy": asdict(legacy),
        "current_heat": asdict(heat),
        "relationship_multiplier": round(rel_mult, 3),
        "version": COLLAB_ECONOMY_VERSION,
    }


__all__ = [
    "COLLAB_ECONOMY_VERSION",
    "LegacyStatusProfile",
    "CurrentHeatProfile",
    "CollabCommercialProfile",
    "calculate_legacy_status",
    "calculate_current_heat",
    "get_collab_commercial_profile",
    "get_inbound_appearance_offer",
    "evaluate_player_feat_ask",
    "can_receive_inbound_invite",
    "get_npc_outbound_asking_price",
]
