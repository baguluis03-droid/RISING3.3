"""Immutable one-time listener baselines for the 230 main NPC artists.

Sprint 2.8A freezes a single public snapshot in the project. Runtime code never
queries Spotify or any external service. Every future save created with this
baseline version starts from the same values until a deliberately authored V2
replaces it.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping

LISTENER_BASELINE_VERSION = "2.8A-immutable-real-listener-baseline-v1"
LISTENER_BASELINE_POLICY = "frozen_static_no_runtime_sync"
LISTENER_BASELINE_SNAPSHOT_DATE = "2026-07-12"
BASELINE_FILE = Path(__file__).resolve().parent / "data" / "npc_listener_baseline_v1.json"
EXPECTED_MAIN_NPCS = 230


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


@lru_cache(maxsize=1)
def load_listener_baselines() -> Dict[str, Dict[str, Any]]:
    payload = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    rows = payload.get("artists") or []
    by_id: Dict[str, Dict[str, Any]] = {}
    for raw in rows:
        row = dict(raw)
        npc_id = str(row.get("npc_id") or "").strip()
        if not npc_id:
            continue
        row["immutable_real_listener_base"] = max(
            0, _safe_int(row.get("immutable_real_listener_base"), 0)
        )
        by_id[npc_id] = row
    return by_id


def get_baseline_row(npc_or_id: Any) -> Dict[str, Any]:
    if isinstance(npc_or_id, Mapping):
        npc_id = str(npc_or_id.get("id") or npc_or_id.get("npc_id") or "")
    else:
        npc_id = str(npc_or_id or "")
    return dict(load_listener_baselines().get(npc_id) or {})


def get_baseline(npc_or_id: Any, fallback: int = 0) -> int:
    row = get_baseline_row(npc_or_id)
    return max(0, _safe_int(row.get("immutable_real_listener_base"), fallback))


def earned_loyal_from_entity(entity: Mapping[str, Any], *, baseline: int | None = None) -> int:
    base = get_baseline(entity, 0) if baseline is None else max(0, int(baseline))
    explicit = entity.get("earned_loyal_listeners")
    if explicit is not None:
        return max(0, _safe_int(explicit, 0))
    # Backward-compatible migration: old saves stored the whole protected
    # audience in loyal_monthly_listeners. Preserve only the amount above the
    # newly frozen baseline as earned growth.
    legacy_loyal = _safe_int(entity.get("loyal_monthly_listeners"), 0)
    return max(0, legacy_loyal - base)


def protected_listener_floor(entity: Mapping[str, Any]) -> int:
    base = max(
        get_baseline(entity, 0),
        _safe_int(entity.get("immutable_real_listener_base"), 0),
    )
    earned = earned_loyal_from_entity(entity, baseline=base)
    return base + earned


def audit_baseline(roster_rows: list[Mapping[str, Any]] | None = None) -> Dict[str, Any]:
    rows = list(load_listener_baselines().values())
    ids = [str(r.get("npc_id") or "") for r in rows]
    names = [str(r.get("artist_name") or "").strip() for r in rows]
    duplicate_ids = sorted({x for x in ids if x and ids.count(x) > 1})
    missing_values = sorted(
        str(r.get("npc_id") or "")
        for r in rows
        if _safe_int(r.get("immutable_real_listener_base"), 0) <= 0
    )
    identity_mismatches: list[dict[str, str]] = []
    missing_roster_ids: list[str] = []
    if roster_rows is not None:
        roster_by_id = {str(r.get("id") or ""): r for r in roster_rows}
        for npc_id, row in load_listener_baselines().items():
            roster = roster_by_id.get(npc_id)
            if not roster:
                missing_roster_ids.append(npc_id)
                continue
            roster_name = str(roster.get("display_name") or roster.get("name") or "").strip()
            if roster_name != str(row.get("artist_name") or "").strip():
                identity_mismatches.append({
                    "npc_id": npc_id,
                    "roster_name": roster_name,
                    "baseline_name": str(row.get("artist_name") or ""),
                })
    ok = (
        len(rows) == EXPECTED_MAIN_NPCS
        and not duplicate_ids
        and not missing_values
        and not missing_roster_ids
        and not identity_mismatches
        and len(set(names)) == len(names)
    )
    return {
        "ok": ok,
        "version": LISTENER_BASELINE_VERSION,
        "policy": LISTENER_BASELINE_POLICY,
        "snapshot_date": LISTENER_BASELINE_SNAPSHOT_DATE,
        "artist_count": len(rows),
        "expected_artist_count": EXPECTED_MAIN_NPCS,
        "duplicate_ids": duplicate_ids,
        "duplicate_names": sorted({x for x in names if x and names.count(x) > 1}),
        "missing_values": missing_values,
        "missing_roster_ids": missing_roster_ids,
        "identity_mismatches": identity_mismatches,
        "minimum_baseline": min((_safe_int(r.get("immutable_real_listener_base"), 0) for r in rows), default=0),
        "maximum_baseline": max((_safe_int(r.get("immutable_real_listener_base"), 0) for r in rows), default=0),
        "runtime_external_sync": False,
    }
