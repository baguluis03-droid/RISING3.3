"""Public/read-only endpoints for the canonical economy authority."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

import economy_catalog
import economy_service

router = APIRouter(prefix="/api/economy", tags=["economy"])


@router.get("/catalog")
async def public_catalog():
    catalog = economy_catalog.get_economy_catalog()
    pricing = dict(catalog.get("domain_pricing") or {})
    return {
        "version": catalog.get("version"),
        "economy_version": economy_service.ECONOMY_SYSTEM_VERSION,
        "currency": catalog.get("currency") or {"code": "USD", "symbol": "$"},
        "status": catalog.get("status"),
        "principles": catalog.get("principles") or [],
        "career_stage_bands": catalog.get("career_stage_bands") or {},
        "wealth_milestones": catalog.get("wealth_milestones") or {},
        "availability_policy": catalog.get("availability_policy") or {},
        "domain_pricing": pricing,
        "income_categories": catalog.get("income_categories") or {},
        "expense_categories": catalog.get("expense_categories") or {},
    }


@router.get("/context/{artist_id}")
async def economy_context(
    artist_id: str,
    domain: str = Query("career", min_length=1, max_length=40),
    action: str = Query("overview", min_length=1, max_length=60),
    market: str | None = Query(None, max_length=40),
):
    try:
        return await economy_service.get_economy_context(
            artist_id,
            domain=domain,
            action=action,
            market=market,
        )
    except economy_service.EconomyError as exc:
        raise HTTPException(404, str(exc)) from exc
