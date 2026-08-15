"""Collaboration display helpers for Streamify/Billbowl/Charts.

These helpers keep feat naming visual-only: stored base titles remain clean,
while public surfaces can render `Song (feat. Guest)` consistently.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


def _clean_name(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        return ""
    bad = {"you", "voce", "você", "player", "artista", "artist", "—", "-"}
    if text.lower() in bad:
        return ""
    return text


def unique_names(names: Iterable[Any]) -> List[str]:
    out: List[str] = []
    seen = set()
    for n in names:
        text = _clean_name(n)
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            out.append(text)
    return out


def names_from_feature_entries(entries: Any) -> List[str]:
    """Normalize feat entries stored as strings or dicts into names."""
    if not isinstance(entries, list):
        return []
    names: List[str] = []
    for item in entries:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            names.append(
                item.get("artist_name")
                or item.get("stage_name")
                or item.get("name")
                or item.get("npc_name")
                or item.get("player_stage_name")
            )
    return unique_names(names)


def player_name_from_release(release: Dict[str, Any], fallback: Optional[str] = None) -> str:
    return _clean_name(
        release.get("player_stage_name")
        or release.get("featured_player_name")
        or fallback
        or ""
    )


def npc_release_feat_names(release: Dict[str, Any], *, player_name: Optional[str] = None) -> List[str]:
    """Feat names for an NPC-owned release.

    NPC feat invites store `featured_player=True` and player identity at the
    release/project level. Some newer tracklists also store featured_artists.
    """
    names: List[str] = []
    names.extend(names_from_feature_entries(release.get("featured_artists")))
    for t in release.get("tracks") or []:
        if isinstance(t, dict):
            names.extend(names_from_feature_entries(t.get("featured_artists")))
    if release.get("featured_player"):
        names.append(player_name_from_release(release, fallback=player_name))
    return unique_names(names)


def track_feat_names(track: Dict[str, Any], *, fallback_names: Optional[List[str]] = None) -> List[str]:
    names = names_from_feature_entries(track.get("featured_artists"))
    if not names and fallback_names:
        names = list(fallback_names)
    return unique_names(names)


def format_feat_title(title: Any, feat_names: Iterable[Any]) -> str:
    """Return `Title (feat. A, B)` without duplicating an existing feat suffix."""
    base = str(title or "Untitled").strip() or "Untitled"
    names = unique_names(feat_names)
    if not names:
        return base
    lowered = base.lower()
    if "feat." in lowered or " ft." in lowered or "featuring" in lowered:
        return base
    return f"{base} (feat. {', '.join(names)})"


def release_display_title(release: Dict[str, Any], *, player_name: Optional[str] = None) -> str:
    if release.get("featured_player"):
        return format_feat_title(release.get("title"), npc_release_feat_names(release, player_name=player_name))
    return str(release.get("display_title") or release.get("title") or "Untitled")


def track_display_title(track: Dict[str, Any], *, fallback_feat_names: Optional[List[str]] = None) -> str:
    return format_feat_title(
        track.get("display_title") or track.get("title"),
        track_feat_names(track, fallback_names=fallback_feat_names),
    )
