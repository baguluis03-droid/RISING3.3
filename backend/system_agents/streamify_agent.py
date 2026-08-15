"""Streamify Agent V1.

Sprint 2.3 turns Streamify decisions into explicit, QA-readable agent
outputs without rewriting the whole streaming platform at once.

Authority rules:
- Core Reality Engine remains the source of truth for artist stage/reach/hype.
- Streamify Agent interprets that reality for playlist pitch, discovery and
  platform analytics.
- The agent never mutates saves and never calls online/LLM services.
- Optional future LLM copy can only rewrite text after the agent has decided.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)
import streamify_playlist_lifecycle

# Historical agent marker: STREAMIFY_AGENT_VERSION = "2.3-streamify-agent-v1"
STREAMIFY_AGENT_VERSION = "3.0D1.5-streamify-calibrated-editorial-agent-v1"

DISCOVERY_PLAYLISTS = {"ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"}
PREMIUM_PLAYLISTS = {
    "ed-todays-top",
    "ed-global-hits",
    "ed-pop-hits",
    "ed-rap-caviar",
    "ed-viva-latino",
    "ed-baila-reggaeton",
}
VIRAL_PLAYLISTS = {"ed-viral-hits"}
NEW_RELEASE_PLAYLISTS = {"ed-new-music-friday"}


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


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _genre_fit(release_genre: str, playlist_genres: Iterable[str]) -> float:
    g = _norm(release_genre)
    norm = {_norm(x) for x in (playlist_genres or []) if x}
    if not g:
        return 0.40
    if not norm:
        return 0.55
    if g in norm:
        return 1.0
    family = {
        "rap": {"hip-hop", "trap"},
        "trap": {"hip-hop", "rap"},
        "hip-hop": {"rap", "trap"},
        "r&b": {"soul", "pop"},
        "soul": {"r&b"},
        "pop": {"r&b", "dance"},
        "dance": {"electronic", "pop"},
        "electronic": {"dance"},
        "latin": {"reggaeton", "funk"},
        "reggaeton": {"latin"},
        "funk": {"latin"},
        "indie": {"alternative", "pop", "folk"},
        "alternative": {"indie", "rock"},
        "rock": {"alternative"},
        "afrobeat": {"electronic", "dance"},
    }
    return 0.70 if family.get(g, set()) & norm else 0.25


def _core_snapshot(artist: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "stage": artist.get("core_reality_stage") or artist.get("career_stage") or "local",
        "core_reality_stage": artist.get("core_reality_stage") or artist.get("career_stage") or "local",
        "core_version": artist.get("core_model_version") or artist.get("core_stream_model_version") or "core_reality_engine",
        "hype_cap": artist.get("core_hype_cap"),
        "stage_score": artist.get("core_reality_stage_score"),
    }


def playlist_identity(playlist: Mapping[str, Any]) -> str:
    pid = _norm(playlist.get("id"))
    if pid in NEW_RELEASE_PLAYLISTS:
        return "new_release"
    if pid in VIRAL_PLAYLISTS:
        return "viral_momentum"
    if pid in DISCOVERY_PLAYLISTS:
        return "discovery"
    if pid in PREMIUM_PLAYLISTS:
        return "premium_hits"
    return "editorial"


def evaluate_playlist_pitch(
    *,
    artist: Mapping[str, Any],
    release: Mapping[str, Any],
    playlist: Mapping[str, Any],
    base_result: Optional[Mapping[str, Any]] = None,
    current_week: Optional[int] = None,
) -> Dict[str, Any]:
    """Return standardized Streamify pitch metadata.

    The legacy pitch formula still calculates the numeric chance in
    streamify_world_v1. This agent validates and explains that result using the
    Core-derived artist state and Streamify playlist identity.
    """

    result = dict(base_result or {})
    pid = _norm(playlist.get("id"))
    identity = playlist_identity(playlist)
    weekly = _safe_float(release.get("weekly_streams"), 0.0)
    total = _safe_float(release.get("total_streams"), weekly)
    momentum = _safe_float(release.get("listener_momentum") or artist.get("listener_momentum"), 0.0)
    loyal = _safe_float(artist.get("loyal_monthly_listeners") or artist.get("monthly_listeners"), 0.0)
    hype = _safe_float(artist.get("hype"), 0.0)
    fame = _safe_float(artist.get("fame"), 0.0)
    chance = _safe_float(result.get("chance"), 0.0)
    genre_fit = _safe_float(result.get("genre_fit"), _genre_fit(release.get("genre") or artist.get("primary_genre") or "Pop", playlist.get("genres") or []))
    age = _safe_int(result.get("release_age_weeks"), 0)
    core = _core_snapshot(artist)
    core_stage = _norm(core.get("stage")) or "local"

    reasons: list[str] = []
    warnings: list[str] = []
    if identity == "premium_hits":
        reasons.append("Premium playlists require proven weekly traction, audience or status")
        if weekly < 25_000 and loyal < 100_000 and fame < 35 and chance > 0.15:
            warnings.append("premium_pitch_chance_too_high_for_low_signal")
    elif identity == "viral_momentum":
        reasons.append("Viral playlists require actual momentum, not just paid pitching")
        if momentum < 15 and weekly < 5_000 and chance > 0.15:
            warnings.append("viral_pitch_chance_too_high_without_momentum")
    elif identity == "discovery":
        reasons.append("Discovery playlists rank the song's velocity, saturation and fit without tier vetoes")
    elif identity == "new_release":
        reasons.append("New release playlists prioritize freshness and editorial fit")
        if age > 3:
            warnings.append("new_release_playlist_age_window_expired")
    else:
        reasons.append("Editorial playlist uses fit, traction and platform context")

    if genre_fit < 0.4:
        reasons.append("Low genre fit limits editorial confidence")
    if core_stage in {"unknown", "bedroom", "local"}:
        reasons.append("Local-stage artist: Streamify should favor discovery over premium hit shelves")
    elif identity == "discovery" and core_stage in {"mainstream", "superstar", "legend"}:
        reasons.append("High artist visibility raises competition but never hard-blocks the song")
    if weekly <= 0 and total <= 0:
        reasons.append("No release performance signal yet")

    score = round(chance, 4)
    context = AgentInputContext(
        agent_name="streamify_agent",
        artist_id=str(artist.get("id") or artist.get("artist_id") or ""),
        release_id=str(release.get("id") or ""),
        week=current_week,
        core_snapshot=core,
        system_context={
            "playlist_id": playlist.get("id"),
            "playlist_name": playlist.get("name"),
            "playlist_identity": identity,
            "weekly_streams": int(round(weekly)),
            "total_streams": int(round(total)),
            "listener_momentum": round(momentum, 3),
            "loyal_monthly_listeners": int(round(loyal)),
            "chance": score,
            "genre_fit": round(genre_fit, 3),
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="playlist_pitch_evaluation",
        decision="evaluate_playlist_pitch",
        allowed=True,
        score=score,
        reasons=reasons,
        payload={
            "playlist_identity": identity,
            "chance": score,
            "genre_fit": round(genre_fit, 3),
            "release_age_weeks": age,
            "weekly_streams": int(round(weekly)),
            "total_streams": int(round(total)),
            "listener_momentum": round(momentum, 3),
            "core_stage": core.get("stage"),
            "song_centric_editorial_policy_version": streamify_playlist_lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION,
        },
        authority=AgentAuthority.CORE_DERIVED,
    )
    contract_warnings = validate_agent_decision(decision)
    all_warnings = list(dict.fromkeys([*warnings, *contract_warnings]))
    return {
        "streamify_agent_version": STREAMIFY_AGENT_VERSION,
        "streamify_agent_decision": decision.as_dict(),
        "streamify_agent_warnings": all_warnings,
        "streamify_agent_metrics": {
            "playlist_identity": identity,
            "chance": score,
            "genre_fit": round(genre_fit, 3),
            "weekly_streams": int(round(weekly)),
            "total_streams": int(round(total)),
            "listener_momentum": round(momentum, 3),
            "loyal_monthly_listeners": int(round(loyal)),
            "core_stage": core.get("stage"),
        },
    }


def build_for_artists_platform_insights(
    *,
    artist: Mapping[str, Any],
    releases: Iterable[Mapping[str, Any]],
    placements: Iterable[Mapping[str, Any]] | None = None,
) -> Dict[str, Any]:
    """Summarize Streamify platform state for For Artists.

    This is intentionally read-only. It gives the frontend and QA a compact,
    agent-shaped explanation of what Streamify thinks is driving the artist.
    """

    rels = list(releases or [])
    total_streams = sum(_safe_int(r.get("total_streams"), 0) for r in rels)
    weekly_streams = sum(_safe_int(r.get("weekly_streams"), 0) for r in rels)
    active_playlist_count = sum(_safe_int(r.get("active_playlist_count"), 0) for r in rels)
    playlist_impact_streams = sum(_safe_int(r.get("playlist_impact_streams"), 0) for r in rels)
    listener_momentum = _safe_float(artist.get("listener_momentum"), 0.0)
    current_listeners = _safe_int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"), 0)
    loyal = _safe_int(artist.get("loyal_monthly_listeners"), 0)
    temp = _safe_int(artist.get("temporary_release_audience"), 0)

    reasons: list[str] = []
    if current_listeners <= 0:
        reasons.append("No meaningful monthly audience yet; keep building real reach")
    if weekly_streams > 0:
        reasons.append("Recent streams are the main current signal")
    if active_playlist_count > 0 or playlist_impact_streams > 0:
        reasons.append("Playlist placements are contributing to discovery")
    if temp > loyal and temp > 0:
        reasons.append("Audience is mostly temporary release-driven listeners")
    elif loyal > 0:
        reasons.append("Loyal listener base is starting to stabilize")
    if listener_momentum <= 5:
        reasons.append("Listener momentum is still low")

    core = _core_snapshot(artist)
    context = AgentInputContext(
        agent_name="streamify_agent",
        artist_id=str(artist.get("id") or artist.get("artist_id") or ""),
        core_snapshot=core,
        system_context={
            "total_streams": total_streams,
            "weekly_streams": weekly_streams,
            "current_monthly_listeners": current_listeners,
            "active_playlist_count": active_playlist_count,
        },
    )
    score = round(min(100.0, (weekly_streams / 1000.0) + listener_momentum + min(25.0, current_listeners / 10000.0)), 2)
    decision = build_agent_decision(
        context=context,
        decision_type="for_artists_platform_summary",
        decision="summarize_streamify_platform_state",
        allowed=True,
        score=score,
        reasons=reasons or ["No Streamify platform signals yet"],
        payload={
            "weekly_streams": weekly_streams,
            "total_streams": total_streams,
            "active_playlist_count": active_playlist_count,
            "playlist_impact_streams": playlist_impact_streams,
            "current_monthly_listeners": current_listeners,
            "loyal_monthly_listeners": loyal,
            "temporary_release_audience": temp,
            "listener_momentum": round(listener_momentum, 2),
        },
        authority=AgentAuthority.CORE_DERIVED,
    )
    warnings = validate_agent_decision(decision)
    return {
        "streamify_agent_version": STREAMIFY_AGENT_VERSION,
        "streamify_agent_decision": decision.as_dict(),
        "streamify_agent_warnings": warnings,
        "streamify_agent_metrics": dict(decision.payload),
        "platform_insights": list(decision.reasons),
    }
