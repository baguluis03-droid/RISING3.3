"""Release/Catalog Cover Resolver V1.3.

Centralizes cover-art rules for Streamify, Billbowl and Space without growing
server.py. The goal is consistency, not a new visual system:

- standalone single: release cover wins;
- album/EP/project: release cover wins;
- ordinary album/EP track: parent project cover wins;
- extracted/promoted single track: track single-cover fields may override;
- NPC release: caller should merge asset-pool fields before calling this helper.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from system_agents import release_catalog_agent

COVER_FIELD_KEYS = (
    "cover_b64",
    "cover_color",
    "cover_template",
    "cover_source",
    "cover_asset_id",
    "cover_image_url",
    "cover_asset",
    "cover_url",
    "cover_asset_filename",
)

# Track-level cover fields are intentionally explicit. A normal album track does
# not get to invent its own cover just because it has a color/template fallback.
TRACK_SINGLE_COVER_ALIASES = {
    "cover_b64": ("single_cover_b64", "track_single_cover_b64"),
    "cover_color": ("single_cover_color", "track_single_cover_color"),
    "cover_template": ("single_cover_template", "track_single_cover_template"),
    "cover_source": ("single_cover_source", "track_single_cover_source"),
    "cover_asset_id": ("single_cover_asset_id", "track_single_cover_asset_id"),
    "cover_image_url": ("single_cover_image_url", "track_single_cover_image_url", "single_cover_url"),
    "cover_asset": ("single_cover_asset", "track_single_cover_asset"),
    "cover_url": ("single_cover_url", "track_single_cover_url"),
    "cover_asset_filename": ("single_cover_asset_filename", "track_single_cover_asset_filename"),
}

TRACK_SINGLE_FLAGS = (
    "track_is_single",
    "is_single",
    "is_promoted_single",
    "promoted_as_single",
    "extracted_single",
    "single_release_id",
    "single_id",
)


def _has_value(value: Any) -> bool:
    return value is not None and value != ""


def _first_value(source: Dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = source.get(key)
        if _has_value(value):
            return value
    return None


def track_is_extracted_single(track: Optional[Dict[str, Any]]) -> bool:
    """Return True only when a track is explicitly promoted/extracted."""
    if not isinstance(track, dict):
        return False
    for flag in TRACK_SINGLE_FLAGS:
        value = track.get(flag)
        if isinstance(value, bool) and value:
            return True
        if isinstance(value, str) and value.strip():
            return True
        if value not in (None, "", False):
            return True
    return False


def _track_single_cover_payload(track: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(track, dict):
        return {}
    payload: Dict[str, Any] = {}
    for canonical_key, aliases in TRACK_SINGLE_COVER_ALIASES.items():
        value = _first_value(track, aliases)
        if _has_value(value):
            payload[canonical_key] = value
    return payload


def release_cover_payload(release: Dict[str, Any]) -> Dict[str, Any]:
    """Return only saved release cover fields, preserving falsy-but-valid absence."""
    return {key: release.get(key) for key in COVER_FIELD_KEYS if key in release}


def resolve_cover_payload(
    release: Dict[str, Any],
    *,
    track: Optional[Dict[str, Any]] = None,
    artist_name: Optional[str] = None,
    fallback_genre: Optional[str] = None,
    build_template: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Resolve the canonical cover payload for a release or release track.

    The helper is intentionally pure and small. Callers can pass a
    ``build_template`` callback to synthesize the existing template fallback
    without importing Streamify internals here.
    """
    release = dict(release or {})
    track = dict(track or {}) if isinstance(track, dict) else None
    release_type = str(release.get("release_type") or "single").lower()
    base = release_cover_payload(release)

    agent_meta = release_catalog_agent.evaluate_cover_identity(
        release=release,
        track=track,
    )
    rule = str(agent_meta.get("cover_rule") or "release_cover")
    owner = str(agent_meta.get("cover_owner") or "release")

    track_cover = _track_single_cover_payload(track)
    use_track_single_cover = owner == "track_single" and bool(track_cover)
    if use_track_single_cover:
        # Track single cover overrides only the fields it owns. Missing fields
        # keep the parent release fallback so the card never goes blank.
        merged = dict(base)
        merged.update(track_cover)
        base = merged
    elif owner == "track_single" and not track_cover:
        # An extracted single without explicit artwork still inherits the parent
        # project cover. The agent keeps the semantic identity visible while the
        # resolver prevents a blank card.
        rule = "parent_project_cover_fallback"
        owner = "release"

    # Keep template/color deterministic when older docs only have partial cover
    # fields. This is a fallback, not a new cover identity.
    if build_template and not _has_value(base.get("cover_template")):
        try:
            template_id = (
                track.get("single_release_id")
                or track.get("single_id")
                or track.get("song_id")
                or track.get("id")
                if owner == "track_single" and track
                else None
            ) or release.get("id")
            template_title = (
                track.get("title")
                or track.get("display_title")
                if owner == "track_single" and track
                else None
            ) or release.get("title") or "Untitled"
            base["cover_template"] = build_template(
                template_id,
                title=template_title,
                artist_name=artist_name,
                genre=release.get("genre") or fallback_genre or "global",
                release_type=("single" if owner == "track_single" else release_type),
            )
        except Exception:
            # If template synthesis fails, keep saved fields only.
            pass

    if not _has_value(base.get("cover_color")):
        tpl = base.get("cover_template") or {}
        if isinstance(tpl, dict) and _has_value(tpl.get("primary")):
            base["cover_color"] = tpl.get("primary")

    resolved_identity_key = (
        f"track_single:{(track or {}).get('song_id') or (track or {}).get('id')}"
        if owner == "track_single"
        else f"release:{release.get('id')}"
    )

    return {
        "cover_b64": base.get("cover_b64"),
        "cover_color": base.get("cover_color"),
        "cover_template": base.get("cover_template"),
        "cover_source": base.get("cover_source"),
        "cover_asset_id": base.get("cover_asset_id"),
        "cover_image_url": base.get("cover_image_url"),
        "cover_asset": base.get("cover_asset"),
        "cover_url": base.get("cover_url"),
        "cover_asset_filename": base.get("cover_asset_filename"),
        "cover_rule": rule,
        "cover_owner": owner,
        "cover_owner_release_id": release.get("id"),
        "cover_owner_track_id": (track or {}).get("song_id") or (track or {}).get("id"),
        "cover_identity_key": resolved_identity_key,
        "release_catalog_agent_version": agent_meta.get("release_catalog_agent_version"),
    }


def merge_missing_cover_fields(base: Dict[str, Any], cover_fields: Dict[str, Any]) -> Dict[str, Any]:
    """Fill missing cover fields on ``base`` without overwriting real artwork."""
    out = dict(base or {})
    for key, value in (cover_fields or {}).items():
        if key.startswith("cover_") and _has_value(value) and not _has_value(out.get(key)):
            out[key] = value
    return out
