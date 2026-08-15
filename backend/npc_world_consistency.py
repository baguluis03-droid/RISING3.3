"""Rising Star — NPC World Consistency helpers (Sprint 1.4).

Keeps roster realism logic in one small module so existing engines can reuse
it without adding more code to server.py. This module does not rename artists
or create public-safe replacements; the current real/dev roster remains the
source of truth for development builds.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Set

import artist_reality_contract

# Raw roster tiers survive only as migration/display metadata. Compatibility
# helpers resolve them through the same canonical base-tier contract; they are
# not allowed to retain a second, more granular commercial scale.
TIER_TO_CAREER_TIER: Dict[str, str] = dict(
    artist_reality_contract.RAW_TIER_COMPATIBILITY
)

CAREER_TIER_WEIGHT: Dict[str, int] = dict(
    artist_reality_contract.BASE_TIER_WEIGHTS
)

TIER_WEIGHT: Dict[str, int] = {
    raw: CAREER_TIER_WEIGHT[base]
    for raw, base in TIER_TO_CAREER_TIER.items()
}

GENRE_ALIASES: Dict[str, Set[str]] = {
    "hip-hop/rap": {"hip-hop", "hip hop", "rap"},
    "hip hop/rap": {"hip-hop", "hip hop", "rap"},
    "pop/r&b": {"pop", "r&b", "rnb", "r and b"},
    "soul/pop": {"soul", "pop", "r&b"},
    "latin urban": {"latin", "reggaeton", "urban", "latin urban"},
    "latin pop": {"latin", "pop", "latin pop"},
    "electronic/dance": {"electronic", "dance", "edm"},
    "afrobeats": {"afrobeats", "afrobeat", "afro", "afro house"},
    "afropop": {"afropop", "afrobeat", "pop"},
    "amapiano/pop": {"amapiano", "afro house", "afrobeat", "pop"},
    "brazilian pop": {"brazilian pop", "brasil", "brazil", "pop"},
    "funk brasileiro": {"funk brasileiro", "funk", "brasil", "brazil"},
    "sertanejo": {"sertanejo", "brasil", "brazil", "country"},
    "forró/piseiro": {"forró", "forro", "piseiro", "brasil", "brazil"},
    "pagode": {"pagode", "samba", "brasil", "brazil"},
    "regional mexican": {"regional mexican", "mexican", "latin"},
    "j-pop": {"j-pop", "jpop", "japan", "pop"},
    "k-pop": {"k-pop", "kpop", "korea", "south korea", "pop", "dance"},
    "j-pop/k-pop": {"j-pop", "jpop", "k-pop", "kpop", "japan", "south korea", "pop"},
    "alternative pop": {"alternative", "pop", "indie"},
    "folk/alternative": {"folk", "alternative", "indie"},
}

TOKEN_SPLIT_RE = re.compile(r"[,+;&]|\s+and\s+|\s+e\s+", re.IGNORECASE)


def normalize_tier(tier: Any) -> str:
    return str(tier or "").strip().upper()


def career_tier_for(tier: Any) -> str:
    return artist_reality_contract.normalize_base_tier(tier)


def tier_weight_for(tier: Any, career_tier: Any = None) -> int:
    base = artist_reality_contract.normalize_base_tier(career_tier or tier)
    return CAREER_TIER_WEIGHT[base]


def _clean_token(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace("hip hop", "hip-hop").replace("kpop", "k-pop").replace("jpop", "j-pop")
    text = text.replace("rnb", "r&b").replace("r and b", "r&b")
    return text


def expand_genre_tokens(*values: Any) -> Set[str]:
    """Return canonical + alias genre tokens for roster/playlist matching.

    Handles composite roster labels like "Hip-Hop/Rap", "Latin Urban",
    "Electronic/Dance", "Brazilian Pop", "Funk Brasileiro", etc. Existing
    callers can still pass simple strings or lists.
    """
    tokens: Set[str] = set()
    for value in values:
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)):
            for item in value:
                tokens |= expand_genre_tokens(item)
            continue
        raw = _clean_token(value)
        if not raw:
            continue
        tokens.add(raw)
        if raw in GENRE_ALIASES:
            tokens |= GENRE_ALIASES[raw]
        # Split slash compounds while keeping full label as a token.
        for part in re.split(r"/", raw):
            part = _clean_token(part)
            if part:
                tokens.add(part)
                tokens |= GENRE_ALIASES.get(part, set())
        for part in TOKEN_SPLIT_RE.split(raw):
            part = _clean_token(part)
            if part:
                tokens.add(part)
                tokens |= GENRE_ALIASES.get(part, set())
    return {t for t in tokens if t}


def normalized_genres_for_artist(artist: Dict[str, Any]) -> List[str]:
    tokens = expand_genre_tokens(
        artist.get("main_genre"), artist.get("genre"), artist.get("secondary_genres"),
        artist.get("spotify_genres_reference"),
    )
    # Stable, readable order: main genre family first, then aliases.
    preferred = [
        "pop", "r&b", "hip-hop", "rap", "trap", "latin", "reggaeton", "dance",
        "electronic", "afrobeat", "afro house", "k-pop", "j-pop", "rock",
        "alternative", "country", "brasil", "brazil", "funk", "sertanejo",
        "regional mexican", "forró", "piseiro", "pagode", "soul", "indie",
    ]
    ordered = [g for g in preferred if g in tokens]
    ordered.extend(sorted(tokens - set(ordered)))
    return ordered


def real_artist_profile_fields(artist: Dict[str, Any]) -> Dict[str, Any]:
    """Derived fields that make each NPC easier for engines to reason about.

    Does not change names. It only adds normalized metadata beside the original
    roster fields.
    """
    canonical = artist_reality_contract.canonical_npc_fields(artist)
    genres = normalized_genres_for_artist(artist)
    return {
        **canonical,
        "normalized_genres": genres,
        "playlist_genre_tokens": genres,
    }
