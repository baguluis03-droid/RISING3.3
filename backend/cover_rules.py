"""Rising Star — Release cover art resolver (cover_rules_v1.json).

Implements the runtime priority rules from `backend/data/cover_rules_v1.json`:

    standalone_single → single.cover_asset → artist.default_cover_asset → genre/default
    album             → album.cover_asset  → artist.default_cover_asset → genre/default
    ep                → ep.cover_asset     → artist.default_cover_asset → genre/default
    album_track       → album.cover_asset
                        BUT if track.is_single == True AND track.single_cover_asset:
                            → track.single_cover_asset
                        Same exception for track.cover_b64 (player uploads).

The resolver returns a dict so the API contract stays consistent regardless
of the underlying source (user upload, external URL, asset path, color
fallback). The frontend mirrors the same priority for client-side use.

Public API:
    - load_cover_rules()
    - resolve_cover_art(track=None, release=None, artist=None, context=None)
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

COVER_RULES_PATH = Path(__file__).parent / "data" / "cover_rules_v1.json"
COVER_RULES_VERSION = "cover_rules_v1"

# Genre fallback covers — single map kept here so backend + frontend can
# stay aligned without shipping another asset file.
GENRE_DEFAULT_COVER = {
    "Pop": "assets/covers/defaults/pop_cover.png",
    "R&B": "assets/covers/defaults/rnb_cover.png",
    "Hip-Hop": "assets/covers/defaults/hiphop_cover.png",
    "Rap": "assets/covers/defaults/hiphop_cover.png",
    "Trap": "assets/covers/defaults/hiphop_cover.png",
    "Latin": "assets/covers/defaults/latin_cover.png",
    "Reggaeton": "assets/covers/defaults/latin_cover.png",
    "Funk": "assets/covers/defaults/latin_cover.png",
    "Afrobeat": "assets/covers/defaults/afrobeat_cover.png",
    "Rock": "assets/covers/defaults/rock_cover.png",
    "Alternative": "assets/covers/defaults/rock_cover.png",
    "Country": "assets/covers/defaults/country_cover.png",
    "Electronic": "assets/covers/defaults/electronic_cover.png",
    "Dance": "assets/covers/defaults/electronic_cover.png",
    "Soul": "assets/covers/defaults/rnb_cover.png",
}
DEFAULT_GENRE_FALLBACK = "assets/covers/defaults/generic_cover.png"

CONTEXTS = (
    "single_card",
    "album_card",
    "ep_card",
    "album_track_row",
    "artist_recent_release",
    "ranking_row",
)


_lock = threading.Lock()
_rules_cache: Optional[Dict[str, Any]] = None


def load_cover_rules(force: bool = False) -> Dict[str, Any]:
    global _rules_cache
    if _rules_cache is not None and not force:
        return _rules_cache
    with _lock:
        if _rules_cache is not None and not force:
            return _rules_cache
        if not COVER_RULES_PATH.exists():
            raise RuntimeError(f"cover_rules file not found at {COVER_RULES_PATH}")
        with COVER_RULES_PATH.open("r", encoding="utf-8") as f:
            _rules_cache = json.load(f)
        _rules_cache.setdefault("version", COVER_RULES_VERSION)
        logger.info("Cover rules loaded: %s", _rules_cache.get("version"))
        return _rules_cache


def _release_type(release: Optional[Dict[str, Any]]) -> str:
    if not release:
        return "single"
    rt = (release.get("release_type") or "single").lower()
    if rt not in ("single", "ep", "album"):
        return "single"
    return rt


def _track_is_single(track: Optional[Dict[str, Any]]) -> bool:
    if not track:
        return False
    return bool(
        track.get("is_single")
        or track.get("promoted_as_single")
        or track.get("track_is_single")
    )


def _pick_first(*values: Any) -> Optional[Any]:
    for v in values:
        if v:
            return v
    return None


def resolve_cover_art(
    *,
    track: Optional[Dict[str, Any]] = None,
    release: Optional[Dict[str, Any]] = None,
    artist: Optional[Dict[str, Any]] = None,
    context: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve cover art for a release/track in the given context.

    Returns a dict with:
        - cover_b64:     base64 image (player upload) if any
        - cover_asset:   asset path (string) if any
        - cover_url:     external URL (string) if any
        - cover_color:   gradient fallback color
        - source:        which rule fired ("track_single", "release", "artist_default", "genre_default")
        - context:       echoed context label
    """
    load_cover_rules()  # ensure validation/log fires once

    ctx = context or "album_card"
    rtype = _release_type(release)
    is_track_single_context = ctx in ("single_card", "album_track_row") and _track_is_single(track)

    cover_b64 = None
    cover_asset = None
    cover_url = None
    source = None

    # --- Rule 1: track promoted as single overrides parent cover ---
    if is_track_single_context and track:
        cover_b64 = _pick_first(track.get("single_cover_b64"), track.get("cover_b64"))
        cover_asset = _pick_first(track.get("single_cover_asset"), track.get("cover_asset"))
        cover_url = _pick_first(track.get("single_cover_url"), track.get("cover_url"))
        if cover_b64 or cover_asset or cover_url:
            source = "track_single"

    # --- Rule 2: release cover (album/ep parent, or standalone single) ---
    if not (cover_b64 or cover_asset or cover_url) and release:
        cover_b64 = _pick_first(release.get("cover_b64"))
        cover_asset = _pick_first(release.get("cover_asset"))
        cover_url = _pick_first(release.get("cover_url"))
        if cover_b64 or cover_asset or cover_url:
            source = "release"

    # --- Rule 3: artist.default_cover_asset ---
    if not (cover_b64 or cover_asset or cover_url) and artist:
        cover_asset = _pick_first(artist.get("default_cover_asset"))
        if cover_asset:
            source = "artist_default"

    # --- Rule 4: genre fallback ---
    if not (cover_b64 or cover_asset or cover_url):
        genre = (
            (release or {}).get("genre")
            or (track or {}).get("genre")
            or (artist or {}).get("main_genre")
            or (artist or {}).get("primary_genre")
            or "Pop"
        )
        cover_asset = GENRE_DEFAULT_COVER.get(genre, DEFAULT_GENRE_FALLBACK)
        source = "genre_default"

    cover_color = (
        (release or {}).get("cover_color")
        or (artist or {}).get("cover_color")
        or "#7B3CFF"
    )

    return {
        "cover_b64": cover_b64,
        "cover_asset": cover_asset,
        "cover_url": cover_url,
        "cover_color": cover_color,
        "cover_template": (release or {}).get("cover_template")
            or (track or {}).get("cover_template"),
        "source": source,
        "context": ctx,
        "release_type": rtype,
    }


def attach_cover(
    release_doc: Dict[str, Any],
    *,
    artist: Optional[Dict[str, Any]] = None,
    context: str = "album_card",
) -> Dict[str, Any]:
    """Mutating helper: attach a `cover` dict (from resolve_cover_art) onto
    a release document going out over the API. Keeps legacy fields intact."""
    release_doc["cover"] = resolve_cover_art(
        release=release_doc, artist=artist, context=context
    )
    return release_doc
