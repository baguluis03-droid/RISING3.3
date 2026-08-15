"""Billbowl 200 aggregate-catalog bridge.

The playable world intentionally stores historical NPC catalog as lightweight
metadata so it does not spend thousands of future titles/covers/tracklists.
Billbowl 200, however, is a 200-position projects chart and may include older
catalog projects. This module creates chart-only catalog anchors from the
aggregate history when real album/EP rows do not fill the chart.

Important boundaries:
- anchors are NOT Streamify releases;
- anchors do NOT consume NPC annual release plans;
- anchors do NOT enter New Albums or Space release announcements;
- background Streamify-only artists are never used;
- artist diversity is preferred before any veteran receives a second old catalog anchor.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, Iterable, List, Mapping, Sequence

import billbowl_chart_engine

CATALOG_BRIDGE_VERSION = "2.6-billbowl200-catalog-bridge-v2"

_TITLE_PATTERNS = (
    "The Essential {name}",
    "{name}: The Collection",
    "{name}: Collected",
    "{name}: The Anthology",
    "{name}: Legacy",
    "The {name} Collection",
    "The Best of {name}",
    "{name}: Greatest Hits",
    "{name}: The Singles",
    "Selected Works: {name}",
    "{name}: Gold",
    "{name}: The Complete Collection",
)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value or 0.0)
        if v != v:
            return default
        return max(0.0, v)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(float(value or 0)))
    except Exception:
        return default


def _stable_int(*parts: Any) -> int:
    raw = "|".join(str(p or "") for p in parts)
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16], 16)


def _display_name(npc: Mapping[str, Any]) -> str:
    return str(npc.get("display_name") or npc.get("name") or "Artist").strip() or "Artist"


def catalog_anchor_title(npc: Mapping[str, Any], *, slot: int = 1) -> str:
    name = _display_name(npc)
    pattern = _TITLE_PATTERNS[_stable_int("catalog-title", npc.get("id"), name, slot) % len(_TITLE_PATTERNS)]
    title = pattern.format(name=name)
    if slot > 1:
        title = f"{title}, Vol. {slot}"
    return title[:100]


def catalog_weekly_streams(npc: Mapping[str, Any], *, slot: int = 1) -> int:
    history = dict(npc.get("career_history") or {})
    strength = _safe_float(history.get("catalog_strength"), 0.0)
    albums = _safe_int(history.get("historical_album_count"))
    hits = _safe_int(history.get("historical_hit_count"))
    years = _safe_int(history.get("years_active"))
    listeners = _safe_float(npc.get("current_monthly_listeners") or npc.get("monthly_listeners"), 0.0)
    fanbase = _safe_float(npc.get("fanbase") or npc.get("followers"), 0.0)
    rating = _safe_float(npc.get("rating"), 55.0)
    heat = _safe_float(npc.get("current_heat") or npc.get("hype"), 0.0)

    if albums + hits <= 0 or strength <= 0:
        return 0

    # Catalog consumption is mostly driven by existing audience and legacy,
    # with current heat as a small nudge rather than a requirement. A hiatus
    # artist can therefore still chart through durable catalog listening.
    audience_base = listeners if listeners > 0 else fanbase * 0.24
    if audience_base <= 0:
        audience_base = (rating ** 2) * (18.0 + albums * 4.0 + hits * 2.0)
    catalog_share = 0.018 + min(0.065, strength / 1800.0)
    depth_mult = 1.0 + min(0.35, albums * 0.018 + hits * 0.009 + years * 0.004)
    heat_mult = 0.82 + min(0.28, heat / 250.0)
    seed_mult = 0.88 + (_stable_int("catalog-streams", npc.get("id")) % 2500) / 10000.0
    slot_decay = max(0.42, 1.0 - max(0, int(slot) - 1) * 0.24)
    return max(1, int(audience_base * catalog_share * depth_mult * heat_mult * seed_mult * slot_decay))


def build_catalog_anchor(
    *,
    save_artist_id: str,
    npc: Mapping[str, Any],
    current_week: int,
    slot: int = 1,
) -> Dict[str, Any] | None:
    history = dict(npc.get("career_history") or {})
    if npc.get("is_background_artist"):
        return None
    historical_project_count = _safe_int(history.get("historical_album_count")) + _safe_int(history.get("historical_ep_count"))
    if historical_project_count < max(1, int(slot)):
        return None
    weekly = catalog_weekly_streams(npc, slot=slot)
    if weekly <= 0:
        return None

    npc_id = str(npc.get("id") or "")
    if not npc_id:
        return None
    title = catalog_anchor_title(npc, slot=slot)
    years = max(1, _safe_int(history.get("years_active"), 1))
    last_age = max(27, _safe_int(history.get("last_major_era_age_weeks"), 52))
    total = int(weekly * max(52, years * 44) * (1.1 + _safe_float(history.get("catalog_strength")) / 150.0))
    track_count = max(8, min(24, _safe_int(history.get("historical_hit_count"), 8) + 6))
    release = {
        "id": f"catalog-anchor:{npc_id}:{int(slot)}",
        "artist_id": save_artist_id,
        "npc_id": npc_id,
        "npc_name": _display_name(npc),
        "title": title,
        "release_type": "album",
        "release_week": int(current_week) - last_age,
        "weekly_streams": weekly,
        "total_streams": total,
        "avg_quality": max(45.0, min(95.0, _safe_float(npc.get("rating"), 65.0))),
        "tracks": [{"id": f"catalog-track:{npc_id}:{i}", "order": i + 1} for i in range(track_count)],
        "catalog_role": "aggregate_anchor",
        "timeline_status": "catalog",
        "catalog_anchor": True,
        "chart_only": True,
        "is_historical_catalog_release": False,
        "release_origin": "aggregate_career_history",
        "catalog_anchor_slot": int(slot),
        "billbowl_catalog_bridge_version": CATALOG_BRIDGE_VERSION,
    }
    try:
        import market_engine
        release["market_weekly_streams"] = market_engine.distribute_npc_release_streams(dict(npc), weekly, release=release)
    except Exception:
        release["market_weekly_streams"] = {}
    components = billbowl_chart_engine.billbowl200_components(
        release,
        dict(npc),
        weeks_since=last_age,
        strength=1.0,
    )
    if _safe_float(components.get("points")) <= 0:
        return None
    return {
        "release": release,
        "components": components,
        "points": _safe_float(components.get("points")),
    }


def fill_billbowl200_rows(
    *,
    save_artist_id: str,
    current_week: int,
    npcs: Mapping[str, Mapping[str, Any]],
    existing_rows: Sequence[Mapping[str, Any]],
    target_size: int = 200,
) -> List[Dict[str, Any]]:
    """Return chart-only rows needed to reach target depth.

    The first pass favors artists without a current project row. If the chart
    still lacks depth, additional historical anchors may come from artists who
    already chart with a current project. Those are old catalog projects, not
    simultaneous new eras, and remain chart-only.
    """
    need = max(0, int(target_size) - len(existing_rows or []))
    if need <= 0:
        return []
    represented = {str(r.get("npc_id") or "") for r in existing_rows or [] if r.get("npc_id")}
    existing_entities = {str(r.get("entity_id") or "") for r in existing_rows or []}
    candidates: List[Dict[str, Any]] = []

    # Pass order preserves diversity first, then allows a second/third durable
    # catalog project from veteran acts when required to reach 200 positions.
    passes = [
        (1, False),
        (1, True),
        (2, True),
        (3, True),
    ]
    seen_entities = set(existing_entities)
    for slot, include_represented in passes:
        for npc_id, npc in (npcs or {}).items():
            npc_id = str(npc_id)
            if not include_represented and npc_id in represented:
                continue
            built = build_catalog_anchor(
                save_artist_id=save_artist_id,
                npc=npc,
                current_week=current_week,
                slot=slot,
            )
            if not built:
                continue
            entity_id = str((built.get("release") or {}).get("id") or "")
            if not entity_id or entity_id in seen_entities:
                continue
            seen_entities.add(entity_id)
            candidates.append({"npc": dict(npc), **built})
        if len(candidates) >= need:
            break

    candidates.sort(key=lambda item: (-_safe_float(item.get("points")), _display_name(item.get("npc") or {}), str((item.get("release") or {}).get("id"))))

    rows: List[Dict[str, Any]] = []
    for item in candidates[:need]:
        npc = item["npc"]
        release = item["release"]
        components = item["components"]
        rows.append({
            "release_id": None,
            "artist_id": save_artist_id,
            "artist_name": _display_name(npc),
            "npc_id": npc.get("id"),
            "is_player": False,
            "title": release.get("title"),
            "release_type": "album",
            "genre": npc.get("main_genre") or npc.get("genre"),
            "base_tier": npc.get("base_tier") or npc.get("career_tier") or "mid",
            "career_tier": npc.get("base_tier") or npc.get("career_tier") or npc.get("tier") or "mid",
            "roster_tier": npc.get("tier"),
            "legacy_status": npc.get("legacy_status") or (npc.get("career_history") or {}).get("legacy_status"),
            "fame": _safe_float(npc.get("fame") or npc.get("rating")),
            "listener_momentum": _safe_float(npc.get("listener_momentum")),
            "release_week": int(release.get("release_week") or current_week),
            "release_age_weeks": max(0, int(current_week) - int(release.get("release_week") or current_week)),
            "weekly_streams": _safe_int(release.get("weekly_streams")),
            "total_streams": _safe_int(release.get("total_streams")),
            "global_weekly_streams": _safe_int(components.get("global_weekly_streams")),
            "chart_formula_version": components.get("formula_version"),
            "chart_components": components,
            "chart_units": components.get("album_units"),
            "primary_market": components.get("primary_market"),
            "top_markets": components.get("top_markets") or [],
            "active_markets": components.get("active_markets") or 0,
            "points": _safe_float(item.get("points")),
            "entity_type": "catalog_project",
            "entity_id": release.get("id"),
            "chart_only": True,
            "catalog_anchor": True,
            "catalog_anchor_slot": release.get("catalog_anchor_slot"),
            "catalog_role": "aggregate_anchor",
            "billbowl_catalog_bridge_version": CATALOG_BRIDGE_VERSION,
            "catalog_anchor_release": release,
        })
    return rows
