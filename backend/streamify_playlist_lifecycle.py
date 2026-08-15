"""Streamify playlist lifecycle / rotation helpers.

Sprint 1.4A: playlists are not charts. They are editorial/streaming surfaces
with time, fit, momentum, organic curation and pitch competition.  Keep this
logic outside ``server.py`` and outside Billbowl so the app has one clear chart
system (Billbowl) and one clear playlist/discovery system (Streamify).
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

PREMIUM_PLAYLIST_IDS = {
    "ed-todays-top",
    "ed-rap-caviar",
    "ed-new-music-friday",
    "ed-pop-hits",
    "ed-viva-latino",
    "ed-baila-reggaeton",
}
DISCOVERY_PLAYLIST_IDS = {"ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"}
FAST_ROTATION_PLAYLIST_IDS = {"ed-new-music-friday", "ed-viral-hits", "ed-fresh-finds", "ed-on-the-rise"}

SONG_CENTRIC_EDITORIAL_POLICY_VERSION = "3.0D1.5-streamify-bounded-song-ranking-v1"
BOUNDED_MOMENTUM_MODEL_VERSION = "3.0D1.5-bounded-stream-momentum-v1"

# Sprint 2.1E — playlists with a discovery/viral identity must feel alive,
# not like charts frozen by the strongest old release.  These ids receive
# stricter age fatigue and week-pulse treatment in the score layer.
TRUTH_ROTATION_PLAYLIST_IDS = {"ed-viral-hits", "ed-on-the-rise", "ed-fresh-finds", "ed-pop-rising"}

# Policy fields:
# - half_life: how quickly old songs lose playlist power.
# - fresh_boost_weeks: first-weeks entry boost window.
# - shelf_weeks: after this, weak songs should naturally fall out.
# - weekly_weight / total_weight: how much current momentum matters vs catalog mass.
PLAYLIST_POLICIES: Dict[str, Dict[str, Any]] = {
    "ed-new-music-friday": {
        "label": "Novidades",
        "rotation": "rápida",
        "half_life": 1.6,
        "fresh_boost_weeks": 1,
        "shelf_weeks": 2,
        "weekly_weight": 18.0,
        "total_weight": 0.0008,
        "pitch_duration_weeks": 2,
        "open_slots": 28,
    },
    "ed-viral-hits": {
        "label": "Viral",
        "rotation": "rápida",
        # 2.1E: Viral is about *current* social/streaming heat.
        # Total catalog mass is intentionally weak so old hits cannot camp #1.
        "half_life": 2.4,
        "fresh_boost_weeks": 2,
        "shelf_weeks": 5,
        "weekly_weight": 25.0,
        "total_weight": 0.0007,
        "pitch_duration_weeks": 3,
        "open_slots": 24,
        "truth_rotation": True,
    },
    "ed-fresh-finds": {
        "label": "Descoberta",
        "rotation": "média",
        "half_life": 4.2,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 10,
        "weekly_weight": 12.0,
        "total_weight": 0.0025,
        "pitch_duration_weeks": 5,
        "open_slots": 22,
        "truth_rotation": True,
    },
    "ed-on-the-rise": {
        "label": "Crescimento",
        "rotation": "média",
        # 2.1E: discovery/rising is allowed some staying power, but the #1
        # slot should not freeze for months when new acts are climbing.
        "half_life": 4.6,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 11,
        "weekly_weight": 14.0,
        "total_weight": 0.0028,
        "pitch_duration_weeks": 5,
        "open_slots": 22,
        "truth_rotation": True,
    },
    "ed-todays-top": {
        "label": "Hits premium",
        "rotation": "controlada",
        "half_life": 9.0,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 18,
        "weekly_weight": 10.5,
        "total_weight": 0.020,
        "pitch_duration_weeks": 5,
        "open_slots": 8,
    },
    "ed-global-hits": {
        "label": "Hits globais",
        "rotation": "controlada",
        "half_life": 10.0,
        "fresh_boost_weeks": 6,
        "shelf_weeks": 20,
        "weekly_weight": 9.5,
        "total_weight": 0.022,
        "pitch_duration_weeks": 5,
        "open_slots": 10,
    },
    "ed-pop-hits": {
        "label": "Pop premium",
        "rotation": "controlada",
        "half_life": 9.0,
        "fresh_boost_weeks": 6,
        "shelf_weeks": 18,
        "weekly_weight": 9.0,
        "total_weight": 0.018,
        "pitch_duration_weeks": 5,
        "open_slots": 10,
    },
    "ed-rap-caviar": {
        "label": "Rap premium",
        "rotation": "controlada",
        "half_life": 8.5,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 18,
        "weekly_weight": 9.5,
        "total_weight": 0.016,
        "pitch_duration_weeks": 5,
        "open_slots": 8,
    },
    "ed-viva-latino": {
        "label": "Latin premium",
        "rotation": "controlada",
        "half_life": 8.5,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 18,
        "weekly_weight": 9.5,
        "total_weight": 0.016,
        "pitch_duration_weeks": 5,
        "open_slots": 8,
    },
    "ed-baila-reggaeton": {
        "label": "Reggaeton premium",
        "rotation": "controlada",
        "half_life": 8.0,
        "fresh_boost_weeks": 5,
        "shelf_weeks": 18,
        "weekly_weight": 9.5,
        "total_weight": 0.015,
        "pitch_duration_weeks": 5,
        "open_slots": 8,
    },
}

DEFAULT_POLICY: Dict[str, Any] = {
    "label": "Editorial",
    "rotation": "média",
    "half_life": 7.5,
    "fresh_boost_weeks": 5,
    "shelf_weeks": 16,
    "weekly_weight": 8.0,
    "total_weight": 0.012,
    "pitch_duration_weeks": 5,
    "open_slots": 12,
}



# Sprint 2.3A — headline rotation hardening.
# These playlists are meant to feel like editorial surfaces, not immutable charts.
# A deterministic head-slot policy gives discovery/viral shelves a changing lead
# track across multi-week checkpoints while keeping the order stable for the same
# save/week and never relying on random state.
HEADLINE_ROTATION_PLAYLIST_IDS = {"ed-viral-hits", "ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"}


def headline_rotation_policy(playlist_or_id: Any) -> Dict[str, Any]:
    """Return per-playlist head-slot rotation settings.

    The policy is intentionally small and data-only so routers/QA can reason
    about why a playlist is allowed to rotate its #1.  Premium hit shelves may
    keep a dominant hit longer, but discovery/viral shelves should surface
    multiple credible records over time.
    """
    pid = str((playlist_or_id or {}).get("id") if isinstance(playlist_or_id, dict) else playlist_or_id or "").lower()
    if pid == "ed-viral-hits":
        return {
            "enabled": True,
            "playlist_id": pid,
            "window_weeks": 2,
            "candidate_pool": 7,
            "score_tolerance": 0.34,
            "max_age_weeks": 8,
            "model": "2.6A-headline-round-robin-lock-v1",
        }
    if pid == "ed-fresh-finds":
        return {
            "enabled": True,
            "playlist_id": pid,
            "window_weeks": 3,
            "candidate_pool": 8,
            "score_tolerance": 0.28,
            "max_age_weeks": 12,
            "model": "2.6A-headline-round-robin-lock-v1",
        }
    if pid in {"ed-on-the-rise", "ed-pop-rising"}:
        return {
            "enabled": True,
            "playlist_id": pid,
            "window_weeks": 3,
            "candidate_pool": 10,
            "score_tolerance": 0.22,
            "max_age_weeks": 14,
            "model": "2.6A-headline-round-robin-lock-v1",
        }
    return {"enabled": False, "playlist_id": pid, "model": "2.3A-headline-rotation-hardening"}

def _editorial_context_tier(value: Any) -> str:
    """Normalize NPC base tiers, commercial tiers and player stages.

    This is a playlist weighting vocabulary, not a second career classifier.
    The caller must still obtain the underlying fact from Core.
    """
    tier = str(value or "mid").strip().lower().replace(" ", "_")
    aliases = {
        "unknown": "emerging",
        "bedroom": "emerging",
        "local": "emerging",
        "rising": "mid",
        "breakthrough": "mid",
        "mainstream": "established",
    }
    tier = aliases.get(tier, tier)
    if tier not in {"emerging", "mid", "big", "established", "superstar", "legend", "headliner"}:
        return "mid"
    return tier


def editorial_artist_context(
    playlist_id: str,
    *,
    base_tier: Any,
    commercial_tier: Any = None,
    is_player: bool = False,
) -> Dict[str, Any]:
    """Return a non-zero artist-context weight for editorial scoring.

    Artist stature changes difficulty and playlist composition, never song
    eligibility. Even a Legend/Headliner retains a credible wildcard path when
    the release itself has exceptional discovery momentum.
    """
    pid = str(playlist_id or "").lower()
    base = _editorial_context_tier(base_tier)
    current = _editorial_context_tier(commercial_tier or base)
    reasons: List[str] = []

    if pid not in DISCOVERY_PLAYLIST_IDS:
        multiplier = 1.08 if pid in PREMIUM_PLAYLIST_IDS and current in {
            "big", "established", "superstar", "legend", "headliner",
        } else 1.0
        if multiplier > 1.0:
            reasons.append("proven_current_audience_small_premium_advantage")
        else:
            reasons.append("artist_status_neutral_for_this_playlist")
        return {
            "multiplier": round(multiplier, 4),
            "base_tier": base,
            "commercial_tier": current,
            "hard_blocked": False,
            "reasons": reasons,
            "policy_version": SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
        }

    if pid == "ed-fresh-finds":
        base_factors = {
            "emerging": 1.12, "mid": 1.06, "big": 0.97,
            "established": 0.90, "superstar": 0.84,
            "legend": 0.80, "headliner": 0.80,
        }
        current_factors = {
            "emerging": 1.20, "mid": 1.12, "big": 1.00,
            "established": 0.88, "superstar": 0.76,
            "legend": 0.70, "headliner": 0.66,
        }
    else:
        # On The Rise / Pop Rising are about acceleration. Established artists
        # receive less discovery help, but comebacks and breakout eras remain
        # possible when the song score is genuinely strong.
        base_factors = {
            "emerging": 1.08, "mid": 1.12, "big": 1.06,
            "established": 0.98, "superstar": 0.90,
            "legend": 0.86, "headliner": 0.86,
        }
        current_factors = {
            "emerging": 1.08, "mid": 1.16, "big": 1.10,
            "established": 1.00, "superstar": 0.88,
            "legend": 0.82, "headliner": 0.78,
        }

    base_factor = base_factors.get(base, 1.0)
    current_factor = current_factors.get(current, 1.0)
    multiplier = max(0.50, min(1.35, base_factor * current_factor))
    reasons.append("artist_visibility_is_soft_context_not_eligibility")
    if multiplier < 1.0:
        reasons.append("high_visibility_requires_stronger_song_signal")
    elif multiplier > 1.0:
        reasons.append("lower_visibility_receives_discovery_weight")
    if is_player:
        reasons.append("player_uses_same_soft_editorial_policy")
    return {
        "multiplier": round(multiplier, 4),
        "base_tier": base,
        "commercial_tier": current,
        "base_factor": round(base_factor, 4),
        "commercial_factor": round(current_factor, 4),
        "hard_blocked": False,
        "reasons": reasons,
        "policy_version": SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
    }


def editorial_song_context(
    playlist_id: str,
    *,
    weekly_streams: float,
    total_streams: float,
    age_weeks: int,
) -> Dict[str, Any]:
    """Weight discovery playlists from the song's own lifecycle.

    Fresh Finds favors low saturation plus a credible early signal. On The
    Rise favors velocity. Neither function knows or blocks an artist's tier.
    """
    pid = str(playlist_id or "").lower()
    weekly = max(0.0, float(weekly_streams or 0.0))
    total = max(weekly, float(total_streams or 0.0))
    velocity = weekly / max(1.0, total)
    reasons: List[str] = []

    if pid not in DISCOVERY_PLAYLIST_IDS:
        return {
            "multiplier": 1.0,
            "velocity": round(velocity, 6),
            "hard_blocked": False,
            "reasons": ["song_context_neutral_for_this_playlist"],
            "policy_version": SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
        }

    if weekly <= 0:
        signal_factor = 0.50
        reasons.append("no_current_week_signal")
    elif pid == "ed-fresh-finds":
        if weekly >= 25_000 and velocity >= 0.08:
            signal_factor = 1.18
            reasons.append("credible_early_breakout_velocity")
        elif weekly >= 5_000 and velocity >= 0.03:
            signal_factor = 1.08
            reasons.append("early_discovery_signal")
        else:
            signal_factor = 0.94
            reasons.append("weak_or_mature_discovery_velocity")
    else:
        if velocity >= 0.15:
            signal_factor = 1.25
            reasons.append("exceptional_current_velocity")
        elif velocity >= 0.06:
            signal_factor = 1.15
            reasons.append("strong_current_velocity")
        elif velocity >= 0.02:
            signal_factor = 1.02
            reasons.append("credible_current_velocity")
        else:
            signal_factor = 0.88
            reasons.append("limited_current_velocity")

    saturation_factor = 1.0
    if pid == "ed-fresh-finds":
        if total < 250_000:
            saturation_factor = 1.18
            reasons.append("low_song_saturation")
        elif total < 2_000_000:
            saturation_factor = 1.10
            reasons.append("developing_song_saturation")
        elif total < 10_000_000:
            saturation_factor = 1.00
        elif total < 50_000_000:
            saturation_factor = 0.86
            reasons.append("song_already_widely_exposed")
        else:
            saturation_factor = 0.72
            reasons.append("song_heavily_saturated")
    elif total >= 100_000_000:
        saturation_factor = 0.90
        reasons.append("large_catalog_signal_requires_fresh_acceleration")

    multiplier = max(0.45, min(1.40, signal_factor * saturation_factor))
    return {
        "multiplier": round(multiplier, 4),
        "signal_factor": round(signal_factor, 4),
        "saturation_factor": round(saturation_factor, 4),
        "velocity": round(velocity, 6),
        "age_weeks": max(0, int(age_weeks or 0)),
        "hard_blocked": False,
        "reasons": reasons,
        "policy_version": SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
    }


def playlist_policy(playlist_or_id: Any) -> Dict[str, Any]:
    pid = str((playlist_or_id or {}).get("id") if isinstance(playlist_or_id, dict) else playlist_or_id or "").lower()
    policy = dict(DEFAULT_POLICY)
    policy.update(PLAYLIST_POLICIES.get(pid, {}))
    policy["playlist_id"] = pid
    return policy


def release_age_weeks(release_week: Any, current_week: Any) -> int:
    try:
        cw = int(current_week or 0)
        # Week 0 is a valid seeded release week. Do not use ``or cw`` here,
        # otherwise old seed releases look brand-new forever and playlists freeze.
        rw = cw if release_week is None else int(release_week)
    except Exception:
        return 0
    return max(0, cw - rw)


def lifecycle_stage(age: int, policy: Dict[str, Any]) -> str:
    if age <= int(policy.get("fresh_boost_weeks", 4)):
        return "new"
    if age <= int(policy.get("shelf_weeks", 14)):
        return "active"
    return "cooling"


def momentum_profile(*, weekly_streams: float, total_streams: float, age: int, policy: Dict[str, Any]) -> Dict[str, Any]:
    """Return bounded stream evidence for an editorial decision.

    Cumulative streams prove that a song reached an audience; they are not a
    chart position and must never buy an editorial #1 by themselves.  Discovery
    shelves therefore normalize weekly consumption, velocity and cumulative
    proof into bounded components.  Other playlists retain a stronger live
    weekly component, but their cumulative proof is bounded as well.
    """
    weekly = max(0.0, float(weekly_streams or 0.0))
    total = max(0.0, float(total_streams or 0.0))
    pid = str(policy.get("playlist_id") or "").lower()
    half_life = max(1.0, float(policy.get("half_life", 7.5) or 7.5))
    decay = 0.5 ** (max(0, age) / half_life)
    weekly_weight = float(policy.get("weekly_weight", 8.0) or 8.0)
    total_weight = float(policy.get("total_weight", 0.012) or 0.012)
    velocity = weekly / max(1.0, total, weekly)

    # These references are scales, not eligibility thresholds.  log1p keeps a
    # 20M song distinct from a 200k song without turning the 20M into 100x the
    # editorial score.
    weekly_reference = 5_000_000.0
    total_reference = 100_000_000.0
    weekly_normalized = min(1.0, math.log1p(weekly) / math.log1p(weekly_reference))
    total_normalized = min(1.0, math.log1p(total) / math.log1p(total_reference))

    if pid in DISCOVERY_PLAYLIST_IDS:
        velocity_reference = 0.15 if pid == "ed-fresh-finds" else 0.12
        velocity_normalized = min(1.0, velocity / velocity_reference)
        if pid == "ed-fresh-finds":
            weekly_component = weekly_normalized * 120_000.0
            velocity_component = velocity_normalized * 90_000.0
            total_component = total_normalized * 18_000.0
        else:
            weekly_component = weekly_normalized * 125_000.0
            velocity_component = velocity_normalized * 105_000.0
            total_component = total_normalized * 15_000.0
        # A catalog song with no live week cannot remain competitive only from
        # its lifetime total.  It is still eligible and can recover next week.
        no_current_signal_multiplier = 0.08 if weekly <= 0 else 1.0
        base = (weekly_component + velocity_component + total_component) * no_current_signal_multiplier
        model = "bounded_discovery_velocity"
    else:
        velocity_normalized = min(1.0, velocity / 0.12)
        weekly_component = weekly * weekly_weight
        # Preserve playlist-specific proof differences while capping lifetime
        # mass.  Even on premium hit shelves, current consumption must do the
        # work required to lead the ordering.
        total_proof_cap = max(25_000.0, min(300_000.0, total_weight * 12_500_000.0))
        total_component = total_normalized * total_proof_cap
        velocity_component = 0.0
        base = weekly_component + total_component
        model = "weekly_first_bounded_cumulative_proof"

    score = max(1.0, base * decay)
    return {
        "score": score,
        "model": model,
        "model_version": BOUNDED_MOMENTUM_MODEL_VERSION,
        "weekly_component": round(weekly_component, 2),
        "velocity_component": round(velocity_component, 2),
        "cumulative_proof_component": round(total_component, 2),
        "weekly_signal_normalized": round(weekly_normalized, 6),
        "velocity_signal_normalized": round(velocity_normalized, 6),
        "cumulative_proof_normalized": round(total_normalized, 6),
        "cumulative_stream_mass_bounded": True,
        "age_decay": round(decay, 6),
    }


def momentum_score(*, weekly_streams: float, total_streams: float, age: int, policy: Dict[str, Any]) -> float:
    """Compatibility wrapper returning the numeric bounded momentum score."""
    return float(momentum_profile(
        weekly_streams=weekly_streams,
        total_streams=total_streams,
        age=age,
        policy=policy,
    )["score"])


def recency_multiplier(age: int, policy: Dict[str, Any], *, weekly_streams: float = 0.0) -> float:
    stage = lifecycle_stage(age, policy)
    pid = str(policy.get("playlist_id") or "").lower()
    weekly = float(weekly_streams or 0.0)

    # 2.1E Playlist Pitch Truth + Rotation Freshness:
    # Viral/discovery playlists are not charts.  They should reward *current*
    # momentum and naturally cool off older tracks, while still allowing a true
    # smash to linger.
    if pid == "ed-viral-hits":
        if stage == "new":
            return 1.95
        if stage == "active":
            return 0.88 if weekly >= 60_000 else 0.58
        return 0.62 if weekly >= 450_000 else 0.18
    if pid in {"ed-on-the-rise", "ed-fresh-finds", "ed-pop-rising"}:
        if stage == "new":
            return 1.34
        if stage == "active":
            return 0.96 if weekly >= 35_000 else 0.72
        return 0.58 if weekly >= 220_000 else 0.30

    if stage == "new":
        # Strong early boost, especially for fast-rotation playlists.
        return 1.95 if pid == "ed-new-music-friday" else 1.62 if policy.get("rotation") == "rápida" else 1.22
    if stage == "active":
        # If the song is still pulling weekly streams, it can remain stable.
        if weekly >= 80_000:
            return 1.04
        return 0.92
    # Old/cooling songs only remain if they are still significant.
    if pid == "ed-new-music-friday":
        return 0.22
    if weekly >= 220_000:
        return 0.82
    return 0.36 if policy.get("rotation") == "rápida" else 0.55


def tier_playlist_multiplier(playlist_id: str, tier: Optional[str], *, is_player: bool = False) -> float:
    """Backward-compatible scalar wrapper around the song-centric policy."""
    return float(editorial_artist_context(
        playlist_id,
        base_tier=tier,
        commercial_tier=tier,
        is_player=is_player,
    )["multiplier"])


def _pitch_key(playlist_id: str, release_id: Any) -> Tuple[str, str]:
    return (str(playlist_id or ""), str(release_id or ""))


def build_accepted_pitch_map(pitches: Iterable[Dict[str, Any]], current_week: int) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Map active accepted player pitches by (playlist_id, release_id)."""
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for p in pitches or []:
        if p.get("status") != "accepted":
            continue
        pid = str(p.get("playlist_id") or "")
        rid = str(p.get("release_id") or "")
        if not pid or not rid:
            continue
        policy = playlist_policy(pid)
        result_week = int(p.get("result_week") or p.get("pitched_week") or current_week or 0)
        age = max(0, int(current_week or 0) - result_week)
        duration = int(p.get("placement_duration_weeks") or policy.get("pitch_duration_weeks") or 5)
        if age > duration:
            continue
        existing = out.get(_pitch_key(pid, rid))
        if not existing or int(existing.get("result_week") or 0) < result_week:
            out[_pitch_key(pid, rid)] = dict(p, active_pitch_age=age, active_pitch_duration=duration)
    return out


def pitch_multiplier(
    playlist_id: str,
    release_id: Any,
    active_pitch_map: Optional[Dict[Tuple[str, str], Dict[str, Any]]],
) -> Tuple[float, Optional[Dict[str, Any]]]:
    pitch = (active_pitch_map or {}).get(_pitch_key(playlist_id, release_id))
    if not pitch:
        return 1.0, None
    age = int(pitch.get("active_pitch_age") or 0)
    duration = max(1, int(pitch.get("active_pitch_duration") or 5))
    # Strong when accepted, then decays out of the playlist lifecycle window.
    decay = max(0.15, 1.0 - (age / (duration + 1)))
    gain = float(pitch.get("multiplier_gain") or 0.12)
    mult = 1.0 + min(0.75, max(0.12, gain * 2.8)) * decay
    return round(mult, 4), pitch


def playlist_score(
    *,
    playlist: Dict[str, Any],
    weekly_streams: float,
    total_streams: float,
    release_week: Any,
    current_week: Any,
    fit_multiplier: float,
    tier_multiplier: float,
    editorial_nudge: float = 1.0,
    is_player: bool = False,
    pitch_mult: float = 1.0,
    release_id: Any = None,
) -> Dict[str, Any]:
    policy = playlist_policy(playlist)
    age = release_age_weeks(release_week, current_week)
    momentum_debug = momentum_profile(
        weekly_streams=weekly_streams,
        total_streams=total_streams,
        age=age,
        policy=policy,
    )
    momentum = float(momentum_debug["score"])
    recency = recency_multiplier(age, policy, weekly_streams=weekly_streams)
    song_context = editorial_song_context(
        str(playlist.get("id") or ""),
        weekly_streams=weekly_streams,
        total_streams=total_streams,
        age_weeks=age,
    )
    player_mult = 1.04 if is_player else 1.0
    freshness = rotation_freshness_multiplier(
        playlist=playlist,
        release_id=release_id,
        release_week=release_week,
        current_week=current_week,
        weekly_streams=weekly_streams,
        is_player=is_player,
    )
    score = momentum * float(fit_multiplier or 1.0) * recency * float(tier_multiplier or 1.0) * float(song_context.get("multiplier") or 1.0) * float(editorial_nudge or 1.0) * player_mult * float(pitch_mult or 1.0) * freshness
    return {
        "score": max(1.0, score),
        "age_weeks": age,
        "stage": lifecycle_stage(age, policy),
        "rotation": policy.get("rotation"),
        "policy_label": policy.get("label"),
        "momentum_score": round(momentum, 2),
        "momentum_model": momentum_debug.get("model"),
        "momentum_model_version": momentum_debug.get("model_version"),
        "momentum_components": {
            "weekly": momentum_debug.get("weekly_component"),
            "velocity": momentum_debug.get("velocity_component"),
            "cumulative_proof": momentum_debug.get("cumulative_proof_component"),
        },
        "weekly_signal_normalized": momentum_debug.get("weekly_signal_normalized"),
        "velocity_signal_normalized": momentum_debug.get("velocity_signal_normalized"),
        "cumulative_proof_normalized": momentum_debug.get("cumulative_proof_normalized"),
        "cumulative_stream_mass_bounded": True,
        "recency_multiplier": round(recency, 3),
        "artist_context_multiplier": round(float(tier_multiplier or 1.0), 4),
        "song_context_multiplier": song_context.get("multiplier"),
        "song_context_velocity": song_context.get("velocity"),
        "song_context_reasons": song_context.get("reasons") or [],
        "song_centric_editorial_policy_version": SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
        "pitch_multiplier": round(float(pitch_mult or 1.0), 3),
        "rotation_freshness_multiplier": round(float(freshness or 1.0), 3),
    }




def rotation_freshness_multiplier(
    *,
    playlist: Dict[str, Any],
    release_id: Any,
    release_week: Any,
    current_week: Any,
    weekly_streams: float = 0.0,
    is_player: bool = False,
) -> float:
    """Deterministic freshness/fatigue layer for discovery/viral playlists.

    This is deliberately not random: the same save/week produces the same
    playlist order, but the pulse changes across weeks so Viral Hits and
    On The Rise do not behave like static charts.
    """
    policy = playlist_policy(playlist)
    pid = str(policy.get("playlist_id") or "").lower()
    if pid not in TRUTH_ROTATION_PLAYLIST_IDS:
        return 1.0

    age = release_age_weeks(release_week, current_week)
    weekly = float(weekly_streams or 0.0)

    if pid == "ed-viral-hits":
        if age <= 2:
            age_mult = 1.34
        elif age <= 5:
            age_mult = 0.92
        elif weekly >= 450_000:
            age_mult = 0.68
        else:
            age_mult = 0.24
        pulse_span = 0.46
        pulse_floor = 0.72
    elif pid in {"ed-on-the-rise", "ed-pop-rising"}:
        if age <= 4:
            age_mult = 1.24
        elif age <= 11:
            age_mult = 0.88
        elif weekly >= 220_000:
            age_mult = 0.70
        else:
            age_mult = 0.34
        pulse_span = 0.34
        pulse_floor = 0.76
    else:  # Fresh Finds
        if age <= 5:
            age_mult = 1.18
        elif age <= 10:
            age_mult = 0.86
        else:
            age_mult = 0.38
        pulse_span = 0.28
        pulse_floor = 0.80

    # Deterministic week pulse using stdlib hash-free stable input.
    token = f"{pid}|{release_id}|wk:{int(current_week or 0) // 2}"
    seed = sum((i + 1) * ord(ch) for i, ch in enumerate(token)) % 1000
    centered = (seed / 999.0 - 0.5) * 2.0
    pulse = max(pulse_floor, 1.0 + centered * pulse_span)

    # Accepted player pitches should be visible, but not permanently dominate.
    player_floor = 0.82 if is_player else 0.0
    return round(max(player_floor, age_mult * pulse), 4)

def pitch_duration_for_playlist(playlist_id: str) -> int:
    return int(playlist_policy(playlist_id).get("pitch_duration_weeks") or 5)


def estimate_open_slots(playlist: Dict[str, Any], *, week: int) -> int:
    """Deterministic rough weekly slots used for UI copy/competition feeling."""
    policy = playlist_policy(playlist)
    slots = int(policy.get("open_slots") or 12)
    # Small week variance without randomness.
    offset = ((int(week or 1) * 17 + len(str(playlist.get("id") or ""))) % 5) - 2
    return max(2, slots + offset)
