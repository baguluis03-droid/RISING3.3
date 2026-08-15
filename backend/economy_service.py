"""Central economy authority for Rising Star.

Sprint 3.0D5.5D establishes one canonical financial path without turning the
whole game into one giant economy module:

* the Core Reality Engine describes the artist and current demand;
* domain modules still decide domain-specific prices and consequences;
* the Economy Agent evaluates affordability/risk and explains the transaction;
* this service applies balance changes and writes the canonical ledger;
* the player may make bad but affordable decisions and owns the consequences.

Legacy callers that already mutated ``game_states.money`` can use
``record_ledger_entry`` through ``game_core.add_finance``. New and migrated
paths should use ``apply_transaction`` so balance and ledger remain together.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional
import uuid

try:
    from pymongo import ReturnDocument
except ImportError:  # Static/unit QA can run without the optional Mongo runtime.
    class ReturnDocument:
        AFTER = True


import core_reality_engine
from economy_catalog import category_exists, get_economy_catalog
from system_agents.economy_agent import assess_transaction

ECONOMY_SYSTEM_VERSION = "3.0D5.5F5C-central-economy-v2"
ECONOMY_EFFECT_MARKER_FIELD = "_economy_effect_keys"

_db = None


class EconomyError(RuntimeError):
    """Base exception for canonical economy failures."""


class InvalidEconomicCategory(EconomyError):
    pass


class InsufficientFunds(EconomyError):
    def __init__(self, *, required: float, available: float):
        self.required = round(float(required), 2)
        self.available = round(float(available), 2)
        super().__init__(
            f"Saldo insuficiente. Necessário: ${self.required:,.2f}; disponível: ${self.available:,.2f}."
        )


def bind_db(db) -> None:
    global _db
    _db = db


def _require_db():
    if _db is None:
        raise EconomyError("Economy service database context is not bound")
    return _db


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value if value is not None else default)
        if out != out or out in (float("inf"), float("-inf")):
            return default
        return out
    except Exception:
        return default


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _capital_class(category: str, direction: str, metadata: Mapping[str, Any] | None = None) -> str:
    metadata = metadata or {}
    explicit = str(metadata.get("capital_class") or "").strip().lower()
    if explicit in {"opening_capital", "external_capital", "earned_income", "operating_expense"}:
        return explicit
    catalog = get_economy_catalog()
    capital = catalog.get("capital_classification") or {}
    if category in set(capital.get("opening_capital_categories") or []):
        return "opening_capital"
    if category in set(capital.get("external_capital_categories") or []):
        return "external_capital"
    return "earned_income" if direction == "income" else "operating_expense"


def build_economy_context(
    artist: Mapping[str, Any] | None,
    state: Mapping[str, Any] | None,
    *,
    domain: str,
    action: str,
    market: Optional[str] = None,
    release: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    """Build a small canonical economic snapshot from the Core.

    The snapshot is intentionally compact so every finance row remains useful
    without copying a full save into the ledger.
    """
    artist = dict(artist or {})
    state = dict(state or {})
    extra = dict(extra or {})
    context = {
        "current_week": int(state.get("week") or extra.get("current_week") or 1),
        "weekly_streams": _safe_float(
            extra.get("weekly_streams")
            or artist.get("weekly_streams")
            or artist.get("streams_this_week")
        ),
        "active_playlists": extra.get("active_playlists") or [],
        "billbowl_presence": extra.get("billbowl_presence") or 0,
        "completed_press_recent": extra.get("completed_press_recent") or 0,
        "market": market,
    }
    try:
        profile = core_reality_engine.get_artist_reality_profile(
            artist,
            context=context,
            release=release,
        )
    except Exception:
        profile = {
            "version": core_reality_engine.CORE_REALITY_VERSION,
            "stage": artist.get("core_reality_stage") or artist.get("career_stage") or "unknown",
            "stage_score": artist.get("core_reality_stage_score") or 0,
            "audience": {
                "fans": int(artist.get("fans") or 0),
                "current_monthly_listeners": int(
                    artist.get("current_monthly_listeners")
                    or artist.get("monthly_listeners")
                    or 0
                ),
            },
            "commercial_value": {},
        }
    commercial = dict(profile.get("commercial_value") or {})
    audience = dict(profile.get("audience") or {})
    return {
        "economy_version": ECONOMY_SYSTEM_VERSION,
        "catalog_version": get_economy_catalog().get("version"),
        "core_version": profile.get("version") or core_reality_engine.CORE_REALITY_VERSION,
        "domain": str(domain or "other"),
        "action": str(action or "transaction"),
        "week": int(state.get("week") or 1),
        "balance": round(_safe_float(state.get("money")), 2),
        "stage": profile.get("stage") or "unknown",
        "stage_score": round(_safe_float(profile.get("stage_score")), 3),
        "fans": int(audience.get("fans") or artist.get("fans") or 0),
        "listeners": int(
            audience.get("current_monthly_listeners")
            or artist.get("current_monthly_listeners")
            or artist.get("monthly_listeners")
            or 0
        ),
        "commercial_value": round(
            _safe_float(
                commercial.get("recommended_value")
                or commercial.get("commercial_value")
                or commercial.get("market_value")
            ),
            2,
        ),
        "market": market,
    }


async def get_economy_context(
    artist_id: str,
    *,
    domain: str,
    action: str,
    market: Optional[str] = None,
    release: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    db = _require_db()
    artist, state = await asyncio.gather(
        db.artists.find_one({"id": artist_id}, {"_id": 0}),
        db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}),
    )
    if not artist or not state:
        raise EconomyError("Save econômico não encontrado")
    return build_economy_context(
        artist,
        state,
        domain=domain,
        action=action,
        market=market,
        release=release,
        extra=extra,
    )


async def quote_transaction(
    artist_id: str,
    *,
    direction: str,
    amount: float,
    category: str,
    domain: str,
    action: str,
    market: Optional[str] = None,
    release: Mapping[str, Any] | None = None,
    expected_return: Optional[float] = None,
    extra: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    ctx = await get_economy_context(
        artist_id,
        domain=domain,
        action=action,
        market=market,
        release=release,
        extra=extra,
    )
    assessment = assess_transaction(
        balance=ctx["balance"],
        amount=amount,
        category=category,
        income=direction == "income",
        context={"expected_return": expected_return, "career_stage": ctx.get("stage"), **dict(extra or {})},
    )
    return {**assessment, "economy_context": ctx}


async def record_ledger_entry(
    artist_id: str,
    week: int,
    direction: str,
    amount: float,
    reason: str,
    *,
    category: Optional[str] = None,
    linked_release_id: Optional[str] = None,
    related_song_id: Optional[str] = None,
    related_release_id: Optional[str] = None,
    related_negotiation_id: Optional[str] = None,
    related_post_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
    domain: Optional[str] = None,
    action: Optional[str] = None,
    economy_context: Optional[Dict[str, Any]] = None,
    strict_category: bool = True,
) -> Dict[str, Any]:
    """Write a canonical finance row after a balance effect already happened."""
    db = _require_db()
    direction = str(direction or "").lower()
    if direction not in {"income", "expense"}:
        raise EconomyError(f"Direção financeira inválida: {direction}")
    category = category or ("other_income" if direction == "income" else "other_expense")
    if not category_exists(category, income=direction == "income"):
        if strict_category:
            raise InvalidEconomicCategory(f"Categoria econômica não registrada: {category}")
        category = "other_income" if direction == "income" else "other_expense"

    amount_n = abs(round(_safe_float(amount), 2))
    if amount_n <= 0:
        return {
            "id": None,
            "artist_id": artist_id,
            "type": direction,
            "category": category,
            "amount": 0.0,
            "skipped": True,
        }

    if idempotency_key:
        existing = await db.finance_transactions.find_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key},
            {"_id": 0},
        )
        if existing and existing.get("status") == "completed":
            return existing

    state = await db.game_states.find_one(
        {"artist_id": artist_id}, {"_id": 0, "money": 1, "week": 1}
    ) or {}
    if economy_context is None:
        try:
            economy_context = await get_economy_context(
                artist_id,
                domain=domain or str((metadata or {}).get("source_system") or "other"),
                action=action or category,
                release=None,
                extra={"current_week": week},
            )
        except Exception:
            economy_context = {
                "economy_version": ECONOMY_SYSTEM_VERSION,
                "catalog_version": get_economy_catalog().get("version"),
                "domain": domain or "other",
                "action": action or category,
                "week": int(week),
                "balance": round(_safe_float(state.get("money")), 2),
                "stage": "unknown",
            }

    meta = dict(metadata or {})
    meta.setdefault("economy_version", ECONOMY_SYSTEM_VERSION)
    meta.setdefault("capital_class", _capital_class(category, direction, meta))
    meta.setdefault("economy_context", economy_context)
    tx_id = (
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"rising-star-finance:{artist_id}:{idempotency_key}"))
        if idempotency_key
        else str(uuid.uuid4())
    )
    tx = {
        "id": tx_id,
        "artist_id": artist_id,
        "type": direction,
        "direction": direction,
        "category": category,
        "amount": amount_n,
        "reason": str(reason or category),
        "week": int(week),
        "linked_release_id": linked_release_id or related_release_id,
        "related_song_id": related_song_id,
        "related_release_id": related_release_id or linked_release_id,
        "related_negotiation_id": related_negotiation_id,
        "related_post_id": related_post_id,
        "balance_after": round(_safe_float(state.get("money")), 2),
        "metadata": meta,
        "idempotency_key": idempotency_key,
        "economy_version": ECONOMY_SYSTEM_VERSION,
        "status": "completed",
        "created_at": _now_iso(),
    }
    if idempotency_key:
        await db.finance_transactions.update_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key},
            {"$set": tx.copy()},
            upsert=True,
        )
        return await db.finance_transactions.find_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key}, {"_id": 0}
        ) or tx
    await db.finance_transactions.insert_one(tx.copy())
    return tx


async def _fallback_balance_update(
    db,
    *,
    artist_id: str,
    direction: str,
    amount: float,
    allow_negative: bool,
) -> Dict[str, Any]:
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    before = _safe_float(state.get("money"))
    if direction == "expense" and not allow_negative and before < amount:
        raise InsufficientFunds(required=amount, available=before)
    delta = amount if direction == "income" else -amount
    await db.game_states.update_one({"artist_id": artist_id}, {"$inc": {"money": delta}})
    state["money"] = before + delta
    return state


async def apply_transaction(
    artist_id: str,
    week: int,
    direction: str,
    amount: float,
    reason: str,
    *,
    category: Optional[str] = None,
    linked_release_id: Optional[str] = None,
    related_song_id: Optional[str] = None,
    related_release_id: Optional[str] = None,
    related_negotiation_id: Optional[str] = None,
    related_post_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
    domain: Optional[str] = None,
    action: Optional[str] = None,
    market: Optional[str] = None,
    release: Mapping[str, Any] | None = None,
    allow_negative: bool = False,
) -> Dict[str, Any]:
    """Apply one balance change and one canonical ledger row.

    High-risk or irrational *affordable* spending is allowed. The only default
    hard guard is spending more cash than the save owns, because a debt system
    does not exist yet. A future debt/credit module can opt into
    ``allow_negative=True`` explicitly.
    """
    db = _require_db()
    direction = str(direction or "").lower()
    if direction not in {"income", "expense"}:
        raise EconomyError(f"Direção financeira inválida: {direction}")
    category = category or ("other_income" if direction == "income" else "other_expense")
    if not category_exists(category, income=direction == "income"):
        raise InvalidEconomicCategory(f"Categoria econômica não registrada: {category}")
    amount_n = abs(round(_safe_float(amount), 2))
    if amount_n <= 0:
        return await record_ledger_entry(
            artist_id,
            week,
            direction,
            0,
            reason,
            category=category,
            metadata=metadata,
            idempotency_key=idempotency_key,
            domain=domain,
            action=action,
        )

    if idempotency_key:
        existing = await db.finance_transactions.find_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key}, {"_id": 0}
        )
        if existing and existing.get("status") == "completed":
            return existing

    economy_context = await get_economy_context(
        artist_id,
        domain=domain or "other",
        action=action or category,
        market=market,
        release=release,
        extra={"current_week": week},
    )
    assessment = assess_transaction(
        balance=economy_context.get("balance"),
        amount=amount_n,
        category=category,
        income=direction == "income",
        context={"career_stage": economy_context.get("stage"), **dict(metadata or {})},
    )
    if direction == "expense" and not allow_negative and not assessment.get("affordable"):
        raise InsufficientFunds(
            required=amount_n,
            available=_safe_float(economy_context.get("balance")),
        )

    delta = amount_n if direction == "income" else -amount_n
    state_after = None
    balance_applied_here = False
    collection = db.game_states
    effect_key = f"economy:{idempotency_key}" if idempotency_key else None
    try:
        query: Dict[str, Any] = {"artist_id": artist_id}
        if direction == "expense" and not allow_negative:
            query["money"] = {"$gte": amount_n}
        if effect_key:
            query[ECONOMY_EFFECT_MARKER_FIELD] = {"$ne": effect_key}
        update: Dict[str, Any] = {"$inc": {"money": delta}}
        if effect_key:
            update["$addToSet"] = {ECONOMY_EFFECT_MARKER_FIELD: effect_key}
        state_after = await collection.find_one_and_update(
            query,
            update,
            projection={"_id": 0},
            return_document=ReturnDocument.AFTER,
        )
        if state_after is not None:
            balance_applied_here = True
        elif effect_key:
            current = await collection.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
            if effect_key in set(current.get(ECONOMY_EFFECT_MARKER_FIELD) or []):
                # A concurrent attempt or interrupted prior run already applied
                # the cash effect. Completing the ledger is safe and required.
                state_after = current
            elif direction == "expense" and not allow_negative:
                raise InsufficientFunds(required=amount_n, available=_safe_float(current.get("money")))
        elif direction == "expense" and not allow_negative:
            current = await collection.find_one({"artist_id": artist_id}, {"_id": 0, "money": 1}) or {}
            raise InsufficientFunds(required=amount_n, available=_safe_float(current.get("money")))
    except (AttributeError, TypeError):
        # Lightweight test doubles may not implement find_one_and_update.
        # Their tests are sequential, so the fallback remains deterministic.
        state_after = await _fallback_balance_update(
            db,
            artist_id=artist_id,
            direction=direction,
            amount=amount_n,
            allow_negative=allow_negative,
        )
        balance_applied_here = True

    meta = dict(metadata or {})
    meta.setdefault("economy_assessment", assessment)
    meta.setdefault("balance_before", round(_safe_float(economy_context.get("balance")), 2))
    meta.setdefault("balance_after", round(_safe_float((state_after or {}).get("money")), 2))
    try:
        return await record_ledger_entry(
            artist_id,
            week,
            direction,
            amount_n,
            reason,
            category=category,
            linked_release_id=linked_release_id,
            related_song_id=related_song_id,
            related_release_id=related_release_id,
            related_negotiation_id=related_negotiation_id,
            related_post_id=related_post_id,
            metadata=meta,
            idempotency_key=idempotency_key,
            domain=domain,
            action=action,
            economy_context={**economy_context, "balance": round(_safe_float((state_after or {}).get("money")), 2)},
        )
    except Exception:
        # Best-effort compensation: never leave a successful cash mutation
        # without its canonical ledger row. Festival performance keeps its
        # dedicated multi-effect saga and uses record_ledger_entry directly.
        try:
            if balance_applied_here:
                rollback: Dict[str, Any] = {"$inc": {"money": -delta}}
                if effect_key:
                    rollback["$pull"] = {ECONOMY_EFFECT_MARKER_FIELD: effect_key}
                await collection.update_one({"artist_id": artist_id}, rollback)
        finally:
            raise


async def ensure_indexes(db=None) -> None:
    database = db if db is not None else _require_db()
    try:
        await database.finance_transactions.create_index(
            [("artist_id", 1), ("idempotency_key", 1)],
            unique=True,
            sparse=True,
            name="uniq_economy_idempotency",
        )
        await database.finance_transactions.create_index(
            [("artist_id", 1), ("week", -1), ("category", 1)],
            name="economy_artist_week_category",
        )
    except Exception:
        # Index creation must not prevent local startup; QA reports the failure.
        return
