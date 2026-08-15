"""Shared game core helpers, constants and ledger utilities.

This module owns reusable save/core helpers that used to live in server.py.
Routers receive these helpers from server.py, but server.py no longer contains
their implementation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import asyncio
from typing import Any, Dict, List, Optional
import uuid
import hashlib

import economy_catalog
import economy_service

_db = None
_ZERO_STATE_MIGRATIONS_INFLIGHT: Dict[str, asyncio.Task] = {}

GENRES = ["Pop", "R&B", "Hip-Hop", "Rap", "Dance", "Rock", "Alternative",
          "Latin", "Afrobeat", "Country", "Electronic", "Reggaeton", "Trap", "Soul", "Funk"]

# Recording prices are loaded from the canonical economy catalog. The values
# remain provisional until the economy calibration QA closes, but no longer
# exist as a second hidden source of truth in this module.
_RECORDING_PRICING = economy_catalog.domain_pricing("recording")
STUDIOS = dict(_RECORDING_PRICING.get("studios") or {})
PRODUCERS = dict(_RECORDING_PRICING.get("producers") or {})
PLATFORMS = ["Streamify", "Apple Sound", "VideoTube Music", "TokTok Sounds", "Radio", "Digital Stores"]

ZERO_STATE_MIGRATION_VERSION = "2.4A-zero-state-read-model-v1"

# Official canonical markets — single source of truth across the game.
# Used by player creation, regional popularity, release marketing,
# job/gig availability, charts (future), and any market-aware logic.
OFFICIAL_MARKETS = [
    "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
    "Africa", "Asia", "Japan", "South Korea", "Oceania",
]

# Legacy region groups -> official market(s). Used to migrate old saved
# release/marketing payloads without crashing. New UI never exposes these.
LEGACY_REGION_MAP = {
    "North America": ["USA", "Canada"],
    "Latin America": ["Latin America"],
    "Europe":        ["Europe"],
    "Asia":          ["Asia"],
    "Africa":        ["Africa"],
    "Oceania":       ["Oceania"],
}

# Backward-compat alias — legacy code still references `REGIONS`. Now points
# at the official markets so anything iterating it (marketing cost weighting,
# region_breakdown, etc.) speaks the canonical language.
REGIONS = list(OFFICIAL_MARKETS)

MARKETING_CHANNELS = {
    "playlist_pitching": {"name": "Playlist Pitching", "cost": 1500, "boost": 1.20},
    "social_campaign": {"name": "Social Campaign", "cost": 800, "boost": 1.12},
    "music_video_teaser": {"name": "Music Video Teaser", "cost": 2500, "boost": 1.25},
    "radio_push": {"name": "Radio Push", "cost": 3000, "boost": 1.30},
    "influencer_challenge": {"name": "Influencer Challenge", "cost": 2000, "boost": 1.22},
    "press_campaign": {"name": "Press Campaign", "cost": 1800, "boost": 1.15},
}

NPC_NAME_POOL = [
    "Luna Vega", "Krash Code", "Mila Storm", "DJ Vortex", "Sage Aurora", "Rico Maelstrom",
    "Neon Ivy", "Kaze Tokai", "Sienna Wilde", "Zayd Echo", "Aria Black", "Pablo Mantra",
    "Dakari Flame", "Iris Solace", "Tomi Velvet", "Lex Riot", "Bia Naïve", "Onyx Halo"
]

FINANCE_CATEGORIES_INCOME = {
    "streaming_revenue": "Royalties de streaming",
    "show_income": "Renda de show",
    "tour_income": "Renda de turnê",
    "festival_guarantee": "Cachê de festival",
    "event_performance": "Cachê de performance",
    "event_refund": "Reembolso de evento",
    "event_income": "Renda de evento",
    "festival_merchandise": "Merchandising de festival",
    "merch_income": "Merchandising",
    "work_income": "Trabalho extra",
    "feat_income": "Receita de feat",
    "sales_income": "Vendas",
    "label_advance": "Adiantamento de gravadora",
    "external_capital": "Capital externo",
    "career_bonus": "Capital inicial",
    "other_income": "Outra receita",
}
FINANCE_CATEGORIES_EXPENSE = {
    "recording_cost": "Custo de gravação",
    "producer_fee": "Produtor",
    "studio_cost": "Estúdio",
    "release_cost": "Custo de lançamento",
    "feat_fee": "Pagamento de feat",
    "marketing_campaign": "Campanha de marketing",
    "promoted_post": "Post impulsionado",
    "promoted_pitch": "Pitch para playlist",
    "event_application": "Inscrição em evento",
    "event_production": "Produção de evento",
    "tour_cost": "Custo de turnê",
    "staff_cost": "Equipe",
    "travel_cost": "Viagem",
    "penalty": "Penalidade",
    "artwork_cost": "Capa/Arte",
    "other_expense": "Outra despesa",
}


def bind_db(db) -> None:
    """Bind database handle. Called once from server.py at startup."""
    global _db
    _db = db
    economy_service.bind_db(db)


def _require_db():
    if _db is None:
        raise RuntimeError("game_core DB context is not bound")


def normalize_market(name: str) -> Optional[str]:
    """Return the canonical market name for any input, or None if invalid."""
    if not name:
        return None
    s = str(name).strip()
    if s in OFFICIAL_MARKETS:
        return s
    # Legacy single-name remap (first official from the group)
    mapped = LEGACY_REGION_MAP.get(s)
    if mapped:
        return mapped[0]
    return None


def normalize_markets(values) -> List[str]:
    """Normalize a list/iterable of market names. Drops invalid, expands legacy groups."""
    out: List[str] = []
    seen = set()
    for v in (values or []):
        s = str(v).strip()
        if s in OFFICIAL_MARKETS:
            if s not in seen:
                seen.add(s)
                out.append(s)
            continue
        mapped = LEGACY_REGION_MAP.get(s)
        if mapped:
            for m in mapped:
                if m not in seen:
                    seen.add(m)
                    out.append(m)
    return out


def get_official_markets() -> List[str]:
    return list(OFFICIAL_MARKETS)


def init_regional_popularity_safe(existing: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
    """Build a clean {market: float 0..100} dict for every official market.

    Preserves valid existing values, drops invalid, and adds missing ones at 0.
    Never returns NaN/None.
    """
    out: Dict[str, float] = {}
    existing = existing or {}
    for m in OFFICIAL_MARKETS:
        v = existing.get(m, 0)
        try:
            fv = float(v) if v is not None else 0.0
            if fv != fv:  # NaN
                fv = 0.0
        except Exception:
            fv = 0.0
        out[m] = max(0.0, min(100.0, fv))
    return out


def apply_regional_popularity_gain(rp: Dict[str, Any], market: str, amount: float) -> Dict[str, float]:
    """Pure helper: returns a fresh, clamped 0..100 regional_popularity dict
    with the gain applied to `market`. Safe for missing/invalid input.
    """
    clean = init_regional_popularity_safe(rp)
    m = normalize_market(market) or "USA"
    clean[m] = max(0.0, min(100.0, clean[m] + float(amount or 0)))
    return clean


def _color_from_id(*parts) -> str:
    """Stable deterministic hex color from arbitrary string parts.

    Used so fallback cover/letter art keeps the same color across renders.
    """
    seed = "|".join([str(p or "") for p in parts]) or "default"
    h = hashlib.md5(seed.encode("utf-8")).hexdigest()
    # Use a saturated palette by shifting brightness floor.
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    # Push each channel up a bit so we don't get muddy near-black colors.
    r = min(255, 60 + int(r * 0.75))
    g = min(255, 60 + int(g * 0.75))
    b = min(255, 60 + int(b * 0.75))
    return f"#{r:02X}{g:02X}{b:02X}"


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def strip_id(doc):
    if doc is None:
        return None
    doc.pop("_id", None)
    return doc


def safe_num(x, default=0):
    try:
        if x is None:
            return default
        v = float(x)
        if v != v:  # NaN
            return default
        return v
    except Exception:
        return default


async def get_artist(artist_id: str) -> Optional[dict]:
    _require_db()
    art = strip_id(await _db.artists.find_one({"id": artist_id}, {"_id": 0}))
    # Sprint 2.4A: zero-state healing used to execute two extra Mongo reads on
    # every artist lookup across the whole app. New saves are marked at create
    # time; legacy saves run the migration once and persist the marker. The
    # in-flight task map prevents several apps opened together from stampeding
    # the same legacy migration during the first post-upgrade navigation.
    if art and art.get("zero_state_migration_version") != ZERO_STATE_MIGRATION_VERSION:
        task = _ZERO_STATE_MIGRATIONS_INFLIGHT.get(artist_id)
        if task is None:
            task = asyncio.create_task(_migrate_zero_state_player(art))
            _ZERO_STATE_MIGRATIONS_INFLIGHT[artist_id] = task
        try:
            art.update(await task)
        finally:
            if _ZERO_STATE_MIGRATIONS_INFLIGHT.get(artist_id) is task and task.done():
                _ZERO_STATE_MIGRATIONS_INFLIGHT.pop(artist_id, None)
    return art


async def _migrate_zero_state_player(artist: dict) -> Dict[str, Any]:
    """Heal old phantom defaults once, then mark the read model as checked.

    Sprint 2.4A makes this migration idempotent and one-shot. Previously every
    ``get_artist`` call performed extra state/release reads even for mature
    saves, which multiplied across Home, Career, Studio and every social app.
    """
    _require_db()
    set_fields: Dict[str, Any] = {
        "zero_state_migration_version": ZERO_STATE_MIGRATION_VERSION,
    }
    state = await _db.game_states.find_one(
        {"artist_id": artist["id"]}, {"_id": 0, "week": 1}
    )
    week = int((state or {}).get("week") or 1)
    eligible = week <= 2 and int(artist.get("total_streams") or 0) <= 0

    if eligible:
        has_release = await _db.releases.find_one(
            {"artist_id": artist["id"], "status": "released"}, {"_id": 0, "id": 1}
        )
        eligible = not bool(has_release)

    if eligible:
        if int(artist.get("monthly_listeners") or 0) > 0:
            set_fields.update({
                "monthly_listeners": 0,
                "current_monthly_listeners": 0,
                "loyal_monthly_listeners": 0,
                "temporary_release_audience": 0,
                "listener_momentum": 0.0,
            })
        if int(artist.get("hype") or 0) > 0:
            set_fields["hype"] = 0
        sk = artist.get("skills") or {}
        if (
            int(sk.get("songwriting", 0)) == 10
            and int(sk.get("vocals", 0)) == 10
            and int(sk.get("production", 0)) == 5
            and int(sk.get("performance", 0)) == 10
            and int(sk.get("charisma", 0)) == 10
            and int(sk.get("business", 0)) == 5
        ):
            set_fields["skills"] = {
                "songwriting": 0,
                "vocals": 0,
                "production": 0,
                "performance": 0,
                "charisma": 0,
                "business": 0,
            }

    await _db.artists.update_one({"id": artist["id"]}, {"$set": set_fields})
    artist.update(set_fields)
    return set_fields


async def get_game_state(artist_id: str) -> Optional[dict]:
    _require_db()
    return strip_id(await _db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}))


async def add_finance(
    artist_id: str,
    week: int,
    type_: str,
    amount: float,
    reason: str,
    linked_release_id: Optional[str] = None,
    *,
    category: Optional[str] = None,
    related_song_id: Optional[str] = None,
    related_release_id: Optional[str] = None,
    related_negotiation_id: Optional[str] = None,
    related_post_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
):
    """Backward-compatible canonical ledger writer.

    Existing domain sagas that already applied their balance effect call this
    function. New/migrated flows should call ``economy_service.apply_transaction``
    so balance and ledger are handled together.
    """
    _require_db()
    return await economy_service.record_ledger_entry(
        artist_id,
        week,
        type_,
        amount,
        reason,
        linked_release_id=linked_release_id,
        category=category,
        related_song_id=related_song_id,
        related_release_id=related_release_id,
        related_negotiation_id=related_negotiation_id,
        related_post_id=related_post_id,
        metadata=metadata,
        idempotency_key=idempotency_key,
        strict_category=False,
    )
