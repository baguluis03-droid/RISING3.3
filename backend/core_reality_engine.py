"""Rising Star — Core Reality Engine / World Brain.

Sprint 2.1A foundation.

This module is intentionally pure/read-only. It does not write to MongoDB,
modify artist documents, advance weeks, generate events, or mutate releases.
Other systems should consult it to answer reality questions such as:

- What career stage is this artist actually in?
- How much real audience/reach does this artist have this week?
- What is the current hype cap for this stage?
- Is this artist eligible for this press/pitch/collab opportunity?
- What is a realistic feat fee range for this artist?
- Given reach + quality, what stream range is plausible?

Design rule:
    Reach creates opportunity. Quality converts and retains that reach.
    Quality alone must never create large streams from nothing.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple
import math

import artist_reality_contract


CORE_REALITY_VERSION = (
    f"3.0D5.5F1-core-reality-progression-gates|{artist_reality_contract.ARTIST_REALITY_CONTRACT_VERSION}"
)
CORE_STAGE_PROGRESSION_VERSION = "3.0D5.5F1-stage-consistency-v1"


class ArtistStage(str, Enum):
    """Player career stage ordered from no public demand to permanent legend."""

    UNKNOWN = "unknown"
    LOCAL = "local"
    EMERGING = "emerging"
    RISING = "rising"
    BREAKTHROUGH = "breakthrough"
    MAINSTREAM = "mainstream"
    SUPERSTAR = "superstar"
    LEGEND = "legend"

    @property
    def index(self) -> int:
        return list(ArtistStage).index(self)

    @property
    def label(self) -> str:
        return {
            ArtistStage.UNKNOWN: "Unknown",
            ArtistStage.LOCAL: "Local",
            ArtistStage.EMERGING: "Emerging",
            ArtistStage.RISING: "Rising",
            ArtistStage.BREAKTHROUGH: "Breakthrough",
            ArtistStage.MAINSTREAM: "Mainstream",
            ArtistStage.SUPERSTAR: "Superstar",
            ArtistStage.LEGEND: "Legend",
        }[self]


# Hard hype ceilings. Hype is short-term buzz, not permanent fame.
# If a system wants more than the cap, the overflow should become hidden
# "suppressed buzz" / stage-progress pressure, not visible hype 100.
STAGE_HYPE_CAPS: Dict[ArtistStage, int] = {
    ArtistStage.UNKNOWN: 15,
    ArtistStage.LOCAL: 30,
    ArtistStage.EMERGING: 55,
    ArtistStage.RISING: 75,
    ArtistStage.BREAKTHROUGH: 88,
    ArtistStage.MAINSTREAM: 95,
    ArtistStage.SUPERSTAR: 100,
    ArtistStage.LEGEND: 100,
}

# Weekly decay target for visible hype by stage. Early career buzz cools quickly.
STAGE_HYPE_DECAY: Dict[ArtistStage, float] = {
    ArtistStage.UNKNOWN: 0.70,
    ArtistStage.LOCAL: 0.76,
    ArtistStage.EMERGING: 0.82,
    ArtistStage.RISING: 0.87,
    ArtistStage.BREAKTHROUGH: 0.90,
    ArtistStage.MAINSTREAM: 0.93,
    ArtistStage.SUPERSTAR: 0.95,
    ArtistStage.LEGEND: 0.97,
}


@dataclass(frozen=True)
class ReleaseQualityProfile:
    quality_score: float
    replay_value: float
    hook_strength: float
    genre_fit: float
    market_fit: float
    conversion_rate: float
    retention_rate: float
    hit_potential: float
    viral_potential: float
    flop_risk: float
    overall_strength: float


@dataclass(frozen=True)
class ReachProfile:
    fanbase_reach: float
    marketing_reach: float
    playlist_reach: float
    press_reach: float
    space_reach: float
    gig_reach: float
    collab_reach: float
    organic_discovery_reach: float
    total_potential_reach: float
    reach_sources_active: int
    has_meaningful_reach: bool


@dataclass(frozen=True)
class CommercialValueProfile:
    feat_fee_min: int
    feat_fee_recommended: int
    feat_fee_max: int
    npc_interest_score: float
    press_interest_score: float
    marketability_score: float


@dataclass(frozen=True)
class HypeRules:
    current_raw: float
    stage_cap: int
    current_clamped: float
    overflow: float
    decay_rate_per_week: float
    recommended_next_week: float


@dataclass(frozen=True)
class ArtistRealitySnapshot:
    version: str
    artist_id: str
    artist_name: str
    current_week: int
    stage: str
    stage_label: str
    stage_index: int
    stage_score: float
    stage_reasons: List[str]
    audience: Dict[str, Any]
    reach_profile: Dict[str, Any]
    release_quality: Optional[Dict[str, Any]]
    commercial_value: Dict[str, Any]
    hype_rules: Dict[str, Any]
    eligibility_gates: Dict[str, bool]
    diagnosis: str


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        if isinstance(value, bool):
            return float(int(value))
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    return int(round(_safe_float(value, float(default))))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _first_number(mapping: Mapping[str, Any], keys: Iterable[str], default: float = 0.0) -> float:
    for key in keys:
        value = _safe_float(mapping.get(key), default=0.0)
        if value != 0:
            return value
    return default


def _max_regional_value(artist: Mapping[str, Any], context: Optional[Mapping[str, Any]] = None) -> float:
    """Return only 0..100 regional popularity signals.

    Absolute listener counts are audience volume, not popularity points. Mixing
    those units previously promoted tiny artists directly to Superstar.
    """
    context = context or {}
    values: List[float] = []
    for source in (
        artist.get("regional_popularity"),
        artist.get("market_popularity"),
        context.get("regional_popularity"),
    ):
        if isinstance(source, Mapping):
            values.extend(_clamp(_safe_float(value), 0.0, 100.0) for value in source.values())
        else:
            values.append(_clamp(_safe_float(source), 0.0, 100.0))
    return max(values) if values else 0.0


def _regional_market_count(artist: Mapping[str, Any], context: Optional[Mapping[str, Any]] = None, *, threshold: float = 25.0) -> int:
    context = context or {}
    best: Dict[str, float] = {}
    for source in (artist.get("regional_popularity"), artist.get("market_popularity"), context.get("regional_popularity")):
        if not isinstance(source, Mapping):
            continue
        for key, value in source.items():
            best[str(key)] = max(best.get(str(key), 0.0), _clamp(_safe_float(value), 0.0, 100.0))
    return sum(1 for value in best.values() if value >= float(threshold))


def _home_market_value(artist: Mapping[str, Any], context: Optional[Mapping[str, Any]] = None) -> float:
    context = context or {}
    home = str(artist.get("home_market") or artist.get("market") or context.get("home_market") or "").strip()
    if not home:
        return 0.0
    for source in (artist.get("regional_popularity"), context.get("regional_popularity")):
        if isinstance(source, Mapping):
            if home in source:
                return _safe_float(source[home])
            # tolerate BR/Brazil, USA/US style data.
            for key, value in source.items():
                if str(key).strip().lower() == home.lower():
                    return _safe_float(value)
    return 0.0


def calculate_release_quality_profile(
    release: Optional[Mapping[str, Any]] = None,
    *,
    artist_skills: Optional[Mapping[str, Any]] = None,
    genre_fit: Optional[float] = None,
    market_fit: Optional[float] = None,
) -> ReleaseQualityProfile:
    """Return the conversion/retention profile of a song or release.

    Important: this profile does not create reach by itself. A great song with
    no audience, no marketing, no playlist and no press remains small until
    something exposes people to it.
    """
    release = release or {}
    artist_skills = artist_skills or {}

    # Support existing project field names.
    quality = _first_number(
        release,
        ("avg_quality", "quality_score", "quality", "song_quality", "score"),
        default=50.0,
    )
    replay = _first_number(release, ("replay_value", "replay", "retention", "stickiness"), default=quality)
    # Legacy songs store replay_value as a 0.75..1.60 multiplier. If a caller
    # passes that raw value, map it to a 1..100 score so retention is not
    # accidentally treated as terrible.
    if 0 < replay <= 2.0:
        replay = 38.0 + ((replay - 0.75) / max(0.01, 1.60 - 0.75)) * 58.0
    hook = _first_number(release, ("hook_strength", "hook", "catchiness"), default=(quality * 0.62 + replay * 0.38))

    # Skills can refine weak/missing release data, but cannot replace release quality entirely.
    if artist_skills:
        vocal = _safe_float(artist_skills.get("vocals") or artist_skills.get("vocal"))
        writing = _safe_float(artist_skills.get("songwriting") or artist_skills.get("writing"))
        production = _safe_float(artist_skills.get("production"))
        performance = _safe_float(artist_skills.get("performance"))
        skill_signal = (vocal * 0.18 + writing * 0.34 + production * 0.28 + performance * 0.20)
        if skill_signal > 0:
            quality = quality * 0.82 + skill_signal * 0.18
            replay = replay * 0.86 + ((writing + production) / 2.0) * 0.14
            hook = hook * 0.88 + ((performance + writing) / 2.0) * 0.12

    quality = _clamp(quality, 1.0, 100.0)
    replay = _clamp(replay, 1.0, 100.0)
    hook = _clamp(hook, 1.0, 100.0)
    genre = _clamp(genre_fit if genre_fit is not None else _safe_float(release.get("genre_fit"), 0.72), 0.20, 1.20)
    market = _clamp(market_fit if market_fit is not None else _safe_float(release.get("market_fit"), 0.72), 0.20, 1.20)

    # Conversion = listener clicked/pressed play after being reached.
    # Retention = listener repeats/saves/keeps listening after trying it.
    # Both include fit, not only quality, to avoid quality becoming a magic proxy.
    conversion = 0.035 + (quality / 100.0) * 0.105 + (hook / 100.0) * 0.090
    conversion *= (0.78 + genre * 0.16 + market * 0.12)
    conversion = _clamp(conversion, 0.025, 0.285)

    retention = 0.22 + (replay / 100.0) * 0.34 + (quality / 100.0) * 0.16
    retention *= (0.86 + genre * 0.08 + market * 0.06)
    retention = _clamp(retention, 0.18, 0.82)

    hit_potential = _clamp((quality * 0.44 + replay * 0.34 + hook * 0.16 + genre * 50 * 0.03 + market * 50 * 0.03) / 100.0, 0.01, 0.99)
    viral_potential = _clamp((hook / 100.0) * 0.45 + (replay / 100.0) * 0.30 + (market - 0.2) * 0.12, 0.01, 0.92)
    flop_risk = _clamp(0.82 - (quality / 100.0) * 0.38 - (replay / 100.0) * 0.28 - (hook / 100.0) * 0.12, 0.03, 0.95)
    overall = (quality + replay + hook) / 3.0

    return ReleaseQualityProfile(
        quality_score=round(quality, 2),
        replay_value=round(replay, 2),
        hook_strength=round(hook, 2),
        genre_fit=round(genre, 3),
        market_fit=round(market, 3),
        conversion_rate=round(conversion, 5),
        retention_rate=round(retention, 5),
        hit_potential=round(hit_potential, 4),
        viral_potential=round(viral_potential, 4),
        flop_risk=round(flop_risk, 4),
        overall_strength=round(overall, 2),
    )


def calculate_artist_stage(
    artist: Mapping[str, Any],
    context: Optional[Mapping[str, Any]] = None,
) -> Tuple[ArtistStage, float, List[str]]:
    """Calculate real career stage from multiple grounded signals.

    Stage should represent actual demand, not a one-week hype spike. This first
    foundation version reads existing save state. Future integration can add a
    weekly stage streak/history collection to make promotions require 2-3 stable
    weeks, as recommended by the external audits.
    """
    context = context or {}
    fans = _safe_float(artist.get("fans") or artist.get("followers"))
    loyal = _safe_float(artist.get("loyal_monthly_listeners"))
    current_listeners = _safe_float(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"))
    weekly_streams = _safe_float(context.get("weekly_streams") or artist.get("weekly_streams") or artist.get("streams_this_week"))
    fame = _safe_float(artist.get("fame"))
    reputation = _safe_float(artist.get("reputation") or artist.get("career_reputation"))
    max_regional = _max_regional_value(artist, context)
    home_regional = _home_market_value(artist, context)
    billbowl_presence = _safe_float(context.get("billbowl_presence"))
    active_playlist_count = len(context.get("active_playlists") or [])
    completed_press_recent = _safe_float(context.get("completed_press_recent"))
    total_streams = _safe_float(artist.get("total_streams") or context.get("total_streams"))
    career_weeks = _safe_int(context.get("current_week") or artist.get("current_week") or artist.get("week"), 1)
    legacy_score = _safe_float(artist.get("legacy_score") or artist.get("career_legacy") or context.get("legacy_score"))
    major_awards = _safe_int(artist.get("major_awards") or artist.get("major_awards_won") or context.get("major_awards"), 0)
    number_one_hits = _safe_int(artist.get("number_one_hits") or context.get("number_one_hits"), 0)
    active_markets_25 = _regional_market_count(artist, context, threshold=25.0)
    active_markets_55 = _regional_market_count(artist, context, threshold=55.0)

    # Recent release signal is intentionally small: quality/performance can help
    # stage progress, but should not promote a zero-audience artist by itself.
    release_signal = 0.0
    recent_releases = context.get("recent_releases") or []
    if isinstance(recent_releases, list):
        for release in recent_releases[-3:]:
            if not isinstance(release, Mapping):
                continue
            quality = _safe_float(release.get("avg_quality") or release.get("quality_score"), 50.0)
            streams = _safe_float(release.get("weekly_streams") or release.get("total_streams") or release.get("streams"))
            release_signal += min(14.0, quality / 12.0) + min(28.0, streams / 2500.0)

    # Diminishing returns via roots/logs prevent one field from dominating.
    score = 0.0
    score += math.sqrt(max(0.0, fans)) * 1.55
    score += math.sqrt(max(0.0, loyal)) * 1.85
    score += math.sqrt(max(0.0, current_listeners)) * 1.05
    score += math.sqrt(max(0.0, weekly_streams)) * 0.62
    score += fame * 1.10
    score += reputation * 0.95
    score += max_regional * 0.70
    score += home_regional * 0.25
    score += min(50.0, release_signal) * 0.55
    score += min(45.0, billbowl_presence * 10.0)
    score += min(36.0, active_playlist_count * 6.0)
    score += min(28.0, completed_press_recent * 3.5)

    reasons: List[str] = []
    if fans > 0:
        reasons.append(f"fans={int(fans)}")
    if current_listeners > 0:
        reasons.append(f"listeners={int(current_listeners)}")
    if weekly_streams > 0:
        reasons.append(f"weekly_streams={int(weekly_streams)}")
    if max_regional > 0:
        reasons.append(f"regional={round(max_regional, 1)}")
    if active_playlist_count:
        reasons.append(f"playlists={active_playlist_count}")
    if not reasons:
        reasons.append("no_real_public_demand_yet")

    # Stage is a durable career classification, not a one-week viral badge.
    # Hard minimums prevent any single score component from carrying the artist.
    previous_stage = str(
        artist.get("core_reality_stage") or artist.get("career_stage") or ""
    ).strip().lower()
    legend_locked = previous_stage == ArtistStage.LEGEND.value or bool(
        artist.get("legend_status_locked") or artist.get("core_legend_locked")
    )

    superstar_earned = (
        score >= 4_500
        and fans >= 2_000_000
        and current_listeners >= 15_000_000
        and total_streams >= 250_000_000
        and fame >= 80
        and reputation >= 65
        and max_regional >= 65
        and active_markets_55 >= 4
    )
    legend_earned = (
        superstar_earned
        and score >= 8_000
        and fans >= 8_000_000
        and current_listeners >= 40_000_000
        and total_streams >= 2_000_000_000
        and fame >= 95
        and reputation >= 90
        and career_weeks >= 520
        and (legacy_score >= 85 or (major_awards >= 3 and number_one_hits >= 10))
    )

    breakthrough_signals = sum((
        fans >= 50_000,
        current_listeners >= 250_000,
        weekly_streams >= 100_000,
        total_streams >= 5_000_000,
        fame >= 35,
        active_markets_25 >= 2,
    ))
    mainstream_signals = sum((
        fans >= 350_000,
        current_listeners >= 2_500_000,
        weekly_streams >= 750_000,
        total_streams >= 50_000_000,
        fame >= 58,
        reputation >= 45,
        active_markets_25 >= 4,
    ))
    rising_signals = sum((
        fans >= 5_000,
        current_listeners >= 25_000,
        weekly_streams >= 30_000,
        total_streams >= 250_000,
        max_regional >= 25,
    ))
    emerging_signals = sum((
        fans >= 500,
        current_listeners >= 2_500,
        weekly_streams >= 6_500,
        total_streams >= 25_000,
        max_regional >= 12,
    ))

    if legend_locked:
        stage = ArtistStage.LEGEND
        reasons.append("legend_status_locked")
    elif legend_earned:
        stage = ArtistStage.LEGEND
        reasons.append("legend_threshold_earned")
    elif superstar_earned:
        stage = ArtistStage.SUPERSTAR
        reasons.append("superstar_hard_gates_earned")
    elif score >= 1_450 and mainstream_signals >= 5:
        stage = ArtistStage.MAINSTREAM
    elif score >= 760 and breakthrough_signals >= 4:
        stage = ArtistStage.BREAKTHROUGH
    elif score >= 330 and rising_signals >= 3:
        stage = ArtistStage.RISING
    elif score >= 105 and emerging_signals >= 2:
        stage = ArtistStage.EMERGING
    elif score >= 28 or fans >= 120 or current_listeners >= 450 or weekly_streams >= 1_500:
        stage = ArtistStage.LOCAL
    else:
        stage = ArtistStage.UNKNOWN

    return stage, round(score, 3), reasons[:8]



def resolve_stage_progression(artist: Mapping[str, Any], candidate_stage: Any) -> Dict[str, Any]:
    """Apply promotion/decline consistency without mutating the artist.

    New saves require repeated eligible weeks. Legacy saves from the broken
    mixed-unit model receive one immediate repair. Legend is permanent.
    """
    try:
        candidate = candidate_stage if isinstance(candidate_stage, ArtistStage) else ArtistStage(str(candidate_stage))
    except Exception:
        candidate = ArtistStage.UNKNOWN
    try:
        previous = ArtistStage(str(artist.get("core_reality_stage") or ArtistStage.UNKNOWN.value))
    except Exception:
        previous = ArtistStage.UNKNOWN

    if previous == ArtistStage.LEGEND or bool(artist.get("core_legend_locked")):
        return {
            "stage": ArtistStage.LEGEND.value,
            "candidate": ArtistStage.LEGEND.value,
            "candidate_weeks": 0,
            "decline_weeks": 0,
            "peak_stage": ArtistStage.LEGEND.value,
            "model_version": CORE_STAGE_PROGRESSION_VERSION,
            "changed": previous != ArtistStage.LEGEND,
            "reason": "legend_status_locked",
        }

    current_model = str(artist.get("core_stage_progression_version") or "") == CORE_STAGE_PROGRESSION_VERSION
    if not current_model:
        peak = candidate if candidate.index >= previous.index else previous
        return {
            "stage": candidate.value,
            "candidate": candidate.value,
            "candidate_weeks": 0,
            "decline_weeks": 0,
            "peak_stage": peak.value,
            "model_version": CORE_STAGE_PROGRESSION_VERSION,
            "changed": candidate != previous,
            "reason": "legacy_stage_model_repaired",
        }

    stored_candidate = str(artist.get("core_stage_candidate") or "")
    candidate_weeks = _safe_int(artist.get("core_stage_candidate_weeks"), 0)
    decline_weeks = _safe_int(artist.get("core_stage_decline_weeks"), 0)
    resolved = previous
    reason = "stage_held"

    promotion_weeks = {
        ArtistStage.LOCAL: 2,
        ArtistStage.EMERGING: 2,
        ArtistStage.RISING: 3,
        ArtistStage.BREAKTHROUGH: 4,
        ArtistStage.MAINSTREAM: 6,
        ArtistStage.SUPERSTAR: 12,
        ArtistStage.LEGEND: 26,
    }
    if candidate.index > previous.index:
        candidate_weeks = candidate_weeks + 1 if stored_candidate == candidate.value else 1
        decline_weeks = 0
        required = promotion_weeks.get(candidate, 3)
        if candidate_weeks >= required:
            resolved = list(ArtistStage)[min(previous.index + 1, candidate.index)]
            candidate_weeks = 0
            reason = "promotion_consistency_earned"
        else:
            reason = "promotion_consistency_pending"
    elif candidate.index < previous.index:
        candidate_weeks = 0
        decline_weeks += 1
        required = 12 if previous == ArtistStage.SUPERSTAR else 5
        if decline_weeks >= required:
            resolved = list(ArtistStage)[max(candidate.index, previous.index - 1)]
            decline_weeks = 0
            reason = "sustained_decline_confirmed"
        else:
            reason = "decline_hysteresis_pending"
    else:
        candidate_weeks = 0
        decline_weeks = 0

    try:
        old_peak = ArtistStage(str(artist.get("core_stage_peak") or previous.value))
    except Exception:
        old_peak = previous
    peak = resolved if resolved.index > old_peak.index else old_peak
    return {
        "stage": resolved.value,
        "candidate": candidate.value,
        "candidate_weeks": candidate_weeks,
        "decline_weeks": decline_weeks,
        "peak_stage": peak.value,
        "model_version": CORE_STAGE_PROGRESSION_VERSION,
        "changed": resolved != previous,
        "reason": reason,
    }

def get_hype_rules(stage: ArtistStage, current_hype: Any = 0) -> HypeRules:
    raw = max(0.0, _safe_float(current_hype))
    cap = STAGE_HYPE_CAPS[stage]
    clamped = min(raw, cap)
    overflow = max(0.0, raw - cap)
    decay = STAGE_HYPE_DECAY[stage]

    # Decay toward the stage's healthy buzz range, not necessarily to zero.
    healthy_floor = stage.index * 3.0
    next_week = max(healthy_floor, clamped * decay)

    return HypeRules(
        current_raw=round(raw, 2),
        stage_cap=cap,
        current_clamped=round(clamped, 2),
        overflow=round(overflow, 2),
        decay_rate_per_week=decay,
        recommended_next_week=round(next_week, 2),
    )


def calculate_reach_profile(
    artist: Mapping[str, Any],
    stage: ArtistStage,
    context: Optional[Mapping[str, Any]] = None,
) -> ReachProfile:
    """Calculate real exposure sources for this week.

    A zero player should have tiny reach. Marketing, gigs, playlists, press,
    Space and collabs are explicit reach sources.
    """
    context = context or {}
    fans = _safe_float(artist.get("fans") or artist.get("followers"))
    loyal = _safe_float(artist.get("loyal_monthly_listeners"))
    listeners = _safe_float(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"))

    fanbase_reach = fans * 0.85 + loyal * 1.75 + listeners * 0.045

    marketing_reach = _safe_float(context.get("marketing_reach"))
    marketing_spend = _safe_float(context.get("marketing_spend"))
    if marketing_reach <= 0 and marketing_spend > 0:
        # Conservative baseline: spend buys impressions, not guaranteed streams.
        marketing_reach = min(45000.0, marketing_spend * 0.65)

    playlist_reach = 0.0
    for playlist in context.get("active_playlists") or []:
        if not isinstance(playlist, Mapping):
            continue
        playlist_reach += _safe_float(
            playlist.get("effective_reach")
            or playlist.get("reach_contribution")
            or playlist.get("estimated_reach")
        )

    press_reach = _safe_float(context.get("press_reach"))
    if press_reach <= 0:
        press_reach = _safe_float(context.get("press_active_count")) * 750.0

    space_reach = _safe_float(context.get("space_reach"))
    space_buzz = _safe_float(context.get("space_buzz"))
    if space_reach <= 0 and space_buzz > 0:
        space_reach = min(15000.0, space_buzz * 1800.0)

    gig_reach = _safe_float(context.get("gig_recent_reach") or context.get("gig_reach"))
    collab_reach = _safe_float(context.get("collab_reach"))

    # Organic discovery is intentionally tiny for unknown artists.
    organic_by_stage = {
        ArtistStage.UNKNOWN: 70.0,
        ArtistStage.LOCAL: 180.0,
        ArtistStage.EMERGING: 520.0,
        ArtistStage.RISING: 1700.0,
        ArtistStage.BREAKTHROUGH: 6500.0,
        ArtistStage.MAINSTREAM: 22000.0,
        ArtistStage.SUPERSTAR: 85000.0,
        ArtistStage.LEGEND: 120000.0,
    }[stage]
    hype = get_hype_rules(stage, artist.get("hype", 0)).current_clamped
    organic = organic_by_stage + hype * (2.0 + stage.index * 0.7)

    sources = [
        fanbase_reach,
        marketing_reach,
        playlist_reach,
        press_reach,
        space_reach,
        gig_reach,
        collab_reach,
        organic,
    ]
    active_count = sum(1 for value in sources[:-1] if value > 0)  # organic is always background.
    total = sum(sources)

    # Hard caps protect early career until real systems provide reach.
    if stage == ArtistStage.UNKNOWN:
        total = min(total, 2200.0 if active_count else 220.0)
    elif stage == ArtistStage.LOCAL:
        total = min(total, 12000.0 if active_count else 1250.0)
    elif stage == ArtistStage.EMERGING:
        total = min(total, 60000.0)

    return ReachProfile(
        fanbase_reach=round(fanbase_reach, 2),
        marketing_reach=round(marketing_reach, 2),
        playlist_reach=round(playlist_reach, 2),
        press_reach=round(press_reach, 2),
        space_reach=round(space_reach, 2),
        gig_reach=round(gig_reach, 2),
        collab_reach=round(collab_reach, 2),
        organic_discovery_reach=round(organic, 2),
        total_potential_reach=round(max(0.0, total), 2),
        reach_sources_active=active_count,
        has_meaningful_reach=total >= 500.0 or active_count >= 1,
    )


def get_commercial_value_profile(
    artist: Mapping[str, Any],
    stage: ArtistStage,
    context: Optional[Mapping[str, Any]] = None,
) -> CommercialValueProfile:
    """Commercial value of the artist, especially for feat pricing.

    This is based on the player's value, not the NPC's value. A superstar NPC
    inviting an unknown player should not automatically pay superstar money.
    """
    context = context or {}
    fans = _safe_float(artist.get("fans") or artist.get("followers"))
    listeners = _safe_float(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"))
    weekly_streams = _safe_float(context.get("weekly_streams") or artist.get("weekly_streams") or artist.get("streams_this_week"))
    reputation = _safe_float(artist.get("reputation") or artist.get("career_reputation"))
    fame = _safe_float(artist.get("fame"))
    max_regional = _max_regional_value(artist, context)

    value_score = (
        stage.index * 13.0
        + math.sqrt(max(0.0, fans)) * 0.44
        + math.sqrt(max(0.0, listeners)) * 0.23
        + math.sqrt(max(0.0, weekly_streams)) * 0.13
        + reputation * 0.28
        + fame * 0.20
        + max_regional * 0.16
    )

    # Dollar ranges are intentionally low in early game.
    base = 180 + (value_score ** 1.42) * 18
    if stage == ArtistStage.UNKNOWN:
        fee_min, fee_rec, fee_max = 0, min(500, int(base * 0.55)), min(2000, int(base * 1.35))
    elif stage == ArtistStage.LOCAL:
        fee_min, fee_rec, fee_max = 250, min(2500, int(base * 0.75)), min(8500, int(base * 1.75))
    elif stage == ArtistStage.EMERGING:
        fee_min, fee_rec, fee_max = 1200, int(base * 0.95), min(35000, int(base * 2.10))
    elif stage == ArtistStage.RISING:
        fee_min, fee_rec, fee_max = 6000, int(base * 1.15), min(150000, int(base * 2.55))
    else:
        fee_min, fee_rec, fee_max = int(base * 0.65), int(base * 1.25), int(base * 3.2)

    # Ensure ordered ranges.
    fee_rec = max(fee_min, fee_rec)
    fee_max = max(fee_rec, fee_max)

    npc_interest = _clamp(8 + stage.index * 10 + fame * 0.25 + reputation * 0.16 + math.sqrt(max(0, weekly_streams)) * 0.04, 0, 100)
    press_interest = _clamp(5 + stage.index * 11 + fame * 0.26 + max_regional * 0.18 + math.sqrt(max(0, weekly_streams)) * 0.025, 0, 100)
    marketability = _clamp(value_score, 0, 100)

    return CommercialValueProfile(
        feat_fee_min=int(round(fee_min)),
        feat_fee_recommended=int(round(fee_rec)),
        feat_fee_max=int(round(fee_max)),
        npc_interest_score=round(npc_interest, 2),
        press_interest_score=round(press_interest, 2),
        marketability_score=round(marketability, 2),
    )


def calculate_eligibility_gates(
    artist: Mapping[str, Any],
    stage: ArtistStage,
    reach: ReachProfile,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, bool]:
    """Central gates for systems that used to decide in isolation."""
    context = context or {}
    fans = _safe_float(artist.get("fans") or artist.get("followers"))
    listeners = _safe_float(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"))
    weekly_streams = _safe_float(context.get("weekly_streams") or artist.get("weekly_streams") or artist.get("streams_this_week"))
    fame = _safe_float(artist.get("fame"))
    reputation = _safe_float(artist.get("reputation") or artist.get("career_reputation"))
    home_market = _home_market_value(artist, context)
    max_regional = _max_regional_value(artist, context)
    has_recent_release = bool(context.get("has_recent_release") or context.get("recent_releases"))
    has_marketing = reach.marketing_reach > 0
    has_gigs = reach.gig_reach > 0
    has_real_reach_source = reach.reach_sources_active > 0

    # Press: recent release alone is not enough. It needs some sign of reach.
    local_press_signal = (
        home_market >= 30
        or fans >= 75
        or weekly_streams >= 600
        or (has_recent_release and (has_marketing or has_gigs or reach.total_potential_reach >= 500))
    )

    return {
        # Press / media gates.
        "can_get_obscure_blog": bool(local_press_signal),
        "can_get_local_blog": bool(home_market >= 35 or fans >= 120 or weekly_streams >= 900),
        "can_get_niche_podcast": bool(stage.index >= 1 and (fans >= 250 or weekly_streams >= 1800 or home_market >= 40)),
        "can_get_regional_radio": bool(stage.index >= 2 and (listeners >= 2500 or weekly_streams >= 7000 or max_regional >= 48)),
        "can_get_national_media": bool(stage.index >= 3 and (weekly_streams >= 25000 or fame >= 30 or listeners >= 12000)),
        "can_get_premium_global_media": bool(stage.index >= 4 and (weekly_streams >= 85000 or fame >= 55 or listeners >= 65000)),

        # Playlist/pitch gates.
        "can_pitch_discovery_playlists": bool(has_recent_release and (has_real_reach_source or stage.index >= 1)),
        "can_pitch_fresh_finds": bool(has_recent_release and (stage.index <= 2) and (has_real_reach_source or weekly_streams >= 250)),
        "can_pitch_on_the_rise": bool(has_recent_release and stage.index <= 3 and (weekly_streams >= 900 or fans >= 120 or has_marketing or has_gigs)),
        "can_pitch_viral_hits": bool(stage.index >= 2 and weekly_streams >= 6500),
        "can_pitch_premium_playlists": bool(stage.index >= 3 and (weekly_streams >= 22000 or listeners >= 8500 or fame >= 32)),
        "can_pitch_today_top_hits": bool(stage.index >= 4 and weekly_streams >= 65000),

        # Collab/feat gates.
        # Collab gates require real audience signals. Stage alone is not enough
        # because early saves may carry neutral reputation/popularity defaults.
        "can_receive_inbound_collab_small": bool(
            fans >= 80 or weekly_streams >= 1000 or listeners >= 500 or max_regional >= 18 or stage.index >= 2
        ),
        "can_receive_inbound_collab_mid": bool(
            stage.index >= 2 and (fans >= 600 or weekly_streams >= 4500 or listeners >= 2500 or max_regional >= 35)
        ),
        "can_receive_inbound_collab_major": bool(
            stage.index >= 3 and (listeners >= 9000 or weekly_streams >= 22000 or fame >= 28)
        ),
        "can_charge_meaningful_feat_fee": bool(
            stage.index >= 2 or weekly_streams >= 6500 or listeners >= 2500 or fans >= 600
        ),

        # Social / editorial gates.
        "can_generate_meaningful_space_buzz": bool(stage.index >= 2 or weekly_streams >= 6500 or fame >= 18),
        "can_trigger_billbowl_article": bool(stage.index >= 3 or weekly_streams >= 30000),

        # Overall early-economy guard.
        "economy_is_early_game": bool(stage.index <= 1 and weekly_streams < 10000 and listeners < 3500),
    }


def calculate_streams_from_funnel(
    reach: ReachProfile | Mapping[str, Any],
    release_quality: ReleaseQualityProfile | Mapping[str, Any],
    *,
    stage: ArtistStage = ArtistStage.UNKNOWN,
    timing_multiplier: float = 1.0,
    luck_multiplier: float = 1.0,
    marketing_efficiency: float = 1.0,
) -> Dict[str, Any]:
    """Recommended stream math for future integration.

    Deterministic and clamped. This does not mutate a release. It returns a
    plausible range, not a random single value, so systems can use seeded world
    randomness outside the Core if needed.

    The helper accepts either dataclass instances or plain dicts because most
    existing routers serialize snapshots as dictionaries.
    """
    timing = _clamp(timing_multiplier, 0.14, 1.45)
    luck = _clamp(luck_multiplier, 0.85, 1.15)  # Claude/Gemini: no free luck explosions.
    marketing = _clamp(marketing_efficiency, 0.50, 1.85)

    def read(obj: Any, key: str, default: float = 0.0) -> float:
        if isinstance(obj, Mapping):
            return _safe_float(obj.get(key), default)
        return _safe_float(getattr(obj, key, default), default)

    total_reach = read(reach, "total_potential_reach")
    active_sources = read(reach, "reach_sources_active")
    conversion = read(release_quality, "conversion_rate")
    retention = read(release_quality, "retention_rate")

    central = total_reach * conversion * retention
    central *= timing * luck * marketing

    # New artists cannot explode without explicit meaningful reach. If reach is
    # tiny, quality can make the small group repeat but cannot summon listeners.
    if stage == ArtistStage.UNKNOWN:
        central = min(central, 450.0 if active_sources else 120.0)
    elif stage == ArtistStage.LOCAL:
        central = min(central, 3500.0 if active_sources else 650.0)
    elif stage == ArtistStage.EMERGING:
        central = min(central, 25000.0)

    low = max(0, int(round(central * 0.78)))
    expected = max(0, int(round(central)))
    high = max(expected, int(round(central * 1.22)))

    return {
        "low": low,
        "expected": expected,
        "high": high,
        "formula": "reach × conversion × retention × timing × bounded_luck × marketing_efficiency",
        "notes": "Quality controls conversion/retention; it does not create reach by itself.",
    }


def get_realistic_feat_fee_range(
    player_artist: Mapping[str, Any],
    *,
    npc_artist: Optional[Mapping[str, Any]] = None,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Return what the player can realistically ask for a feat.

    NPC tier can influence strategic desire, but the range is anchored to the
    player's real commercial value.
    """
    snapshot = get_artist_reality_snapshot(player_artist, context=context)
    commercial = snapshot.commercial_value

    npc_power_index = None
    if npc_artist:
        npc_reality = get_npc_artist_reality_profile(npc_artist)
        npc_tier = str((npc_reality.get("commercial_power") or {}).get("tier") or "emerging")
        npc_power_index = {
            "emerging": 2,
            "mid": 3,
            "big": 4,
            "established": 5,
            "superstar": 6,
            "headliner": 7,
        }.get(npc_tier, 2)

    strategic_note = "anchored_to_player_value"
    max_accept = commercial["feat_fee_recommended"] * 1.25
    if npc_power_index is not None and npc_power_index >= snapshot.stage_index + 2:
        # Big artists do not pay millions to unknowns, but may tolerate a small strategic premium.
        max_accept *= 1.10
        strategic_note = "small_strategic_premium_for_large_npc"

    return {
        "min_ask": int(commercial["feat_fee_min"]),
        "recommended_ask": int(commercial["feat_fee_recommended"]),
        "max_reasonable_ask": int(commercial["feat_fee_max"]),
        "npc_likely_accepts_below": int(round(max_accept)),
        "stage": snapshot.stage,
        "note": strategic_note,
    }


def evaluate_feat_ask(
    player_artist: Mapping[str, Any],
    requested_fee: Any,
    *,
    npc_artist: Optional[Mapping[str, Any]] = None,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate a player fee ask: accept, counter, or reject.

    This is a pure recommendation helper for future Collab integration.
    """
    requested = max(0, _safe_int(requested_fee))
    fee_range = get_realistic_feat_fee_range(player_artist, npc_artist=npc_artist, context=context)
    likely = fee_range["npc_likely_accepts_below"]
    max_reasonable = fee_range["max_reasonable_ask"]

    if requested <= likely:
        decision = "accept"
        counter = requested
        reason = "ask_is_within_realistic_player_value"
    elif requested <= max_reasonable:
        decision = "counter"
        counter = likely
        reason = "ask_is_high_but_counterable"
    else:
        decision = "reject"
        counter = likely
        reason = "ask_exceeds_player_commercial_value"

    return {
        "decision": decision,
        "requested_fee": requested,
        "counter_offer": int(counter),
        "fee_range": fee_range,
        "reason": reason,
    }


def get_artist_reality_snapshot(
    artist: Mapping[str, Any],
    *,
    context: Optional[Mapping[str, Any]] = None,
    release: Optional[Mapping[str, Any]] = None,
) -> ArtistRealitySnapshot:
    """Main read-only snapshot that all systems should consult."""
    context = dict(context or {})
    if release is None and isinstance(context.get("current_release"), Mapping):
        release = context.get("current_release")  # type: ignore[assignment]

    stage, score, reasons = calculate_artist_stage(artist, context=context)
    reach = calculate_reach_profile(artist, stage, context=context)
    quality = None
    if release:
        quality = calculate_release_quality_profile(
            release,
            artist_skills=context.get("artist_skills") if isinstance(context.get("artist_skills"), Mapping) else None,
            genre_fit=context.get("genre_fit") if context.get("genre_fit") is not None else None,
            market_fit=context.get("market_fit") if context.get("market_fit") is not None else None,
        )
    commercial = get_commercial_value_profile(artist, stage, context=context)
    hype = get_hype_rules(stage, artist.get("hype", 0))
    gates = calculate_eligibility_gates(artist, stage, reach, context=context)

    audience = {
        "fans": _safe_int(artist.get("fans") or artist.get("followers")),
        "current_monthly_listeners": _safe_int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners")),
        "loyal_monthly_listeners": _safe_int(artist.get("loyal_monthly_listeners")),
        "weekly_streams": _safe_int(context.get("weekly_streams") or artist.get("weekly_streams") or artist.get("streams_this_week")),
        "max_regional_popularity": round(_max_regional_value(artist, context), 2),
        "home_market_popularity": round(_home_market_value(artist, context), 2),
    }

    diagnosis = _build_diagnosis(stage, reach, gates)

    return ArtistRealitySnapshot(
        version=CORE_REALITY_VERSION,
        artist_id=str(artist.get("id") or artist.get("artist_id") or "unknown"),
        artist_name=str(artist.get("name") or artist.get("artist_name") or "Unknown Artist"),
        current_week=_safe_int(context.get("current_week") or artist.get("current_week") or artist.get("week"), 1),
        stage=stage.value,
        stage_label=stage.label,
        stage_index=stage.index,
        stage_score=score,
        stage_reasons=reasons,
        audience=audience,
        reach_profile=asdict(reach),
        release_quality=asdict(quality) if quality else None,
        commercial_value=asdict(commercial),
        hype_rules=asdict(hype),
        eligibility_gates=gates,
        diagnosis=diagnosis,
    )


def get_npc_artist_reality_profile(
    artist: Mapping[str, Any],
    *,
    market: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the canonical fixed + dynamic NPC truth for system agents.

    NPCs do not use the player's progressive ``ArtistStage`` ladder. Their
    immutable base tier and current commercial power are deliberately separate.
    """
    return artist_reality_contract.canonical_reality_snapshot(artist, market=market)


def get_artist_reality_profile(
    artist: Mapping[str, Any],
    context: Optional[Mapping[str, Any]] = None,
    release: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Backward-friendly dict wrapper around get_artist_reality_snapshot."""
    return asdict(get_artist_reality_snapshot(artist, context=context, release=release))


def _build_diagnosis(stage: ArtistStage, reach: ReachProfile, gates: Dict[str, bool]) -> str:
    if stage == ArtistStage.UNKNOWN:
        if reach.reach_sources_active == 0:
            return "Unknown artist with no meaningful reach source. Expect very low streams until gigs, marketing, playlist, press or fanbase exist."
        return "Unknown artist with early reach source. Small wins can happen, but premium press/playlists/collabs should remain gated."
    if stage == ArtistStage.LOCAL:
        return "Local artist. Small blogs, local gigs, discovery playlists and modest collabs can be realistic; national/premium systems should stay gated."
    if stage == ArtistStage.EMERGING:
        return "Emerging artist. Regional press, niche playlists and mid-tier collabs can start compounding if quality and retention support them."
    if stage == ArtistStage.RISING:
        return "Rising artist. Meaningful media, stronger playlist pitching and higher feat fees can be justified by real audience."
    if stage == ArtistStage.LEGEND:
        return "Legend status is permanent. Current heat, listeners and results may cool, but the earned historical career stage does not regress."
    if stage == ArtistStage.SUPERSTAR:
        return "Superstar demand is established. Premium opportunities remain performance- and market-aware, and Legend still requires the full career threshold."
    return "Established public demand. Premium opportunities can be considered when performance signals match the artist's market and genre."


__all__ = [
    "ArtistStage",
    "ArtistRealitySnapshot",
    "ReleaseQualityProfile",
    "ReachProfile",
    "CommercialValueProfile",
    "HypeRules",
    "CORE_REALITY_VERSION",
    "STAGE_HYPE_CAPS",
    "calculate_artist_stage",
    "resolve_stage_progression",
    "CORE_STAGE_PROGRESSION_VERSION",
    "calculate_release_quality_profile",
    "calculate_reach_profile",
    "calculate_eligibility_gates",
    "calculate_streams_from_funnel",
    "evaluate_feat_ask",
    "get_artist_reality_profile",
    "get_artist_reality_snapshot",
    "get_npc_artist_reality_profile",
    "get_commercial_value_profile",
    "get_hype_rules",
    "get_realistic_feat_fee_range",
]
