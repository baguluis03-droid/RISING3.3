"""Space Social Logic helpers.

This module keeps the social-brain rules out of server.py and keeps
space_module.py from becoming a pile of one-off conditions.  It is intentionally
rule-based: no external AI/API is needed for these decisions.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

PLAYER_FANBASE_MIN_FANS = 15_000
PLAYER_FANBASE_MIN_LISTENERS = 75_000
PLAYER_FANBASE_MAJOR_MOMENT_MIN_FANS = 5_000

MEDIA_AUTHOR_TYPES = {"chart_account", "critic", "insider", "pop_culture", "system"}
GENERIC_FAN_AUTHOR_TYPES = {"fan"}
FANPAGE_AUTHOR_TYPES = {"fanbase"}


def account_type_for_author(author_type: str, *, player_event: bool, target_is_player: bool) -> str:
    """Return the normalized account type requested by Space Social Brain V1.

    We keep legacy `author_type` values for frontend/backward compatibility and
    add this normalized `account_type` beside them.
    """
    if author_type == "player":
        return "artist_official"
    if author_type == "npc_artist":
        return "artist_official"
    if author_type == "fan":
        return "generic_fan"
    if author_type == "fanbase":
        return "player_fanbase" if target_is_player else "artist_fanpage"
    if author_type == "chart_account":
        return "chart_account"
    if author_type == "critic":
        return "critic"
    if author_type in {"insider", "pop_culture"}:
        return "media"
    if author_type == "system":
        return "media"
    return "generic_fan" if player_event else "media"


def player_fanbase_unlocked(
    *, fans: int = 0, monthly_listeners: int = 0, current_week: int = 1, kind: str = ""
) -> bool:
    """Gate player fanbase accounts so they do not look huge on day one."""
    fans = int(fans or 0)
    monthly_listeners = int(monthly_listeners or 0)
    current_week = int(current_week or 1)
    if fans >= PLAYER_FANBASE_MIN_FANS or monthly_listeners >= PLAYER_FANBASE_MIN_LISTENERS:
        return True
    major_moments = {"chart_number_one", "billbowl_cover_published", "player_hit", "chart_new_peak"}
    if kind in major_moments and fans >= PLAYER_FANBASE_MAJOR_MOMENT_MIN_FANS:
        return True
    # Long saves can organically develop small pages even before superstar scale.
    return current_week >= 24 and fans >= PLAYER_FANBASE_MAJOR_MOMENT_MIN_FANS


def target_context(
    *, event: Dict[str, Any], player_name: str, npc_name: str, player_event: bool
) -> Dict[str, Any]:
    """Resolve who the social post is mainly about.

    This prevents artist fanpages like "Rihanna Charts" from posting as if the
    player's event is their own, and prevents viral NPC events from formatting
    the body with the player's name by accident.
    """
    kind = event.get("kind") or ""
    has_npc = bool(event.get("npc_id") or event.get("related_npc_id") or npc_name)
    feat_event = kind in {"feat_deal_confirmed", "feat_invite_accepted", "feat_release_published", "feat_recorded"}

    if (not player_event) and has_npc:
        return {
            "target_name": npc_name or event.get("npc_name") or event.get("artist_name") or event.get("title") or "Artist",
            "target_is_player": False,
            "target_is_npc": True,
            "reason_to_mention_player": False,
            "interaction_reason": None,
        }

    return {
        "target_name": player_name or "Artist",
        "target_is_player": True,
        "target_is_npc": False,
        "reason_to_mention_player": bool(player_event or feat_event),
        "interaction_reason": "feat" if feat_event and has_npc else None,
    }


def filter_author_pool(
    author_pool: Iterable[str],
    *,
    player_event: bool,
    target_is_player: bool,
    player_fanbase_allowed: bool,
) -> List[str]:
    """Keep author choices logical for the target of the event."""
    out: List[str] = []
    for author_type in author_pool:
        if author_type == "fanbase" and target_is_player and not player_fanbase_allowed:
            # Early-player buzz should come from general fans/media, not an
            # already-powerful official-looking fanbase.
            continue
        # Artist fanpages are allowed only for the artist they belong to. The
        # caller will pick the fanpage name from the resolved target.
        out.append(author_type)
    return out


def format_event_body(template: str, *, target_name: str, player_name: str, npc_name: str, title: str) -> str:
    """Format old templates with a coherent `{name}` target.

    Existing template banks use `{name}` for player events and `{npc}` for many
    NPC events. Passing target_name to both slots makes old templates safe.
    """
    try:
        return template.format(
            name=target_name or player_name or npc_name or "Artist",
            player=player_name or "Artist",
            npc=npc_name or target_name or "Artist",
            title=title or "this release",
        )
    except Exception:
        return template


def build_hashtags(
    *,
    title: str,
    target_name: str,
    player_name: str,
    npc_name: str,
    kind: str,
    player_event: bool,
) -> List[str]:
    """Build hashtag list without mixing unrelated fanbases."""
    tags: List[str] = []
    if str(kind or "").startswith("event_performance_"):
        tags.extend(["#LiveMusic", "#FestivalSeason"])

    def add(raw: Optional[str]) -> None:
        clean = "".join(ch for ch in str(raw or "").lower() if ch.isalnum() or ch == "_")
        if clean:
            tag = "#" + clean
            if tag not in tags:
                tags.append(tag)

    if title:
        add(title.replace(" ", ""))
    if target_name:
        add(target_name.replace(" ", ""))
    if kind in {"feat_deal_confirmed", "feat_invite_accepted", "feat_release_published", "feat_recorded"}:
        add(player_name.replace(" ", ""))
        add(npc_name.replace(" ", ""))
        tags.append("#FeatOfTheWeek")
        if kind == "feat_recorded":
            tags.append("#StudioSession")
    if kind == "comeback":
        tags.append("#ComebackSeason")
    if kind == "viral":
        tags.append("#ViralHit")
    if kind in {"npc_release_single", "npc_release_album", "npc_release_ep", "player_release_single", "player_release_ep", "player_release_album"}:
        tags.append("#NewMusicFriday")
    if kind.startswith("chart_"):
        tags.extend(["#Billbowl", "#ChartWatch"])
    if kind == "billbowl_cover_published":
        tags.extend(["#BillbowlCover", "#CoverStory"])
    if kind in {"player_flop", "flop"}:
        tags.append("#FlopWatch")
    if kind == "legacy_milestone":
        tags.append("#LegacyAct")
    if kind == "overexposure":
        tags.append("#Overexposed")
    if kind in {"playlist_placement", "playlist_breakthrough"}:
        tags.extend(["#Streamify", "#PlaylistWatch"])
    if kind in {"local_buzz", "regional_hit", "market_breakthrough", "global_breakout"}:
        tags.append("#MarketWatch")
    if kind in {"listener_milestone", "listener_growth"}:
        tags.append("#AudienceUpdate")
    if kind in {"momentum_growth", "momentum_decline", "listener_decline"}:
        tags.append("#MomentumWatch")

    deduped: List[str] = []
    seen = set()
    for tag in tags:
        if tag and tag not in seen:
            deduped.append(tag)
            seen.add(tag)
    return deduped
