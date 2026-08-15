"""Lightweight listener-floor artist pool.

Sprint 2.3B added a deterministic layer of fictional artists. These artists
are not part of the 230 real NPC roster and are intentionally not full public
career entities.

Purpose:
- make Streamify Top Global Artists feel deeper than the real main roster;
- create numeric progression barriers for the player without bloating saves;
- never invent playlist-only releases or enter canonical editorial playlists;
- keep Billbowl official charts focused on the real roster + player.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List

BACKGROUND_ARTIST_MODEL_VERSION = "2.8A1-background-unique-identity-v2"
# Historical compatibility marker kept in the bootstrap fingerprint. The
# former playlist reservoir is no longer a runtime source as of 3.0D1.7.1.
DISCOVERY_RESERVOIR_VERSION = "2.8A1-streamify-discovery-reservoir-v2"
BACKGROUND_LISTENER_FLOOR_VERSION = "3.0D1.7.1-background-listener-floor-v1"
DEFAULT_BACKGROUND_ARTIST_COUNT = 920

FIRST_WORDS = [
    "Luna", "Nova", "Saint", "Mika", "Juno", "River", "Indigo", "Sol", "Echo", "Vale",
    "Nico", "Amara", "Kairo", "June", "Milo", "Aria", "Cleo", "Zion", "Ivy", "Rafa",
    "Sora", "Nyla", "Noor", "Kai", "Mara", "Ari", "Teo", "Lio", "Eden", "Nina",
    "Atlas", "Halo", "Pearl", "Vega", "Rio", "Mina", "Davi", "Sage", "Koa", "Naomi",
]

SECOND_WORDS = [
    "Harbor", "Canyon", "Kiss", "Waves", "Bloom", "North", "South", "Letters", "Chrome", "Dawn",
    "Nights", "Garden", "Radio", "Velvet", "Vista", "Signal", "Hearts", "Room", "Summer", "Club",
    "Street", "Cloud", "Dream", "Rush", "Blue", "Motion", "Fever", "Gold", "House", "Mirage",
    "Lane", "Arc", "Moon", "Pulse", "City", "Rose", "Static", "Bird", "Light", "Reverb",
]

GENRE_ROTATION = [
    "Pop", "R&B", "Hip-Hop", "Rap", "Dance", "Electronic", "Latin", "Reggaeton", "Afrobeat",
    "Alternative", "Indie", "Rock", "Soul", "Funk", "Country",
]

MARKET_ROTATION = [
    "USA", "Canada", "UK", "Brazil", "Latin America", "Europe", "Africa", "Asia",
    "Japan", "South Korea", "Oceania",
]

RANK_BANDS = [
    (1, 80, "regional_breakout", 1_800_000, 6_000_000),
    (81, 220, "regional_known", 520_000, 1_800_000),
    (221, 420, "niche_known", 160_000, 520_000),
    (421, 680, "emerging", 28_000, 160_000),
    (681, 920, "micro", 1_200, 28_000),
]

def _stable_int(value: Any, *, salt: str = "") -> int:
    data = f"{salt}|{value or ''}".encode("utf-8", errors="ignore")
    return int(hashlib.sha256(data).hexdigest()[:12], 16)


def _pick(seq: List[str], seed: Any, *, salt: str = "") -> str:
    if not seq:
        return ""
    return seq[_stable_int(seed, salt=salt) % len(seq)]


def _band_for_index(index: int) -> Dict[str, Any]:
    one_based = int(index) + 1
    for start, end, label, low, high in RANK_BANDS:
        if start <= one_based <= end:
            span = max(1, high - low)
            # Higher index inside a band trends downward, with deterministic noise.
            pos = (one_based - start) / max(1, end - start)
            baseline = high - int(span * pos)
            wiggle = _stable_int(one_based, salt="bg-listener-wiggle") % max(500, span // 9)
            value = max(low, min(high, baseline + wiggle - (span // 18)))
            return {"rank_band": label, "monthly_listeners": int(value)}
    return {"rank_band": "micro", "monthly_listeners": 1000}


def background_artist(index: int, *, artist_id: str = "global") -> Dict[str, Any]:
    """Return one deterministic lightweight background artist."""
    seed = f"{artist_id}|bg|{index}"
    # A save-specific affine permutation maps every pool index to one unique
    # first/second/suffix combination. The former independent random picks
    # produced dozens of duplicate display names inside the same 920-artist
    # reservoir, which looked like repeated artists even though ids differed.
    suffix_pool = ["", "Collective", "Society", "Vision", "Archive", "Assembly", "Union", "Edition", "District", "Cinema"]
    name_space = len(FIRST_WORDS) * len(SECOND_WORDS) * len(suffix_pool)
    multiplier_options = [n for n in range(1, 100, 2) if n % 5]
    multiplier = multiplier_options[_stable_int(artist_id, salt="bg-name-multiplier") % len(multiplier_options)]
    offset = _stable_int(artist_id, salt="bg-name-offset") % name_space
    slot = (multiplier * int(index) + offset) % name_space
    first = FIRST_WORDS[slot % len(FIRST_WORDS)]
    slot //= len(FIRST_WORDS)
    second = SECOND_WORDS[slot % len(SECOND_WORDS)]
    slot //= len(SECOND_WORDS)
    suffix = suffix_pool[slot % len(suffix_pool)]
    name = " ".join(p for p in [first, second, suffix] if p).strip()
    genre = _pick(GENRE_ROTATION, seed, salt="genre")
    market = _pick(MARKET_ROTATION, seed, salt="market")
    band = _band_for_index(index)
    monthly = int(band["monthly_listeners"])
    # Background artists are static/semi-static barriers: tiny deterministic
    # movement but no simulated career life.
    current = max(0, int(monthly * (0.94 + ((_stable_int(seed, salt="current") % 13) / 100.0))))
    return {
        "id": f"bg-{_stable_int(seed, salt='id'):012x}",
        "name": name,
        "display_name": name,
        "main_genre": genre,
        "genre": genre,
        "home_market": market,
        "primary_market": market,
        "monthly_listeners": monthly,
        "current_monthly_listeners": current,
        "rank_band": band["rank_band"],
        "background_rank_hint": index + 1,
        "tier": "background",
        "career_tier": "emerging" if band["rank_band"] in {"regional_breakout", "regional_known", "niche_known", "emerging"} else "local",
        "is_background_artist": True,
        "is_real_artist": False,
        "public_profile_available": False,
        "career_mode": "static_listener_floor",
        "source": "background_artist_pool_lite",
        "model_version": BACKGROUND_ARTIST_MODEL_VERSION,
        "cover_color": _color_from_seed(seed),
    }


def _color_from_seed(seed: Any) -> str:
    raw = hashlib.md5(str(seed).encode("utf-8")).hexdigest()
    r = min(255, 70 + int(int(raw[0:2], 16) * 0.72))
    g = min(255, 70 + int(int(raw[2:4], 16) * 0.72))
    b = min(255, 70 + int(int(raw[4:6], 16) * 0.72))
    return f"#{r:02X}{g:02X}{b:02X}"


def generate_background_artists(
    artist_id: str,
    *,
    count: int = DEFAULT_BACKGROUND_ARTIST_COUNT,
) -> List[Dict[str, Any]]:
    """Generate the lightweight background pool for a save.

    The pool is deterministic from the save artist id, but not saved to Mongo.
    That keeps long saves light while making Streamify feel populated.
    """
    cap = max(0, min(2000, int(count or DEFAULT_BACKGROUND_ARTIST_COUNT)))
    return [background_artist(i, artist_id=artist_id) for i in range(cap)]


def top_global_barrier_rows(
    artist_id: str,
    *,
    count: int = DEFAULT_BACKGROUND_ARTIST_COUNT,
) -> List[Dict[str, Any]]:
    return generate_background_artists(artist_id, count=count)


def background_pool_summary(artist_id: str) -> Dict[str, Any]:
    pool = generate_background_artists(artist_id)
    by_band: Dict[str, int] = {}
    display_names: List[str] = []
    for bg in pool:
        by_band[str(bg.get("rank_band") or "unknown")] = by_band.get(str(bg.get("rank_band") or "unknown"), 0) + 1
        display_names.append(str(bg.get("display_name") or bg.get("name") or "").strip().casefold())
    unique_display_names = len({name for name in display_names if name})
    return {
        "model_version": BACKGROUND_ARTIST_MODEL_VERSION,
        "listener_floor_version": BACKGROUND_LISTENER_FLOOR_VERSION,
        "artist_count": len(pool),
        "unique_display_names": unique_display_names,
        "duplicate_display_name_overflow": max(0, len(pool) - unique_display_names),
        "role": "streamify_listener_rank_depth_and_player_progression_barriers",
        "public_profile_available": False,
        "career_mode": "static_listener_floor",
        "playlist_usage": "not_used_without_canonical_catalog_releases",
        "billbowl_usage": "not_used_for_official_charts",
        "space_usage": "not_used_as_public_profiles",
        "festival_usage": "not_used_for_official_bookings",
        "bands": by_band,
    }
