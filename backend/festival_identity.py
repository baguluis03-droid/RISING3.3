"""Festival Identity / Lineup / Media layer — Sprint 3.0B.

This module turns live events into persistent annual festival editions. It is
purely deterministic and offline: Core/Events Agent still decides eligibility,
while this layer owns festival brands, saved lineups, poster metadata and Space
profile metadata.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import core_reality_engine
import festival_truth_contract
import festival_booking_engine
import festival_performance_runtime
import festival_legacy_runtime
import monumentum_awards
from system_agents import npc_agent

# Legacy QA marker: 3.0C2-festival-worlds-identity-v1
FESTIVAL_IDENTITY_VERSION = "3.0D5.2B15C.1-monumentum-runtime-recovery-v1"
FESTIVAL_LINEUP_MODEL = "3.0D5.2B15B-monumentum-score-rotation-curation-v1"
FESTIVAL_MEDIA_MODEL = "3.0C2-festival-living-media-calendar-v2"
BASE_YEAR = 2026
ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / "data" / "festival_brands_v1.json"
ROSTER_PATH = ROOT / "data" / "npc_master_roster_v2.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def _stable_int(*parts: Any, modulo: int = 1000, salt: str = "festival") -> int:
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16], 16) % max(1, int(modulo))


def _load_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def catalog() -> Dict[str, Any]:
    return _load_json(CATALOG_PATH, {"version": "missing", "brands": []})


def brands() -> List[Dict[str, Any]]:
    return list(catalog().get("brands") or [])


def brand_by_id(brand_id: Any) -> Dict[str, Any]:
    return next((dict(row) for row in brands() if str(row.get("id")) == str(brand_id)), {})


def is_monumentum_brand(brand: Mapping[str, Any]) -> bool:
    return str(brand.get("special_event_type") or "") == "monumentum" or str(brand.get("id") or "") == "monument-music-festival"


def materialize_brand_for_year(brand: Mapping[str, Any], year: int) -> Dict[str, Any]:
    """Return the save-safe edition truth for a rotating/cadenced brand.

    Normal annual brands are returned unchanged. Monumentum keeps the stable
    technical id while its host, format, schedule length and lineup capacity
    are derived deterministically from the edition year.
    """
    row = copy.deepcopy(dict(brand or {}))
    if not is_monumentum_brand(row):
        return row
    first_year = _safe_int(row.get("first_edition_year"), 2028)
    cadence = max(1, _safe_int(row.get("cadence_years"), 4))
    edition_index = max(1, ((_safe_int(year, first_year) - first_year) // cadence) + 1)
    hosts = list(row.get("host_rotation") or [])
    host = dict(hosts[(edition_index - 1) % len(hosts)]) if hosts else {}
    awards_every = max(1, _safe_int(row.get("awards_every_editions"), 2))
    awards_edition = edition_index % awards_every == 0
    duration_days = 3 if awards_edition else 5
    lineup_counts = dict(row.get("lineup_counts_awards") if awards_edition else row.get("lineup_counts_normal") or {})
    projected_attendance = 500000 if awards_edition else _safe_int((row.get("audience_truth") or {}).get("projected_attendance"), 820000)
    edition_capacity = _safe_int(row.get("capacity"), 180000) * duration_days
    audience_truth = {
        **dict(row.get("audience_truth") or {}),
        "schedule_days": duration_days,
        "weekend_count": 1,
        "total_event_days": duration_days,
        "edition_capacity": edition_capacity,
        "projected_attendance": min(edition_capacity, projected_attendance),
    }
    info = copy.deepcopy(dict(row.get("institutional_info") or {}))
    info.update({
        "duration": "3 dias · Festival + Monumentum Awards" if awards_edition else "5 dias de festival",
        "duration_days": duration_days,
        "schedule_days": duration_days,
        "total_event_days": duration_days,
        "venue": host.get("venue") or info.get("venue") or "Monumentum City",
        "airport": host.get("airport") or info.get("airport"),
        "address": f"{host.get('city')}, {host.get('country')}" if host else info.get("address"),
    })
    climate = copy.deepcopy(dict(info.get("climate") or {}))
    climate["month"] = host.get("climate_month") or climate.get("month") or "MARÇO"
    info["climate"] = climate
    row.update({
        "city": host.get("city") or row.get("city"),
        "country": host.get("country") or row.get("country"),
        "market": host.get("market") or row.get("market"),
        "edition_year": int(year),
        "edition_index": edition_index,
        "edition_format": "festival_awards" if awards_edition else "festival",
        "awards_edition": awards_edition,
        "duration_days": duration_days,
        "lineup_counts": lineup_counts,
        "lineup_size_target": sum(max(0, _safe_int(value)) for value in lineup_counts.values()),
        "institutional_info": info,
        "audience_truth": audience_truth,
        "audience_total": audience_truth["projected_attendance"],
        "projected_attendance": audience_truth["projected_attendance"],
        "overview_metrics": {
            **dict(row.get("overview_metrics") or {}),
            "projected_attendance": audience_truth["projected_attendance"],
            "daily_capacity": audience_truth.get("daily_capacity"),
            "edition_capacity": audience_truth["edition_capacity"],
            "edition_reach": audience_truth["projected_attendance"],
        },
        "host": host,
        "awards_program": ({
            "version": "3.0D5.2B15C-monumentum-awards-program-v1",
            "enabled": True,
            "era_years": 8,
            "ceremony_day": 3,
            "vanguard_show_minutes": [60, 75],
            "separate_from_general_awards": True,
        } if awards_edition else {"enabled": False}),
    })
    return row


def monumentum_cycle_snapshot(brand: Mapping[str, Any], *, event_week: int, current_week: int) -> Dict[str, Any]:
    if not is_monumentum_brand(brand):
        return {}
    weeks_until = max(0, _safe_int(event_week) - _safe_int(current_week, 1))
    if weeks_until == 0:
        phase, label = "live", "MONUMENTUM WEEK"
    elif weeks_until <= 12:
        phase, label = "monumentum_year", "MONUMENTUM YEAR"
    elif weeks_until <= 52:
        phase, label = "qualification", "CORRIDA PELO CONVITE"
    elif weeks_until <= 104:
        phase, label = "construction", "CIDADE EM CONSTRUÇÃO"
    else:
        phase, label = "host_announced", "PAÍS-SEDE ANUNCIADO"
    return {
        "version": "3.0D5.2B15-monumentum-cycle-v1",
        "phase": phase,
        "phase_label": label,
        "weeks_until_event": weeks_until,
        "years_until_event": round(weeks_until / 52.0, 1),
        "is_monumentum_year": phase in {"monumentum_year", "live"},
        "planning_years": max(1, _safe_int(brand.get("planning_years"), 3)),
        "cadence_years": max(1, _safe_int(brand.get("cadence_years"), 4)),
        "global_broadcast": bool(brand.get("global_broadcast", True)),
        "host": dict(brand.get("host") or {}),
        "edition_format": brand.get("edition_format") or "festival",
        "awards_edition": bool(brand.get("awards_edition")),
    }


def festival_brand_truth_migration(
    stored_brand: Optional[Mapping[str, Any]],
    current_brand: Mapping[str, Any],
) -> Dict[str, Any]:
    """Return an additive, idempotent catalog-truth migration patch.

    Historical edition outcomes are never regenerated. Only the embedded brand
    snapshot and explicit migration metadata are refreshed when canonical
    institutional, stage or audience truth changes.
    """
    stored = dict(stored_brand or {})
    current = dict(current_brand or {})
    tracked_fields = ("presentation", "institutional_info", "institutional_history", "stages", "audience_truth", "overview_metrics")
    if all(stored.get(field) == current.get(field) for field in tracked_fields):
        return {}
    return {
        "brand": current,
        "audience_truth_migrated": True,
        "audience_truth_version": festival_truth_contract.FESTIVAL_AUDIENCE_TRUTH_VERSION,
        "festival_content_migrated": True,
        "festival_content_version": festival_truth_contract.FESTIVAL_CONTENT_VERSION,
    }


def roster() -> List[Dict[str, Any]]:
    payload = _load_json(ROSTER_PATH, {"artists": []})
    rows: List[Dict[str, Any]] = []
    for source in payload.get("artists", []):
        if not source.get("active_npc", True):
            continue
        row = dict(source)
        row.update(npc_agent.profile_runtime_fields(row))
        # Offline fallback used by deterministic tests and world-template
        # construction. Runtime editions receive the save-scoped NPC rows.
        row.setdefault("current_monthly_listeners", row.get("monthly_listeners_base"))
        row.setdefault("monthly_listeners", row.get("monthly_listeners_base"))
        row.setdefault("current_heat", row.get("current_heat_seed") or row.get("hype_base"))
        row.setdefault("popularity", row.get("popularity_base"))
        row.setdefault("regional_popularity", row.get("market_reach_initial") or {})
        rows.append(row)
    return rows


def game_year_for_week(week: int) -> int:
    return BASE_YEAR + max(0, (_safe_int(week, 1) - 1) // 52)


def _genre_norm(value: Any) -> str:
    text = str(value or "").strip().lower()
    if "hip" in text or "rap" in text or "trap" in text:
        return "hip-hop/rap"
    if "latin" in text or "reggaeton" in text:
        return "latin urban"
    if "elect" in text or "dance" in text or "house" in text:
        return "electronic"
    if "r&b" in text or "randb" in text:
        return "r&b"
    if "k-pop" in text or "kpop" in text:
        return "k-pop"
    if "rock" in text:
        return "rock"
    if "alt" in text or "indie" in text:
        return "alternative"
    if "pop" in text:
        return "pop"
    return text


def _genre_fit(npc: Mapping[str, Any], brand: Mapping[str, Any]) -> float:
    wanted = {_genre_norm(x) for x in (brand.get("genres") or []) if str(x).strip()}
    main_genre = _genre_norm(npc.get("main_genre"))
    secondary = {_genre_norm(x) for x in (npc.get("secondary_genres") or [])}
    npc_genres = {main_genre, *secondary}
    if not wanted or main_genre in wanted:
        return 100.0
    if wanted & secondary:
        return 78.0
    broad = {"pop", "r&b", "hip-hop/rap", "electronic", "rock", "alternative", "latin urban"}
    return 42.0 if (wanted & broad and npc_genres & broad) else 20.0


def _market_fit(npc: Mapping[str, Any], market: str) -> float:
    reach = npc.get("regional_popularity") or npc.get("market_reach_initial") or {}
    home = str(npc.get("home_market") or npc.get("market_group") or "")
    return min(100.0, _safe_float(reach.get(market), 0.0) + (20.0 if home == market else 0.0))


def _npc_score(npc: Mapping[str, Any], brand: Mapping[str, Any], *, slot: str, year: int) -> float:
    market_name = str(brand.get("market") or "USA")
    reality = core_reality_engine.get_npc_artist_reality_profile(npc, market=market_name)
    commercial = reality.get("commercial_power") or {}
    listeners = max(0.0, _safe_float(commercial.get("monthly_listeners")))
    listener_score = min(100.0, 11.0 * (0 if listeners <= 0 else __import__("math").log10(listeners + 1)))
    pop = _safe_float(npc.get("popularity") or npc.get("popularity_base"), 50)
    hype = _safe_float(npc.get("current_heat") or npc.get("hype"), 50)
    legacy = _safe_float(npc.get("legacy_score_seed") or npc.get("legacy_score"), 40)
    power = _safe_float(commercial.get("score"), 50)
    genre = _genre_fit(npc, brand)
    market = _market_fit(npc, market_name)
    jitter = _stable_int(npc.get("id"), brand.get("id"), year, slot, modulo=800, salt="lineup") / 100.0
    if slot == "vanguard":
        return power * .25 + pop * .10 + listener_score * .10 + legacy * .30 + hype * .07 + genre * .08 + market * .05 + _safe_float(npc.get("reputation"), 50) * .05 + jitter
    if slot == "headliner":
        return power * .32 + pop * .14 + listener_score * .13 + legacy * .14 + hype * .10 + genre * .09 + market * .08 + jitter
    if slot == "subheadliner":
        return power * .29 + pop * .13 + listener_score * .11 + hype * .15 + genre * .15 + market * .11 + legacy * .06 + jitter
    if slot == "featured":
        return power * .20 + pop * .10 + listener_score * .08 + hype * .22 + genre * .22 + market * .14 + legacy * .04 + jitter
    emerging_bonus = 15.0 if reality.get("base_tier") in {"emerging", "mid"} else 0.0
    return power * .10 + pop * .05 + listener_score * .05 + hype * .27 + genre * .28 + market * .17 + emerging_bonus + jitter


def _slot_eligible(npc: Mapping[str, Any], brand: Mapping[str, Any], slot: str) -> bool:
    if npc.get("is_background_artist") or npc.get("background_only"):
        return False
    reality = core_reality_engine.get_npc_artist_reality_profile(
        npc, market=str(brand.get("market") or "USA")
    )
    base_tier = str(reality.get("base_tier") or "mid")
    commercial = reality.get("commercial_power") or {}
    current_tier = str(commercial.get("tier") or "mid")
    power = _safe_float(commercial.get("score"))
    if slot == "vanguard":
        return base_tier in {"superstar", "legend"} and power >= 68 and _safe_float(npc.get("legacy_score_seed") or npc.get("legacy_score"), 0) >= 62
    if slot == "headliner":
        return current_tier in {"superstar", "headliner"} or (
            base_tier == "legend" and power >= 60
        )
    if slot == "subheadliner":
        return current_tier in {"established", "superstar", "headliner"} or base_tier in {"superstar", "legend"}
    if slot == "discovery":
        return base_tier in {"emerging", "mid"} and current_tier not in {"superstar", "headliner"}
    return True




def _monumentum_memory_profile(lineup_memory: Optional[Mapping[str, Any]], npc_id: str) -> Dict[str, Any]:
    memory = dict(lineup_memory or {})
    artist = dict((memory.get("artists") or {}).get(str(npc_id)) or {})
    editions = list(memory.get("editions") or [])
    last = dict(editions[-1]) if editions else {}
    return {
        "artist": artist,
        "appeared_last_edition": str(npc_id) in set(last.get("artist_ids") or []),
        "headlined_last_edition": str(npc_id) in set(last.get("headliner_ids") or []),
        "has_appeared": bool(artist),
        "has_been_vanguard": "vanguard" in set(artist.get("slots") or []),
        "appearances": _safe_int(artist.get("appearances"), 0),
    }


def monumentum_score_breakdown(
    npc: Mapping[str, Any],
    brand: Mapping[str, Any],
    *,
    slot: str,
    year: int,
    lineup_memory: Optional[Mapping[str, Any]] = None,
    monumentum_curation: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministic Monumentum invitation score with explicit curation signals."""
    base = _npc_score(npc, brand, slot=slot, year=year)
    npc_id = str(npc.get("id") or "")
    profile = _monumentum_memory_profile(lineup_memory, npc_id)
    host_market = str(brand.get("market") or "")
    artist_market = str(npc.get("home_market") or npc.get("market_group") or "")
    host_representation = artist_market == host_market
    delta = 0.0
    reasons: List[str] = []
    if profile["appeared_last_edition"]:
        delta -= 18.0
        reasons.append("Participou da edição quadrienal anterior")
    if profile["headlined_last_edition"] and slot == "headliner":
        delta -= 36.0
        reasons.append("Rotação rígida impede domínio consecutivo da headline")
    if profile["appearances"] >= 3:
        delta -= min(18.0, (profile["appearances"] - 2) * 5.0)
        reasons.append("Recorrência histórica exige espaço para novos nomes")
    if not profile["has_appeared"]:
        delta += 6.0
        reasons.append("Estreia no Monumentum recebe valor de renovação")
    if host_representation:
        delta += 8.0 if slot in {"subheadliner", "featured", "discovery"} else 3.0
        reasons.append("Representação qualificada do país-sede")
    blocked = bool(
        (slot == "headliner" and profile["headlined_last_edition"])
        or (slot == "vanguard" and profile["has_been_vanguard"])
    )
    if slot == "vanguard" and profile["has_been_vanguard"]:
        reasons.append("O título Vanguard não se repete para o mesmo artista")
    return {
        "version": FESTIVAL_LINEUP_MODEL,
        "base_score": round(base, 2),
        "curation_delta": round(delta, 2),
        "final_score": round(base + delta, 2),
        "blocked": blocked,
        "host_representation": host_representation,
        "monumentum_debut": not profile["has_appeared"],
        "memory": profile,
        "reasons": reasons or ["Pontuação atual sem ajuste histórico"],
    }


def monumentum_lineup_policy(brand: Mapping[str, Any]) -> Dict[str, int]:
    awards = bool(brand.get("awards_edition"))
    target = max(1, _safe_int(brand.get("lineup_size_target"), 12 if awards else 24))
    return {
        "target": target,
        "host_minimum": 2 if awards else 3,
        "host_maximum": 4 if awards else 6,
        "debut_minimum": 4 if awards else 8,
        "genre_maximum": 4 if awards else 8,
        "headliner_repeat_cooldown_editions": 1,
    }


def monumentum_lineup_audit(brand: Mapping[str, Any], lineup: Mapping[str, Any]) -> Dict[str, Any]:
    policy = monumentum_lineup_policy(brand)
    rows = [dict(row) for slot in ("vanguard", "headliner", "subheadliner", "featured", "discovery") for row in list(lineup.get(slot) or [])]
    genre_counts: Dict[str, int] = {}
    for row in rows:
        genre = _genre_norm(row.get("genre"))
        genre_counts[genre] = genre_counts.get(genre, 0) + 1
    host_count = sum(1 for row in rows if bool((row.get("monumentum_curation") or {}).get("host_representation")))
    debut_count = sum(1 for row in rows if bool((row.get("monumentum_curation") or {}).get("monumentum_debut")))
    headliner_ids = [str(row.get("npc_id") or "") for row in lineup.get("headliner") or []]
    return {
        "version": FESTIVAL_LINEUP_MODEL,
        "target": policy["target"],
        "selected": len(rows),
        "host_count": host_count,
        "host_minimum": policy["host_minimum"],
        "host_maximum": policy["host_maximum"],
        "debut_count": debut_count,
        "debut_minimum": policy["debut_minimum"],
        "genre_counts": genre_counts,
        "genre_maximum": policy["genre_maximum"],
        "headliner_ids": headliner_ids,
        "ok": (
            len(rows) == policy["target"]
            and host_count >= min(policy["host_minimum"], len(rows))
            and host_count <= policy["host_maximum"]
            and debut_count >= min(policy["debut_minimum"], len(rows))
            and all(value <= policy["genre_maximum"] for value in genre_counts.values())
        ),
    }

def _entry(
    npc: Mapping[str, Any],
    slot: str,
    order: int,
    brand: Mapping[str, Any],
    *,
    year: int,
    event_week: int,
    booking_number: int,
    booking_constraints: Mapping[str, Any],
    booking_score: float,
    lineup_memory: Optional[Mapping[str, Any]] = None,
    monumentum_curation: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    reality = core_reality_engine.get_npc_artist_reality_profile(
        npc, market=str(brand.get("market") or "USA")
    )
    commercial = reality.get("commercial_power") or {}
    snapshot = festival_booking_engine.core_booking_snapshot(
        npc, brand, slot=slot, year=year, event_week=event_week,
        booking_number=booking_number,
    )
    return {
        "artist_type": "npc",
        "npc_id": npc.get("id"),
        "artist_name": npc.get("display_name") or npc.get("dev_name") or npc.get("slug"),
        "name": npc.get("display_name") or npc.get("dev_name") or npc.get("slug"),
        "slot": slot,
        "order": order,
        "genre": npc.get("main_genre"),
        "market": npc.get("home_market") or npc.get("market_group"),
        "avatar_url": npc.get("avatar_external_url") or npc.get("avatar_asset"),
        "is_player": False,
        "base_tier": reality.get("base_tier"),
        "commercial_tier": commercial.get("tier"),
        "commercial_power_score": commercial.get("score"),
        "booking_score": round(float(booking_score), 2),
        "booking_reasons": list(commercial.get("reasons") or []),
        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "lineup_memory_model": festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
        "lineup_memory_adjustment": dict(lineup_memory or {}),
        "monumentum_curation": dict(monumentum_curation or {}),
        "booking_snapshot": snapshot,
        "booking_constraints": dict(booking_constraints or {}),
        "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "booking_model": festival_booking_engine.FESTIVAL_BOOKING_MODEL,
        "calendar_conflict_checked": True,
        "annual_load_at_booking": booking_number,
        "artist_reality_contract_version": reality.get("version"),
    }


def build_lineup(
    brand: Mapping[str, Any],
    *,
    year: int,
    event_week: int = 0,
    annual_load: Dict[str, int] | None = None,
    booking_state: Optional[Dict[str, Any]] = None,
    artists: Optional[Sequence[Mapping[str, Any]]] = None,
    edition_id: Optional[str] = None,
    lineup_memory: Optional[Mapping[str, Any]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    annual_load = annual_load if annual_load is not None else {}
    booking_state = booking_state if booking_state is not None else festival_booking_engine.new_booking_state(year)
    all_npcs = [dict(row) for row in (artists or roster())]
    used: set[str] = set()
    configured_counts = dict(brand.get("lineup_counts") or {})
    counts = configured_counts or {"headliner": 3 if _safe_int(brand.get("tier"), 4) >= 5 else 2, "subheadliner": 6, "featured": 9, "discovery": 10}
    ordered_slots = [slot for slot in ("vanguard", "headliner", "subheadliner", "featured", "discovery") if slot in counts]
    lineup: Dict[str, List[Dict[str, Any]]] = {}
    monumentum = is_monumentum_brand(brand)
    policy = monumentum_lineup_policy(brand) if monumentum else {}
    selected_host = 0
    selected_debut = 0
    selected_genres: Dict[str, int] = {}

    for slot in ordered_slots:
        count = max(0, _safe_int(counts.get(slot), 0))
        rows: List[Dict[str, Any]] = []
        for _ in range(count):
            candidates = []
            for npc in all_npcs:
                npc_id = str(npc.get("id") or "")
                if not npc_id or npc_id in used:
                    continue
                constraints = festival_booking_engine.booking_constraints(
                    booking_state, npc_id=npc_id, event_week=int(event_week), slot=slot,
                )
                if not constraints.get("allowed") or not _slot_eligible(npc, brand, slot):
                    continue
                memory_adjustment = festival_legacy_runtime.lineup_memory_adjustment(
                    npc_id, slot=slot, memory=lineup_memory, current_year=int(year),
                )
                raw_score = _npc_score(npc, brand, slot=slot, year=year)
                curation: Dict[str, Any] = {}
                blocked = bool(memory_adjustment.get("blocked"))
                final_score = raw_score - _safe_float(constraints.get("score_penalty"), 0.0) + _safe_float(memory_adjustment.get("score_delta"), 0.0)
                genre = _genre_norm(npc.get("main_genre"))
                if monumentum:
                    curation = monumentum_score_breakdown(npc, brand, slot=slot, year=year, lineup_memory=lineup_memory)
                    final_score = _safe_float(curation.get("final_score")) - _safe_float(constraints.get("score_penalty"), 0.0)
                    blocked = blocked or bool(curation.get("blocked"))
                    remaining_total = max(1, policy["target"] - len(used))
                    if selected_host < policy["host_minimum"] and curation.get("host_representation"):
                        final_score += 20.0 if remaining_total <= policy["host_minimum"] - selected_host + 3 else 10.0
                    if selected_host >= policy["host_maximum"] and curation.get("host_representation"):
                        blocked = True
                        curation = {**curation, "host_cap_blocked": True}
                    if selected_debut < policy["debut_minimum"] and curation.get("monumentum_debut"):
                        final_score += 14.0
                    if selected_genres.get(genre, 0) >= policy["genre_maximum"]:
                        blocked = True
                        curation = {**curation, "genre_cap_blocked": True}
                candidates.append((final_score, blocked, npc, constraints, memory_adjustment, curation, genre))
            candidates.sort(key=lambda item: (item[1], -item[0], str(item[2].get("display_name") or "")))
            if not candidates:
                break
            score, blocked, npc, constraints, memory_adjustment, curation, genre = candidates[0]
            # Hard-blocked Monumentum candidates never enter unless no unblocked option exists.
            if blocked and monumentum and any(not item[1] for item in candidates):
                score, blocked, npc, constraints, memory_adjustment, curation, genre = next(item for item in candidates if not item[1])
            npc_id = str(npc.get("id") or "")
            used.add(npc_id)
            registered = festival_booking_engine.register_booking(
                booking_state, npc_id=npc_id, festival_id=str(brand.get("id") or "festival"),
                edition_id=edition_id, event_week=int(event_week), slot=slot,
            )
            booking_number = _safe_int(registered.get("total"), 1)
            annual_load[npc_id] = booking_number
            if monumentum:
                selected_host += int(bool(curation.get("host_representation")))
                selected_debut += int(bool(curation.get("monumentum_debut")))
                selected_genres[genre] = selected_genres.get(genre, 0) + 1
            rows.append(_entry(
                npc, slot, len(rows) + 1, brand, year=year, event_week=int(event_week),
                booking_number=booking_number, booking_constraints=constraints, booking_score=score,
                lineup_memory=memory_adjustment, monumentum_curation=curation,
            ))
        lineup[slot] = rows
    return lineup

def _names(lineup: Mapping[str, Sequence[Mapping[str, Any]]], slot: str, limit: int) -> List[str]:
    return [str(x.get("artist_name") or x.get("name") or "?") for x in list(lineup.get(slot) or [])[:limit]]


def poster_from_lineup(brand: Mapping[str, Any], *, year: int, event_week: int, lineup: Mapping[str, Any]) -> Dict[str, Any]:
    visual = dict(brand.get("identity") or {})
    all_names: List[str] = []
    for slot in ("vanguard", "headliner", "subheadliner", "featured", "discovery"):
        all_names.extend(_names(lineup, slot, 99))
    return {
        "version": "3.0B-festival-poster-v1",
        "festival_name": brand.get("name"),
        "title": brand.get("name"),
        "edition_year": year,
        "edition_label": f"EDIÇÃO {year}",
        "location_label": f"{brand.get('city')} · {brand.get('market')}",
        "date_label": f"SEMANA {event_week}",
        "tagline": f"{brand.get('name')} anuncia lineup oficial da edição {year}.",
        "vanguard": _names(lineup, "vanguard", 1),
        "headliners": _names(lineup, "headliner", 5),
        "subheadliners": _names(lineup, "subheadliner", 8),
        "featured": _names(lineup, "featured", 12),
        "discovery": _names(lineup, "discovery", 12),
        "all_artist_names": all_names,
        "primary": visual.get("primary") or "#7B3CFF",
        "secondary": visual.get("secondary") or "#FF3DA5",
        "accent": visual.get("accent") or "#FFFFFF",
        "mood": visual.get("mood") or "festival",
        "brand_note": "Identidade visual original do jogo; nenhum logotipo oficial é reproduzido.",
    }


def _event_week_for_brand(brand: Mapping[str, Any], *, current_week: int) -> tuple[int, int]:
    start, end = list(brand.get("week_window") or [26, 27])[:2]
    current_week = _safe_int(current_week, 1)
    current_year = game_year_for_week(current_week)
    cadence = max(1, _safe_int(brand.get("cadence_years"), 1))
    first_year = _safe_int(brand.get("first_edition_year"), BASE_YEAR)
    if cadence > 1:
        if current_year <= first_year:
            event_year = first_year
        else:
            elapsed = current_year - first_year
            event_year = first_year + ((elapsed + cadence - 1) // cadence) * cadence
        edition_index = max(0, (event_year - first_year) // cadence)
        week_of_year = _safe_int(start, 26) + _stable_int(brand.get("id"), edition_index, modulo=max(1, _safe_int(end, start) - _safe_int(start, start) + 1), salt="event-week")
        event_week = (event_year - BASE_YEAR) * 52 + week_of_year
        if event_week < current_week:
            event_year += cadence
            edition_index += 1
            week_of_year = _safe_int(start, 26) + _stable_int(brand.get("id"), edition_index, modulo=max(1, _safe_int(end, start) - _safe_int(start, start) + 1), salt="event-week")
            event_week = (event_year - BASE_YEAR) * 52 + week_of_year
        return event_year, event_week
    year_index = max(0, (current_week - 1) // 52)
    week_of_year = _safe_int(start, 26) + _stable_int(brand.get("id"), year_index, modulo=max(1, _safe_int(end, start) - _safe_int(start, start) + 1), salt="event-week")
    event_week = year_index * 52 + week_of_year
    if event_week < current_week:
        year_index += 1
        week_of_year = _safe_int(start, 26) + _stable_int(brand.get("id"), year_index, modulo=max(1, _safe_int(end, start) - _safe_int(start, start) + 1), salt="event-week")
        event_week = year_index * 52 + week_of_year
    return BASE_YEAR + year_index, event_week


async def ensure_year_editions(db, artist_id: str, *, week: int) -> Dict[str, Any]:
    current_week = _safe_int(week, 1)
    editions: List[Dict[str, Any]] = []
    runtime_npcs = await db.npc_artists.find(
        {
            "artist_id": artist_id,
            "is_background_artist": {"$ne": True},
            "background_only": {"$ne": True},
        },
        {"_id": 0},
    ).to_list(400)
    lineup_artists: Sequence[Mapping[str, Any]] = runtime_npcs or roster()
    npc_by_id = {str(row.get("id")): dict(row) for row in lineup_artists if row.get("id")}
    prior_history_rows = await db.festival_edition_history.find(
        {"artist_id": artist_id}, {"_id": 0},
    ).sort("event_week", 1).to_list(500)
    history_by_brand: Dict[str, List[Dict[str, Any]]] = {}
    for history_row in prior_history_rows:
        history_by_brand.setdefault(str(history_row.get("brand_id") or "festival"), []).append(dict(history_row))

    plans: List[Dict[str, Any]] = []
    for base_brand in brands():
        year, event_week = _event_week_for_brand(base_brand, current_week=current_week)
        brand = materialize_brand_for_year(base_brand, year)
        plans.append({
            "brand": brand,
            "year": year,
            "event_week": event_week,
            "edition_id": f"festival-edition:{brand.get('id')}:{year}",
        })
    plans.sort(key=lambda row: (row["year"], row["event_week"], str((row["brand"] or {}).get("id"))))

    existing_by_id: Dict[str, Dict[str, Any]] = {}
    for plan in plans:
        existing = await db.festival_editions.find_one(
            {"artist_id": artist_id, "id": plan["edition_id"]}, {"_id": 0}
        )
        if existing:
            existing_by_id[str(plan["edition_id"])] = existing

    booking_states: Dict[int, Dict[str, Any]] = {}
    # Existing saved lineups are authoritative. Register and backfill them first
    # so new editions cannot create conflicts against already-announced truth.
    for plan in plans:
        existing = existing_by_id.get(str(plan["edition_id"]))
        if not existing:
            continue
        brand = plan["brand"]
        year = _safe_int(existing.get("year"), plan["year"])
        event_week = _safe_int(existing.get("event_week"), plan["event_week"])
        state = booking_states.setdefault(year, festival_booking_engine.new_booking_state(year))
        lineup = festival_booking_engine.enrich_existing_lineup(
            existing.get("lineup") or {},
            brand=brand,
            year=year,
            event_week=event_week,
            npc_by_id=npc_by_id,
            booking_state=state,
            edition_id=str(existing.get("id") or plan["edition_id"]),
        )
        schedule = existing.get("schedule") or festival_truth_contract.build_schedule(
            brand, lineup, year=year, event_week=event_week
        )
        updates: Dict[str, Any] = {}
        if lineup != (existing.get("lineup") or {}):
            updates["lineup"] = lineup
        if not existing.get("schedule") or str((existing.get("schedule") or {}).get("version")) != festival_truth_contract.FESTIVAL_SCHEDULE_VERSION:
            updates["schedule"] = schedule
        updates.update(festival_brand_truth_migration(existing.get("brand") or {}, brand))
        if str(existing.get("booking_integration_version")) != festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION:
            updates["booking_integration_version"] = festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION
            updates["booking_model"] = festival_booking_engine.FESTIVAL_BOOKING_MODEL
            updates["lineup_core_snapshot_locked"] = True
        if str(existing.get("festival_legacy_version")) != festival_legacy_runtime.FESTIVAL_LEGACY_VERSION:
            updates["festival_legacy_version"] = festival_legacy_runtime.FESTIVAL_LEGACY_VERSION
            updates["lineup_memory_model"] = festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL
        if is_monumentum_brand(brand):
            stored_awards = dict(existing.get("monumentum_awards") or {})
            expected_active = bool(brand.get("awards_edition"))
            needs_awards_refresh = (
                str(stored_awards.get("version") or "") != monumentum_awards.MONUMENTUM_AWARDS_VERSION
                or bool(stored_awards.get("active")) != expected_active
            )
            if needs_awards_refresh:
                prior_awards = [
                    dict((row.get("monumentum_awards") or (row.get("edition_result") or {}).get("monumentum_awards") or {}))
                    for row in history_by_brand.get(str(brand.get("id") or "festival"), [])
                    if (row.get("monumentum_awards") or (row.get("edition_result") or {}).get("monumentum_awards"))
                ]
                preferred_vanguard_id = str((((lineup.get("vanguard") or [{}])[0]).get("npc_id") or ""))
                updates["monumentum_awards"] = monumentum_awards.build_awards_edition(
                    brand,
                    edition_year=year,
                    artists=lineup_artists,
                    era_records=[],
                    prior_awards=prior_awards,
                    preferred_vanguard_artist_id=preferred_vanguard_id or None,
                )
        if updates:
            updates.update({
                "festival_identity_version": FESTIVAL_IDENTITY_VERSION,
                "lineup_model": FESTIVAL_LINEUP_MODEL,
                "updated_at": _now_iso(),
            })
            await db.festival_editions.update_one(
                {"artist_id": artist_id, "id": plan["edition_id"]}, {"$set": updates}
            )
            existing = {**existing, **updates}
        editions.append(existing)

    for plan in plans:
        if str(plan["edition_id"]) in existing_by_id:
            continue
        brand = plan["brand"]
        year = int(plan["year"])
        event_week = int(plan["event_week"])
        edition_id = str(plan["edition_id"])
        state = booking_states.setdefault(year, festival_booking_engine.new_booking_state(year))
        annual_load = {npc_id: _safe_int(row.get("total"), 0) for npc_id, row in (state.get("artists") or {}).items()}
        brand_history = [
            row for row in history_by_brand.get(str(brand.get("id") or "festival"), [])
            if _safe_int(row.get("year"), 0) < year
        ]
        lineup_memory = festival_legacy_runtime.build_lineup_memory(
            brand_history,
            current_year=year,
        )
        lineup = build_lineup(
            brand,
            year=year,
            event_week=event_week,
            annual_load=annual_load,
            booking_state=state,
            artists=lineup_artists,
            edition_id=edition_id,
            lineup_memory=lineup_memory,
        )
        schedule = festival_truth_contract.build_schedule(brand, lineup, year=year, event_week=event_week)
        poster = poster_from_lineup(brand, year=year, event_week=event_week, lineup=lineup)
        monumentum_awards_record: Dict[str, Any] = {}
        if is_monumentum_brand(brand):
            prior_awards = [
                dict((row.get("monumentum_awards") or (row.get("edition_result") or {}).get("monumentum_awards") or {}))
                for row in brand_history
                if (row.get("monumentum_awards") or (row.get("edition_result") or {}).get("monumentum_awards"))
            ]
            preferred_vanguard_id = str((((lineup.get("vanguard") or [{}])[0]).get("npc_id") or ""))
            monumentum_awards_record = monumentum_awards.build_awards_edition(
                brand,
                edition_year=year,
                artists=lineup_artists,
                era_records=[],
                prior_awards=prior_awards,
                preferred_vanguard_artist_id=preferred_vanguard_id or None,
            )
        identity = dict(brand.get("identity") or {})
        profile = {
            "artist_id": artist_id,
            "id": f"festival:{brand.get('id')}",
            "owner_type": "festival",
            "profile_type": "festival_official",
            "account_type": "festival_official",
            "display_name": brand.get("name"),
            "handle": "@" + str(brand.get("handle") or brand.get("id")).replace(" ", "").lower(),
            "bio": f"Perfil oficial de {brand.get('name')} no Space. Lineup, headliners, bastidores e recap anual.",
            "verified": True,
            "followers": max(100000, _safe_int(brand.get("capacity"), 10000) * 16),
            "country": brand.get("country"),
            "city": brand.get("city"),
            "market": brand.get("market"),
            "primary_color": identity.get("primary") or "#7B3CFF",
            "secondary_color": identity.get("secondary") or "#FF3DA5",
            "banner_gradient": [identity.get("primary") or "#7B3CFF", identity.get("secondary") or "#FF3DA5"],
            "visual_world": {
                "mood": identity.get("mood") or "festival",
                "primary": identity.get("primary") or "#7B3CFF",
                "secondary": identity.get("secondary") or "#FF3DA5",
                "accent": identity.get("accent") or "#FFFFFF",
                "hero_key": identity.get("local_hero_key"),
                "motion_policy": "lightweight_opacity_translate_only",
            },
            "festival_identity_version": FESTIVAL_IDENTITY_VERSION,
            "updated_at": _now_iso(),
        }
        edition = {
            "artist_id": artist_id,
            "id": edition_id,
            "festival_identity_version": FESTIVAL_IDENTITY_VERSION,
            "truth_contract_version": festival_truth_contract.FESTIVAL_TRUTH_VERSION,
            "lineup_model": FESTIVAL_LINEUP_MODEL,
            "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "lineup_memory_model": festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
            "lineup_memory_snapshot": {
                "version": lineup_memory.get("version"),
                "model": lineup_memory.get("model"),
                "lookback_editions": lineup_memory.get("lookback_editions"),
                "current_year": lineup_memory.get("current_year"),
            },
            "media_model": FESTIVAL_MEDIA_MODEL,
            "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
            "booking_model": festival_booking_engine.FESTIVAL_BOOKING_MODEL,
            "lineup_core_snapshot_locked": True,
            "lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
            "lifecycle_state": "announced",
            "is_active": True,
            "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
            "brand": brand,
            "profile": profile,
            "year": year,
            "event_week": event_week,
            "lineup": lineup,
            "schedule": schedule,
            "poster": poster,
            "annual": not is_monumentum_brand(brand),
            "canonical_event": bool(brand.get("canonical_event")),
            "special_event_type": brand.get("special_event_type"),
            "monumentum": monumentum_cycle_snapshot(brand, event_week=event_week, current_week=current_week),
            "monumentum_lineup_audit": monumentum_lineup_audit(brand, lineup) if is_monumentum_brand(brand) else {},
            "monumentum_awards": monumentum_awards_record,
            "status": "announced",
            "created_week": current_week,
            "created_at": _now_iso(),
        }
        await db.festival_profiles.update_one({"artist_id": artist_id, "id": profile["id"]}, {"$set": profile}, upsert=True)
        await db.festival_editions.update_one({"artist_id": artist_id, "id": edition_id}, {"$set": edition}, upsert=True)
        editions.append(edition)

    editions.sort(key=lambda row: (_safe_int(row.get("event_week"), 0), str(row.get("id") or "")))
    booking_audit = festival_booking_engine.audit_booking_calendar(editions)
    years = sorted({_safe_int(row.get("year"), 0) for row in editions if row.get("year") is not None})
    for year in years:
        year_editions = [row for row in editions if _safe_int(row.get("year"), 0) == year]
        year_audit = festival_booking_engine.audit_booking_calendar(year_editions)
        await db.festival_booking_calendars.update_one(
            {"artist_id": artist_id, "year": year},
            {"$set": {
                "artist_id": artist_id,
                "year": year,
                "version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
                "model": festival_booking_engine.FESTIVAL_BOOKING_MODEL,
                "audit": year_audit,
                "edition_ids": [row.get("id") for row in year_editions],
                "updated_at": _now_iso(),
            }},
            upsert=True,
        )
    return {
        "version": FESTIVAL_IDENTITY_VERSION,
        "truth_contract_version": festival_truth_contract.FESTIVAL_TRUTH_VERSION,
        "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "festival_lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
        "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "lineup_variety_model": festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
        "booking_audit": booking_audit,
        "editions": editions,
    }

def edition_to_event(edition: Mapping[str, Any], artist_id: str, *, current_week: int) -> Dict[str, Any]:
    stored_brand = dict(edition.get("brand") or {})
    edition_year = _safe_int(edition.get("year"), game_year_for_week(_safe_int(edition.get("event_week"), current_week)))
    current_brand_base = next((dict(row) for row in brands() if str(row.get("id")) == str(stored_brand.get("id"))), {})
    current_brand = materialize_brand_for_year(current_brand_base, edition_year) if current_brand_base else {}
    brand = {**stored_brand, **current_brand}
    brand["identity"] = {**dict(stored_brand.get("identity") or {}), **dict(current_brand.get("identity") or {})}
    visual = dict(brand.get("identity") or {})
    event_week = _safe_int(edition.get("event_week"), _safe_int(current_week, 1) + 6)
    schedule = dict(edition.get("schedule") or {})
    lineup_source = edition.get("lineup") or {}
    lineup = {
        str(slot): [dict(row) for row in (rows or []) if isinstance(row, Mapping)]
        for slot, rows in lineup_source.items()
    } if isinstance(lineup_source, Mapping) else {}
    audience_truth = festival_truth_contract.audience_contract(
        brand, schedule=schedule, edition_result=edition.get("edition_result") or {}
    )
    overview_metrics = festival_truth_contract.canonical_overview_metrics(brand, schedule=schedule)
    return {
        "id": f"evt-{artist_id}-{brand.get('id')}-{edition.get('year')}",
        "artist_id": artist_id,
        "template_id": f"festival-brand:{brand.get('id')}",
        "catalog_version": catalog().get("version"),
        "events_system_version": "3.0D5-festival-legacy-multi-year-hardening-v1",
        "event_type": "festival",
        "tier": _safe_int(brand.get("tier"), 4),
        "name": brand.get("name"),
        "venue_name": f"{brand.get('city')} Festival Grounds",
        "market": brand.get("market"),
        "festival_city": brand.get("city"),
        "event_week": event_week,
        "application_deadline_week": max(_safe_int(current_week, 1), event_week - 6),
        "capacity": audience_truth["daily_capacity"],
        "daily_capacity": audience_truth["daily_capacity"],
        "edition_capacity": audience_truth["edition_capacity"],
        "projected_attendance": audience_truth["projected_attendance"],
        "media_reach": audience_truth["media_reach"],
        "audience_truth": audience_truth,
        "stage_count": len(festival_truth_contract.brand_stages(brand)),
        "overview_metrics": overview_metrics,
        "guarantee": _safe_int(brand.get("guarantee"), 50000),
        "application_fee": _safe_int(brand.get("application_fee"), 0),
        "production_cost": _safe_int(brand.get("production_cost"), 20000),
        "energy_cost": _safe_int(brand.get("energy_cost"), 35),
        "min_stage_index": _safe_int(brand.get("min_stage_index"), 4),
        "application_threshold": _safe_float(brand.get("application_threshold"), 75),
        "invite_threshold": _safe_float(brand.get("invite_threshold"), 85),
        "accepts_applications": bool(brand.get("accepts_applications", False)),
        "invite_only": bool(brand.get("invite_only", True)),
        "official_festival": True,
        "festival_scale": brand.get("festival_scale"),
        "reach_scope": brand.get("reach_scope"),
        "prestige_label": brand.get("prestige_label"),
        "discovery_featured": bool(brand.get("discovery_featured", False)),
        "visual": visual,
        "season": max(0, (_safe_int(current_week, 1) - 1) // 4),
        "annual_festival": not is_monumentum_brand(brand),
        "canonical_event": bool(brand.get("canonical_event")),
        "special_event_type": brand.get("special_event_type"),
        "monumentum": monumentum_cycle_snapshot(brand, event_week=event_week, current_week=current_week),
        "monumentum_awards": dict(edition.get("monumentum_awards") or {}),
        "booking_integration_version": edition.get("booking_integration_version") or festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "booking_model": edition.get("booking_model") or festival_booking_engine.FESTIVAL_BOOKING_MODEL,
        "lineup_core_snapshot_locked": bool(edition.get("lineup_core_snapshot_locked", True)),
        "festival_performance_runtime_version": edition.get("festival_performance_runtime_version") or festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "festival_lifecycle_version": edition.get("lifecycle_version") or festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
        "festival_legacy_version": edition.get("festival_legacy_version") or festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "lineup_memory_model": edition.get("lineup_memory_model") or festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
        "lineup_memory_snapshot": dict(edition.get("lineup_memory_snapshot") or {}),
        "festival_edition_id": edition.get("id"),
        "festival_profile_id": (edition.get("profile") or {}).get("id"),
        "festival": {
            "brand_id": brand.get("id"),
            "display_name": brand.get("name"),
            "handle": (edition.get("profile") or {}).get("handle"),
            "profile_id": (edition.get("profile") or {}).get("id"),
            "city": brand.get("city"),
            "market": brand.get("market"),
            "edition_year": edition.get("year"),
            "identity_version": FESTIVAL_IDENTITY_VERSION,
            "media_model": FESTIVAL_MEDIA_MODEL,
            "legacy_version": edition.get("festival_legacy_version") or festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "lineup_memory_model": edition.get("lineup_memory_model") or festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
            "visual": visual,
            "lineup": lineup,
            "schedule": schedule,
            "audience_truth": audience_truth,
            "poster": edition.get("poster") or {},
            "media_plan": (["host_announcement", "construction_updates", "qualification_cycle", "lineup_reveal", "monumentum_year", "festival_week", "recap"] if is_monumentum_brand(brand) else ["lineup_reveal", "countdown_4_weeks", "festival_week", "player_confirmed", "recap"]),
            "canonical_event": bool(brand.get("canonical_event")),
            "special_event_type": brand.get("special_event_type"),
            "monumentum": monumentum_cycle_snapshot(brand, event_week=event_week, current_week=current_week),
            "monumentum_lineup_audit": monumentum_lineup_audit(brand, lineup) if is_monumentum_brand(brand) else {},
            "monumentum_awards": dict(edition.get("monumentum_awards") or {}),
        },
        "lineup": lineup,
        "schedule": schedule,
        "poster": edition.get("poster") or {},
        "created_week": _safe_int(current_week, 1),
        "created_at": _now_iso(),
    }


def add_player_to_lineup(event: Mapping[str, Any], artist: Mapping[str, Any]) -> Dict[str, Any]:
    festival = dict(event.get("festival") or {})
    if not festival:
        return {}
    lineup = {k: [dict(x) for x in v] for k, v in (event.get("lineup") or festival.get("lineup") or {}).items()}
    if not any(row.get("is_player") for rows in lineup.values() for row in rows):
        billing = str(event.get("billing") or "Opening Slot")
        bucket = "headliner" if billing == "Headliner" else "subheadliner" if billing in {"Main Stage", "Featured Set"} else "featured" if billing == "Rising Stage" else "discovery"
        lineup.setdefault(bucket, [])
        lineup[bucket] = [{
            "artist_type": "player",
            "artist_id": artist.get("id"),
            "artist_name": artist.get("stage_name") or "Você",
            "name": artist.get("stage_name") or "Você",
            "slot": bucket,
            "order": 0,
            "genre": artist.get("primary_genre") or "Pop",
            "market": artist.get("home_market") or "USA",
            "is_player": True,
            "duration_minutes": _safe_int(event.get("set_duration_minutes"), 0) or None,
        }] + [row for row in lineup.get(bucket, []) if not row.get("is_player")]
    brand_id = festival.get("brand_id") or (event.get("brand") or {}).get("id")
    stored_brand = brand_by_id(brand_id)
    edition_year = _safe_int(festival.get("edition_year"), game_year_for_week(_safe_int(event.get("event_week"), 1)))
    stored_brand = materialize_brand_for_year(stored_brand, edition_year) if stored_brand else {}
    brand = stored_brand or {
        "id": brand_id,
        "name": festival.get("display_name") or event.get("name"),
        "city": festival.get("city"),
        "market": festival.get("market") or event.get("market"),
        "identity": festival.get("visual") or event.get("visual") or {},
    }
    year = _safe_int(festival.get("edition_year"), game_year_for_week(_safe_int(event.get("event_week"), 1)))
    event_week = _safe_int(event.get("event_week"), 1)
    poster = poster_from_lineup(brand, year=year, event_week=event_week, lineup=lineup)
    schedule = festival_truth_contract.build_schedule(brand, lineup, year=year, event_week=event_week, existing_schedule=event.get("schedule") or festival.get("schedule") or {})
    festival["lineup"] = lineup
    festival["schedule"] = schedule
    festival["poster"] = poster
    return festival


def remove_player_from_lineup(event: Mapping[str, Any]) -> Dict[str, Any]:
    """Remove only the player row while preserving NPC membership/order."""
    festival = dict(event.get("festival") or {})
    if not festival:
        return {}
    source = event.get("lineup") or festival.get("lineup") or {}
    lineup = {
        str(bucket): [dict(row) for row in (rows or []) if not row.get("is_player") and row.get("artist_type") != "player"]
        for bucket, rows in source.items()
    }
    brand_id = festival.get("brand_id") or (event.get("brand") or {}).get("id")
    stored_brand = brand_by_id(brand_id)
    edition_year = _safe_int(festival.get("edition_year"), game_year_for_week(_safe_int(event.get("event_week"), 1)))
    stored_brand = materialize_brand_for_year(stored_brand, edition_year) if stored_brand else {}
    brand = stored_brand or {
        "id": brand_id,
        "name": festival.get("display_name") or event.get("name"),
        "city": festival.get("city"),
        "market": festival.get("market") or event.get("market"),
        "identity": festival.get("visual") or event.get("visual") or {},
    }
    year = _safe_int(festival.get("edition_year"), game_year_for_week(_safe_int(event.get("event_week"), 1)))
    event_week = _safe_int(event.get("event_week"), 1)
    poster = poster_from_lineup(brand, year=year, event_week=event_week, lineup=lineup)
    schedule = festival_truth_contract.build_schedule(
        brand, lineup, year=year, event_week=event_week,
        existing_schedule=event.get("schedule") or festival.get("schedule") or {},
    )
    festival["lineup"] = lineup
    festival["schedule"] = schedule
    festival["poster"] = poster
    return festival


async def sync_player_withdrawal(db, *, artist_id: str, event: Mapping[str, Any]) -> None:
    edition_id = event.get("festival_edition_id")
    if not edition_id:
        return
    festival = remove_player_from_lineup(event)
    if not festival:
        return
    await db.festival_editions.update_one(
        {"artist_id": artist_id, "id": edition_id},
        {"$set": {
            "lineup": festival.get("lineup"),
            "schedule": festival.get("schedule"),
            "poster": festival.get("poster"),
            "status": "player_withdrew",
            "updated_at": _now_iso(),
        }},
    )


async def sync_player_booking(db, *, artist_id: str, event: Mapping[str, Any]) -> None:
    edition_id = event.get("festival_edition_id")
    if not edition_id:
        return
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    festival = add_player_to_lineup(event, artist)
    if not festival:
        return
    await db.festival_editions.update_one(
        {"artist_id": artist_id, "id": edition_id},
        {"$set": {"lineup": festival.get("lineup"), "schedule": festival.get("schedule"), "poster": festival.get("poster"), "status": "player_confirmed", "updated_at": _now_iso()}},
    )
