"""Rising Star — NPC Master Roster runtime loader.

Loads and validates `backend/data/npc_master_roster_v2.json` as the single
source of truth for the 230-artist NPC world.

Public API:
    - ROSTER_VERSION:        current roster version string
    - load_roster():         returns the parsed + validated roster dict (cached)
    - get_artists():         returns the list of 230 artist dicts
    - get_artist_by_slug(slug)
    - get_artist_by_id(npc_id)
    - find_player_identity_conflict(stage_name) -> roster artist or None
    - REQUIRED_ARTIST_FIELDS: tuple of mandatory keys per artist

Validation guarantees (raises RosterValidationError otherwise):
    - source_of_truth == True
    - random_artist_generation_allowed == False
    - total_artists == 230
    - len(artists) == 230
    - unique `id` and `slug` across all artists
    - required fields are present on every artist
    - every artist has at least one avatar source (external url or asset)
"""
from __future__ import annotations

import json
import logging
import threading
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

import npc_world_consistency

logger = logging.getLogger(__name__)

ROSTER_PATH = Path(__file__).parent / "data" / "npc_master_roster_v2.json"
ROSTER_VERSION = "npc_master_roster_v2"

REQUIRED_ARTIST_FIELDS = (
    "id",
    "slug",
    "display_name",
    "tier",
    "tier_rank",
    "home_market",
    "main_genre",
    "market_reach_initial",
    "popularity_base",
    "hype_base",
    "critic_rating_base",
    "monthly_listeners_base",
)

# Canonical release-behavior keys (mirror world_engine_sim.RELEASE_BEHAVIORS).
CANONICAL_RELEASE_BEHAVIORS = (
    "album_focused",
    "single_machine",
    "viral_artist",
    "legacy_act",
    "indie_slow_burn",
    "rapper_mixtape_mode",
    "kpop_campaign",
    "latin_single_cycle",
    "comeback_artist",
    "experimental_artist",
)

# Legacy/descriptive labels that may show up in older roster snapshots or
# in saved NPC docs from previous builds. We normalize them to the canonical
# simulator keys so generate_annual_plan / RELEASE_BEHAVIORS lookups never KeyError.
LEGACY_RELEASE_BEHAVIOR_MAP = {
    "mainstream_pop_cycle":                  "album_focused",
    "single_heavy_fast_cycle":                "single_machine",
    "viral_streaming_and_regional_expansion": "viral_artist",
    "catalog_and_touring_driven":             "legacy_act",
    "high_frequency_global_fandom":           "kpop_campaign",
    "album_quality_and_fan_loyalty":          "album_focused",
    "single_and_collab_driven":               "single_machine",
    "album_touring_and_catalog":              "album_focused",
}


def normalize_release_behavior(value: Optional[str]) -> Optional[str]:
    """Coerce any release_behavior value to a canonical simulator key.

    - canonical key  → returned as-is
    - known legacy   → mapped via LEGACY_RELEASE_BEHAVIOR_MAP
    - unknown string → logs a warning and returns "album_focused"
    - None / empty   → returned as None (callers can then call
      `assign_release_behavior(npc)` from world_engine_sim).
    """
    if not value:
        return None
    if value in CANONICAL_RELEASE_BEHAVIORS:
        return value
    mapped = LEGACY_RELEASE_BEHAVIOR_MAP.get(value)
    if mapped:
        return mapped
    logger.warning("Unknown release_behavior %r — falling back to 'album_focused'", value)
    return "album_focused"

# Tier → world_engine career_tier mapping. Keep this as a compatibility alias
# for older imports, but the source of truth lives in npc_world_consistency.
# Sprint 1.4 adds the roster's BBB+++/BBB++/BBB+ tiers so they no longer
# collapse into a generic "mid" bucket.
TIER_TO_CAREER_TIER = npc_world_consistency.TIER_TO_CAREER_TIER


class RosterValidationError(RuntimeError):
    """Raised when the master roster fails any sanity check."""


_lock = threading.Lock()
_cache: Optional[Dict[str, Any]] = None


def _normalize(name: str) -> str:
    """Lowercase, strip accents and whitespace — used for Player Identity Override."""
    if not name:
        return ""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return s.strip().lower()


def _validate(data: Dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise RosterValidationError("Roster root must be a JSON object")

    if data.get("source_of_truth") is not True:
        raise RosterValidationError("source_of_truth must be true")
    if data.get("random_artist_generation_allowed") is not False:
        raise RosterValidationError("random_artist_generation_allowed must be false")

    artists = data.get("artists")
    if not isinstance(artists, list):
        raise RosterValidationError("artists must be a list")
    declared = int(data.get("total_artists", 0))
    if declared != 230:
        raise RosterValidationError(f"total_artists must be 230, got {declared}")
    if len(artists) != 230:
        raise RosterValidationError(f"artists list must contain 230 entries, got {len(artists)}")

    seen_ids: set = set()
    seen_slugs: set = set()
    for i, a in enumerate(artists):
        if not isinstance(a, dict):
            raise RosterValidationError(f"artist #{i} must be an object")
        for f in REQUIRED_ARTIST_FIELDS:
            if f not in a or a[f] in (None, ""):
                raise RosterValidationError(f"artist #{i} missing required field '{f}'")
        if a["id"] in seen_ids:
            raise RosterValidationError(f"duplicate artist id: {a['id']}")
        if a["slug"] in seen_slugs:
            raise RosterValidationError(f"duplicate artist slug: {a['slug']}")
        seen_ids.add(a["id"])
        seen_slugs.add(a["slug"])

        # At least one avatar source must exist
        if not (a.get("avatar_external_url") or a.get("avatar_asset")):
            raise RosterValidationError(
                f"artist '{a['slug']}' missing both avatar_external_url and avatar_asset"
            )


def load_roster(force: bool = False) -> Dict[str, Any]:
    """Load the master roster JSON, validate it, and cache it in memory.

    Raises RosterValidationError on any inconsistency.
    """
    global _cache
    if _cache is not None and not force:
        return _cache
    with _lock:
        if _cache is not None and not force:
            return _cache
        if not ROSTER_PATH.exists():
            raise RosterValidationError(f"Roster file not found at {ROSTER_PATH}")
        with ROSTER_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        _validate(data)
        # Pre-compute a normalized name → artist lookup for player override.
        norm_index: Dict[str, Dict[str, Any]] = {}
        for a in data["artists"]:
            norm_index[_normalize(a["display_name"])] = a
            if a.get("dev_name"):
                norm_index.setdefault(_normalize(a["dev_name"]), a)
            norm_index.setdefault(a["slug"].lower(), a)
        data["_normalized_name_index"] = norm_index
        data["_version"] = ROSTER_VERSION
        _cache = data
        logger.info(
            "NPC roster loaded: %d artists (source_of_truth=%s, random_gen=%s)",
            len(data["artists"]),
            data["source_of_truth"],
            data["random_artist_generation_allowed"],
        )
        return _cache


def get_artists() -> List[Dict[str, Any]]:
    return load_roster()["artists"]


def get_artist_by_slug(slug: str) -> Optional[Dict[str, Any]]:
    if not slug:
        return None
    for a in get_artists():
        if a["slug"] == slug:
            return a
    return None


def get_artist_by_id(npc_id: str) -> Optional[Dict[str, Any]]:
    if not npc_id:
        return None
    for a in get_artists():
        if a["id"] == npc_id:
            return a
    return None


def find_player_identity_conflict(stage_name: str) -> Optional[Dict[str, Any]]:
    """If the player's stage name matches a roster artist (by name or slug,
    case + accent insensitive), return that artist so it can be excluded."""
    if not stage_name:
        return None
    idx = load_roster().get("_normalized_name_index", {})
    return idx.get(_normalize(stage_name))


def career_tier_for(tier: str) -> str:
    return npc_world_consistency.career_tier_for(tier)


def tier_weight_for(tier: str, career_tier: str = "") -> int:
    return npc_world_consistency.tier_weight_for(tier, career_tier)


def normalized_genres_for_artist(artist: Dict[str, Any]) -> List[str]:
    return npc_world_consistency.normalized_genres_for_artist(artist)


def official_markets() -> List[str]:
    return list(load_roster().get("official_markets", []))


def random_artist_generation_allowed() -> bool:
    return bool(load_roster().get("random_artist_generation_allowed", False))
