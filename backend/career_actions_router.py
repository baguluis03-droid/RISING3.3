"""Career actions router for jobs, local gigs and skills training.

This module owns the early-career action endpoints and the weekly work/gig
resolver. It keeps Jobs/Skills logic out of server.py while preserving the
existing API contracts.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any, Callable, Dict, Optional
import random

from game_core import init_regional_popularity_safe
import economy_catalog
import economy_service
import press_media_system

router = APIRouter(prefix="/api")

db = None
get_artist: Optional[Callable[..., Any]] = None
get_game_state: Optional[Callable[..., Any]] = None
safe_num: Optional[Callable[..., float]] = None
apply_regional_popularity_gain: Optional[Callable[..., Dict[str, float]]] = None
add_finance: Optional[Callable[..., Any]] = None


def bind_context(
    db_instance,
    *,
    get_artist_func,
    get_game_state_func,
    safe_num_func,
    apply_regional_popularity_gain_func,
    add_finance_func,
):
    """Bind database and shared core helpers supplied by server.py."""
    global db, get_artist, get_game_state, safe_num, apply_regional_popularity_gain, add_finance
    db = db_instance
    economy_service.bind_db(db_instance)
    get_artist = get_artist_func
    get_game_state = get_game_state_func
    safe_num = safe_num_func
    apply_regional_popularity_gain = apply_regional_popularity_gain_func
    add_finance = add_finance_func


# =========================================================================
# EARLY CAREER — JOBS / WORK + LOCAL GIGS (PART 2 / 3 / 4)
# =========================================================================
JOBS_CATALOG = {
    "part_time": {
        "id": "part_time",
        "kind": "job",
        "name": "Part-time Job",
        "subtitle": "Bico estável, paga as contas",
        "icon": "briefcase",
        "weeks": 1,
        "energy_cost": 20,
        "money_range": [300, 600],
        "inspiration_range": [0, 0],
        "hype_range": [0, 0],
        "popularity_gain_range": [0.0, 0.0],
        "fans_range": [0, 0],
        "listeners_range": [0, 0],
        "min_home_pop": 0,
    },
    "freelance_creative": {
        "id": "freelance_creative",
        "kind": "job",
        "name": "Freelance Criativo",
        "subtitle": "Trampo criativo (design, redação, áudio)",
        "icon": "color-palette",
        "weeks": 1,
        "energy_cost": 25,
        "money_range": [500, 1000],
        "inspiration_range": [0, 3],
        "hype_range": [0, 0],
        "popularity_gain_range": [0.0, 0.0],
        "fans_range": [0, 0],
        "listeners_range": [0, 0],
        "min_home_pop": 0,
    },
    "studio_assistant": {
        "id": "studio_assistant",
        "kind": "job",
        "name": "Assistente de Estúdio",
        "subtitle": "Trabalho de session/assistente",
        "icon": "headset",
        "weeks": 1,
        "energy_cost": 35,
        "money_range": [800, 1500],
        "inspiration_range": [0, 2],
        "hype_range": [0, 2],
        "popularity_gain_range": [0.0, 0.0],
        "fans_range": [0, 0],
        "listeners_range": [0, 0],
        "min_home_pop": 0,
    },
    "content_creator": {
        "id": "content_creator",
        "kind": "job",
        "name": "Side Hustle de Conteúdo",
        "subtitle": "Vídeos curtos, monetização modesta",
        "icon": "videocam",
        "weeks": 1,
        "energy_cost": 15,
        "money_range": [200, 700],
        "inspiration_range": [0, 1],
        "hype_range": [0, 3],
        "popularity_gain_range": [0.0, 0.0],
        "fans_range": [0, 5],
        "listeners_range": [0, 10],
        "min_home_pop": 0,
    },
}

GIGS_CATALOG = {
    "open_mic": {
        "id": "open_mic",
        "kind": "gig",
        "name": "Open Mic",
        "subtitle": "Toque numa noite aberta. Conhecer gente.",
        "icon": "mic",
        "weeks": 1,
        "energy_cost": 12,
        "money_range": [40, 120],
        "popularity_gain_range": [0.1, 0.3],
        "fans_range": [5, 30],
        "listeners_range": [0, 20],
        "hype_range": [0, 1],
        "inspiration_range": [0, 2],
        "min_home_pop": 0,
    },
    "bar_performance": {
        "id": "bar_performance",
        "kind": "gig",
        "name": "Bar/Pub Show",
        "subtitle": "Set curto, plateia pequena, paga em dinheiro",
        "icon": "beer",
        "weeks": 1,
        "energy_cost": 22,
        "money_range": [120, 320],
        "popularity_gain_range": [0.2, 0.6],
        "fans_range": [20, 100],
        "listeners_range": [10, 80],
        "hype_range": [0, 2],
        "inspiration_range": [0, 1],
        "min_home_pop": 0,
    },
    "restaurant_lounge": {
        "id": "restaurant_lounge",
        "kind": "gig",
        "name": "Restaurante / Lounge",
        "subtitle": "Acústico de fundo, paga ok",
        "icon": "wine",
        "weeks": 1,
        "energy_cost": 18,
        "money_range": [180, 380],
        "popularity_gain_range": [0.2, 0.5],
        "fans_range": [15, 80],
        "listeners_range": [10, 60],
        "hype_range": [0, 1],
        "inspiration_range": [0, 1],
        "min_home_pop": 0,
    },
    "college_event": {
        "id": "college_event",
        "kind": "gig",
        "name": "Evento Universitário",
        "subtitle": "Plateia jovem, viraliza fácil",
        "icon": "school",
        "weeks": 1,
        "energy_cost": 28,
        "money_range": [240, 520],
        "popularity_gain_range": [0.3, 0.8],
        "fans_range": [40, 150],
        "listeners_range": [30, 150],
        "hype_range": [1, 3],
        "inspiration_range": [0, 2],
        "min_home_pop": 2,
    },
    "local_festival": {
        "id": "local_festival",
        "kind": "gig",
        "name": "Slot em Festival Local",
        "subtitle": "Subiu o nível — palco de festival",
        "icon": "flame",
        "weeks": 1,
        "energy_cost": 40,
        "money_range": [600, 1500],
        "popularity_gain_range": [0.5, 1.5],
        "fans_range": [100, 500],
        "listeners_range": [100, 1000],
        "hype_range": [2, 5],
        "inspiration_range": [1, 3],
        "min_home_pop": 5,
    },
}

# Money ranges are centrally discoverable while energy/fans/skill effects stay
# owned by the career-actions domain.
_EARLY_PRICING = economy_catalog.domain_pricing("early_career")
for _option_id, _money_range in (_EARLY_PRICING.get("jobs") or {}).items():
    if _option_id in JOBS_CATALOG:
        JOBS_CATALOG[_option_id]["money_range"] = list(_money_range)
for _option_id, _money_range in (_EARLY_PRICING.get("gigs") or {}).items():
    if _option_id in GIGS_CATALOG:
        GIGS_CATALOG[_option_id]["money_range"] = list(_money_range)

def _rand_in_range(rng) -> float:
    """Pick a number uniformly within [a, b]. Tolerant to ints/floats."""
    try:
        a, b = float(rng[0]), float(rng[1])
    except Exception:
        return 0.0
    if a == b:
        return a
    return random.uniform(min(a, b), max(a, b))

def _work_option_view(opt: Dict[str, Any], home_pop: float, state_money: float, state_energy: float) -> Dict[str, Any]:
    """Render-ready view for a job/gig option. Adds locked/affordable hints."""
    locked = home_pop < float(opt.get("min_home_pop", 0))
    out = dict(opt)
    out["locked"] = locked
    out["lock_reason"] = (
        f"Requer popularidade {int(opt.get('min_home_pop', 0))} no mercado natal."
        if locked else None
    )
    out["can_afford_energy"] = state_energy >= float(opt.get("energy_cost", 0))
    return out



# =========================================================================
# EARLY CAREER — WORK / GIGS RESOLVER (PART 2 / 3 / 4 / 5 / 8 / 9)
# =========================================================================
async def resolve_active_work(artist_id: str, current_week: int, new_week: int) -> Dict[str, Any]:
    """If there's an active job/gig on this save, apply its results.

    Save isolation: every mutation here is keyed by artist_id.
    - Money / energy / inspiration / hype: applied on game_states / artists.
    - Regional popularity (gigs only): clamped 0..100 on the home market.
    - Fans / monthly listeners (gigs only): applied on artists, never negative.
    - Income is recorded via add_finance under category 'work_income' / 'show_income'.

    Returns a summary dict (empty if nothing was active). Safe for legacy saves
    with no `active_job` / `active_gig` fields.
    """
    state = await get_game_state(artist_id)
    artist = await get_artist(artist_id)
    if not state or not artist:
        return {}
    active = state.get("active_job") or state.get("active_gig") or None
    if not active:
        return {}

    kind = active.get("kind")
    opt_id = active.get("id")
    catalog = JOBS_CATALOG if kind == "job" else GIGS_CATALOG
    opt = catalog.get(opt_id)
    if not opt:
        # Unknown action — clear it gracefully so the save doesn't get stuck.
        await db.game_states.update_one(
            {"artist_id": artist_id},
            {"$unset": {"active_job": "", "active_gig": ""}}
        )
        return {}

    # Roll the rewards.
    money = round(_rand_in_range(opt.get("money_range", [0, 0])), 2)
    insp_gain = round(_rand_in_range(opt.get("inspiration_range", [0, 0])), 2)
    hype_gain = round(_rand_in_range(opt.get("hype_range", [0, 0])), 2)
    pop_gain = round(_rand_in_range(opt.get("popularity_gain_range", [0, 0])), 3)
    fans_gain = int(_rand_in_range(opt.get("fans_range", [0, 0])))
    listeners_gain = int(_rand_in_range(opt.get("listeners_range", [0, 0])))

    # PART 6.4 — Skills lightly influence gigs (not jobs). High Performance /
    # Charisma improve fans + listeners gained at a gig. Capped so V1 skill
    # gains stay meaningful but never dominate the design.
    if kind == "gig":
        skills = artist.get("skills") or {}
        perf = int(skills.get("performance", 0) or 0)
        char = int(skills.get("charisma", 0) or 0)
        # +1% per skill point, capped at +60% across both skills combined.
        skill_mult = 1.0 + min(0.60, (perf + char) * 0.01)
        if fans_gain > 0:
            fans_gain = int(fans_gain * skill_mult)
        if listeners_gain > 0:
            listeners_gain = int(listeners_gain * skill_mult)
        if pop_gain > 0:
            pop_gain = round(pop_gain * (1.0 + min(0.30, perf * 0.005)), 3)

    # Inspiration remains a career-state effect. Money is handled by the
    # central economy authority so every income follows the same ledger path.
    await db.game_states.update_one(
        {"artist_id": artist_id},
        {"$inc": {"inspiration": insp_gain}}
    )

    # Apply on artist doc (hype, fans, monthly_listeners are here).
    home = artist.get("home_market") or "USA"
    rp = artist.get("regional_popularity") or {}
    if pop_gain > 0:
        rp = apply_regional_popularity_gain(rp, home, pop_gain)
    artist_set: Dict[str, Any] = {"regional_popularity": rp}
    if fans_gain or listeners_gain or hype_gain:
        artist_set["fans"] = max(0, int(artist.get("fans") or 0) + fans_gain)
        # monthly_listeners gain is additive and clamped non-negative.
        artist_set["monthly_listeners"] = max(
            0, int(artist.get("monthly_listeners") or 0) + listeners_gain
        )
        artist_set["hype"] = max(0.0, round(safe_num(artist.get("hype")) + hype_gain, 2))
    await db.artists.update_one({"id": artist_id}, {"$set": artist_set})

    # Canonical income transaction.
    if money > 0:
        category = "work_income" if kind == "job" else "show_income"
        reason = f"{'Trabalho' if kind == 'job' else 'Show local'}: {opt.get('name')}"
        await economy_service.apply_transaction(
            artist_id,
            new_week,
            "income",
            money,
            reason,
            category=category,
            metadata={
                "source_system": "career_actions",
                "work_kind": kind,
                "work_option_id": opt_id,
            },
            idempotency_key=f"career-work:{artist_id}:{new_week}:{kind}:{opt_id}",
            domain="early_career",
            action="resolve_work" if kind == "job" else "resolve_local_show",
        )

    # Clear the active action — V1 is one-shot per week (1-week duration).
    await db.game_states.update_one(
        {"artist_id": artist_id},
        {"$unset": {"active_job": "", "active_gig": ""}}
    )

    summary = {
        "kind": kind,
        "id": opt_id,
        "name": opt.get("name"),
        "money_gained": money,
        "inspiration_gained": insp_gain,
        "hype_gained": hype_gain,
        "popularity_gained": pop_gain,
        "popularity_market": home if pop_gain > 0 else None,
        "fans_gained": fans_gain,
        "listeners_gained": listeners_gain,
    }
    return summary


# =========================================================================
# WORK / JOBS / LOCAL GIGS — API endpoints
# =========================================================================
class StartWorkRequest(BaseModel):
    artist_id: str
    kind: str  # "job" | "gig"
    id: str    # option id from catalog


@router.get("/work/options/{artist_id}")
async def work_options(artist_id: str):
    """List available Jobs + Local Gigs for the active save.

    Each item is decorated with `locked` / `lock_reason` / `can_afford_energy`
    so the UI can render disabled states correctly.
    """
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")

    rp = init_regional_popularity_safe(artist.get("regional_popularity") or {})
    home = artist.get("home_market") or "USA"
    home_pop = float(rp.get(home, 0))
    money = safe_num(state.get("money"))
    energy = safe_num(state.get("energy"))

    jobs = [_work_option_view(o, home_pop, money, energy) for o in JOBS_CATALOG.values()]
    gigs = [_work_option_view(o, home_pop, money, energy) for o in GIGS_CATALOG.values()]

    return {
        "home_market": home,
        "home_market_popularity": round(home_pop, 2),
        "energy": round(energy, 2),
        "money": round(money, 2),
        "active": state.get("active_job") or state.get("active_gig") or None,
        "jobs": jobs,
        "gigs": gigs,
    }


@router.post("/work/start")
async def work_start(req: StartWorkRequest):
    """Schedule a job or local gig for the next Advance Week.

    V1 rule: ONE active action at a time per save (job OR gig). Energy is
    consumed immediately. Resolves on next Advance Week.
    """
    if req.kind not in ("job", "gig"):
        raise HTTPException(400, "kind must be 'job' or 'gig'")
    catalog = JOBS_CATALOG if req.kind == "job" else GIGS_CATALOG
    opt = catalog.get(req.id)
    if not opt:
        raise HTTPException(404, f"Unknown {req.kind}: {req.id}")

    artist = await get_artist(req.artist_id)
    state = await get_game_state(req.artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")

    # Lock: home market popularity threshold.
    rp = init_regional_popularity_safe(artist.get("regional_popularity") or {})
    home = artist.get("home_market") or "USA"
    home_pop = float(rp.get(home, 0))
    if home_pop < float(opt.get("min_home_pop", 0)):
        raise HTTPException(400, f"Requer popularidade {int(opt['min_home_pop'])} no mercado natal ({home}).")

    # Already busy this week — V1 stacking rule.
    if state.get("active_job") or state.get("active_gig"):
        raise HTTPException(400, "Você já tem uma atividade marcada para essa semana.")

    # Energy gate.
    energy = safe_num(state.get("energy"))
    cost = float(opt.get("energy_cost", 0))
    if energy < cost:
        raise HTTPException(400, f"Energia insuficiente. Precisa de {int(cost)}, você tem {int(energy)}.")

    # Persist + spend energy immediately.
    field = "active_job" if req.kind == "job" else "active_gig"
    payload = {
        "id": opt["id"],
        "kind": opt["kind"],
        "name": opt.get("name"),
        "scheduled_week": int(state["week"]),
        "weeks": int(opt.get("weeks", 1)),
        "energy_cost": cost,
    }
    await db.game_states.update_one(
        {"artist_id": req.artist_id},
        {
            "$set": {field: payload},
            "$inc": {"energy": -cost},
        }
    )
    fresh = await get_game_state(req.artist_id)
    return {
        "ok": True,
        "active": payload,
        "energy_after": round(safe_num(fresh.get("energy")), 2),
    }


@router.post("/work/cancel/{artist_id}")
async def work_cancel(artist_id: str):
    """Cancel the active job/gig. Refunds half the energy spent so the player
    isn't punished for changing their mind early in the week.
    """
    state = await get_game_state(artist_id)
    if not state:
        raise HTTPException(404, "Save not found")
    active = state.get("active_job") or state.get("active_gig")
    if not active:
        return {"ok": True, "refund": 0}
    refund = round(float(active.get("energy_cost") or 0) * 0.5, 2)
    await db.game_states.update_one(
        {"artist_id": artist_id},
        {"$unset": {"active_job": "", "active_gig": ""}, "$inc": {"energy": refund}}
    )
    return {"ok": True, "refund": refund}


# =========================================================================
# SKILLS V1 — simple training loop (PART 6)
# =========================================================================
# Training is an instant action: costs Energy / Inspiration, returns small XP
# on the targeted skill. Designed so the player has meaningful weekly choices
# beyond Jobs / Gigs / Releases without becoming a daily grind exploit.
SKILL_TRAINING_CATALOG = {
    "vocal_practice": {
        "id": "vocal_practice",
        "skill": "vocals",
        "name": "Treino Vocal",
        "subtitle": "Aquecimento + ensaio de afinação",
        "icon": "mic-circle",
        "energy_cost": 12,
        "inspiration_cost": 0,
        "gain_range": [1, 3],
    },
    "performance_rehearsal": {
        "id": "performance_rehearsal",
        "skill": "performance",
        "name": "Ensaio de Performance",
        "subtitle": "Ensaio cênico, presença de palco",
        "icon": "play-circle",
        "energy_cost": 15,
        "inspiration_cost": 0,
        "gain_range": [1, 3],
    },
    "songwriting_session": {
        "id": "songwriting_session",
        "skill": "songwriting",
        "name": "Sessão de Composição",
        "subtitle": "Estudo de letra, melodia e estrutura",
        "icon": "create",
        "energy_cost": 10,
        "inspiration_cost": 6,
        "gain_range": [1, 3],
    },
    "production_study": {
        "id": "production_study",
        "skill": "production",
        "name": "Estudo de Produção",
        "subtitle": "Mistura, beat-making, arranjo",
        "icon": "musical-notes",
        "energy_cost": 8,
        "inspiration_cost": 6,
        "gain_range": [1, 3],
    },
    "charisma_workout": {
        "id": "charisma_workout",
        "skill": "charisma",
        "name": "Treino de Carisma",
        "subtitle": "Persona, mídia e branding",
        "icon": "star",
        "energy_cost": 8,
        "inspiration_cost": 4,
        "gain_range": [1, 2],
    },
}

# Reasonable per-skill cap for V1 — keeps the early game grounded.
SKILL_MAX_V1 = 100


def _skill_option_view(opt: Dict[str, Any], skills: Dict[str, Any], state_energy: float, state_insp: float) -> Dict[str, Any]:
    out = dict(opt)
    out["current_level"] = int(skills.get(opt["skill"], 0) or 0)
    out["can_afford_energy"] = state_energy >= float(opt.get("energy_cost", 0))
    out["can_afford_inspiration"] = state_insp >= float(opt.get("inspiration_cost", 0))
    out["maxed"] = out["current_level"] >= SKILL_MAX_V1
    return out


@router.get("/skills/options/{artist_id}")
async def skills_options(artist_id: str):
    """List Skills V1 training actions decorated with current state."""
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    skills = artist.get("skills") or {}
    energy = safe_num(state.get("energy"))
    insp = safe_num(state.get("inspiration"))
    options = [_skill_option_view(o, skills, energy, insp) for o in SKILL_TRAINING_CATALOG.values()]
    return {
        "skills": {k: int(v or 0) for k, v in skills.items()},
        "energy": round(energy, 2),
        "inspiration": round(insp, 2),
        "options": options,
        "max_level": SKILL_MAX_V1,
    }


class SkillTrainRequest(BaseModel):
    artist_id: str
    training_id: str


@router.post("/skills/train")
async def skills_train(req: SkillTrainRequest):
    """Run a single skill training step. Costs Energy + maybe Inspiration."""
    opt = SKILL_TRAINING_CATALOG.get(req.training_id)
    if not opt:
        raise HTTPException(404, f"Treino desconhecido: {req.training_id}")

    artist = await get_artist(req.artist_id)
    state = await get_game_state(req.artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")

    energy_cost = float(opt.get("energy_cost", 0))
    insp_cost = float(opt.get("inspiration_cost", 0))
    energy = safe_num(state.get("energy"))
    insp = safe_num(state.get("inspiration"))
    if energy < energy_cost:
        raise HTTPException(400, f"Energia insuficiente. Precisa de {int(energy_cost)}.")
    if insp < insp_cost:
        raise HTTPException(400, f"Inspiração insuficiente. Precisa de {int(insp_cost)}.")

    skill_key = opt["skill"]
    skills = artist.get("skills") or {}
    current = int(skills.get(skill_key, 0) or 0)
    if current >= SKILL_MAX_V1:
        raise HTTPException(400, "Você já atingiu o nível máximo (V1) para essa skill.")

    gain = int(_rand_in_range(opt.get("gain_range", [1, 1])))
    # Clamp so we never overshoot the cap.
    gain = max(1, min(gain, SKILL_MAX_V1 - current))

    await db.game_states.update_one(
        {"artist_id": req.artist_id},
        {"$inc": {"energy": -energy_cost, "inspiration": -insp_cost}},
    )
    await db.artists.update_one(
        {"id": req.artist_id},
        {"$inc": {f"skills.{skill_key}": gain}},
    )
    # Clamp defensively against negatives.
    fresh_state = await get_game_state(req.artist_id)
    fixes = {}
    if safe_num(fresh_state.get("energy")) < 0:
        fixes["energy"] = 0
    if safe_num(fresh_state.get("inspiration")) < 0:
        fixes["inspiration"] = 0
    if fixes:
        await db.game_states.update_one({"artist_id": req.artist_id}, {"$set": fixes})

    refreshed_artist = await get_artist(req.artist_id)
    new_level = int((refreshed_artist.get("skills") or {}).get(skill_key, 0) or 0)
    return {
        "ok": True,
        "training_id": req.training_id,
        "skill": skill_key,
        "gain": gain,
        "new_level": new_level,
        "energy_after": round(safe_num((fresh_state or {}).get("energy")), 2),
        "inspiration_after": round(safe_num((fresh_state or {}).get("inspiration")), 2),
    }


# =========================================================================
# PRESS / MEDIA SYSTEM V2.7 — Calendar / Media Agent
# =========================================================================
# The router is already mounted by server.py, so Press endpoints live here to
# keep server.py untouched. Actual gameplay logic lives in press_media_system.py.

@router.get("/press/{artist_id}")
async def press_overview(artist_id: str):
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    return await press_media_system.list_press(db, artist_id)


@router.get("/press/{artist_id}/opportunities")
async def press_opportunities(artist_id: str):
    data = await press_overview(artist_id)
    return {
        "artist_id": artist_id,
        "week": data.get("week"),
        "available": data.get("available", []),
        "scheduled": data.get("scheduled", []),
        "summary": data.get("summary", {}),
        "relationships": data.get("relationships", []),
        "calendar": data.get("calendar", {}),
        "press_agent_version": data.get("press_agent_version"),
    }


@router.get("/press/{artist_id}/history")
async def press_history(artist_id: str):
    data = await press_overview(artist_id)
    return {
        "artist_id": artist_id,
        "week": data.get("week"),
        "history": data.get("history", []),
        "summary": data.get("summary", {}),
        "relationships": data.get("relationships", []),
        "press_agent_version": data.get("press_agent_version"),
    }


@router.get("/press/{artist_id}/audit")
async def press_audit(artist_id: str):
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    data = await press_media_system.list_press(db, artist_id, include_debug=True)
    return {
        "artist_id": artist_id,
        "week": data.get("week"),
        "audit": data.get("audit", {}),
        "summary": data.get("summary", {}),
        "debug": data.get("debug", {}),
    }


@router.post("/press/{artist_id}/opportunities/{opportunity_id}/accept")
async def press_accept(artist_id: str, opportunity_id: str):
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    try:
        return await press_media_system.accept_opportunity(db, artist_id, opportunity_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/press/{artist_id}/opportunities/{opportunity_id}/decline")
async def press_decline(artist_id: str, opportunity_id: str):
    artist = await get_artist(artist_id)
    state = await get_game_state(artist_id)
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    try:
        return await press_media_system.decline_opportunity(db, artist_id, opportunity_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
