"""Streamify & World Realism V1.

This module centralizes the V1 systems described in Prompt 2 so that
`world_engine_sim.py` and `server.py` stay readable. Everything here is
intentionally pure(ish) and framework-free apart from optional Mongo helpers.

Public surface:

  - listener_model:
      apply_listener_realism(npc, *, releases_streams, has_release, ...)
      apply_top100_smoothing(prev_visible, target, tier)
      remove_visible_cap                # marker; we no longer clamp at 150M
  - revenue_model:
      MARKET_EFFECTIVE_RATE
      compute_streaming_revenue(streams_by_market, *, indie_keep_pct=0.88)
  - pitching:
      compute_pitch_acceptance(release, artist, playlist, *, npc_competition)
      pitch_difficulty_label(score)
  - title_bank:
      TITLE_BANK (compatibility alias to the universal English banks)
      generate_npc_title(genre, rtype, recent_titles) -> Title Agent V2
      generate_track_title(...)
  - cover_art:
      GENRE_PALETTES, build_template_cover(release_or_id, *, genre, artist_name)
  - editorial_catalog:
      EDITORIAL_PLAYLISTS_V1 (~33 entries spanning the catalog spec)

The module deliberately avoids importing from `server.py` / `world_engine_sim.py`
to prevent circular imports — both modules import FROM here, never the
other way around.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import core_reality_engine
import streamify_playlist_lifecycle
from system_agents import streamify_agent
from system_agents import listener_agent
from system_agents import title_agent
import title_bank_v2_3c as universal_title_bank

# ---------------------------------------------------------------------------
# 1) LISTENER REALISM MODEL
# ---------------------------------------------------------------------------
# Tier-based decay/conversion knobs. Numbers are intentionally conservative.
TIER_PROFILE: Dict[str, Dict[str, float]] = {
    "emerging":    {"loyal_floor": 50_000,     "smooth_prev": 0.70, "smooth_target": 0.30,
                    "decay_rate": 0.10, "loyal_target_share": 0.45},
    "mid":         {"loyal_floor": 700_000,    "smooth_prev": 0.80, "smooth_target": 0.20,
                    "decay_rate": 0.085, "loyal_target_share": 0.55},
    "big":         {"loyal_floor": 6_000_000,  "smooth_prev": 0.83, "smooth_target": 0.17,
                    "decay_rate": 0.075, "loyal_target_share": 0.60},
    "established": {"loyal_floor": 22_000_000, "smooth_prev": 0.86, "smooth_target": 0.14,
                    "decay_rate": 0.065, "loyal_target_share": 0.65},
    "superstar":   {"loyal_floor": 55_000_000, "smooth_prev": 0.90, "smooth_target": 0.10,
                    "decay_rate": 0.055, "loyal_target_share": 0.72},
    "legend":      {"loyal_floor": 90_000_000, "smooth_prev": 0.92, "smooth_target": 0.08,
                    "decay_rate": 0.045, "loyal_target_share": 0.75},
}
# Soft visible ceiling — extreme global phenomenon. Replaces the old hard
# 150M cap. We never clamp at this; we just dampen growth past it.
SOFT_VISIBLE_CEILING = 250_000_000


def _tier_profile(tier: Optional[str]) -> Dict[str, float]:
    t = (tier or "mid").lower()
    return TIER_PROFILE.get(t, TIER_PROFILE["mid"])


def _quality_score(release: Optional[Dict[str, Any]]) -> float:
    """Normalize 0..1 from quality-ish fields available on releases/songs."""
    if not release:
        return 0.5
    q = release.get("avg_quality") or release.get("quality") or release.get("rating") or 60
    try:
        qv = float(q)
    except Exception:
        qv = 60.0
    # Map 0..100 -> ~0.20..1.05
    return max(0.20, min(1.10, 0.20 + (qv / 100.0) * 0.90))


def initial_loyal_base(npc_or_artist: Dict[str, Any]) -> int:
    """Derive an initial loyal_monthly_listeners value for an entity that
    only has the legacy `monthly_listeners` field. Idempotent.
    """
    if int(npc_or_artist.get("loyal_monthly_listeners", 0) or 0) > 0:
        return int(npc_or_artist["loyal_monthly_listeners"])
    current = int(npc_or_artist.get("monthly_listeners") or 0)
    tier = (npc_or_artist.get("base_tier") or npc_or_artist.get("career_tier") or "mid").lower()
    share = {
        "emerging": 0.45, "mid": 0.55, "big": 0.62, "established": 0.68,
        "superstar": 0.74, "legend": 0.80,
    }.get(tier, 0.55)
    loyal = int(current * share)
    floor = int(_tier_profile(tier)["loyal_floor"])
    return max(loyal, floor // 6)  # never spawn at 0 for established tiers


def _release_conversion_share(qscore: float, hype: float) -> float:
    """Fraction of temporary release audience that converts to loyal each week.

    weak release:    2%-5%
    good release:    8%-15%
    hit/strong:      15%-25%
    huge era:        25%-35% (handled when momentum is high in caller)
    """
    # quality score is ~0.2..1.1 ; hype is 0..100
    if qscore < 0.45:
        base = 0.02 + qscore * 0.08          # ~0.02..0.06
    elif qscore < 0.75:
        base = 0.06 + (qscore - 0.45) * 0.30  # ~0.06..0.15
    else:
        base = 0.15 + (qscore - 0.75) * 0.45  # ~0.15..0.30
    hype_mult = 0.85 + (hype / 200.0)         # 0.85..1.35
    return max(0.0, min(0.35, base * hype_mult))


def _release_audience_from_streams(weekly_streams: float, replay_value: float) -> float:
    """Roughly map weekly streams -> unique additional listeners (temporary)."""
    # replay_value is ~0.6..1.6 ; higher replay => fewer unique listeners per stream
    rv = max(0.5, min(1.8, float(replay_value or 1.0)))
    listeners_per_stream = 0.55 / rv
    return float(weekly_streams) * listeners_per_stream


def apply_listener_realism(
    entity: Dict[str, Any],
    *,
    weekly_streams: float,
    has_release_this_week: bool,
    quality_hint: Optional[Dict[str, Any]] = None,
    hype: Optional[float] = None,
    replay_value: float = 1.0,
    followers: Optional[int] = None,
    is_player: bool = False,
    week: Optional[int] = None,
    release_contributions: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute next-week listener fields for one entity.

    Sprint 2.2 delegates monthly-listener decisions to the explicit
    Listener Agent while preserving this legacy public function for routers,
    world simulation and QA scripts.  The returned dict keeps all old keys
    (`monthly_listeners`, `current_monthly_listeners`, etc.) and adds
    `listener_agent_*` metadata for future QA/UI explanations.
    """

    return listener_agent.evaluate_listener_dynamics(
        entity,
        weekly_streams=weekly_streams,
        has_release_this_week=has_release_this_week,
        quality_hint=quality_hint,
        hype=hype,
        replay_value=replay_value,
        followers=followers,
        is_player=is_player,
        week=week,
        release_contributions=release_contributions,
    )

def apply_top100_smoothing(prev_visible: float, target_current: float,
                           tier: Optional[str], protected_floor: float = 0.0) -> int:
    """Smooth the visible monthly_listeners between weekly recomputations.

    new_current = prev * smooth_prev + target * smooth_target
    Tier-based inertia — superstars move slower than emerging artists.
    """
    prof = _tier_profile(tier)
    sp = prof["smooth_prev"]
    st = prof["smooth_target"]
    smoothed = prev_visible * sp + target_current * st
    if smoothed > SOFT_VISIBLE_CEILING:
        smoothed = SOFT_VISIBLE_CEILING + (smoothed - SOFT_VISIBLE_CEILING) * 0.25
    # The frozen baseline plus in-save earned loyal audience is a hard floor;
    # smoothing may soften temporary swings but never erase protected growth.
    return max(0, int(round(protected_floor)), int(round(smoothed)))


def jitter_listeners_unique(values_by_id: Dict[str, int]) -> Dict[str, int]:
    """Deterministic per-id jitter (±0.4%) so no two artists sit at the same
    rounded number. Keeps ordering stable but breaks identical 150.0M ties.
    """
    out: Dict[str, int] = {}
    for k, v in values_by_id.items():
        seed = int(hashlib.md5(str(k).encode()).hexdigest()[:6], 16)
        # range -0.4%..+0.4%
        pct = ((seed % 800) - 400) / 100000.0
        out[k] = max(0, int(round(v * (1.0 + pct))))
    return out


# ---------------------------------------------------------------------------
# 2) STREAMING REVENUE MODEL
# ---------------------------------------------------------------------------
MARKET_EFFECTIVE_RATE: Dict[str, float] = {
    "USA":           0.00350,
    "Canada":        0.00300,
    "UK":            0.00300,
    "Europe":        0.00250,
    "Japan":         0.00250,
    "South Korea":   0.00200,
    "Oceania":       0.00220,
    "Brazil":        0.00120,
    "Latin America": 0.00100,
    "Asia":          0.00100,
    "Africa":        0.00070,
}
DEFAULT_RATE = 0.00150  # fallback for unmapped/legacy market keys
INDIE_KEEP_PCT = 0.88   # 88% to artist after distributor/platform fees


def compute_streaming_revenue(
    streams_by_market: Dict[str, float],
    *,
    indie_keep_pct: float = INDIE_KEEP_PCT,
) -> Tuple[float, Dict[str, float]]:
    """Return (total_after_split, gross_by_market) for the streams passed in.

    Numbers are GAME-EFFECTIVE rates; we do not claim they match any specific
    real-world payout.
    """
    gross_by_market: Dict[str, float] = {}
    total_gross = 0.0
    for m, s in (streams_by_market or {}).items():
        rate = MARKET_EFFECTIVE_RATE.get(m, DEFAULT_RATE)
        g = max(0.0, float(s or 0.0)) * rate
        gross_by_market[m] = round(g, 4)
        total_gross += g
    net = max(0.0, total_gross * float(indie_keep_pct))
    return round(net, 2), gross_by_market


def streams_split_by_market(
    total_weekly_streams: float, region_share: Dict[str, float]
) -> Dict[str, float]:
    """Given a region->fraction dict, return market->streams. If region_share
    is empty/invalid, distribute evenly across the known markets.
    """
    total = float(total_weekly_streams or 0.0)
    if total <= 0:
        return {}
    rs = {k: float(v or 0.0) for k, v in (region_share or {}).items() if v}
    if not rs:
        markets = list(MARKET_EFFECTIVE_RATE.keys())
        per = total / len(markets)
        return {m: per for m in markets}
    s = sum(rs.values()) or 1.0
    return {m: total * (v / s) for m, v in rs.items()}


# ---------------------------------------------------------------------------
# 3) PLAYLIST PITCHING V1
# ---------------------------------------------------------------------------
def _genre_fit(release_genre: str, playlist_genres: Iterable[str]) -> float:
    if not release_genre:
        return 0.4
    g = release_genre.strip().lower()
    norm = {x.strip().lower() for x in (playlist_genres or []) if x}
    if not norm:
        return 0.55
    if g in norm:
        return 1.0
    # crude family fit
    family = {
        "rap":   {"hip-hop", "trap"},
        "trap":  {"hip-hop", "rap"},
        "hip-hop": {"rap", "trap"},
        "r&b":   {"soul", "pop"},
        "soul":  {"r&b"},
        "pop":   {"r&b", "dance"},
        "dance": {"electronic", "pop"},
        "electronic": {"dance"},
        "latin": {"reggaeton", "funk"},
        "reggaeton": {"latin"},
        "funk":  {"latin"},
        "indie": {"alternative", "pop", "folk"},
        "alternative": {"indie", "rock"},
        "rock":  {"alternative"},
        "country": set(),
        "afrobeat": {"electronic", "dance"},
    }
    related = family.get(g, set())
    if related & norm:
        return 0.7
    return 0.25




def _playlist_pitch_truth_gate(
    *,
    playlist_id: str,
    base: float,
    weekly: float,
    total: float,
    momentum: float,
    hype: float,
    fame: float,
    loyal: float,
    age: int,
    reasons: List[str],
) -> Tuple[float, Dict[str, Any]]:
    """Sprint 2.1E pitch truth gates.

    Curators should not treat paid pitch as a lottery ticket disconnected from
    reality.  Viral/premium playlists need actual momentum; discovery playlists
    stay accessible but still prefer real local signal.
    """
    pid = str(playlist_id or "").lower()
    total = float(total or 0.0)
    weekly = float(weekly or 0.0)
    momentum = float(momentum or 0.0)
    hype = float(hype or 0.0)
    fame = float(fame or 0.0)
    loyal = float(loyal or 0.0)

    signal = (
        min(1.0, weekly / 50_000.0) * 0.48
        + min(1.0, momentum / 55.0) * 0.24
        + min(1.0, total / 120_000.0) * 0.14
        + min(1.0, loyal / 200_000.0) * 0.08
        + min(1.0, max(hype, fame) / 70.0) * 0.06
    )

    cap: Optional[float] = None
    multiplier = 1.0

    if pid == "ed-viral-hits":
        if signal < 0.18:
            multiplier = 0.44
            cap = 0.14
            reasons.append("Viral Hits exige momentum real")
        elif signal < 0.36:
            multiplier = 0.72
            cap = 0.24
            reasons.append("Momentum viral ainda fraco")
        if age > 8 and weekly < 60_000:
            multiplier *= 0.70
            cap = min(cap or 0.92, 0.16)
            reasons.append("Fora da janela viral")
    elif pid in {"ed-todays-top", "ed-global-hits", "ed-pop-hits", "ed-rap-caviar", "ed-viva-latino", "ed-baila-reggaeton"}:
        if weekly < 25_000 and loyal < 100_000 and fame < 35:
            multiplier = 0.72
            cap = 0.10 if pid == "ed-todays-top" else 0.14
            reasons.append("Playlist premium exige tração semanal real")
    elif pid in {"ed-on-the-rise", "ed-pop-rising"}:
        if signal < 0.12:
            multiplier = 0.82
            cap = 0.22
            reasons.append("On The Rise prioriza sinais reais de crescimento")
    elif pid == "ed-fresh-finds":
        if signal < 0.08:
            multiplier = 0.88
            cap = 0.24
            reasons.append("Fresh Finds prioriza descoberta com algum sinal real")

    gated = max(0.0, base * multiplier)
    if cap is not None:
        gated = min(gated, cap)
    return gated, {
        "pitch_truth_signal": round(signal, 3),
        "pitch_truth_multiplier": round(multiplier, 3),
        "pitch_truth_cap": cap,
    }

def compute_pitch_acceptance(
    *,
    release: Dict[str, Any],
    artist: Dict[str, Any],
    playlist: Dict[str, Any],
    npc_competition_score: float = 0.5,
    current_week: Optional[int] = None,
) -> Dict[str, Any]:
    """Score 0..1 + reasons + difficulty label for a pitch.

    npc_competition_score: 0.0 (no rivals) .. 1.0 (extremely competitive).
    """
    quality = float(release.get("avg_quality") or release.get("quality") or 60)
    hype = float(artist.get("hype") or 0)
    fame = float(artist.get("fame") or 0)
    weekly = float(release.get("weekly_streams") or 0)
    total = float(release.get("total_streams") or weekly or 0)
    momentum = float(release.get("listener_momentum")
                     or artist.get("listener_momentum") or 0)
    loyal = float(artist.get("loyal_monthly_listeners")
                  or artist.get("monthly_listeners") or 0)
    reach = float(playlist.get("reach") or 1_000_000)
    selectivity = float(playlist.get("selectivity",
                                     min(1.0, reach / 30_000_000.0)))
    genre_fit = _genre_fit(
        release.get("genre") or artist.get("primary_genre") or "Pop",
        playlist.get("genres") or [],
    )
    age = streamify_playlist_lifecycle.release_age_weeks(
        release.get("release_week"), current_week or release.get("release_week") or 0
    )
    policy = streamify_playlist_lifecycle.playlist_policy(playlist)
    recency = streamify_playlist_lifecycle.recency_multiplier(
        age, policy, weekly_streams=weekly
    )

    # Base score (0..1).  Quality helps conversion, but pitch truth needs
    # real signal: weekly streams, momentum and current audience.
    base = (
        (quality / 100.0) * 0.26
        + (hype / 100.0)   * 0.14
        + (fame / 100.0)   * 0.10
        + min(1.0, weekly / 250_000.0) * 0.18
        + min(1.0, momentum / 100.0) * 0.12
        + min(1.0, loyal / 30_000_000.0) * 0.06
        + genre_fit * 0.14
    )
    # Lifecycle/playlist identity: New Music Friday and Viral Hits care more
    # about freshness/momentum, while premium hit playlists allow longer runs.
    base *= max(0.30, min(1.35, recency))
    pid = str(playlist.get("id") or "").lower()
    if pid == "ed-new-music-friday" and age > 3:
        base *= 0.42

    player_reality = core_reality_engine.get_artist_reality_profile(artist or {})
    player_stage = player_reality.get("stage") or "unknown"
    artist_context = streamify_playlist_lifecycle.editorial_artist_context(
        pid,
        base_tier=player_stage,
        commercial_tier=player_stage,
        is_player=True,
    )
    song_context = streamify_playlist_lifecycle.editorial_song_context(
        pid,
        weekly_streams=weekly,
        total_streams=total,
        age_weeks=age,
    )
    editorial_context_multiplier = max(0.30, min(
        1.45,
        float(artist_context.get("multiplier") or 1.0)
        * float(song_context.get("multiplier") or 1.0),
    ))
    base *= editorial_context_multiplier

    reasons: List[str] = []
    if genre_fit < 0.4:
        reasons.append("Fit de gênero baixo")
    if selectivity > 0.7 and quality < 75:
        reasons.append("Playlist altamente seletiva")
    if momentum < 15 and weekly < 5_000:
        reasons.append("Faixa sem momentum atual")
    if pid == "ed-new-music-friday" and age > 3:
        reasons.append("Fora da janela de lançamento da New Music Friday")
    if npc_competition_score > 0.7:
        reasons.append("Concorrência forte de outros artistas")
    if quality >= 85 and genre_fit >= 0.9:
        reasons.append("Qualidade e fit ideais")
    if pid in streamify_playlist_lifecycle.DISCOVERY_PLAYLIST_IDS:
        if float(artist_context.get("multiplier") or 1.0) < 1.0:
            reasons.append("Alta visibilidade exige evidência musical mais forte, mas não bloqueia o pitch")
        if float(song_context.get("multiplier") or 1.0) > 1.0:
            reasons.append("Velocidade e baixa saturação favorecem esta música")

    # Selectivity drag: big playlists demand higher base score.
    selectivity_drag = max(0.0, selectivity - 0.55) * 0.50
    base = max(0.0, base - selectivity_drag)
    # NPC competition reduces probability when others are strong.
    base = max(0.0, base - npc_competition_score * 0.18)
    base, truth = _playlist_pitch_truth_gate(
        playlist_id=pid,
        base=base,
        weekly=weekly,
        total=total,
        momentum=momentum,
        hype=hype,
        fame=fame,
        loyal=loyal,
        age=age,
        reasons=reasons,
    )

    # Final clamp + a tiny irreducible chance for niche playlists.
    if reach < 2_500_000:
        base = max(0.05, base)
    chance = max(0.02, min(0.92, base))

    result = {
        "chance": round(chance, 3),
        "score": round(base, 3),
        "genre_fit": round(genre_fit, 2),
        "selectivity": round(selectivity, 2),
        "npc_competition": round(npc_competition_score, 2),
        "release_age_weeks": age,
        "playlist_rotation": policy.get("rotation"),
        "open_slots": streamify_playlist_lifecycle.estimate_open_slots(playlist, week=int(current_week or 1)),
        "pitch_truth_signal": truth.get("pitch_truth_signal"),
        "pitch_truth_multiplier": truth.get("pitch_truth_multiplier"),
        "pitch_truth_cap": truth.get("pitch_truth_cap"),
        "pitch_truth_model": "2.1E-playlist-pitch-truth",
        "artist_editorial_context": artist_context,
        "song_context_multiplier": song_context.get("multiplier"),
        "song_context_velocity": song_context.get("velocity"),
        "song_context_reasons": song_context.get("reasons") or [],
        "editorial_context_multiplier": round(editorial_context_multiplier, 4),
        "song_centric_editorial_policy_version": streamify_playlist_lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
        "reasons": list(dict.fromkeys(reasons)),
        "difficulty": pitch_difficulty_label(chance),
    }
    # Sprint 2.3: keep the existing score stable, but attach a standard
    # Streamify Agent trace so QA can verify Core-derived platform decisions.
    result.update(streamify_agent.evaluate_playlist_pitch(
        artist=artist,
        release=release,
        playlist=playlist,
        base_result=result,
        current_week=current_week,
    ))
    return result


def pitch_difficulty_label(chance: float) -> str:
    if chance >= 0.55:
        return "Acessível"
    if chance >= 0.30:
        return "Médio"
    if chance >= 0.15:
        return "Difícil"
    if chance >= 0.06:
        return "Muito difícil"
    return "Lendária"


def npc_competition_for_playlist(
    playlist: Dict[str, Any],
    pending_pitches_for_playlist: int = 0,
    week: int = 1,
) -> float:
    """Cheap heuristic for how busy a playlist's competition is this week.

    0.0 (nobody else pitching) .. 1.0 (everyone is pitching this big playlist).
    """
    reach = float(playlist.get("reach") or 1_000_000)
    selectivity = float(playlist.get("selectivity", min(1.0, reach / 30_000_000.0)) or 0.4)
    open_slots = streamify_playlist_lifecycle.estimate_open_slots(playlist, week=int(week or 1))
    # Simulated NPC pitches: big/high-selectivity playlists receive many
    # submissions even when no player pitch exists. This makes pitch feel like
    # an editorial competition instead of a private dice roll.
    simulated_npc_pitches = (reach / 1_000_000.0) * (0.55 + selectivity)
    pressure = simulated_npc_pitches / max(4.0, open_slots)
    base = min(0.85, pressure * 0.38)
    base += min(0.35, pending_pitches_for_playlist * 0.035)
    # Mild week-of-year variation so it doesn't feel static.
    base += ((week * 7) % 5) / 100.0
    return max(0.0, min(1.0, round(base, 3)))


# ---------------------------------------------------------------------------
# 4) UNIVERSAL RELEASE TITLE BANK — compatibility surface
# ---------------------------------------------------------------------------
# Genre-specific starter buckets were retired in Sprint 2.3D. Keep a small
# compatibility mapping for tests/legacy imports, but every real selection is
# delegated to Title Agent V2 and the active-world registry.
TITLE_BANK: Dict[str, Dict[str, List[str]]] = {
    "universal": {
        "single": list(universal_title_bank.SONG_TITLE_BANK),
        "ep": list(universal_title_bank.RELEASE_TITLE_BANK),
        "album": list(universal_title_bank.RELEASE_TITLE_BANK),
    }
}


def _title_pool_for_genre(genre: Optional[str]) -> Dict[str, List[str]]:
    del genre
    return TITLE_BANK["universal"]


def generate_npc_title(
    genre: Optional[str], rtype: str, recent_titles: Iterable[str],
    *, artist: Optional[Dict[str, Any]] = None, current_week: Optional[int] = None,
    deterministic_seed: Optional[str] = None, title_kind: str = "auto",
) -> str:
    """Generate an NPC/background release title with Title Agent V2.

    Sprint 2.3D keeps this legacy public function but delegates selection to
    the Title Intelligence Agent.  The title pool is now universal English,
    not genre-locked; `genre` is preserved for old call-site compatibility but
    no longer restricts candidate titles.
    """
    return title_agent.generate_title(
        rtype or "single",
        title_kind=title_kind,
        recent_titles=recent_titles,
        artist=artist or {"primary_genre": genre},
        current_week=current_week,
        deterministic_seed=deterministic_seed,
    )


def generate_track_title(
    recent_titles: Iterable[str] | None = None,
    *, artist: Optional[Dict[str, Any]] = None, current_week: Optional[int] = None,
    deterministic_seed: Optional[str] = None,
) -> str:
    """Generate a song/track title from the expanded universal song bank."""
    return title_agent.generate_title(
        "single",
        title_kind="song",
        recent_titles=recent_titles or [],
        artist=artist or {},
        current_week=current_week,
        deterministic_seed=deterministic_seed,
    )


def title_bank_summary() -> Dict[str, Any]:
    """Small QA/debug summary for the expanded naming system."""
    return title_agent.bank_summary()


# ---------------------------------------------------------------------------
# 5) COVER ART SYSTEM V1 (NO AI)
# ---------------------------------------------------------------------------
# Genre -> palette tuples. Each palette is a list of hex strings. The
# generator picks two colors deterministically from release id/title.
GENRE_PALETTES: Dict[str, List[str]] = {
    "pop":         ["#FF3DA5", "#FFB400", "#7B3CFF", "#00E5FF", "#FF6B35"],
    "hip-hop":     ["#0F0F12", "#1B1B1F", "#262630", "#3C2E2A", "#A1812F"],
    "rap":         ["#0F0F12", "#1B1B1F", "#262630", "#3C2E2A", "#A1812F"],
    "trap":        ["#0F0F12", "#26152A", "#3A0F2A", "#A1812F"],
    "r&b":         ["#3E1F6B", "#5B2C8A", "#7A3FB0", "#1A1F4A", "#243B66"],
    "soul":        ["#3E1F6B", "#5B2C8A", "#7A3FB0"],
    "dance":       ["#00E5FF", "#FF00C8", "#7B3CFF", "#00FFA3", "#FFFFFF"],
    "electronic":  ["#00E5FF", "#FF00C8", "#7B3CFF", "#00FFA3"],
    "latin":       ["#FA243C", "#FFB400", "#FF6B35", "#FF3DA5", "#FFA200"],
    "reggaeton":   ["#FA243C", "#FF6B35", "#FFA200", "#1DB954"],
    "funk":        ["#FFB400", "#FF3DA5", "#00FFA3", "#FF6B35"],
    "country":     ["#A1812F", "#C7A56B", "#5C3A1B", "#E0C68A", "#3A2A1E"],
    "rock":        ["#1B1B1F", "#7A3FB0", "#FF0050", "#262630", "#A1812F"],
    "alternative": ["#1B1B1F", "#3F3F46", "#7A3FB0", "#5B2C8A"],
    "indie":       ["#5B7C8A", "#A0A8B5", "#3F3F46", "#7B6F5E"],
    "k-pop":       ["#FF66CC", "#33CCFF", "#FFCC66", "#CC66FF", "#FFFFFF"],
    "afrobeat":    ["#FF7A3D", "#FFB400", "#1B7F3F", "#A1812F"],
    "classical":   ["#E8E2D0", "#C7B98E", "#3F3328", "#1B1B1F"],
    "folk":        ["#7B6F5E", "#A0907B", "#C7B98E", "#3F3328"],
    "global":      ["#7B3CFF", "#1DB954", "#FF3DA5", "#00E5FF", "#FFB400"],
}


def _palette_for(genre: Optional[str]) -> List[str]:
    g = (genre or "global").strip().lower()
    if g in GENRE_PALETTES:
        return GENRE_PALETTES[g]
    aliases = {
        "trap": "hip-hop", "soul": "r&b", "electro": "electronic",
        "edm": "dance", "funk": "latin",
    }
    return GENRE_PALETTES.get(aliases.get(g, "global"), GENRE_PALETTES["global"])


def build_template_cover(
    release_id: Optional[str],
    *,
    title: Optional[str] = None,
    artist_name: Optional[str] = None,
    genre: Optional[str] = None,
    release_type: str = "single",
) -> Dict[str, Any]:
    """Deterministic template-cover descriptor.

    The frontend already renders gradient placeholders from `cover_color`;
    this function returns a *structured* template so the UI can pick a
    gradient style + secondary color without needing AI assets.
    """
    seed_source = f"{release_id or ''}|{title or ''}|{artist_name or ''}|{genre or ''}"
    h = hashlib.md5(seed_source.encode("utf-8")).hexdigest()
    palette = _palette_for(genre)
    i1 = int(h[0:2], 16) % len(palette)
    i2 = int(h[2:4], 16) % len(palette)
    if i2 == i1:
        i2 = (i2 + 1) % len(palette)
    primary = palette[i1]
    secondary = palette[i2]
    style_idx = int(h[4:6], 16) % 4
    style = ["radial", "linear-diag", "linear-vert", "split"][style_idx]
    accent_angle = (int(h[6:8], 16) % 36) * 10  # 0..350 deg
    pattern_idx = int(h[8:10], 16) % 5
    pattern = ["dots", "lines", "blocks", "blur", "grain"][pattern_idx]
    return {
        "template": "cover_template_v1",
        "style": style,
        "primary": primary,
        "secondary": secondary,
        "angle": accent_angle,
        "pattern": pattern,
        "genre_key": (genre or "global").lower(),
        "release_type": release_type,
        "show_title": bool(title),
        "show_artist": bool(artist_name),
    }


# ---------------------------------------------------------------------------
# 5.5) NPC COVER ASSET POOL V1 (static generic covers, no AI/runtime scraping)
# ---------------------------------------------------------------------------
NPC_COVER_POOL_MANIFEST = Path(__file__).parent / "data" / "npc_cover_pool_v1.json"
_NPC_COVER_POOL_CACHE: Optional[List[Dict[str, Any]]] = None


def npc_cover_pool() -> List[Dict[str, Any]]:
    """Return the generic NPC release cover asset pool.

    These are static, game-owned/generated placeholder covers. Player releases
    keep their uploaded/gallery covers. NPC releases prefer this asset pool and
    fall back to cover_template_v1 only when the pool is missing/unavailable.
    """
    global _NPC_COVER_POOL_CACHE
    if _NPC_COVER_POOL_CACHE is not None:
        return _NPC_COVER_POOL_CACHE
    try:
        raw = json.loads(NPC_COVER_POOL_MANIFEST.read_text(encoding="utf-8"))
        covers = raw.get("covers") or []
        _NPC_COVER_POOL_CACHE = [c for c in covers if c.get("id") and c.get("url")]
    except Exception:
        _NPC_COVER_POOL_CACHE = []
    return _NPC_COVER_POOL_CACHE


def choose_npc_cover_asset(
    *,
    release_id: Optional[str],
    artist_id: Optional[str] = None,
    title: Optional[str] = None,
    recent_asset_ids: Optional[Iterable[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Pick a stable generic cover for an NPC release.

    The pool is intentionally not genre-organized in V1. We choose from all
    available covers, while avoiding the same artist's recently used covers.
    The release_id/title seed makes legacy/lazy resolution stable.
    """
    pool = npc_cover_pool()
    if not pool:
        return None
    recent = {str(x) for x in (recent_asset_ids or []) if x}
    candidates = [c for c in pool if c.get("id") not in recent]
    if not candidates:
        candidates = pool
    seed = f"{artist_id or ''}|{release_id or ''}|{title or ''}"
    h = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    idx = int(h[:8], 16) % len(candidates)
    return candidates[idx]


def npc_cover_asset_payload(asset: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not asset:
        return {}
    return {
        "cover_source": "asset_pool",
        "cover_asset_id": asset.get("id"),
        "cover_image_url": asset.get("url"),
        "cover_asset": asset.get("url"),
        "cover_asset_filename": asset.get("filename"),
    }


def ensure_npc_cover_asset_fields(
    release: Dict[str, Any],
    *,
    artist_id: Optional[str] = None,
    recent_asset_ids: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Return canonical NPC cover asset fields for a release.

    Existing cover_asset_id/cover_image_url is preserved. Otherwise we choose a
    deterministic pool cover. This function does not mutate by default except
    for callers that update the release with the returned fields.
    """
    if release.get("cover_b64"):
        # Player/user uploaded covers should win; NPCs normally do not have b64.
        return {"cover_source": release.get("cover_source") or "uploaded"}
    if release.get("cover_asset_id") and release.get("cover_image_url"):
        return {
            "cover_source": release.get("cover_source") or "asset_pool",
            "cover_asset_id": release.get("cover_asset_id"),
            "cover_image_url": release.get("cover_image_url"),
            "cover_asset": release.get("cover_asset") or release.get("cover_image_url"),
            "cover_asset_filename": release.get("cover_asset_filename"),
        }
    asset = choose_npc_cover_asset(
        release_id=release.get("id"),
        artist_id=artist_id or release.get("npc_id"),
        title=release.get("title"),
        recent_asset_ids=recent_asset_ids,
    )
    return npc_cover_asset_payload(asset)


# ---------------------------------------------------------------------------
# 6) EDITORIAL PLAYLIST CATALOG V1 (~33 playlists)
# ---------------------------------------------------------------------------
def _pl(
    pid: str, name: str, *, reach: int, color: str, description: str,
    genres: List[str], curator: str, mood: str, difficulty: str,
    market: Optional[str] = None, niche: bool = False, max_tracks: int = 45,
) -> Dict[str, Any]:
    return {
        "id": pid,
        "name": name,
        "slug": pid,
        "reach": reach,
        "followers": int(reach * 1.10),
        "color": color,
        "description": description,
        "genres": genres,
        "curator": curator,
        "mood": mood,
        "difficulty": difficulty,
        "market": market,
        "niche": niche,
        "max_tracks": max_tracks,
        "selectivity": round(min(1.0, reach / 30_000_000.0), 3),
        "influence": round(min(1.0, reach / 22_000_000.0), 3),
    }


EDITORIAL_PLAYLISTS_V1: List[Dict[str, Any]] = [
    # Editorial / Global
    _pl("ed-todays-top",       "Today's Top Hits", reach=30_000_000, color="#1DB954", description="Os hits que estão definindo o som do momento. Atualizada toda sexta.", genres=["Pop","Hip-Hop","Dance"], curator="Streamify Editorial", mood="Mainstream", difficulty="Lendária"),
    _pl("ed-new-music-friday", "New Music Friday", reach=11_500_000, color="#1DB954", description="Os maiores lançamentos da sexta-feira, do mundo todo.", genres=["Pop","Hip-Hop","Latin","R&B"], curator="Streamify Editorial", mood="Fresh", difficulty="Muito difícil"),
    _pl("ed-global-hits",      "Global Hits",      reach=17_800_000, color="#0DC9B7", description="A trilha sonora do planeta agora.", genres=["Pop","Hip-Hop","Latin"], curator="Streamify Global", mood="World", difficulty="Lendária"),
    _pl("ed-viral-hits",       "Viral Hits",       reach=6_300_000,  color="#E100FF", description="O que está bombando nas redes esta semana.", genres=["Pop","Hip-Hop","Dance"], curator="Streamify Viral", mood="Viral", difficulty="Difícil"),
    # Pop
    _pl("ed-pop-hits",         "Pop Hits",         reach=8_900_000,  color="#FF3DA5", description="Os maiores hits pop do momento.", genres=["Pop"], curator="Streamify Pop", mood="Bright", difficulty="Muito difícil"),
    _pl("ed-pop-rising",       "Pop Rising",       reach=4_500_000,  color="#7B3CFF", description="Pop em ascensão antes que todo mundo descubra.", genres=["Pop","R&B"], curator="Streamify Pop", mood="Fresh", difficulty="Difícil"),
    _pl("ed-dance-pop",        "Dance Pop",        reach=3_700_000,  color="#00E5FF", description="Pop com energia de pista.", genres=["Pop","Dance"], curator="Streamify Pop", mood="Energy", difficulty="Difícil"),
    # Hip-Hop / Rap
    _pl("ed-rap-caviar",       "Rap Caviar",       reach=16_000_000, color="#FF0050", description="O coração do hip-hop e do rap.", genres=["Hip-Hop","Rap","Trap"], curator="Streamify Hip-Hop", mood="Hard", difficulty="Muito difícil"),
    _pl("ed-most-necessary",   "Most Necessary",   reach=6_700_000,  color="#1B1B1F", description="Os MCs essenciais do momento.", genres=["Hip-Hop","Rap","Trap"], curator="Streamify Hip-Hop", mood="Heavy", difficulty="Difícil"),
    _pl("ed-beast-mode",       "Beast Mode",       reach=4_200_000,  color="#FF0050", description="Treino pesado, foco total.", genres=["Hip-Hop","Trap","Dance"], curator="Streamify Workout", mood="Workout", difficulty="Médio"),
    # Latin / Brazil / Regions
    _pl("ed-viva-latino",      "Viva Latino",      reach=12_000_000, color="#FA243C", description="A maior festa latina do mundo.", genres=["Latin","Reggaeton"], curator="Streamify Latino", mood="Caliente", difficulty="Muito difícil"),
    _pl("ed-baila-reggaeton",  "Baila Reggaeton",  reach=6_800_000,  color="#FF6B35", description="Reggaeton sem parar pra dançar.", genres=["Reggaeton","Latin"], curator="Streamify Latino", mood="Perreo", difficulty="Difícil"),
    _pl("ed-top-brasil",       "Top Brasil",       reach=9_000_000,  color="#00FFA3", description="Os maiores do Brasil em uma playlist só.", genres=["Funk","Pop","Hip-Hop"], curator="Streamify Brasil", mood="BR all day", difficulty="Muito difícil", market="Brazil"),
    _pl("ed-asia-rising",      "Asia Rising",      reach=4_900_000,  color="#33CCFF", description="O som que sobe na Ásia.", genres=["K-pop","Pop","Dance"], curator="Streamify Asia", mood="Bright", difficulty="Difícil", market="Asia"),
    _pl("ed-afrohouse",        "Afro House",       reach=1_900_000,  color="#FF7A3D", description="Afrobeat e amapiano em fluxo contínuo.", genres=["Afrobeat","Electronic"], curator="Streamify Afro", mood="Tribal", difficulty="Médio", market="Africa"),
    # R&B / Dance
    _pl("ed-rnb-now",          "R&B Now",          reach=5_900_000,  color="#7A3FB0", description="O R&B contemporâneo agora.", genres=["R&B","Soul"], curator="Streamify R&B", mood="Smooth", difficulty="Difícil"),
    _pl("ed-dance-hits",       "Dance Hits",       reach=6_500_000,  color="#00E5FF", description="Hits eletrônicos pra dançar.", genres=["Dance","Electronic","Pop"], curator="Streamify Dance", mood="Pista", difficulty="Difícil"),
    # Discovery
    _pl("ed-fresh-finds",      "Fresh Finds",      reach=900_000,    color="#FFB400", description="Artistas independentes prontos pra estourar.", genres=["Alternative","Indie","Pop"], curator="Streamify Discovery", mood="Underground", difficulty="Acessível", niche=True),
    _pl("ed-on-the-rise",      "On The Rise",      reach=1_400_000,  color="#FFA200", description="Promessas em rota de subida.", genres=["Pop","Hip-Hop","Latin"], curator="Streamify Discovery", mood="Rising", difficulty="Acessível", niche=True),
    # Mood
    _pl("ed-chill-hits",       "Chill Hits",       reach=5_800_000,  color="#00B8FF", description="Hits chill pra qualquer hora.", genres=["Pop","R&B","Indie"], curator="Streamify Chill", mood="Chill", difficulty="Difícil"),
    _pl("ed-mood-booster",     "Mood Booster",     reach=4_800_000,  color="#FFB400", description="Som pra subir o astral.", genres=["Pop","Dance"], curator="Streamify Mood", mood="Sunny", difficulty="Médio"),
    # Rock
    _pl("ed-rock-this",        "Rock This",        reach=7_500_000,  color="#FF6B35", description="Rock atual que mantém viva a chama.", genres=["Rock","Alternative"], curator="Streamify Rock", mood="Loud", difficulty="Difícil"),
]



def find_playlist(playlist_id: str) -> Optional[Dict[str, Any]]:
    for p in EDITORIAL_PLAYLISTS_V1:
        if p["id"] == playlist_id:
            return p
    return None
