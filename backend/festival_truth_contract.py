"""Canonical festival truth contract — Sprint 3.0D1.

This module owns the persisted schedule schema and normalized read models used
by Events Agent, festival editions and the mobile UI.  It is deterministic and
offline.  The frontend must never invent dates, stages, rewards or history when
these fields are present.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Mapping, Sequence

FESTIVAL_TRUTH_VERSION = "3.0D5.2B15-festival-truth-contract-v3"
FESTIVAL_SCHEDULE_VERSION = "3.0D5.2B15-persisted-monumentum-schedule-v3"
FESTIVAL_REWARD_PREVIEW_VERSION = "3.0D5.1-festival-reward-preview-truth-v2"
FESTIVAL_AUDIENCE_TRUTH_VERSION = "3.0D5.2B-canonical-festival-audience-truth-v2"
FESTIVAL_CONTENT_VERSION = "3.0D5.2B-canonical-festival-content-v1"
SCHEDULE_CHANGEOVER_MINUTES = 15
SCHEDULE_SEARCH_STEP_MINUTES = 15

BILLING_TIERS: Dict[str, Dict[str, str]] = {
    "Headliner": {"id": "headliner", "label": "HEADLINER"},
    "Main Stage": {"id": "main", "label": "ATRAÇÃO PRINCIPAL"},
    "Featured Set": {"id": "main", "label": "ATRAÇÃO PRINCIPAL"},
    "Rising Stage": {"id": "secondary", "label": "ATRAÇÃO SECUNDÁRIA"},
    "Opening Slot": {"id": "emerging", "label": "ARTISTA EMERGENTE"},
}

DEFAULT_STAGES: List[Dict[str, Any]] = [
    {"id": "main-stage", "name": "PALCO PRINCIPAL", "subtitle": "Headliners e grandes shows", "color": "#B52CFF", "icon": "star-outline"},
    {"id": "stage-2", "name": "PALCO 2", "subtitle": "Pop, indie e alternativo", "color": "#279BFF", "icon": "musical-notes-outline"},
    {"id": "stage-3", "name": "PALCO 3", "subtitle": "Eletrônico e novas tendências", "color": "#45E66A", "icon": "pulse-outline"},
    {"id": "urban-stage", "name": "PALCO URBANO", "subtitle": "Hip hop, trap e R&B", "color": "#FF8C24", "icon": "mic-outline"},
    {"id": "discovery-stage", "name": "PALCO DISCOVERY", "subtitle": "Artistas em ascensão", "color": "#FF3BA7", "icon": "radio-outline"},
]

DAY_LABELS = ["SEXTA", "SÁBADO", "DOMINGO", "SEGUNDA", "TERÇA", "QUARTA", "QUINTA"]
SLOT_TIMES: Dict[str, Sequence[str]] = {
    "vanguard": ("22:45",),
    "headliner": ("22:30", "22:15", "22:45", "23:00"),
    "subheadliner": ("20:30", "21:15", "20:45", "21:30", "19:45", "20:00"),
    "featured": ("18:00", "18:45", "19:30", "20:15", "17:30", "19:00"),
    "discovery": ("13:30", "14:15", "15:00", "15:45", "16:30", "17:15"),
}
SLOT_DURATION = {"vanguard": 70, "headliner": 90, "subheadliner": 70, "featured": 55, "discovery": 40}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _stable_int(*parts: Any, modulo: int = 1000, salt: str = "festival-truth") -> int:
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16], 16) % max(1, int(modulo))


def _slug(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")
    return text or "unknown"


def billing_contract(billing: Any) -> Dict[str, str]:
    canonical = str(billing or "Opening Slot")
    row = BILLING_TIERS.get(canonical, BILLING_TIERS["Opening Slot"])
    return {"billing": canonical, **row}


def artist_key(row: Mapping[str, Any]) -> str:
    if row.get("is_player") or str(row.get("artist_type")) == "player":
        return f"player:{row.get('artist_id') or row.get('id') or 'player'}"
    npc_id = row.get("npc_id") or row.get("artist_id") or row.get("id")
    if npc_id:
        return f"npc:{npc_id}"
    return f"name:{_slug(row.get('artist_name') or row.get('name'))}"


def brand_stages(brand: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows = list(brand.get("stages") or [])
    source = rows if rows else DEFAULT_STAGES
    normalized: List[Dict[str, Any]] = []
    for index, row in enumerate(source):
        normalized.append({
            "id": str(row.get("id") or f"stage-{index + 1}").strip(),
            "name": str(row.get("name") or f"PALCO {index + 1}"),
            "subtitle": str(row.get("subtitle") or "Programação oficial"),
            "color": str(row.get("color") or DEFAULT_STAGES[index % len(DEFAULT_STAGES)]["color"]),
            "icon": str(row.get("icon") or "musical-notes-outline"),
            "order": index,
        })
    return normalized


def _flatten_lineup(lineup: Mapping[str, Sequence[Mapping[str, Any]]]) -> Iterable[tuple[str, int, Mapping[str, Any]]]:
    for slot in ("vanguard", "headliner", "subheadliner", "featured", "discovery"):
        for index, row in enumerate(list(lineup.get(slot) or [])):
            yield slot, index, row


def _stage_index(slot: str, index: int, stage_count: int) -> int:
    if stage_count <= 1:
        return 0
    if slot in {"vanguard", "headliner"}:
        return 0
    if slot == "subheadliner":
        return index % min(2, stage_count)
    if slot == "featured":
        return 1 + (index % max(1, stage_count - 1))
    return min(stage_count - 1, 2 + (index % max(1, stage_count - 2)))


def _minutes(value: str) -> int:
    hour, minute = [int(x) for x in value.split(":", 1)]
    return hour * 60 + minute


def format_time_12h(value: str) -> str:
    total = _minutes(value)
    hour24, minute = divmod(total, 60)
    suffix = "AM" if hour24 < 12 else "PM"
    hour12 = hour24 % 12 or 12
    return f"{hour12}:{minute:02d} {suffix}"


def _format_minutes_12h(total: int) -> str:
    hour24, minute = divmod(max(0, int(total)), 60)
    suffix = "AM" if (hour24 % 24) < 12 else "PM"
    hour12 = (hour24 % 24) % 12 or 12
    return f"{hour12}:{minute:02d} {suffix}"


def _blocked_interval(start_minutes: int, duration_minutes: int) -> tuple[int, int]:
    start = max(0, _safe_int(start_minutes, 0))
    duration = max(1, _safe_int(duration_minutes, 1))
    return start, start + duration + SCHEDULE_CHANGEOVER_MINUTES


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def schedule_integrity_report(schedule: Mapping[str, Any]) -> Dict[str, Any]:
    entries = [dict(row) for row in (schedule.get("entries") or [])]
    conflicts: List[Dict[str, Any]] = []
    duplicate_artists: List[str] = []
    seen_artists: set[str] = set()
    for index, row in enumerate(entries):
        key = str(row.get("artist_key") or "")
        if key and key in seen_artists:
            duplicate_artists.append(key)
        if key:
            seen_artists.add(key)
        a_start, a_end = _blocked_interval(row.get("start_minutes"), row.get("duration_minutes"))
        for other in entries[index + 1:]:
            if _safe_int(row.get("day_index"), 0) != _safe_int(other.get("day_index"), 0):
                continue
            b_start, b_end = _blocked_interval(other.get("start_minutes"), other.get("duration_minutes"))
            same_stage = str(row.get("stage_id") or "") == str(other.get("stage_id") or "")
            same_artist = bool(key) and key == str(other.get("artist_key") or "")
            if _overlaps(a_start, a_end, b_start, b_end) and (same_stage or same_artist):
                conflicts.append({
                    "type": "same_artist" if same_artist else "stage_overlap",
                    "day_index": _safe_int(row.get("day_index"), 0),
                    "stage_id": row.get("stage_id") if same_stage else None,
                    "artist_keys": [key, str(other.get("artist_key") or "")],
                    "entry_ids": [row.get("id"), other.get("id")],
                })
    return {
        "ok": not conflicts and not duplicate_artists,
        "conflicts": conflicts,
        "duplicate_artists": sorted(set(duplicate_artists)),
        "entry_count": len(entries),
        "changeover_minutes": SCHEDULE_CHANGEOVER_MINUTES,
        "model": FESTIVAL_SCHEDULE_VERSION,
    }


def _position_available(
    occupied: Sequence[Mapping[str, Any]],
    *,
    day_index: int,
    stage_id: str,
    start_minutes: int,
    duration_minutes: int,
    artist_key_value: str,
) -> bool:
    candidate_start, candidate_end = _blocked_interval(start_minutes, duration_minutes)
    for row in occupied:
        same_day = _safe_int(row.get("day_index"), 0) == int(day_index)
        if not same_day:
            continue
        row_start, row_end = _blocked_interval(row.get("start_minutes"), row.get("duration_minutes"))
        same_stage = str(row.get("stage_id") or "") == str(stage_id)
        same_artist = bool(artist_key_value) and str(row.get("artist_key") or "") == artist_key_value
        if (same_stage or same_artist) and _overlaps(candidate_start, candidate_end, row_start, row_end):
            return False
    return True


def _ordered_unique(values: Iterable[Any]) -> List[Any]:
    output: List[Any] = []
    for value in values:
        if value not in output:
            output.append(value)
    return output


def build_schedule(
    brand: Mapping[str, Any],
    lineup: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    year: int,
    event_week: int,
    existing_schedule: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    """Build a deterministic persisted schedule with interval-level integrity.

    Existing slots are preserved when they remain valid. Legacy schedules with
    overlapping sets are repaired deterministically instead of being trusted.
    """
    stages = brand_stages(brand)
    duration_days = max(1, min(7, _safe_int((brand.get("institutional_info") or {}).get("duration_days"), 3)))
    days = [
        {"index": index, "label": DAY_LABELS[index], "week": int(event_week), "year": int(year)}
        for index in range(duration_days)
    ]
    existing_by_key = {
        str(row.get("artist_key")): dict(row)
        for row in ((existing_schedule or {}).get("entries") or [])
        if row.get("artist_key")
    }
    entries: List[Dict[str, Any]] = []
    flattened = list(_flatten_lineup(lineup))
    work_items = sorted(
        enumerate(flattened),
        key=lambda item: (0 if artist_key(item[1][2]) in existing_by_key else 1, item[0]),
    )

    for original_order, (slot, index, row) in work_items:
        billing_order = original_order + 1
        key = artist_key(row)
        previous = existing_by_key.get(key) or {}
        preferred_stage = stages[_stage_index(slot, index, len(stages))]
        previous_stage = next((item for item in stages if item["id"] == previous.get("stage_id")), None)
        duration_minutes = max(20, _safe_int(
            row.get("duration_minutes") or row.get("set_duration_minutes") or previous.get("duration_minutes"),
            SLOT_DURATION.get(slot, 50),
        ))
        default_day = (index + _stable_int(brand.get("id"), year, slot, modulo=duration_days, salt="day")) % duration_days
        preferred_time = _minutes(SLOT_TIMES.get(slot, SLOT_TIMES["featured"])[index % len(SLOT_TIMES.get(slot, SLOT_TIMES["featured"]))])

        stage_candidates = _ordered_unique([
            previous_stage or preferred_stage,
            preferred_stage,
            *stages,
        ])
        day_candidates = _ordered_unique([
            max(0, min(duration_days - 1, _safe_int(previous.get("day_index"), default_day))),
            default_day,
            *range(duration_days),
        ])
        pooled_times = [_minutes(value) for value in SLOT_TIMES.get(slot, SLOT_TIMES["featured"])]
        start_candidates = _ordered_unique([
            _safe_int(previous.get("start_minutes"), preferred_time),
            preferred_time,
            *pooled_times,
            *range(13 * 60, 24 * 60, SCHEDULE_SEARCH_STEP_MINUTES),
        ])

        selected = None
        for day_index in day_candidates:
            for stage in stage_candidates:
                for start_minutes in start_candidates:
                    if _position_available(
                        entries, day_index=day_index, stage_id=str(stage["id"]),
                        start_minutes=start_minutes, duration_minutes=duration_minutes, artist_key_value=key,
                    ):
                        selected = (int(day_index), stage, int(start_minutes))
                        break
                if selected:
                    break
            if selected:
                break
        if not selected:
            raise ValueError(f"festival_schedule_capacity_exhausted:{brand.get('id')}:{year}:{key}")

        day_index, stage, start_minutes = selected
        end_minutes = start_minutes + duration_minutes
        entry = {
            "id": f"schedule:{brand.get('id')}:{year}:{key}",
            "artist_key": key,
            "artist_type": row.get("artist_type") or ("player" if row.get("is_player") else "npc"),
            "artist_id": row.get("artist_id"),
            "npc_id": row.get("npc_id"),
            "artist_name": row.get("artist_name") or row.get("name"),
            "is_player": bool(row.get("is_player")),
            "slot": slot,
            "billing_order": billing_order,
            "stage_id": stage["id"],
            "stage_name": stage["name"],
            "stage_color": stage["color"],
            "day_index": day_index,
            "day_label": days[day_index]["label"],
            "week": int(event_week),
            "year": int(year),
            "start_time": _format_minutes_12h(start_minutes),
            "start_minutes": start_minutes,
            "end_time": _format_minutes_12h(end_minutes),
            "end_minutes": end_minutes,
            "duration_minutes": duration_minutes,
            "changeover_minutes": SCHEDULE_CHANGEOVER_MINUTES,
            "status": "confirmed",
        }
        entries.append(entry)

    entries.sort(key=lambda row: (row["day_index"], row["start_minutes"], row["stage_id"], row["billing_order"]))
    schedule = {
        "version": FESTIVAL_SCHEDULE_VERSION,
        "brand_id": brand.get("id"),
        "year": int(year),
        "event_week": int(event_week),
        "days": days,
        "stages": stages,
        "entries": entries,
        "source": "festival_identity",
        "persistent": True,
        "changeover_minutes": SCHEDULE_CHANGEOVER_MINUTES,
    }
    integrity = schedule_integrity_report(schedule)
    if not integrity["ok"]:
        raise ValueError(f"festival_schedule_integrity_failed:{integrity['conflicts']}")
    schedule["integrity"] = integrity
    return schedule


def schedule_entry_for(schedule: Mapping[str, Any], row: Mapping[str, Any]) -> Dict[str, Any]:
    key = artist_key(row)
    return next((dict(item) for item in (schedule.get("entries") or []) if item.get("artist_key") == key), {})



def audience_contract(
    brand: Mapping[str, Any],
    *,
    schedule: Mapping[str, Any] | None = None,
    edition_result: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    """Return one canonical audience/capacity contract for every surface.

    ``daily_capacity`` is physical capacity for one public day.
    ``edition_capacity`` is the maximum admissions across all event days.
    ``projected_attendance`` is a pre-event projection, never media reach.
    ``realized_attendance`` only exists after an immutable edition result.
    ``media_reach`` is indirect/editorial reach and must never be labeled crowd.
    """
    truth = dict(brand.get("audience_truth") or {})
    info = dict(brand.get("institutional_info") or {})
    metrics = dict(brand.get("overview_metrics") or {})
    schedule = dict(schedule or {})
    edition_result = dict(edition_result or {})

    daily_capacity = max(1, _safe_int(truth.get("daily_capacity"), _safe_int(brand.get("capacity"), 1)))
    schedule_days = max(1, _safe_int(
        truth.get("schedule_days"),
        len(schedule.get("days") or []) or _safe_int(info.get("duration_days"), 1),
    ))
    weekend_count = max(1, _safe_int(truth.get("weekend_count"), 1))
    total_event_days = max(
        schedule_days,
        _safe_int(truth.get("total_event_days"), schedule_days * weekend_count),
    )
    edition_capacity = max(
        daily_capacity,
        _safe_int(truth.get("edition_capacity"), daily_capacity * total_event_days),
    )
    default_projection = int(round(edition_capacity * 0.86))
    projected_attendance = max(0, min(
        edition_capacity,
        _safe_int(
            truth.get("projected_attendance"),
            _safe_int(brand.get("projected_attendance"), min(_safe_int(brand.get("audience_total"), default_projection), edition_capacity)),
        ),
    ))
    if projected_attendance <= 0:
        projected_attendance = default_projection
    legacy_media_reach = max(
        projected_attendance,
        _safe_int(truth.get("media_reach"), _safe_int(brand.get("audience_total"), projected_attendance)),
    )
    realized_raw = edition_result.get("realized_attendance", edition_result.get("total_attendance"))
    realized_attendance = None if realized_raw in (None, "") else max(0, min(edition_capacity, _safe_int(realized_raw)))
    return {
        "version": FESTIVAL_AUDIENCE_TRUTH_VERSION,
        "daily_capacity": daily_capacity,
        "schedule_days": schedule_days,
        "weekend_count": weekend_count,
        "total_event_days": total_event_days,
        "edition_capacity": edition_capacity,
        "projected_attendance": projected_attendance,
        "realized_attendance": realized_attendance,
        "media_reach": legacy_media_reach,
        "international_reach": truth.get("international_reach") or metrics.get("international_reach") or "LOCAL",
        "labels": {
            "daily_capacity": "CAPACIDADE DIÁRIA",
            "edition_capacity": "CAPACIDADE DA EDIÇÃO",
            "projected_attendance": "PÚBLICO PROJETADO",
            "realized_attendance": "PÚBLICO REALIZADO",
            "media_reach": "ALCANCE DE MÍDIA",
        },
        "source": "festival_brand_catalog",
        "frontend_may_derive_schedule": False,
    }


def canonical_overview_metrics(brand: Mapping[str, Any], *, schedule: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    audience = audience_contract(brand, schedule=schedule)
    return {
        "projected_attendance": audience["projected_attendance"],
        "daily_capacity": audience["daily_capacity"],
        "edition_capacity": audience["edition_capacity"],
        "media_reach": audience["media_reach"],
        "international_reach": audience["international_reach"],
        "stage_count": len(brand_stages(brand)),
        "reach_label": audience["labels"]["projected_attendance"],
        "truth_model": FESTIVAL_AUDIENCE_TRUTH_VERSION,
        # Compatibility field: it now means projected physical attendance only.
        "edition_reach": audience["projected_attendance"],
    }

def institutional_brand_view(brand: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "contract_version": FESTIVAL_TRUTH_VERSION,
        "id": brand.get("id"),
        "name": brand.get("name"),
        "handle": brand.get("handle"),
        "city": brand.get("city"),
        "market": brand.get("market"),
        "country": brand.get("country"),
        "tier": _safe_int(brand.get("tier"), 1),
        "genres": list(brand.get("genres") or []),
        "identity": dict(brand.get("identity") or {}),
        "presentation": dict(brand.get("presentation") or {}),
        "stages": brand_stages(brand),
        "institutional_info": dict(brand.get("institutional_info") or {}),
        "institutional_history": dict(brand.get("institutional_history") or {}),
        "audience_truth": audience_contract(brand),
        "overview_metrics": canonical_overview_metrics(brand),
    }
