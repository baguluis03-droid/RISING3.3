"""Title Intelligence Agent.

Sprint 2.3D hardens the 2.3C agent with title-family collision prevention,
modifier pressure limits and coherence-aware metadata.  It remains fully
local/deterministic: no online LLM is required and player-written titles are
never overwritten by this module.
"""
from __future__ import annotations

import hashlib
import random
import re
from typing import Any, Iterable, Mapping, Optional

import title_bank_v2_3c as title_bank
from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

TITLE_AGENT_VERSION = "2.3D-title-agent-v2"
TITLE_SYSTEM_VERSION = "2.3D-world-title-registry-v1"

VERSION_SUFFIXES_BY_TYPE = {
    "single": ["(Remix)", "(Acoustic)", "(Live)", "(Stripped)"],
    "ep": ["Sessions", "Volume One"],
    "album": ["Deluxe", "Expanded"],
}

# Edition/version markers should be exceptional, not the main source of
# variety.  The live active-world registry can suppress them entirely when
# recent modifier pressure is already high.
DEFAULT_VERSION_SUFFIX_RATE = {
    "single": 0.015,
    "ep": 0.02,
    "album": 0.02,
}

_VERSION_PATTERNS = [
    re.compile(r"\s*\((?:remix|acoustic|live|stripped|sped up|slow version|deluxe)\)\s*$", re.I),
    re.compile(r"\s+(?:reprise|sessions|anthem|deluxe|expanded|anthology)\s*$", re.I),
    re.compile(r"\s+(?:pt\.?\s*(?:i|ii|iii|iv|v)|part\s+(?:one|two|three)|volume\s+(?:one|two|three)|vol\.?\s*\d+)\s*$", re.I),
    re.compile(r"\s+(?:ii|iii|iv|v)\s*$", re.I),
]


def _norm(value: Any) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def title_family_key(value: Any) -> str:
    """Return a collision key that treats obvious editions as one title family."""
    text = " ".join(str(value or "").strip().split())
    previous = None
    while text and text != previous:
        previous = text
        for pattern in _VERSION_PATTERNS:
            text = pattern.sub("", text).strip()
    return _norm(text)


def has_version_marker(value: Any) -> bool:
    raw = " ".join(str(value or "").strip().split())
    return bool(raw and title_family_key(raw) != _norm(raw))


def version_marker_rate(values: Iterable[Any]) -> float:
    rows = [v for v in values if str(v or "").strip()]
    if not rows:
        return 0.0
    return sum(1 for v in rows if has_version_marker(v)) / len(rows)


def _stable_int(value: Any, *, salt: str = "") -> int:
    data = f"{salt}|{value or ''}".encode("utf-8", errors="ignore")
    return int(hashlib.sha256(data).hexdigest()[:12], 16)


def _pool_for(release_type: str, title_kind: str = "auto") -> list[str]:
    kind = str(title_kind or "auto").strip().lower()
    rtype = str(release_type or "single").strip().lower()
    if kind in {"song", "track"}:
        return list(title_bank.SONG_TITLE_BANK)
    if kind in {"release", "project", "album", "ep"}:
        return list(title_bank.RELEASE_TITLE_BANK)
    if rtype in {"album", "ep"}:
        return list(title_bank.RELEASE_TITLE_BANK)
    return list(title_bank.SONG_TITLE_BANK)


def _suffix_for(
    release_type: str,
    seed: str,
    *,
    deterministic: bool,
    allow_versions: bool,
) -> str:
    if not allow_versions:
        return ""
    rtype = str(release_type or "single").strip().lower()
    suffixes = VERSION_SUFFIXES_BY_TYPE.get(rtype) or VERSION_SUFFIXES_BY_TYPE["single"]
    rate = DEFAULT_VERSION_SUFFIX_RATE.get(rtype, 0.015)
    if deterministic:
        gate = (_stable_int(seed, salt="suffix-gate") % 10_000) / 10_000.0
        if gate >= rate:
            return ""
        return suffixes[_stable_int(seed, salt="suffix-choice") % len(suffixes)]
    if random.random() >= rate:
        return ""
    return random.choice(suffixes)


def _candidate_order(pool: list[str], seed: str | None = None) -> list[str]:
    out = list(pool)
    if seed:
        out.sort(key=lambda title: _stable_int(f"{seed}|{title}", salt="title-order"))
    else:
        random.shuffle(out)
    return out


def choose_title(
    *,
    release_type: str = "single",
    title_kind: str = "auto",
    recent_titles: Optional[Iterable[Any]] = None,
    artist: Optional[Mapping[str, Any]] = None,
    release_context: Optional[Mapping[str, Any]] = None,
    current_week: Optional[int] = None,
    deterministic_seed: Optional[str] = None,
) -> dict[str, Any]:
    """Choose a QA-readable title decision.

    Exact titles and obvious edition families are both avoided.  For example,
    if ``Golden Hour`` is active, ``Golden Hour (Remix)`` and ``Golden Hour II``
    are treated as collisions too.
    """
    rtype = str(release_type or "single").strip().lower()
    artist = dict(artist or {})
    release_context = dict(release_context or {})
    pool = _pool_for(rtype, title_kind)
    recent_rows = [t for t in (recent_titles or []) if str(t or "").strip()]
    seen = {_norm(t) for t in recent_rows}
    seen_families = {title_family_key(t) for t in recent_rows if title_family_key(t)}

    context_seed_parts = [
        deterministic_seed,
        artist.get("id") or artist.get("artist_id") or artist.get("name") or artist.get("stage_name"),
        release_context.get("id") or release_context.get("release_id") or release_context.get("planned_week"),
        current_week,
    ]
    context_seed = "|".join(str(p) for p in context_seed_parts if p not in (None, ""))
    deterministic = bool(context_seed)
    seed = f"{context_seed}|{rtype}|{title_kind}" if context_seed else ""

    explicit_allow_versions = release_context.get("allow_version_title")
    recent_modifier_rate = version_marker_rate(recent_rows)
    allow_versions = bool(explicit_allow_versions) if explicit_allow_versions is not None else recent_modifier_rate < 0.05

    chosen = ""
    duplicate_avoidance_hits = 0
    family_avoidance_hits = 0
    for base in _candidate_order(pool, seed if deterministic else None):
        base_family = title_family_key(base)
        if _norm(base) in seen:
            duplicate_avoidance_hits += 1
            continue
        if base_family and base_family in seen_families:
            family_avoidance_hits += 1
            continue
        suffix = _suffix_for(
            rtype,
            f"{seed}|{base}" if deterministic else base,
            deterministic=deterministic,
            allow_versions=allow_versions,
        )
        title = f"{base} {suffix}".strip() if suffix else base
        family = title_family_key(title)
        if _norm(title) in seen:
            duplicate_avoidance_hits += 1
            continue
        if family and family in seen_families:
            family_avoidance_hits += 1
            continue
        chosen = title
        break

    if not chosen:
        # Exhaustion is extremely unlikely with 750 titles per pool.  Keep the
        # fallback readable and deterministic instead of appending random 2–99.
        base = pool[_stable_int(seed or "fallback", salt="title-fallback") % len(pool)] if pool else "Untitled"
        i = 2
        candidate = f"{base} Chapter {i}"
        while (title_family_key(candidate) in seen_families or _norm(candidate) in seen) and i < 999:
            i += 1
            candidate = f"{base} Chapter {i}"
        chosen = candidate

    context = AgentInputContext(
        agent_name="title_agent",
        artist_id=str(artist.get("id") or artist.get("artist_id") or ""),
        release_id=str(release_context.get("id") or release_context.get("release_id") or ""),
        week=current_week,
        core_snapshot={},
        system_context={
            "release_type": rtype,
            "title_kind": title_kind,
            "bank_version": title_bank.TITLE_BANK_VERSION,
            "song_title_count": len(title_bank.SONG_TITLE_BANK),
            "release_title_count": len(title_bank.RELEASE_TITLE_BANK),
            "recent_title_count": len(seen),
            "recent_family_count": len(seen_families),
            "duplicate_avoidance_hits": duplicate_avoidance_hits,
            "family_avoidance_hits": family_avoidance_hits,
            "deterministic": deterministic,
            "genre_locked": False,
            "recent_modifier_rate": round(recent_modifier_rate, 4),
            "version_suffix_allowed": allow_versions,
        },
    )
    reasons = [
        "Selected from a universal English title bank rather than a genre-locked pool",
        "Avoided both exact duplicates and active title-family collisions",
        "Edition/version suffixes are rate-limited by active-world modifier pressure",
    ]
    decision = build_agent_decision(
        context=context,
        decision_type="release_title_selection",
        decision="select_title",
        allowed=True,
        score=1.0,
        reasons=reasons,
        payload={
            "title": chosen,
            "title_family": title_family_key(chosen),
            "release_type": rtype,
            "title_kind": title_kind,
            "bank_version": title_bank.TITLE_BANK_VERSION,
            "title_agent_version": TITLE_AGENT_VERSION,
            "title_system_version": TITLE_SYSTEM_VERSION,
            "duplicate_avoidance_hits": duplicate_avoidance_hits,
            "family_avoidance_hits": family_avoidance_hits,
            "recent_title_count": len(seen),
            "recent_family_count": len(seen_families),
            "recent_modifier_rate": round(recent_modifier_rate, 4),
            "has_version_marker": has_version_marker(chosen),
            "universal_english_pool": True,
            "genre_locked": False,
            "coherence_hardened": True,
        },
        authority=AgentAuthority.SYSTEM_LOCAL,
    )
    warnings = validate_agent_decision(decision)
    out = decision.as_dict()
    out["payload"]["warnings"] = warnings
    out["title_agent_version"] = TITLE_AGENT_VERSION
    return out


def generate_title(
    release_type: str = "single",
    *,
    title_kind: str = "auto",
    recent_titles: Optional[Iterable[Any]] = None,
    artist: Optional[Mapping[str, Any]] = None,
    release_context: Optional[Mapping[str, Any]] = None,
    current_week: Optional[int] = None,
    deterministic_seed: Optional[str] = None,
) -> str:
    decision = choose_title(
        release_type=release_type,
        title_kind=title_kind,
        recent_titles=recent_titles,
        artist=artist,
        release_context=release_context,
        current_week=current_week,
        deterministic_seed=deterministic_seed,
    )
    return str((decision.get("payload") or {}).get("title") or "Untitled")


def bank_summary() -> dict[str, Any]:
    summary = title_bank.bank_summary()
    summary.update({
        "title_agent_version": TITLE_AGENT_VERSION,
        "title_system_version": TITLE_SYSTEM_VERSION,
        "anti_duplication": True,
        "family_collision_prevention": True,
        "modifier_pressure_limit": True,
        "player_manual_titles_preserved": True,
    })
    return summary
