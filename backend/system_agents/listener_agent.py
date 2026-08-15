"""Listener Agent V1 for Monthly Listener Dynamics.

Sprint 2.2 moves the monthly-listener realism math behind an explicit system
agent.  The agent is deterministic, QA-readable and uses Core-derived artist
signals when available, while keeping the legacy Streamify public API stable.

Authority rules:
- Core Reality Engine remains the source of truth for stage/hype/reach context.
- Listener Agent interprets that context into loyal/current/temp listeners.
- The agent never mutates saves and never calls online/LLM services.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence

import listener_baseline

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

LISTENER_AGENT_VERSION = "3.0D5.5F1.1-listener-agent-aggregate-cohorts-v2.1"
SOFT_VISIBLE_CEILING = 1_000_000_000
MAX_GLOBAL_MONTHLY_LISTENERS = 8_000_000_000
COHORT_WINDOW_WEEKS = 4

TIER_PROFILE: Dict[str, Dict[str, float]] = {
    "emerging": {"loyal_floor": 50_000, "decay_rate": 0.10, "loyal_target_share": 0.45},
    "mid": {"loyal_floor": 700_000, "decay_rate": 0.085, "loyal_target_share": 0.55},
    "big": {"loyal_floor": 6_000_000, "decay_rate": 0.075, "loyal_target_share": 0.60},
    "established": {"loyal_floor": 22_000_000, "decay_rate": 0.065, "loyal_target_share": 0.65},
    "superstar": {"loyal_floor": 55_000_000, "decay_rate": 0.055, "loyal_target_share": 0.72},
    "legend": {"loyal_floor": 90_000_000, "decay_rate": 0.045, "loyal_target_share": 0.75},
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
        return int(float(value))
    except Exception:
        return default


def _tier_profile(tier: Optional[str]) -> Dict[str, float]:
    return TIER_PROFILE.get((tier or "mid").lower(), TIER_PROFILE["mid"])


def _quality_score(quality_hint: Optional[Mapping[str, Any]]) -> float:
    if not quality_hint:
        return 0.5
    q = quality_hint.get("avg_quality") or quality_hint.get("quality") or quality_hint.get("rating") or 60
    qv = _safe_float(q, 60.0)
    return max(0.20, min(1.10, 0.20 + (qv / 100.0) * 0.90))


def initial_loyal_base(entity: Mapping[str, Any]) -> int:
    """Derive NPC loyal base from legacy monthly_listeners/tier.

    Player artists intentionally bypass this helper; they must earn listeners
    from zero.  NPCs keep a tier floor so legendary worlds do not collapse after
    one quiet week.
    """

    existing = _safe_int(entity.get("loyal_monthly_listeners"), 0)
    if existing > 0:
        return existing
    current = _safe_int(entity.get("monthly_listeners"), 0)
    tier = (entity.get("base_tier") or entity.get("career_tier") or "mid").lower()
    share = {
        "emerging": 0.45,
        "mid": 0.55,
        "big": 0.62,
        "established": 0.68,
        "superstar": 0.74,
        "legend": 0.80,
    }.get(tier, 0.55)
    loyal = int(current * share)
    floor = int(_tier_profile(tier)["loyal_floor"])
    return max(loyal, floor // 6)


def _release_conversion_share(qscore: float, hype: float) -> float:
    if qscore < 0.45:
        base = 0.02 + qscore * 0.08
    elif qscore < 0.75:
        base = 0.06 + (qscore - 0.45) * 0.30
    else:
        base = 0.15 + (qscore - 0.75) * 0.45
    hype_mult = 0.85 + (hype / 200.0)
    return max(0.0, min(0.35, base * hype_mult))


def _release_audience_from_streams(weekly_streams: float, replay_value: float) -> float:
    rv = max(0.5, min(1.8, float(replay_value or 1.0)))
    return float(weekly_streams or 0.0) * (0.55 / rv)


def _core_snapshot(entity: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "stage": entity.get("core_reality_stage") or entity.get("career_stage") or "local",
        "core_reality_stage": entity.get("core_reality_stage") or entity.get("career_stage") or "local",
        "core_version": entity.get("core_model_version") or entity.get("core_stream_model_version") or "core_reality_engine",
        "hype_cap": entity.get("core_hype_cap"),
        "stage_score": entity.get("core_reality_stage_score"),
    }



def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _replay_multiplier(value: Any) -> float:
    """Normalize replay to the song storage range (roughly 0.75..1.60).

    Some Core call sites expose a 1..100 replay score while songs persist a
    multiplier. Supporting both keeps the Listener Agent authoritative without
    making routers invent their own conversion.
    """
    raw = _safe_float(value, 1.0)
    if raw > 2.0:
        raw = 0.75 + ((_clamp(raw, 1.0, 100.0) - 38.0) / 58.0) * 0.85
    return _clamp(raw, 0.60, 1.90)


def _quality_unit(value: Any) -> float:
    raw = _safe_float(value, 50.0)
    if raw <= 1.5:
        return _clamp(raw, 0.0, 1.0)
    return _clamp(raw / 100.0, 0.0, 1.0)


def _normalized_player_cohorts(entity: Mapping[str, Any], week: int) -> List[Dict[str, int]]:
    # Only saves that predate aggregate cohorts need the one-time compatibility
    # bootstrap. Once the canonical field exists, an empty list means the
    # temporary four-week audience truly expired and must not be recreated.
    has_canonical_cohort_field = "listener_cohorts_4w" in entity
    raw = entity.get("listener_cohorts_4w") or []
    rows: List[Dict[str, int]] = []
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            bucket_week = _safe_int(item.get("week"), 0)
            active = max(0, _safe_int(item.get("active_unique") or item.get("weekly_unique_listeners"), 0))
            if bucket_week >= int(week) - (COHORT_WINDOW_WEEKS - 1) and active > 0:
                rows.append({
                    "week": bucket_week,
                    "active_unique": active,
                    "new_listeners": max(0, _safe_int(item.get("new_listeners"), 0)),
                    "returning_listeners": max(0, _safe_int(item.get("returning_listeners"), 0)),
                    "reactivated_listeners": max(0, _safe_int(item.get("reactivated_listeners"), 0)),
                    "streams": max(0, _safe_int(item.get("streams"), 0)),
                })
    rows.sort(key=lambda row: row["week"])
    rows = rows[-COHORT_WINDOW_WEEKS:]
    if not rows and not has_canonical_cohort_field:
        legacy_current = max(0, _safe_int(entity.get("current_monthly_listeners") or entity.get("monthly_listeners"), 0))
        if legacy_current > 0:
            rows.append({
                "week": int(week) - 1,
                "active_unique": min(MAX_GLOBAL_MONTHLY_LISTENERS, legacy_current),
                "new_listeners": 0,
                "returning_listeners": legacy_current,
                "reactivated_listeners": 0,
                "streams": 0,
            })
    return rows


def _allocate_returners(cohorts: List[Dict[str, int]], target: int) -> int:
    """Move aggregate people from older buckets into the current bucket.

    No person records are created. Newest cohorts are consumed first because a
    recent listener is more likely to return than somebody near expiry.
    """
    remaining = max(0, int(target))
    moved = 0
    for row in reversed(cohorts):
        if remaining <= 0:
            break
        available = max(0, int(row.get("active_unique") or 0))
        take = min(available, remaining)
        row["active_unique"] = available - take
        remaining -= take
        moved += take
    return moved


def _aggregate_release_audience(
    contributions: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for item in contributions:
        if not isinstance(item, Mapping):
            continue
        streams = max(0, _safe_int(item.get("weekly_streams"), 0))
        if streams <= 0:
            continue
        replay = _replay_multiplier(item.get("replay_value"))
        quality = _quality_unit(item.get("quality") or item.get("avg_quality"))
        release_type = str(item.get("release_type") or "single").lower()
        project_replay = {"single": 1.0, "ep": 1.14, "album": 1.34}.get(release_type, 1.08)
        streams_per_listener = _clamp(
            (1.02 + (replay - 0.60) * 1.45 + quality * 0.38) * project_replay,
            1.02,
            5.2,
        )
        first_period = bool(item.get("is_first_release_period"))
        discovery = 1.08 if first_period else 0.96
        unique = min(streams, int(round((streams / streams_per_listener) * discovery)))
        rows.append({
            "release_id": str(item.get("release_id") or ""),
            "weekly_streams": streams,
            "unique": max(0, unique),
            "replay": replay,
            "quality": quality,
            "first_period": first_period,
            "release_type": release_type,
        })
    if not rows:
        return {
            "weekly_streams": 0,
            "weekly_unique": 0,
            "weighted_quality": 0.5,
            "weighted_replay": 1.0,
            "has_first_period": False,
            "release_count": 0,
        }
    total_streams = sum(row["weekly_streams"] for row in rows)
    sum_unique = sum(row["unique"] for row in rows)
    max_unique = max(row["unique"] for row in rows)
    count = len(rows)
    # The same listener may play several projects. This overlap factor prevents
    # a large catalog or an album campaign from manufacturing duplicate people.
    overlap_factor = 1.0 if count == 1 else max(0.54, 0.78 - (count - 2) * 0.055)
    weekly_unique = max(max_unique, int(round(sum_unique * overlap_factor)))
    weekly_unique = min(MAX_GLOBAL_MONTHLY_LISTENERS, total_streams, weekly_unique)
    weighted_quality = sum(row["quality"] * row["weekly_streams"] for row in rows) / max(1, total_streams)
    weighted_replay = sum(row["replay"] * row["weekly_streams"] for row in rows) / max(1, total_streams)
    return {
        "weekly_streams": total_streams,
        "weekly_unique": weekly_unique,
        "weighted_quality": weighted_quality,
        "weighted_replay": weighted_replay,
        "has_first_period": any(row["first_period"] for row in rows),
        "release_count": count,
    }


def _evaluate_player_aggregate_audience(
    entity: Mapping[str, Any],
    *,
    release_contributions: Sequence[Mapping[str, Any]],
    hype: Optional[float],
    followers: Optional[int],
    week: int,
) -> Dict[str, Any]:
    aggregate = _aggregate_release_audience(release_contributions)
    weekly = int(aggregate["weekly_streams"])
    weekly_unique = int(aggregate["weekly_unique"])
    quality = float(aggregate["weighted_quality"])
    replay = float(aggregate["weighted_replay"])
    first_period = bool(aggregate["has_first_period"])

    cohorts = _normalized_player_cohorts(entity, week)
    active_before = sum(max(0, int(row.get("active_unique") or 0)) for row in cohorts)
    momentum_before = _safe_float(entity.get("listener_momentum"), 0.0)
    earned_loyal_before = max(0, _safe_int(entity.get("earned_loyal_listeners") or entity.get("loyal_monthly_listeners"), 0))
    historical_before = max(
        active_before,
        _safe_int(entity.get("historical_unique_listeners"), 0),
    )

    replay_signal = _clamp((replay - 0.60) / 1.30, 0.0, 1.0)
    loyal_share = _clamp(earned_loyal_before / max(1.0, float(active_before)), 0.0, 1.0)
    returning_share = _clamp(
        0.14 + replay_signal * 0.22 + (momentum_before / 100.0) * 0.18 + loyal_share * 0.24,
        0.08,
        0.78,
    )
    if first_period:
        returning_share = max(0.08, returning_share - 0.06)
    returning_target = min(active_before, int(round(weekly_unique * returning_share)))
    returning = _allocate_returners(cohorts, returning_target)

    remaining_unique = max(0, weekly_unique - returning)
    active_after_returns = sum(max(0, int(row.get("active_unique") or 0)) for row in cohorts)
    lapsed_pool = max(0, historical_before - active_after_returns - returning)
    reactivation_share = _clamp(
        0.035 + (momentum_before / 100.0) * 0.065 + (0.045 if not first_period and weekly > 0 else 0.0),
        0.02,
        0.16,
    )
    reactivated = min(lapsed_pool, int(round(remaining_unique * reactivation_share)))
    new_listeners = max(0, remaining_unique - reactivated)

    if weekly > 0:
        momentum = _clamp(
            momentum_before
            + min(13.0, math.log10(weekly + 1.0) * 2.1)
            + quality * 5.0
            + (3.0 if first_period else 0.0)
            - 4.0,
            0.0,
            100.0,
        )
    else:
        momentum = max(0.0, momentum_before - 5.0)

    retention_rate = _clamp(0.018 + quality * 0.072 + replay_signal * 0.052 + momentum / 2500.0, 0.012, 0.18)
    converted_to_loyal = int(round(
        new_listeners * retention_rate
        + reactivated * retention_rate * 0.42
        + returning * retention_rate * 0.16
    ))
    earned_loyal = min(MAX_GLOBAL_MONTHLY_LISTENERS, earned_loyal_before + max(0, converted_to_loyal))

    fan_rate = _clamp(0.0012 + quality * 0.0075 + replay_signal * 0.0055 + momentum / 20_000.0, 0.001, 0.025)
    fan_diminishing = _clamp(1.0 / (1.0 + _safe_float(entity.get("fans"), 0.0) / 80_000_000.0), 0.20, 1.0)
    new_fans = int(round((
        new_listeners * fan_rate
        + reactivated * fan_rate * 0.55
        + returning * fan_rate * 0.22
    ) * fan_diminishing))

    cohorts = [row for row in cohorts if int(row.get("active_unique") or 0) > 0]
    if weekly_unique > 0:
        cohorts.append({
            "week": int(week),
            "active_unique": int(weekly_unique),
            "new_listeners": int(new_listeners),
            "returning_listeners": int(returning),
            "reactivated_listeners": int(reactivated),
            "streams": int(weekly),
        })
    cohorts = [row for row in cohorts if int(row.get("week") or 0) >= int(week) - (COHORT_WINDOW_WEEKS - 1)]
    cohorts.sort(key=lambda row: int(row.get("week") or 0))
    cohorts = cohorts[-COHORT_WINDOW_WEEKS:]

    active_window = min(
        MAX_GLOBAL_MONTHLY_LISTENERS,
        sum(max(0, int(row.get("active_unique") or 0)) for row in cohorts),
    )
    current = min(MAX_GLOBAL_MONTHLY_LISTENERS, max(active_window, earned_loyal))
    loyal = min(current, earned_loyal)
    temporary = max(0, current - loyal)
    historical = min(MAX_GLOBAL_MONTHLY_LISTENERS, historical_before + new_listeners)
    repeat_streams = max(0, weekly - weekly_unique)
    avg_streams_per_listener = round(weekly / max(1, weekly_unique), 4) if weekly > 0 else 0.0

    reasons = [
        "Player audience uses four aggregate weekly cohorts; no individual listener records are stored",
        "Streams are converted to weekly unique, returning and replay estimates by the Listener Agent",
        "Monthly listeners are the aggregate four-period active window with loyal audience as a subset",
    ]
    if first_period:
        reasons.append("At least one release completed its first commercial performance period")
    if weekly > 0 and not first_period:
        reasons.append("Catalog consumption generated audience without requiring a fresh release flag")

    payload = {
        "immutable_real_listener_base": 0,
        "earned_loyal_listeners": int(loyal),
        "protected_listener_floor": int(loyal),
        "loyal_monthly_listeners": int(loyal),
        "temporary_release_audience": int(temporary),
        "current_monthly_listeners": int(current),
        "listener_momentum": round(momentum, 2),
        "listener_cohorts_4w": cohorts,
        "historical_unique_listeners": int(historical),
        "weekly_unique_listeners": int(weekly_unique),
        "new_weekly_listeners": int(new_listeners),
        "returning_weekly_listeners": int(returning),
        "reactivated_weekly_listeners": int(reactivated),
        "repeat_streams": int(repeat_streams),
        "new_fans": max(0, int(new_fans)),
        "converted_to_loyal": max(0, int(converted_to_loyal)),
        "monthly_listener_window_weeks": COHORT_WINDOW_WEEKS,
        "global_listener_cap": MAX_GLOBAL_MONTHLY_LISTENERS,
    }
    core = _core_snapshot(entity)
    context = AgentInputContext(
        agent_name="listener_agent",
        artist_id=str(entity.get("id") or entity.get("artist_id") or ""),
        week=int(week),
        core_snapshot=core,
        system_context={
            "weekly_streams": int(weekly),
            "weekly_unique_listeners": int(weekly_unique),
            "release_contribution_count": int(aggregate["release_count"]),
            "has_first_release_period": first_period,
            "weighted_quality": round(quality, 4),
            "weighted_replay": round(replay, 4),
            "followers": _safe_int(followers if followers is not None else entity.get("fans"), 0),
            "is_player": True,
            "cohort_window_weeks": COHORT_WINDOW_WEEKS,
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="monthly_listener_update",
        decision="update_aggregate_listener_cohorts",
        allowed=True,
        score=float(current),
        reasons=reasons,
        payload=payload,
        authority=AgentAuthority.CORE_DERIVED,
    )
    warnings = validate_agent_decision(decision)
    return {
        **payload,
        "monthly_listeners": int(current),
        "listener_baseline_version": None,
        "listener_baseline_policy": "player_earned_aggregate_cohorts",
        "listener_agent_version": LISTENER_AGENT_VERSION,
        "listener_agent_decision": decision.as_dict(),
        "listener_agent_warnings": warnings,
        "listener_agent_metrics": {
            "weekly_streams": int(weekly),
            "weekly_unique_listeners": int(weekly_unique),
            "new_weekly_listeners": int(new_listeners),
            "returning_weekly_listeners": int(returning),
            "reactivated_weekly_listeners": int(reactivated),
            "repeat_streams": int(repeat_streams),
            "average_streams_per_listener": avg_streams_per_listener,
            "weighted_quality": round(quality, 4),
            "weighted_replay": round(replay, 4),
            "converted_to_loyal": int(converted_to_loyal),
            "new_fans": int(new_fans),
            "active_window_listeners": int(active_window),
            "cohort_count": len(cohorts),
        },
    }


def evaluate_listener_dynamics(
    entity: Mapping[str, Any],
    *,
    weekly_streams: float,
    has_release_this_week: bool,
    quality_hint: Optional[Mapping[str, Any]] = None,
    hype: Optional[float] = None,
    replay_value: float = 1.0,
    followers: Optional[int] = None,
    is_player: bool = False,
    week: Optional[int] = None,
    release_contributions: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Return the next listener state using the 2.8A three-part model.

    Main NPC formula (frozen for every new save):
      current = immutable_real_listener_base + earned_loyal + temporary

    The immutable base never decays and runtime never contacts Spotify. The
    earned component can grow above that baseline and cool slowly back toward
    it when an NPC loses sustained attention. Temporary release audience rises
    and decays normally. Player artists keep a zero immutable base.
    """

    if is_player and release_contributions is not None:
        return _evaluate_player_aggregate_audience(
            entity,
            release_contributions=release_contributions,
            hype=hype,
            followers=followers,
            week=int(week or 0),
        )

    tier = (entity.get("base_tier") or entity.get("career_tier") or "mid").lower()
    prof = dict(_tier_profile(tier))
    reasons: list[str] = []

    if is_player:
        immutable_base = 0
        earned_loyal = max(0.0, _safe_float(entity.get("earned_loyal_listeners"), 0.0))
        # Old player saves used loyal_monthly_listeners directly.
        if earned_loyal <= 0:
            earned_loyal = max(0.0, _safe_float(entity.get("loyal_monthly_listeners"), 0.0))
        reasons.append("Player immutable listener base is zero; all audience is earned in-save")
    else:
        immutable_base = max(
            0,
            listener_baseline.get_baseline(entity, 0),
            _safe_int(entity.get("immutable_real_listener_base"), 0),
        )
        if immutable_base > 0:
            earned_loyal = float(listener_baseline.earned_loyal_from_entity(entity, baseline=immutable_base))
            reasons.append("Frozen one-time real-world opening baseline is protected from decay")
        else:
            # Defensive compatibility for non-main or legacy entities that are
            # not part of the 230-row immutable snapshot.
            existing_loyal = _safe_int(entity.get("loyal_monthly_listeners"), 0)
            earned_loyal = float(existing_loyal or initial_loyal_base(entity))
            reasons.append("Entity outside the main snapshot uses legacy listener initialization")

    hype_v = _safe_float(hype if hype is not None else entity.get("hype"), 50.0)
    qscore = _quality_score(quality_hint)
    foll = _safe_float(followers if followers is not None else entity.get("followers"), 0.0)
    weekly = max(0.0, _safe_float(weekly_streams, 0.0))
    awareness_mult = 1.0 + min(0.25, math.log10(max(10.0, foll + 1.0)) / 40.0)

    temp = max(0.0, _safe_float(entity.get("temporary_release_audience"), 0.0))
    momentum = _safe_float(entity.get("listener_momentum"), 0.0)

    new_temp_from_release = 0.0
    if has_release_this_week and weekly > 0:
        injection = _release_audience_from_streams(weekly, replay_value)
        injection *= (0.55 + qscore * 0.8)
        injection *= awareness_mult
        new_temp_from_release = injection
        if qscore >= 0.75:
            momentum = min(100.0, momentum + 12.0 + (qscore - 0.75) * 40.0)
            reasons.append("Strong release quality builds temporary audience and momentum")
        else:
            momentum = min(100.0, momentum + 3.0)
            reasons.append("Fresh release creates a bounded temporary audience signal")
    else:
        momentum = max(0.0, momentum - 4.0)
        reasons.append("Catalog-only week decays temporary release momentum")

    temp += new_temp_from_release

    decay = prof["decay_rate"] * (1.10 - min(0.6, momentum / 200.0))
    if has_release_this_week and qscore < 0.45:
        decay += 0.04
        reasons.append("Weak release quality accelerates temporary audience decay")
    temp = max(0.0, temp * (1.0 - decay))

    converted = 0.0
    if temp > 0 and has_release_this_week and new_temp_from_release > 0:
        conv = _release_conversion_share(qscore, hype_v)
        if momentum > 60:
            conv = min(0.35, conv + 0.05)
            reasons.append("High listener momentum improves loyal conversion")
        # Diminishing returns: converting a large percentage is harder for an
        # artist that already owns a very large protected audience.
        protected_before = float(immutable_base) + earned_loyal
        scale = max(0.18, min(1.0, 1.0 / (1.0 + protected_before / 65_000_000.0)))
        converted = min(temp, new_temp_from_release) * conv * 0.45 * scale
        earned_loyal += converted
        temp = max(0.0, temp - converted)
        if converted > 0:
            reasons.append("Part of temporary release reach converted into earned in-save loyal audience")

    # Momentum can add only a tiny earned increment and also obeys diminishing
    # returns. It never changes the immutable snapshot itself.
    momentum_loyal_gain = 0.0
    if momentum > 70 and weekly > 0 and has_release_this_week:
        protected_before = float(immutable_base) + earned_loyal
        momentum_scale = max(0.12, min(1.0, 1.0 / (1.0 + protected_before / 50_000_000.0)))
        momentum_loyal_gain = min(weekly * 0.0045, max(0.0, temp * 0.012)) * momentum_scale
        earned_loyal += momentum_loyal_gain
        if momentum_loyal_gain > 0:
            reasons.append("Sustained consumption added a small earned loyal gain")

    # Only the immutable snapshot is permanent. Audience earned during the
    # simulated career may cool after quiet weeks, but can never pull the NPC
    # below the real-world opening baseline. The rate is deliberately slow so
    # one weak week cannot erase a successful era.
    earned_listener_decay = 0.0
    canonical_decay_enabled = bool(
        entity.get("base_tier")
        or entity.get("base_tier_locked")
        or entity.get("artist_reality_contract_version")
    )
    if (
        canonical_decay_enabled
        and not is_player
        and immutable_base > 0
        and earned_loyal > 0
        and not has_release_this_week
    ):
        decay_rate = 0.0015 + max(0.0, 35.0 - momentum) * 0.00006
        quiet_stream_threshold = max(5_000.0, immutable_base * 0.002)
        if weekly < quiet_stream_threshold:
            decay_rate += 0.001
        decay_rate = min(0.0075, decay_rate)
        earned_listener_decay = min(earned_loyal, earned_loyal * decay_rate)
        earned_loyal = max(0.0, earned_loyal - earned_listener_decay)
        if earned_listener_decay > 0:
            reasons.append("Quiet-week decay cooled earned audience toward the immutable baseline")

    # Follower awareness already amplifies the fresh injection above. Applying
    # it again to the entire carried temporary pool would make quiet weeks grow
    # instead of decay.

    protected_floor = max(0.0, float(immutable_base) + earned_loyal)
    current = protected_floor + temp
    if current > SOFT_VISIBLE_CEILING and immutable_base <= 0:
        overflow = current - SOFT_VISIBLE_CEILING
        current = SOFT_VISIBLE_CEILING + overflow * 0.25
        current = max(current, protected_floor)
        reasons.append("Soft visible ceiling dampened an extreme non-baseline audience")
    current = max(protected_floor, current)

    # Persist the three-part listener model as one internally consistent set
    # of integers. Rounding ``base + earned`` separately from ``earned`` can
    # differ by one on an exact .5 boundary (ROSÉ exposed this after the
    # deterministic long-run QA). Downstream audits correctly reconstruct the
    # protected floor as immutable base + persisted earned listeners, so make
    # that exact invariant authoritative here.
    immutable_base_int = max(0, int(round(immutable_base)))
    earned_loyal_int = max(0, int(round(earned_loyal)))
    temporary_audience_int = max(0, int(round(temp)))
    protected_floor_int = immutable_base_int + earned_loyal_int
    if immutable_base_int > 0:
        # Main NPC contract: current = immutable + earned + temporary.
        current_int = protected_floor_int + temporary_audience_int
    else:
        # Player/legacy entities may still use the non-baseline soft ceiling.
        current_int = max(protected_floor_int, int(round(current)))

    loyal_compat = protected_floor_int
    core = _core_snapshot(entity)
    context = AgentInputContext(
        agent_name="listener_agent",
        artist_id=str(entity.get("id") or entity.get("artist_id") or ""),
        week=week,
        core_snapshot=core,
        system_context={
            "weekly_streams": int(round(weekly)),
            "has_release_this_week": bool(has_release_this_week),
            "quality_score": round(qscore, 4),
            "replay_value": round(float(replay_value or 1.0), 4),
            "followers": int(round(foll)),
            "is_player": bool(is_player),
            "immutable_real_listener_base": int(round(immutable_base)),
            "baseline_policy": listener_baseline.LISTENER_BASELINE_POLICY if immutable_base > 0 else "zero_or_legacy",
        },
    )
    payload = {
        "immutable_real_listener_base": immutable_base_int,
        "earned_loyal_listeners": earned_loyal_int,
        "protected_listener_floor": protected_floor_int,
        "loyal_monthly_listeners": loyal_compat,
        "temporary_release_audience": temporary_audience_int,
        "current_monthly_listeners": current_int,
        "listener_momentum": float(round(momentum, 2)),
        "new_temp_from_release": int(round(new_temp_from_release)),
        "converted_to_loyal": int(round(converted)),
        "momentum_loyal_gain": int(round(momentum_loyal_gain)),
        "earned_listener_decay": int(round(earned_listener_decay)),
        "decay_rate": round(float(decay), 4),
        "awareness_mult": round(float(awareness_mult), 4),
    }
    decision = build_agent_decision(
        context=context,
        decision_type="monthly_listener_update",
        decision="update_listener_fields",
        allowed=True,
        score=float(current_int),
        reasons=reasons,
        payload=payload,
        authority=AgentAuthority.CORE_DERIVED,
    )
    warnings = validate_agent_decision(decision)

    return {
        **payload,
        "monthly_listeners": current_int,
        "listener_baseline_version": listener_baseline.LISTENER_BASELINE_VERSION if immutable_base > 0 else None,
        "listener_baseline_policy": listener_baseline.LISTENER_BASELINE_POLICY if immutable_base > 0 else "zero_or_legacy",
        "listener_agent_version": LISTENER_AGENT_VERSION,
        "listener_agent_decision": decision.as_dict(),
        "listener_agent_warnings": warnings,
        "listener_agent_metrics": {
            "quality_score": round(qscore, 4),
            "new_temp_from_release": int(round(new_temp_from_release)),
            "converted_to_loyal": int(round(converted)),
            "momentum_loyal_gain": int(round(momentum_loyal_gain)),
            "earned_listener_decay": int(round(earned_listener_decay)),
            "decay_rate": round(float(decay), 4),
            "awareness_mult": round(float(awareness_mult), 4),
            "protected_listener_floor": protected_floor_int,
        },
    }
