"""NPC World Identity & Behavior Agent for Sprint 2.8.

The current development roster intentionally keeps real artist names and the
existing profile images. This agent adds deterministic, gameplay-only behavior
metadata beside those identities. It does not rename artists, replace avatars,
or decide streams/charts directly.

Authority:
- Core/world simulation owns measurable truth (streams, hype, charts, markets).
- NPC Agent owns stable career strategy, release cadence, collaboration/media
  posture, catalog/legacy floor and an explainable career-state interpretation.
- Downstream systems may consume these bounded signals but must not treat them
  as guaranteed success.
"""
from __future__ import annotations

import hashlib
import json
import math
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

import artist_reality_contract

NPC_AGENT_VERSION = "3.0D1.3-canonical-artist-reality-agent-v1"
NPC_BEHAVIOR_PROFILE_VERSION = "3.0D1.3-canonical-artist-reality-profile-v1"
NPC_CAREER_STATE_MODEL = "2.8-npc-career-state-v1"
NPC_HEAT_MODEL = "2.8-legacy-vs-current-heat-v1"
NPC_PLAN_MODEL = "2.8-profile-aware-annual-plan-v1"
NPC_COLLAB_MODEL = "2.8-profile-aware-collab-v1"
NPC_MEDIA_MODEL = "2.8-profile-aware-media-v1"

PROFILE_PATH = Path(__file__).resolve().parents[1] / "data" / "npc_behavior_profiles_v1.json"
_lock = threading.Lock()
_cache: Optional[Dict[str, Any]] = None

VALID_ARCHETYPES = {
    "producer_hitmaker", "group_campaign", "idol_solo_campaign", "prolific_rapper",
    "rap_hitmaker", "prestige_album_artist", "alternative_album_artist",
    "rare_event_artist", "legacy_comeback", "regional_global_hitmaker",
    "regional_giant", "cross_market_breakout", "catalog_touring_artist",
    "country_storyteller", "streaming_hitmaker", "mainstream_album_artist",
}
VALID_CAREER_STATES = {
    "active_era", "between_eras", "quiet_period", "hiatus", "comeback_window",
    "catalog_resurgence", "breakthrough", "declining_cycle", "stable",
}
VALID_RELEASE_BEHAVIORS = {
    "album_focused", "single_machine", "viral_artist", "legacy_act",
    "indie_slow_burn", "rapper_mixtape_mode", "kpop_campaign",
    "latin_single_cycle", "comeback_artist", "experimental_artist",
}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(round(float(value)))
    except Exception:
        return default


def _clamp(value: Any, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, _safe_float(value)))


def load_behavior_profiles(force: bool = False) -> Dict[str, Any]:
    global _cache
    if _cache is not None and not force:
        return _cache
    with _lock:
        if _cache is not None and not force:
            return _cache
        payload = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        rows = payload.get("profiles") or []
        if payload.get("version") != NPC_BEHAVIOR_PROFILE_VERSION:
            raise RuntimeError("NPC behavior profile version mismatch")
        if len(rows) != 230:
            raise RuntimeError(f"NPC behavior profiles must contain 230 rows, got {len(rows)}")
        by_id: Dict[str, Dict[str, Any]] = {}
        by_name: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            npc_id = str(row.get("npc_id") or "")
            name = str(row.get("display_name") or "")
            if not npc_id or not name:
                raise RuntimeError("NPC behavior profile missing npc_id/display_name")
            if npc_id in by_id:
                raise RuntimeError(f"Duplicate NPC behavior profile: {npc_id}")
            if row.get("primary_archetype") not in VALID_ARCHETYPES:
                raise RuntimeError(f"Invalid NPC archetype for {npc_id}")
            if row.get("release_behavior") not in VALID_RELEASE_BEHAVIORS:
                raise RuntimeError(f"Invalid release behavior for {npc_id}")
            if row.get("career_state_seed") not in VALID_CAREER_STATES:
                raise RuntimeError(f"Invalid career state for {npc_id}")
            expected_tier = artist_reality_contract.base_tier_from_legacy_score(
                row.get("legacy_score_seed")
            )
            if row.get("base_tier") != expected_tier or not row.get("base_tier_locked"):
                raise RuntimeError(f"Invalid canonical base tier for {npc_id}")
            by_id[npc_id] = dict(row)
            by_name[name.casefold()] = dict(row)
        payload["_by_id"] = by_id
        payload["_by_name"] = by_name
        _cache = payload
        return payload


def get_profile(*, npc_id: Any = None, display_name: Any = None) -> Dict[str, Any]:
    data = load_behavior_profiles()
    if npc_id:
        row = data["_by_id"].get(str(npc_id))
        if row:
            return dict(row)
    if display_name:
        row = data["_by_name"].get(str(display_name).casefold())
        if row:
            return dict(row)
    return {}


def profile_for_artist(artist: Mapping[str, Any]) -> Dict[str, Any]:
    return get_profile(
        npc_id=artist.get("id") or artist.get("npc_id"),
        display_name=artist.get("display_name") or artist.get("name") or artist.get("npc_name"),
    )


def profile_runtime_fields(artist: Mapping[str, Any]) -> Dict[str, Any]:
    profile = profile_for_artist(artist)
    if not profile:
        return {
            "npc_agent_version": NPC_AGENT_VERSION,
            "npc_behavior_profile_version": NPC_BEHAVIOR_PROFILE_VERSION,
            "npc_profile_missing": True,
        }
    fields = {
        "npc_agent_version": NPC_AGENT_VERSION,
        "npc_behavior_profile_version": NPC_BEHAVIOR_PROFILE_VERSION,
        "npc_profile_missing": False,
        "primary_archetype": profile["primary_archetype"],
        "secondary_archetypes": list(profile.get("secondary_archetypes") or []),
        "career_strategy": profile.get("career_strategy"),
        "release_behavior": profile.get("release_behavior"),
        "career_state_seed": profile.get("career_state_seed"),
        "career_state": artist.get("career_state") or profile.get("career_state_seed"),
        "legacy_score_seed": _safe_int(profile.get("legacy_score_seed")),
        "legacy_floor": _safe_int(profile.get("legacy_floor")),
        "legacy_tier": profile.get("legacy_tier"),
        "legacy_calibration_version": NPC_BEHAVIOR_PROFILE_VERSION,
        "current_heat_seed": _safe_int(profile.get("current_heat_seed")),
        "heat_volatility": _safe_int(profile.get("heat_volatility")),
        "catalog_dependence": _safe_int(profile.get("catalog_dependence")),
        "commercial_tendency": _safe_int(profile.get("commercial_tendency")),
        "experimental_tendency": _safe_int(profile.get("experimental_tendency")),
        "marketing_aggressiveness": _safe_int(profile.get("marketing_aggressiveness")),
        "social_activity": _safe_int(profile.get("social_activity")),
        "media_openness": _safe_int(profile.get("media_openness")),
        "prestige_preference": _safe_int(profile.get("prestige_preference")),
        "collaboration_openness": _safe_int(profile.get("collaboration_openness")),
        "tier_selectivity": _safe_int(profile.get("tier_selectivity")),
        "genre_flexibility": _safe_int(profile.get("genre_flexibility")),
        "controversy_risk": _safe_int(profile.get("controversy_risk")),
        "comeback_probability": _safe_int(profile.get("comeback_probability")),
        "media_personality": profile.get("media_personality"),
        "social_voice": profile.get("social_voice"),
        "personality_profile": profile.get("personality_profile"),
        "album_cycle_years": list(profile.get("album_cycle_years") or [2, 4]),
        "singles_per_year_profile": list(profile.get("singles_per_year") or [1, 4]),
        "features_per_year_profile": list(profile.get("features_per_year") or [0, 3]),
        "profile_ep_chance": float(profile.get("ep_chance") or 0.0),
        "profile_hiatus_probability": float(profile.get("hiatus_probability") or 0.0),
        "npc_heat_model": NPC_HEAT_MODEL,
        "npc_career_state_model": NPC_CAREER_STATE_MODEL,
    }
    fields.update(artist_reality_contract.canonical_npc_fields({**dict(artist), **profile}))
    return fields


def apply_profile(artist: Mapping[str, Any]) -> Dict[str, Any]:
    out = dict(artist)
    fields = profile_runtime_fields(out)
    out.update(fields)
    legacy_floor = _safe_int(fields.get("legacy_floor"))
    legacy_seed = _safe_int(fields.get("legacy_score_seed"), legacy_floor)
    if out.get("legacy_score") is None:
        out["legacy_score"] = max(legacy_floor, legacy_seed)
    elif legacy_floor:
        out["legacy_score"] = max(_safe_int(out.get("legacy_score")), legacy_floor)
    if out.get("current_heat") is None:
        hype = _safe_float(out.get("hype"), fields.get("current_heat_seed", 50))
        seed = _safe_float(fields.get("current_heat_seed"), hype)
        out["current_heat"] = int(round(_clamp(hype * 0.68 + seed * 0.32)))
    return out


def annual_plan_behavior(artist: Mapping[str, Any], base_behavior: Mapping[str, Any]) -> Dict[str, Any]:
    """Return profile-aware annual plan ranges without mutating global constants."""
    profile = profile_for_artist(artist)
    result = dict(base_behavior)
    if not profile:
        return result
    album = profile.get("album_cycle_years") or result.get("album_every_n_years") or [2, 4]
    singles = profile.get("singles_per_year") or result.get("singles_per_year") or [1, 4]
    result["album_every_n_years"] = (max(1, _safe_int(album[0], 2)), max(1, _safe_int(album[-1], 4)))
    result["singles_per_year"] = (max(0, _safe_int(singles[0], 1)), max(0, _safe_int(singles[-1], 4)))
    result["ep_chance"] = max(0.0, min(0.85, _safe_float(profile.get("ep_chance"), result.get("ep_chance", 0.1))))
    result["hiatus_chance"] = max(0.0, min(0.80, _safe_float(profile.get("hiatus_probability"), result.get("hiatus_chance", 0.15))))
    result["viral_bias"] = max(0.0, min(0.25, _safe_float(result.get("viral_bias")) + _safe_int(profile.get("heat_volatility")) / 1000.0))
    result["npc_plan_model"] = NPC_PLAN_MODEL
    return result


def interpret_career_state(
    artist: Mapping[str, Any],
    *,
    plan: Optional[Mapping[str, Any]] = None,
    scheduled_release: bool = False,
    weekly_streams: int = 0,
    previous_heat: Optional[float] = None,
    current_heat: Optional[float] = None,
) -> str:
    profile = profile_for_artist(artist)
    seed = str(profile.get("career_state_seed") or artist.get("career_state") or "stable")
    plan = dict(plan or {})
    if bool(plan.get("hiatus")) and not bool(plan.get("comeback")):
        return "hiatus"
    if bool(plan.get("comeback")):
        return "comeback_window" if not scheduled_release else "active_era"
    if scheduled_release:
        return "active_era"
    heat = _safe_float(current_heat, artist.get("current_heat", artist.get("hype", 50)))
    prev = _safe_float(previous_heat, heat)
    if weekly_streams >= 2_000_000 and heat >= 65:
        return "catalog_resurgence" if not artist.get("release_momentum") else "active_era"
    if heat >= 84 and heat - prev >= 4:
        return "breakthrough"
    if heat <= 35:
        return "quiet_period"
    if heat <= prev - 7:
        return "declining_cycle"
    if heat >= 72:
        return "stable"
    if seed in {"quiet_period", "between_eras", "comeback_window"}:
        return seed
    return "between_eras"


def compute_current_heat(
    artist: Mapping[str, Any],
    *,
    hype: Optional[float] = None,
    weekly_streams: int = 0,
    listener_momentum: Optional[float] = None,
    has_release: bool = False,
    previous_heat: Optional[float] = None,
) -> int:
    profile = profile_for_artist(artist)
    seed = _safe_float(profile.get("current_heat_seed"), artist.get("current_heat", artist.get("hype", 50)))
    hype_value = _safe_float(hype, artist.get("hype", seed))
    momentum = _safe_float(listener_momentum, artist.get("listener_momentum", 0.0))
    stream_signal = min(100.0, math.log10(max(1, int(weekly_streams))) * 16.0)
    release_bonus = 5.0 if has_release else 0.0
    target = 0.54 * hype_value + 0.20 * seed + 0.16 * stream_signal + 0.10 * _clamp(50 + momentum * 18)
    target += release_bonus
    previous = _safe_float(previous_heat, artist.get("current_heat", seed))
    volatility = max(8.0, _safe_float(profile.get("heat_volatility"), 35.0)) / 100.0
    max_step = 2.5 + volatility * 8.0 + (4.0 if has_release else 0.0)
    change = max(-max_step, min(max_step, target - previous))
    return int(round(_clamp(previous + change)))


def collaboration_score_modifier(artist: Mapping[str, Any]) -> Dict[str, Any]:
    profile = profile_for_artist(artist)
    if not profile:
        return {"score_delta": 0.0, "ask_price_multiplier": 1.0, "reasons": []}
    openness = _safe_float(profile.get("collaboration_openness"), 50)
    selectivity = _safe_float(profile.get("tier_selectivity"), 50)
    state = str(artist.get("career_state") or profile.get("career_state_seed") or "stable")
    delta = (openness - 50.0) * 0.22 - max(0.0, selectivity - 65.0) * 0.18
    reasons = []
    if openness >= 70:
        reasons.append("artist_profile_collaboration_open")
    if selectivity >= 82:
        reasons.append("artist_profile_highly_selective")
    if state in {"hiatus", "quiet_period"}:
        delta -= 10.0
        reasons.append("artist_profile_quiet_cycle")
    elif state in {"active_era", "comeback_window"}:
        delta += 3.0
        reasons.append("artist_profile_active_cycle")
    price = 1.0 + max(0.0, selectivity - openness) / 180.0
    return {
        "score_delta": round(max(-24.0, min(20.0, delta)), 2),
        "ask_price_multiplier": round(max(0.85, min(1.55, price)), 3),
        "reasons": reasons,
        "npc_collab_model": NPC_COLLAB_MODEL,
    }


def media_score_modifier(artist: Mapping[str, Any]) -> Dict[str, Any]:
    profile = profile_for_artist(artist)
    if not profile:
        return {"score_delta": 0.0, "reasons": []}
    openness = _safe_float(profile.get("media_openness"), 50)
    prestige = _safe_float(profile.get("prestige_preference"), 50)
    state = str(artist.get("career_state") or profile.get("career_state_seed") or "stable")
    delta = (openness - 50.0) * 0.16
    reasons = []
    if openness < 40:
        reasons.append("artist_profile_media_selective")
    elif openness >= 70:
        reasons.append("artist_profile_media_open")
    if state == "hiatus":
        delta -= 12.0
        reasons.append("artist_profile_hiatus")
    elif state == "comeback_window":
        delta += 7.0
        reasons.append("artist_profile_comeback_story")
    return {
        "score_delta": round(max(-18.0, min(15.0, delta)), 2),
        "prestige_preference": int(round(prestige)),
        "reasons": reasons,
        "npc_media_model": NPC_MEDIA_MODEL,
    }


def social_post_probability_multiplier(artist: Mapping[str, Any]) -> float:
    profile = profile_for_artist(artist)
    if not profile:
        return 1.0
    activity = _safe_float(profile.get("social_activity"), 50)
    state = str(artist.get("career_state") or profile.get("career_state_seed") or "stable")
    multiplier = 0.45 + activity / 90.0
    if state == "hiatus":
        multiplier *= 0.45
    elif state in {"active_era", "comeback_window", "breakthrough"}:
        multiplier *= 1.15
    return round(max(0.25, min(1.65, multiplier)), 3)


def official_space_post_probability(
    artist: Mapping[str, Any],
    *,
    event_kind: str = "",
    importance: int = 1,
) -> float:
    """Probability that the artist's official Space account joins a story.

    Release announcements remain reliable, while chart chatter, rumors and
    secondary reactions reflect the artist's public posting cadence. This is a
    presentation decision only; it never changes the event's underlying truth.
    """
    profile = profile_for_artist(artist)
    if not profile:
        return 0.62
    kind = str(event_kind or "").strip().lower()
    release_kinds = {
        "npc_release_single", "npc_release_ep", "npc_release_album",
        "feat_release_published", "comeback",
    }
    if kind in release_kinds:
        return 1.0
    activity = _safe_float(profile.get("social_activity"), 50)
    probability = 0.18 + activity / 125.0
    state = str(artist.get("career_state") or profile.get("career_state_seed") or "stable")
    if state == "hiatus":
        probability *= 0.35
    elif state in {"active_era", "comeback_window", "breakthrough"}:
        probability *= 1.12
    if kind == "chart_number_one":
        probability += 0.18
    elif kind in {"chart_new_peak", "viral", "market_breakthrough", "global_breakout"}:
        probability += 0.08
    elif kind in {"flop", "overexposure", "listener_decline", "momentum_decline"}:
        probability *= 0.55
    probability += max(0, min(5, _safe_int(importance, 1)) - 1) * 0.025
    return round(max(0.08, min(0.96, probability)), 3)


def should_use_official_space_account(
    artist: Mapping[str, Any],
    *,
    event_kind: str,
    event_fingerprint: str,
    importance: int = 1,
) -> bool:
    probability = official_space_post_probability(
        artist, event_kind=event_kind, importance=importance
    )
    digest = hashlib.sha256(
        f"{artist.get('id') or artist.get('npc_id') or artist.get('name')}|{event_kind}|{event_fingerprint}|official-space".encode("utf-8")
    ).hexdigest()
    roll = int(digest[:12], 16) / float(16 ** 12 - 1)
    return roll <= probability


def audit_profiles(roster_artists: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    roster = [dict(row) for row in roster_artists]
    profiles = load_behavior_profiles().get("profiles") or []
    profile_by_id = {str(row.get("npc_id")): row for row in profiles}
    missing = []
    name_mismatch = []
    invalid_ranges = []
    invalid_behaviors = []
    for artist in roster:
        npc_id = str(artist.get("id") or "")
        profile = profile_by_id.get(npc_id)
        if not profile:
            missing.append(npc_id)
            continue
        if str(profile.get("display_name")) != str(artist.get("display_name")):
            name_mismatch.append(npc_id)
        if profile.get("release_behavior") not in VALID_RELEASE_BEHAVIORS:
            invalid_behaviors.append(npc_id)
        for field in (
            "legacy_score_seed", "legacy_floor", "current_heat_seed", "heat_volatility", "catalog_dependence",
            "commercial_tendency", "experimental_tendency", "marketing_aggressiveness",
            "social_activity", "media_openness", "prestige_preference",
            "collaboration_openness", "tier_selectivity", "genre_flexibility",
            "controversy_risk", "comeback_probability",
        ):
            value = _safe_float(profile.get(field), -1)
            if value < 0 or value > 100:
                invalid_ranges.append(f"{npc_id}:{field}")
    duplicate_ids = len(profile_by_id) != len(profiles)
    archetypes: Dict[str, int] = {}
    career_states: Dict[str, int] = {}
    release_behaviors: Dict[str, int] = {}
    legacy_tiers: Dict[str, int] = {}
    base_tiers: Dict[str, int] = {}
    for profile in profiles:
        for key, target in (
            ("primary_archetype", archetypes),
            ("career_state_seed", career_states),
            ("release_behavior", release_behaviors),
            ("legacy_tier", legacy_tiers),
            ("base_tier", base_tiers),
        ):
            value = str(profile.get(key) or "missing")
            target[value] = target.get(value, 0) + 1
    ok = not any([missing, name_mismatch, invalid_ranges, invalid_behaviors, duplicate_ids]) and len(roster) == len(profiles) == 230
    return {
        "ok": ok,
        "npc_agent_version": NPC_AGENT_VERSION,
        "profile_version": NPC_BEHAVIOR_PROFILE_VERSION,
        "identity_policy": "preserve_real_artist_names_and_existing_profile_images",
        "roster_count": len(roster),
        "profile_count": len(profiles),
        "missing_profiles": missing,
        "name_mismatches": name_mismatch,
        "invalid_ranges": invalid_ranges,
        "invalid_behaviors": invalid_behaviors,
        "duplicate_profile_ids": duplicate_ids,
        "archetype_counts": archetypes,
        "career_state_seed_counts": career_states,
        "release_behavior_counts": release_behaviors,
        "legacy_tier_counts": legacy_tiers,
        "base_tier_counts": base_tiers,
        "artist_reality_contract_version": artist_reality_contract.ARTIST_REALITY_CONTRACT_VERSION,
    }


__all__ = [
    "NPC_AGENT_VERSION", "NPC_BEHAVIOR_PROFILE_VERSION", "NPC_CAREER_STATE_MODEL",
    "NPC_HEAT_MODEL", "NPC_PLAN_MODEL", "load_behavior_profiles", "get_profile",
    "profile_for_artist", "profile_runtime_fields", "apply_profile",
    "annual_plan_behavior", "interpret_career_state", "compute_current_heat",
    "collaboration_score_modifier", "media_score_modifier",
    "social_post_probability_multiplier", "official_space_post_probability",
    "should_use_official_space_account", "audit_profiles",
]
