"""Rising Star: World Engine — Foundation (Part 1)

Generates a persistent universe of ~230 NPC artists per save:
  - Real-artist roster (timeline alternativa) used as NPCs for immersion.
  - Fictional roster filling the remaining tiers.
  - Rich attributes: rating (fixed talent), hype/trend (dynamic), popularity,
    market_value, country, region, label, debut_year, tier, personality,
    visual palette, relationship_with_player.
  - Player Identity Override: if the player's stage name matches an NPC name
    (case-insensitive), that NPC is skipped — the player does NOT inherit any
    of the real artist's career.

This module is intentionally framework-agnostic except for a single async
`seed_world(db, artist_id, player_stage_name)` entry point and pure helpers
the server can import (`global_artist_score`, `compute_market_value`,
`compatibility_score`).
"""
from __future__ import annotations

import hashlib
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import roster_loader
import streamify_world_v1
import market_engine
import title_registry_v2_3d
import npc_catalog_timeline
import listener_baseline
import artist_reality_contract
from system_agents import title_agent
from system_agents import npc_agent


WORLD_READINESS_VERSION = (
    f"2.4D|{roster_loader.ROSTER_VERSION}|{title_registry_v2_3d.TITLE_REGISTRY_VERSION}|{npc_catalog_timeline.CATALOG_TIMELINE_VERSION}|{npc_agent.NPC_BEHAVIOR_PROFILE_VERSION}|{listener_baseline.LISTENER_BASELINE_VERSION}|{artist_reality_contract.ARTIST_REALITY_CONTRACT_VERSION}|3.0D1.3-canonical-artist-reality"
)
_WORLD_REPAIR_INFLIGHT: set[str] = set()


async def _mark_world_ready(db: Any, artist_id: str) -> None:
    await db.artists.update_one(
        {"id": artist_id},
        {"$set": {
            "world_readiness_version": WORLD_READINESS_VERSION,
            "world_readiness_checked_at": now_utc_iso(),
        }},
    )


def world_needs_background_repair(artist: Optional[Dict[str, Any]]) -> bool:
    return bool(artist) and artist.get("world_readiness_version") != WORLD_READINESS_VERSION


async def repair_world_background(db: Any, artist_id: str, player_stage_name: str) -> None:
    """Run expensive roster/title healing after the HTTP response.

    The old ``/game/state`` path called ``seed_world`` synchronously on every
    page load. That function scans the 230-NPC roster and title migration state,
    making one central read endpoint stall the entire app. This guard coalesces
    repairs per save and persists a readiness marker when complete.
    """
    if artist_id in _WORLD_REPAIR_INFLIGHT:
        return
    _WORLD_REPAIR_INFLIGHT.add(artist_id)
    try:
        # Several pages may request game/state together before the first
        # background task starts. Re-check the persisted marker here so queued
        # tasks become no-ops after the first repair completes.
        current = await db.artists.find_one(
            {"id": artist_id}, {"_id": 0, "world_readiness_version": 1}
        )
        if current and current.get("world_readiness_version") == WORLD_READINESS_VERSION:
            return
        await seed_world(db, artist_id, player_stage_name)
        await _mark_world_ready(db, artist_id)
    finally:
        _WORLD_REPAIR_INFLIGHT.discard(artist_id)


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------
# Tier → ranges for fanbase / monthly listeners / rating bias
TIER_PROFILE = {
    "legend":     {"fans": (40_000_000, 120_000_000), "monthly": (45_000_000, 110_000_000), "rating": (90, 99), "hype": (55, 90), "freq": (4, 9)},
    "superstar":  {"fans": (12_000_000,  45_000_000), "monthly": (15_000_000,  50_000_000), "rating": (82, 94), "hype": (50, 92), "freq": (3, 8)},
    "established": {"fans": (7_000_000, 28_000_000), "monthly": (8_000_000, 30_000_000), "rating": (78, 91), "hype": (45, 88), "freq": (3, 8)},
    "big":        {"fans": ( 3_500_000,  15_000_000), "monthly": ( 4_000_000,  18_000_000), "rating": (74, 88), "hype": (40, 85), "freq": (3, 8)},
    "mid":        {"fans": (   600_000,   4_000_000), "monthly": (   700_000,   4_500_000), "rating": (62, 80), "hype": (30, 75), "freq": (3, 10)},
    "emerging":   {"fans": (    30_000,     800_000), "monthly": (    40_000,     900_000), "rating": (50, 72), "hype": (25, 88), "freq": (2, 8)},
}

# Visual palettes (each = primary, secondary, accent) — used for avatar/banner
# fallbacks when no real asset is available.
VISUAL_PALETTES = [
    {"name": "Neon Bloom",     "primary": "#FF0050", "secondary": "#7B3CFF", "accent": "#FFD700"},
    {"name": "Ocean Drive",    "primary": "#1DB954", "secondary": "#00E5FF", "accent": "#FFFFFF"},
    {"name": "Solar Flare",    "primary": "#FF6B35", "secondary": "#FFB400", "accent": "#FF0050"},
    {"name": "Velvet Night",   "primary": "#7B3CFF", "secondary": "#1A1226", "accent": "#E100FF"},
    {"name": "Tropic Heat",    "primary": "#FA243C", "secondary": "#FF7A3D", "accent": "#FFD700"},
    {"name": "Ice Wave",       "primary": "#3B9EFF", "secondary": "#00FFA3", "accent": "#FFFFFF"},
    {"name": "Lavender Haze",  "primary": "#B388FF", "secondary": "#FF80AB", "accent": "#FFFFFF"},
    {"name": "Crimson Royal",  "primary": "#8B0000", "secondary": "#FFD700", "accent": "#000000"},
    {"name": "Mint Drip",      "primary": "#00FFA3", "secondary": "#1DB954", "accent": "#0A0A0A"},
    {"name": "Cyber Punk",     "primary": "#FF00C8", "secondary": "#00FFFF", "accent": "#FFFF00"},
    {"name": "Desert Mirage",  "primary": "#C97B40", "secondary": "#FFD580", "accent": "#5B2E0B"},
    {"name": "Black Diamond",  "primary": "#0A0A0A", "secondary": "#1F1F1F", "accent": "#FFD700"},
    {"name": "Sakura Sunset",  "primary": "#FF8FA3", "secondary": "#FFD6E0", "accent": "#7B3CFF"},
    {"name": "Forest Spirit",  "primary": "#2D5016", "secondary": "#1DB954", "accent": "#FFD700"},
    {"name": "Magma Core",     "primary": "#FF3300", "secondary": "#FFB400", "accent": "#000000"},
    {"name": "Cosmic Drift",   "primary": "#3B0764", "secondary": "#7B3CFF", "accent": "#00E5FF"},
]

PERSONALITIES = ["humble", "arrogant", "mysterious", "playful", "edgy",
                 "philosophical", "rebel", "diva", "introvert", "showman"]

LABELS = [
    "Independent", "Roc Nation", "Republic Records", "Atlantic", "Columbia",
    "Universal Music", "Sony Music", "Def Jam", "Warner Records", "RCA",
    "Interscope", "Capitol", "Epic", "Parkwood", "OVO Sound", "TDE",
    "GOOD Music", "Cactus Jack", "Bad Boy", "Aftermath", "Shady Records",
    "Republic Latin", "Sony Latin", "WK Records", "Bichota", "Rimas",
]

COUNTRY_BY_REGION = {
    "North America": ["USA", "Canada", "Mexico"],
    "Latin America": ["Brazil", "Argentina", "Colombia", "Chile", "Peru", "Mexico", "Puerto Rico", "Dominican Republic"],
    "Europe":        ["UK", "France", "Germany", "Spain", "Italy", "Sweden", "Netherlands", "Portugal"],
    "Asia":          ["South Korea", "Japan", "Indonesia", "Philippines", "India", "Thailand"],
    "Africa":        ["Nigeria", "South Africa", "Ghana", "Kenya", "Egypt"],
    "Oceania":       ["Australia", "New Zealand"],
}

# ---------------------------------------------------------------------------
# SCORING & HELPERS (pure functions)
# ---------------------------------------------------------------------------
def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def global_artist_score(npc: Dict[str, Any]) -> float:
    """Compute the World Engine ranking score for an NPC.

    Hype/trend lets artists rise/fall week-to-week, while rating is a stable
    talent floor and monthly_listeners reflect long-term reach. World Engine
    2.5 adds Legacy / Fan Loyalty / Career Fatigue as additional anchors so
    the top of the ladder rotates over time without erasing legends.
    """
    monthly = max(0.0, float(npc.get("monthly_listeners", 0) or 0))
    fanbase = max(0.0, float(npc.get("fanbase", 0) or npc.get("followers", 0) or 0))
    recent = max(0.0, float(npc.get("recent_streams", 0) or 0))
    hype = max(0.0, float(npc.get("hype", 50) or 50))
    rating = max(0.0, float(npc.get("rating", 70) or 70))
    popularity = max(0.0, float(npc.get("popularity", 50) or 50))
    chart_power = max(0.0, float(npc.get("chart_power", 1.0) or 1.0))
    release_mom = max(0.0, float(npc.get("release_momentum", 0) or 0))
    legacy = max(0.0, float(npc.get("legacy_score", 50) or 50))
    loyalty = max(0.0, float(npc.get("fan_loyalty", 50) or 50))
    fatigue = max(0.0, float(npc.get("career_fatigue", 20) or 20))
    catalog = max(0.0, float(npc.get("catalog_strength", 0) or 0))

    score = (
        monthly * 1.0
        + recent * 1.2
        + fanbase * 0.45
        + (hype ** 1.35) * 18_000        # dynamic punch
        + chart_power * 220_000
        + release_mom * 90_000
        + popularity * 12_000
        + (rating - 60) * 35_000         # rating_bonus (anchored ~60)
        + legacy * 4_000                 # long-term anchor (max +4M)
        + (loyalty - 50) * 8_000         # loyalty bonus/penalty
        + catalog * 350                  # passive catalog streams
    )
    # Career fatigue is a moderate penalty (max -25%). Legends still rank,
    # they just stop dominating the chart for decades on end.
    fatigue_penalty = max(0.0, min(0.25, (fatigue - 30) / 280))
    score *= (1 - fatigue_penalty)
    return score


def compute_market_value(npc: Dict[str, Any]) -> int:
    """Cost-of-feat / contract value of the NPC (in $)."""
    monthly = float(npc.get("monthly_listeners", 0) or 0)
    rating  = float(npc.get("rating", 70) or 70)
    hype    = float(npc.get("hype",   50) or 50)
    pop     = float(npc.get("popularity", 50) or 50)
    rel     = npc.get("relationship_with_player", "stranger")

    base = monthly * 0.55                      # 55¢ per monthly listener
    base += (rating - 50) * 18_000             # high rating raises asking price
    base += hype * 9_000
    base += pop * 4_500
    rel_mult = {
        "enemy": 1.45, "rival": 1.25, "stranger": 1.0,
        "friendly": 0.85, "fan": 0.70, "collaborator": 0.65, "mentor": 0.55,
    }.get(rel, 1.0)
    return int(max(1_000, base * rel_mult))


def compatibility_score(player: Dict[str, Any], npc: Dict[str, Any]) -> int:
    """Feat compatibility 0-100 (higher = better fit). Used for future feats."""
    p_genre = (player or {}).get("primary_genre", "Pop")
    n_genre = npc.get("main_genre") or npc.get("genre") or "Pop"
    n_secondary = npc.get("secondary_genres") or []
    rating = float(npc.get("rating", 70))
    pers_player = (player or {}).get("personality", "humble")
    pers_npc = npc.get("personality", "humble")
    rel = npc.get("relationship_with_player", "stranger")

    score = 35.0
    if p_genre == n_genre:
        score += 30
    elif p_genre in n_secondary:
        score += 18
    elif _genres_close(p_genre, n_genre):
        score += 8

    # Personality compatibility (rough symmetric matrix)
    personality_pairs = {
        ("humble", "humble"): 8, ("humble", "showman"): 6,
        ("rebel", "rebel"): 4, ("rebel", "edgy"): 7,
        ("diva", "diva"): -3, ("diva", "showman"): 6,
        ("introvert", "introvert"): 3, ("introvert", "philosophical"): 7,
        ("playful", "playful"): 7, ("playful", "showman"): 5,
        ("arrogant", "arrogant"): -5, ("arrogant", "humble"): -3,
        ("mysterious", "mysterious"): 4, ("mysterious", "philosophical"): 6,
    }
    score += personality_pairs.get((pers_player, pers_npc), 0)
    score += personality_pairs.get((pers_npc, pers_player), 0)

    # Relationship modifier
    score += {"mentor": 18, "collaborator": 15, "friendly": 10, "fan": 6,
              "stranger": 0, "rival": -10, "enemy": -25}.get(rel, 0)

    # Rating proximity (huge gap is awkward but legends carry the project)
    score += min(15, rating * 0.15)

    return int(max(0, min(100, score)))


def _genres_close(a: str, b: str) -> bool:
    families = [
        {"Pop", "R&B", "Dance", "Electronic"},
        {"Hip-Hop", "Rap", "Trap"},
        {"Latin", "Reggaeton", "Funk"},
        {"Rock", "Alternative"},
        {"Soul", "R&B", "Funk"},
        {"Afrobeat", "R&B", "Reggaeton"},
        {"Country", "Soul"},
    ]
    return any(a in fam and b in fam for fam in families)


def hype_delta_for_event(event: str) -> int:
    """Returns the hype delta (-30..+30) for a given event kind.

    Used by future weekly simulation. Defined here so Part 2 can simply call
    update_hype(npc_id, "new_release") without reinventing the table.
    """
    table = {
        "new_release": +12,
        "hit_single": +25,
        "viral_moment": +30,
        "feature_chart_entry": +8,
        "playlist_pickup": +6,
        "award_win": +18,
        "tour_announce": +10,
        "flop_release": -14,
        "controversy_negative": -22,
        "long_hiatus": -10,
        "streams_drop": -8,
        "streams_surge": +9,
    }
    return table.get(event, 0)


# ---------------------------------------------------------------------------
# NPC FACTORY
# ---------------------------------------------------------------------------
def _stable_int(value: Any, *, salt: str = "") -> int:
    """Stable deterministic integer seed for NPC visual/gameplay choices."""
    seed = f"{salt}|{value or ''}".encode("utf-8", errors="ignore")
    return int(hashlib.sha256(seed).hexdigest()[:12], 16)


def _palette_for(name: str) -> Dict[str, Any]:
    return VISUAL_PALETTES[_stable_int(name, salt="palette") % len(VISUAL_PALETTES)]


# ---------------------------------------------------------------------------
# SEEDING
# ---------------------------------------------------------------------------
def build_world_npcs(artist_id: str, player_stage_name: str) -> List[Dict[str, Any]]:
    """Build the 230-NPC roster for a save from the master roster JSON.

    - Single source of truth: `backend/data/npc_master_roster_v2.json`.
    - No random/fictional artists are generated; `random_artist_generation_allowed` is enforced.
    - Player Identity Override: if the player's stage name matches a roster artist
      (by display_name, dev_name, or slug — case + accent insensitive), that artist
      is removed from the active NPC pool.
    """
    if roster_loader.random_artist_generation_allowed():
        # Defensive: should never happen because validate() enforces this, but the
        # invariant matters for the rest of the codebase.
        raise RuntimeError("random_artist_generation_allowed must be false")

    conflict = roster_loader.find_player_identity_conflict(player_stage_name)
    conflict_slug = conflict["slug"] if conflict else None

    npcs: List[Dict[str, Any]] = []
    for ra in roster_loader.get_artists():
        if conflict_slug and ra["slug"] == conflict_slug:
            continue  # Player Identity Override
        npcs.append(_build_npc_from_roster(artist_id, ra))
    return npcs


def _build_npc_from_roster(artist_id: str, ra: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a master-roster artist entry into the NPC document shape used
    by the rest of the engine (charts, feats, simulation).

    We keep the legacy field names alive (genre/fanbase/popularity/...) and
    add the new roster-level fields (home_market, market_reach_initial,
    avatar_external_url, ...) so frontend screens can pick them up.
    """
    tier_raw = ra.get("tier", "B")
    behavior_fields = npc_agent.profile_runtime_fields(ra)
    canonical_fields = artist_reality_contract.canonical_npc_fields(
        {**ra, **behavior_fields}
    )
    career_tier = canonical_fields["base_tier"]
    profile = TIER_PROFILE.get(career_tier, TIER_PROFILE["mid"])

    main_genre = ra.get("main_genre") or "Pop"
    secondary = list(ra.get("secondary_genres") or [])
    normalized_genres = roster_loader.normalized_genres_for_artist(ra)
    immutable_listener_base = listener_baseline.get_baseline(ra.get("id"), 0)
    monthly = immutable_listener_base or int(ra.get("monthly_listeners_base") or 0) or random.randint(*profile["monthly"])
    fans = int(monthly * random.uniform(0.85, 1.05))

    palette = _palette_for(ra.get("display_name", ra.get("slug", "")))
    popularity = int(ra.get("popularity_base") or profile["rating"][0])
    hype = int(ra.get("hype_base") or 50)
    critic = int(ra.get("critic_rating_base") or popularity)
    rating = max(50, min(99, critic))

    home_market = ra.get("home_market") or "USA"
    region = _region_for_market(home_market)

    legacy_floor = int(behavior_fields.get("legacy_floor") or 0)
    legacy_seed = int(behavior_fields.get("legacy_score_seed") or legacy_floor or 0)
    current_heat_seed = int(behavior_fields.get("current_heat_seed") or hype)
    # For new universes, the calibrated current-heat profile is the authoritative
    # opening moment. Historical stature remains separate in legacy_score.
    hype = current_heat_seed

    npc = {
        # Identity
        "id": ra["id"],
        "artist_id": artist_id,
        "slug": ra["slug"],
        "name": ra["display_name"],
        "display_name": ra["display_name"],
        "dev_name": ra.get("dev_name"),
        "is_real_artist": bool(ra.get("is_real_dev_artist")),
        "active_npc": bool(ra.get("active_npc", True)),
        # Geo
        "country": ra.get("origin_country") or home_market,
        "region": region,
        "home_market": home_market,
        "market_group": ra.get("market_group") or home_market,
        "market_reach_initial": dict(ra.get("market_reach_initial") or {}),
        "regional_popularity": market_engine.clean_market_map(ra.get("market_reach_initial") or {}),
        "regional_listeners": market_engine.estimate_regional_listeners(
            {}, market_engine.distribute_streams(int(monthly * 2.8), market_engine.clean_market_map(ra.get("market_reach_initial") or {}))
        ),
        "primary_market": home_market,
        # Genre
        "main_genre": main_genre,
        "genre": main_genre,
        "secondary_genres": secondary,
        "normalized_genres": normalized_genres,
        "playlist_genre_tokens": normalized_genres,
        # Career / tier
        "tier": tier_raw,
        "raw_roster_tier": tier_raw,
        "tier_rank": int(ra.get("tier_rank") or 0),
        **canonical_fields,
        "label": ra.get("label") or "Independent",
        "debut_year": int(ra.get("debut_year") or random.randint(2005, 2024)),
        "personality": ra.get("personality") or behavior_fields.get("personality_profile") or random.choice(PERSONALITIES),
        # Visual
        "visual_style": ra.get("visual_style"),
        "visual_palette_id": ra.get("visual_palette_id"),
        "visual_palette": palette,
        "cover_color": palette["primary"],
        "avatar_url": ra.get("avatar_external_url"),
        "avatar_asset": ra.get("avatar_asset"),
        "avatar_external_url": ra.get("avatar_external_url"),
        "banner_url": ra.get("banner_external_url"),
        "banner_asset": ra.get("banner_asset"),
        "banner_external_url": ra.get("banner_external_url"),
        "bio_image_external_url": ra.get("bio_image_external_url"),
        "default_cover_asset": ra.get("default_cover_asset"),
        "asset_folder": ra.get("asset_folder"),
        "image_mode": ra.get("image_mode") or "local_asset_or_external_dev",
        # Stats
        "rating": int(rating),
        "hype": int(hype),
        "popularity": int(popularity),
        "fanbase": int(fans),
        "followers": int(fans),
        "immutable_real_listener_base": int(immutable_listener_base),
        "earned_loyal_listeners": 0,
        "loyal_monthly_listeners": int(monthly),
        "temporary_release_audience": 0,
        "current_monthly_listeners": int(monthly),
        "monthly_listeners": int(monthly),
        "protected_listener_floor": int(monthly),
        "listener_baseline_version": listener_baseline.LISTENER_BASELINE_VERSION,
        "listener_baseline_snapshot_date": listener_baseline.LISTENER_BASELINE_SNAPSHOT_DATE,
        "listener_baseline_policy": listener_baseline.LISTENER_BASELINE_POLICY,
        "total_streams": int(monthly * random.uniform(10, 35)),
        "recent_streams": 0,
        "release_momentum": 0,
        "chart_power": round(0.6 + (popularity / 100.0) * 1.6, 2),
        "global_rank": None,
        "market_value": 0,
        # Balance metrics
        "legacy_score": max(legacy_floor, legacy_seed),
        "current_heat": int(max(0, min(100, current_heat_seed))),
        "fan_loyalty": int(ra.get("fan_loyalty_base") or initial_fan_loyalty({"career_tier": career_tier, "main_genre": main_genre})),
        "career_fatigue": int(ra.get("career_fatigue_base") or initial_career_fatigue({"career_tier": career_tier})),
        "catalog_strength": initial_catalog_strength({"career_tier": career_tier, "legacy_score": legacy_seed or 50}),
        "social_buzz": int(ra.get("social_buzz_base") or 50),
        "feature_fee_base": int(ra.get("feature_fee_base") or 0),
        "overexposure_count": 0,
        "last_reinvention_week": 0,
        # Behavior
        "release_frequency": int(ra.get("release_frequency_weeks") or random.randint(*profile["freq"])),
        "release_behavior": behavior_fields.get("release_behavior") or ra.get("release_behavior") or "album_focused",
        "collab_openness": ra.get("collab_openness") or "medium",
        "global_reach_estimate": int(ra.get("global_reach_estimate") or 0),
        # Relationship & social
        "relationship_with_player": "stranger",
        "last_release_week": 0,
        # Roster version marker for safe migrations
        "roster_version": roster_loader.ROSTER_VERSION,
        **behavior_fields,
        "created_at": now_utc_iso(),
    }
    npc["market_value"] = compute_market_value(npc)
    return npc


_MARKET_TO_REGION = {
    "USA": "North America",
    "Canada": "North America",
    "UK": "Europe",
    "Europe": "Europe",
    "Brazil": "Latin America",
    "Latin America": "Latin America",
    "Africa": "Africa",
    "Asia": "Asia",
    "Japan": "Asia",
    "South Korea": "Asia",
    "Oceania": "Oceania",
}


def _region_for_market(market: str) -> str:
    return _MARKET_TO_REGION.get(market, "North America")


async def _migrate_pre_24c_opening_timeline(db: Any, artist_id: str) -> Dict[str, Any]:
    """Heal 2.4B saves whose full seed catalog appeared as week-zero news.

    The migration is intentionally conservative: it keeps at most one major
    project and one single per NPC, redistributes those rows across a current
    opening cycle, and replaces the removed fake history with aggregate career
    metadata. Real runtime releases (positive weeks) are never deleted.
    """
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    releases = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).to_list(1800)
    by_npc: Dict[str, List[Dict[str, Any]]] = {}
    for release in releases:
        by_npc.setdefault(str(release.get("npc_id") or ""), []).append(release)

    deleted = 0
    updated = 0
    history_updated = 0
    for npc in npcs:
        npc_id = str(npc.get("id") or "")
        history = npc_catalog_timeline.build_legacy_history(npc)
        await db.npc_artists.update_one(
            {"artist_id": artist_id, "id": npc_id},
            {"$set": {
                "career_history": history,
                "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
                "historical_catalog_materialized": False,
                "legacy_catalog_strength": history["catalog_strength"],
            }},
        )
        history_updated += 1
        rows = by_npc.get(npc_id) or []
        if not rows or any(r.get("catalog_timeline_version") == npc_catalog_timeline.CATALOG_TIMELINE_VERSION for r in rows):
            continue
        legacy_seed = [
            r for r in rows
            if int(r.get("release_week") or 0) == 0
            and bool(r.get("title_generated"))
            and not r.get("release_origin")
        ]
        if len(legacy_seed) <= 2:
            candidates = legacy_seed
        else:
            majors = sorted(
                [r for r in legacy_seed if str(r.get("release_type") or "").lower() in {"album", "ep"}],
                key=lambda r: int(r.get("weekly_streams") or 0),
                reverse=True,
            )
            singles = sorted(
                [r for r in legacy_seed if str(r.get("release_type") or "").lower() == "single"],
                key=lambda r: int(r.get("weekly_streams") or 0),
                reverse=True,
            )
            candidates = (majors[:1] + singles[:1]) or sorted(
                legacy_seed, key=lambda r: int(r.get("weekly_streams") or 0), reverse=True
            )[:1]
        keep_ids = {str(r.get("id")) for r in candidates}
        remove_ids = [str(r.get("id")) for r in legacy_seed if str(r.get("id")) not in keep_ids]
        if remove_ids:
            result = await db.npc_releases.delete_many({"artist_id": artist_id, "id": {"$in": remove_ids}})
            deleted += int(getattr(result, "deleted_count", len(remove_ids)) or 0)

        specs = npc_catalog_timeline.opening_release_specs(npc, current_week=1)
        era_id = specs[0]["era_id"] if specs else hashlib.sha256(f"2.4D|{npc_id}".encode()).hexdigest()[:20]
        major_id = next((str(r.get("id")) for r in candidates if str(r.get("release_type") or "").lower() in {"album", "ep"}), None)
        for idx, row in enumerate(candidates):
            rtype = str(row.get("release_type") or "single").lower()
            matching = next((sp for sp in specs if str(sp.get("release_type")) == rtype), None)
            spec = matching or (specs[min(idx, len(specs) - 1)] if specs else {
                "release_week": 1 - idx * 4,
                "release_age_weeks": idx * 4,
                "timeline_status": "active_cycle",
                "era_role": "lead_project" if rtype in {"album", "ep"} else "lead_single",
            })
            release_week = int(spec.get("release_week") or 0)
            await db.npc_releases.update_one(
                {"artist_id": artist_id, "id": row.get("id")},
                {"$set": {
                    "release_week": release_week,
                    "release_year": npc_catalog_timeline.playable_year_for_week(release_week),
                    "release_age_weeks_at_start": int(spec.get("release_age_weeks") or 0),
                    "era_id": era_id,
                    "era_role": spec.get("era_role"),
                    "parent_project_id": major_id if (rtype == "single" and major_id) else None,
                    "timeline_status": spec.get("timeline_status") or "active_cycle",
                    "release_origin": "pre_game_opening_cycle_migrated",
                    "catalog_role": "current",
                    "is_current_release": True,
                    "historical_catalog_materialized": False,
                    "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
                    "npc_album_cap_per_year": npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR,
                }},
            )
            updated += 1

    return {
        "version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
        "deleted_fake_history": deleted,
        "updated_opening_releases": updated,
        "career_histories": history_updated,
    }


async def _reconcile_current_major_projects(db: Any, artist_id: str) -> Dict[str, Any]:
    """Guarantee one current album/EP era per NPC.

    Older saves may already contain multiple rows marked ``is_current_release``
    because the annual engine used to start a new era without closing the old
    one. Keep the newest major project and archive every superseded era plus
    its linked singles. This is idempotent and never deletes releases.
    """
    rows = await db.npc_releases.find(
        {
            "artist_id": artist_id,
            "release_type": {"$in": ["album", "ep", "Album", "EP"]},
            "is_current_release": True,
        },
        {"_id": 0, "id": 1, "npc_id": 1, "era_id": 1, "release_week": 1},
    ).sort("release_week", -1).to_list(1000)

    by_npc: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        by_npc.setdefault(str(row.get("npc_id") or ""), []).append(row)

    archived_releases = 0
    repaired_npcs = 0
    for npc_id, major_rows in by_npc.items():
        if not npc_id or len(major_rows) <= 1:
            continue
        ordered = sorted(
            major_rows,
            key=lambda row: (int(row.get("release_week") or 0), str(row.get("id") or "")),
            reverse=True,
        )
        keep = ordered[0]
        superseded = ordered[1:]
        old_ids = [str(row.get("id")) for row in superseded if row.get("id")]
        old_eras = [str(row.get("era_id")) for row in superseded if row.get("era_id")]
        conditions: List[Dict[str, Any]] = []
        if old_ids:
            conditions.append({"id": {"$in": old_ids}})
        if old_eras:
            conditions.append({"era_id": {"$in": old_eras}})
        if not conditions:
            continue
        result = await db.npc_releases.update_many(
            {"artist_id": artist_id, "npc_id": npc_id, "$or": conditions},
            {"$set": {
                "is_current_release": False,
                "timeline_status": "catalog",
                "catalog_role": "catalog",
                "era_ended_week": max(0, int(keep.get("release_week") or 0) - 1),
                "replaced_by_era_id": keep.get("era_id"),
                "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
            }},
        )
        archived_releases += int(getattr(result, "modified_count", 0) or 0)
        repaired_npcs += 1
        await db.npc_artists.update_one(
            {"artist_id": artist_id, "id": npc_id},
            {"$set": {
                "active_era_id": keep.get("era_id"),
                "last_major_release_week": int(keep.get("release_week") or 0),
                "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
            }},
        )

    return {
        "version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
        "repaired_npcs": repaired_npcs,
        "archived_releases": archived_releases,
    }


async def seed_world(db, artist_id: str, player_stage_name: str) -> Dict[str, Any]:
    """Persist the 230 NPC roster, aggregate career history and opening cycles.

    Historical careers remain lightweight metadata; only the active opening
    cycle is materialized. Migration-aware AND backfill-aware:
      - If the save has zero NPCs → full seed.
      - If the save has only v1 NPCs (no v2 marker) → wipe NPCs only and reseed.
      - If the save has v2 NPCs but is missing some artists from the master
        roster (corrupt/partial save) → backfill ONLY the missing artists by
        slug. Existing NPCs (and their releases/plans) keep all their progress.

    Player data (artist, releases, songs, finance, messages, Space posts) is
    NEVER touched here.
    """
    existing_count = await db.npc_artists.count_documents({"artist_id": artist_id})
    if existing_count > 0:
        v2_marker = await db.npc_artists.count_documents(
            {"artist_id": artist_id, "roster_version": roster_loader.ROSTER_VERSION}
        )
        if v2_marker < 50:
            # Old-format NPCs detected — wipe NPC-only data and reseed.
            await db.npc_artists.delete_many({"artist_id": artist_id})
            await db.npc_releases.delete_many({"artist_id": artist_id})
            await db.npc_annual_plans.delete_many({"artist_id": artist_id})
            migrated = True
        else:
            # v2 NPCs — backfill any missing artists from master roster.
            conflict = roster_loader.find_player_identity_conflict(player_stage_name)
            conflict_slug = conflict["slug"] if conflict else None
            existing_slugs = set()
            async for doc in db.npc_artists.find(
                {"artist_id": artist_id}, {"_id": 0, "slug": 1}
            ):
                if doc.get("slug"):
                    existing_slugs.add(doc["slug"])
            missing_artists = [
                ra for ra in roster_loader.get_artists()
                if ra["slug"] not in existing_slugs
                and (not conflict_slug or ra["slug"] != conflict_slug)
            ]
            if missing_artists:
                backfilled = [_build_npc_from_roster(artist_id, ra) for ra in missing_artists]
                await db.npc_artists.insert_many([n.copy() for n in backfilled])

            # Visual backfill — fill in stale NPC docs whose visual URLs are
            # missing/empty (e.g. roster JSON updated after the save was seeded).
            # Never overwrites non-empty values.
            visual_updated = 0
            for ra in roster_loader.get_artists():
                if conflict_slug and ra["slug"] == conflict_slug:
                    continue
                for vfield in (
                    "avatar_external_url", "banner_external_url",
                    "bio_image_external_url", "avatar_asset", "banner_asset",
                    "default_cover_asset",
                ):
                    val = ra.get(vfield)
                    if not val:
                        continue
                    res = await db.npc_artists.update_one(
                        {
                            "artist_id": artist_id,
                            "slug": ra["slug"],
                            "$or": [{vfield: {"$exists": False}}, {vfield: None}, {vfield: ""}],
                        },
                        {"$set": {vfield: val}},
                    )
                    if res.modified_count:
                        visual_updated += res.modified_count
            behavior_backfilled = 0
            for ra in roster_loader.get_artists():
                if conflict_slug and ra["slug"] == conflict_slug:
                    continue
                fields = npc_agent.profile_runtime_fields(ra)
                legacy_floor = int(fields.get("legacy_floor") or 0)
                update_fields = dict(fields)
                update_fields.pop("legacy_score", None)
                update_fields.pop("current_heat", None)
                res = await db.npc_artists.update_one(
                    {"artist_id": artist_id, "slug": ra["slug"]},
                    {
                        "$set": update_fields,
                        "$max": {"legacy_score": legacy_floor},
                    },
                )
                behavior_backfilled += int(res.modified_count or 0)
                # Seed calibrated legacy only when an old/partial NPC document
                # never had a historical score. Existing earned history is not
                # lowered during migration.
                await db.npc_artists.update_one(
                    {
                        "artist_id": artist_id,
                        "slug": ra["slug"],
                        "$or": [
                            {"legacy_score": {"$exists": False}},
                            {"legacy_score": None},
                        ],
                    },
                    {"$set": {"legacy_score": int(fields.get("legacy_score_seed") or legacy_floor)}},
                )
                # Current heat is a new 2.8 field. Seed it only when absent so
                # progressed saves never lose their runtime heat history.
                await db.npc_artists.update_one(
                    {
                        "artist_id": artist_id,
                        "slug": ra["slug"],
                        "$or": [
                            {"current_heat": {"$exists": False}},
                            {"current_heat": None},
                        ],
                    },
                    {"$set": {"current_heat": int(fields.get("current_heat_seed") or ra.get("hype_base") or 50)}},
                )
                # 2.8A static listener-baseline migration. The snapshot is
                # project data, never fetched while opening or creating a save.
                baseline = listener_baseline.get_baseline(ra.get("id"), 0)
                existing_listener = await db.npc_artists.find_one(
                    {"artist_id": artist_id, "slug": ra["slug"]},
                    {
                        "_id": 0,
                        "loyal_monthly_listeners": 1,
                        "earned_loyal_listeners": 1,
                        "temporary_release_audience": 1,
                    },
                ) or {}
                explicit_earned = existing_listener.get("earned_loyal_listeners")
                if explicit_earned is None:
                    explicit_earned = max(
                        0,
                        int(existing_listener.get("loyal_monthly_listeners") or 0) - int(baseline),
                    )
                earned = max(0, int(explicit_earned or 0))
                temporary = max(0, int(existing_listener.get("temporary_release_audience") or 0))
                protected = int(baseline) + earned
                visible = protected + temporary
                await db.npc_artists.update_one(
                    {"artist_id": artist_id, "slug": ra["slug"]},
                    {"$set": {
                        "immutable_real_listener_base": int(baseline),
                        "earned_loyal_listeners": earned,
                        "loyal_monthly_listeners": protected,
                        "temporary_release_audience": temporary,
                        "protected_listener_floor": protected,
                        "current_monthly_listeners": visible,
                        "monthly_listeners": visible,
                        "listener_baseline_version": listener_baseline.LISTENER_BASELINE_VERSION,
                        "listener_baseline_snapshot_date": listener_baseline.LISTENER_BASELINE_SNAPSHOT_DATE,
                        "listener_baseline_policy": listener_baseline.LISTENER_BASELINE_POLICY,
                    }},
                )

            timeline_migration = await _migrate_pre_24c_opening_timeline(db, artist_id)
            cadence_repair = await _reconcile_current_major_projects(db, artist_id)
            title_migration = await title_registry_v2_3d.migrate_npc_release_titles(
                db, artist_id
            )
            await _mark_world_ready(db, artist_id)
            return {
                "npcs": existing_count + len(missing_artists),
                "backfilled": len(missing_artists),
                "visual_backfilled": visual_updated,
                "npc_behavior_backfilled": behavior_backfilled,
                "skipped": (
                    len(missing_artists) == 0
                    and visual_updated == 0
                    and behavior_backfilled == 0
                    and int(title_migration.get("migrated") or 0) == 0
                    and int(cadence_repair.get("repaired_npcs") or 0) == 0
                ),
                "migrated": False,
                "title_migration": title_migration,
                "timeline_migration": timeline_migration,
                "cadence_repair": cadence_repair,
                "world_readiness_version": WORLD_READINESS_VERSION,
            }
    else:
        migrated = False

    npcs = build_world_npcs(artist_id, player_stage_name)

    # Sprint 2.4D: give every NPC a compact, aggregate-only pre-career
    # history. Historical albums are deliberately NOT materialized, preserving
    # titles/covers/tracklists for the years the player will actually play.
    opening_specs_by_npc: Dict[str, List[Dict[str, Any]]] = {}
    for npc in npcs:
        history = npc_catalog_timeline.build_legacy_history(npc)
        npc["career_history"] = history
        npc["catalog_timeline_version"] = npc_catalog_timeline.CATALOG_TIMELINE_VERSION
        npc["historical_catalog_materialized"] = False
        npc["legacy_catalog_strength"] = history["catalog_strength"]
        npc["catalog_strength"] = max(
            float(npc.get("catalog_strength") or 0),
            float(history["catalog_strength"]),
        )
        specs = npc_catalog_timeline.opening_release_specs(npc, current_week=1)
        opening_specs_by_npc[str(npc["id"])] = specs
        npc["last_release_week"] = max((int(row["release_week"]) for row in specs), default=0)
        npc["active_era_id"] = specs[0]["era_id"] if specs else None
        npc["opening_cycle_release_count"] = len(specs)

    await db.npc_artists.insert_many([n.copy() for n in npcs])

    # Materialize only the CURRENT opening cycle. The old seed created 1-4
    # full releases per NPC and accidentally presented all 740 as week-zero
    # launches. 2.4D keeps one lead release per NPC and, when plausible, one
    # supporting single tied to the same era.
    seed_releases: List[Dict[str, Any]] = []
    seed_title_reservations: List[str] = []
    recent_cover_ids_by_npc: Dict[str, List[str]] = {}
    for npc in npcs:
        specs = opening_specs_by_npc.get(str(npc["id"])) or []
        anchor_project_id: Optional[str] = None
        for release_index, spec in enumerate(specs):
            rtype = str(spec.get("release_type") or "single")
            title_decision = title_agent.choose_title(
                release_type=rtype,
                title_kind="release" if rtype in {"album", "ep"} else "song",
                recent_titles=seed_title_reservations,
                artist=npc,
                release_context={
                    "allow_version_title": False,
                    "seed_release": True,
                    "opening_cycle": True,
                    "era_role": spec.get("era_role"),
                },
                current_week=int(spec.get("release_week") or 0),
                deterministic_seed=(
                    f"2.4D-opening|{artist_id}|{npc.get('id')}|"
                    f"{release_index}|{rtype}|{spec.get('era_id')}"
                ),
            )
            title_payload = title_decision.get("payload") or {}
            title = str(title_payload.get("title") or "Untitled")
            seed_title_reservations.append(title)

            stable_rng = random.Random(int(hashlib.sha256(
                f"2.4D-streams|{artist_id}|{npc.get('id')}|{release_index}".encode("utf-8")
            ).hexdigest()[:16], 16))
            base_weekly = int(
                npc["fanbase"] * npc["chart_power"] * stable_rng.uniform(0.018, 0.105)
            )
            age = int(spec.get("release_age_weeks") or 0)
            age_mult = max(0.38, 1.0 - age * 0.026)
            weekly = max(1_000, int(base_weekly * age_mult))
            rel_id = str(uuid.uuid4())
            if release_index == 0 and rtype in {"album", "ep"}:
                anchor_project_id = rel_id

            cover_asset_fields = streamify_world_v1.ensure_npc_cover_asset_fields(
                {"id": rel_id, "title": title, "npc_id": npc["id"]},
                artist_id=npc["id"],
                recent_asset_ids=recent_cover_ids_by_npc.get(npc["id"], []),
            )
            if cover_asset_fields.get("cover_asset_id"):
                recent_cover_ids_by_npc.setdefault(npc["id"], []).append(cover_asset_fields["cover_asset_id"])
                recent_cover_ids_by_npc[npc["id"]] = recent_cover_ids_by_npc[npc["id"]][-5:]

            total_streams = weekly * max(3, min(60, 4 + age * 2 + stable_rng.randint(0, 8)))
            try:
                import npc_tracklist_v1
                seed_tracks = npc_tracklist_v1.build_tracklist(
                    release_id=rel_id,
                    release_type=rtype,
                    release_title=title,
                    genre=npc.get("main_genre") or "global",
                    total_streams=total_streams,
                )
            except Exception:
                seed_tracks = []

            release_week = int(spec.get("release_week") or 0)
            row = {
                "id": rel_id,
                "artist_id": artist_id,
                "npc_id": npc["id"],
                "npc_name": npc["name"],
                "npc_slug": npc.get("slug"),
                "title": title,
                "title_family": title_payload.get("title_family") or title_agent.title_family_key(title),
                "title_agent_version": title_agent.TITLE_AGENT_VERSION,
                "title_bank_version": title_payload.get("bank_version"),
                "title_system_version": title_agent.TITLE_SYSTEM_VERSION,
                "title_generated": True,
                "release_type": rtype,
                "genre": npc.get("main_genre", "Pop"),
                "weekly_streams": weekly,
                "total_streams": total_streams,
                "release_week": release_week,
                "release_year": npc_catalog_timeline.playable_year_for_week(release_week),
                "release_age_weeks_at_start": age,
                "era_id": spec.get("era_id"),
                "era_role": spec.get("era_role"),
                "parent_project_id": (anchor_project_id if release_index > 0 else None),
                "timeline_status": spec.get("timeline_status"),
                "release_origin": spec.get("release_origin"),
                "catalog_role": spec.get("catalog_role"),
                "is_current_release": True,
                "historical_catalog_materialized": False,
                "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
                "npc_album_cap_per_year": npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR,
                "opening_cycle_order": spec.get("opening_cycle_order"),
                "cover_b64": None,
                "cover_color": npc.get("cover_color") or "#7B3CFF",
                "tracks": seed_tracks,
                **cover_asset_fields,
                "default_cover_asset": npc.get("default_cover_asset"),
                "created_at": now_utc_iso(),
            }
            seed_releases.append(row)

    if seed_releases:
        await db.npc_releases.insert_many([r.copy() for r in seed_releases])

    await _mark_world_ready(db, artist_id)
    return {
        "npcs": len(npcs),
        "releases": len(seed_releases),
        "skipped": False,
        "migrated": migrated,
        "roster_version": roster_loader.ROSTER_VERSION,
        "world_readiness_version": WORLD_READINESS_VERSION,
    }


# ---------------------------------------------------------------------------
# RUNTIME HELPERS
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# WORLD ENGINE 2.5 — Balance metrics initial values
# ---------------------------------------------------------------------------
def initial_legacy_score(npc: Dict[str, Any]) -> int:
    """Initial legacy_score for a brand-new NPC (or freshly enriched legacy NPC).

    Legacy is mostly career-tier driven, with a small boost per active year
    since debut. Cap 0..1000.
    """
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    base = {"emerging": 10, "mid": 70, "big": 220, "established": 280,
            "superstar": 440, "legend": 720}.get(tier, 60)
    debut = int(npc.get("debut_year") or 2020)
    years_active = max(0, 2026 - debut)
    base += years_active * 4
    return max(0, min(1000, base + random.randint(-15, 15)))


def initial_fan_loyalty(npc: Dict[str, Any]) -> int:
    """Initial fan_loyalty 20..95.

    Driven by career tier, with genre and personality nudges.
    """
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    base = {"emerging": 42, "mid": 52, "big": 60, "established": 64,
            "superstar": 72, "legend": 82}.get(tier, 52)
    genre = (npc.get("main_genre") or npc.get("genre") or "Pop")
    if genre == "K-Pop":
        base += 12  # stan culture
    elif genre in ("Country", "Indie", "Alternative"):
        base += 6
    elif genre == "Pop":
        base += 4
    elif genre in ("Hip-Hop", "Rap", "Trap"):
        base += 3
    elif genre in ("Latin", "Reggaeton"):
        base += 2
    pers = (npc.get("personality") or "").lower()
    if pers in ("philosophical", "humble", "introvert"):
        base += 4
    if pers in ("arrogant", "diva"):
        base -= 3
    return max(25, min(95, base + random.randint(-4, 4)))


def initial_career_fatigue(npc: Dict[str, Any]) -> int:
    """Initial career_fatigue 0..70. Legends carry some accumulated fatigue."""
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    base = {"emerging": 5, "mid": 12, "big": 20, "established": 25,
            "superstar": 32, "legend": 42}.get(tier, 15)
    return max(0, min(70, base + random.randint(-5, 5)))


def initial_catalog_strength(npc: Dict[str, Any]) -> int:
    """Initial catalog_strength 0..600 derived from legacy + tier."""
    legacy = float(npc.get("legacy_score", 50))
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    bonus = {"emerging": 0, "mid": 10, "big": 30, "established": 60,
             "superstar": 120, "legend": 220}.get(tier, 20)
    return int(max(0, min(600, legacy * 0.55 + bonus)))


def enrich_legacy_npc(npc: Dict[str, Any]) -> Dict[str, Any]:
    """Back-fill new World Engine fields on NPCs created by older versions
    so the rest of the system can rely on a consistent shape without a
    DB migration step.
    """
    # If this NPC id maps to a roster artist, prefer roster-driven fields
    # (image urls, default_cover_asset, home_market, market_reach_initial...)
    roster_ra = roster_loader.get_artist_by_id(npc.get("id") or "")
    if not roster_ra and npc.get("slug"):
        roster_ra = roster_loader.get_artist_by_slug(npc["slug"])
    if roster_ra:
        npc.setdefault("slug", roster_ra.get("slug"))
        npc.setdefault("display_name", roster_ra.get("display_name") or npc.get("name"))
        npc.setdefault("tier", roster_ra.get("tier"))
        npc.setdefault("tier_rank", roster_ra.get("tier_rank"))
        npc.setdefault("raw_roster_tier", roster_ra.get("tier"))
        npc["normalized_genres"] = roster_loader.normalized_genres_for_artist(roster_ra)
        npc["playlist_genre_tokens"] = npc["normalized_genres"]
        npc.setdefault("home_market", roster_ra.get("home_market"))
        npc.setdefault("market_group", roster_ra.get("market_group"))
        npc.setdefault("market_reach_initial", dict(roster_ra.get("market_reach_initial") or {}))
        # Visual fields: OVERWRITE if missing OR empty (None/""), so stale NPC
        # docs from saves created before the roster update receive the new
        # URLs. We never overwrite a non-empty user/player-set value.
        for vfield in (
            "avatar_external_url", "banner_external_url", "bio_image_external_url",
            "avatar_asset", "banner_asset", "default_cover_asset",
            "visual_style", "visual_palette_id", "image_mode",
        ):
            roster_val = roster_ra.get(vfield)
            if roster_val and not npc.get(vfield):
                npc[vfield] = roster_val
        npc.setdefault("roster_version", roster_loader.ROSTER_VERSION)

    behavior_fields = npc_agent.profile_runtime_fields(roster_ra or npc)
    npc.update(behavior_fields)

    if "rating" not in npc or npc.get("rating") is None:
        npc["rating"] = max(50, min(95, int(npc.get("popularity", 70) * 0.85 + 25)))
    npc.setdefault("hype", random.randint(35, 75))
    npc.setdefault("main_genre", npc.get("genre") or "Pop")
    npc.setdefault("secondary_genres", [])
    npc.setdefault("country", random.choice(COUNTRY_BY_REGION.get(npc.get("region", "North America"), ["USA"])))
    npc.update(artist_reality_contract.canonical_npc_fields(npc))
    npc.setdefault("label", random.choice(LABELS))
    npc.setdefault("debut_year", random.randint(2008, 2023))
    npc.setdefault("relationship_with_player", "stranger")
    npc.setdefault("followers", npc.get("fanbase", 0))
    npc.setdefault("total_streams", int(npc.get("monthly_listeners", 0) * random.uniform(8, 30)))
    npc.setdefault("recent_streams", 0)
    npc.setdefault("release_momentum", 0)
    npc.setdefault("visual_palette", _palette_for(npc.get("name", "Artist")))
    # ---- World Engine 2.5: industry balance metrics ----
    if "legacy_score" not in npc or npc.get("legacy_score") is None:
        npc["legacy_score"] = initial_legacy_score(npc)
    if "fan_loyalty" not in npc or npc.get("fan_loyalty") is None:
        npc["fan_loyalty"] = initial_fan_loyalty(npc)
    if "career_fatigue" not in npc or npc.get("career_fatigue") is None:
        npc["career_fatigue"] = initial_career_fatigue(npc)
    if "catalog_strength" not in npc or npc.get("catalog_strength") is None:
        npc["catalog_strength"] = initial_catalog_strength(npc)
    npc.setdefault("overexposure_count", 0)
    npc.setdefault("last_reinvention_week", 0)
    if not npc.get("market_value"):
        npc["market_value"] = compute_market_value(npc)
    return npc


def _infer_tier(npc: Dict[str, Any]) -> str:
    """Compatibility shim: tier identity never follows a listener fluctuation."""
    return artist_reality_contract.canonical_base_tier(npc)
