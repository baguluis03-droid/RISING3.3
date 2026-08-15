"""Pre-game world bootstrap and fast save instantiation.

Sprint 2.4D prepares coherent, immutable world templates *before* the Save
Select screen is released.  Creating a career then clones one of those
prepared variants into an isolated save instead of generating 230 NPCs and
hundreds of releases while the player waits on the onboarding button.

Authority / safety rules
------------------------
- Template collections are immutable inputs; gameplay never mutates them.
- Every save receives new release / track / event / post ids.
- NPC ids may stay stable because the engine intentionally scopes them by
  ``artist_id``; mutable release/event ids are always remapped.
- A template generation is only made active after all variants pass integrity
  checks. Interrupted builds remain invisible and are rebuilt safely.
- Existing saves keep using their own save-scoped collections.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import roster_loader
import billbowl_v1
import title_registry_v2_3d
import npc_catalog_timeline
import listener_baseline
import background_artists
import artist_reality_contract
import space_identity
import world_engine
import world_engine_sim
import save_scope_registry
from system_agents import space_agent, npc_agent

logger = logging.getLogger(__name__)

WORLD_BOOTSTRAP_VERSION = (
    f"2.4D|{roster_loader.ROSTER_VERSION}|"
    f"{title_registry_v2_3d.TITLE_REGISTRY_VERSION}|"
    f"{npc_catalog_timeline.CATALOG_TIMELINE_VERSION}|{npc_agent.NPC_BEHAVIOR_PROFILE_VERSION}|{listener_baseline.LISTENER_BASELINE_VERSION}|{background_artists.DISCOVERY_RESERVOIR_VERSION}|{artist_reality_contract.ARTIST_REALITY_CONTRACT_VERSION}|pre-game-template-v7"
)
# Public compatibility identifier; WORLD_BOOTSTRAP_VERSION above invalidates
# stale templates when the canonical artist contract changes.
WORLD_BOOTSTRAP_MODEL = "2.8A1-pre-game-world-bootstrap-v6"
WORLD_BOOTSTRAP_META_ID = "global"
TEMPLATE_VARIANTS = 3
MIN_TEMPLATE_NPCS = 230
MIN_TEMPLATE_RELEASES = 250
MIN_TEMPLATE_SPACE_POSTS = 20

_TEMPLATE_COLLECTIONS: Tuple[str, ...] = (
    "world_template_npc_artists",
    "world_template_npc_releases",
    "world_template_npc_annual_plans",
    "world_template_event_logs",
    "world_template_space_posts",
    "world_template_space_trends",
)

_BOOTSTRAP_TASK: Optional[asyncio.Task] = None
_BOOTSTRAP_LOCK = asyncio.Lock()

_STEP_DEFS: Tuple[Tuple[str, str], ...] = (
    ("indexes", "Preparando banco e índices"),
    ("variant_1", "Construindo universo-base 1"),
    ("variant_2", "Construindo universo-base 2"),
    ("variant_3", "Construindo universo-base 3"),
    ("social", "Preparando o mundo social"),
    ("validation", "Validando Streamify, Billbowl e catálogos"),
    ("finalize", "Finalizando o universo"),
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _steps_payload(current_step: Optional[str], completed: Iterable[str]) -> List[Dict[str, Any]]:
    completed_set = set(completed)
    out: List[Dict[str, Any]] = []
    for step_id, label in _STEP_DEFS:
        status = "done" if step_id in completed_set else ("active" if step_id == current_step else "pending")
        out.append({"id": step_id, "label": label, "status": status})
    return out


def _public_status(doc: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    doc = dict(doc or {})
    version_matches = doc.get("version") == WORLD_BOOTSTRAP_VERSION
    raw_status = str(doc.get("status") or "not_started")
    if raw_status == "ready" and not version_matches:
        raw_status = "outdated"
    completed = list(doc.get("completed_steps") or [])
    current_step = doc.get("current_step")
    return {
        "status": raw_status,
        "ready": raw_status == "ready" and version_matches,
        "can_create_save": raw_status == "ready" and version_matches,
        "version": doc.get("version"),
        "required_version": WORLD_BOOTSTRAP_VERSION,
        "model": WORLD_BOOTSTRAP_MODEL,
        "progress": int(doc.get("progress") or (100 if raw_status == "ready" else 0)),
        "current_step": current_step,
        "current_step_label": doc.get("current_step_label"),
        "completed_steps": completed,
        "steps": _steps_payload(current_step, completed),
        "template_variants": int(doc.get("template_variants") or TEMPLATE_VARIANTS),
        "active_generation_id": doc.get("active_generation_id"),
        "counts": doc.get("counts") or {},
        "started_at": doc.get("started_at"),
        "completed_at": doc.get("completed_at"),
        "error": doc.get("error"),
    }


async def get_bootstrap_status(db: Any) -> Dict[str, Any]:
    doc = await db.world_bootstrap_meta.find_one({"id": WORLD_BOOTSTRAP_META_ID}, {"_id": 0})
    return _public_status(doc)


async def ensure_bootstrap_indexes(db: Any) -> None:
    await db.world_bootstrap_meta.create_index([("id", 1)], unique=True)
    for name in _TEMPLATE_COLLECTIONS:
        collection = db[name]
        await collection.create_index(
            [("generation_id", 1), ("variant", 1)],
        )
        await collection.create_index(
            [("bootstrap_version", 1), ("generation_id", 1), ("variant", 1)],
        )
    await db.world_template_npc_artists.create_index(
        [("generation_id", 1), ("variant", 1), ("slug", 1)],
    )
    await db.world_template_npc_releases.create_index(
        [("generation_id", 1), ("variant", 1), ("npc_id", 1)],
    )


async def _set_meta(db: Any, **fields: Any) -> None:
    fields["updated_at"] = _now_iso()
    await db.world_bootstrap_meta.update_one(
        {"id": WORLD_BOOTSTRAP_META_ID},
        {"$set": fields, "$setOnInsert": {"id": WORLD_BOOTSTRAP_META_ID}},
        upsert=True,
    )


async def _set_progress(
    db: Any,
    *,
    generation_id: str,
    progress: int,
    current_step: str,
    completed_steps: Sequence[str],
    current_step_label: Optional[str] = None,
    counts: Optional[Mapping[str, Any]] = None,
) -> None:
    label = current_step_label
    if not label:
        label = dict(_STEP_DEFS).get(current_step, current_step)
    payload: Dict[str, Any] = {
        "status": "building",
        "version": WORLD_BOOTSTRAP_VERSION,
        "generation_id": generation_id,
        "progress": max(0, min(99, int(progress))),
        "current_step": current_step,
        "current_step_label": label,
        "completed_steps": list(completed_steps),
        "template_variants": TEMPLATE_VARIANTS,
        "error": None,
    }
    if counts is not None:
        payload["counts"] = dict(counts)
    await _set_meta(db, **payload)


async def start_bootstrap(db: Any, *, force: bool = False) -> Dict[str, Any]:
    """Start or resume the global template build without blocking the request."""
    global _BOOTSTRAP_TASK
    status = await get_bootstrap_status(db)
    if status["ready"] and not force:
        return status
    if _BOOTSTRAP_TASK is not None and not _BOOTSTRAP_TASK.done():
        return await get_bootstrap_status(db)

    generation_id = str(uuid.uuid4())
    await _set_meta(
        db,
        status="building",
        version=WORLD_BOOTSTRAP_VERSION,
        generation_id=generation_id,
        progress=1,
        current_step="indexes",
        current_step_label=dict(_STEP_DEFS)["indexes"],
        completed_steps=[],
        template_variants=TEMPLATE_VARIANTS,
        started_at=_now_iso(),
        completed_at=None,
        error=None,
    )
    _BOOTSTRAP_TASK = asyncio.create_task(_build_bootstrap(db, generation_id))

    def _clear_task(task: asyncio.Task) -> None:
        global _BOOTSTRAP_TASK
        if _BOOTSTRAP_TASK is task:
            _BOOTSTRAP_TASK = None
        try:
            task.result()
        except Exception:
            # _build_bootstrap already persists a user-facing error.
            pass

    _BOOTSTRAP_TASK.add_done_callback(_clear_task)
    return await get_bootstrap_status(db)


async def _cleanup_temp_scope(db: Any, scope_id: str) -> None:
    await asyncio.gather(
        db.npc_artists.delete_many({"artist_id": scope_id}),
        db.npc_releases.delete_many({"artist_id": scope_id}),
        db.npc_annual_plans.delete_many({"artist_id": scope_id}),
    )


def _template_meta_fields(generation_id: str, variant: int, scope_id: str) -> Dict[str, Any]:
    return {
        "bootstrap_version": WORLD_BOOTSTRAP_VERSION,
        "generation_id": generation_id,
        "variant": int(variant),
        "template_scope_id": scope_id,
    }


def _with_template_meta(
    rows: Iterable[Mapping[str, Any]],
    *,
    generation_id: str,
    variant: int,
    scope_id: str,
) -> List[Dict[str, Any]]:
    meta = _template_meta_fields(generation_id, variant, scope_id)
    out: List[Dict[str, Any]] = []
    for raw in rows:
        row = copy.deepcopy(dict(raw))
        row.pop("_id", None)
        row.update(meta)
        out.append(row)
    return out


def _safe_handle(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "", str(value or "artist").lower())
    return "@" + (value[:22] or "artist")


def _social_scale(tier: str) -> Tuple[str, int]:
    key = str(tier or "mid").lower()
    return {
        "legend": ("global", 5),
        "superstar": ("national", 5),
        "established": ("emerging", 4),
        "big": ("emerging", 4),
        "mid": ("niche", 3),
        "emerging": ("local", 2),
    }.get(key, ("niche", 3))


def _initial_social_template(
    *,
    scope_id: str,
    variant: int,
    npcs: Sequence[Mapping[str, Any]],
    releases: Sequence[Mapping[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    """Create a varied, causal opening Space feed.

    The 2.4B seed treated every stored release as a launch and reused the
    artist portrait for media/critic/chart accounts. 2.4D interleaves official
    artists with independent voices, uses account-owned avatars and mixes
    release, chart, critical, regional and legacy/catalog conversation.
    """
    npc_by_id = {str(n.get("id")): dict(n) for n in npcs if n.get("id")}
    ordered = sorted(
        (dict(r) for r in releases if r.get("npc_id") and r.get("is_current_release", True)),
        key=lambda r: (int(r.get("weekly_streams") or 0), int(r.get("total_streams") or 0)),
        reverse=True,
    )
    # One seed topic per artist before any artist repeats.
    ranked: List[Dict[str, Any]] = []
    seen_npcs: set[str] = set()
    for release in ordered:
        npc_id = str(release.get("npc_id") or "")
        if not npc_id or npc_id in seen_npcs:
            continue
        seen_npcs.add(npc_id)
        ranked.append(release)
        if len(ranked) >= 24:
            break

    events: List[Dict[str, Any]] = []
    posts: List[Dict[str, Any]] = []
    trends: List[Dict[str, Any]] = []
    seen_trend_names: set[str] = set()
    now = datetime.now(timezone.utc)
    author_sequence = (
        "npc_artist", "fan", "chart_account", "critic", "fanbase", "pop_culture",
        "npc_artist", "insider", "fan", "chart_account", "critic", "pop_culture",
        "npc_artist", "fanbase", "fan", "critic", "chart_account", "insider",
        "npc_artist", "pop_culture", "fan", "fanbase", "critic", "chart_account",
    )
    chart_names = (("Chart Pulse", "@chartpulse"), ("Streaming Daily", "@streamingdaily"))
    critic_names = (("The Listening Room", "@listeningroom"), ("Pitch Notes", "@pitchnotes"))
    media_names = (("Pop Current", "@popcurrent"), ("Culture Pulse", "@culturepulse"))
    insider_names = (("Backstage Pass", "@backstagepass"), ("The Boardroom", "@theboardroom"))
    fan_names = (("lostinsound", "@lostinsound"), ("neonkid", "@neonkid"), ("afterglow", "@afterglow"))

    for idx, release in enumerate(ranked):
        npc = npc_by_id.get(str(release.get("npc_id"))) or {}
        npc_name = str(release.get("npc_name") or npc.get("name") or "Artist")
        title = str(release.get("title") or "New Release")
        rtype = str(release.get("release_type") or "single").lower()
        release_week = int(release.get("release_week") or 0)
        age = max(0, 1 - release_week)
        author_type = author_sequence[idx % len(author_sequence)]
        account_type = {
            "npc_artist": "artist_official",
            "fan": "generic_fan",
            "chart_account": "chart_account",
            "critic": "critic",
            "fanbase": "artist_fanpage",
            "pop_culture": "media",
            "insider": "insider",
        }[author_type]

        if idx % 6 == 5 and (npc.get("career_history") or {}).get("historical_hit_count", 0):
            event_kind = "catalog_resurgence"
            family = "legacy_catalog"
            description = f"{npc_name}'s catalog is gaining fresh attention in the opening cycle."
            linked_release = False
        elif age <= 1:
            event_kind = f"npc_release_{rtype}"
            family = "announcement" if author_type == "npc_artist" else "first_listen"
            description = f"{npc_name} releases {title}."
            linked_release = True
        elif age <= 5:
            event_kind = "release_momentum"
            family = "fan_excitement" if author_type in {"fan", "fanbase"} else "critical_reaction"
            description = f"{title} continues its early release cycle for {npc_name}."
            linked_release = True
        elif age <= 12:
            event_kind = "chart_movement"
            family = "chart_watch" if author_type == "chart_account" else "momentum_watch"
            description = f"{title} keeps building through the current cycle."
            linked_release = True
        else:
            event_kind = "sustained_cycle"
            family = "regional_buzz" if idx % 2 else "playlist_impact"
            description = f"{title} remains active beyond its opening weeks."
            linked_release = True

        event_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{scope_id}|event|{idx}|{release.get('id')}|{event_kind}"))
        event_key = hashlib.sha256(f"{scope_id}|{release.get('id')}|{event_kind}".encode("utf-8")).hexdigest()[:24]
        event = {
            "id": event_id,
            "artist_id": scope_id,
            "week": 1,
            "year": 1,
            "kind": event_kind,
            "title": title,
            "description": description,
            "npc_id": release.get("npc_id"),
            "npc_name": npc_name,
            "related_release_id": release.get("id") if linked_release else None,
            "event_key": event_key,
            "source_system": "world_bootstrap",
            "hype_impact": 0,
            "catalog_timeline_version": npc_catalog_timeline.CATALOG_TIMELINE_VERSION,
            "created_at": (now - timedelta(minutes=idx * 19 + variant)).isoformat(),
        }
        events.append(event)

        if author_type == "npc_artist":
            author_name, author_handle = npc_name, _safe_handle(npc_name)
            verified = True
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type, npc=npc)
            body = (
                f"{title} is out now. new chapter."
                if age <= 1 else f"still living with {title}. thank you for keeping it moving."
            )
        elif author_type == "fan":
            author_name, author_handle = fan_names[idx % len(fan_names)]
            verified = False
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = (f"{title} has been stuck in my head all week" if age <= 5 else f"why is everyone suddenly back on {title}? not complaining")
        elif author_type == "chart_account":
            author_name, author_handle = chart_names[idx % len(chart_names)]
            verified = True
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = f"Chart watch: {title} by {npc_name} holds strong with {int(release.get('weekly_streams') or 0):,} weekly streams."
        elif author_type == "critic":
            author_name, author_handle = critic_names[idx % len(critic_names)]
            verified = True
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = (f"First impressions: {title} gives {npc_name} a focused opening statement." if age <= 5 else f"{title} is settling into the cycle better than the launch-week noise suggested.")
        elif author_type == "fanbase":
            author_name = f"{npc_name.split()[0]} Updates"
            author_handle = _safe_handle(author_name)
            verified = False
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = f"{title} update: the momentum is still there. keep listening."
        elif author_type == "pop_culture":
            author_name, author_handle = media_names[idx % len(media_names)]
            verified = True
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = (f"{npc_name}'s current cycle is becoming a real talking point." if linked_release else f"{npc_name}'s catalog is having one of those weeks again.")
        else:
            author_name, author_handle = insider_names[idx % len(insider_names)]
            verified = True
            avatar = space_identity.apply_avatar_policy(account_type=account_type, author_type=author_type)
            body = f"The industry is watching how {npc_name} extends the {title} cycle beyond the first push."

        tier_scale, tier_importance = _social_scale(
            str(npc.get("base_tier") or npc.get("career_tier") or "mid")
        )
        scale = (
            "global" if author_type == "chart_account" and tier_scale in {"global", "national"}
            else "national" if author_type in {"pop_culture", "insider"} and tier_scale == "global"
            else "emerging" if author_type in {"critic", "npc_artist"}
            else "niche" if author_type in {"fanbase", "fan"}
            else "local"
        )
        importance = 3
        fp = hashlib.sha256(f"{scope_id}|{event_id}|{author_type}|{family}".encode("utf-8")).hexdigest()[:24]
        metrics_rng = __import__("random").Random(int(fp[:12], 16))
        audience_hint = max(1_000, int(npc.get("fanbase") or npc.get("monthly_listeners") or 1_000))
        account_base = {
            "npc_artist": 380, "fan": 18, "chart_account": 260, "critic": 150,
            "fanbase": 80, "pop_culture": 300, "insider": 180,
        }[author_type]
        likes = int(account_base * (1.2 + tier_importance * 0.24) * metrics_rng.uniform(0.62, 1.74) + min(900, audience_hint ** 0.35))
        reposts = max(1, int(likes * metrics_rng.uniform(0.05, 0.21)))
        comments = max(1, int(likes * metrics_rng.uniform(0.035, 0.17)))
        views = max(likes * 8, int(likes * metrics_rng.uniform(17, 51)))
        attached_card = None
        if linked_release and author_type in {"npc_artist", "chart_account", "critic", "fanbase"}:
            attached_card = {
                "kind": "release",
                "release_id": release.get("id"),
                "title": title,
                "artist_name": npc_name,
                "artist": npc_name,
                "release_type": rtype,
                "type": rtype,
                "cover_color": release.get("cover_color"),
                "cover_asset_id": release.get("cover_asset_id"),
                "cover_image_url": release.get("cover_image_url") or release.get("cover_asset_url"),
            }
        post = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{scope_id}|post|{idx}|{event_id}")),
            "artist_id": scope_id,
            "author_type": author_type,
            "account_type": account_type,
            "author_id": release.get("npc_id") if author_type == "npc_artist" else f"sim_{account_type}_{author_handle.lstrip('@')}",
            "author_name": author_name,
            "author_handle": author_handle,
            "author_avatar": avatar,
            "author_verified": verified,
            "body": body[:280],
            "created_week": 1,
            "source": "world_bootstrap",
            "source_event_id": event_id,
            "related_song_id": None,
            "related_release_id": release.get("id") if linked_release else None,
            "related_npc_id": release.get("npc_id"),
            "target_artist_id": release.get("npc_id"),
            "target_artist_name": npc_name,
            "media": None,
            "attached_music_card": attached_card,
            "likes": likes,
            "reposts": reposts,
            "comments": comments,
            "views": views,
            "tags": [],
            "hashtags": ["#Music", "#" + re.sub(r"[^A-Za-z0-9]", "", npc_name)[:24]],
            "importance_score": importance,
            "sentiment": "mixed" if author_type in {"critic", "insider"} and idx % 3 == 0 else "positive",
            "visibility": "public",
            "reply_to_post_id": None,
            "quote_of_post_id": None,
            "reaction_family": family,
            "reaction_scale": scale,
            "event_fingerprint": fp,
            "source_system": "world_bootstrap",
            "source_signals": {
                "release_id": release.get("id") if linked_release else None,
                "release_age_weeks": age,
                "weekly_streams": int(release.get("weekly_streams") or 0),
                "base_tier": npc.get("base_tier") or npc.get("career_tier"),
                "career_tier": npc.get("base_tier") or npc.get("career_tier"),
                "catalog_strength": (npc.get("career_history") or {}).get("catalog_strength"),
            },
            "space_agent_version": space_agent.SPACE_AGENT_VERSION,
            "space_identity_version": space_identity.SPACE_IDENTITY_VERSION,
            "space_agent_decision": {
                "allowed": True,
                "decision": "seed_coherent_opening_conversation",
                "reaction_scale": scale,
                "source_system": "world_bootstrap",
            },
            "space_agent_warnings": [],
            "metadata": {
                "account_type": account_type,
                "reaction_family": family,
                "reaction_scale": scale,
                "event_fingerprint": fp,
                "space_identity_version": space_identity.SPACE_IDENTITY_VERSION,
            },
            "created_at": (now - timedelta(minutes=idx * 19 + variant)).isoformat(),
        }
        posts.append(post)

        trend_key = re.sub(r"[^a-z0-9]", "", npc_name.lower())
        if author_type in {"chart_account", "pop_culture", "npc_artist"} and trend_key and trend_key not in seen_trend_names and len(trends) < 10:
            seen_trend_names.add(trend_key)
            trends.append({
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{scope_id}|trend|{trend_key}")),
                "artist_id": scope_id,
                "hashtag": "#" + re.sub(r"[^A-Za-z0-9]", "", npc_name)[:28],
                "category": "music",
                "post_count": max(350, int(views / 18)),
                "intensity": max(2, min(5, tier_importance)),
                "related_event_ids": [event_id],
                "related_artist_id": release.get("npc_id"),
                "related_song_id": None,
                "created_week": 1,
                "expires_week": 4,
                "metadata": {"source_system": "world_bootstrap"},
                "created_at": post["created_at"],
            })

    return {"event_logs": events, "space_posts": posts, "space_trends": trends}


async def _insert_template_bundle(
    db: Any,
    *,
    generation_id: str,
    variant: int,
    scope_id: str,
    npcs: Sequence[Mapping[str, Any]],
    releases: Sequence[Mapping[str, Any]],
    plans: Sequence[Mapping[str, Any]],
    social: Mapping[str, Sequence[Mapping[str, Any]]],
) -> None:
    payloads = {
        "world_template_npc_artists": _with_template_meta(npcs, generation_id=generation_id, variant=variant, scope_id=scope_id),
        "world_template_npc_releases": _with_template_meta(releases, generation_id=generation_id, variant=variant, scope_id=scope_id),
        "world_template_npc_annual_plans": _with_template_meta(plans, generation_id=generation_id, variant=variant, scope_id=scope_id),
        "world_template_event_logs": _with_template_meta(social.get("event_logs") or [], generation_id=generation_id, variant=variant, scope_id=scope_id),
        "world_template_space_posts": _with_template_meta(social.get("space_posts") or [], generation_id=generation_id, variant=variant, scope_id=scope_id),
        "world_template_space_trends": _with_template_meta(social.get("space_trends") or [], generation_id=generation_id, variant=variant, scope_id=scope_id),
    }
    tasks = []
    for name, rows in payloads.items():
        if rows:
            tasks.append(db[name].insert_many(rows, ordered=False))
    if tasks:
        await asyncio.gather(*tasks)


async def _validate_generation(db: Any, generation_id: str) -> Dict[str, Any]:
    variants: Dict[str, Any] = {}
    for variant in range(1, TEMPLATE_VARIANTS + 1):
        query = {"generation_id": generation_id, "variant": variant}
        npc_docs, release_docs, plan_docs, post_docs, event_count = await asyncio.gather(
            db.world_template_npc_artists.find(query, {"_id": 0}).to_list(500),
            db.world_template_npc_releases.find(query, {"_id": 0}).to_list(1500),
            db.world_template_npc_annual_plans.find(query, {"_id": 0}).to_list(500),
            db.world_template_space_posts.find(query, {"_id": 0}).to_list(200),
            db.world_template_event_logs.count_documents(query),
        )
        npcs, releases, plans, posts, events = (
            len(npc_docs), len(release_docs), len(plan_docs), len(post_docs), int(event_count)
        )
        if npcs < MIN_TEMPLATE_NPCS:
            raise RuntimeError(f"Template variant {variant} has only {npcs} NPCs")
        if releases < MIN_TEMPLATE_RELEASES:
            raise RuntimeError(f"Template variant {variant} has only {releases} NPC releases")
        if plans < npcs:
            raise RuntimeError(f"Template variant {variant} has {plans} annual plans for {npcs} NPCs")
        if posts < MIN_TEMPLATE_SPACE_POSTS or events < posts:
            raise RuntimeError(f"Template variant {variant} social world incomplete: posts={posts} events={events}")

        timeline_audit = npc_catalog_timeline.audit_opening_timeline(npc_docs, release_docs)
        if timeline_audit["career_history_ready"] < npcs:
            raise RuntimeError(f"Template variant {variant} missing aggregate NPC career histories")
        if not timeline_audit["content_budget_preserved"]:
            raise RuntimeError(f"Template variant {variant} materialized historical catalog content")
        if timeline_audit["current_major_project_violations"]:
            raise RuntimeError(
                f"Template variant {variant} has simultaneous major projects: "
                f"{timeline_audit['current_major_project_violations']}"
            )
        if timeline_audit["album_cap_violations"]:
            raise RuntimeError(
                f"Template variant {variant} exceeds NPC album cap: "
                f"{timeline_audit['album_cap_violations']}"
            )
        if timeline_audit["distinct_release_weeks"] < 8:
            raise RuntimeError(f"Template variant {variant} opening releases are not chronologically distributed")

        plan_album_violations = []
        for plan in plan_docs:
            album_count = sum(
                1 for kinds in (plan.get("weeks") or {}).values()
                for kind in list(kinds or []) if str(kind).lower() == "album"
            )
            if album_count > npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR:
                plan_album_violations.append({"npc_id": plan.get("npc_id"), "albums": album_count})
        if plan_album_violations:
            raise RuntimeError(f"Template variant {variant} annual plans exceed album cap: {plan_album_violations[:5]}")

        avatar_violations = [p for p in post_docs if not space_identity.is_policy_compliant(p)]
        if avatar_violations:
            raise RuntimeError(f"Template variant {variant} has {len(avatar_violations)} Space avatar ownership violations")
        ordered_posts = sorted(post_docs, key=lambda p: str(p.get("created_at") or ""), reverse=True)
        max_artist_streak = 0
        max_type_streak = 0
        last_artist = last_type = None
        artist_streak = type_streak = 0
        for post in ordered_posts:
            target = post.get("target_artist_id")
            author_type = post.get("author_type")
            artist_streak = artist_streak + 1 if target == last_artist else 1
            type_streak = type_streak + 1 if author_type == last_type else 1
            max_artist_streak = max(max_artist_streak, artist_streak)
            max_type_streak = max(max_type_streak, type_streak)
            last_artist, last_type = target, author_type
        announcement_share = (
            sum(1 for p in post_docs if p.get("reaction_family") in {"announcement", "first_listen"}) / max(1, posts)
        )
        if max_artist_streak > 2 or max_type_streak > 3 or announcement_share > 0.65:
            raise RuntimeError(
                f"Template variant {variant} Space feed not interleaved: "
                f"artist_streak={max_artist_streak} type_streak={max_type_streak} "
                f"announcement_share={announcement_share:.2f}"
            )

        variants[str(variant)] = {
            "npc_artists": int(npcs),
            "npc_releases": int(releases),
            "npc_annual_plans": int(plans),
            "space_posts": int(posts),
            "event_logs": int(events),
            "catalog_timeline": timeline_audit,
            "space_identity": {
                "version": space_identity.SPACE_IDENTITY_VERSION,
                "avatar_violations": len(avatar_violations),
                "max_target_artist_streak": max_artist_streak,
                "max_author_type_streak": max_type_streak,
                "announcement_share": round(announcement_share, 4),
            },
        }
    return {"variants": variants, "variant_count": TEMPLATE_VARIANTS}


async def _delete_generation(db: Any, generation_id: str) -> None:
    await asyncio.gather(*[
        db[name].delete_many({"generation_id": generation_id}) for name in _TEMPLATE_COLLECTIONS
    ])


async def _build_bootstrap(db: Any, generation_id: str) -> None:
    async with _BOOTSTRAP_LOCK:
        completed: List[str] = []
        temp_scopes: List[str] = []
        counts: Dict[str, Any] = {"variants": {}}
        try:
            await ensure_bootstrap_indexes(db)
            completed.append("indexes")
            await _set_progress(
                db,
                generation_id=generation_id,
                progress=8,
                current_step="variant_1",
                completed_steps=completed,
            )

            # Construct the expensive canonical world once. Template variants
            # are immutable copies of this complete source bundle; gameplay
            # isolation is still guaranteed later because every save clone
            # receives fresh mutable release, track, event and post ids.
            #
            # Building three independent copies through seed_world previously
            # tripled first-launch time without creating meaningful gameplay
            # diversity. Keeping several variants remains useful for future
            # bootstrap evolution while avoiding that cost today.
            source_scope_id = f"__world_bootstrap__{generation_id}__source"
            temp_scopes.append(source_scope_id)
            await _cleanup_temp_scope(db, source_scope_id)

            # seed_world remains the single source of truth for current NPC,
            # release, title, cover and tracklist construction.
            await world_engine.seed_world(db, source_scope_id, "")
            await world_engine_sim.ensure_npc_behaviors(db, source_scope_id)
            await world_engine_sim.ensure_annual_plans(db, source_scope_id, 1)

            npcs, releases, plans = await asyncio.gather(
                db.npc_artists.find({"artist_id": source_scope_id}, {"_id": 0}).to_list(500),
                db.npc_releases.find({"artist_id": source_scope_id}, {"_id": 0}).to_list(1500),
                db.npc_annual_plans.find({"artist_id": source_scope_id}, {"_id": 0}).to_list(500),
            )

            for variant in range(1, TEMPLATE_VARIANTS + 1):
                step_id = f"variant_{variant}"
                variant_scope_id = f"{source_scope_id}|variant:{variant}"
                social = _initial_social_template(
                    scope_id=variant_scope_id,
                    variant=variant,
                    npcs=npcs,
                    releases=releases,
                )
                await _insert_template_bundle(
                    db,
                    generation_id=generation_id,
                    variant=variant,
                    scope_id=variant_scope_id,
                    npcs=npcs,
                    releases=releases,
                    plans=plans,
                    social=social,
                )
                counts["variants"][str(variant)] = {
                    "npc_artists": len(npcs),
                    "npc_releases": len(releases),
                    "npc_annual_plans": len(plans),
                    "space_posts": len(social["space_posts"]),
                    "event_logs": len(social["event_logs"]),
                }
                completed.append(step_id)
                next_progress = {1: 42, 2: 60, 3: 78}[variant]
                next_step = "social" if variant == TEMPLATE_VARIANTS else f"variant_{variant + 1}"
                await _set_progress(
                    db,
                    generation_id=generation_id,
                    progress=next_progress,
                    current_step=next_step,
                    completed_steps=completed,
                    counts=counts,
                )

            await _cleanup_temp_scope(db, source_scope_id)

            completed.append("social")
            await _set_progress(
                db,
                generation_id=generation_id,
                progress=88,
                current_step="validation",
                completed_steps=completed,
                counts=counts,
            )
            validated = await _validate_generation(db, generation_id)
            counts.update(validated)
            completed.append("validation")
            await _set_progress(
                db,
                generation_id=generation_id,
                progress=97,
                current_step="finalize",
                completed_steps=completed,
                counts=counts,
            )

            # Only now does the new generation become visible to save creation.
            old_meta = await db.world_bootstrap_meta.find_one(
                {"id": WORLD_BOOTSTRAP_META_ID}, {"_id": 0, "active_generation_id": 1}
            ) or {}
            old_generation = old_meta.get("active_generation_id")
            completed.append("finalize")
            await _set_meta(
                db,
                status="ready",
                version=WORLD_BOOTSTRAP_VERSION,
                model=WORLD_BOOTSTRAP_MODEL,
                active_generation_id=generation_id,
                generation_id=generation_id,
                progress=100,
                current_step=None,
                current_step_label="Tudo pronto",
                completed_steps=completed,
                template_variants=TEMPLATE_VARIANTS,
                counts=counts,
                completed_at=_now_iso(),
                error=None,
            )
            if old_generation and old_generation != generation_id:
                await _delete_generation(db, str(old_generation))
            # Remove abandoned partial generations from older interrupted runs.
            for name in _TEMPLATE_COLLECTIONS:
                await db[name].delete_many({"generation_id": {"$ne": generation_id}})
        except Exception as exc:
            logger.exception("World bootstrap failed")
            await _set_meta(
                db,
                status="failed",
                version=WORLD_BOOTSTRAP_VERSION,
                generation_id=generation_id,
                progress=0,
                current_step=None,
                current_step_label="Falha ao preparar o universo",
                completed_steps=completed,
                error=str(exc)[:800],
            )
            await _delete_generation(db, generation_id)
        finally:
            for scope_id in temp_scopes:
                try:
                    await _cleanup_temp_scope(db, scope_id)
                except Exception:
                    pass


def _strip_template_fields(row: Dict[str, Any]) -> Dict[str, Any]:
    for key in ("_id", "bootstrap_version", "generation_id", "variant", "template_scope_id"):
        row.pop(key, None)
    return row


def _remap_nested(value: Any, release_id_map: Mapping[str, str], event_id_map: Mapping[str, str]) -> Any:
    if isinstance(value, list):
        return [_remap_nested(v, release_id_map, event_id_map) for v in value]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if isinstance(item, str) and key in {"release_id", "related_release_id", "npc_release_id"}:
                out[key] = release_id_map.get(item, item)
            elif isinstance(item, str) and key in {"event_id", "source_event_id", "related_event_id"}:
                out[key] = event_id_map.get(item, item)
            else:
                out[key] = _remap_nested(item, release_id_map, event_id_map)
        return out
    return value


def clone_template_bundle(
    *,
    artist_id: str,
    player_stage_name: str,
    npcs: Sequence[Mapping[str, Any]],
    releases: Sequence[Mapping[str, Any]],
    plans: Sequence[Mapping[str, Any]],
    event_logs: Sequence[Mapping[str, Any]],
    space_posts: Sequence[Mapping[str, Any]],
    space_trends: Sequence[Mapping[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    """Pure clone/remap helper used by runtime and regression tests."""
    conflict = roster_loader.find_player_identity_conflict(player_stage_name)
    conflict_slug = str(conflict.get("slug")) if conflict else None
    now = _now_iso()

    cloned_npcs: List[Dict[str, Any]] = []
    allowed_npc_ids: set[str] = set()
    for raw in npcs:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if conflict_slug and str(row.get("slug")) == conflict_slug:
            continue
        row["artist_id"] = artist_id
        row["relationship_with_player"] = "stranger"
        row["instantiated_at"] = now
        cloned_npcs.append(row)
        if row.get("id"):
            allowed_npc_ids.add(str(row["id"]))

    release_id_map: Dict[str, str] = {}
    cloned_releases: List[Dict[str, Any]] = []
    for raw in releases:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if str(row.get("npc_id")) not in allowed_npc_ids:
            continue
        old_id = str(row.get("id") or uuid.uuid4())
        new_id = str(uuid.uuid4())
        release_id_map[old_id] = new_id
        row["id"] = new_id
        row["artist_id"] = artist_id
        row["instantiated_at"] = now
        tracks = []
        for raw_track in list(row.get("tracks") or []):
            track = copy.deepcopy(dict(raw_track))
            if track.get("song_id"):
                track["song_id"] = str(uuid.uuid4())
            if track.get("id"):
                track["id"] = str(uuid.uuid4())
            if "release_id" in track:
                track["release_id"] = new_id
            tracks.append(track)
        row["tracks"] = tracks
        cloned_releases.append(row)

    cloned_plans: List[Dict[str, Any]] = []
    for raw in plans:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if str(row.get("npc_id")) not in allowed_npc_ids:
            continue
        row["id"] = str(uuid.uuid4())
        row["artist_id"] = artist_id
        row["instantiated_at"] = now
        cloned_plans.append(row)

    event_id_map: Dict[str, str] = {}
    cloned_events: List[Dict[str, Any]] = []
    for raw in event_logs:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if row.get("npc_id") and str(row.get("npc_id")) not in allowed_npc_ids:
            continue
        old_id = str(row.get("id") or uuid.uuid4())
        new_id = str(uuid.uuid4())
        event_id_map[old_id] = new_id
        row["id"] = new_id
        row["artist_id"] = artist_id
        if row.get("related_release_id"):
            row["related_release_id"] = release_id_map.get(str(row["related_release_id"]), row["related_release_id"])
        row["event_key"] = hashlib.sha256(f"{artist_id}|{new_id}|bootstrap".encode("utf-8")).hexdigest()[:24]
        row["instantiated_at"] = now
        cloned_events.append(row)

    cloned_posts: List[Dict[str, Any]] = []
    for raw in space_posts:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if row.get("related_npc_id") and str(row.get("related_npc_id")) not in allowed_npc_ids:
            continue
        row["id"] = str(uuid.uuid4())
        row["artist_id"] = artist_id
        if row.get("source_event_id"):
            row["source_event_id"] = event_id_map.get(str(row["source_event_id"]), row["source_event_id"])
        if row.get("related_release_id"):
            row["related_release_id"] = release_id_map.get(str(row["related_release_id"]), row["related_release_id"])
        row = _remap_nested(row, release_id_map, event_id_map)
        row["event_fingerprint"] = hashlib.sha256(
            f"{artist_id}|{row.get('source_event_id')}|{row.get('author_type')}".encode("utf-8")
        ).hexdigest()[:24]
        if isinstance(row.get("metadata"), dict):
            row["metadata"]["event_fingerprint"] = row["event_fingerprint"]
        row["instantiated_at"] = now
        cloned_posts.append(row)

    cloned_trends: List[Dict[str, Any]] = []
    for raw in space_trends:
        row = _strip_template_fields(copy.deepcopy(dict(raw)))
        if row.get("related_artist_id") and str(row.get("related_artist_id")) not in allowed_npc_ids:
            continue
        row["id"] = str(uuid.uuid4())
        row["artist_id"] = artist_id
        row["related_event_ids"] = [
            event_id_map.get(str(eid), str(eid)) for eid in list(row.get("related_event_ids") or [])
        ]
        row["instantiated_at"] = now
        cloned_trends.append(row)

    return {
        "npc_artists": cloned_npcs,
        "npc_releases": cloned_releases,
        "npc_annual_plans": cloned_plans,
        "event_logs": cloned_events,
        "space_posts": cloned_posts,
        "space_trends": cloned_trends,
    }


async def instantiate_world_for_save(
    db: Any,
    *,
    artist_id: str,
    player_stage_name: str,
    variant: int = 1,
) -> Dict[str, Any]:
    status = await get_bootstrap_status(db)
    if not status["ready"]:
        raise RuntimeError("World bootstrap is not ready")
    generation_id = str(status.get("active_generation_id") or "")
    if not generation_id:
        raise RuntimeError("World bootstrap has no active generation")
    variant = max(1, min(TEMPLATE_VARIANTS, int(variant or 1)))
    query = {"generation_id": generation_id, "variant": variant}
    npcs, releases, plans, events, posts, trends = await asyncio.gather(
        db.world_template_npc_artists.find(query, {"_id": 0}).to_list(500),
        db.world_template_npc_releases.find(query, {"_id": 0}).to_list(1500),
        db.world_template_npc_annual_plans.find(query, {"_id": 0}).to_list(500),
        db.world_template_event_logs.find(query, {"_id": 0}).to_list(200),
        db.world_template_space_posts.find(query, {"_id": 0}).to_list(200),
        db.world_template_space_trends.find(query, {"_id": 0}).to_list(100),
    )
    bundle = clone_template_bundle(
        artist_id=artist_id,
        player_stage_name=player_stage_name,
        npcs=npcs,
        releases=releases,
        plans=plans,
        event_logs=events,
        space_posts=posts,
        space_trends=trends,
    )
    if len(bundle["npc_artists"]) < MIN_TEMPLATE_NPCS - 1:
        raise RuntimeError("Prepared world clone is missing NPC artists")
    if len(bundle["npc_releases"]) < MIN_TEMPLATE_RELEASES - 4:
        raise RuntimeError("Prepared world clone is missing NPC releases")

    insert_tasks = []
    collection_map = {
        "npc_artists": db.npc_artists,
        "npc_releases": db.npc_releases,
        "npc_annual_plans": db.npc_annual_plans,
        "event_logs": db.event_logs,
        "space_posts": db.space_posts,
        "space_trends": db.space_trends,
    }
    for key, collection in collection_map.items():
        rows = bundle[key]
        if rows:
            insert_tasks.append(collection.insert_many(rows, ordered=False))
    if insert_tasks:
        await asyncio.gather(*insert_tasks)

    # Materialize the opening Billbowl issue/charts before the save is marked
    # ready. This keeps the first visit complete without waiting for week 2.
    billbowl_summary = await billbowl_v1.generate_weekly_snapshot(db, artist_id, 1)

    counts = {key: len(rows) for key, rows in bundle.items()}
    counts["billbowl_chart_rows"] = int(sum(
        await asyncio.gather(
            db.billbowl_chart_entries.count_documents({"artist_id": artist_id, "chart_id": "hot100", "week": 1}),
            db.billbowl_chart_entries.count_documents({"artist_id": artist_id, "chart_id": "billbowl200", "week": 1}),
            db.billbowl_chart_entries.count_documents({"artist_id": artist_id, "chart_id": "artist100", "week": 1}),
            db.billbowl_chart_entries.count_documents({"artist_id": artist_id, "chart_id": "rising_watch", "week": 1}),
        )
    ))
    counts["billbowl_articles"] = int(await db.billbowl_articles.count_documents({"artist_id": artist_id, "week": 1}))
    await db.artists.update_one(
        {"id": artist_id},
        {"$set": {
            "world_status": "ready",
            "world_bootstrap_version": WORLD_BOOTSTRAP_VERSION,
            "world_bootstrap_generation_id": generation_id,
            "world_template_variant": variant,
            "world_readiness_version": world_engine.WORLD_READINESS_VERSION,
            "world_readiness_checked_at": _now_iso(),
            "world_ready_at": _now_iso(),
            "world_template_counts": counts,
        }},
    )
    return {
        "status": "ready",
        "bootstrap_version": WORLD_BOOTSTRAP_VERSION,
        "generation_id": generation_id,
        "variant": variant,
        "counts": counts,
        "billbowl": billbowl_summary,
    }


async def cleanup_save_world(db: Any, artist_id: str) -> None:
    """Retry-safe rollback for an interrupted/failed save instantiation.

    D5.2A uses the same canonical registry as player reset and automated-test
    cleanup, preventing bootstrap failures from leaving newer collections
    orphaned when the save creation flow evolves.
    """
    await save_scope_registry.delete_save_scoped_data(db, [artist_id])

