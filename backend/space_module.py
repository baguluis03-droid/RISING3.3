"""Rising Star — Space Social Network V1.

Public social network for the game. Lives at /api/space/...

Collections (all carry artist_id for per-save isolation):
  - space_posts          : every post (player_manual, event_generated, npc_generated, fan_reaction, system)
  - space_notifications  : public notifications for the player
  - space_trends         : hashtag trends with expiry
  - space_follows        : artist follow graph (player follows profile_id)
  - space_post_interactions : track player likes/reposts/replies (idempotency)

Author archetypes kept for compatibility:
  player, npc_artist, fan, fanbase, chart_account, critic, insider, pop_culture, system

Normalized account_type added in Sprint 0.9A:
  artist_official, artist_fanpage, media, critic, chart_account, generic_fan, player_fanbase
"""
from __future__ import annotations

import hashlib
import random
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from world_engine import enrich_legacy_npc
import cover_resolver
import economy_catalog
import economy_service
import streamify_world_v1
import space_social_logic
import space_identity
import core_reality_engine
from system_agents import npc_agent, space_agent


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_handle(name: str) -> str:
    return "".join(ch for ch in (name or "user").lower() if ch.isalnum() or ch == "_") or "user"


def _stable_int(value: Any, modulo: int = 1000) -> int:
    """Stable small integer helper for UI-only deterministic counts.

    Never use Python's built-in hash() here: it changes between processes.
    """
    digest = hashlib.sha256(str(value or "space").encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % max(1, int(modulo))


def _npc_avatar_source(npc: Dict[str, Any]) -> Optional[str]:
    """Best available NPC image for Space profile/avatar surfaces."""
    return (
        npc.get("avatar_url")
        or npc.get("avatar_external_url")
        or npc.get("avatar_asset")
        or npc.get("bio_image_external_url")
    )


def _apply_space_avatar_policy_to_posts(posts: List[Dict[str, Any]]) -> None:
    """Normalize legacy/feed rows to the 2.4C avatar ownership rule."""
    for post in posts or []:
        account_type = str(post.get("account_type") or post.get("author_type") or "").lower()
        author_type = str(post.get("author_type") or "").lower()
        if account_type in {"artist_official", "player"} or author_type in {"npc_artist", "player"}:
            continue
        post["author_avatar"] = space_identity.apply_avatar_policy(
            account_type=account_type, author_type=author_type
        )
        post["space_identity_version"] = space_identity.SPACE_IDENTITY_VERSION


def _npc_banner_source(npc: Dict[str, Any]) -> Optional[str]:
    """Best available NPC image for Space banners. Falls back to artist image."""
    return (
        npc.get("banner_url")
        or npc.get("banner_external_url")
        or npc.get("banner_asset")
        or npc.get("bio_image_external_url")
        or _npc_avatar_source(npc)
    )


# ---------------------------------------------------------------------------
# SIMULATED ACCOUNT POOLS
# ---------------------------------------------------------------------------
FAN_USERNAMES = [
    "sparkz", "moonlitvibe", "honeybee", "luvr_88", "neonkid", "wildflower",
    "starboy_22", "popfanatic", "lostinsound", "midnightcrew", "echofan",
    "vibez", "stargirl", "auroraluv", "indiegem", "tropi_kid", "bassdrop",
    "queenof808s", "sadgirlhour", "popreflex", "futurewave", "afterglow",
    "raindancer", "synthkid", "rhythmsoul", "platinumprince", "rosegold",
    "vaporbabe", "obsessedrn", "stannation",
]

FANBASE_TEMPLATES = [
    ("{name} Stans", "stans"),
    ("{name} Updates", "updates"),
    ("Team {name}", "team"),
    ("{name} Hourly", "hourly"),
    ("{name} Charts", "charts"),
]

CHART_ACCOUNTS = [
    ("Chart Watch", "chartwatch"),
    ("Pop Charts", "popcharts"),
    ("Music Insight", "musicinsight"),
    ("Streaming Daily", "streamingdaily"),
]

CRITIC_ACCOUNTS = [
    ("Pitch Notes", "pitchnotes"),
    ("The Reviewer", "thereviewer"),
    ("Sound Critic", "soundcritic"),
    ("Music Standard", "musicstandard"),
]

INSIDER_ACCOUNTS = [
    ("Industry Insider", "industryinsider"),
    ("Backstage Pass", "backstagepass"),
    ("The Boardroom", "theboardroom"),
]

POPCULTURE_ACCOUNTS = [
    ("Pop Daily", "popdaily"),
    ("Stan Tea", "stantea"),
    ("Culture Pulse", "culturepulse"),
]

SYSTEM_ACCOUNTS = [
    ("Space Charts", "spacecharts"),
    ("Space Trends", "spacetrends"),
]

# Tiny per-process read cache. Space Explore is one of the heaviest social
# payloads because it combines trends, posts, NPC ranking and account activity.
# Cache is short-lived and explicitly invalidated after writes/week reactions.
_SPACE_EXPLORE_CACHE: Dict[Tuple[str, int], Tuple[float, Dict[str, Any]]] = {}
_SPACE_EXPLORE_CACHE_TTL_SECONDS = 20.0


def _invalidate_space_cache(artist_id: str) -> None:
    stale = [key for key in _SPACE_EXPLORE_CACHE if key[0] == artist_id]
    for key in stale:
        _SPACE_EXPLORE_CACHE.pop(key, None)


# ---------------------------------------------------------------------------
# TONE / TEMPLATE BANKS
# ---------------------------------------------------------------------------
PLAYER_HIT_TEMPLATES = {
    "fan": [
        "wait this is actually addictive 🔥",
        "{title} on repeat all week",
        "no skips honestly",
        "the bridge in {title} >>>",
        "this is THAT girl/guy energy",
    ],
    "fanbase": [
        "EVERYBODY STREAM. WE MOVE.",
        "{name} is doing numbers and i'm not surprised",
        "the era we've been waiting for is HERE",
        "stream {title} until your fingers bleed 💚",
    ],
    "chart_account": [
        "{name} is gaining fast after the latest release.",
        "{title} debuts strong on first-week streams.",
        "Numbers don't lie — {name} is moving up the chart.",
    ],
    "critic": [
        "the rollout is messy but the song has undeniable replay value.",
        "{title} is the most coherent {name} has sounded in years.",
        "production tight, lyrics sharp. it works.",
    ],
    "insider": [
        "industry sources are watching {name} closely after this drop.",
        "boardrooms are paying attention. quietly.",
        "the rollout strategy on {title} is being studied already.",
    ],
    "pop_culture": [
        "not {name} casually dropping a hit and going viral.",
        "the comments under {title} are unhinged i love it.",
    ],
}

PLAYER_FLOP_TEMPLATES = {
    "fan": [
        "i'm gonna stream {title} until it charts. moving on.",
        "they're not ready for {title} yet.",
        "underrated era. don't @ me.",
    ],
    "fanbase": [
        "we're streaming through the rumors. {name} doesn't flop.",
        "the algorithm is buried. {title} deserves better.",
    ],
    "critic": [
        "the rollout fumbled — but the song isn't bad.",
        "promo was the problem, not the music.",
    ],
    "pop_culture": [
        "not the rollout disaster… we'll be watching.",
        "the discourse around {title} is doing the most.",
    ],
}

NPC_RELEASE_TEMPLATES = {
    "npc_artist": [
        "{title} is out now. new chapter.",
        "made {title} for everyone who waited. go listen.",
        "{title} just dropped. this era is personal.",
    ],
    "fan": [
        "{npc} did NOT miss with {title} 🔥",
        "{title} is going to be everywhere",
        "obsessed with {npc}'s new sound",
    ],
    "fanbase": [
        "{npc} EATING again. that's the era.",
        "STREAM {title}. let's get the numbers UP.",
    ],
    "chart_account": [
        "{npc} drops {title} — projections looking strong.",
        "Early signals for {npc}'s new single point to a top-10 entry.",
    ],
    "critic": [
        "{npc}'s {title} is solid but plays it safe.",
        "another competent release from {npc}. nothing more.",
    ],
}

VIRAL_TEMPLATES = {
    "fan": [
        "EVERY FYP IS THIS SONG WHAT IS HAPPENING",
        "i can't escape {title} and i don't want to",
    ],
    "fanbase": [
        "{name} has the algorithm in a CHOKEHOLD right now",
        "viral hour. log on. stream.",
    ],
    "pop_culture": [
        "okay {title} is officially the song of the week",
        "everyone is doing the {title} thing now",
    ],
}


PLAYER_RELEASE_TEMPLATES = {
    "fan": [
        "{name} finally dropped {title} and i'm seated",
        "new {name} release just hit. first listen is already happening",
        "{title} is out now — let the era begin",
    ],
    "fanbase": [
        "THE RELEASE IS OUT. RUN IT UP.",
        "{name} released {title}. everybody move.",
    ],
    "chart_account": [
        "{name} releases {title}; first-week signals will be watched closely.",
        "New release from {name}: {title}. Tracking starts now.",
    ],
    "pop_culture": [
        "new {name} era just entered the chat.",
        "{name} dropping {title} has the timeline awake.",
    ],
}

CHART_MILESTONE_TEMPLATES = {
    "fan": [
        "{title} on the charts already?? okay {name}",
        "the chart movement for {title} is actually exciting",
    ],
    "fanbase": [
        "CHART WATCH: {title} is moving. keep streaming.",
        "{name} on the board. we keep going.",
    ],
    "chart_account": [
        "{name} reaches a new Billbowl marker with {title}.",
        "Chart update: {title} is gaining visible traction for {name}.",
        "Billbowl movement for {name}: {title} is one to watch.",
    ],
    "pop_culture": [
        "the Billbowl numbers are making the stans loud today.",
    ],
}

BILLBOWL_COVER_TEMPLATES = {
    "fan": [
        "Billbowl cover already?? {name} era is getting serious",
        "that Billbowl cover for {name} looks expensive",
    ],
    "fanbase": [
        "BILLBOWL COVER. THIS IS NOT A DRILL.",
        "{name} on Billbowl. frame it.",
    ],
    "critic": [
        "A Billbowl cover this early is a positioning statement.",
        "The cover story gives {name}'s rollout a real media center.",
    ],
    "pop_culture": [
        "Billbowl putting {name} on the cover has people talking.",
    ],
}

NPC_FLOP_TEMPLATES = {
    "npc_artist": [
        "not every week is clean. still building.",
    ],
    "fan": [
        "{npc}'s latest rollout is not landing with people",
        "the numbers around {npc} are looking rough this week",
    ],
    "critic": [
        "A rare stumble for {npc}. The release cycle needs a reset.",
        "The public seems colder on {npc} this week.",
    ],
    "pop_culture": [
        "the timeline is arguing about {npc}'s numbers again",
    ],
}

COMEBACK_TEMPLATES = {
    "npc_artist": [
        "took a minute, but i'm back where i belong.",
        "new chapter. same hunger.",
    ],
    "fan": [
        "{npc} IS BACK YOU GUYS",
        "this comeback feels different",
    ],
    "fanbase": [
        "we waited. we got rewarded. STREAM IT.",
    ],
    "insider": [
        "a comeback with actual demand? rare. {npc} pulled it off.",
    ],
    "pop_culture": [
        "{npc} comeback already causing chaos online.",
    ],
}

FEAT_CONFIRMED_TEMPLATES = {
    "npc_artist": [
        "locked in with {name}. this one feels special.",
        "{name} and i made something dangerous.",
    ],
    "fan": [
        "{name} x {npc}?? we eating GOOD this era",
        "this collab actually makes sense??",
    ],
    "fanbase": [
        "{name} on {npc}'s next track. say less.",
    ],
    "insider": [
        "industry sources are watching the {name}/{npc} collaboration closely.",
        "rumored {name} feat with {npc} just confirmed. interesting move.",
    ],
    "chart_account": [
        "{name} x {npc} — feature confirmed. chart implications loading.",
    ],
}

OVEREXPOSURE_TEMPLATES = {
    "critic": [
        "{npc} is everywhere right now. saturation is real.",
        "less is more — but {npc} clearly missed the memo.",
    ],
    "pop_culture": [
        "is anyone else exhausted by {npc} or just me",
    ],
}

LEGACY_TEMPLATES = {
    "fan": ["{npc} icon behavior. forever."],
    "insider": ["{npc} hits another legacy milestone. quietly historic."],
    "critic": ["the {npc} catalog continues to age beautifully."],
}

PRESS_COMPLETED_TEMPLATES = {
    "fan": [
        "saw the {title} interview and had to check the song out",
        "that press run for {title} is actually working",
    ],
    "critic": [
        "the media push around {title} gives this rollout a clearer story.",
        "smart press placement — {title} benefits from context, not just playlisting.",
    ],
    "pop_culture": [
        "not the press run suddenly making everyone curious 👀",
        "{title} is getting talked about outside the usual fan bubble now.",
    ],
    "insider": [
        "industry people notice when a small press move converts into streams.",
    ],
}


PLAYLIST_REACTION_TEMPLATES = {
    "fan": [
        "{title} just landed on a real playlist — this is how momentum starts",
        "seeing {title} get playlist love feels deserved",
        "the playlist placement for {title} might bring new ears in",
    ],
    "fanbase": [
        "PLAYLIST ADDED. keep {title} moving.",
        "{name} made the playlist — now turn discovery into staying power.",
    ],
    "chart_account": [
        "Streamify watch: {title} earns a new editorial placement.",
        "Playlist impact is now part of {title}'s weekly trajectory.",
    ],
    "critic": [
        "A playlist slot gives {title} reach; retention will decide what happens next.",
        "Editorial discovery is useful, but the song still has to convert listeners.",
    ],
    "pop_culture": [
        "{title} popping up in more playlists now — people are noticing.",
    ],
}

MARKET_REACTION_TEMPLATES = {
    "fan": [
        "{name} is starting to get real love in a new market",
        "the regional growth around {title} is getting hard to ignore",
    ],
    "chart_account": [
        "Market watch: {name} is gaining measurable traction outside the home base.",
        "Regional data shows a new pocket of demand for {title}.",
    ],
    "critic": [
        "The most interesting part of this rollout is where the audience is forming.",
    ],
    "pop_culture": [
        "a new city/market discovering {name} in real time is kind of exciting",
    ],
}

LISTENER_MILESTONE_TEMPLATES = {
    "fan": [
        "watching {name}'s listener count grow week by week is wild",
        "{title} is clearly bringing new people into the room",
    ],
    "fanbase": [
        "NEW LISTENER MILESTONE. the work is showing.",
        "{name} keeps growing — no shortcuts, just momentum.",
    ],
    "chart_account": [
        "Audience update: {name} reaches a new monthly-listener milestone.",
        "The listener curve for {name} has crossed another verified threshold.",
    ],
    "critic": [
        "The audience is expanding; the next test is whether those listeners stay.",
    ],
    "pop_culture": [
        "people outside the core fan circle are finding {name} now",
    ],
}

MOMENTUM_REACTION_TEMPLATES = {
    "fan": [
        "{title} is growing instead of disappearing after release week",
        "the momentum around {name} feels real this time",
    ],
    "fanbase": [
        "MOMENTUM UP. keep the pressure on.",
    ],
    "chart_account": [
        "Momentum watch: {title} posts another meaningful week of growth.",
    ],
    "critic": [
        "Sustained growth matters more than a loud first day, and {title} is showing it.",
    ],
    "pop_culture": [
        "okay this isn't just release-day noise anymore",
    ],
}

MOMENTUM_DECLINE_TEMPLATES = {
    "fan": [
        "{title} cooled off this week but i'm still playing it",
    ],
    "chart_account": [
        "Momentum update: {title} loses some weekly ground.",
    ],
    "critic": [
        "The rollout needs a second reason for listeners to return.",
    ],
    "pop_culture": [
        "the conversation around {title} got quieter this week",
    ],
}

# Generic neutral fallbacks
NEUTRAL_TEMPLATES = [
    "this rollout is getting interesting.",
    "the numbers are moving already.",
    "fans are eating this up.",
    "the industry is definitely watching.",
    "this might be bigger than people expected.",
]


# ---------------------------------------------------------------------------
# AUTHOR PICKERS
# ---------------------------------------------------------------------------
def _pick_fan_account(rng: Optional[random.Random] = None) -> Tuple[str, str]:
    picker = rng or random
    u = picker.choice(FAN_USERNAMES)
    return u, u  # name == handle for fans

def _pick_fanbase_for(name: str, rng: Optional[random.Random] = None) -> Tuple[str, str]:
    picker = rng or random
    tpl, suffix = picker.choice(FANBASE_TEMPLATES)
    short_name = (name or "Artist").split()[0]
    handle = _safe_handle(short_name) + suffix
    return tpl.format(name=short_name), handle

def _pick_account(pool: List[Tuple[str, str]], rng: Optional[random.Random] = None) -> Tuple[str, str]:
    picker = rng or random
    return picker.choice(pool)


# ---------------------------------------------------------------------------
# METRICS — keep numbers coherent with audience size & importance
# ---------------------------------------------------------------------------
def _post_metrics(*, author_type: str, importance: int, artist_size_hint: int = 1000, rng: Optional[random.Random] = None) -> Dict[str, int]:
    """importance 1..5; artist_size_hint = fans/listeners hint."""
    base = {
        "player": 200 + artist_size_hint // 4,
        "npc_artist": 500,
        "fan": 8,
        "fanbase": 60,
        "chart_account": 220,
        "critic": 140,
        "insider": 160,
        "pop_culture": 280,
        "system": 100,
    }.get(author_type, 30)
    boost = (1 + importance * 0.6)
    picker = rng or random
    luck = picker.uniform(0.7, 1.6)
    likes = int(base * boost * luck)
    reposts = int(likes * picker.uniform(0.06, 0.22))
    comments = int(likes * picker.uniform(0.04, 0.18))
    views = int(likes * picker.uniform(18, 45))
    return {"likes": likes, "reposts": reposts, "comments": comments, "views": views}


# ---------------------------------------------------------------------------
# CORE WRITERS
# ---------------------------------------------------------------------------
async def _insert_post(db, *, artist_id: str, author_type: str, author_id: str,
                       author_name: str, author_handle: str, body: str,
                       created_week: int, source: str,
                       source_event_id: Optional[str] = None,
                       related_song_id: Optional[str] = None,
                       related_release_id: Optional[str] = None,
                       related_npc_id: Optional[str] = None,
                       attached_music_card: Optional[Dict[str, Any]] = None,
                       sentiment: str = "neutral",
                       hashtags: Optional[List[str]] = None,
                       importance_score: int = 1,
                       reply_to_post_id: Optional[str] = None,
                       quote_of_post_id: Optional[str] = None,
                       author_verified: bool = False,
                       author_avatar: Optional[str] = None,
                       image_b64: Optional[str] = None,
                       account_type: Optional[str] = None,
                       target_artist_id: Optional[str] = None,
                       target_artist_name: Optional[str] = None,
                       metrics: Optional[Dict[str, int]] = None,
                       reaction_family: Optional[str] = None,
                       reaction_scale: Optional[str] = None,
                       event_fingerprint: Optional[str] = None,
                       source_system: Optional[str] = None,
                       source_signals: Optional[Dict[str, Any]] = None,
                       space_agent_version: Optional[str] = None,
                       space_agent_decision: Optional[Dict[str, Any]] = None,
                       space_agent_warnings: Optional[List[str]] = None) -> Dict[str, Any]:
    if metrics is None:
        metrics = _post_metrics(author_type=author_type, importance=importance_score)
    media = None
    if isinstance(image_b64, str) and image_b64.strip():
        media = {"kind": "image", "b64": image_b64.strip()}
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "author_type": author_type,
        "account_type": account_type or author_type,
        "author_id": author_id,
        "author_name": author_name,
        "author_handle": author_handle,
        "author_avatar": author_avatar,
        "author_verified": author_verified,
        "body": body[:280],
        "created_week": int(created_week),
        "source": source,
        "source_event_id": source_event_id,
        "related_song_id": related_song_id,
        "related_release_id": related_release_id,
        "related_npc_id": related_npc_id,
        "target_artist_id": target_artist_id,
        "target_artist_name": target_artist_name,
        "media": media,
        "attached_music_card": attached_music_card,
        "likes": metrics["likes"],
        "reposts": metrics["reposts"],
        "comments": metrics["comments"],
        "views": metrics["views"],
        "tags": [],
        "hashtags": hashtags or [],
        "importance_score": int(importance_score),
        "sentiment": sentiment,
        "visibility": "public",
        "reply_to_post_id": reply_to_post_id,
        "quote_of_post_id": quote_of_post_id,
        "reaction_family": reaction_family,
        "reaction_scale": reaction_scale,
        "event_fingerprint": event_fingerprint,
        "source_system": source_system,
        "source_signals": source_signals or {},
        "space_agent_version": space_agent_version,
        "space_agent_decision": space_agent_decision,
        "space_agent_warnings": space_agent_warnings or [],
        "metadata": {
            "account_type": account_type or author_type,
            "reaction_family": reaction_family,
            "reaction_scale": reaction_scale,
            "event_fingerprint": event_fingerprint,
        },
        "created_at": now_utc_iso(),
    }
    await db.space_posts.insert_one(doc.copy())
    _invalidate_space_cache(artist_id)
    return doc


async def _add_notification(db, *, artist_id: str, notification_type: str, body: str,
                            created_week: int, related_post_id: Optional[str] = None,
                            related_song_id: Optional[str] = None,
                            related_npc_id: Optional[str] = None,
                            importance_score: int = 1) -> Dict[str, Any]:
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "notification_type": notification_type,
        "related_post_id": related_post_id,
        "related_song_id": related_song_id,
        "related_npc_id": related_npc_id,
        "body": body[:200],
        "created_week": int(created_week),
        "read": False,
        "importance_score": int(importance_score),
        "metadata": {},
        "created_at": now_utc_iso(),
    }
    await db.space_notifications.insert_one(doc.copy())
    return doc


async def _bump_trend(db, *, artist_id: str, hashtag: str, category: str,
                      created_week: int, intensity: int = 1,
                      related_event_id: Optional[str] = None,
                      related_artist_id: Optional[str] = None,
                      related_song_id: Optional[str] = None) -> None:
    """Upsert trend: increment post count, refresh expiry."""
    hashtag = hashtag.strip()
    if not hashtag.startswith("#"):
        hashtag = "#" + hashtag
    expires_week = created_week + 3 + intensity
    existing = await db.space_trends.find_one(
        {"artist_id": artist_id, "hashtag": hashtag, "expires_week": {"$gte": created_week}},
        {"_id": 0},
    )
    if existing:
        await db.space_trends.update_one(
            {"id": existing["id"]},
            {
                "$inc": {"post_count": max(1, intensity), "intensity": max(0, intensity - 1)},
                "$set": {"expires_week": max(existing["expires_week"], expires_week)},
                "$addToSet": {"related_event_ids": related_event_id} if related_event_id else {},
            },
        )
    else:
        doc = {
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "hashtag": hashtag,
            "category": category,
            "post_count": max(100, intensity * 800 + random.randint(50, 900)),
            "intensity": int(intensity),
            "related_event_ids": [related_event_id] if related_event_id else [],
            "related_artist_id": related_artist_id,
            "related_song_id": related_song_id,
            "created_week": int(created_week),
            "expires_week": int(expires_week),
            "metadata": {},
            "created_at": now_utc_iso(),
        }
        await db.space_trends.insert_one(doc.copy())
    _invalidate_space_cache(artist_id)


# ---------------------------------------------------------------------------
# EVENT → POSTS PIPELINE
# ---------------------------------------------------------------------------
def _format(tpl: str, **kw: Any) -> str:
    try:
        return tpl.format(**{k: (v or "") for k, v in kw.items()})
    except Exception:
        return tpl


def _select_templates(kind: str) -> Dict[str, List[str]]:
    if kind == "player_hit":
        return PLAYER_HIT_TEMPLATES
    if kind == "player_flop":
        return PLAYER_FLOP_TEMPLATES
    if kind in ("player_release_single", "player_release_ep", "player_release_album"):
        return PLAYER_RELEASE_TEMPLATES
    if kind in ("chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"):
        return CHART_MILESTONE_TEMPLATES
    if kind == "billbowl_cover_published":
        return BILLBOWL_COVER_TEMPLATES
    if kind in ("npc_release_single", "npc_release_album", "npc_release_ep"):
        return NPC_RELEASE_TEMPLATES
    if kind == "viral":
        return VIRAL_TEMPLATES
    if kind == "comeback":
        return COMEBACK_TEMPLATES
    if kind in ("feat_deal_confirmed", "feat_invite_accepted", "feat_release_published", "feat_recorded"):
        return FEAT_CONFIRMED_TEMPLATES
    if kind == "press_completed":
        return PRESS_COMPLETED_TEMPLATES
    if kind in {"playlist_placement", "playlist_exit", "playlist_breakthrough"}:
        return PLAYLIST_REACTION_TEMPLATES
    if kind in {"local_buzz", "regional_hit", "market_breakthrough", "global_breakout"}:
        return MARKET_REACTION_TEMPLATES
    if kind in {"listener_milestone", "listener_growth"}:
        return LISTENER_MILESTONE_TEMPLATES
    if kind in {"momentum_growth"}:
        return MOMENTUM_REACTION_TEMPLATES
    if kind in {"listener_decline", "momentum_decline"}:
        return MOMENTUM_DECLINE_TEMPLATES
    if kind == "overexposure":
        return OVEREXPOSURE_TEMPLATES
    if kind == "legacy_milestone":
        return LEGACY_TEMPLATES
    if kind == "flop":
        return NPC_FLOP_TEMPLATES
    return {}


async def _resolve_music_card(db, *, artist_id: str, release_id: Optional[str] = None,
                              song_id: Optional[str] = None, npc_id: Optional[str] = None,
                              event_title: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Build a music card only from real Streamify-visible release data.

    Sprint 0.9A rule: no fake Space music cards. If the release/song cannot be
    resolved to an actual player release or NPC release in the save, the post
    simply has no music card.
    """

    def _cover_fields_from_release(rel: Dict[str, Any], track: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return cover_resolver.resolve_cover_payload(
            rel or {},
            track=track,
            artist_name=rel.get("artist_name") or rel.get("npc_name"),
            fallback_genre=rel.get("genre"),
            build_template=streamify_world_v1.build_template_cover,
        )

    if release_id:
        rel = await db.releases.find_one({"id": release_id, "artist_id": artist_id}, {"_id": 0})
        if rel:
            return {
                "kind": "release",
                "id": rel["id"],
                "title": rel.get("title"),
                "type": rel.get("release_type"),
                "artist": "Você",
                "featured_artists": [],
                **_cover_fields_from_release(rel),
            }

        nrel = await db.npc_releases.find_one({"id": release_id, "artist_id": artist_id}, {"_id": 0})
        if nrel:
            cover_fields = streamify_world_v1.ensure_npc_cover_asset_fields(nrel, artist_id=nrel.get("npc_id"))
            nrel = {**nrel, **{k: v for k, v in cover_fields.items() if v is not None and nrel.get(k) in (None, "")}}
            return {
                "kind": "npc_release",
                "id": nrel["id"],
                "title": nrel.get("title"),
                "type": nrel.get("release_type"),
                "artist": nrel.get("npc_name"),
                "featured_artists": [],
                **_cover_fields_from_release(nrel),
            }

    if song_id:
        # Prefer the released/scheduled release containing this song so the Space
        # card uses the exact album/single cover seen in Streamify/Billbowl.
        rel = await db.releases.find_one(
            {"artist_id": artist_id, "tracks.song_id": song_id, "status": {"$in": ["released", "scheduled"]}},
            {"_id": 0},
        )
        if rel:
            song_title = None
            for tr in rel.get("tracks") or []:
                if tr.get("song_id") == song_id:
                    song_title = tr.get("title")
                    break
            feats = []
            sdoc = await db.songs.find_one({"id": song_id, "artist_id": artist_id}, {"_id": 0})
            if sdoc:
                feats = [f.get("npc_name") for f in (sdoc.get("featured_artists") or []) if f.get("npc_name")]
            return {
                "kind": "song",
                "id": song_id,
                "title": song_title or rel.get("title"),
                "type": "song",
                "artist": "Você",
                "featured_artists": feats,
                **_cover_fields_from_release(rel),
            }

        # Recorded but unreleased player songs can still be attached manually,
        # but they get no fake album art beyond a deterministic fallback color.
        sdoc = await db.songs.find_one({"id": song_id, "artist_id": artist_id}, {"_id": 0})
        if sdoc:
            feats = sdoc.get("featured_artists") or []
            return {
                "kind": "song",
                "id": sdoc["id"],
                "title": sdoc.get("title"),
                "type": "song",
                "artist": "Você",
                "cover_color": "#7B3CFF",
                "featured_artists": [f.get("npc_name") for f in feats if f.get("npc_name")],
            }

    if npc_id and event_title:
        nrel = await db.npc_releases.find_one(
            {"artist_id": artist_id, "npc_id": npc_id, "title": event_title},
            {"_id": 0},
        )
        if nrel:
            cover_fields = streamify_world_v1.ensure_npc_cover_asset_fields(nrel, artist_id=nrel.get("npc_id"))
            nrel = {**nrel, **{k: v for k, v in cover_fields.items() if v is not None and nrel.get(k) in (None, "")}}
            return {
                "kind": "npc_release",
                "id": nrel["id"],
                "title": nrel.get("title"),
                "type": nrel.get("release_type"),
                "artist": nrel.get("npc_name"),
                "featured_artists": [],
                **_cover_fields_from_release(nrel),
            }
    return None


PLAYER_SPACE_EVENT_KINDS = {
    "player_hit", "player_flop", "player_release_single", "player_release_ep",
    "player_release_album", "chart_debut", "chart_number_one", "chart_climb",
    "chart_new_peak", "billbowl_cover_published", "feat_deal_confirmed",
    "feat_invite_accepted", "feat_release_published", "feat_recorded",
    "press_completed", "playlist_placement", "playlist_exit", "playlist_breakthrough",
    "listener_milestone", "listener_growth", "listener_decline",
    "momentum_growth", "momentum_decline", "local_buzz", "regional_hit",
    "market_breakthrough", "global_breakout",
}

NPC_SPACE_EVENT_KINDS = {
    "npc_release_single", "npc_release_ep", "npc_release_album", "viral",
    "comeback", "flop", "overexposure", "legacy_milestone",
}

NPC_TIER_SCORE = {
    "legend": 90,
    "superstar": 82,
    "established": 68,
    "big": 56,
    "mid": 35,
    "emerging": 22,
}


def _event_is_player_facing(
    kind: str,
    *,
    event: Optional[Dict[str, Any]] = None,
    artist_id: Optional[str] = None,
) -> bool:
    """Return whether an event is truly about the player.

    Sprint 2.6A fixes a cross-target bug introduced by Billbowl world
    highlights: NPC chart events use ``chart_*`` kinds too, so kind-only
    classification incorrectly made the player the target of NPC chart news.
    Collaboration events remain player-facing even though they carry npc_id.
    """
    event = event or {}
    normalized = str(kind or "")
    feat_event = normalized in {
        "feat_deal_confirmed", "feat_invite_accepted",
        "feat_release_published", "feat_recorded",
    }
    if feat_event:
        return True
    if normalized.startswith("event_performance_") or str(event.get("source_system") or "") == "events_agent":
        return bool(event.get("is_player_event", True))
    explicit_target = event.get("target_artist_id")
    npc_target = event.get("npc_id") or event.get("related_npc_id")
    if normalized in NPC_SPACE_EVENT_KINDS:
        return False
    if normalized.startswith("chart_") and npc_target:
        return False
    if explicit_target and artist_id and str(explicit_target) != str(artist_id):
        return False
    if event.get("is_player") is False:
        return False
    return normalized in PLAYER_SPACE_EVENT_KINDS or normalized.startswith("player_release_") or normalized.startswith("chart_")


async def _event_relevance_score(
    db,
    *,
    artist_id: str,
    event: Dict[str, Any],
    npc_cache: Optional[Dict[str, Dict[str, Any]]] = None,
) -> int:
    """Return 0 when an event should not produce Space posts.

    Sprint 2.4 keeps relevance as a coarse pre-filter.  The Space Agent makes
    the final scale/eligibility decision using Core-aware signals.  `npc_cache`
    avoids one Mongo query per NPC event during week advancement.
    """
    kind = event.get("kind") or ""
    if _event_is_player_facing(kind, event=event, artist_id=artist_id):
        if str(kind).startswith("event_performance_"):
            attendance = int(event.get("attendance") or 0)
            tier = int(event.get("event_tier") or 1)
            return min(96, 58 + tier * 6 + min(12, attendance // 2500))
        if kind == "chart_number_one":
            return 98
        if kind == "billbowl_cover_published":
            return 96
        if kind in ("player_hit", "chart_debut", "chart_new_peak", "chart_climb"):
            return 90
        if kind == "global_breakout":
            return 92
        if kind in {"playlist_placement", "playlist_breakthrough"}:
            reach = int(event.get("playlist_reach") or 0)
            return 72 + min(22, int(reach / 1_500_000))
        if kind in {"regional_hit", "market_breakthrough", "listener_milestone", "momentum_growth"}:
            return 78
        if kind in {"local_buzz", "listener_growth"}:
            return 64
        if kind in {"playlist_exit", "listener_decline", "momentum_decline"}:
            return 58
        if kind == "press_completed":
            return 78
        if kind.startswith("player_release_"):
            return 82 if kind == "player_release_single" else 88
        if kind == "player_flop":
            return 72
        return 80

    # Billbowl world highlights use the same chart event vocabulary as player
    # highlights, but carry an NPC target. They remain public world stories and
    # must not disappear merely because they are correctly classified as NPC.
    if kind in {"chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"} and (event.get("npc_id") or event.get("related_npc_id") or event.get("target_artist_id")):
        rank = int(event.get("rank") or 999)
        delta = abs(int(event.get("delta") or 0))
        if kind == "chart_number_one" or rank == 1:
            return 96
        if rank <= 10:
            return 90
        if kind == "chart_debut" or rank <= 40 or delta >= 20:
            return 82
        return 70

    if kind not in NPC_SPACE_EVENT_KINDS:
        return 0

    npc_id = event.get("npc_id")
    npc = None
    if npc_id and npc_cache is not None:
        npc = npc_cache.get(str(npc_id))
    if npc is None and npc_id:
        npc = await db.npc_artists.find_one(
            {"artist_id": artist_id, "id": npc_id},
            {"_id": 0, "base_tier": 1, "career_tier": 1, "monthly_listeners": 1,
             "current_monthly_listeners": 1, "fanbase": 1, "hype": 1,
             "current_heat": 1, "popularity": 1, "listener_momentum": 1,
             "legacy_score_seed": 1, "legacy_score": 1, "regional_popularity": 1,
             "is_background_artist": 1, "background_only": 1},
        )
    if (npc or {}).get("is_background_artist") or (npc or {}).get("background_only"):
        return 0
    reality = core_reality_engine.get_npc_artist_reality_profile(npc or {})
    tier = str(reality.get("base_tier") or "mid").lower()
    commercial_tier = str((reality.get("commercial_power") or {}).get("tier") or tier)
    tier_score = max(
        NPC_TIER_SCORE.get(tier, 35),
        {
            "emerging": 22, "mid": 35, "big": 56, "established": 68,
            "superstar": 82, "headliner": 90,
        }.get(commercial_tier, 35),
    )
    hype_impact = abs(int(event.get("hype_impact") or 0))

    if kind == "npc_release_album":
        return tier_score + 18
    if kind == "npc_release_ep":
        return tier_score + 8 if tier_score >= 50 or hype_impact >= 8 else 0
    if kind == "npc_release_single":
        return tier_score if tier_score >= 64 or hype_impact >= 10 else 0
    if kind == "comeback":
        return max(74, tier_score + 12)
    if kind == "viral":
        return max(70, tier_score + 8)
    if kind == "legacy_milestone":
        return 80 if tier_score >= 50 else 0
    if kind == "overexposure":
        return 68 if tier_score >= 68 else 0
    if kind == "flop":
        return 62 if tier_score >= 68 else 0
    return 0


def _reaction_event_key(*, kind: str, artist_id: str, week: int, title: Optional[str] = None,
                        related_release_id: Optional[str] = None,
                        related_song_id: Optional[str] = None,
                        npc_id: Optional[str] = None,
                        suffix: Optional[str] = None) -> str:
    base = related_release_id or related_song_id or npc_id or (title or "event")
    safe_base = _safe_handle(str(base).replace(" ", "_"))[:48]
    parts = [kind, str(artist_id), str(int(week)), safe_base]
    if suffix:
        parts.append(_safe_handle(str(suffix))[:32])
    return ":".join(parts)


async def _insert_event_log_once(db, doc: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    event_key = doc.get("event_key")
    if event_key:
        existing = await db.event_logs.find_one(
            {"artist_id": doc.get("artist_id"), "event_key": event_key},
            {"_id": 0, "id": 1},
        )
        if existing:
            return None
    await db.event_logs.insert_one(doc.copy())
    return doc


async def log_player_release_event_once(db, *, artist_id: str, release: Dict[str, Any],
                                        week: int, source: str = "release") -> Optional[Dict[str, Any]]:
    """Log a player release event for Space, without generating fake systems."""
    release_type = (release.get("release_type") or "single").lower()
    kind = f"player_release_{release_type}"
    tracks = release.get("tracks") or []
    first_song_id = None
    if tracks and isinstance(tracks[0], dict):
        first_song_id = tracks[0].get("song_id")
    year = 1
    try:
        import world_engine_sim  # local import avoids router coupling at module import time
        year = world_engine_sim.year_and_week_of_year(int(week))[0]
    except Exception:
        year = max(1, (int(week) - 1) // 52 + 1)
    event_key = _reaction_event_key(
        kind=kind, artist_id=artist_id, week=int(week),
        title=release.get("title"), related_release_id=release.get("id"),
        related_song_id=first_song_id,
    )
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": int(week),
        "year": int(year),
        "kind": kind,
        "title": release.get("title"),
        "description": f"Player released {release_type}: '{release.get('title', '')}'",
        "hype_impact": 0,
        "related_release_id": release.get("id"),
        "related_song_id": first_song_id,
        "event_key": event_key,
        "source_system": source,
        "created_at": now_utc_iso(),
    }
    return await _insert_event_log_once(db, doc)


async def log_billbowl_highlights(db, *, artist_id: str, week: int,
                                  highlights: List[Dict[str, Any]]) -> int:
    """Mirror real Billbowl player highlights into event_logs for Space."""
    created = 0
    year = max(1, (int(week) - 1) // 52 + 1)
    try:
        import world_engine_sim
        year = world_engine_sim.year_and_week_of_year(int(week))[0]
    except Exception:
        pass
    for h in highlights or []:
        kind = h.get("kind")
        if kind not in {"chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"}:
            continue
        event_key = _reaction_event_key(
            kind=kind, artist_id=artist_id, week=int(week), title=h.get("title"),
            suffix=f"{h.get('chart_id')}:{h.get('rank')}:{h.get('delta')}",
        )
        doc = {
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "week": int(week),
            "year": int(year),
            "kind": kind,
            "title": h.get("title"),
            "description": f"Billbowl {h.get('chart_name') or h.get('chart_id')} highlight for {h.get('title') or 'player release'}",
            "hype_impact": 0,
            "chart_id": h.get("chart_id"),
            "chart_name": h.get("chart_name"),
            "rank": h.get("rank"),
            "delta": h.get("delta"),
            "event_key": event_key,
            "source_system": "billbowl",
            "created_at": now_utc_iso(),
        }
        if await _insert_event_log_once(db, doc):
            created += 1
    return created


async def log_billbowl_world_highlights(db, *, artist_id: str, week: int,
                                        highlights: List[Dict[str, Any]], limit: int = 3) -> int:
    """Mirror only the most important NPC Billbowl events into Space.

    The Billbowl Agent already bounds and deduplicates events. Space applies a
    second cap so ordinary chart movement never floods the public feed.
    """
    created = 0
    year = max(1, (int(week) - 1) // 52 + 1)
    kind_map = {
        "chart_number_one": "chart_number_one",
        "hot_shot_debut": "chart_debut",
        "biggest_gainer": "chart_climb",
        "chart_new_peak": "chart_new_peak",
        "breakout": "chart_climb",
        "rising_watch": "chart_climb",
    }
    for h in (highlights or [])[: max(0, min(5, int(limit or 3)))]:
        if h.get("is_player") or not h.get("npc_id"):
            continue
        mapped_kind = kind_map.get(str(h.get("kind") or ""))
        if not mapped_kind:
            continue
        title = h.get("title") or h.get("artist_name")
        event_key = _reaction_event_key(
            kind=mapped_kind,
            artist_id=artist_id,
            week=int(week),
            title=title,
            related_release_id=h.get("release_id"),
            suffix=f"world:{h.get('chart_id')}:{h.get('npc_id')}:{h.get('rank')}:{h.get('kind')}",
        )
        doc = {
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "week": int(week),
            "year": int(year),
            "kind": mapped_kind,
            "title": title,
            "description": (
                f"Billbowl {h.get('kind')} for {h.get('artist_name') or 'NPC artist'} "
                f"on {h.get('chart_name') or h.get('chart_id')} at #{h.get('rank')}"
            ),
            "hype_impact": 0,
            "chart_id": h.get("chart_id"),
            "chart_name": h.get("chart_name"),
            "rank": h.get("rank"),
            "delta": h.get("delta"),
            "related_release_id": h.get("release_id"),
            "npc_id": h.get("npc_id"),
            "npc_name": h.get("artist_name"),
            "related_npc_id": h.get("npc_id"),
            "target_artist_id": h.get("npc_id"),
            "event_key": event_key,
            "source_system": "billbowl_agent_v2",
            "billbowl_event_kind": h.get("kind"),
            "billbowl_agent_version": h.get("billbowl_agent_version"),
            "created_at": now_utc_iso(),
        }
        if await _insert_event_log_once(db, doc):
            created += 1
    return created


async def log_billbowl_cover_published(db, *, artist_id: str, week: int,
                                       article_id: str, cover_cycle: int) -> Optional[Dict[str, Any]]:
    event_key = _reaction_event_key(
        kind="billbowl_cover_published", artist_id=artist_id, week=int(week),
        related_release_id=article_id, suffix=f"cycle:{cover_cycle}",
    )
    year = max(1, (int(week) - 1) // 52 + 1)
    try:
        import world_engine_sim
        year = world_engine_sim.year_and_week_of_year(int(week))[0]
    except Exception:
        pass
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": int(week),
        "year": int(year),
        "kind": "billbowl_cover_published",
        "title": "Billbowl Cover Story",
        "description": "Player Billbowl Cover Story published",
        "hype_impact": 0,
        "related_article_id": article_id,
        "event_key": event_key,
        "cover_cycle": int(cover_cycle),
        "source_system": "billbowl",
        "created_at": now_utc_iso(),
    }
    return await _insert_event_log_once(db, doc)



def _compact_agent_decision(value: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Keep feed payloads QA-readable without copying a huge trace per row."""
    if not isinstance(value, dict):
        return None
    debug = value.get("debug") or {}
    return {
        "agent_name": value.get("agent_name"),
        "decision_type": value.get("decision_type"),
        "decision": value.get("decision"),
        "allowed": value.get("allowed"),
        "score": value.get("score"),
        "reasons": list(value.get("reasons") or [])[:5],
        "debug": {
            "contract_version": debug.get("contract_version"),
            "core_stage": debug.get("core_stage"),
            "core_version": debug.get("core_version"),
            "authority": debug.get("authority"),
        },
        "payload": {
            k: v for k, v in (value.get("payload") or {}).items()
            if k in {"reaction_scale", "post_count", "importance_score", "ttl_weeks", "event_age_weeks", "event_fingerprint", "source_system"}
        },
    }


async def _recent_reaction_memory(
    db,
    *,
    artist_id: str,
    target_artist_id: Optional[str],
    current_week: int,
    lookback_weeks: int = 8,
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {
        "artist_id": artist_id,
        "created_week": {"$gte": max(1, int(current_week) - int(lookback_weeks))},
    }
    if target_artist_id:
        query["target_artist_id"] = target_artist_id
    # Lightweight unit-test/in-memory DB adapters from older sprints may not
    # expose the new memory collection. Treat that as an empty memory rather
    # than breaking event generation; production Mongo always has it.
    if not hasattr(db, "space_reaction_memory"):
        return []
    return await db.space_reaction_memory.find(
        query,
        {"_id": 0},
    ).sort([("created_week", -1)]).limit(600).to_list(600)


def _rolling_body_hashes(memory_rows: List[Dict[str, Any]]) -> set[str]:
    """Return every exact rendered-body hash in the already-bounded lookback.

    Template/account families still use their shorter cooldowns. Exact body
    copies are stricter: if a sentence exists anywhere in the eight-week
    rolling memory query, it remains unavailable until it leaves that window.
    """
    return {
        str(row.get("body_hash") or "")
        for row in (memory_rows or [])
        if row.get("body_hash")
    }


async def _remember_reaction(
    db,
    *,
    artist_id: str,
    event: Dict[str, Any],
    event_fingerprint: str,
    target_artist_id: Optional[str],
    target_artist_name: Optional[str],
    account_type: str,
    author_handle: str,
    reaction_family: str,
    reaction_scale: str,
    template: str,
    rendered_body: str,
    current_week: int,
    cooldown_weeks: int,
    agent_plan: Dict[str, Any],
) -> None:
    if not hasattr(db, "space_reaction_memory"):
        return
    template_hash = hashlib.sha256(str(template).encode("utf-8")).hexdigest()[:16]
    normalized_body = " ".join(str(rendered_body or "").lower().split())
    body_hash = hashlib.sha256(normalized_body.encode("utf-8")).hexdigest()[:20] if normalized_body else None
    key = f"{event_fingerprint}:{account_type}:{reaction_family}:{author_handle}"
    doc = {
        "id": str(uuid.uuid4()),
        "memory_key": key,
        "artist_id": artist_id,
        "source_event_id": event.get("id"),
        "event_fingerprint": event_fingerprint,
        "event_kind": event.get("kind"),
        "source_system": event.get("source_system"),
        "target_artist_id": target_artist_id,
        "target_artist_name": target_artist_name,
        "account_type": account_type,
        "author_handle": author_handle,
        "reaction_family": reaction_family,
        "reaction_scale": reaction_scale,
        "template_hash": template_hash,
        "body_hash": body_hash,
        "created_week": int(current_week),
        "cooldown_until": int(current_week) + max(1, int(cooldown_weeks)),
        "space_agent_version": agent_plan.get("space_agent_version"),
        "space_agent_decision": _compact_agent_decision(agent_plan.get("space_agent_decision")),
        "created_at": now_utc_iso(),
    }
    await db.space_reaction_memory.update_one(
        {"artist_id": artist_id, "memory_key": key},
        {"$setOnInsert": doc},
        upsert=True,
    )


async def log_playlist_placement_event_once(
    db,
    *,
    artist_id: str,
    pitch: Dict[str, Any],
    week: int,
) -> Optional[Dict[str, Any]]:
    """Mirror a real accepted Streamify pitch into the shared event log."""
    event_key = _reaction_event_key(
        kind="playlist_placement",
        artist_id=artist_id,
        week=int(week),
        title=pitch.get("release_title"),
        related_release_id=pitch.get("release_id"),
        suffix=str(pitch.get("playlist_id") or pitch.get("playlist_name") or "playlist"),
    )
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": int(week),
        "year": max(1, (int(week) - 1) // 52 + 1),
        "kind": "playlist_placement",
        "title": pitch.get("release_title"),
        "description": f"{pitch.get('release_title') or 'Player release'} entered {pitch.get('playlist_name') or 'a Streamify playlist'}",
        "related_release_id": pitch.get("release_id"),
        "playlist_id": pitch.get("playlist_id"),
        "playlist_name": pitch.get("playlist_name"),
        "playlist_reach": int(pitch.get("playlist_reach") or 0),
        "streams_boost": int(pitch.get("streams_boost") or 0),
        "event_key": event_key,
        "source_system": "streamify",
        "hype_impact": 0,
        "created_at": now_utc_iso(),
    }
    return await _insert_event_log_once(db, doc)


async def log_listener_signal_events(
    db,
    *,
    artist_id: str,
    week: int,
    previous_listeners: int,
    current_listeners: int,
    previous_momentum: float,
    current_momentum: float,
    title: Optional[str] = None,
) -> int:
    """Log only meaningful audience thresholds/direction changes.

    Small weekly noise should not flood Space. Milestones are crossed once and
    momentum reactions require a material change.
    """
    created = 0
    thresholds = (1_000, 10_000, 50_000, 100_000, 500_000, 1_000_000, 5_000_000, 10_000_000)
    crossed = [t for t in thresholds if int(previous_listeners) < t <= int(current_listeners)]
    if crossed:
        milestone = max(crossed)
        event_key = _reaction_event_key(
            kind="listener_milestone", artist_id=artist_id, week=int(week),
            title=title, suffix=str(milestone),
        )
        doc = {
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "week": int(week),
            "year": max(1, (int(week) - 1) // 52 + 1),
            "kind": "listener_milestone",
            "title": title or "Audience milestone",
            "description": f"Player crossed {milestone:,} monthly listeners",
            "milestone": milestone,
            "monthly_listeners": int(current_listeners),
            "listener_delta": int(current_listeners) - int(previous_listeners),
            "event_key": event_key,
            "source_system": "listener_agent",
            "hype_impact": 0,
            "created_at": now_utc_iso(),
        }
        if await _insert_event_log_once(db, doc):
            created += 1

    momentum_delta = float(current_momentum or 0) - float(previous_momentum or 0)
    if abs(momentum_delta) >= 12:
        kind = "momentum_growth" if momentum_delta > 0 else "momentum_decline"
        event_key = _reaction_event_key(
            kind=kind, artist_id=artist_id, week=int(week), title=title,
            suffix=str(int(round(momentum_delta))),
        )
        doc = {
            "id": str(uuid.uuid4()),
            "artist_id": artist_id,
            "week": int(week),
            "year": max(1, (int(week) - 1) // 52 + 1),
            "kind": kind,
            "title": title or "Audience momentum",
            "description": f"Listener momentum changed by {momentum_delta:+.1f}",
            "listener_momentum": round(float(current_momentum or 0), 3),
            "momentum_delta": round(momentum_delta, 3),
            "monthly_listeners": int(current_listeners),
            "event_key": event_key,
            "source_system": "listener_agent",
            "hype_impact": 0,
            "created_at": now_utc_iso(),
        }
        if await _insert_event_log_once(db, doc):
            created += 1
    return created


def _dynamic_reaction_fallback(
    *,
    author_type: str,
    target_name: str,
    title: str,
    event: Dict[str, Any],
    current_week: int,
    hashtags: List[str],
    recent_body_hashes: set,
) -> Optional[Tuple[str, str]]:
    """Build a natural, event-grounded body when the template pool is exhausted.

    The fallback never invents a new event. It only combines facts already on
    the event and includes the playable week in a natural update phrase so the
    rendered body stays unique across the rolling memory window.
    """
    kind = str(event.get("kind") or "world_update")
    rank = event.get("rank") or event.get("position")
    delta = event.get("delta") or event.get("movement")
    market = event.get("market") or event.get("region")
    outlet = event.get("press_outlet") or event.get("outlet_name")
    chart_name = event.get("chart_name") or event.get("chart_id")
    subject = title or target_name or "the campaign"

    if kind == "press_completed":
        base = f"{outlet or 'A media outlet'} puts {target_name}'s {subject} campaign in focus"
        if market:
            base += f" in {market}"
        base += f" during the Week {int(current_week)} media cycle."
    elif kind in {"chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"}:
        base = f"{target_name}'s {subject} is moving on {chart_name or 'the chart'}"
        if rank:
            base += f" at #{rank}"
        if delta not in (None, "", 0, "0"):
            base += f" after a {delta}-position shift"
        base += f" in the Week {int(current_week)} update."
    elif market:
        base = f"The Week {int(current_week)} signal is strongest in {market}: {target_name}'s {subject} is gaining attention."
    else:
        base = f"Week {int(current_week)} adds a new chapter to {target_name}'s {subject} story."

    variants = {
        "critic": "The measurable takeaway: " + base,
        "chart_account": "Chart update: " + base,
        "insider": "Industry note: " + base,
        "pop_culture": "Culture watch: " + base,
        "fanbase": "Fan update: " + base,
        "fan": "People are noticing: " + base,
        "npc_artist": "Watching this develop: " + base,
    }
    body = variants.get(str(author_type), base)
    if hashtags:
        body += " " + " ".join(hashtags[:2])
    normalized = " ".join(body.lower().split())
    body_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20]
    if body_hash in recent_body_hashes:
        # A second grounded variant uses the real event kind.
        body = f"{base} The update is tied to {kind.replace('_', ' ')}."
        if hashtags:
            body += " " + " ".join(hashtags[:2])
        normalized = " ".join(body.lower().split())
        body_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20]

    if body_hash in recent_body_hashes:
        # Last-resort reservoir: keep every visible body unique without
        # inventing a second event. A short deterministic dispatch reference is
        # derived from the existing event identity and only appears when both
        # normal grounded variants were already used.
        identity = str(
            event.get("event_key")
            or event.get("id")
            or event.get("source_event_id")
            or f"{kind}:{target_name}:{title}:{current_week}"
        )
        seed = int(hashlib.sha256(identity.encode("utf-8")).hexdigest()[:8], 16) % 1000
        for offset in range(1000):
            dispatch = (seed + offset) % 1000
            candidate = f"{base} Week {int(current_week)} dispatch {dispatch:03d}."
            if hashtags:
                candidate += " " + " ".join(hashtags[:2])
            candidate_normalized = " ".join(candidate.lower().split())
            candidate_hash = hashlib.sha256(candidate_normalized.encode("utf-8")).hexdigest()[:20]
            if candidate_hash not in recent_body_hashes:
                return candidate, candidate_hash
        return None
    return body, body_hash


async def _process_event(
    db,
    *,
    artist_id: str,
    event: Dict[str, Any],
    current_week: int,
    relevance_score: int = 0,
    artist_snapshot: Optional[Dict[str, Any]] = None,
    npc_snapshot: Optional[Dict[str, Any]] = None,
) -> int:
    """Generate proportional, causal and memory-aware Space posts."""
    kind = event.get("kind") or ""
    if kind == "industry_season":
        return 0

    templates = _select_templates(kind)
    if not templates:
        return 0

    artist = dict(artist_snapshot or {})
    if not artist:
        artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    artist_name = artist.get("stage_name", "")
    event_npc_id = event.get("npc_id") or event.get("related_npc_id")
    if not event_npc_id:
        explicit_target = str(event.get("target_artist_id") or "")
        if explicit_target and explicit_target != str(artist_id):
            event_npc_id = explicit_target
    npc_name = event.get("npc_name") or event.get("artist_name") or ""
    title = event.get("title") or ""
    fans_hint = int(artist.get("fans", 0) or 0)
    listeners_hint = int(
        artist.get("current_monthly_listeners")
        or artist.get("monthly_listeners")
        or 0
    )

    npc_for_event: Optional[Dict[str, Any]] = dict(npc_snapshot or {}) or None
    if event_npc_id and not npc_for_event:
        npc_for_event = await db.npc_artists.find_one(
            {"artist_id": artist_id, "id": event_npc_id},
            {"_id": 0},
        )
    if npc_for_event:
        enrich_legacy_npc(npc_for_event)
        npc_name = npc_name or npc_for_event.get("name") or ""

    player_event = _event_is_player_facing(kind, event=event, artist_id=artist_id)
    target_ctx = space_social_logic.target_context(
        event=event,
        player_name=artist_name,
        npc_name=npc_name,
        player_event=player_event,
    )
    target_name = target_ctx["target_name"]
    target_is_player = bool(target_ctx["target_is_player"])
    target_artist_id = artist_id if target_is_player else event_npc_id

    player_fanbase_allowed = space_social_logic.player_fanbase_unlocked(
        fans=fans_hint,
        monthly_listeners=listeners_hint,
        current_week=current_week,
        kind=kind,
    )
    agent_plan = space_agent.evaluate_world_reaction(
        artist_id=artist_id,
        event=event,
        artist=artist,
        npc=npc_for_event,
        current_week=current_week,
        relevance_score=int(relevance_score or 0),
        player_event=player_event,
        target_artist_id=str(target_artist_id or "") or None,
        player_fanbase_allowed=player_fanbase_allowed,
    )
    if not agent_plan.get("allowed") or int(agent_plan.get("post_count") or 0) <= 0:
        return 0

    music_card = await _resolve_music_card(
        db,
        artist_id=artist_id,
        release_id=event.get("related_release_id"),
        song_id=event.get("related_song_id"),
        npc_id=event_npc_id,
        event_title=title,
    )

    reaction_scale = str(agent_plan.get("reaction_scale") or "local")
    importance = min(5, max(1, int(agent_plan.get("importance_score") or 1)))
    n_posts = max(1, min(4, int(agent_plan.get("post_count") or 1)))

    exposure_guard: Dict[str, Any] = {"applied": False}
    if target_is_player:
        stage = artist.get("core_reality_stage") or artist.get("career_stage") or "local"
        rolling_budget = space_agent.player_reaction_budget(stage)
        since_week = max(1, int(current_week) - 7)
        existing_player_posts = await db.space_posts.count_documents({
            "artist_id": artist_id,
            "source": "event_generated",
            "target_artist_id": artist_id,
            "created_week": {"$gte": since_week},
        })
        remaining = max(0, int(rolling_budget) - int(existing_player_posts))
        major_scale = reaction_scale in {"national", "global", "cultural"}
        if remaining <= 0 and not major_scale:
            return 0
        if major_scale and remaining <= 0:
            n_posts = 1
        else:
            n_posts = min(n_posts, max(0, remaining))
        if reaction_scale in {"micro", "local", "niche"}:
            n_posts = min(n_posts, 1)
        if n_posts <= 0:
            return 0
        exposure_guard = {
            "applied": True,
            "stage": str(stage),
            "rolling_budget": int(rolling_budget),
            "existing_posts": int(existing_player_posts),
            "remaining_before_event": int(remaining),
            "post_count_after_guard": int(n_posts),
            "model": "2.6A-player-public-exposure-guard-v1",
        }
        agent_plan.setdefault("source_signals", {})["player_exposure_guard"] = exposure_guard

    fingerprint = str(agent_plan.get("event_fingerprint") or space_agent.event_fingerprint(
        artist_id=artist_id,
        event=event,
        target_artist_id=str(target_artist_id or "") or None,
    ))
    seed = int(hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(seed)

    # The agent proposes account archetypes; template availability and legacy
    # compatibility narrow that list without changing the reaction scale.
    proposed_pool = list(agent_plan.get("author_pool") or [])
    if (not player_event) and npc_name and "npc_artist" in templates:
        event_fp_for_social = str(agent_plan.get("event_fingerprint") or "")
        official_probability = npc_agent.official_space_post_probability(
            npc_for_event or {},
            event_kind=kind,
            importance=int(agent_plan.get("importance_score") or 1),
        )
        official_allowed = npc_agent.should_use_official_space_account(
            npc_for_event or {},
            event_kind=kind,
            event_fingerprint=event_fp_for_social,
            importance=int(agent_plan.get("importance_score") or 1),
        )
        agent_plan.setdefault("source_signals", {})["npc_official_space_behavior"] = {
            "allowed": bool(official_allowed),
            "probability": float(official_probability),
            "social_activity": int((npc_for_event or {}).get("social_activity") or 50),
            "social_voice": (npc_for_event or {}).get("social_voice"),
            "model": "2.8-profile-aware-official-space-posting-v1",
        }
        if official_allowed:
            proposed_pool = ["npc_artist", *[a for a in proposed_pool if a != "npc_artist"]]
        else:
            proposed_pool = [a for a in proposed_pool if a != "npc_artist"]
    proposed_pool = [a for a in proposed_pool if a in templates]
    if not proposed_pool:
        proposed_pool = list(templates.keys())
    proposed_pool = space_social_logic.filter_author_pool(
        proposed_pool,
        player_event=player_event,
        target_is_player=target_is_player,
        player_fanbase_allowed=player_fanbase_allowed,
    )
    # Stable variety: shuffle with the event-local RNG, never process-global
    # randomness. This makes QA reproducible while events still differ.
    if proposed_pool and proposed_pool[0] == "npc_artist":
        tail = proposed_pool[1:]
        rng.shuffle(tail)
        proposed_pool = ["npc_artist", *tail]
    else:
        rng.shuffle(proposed_pool)

    recent_memory = await _recent_reaction_memory(
        db,
        artist_id=artist_id,
        target_artist_id=str(target_artist_id or "") or None,
        current_week=current_week,
    )
    # Body uniqueness is global to the save/feed, not only to one target. The
    # earlier target-scoped memory could suppress duplicates for the same artist
    # while still allowing an identical sentence for a different artist, which
    # the rolling Space QA correctly counted as overflow.
    global_recent_memory = await _recent_reaction_memory(
        db,
        artist_id=artist_id,
        target_artist_id=None,
        current_week=current_week,
    )
    memory_signatures = {
        (
            str(m.get("account_type") or ""),
            str(m.get("reaction_family") or ""),
            str(m.get("template_hash") or ""),
        )
        for m in recent_memory
        if int(m.get("cooldown_until") or 0) >= int(current_week)
    }
    handle_family_cooldowns = {
        (str(m.get("author_handle") or ""), str(m.get("reaction_family") or ""))
        for m in recent_memory
        if int(m.get("cooldown_until") or 0) >= int(current_week)
    }
    # global_recent_memory is already bounded to the rolling eight-week
    # window. Do not shorten exact-copy protection to the per-template cooldown.
    recent_body_hashes = _rolling_body_hashes(global_recent_memory)

    sentiment = "positive"
    if kind in {"player_flop", "listener_decline", "momentum_decline"}:
        sentiment = "mixed"
    elif kind in {"overexposure", "flop"}:
        sentiment = "negative"

    hashtags = space_social_logic.build_hashtags(
        title=title,
        target_name=target_name,
        player_name=artist_name,
        npc_name=npc_name,
        kind=kind,
        player_event=player_event,
    )
    target_size_hint = (
        fans_hint
        if target_is_player
        else int(
            (npc_for_event or {}).get("fanbase", 0)
            or (npc_for_event or {}).get("monthly_listeners", 0)
            or 1000
        )
    )

    created = 0
    used_templates: set[str] = set()
    used_author_types: set[str] = set()
    for at in proposed_pool:
        if created >= n_posts:
            break
        if at in used_author_types and reaction_scale not in {"global", "cultural"}:
            continue

        account_type = space_social_logic.account_type_for_author(
            at,
            player_event=player_event,
            target_is_player=target_is_player,
        )
        reaction_family = space_agent.reaction_family_for_author(at, kind)

        author_avatar = None
        if at == "npc_artist" and npc_name:
            an, ah = npc_name, _safe_handle(npc_name)
            verified = True
            author_avatar = _npc_avatar_source(npc_for_event or {})
        elif at == "fan":
            an, ah = _pick_fan_account(rng)
            verified = False
        elif at == "fanbase":
            an, ah = _pick_fanbase_for(target_name, rng)
            verified = False
        elif at == "chart_account":
            an, ah = _pick_account(CHART_ACCOUNTS, rng)
            verified = True
        elif at == "critic":
            an, ah = _pick_account(CRITIC_ACCOUNTS, rng)
            verified = True
        elif at == "insider":
            an, ah = _pick_account(INSIDER_ACCOUNTS, rng)
            verified = True
        elif at == "pop_culture":
            an, ah = _pick_account(POPCULTURE_ACCOUNTS, rng)
            verified = True
        else:
            an, ah = _pick_account(SYSTEM_ACCOUNTS, rng)
            verified = True

        if at != "npc_artist":
            author_avatar = space_identity.apply_avatar_policy(
                account_type=account_type, author_type=at
            )

        full_handle = "@" + ah
        if (full_handle, reaction_family) in handle_family_cooldowns:
            # A specific account should not repeat the same reaction family
            # every week. Try another account of the same archetype once.
            if at == "fan":
                an, ah = _pick_fan_account(rng)
            elif at == "fanbase":
                an, ah = _pick_fanbase_for(target_name, rng)
            elif at == "chart_account":
                an, ah = _pick_account(CHART_ACCOUNTS, rng)
            elif at == "critic":
                an, ah = _pick_account(CRITIC_ACCOUNTS, rng)
            elif at == "insider":
                an, ah = _pick_account(INSIDER_ACCOUNTS, rng)
            elif at == "pop_culture":
                an, ah = _pick_account(POPCULTURE_ACCOUNTS, rng)
            full_handle = "@" + ah
            if (full_handle, reaction_family) in handle_family_cooldowns and reaction_scale in {"micro", "local", "niche"}:
                continue

        tpls = list(templates.get(at) or NEUTRAL_TEMPLATES)
        rng.shuffle(tpls)
        available: List[Tuple[str, str, str]] = []
        for tpl in tpls:
            template_hash = hashlib.sha256(str(tpl).encode("utf-8")).hexdigest()[:16]
            signature = (account_type, reaction_family, template_hash)
            if tpl in used_templates:
                continue
            if signature in memory_signatures:
                continue
            rendered = space_social_logic.format_event_body(
                tpl,
                target_name=target_name,
                player_name=artist_name,
                npc_name=npc_name,
                title=title,
            )
            final_body = rendered + (" " + " ".join(hashtags[:2]) if hashtags else "")
            normalized_body = " ".join(final_body.lower().split())
            body_hash = hashlib.sha256(normalized_body.encode("utf-8")).hexdigest()[:20]
            if body_hash in recent_body_hashes:
                continue
            available.append((tpl, final_body, body_hash))
        if not available:
            fallback = _dynamic_reaction_fallback(
                author_type=at,
                target_name=target_name,
                title=title,
                event=event,
                current_week=current_week,
                hashtags=hashtags,
                recent_body_hashes=recent_body_hashes,
            )
            if fallback is None:
                # Exact copy is worse than silence.
                continue
            body, body_hash = fallback
            tpl = f"dynamic:{kind}:{at}:{current_week}"
        else:
            tpl, body, body_hash = available[0]
        recent_body_hashes.add(body_hash)
        used_templates.add(tpl)
        used_author_types.add(at)

        author_id = (
            event_npc_id
            if at == "npc_artist" and event_npc_id
            else f"sim_{account_type}_{ah}"
        )
        await _insert_post(
            db,
            artist_id=artist_id,
            author_type=at,
            account_type=account_type,
            author_id=author_id,
            author_name=an,
            author_handle=full_handle,
            body=body,
            created_week=current_week,
            source="event_generated",
            source_event_id=event.get("id"),
            related_song_id=event.get("related_song_id"),
            related_release_id=event.get("related_release_id"),
            related_npc_id=event_npc_id,
            target_artist_id=target_artist_id,
            target_artist_name=target_name,
            attached_music_card=music_card if (created == 0 and music_card) else None,
            sentiment=sentiment,
            hashtags=hashtags,
            importance_score=importance,
            author_verified=verified,
            author_avatar=author_avatar,
            metrics=_post_metrics(
                author_type=at,
                importance=importance,
                artist_size_hint=target_size_hint,
                rng=rng,
            ),
            reaction_family=reaction_family,
            reaction_scale=reaction_scale,
            event_fingerprint=fingerprint,
            source_system=event.get("source_system"),
            source_signals=agent_plan.get("source_signals") or {},
            space_agent_version=agent_plan.get("space_agent_version"),
            space_agent_decision=_compact_agent_decision(agent_plan.get("space_agent_decision")),
            space_agent_warnings=agent_plan.get("space_agent_warnings") or [],
        )
        await _remember_reaction(
            db,
            artist_id=artist_id,
            event=event,
            event_fingerprint=fingerprint,
            target_artist_id=str(target_artist_id or "") or None,
            target_artist_name=target_name,
            account_type=account_type,
            author_handle=full_handle,
            reaction_family=reaction_family,
            reaction_scale=reaction_scale,
            template=tpl,
            rendered_body=body,
            current_week=current_week,
            cooldown_weeks=max(2, int(agent_plan.get("ttl_weeks") or 1) + 1),
            agent_plan=agent_plan,
        )
        created += 1

    if created <= 0:
        return 0

    for tag in hashtags[:3]:
        await _bump_trend(
            db,
            artist_id=artist_id,
            hashtag=tag,
            category="Music" if kind.startswith(("player_", "npc_release_", "viral", "comeback")) else "Trending",
            created_week=current_week,
            intensity=importance,
            related_event_id=event.get("id"),
            related_artist_id=target_artist_id,
            related_song_id=event.get("related_song_id"),
        )

    # Notifications remain limited to player-facing, meaningful moments.
    if player_event and kind == "player_hit":
        await _add_notification(
            db,
            artist_id=artist_id,
            notification_type="post_viral",
            body=f"Your release \"{title}\" is gaining verified traction on Space.",
            created_week=current_week,
            related_song_id=event.get("related_song_id"),
            importance_score=4,
        )
    if kind == "press_completed":
        await _add_notification(
            db,
            artist_id=artist_id,
            notification_type="press_buzz",
            body=f"Space is reacting to the new press around {title or 'your release'}.",
            created_week=current_week,
            related_song_id=event.get("related_song_id"),
            importance_score=3,
        )
    if kind in {"playlist_placement", "playlist_breakthrough"}:
        await _add_notification(
            db,
            artist_id=artist_id,
            notification_type="playlist_buzz",
            body=f"Listeners are discussing {title or 'your release'} after its Streamify playlist placement.",
            created_week=current_week,
            related_song_id=event.get("related_song_id"),
            importance_score=min(4, importance),
        )
    if kind in {"feat_deal_confirmed", "feat_invite_accepted", "feat_release_published", "feat_recorded"}:
        notice_body = (
            f"Fans on Space are reacting to your collaboration with {npc_name}."
            if kind != "feat_release_published"
            else f"Your feature with {npc_name} is now being discussed on Space."
        )
        await _add_notification(
            db,
            artist_id=artist_id,
            notification_type="music_buzz",
            body=notice_body,
            created_week=current_week,
            related_npc_id=event_npc_id,
            importance_score=3,
        )
    if hashtags and kind in {"player_hit", "viral", "comeback"} and reaction_scale in {"national", "global", "cultural"}:
        await _add_notification(
            db,
            artist_id=artist_id,
            notification_type="hashtag_trending",
            body=f"{hashtags[0]} is trending after a verified surge.",
            created_week=current_week,
            importance_score=3,
        )

    _invalidate_space_cache(artist_id)
    return created


async def generate_space_posts_from_event_logs(db, artist_id: str, new_week: int) -> int:
    """Read recent events and generate bounded Space reactions.

    Sprint 2.4 removes two major week-advance bottlenecks:
    - no full scan of every historical Space post to find processed events;
    - no N+1 NPC/artist reads while scoring the current event batch.
    """
    since_week = max(1, int(new_week) - 3)
    events = await db.event_logs.find(
        {"artist_id": artist_id, "week": {"$gte": since_week}},
        {"_id": 0},
    ).sort("created_at", -1).limit(100).to_list(100)
    if not events:
        return 0

    recent_event_ids = [e.get("id") for e in events if e.get("id")]
    existing_ids: set[str] = set()
    if recent_event_ids:
        processed = await db.space_posts.find(
            {
                "artist_id": artist_id,
                "source_event_id": {"$in": recent_event_ids},
            },
            {"_id": 0, "source_event_id": 1},
        ).to_list(len(recent_event_ids) * 4)
        existing_ids = {str(p.get("source_event_id")) for p in processed if p.get("source_event_id")}

    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    npc_ids = sorted({
        str(e.get("npc_id") or e.get("related_npc_id"))
        for e in events
        if e.get("npc_id") or e.get("related_npc_id")
    })
    npc_cache: Dict[str, Dict[str, Any]] = {}
    if npc_ids:
        rows = await db.npc_artists.find(
            {"artist_id": artist_id, "id": {"$in": npc_ids}},
            {"_id": 0},
        ).to_list(len(npc_ids))
        npc_cache = {str(row.get("id")): row for row in rows if row.get("id")}

    scored: List[Tuple[int, Dict[str, Any]]] = []
    for event in events:
        if str(event.get("id")) in existing_ids:
            continue
        score = await _event_relevance_score(
            db,
            artist_id=artist_id,
            event=event,
            npc_cache=npc_cache,
        )
        if score <= 0:
            continue
        scored.append((score, event))

    player_events = [(s, e) for s, e in scored if _event_is_player_facing(e.get("kind") or "", event=e, artist_id=artist_id)]
    npc_events = [(s, e) for s, e in scored if not _event_is_player_facing(e.get("kind") or "", event=e, artist_id=artist_id)]
    player_events.sort(key=lambda x: (-x[0], -int(x[1].get("week") or 0)))
    npc_events.sort(key=lambda x: (-x[0], -int(x[1].get("week") or 0)))

    # Stage-aware event selection prevents a local player from monopolizing the
    # public feed while preserving room for genuinely major moments. NPC/world
    # stories retain their own independent share.
    player_cap = space_agent.player_event_selection_cap(
        artist.get("core_reality_stage") or artist.get("career_stage") or "local"
    )
    selected = (player_events[:player_cap] + npc_events[:5])[:9]
    total = 0
    for score, event in selected:
        try:
            total += await _process_event(
                db,
                artist_id=artist_id,
                event=event,
                current_week=int(new_week),
                relevance_score=score,
                artist_snapshot=artist,
                npc_snapshot=npc_cache.get(str(event.get("npc_id") or event.get("related_npc_id") or "")),
            )
        except Exception:
            # One malformed world event must not break week advancement.
            continue
    if total:
        _invalidate_space_cache(artist_id)
    return total


# ---------------------------------------------------------------------------
# READ ENDPOINTS
# ---------------------------------------------------------------------------
async def _player_profile_obj(db, artist_id: str) -> Dict[str, Any]:
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    follows = await db.space_follows.count_documents({"artist_id": artist_id, "follower_id": artist_id})
    handle_override = artist.get("space_handle")
    handle = "@" + (handle_override or _safe_handle(artist.get("stage_name", "user")))
    post_count = await db.space_posts.count_documents({
        "artist_id": artist_id,
        "author_type": "player",
        "reply_to_post_id": None,
    })
    bio = artist.get("space_bio") or f"{artist.get('primary_genre', 'Music')} • building an empire from zero"
    primary_color = artist.get("space_primary_color") or "#00E5FF"
    # joined_week: earliest player post or 1
    earliest = await db.space_posts.find_one(
        {"artist_id": artist_id, "author_type": "player"},
        {"_id": 0, "created_week": 1},
        sort=[("created_week", 1)],
    )
    joined_week = int(earliest["created_week"]) if earliest else 1
    return {
        "id": artist_id,
        "owner_type": "player",
        "display_name": artist.get("stage_name", "Artist"),
        "handle": handle,
        "bio": bio,
        "verified": True,
        "followers": int(artist.get("fans", 0)),
        "following": follows,
        "post_count": post_count,
        "monthly_listeners": int(artist.get("monthly_listeners", 0)),
        "country": artist.get("country") or "—",
        "website": artist.get("space_website"),
        "joined_week": joined_week,
        "avatar": artist.get("space_avatar_b64"),
        "avatar_b64": artist.get("space_avatar_b64"),
        "banner": artist.get("space_banner_b64"),
        "banner_b64": artist.get("space_banner_b64"),
        "primary_color": primary_color,
        "profile_type": "player",
    }


async def _npc_profile_obj(db, artist_id: str, npc_id: str) -> Optional[Dict[str, Any]]:
    npc = await db.npc_artists.find_one({"artist_id": artist_id, "id": npc_id}, {"_id": 0})
    if not npc:
        return None
    enrich_legacy_npc(npc)
    handle = "@" + _safe_handle(npc.get("name", "artist"))
    avatar = _npc_avatar_source(npc)
    banner = _npc_banner_source(npc)
    post_count = await db.space_posts.count_documents({
        "artist_id": artist_id,
        "related_npc_id": npc_id,
        "reply_to_post_id": None,
    })
    release_count = await db.npc_releases.count_documents({
        "artist_id": artist_id,
        "npc_id": npc_id,
    })
    genre = npc.get("main_genre") or npc.get("genre") or "Music"
    npc_reality = core_reality_engine.get_npc_artist_reality_profile(npc)
    tier = str(npc_reality.get("base_tier") or "artist").title()
    return {
        "id": npc_id,
        "owner_type": "npc",
        "display_name": npc.get("name"),
        "handle": handle,
        "bio": f"{genre} • {tier}",
        "verified": True,
        "followers": int(npc.get("fanbase", 0)),
        "following": 20 + _stable_int(npc_id, 380),
        "post_count": int(post_count + release_count),
        "monthly_listeners": int(npc.get("monthly_listeners", 0)),
        "base_tier": npc_reality.get("base_tier"),
        "commercial_tier": (npc_reality.get("commercial_power") or {}).get("tier"),
        "artist_reality_contract_version": npc_reality.get("version"),
        "country": npc.get("country") or npc.get("home_market") or "—",
        "avatar": avatar,
        "avatar_url": avatar,
        "avatar_external_url": npc.get("avatar_external_url") or npc.get("avatar_url"),
        "avatar_asset": npc.get("avatar_asset"),
        "bio_image_external_url": npc.get("bio_image_external_url"),
        "banner": banner,
        "banner_url": banner,
        "banner_external_url": npc.get("banner_external_url") or npc.get("banner_url"),
        "banner_asset": npc.get("banner_asset"),
        "primary_color": (npc.get("visual_palette") or {}).get("primary", "#7B3CFF"),
        "profile_type": "npc_artist",
    }


async def get_feed(db, artist_id: str, tab: str = "foryou", limit: int = 40) -> Dict[str, Any]:
    """Return a recent, diversified Space feed.

    Importance is deliberately age-decayed so old high-priority announcements
    cannot stay pinned forever. Official festival accounts are also capped in
    the first payload to prevent the annual lineup bootstrap from flooding the
    user's home feed.
    """
    started = time.perf_counter()
    cap = max(10, min(80, int(limit or 40)))
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "week": 1}) or {}
    current_week = int(state.get("week") or 1)
    base_query: Dict[str, Any] = {
        "artist_id": artist_id,
        "reply_to_post_id": None,
        "created_week": {"$gte": max(1, current_week - 10)},
    }
    follows: List[str] = []
    if tab == "following":
        followed = await db.space_follows.find(
            {"artist_id": artist_id, "follower_id": artist_id},
            {"_id": 0, "followed_id": 1},
        ).to_list(500)
        follows = [f["followed_id"] for f in followed]
        base_query["$or"] = [
            {"author_type": "player"},
            {"author_id": {"$in": follows}},
            {"related_npc_id": {"$in": follows}},
        ] if follows else [{"author_type": "player"}]

    candidate_cap = min(320, max(cap * 5, 80))
    candidates = await db.space_posts.find(base_query, {"_id": 0}).sort([
        ("created_week", -1), ("created_at", -1)
    ]).limit(candidate_cap).to_list(candidate_cap)

    if tab == "latest":
        ranked = candidates
    else:
        def _feed_score(row: Dict[str, Any]) -> Tuple[float, int, str]:
            age = max(0, current_week - int(row.get("created_week") or current_week))
            importance = float(row.get("importance_score") or 0)
            engagement = min(3.0, (float(row.get("likes") or 0) + float(row.get("reposts") or 0) * 2.0) / 5000.0)
            return (importance - age * 2.25 + engagement, int(row.get("created_week") or 0), str(row.get("created_at") or ""))
        ranked = sorted(candidates, key=_feed_score, reverse=True)

    items: List[Dict[str, Any]] = []
    author_counts: Dict[str, int] = {}
    festival_count = 0
    for row in ranked:
        is_festival = row.get("account_type") == "festival_official"
        if is_festival and festival_count >= 2:
            continue
        author_key = str(row.get("author_id") or row.get("author_handle") or row.get("author_name") or "unknown")
        max_per_author = 2 if tab != "latest" else 4
        if author_counts.get(author_key, 0) >= max_per_author:
            continue
        items.append(row)
        author_counts[author_key] = author_counts.get(author_key, 0) + 1
        if is_festival:
            festival_count += 1
        if len(items) >= cap:
            break

    await _refresh_player_avatar_in_posts(db, artist_id, items)
    _apply_space_avatar_policy_to_posts(items)
    return {
        "items": items,
        "tab": tab,
        "follows_count": len(follows),
        "limit": cap,
        "current_week": current_week,
        "ranking_model": "space_recency_decay_diversity_v1",
        "space_agent_version": space_agent.SPACE_AGENT_VERSION,
        "performance": {"server_elapsed_ms": round((time.perf_counter() - started) * 1000, 2)},
    }


async def _refresh_player_avatar_in_posts(db, artist_id: str, posts: List[Dict[str, Any]]) -> None:
    """Overwrite author_avatar for player-authored posts with the *current*
    space_avatar_b64 so avatar edits propagate to old posts without
    duplicating the field across the collection.
    """
    if not posts:
        return
    has_player = any(p.get("author_type") == "player" and p.get("author_id") == artist_id for p in posts)
    if not has_player:
        return
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0, "space_avatar_b64": 1, "stage_name": 1}) or {}
    live_avatar = artist.get("space_avatar_b64")
    live_name = artist.get("stage_name")
    for p in posts:
        if p.get("author_type") == "player" and p.get("author_id") == artist_id:
            if live_avatar:
                p["author_avatar"] = live_avatar
            if live_name:
                p["author_name"] = live_name


async def get_explore(db, artist_id: str) -> Dict[str, Any]:
    started = time.perf_counter()
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    current_week = int(state.get("week", 1))
    cache_key = (artist_id, current_week)
    cached = _SPACE_EXPLORE_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached[0]) <= _SPACE_EXPLORE_CACHE_TTL_SECONDS:
        payload = dict(cached[1])
        payload["performance"] = {
            "server_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "cache_hit": True,
        }
        return payload

    trends = await db.space_trends.find(
        {"artist_id": artist_id, "expires_week": {"$gte": current_week}},
        {"_id": 0},
    ).sort([("intensity", -1), ("post_count", -1)]).limit(12).to_list(12)
    since = max(1, current_week - 4)
    popular_posts = await db.space_posts.find(
        {"artist_id": artist_id, "created_week": {"$gte": since}, "reply_to_post_id": None},
        {"_id": 0},
    ).sort([("likes", -1)]).limit(10).to_list(10)
    await _refresh_player_avatar_in_posts(db, artist_id, popular_posts)
    profiles = await trending_profiles(db, artist_id, current_week)
    fandoms_cursor = db.space_posts.aggregate([
        {"$match": {"artist_id": artist_id, "author_type": "fanbase", "created_week": {"$gte": since}}},
        {"$group": {
            "_id": "$author_handle",
            "name": {"$last": "$author_name"},
            "engagement": {"$sum": {"$add": ["$likes", "$reposts"]}},
            "posts": {"$sum": 1},
        }},
        {"$sort": {"engagement": -1}},
        {"$limit": 6},
    ])
    fandoms = []
    async for row in fandoms_cursor:
        if not row.get("_id"):
            continue
        fandoms.append({
            "handle": row["_id"],
            "name": row.get("name"),
            "posts": int(row.get("posts", 0)),
            "engagement": int(row.get("engagement", 0)),
        })
    payload = {
        "trends": trends,
        "popular_posts": popular_posts,
        "trending_profiles": profiles,
        "top_artists": profiles,
        "fandoms_in_motion": fandoms,
        "week": current_week,
        "space_agent_version": space_agent.SPACE_AGENT_VERSION,
        "performance": {
            "server_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "cache_hit": False,
        },
    }
    _SPACE_EXPLORE_CACHE[cache_key] = (time.monotonic(), payload)
    # Avoid unbounded growth across many temporary QA saves.
    if len(_SPACE_EXPLORE_CACHE) > 64:
        oldest = min(_SPACE_EXPLORE_CACHE.items(), key=lambda item: item[1][0])[0]
        _SPACE_EXPLORE_CACHE.pop(oldest, None)
    return payload


async def get_space_agent_status(db, artist_id: str) -> Dict[str, Any]:
    """Compact QA/debug view of Space Agent causality and repetition."""
    started = time.perf_counter()
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "week": 1}) or {}
    week = int(state.get("week", 1))
    since = max(1, week - 8)
    rows = await db.space_posts.find(
        {
            "artist_id": artist_id,
            "source": "event_generated",
            "created_week": {"$gte": since},
        },
        {
            "_id": 0,
            "id": 1,
            "source_event_id": 1,
            "source_system": 1,
            "event_fingerprint": 1,
            "reaction_family": 1,
            "reaction_scale": 1,
            "account_type": 1,
            "target_artist_id": 1,
            "space_agent_version": 1,
            "space_agent_warnings": 1,
            "body": 1,
            "related_npc_id": 1,
            "source_signals": 1,
            "created_week": 1,
        },
    ).sort([("created_week", -1)]).limit(300).to_list(300)

    by_scale: Dict[str, int] = {}
    by_family: Dict[str, int] = {}
    by_account: Dict[str, int] = {}
    fingerprint_counts: Dict[str, int] = {}
    missing_causality = 0
    warning_count = 0
    player_posts = 0
    misattributed_player_posts = 0
    exact_body_counts: Dict[str, int] = {}
    exact_body_rows: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        scale = str(row.get("reaction_scale") or "unknown")
        family = str(row.get("reaction_family") or "unknown")
        account = str(row.get("account_type") or "unknown")
        by_scale[scale] = by_scale.get(scale, 0) + 1
        by_family[family] = by_family.get(family, 0) + 1
        by_account[account] = by_account.get(account, 0) + 1
        fp = str(row.get("event_fingerprint") or "")
        if fp:
            fingerprint_counts[fp] = fingerprint_counts.get(fp, 0) + 1
        if not row.get("source_event_id") or not row.get("space_agent_version"):
            missing_causality += 1
        warning_count += len(row.get("space_agent_warnings") or [])
        body = " ".join(str(row.get("body") or "").lower().split())
        if body:
            exact_body_counts[body] = exact_body_counts.get(body, 0) + 1
            exact_body_rows.setdefault(body, []).append({
                "post_id": row.get("id"),
                "created_week": row.get("created_week"),
                "target_artist_id": row.get("target_artist_id"),
                "account_type": row.get("account_type"),
            })
        if row.get("target_artist_id") == artist_id:
            player_posts += 1
            event_kind = str((row.get("source_signals") or {}).get("event_kind") or "")
            is_npc_chart_story = bool(
                row.get("related_npc_id")
                and (
                    str(row.get("source_system") or "") == "billbowl_agent_v2"
                    or event_kind in {"chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"}
                )
            )
            if is_npc_chart_story:
                misattributed_player_posts += 1

    event_count = len(fingerprint_counts)
    event_to_reaction_ratio = round(len(rows) / max(1, event_count), 3)
    duplicate_overflow = sum(max(0, count - 4) for count in fingerprint_counts.values())
    exact_body_overflow = sum(max(0, count - 1) for count in exact_body_counts.values())
    exact_body_duplicates = [
        {
            "body": body,
            "count": len(matches),
            "rows": matches,
        }
        for body, matches in exact_body_rows.items()
        if len(matches) > 1
    ]
    exact_body_duplicates.sort(key=lambda item: (-int(item.get("count") or 0), str(item.get("body") or "")))
    memory_count = await db.space_reaction_memory.count_documents({
        "artist_id": artist_id,
        "created_week": {"$gte": since},
    })
    return {
        "space_agent_version": space_agent.SPACE_AGENT_VERSION,
        "week": week,
        "lookback_weeks": 8,
        "event_generated_posts": len(rows),
        "distinct_events": event_count,
        "event_to_reaction_ratio": event_to_reaction_ratio,
        "player_target_posts": player_posts,
        "misattributed_player_posts": misattributed_player_posts,
        "exact_body_overflow": exact_body_overflow,
        "exact_body_duplicates": exact_body_duplicates[:12],
        "reaction_memory_rows": int(memory_count),
        "missing_causality_rows": missing_causality,
        "warning_count": warning_count,
        "duplicate_event_overflow": duplicate_overflow,
        "by_scale": by_scale,
        "by_family": by_family,
        "by_account_type": by_account,
        "scores": {
            "reaction_causality_score": round(max(0.0, 100.0 - missing_causality * 12.5), 2),
            "repetition_score": round(max(0.0, 100.0 - duplicate_overflow * 10.0 - exact_body_overflow * 12.5), 2),
            "player_overexposure_score": round(max(0.0, 100.0 - max(0, player_posts - 10) * 6.0 - misattributed_player_posts * 15.0), 2),
            "account_consistency_score": round(max(0.0, 100.0 - warning_count * 5.0), 2),
        },
        "performance": {"server_elapsed_ms": round((time.perf_counter() - started) * 1000, 2)},
    }


async def get_notifications(db, artist_id: str, limit: int = 40) -> Dict[str, Any]:
    cap = max(10, min(80, int(limit or 40)))
    cursor = db.space_notifications.find({"artist_id": artist_id}, {"_id": 0}).sort([("created_at", -1)]).limit(cap)
    items = await cursor.to_list(cap)
    unread = await db.space_notifications.count_documents({"artist_id": artist_id, "read": False})
    # Mark all read on read
    await db.space_notifications.update_many({"artist_id": artist_id, "read": False}, {"$set": {"read": True}})
    return {"items": items, "unread_before": unread, "limit": cap}


async def get_profile(db, artist_id: str, profile_id: Optional[str] = None) -> Dict[str, Any]:
    started = time.perf_counter()
    is_player = (not profile_id) or profile_id == artist_id
    is_festival = False
    if is_player:
        prof = await _player_profile_obj(db, artist_id)
    else:
        festival_prof = await db.festival_profiles.find_one({"artist_id": artist_id, "id": profile_id}, {"_id": 0})
        if festival_prof:
            is_festival = True
            post_count = await db.space_posts.count_documents({"artist_id": artist_id, "author_id": profile_id, "reply_to_post_id": None})
            prof = {
                **festival_prof,
                "avatar": festival_prof.get("avatar") or festival_prof.get("avatar_b64"),
                "banner": festival_prof.get("banner") or festival_prof.get("banner_b64"),
                "following": int(festival_prof.get("following") or 0),
                "post_count": int(post_count),
                "joined_week": int(festival_prof.get("joined_week") or 1),
                "website": festival_prof.get("website") or "",
            }
        else:
            prof = await _npc_profile_obj(db, artist_id, profile_id)
        if not prof:
            return {"profile": None, "posts": [], "replies": [], "media": [], "releases": []}

    # Posts authored by this profile
    if is_player:
        author_filter = {"author_type": "player", "author_id": artist_id}
    elif is_festival:
        author_filter = {"author_id": profile_id, "account_type": "festival_official"}
    else:
        # NPC profiles show the direct artist posts plus the public conversation
        # attached to that NPC, so the profile feels alive even before a full
        # NPC-owned timeline system exists.
        author_filter = {"related_npc_id": profile_id}

    posts = await db.space_posts.find(
        {"artist_id": artist_id, **author_filter, "reply_to_post_id": None},
        {"_id": 0},
    ).sort([("created_at", -1)]).limit(30).to_list(30)
    replies = await db.space_posts.find(
        {"artist_id": artist_id, **author_filter, "reply_to_post_id": {"$ne": None}},
        {"_id": 0},
    ).sort([("created_at", -1)]).limit(20).to_list(20)
    media = [p for p in posts if p.get("attached_music_card") or p.get("media")][:18]

    if is_player:
        await _refresh_player_avatar_in_posts(db, artist_id, posts + replies)

    # Releases tab
    if is_player:
        releases = await db.releases.find(
            {"artist_id": artist_id, "status": "released"}, {"_id": 0},
        ).sort([("release_week", -1)]).limit(20).to_list(20)
    elif is_festival:
        releases = []
    else:
        releases = await db.npc_releases.find(
            {"artist_id": artist_id, "npc_id": profile_id}, {"_id": 0},
        ).sort([("release_week", -1)]).limit(20).to_list(20)

    follows_back = False
    if not is_player:
        f = await db.space_follows.find_one({
            "artist_id": artist_id, "follower_id": artist_id, "followed_id": profile_id,
        }, {"_id": 0})
        follows_back = bool(f)

    return {
        "profile": prof,
        "posts": posts,
        "replies": replies,
        "media": media,
        "releases": releases,
        "is_following": follows_back,
        "is_self": is_player,
        "space_agent_version": space_agent.SPACE_AGENT_VERSION,
        "performance": {"server_elapsed_ms": round((time.perf_counter() - started) * 1000, 2)},
    }


# ---------------------------------------------------------------------------
# WRITE ENDPOINTS
# ---------------------------------------------------------------------------
async def create_player_post(db, *, artist_id: str, body: str,
                             related_song_id: Optional[str] = None,
                             related_release_id: Optional[str] = None,
                             tone: Optional[str] = None,
                             image_b64: Optional[str] = None) -> Dict[str, Any]:
    body = (body or "").strip()
    if not body and not image_b64:
        raise ValueError("Não pode postar vazio.")
    if len(body) > 280:
        body = body[:280]

    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    handle = "@" + (artist.get("space_handle") or _safe_handle(artist.get("stage_name", "user")))

    music_card = None
    if related_release_id or related_song_id:
        music_card = await _resolve_music_card(
            db, artist_id=artist_id,
            release_id=related_release_id, song_id=related_song_id,
        )

    # Extract hashtags from body
    hashtags = [w for w in body.split() if w.startswith("#") and len(w) > 1]

    post = await _insert_post(
        db, artist_id=artist_id,
        author_type="player", author_id=artist_id,
        author_name=artist.get("stage_name", "Artist"),
        author_handle=handle, body=body,
        created_week=int(state.get("week", 1)),
        source="player_manual",
        related_song_id=related_song_id,
        related_release_id=related_release_id,
        attached_music_card=music_card,
        sentiment="positive" if tone == "hype" else ("mixed" if tone == "tease" else "neutral"),
        hashtags=hashtags,
        importance_score=4 if (music_card or image_b64) else 2,
        author_verified=True,
        author_avatar=artist.get("space_avatar_b64"),
        image_b64=image_b64,
    )

    # Bump trends for hashtags used by the player
    for tag in hashtags[:3]:
        await _bump_trend(
            db, artist_id=artist_id, hashtag=tag,
            category="Music", created_week=post["created_week"],
            intensity=2, related_artist_id=artist_id,
            related_song_id=related_song_id,
        )

    # Auto-generate a couple of organic reactions from fans/critics in the same week
    await _spawn_organic_reactions(
        db,
        artist_id=artist_id,
        post=post,
        artist_name=artist.get("stage_name", ""),
        fans=int(artist.get("fans", 0) or 0),
        monthly_listeners=int(artist.get("monthly_listeners", 0) or 0),
    )

    # Small awareness boost: tiny hype bump if music was attached
    if music_card:
        await db.artists.update_one(
            {"id": artist_id},
            {"$set": {"hype": min(100, int(artist.get("hype", 0) or 0) + 1)}},
        )

    return post


async def _spawn_organic_reactions(db, *, artist_id: str, post: Dict[str, Any], artist_name: str,
                                   fans: int = 0, monthly_listeners: int = 0) -> None:
    """Spawn 1-3 fan/critic replies right after a manual player post.

    Early saves get generic fans/media first. The player fanbase account appears
    only after a real audience exists.
    """
    n = random.randint(1, 3)
    pool = ["fan", "fan", "fan", "chart_account", "critic"]
    if space_social_logic.player_fanbase_unlocked(
        fans=fans, monthly_listeners=monthly_listeners,
        current_week=int(post.get("created_week", 1)), kind="player_manual",
    ):
        pool.append("fanbase")
    used = random.sample(pool, k=min(n, len(pool)))
    fans_hint = 200
    for at in used:
        if at == "fan":
            an, ah = _pick_fan_account()
            verified = False
            body = random.choice([
                "this is exactly what we needed today.",
                "the vision is clear and i'm here for it.",
                "no notes honestly.",
                "okay this slaps",
                "we're so back",
            ])
        elif at == "fanbase":
            an, ah = _pick_fanbase_for(artist_name)
            verified = False
            attached_title = (post.get("attached_music_card") or {}).get("title")
            body = f"EVERYBODY STREAM. {attached_title}" if attached_title else "we move."
        elif at == "chart_account":
            an, ah = _pick_account(CHART_ACCOUNTS)
            verified = True
            body = f"{artist_name}: monitoring social engagement post-announcement."
        else:
            an, ah = _pick_account(CRITIC_ACCOUNTS)
            verified = True
            body = random.choice([
                "interesting framing. let's see the follow-through.",
                "rollout is starting to take shape.",
            ])
        await _insert_post(
            db, artist_id=artist_id,
            author_type=at, author_id=f"sim_{at}_{ah}",
            author_name=an, author_handle="@" + ah,
            body=body, created_week=post["created_week"],
            source="fan_reaction", reply_to_post_id=post["id"],
            target_artist_id=artist_id, target_artist_name=artist_name,
            account_type=space_social_logic.account_type_for_author(at, player_event=True, target_is_player=True),
            sentiment="positive", importance_score=1,
            author_verified=verified,
            metrics=_post_metrics(author_type=at, importance=1, artist_size_hint=fans_hint),
        )


async def like_post(db, *, artist_id: str, post_id: str) -> Dict[str, Any]:
    inter = await db.space_post_interactions.find_one(
        {"artist_id": artist_id, "post_id": post_id, "kind": "like"}, {"_id": 0},
    )
    if inter:
        # Toggle off
        await db.space_post_interactions.delete_one({"id": inter["id"]})
        await db.space_posts.update_one({"id": post_id}, {"$inc": {"likes": -1}})
        return {"liked": False}
    await db.space_post_interactions.insert_one({
        "id": str(uuid.uuid4()), "artist_id": artist_id, "post_id": post_id,
        "kind": "like", "created_at": now_utc_iso(),
    })
    await db.space_posts.update_one({"id": post_id}, {"$inc": {"likes": 1}})
    # Notify post owner if they're the player
    post = await db.space_posts.find_one({"id": post_id}, {"_id": 0})
    if post and post.get("author_type") == "player" and post["author_id"] != artist_id:
        # Cross-save liking — not applicable in single-save UX, skip
        pass
    return {"liked": True}


async def repost(db, *, artist_id: str, post_id: str) -> Dict[str, Any]:
    inter = await db.space_post_interactions.find_one(
        {"artist_id": artist_id, "post_id": post_id, "kind": "repost"}, {"_id": 0},
    )
    if inter:
        await db.space_post_interactions.delete_one({"id": inter["id"]})
        await db.space_posts.update_one({"id": post_id}, {"$inc": {"reposts": -1}})
        return {"reposted": False}
    await db.space_post_interactions.insert_one({
        "id": str(uuid.uuid4()), "artist_id": artist_id, "post_id": post_id,
        "kind": "repost", "created_at": now_utc_iso(),
    })
    await db.space_posts.update_one({"id": post_id}, {"$inc": {"reposts": 1}})
    return {"reposted": True}


async def reply_to_post(db, *, artist_id: str, post_id: str, body: str) -> Dict[str, Any]:
    body = (body or "").strip()
    if not body:
        raise ValueError("Resposta vazia.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    handle = "@" + (artist.get("space_handle") or _safe_handle(artist.get("stage_name", "user")))
    parent = await db.space_posts.find_one({"id": post_id}, {"_id": 0})
    if not parent:
        raise ValueError("Post não encontrado.")
    reply = await _insert_post(
        db, artist_id=artist_id,
        author_type="player", author_id=artist_id,
        author_name=artist.get("stage_name", "Artist"),
        author_handle=handle, body=body,
        created_week=int(state.get("week", 1)),
        source="player_manual", reply_to_post_id=post_id,
        sentiment="neutral", importance_score=1,
        author_verified=True,
    )
    await db.space_posts.update_one({"id": post_id}, {"$inc": {"comments": 1}})
    return reply


async def quote_post(db, *, artist_id: str, post_id: str, body: str) -> Dict[str, Any]:
    body = (body or "").strip()
    if not body:
        raise ValueError("Quote vazio.")
    parent = await db.space_posts.find_one({"id": post_id}, {"_id": 0})
    if not parent:
        raise ValueError("Post não encontrado.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    handle = "@" + (artist.get("space_handle") or _safe_handle(artist.get("stage_name", "user")))
    quote = await _insert_post(
        db, artist_id=artist_id,
        author_type="player", author_id=artist_id,
        author_name=artist.get("stage_name", "Artist"),
        author_handle=handle, body=body,
        created_week=int(state.get("week", 1)),
        source="player_manual", quote_of_post_id=post_id,
        sentiment="neutral", importance_score=2,
        author_verified=True,
    )
    return quote


async def get_post_thread(db, *, artist_id: str, post_id: str) -> Dict[str, Any]:
    post = await db.space_posts.find_one({"id": post_id, "artist_id": artist_id}, {"_id": 0})
    if not post:
        raise ValueError("Post não encontrado.")
    replies = await db.space_posts.find(
        {"artist_id": artist_id, "reply_to_post_id": post_id}, {"_id": 0},
    ).sort([("created_at", 1)]).to_list(60)
    quoted = None
    if post.get("quote_of_post_id"):
        quoted = await db.space_posts.find_one({"id": post["quote_of_post_id"]}, {"_id": 0})
    combined = [post] + list(replies) + ([quoted] if quoted else [])
    await _refresh_player_avatar_in_posts(db, artist_id, combined)
    return {"post": post, "replies": replies, "quoted": quoted}


async def follow_profile(db, *, artist_id: str, profile_id: str) -> Dict[str, Any]:
    """Toggle follow of an NPC profile."""
    existing = await db.space_follows.find_one(
        {"artist_id": artist_id, "follower_id": artist_id, "followed_id": profile_id}, {"_id": 0},
    )
    if existing:
        await db.space_follows.delete_one({"id": existing["id"]})
        return {"following": False}
    await db.space_follows.insert_one({
        "id": str(uuid.uuid4()), "artist_id": artist_id,
        "follower_id": artist_id, "followed_id": profile_id,
        "created_at": now_utc_iso(),
    })
    return {"following": True}


# ---------------------------------------------------------------------------
# COMPOSER SUPPORT — what can the player attach?
# ---------------------------------------------------------------------------
async def list_attachable_releases(db, artist_id: str) -> List[Dict[str, Any]]:
    rels = await db.releases.find(
        {"artist_id": artist_id, "status": {"$in": ["released", "scheduled"]}}, {"_id": 0},
    ).sort([("release_week", -1)]).limit(40).to_list(40)
    out: List[Dict[str, Any]] = []
    for r in rels:
        out.append({
            "kind": "release", "id": r["id"], "title": r["title"],
            "type": r["release_type"], "status": r["status"],
            **cover_resolver.resolve_cover_payload(
                r, fallback_genre=r.get("genre"), build_template=streamify_world_v1.build_template_cover,
            ),
            "release_week": r.get("release_week"),
        })
    return out


async def list_attachable_songs(db, artist_id: str) -> List[Dict[str, Any]]:
    songs = await db.songs.find(
        {"artist_id": artist_id, "is_deleted": False, "stage": {"$in": ["recorded", "released"]}},
        {"_id": 0},
    ).sort([("created_week", -1)]).limit(20).to_list(20)
    out: List[Dict[str, Any]] = []
    for s in songs:
        feats = s.get("featured_artists") or []
        rel = await db.releases.find_one(
            {"artist_id": artist_id, "tracks.song_id": s["id"], "status": {"$in": ["released", "scheduled"]}},
            {"_id": 0, "cover_b64": 1, "cover_color": 1, "cover_template": 1, "cover_image_url": 1, "cover_asset": 1},
        )
        out.append({
            "kind": "song", "id": s["id"], "title": s["title"],
            "stage": s["stage"], "featured_artists": [f.get("npc_name") for f in feats],
            **(cover_resolver.resolve_cover_payload(
                (rel or {}), track=s, fallback_genre=(rel or {}).get("genre"),
                build_template=streamify_world_v1.build_template_cover,
            ) if rel else {}),
        })
    return out


# ---------------------------------------------------------------------------
# PROMOTION TIERS — Promoted Posts V1
# ---------------------------------------------------------------------------
PROMOTION_TIERS: Dict[str, Dict[str, Any]] = {
    "small": {
        "id": "small", "label": "Pequeno boost", "cost": 2000,
        "view_multiplier": 6.0, "engagement_multiplier": 2.0,
        "awareness_gain": 4, "max_trend_chance": 0.05,
    },
    "standard": {
        "id": "standard", "label": "Boost padrão", "cost": 10000,
        "view_multiplier": 14.0, "engagement_multiplier": 3.5,
        "awareness_gain": 12, "max_trend_chance": 0.18,
    },
    "major": {
        "id": "major", "label": "Boost grande", "cost": 40000,
        "view_multiplier": 30.0, "engagement_multiplier": 6.0,
        "awareness_gain": 28, "max_trend_chance": 0.40,
    },
}

# Costs come from the canonical economy catalog; social reach formulas remain
# owned by Space.
_SPACE_TIER_PRICING = economy_catalog.pricing_value(("space_boost", "tiers"), {}) or {}
for _tier_id, _pricing in _SPACE_TIER_PRICING.items():
    if _tier_id in PROMOTION_TIERS and isinstance(_pricing, dict):
        PROMOTION_TIERS[_tier_id]["cost"] = int(_pricing.get("cost", PROMOTION_TIERS[_tier_id]["cost"]))


async def promote_post(
    db, *, artist_id: str, post_id: str, tier: str, request_id: Optional[str] = None
) -> Dict[str, Any]:
    """Spend money to boost a player post through a retry-safe F5B saga."""
    if tier not in PROMOTION_TIERS:
        raise ValueError("Tier de impulsionamento inválido.")
    tier_cfg = PROMOTION_TIERS[tier]

    post = await db.space_posts.find_one({"id": post_id, "artist_id": artist_id}, {"_id": 0})
    if not post:
        raise ValueError("Post não encontrado.")
    if post.get("author_type") != "player":
        raise ValueError("Você só pode impulsionar seus próprios posts.")
    if post.get("reply_to_post_id"):
        raise ValueError("Não é possível impulsionar respostas.")

    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    balance = float(state.get("money", 0))
    cost = int(tier_cfg["cost"])

    prev_boosts = int(post.get("promoted_boost_count", 0))
    pending = post.get("promotion_pending") if isinstance(post.get("promotion_pending"), dict) else None
    if pending and pending.get("tier") == tier and pending.get("status") != "completed":
        operation_id = str(pending.get("request_id") or "")
    else:
        explicit = str(request_id or "").strip()
        operation_id = explicit[:96] if explicit else hashlib.sha256(
            f"space-boost|{artist_id}|{post_id}|{tier}|{prev_boosts}".encode("utf-8")
        ).hexdigest()[:24]

    # Explicit retries of a completed request are a pure replay. Legacy clients
    # without request_id naturally get a new id after promoted_boost_count rises.
    completed = next(
        (
            row for row in (post.get("promoted_history") or [])
            if isinstance(row, dict) and str(row.get("request_id") or "") == operation_id
        ),
        None,
    )
    if completed:
        fresh_state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "money": 1}) or state
        return {
            "ok": True,
            "replayed": True,
            "tier": tier,
            "cost": int(completed.get("cost") or cost),
            "views_gained": int(completed.get("views_gained") or 0),
            "likes_gained": int(completed.get("likes_gained") or 0),
            "reposts_gained": int(completed.get("reposts_gained") or 0),
            "awareness_gained": int(completed.get("awareness_gained") or 0),
            "diminish_factor": float(completed.get("diminish") or 1.0),
            "request_id": operation_id,
            "balance_after": float(fresh_state.get("money", 0)),
            "post": post,
        }

    if balance < cost and not pending:
        raise ValueError(f"Saldo insuficiente. Precisa de ${cost:,} para esse boost.")

    if pending and str(pending.get("request_id") or "") == operation_id:
        op = dict(pending)
    else:
        diminish = max(0.35, 0.7 ** prev_boosts)
        view_mult = tier_cfg["view_multiplier"] * diminish
        eng_mult = tier_cfg["engagement_multiplier"] * diminish
        rng = random.Random(int(hashlib.sha256(operation_id.encode("utf-8")).hexdigest()[:16], 16))
        base_views = max(int(post.get("views", 200)), 200)
        extra_views = int(base_views * (view_mult - 1.0))
        extra_likes = int((post.get("likes", 0) or 0) * (eng_mult - 1.0) * rng.uniform(0.6, 1.4))
        extra_reposts = int((post.get("reposts", 0) or 0) * (eng_mult - 1.0) * rng.uniform(0.5, 1.2))
        extra_comments = int((post.get("comments", 0) or 0) * (eng_mult - 1.0) * rng.uniform(0.5, 1.2))
        extra_likes = max(extra_likes, int(50 * diminish))
        extra_reposts = max(extra_reposts, int(15 * diminish))
        extra_comments = max(extra_comments, int(8 * diminish))
        awareness_gain = int(tier_cfg["awareness_gain"] * diminish)
        op = {
            "request_id": operation_id,
            "status": "prepared",
            "tier": tier,
            "cost": cost,
            "previous_boosts": prev_boosts,
            "diminish": round(diminish, 3),
            "views_gained": extra_views,
            "likes_gained": extra_likes,
            "reposts_gained": extra_reposts,
            "comments_gained": extra_comments,
            "awareness_gained": awareness_gain,
            "trend_roll": rng.random(),
            "attached_music_card": dict(post.get("attached_music_card") or {}),
            "prepared_week": int(state.get("week", 1)),
            "integrity_version": "3.0D5.5F5B",
        }
        await db.space_posts.update_one(
            {"id": post_id, "artist_id": artist_id},
            {"$set": {"promotion_pending": op}},
        )

    economy_service.bind_db(db)
    try:
        tx = await economy_service.apply_transaction(
            artist_id,
            int(state.get("week", 1)),
            "expense",
            cost,
            f"Impulsionar post · {tier_cfg['label']}",
            category="promoted_post",
            related_post_id=post_id,
            metadata={
                "source_system": "space",
                "tier": tier,
                "diminish": op["diminish"],
                "previous_boosts": int(op["previous_boosts"]),
                "request_id": operation_id,
                "integrity_version": "3.0D5.5F5B",
            },
            idempotency_key=f"space-boost:{artist_id}:{post_id}:{operation_id}",
            domain="social",
            action="promote_post",
        )
    except economy_service.InsufficientFunds as exc:
        await db.space_posts.update_one(
            {"id": post_id, "promotion_pending.request_id": operation_id},
            {"$unset": {"promotion_pending": ""}},
        )
        raise ValueError(str(exc))

    promo_meta = {
        "request_id": operation_id,
        "tier": tier,
        "cost": cost,
        "boosted_week": int(op.get("prepared_week") or state.get("week", 1)),
        "views_gained": int(op["views_gained"]),
        "likes_gained": int(op["likes_gained"]),
        "reposts_gained": int(op["reposts_gained"]),
        "awareness_gained": int(op["awareness_gained"]),
        "diminish": float(op["diminish"]),
        "economy_transaction_id": tx.get("id"),
        "integrity_version": "3.0D5.5F5B",
    }
    await db.space_posts.update_one(
        {"id": post_id, "promoted_request_ids": {"$ne": operation_id}},
        {
            "$inc": {
                "views": int(op["views_gained"]),
                "likes": int(op["likes_gained"]),
                "reposts": int(op["reposts_gained"]),
                "comments": int(op["comments_gained"]),
                "promoted_total_spend": cost,
                "promoted_boost_count": 1,
                "promoted_views_gained": int(op["views_gained"]),
                "promoted_awareness_gained": int(op["awareness_gained"]),
            },
            "$set": {"promoted": True},
            "$push": {"promoted_history": promo_meta},
            "$addToSet": {"promoted_request_ids": operation_id},
        },
    )

    # Attached music effects have their own marker. A retry can therefore repair
    # a release/song effect that failed after the post itself had already updated.
    card = dict(op.get("attached_music_card") or {})
    if card and card.get("id"):
        marker_filter = {"space_promotion_request_ids": {"$ne": operation_id}}
        if card.get("kind") == "release":
            await db.releases.update_one(
                {"id": card["id"], **marker_filter},
                {
                    "$inc": {
                        "awareness": int(op["awareness_gained"]),
                        "space_buzz": int(op["awareness_gained"]),
                        "space_reach": int(int(op["views_gained"]) * 0.62),
                        "space_promotion_spend": cost,
                        "promoted_post_count": 1,
                    },
                    "$addToSet": {"space_promotion_request_ids": operation_id},
                },
            )
        elif card.get("kind") == "song":
            await db.songs.update_one(
                {"id": card["id"], **marker_filter},
                {
                    "$inc": {"space_awareness": int(op["awareness_gained"])},
                    "$addToSet": {"space_promotion_request_ids": operation_id},
                },
            )

    await db.space_posts.update_one(
        {"id": post_id, "promotion_pending.request_id": operation_id},
        {
            "$set": {
                "promotion_pending.status": "completed",
                "promotion_pending.economy_transaction_id": tx.get("id"),
                "last_promotion_request_id": operation_id,
            },
        },
    )
    final_post = await db.space_posts.find_one({"id": post_id}, {"_id": 0}) or post
    new_views = int(final_post.get("views") or 0)

    # Notifications/trends are narrative derivatives. Never let a transient
    # failure here turn an already reconciled cash/effect operation into an HTTP
    # failure that encourages another purchase.
    try:
        await _add_notification(
            db, artist_id=artist_id,
            notification_type="post_viral",
            body=f"Seu post impulsionado alcançou {new_views:,} visualizações.",
            created_week=int(state.get("week", 1)),
            related_post_id=post_id, importance_score=3,
        )
        if float(op.get("trend_roll") or 1.0) < tier_cfg["max_trend_chance"] * float(op["diminish"]) and post.get("hashtags"):
            for tag in (post.get("hashtags") or [])[:1]:
                await _bump_trend(
                    db, artist_id=artist_id, hashtag=tag,
                    category="PromotedBuzz", created_week=int(state.get("week", 1)),
                    intensity=3, related_artist_id=artist_id,
                )
            await _add_notification(
                db, artist_id=artist_id,
                notification_type="hashtag_trending",
                body=f"{post['hashtags'][0]} está bombando após seu boost.",
                created_week=int(state.get("week", 1)),
                importance_score=4,
            )
    except Exception:
        pass

    fresh_state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "money": 1}) or state
    return {
        "ok": True,
        "replayed": False,
        "tier": tier,
        "cost": cost,
        "views_gained": int(op["views_gained"]),
        "likes_gained": int(op["likes_gained"]),
        "reposts_gained": int(op["reposts_gained"]),
        "awareness_gained": int(op["awareness_gained"]),
        "diminish_factor": float(op["diminish"]),
        "request_id": operation_id,
        "balance_after": float(fresh_state.get("money", 0)),
        "post": final_post,
    }


async def delete_player_post(db, *, artist_id: str, post_id: str) -> Dict[str, Any]:
    post = await db.space_posts.find_one({"id": post_id, "artist_id": artist_id}, {"_id": 0})
    if not post:
        raise ValueError("Post não encontrado.")
    if post.get("author_type") != "player":
        raise ValueError("Você só pode apagar seus próprios posts.")
    await db.space_posts.delete_one({"id": post_id})
    await db.space_posts.delete_many({"reply_to_post_id": post_id, "artist_id": artist_id})
    await db.space_post_interactions.delete_many({"post_id": post_id})
    return {"ok": True}


async def update_player_profile(db, *, artist_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Edit display_name (stage_name), handle, bio, country, primary_color, banner_color.
    Only updates fields that come in payload, never wipes data with blanks."""
    artist_patch: Dict[str, Any] = {}
    if isinstance(payload.get("display_name"), str) and payload["display_name"].strip():
        artist_patch["stage_name"] = payload["display_name"].strip()[:40]
    if isinstance(payload.get("bio"), str):
        artist_patch["space_bio"] = payload["bio"].strip()[:200]
    if isinstance(payload.get("country"), str) and payload["country"].strip():
        artist_patch["country"] = payload["country"].strip()[:30]
    if isinstance(payload.get("primary_color"), str) and payload["primary_color"].startswith("#"):
        artist_patch["space_primary_color"] = payload["primary_color"][:9]
    if isinstance(payload.get("website"), str):
        artist_patch["space_website"] = payload["website"].strip()[:120]
    if isinstance(payload.get("handle"), str) and payload["handle"].strip():
        clean = _safe_handle(payload["handle"])
        if clean:
            artist_patch["space_handle"] = clean[:24]
    if isinstance(payload.get("avatar_b64"), str):
        avatar_b64 = payload["avatar_b64"].strip()
        if avatar_b64:
            artist_patch["space_avatar_b64"] = avatar_b64
    if isinstance(payload.get("banner_b64"), str):
        banner_b64 = payload["banner_b64"].strip()
        if banner_b64:
            artist_patch["space_banner_b64"] = banner_b64
    if artist_patch:
        await db.artists.update_one({"id": artist_id}, {"$set": artist_patch})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    return {"ok": True, "artist": {k: v for k, v in artist.items() if k != "_id"}}


# ---------------------------------------------------------------------------
# SEARCH
# ---------------------------------------------------------------------------
async def search_space(db, artist_id: str, query: str) -> Dict[str, Any]:
    q = (query or "").strip()
    if len(q) < 2:
        return {"query": q, "posts": [], "profiles": [], "hashtags": []}
    rex = {"$regex": q, "$options": "i"}
    posts_cur = db.space_posts.find(
        {"artist_id": artist_id, "$or": [{"body": rex}, {"author_name": rex}, {"author_handle": rex}, {"hashtags": rex}]},
        {"_id": 0},
    ).sort([("likes", -1)]).limit(20)
    posts = await posts_cur.to_list(20)
    await _refresh_player_avatar_in_posts(db, artist_id, posts)

    # Profile search: NPCs + simulated accounts that have posted recently
    npcs = await db.npc_artists.find(
        {"artist_id": artist_id, "$or": [{"name": rex}]},
        {"_id": 0},
    ).limit(15).to_list(15)
    profiles: List[Dict[str, Any]] = []
    for n in npcs:
        enrich_legacy_npc(n)
        profiles.append({
            "id": n["id"], "profile_type": "npc_artist",
            "display_name": n["name"], "handle": "@" + _safe_handle(n["name"]),
            "subtitle": f"{n.get('main_genre')} · {n.get('career_tier', 'artist')}",
            "verified": True,
            "followers": int(n.get("fanbase", 0)),
            "color": (n.get("visual_palette") or {}).get("primary", "#7B3CFF"),
            "avatar_url": _npc_avatar_source(n),
            "avatar_external_url": n.get("avatar_external_url") or n.get("avatar_url"),
            "bio_image_external_url": n.get("bio_image_external_url"),
        })
    # Simulated accounts: pull distinct author_name/handle from posts matching
    sim_cursor = db.space_posts.find(
        {"artist_id": artist_id,
         "author_type": {"$in": ["fanbase", "chart_account", "critic", "insider", "pop_culture", "system"]},
         "$or": [{"author_name": rex}, {"author_handle": rex}]},
        {"_id": 0, "author_id": 1, "author_name": 1, "author_handle": 1, "author_type": 1, "author_verified": 1},
    ).limit(60)
    seen_handles = set()
    async for sp in sim_cursor:
        h = sp.get("author_handle")
        if h and h not in seen_handles:
            seen_handles.add(h)
            profiles.append({
                "id": sp.get("author_id"), "profile_type": sp.get("author_type"),
                "display_name": sp.get("author_name"),
                "handle": h,
                "subtitle": _profile_type_label(sp.get("author_type")),
                "verified": bool(sp.get("author_verified")),
                "followers": None,
                "color": _color_for_type(sp.get("author_type")),
            })
            if len(profiles) >= 30:
                break

    # Hashtags
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week", 1))
    trends = await db.space_trends.find(
        {"artist_id": artist_id, "hashtag": rex, "expires_week": {"$gte": week - 4}},
        {"_id": 0},
    ).sort([("post_count", -1)]).limit(15).to_list(15)

    return {"query": q, "posts": posts, "profiles": profiles, "hashtags": trends}


def _profile_type_label(t: Optional[str]) -> str:
    return {
        "npc_artist": "Artista",
        "fanbase": "Fanbase",
        "chart_account": "Chart Account",
        "critic": "Crítico",
        "insider": "Industry Insider",
        "pop_culture": "Cultura Pop",
        "system": "Conta oficial",
        "fan": "Fã",
    }.get(t or "", "Conta")


def _color_for_type(t: Optional[str]) -> str:
    return {
        "fanbase": "#FF6B35",
        "chart_account": "#FFB400",
        "critic": "#34C759",
        "insider": "#A855F7",
        "pop_culture": "#FF3D8A",
        "system": "#1DA1F2",
        "npc_artist": "#E100FF",
        "fan": "#00E5FF",
    }.get(t or "", "#7B3CFF")


# ---------------------------------------------------------------------------
# TRENDING PROFILES — replaces "Artistas em alta"
# ---------------------------------------------------------------------------
async def trending_profiles(db, artist_id: str, current_week: int) -> List[Dict[str, Any]]:
    """Mix NPCs + simulated accounts (fanbases, charts, critics, insiders, pop culture)."""
    out: List[Dict[str, Any]] = []
    # 1) Top NPCs (real/fictional artists). Use the whole roster, not the
    # first slice, and blend long-term fame with recent Space engagement.
    since = max(1, current_week - 4)
    recent_npc_buzz: Dict[str, Dict[str, int]] = {}
    buzz_rows = await db.space_posts.aggregate([
        {"$match": {"artist_id": artist_id, "created_week": {"$gte": since}, "related_npc_id": {"$ne": None}}},
        {"$group": {
            "_id": "$related_npc_id",
            "engagement": {"$sum": {"$add": ["$likes", "$reposts", "$comments"]}},
            "posts": {"$sum": 1},
        }},
        {"$limit": 300},
    ]).to_list(300)
    for r in buzz_rows:
        if r.get("_id"):
            recent_npc_buzz[str(r["_id"])] = {
                "engagement": int(r.get("engagement", 0)),
                "posts": int(r.get("posts", 0)),
            }

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(300)
    scored = []
    for n in npcs:
        enrich_legacy_npc(n)
        buzz = recent_npc_buzz.get(str(n.get("id")), {})
        score = int(
            n.get("fanbase", 0) * 0.55
            + n.get("monthly_listeners", 0) * 0.18
            + n.get("hype", 50) * 45000
            + buzz.get("engagement", 0) * 1.4
            + buzz.get("posts", 0) * 200000
        )
        scored.append((score, n, buzz))
    scored.sort(key=lambda x: -x[0])
    for _score, n, buzz in scored[:6]:
        out.append({
            "id": n["id"],
            "profile_type": "npc_artist",
            "type_label": "Artista",
            "display_name": n["name"],
            "handle": "@" + _safe_handle(n["name"]),
            "subtitle": f"{n.get('main_genre')} · {n.get('career_tier', 'artist').title()}",
            "followers": int(n.get("fanbase", 0)),
            "verified": True,
            "color": (n.get("visual_palette") or {}).get("primary", "#7B3CFF"),
            "avatar_url": _npc_avatar_source(n),
            "avatar_external_url": n.get("avatar_external_url") or n.get("avatar_url"),
            "bio_image_external_url": n.get("bio_image_external_url"),
            "reason": (
                f"{buzz.get('posts', 0)} posts em alta"
                if buzz.get("posts")
                else f"Hype {int(n.get('hype', 50))} · {n.get('career_tier', 'mid').title()} tier"
            ),
        })

    # 2) Simulated accounts surfaced from recent post activity
    pipeline = [
        {"$match": {"artist_id": artist_id, "created_week": {"$gte": since},
                    "author_type": {"$in": ["fanbase", "chart_account", "critic", "insider", "pop_culture", "system"]}}},
        {"$group": {
            "_id": "$author_handle",
            "name": {"$last": "$author_name"},
            "type": {"$last": "$author_type"},
            "verified": {"$last": "$author_verified"},
            "engagement": {"$sum": {"$add": ["$likes", "$reposts"]}},
            "posts": {"$sum": 1},
        }},
        {"$sort": {"engagement": -1}},
        {"$limit": 8},
    ]
    rows = await db.space_posts.aggregate(pipeline).to_list(8)
    for r in rows:
        t = r.get("type")
        if not r.get("_id"):
            continue
        out.append({
            "id": r["_id"],
            "profile_type": t,
            "type_label": _profile_type_label(t),
            "display_name": r.get("name"),
            "handle": r["_id"],
            "subtitle": _profile_type_label(t),
            "followers": int(r.get("engagement", 0)) // 10 + 500,
            "verified": bool(r.get("verified")),
            "color": _color_for_type(t),
            "reason": f"{r.get('posts', 0)} posts em alta",
        })
    return out[:14]
async def ensure_indexes(db) -> None:
    # Feed / latest / following read paths.
    await db.space_posts.create_index([("artist_id", 1), ("created_at", -1)])
    await db.space_posts.create_index([("artist_id", 1), ("reply_to_post_id", 1), ("importance_score", -1), ("created_at", -1)])
    await db.space_posts.create_index([("artist_id", 1), ("created_week", -1), ("likes", -1)])
    await db.space_posts.create_index([("artist_id", 1), ("author_type", 1), ("created_week", -1)])
    await db.space_posts.create_index([("artist_id", 1), ("source_event_id", 1)])
    await db.space_posts.create_index([("artist_id", 1), ("event_fingerprint", 1)])
    await db.space_posts.create_index([("artist_id", 1), ("reply_to_post_id", 1)])
    await db.space_posts.create_index([("artist_id", 1), ("author_type", 1)])
    await db.space_posts.create_index([("artist_id", 1), ("related_npc_id", 1)])
    await db.space_notifications.create_index([("artist_id", 1), ("created_at", -1)])
    await db.space_notifications.create_index([("artist_id", 1), ("read", 1), ("created_at", -1)])
    await db.space_trends.create_index([("artist_id", 1), ("expires_week", 1), ("intensity", -1)])
    await db.space_follows.create_index([("artist_id", 1), ("follower_id", 1), ("followed_id", 1)], unique=True)
    await db.space_post_interactions.create_index(
        [("artist_id", 1), ("post_id", 1), ("kind", 1)], unique=True,
    )
    await db.space_reaction_memory.create_index(
        [("artist_id", 1), ("memory_key", 1)], unique=True,
    )
    await db.space_reaction_memory.create_index(
        [("artist_id", 1), ("target_artist_id", 1), ("created_week", -1)],
    )
    await db.space_reaction_memory.create_index(
        [("artist_id", 1), ("cooldown_until", 1)],
    )
    await db.event_logs.create_index([("artist_id", 1), ("event_key", 1)])
