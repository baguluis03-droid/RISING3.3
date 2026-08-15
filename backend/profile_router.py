"""FastAPI router for profile, dashboard, analytics and finances endpoints.

`server.py` binds the shared DB/helpers and includes this router. The goal is
for profile/dashboard HTTP routes to live here instead of growing the generic
server bootstrap file.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import frontend_truth
import economy_service

_db = None
_get_artist = None
_get_game_state = None
_platforms: List[str] = []
_regions: List[str] = []
_finance_income: Dict[str, str] = {}
_finance_expense: Dict[str, str] = {}


def bind_context(
    db,
    *,
    get_artist=None,
    get_game_state=None,
    platforms: Optional[List[str]] = None,
    regions: Optional[List[str]] = None,
    finance_income: Optional[Dict[str, str]] = None,
    finance_expense: Optional[Dict[str, str]] = None,
) -> None:
    """Bind shared app context. Called once from server.py at startup."""
    global _db, _get_artist, _get_game_state
    global _platforms, _regions, _finance_income, _finance_expense
    _db = db
    _get_artist = get_artist
    _get_game_state = get_game_state
    _platforms = list(platforms or [])
    _regions = list(regions or [])
    _finance_income = dict(finance_income or {})
    _finance_expense = dict(finance_expense or {})


def strip_id(doc):
    if doc is None:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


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


def now_utc():
    return datetime.now(timezone.utc).isoformat()


async def get_artist(artist_id: str) -> Optional[dict]:
    if _get_artist:
        return await _get_artist(artist_id)
    return strip_id(await _db.artists.find_one({"id": artist_id}, {"_id": 0}))


async def get_game_state(artist_id: str) -> Optional[dict]:
    if _get_game_state:
        return await _get_game_state(artist_id)
    return strip_id(await _db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}))


class ArtistProfileUpdate(BaseModel):
    bio: Optional[str] = None
    profile_image_b64: Optional[str] = None
    banner_image_b64: Optional[str] = None
    bio_image_b64: Optional[str] = None
    social_links: Optional[Dict[str, str]] = None
    artist_pick_release_id: Optional[str] = None  # "" to clear


class ClipCreate(BaseModel):
    title: str
    text: Optional[str] = ""
    image_b64: Optional[str] = None


router = APIRouter(prefix="/api", tags=["profile-dashboard"])


@router.get("/finances/{artist_id}")
async def finances(artist_id: str):
    state = await get_game_state(artist_id)
    if not state:
        raise HTTPException(404, "Not found")

    # Lifetime totals — aggregation over ALL transactions.
    agg_cursor = _db.finance_transactions.aggregate([
        {"$match": {"artist_id": artist_id}},
        {"$group": {
            "_id": "$type",
            "total": {"$sum": {"$ifNull": ["$amount", 0]}},
            "count": {"$sum": 1},
        }},
    ])
    total_income = 0.0
    total_expense = 0.0
    async for row in agg_cursor:
        amt = safe_num(row.get("total", 0))
        if row["_id"] == "income":
            total_income = amt
        elif row["_id"] == "expense":
            total_expense = amt

    # Per-category lifetime aggregation.
    by_category: Dict[str, Dict[str, float]] = {}
    cat_cursor = _db.finance_transactions.aggregate([
        {"$match": {"artist_id": artist_id}},
        {"$group": {
            "_id": {"category": "$category", "type": "$type"},
            "total": {"$sum": {"$ifNull": ["$amount", 0]}},
            "count": {"$sum": 1},
        }},
    ])
    async for row in cat_cursor:
        cat = (row["_id"].get("category") or
               ("other_income" if row["_id"].get("type") == "income" else "other_expense"))
        slot = by_category.setdefault(cat, {"income": 0.0, "expense": 0.0, "count": 0})
        slot[row["_id"].get("type", "expense")] = round(safe_num(row.get("total", 0)), 2)
        slot["count"] += int(row.get("count", 0))

    # Capital classification keeps opening cash and future label advances out
    # of earned career income. Legacy rows remain compatible by category.
    opening_categories = {"career_bonus"}
    external_categories = {"label_advance", "external_capital"}
    opening_capital = round(sum(v.get("income", 0.0) for k, v in by_category.items() if k in opening_categories), 2)
    external_capital = round(sum(v.get("income", 0.0) for k, v in by_category.items() if k in external_categories), 2)
    earned_income = round(max(0.0, total_income - opening_capital - external_capital), 2)
    operating_expense = round(total_expense, 2)
    operating_profit = round(earned_income - operating_expense, 2)

    # Recent transactions (still paginated).
    txs = await _db.finance_transactions.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("created_at", -1).limit(400).to_list(400)
    week = state["week"]
    weekly_income = sum(safe_num(t["amount"]) for t in txs if t["type"] == "income" and t["week"] == week)
    weekly_expense = sum(safe_num(t["amount"]) for t in txs if t["type"] == "expense" and t["week"] == week)

    biggest_expense = None
    biggest_amt = 0.0
    for t in txs:
        if t["type"] == "expense" and safe_num(t["amount"]) > biggest_amt:
            biggest_amt = safe_num(t["amount"])
            biggest_expense = {
                "reason": t.get("reason"),
                "amount": biggest_amt,
                "week": t.get("week"),
                "category": t.get("category", "other_expense"),
            }

    top_revenue_cat = None
    top_revenue_amt = 0.0
    for cat, v in by_category.items():
        if cat in _finance_income and v["income"] > top_revenue_amt:
            top_revenue_amt = v["income"]
            top_revenue_cat = {
                "category": cat,
                "label": _finance_income[cat],
                "amount": round(top_revenue_amt, 2),
            }

    weekly_summary = []
    for w in range(max(1, week - 5), week + 1):
        wi = sum(safe_num(t["amount"]) for t in txs if t["type"] == "income" and t["week"] == w)
        we = sum(safe_num(t["amount"]) for t in txs if t["type"] == "expense" and t["week"] == w)
        weekly_summary.append({
            "week": w,
            "income": round(wi, 2),
            "expense": round(we, 2),
            "net": round(wi - we, 2),
        })

    return {
        "balance": round(safe_num(state.get("money")), 2),
        "total_income": round(total_income, 2),
        "total_expense": round(total_expense, 2),
        "opening_capital": opening_capital,
        "external_capital": external_capital,
        "earned_income": earned_income,
        "operating_expense": operating_expense,
        "operating_profit": operating_profit,
        "economy_version": economy_service.ECONOMY_SYSTEM_VERSION,
        "weekly_income": round(weekly_income, 2),
        "weekly_expense": round(weekly_expense, 2),
        "weekly_net": round(weekly_income - weekly_expense, 2),
        "profit": round(total_income - total_expense, 2),
        "by_category": by_category,
        "biggest_expense": biggest_expense,
        "top_revenue_source": top_revenue_cat,
        "weekly_summary": weekly_summary,
        "category_labels": {**_finance_income, **_finance_expense},
        "transactions": [strip_id(t) for t in txs],
    }


@router.get("/analytics/{artist_id}")
async def analytics(artist_id: str):
    artist = await get_artist(artist_id)
    if not artist:
        raise HTTPException(404, "Not found")
    releases = await _db.releases.find(
        {"artist_id": artist_id, "status": "released"}, {"_id": 0}
    ).to_list(500)
    song_docs = await _db.songs.find(
        {"artist_id": artist_id, "is_deleted": False, "total_streams": {"$gt": 0}},
        {"_id": 0},
    ).to_list(1000)
    release_title_by_id = {str(row.get("id") or ""): row.get("title") for row in releases}
    top_songs = [
        {
            "song_id": song.get("id"),
            "title": song.get("title") or "Untitled",
            "streams": int(song.get("total_streams") or 0),
            "weekly_streams": int(song.get("weekly_streams") or 0),
            "release": release_title_by_id.get(str(song.get("canonical_primary_release_id") or "")),
            "skip_rate_estimate": song.get("skip_rate_estimate"),
            "completion_rate_estimate": song.get("completion_rate_estimate"),
        }
        for song in song_docs
    ]
    top_songs.sort(key=lambda x: (x["streams"], x["weekly_streams"]), reverse=True)
    total_streams = int(artist.get("total_streams") or sum(r.get("total_streams", 0) for r in releases))
    weekly_streams = int(
        artist.get("weekly_streams")
        or artist.get("streams_this_week")
        or sum(r.get("weekly_streams", 0) for r in releases)
    )

    plat_sum = {p: 0 for p in _platforms}
    for r in releases:
        for p, v in (r.get("platform_breakdown") or {}).items():
            plat_sum[p] = plat_sum.get(p, 0) + v

    reg_sum = {reg: 0 for reg in _regions}
    for r in releases:
        for reg, v in (r.get("region_breakdown") or {}).items():
            reg_sum[reg] = reg_sum.get(reg, 0) + v

    return {
        "total_streams": total_streams,
        "weekly_streams": weekly_streams,
        "monthly_listeners": artist.get("monthly_listeners", 0),
        "fans": artist.get("fans", 0),
        "top_songs": top_songs[:10],
        "platform_breakdown": plat_sum,
        "region_breakdown": reg_sum,
        "releases_count": len(releases),
    }


@router.get("/frontend-truth/{artist_id}")
async def frontend_canonical_truth(artist_id: str):
    """Read-only canonical payload used by frontend metrics and career stage.

    The endpoint never repairs or mutates the save. Missing platform metrics are
    returned as ``unavailable`` instead of being invented by UI multipliers.
    """
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Artist not found")
    releases = await _db.releases.find(
        {"artist_id": artist_id, "status": "released"}, {"_id": 0}
    ).sort("release_week", 1).to_list(500)
    clips = await _db.clips.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(200)
    return frontend_truth.build_frontend_truth(
        artist=artist,
        state=state,
        releases=releases,
        clips=clips,
    )


@router.get("/weekly-reports/{artist_id}")
async def weekly_reports(artist_id: str):
    rs = await _db.weekly_reports.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("week", -1).limit(10).to_list(10)
    return [strip_id(r) for r in rs]


@router.get("/weekly-reports/{artist_id}/report/{report_id}")
async def weekly_report_by_id(artist_id: str, report_id: str):
    """Return one immutable weekly report owned by the current save."""
    report = await _db.weekly_reports.find_one(
        {"artist_id": artist_id, "id": report_id}, {"_id": 0}
    )
    if not report:
        raise HTTPException(404, "Weekly report not found")
    return strip_id(report)


@router.get("/weekly-reports/{artist_id}/week/{week}")
async def weekly_report_by_week(artist_id: str, week: int):
    """Backward-compatible lookup for notifications created before report IDs were linked."""
    report = await _db.weekly_reports.find_one(
        {"artist_id": artist_id, "week": int(week)}, {"_id": 0}
    )
    if not report:
        raise HTTPException(404, "Weekly report not found")
    return strip_id(report)


@router.patch("/artist/{artist_id}")
async def update_artist_profile(artist_id: str, payload: ArtistProfileUpdate):
    """Update player's public profile (bio, images, social links, artist pick)."""
    artist = await _db.artists.find_one({"id": artist_id})
    if not artist:
        raise HTTPException(404, "Artist not found")
    update: Dict[str, Any] = {}
    if payload.bio is not None:
        update["bio_custom"] = payload.bio[:500]
    if payload.profile_image_b64 is not None:
        update["profile_image_b64"] = payload.profile_image_b64 or None
    if payload.banner_image_b64 is not None:
        update["banner_image_b64"] = payload.banner_image_b64 or None
    if payload.bio_image_b64 is not None:
        update["bio_image_b64"] = payload.bio_image_b64 or None
    if payload.social_links is not None:
        sl = {}
        for k in ("instagram", "tiktok", "twitter", "youtube", "website"):
            v = (payload.social_links.get(k) or "").strip()
            if v:
                sl[k] = v[:200]
        update["social_links"] = sl
    if payload.artist_pick_release_id is not None:
        update["artist_pick_release_id"] = payload.artist_pick_release_id or None
    if update:
        await _db.artists.update_one({"id": artist_id}, {"$set": update})
    updated = await _db.artists.find_one({"id": artist_id}, {"_id": 0})
    return {"artist": strip_id(updated)}


@router.post("/artist/{artist_id}/clip")
async def create_clip(artist_id: str, payload: ClipCreate):
    artist = await _db.artists.find_one({"id": artist_id})
    if not artist:
        raise HTTPException(404, "Artist not found")
    state = await get_game_state(artist_id)
    clip = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "title": (payload.title or "").strip()[:80] or "Clip",
        "text": (payload.text or "")[:500],
        "image_b64": payload.image_b64,
        "week": (state or {}).get("week", 1),
        "created_at": now_utc(),
    }
    await _db.clips.insert_one(clip.copy())
    return {"clip": strip_id(clip)}


@router.get("/artist/{artist_id}/clips")
async def list_artist_clips(artist_id: str):
    clips = await _db.clips.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("created_at", -1).to_list(50)
    return {"clips": [strip_id(c) for c in clips]}


@router.delete("/artist/{artist_id}/clip/{clip_id}")
async def delete_clip(artist_id: str, clip_id: str):
    res = await _db.clips.delete_one({"id": clip_id, "artist_id": artist_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Clip not found")
    return {"ok": True}
