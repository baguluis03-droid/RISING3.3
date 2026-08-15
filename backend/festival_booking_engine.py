"""Core-backed festival booking integration — Sprint 3.0D2.

This module owns the deterministic booking truth used when annual festival
lineups are materialized. It is database-free and never mutates Core facts.

Responsibilities:
- capture a save-scoped Core Reality snapshot for every NPC booking;
- enforce same-week conflicts and bounded annual festival load;
- cap repeated headliner bookings without flattening legendary status;
- preserve existing saved lineups while backfilling missing audit metadata;
- expose one calendar audit that QA and read models can inspect.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Mapping, MutableMapping, Optional, Sequence

import core_reality_engine

FESTIVAL_BOOKING_INTEGRATION_VERSION = "3.0D2-core-booking-integration-v1"
FESTIVAL_BOOKING_MODEL = "3.0D2-live-core-snapshot-conflict-load-v1"
MAX_FESTIVAL_BOOKINGS_PER_YEAR = 4
MAX_HEADLINER_BOOKINGS_PER_YEAR = 2


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except Exception:
        return default


def new_booking_state(year: int) -> Dict[str, Any]:
    return {
        "version": FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "model": FESTIVAL_BOOKING_MODEL,
        "year": int(year),
        "artists": {},
    }


def _artist_state(state: MutableMapping[str, Any], npc_id: str) -> MutableMapping[str, Any]:
    artists = state.setdefault("artists", {})
    return artists.setdefault(
        str(npc_id),
        {
            "total": 0,
            "headliner_total": 0,
            "weeks": [],
            "bookings": [],
        },
    )


def booking_constraints(
    state: Mapping[str, Any],
    *,
    npc_id: str,
    event_week: int,
    slot: str,
) -> Dict[str, Any]:
    artist_state = dict((state.get("artists") or {}).get(str(npc_id)) or {})
    total = _safe_int(artist_state.get("total"), 0)
    headliners = _safe_int(artist_state.get("headliner_total"), 0)
    weeks = {_safe_int(value, -9999) for value in (artist_state.get("weeks") or [])}
    blockers: List[str] = []
    if int(event_week) in weeks:
        blockers.append("same_week_calendar_conflict")
    if total >= MAX_FESTIVAL_BOOKINGS_PER_YEAR:
        blockers.append("annual_festival_load_cap")
    if str(slot) == "headliner" and headliners >= MAX_HEADLINER_BOOKINGS_PER_YEAR:
        blockers.append("annual_headliner_load_cap")
    adjacent = any(abs(int(event_week) - int(week)) == 1 for week in weeks)
    # Consecutive festival weeks are possible, but carry a bounded score cost.
    score_penalty = total * 8.0 + (3.0 if adjacent else 0.0)
    return {
        "allowed": not blockers,
        "blockers": blockers,
        "annual_load_before": total,
        "headliner_load_before": headliners,
        "adjacent_week_load": adjacent,
        "score_penalty": round(score_penalty, 2),
        "limits": {
            "annual": MAX_FESTIVAL_BOOKINGS_PER_YEAR,
            "headliner": MAX_HEADLINER_BOOKINGS_PER_YEAR,
            "same_week": 1,
        },
    }


def register_booking(
    state: MutableMapping[str, Any],
    *,
    npc_id: str,
    festival_id: str,
    edition_id: Optional[str],
    event_week: int,
    slot: str,
) -> Dict[str, Any]:
    row = _artist_state(state, str(npc_id))
    booking_key = f"{festival_id}:{edition_id or event_week}:{slot}"
    if any(str(item.get("key")) == booking_key for item in (row.get("bookings") or [])):
        return dict(row)
    row["total"] = _safe_int(row.get("total"), 0) + 1
    if str(slot) == "headliner":
        row["headliner_total"] = _safe_int(row.get("headliner_total"), 0) + 1
    row.setdefault("weeks", []).append(int(event_week))
    row.setdefault("bookings", []).append(
        {
            "key": booking_key,
            "festival_id": festival_id,
            "edition_id": edition_id,
            "event_week": int(event_week),
            "slot": str(slot),
        }
    )
    return dict(row)


def core_booking_snapshot(
    npc: Mapping[str, Any],
    brand: Mapping[str, Any],
    *,
    slot: str,
    year: int,
    event_week: int,
    booking_number: int,
    source: str = "live_core_snapshot",
) -> Dict[str, Any]:
    market = str(brand.get("market") or "USA")
    reality = core_reality_engine.get_npc_artist_reality_profile(npc, market=market)
    commercial = dict(reality.get("commercial_power") or {})
    reach = npc.get("regional_popularity") or npc.get("market_reach_initial") or {}
    market_strength = _safe_float(reach.get(market), 0.0) if isinstance(reach, Mapping) else 0.0
    return {
        "version": FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "model": FESTIVAL_BOOKING_MODEL,
        "source": source,
        "core_reality_version": reality.get("version") or core_reality_engine.CORE_REALITY_VERSION,
        "artist_id": npc.get("id"),
        "artist_name": npc.get("display_name") or npc.get("name") or npc.get("dev_name"),
        "festival_id": brand.get("id"),
        "festival_name": brand.get("name"),
        "market": market,
        "year": int(year),
        "event_week": int(event_week),
        "slot": str(slot),
        "booking_number": int(booking_number),
        "base_tier": reality.get("base_tier"),
        "commercial_tier": commercial.get("tier"),
        "commercial_power_score": round(_safe_float(commercial.get("score")), 2),
        "monthly_listeners": _safe_int(commercial.get("monthly_listeners")),
        "current_heat": round(_safe_float(commercial.get("current_heat") or npc.get("current_heat") or npc.get("hype")), 2),
        "market_strength": round(market_strength, 2),
        "legacy_floor_preserved": str(reality.get("base_tier")) == "legend",
        "reasons": list(commercial.get("reasons") or []),
        "snapshot_locked": True,
    }


def enrich_existing_lineup(
    lineup: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    brand: Mapping[str, Any],
    year: int,
    event_week: int,
    npc_by_id: Mapping[str, Mapping[str, Any]],
    booking_state: MutableMapping[str, Any],
    edition_id: Optional[str] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Backfill booking truth without changing lineup membership or order."""
    enriched: Dict[str, List[Dict[str, Any]]] = {}
    for slot, entries in (lineup or {}).items():
        rows: List[Dict[str, Any]] = []
        for source_row in entries or []:
            row = dict(source_row)
            npc_id = str(row.get("npc_id") or "")
            if not npc_id or row.get("is_player"):
                rows.append(row)
                continue
            before = booking_constraints(
                booking_state,
                npc_id=npc_id,
                event_week=int(event_week),
                slot=str(slot),
            )
            registered = register_booking(
                booking_state,
                npc_id=npc_id,
                festival_id=str(brand.get("id") or "festival"),
                edition_id=edition_id,
                event_week=int(event_week),
                slot=str(slot),
            )
            npc = dict(npc_by_id.get(npc_id) or {})
            if npc:
                row["booking_snapshot"] = row.get("booking_snapshot") or core_booking_snapshot(
                    npc,
                    brand,
                    slot=str(slot),
                    year=int(year),
                    event_week=int(event_week),
                    booking_number=_safe_int(registered.get("total"), 1),
                    source="migration_backfill" if not row.get("booking_snapshot") else "persisted_snapshot",
                )
            row["booking_integration_version"] = FESTIVAL_BOOKING_INTEGRATION_VERSION
            row["booking_model"] = FESTIVAL_BOOKING_MODEL
            row["calendar_conflict_checked"] = True
            row["annual_load_at_booking"] = _safe_int(registered.get("total"), 1)
            row["booking_constraints"] = before
            rows.append(row)
        enriched[str(slot)] = rows
    return enriched


def audit_booking_calendar(editions: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    by_artist: Dict[str, Dict[str, Any]] = {}
    missing_snapshots: List[str] = []
    duplicate_entity_keys: Dict[str, int] = {}
    seen_keys: Dict[str, int] = {}
    for edition in editions or []:
        brand_id = str(((edition.get("brand") or {}).get("id")) or "festival")
        event_week = _safe_int(edition.get("event_week"), 0)
        year = _safe_int(edition.get("year"), 0)
        for slot, entries in ((edition.get("lineup") or {}).items() if isinstance(edition.get("lineup"), Mapping) else []):
            for row in entries or []:
                npc_id = str(row.get("npc_id") or "")
                if not npc_id or row.get("is_player"):
                    continue
                key = f"{brand_id}:{year}:{slot}:{npc_id}"
                seen_keys[key] = seen_keys.get(key, 0) + 1
                if seen_keys[key] > 1:
                    duplicate_entity_keys[key] = seen_keys[key]
                artist_year_key = f"{npc_id}:{year}"
                state = by_artist.setdefault(artist_year_key, {"npc_id": npc_id, "year": year, "weeks": [], "slots": [], "bookings": []})
                state["weeks"].append(event_week)
                state["slots"].append(str(slot))
                snapshot = row.get("booking_snapshot") or {}
                snapshot_source = str(snapshot.get("source") or "")
                grandfathered = snapshot_source == "migration_backfill"
                state["bookings"].append({
                    "festival_id": brand_id,
                    "year": year,
                    "event_week": event_week,
                    "slot": str(slot),
                    "snapshot_source": snapshot_source,
                    "grandfathered": grandfathered,
                })
                if str(snapshot.get("version")) != FESTIVAL_BOOKING_INTEGRATION_VERSION:
                    missing_snapshots.append(key)

    same_week_conflicts: Dict[str, List[int]] = {}
    annual_load_violations: Dict[str, int] = {}
    headliner_load_violations: Dict[str, int] = {}
    grandfathered_same_week_conflicts: Dict[str, List[int]] = {}
    grandfathered_annual_load: Dict[str, int] = {}
    grandfathered_headliner_load: Dict[str, int] = {}
    grandfathered_booking_count = 0
    for artist_year_key, state in by_artist.items():
        npc_id = str(state.get("npc_id") or artist_year_key)
        bookings = [dict(row) for row in (state.get("bookings") or [])]
        grandfathered_booking_count += sum(1 for row in bookings if row.get("grandfathered"))
        only_grandfathered = bool(bookings) and all(bool(row.get("grandfathered")) for row in bookings)
        weeks = [int(value) for value in state.get("weeks") or []]
        duplicates = sorted({week for week in weeks if weeks.count(week) > 1})
        if duplicates:
            target = grandfathered_same_week_conflicts if only_grandfathered else same_week_conflicts
            target[npc_id] = duplicates
        if len(weeks) > MAX_FESTIVAL_BOOKINGS_PER_YEAR:
            target = grandfathered_annual_load if only_grandfathered else annual_load_violations
            target[npc_id] = len(weeks)
        headliners = sum(1 for slot in state.get("slots") or [] if slot == "headliner")
        if headliners > MAX_HEADLINER_BOOKINGS_PER_YEAR:
            target = grandfathered_headliner_load if only_grandfathered else headliner_load_violations
            target[npc_id] = headliners

    ok = not (
        same_week_conflicts
        or annual_load_violations
        or headliner_load_violations
        or missing_snapshots
        or duplicate_entity_keys
    )
    return {
        "version": FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "model": FESTIVAL_BOOKING_MODEL,
        "ok": ok,
        "edition_count": len(editions or []),
        "booked_npc_count": len({str(row.get("npc_id")) for row in by_artist.values()}),
        "artist_year_count": len(by_artist),
        "booking_count": sum(len(row.get("weeks") or []) for row in by_artist.values()),
        "same_week_conflicts": same_week_conflicts,
        "annual_load_violations": annual_load_violations,
        "headliner_load_violations": headliner_load_violations,
        "grandfathered_booking_count": grandfathered_booking_count,
        "grandfathered_same_week_conflicts": grandfathered_same_week_conflicts,
        "grandfathered_annual_load": grandfathered_annual_load,
        "grandfathered_headliner_load": grandfathered_headliner_load,
        "legacy_policy": "preserve_announced_lineups_block_future_overbooking",
        "missing_snapshot_count": len(missing_snapshots),
        "missing_snapshots": missing_snapshots[:50],
        "duplicate_entity_keys": duplicate_entity_keys,
        "limits": {
            "annual": MAX_FESTIVAL_BOOKINGS_PER_YEAR,
            "headliner": MAX_HEADLINER_BOOKINGS_PER_YEAR,
            "same_week": 1,
        },
    }


def copy_lineup(lineup: Mapping[str, Sequence[Mapping[str, Any]]]) -> Dict[str, List[Dict[str, Any]]]:
    return deepcopy({str(key): [dict(row) for row in values or []] for key, values in (lineup or {}).items()})
