"""World / legacy social endpoints for Rising Star.

This router owns the old social feed/world/NPC/news endpoints that power Lens,
TokTok, VideoTube, News, Fanbase and miscellaneous world inspection screens.
It is intentionally refactor-only: behavior is preserved from server.py.
"""
from __future__ import annotations

import asyncio
import random
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import roster_loader
import world_engine
import world_engine_sim
import npc_catalog_timeline
import listener_baseline
import background_artists
import notifications_service
import core_reality_engine
from system_agents import release_catalog_agent, npc_agent

router = APIRouter(prefix="/api")

db = None
_get_artist: Callable[[str], Awaitable[Optional[Dict[str, Any]]]] | None = None
_get_game_state: Callable[[str], Awaitable[Optional[Dict[str, Any]]]] | None = None
_ai_json: Callable[[str, str], Awaitable[Any]] | None = None
_now_utc: Callable[[], str] | None = None
_strip_id: Callable[[Dict[str, Any]], Dict[str, Any]] | None = None
_color_from_id_func: Callable[..., str] | None = None


def bind_context(
    db_param,
    *,
    get_artist,
    get_game_state,
    ai_json,
    now_utc,
    strip_id,
    color_from_id,
):
    global db, _get_artist, _get_game_state, _ai_json, _now_utc, _strip_id, _color_from_id_func
    db = db_param
    _get_artist = get_artist
    _get_game_state = get_game_state
    _ai_json = ai_json
    _now_utc = now_utc
    _strip_id = strip_id
    _color_from_id_func = color_from_id


async def get_artist(artist_id: str):
    if _get_artist is None:
        raise RuntimeError("world_router.bind_context() was not called")
    return await _get_artist(artist_id)


async def get_game_state(artist_id: str):
    if _get_game_state is None:
        raise RuntimeError("world_router.bind_context() was not called")
    return await _get_game_state(artist_id)


async def ai_json(system: str, prompt: str):
    if _ai_json is None:
        return None
    return await _ai_json(system, prompt)


def now_utc():
    if _now_utc is None:
        raise RuntimeError("world_router.bind_context() was not called")
    return _now_utc()


def strip_id(doc: Dict[str, Any]) -> Dict[str, Any]:
    if _strip_id is None:
        raise RuntimeError("world_router.bind_context() was not called")
    return _strip_id(doc)


def _color_from_id(*args, **kwargs):
    if _color_from_id_func is None:
        return "#7B3CFF"
    return _color_from_id_func(*args, **kwargs)


class SocialPostCreate(BaseModel):
    artist_id: str
    platform: str  # pulse, lens, toktok, videotube
    content: str
    post_type: str = "text"  # text, photo, video, story

# =========================================================================
# SOCIAL
# =========================================================================
@router.post("/social/post")
async def create_social_post(req: SocialPostCreate):
    state = await get_game_state(req.artist_id)
    if not state:
        raise HTTPException(404, "Artist not found")
    post = {
        "id": str(uuid.uuid4()),
        "artist_id": req.artist_id,
        "platform": req.platform.lower(),
        "content": req.content[:500],
        "post_type": req.post_type,
        "week": state["week"],
        "likes": random.randint(50, 5000),
        "reposts": random.randint(5, 800),
        "comments": random.randint(5, 500),
        "created_at": now_utc()
    }
    await db.social_posts.insert_one(post.copy())
    # Trigger AI replies asynchronously (don't block)
    asyncio.create_task(_gen_replies_for_post(post))
    return strip_id(post)

async def _gen_replies_for_post(post):
    sys = "Você gera 3 respostas curtas, variadas (fã, hater, neutro) a um post de artista. Retorne JSON array de {type, username, content}. Português."
    prompt = f"Plataforma: {post['platform']}. Post: '{post['content']}'."
    arr = await ai_json(sys, prompt)
    if not isinstance(arr, list):
        return
    for r in arr[:3]:
        await db.social_comments.insert_one({
            "id": str(uuid.uuid4()),
            "artist_id": post["artist_id"],
            "platform": post["platform"],
            "type": r.get("type", "fan"),
            "content": (r.get("content") or "")[:200],
            "week": post["week"],
            "username": r.get("username") or f"@user{random.randint(10,9999)}",
            "post_id": post["id"],
            "created_at": now_utc(),
        })

@router.get("/social/feed/{artist_id}")
async def social_feed(artist_id: str, platform: str = "pulse"):
    posts = await db.social_posts.find({"artist_id": artist_id, "platform": platform}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    comments = await db.social_comments.find({"artist_id": artist_id, "platform": platform}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    return {"posts": [strip_id(p) for p in posts], "comments": [strip_id(c) for c in comments]}

@router.get("/news/{artist_id}")
async def list_news(artist_id: str):
    ns = await db.news_articles.find({"artist_id": artist_id}, {"_id": 0}).sort("created_at", -1).limit(40).to_list(40)
    return [strip_id(n) for n in ns]

# =========================================================================
# FINANCES
# =========================================================================
# =========================================================================
# NPCs / ANALYTICS
# =========================================================================
@router.get("/npcs/{artist_id}")
async def list_npcs(artist_id: str):
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(300)
    out = []
    for n in npcs:
        out.append(strip_id(world_engine.enrich_legacy_npc(n)))
    return out

@router.get("/world/engine/stats/{artist_id}")
async def world_engine_stats(artist_id: str):
    """World Engine health snapshot with 2.4C catalog/cadence diagnostics."""
    npcs, releases, plans, player_releases, state = await asyncio.gather(
        db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400),
        db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).to_list(2000),
        db.npc_annual_plans.find({"artist_id": artist_id}, {"_id": 0}).to_list(1000),
        db.releases.find({"artist_id": artist_id}, {"_id": 0}).to_list(1000),
        db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}),
    )
    by_tier: Dict[str, int] = {}
    by_region: Dict[str, int] = {}
    by_genre: Dict[str, int] = {}
    real_count = 0
    for n in npcs:
        world_engine.enrich_legacy_npc(n)
        by_tier[n.get("career_tier", "unknown")] = by_tier.get(n.get("career_tier", "unknown"), 0) + 1
        by_region[n.get("region", "unknown")] = by_region.get(n.get("region", "unknown"), 0) + 1
        by_genre[n.get("main_genre", "Pop")] = by_genre.get(n.get("main_genre", "Pop"), 0) + 1
        if n.get("is_real_artist"):
            real_count += 1

    timeline = npc_catalog_timeline.audit_opening_timeline(npcs, releases)
    plan_album_max = 0
    plan_album_violations = []
    for plan in plans:
        count = sum(
            1 for kinds in (plan.get("weeks") or {}).values()
            for kind in list(kinds or []) if str(kind).lower() == "album"
        )
        plan_album_max = max(plan_album_max, count)
        if count > npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR:
            plan_album_violations.append({"npc_id": plan.get("npc_id"), "year": plan.get("year"), "albums": count})

    release_catalog_audit = release_catalog_agent.audit_release_collection(
        [*releases, *player_releases],
        current_week=int((state or {}).get("week") or 0),
    )

    return {
        "total_npcs": len(npcs),
        "real_artists": real_count,
        "fictional_artists": len(npcs) - real_count,
        "by_tier": by_tier,
        "by_region": by_region,
        "by_genre": by_genre,
        "catalog_timeline": {
            **timeline,
            "npc_album_cap_per_year": npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR,
            "annual_plan_max_albums": plan_album_max,
            "annual_plan_album_violations": plan_album_violations,
        },
        "release_catalog_cover_agent": release_catalog_audit,
        "npc_world_identity_behavior_agent": npc_agent.audit_profiles(roster_loader.get_artists()),
    }


@router.get("/world/npc-agent/audit/{artist_id}")
async def npc_agent_audit(artist_id: str):
    """QA-readable cross-save NPC behavior/profile integrity audit."""
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    roster_audit = npc_agent.audit_profiles(roster_loader.get_artists())
    missing_runtime = []
    invalid_runtime = []
    behavior_counts: Dict[str, int] = {}
    state_counts: Dict[str, int] = {}
    archetype_counts: Dict[str, int] = {}
    legacy_floor_violations = []
    identity_mismatches = []
    missing_profile_images = []
    heat_range_violations = []
    legacy_seed_missing = []
    social_behavior_missing = []
    listener_baseline_mismatches = []
    listener_floor_violations = []
    listener_runtime_samples = []
    earned_listener_npcs = 0
    temporary_listener_npcs = 0
    total_earned_listeners = 0
    roster_rows = roster_loader.get_artists()
    baseline_audit = listener_baseline.audit_baseline(roster_rows)
    roster_by_id = {str(row.get("id") or ""): row for row in roster_rows}
    for npc in npcs:
        npc_id = str(npc.get("id") or "")
        roster_row = roster_by_id.get(npc_id) or {}
        if npc.get("npc_agent_version") != npc_agent.NPC_AGENT_VERSION:
            missing_runtime.append(npc_id)
        if not npc.get("primary_archetype") or not npc.get("release_behavior"):
            invalid_runtime.append(npc_id)
        if int(npc.get("legacy_score") or 0) < int(npc.get("legacy_floor") or 0):
            legacy_floor_violations.append(npc_id)
        if str(npc.get("name") or npc.get("display_name") or "") != str(roster_row.get("display_name") or ""):
            identity_mismatches.append(npc_id)
        if not (npc.get("avatar_external_url") or npc.get("avatar_asset") or npc.get("avatar_url")):
            missing_profile_images.append(npc_id)
        heat = float(npc.get("current_heat") if npc.get("current_heat") is not None else -1)
        if heat < 0 or heat > 100:
            heat_range_violations.append(npc_id)
        if npc.get("legacy_score_seed") is None:
            legacy_seed_missing.append(npc_id)
        if npc.get("social_activity") is None or not npc.get("social_voice"):
            social_behavior_missing.append(npc_id)
        expected_base = listener_baseline.get_baseline(npc_id, 0)
        runtime_base = int(npc.get("immutable_real_listener_base") or 0)
        earned = max(0, int(npc.get("earned_loyal_listeners") or 0))
        protected = expected_base + earned
        visible = int(npc.get("current_monthly_listeners") or npc.get("monthly_listeners") or 0)
        if runtime_base != expected_base or npc.get("listener_baseline_version") != listener_baseline.LISTENER_BASELINE_VERSION:
            listener_baseline_mismatches.append(npc_id)
        if visible < protected or int(npc.get("loyal_monthly_listeners") or 0) < protected:
            listener_floor_violations.append(npc_id)
        if earned > 0:
            earned_listener_npcs += 1
            total_earned_listeners += earned
        temporary = max(0, int(npc.get("temporary_release_audience") or 0))
        if temporary > 0:
            temporary_listener_npcs += 1
        if len(listener_runtime_samples) < 8 and (earned > 0 or temporary > 0):
            listener_runtime_samples.append({
                "npc_id": npc_id,
                "name": npc.get("name") or npc.get("display_name"),
                "immutable_real_listener_base": expected_base,
                "earned_loyal_listeners": earned,
                "temporary_release_audience": temporary,
                "protected_listener_floor": protected,
                "current_monthly_listeners": visible,
            })
        behavior = str(npc.get("release_behavior") or "missing")
        state = str(npc.get("career_state") or "missing")
        archetype = str(npc.get("primary_archetype") or "missing")
        behavior_counts[behavior] = behavior_counts.get(behavior, 0) + 1
        state_counts[state] = state_counts.get(state, 0) + 1
        archetype_counts[archetype] = archetype_counts.get(archetype, 0) + 1
    ok = bool(roster_audit.get("ok")) and not any([
        missing_runtime, invalid_runtime, legacy_floor_violations, identity_mismatches,
        missing_profile_images, heat_range_violations, legacy_seed_missing,
        social_behavior_missing, listener_baseline_mismatches,
        listener_floor_violations,
    ]) and bool(baseline_audit.get("ok"))
    listener_floor_pool = background_artists.background_pool_summary(artist_id)
    return {
        "ok": ok,
        "npc_agent_version": npc_agent.NPC_AGENT_VERSION,
        "profile_version": npc_agent.NPC_BEHAVIOR_PROFILE_VERSION,
        "identity_policy": "preserve_real_artist_names_and_existing_profile_images",
        "runtime_npc_count": len(npcs),
        "roster_audit": roster_audit,
        "runtime_missing_agent": missing_runtime,
        "runtime_invalid_profiles": invalid_runtime,
        "legacy_floor_violations": legacy_floor_violations,
        "identity_mismatches": identity_mismatches,
        "missing_profile_images": missing_profile_images,
        "current_heat_range_violations": heat_range_violations,
        "legacy_seed_missing": legacy_seed_missing,
        "social_behavior_missing": social_behavior_missing,
        "listener_baseline_audit": baseline_audit,
        "listener_baseline_mismatches": listener_baseline_mismatches,
        "listener_floor_violations": listener_floor_violations,
        "listener_baseline_policy": listener_baseline.LISTENER_BASELINE_POLICY,
        "listener_baseline_runtime_sync": False,
        "listener_runtime": {
            "earned_listener_npcs": earned_listener_npcs,
            "temporary_listener_npcs": temporary_listener_npcs,
            "total_earned_listeners": total_earned_listeners,
            "samples": listener_runtime_samples,
        },
        "listener_floor_pool": listener_floor_pool,
        # Backward-compatible alias for older QA reports.
        "discovery_reservoir": listener_floor_pool,
        "release_behavior_counts": behavior_counts,
        "career_state_counts": state_counts,
        "archetype_counts": archetype_counts,
    }

@router.get("/world/engine/ranking/{artist_id}")
async def world_engine_ranking(artist_id: str, limit: int = 100):
    """Ranking 100% derived from world_engine.global_artist_score.

    Acts as a fallback / source-of-truth when chart_entries are empty (e.g.
    week 1) and as a stable global view that includes the player too.
    """
    artist = await get_artist(artist_id)
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    scored: List[Dict[str, Any]] = []
    for n in npcs:
        world_engine.enrich_legacy_npc(n)
        npc_reality = core_reality_engine.get_npc_artist_reality_profile(n)
        n["commercial_tier"] = (npc_reality.get("commercial_power") or {}).get("tier")
        n["commercial_power_score"] = (npc_reality.get("commercial_power") or {}).get("score")
        n["artist_reality_contract_version"] = npc_reality.get("version")
        scored.append({
            **n,
            "_score": world_engine.global_artist_score(n),
            "is_player": False,
        })
    if artist:
        # Inject the player so they can show up in the global ranking.
        player_reality = core_reality_engine.get_artist_reality_profile(artist)
        player_view = {
            "id": artist.get("id"),
            "name": artist.get("stage_name"),
            "main_genre": artist.get("primary_genre"),
            "genre": artist.get("primary_genre"),
            "country": artist.get("country") or "—",
            "region": artist.get("region") or "—",
            "career_tier": player_reality.get("stage") or "unknown",
            "player_stage": player_reality.get("stage") or "unknown",
            "core_reality_version": player_reality.get("version"),
            "rating": 70,
            "hype": int(artist.get("hype", 0)),
            "popularity": int(artist.get("popularity", 0)),
            "monthly_listeners": int(artist.get("monthly_listeners", 0)),
            "fanbase": int(artist.get("fans", 0)),
            "followers": int(artist.get("fans", 0)),
            "chart_power": 1.0,
            "is_real_artist": False,
            "visual_palette": {"primary": "#1DB954", "secondary": "#00E5FF", "accent": "#FFFFFF"},
        }
        player_view["market_value"] = world_engine.compute_market_value(player_view)
        scored.append({**player_view, "_score": world_engine.global_artist_score(player_view), "is_player": True})

    scored.sort(key=lambda x: x["_score"], reverse=True)
    cap = max(1, min(200, int(limit or 100)))
    out = []
    player_idx: Optional[int] = None
    for i, n in enumerate(scored):
        if n.get("is_player"):
            player_idx = i
            break

    sliced = scored[:cap]
    for i, n in enumerate(sliced):
        n.pop("_score", None)
        n["global_rank"] = i + 1
        out.append(strip_id(n))

    # Always include the player so the spec invariant "player participates in
    # the same market" holds even on a fresh save where they rank > cap.
    if player_idx is not None and player_idx >= cap:
        p = scored[player_idx]
        p.pop("_score", None)
        p["global_rank"] = player_idx + 1
        out.append(strip_id(p))

    return {"artists": out, "total": len(scored)}

@router.get("/world/engine/compatibility/{artist_id}/{npc_id}")
async def world_engine_compatibility(artist_id: str, npc_id: str):
    artist = await get_artist(artist_id)
    npc = await db.npc_artists.find_one({"artist_id": artist_id, "id": npc_id}, {"_id": 0})
    if not artist or not npc:
        raise HTTPException(404, "Artist or NPC not found")
    world_engine.enrich_legacy_npc(npc)
    npc_reality = core_reality_engine.get_npc_artist_reality_profile(npc)
    return {
        "compatibility": world_engine.compatibility_score(artist, npc),
        "market_value": world_engine.compute_market_value(npc),
        "global_score": world_engine.global_artist_score(npc),
        "npc": {
            "id": npc["id"],
            "name": npc["name"],
            "rating": npc["rating"],
            "hype": npc["hype"],
            "main_genre": npc.get("main_genre"),
            "base_tier": npc_reality.get("base_tier"),
            "career_tier": npc_reality.get("base_tier"),
            "commercial_power": npc_reality.get("commercial_power"),
            "artist_reality_contract_version": npc_reality.get("version"),
            "relationship_with_player": npc.get("relationship_with_player"),
        },
    }


# =========================================================================
# WORLD ENGINE PART 2 — career timeline, event log, calendar, feat check
# =========================================================================
@router.get("/world/calendar")
async def world_engine_calendar(week: Optional[int] = None):
    """Industry calendar (week_of_year → season). If `week` is provided we
    also return the absolute-week metadata (year + week_of_year + season)."""
    out: Dict[str, Any] = {
        "weeks_per_year": world_engine_sim.WEEKS_PER_YEAR,
        "calendar": {str(w): s for w, s in world_engine_sim.INDUSTRY_CALENDAR.items()},
    }
    if week is not None:
        year, wy = world_engine_sim.year_and_week_of_year(int(week))
        out["query"] = {
            "absolute_week": int(week),
            "year": year,
            "week_of_year": wy,
            "season": world_engine_sim.INDUSTRY_CALENDAR.get(wy),
        }
    return out


@router.get("/world/event-log/{artist_id}")
async def world_event_log(artist_id: str, limit: int = 50, since_week: Optional[int] = None):
    """Chronological feed of world events for this save (NPC releases,
    comebacks, viral moments, flops, industry seasons, player hits/flops)."""
    q: Dict[str, Any] = {"artist_id": artist_id}
    if since_week is not None:
        q["week"] = {"$gte": int(since_week)}
    cap = max(1, min(200, int(limit or 50)))
    cursor = db.event_logs.find(q, {"_id": 0}).sort("created_at", -1).limit(cap)
    items = [strip_id(e) async for e in cursor]
    return {"events": items, "count": len(items)}


@router.get("/world/annual-plan/{artist_id}/{npc_id}")
async def world_annual_plan(artist_id: str, npc_id: str, year: Optional[int] = None):
    """Return the NPC's annual career plan for the given year (or current)."""
    npc = await db.npc_artists.find_one({"artist_id": artist_id, "id": npc_id}, {"_id": 0})
    if not npc:
        raise HTTPException(404, "NPC not found")
    if year is None:
        state = await get_game_state(artist_id)
        year = world_engine_sim.year_and_week_of_year(state["week"] if state else 1)[0]
    plan = await db.npc_annual_plans.find_one(
        {"artist_id": artist_id, "npc_id": npc_id, "year": int(year)}, {"_id": 0}
    )
    if not plan:
        # Lazily generate the plan if missing so the UI never sees a 404
        # for a freshly-loaded NPC mid-year.
        world_engine.enrich_legacy_npc(npc)
        normalized = roster_loader.normalize_release_behavior(npc.get("release_behavior"))
        if not normalized:
            normalized = world_engine_sim.assign_release_behavior(npc)
        if normalized != npc.get("release_behavior"):
            npc["release_behavior"] = normalized
            await db.npc_artists.update_one(
                {"artist_id": artist_id, "id": npc["id"]},
                {"$set": {"release_behavior": normalized}},
            )
        plan = world_engine_sim.generate_annual_plan(npc, int(year))
        await db.npc_annual_plans.insert_one(plan.copy())
    return strip_id(plan)


@router.get("/world/feat-check/{artist_id}/{npc_id}")
async def world_feat_check(artist_id: str, npc_id: str):
    """Foundation endpoint for future feat UI — decides whether an NPC would
    accept a collab from the player right now and at what price."""
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    npc = await db.npc_artists.find_one({"artist_id": artist_id, "id": npc_id}, {"_id": 0})
    if not artist or not state or not npc:
        raise HTTPException(404, "Artist or NPC not found")
    world_engine.enrich_legacy_npc(npc)
    year, _ = world_engine_sim.year_and_week_of_year(state["week"])
    plan = await db.npc_annual_plans.find_one(
        {"artist_id": artist_id, "npc_id": npc_id, "year": year}, {"_id": 0}
    )
    player_view = {
        "primary_genre": artist.get("primary_genre"),
        "hype": int(artist.get("hype", 0)),
        "popularity": int(artist.get("popularity", 40)),
    }
    decision = world_engine_sim.would_accept_feat(
        npc, player_view, current_week=state["week"], plan=plan,
    )
    npc_reality = core_reality_engine.get_npc_artist_reality_profile(npc)
    return {
        "decision": decision,
        "npc": {
            "id": npc["id"],
            "name": npc["name"],
            "base_tier": npc_reality.get("base_tier"),
            "career_tier": npc_reality.get("base_tier"),
            "commercial_power": npc_reality.get("commercial_power"),
            "artist_reality_contract_version": npc_reality.get("version"),
            "hype": npc.get("hype"),
            "release_behavior": npc.get("release_behavior"),
            "relationship_with_player": npc.get("relationship_with_player"),
            "label": npc.get("label"),
            "era": (plan or {}).get("era") if plan else None,
        },
    }



# =========================================================================
# WORLD / DIGITAL ECOSYSTEM
# =========================================================================
@router.get("/world/notifications/{artist_id}")
async def world_notifications(artist_id: str):
    """Notification counts per app for the smartphone home."""
    # Unread messages — counted from `career_messages` (the collection the
    # modern Messages app actually renders). Legacy `db.messages` are
    # intentionally NOT counted: they no longer feed any visible UI and
    # used to create phantom unread badges.
    actionable_message_types = [
        "system_welcome",
        "billbowl_cover_invite",
        "feat_request",
        "feat_invite",
        "feat_response",
        "industry_outreach",
        "label_offer",
        "press_request",
        "playlist_placement",
        "tour_offer",
        "festival_invite",
        "event_invite",
        "award_nomination",
        "award_win",
        "crisis_notice",
    ]
    msg_unread = await db.career_messages.count_documents({
        "artist_id": artist_id,
        "read": False,
        "message_type": {"$in": actionable_message_types},
    })
    notification_unread = await notifications_service.count_unread_notifications(db, artist_id)
    # Recent news (last 2 weeks)
    state = await get_game_state(artist_id)
    week = state["week"] if state else 0
    news_count = await db.news_articles.count_documents({"artist_id": artist_id, "week": {"$gte": max(0, week - 1)}})
    # Recent comments per platform
    plat_counts = {}
    for p in ["pulse", "lens", "toktok", "videotube"]:
        plat_counts[p] = await db.social_comments.count_documents(
            {"artist_id": artist_id, "platform": p, "week": {"$gte": max(0, week - 1)}}
        )
    # Recent player releases. Streamify/Apple Sound badges should reflect the
    # player's own catalog/performance, not every NPC release in the world.
    player_rel = await db.releases.count_documents({"artist_id": artist_id, "status": "released", "release_week": {"$gte": max(0, week - 1)}})

    return {
        "pulse": plat_counts.get("pulse", 0),
        "lens": plat_counts.get("lens", 0),
        "toktok": plat_counts.get("toktok", 0),
        "videotube": plat_counts.get("videotube", 0),
        "streamify": player_rel,
        "applesound": player_rel,
        "videotube-studio": player_rel,
        "toktok-center": player_rel,
        "radio": player_rel,
        "messages": msg_unread,
        "notifications": notification_unread,
        "news": news_count,
        "fanbase": plat_counts.get("pulse", 0) + plat_counts.get("lens", 0),
    }

@router.get("/world/trending/{artist_id}")
async def world_trending(artist_id: str):
    """Trending topics: charts + news + NPC + player content."""
    # Latest week
    latest = await db.chart_entries.find({"artist_id": artist_id}, {"_id": 0}).sort("week", -1).limit(1).to_list(1)
    week = latest[0]["week"] if latest else 0

    # Top from Global Hot 100
    top = await db.chart_entries.find({"artist_id": artist_id, "chart": "Global Hot 100", "week": week}, {"_id": 0}).sort("position", 1).limit(10).to_list(10)
    # Hashtags from news
    news = await db.news_articles.find({"artist_id": artist_id}, {"_id": 0}).sort("created_at", -1).limit(8).to_list(8)
    # Generate hashtags
    tags = []
    for n in news[:6]:
        hl = (n.get("headline") or "").split()
        key = next((w for w in hl if len(w) > 5 and w[0].isupper()), None)
        if key:
            tags.append({"tag": f"#{key.strip(',.;:!?')}", "posts": random.randint(800, 80000), "category": n.get("category", "topic")})
    # Trending sounds = recent releases
    sounds = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).limit(6).to_list(6)
    npc_sounds = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(6).to_list(6)
    sounds_list = []
    for s in sounds:
        sounds_list.append({"title": s["title"], "artist": "Você", "is_player": True, "streams": s.get("total_streams", 0), "cover_b64": s.get("cover_b64"), "cover_color": s.get("cover_color")})
    for s in npc_sounds:
        sounds_list.append({"title": s["title"], "artist": s.get("npc_name", "Artist"), "is_player": False, "streams": s.get("weekly_streams", 0), "cover_color": _color_from_id(s.get("id"), s.get("title"), s.get("npc_name"))})
    sounds_list.sort(key=lambda x: x["streams"], reverse=True)
    return {
        "top_chart": [strip_id(t) for t in top],
        "hashtags": tags[:8],
        "sounds": sounds_list[:10],
        "week": week,
    }

@router.get("/world/feed/{artist_id}")
async def world_feed(artist_id: str, platform: str = "pulse"):
    """Unified feed with player posts + NPC posts + AI comments + system posts (releases, news)."""
    state = await get_game_state(artist_id)
    week = state["week"] if state else 0
    artist = await get_artist(artist_id)

    # Player posts
    posts = await db.social_posts.find({"artist_id": artist_id, "platform": platform}, {"_id": 0}).sort("created_at", -1).limit(20).to_list(20)
    feed_items = []
    for p in posts:
        feed_items.append({
            "id": p["id"], "kind": "post", "platform": platform,
            "author": artist["stage_name"] if artist else "You",
            "handle": "@" + (artist["stage_name"].lower().replace(" ", "") if artist else "you"),
            "is_player": True, "content": p["content"],
            "likes": p.get("likes", 0), "reposts": p.get("reposts", 0), "comments": p.get("comments", 0),
            "week": p.get("week", week), "created_at": p.get("created_at"),
        })

    # NPC posts (synthesized from npc activity)
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(50)
    npc_releases = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(8).to_list(8)
    for nr in npc_releases[:6]:
        npc = next((n for n in npcs if n["id"] == nr.get("npc_id")), None)
        if not npc:
            continue
        templates = {
            "pulse": [
                f"acabei de soltar {nr['title']} 🔥 corre pra ouvir",
                f"obrigado a todos por {nr['title']} ❤️",
                f"semana incrível com {nr['title']} no top 10",
                f"vibe nova: {nr['title']} 🌌",
            ],
            "lens": [
                f"{nr['title']} cover reveal ✨",
                f"new era: {nr['title']}",
                f"bts da era {nr['title']}",
            ],
            "toktok": [
                f"#{nr['title'].replace(' ','').lower()} challenge tá rolando",
                "esse trecho viralizou — quem fez challenge?",
            ],
            "videotube": [
                f"Visualizer · {nr['title']}",
                f"{nr['title']} (Official Music Video)",
            ],
        }
        opts = templates.get(platform, templates["pulse"])
        content = random.choice(opts)
        feed_items.append({
            "id": f"npc-{nr['id']}-{platform}",
            "kind": "npc_post",
            "platform": platform,
            "author": npc["name"],
            "handle": "@" + npc["name"].lower().replace(" ", ""),
            "is_player": False,
            "content": content,
            "likes": int(npc["fanbase"] * random.uniform(0.005, 0.025)),
            "reposts": int(npc["fanbase"] * random.uniform(0.001, 0.008)),
            "comments": int(npc["fanbase"] * random.uniform(0.001, 0.005)),
            "week": nr["release_week"],
            "release_ref": {"title": nr["title"], "type": nr.get("release_type", "single")},
            "created_at": nr.get("created_at"),
        })

    # Comments as feed items (AI reactions)
    comments = await db.social_comments.find({"artist_id": artist_id, "platform": platform}, {"_id": 0}).sort("created_at", -1).limit(15).to_list(15)
    for c in comments:
        feed_items.append({
            "id": c["id"], "kind": "fan_comment", "platform": platform,
            "author": c["username"], "handle": c["username"],
            "is_player": False, "is_fan": True, "type": c.get("type", "fan"),
            "content": c["content"],
            "likes": random.randint(2, 500),
            "reposts": random.randint(0, 80),
            "comments": random.randint(0, 30),
            "week": c.get("week", week),
            "created_at": c.get("created_at"),
        })

    # Sort by created_at desc
    feed_items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return {"items": feed_items[:50], "week": week}


@router.get("/world/videos/{artist_id}")
async def world_videos(artist_id: str):
    """VideoTube catalog: player releases + NPC releases as videos."""
    artist = await get_artist(artist_id)
    p_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).to_list(50)
    npc_rel = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(20).to_list(20)
    videos = []
    for r in p_releases:
        videos.append({
            "id": f"vt-{r['id']}",
            "title": f"{r['title']} (Official Music Video)",
            "channel": artist["stage_name"] if artist else "—",
            "is_player": True,
            "views": int(r.get("total_streams", 0) * 0.4),
            "likes": int(r.get("total_streams", 0) * 0.02),
            "week": r.get("release_week", 0),
            "cover_b64": r.get("cover_b64"),
            "cover_color": r.get("cover_color"),
            "duration": "3:45",
            "category": r.get("release_type", "single"),
        })
    for r in npc_rel:
        weekly = r.get("weekly_streams", 0)
        videos.append({
            "id": f"vt-npc-{r['id']}",
            "title": f"{r['title']} ({'Visualizer' if random.random() < 0.5 else 'Music Video'})",
            "channel": r.get("npc_name", "—"),
            "is_player": False,
            "views": int(weekly * random.uniform(0.4, 0.9)),
            "likes": int(weekly * random.uniform(0.015, 0.03)),
            "week": r.get("release_week", 0),
            "cover_color": "#7B3CFF",
            "duration": f"{random.randint(2,5)}:{random.randint(10,59):02d}",
            "category": r.get("release_type", "single"),
        })
    videos.sort(key=lambda x: x["week"], reverse=True)
    return {"videos": videos}

@router.get("/world/stories/{artist_id}")
async def world_stories(artist_id: str):
    """Lens-style stories: recent releases + NPC activity."""
    p_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).limit(5).to_list(5)
    npc_rel = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(8).to_list(8)
    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(50)
    npc_by_id = {n["id"]: n for n in npcs}
    stories = []
    artist = await get_artist(artist_id)
    if artist and p_releases:
        stories.append({
            "id": "story-you",
            "author": artist["stage_name"],
            "is_player": True,
            "label": "Sua era",
            "cover_b64": p_releases[0].get("cover_b64"),
            "cover_color": p_releases[0].get("cover_color"),
        })
    for nr in npc_rel[:10]:
        npc = npc_by_id.get(nr.get("npc_id"))
        if not npc:
            continue
        stories.append({
            "id": f"story-{nr['id']}",
            "author": npc["name"],
            "is_player": False,
            "label": nr["title"],
            "cover_color": "#7B3CFF",
            "genre": npc["genre"],
        })
    return {"stories": stories}

# =========================================================================
# PROMOTIONS / PITCHES
# =========================================================================
# Streamify promotion routes live in backend/streamify_router.py; weekly pitch
# resolution lives in backend/game_loop_router.py.

# =========================================================================
# STREAMIFY: ARTIST PAGE + RELEASE DETAIL + SEARCH
# =========================================================================


# =========================================================================
# TOKTOK ANALYTICS + CHALLENGES
# =========================================================================
@router.get("/world/tok-analytics/{artist_id}")
async def world_tok_analytics(artist_id: str):
    artist = await get_artist(artist_id)
    p_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).to_list(50)
    sounds = []
    total_uses = 0
    total_video_views = 0
    for r in p_releases:
        streams = r.get("total_streams", 0)
        weekly = r.get("weekly_streams", 0)
        # Estimate sound uses ~3% of total streams
        uses = int(streams * 0.03 + weekly * 0.05)
        video_views = int(uses * random.uniform(35, 80))
        viral_score = min(100, int((weekly / max(1, streams or 1)) * 1000 + (uses / 1000)))
        sounds.append({
            "release_id": r["id"],
            "title": r["title"],
            "cover_b64": r.get("cover_b64"),
            "cover_color": r.get("cover_color"),
            "uses": uses,
            "video_views": video_views,
            "viral_score": viral_score,
            "weekly_uses": int(weekly * 0.05),
            "engagement_rate": round(min(95, 35 + viral_score * 0.4), 1),
        })
        total_uses += uses
        total_video_views += video_views
    sounds.sort(key=lambda x: x["uses"], reverse=True)

    return {
        "total_uses": total_uses,
        "total_video_views": total_video_views,
        "sounds": sounds,
        "followers": artist.get("fans", 0) if artist else 0,
        "trending_rank": (sounds[0]["viral_score"] if sounds else 0),
        "active_challenges": min(8, len([s for s in sounds if s["viral_score"] >= 35])),
    }

@router.get("/world/challenges/{artist_id}")
async def world_challenges(artist_id: str):
    """TokTok-style challenges built from trending hashtags + releases."""
    state = await get_game_state(artist_id)
    week = state["week"] if state else 0
    p_releases = await db.releases.find({"artist_id": artist_id, "status": "released"}, {"_id": 0}).sort("release_week", -1).limit(5).to_list(5)
    npc_rel = await db.npc_releases.find({"artist_id": artist_id}, {"_id": 0}).sort("release_week", -1).limit(8).to_list(8)
    challenges = []
    for r in p_releases:
        tag = "#" + r["title"].replace(" ", "").lower()[:18] + "challenge"
        challenges.append({
            "id": f"ch-{r['id']}",
            "tag": tag,
            "sound": r["title"],
            "artist": "Você",
            "is_player": True,
            "videos": int(r.get("total_streams", 0) * 0.04 + 1000),
            "color": r.get("cover_color") or "#FF0050",
            "cover_b64": r.get("cover_b64"),
            "week": r.get("release_week", week),
        })
    for r in npc_rel:
        tag = "#" + r["title"].replace(" ", "").lower()[:18] + "challenge"
        challenges.append({
            "id": f"ch-{r['id']}",
            "tag": tag,
            "sound": r["title"],
            "artist": r.get("npc_name", "—"),
            "is_player": False,
            "videos": int(r.get("weekly_streams", 0) * 0.08 + random.randint(500, 25000)),
            "color": "#7B3CFF",
            "week": r.get("release_week", week),
        })
    challenges.sort(key=lambda c: c["videos"], reverse=True)
    return {"challenges": challenges[:18], "week": week}









