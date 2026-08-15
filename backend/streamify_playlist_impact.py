"""Streamify playlist placement impact helpers.

Sprint 1.4B: playlist placement must be more than a badge. This module
turns active playlist placement into controlled stream/listener exposure while
keeping Billbowl as the only official chart system.

Design rules:
- Performance helps a song enter/stay in playlists (handled by lifecycle V1.4A).
- Playlist placement then gives extra exposure/streams (this module).
- The boost is capped and decays so it cannot become an infinite loop.
- Billbowl sees the effect only through final weekly streams.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import core_reality_engine
import streamify_playlist_lifecycle


# Per-playlist exposure personality. Values are intentionally conservative:
# they are multipliers over an already-computed organic weekly stream estimate,
# not guaranteed chart points.
PLAYLIST_IMPACT_PROFILES: Dict[str, Dict[str, Any]] = {
    "ed-todays-top": {"kind": "premium_hit", "impact": 0.46, "decay": 0.90, "max_weeks": 12, "floor": 20_000},
    "ed-global-hits": {"kind": "premium_global", "impact": 0.40, "decay": 0.91, "max_weeks": 13, "floor": 16_000},
    "ed-pop-hits": {"kind": "premium_pop", "impact": 0.32, "decay": 0.90, "max_weeks": 11, "floor": 10_000},
    "ed-rap-caviar": {"kind": "premium_rap", "impact": 0.34, "decay": 0.89, "max_weeks": 10, "floor": 11_000},
    "ed-new-music-friday": {"kind": "fresh_spike", "impact": 0.36, "decay": 0.55, "max_weeks": 3, "floor": 8_000},
    "ed-viva-latino": {"kind": "latin_premium", "impact": 0.32, "decay": 0.89, "max_weeks": 10, "floor": 9_000},
    "ed-baila-reggaeton": {"kind": "reggaeton_premium", "impact": 0.28, "decay": 0.88, "max_weeks": 9, "floor": 7_000},
    "ed-viral-hits": {"kind": "viral_amplifier", "impact": 0.30, "decay": 0.72, "max_weeks": 6, "floor": 6_000},
    "ed-fresh-finds": {"kind": "discovery", "impact": 0.13, "decay": 0.82, "max_weeks": 8, "floor": 1_500},
    "ed-on-the-rise": {"kind": "rising", "impact": 0.18, "decay": 0.84, "max_weeks": 9, "floor": 2_500},
    "ed-pop-rising": {"kind": "rising_pop", "impact": 0.17, "decay": 0.84, "max_weeks": 8, "floor": 2_500},
    "ed-top-brasil": {"kind": "regional_premium", "impact": 0.26, "decay": 0.87, "max_weeks": 9, "floor": 5_000},
    "ed-asia-rising": {"kind": "regional_rising", "impact": 0.18, "decay": 0.82, "max_weeks": 8, "floor": 2_500},
    "ed-afrohouse": {"kind": "niche_region", "impact": 0.14, "decay": 0.82, "max_weeks": 8, "floor": 1_500},
}

DEFAULT_IMPACT_PROFILE: Dict[str, Any] = {
    "kind": "editorial",
    "impact": 0.20,
    "decay": 0.84,
    "max_weeks": 8,
    "floor": 3_000,
}

# Hard safety caps. These prevent the runaway loop: playlist -> streams ->
# playlist forever. A smash can still be helped a lot, but never infinitely.
MAX_TOTAL_PLAYLIST_MULTIPLIER = 2.15
MAX_ORGANIC_PLAYLIST_MULTIPLIER = 1.75
MAX_SINGLE_PLAYLIST_GAIN = 0.55


def impact_profile(playlist_id: Any) -> Dict[str, Any]:
    pid = str(playlist_id or "").lower()
    profile = dict(DEFAULT_IMPACT_PROFILE)
    profile.update(PLAYLIST_IMPACT_PROFILES.get(pid, {}))
    profile["playlist_id"] = pid
    return profile


def _norm_token(value: Any) -> str:
    return str(value or "").strip().lower().replace("_", "-")


def genre_tokens(*values: Any) -> set:
    raw: List[str] = []
    for value in values:
        if not value:
            continue
        if isinstance(value, (list, tuple, set)):
            raw.extend([str(v) for v in value if v])
        else:
            raw.extend(str(value).replace("/", ",").replace("&", ",").split(","))
    out = {_norm_token(v) for v in raw if str(v).strip()}
    expanded = set(out)
    aliases = {
        "hip-hop": {"hip-hop", "rap", "trap"},
        "hip hop": {"hip-hop", "rap", "trap"},
        "rap": {"hip-hop", "rap"},
        "latin urban": {"latin", "reggaeton", "urban"},
        "latin": {"latin", "reggaeton"},
        "reggaeton": {"latin", "reggaeton", "urban"},
        "pop": {"pop"},
        "r&b": {"r&b", "soul"},
        "rb": {"r&b", "soul"},
        "electronic": {"electronic", "dance"},
        "dance": {"dance", "electronic"},
        "afrobeats": {"afrobeat", "afro house", "afrobeats"},
        "afrobeat": {"afrobeat", "afro house", "afrobeats"},
        "funk brasileiro": {"funk", "brazil"},
        "brazilian pop": {"pop", "brazil"},
        "k-pop": {"k-pop", "pop", "asia"},
        "j-pop": {"j-pop", "pop", "asia"},
    }
    for token in list(out):
        expanded |= aliases.get(token, set())
    return expanded


def playlist_fit(playlist: Dict[str, Any], release: Dict[str, Any], artist: Dict[str, Any]) -> float:
    pg = genre_tokens(playlist.get("genres") or [])
    rg = genre_tokens(
        release.get("genre"), release.get("genres"),
        artist.get("primary_genre"), artist.get("main_genre"), artist.get("genre"), artist.get("normalized_genres"),
    )
    if not pg or not rg:
        return 0.72
    if pg & rg:
        return 1.0
    related_groups = [
        {"pop", "r&b", "dance", "soul"},
        {"hip-hop", "rap", "trap"},
        {"latin", "reggaeton", "urban", "funk"},
        {"electronic", "dance", "afrobeat", "afro house", "afrobeats"},
        {"rock", "alternative", "indie"},
        {"pop", "k-pop", "j-pop", "asia"},
    ]
    if any((pg & g) and (rg & g) for g in related_groups):
        return 0.72
    return 0.28


def market_fit(playlist: Dict[str, Any], release: Dict[str, Any], artist: Dict[str, Any]) -> float:
    market = str(playlist.get("market") or "").strip().lower()
    if not market:
        return 1.0
    candidates = {
        str(release.get("primary_market") or "").lower(),
        str(artist.get("primary_market") or artist.get("home_market") or "").lower(),
    }
    for row in release.get("top_markets") or []:
        if isinstance(row, dict) and row.get("market"):
            candidates.add(str(row.get("market")).lower())
    aliases = {
        "brazil": {"brazil", "brasil"},
        "asia": {"asia", "japan", "south korea", "korea"},
        "africa": {"africa"},
    }
    valid = aliases.get(market, {market})
    return 1.12 if candidates & valid else 0.66


def _npc_reality(artist: Dict[str, Any]) -> Dict[str, Any]:
    return core_reality_engine.get_npc_artist_reality_profile(artist or {})


def _organic_candidate_allowed(
    playlist: Dict[str, Any],
    artist: Dict[str, Any],
    *,
    is_player: bool = False,
) -> bool:
    """Compatibility gate: artist status never vetoes a released song.

    Fit, real stream signal, entry threshold, saturation and rotation are
    evaluated after this boundary. Empty inputs remain invalid, but an artist's
    base/current tier can only change the score through a non-zero multiplier.
    """
    return bool((playlist or {}).get("id") and artist)


def _artist_editorial_context(
    playlist_id: str,
    artist: Dict[str, Any],
    *,
    is_player: bool,
) -> Dict[str, Any]:
    if is_player:
        player_reality = core_reality_engine.get_artist_reality_profile(artist or {})
        stage = player_reality.get("stage") or "unknown"
        return streamify_playlist_lifecycle.editorial_artist_context(
            playlist_id,
            base_tier=stage,
            commercial_tier=stage,
            is_player=True,
        )
    reality = _npc_reality(artist)
    return streamify_playlist_lifecycle.editorial_artist_context(
        playlist_id,
        base_tier=reality.get("base_tier") or "mid",
        commercial_tier=(reality.get("commercial_power") or {}).get("tier") or "mid",
        is_player=False,
    )


def _tier_factor(playlist_id: str, artist: Dict[str, Any], *, is_player: bool = False) -> float:
    return float(_artist_editorial_context(
        playlist_id, artist, is_player=is_player,
    ).get("multiplier") or 1.0)


def _active_pitch_placements(release: Dict[str, Any], current_week: int) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for p in release.get("active_playlist_placements") or []:
        if not isinstance(p, dict):
            continue
        end_week = int(p.get("end_week") or p.get("placement_active_until") or 0)
        start_week = int(p.get("start_week") or p.get("result_week") or current_week)
        if end_week and int(current_week or 0) > end_week:
            continue
        pid = str(p.get("playlist_id") or "")
        if not pid:
            continue
        row = dict(p)
        row["playlist_id"] = pid
        row["start_week"] = start_week
        row["age_weeks"] = max(0, int(current_week or 0) - start_week)
        row["source"] = row.get("source") or "pitch"
        out.append(row)
    return out


def _playlist_score_for_impact(
    *, playlist: Dict[str, Any], release: Dict[str, Any], artist: Dict[str, Any],
    current_week: int, base_weekly_streams: float, is_player: bool,
) -> Dict[str, Any]:
    policy = streamify_playlist_lifecycle.playlist_policy(playlist)
    age = streamify_playlist_lifecycle.release_age_weeks(release.get("release_week"), current_week)
    weekly_reference = max(float(release.get("weekly_streams") or 0), float(base_weekly_streams or 0) * 0.55)
    total = float(release.get("total_streams") or weekly_reference)
    fit = playlist_fit(playlist, release, artist) * market_fit(playlist, release, artist)
    tier = _tier_factor(str(playlist.get("id") or ""), artist, is_player=is_player)
    artist_context = _artist_editorial_context(
        str(playlist.get("id") or ""), artist, is_player=is_player,
    )
    score = streamify_playlist_lifecycle.playlist_score(
        playlist=playlist,
        weekly_streams=weekly_reference,
        total_streams=total,
        release_week=release.get("release_week"),
        current_week=current_week,
        fit_multiplier=fit,
        tier_multiplier=tier,
        editorial_nudge=1.0,
        is_player=is_player,
        pitch_mult=1.0,
    )
    score["fit_multiplier"] = round(fit, 3)
    score["tier_multiplier"] = round(tier, 3)
    score["artist_editorial_context"] = artist_context
    score["song_centric_editorial_policy_version"] = (
        streamify_playlist_lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION
    )
    if not is_player:
        reality = _npc_reality(artist)
        score["base_tier"] = reality.get("base_tier")
        score["commercial_tier"] = (reality.get("commercial_power") or {}).get("tier")
        score["artist_reality_contract_version"] = reality.get("version")
    return score


def organic_entry_threshold(playlist: Dict[str, Any]) -> float:
    reach = float(playlist.get("reach") or 1_000_000)
    selectivity = float(playlist.get("selectivity") or min(1.0, reach / 30_000_000.0))
    policy = streamify_playlist_lifecycle.playlist_policy(playlist)
    # Fast/discovery playlists should be open to momentum, premium playlists
    # demand strong proof. This threshold is in the same rough scale as
    # lifecycle.playlist_score (weekly-first, not chart points).
    base = reach * (0.012 + selectivity * 0.014)
    if policy.get("rotation") == "rápida":
        base *= 0.72
    if str(playlist.get("id") or "") in {"ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"}:
        base *= 0.55
    return max(8_000.0, base)


def _placement_gain(
    *, playlist: Dict[str, Any], release: Dict[str, Any], artist: Dict[str, Any],
    current_week: int, base_weekly_streams: float, source: str,
    placement_age: Optional[int] = None, score_info: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    pid = str(playlist.get("id") or "").lower()
    profile = impact_profile(pid)
    age_release = streamify_playlist_lifecycle.release_age_weeks(release.get("release_week"), current_week)
    age = age_release if placement_age is None else max(0, int(placement_age or 0))
    max_weeks = int(profile.get("max_weeks") or 8)
    # Organic exposure should not keep very old/cold songs alive forever.
    if source == "organic" and age_release > max_weeks + 6 and float(release.get("weekly_streams") or 0) < profile.get("floor", 0):
        return None
    fit = playlist_fit(playlist, release, artist) * market_fit(playlist, release, artist)
    if source == "organic" and fit < 0.45:
        return None
    decay = float(profile.get("decay") or 0.84) ** min(age, max_weeks + 4)
    response = 0.82
    q = float(release.get("avg_quality") or release.get("quality") or artist.get("rating") or 65)
    replay = float(release.get("replay_value") or 1.0)
    response += min(0.22, max(0.0, (q - 55.0) / 180.0))
    response += min(0.10, max(0.0, (replay - 1.0) * 0.12))
    if str(profile.get("kind")) == "viral_amplifier":
        prev_weekly = float(release.get("weekly_streams") or 0)
        if prev_weekly > 0 and float(base_weekly_streams or 0) >= prev_weekly * 0.95:
            response += 0.12
        else:
            response *= 0.78
    if str(profile.get("kind")) == "fresh_spike" and age_release > 4:
        response *= 0.35
    base_impact = float(profile.get("impact") or 0.2)
    if source == "pitch":
        base_impact *= 1.10
    gain = base_impact * decay * fit * response
    gain = min(MAX_SINGLE_PLAYLIST_GAIN, max(0.0, gain))
    if gain <= 0.006:
        return None
    bonus = int(max(float(profile.get("floor") or 0) * decay, float(base_weekly_streams or 0) * gain))
    return {
        "playlist_id": pid,
        "playlist_name": playlist.get("name") or pid,
        "source": source,
        "impact_kind": profile.get("kind"),
        "gain": round(gain, 4),
        "estimated_streams": max(0, bonus),
        "age_weeks": age,
        "release_age_weeks": age_release,
        "decay": round(decay, 4),
        "fit": round(fit, 3),
        "score": round(float((score_info or {}).get("score") or 0), 2),
        "base_tier": (score_info or {}).get("base_tier"),
        "commercial_tier": (score_info or {}).get("commercial_tier"),
        "artist_reality_contract_version": (score_info or {}).get("artist_reality_contract_version"),
        "artist_editorial_context": (score_info or {}).get("artist_editorial_context"),
        "song_context_multiplier": (score_info or {}).get("song_context_multiplier"),
        "song_context_reasons": (score_info or {}).get("song_context_reasons") or [],
        "song_centric_editorial_policy_version": (score_info or {}).get(
            "song_centric_editorial_policy_version"
        ),
    }


def calculate_playlist_stream_impact(
    *,
    release: Dict[str, Any],
    artist: Dict[str, Any],
    playlists: Sequence[Dict[str, Any]],
    current_week: int,
    base_weekly_streams: float,
    is_player: bool = False,
) -> Dict[str, Any]:
    """Return controlled playlist stream impact for this week.

    The result is deterministic for a given release snapshot. It uses previous
    stream state + playlist fit, never the final boosted streams, so the model
    cannot self-amplify infinitely within the same week.
    """
    base_weekly_streams = max(0.0, float(base_weekly_streams or 0.0))
    if base_weekly_streams <= 0:
        return {"multiplier": 1.0, "bonus_streams": 0, "placements": [], "active_playlist_count": 0}

    placements: List[Dict[str, Any]] = []
    by_id = {str(p.get("id") or "").lower(): p for p in playlists or [] if p.get("id")}

    # 1) Active accepted pitches are guaranteed temporary placements.
    for ap in _active_pitch_placements(release, current_week):
        pl = by_id.get(str(ap.get("playlist_id") or "").lower())
        if not pl:
            continue
        row = _placement_gain(
            playlist=pl,
            release=release,
            artist=artist,
            current_week=current_week,
            base_weekly_streams=base_weekly_streams,
            source="pitch",
            placement_age=int(ap.get("age_weeks") or 0),
        )
        if row:
            row["pitch_id"] = ap.get("pitch_id")
            placements.append(row)

    active_pids = {p["playlist_id"] for p in placements}

    # 2) Organic editorial placements. Only top-scoring fits create impact.
    organic_candidates: List[Dict[str, Any]] = []
    for pl in playlists or []:
        pid = str(pl.get("id") or "").lower()
        if not pid or pid in active_pids:
            continue
        if not _organic_candidate_allowed(pl, artist, is_player=is_player):
            continue
        score = _playlist_score_for_impact(
            playlist=pl,
            release=release,
            artist=artist,
            current_week=current_week,
            base_weekly_streams=base_weekly_streams,
            is_player=is_player,
        )
        if float(score.get("score") or 0) < organic_entry_threshold(pl):
            continue
        row = _placement_gain(
            playlist=pl,
            release=release,
            artist=artist,
            current_week=current_week,
            base_weekly_streams=base_weekly_streams,
            source="organic",
            score_info=score,
        )
        if row:
            organic_candidates.append(row)
    # Limit organic boosts. A track can be on several playlists visually, but we
    # only let the strongest few create additional streams in the same week.
    organic_candidates.sort(key=lambda r: (r.get("gain") or 0, r.get("score") or 0), reverse=True)
    placements.extend(organic_candidates[:4])

    placements.sort(key=lambda r: r.get("gain") or 0, reverse=True)
    raw_gain = sum(float(p.get("gain") or 0.0) for p in placements)
    has_pitch = any(p.get("source") == "pitch" for p in placements)
    cap = MAX_TOTAL_PLAYLIST_MULTIPLIER if has_pitch else MAX_ORGANIC_PLAYLIST_MULTIPLIER
    multiplier = min(cap, 1.0 + raw_gain)
    bonus = int(base_weekly_streams * max(0.0, multiplier - 1.0))
    # Keep the breakdown consistent with the cap.
    if bonus and placements:
        scale = bonus / max(1, sum(int(p.get("estimated_streams") or 0) for p in placements))
        for p in placements:
            p["estimated_streams"] = int(int(p.get("estimated_streams") or 0) * scale)
    return {
        "multiplier": round(multiplier, 4),
        "bonus_streams": max(0, bonus),
        "placements": placements[:8],
        "active_playlist_count": len(placements),
        "has_pitch_placement": has_pitch,
    }


def make_pitch_placement(pitch: Dict[str, Any], *, week: int, duration_weeks: int, multiplier_gain: float) -> Dict[str, Any]:
    """Compact placement row saved on the player release after acceptance."""
    return {
        "playlist_id": pitch.get("playlist_id"),
        "playlist_name": pitch.get("playlist_name"),
        "playlist_reach": int(pitch.get("playlist_reach") or 0),
        "playlist_color": pitch.get("playlist_color"),
        "pitch_id": pitch.get("id"),
        "source": "pitch",
        "start_week": int(week or 0),
        "end_week": int(week or 0) + int(duration_weeks or 0),
        "placement_duration_weeks": int(duration_weeks or 0),
        "multiplier_gain": round(float(multiplier_gain or 0.0), 4),
    }


def prune_active_placements(release: Dict[str, Any], *, current_week: int) -> List[Dict[str, Any]]:
    """Return active placements only, de-duped by playlist id keeping latest."""
    latest: Dict[str, Dict[str, Any]] = {}
    for p in release.get("active_playlist_placements") or []:
        if not isinstance(p, dict) or not p.get("playlist_id"):
            continue
        if int(p.get("end_week") or 0) and int(current_week or 0) > int(p.get("end_week") or 0):
            continue
        key = str(p.get("playlist_id"))
        old = latest.get(key)
        if not old or int(p.get("start_week") or 0) >= int(old.get("start_week") or 0):
            latest[key] = dict(p)
    return list(latest.values())
