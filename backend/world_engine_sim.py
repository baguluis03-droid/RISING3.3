"""Rising Star — World Engine Part 2.

Weekly simulation + annual career timeline.

Responsibilities (per acceptance criteria of the spec):
  - 1 turn == 1 week, 52 weeks per year, supports decades of simulation.
  - Each NPC has a `release_behavior` (album_focused, single_machine, ...).
  - At the start of each year, every NPC gets an `annual_plan` persisted in
    `db.npc_annual_plans` describing release schedule, hiatus, comeback, era.
  - Every weekly tick honours that plan: lifts releases, updates hype/trend,
    bumps monthly_listeners/followers/popularity, ages chart_power.
  - Hype is dynamic and bounded; rating remains FIXED (talent).
  - Industry calendar (Grammys, festival season, year-end) drives bonuses.
  - Player participates in the same market through `update_player_hype`.
  - Every meaningful happening is appended to `db.event_logs` so Pulse, News,
    Awards, TokTok, etc. can read from a single source of truth later.

This module is intentionally framework-agnostic except for the async
`simulate_week(db, ...)` entry point and a couple of pure helpers
(`industry_event_for`, `would_accept_feat`).
"""
from __future__ import annotations

import hashlib
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import roster_loader
import market_engine
import streamify_world_v1
import streamify_playlist_impact
import npc_world_consistency
import title_registry_v2_3d
import npc_catalog_timeline
from system_agents import title_agent, npc_agent
from world_engine import (
    enrich_legacy_npc,
    hype_delta_for_event,
    compute_market_value,
    initial_legacy_score,
    initial_fan_loyalty,
    initial_career_fatigue,
)

WEEKS_PER_YEAR = 52


# ---------------------------------------------------------------------------
# WORLD ENGINE 2.5 — Industry balance helpers
# ---------------------------------------------------------------------------
LEGACY_MILESTONES = (100, 250, 500, 750, 1000)


def fatigue_delta(*, releases_count: int, hype: float, in_hiatus: bool,
                  comeback: bool, idle: bool, label_kind: str = "indie") -> float:
    """Per-week change in career_fatigue.

    Positive when artist is overexposed (high hype, lots of releases),
    negative when in hiatus / comeback / fully idle.
    """
    delta = 0.0
    if releases_count > 0:
        delta += 0.6 * releases_count
        if releases_count >= 2:  # multiple drops in same week == saturation
            delta += 0.8
    if hype > 88:
        delta += 0.9
    elif hype > 78:
        delta += 0.5
    elif hype > 70:
        delta += 0.2
    if in_hiatus:
        delta -= 1.1
    if comeback:
        delta -= 8.0  # comeback meaningfully resets fatigue
    if idle and not in_hiatus:  # producing music but quiet weeks
        delta -= 0.15
    # Major labels push artists harder → slightly more fatigue per release.
    if label_kind == "major" and releases_count > 0:
        delta += 0.2
    return delta


def legacy_delta(*, releases_count: int, comeback: bool, weekly_streams: int,
                 career_tier: str, awards_count: int = 0) -> float:
    """Per-week change in legacy_score (slow, almost permanent)."""
    delta = 0.0
    if releases_count > 0:
        delta += 0.4 * releases_count
    if comeback:
        delta += 8.0
    # Streams milestones reward catalog growth.
    if weekly_streams >= 200_000 and career_tier in ("superstar", "legend"):
        delta += 1.5
    elif weekly_streams >= 80_000:
        delta += 0.6
    elif weekly_streams >= 30_000:
        delta += 0.25
    if awards_count > 0:
        delta += 2.0 * awards_count
    return delta


def fan_loyalty_delta(*, current: float, career_tier: str, weekly_streams: int,
                      release_this_week: bool, flop_event: bool) -> float:
    """Per-week change in fan_loyalty (drifts toward tier baseline)."""
    target = {"emerging": 45, "mid": 55, "big": 60, "established": 65,
              "superstar": 73, "legend": 82}.get(career_tier, 55)
    delta = 0.0
    # Slow drift toward target.
    if current < target - 5:
        delta += 0.18
    elif current > target + 10:
        delta -= 0.08
    if release_this_week and weekly_streams > 60_000:
        delta += 0.12
    elif release_this_week and weekly_streams < 5_000:
        delta -= 0.08
    if flop_event and current > 70:
        # Loyal fanbases lose a little faith when the artist underperforms.
        delta -= 0.05
    return delta


# ---------------------------------------------------------------------------
# RELEASE BEHAVIOR DEFINITIONS
# ---------------------------------------------------------------------------
# Each behavior describes realistic per-year release pressure. Numbers are
# soft targets — `generate_annual_plan` honours career_tier and label too.
RELEASE_BEHAVIORS: Dict[str, Dict[str, Any]] = {
    "album_focused": {
        "album_every_n_years": (2, 4),
        "singles_per_year": (1, 3),
        "ep_chance": 0.10,
        "viral_bias": 0.0,
        "hiatus_chance": 0.18,
    },
    "single_machine": {
        "album_every_n_years": (4, 7),
        "singles_per_year": (5, 9),
        "ep_chance": 0.20,
        "viral_bias": 0.05,
        "hiatus_chance": 0.05,
    },
    "viral_artist": {
        "album_every_n_years": (3, 6),
        "singles_per_year": (3, 7),
        "ep_chance": 0.25,
        "viral_bias": 0.15,
        "hiatus_chance": 0.08,
    },
    "legacy_act": {
        "album_every_n_years": (3, 6),
        "singles_per_year": (0, 2),
        "ep_chance": 0.05,
        "viral_bias": 0.0,
        "hiatus_chance": 0.35,
    },
    "indie_slow_burn": {
        "album_every_n_years": (2, 4),
        "singles_per_year": (1, 3),
        "ep_chance": 0.30,
        "viral_bias": 0.05,
        "hiatus_chance": 0.20,
    },
    "rapper_mixtape_mode": {
        "album_every_n_years": (2, 3),
        "singles_per_year": (4, 8),
        "ep_chance": 0.35,
        "viral_bias": 0.10,
        "hiatus_chance": 0.07,
    },
    "kpop_campaign": {
        "album_every_n_years": (2, 3),
        "singles_per_year": (2, 5),
        "ep_chance": 0.65,
        "viral_bias": 0.06,
        "hiatus_chance": 0.05,
    },
    "latin_single_cycle": {
        "album_every_n_years": (3, 5),
        "singles_per_year": (4, 8),
        "ep_chance": 0.15,
        "viral_bias": 0.08,
        "hiatus_chance": 0.06,
    },
    "comeback_artist": {
        "album_every_n_years": (3, 5),
        "singles_per_year": (1, 3),
        "ep_chance": 0.15,
        "viral_bias": 0.05,
        "hiatus_chance": 0.40,
    },
    "experimental_artist": {
        "album_every_n_years": (2, 4),
        "singles_per_year": (1, 3),
        "ep_chance": 0.30,
        "viral_bias": 0.08,
        "hiatus_chance": 0.25,
    },
}

# ---------------------------------------------------------------------------
# INDUSTRY CALENDAR
# Mapping of week_of_year → industry season tag. The simulator applies a
# small hype/strategy bonus when an NPC's release lands in a hot window.
# ---------------------------------------------------------------------------
INDUSTRY_CALENDAR: Dict[int, str] = {
    1:  "year_start",
    5:  "grammy_nominations",
    7:  "grammy_awards",
    12: "festival_lineups",
    **{w: "festival_season" for w in range(22, 31)},
    35: "vmas",
    **{w: "award_campaign" for w in range(40, 49)},
    52: "year_end_charts",
}

# Hype bonus applied when a release lands during a hot season.
SEASON_HYPE_BONUS: Dict[str, int] = {
    "year_start": 0,
    "grammy_nominations": 4,
    "grammy_awards": 6,
    "festival_lineups": 3,
    "festival_season": 5,
    "vmas": 4,
    "award_campaign": 3,
    "year_end_charts": 4,
}

# Title generation is centralized in Title Agent V2 + active-world registry.


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# PURE HELPERS
# ---------------------------------------------------------------------------
def year_and_week_of_year(absolute_week: int) -> Tuple[int, int]:
    """Convert absolute week (1, 2, 3, ...) into (year, week_of_year [1..52])."""
    if absolute_week < 1:
        absolute_week = 1
    year = (absolute_week - 1) // WEEKS_PER_YEAR + 1
    wy = (absolute_week - 1) % WEEKS_PER_YEAR + 1
    return year, wy


def industry_event_for(absolute_week: int) -> Optional[str]:
    _, wy = year_and_week_of_year(absolute_week)
    return INDUSTRY_CALENDAR.get(wy)


def assign_release_behavior(npc: Dict[str, Any]) -> str:
    """Pick a plausible release_behavior for an NPC based on tier/genre/label."""
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    genre = (npc.get("main_genre") or npc.get("genre") or "Pop")
    genre_tokens = npc_world_consistency.expand_genre_tokens(genre, npc.get("secondary_genres"), npc.get("normalized_genres"))
    label = (npc.get("label") or "Independent")
    region = (npc.get("region") or "")

    # K-pop signal (Asia + Pop) -> kpop_campaign
    if (region == "Asia" and genre_tokens & {"pop", "dance", "k-pop", "j-pop"}) or genre_tokens & {"k-pop"}:
        return "kpop_campaign"
    if genre_tokens & {"reggaeton", "latin", "latin urban"} or region == "Latin America" and genre_tokens & {"funk", "latin", "brasil", "brazil"}:
        return "latin_single_cycle"
    if genre_tokens & {"hip-hop", "rap", "trap"}:
        return random.choices(
            ["rapper_mixtape_mode", "single_machine", "album_focused"],
            weights=[0.55, 0.25, 0.20],
        )[0]
    if genre_tokens & {"alternative", "rock", "electronic", "indie"}:
        return random.choices(
            ["indie_slow_burn", "experimental_artist", "album_focused"],
            weights=[0.45, 0.25, 0.30],
        )[0]
    if tier == "legend":
        return random.choices(
            ["legacy_act", "album_focused", "comeback_artist"],
            weights=[0.55, 0.30, 0.15],
        )[0]
    if tier == "emerging":
        return random.choices(
            ["viral_artist", "single_machine", "indie_slow_burn"],
            weights=[0.45, 0.35, 0.20],
        )[0]

    # Fallback by label
    if "Independent" in label:
        return random.choices(["indie_slow_burn", "single_machine"], weights=[0.6, 0.4])[0]
    return random.choices(
        ["album_focused", "single_machine", "viral_artist"],
        weights=[0.45, 0.35, 0.20],
    )[0]


def _label_kind(label: str) -> str:
    label = (label or "").strip()
    if not label or label == "Independent":
        return "independent"
    indies = {"OVO Sound", "Parkwood", "Bichota", "Rimas", "TDE", "GOOD Music",
              "Cactus Jack", "Bad Boy", "Mavin", "Starboy", "WK Records"}
    if label in indies:
        return "indie"
    return "major"


def generate_annual_plan(npc: Dict[str, Any], year: int, *, force_active: bool = False) -> Dict[str, Any]:
    """Build the year's release calendar for an NPC.

    The plan stores a mapping `weeks` of week_of_year (str) -> list of release
    types ("single" | "ep" | "album"). The simulator just looks up the current
    week to know what to drop.
    """
    behavior_key = roster_loader.normalize_release_behavior(
        npc.get("release_behavior")
    ) or assign_release_behavior(npc)
    if behavior_key not in RELEASE_BEHAVIORS:
        # Defensive guard — should never happen because normalize_release_behavior
        # already coerces unknown values; keeps generate_annual_plan crash-proof
        # for any future enum drift.
        behavior_key = "album_focused"
    behavior = npc_agent.annual_plan_behavior(npc, RELEASE_BEHAVIORS[behavior_key])
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    label_kind = _label_kind(npc.get("label") or "")
    hype = float(npc.get("hype", 50))

    # Hiatus / career-state decision --------------------------------------
    hiatus_chance = behavior["hiatus_chance"]
    career_state = str(npc.get("career_state") or npc.get("career_state_seed") or "stable")
    if hype < 30:
        hiatus_chance += 0.10
    if hype > 75:
        hiatus_chance *= 0.3
    if career_state == "hiatus":
        hiatus_chance = max(hiatus_chance, 0.82)
    elif career_state == "quiet_period":
        hiatus_chance = min(0.85, hiatus_chance + 0.16)
    elif career_state == "between_eras":
        hiatus_chance = min(0.75, hiatus_chance + 0.05)
    elif career_state in {"active_era", "breakthrough"}:
        hiatus_chance *= 0.35
    if force_active:
        hiatus_chance = 0.0

    hiatus = random.random() < hiatus_chance
    comeback = False
    if career_state == "comeback_window" and not force_active:
        # A comeback window is a planned return, not merely random activity.
        comeback = random.random() < 0.68
        if comeback:
            hiatus = False
    elif hiatus and random.random() < 0.40:
        # Some hiatus years end in a comeback drop in Q4.
        comeback = True

    # Pick targets ----------------------------------------------------------
    singles_target = random.randint(*behavior["singles_per_year"])
    # Album every N years — emit one this year if dice say so.
    album_low, album_high = behavior["album_every_n_years"]
    album_this_year = (random.random() < 1.0 / random.randint(album_low, album_high))
    ep_target = 1 if random.random() < behavior["ep_chance"] else 0
    if career_state == "quiet_period" and not comeback:
        singles_target = min(singles_target, 2)
        ep_target = min(ep_target, 1)
    elif career_state in {"active_era", "breakthrough"}:
        singles_target = max(singles_target, int(behavior["singles_per_year"][0]))
    if comeback:
        album_this_year = album_this_year or (random.random() < 0.38)
        singles_target = max(1, singles_target)
    # Some K-pop/Latin acts ship 2 EPs in a hot year.
    if behavior_key == "kpop_campaign" and random.random() < 0.45:
        ep_target += 1

    # Tier overrides --------------------------------------------------------
    if tier == "legend":
        album_this_year = album_this_year and random.random() < 0.45  # rarer
        singles_target = min(singles_target, 3)
    if tier == "emerging":
        album_this_year = album_this_year and random.random() < 0.55
        singles_target = max(singles_target, 2)
    if tier == "established":
        # Established real-world acts are active enough to matter, but less
        # guaranteed than superstars/legends.
        singles_target = max(1, min(singles_target, 5))
    if label_kind == "major":
        # Tighter spacing: capped per the spec ("calendário mais controlado")
        singles_target = min(singles_target, 6)
    elif label_kind == "independent":
        singles_target = max(singles_target, behavior["singles_per_year"][0])

    if force_active:
        # The game reinterprets real-world cadence; it never scripts decade-long
        # inactivity. A guarded return year always contains at least one release.
        hiatus = False
        singles_target = max(1, singles_target)

    if hiatus:
        singles_target = 0
        ep_target = 0
        album_this_year = False

    # Spread releases across the year without overlapping in the same week.
    weeks: Dict[str, List[str]] = {}
    used_weeks: set = set()

    def _pick_week(low: int, high: int, min_gap: int = 5) -> Optional[int]:
        for _ in range(20):
            w = random.randint(low, high)
            if all(abs(w - u) >= min_gap for u in used_weeks):
                used_weeks.add(w)
                return w
        # Last resort: drop spacing constraint
        for w in range(low, high + 1):
            if w not in used_weeks:
                used_weeks.add(w)
                return w
        return None

    # Album drop window: respect festival season for legacy/album_focused;
    # K-pop tends to drop in spring/autumn windows.
    if album_this_year:
        if behavior_key == "kpop_campaign":
            wk = _pick_week(15, 22, min_gap=8) or _pick_week(36, 44, min_gap=8)
        elif behavior_key == "legacy_act":
            wk = _pick_week(40, 47, min_gap=8)
        else:
            wk = _pick_week(8, 44, min_gap=8)
        if wk:
            weeks.setdefault(str(wk), []).append("album")

    for _ in range(ep_target):
        wk = _pick_week(6, 48, min_gap=6)
        if wk:
            weeks.setdefault(str(wk), []).append("ep")

    for _ in range(singles_target):
        wk = _pick_week(3, 50, min_gap=3)
        if wk:
            weeks.setdefault(str(wk), []).append("single")

    if comeback:
        # Force a single in the last quarter.
        wk = _pick_week(42, 50, min_gap=4)
        if wk:
            weeks.setdefault(str(wk), []).append("single")

    era = "cold" if hiatus and not comeback else ("comeback" if comeback else "active")

    return npc_catalog_timeline.sanitize_annual_plan({
        "id": str(uuid.uuid4()),
        "npc_id": npc.get("id") or str(uuid.uuid4()),
        "artist_id": npc.get("artist_id") or npc.get("id") or "synthetic",
        "year": year,
        "behavior": behavior_key,
        "career_state_at_plan": career_state,
        "npc_agent_version": npc_agent.NPC_AGENT_VERSION,
        "npc_plan_model": npc_agent.NPC_PLAN_MODEL,
        "primary_archetype": npc.get("primary_archetype"),
        "legacy_tier": npc.get("legacy_tier"),
        "base_tier": npc.get("base_tier") or npc.get("career_tier"),
        "activity_guard_forced": bool(force_active),
        "current_heat_at_plan": int(npc.get("current_heat") or npc.get("hype") or 50),
        "profile_album_cycle_years": list(npc.get("album_cycle_years") or behavior.get("album_every_n_years") or []),
        "profile_singles_per_year": list(npc.get("singles_per_year_profile") or behavior.get("singles_per_year") or []),
        "profile_features_per_year": list(npc.get("features_per_year_profile") or []),
        "label_kind": label_kind,
        "hiatus": hiatus,
        "comeback": comeback,
        "era": era,
        "singles_target": singles_target,
        "ep_target": ep_target,
        "album_target": 1 if album_this_year else 0,
        "weeks": weeks,
        "created_at": now_utc_iso(),
    })


def expected_release_streams(npc: Dict[str, Any], rtype: str, season_bonus: int = 0) -> int:
    """Initial weekly_streams for a fresh NPC release."""
    fans = float(npc.get("fanbase") or npc.get("followers") or 0)
    monthly = float(npc.get("monthly_listeners") or 0)
    hype = float(npc.get("hype", 50))
    chart_power = float(npc.get("chart_power", 1.0))
    rating = float(npc.get("rating", 70))

    base_pct = {"single": 0.045, "ep": 0.060, "album": 0.085}.get(rtype, 0.04)
    hype_mult = 0.70 + (hype + season_bonus) / 100.0
    rating_mult = 0.75 + (rating - 60) / 80.0
    luck = random.uniform(0.85, 1.25)

    streams = (fans * 0.55 + monthly * 0.45) * base_pct * hype_mult * rating_mult * chart_power * luck
    return int(max(1_000, streams))


def _next_release_title_decision(
    taken: set,
    genre: Optional[str] = None,
    rtype: str = "single",
    npc: Optional[Dict[str, Any]] = None,
    week: Optional[int] = None,
) -> Dict[str, Any]:
    seed = f"npc-release|{(npc or {}).get('id') or (npc or {}).get('name')}|{week}|{rtype}|{len(taken)}"
    decision = title_agent.choose_title(
        release_type=rtype,
        title_kind="release" if rtype in {"album", "ep"} else "song",
        recent_titles=taken,
        artist=npc or {},
        release_context={"planned_week": week, "allow_version_title": None},
        current_week=week,
        deterministic_seed=seed,
    )
    title = str((decision.get("payload") or {}).get("title") or "Untitled")
    taken.add(title)
    return decision


def _next_release_title(taken: set, genre: Optional[str] = None,
                        rtype: str = "single", npc: Optional[Dict[str, Any]] = None,
                        week: Optional[int] = None) -> str:
    """Compatibility wrapper used by older tests/call sites."""
    decision = _next_release_title_decision(taken, genre=genre, rtype=rtype, npc=npc, week=week)
    return str((decision.get("payload") or {}).get("title") or "Untitled")


# ---------------------------------------------------------------------------
# FEAT PERMISSION (foundation only, no UI)
# ---------------------------------------------------------------------------
def would_accept_feat(npc: Dict[str, Any], player: Dict[str, Any],
                      *, current_week: int = 1, plan: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Returns whether an NPC would accept a feat from the player right now.

    Pure function — does not touch the DB. Returns `{accept, score, reasons,
    ask_price}` so future UI can show context without re-computing.
    """
    npc = dict(npc)  # don't mutate caller's dict
    rel = npc.get("relationship_with_player", "stranger")
    label_kind = _label_kind(npc.get("label") or "")
    score = 50.0
    reasons: List[str] = []

    # Relationship
    score += {"mentor": 25, "collaborator": 20, "friendly": 12, "fan": 8,
              "stranger": 0, "rival": -18, "enemy": -35}.get(rel, 0)
    if rel in ("rival", "enemy"):
        reasons.append(f"relacionamento: {rel}")

    # Hype gap — too big and they say no.
    npc_hype = float(npc.get("hype", 50))
    player_hype = float(player.get("hype", 0) or 0)
    gap = npc_hype - player_hype
    if gap > 30:
        score -= 12
        reasons.append("seu hype está muito abaixo do dele")
    elif gap < -10:
        score += 6  # rising stars are attractive features

    # Plan / era
    if plan:
        if plan.get("era") == "cold":
            score -= 35
            reasons.append("está em hiato profundo")
        elif plan.get("era") == "comeback":
            score += 6
            reasons.append("está em janela de comeback")
        # Has a release scheduled in next 3 weeks? Probably busy promoting.
        _, wy = year_and_week_of_year(current_week)
        busy_weeks = {int(w) for w in (plan.get("weeks") or {}).keys() if abs(int(w) - wy) <= 2}
        if busy_weeks:
            score -= 6
            reasons.append("agenda de lançamento ocupada")

    # Label restriction — majors are stricter, indies/independents looser.
    if label_kind == "major":
        score -= 6
        reasons.append("selo major requer fit comercial")
    elif label_kind == "independent":
        score += 8

    # Genre proximity — roster-aware, so Pop/R&B, Hip-Hop/Rap, Latin Urban,
    # Brazilian genres, K-Pop/J-Pop, etc. can match sensibly.
    npc_genres = npc_world_consistency.expand_genre_tokens(
        npc.get("main_genre"), npc.get("genre"), npc.get("secondary_genres"), npc.get("normalized_genres")
    )
    player_genres = npc_world_consistency.expand_genre_tokens(player.get("primary_genre") or "Pop")
    if npc_genres & player_genres:
        score += 8
    elif npc_genres and player_genres:
        # Loose relatedness: Pop can still fit with R&B/Dance, Latin with
        # Reggaeton, Rap with Hip-Hop, etc.
        related_groups = [
            {"pop", "r&b", "dance", "soul"},
            {"hip-hop", "rap", "trap"},
            {"latin", "reggaeton", "urban", "funk"},
            {"electronic", "dance", "afrobeat", "afro house"},
            {"rock", "alternative", "indie"},
        ]
        if any((npc_genres & g) and (player_genres & g) for g in related_groups):
            score += 4

    # Rating diff
    rating = float(npc.get("rating", 70))
    if rating > 90 and player_hype < 30:
        score -= 8

    profile_modifier = npc_agent.collaboration_score_modifier(npc)
    score += float(profile_modifier.get("score_delta") or 0.0)
    reasons.extend(profile_modifier.get("reasons") or [])

    score = max(0, min(100, score))
    market_value = compute_market_value(npc)
    # Asking price scales with negative reasons.
    multiplier = 1.0
    if rel == "rival":
        multiplier += 0.4
    if rel == "enemy":
        multiplier += 1.0
    if plan and plan.get("era") == "cold":
        multiplier += 0.6
    multiplier *= float(profile_modifier.get("ask_price_multiplier") or 1.0)
    ask_price = int(market_value * multiplier)

    return {
        "accept": score >= 55,
        "score": int(score),
        "reasons": reasons,
        "ask_price": ask_price,
        "npc_agent_version": npc_agent.NPC_AGENT_VERSION,
        "npc_collab_model": profile_modifier.get("npc_collab_model"),
    }


async def ensure_indexes(db) -> None:
    """Create hot-path indexes used by simulation and global app reads.

    Sprint 2.4A adds the small player/state/release indexes that every page
    depends on. All calls are idempotent and remain in the existing startup
    hook, keeping ``server.py`` thin.
    """
    await db.artists.create_index([("id", 1)])
    await db.game_states.create_index([("artist_id", 1)])
    await db.releases.create_index([("artist_id", 1), ("status", 1), ("release_week", -1)])
    await db.releases.create_index([("artist_id", 1), ("status", 1), ("release_type", 1), ("release_week", -1)])
    await db.releases.create_index(
        [("artist_id", 1), ("creation_request_id", 1)], unique=True, sparse=True,
        name="uniq_release_creation_request",
    )
    await db.songs.create_index([("artist_id", 1), ("stage", 1)])
    await db.songs.create_index([("id", 1)])
    await db.playlist_pitches.create_index([("artist_id", 1), ("status", 1), ("playlist_id", 1)])
    await db.playlist_pitches.create_index(
        [("artist_id", 1), ("request_id", 1)], unique=True, sparse=True,
        name="uniq_playlist_pitch_request",
    )
    await db.marketing_campaigns.create_index(
        [("artist_id", 1), ("release_id", 1), ("request_id", 1)], unique=True
    )
    await db.marketing_campaigns.create_index(
        [("artist_id", 1), ("status", 1), ("start_week", -1)]
    )
    await db.finance_transactions.create_index([("artist_id", 1), ("week", -1)])
    await db.career_messages.create_index([("artist_id", 1), ("created_week", -1)])
    await db.notifications.create_index([("artist_id", 1), ("created_at", -1)])
    await db.npc_releases.create_index([("artist_id", 1), ("release_week", -1)])
    await db.npc_releases.create_index([("artist_id", 1), ("release_type", 1), ("release_week", -1), ("catalog_role", 1)])
    await db.npc_releases.create_index([("artist_id", 1), ("npc_id", 1)])
    # Billbowl/Catalog hot path: compatibility repairs and detail reads identify
    # an NPC release by save + release id. Keep this non-unique so startup is
    # safe even for legacy saves containing accidental duplicate documents.
    await db.npc_releases.create_index([("artist_id", 1), ("id", 1)])
    await db.npc_artists.create_index([("artist_id", 1), ("id", 1)], unique=False)
    await db.npc_artists.create_index([("artist_id", 1), ("slug", 1)])
    await db.npc_annual_plans.create_index(
        [("artist_id", 1), ("npc_id", 1), ("year", 1)], unique=True
    )
    await db.event_logs.create_index([("artist_id", 1), ("created_at", -1)])
    await db.event_logs.create_index([("artist_id", 1), ("week", -1)])
    await db.chart_entries.create_index([("artist_id", 1), ("week", -1)])

    # Sprint 3.0D1.7.2 — Billbowl read-path indexes.  Home and Charts filter by
    # the save, current week and chart before sorting by rank; articles and
    # Cover Story invites have similarly stable per-save lookup contracts.
    # Keeping these indexes in the canonical startup hook closes the endpoint
    # latency at the database layer instead of merely raising the slow threshold.
    await db.billbowl_chart_entries.create_index(
        [("artist_id", 1), ("chart_id", 1), ("week", -1), ("rank", 1)]
    )
    # Billbowl F4: history is both queried and upserted by this identity every
    # week. Without it, long saves degrade as the history collection grows.
    await db.billbowl_chart_history.create_index(
        [("artist_id", 1), ("chart_id", 1), ("entity_id", 1), ("entity_type", 1)]
    )
    await db.billbowl_articles.create_index(
        [("artist_id", 1), ("week", -1), ("created_at", -1)]
    )
    await db.billbowl_articles.create_index(
        [("artist_id", 1), ("category", 1), ("cover_cycle", -1)]
    )
    await db.billbowl_articles.create_index([("artist_id", 1), ("id", 1)])
    await db.billbowl_cover_invites.create_index(
        [("artist_id", 1), ("cover_cycle", -1)]
    )

    # Sprint 2.4B pre-game immutable world templates.
    await db.world_bootstrap_meta.create_index([("id", 1)], unique=True)
    for template_collection in (
        db.world_template_npc_artists,
        db.world_template_npc_releases,
        db.world_template_npc_annual_plans,
        db.world_template_event_logs,
        db.world_template_space_posts,
        db.world_template_space_trends,
    ):
        await template_collection.create_index([("generation_id", 1), ("variant", 1)])


async def prune_old_data(db, artist_id: str, current_week: int,
                        *, keep_chart_weeks: int = 8,
                        keep_event_weeks: int = 156,
                        keep_release_weeks: int = 26) -> Dict[str, int]:
    """Cap the size of long-running tables.

    Called occasionally by the simulator (every 4 weeks) to prevent unbounded
    growth in saves that run for many simulated years.
    """
    deletes = {}
    if current_week > keep_chart_weeks:
        r = await db.chart_entries.delete_many({
            "artist_id": artist_id,
            "week": {"$lt": current_week - keep_chart_weeks},
        })
        deletes["chart_entries"] = r.deleted_count
    if current_week > keep_event_weeks:
        r = await db.event_logs.delete_many({
            "artist_id": artist_id,
            "week": {"$lt": current_week - keep_event_weeks},
        })
        deletes["event_logs"] = r.deleted_count
    # Drop dormant NPC releases (older than ~6mo) — their weekly_streams have
    # already faded; aggregates only need them to remain in `total_streams`
    # which we keep on the NPC card via the historical chart points only.
    if current_week > keep_release_weeks:
        r = await db.npc_releases.delete_many({
            "artist_id": artist_id,
            "release_week": {"$lt": current_week - keep_release_weeks},
        })
        deletes["npc_releases"] = r.deleted_count
    return deletes


# ---------------------------------------------------------------------------
# WEEKLY SIMULATION ENTRY POINT
# ---------------------------------------------------------------------------
async def ensure_npc_behaviors(db, artist_id: str) -> None:
    """Idempotently apply the authoritative 2.8 behavior profile to every NPC."""
    cursor = db.npc_artists.find({"artist_id": artist_id}, {"_id": 0})
    async for npc in cursor:
        roster_artist = roster_loader.get_artist_by_id(str(npc.get("id") or "")) or npc
        fields = npc_agent.profile_runtime_fields(roster_artist)
        raw = npc.get("release_behavior")
        normalized = roster_loader.normalize_release_behavior(fields.get("release_behavior") or raw)
        if not normalized:
            normalized = assign_release_behavior(npc)
        fields["release_behavior"] = normalized
        legacy_floor = int(fields.get("legacy_floor") or 0)
        existing_legacy = npc.get("legacy_score")
        if existing_legacy is None:
            fields["legacy_score"] = max(
                legacy_floor,
                int(fields.get("legacy_score_seed") or 0),
            )
        else:
            # Preserve earned historical value while guaranteeing the calibrated
            # floor. A partial legacy document must seed from the profile instead
            # of collapsing a superstar to the minimum floor.
            fields["legacy_score"] = max(int(existing_legacy or 0), legacy_floor)
        if npc.get("current_heat") is None:
            fields["current_heat"] = int(fields.get("current_heat_seed") or npc.get("hype") or 50)
        await db.npc_artists.update_one(
            {"artist_id": artist_id, "id": npc["id"]},
            {"$set": fields},
        )


async def ensure_annual_plans(db, artist_id: str, year: int) -> int:
    """Make sure every NPC has a plan for `year`. Returns plans created."""
    existing_ids = set()
    async for row in db.npc_annual_plans.find(
        {"artist_id": artist_id, "year": year}, {"_id": 0, "npc_id": 1}
    ):
        existing_ids.add(row["npc_id"])

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    recent_rows = await db.npc_annual_plans.find(
        {"artist_id": artist_id, "year": {"$in": [int(year) - 1, int(year) - 2]}},
        {"_id": 0, "npc_id": 1, "year": 1, "weeks": 1, "hiatus": 1, "comeback": 1},
    ).to_list(800)
    recent_by_npc: Dict[str, List[Dict[str, Any]]] = {}
    for row in recent_rows:
        recent_by_npc.setdefault(str(row.get("npc_id") or ""), []).append(row)
    created = 0
    plans_to_insert: List[Dict[str, Any]] = []
    for npc in npcs:
        if npc["id"] in existing_ids:
            continue
        enrich_legacy_npc(npc)
        normalized = roster_loader.normalize_release_behavior(npc.get("release_behavior"))
        if not normalized:
            normalized = assign_release_behavior(npc)
        if normalized != npc.get("release_behavior"):
            npc["release_behavior"] = normalized
            await db.npc_artists.update_one(
                {"artist_id": artist_id, "id": npc["id"]},
                {"$set": {"release_behavior": normalized}},
            )
        prior = recent_by_npc.get(str(npc.get("id") or ""), [])
        inactive_years = {
            int(row.get("year") or 0)
            for row in prior
            if not (row.get("weeks") or {}) and not bool(row.get("comeback"))
        }
        force_active = {int(year) - 1, int(year) - 2}.issubset(inactive_years)
        plan = generate_annual_plan(npc, year, force_active=force_active)
        if force_active:
            plan["activity_guard_reason"] = "two_consecutive_inactive_years"
        plans_to_insert.append(plan)
        created += 1

    if plans_to_insert:
        await db.npc_annual_plans.insert_many([p.copy() for p in plans_to_insert])
    return created


async def _create_npc_release(db, artist_id: str, npc: Dict[str, Any], week: int,
                              rtype: str, title_taken: set, season_bonus: int) -> Optional[Dict[str, Any]]:
    rtype = str(rtype or "single").lower()
    year, _ = year_and_week_of_year(week)
    year_start = (year - 1) * WEEKS_PER_YEAR + 1
    year_end = year * WEEKS_PER_YEAR

    # The NPC album cap already belongs to gameplay. 2.4D keeps it as a hard
    # write barrier as well, so bootstrap/plans/feats cannot accidentally
    # bypass the rule. The player is intentionally outside this code path.
    if rtype == "album":
        albums_this_year = await db.npc_releases.count_documents({
            "artist_id": artist_id,
            "npc_id": npc["id"],
            "release_type": {"$in": ["album", "Album"]},
            "release_week": {"$gte": year_start, "$lte": year_end},
        })
        if int(albums_this_year) >= npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR:
            return None

    current_major: Optional[Dict[str, Any]] = None
    era_id: Optional[str] = None
    era_role = "lead_single"
    parent_project_id: Optional[str] = None

    if rtype in {"album", "ep"}:
        current_major_rows = await db.npc_releases.find({
            "artist_id": artist_id,
            "npc_id": npc["id"],
            "release_type": {"$in": ["album", "ep", "Album", "EP"]},
            "is_current_release": True,
        }, {"_id": 0, "id": 1, "era_id": 1, "release_week": 1}).sort("release_week", -1).to_list(20)

        # A new major project may only start after the existing cooldown.
        # Once allowed, the previous era is explicitly retired instead of
        # leaving two albums/EPs marked as current forever.
        for row in current_major_rows:
            if int(row.get("release_week") or 0) >= int(week) - npc_catalog_timeline.NPC_MAJOR_PROJECT_COOLDOWN_WEEKS + 1:
                return None

        era_id = hashlib.sha256(
            f"runtime-era|{artist_id}|{npc.get('id')}|{week}|{rtype}".encode("utf-8")
        ).hexdigest()[:20]
        era_role = "lead_project"
        if current_major_rows:
            old_era_ids = [str(row.get("era_id")) for row in current_major_rows if row.get("era_id")]
            major_ids = [str(row.get("id")) for row in current_major_rows if row.get("id")]
            archive_query: Dict[str, Any] = {
                "artist_id": artist_id,
                "npc_id": npc["id"],
                "$or": [{"id": {"$in": major_ids}}],
            }
            if old_era_ids:
                archive_query["$or"].append({"era_id": {"$in": old_era_ids}})
            await db.npc_releases.update_many(
                archive_query,
                {"$set": {
                    "is_current_release": False,
                    "timeline_status": "catalog",
                    "catalog_role": "catalog",
                    "era_ended_week": int(week) - 1,
                    "replaced_by_era_id": era_id,
                    "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
                }},
            )
    else:
        # Singles belong to the current major era when one exists; otherwise
        # they begin a lightweight single-led cycle.
        current_major = await db.npc_releases.find_one({
            "artist_id": artist_id,
            "npc_id": npc["id"],
            "release_type": {"$in": ["album", "ep", "Album", "EP"]},
            "is_current_release": True,
            "release_week": {
                "$gte": int(week) - npc_catalog_timeline.NPC_MAJOR_PROJECT_ACTIVE_WINDOW_WEEKS,
                "$lte": int(week),
            },
        }, {"_id": 0, "id": 1, "era_id": 1, "release_week": 1})
        if current_major:
            era_id = str(current_major.get("era_id") or hashlib.sha256(
                f"existing-era|{artist_id}|{npc.get('id')}|{current_major.get('id')}".encode("utf-8")
            ).hexdigest()[:20])
            era_role = "post_release_single"
            parent_project_id = str(current_major.get("id") or "") or None
        else:
            era_id = hashlib.sha256(
                f"runtime-single-era|{artist_id}|{npc.get('id')}|{week}".encode("utf-8")
            ).hexdigest()[:20]
            era_role = "lead_single"

    genre = npc.get("main_genre", npc.get("genre", "Pop"))
    title_decision = _next_release_title_decision(
        title_taken, genre=genre, rtype=rtype, npc=npc, week=week
    )
    title_payload = title_decision.get("payload") or {}
    title = str(title_payload.get("title") or "Untitled")
    weekly = expected_release_streams(npc, rtype, season_bonus=season_bonus)
    rel_id = str(uuid.uuid4())
    market_weekly_streams = market_engine.distribute_npc_release_streams(
        npc, weekly, release={"genre": genre, "release_type": rtype}
    )
    market_top = market_engine.top_markets(market_weekly_streams, limit=5)
    cover_template = streamify_world_v1.build_template_cover(
        rel_id, title=title, artist_name=npc.get("name"),
        genre=genre, release_type=rtype,
    )
    # NPC Cover Asset Pool V1: pick one static generic cover per NPC release
    # and save it forever. Avoid repeating the same artist's recent covers.
    recent_cover_docs = await db.npc_releases.find(
        {"artist_id": artist_id, "npc_id": npc["id"]},
        {"_id": 0, "cover_asset_id": 1},
    ).sort("release_week", -1).limit(5).to_list(5)
    recent_cover_ids = [d.get("cover_asset_id") for d in recent_cover_docs if d.get("cover_asset_id")]
    cover_asset_fields = streamify_world_v1.ensure_npc_cover_asset_fields(
        {"id": rel_id, "title": title, "npc_id": npc["id"]},
        artist_id=npc["id"],
        recent_asset_ids=recent_cover_ids,
    )
    rel = {
        "id": rel_id,
        "artist_id": artist_id,
        "npc_id": npc["id"],
        "npc_name": npc["name"],
        "title": title,
        "title_family": title_payload.get("title_family") or title_agent.title_family_key(title),
        "title_agent_version": title_agent.TITLE_AGENT_VERSION,
        "title_bank_version": title_payload.get("bank_version"),
        "title_system_version": title_agent.TITLE_SYSTEM_VERSION,
        "title_generated": True,
        "release_type": rtype,
        "genre": genre,
        "weekly_streams": weekly,
        "total_streams": weekly,
        "market_weekly_streams": market_weekly_streams,
        "market_total_streams": dict(market_weekly_streams),
        "region_breakdown": dict(market_weekly_streams),
        "primary_market": market_top[0]["market"] if market_top else npc.get("home_market"),
        "top_markets": market_top,
        "global_streams": weekly,
        "release_week": week,
        "release_year": year,
        "release_origin": "runtime_annual_plan",
        "catalog_role": "current",
        "is_current_release": True,
        "timeline_status": "current",
        "era_id": era_id,
        "era_role": era_role,
        "parent_project_id": parent_project_id,
        "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
        "npc_album_cap_per_year": npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR,
        "cover_b64": None,
        "cover_color": cover_template["primary"],
        "cover_template": cover_template,
        **cover_asset_fields,
        "created_at": now_utc_iso(),
    }
    # Generate a real tracklist based on release_type (single/ep/album).
    try:
        import npc_tracklist_v1
        rel["tracks"] = npc_tracklist_v1.build_tracklist(
            release_id=rel_id, release_type=rtype,
            release_title=title, genre=genre, total_streams=weekly,
        )
    except Exception:
        pass
    await db.npc_releases.insert_one(rel.copy())
    await db.npc_artists.update_one(
        {"artist_id": artist_id, "id": npc["id"]},
        {"$set": {
            "active_era_id": era_id,
            "last_release_week": int(week),
            "last_major_release_week": int(week) if rtype in {"album", "ep"} else npc.get("last_major_release_week"),
            "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
        }},
    )
    return rel


async def _log_event(db, artist_id: str, week: int, year: int, *,
                     kind: str, npc_id: Optional[str] = None,
                     npc_name: Optional[str] = None, title: Optional[str] = None,
                     description: str = "", hype_impact: int = 0,
                     extra: Optional[Dict[str, Any]] = None) -> None:
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": week,
        "year": year,
        "kind": kind,
        "npc_id": npc_id,
        "npc_name": npc_name,
        "title": title,
        "description": description[:300],
        "hype_impact": int(hype_impact),
        "created_at": now_utc_iso(),
    }
    if extra:
        doc.update({k: v for k, v in extra.items() if k not in doc})
    await db.event_logs.insert_one(doc.copy())


def _hype_decay(current: float) -> float:
    """Natural drift toward a healthy mid-band each week.

    Stronger pull-down above 80 prevents the world from saturating at 100,
    and a soft pull-up below 30 keeps a long tail from collapsing to 5.
    """
    if current > 90:
        return -2.5
    if current > 80:
        return -1.4
    if current > 65:
        return -0.8
    if current > 50:
        return -0.4
    if current < 25:
        return 0.7
    if current < 40:
        return 0.4
    if current < 50:
        return 0.2
    return 0.0


async def _age_npc_releases(db, artist_id: str, current_week: int) -> Tuple[Dict[str, int], Dict[str, Dict[str, int]]]:
    """Decay weekly_streams of NPC releases as they age; compute aggregates.

    Sprint 1.4B: Streamify playlist placements now add controlled exposure
    to NPC releases too. The boost is derived from the *pre-boost* weekly
    estimate, then capped/decayed in streamify_playlist_impact so the world
    does not create infinite playlist loops.
    """
    try:
        from pymongo import UpdateOne  # type: ignore
    except Exception:  # pragma: no cover
        UpdateOne = None  # type: ignore

    release_rows = await db.npc_releases.find(
        {
            "artist_id": artist_id,
            "release_week": {"$gte": current_week - 26},
        },
        {"_id": 0, "id": 1, "npc_id": 1, "npc_name": 1, "genre": 1,
         "weekly_streams": 1, "total_streams": 1, "release_week": 1,
         "market_weekly_streams": 1, "market_total_streams": 1,
         "region_breakdown": 1, "primary_market": 1, "top_markets": 1,
         "avg_quality": 1, "quality": 1, "replay_value": 1},
    ).to_list(500)
    npc_ids = sorted({str(r.get("npc_id")) for r in release_rows if r.get("npc_id")})
    npc_docs: Dict[str, Dict[str, Any]] = {}
    if npc_ids:
        docs = await db.npc_artists.find(
            {"artist_id": artist_id, "id": {"$in": npc_ids}},
            {"_id": 0},
        ).to_list(len(npc_ids))
        for n in docs:
            enrich_legacy_npc(n)
            if n.get("id"):
                npc_docs[str(n["id"])] = n

    by_npc: Dict[str, int] = {}
    by_npc_market: Dict[str, Dict[str, int]] = {}
    bulk_ops: List[Any] = []
    for r in release_rows:
        npc_id = r["npc_id"]
        npc_doc = npc_docs.get(str(npc_id)) or {
            "id": npc_id,
            "name": r.get("npc_name"),
            "genre": r.get("genre"),
            "main_genre": r.get("genre"),
            "career_tier": "mid",
        }
        weeks_since = max(0, current_week - r.get("release_week", current_week))
        prev_market_weekly = r.get("market_weekly_streams") or {}
        if not prev_market_weekly:
            prev_market_weekly = market_engine.distribute_streams(
                int(r.get("weekly_streams", 0) or 0),
                {m: 1 for m in market_engine.OFFICIAL_MARKETS},
            )
        if weeks_since == 0:
            current_market_weekly = {m: int(prev_market_weekly.get(m, 0) or 0) for m in market_engine.OFFICIAL_MARKETS}
            by_npc[npc_id] = by_npc.get(npc_id, 0) + int(r.get("weekly_streams", 0) or 0)
            target = by_npc_market.setdefault(npc_id, {m: 0 for m in market_engine.OFFICIAL_MARKETS})
            for m, v in current_market_weekly.items():
                target[m] += int(v or 0)
            continue

        pre_boost_weekly = max(50, int(r.get("weekly_streams", 0) * 0.78))
        playlist_impact = streamify_playlist_impact.calculate_playlist_stream_impact(
            release=r,
            artist=npc_doc,
            playlists=streamify_world_v1.EDITORIAL_PLAYLISTS_V1,
            current_week=current_week,
            base_weekly_streams=pre_boost_weekly,
            is_player=False,
        )
        new_weekly = max(50, int(pre_boost_weekly * float(playlist_impact.get("multiplier") or 1.0)))
        old_weekly = max(1, int(r.get("weekly_streams", 0) or 0))
        scale = new_weekly / old_weekly
        current_market_weekly = {
            m: max(0, int(float(prev_market_weekly.get(m, 0) or 0) * scale))
            for m in market_engine.OFFICIAL_MARKETS
        }
        diff = new_weekly - sum(current_market_weekly.values())
        if diff:
            ranked = sorted(market_engine.OFFICIAL_MARKETS, key=lambda m: prev_market_weekly.get(m, 0), reverse=True)
            for idx in range(abs(diff)):
                m = ranked[idx % len(ranked)]
                current_market_weekly[m] = max(0, current_market_weekly[m] + (1 if diff > 0 else -1))

        total = r.get("total_streams", 0) + new_weekly
        market_totals = market_engine.merge_market_totals(
            r.get("market_total_streams") or r.get("region_breakdown") or {}, current_market_weekly
        )
        top = market_engine.top_markets(current_market_weekly, limit=5)
        by_npc[npc_id] = by_npc.get(npc_id, 0) + new_weekly
        target = by_npc_market.setdefault(npc_id, {m: 0 for m in market_engine.OFFICIAL_MARKETS})
        for m, v in current_market_weekly.items():
            target[m] += int(v or 0)
        update_doc = {
            "weekly_streams": new_weekly,
            "total_streams": total,
            "market_weekly_streams": current_market_weekly,
            "market_total_streams": market_totals,
            "region_breakdown": market_totals,
            "primary_market": top[0]["market"] if top else None,
            "top_markets": top,
            "global_streams": total,
            "playlist_impact_week": current_week,
            "playlist_impact_multiplier": playlist_impact.get("multiplier", 1.0),
            "playlist_impact_streams": int(playlist_impact.get("bonus_streams") or 0),
            "playlist_impact_breakdown": playlist_impact.get("placements") or [],
            "active_playlist_count": int(playlist_impact.get("active_playlist_count") or 0),
        }
        if UpdateOne is not None:
            bulk_ops.append(UpdateOne({"artist_id": artist_id, "id": r["id"]}, {"$set": update_doc}))
        else:
            await db.npc_releases.update_one({"artist_id": artist_id, "id": r["id"]}, {"$set": update_doc})

    if bulk_ops:
        await db.npc_releases.bulk_write(bulk_ops, ordered=False)
    return by_npc, by_npc_market


async def simulate_week(
    db,
    artist_id: str,
    current_week: int,
    new_week: int,
    *,
    player_weekly_streams: int = 0,
    player_hits: Optional[List[str]] = None,
    player_flops: Optional[List[str]] = None,
    player_chart_top10: bool = False,
) -> Dict[str, Any]:
    """Advance the World Engine by one week.

    Returns a summary dict with counts that can be logged or surfaced to the
    weekly report.
    """
    player_hits = player_hits or []
    player_flops = player_flops or []

    year, wy = year_and_week_of_year(new_week)
    season = INDUSTRY_CALENDAR.get(wy)
    season_bonus = SEASON_HYPE_BONUS.get(season or "", 0)

    # 0) Ensure behaviors + plans for the current year
    await ensure_npc_behaviors(db, artist_id)
    if wy == 1 or await db.npc_annual_plans.count_documents(
        {"artist_id": artist_id, "year": year}
    ) == 0:
        await ensure_annual_plans(db, artist_id, year)

    # 0.5) Age existing NPC releases — decay weekly_streams and preserve
    # market-level splits for NPC regional profiles.
    aggregated_streams_by_npc, aggregated_market_streams_by_npc = await _age_npc_releases(db, artist_id, new_week)

    # 1) Load plans for the current year (and quick npc lookup map)
    plans_cursor = db.npc_annual_plans.find(
        {"artist_id": artist_id, "year": year}, {"_id": 0}
    )
    plans_by_npc: Dict[str, Dict[str, Any]] = {}
    async for plan in plans_cursor:
        plans_by_npc[plan["npc_id"]] = plan

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    title_taken: set = set(await title_registry_v2_3d.collect_recent_titles(
        db,
        artist_id,
        current_week=new_week,
        lookback_weeks=52,
        include_player=True,
        include_charts=True,
    ))
    npc_releases_this_week = 0
    npc_hiatus_count = 0
    comebacks: List[str] = []

    try:
        from pymongo import UpdateOne  # type: ignore
    except Exception:  # pragma: no cover
        UpdateOne = None  # type: ignore
    npc_bulk_ops: List[Any] = []

    # 2) For each NPC: check schedule, update hype/listeners/popularity
    for npc in npcs:
        enrich_legacy_npc(npc)
        npc.update(npc_agent.profile_runtime_fields(npc))
        plan = plans_by_npc.get(npc["id"])
        scheduled: List[str] = []
        if plan:
            scheduled = list((plan.get("weeks") or {}).get(str(wy), []))

        hype = float(npc.get("hype", 50))
        prev_hype = hype
        # Natural drift toward a healthy mid-band (asymmetric — heavier on the
        # top end to prevent the world from saturating at 100 hype).
        hype += _hype_decay(hype)
        non_release_delta_cap = 6.0  # total non-release hype movement per week

        # 2a) Releases for this week
        for rtype in scheduled:
            rel = await _create_npc_release(
                db, artist_id, npc, new_week, rtype, title_taken, season_bonus
            )
            if rel is None:
                # A plan or secondary system attempted to violate the hard
                # annual/cooldown policy. Skip safely instead of creating an
                # impossible double-project cycle.
                continue
            # Today's release streams must feed into monthly_listeners and
            # market profiles.
            aggregated_streams_by_npc[npc["id"]] = (
                aggregated_streams_by_npc.get(npc["id"], 0) + rel["weekly_streams"]
            )
            market_bucket = aggregated_market_streams_by_npc.setdefault(
                npc["id"], {m: 0 for m in market_engine.OFFICIAL_MARKETS}
            )
            for m, v in (rel.get("market_weekly_streams") or {}).items():
                market_bucket[m] = market_bucket.get(m, 0) + int(v or 0)
            hype_delta = hype_delta_for_event("new_release")
            if rtype == "album":
                hype_delta += 6
            elif rtype == "ep":
                hype_delta += 2
            hype_delta += int(season_bonus * 0.5)
            # Comeback drop?
            if plan and plan.get("comeback") and rtype == "single":
                hype_delta += 10
                comebacks.append(npc["name"])
                await _log_event(
                    db, artist_id, new_week, year,
                    kind="comeback", npc_id=npc["id"], npc_name=npc["name"],
                    title=rel["title"], hype_impact=hype_delta,
                    description=f"{npc['name']} retorna com '{rel['title']}'",
                )
            else:
                await _log_event(
                    db, artist_id, new_week, year,
                    kind=f"npc_release_{rtype}", npc_id=npc["id"], npc_name=npc["name"],
                    title=rel["title"], hype_impact=hype_delta,
                    description=f"{npc['name']} lança {rtype}: '{rel['title']}'",
                )
            hype += hype_delta
            npc_releases_this_week += 1

        # 2b) Random viral / flop based on hype + behavior bias.
        # Heavily rate-limited so the world doesn't saturate; a typical NPC
        # gets one viral moment every ~30-50 weeks.
        behavior = npc_agent.annual_plan_behavior(
            npc,
            RELEASE_BEHAVIORS.get(
                npc.get("release_behavior") or "single_machine",
                RELEASE_BEHAVIORS["single_machine"],
            ),
        )
        recent_streams = aggregated_streams_by_npc.get(npc["id"], 0)
        non_release_delta = 0.0
        if recent_streams > 0:
            # Base 0.4% / week, plus a small bonus from behavior + hype.
            viral_chance = 0.004 + behavior["viral_bias"] * 0.4 + max(0.0, (hype - 75) / 1500.0)
            viral_chance = min(0.035, viral_chance)
            if random.random() < viral_chance:
                delta = min(20, hype_delta_for_event("viral_moment"))
                non_release_delta += delta
                await _log_event(
                    db, artist_id, new_week, year,
                    kind="viral", npc_id=npc["id"], npc_name=npc["name"],
                    hype_impact=delta,
                    description=f"{npc['name']} viraliza nas redes",
                )
            # Flop trigger when releases consistently underperform
            if recent_streams < npc.get("fanbase", 0) * 0.001 and random.random() < 0.05:
                delta = hype_delta_for_event("flop_release")
                non_release_delta += delta
                await _log_event(
                    db, artist_id, new_week, year,
                    kind="flop", npc_id=npc["id"], npc_name=npc["name"],
                    hype_impact=delta,
                    description=f"Último lançamento de {npc['name']} flopou",
                )

        # 2c) Hiatus accounting
        if plan and plan.get("hiatus") and not scheduled:
            npc_hiatus_count += 1
            non_release_delta += hype_delta_for_event("long_hiatus") * 0.15

        # 2d) Industry season cosmetic bonuses for big artists
        if season in ("grammy_awards", "vmas") and (
            npc.get("base_tier") or npc.get("career_tier")
        ) in ("legend", "superstar", "established"):
            if random.random() < 0.20:
                bump = 4
                non_release_delta += bump
                await _log_event(
                    db, artist_id, new_week, year,
                    kind="award_event", npc_id=npc["id"], npc_name=npc["name"],
                    hype_impact=bump,
                    description=f"{npc['name']} indicado em premiação",
                )

        # Cap non-release weekly hype movement to keep the curve healthy.
        if non_release_delta > non_release_delta_cap:
            non_release_delta = non_release_delta_cap
        elif non_release_delta < -non_release_delta_cap:
            non_release_delta = -non_release_delta_cap
        hype += non_release_delta

        # 2e) Industry balance metrics (WORLD ENGINE 2.5)
        #     Career Fatigue dampens positive hype gain from releases/virals.
        #     Fan Loyalty cushions negative hype drops (flops, hiatus).
        #     Legacy gives comebacks an extra punch and feeds catalog streams.
        fatigue_val = float(npc.get("career_fatigue", initial_career_fatigue(npc)))
        loyalty_val = float(npc.get("fan_loyalty", initial_fan_loyalty(npc)))
        legacy_val = float(npc.get("legacy_score", initial_legacy_score(npc)))

        gain = hype - prev_hype
        if gain > 0 and fatigue_val > 40:
            # 0% at fatigue=40 → 50% at fatigue=100. Heavy hitters can still
            # climb, just slower.
            dampener = max(0.0, min(0.5, (fatigue_val - 40) / 120))
            hype = prev_hype + gain * (1 - dampener)
        elif gain < 0 and loyalty_val > 65:
            cushion = max(0.0, min(0.35, (loyalty_val - 65) / 90))
            hype = prev_hype + gain * (1 - cushion)

        # Legacy adds a small bonus to comeback drops.
        if plan and plan.get("comeback") and scheduled:
            hype += min(8, legacy_val / 90)

        hype = max(5.0, min(100.0, hype))

        # Track flop signal for loyalty delta.
        flop_event_this_week = (
            recent_streams < npc.get("fanbase", 0) * 0.001 and recent_streams > 0
        )

        tier_key = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
        new_fatigue = max(0, min(100, fatigue_val + fatigue_delta(
            releases_count=len(scheduled),
            hype=hype,
            in_hiatus=bool(plan and plan.get("hiatus") and not scheduled),
            comeback=bool(plan and plan.get("comeback") and scheduled),
            idle=not scheduled,
            label_kind=_label_kind(npc.get("label") or ""),
        )))
        legacy_floor = float(npc.get("legacy_floor") or 0)
        new_legacy = max(legacy_floor, min(1000, legacy_val + legacy_delta(
            releases_count=len(scheduled),
            comeback=bool(plan and plan.get("comeback") and scheduled),
            weekly_streams=aggregated_streams_by_npc.get(npc["id"], 0),
            career_tier=tier_key,
        )))
        new_loyalty = max(20, min(95, loyalty_val + fan_loyalty_delta(
            current=loyalty_val,
            career_tier=tier_key,
            weekly_streams=aggregated_streams_by_npc.get(npc["id"], 0),
            release_this_week=bool(scheduled),
            flop_event=flop_event_this_week,
        )))
        new_catalog = int(max(0, min(700, new_legacy * 0.55 +
                                          {"emerging": 0, "mid": 10, "big": 30,
                                           "established": 60, "superstar": 120,
                                           "legend": 220}.get(tier_key, 20))))

        # Event log signals — only when meaningful thresholds are crossed.
        if new_fatigue >= 75 and fatigue_val < 75:
            await _log_event(
                db, artist_id, new_week, year,
                kind="overexposure", npc_id=npc["id"], npc_name=npc["name"],
                hype_impact=0,
                description=f"{npc['name']} enfrenta superexposição pública",
            )
            npc["overexposure_count"] = int(npc.get("overexposure_count", 0)) + 1
        if plan and plan.get("comeback") and scheduled and fatigue_val >= 50:
            await _log_event(
                db, artist_id, new_week, year,
                kind="comeback_reset", npc_id=npc["id"], npc_name=npc["name"],
                hype_impact=int(round(legacy_val / 90)),
                description=f"O comeback de {npc['name']} renova a recepção do público",
            )
        for milestone in LEGACY_MILESTONES:
            if legacy_val < milestone <= new_legacy:
                await _log_event(
                    db, artist_id, new_week, year,
                    kind="legacy_milestone", npc_id=npc["id"], npc_name=npc["name"],
                    hype_impact=0,
                    description=f"{npc['name']} alcança {milestone} pontos de legado",
                    extra={"legacy_score": int(new_legacy), "milestone": milestone},
                )
                break
        if gain <= -10 and loyalty_val >= 75:
            await _log_event(
                db, artist_id, new_week, year,
                kind="loyal_fanbase", npc_id=npc["id"], npc_name=npc["name"],
                hype_impact=int(round(gain * (loyalty_val - 65) / 90)),
                description=f"A fanbase de {npc['name']} amortece a queda do hype",
            )

        # 2f) Persist derived stats — LISTENER REALISM V1
        rel_streams = aggregated_streams_by_npc.get(npc["id"], 0)
        # Catalog strength adds a small passive stream contribution
        catalog_passive = int(new_catalog * 28)
        effective_weekly = rel_streams + catalog_passive

        # Quality hint for conversion = recent release rating proxy.
        q_hint = {"avg_quality": float(npc.get("rating", 70))}
        listener_update = streamify_world_v1.apply_listener_realism(
            npc,
            weekly_streams=effective_weekly,
            has_release_this_week=bool(scheduled),
            quality_hint=q_hint,
            hype=hype,
            replay_value=float(npc.get("replay_value", 1.0)),
            followers=int(npc.get("followers") or npc.get("fanbase") or 0),
        )

        # Smooth visible monthly_listeners between weeks (tier inertia).
        prev_visible = float(npc.get("monthly_listeners") or 0)
        protected_listener_floor = int(
            listener_update.get("protected_listener_floor")
            or listener_update.get("loyal_monthly_listeners")
            or 0
        )
        if int(listener_update.get("immutable_real_listener_base") or 0) > 0:
            # Main NPC listeners already contain slowly decaying temporary
            # audience. Preserve the exact 2.8A formula instead of applying a
            # second visible smoothing layer that would desynchronize current
            # listeners from base + earned + temporary.
            smoothed_visible = max(
                protected_listener_floor,
                int(listener_update["current_monthly_listeners"]),
            )
        else:
            smoothed_visible = streamify_world_v1.apply_top100_smoothing(
                prev_visible,
                listener_update["current_monthly_listeners"],
                tier_key,
                protected_floor=protected_listener_floor,
            )
        new_monthly = smoothed_visible
        listener_update["current_monthly_listeners"] = new_monthly
        listener_update["monthly_listeners"] = new_monthly

        prev_fans = int(npc.get("fanbase", 0))
        new_fans = prev_fans + int(rel_streams * 0.004) + int(new_catalog * 0.02)
        new_fans = max(0, min(500_000_000, new_fans))  # ~5x real-world ceiling
        rating = float(npc.get("rating", 70))
        popularity = (
            0.40 * (rating * 0.9)
            + 0.40 * hype
            + 0.10 * min(100, new_monthly / 800_000.0)
            + 0.10 * (new_loyalty / 100 * 100)  # loyalty bumps popularity
        )
        popularity = max(20, min(100, popularity))
        if hype - prev_hype >= 4:
            trend = "rising"
        elif hype - prev_hype <= -4:
            trend = "falling"
        else:
            trend = "steady"

        npc_market_update = market_engine.apply_market_performance(
            npc,
            aggregated_market_streams_by_npc.get(npc["id"], {}),
            home_market=npc.get("home_market"),
        )
        previous_heat = float(npc.get("current_heat") or npc.get("hype") or 50)
        new_current_heat = npc_agent.compute_current_heat(
            npc,
            hype=hype,
            weekly_streams=rel_streams,
            listener_momentum=listener_update.get("listener_momentum"),
            has_release=bool(scheduled),
            previous_heat=previous_heat,
        )
        new_career_state = npc_agent.interpret_career_state(
            npc,
            plan=plan,
            scheduled_release=bool(scheduled),
            weekly_streams=rel_streams,
            previous_heat=previous_heat,
            current_heat=new_current_heat,
        )

        update_doc = {
            "hype": int(round(hype)),
            "current_heat": int(new_current_heat),
            "career_state": new_career_state,
            "npc_agent_version": npc_agent.NPC_AGENT_VERSION,
            "npc_heat_model": npc_agent.NPC_HEAT_MODEL,
            "npc_career_state_model": npc_agent.NPC_CAREER_STATE_MODEL,
            "immutable_real_listener_base": listener_update.get("immutable_real_listener_base", 0),
            "earned_loyal_listeners": listener_update.get("earned_loyal_listeners", 0),
            "protected_listener_floor": protected_listener_floor,
            "monthly_listeners": new_monthly,
            "loyal_monthly_listeners": listener_update["loyal_monthly_listeners"],
            "current_monthly_listeners": new_monthly,
            "temporary_release_audience": listener_update["temporary_release_audience"],
            "listener_baseline_version": listener_update.get("listener_baseline_version"),
            "listener_baseline_policy": listener_update.get("listener_baseline_policy"),
            "listener_momentum": listener_update["listener_momentum"],
            "listener_agent_version": listener_update.get("listener_agent_version"),
            "listener_agent_decision": listener_update.get("listener_agent_decision"),
            "listener_agent_metrics": listener_update.get("listener_agent_metrics"),
            "listener_agent_warnings": listener_update.get("listener_agent_warnings", []),
            "fanbase": new_fans,
            "followers": new_fans,
            "popularity": int(popularity),
            "recent_streams": rel_streams,
            "regional_popularity": npc_market_update["regional_popularity"],
            "regional_listeners": npc_market_update["regional_listeners"],
            "regional_weekly_streams": npc_market_update["regional_weekly_streams"],
            "primary_market": npc_market_update.get("primary_market") or npc.get("home_market"),
            "market_profile_updated_week": int(new_week),
            "release_momentum": 1 if scheduled else max(0, int(npc.get("release_momentum", 0)) - 1),
            "last_release_week": new_week if scheduled else npc.get("last_release_week", 0),
            "trend": trend,
            "career_fatigue": int(round(new_fatigue)),
            "legacy_score": int(round(new_legacy)),
            "fan_loyalty": int(round(new_loyalty)),
            "catalog_strength": new_catalog,
            "overexposure_count": int(npc.get("overexposure_count", 0)),
            "last_reinvention_week": (new_week if (plan and plan.get("comeback") and scheduled)
                                       else int(npc.get("last_reinvention_week", 0))),
            "market_value": compute_market_value({**npc, "hype": hype,
                                                   "monthly_listeners": new_monthly,
                                                   "popularity": popularity,
                                                   "legacy_score": new_legacy,
                                                   "fan_loyalty": new_loyalty}),
        }
        if UpdateOne is not None:
            npc_bulk_ops.append(UpdateOne(
                {"artist_id": artist_id, "id": npc["id"]},
                {"$set": update_doc},
            ))
        else:  # pragma: no cover - motor always ships pymongo
            await db.npc_artists.update_one(
                {"artist_id": artist_id, "id": npc["id"]},
                {"$set": update_doc},
            )

    if npc_bulk_ops:
        await db.npc_artists.bulk_write(npc_bulk_ops, ordered=False)

    # 3) Industry calendar headline log
    if season:
        await _log_event(
            db, artist_id, new_week, year,
            kind="industry_season",
            description=f"Semana de indústria: {season.replace('_', ' ')}",
            hype_impact=0,
            extra={"season": season, "week_of_year": wy},
        )

    # 3.5) Periodic pruning to keep long saves healthy.
    if new_week % 4 == 0:
        await prune_old_data(db, artist_id, new_week)

    # 4) Update player hype in the same market
    player_summary = await update_player_hype(
        db, artist_id, new_week,
        weekly_streams=player_weekly_streams,
        hits=player_hits, flops=player_flops,
        chart_top10=player_chart_top10,
        season_bonus=season_bonus,
    )

    return {
        "year": year,
        "week_of_year": wy,
        "season": season,
        "npc_releases": npc_releases_this_week,
        "npc_hiatus": npc_hiatus_count,
        "comebacks": comebacks,
        "player": player_summary,
    }


# ---------------------------------------------------------------------------
# PLAYER PARTICIPATION
# ---------------------------------------------------------------------------
async def update_player_hype(
    db,
    artist_id: str,
    new_week: int,
    *,
    weekly_streams: int,
    hits: List[str],
    flops: List[str],
    chart_top10: bool,
    season_bonus: int,
) -> Dict[str, Any]:
    """Apply causal hype changes to the player.

    Player hype is *earned current attention*, not a legacy/status floor.  A
    brand-new artist with no public signal must remain at zero.  Existing hype
    decays toward zero during quiet weeks, while meaningful chart/stream/hit
    events may raise it.  This intentionally differs from NPC legacy handling.
    """
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    if not artist:
        return {}

    prev_hype = max(0.0, float(artist.get("hype", 0) or 0))
    hype = prev_hype
    reasons: List[str] = []

    has_public_signal = bool(hits or flops or chart_top10 or weekly_streams >= 1_000)
    if not has_public_signal:
        if weekly_streams <= 0:
            # Quiet weeks never create attention. Existing attention decays
            # gently but persistently all the way back to zero.
            decay = min(hype, max(1.0, hype * 0.06)) if hype > 0 else 0.0
            hype -= decay
            reasons.append("inactive_decay" if decay else "inactive_zero_hold")
        else:
            # Tiny release activity can exist without becoming public buzz.
            # It may only consume existing hype through normal decay.
            decay = min(hype, max(1.0, hype * 0.04)) if hype > 0 else 0.0
            hype -= decay
            reasons.append("low_reach_no_hype")
    else:
        if hype > 0:
            hype += _hype_decay(hype)
        if hits:
            hype += hype_delta_for_event("hit_single") + season_bonus * 0.5
            reasons.append("hit_release")
        if flops:
            hype += hype_delta_for_event("flop_release")
            reasons.append("flop_release")
        if chart_top10:
            hype += hype_delta_for_event("feature_chart_entry")
            reasons.append("chart_top10")
        if weekly_streams > 100_000:
            hype += 3
            reasons.append("major_stream_signal")
        elif weekly_streams >= 10_000:
            hype += 1
            reasons.append("meaningful_stream_signal")

    hype = max(0.0, min(100.0, hype))

    # Player popularity must also remain earned. The previous anchored rating
    # silently gave a zero-state artist a public popularity floor around 30.
    listeners = max(
        0.0,
        float(artist.get("current_monthly_listeners") or artist.get("monthly_listeners") or 0),
    )
    fame = max(0.0, float(artist.get("fame", 0) or 0))
    listener_score = min(100.0, listeners / 500_000.0)
    popularity = min(100.0, hype * 0.50 + fame * 0.35 + listener_score * 0.15)

    if hype - prev_hype >= 4:
        trend = "rising"
    elif hype - prev_hype <= -4:
        trend = "falling"
    else:
        trend = "steady"

    stored_hype = int(round(hype))
    await db.artists.update_one(
        {"id": artist_id},
        {"$set": {
            "hype": stored_hype,
            "popularity": int(round(popularity)),
            "trend": trend,
            "player_hype_model_version": "2.4D-player-hype-causality-v1",
            "player_hype_last_reason": reasons[-1] if reasons else "no_change",
            "player_hype_last_reasons": reasons,
            "player_hype_last_delta": round(hype - prev_hype, 3),
            "player_hype_last_week": int(new_week),
        }},
    )

    year, _ = year_and_week_of_year(new_week)
    if hits:
        await _log_event(
            db, artist_id, new_week, year,
            kind="player_hit", title=hits[0],
            description=f"Hit do jogador: {hits[0]}",
            hype_impact=hype_delta_for_event("hit_single"),
        )
    if flops:
        await _log_event(
            db, artist_id, new_week, year,
            kind="player_flop", title=flops[0],
            description=f"Flop do jogador: {flops[0]}",
            hype_impact=hype_delta_for_event("flop_release"),
        )

    return {
        "hype": stored_hype,
        "popularity": int(round(popularity)),
        "trend": trend,
        "previous_hype": round(prev_hype, 3),
        "delta": round(hype - prev_hype, 3),
        "reasons": reasons,
        "model": "2.4D-player-hype-causality-v1",
    }
