"""Monumentum Awards / Vanguard runtime — Sprint 3.0D5.2B15C.

A self-contained, offline and deterministic awards layer used only by every
second Monumentum edition. It does not pretend that a universal awards system
already exists, but its records are intentionally generic enough to migrate to
one later.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

MONUMENTUM_AWARDS_VERSION = "3.0D5.2B15C.1-monumentum-awards-runtime-v2"
MONUMENTUM_VANGUARD_VERSION = "3.0D5.2B15C-monumentum-vanguard-show-v1"
ERA_YEARS = 8

CATEGORY_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "id": "artist-of-the-era",
        "name": "ARTISTA DA ERA",
        "scope": "artist",
        "description": "Reconhece quem definiu artisticamente e comercialmente os últimos oito anos.",
        "weights": {"commercial": .22, "prestige": .20, "culture": .22, "quality": .18, "live": .10, "legacy": .08},
    },
    {
        "id": "album-of-the-era",
        "name": "ÁLBUM DA ERA",
        "scope": "release",
        "release_type": "album",
        "description": "Reconhece o álbum com maior combinação de excelência, impacto e permanência cultural.",
        "weights": {"commercial": .18, "prestige": .12, "culture": .28, "quality": .30, "live": .02, "legacy": .10},
    },
    {
        "id": "song-of-the-era",
        "name": "MÚSICA DA ERA",
        "scope": "release",
        "release_type": "single",
        "description": "Reconhece a música que melhor representou e atravessou a era.",
        "weights": {"commercial": .25, "prestige": .10, "culture": .30, "quality": .25, "live": .02, "legacy": .08},
    },
    {
        "id": "performance-of-the-era",
        "name": "PERFORMANCE DA ERA",
        "scope": "performance",
        "description": "Reconhece a apresentação ao vivo de maior excelência e repercussão do ciclo.",
        "weights": {"commercial": .06, "prestige": .16, "culture": .20, "quality": .18, "live": .34, "legacy": .06},
    },
    {
        "id": "cultural-impact",
        "name": "IMPACTO CULTURAL",
        "scope": "artist",
        "description": "Reconhece transformação cultural, influência e alcance para além das métricas comerciais.",
        "weights": {"commercial": .06, "prestige": .15, "culture": .42, "quality": .12, "live": .05, "legacy": .20},
    },
    {
        "id": "artistic-evolution",
        "name": "EVOLUÇÃO ARTÍSTICA",
        "scope": "artist",
        "description": "Reconhece crescimento criativo sustentado durante o ciclo de oito anos.",
        "weights": {"commercial": .08, "prestige": .15, "culture": .18, "quality": .30, "live": .10, "legacy": .19},
    },
    {
        "id": "global-legacy",
        "name": "LEGADO GLOBAL",
        "scope": "artist",
        "description": "Reconhece permanência, influência mundial e contribuição histórica acumulada.",
        "weights": {"commercial": .08, "prestige": .18, "culture": .20, "quality": .12, "live": .07, "legacy": .35},
    },
]


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _stable_int(*parts: Any, modulo: int = 1000, salt: str = "monumentum-awards") -> int:
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16], 16) % max(1, int(modulo))


def _clamp(value: Any) -> float:
    return max(0.0, min(100.0, _safe_float(value)))


def is_awards_edition(brand: Mapping[str, Any]) -> bool:
    return bool(brand.get("awards_edition")) and str(brand.get("special_event_type") or "") == "monumentum"


def era_window(edition_year: int) -> Dict[str, int]:
    end_year = int(edition_year) - 1
    return {"start_year": end_year - (ERA_YEARS - 1), "end_year": end_year, "years": ERA_YEARS}


def _artist_id(row: Mapping[str, Any]) -> str:
    return str(row.get("artist_id") or row.get("npc_id") or row.get("id") or row.get("slug") or "")


def _artist_name(row: Mapping[str, Any]) -> str:
    return str(
        row.get("artist_name")
        or row.get("stage_name")
        or row.get("display_name")
        or row.get("name")
        or row.get("dev_name")
        or row.get("slug")
        or "Unknown Artist"
    )


def _signal(row: Mapping[str, Any], key: str) -> float:
    aliases = {
        "commercial": ("commercial_score", "commercial_power_score", "popularity", "popularity_base", "fame"),
        "prestige": ("prestige", "reputation", "professional_reputation", "critical_score"),
        "culture": ("cultural_impact", "impact_score", "influence", "legacy_score_seed"),
        "quality": ("quality", "quality_score", "era_quality", "artistic_score"),
        "live": ("live_score", "performance_score", "festival_performance", "performance"),
        "legacy": ("legacy_score", "legacy_score_seed", "career_legacy"),
    }
    for alias in aliases[key]:
        if row.get(alias) is not None:
            return _clamp(row.get(alias))
    skills = row.get("skills") or {}
    if key == "live":
        return _clamp(skills.get("performance") or skills.get("charisma") or 50)
    if key == "quality":
        return _clamp(skills.get("songwriting") or skills.get("vocals") or 50)
    if key == "prestige":
        return _clamp(row.get("reputation") or 50)
    return 50.0


def candidate_score(candidate: Mapping[str, Any], category: Mapping[str, Any], *, edition_year: int) -> Dict[str, Any]:
    weights = dict(category.get("weights") or {})
    signals = {key: _signal(candidate, key) for key in ("commercial", "prestige", "culture", "quality", "live", "legacy")}
    weighted = sum(signals[key] * _safe_float(weights.get(key)) for key in signals)
    momentum = _clamp(candidate.get("era_momentum") or candidate.get("current_heat") or candidate.get("hype") or 50)
    consistency = _clamp(candidate.get("era_consistency") or candidate.get("consistency") or 50)
    score = weighted * .90 + momentum * .05 + consistency * .05
    jitter = _stable_int(_artist_id(candidate), candidate.get("id"), category.get("id"), edition_year, modulo=120, salt="awards-rank") / 100.0
    return {
        "score": round(score + jitter, 2),
        "signals": {key: round(value, 2) for key, value in signals.items()},
        "momentum": round(momentum, 2),
        "consistency": round(consistency, 2),
    }


def _eligible_for_window(row: Mapping[str, Any], window: Mapping[str, int]) -> bool:
    year = row.get("year") or row.get("release_year") or row.get("performance_year")
    if year is None:
        return True
    return int(window["start_year"]) <= _safe_int(year) <= int(window["end_year"])


def _category_candidates(
    category: Mapping[str, Any],
    *,
    artists: Sequence[Mapping[str, Any]],
    era_records: Sequence[Mapping[str, Any]],
    window: Mapping[str, int],
) -> List[Dict[str, Any]]:
    scope = str(category.get("scope") or "artist")
    if scope == "artist":
        return [dict(row) for row in artists if _artist_id(row)]
    rows = [dict(row) for row in era_records if str(row.get("record_type") or row.get("scope") or "") == scope and _eligible_for_window(row, window)]
    release_type = category.get("release_type")
    if release_type:
        accepted = {str(release_type).lower()}
        if release_type == "single":
            accepted |= {"song", "track"}
        rows = [row for row in rows if str(row.get("release_type") or row.get("type") or "").lower() in accepted]
    return rows


def build_awards_edition(
    brand: Mapping[str, Any],
    *,
    edition_year: int,
    artists: Sequence[Mapping[str, Any]],
    era_records: Optional[Sequence[Mapping[str, Any]]] = None,
    prior_awards: Optional[Sequence[Mapping[str, Any]]] = None,
    nominee_count: int = 5,
    preferred_vanguard_artist_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build deterministic nominees and winners for an awards edition.

    Release/performance categories are marked unavailable when the caller has
    no real eight-year records. We never fabricate albums, songs or shows.
    """
    if not is_awards_edition(brand):
        return {
            "version": MONUMENTUM_AWARDS_VERSION,
            "active": False,
            "reason": "Monumentum Awards existe apenas em cada segunda edição do festival.",
            "edition_year": int(edition_year),
        }
    window = era_window(edition_year)
    records = list(era_records or [])
    previous_vanguards = {
        str(row.get("vanguard", {}).get("artist_id") or row.get("vanguard_artist_id") or "")
        for row in list(prior_awards or [])
    }
    category_results: List[Dict[str, Any]] = []
    for category in CATEGORY_DEFINITIONS:
        candidates = _category_candidates(category, artists=artists, era_records=records, window=window)
        ranked: List[Dict[str, Any]] = []
        for candidate in candidates:
            breakdown = candidate_score(candidate, category, edition_year=edition_year)
            ranked.append({
                "candidate_id": str(candidate.get("id") or _artist_id(candidate)),
                "artist_id": _artist_id(candidate),
                "artist_name": _artist_name(candidate),
                "title": candidate.get("title") or candidate.get("release_title") or candidate.get("performance_title"),
                "year": candidate.get("year") or candidate.get("release_year") or candidate.get("performance_year"),
                **breakdown,
            })
        ranked.sort(key=lambda row: (-_safe_float(row.get("score")), str(row.get("candidate_id"))))
        nominees = ranked[: max(1, int(nominee_count))]
        winner = dict(nominees[0]) if nominees else None
        category_results.append({
            "id": category["id"],
            "name": category["name"],
            "scope": category["scope"],
            "description": category["description"],
            "available": bool(nominees),
            "unavailable_reason": None if nominees else "Sem registros canônicos suficientes no ciclo de oito anos.",
            "nominees": nominees,
            "winner": winner,
        })

    vanguard_category = next(row for row in category_results if row["id"] == "artist-of-the-era")
    eligible_nominees = [
        row for row in vanguard_category.get("nominees") or []
        if row.get("artist_id") not in previous_vanguards
    ]
    preferred_id = str(preferred_vanguard_artist_id or "")
    preferred = None
    if preferred_id and preferred_id not in previous_vanguards:
        preferred_artist = next((artist for artist in artists if _artist_id(artist) == preferred_id), None)
        if preferred_artist:
            preferred_definition = next(row for row in CATEGORY_DEFINITIONS if row["id"] == "global-legacy")
            preferred_score = candidate_score(preferred_artist, preferred_definition, edition_year=edition_year)
            preferred = {
                "candidate_id": preferred_id,
                "artist_id": preferred_id,
                "artist_name": _artist_name(preferred_artist),
                "title": None,
                "year": None,
                **preferred_score,
            }
    vanguard_pool = [preferred] if preferred else eligible_nominees
    if not vanguard_pool:
        all_artists = []
        definition = next(row for row in CATEGORY_DEFINITIONS if row["id"] == "global-legacy")
        for artist in artists:
            if _artist_id(artist) in previous_vanguards:
                continue
            score = candidate_score(artist, definition, edition_year=edition_year)
            all_artists.append({"artist_id": _artist_id(artist), "artist_name": _artist_name(artist), **score})
        all_artists.sort(key=lambda row: (-_safe_float(row.get("score")), row.get("artist_id") or ""))
        vanguard_pool = all_artists[:1]
    vanguard = dict(vanguard_pool[0]) if vanguard_pool else None
    if vanguard:
        vanguard.update({
            "title": "MONUMENTUM VANGUARD",
            "show": build_vanguard_show(vanguard, edition_year=edition_year),
            "one_time_honor": True,
        })

    return {
        "version": MONUMENTUM_AWARDS_VERSION,
        "active": True,
        "edition_year": int(edition_year),
        "edition_index": _safe_int(brand.get("edition_index")),
        "host": dict(brand.get("host") or {}),
        "era_window": window,
        "ceremony_day": 3,
        "categories": category_results,
        "vanguard": vanguard,
        "integrity": awards_integrity_report(category_results, vanguard, previous_vanguards),
    }


def build_vanguard_show(vanguard: Mapping[str, Any], *, edition_year: int) -> Dict[str, Any]:
    artist_id = str(vanguard.get("artist_id") or "")
    duration = 60 + _stable_int(artist_id, edition_year, modulo=16, salt="vanguard-duration")
    duration = max(60, min(75, duration))
    return {
        "version": MONUMENTUM_VANGUARD_VERSION,
        "artist_id": artist_id,
        "artist_name": vanguard.get("artist_name"),
        "duration_minutes": duration,
        "day": 3,
        "stage_id": "monumentum-axis",
        "billing": "MONUMENTUM VANGUARD PERFORMANCE",
        "is_full_show": True,
        "is_tour_set": False,
        "requires_original_production": True,
        "structure": [
            "Retrospectiva cinematográfica da era",
            "Bloco de repertório essencial com novos arranjos",
            "Colaborações e convidados históricos",
            "Momento de homenagem e discurso",
            "Encerramento exclusivo da edição",
        ],
    }


def awards_integrity_report(
    categories: Sequence[Mapping[str, Any]],
    vanguard: Optional[Mapping[str, Any]],
    previous_vanguards: Iterable[str],
) -> Dict[str, Any]:
    ids = [str(row.get("id") or "") for row in categories]
    previous = {str(value) for value in previous_vanguards if str(value)}
    duplicate_ids = len(ids) != len(set(ids))
    bad_winners = [row.get("id") for row in categories if row.get("winner") and row.get("winner") not in (row.get("nominees") or [])]
    vanguard_id = str((vanguard or {}).get("artist_id") or "")
    vanguard_repeat = bool(vanguard_id and vanguard_id in previous)
    duration = _safe_int(((vanguard or {}).get("show") or {}).get("duration_minutes"), 0)
    return {
        "ok": not duplicate_ids and not bad_winners and not vanguard_repeat and (not vanguard or 60 <= duration <= 75),
        "category_count": len(categories),
        "available_category_count": sum(1 for row in categories if row.get("available")),
        "duplicate_category_ids": duplicate_ids,
        "invalid_winner_categories": bad_winners,
        "vanguard_repeat": vanguard_repeat,
        "vanguard_duration_minutes": duration or None,
    }


def career_impacts_for_award(category_id: str, *, is_vanguard: bool = False) -> Dict[str, int]:
    if is_vanguard:
        return {"prestige": 30, "legacy": 40, "global_fame": 22, "industry_reputation": 25}
    major = category_id in {"artist-of-the-era", "album-of-the-era", "song-of-the-era", "global-legacy"}
    return {
        "prestige": 18 if major else 12,
        "legacy": 22 if major else 14,
        "global_fame": 14 if major else 8,
        "industry_reputation": 16 if major else 10,
    }
