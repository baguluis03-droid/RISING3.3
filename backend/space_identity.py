"""Space account identity and avatar ownership policy.

Only official artist accounts may use an artist's official portrait. Media,
chart, critic, insider, fan and fanpage accounts use their own institutional or
community identity assets.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

SPACE_IDENTITY_VERSION = "2.4C-space-identity-v1"
SPACE_AVATAR_BASE = "/api/assets/space-avatars"

_AVATAR_BY_ACCOUNT_TYPE = {
    "chart_account": f"{SPACE_AVATAR_BASE}/chart-account.png",
    "critic": f"{SPACE_AVATAR_BASE}/critic.png",
    "media": f"{SPACE_AVATAR_BASE}/media.png",
    "pop_culture": f"{SPACE_AVATAR_BASE}/media.png",
    "insider": f"{SPACE_AVATAR_BASE}/insider.png",
    "artist_fanpage": f"{SPACE_AVATAR_BASE}/fanpage.png",
    "fanbase": f"{SPACE_AVATAR_BASE}/fanpage.png",
    "generic_fan": f"{SPACE_AVATAR_BASE}/fan.png",
    "fan": f"{SPACE_AVATAR_BASE}/fan.png",
    "system": f"{SPACE_AVATAR_BASE}/system.png",
}


def account_avatar(*, account_type: Optional[str], author_type: Optional[str] = None) -> Optional[str]:
    key = str(account_type or author_type or "").strip().lower()
    if key in {"artist_official", "npc_artist", "player"}:
        return None
    return _AVATAR_BY_ACCOUNT_TYPE.get(key, f"{SPACE_AVATAR_BASE}/system.png")


def official_artist_avatar(npc: Mapping[str, Any]) -> Optional[str]:
    return (
        npc.get("avatar_external_url")
        or npc.get("avatar_url")
        or npc.get("avatar_asset")
    )


def apply_avatar_policy(
    *,
    account_type: Optional[str],
    author_type: Optional[str],
    npc: Optional[Mapping[str, Any]] = None,
) -> Optional[str]:
    key = str(account_type or author_type or "").strip().lower()
    if key in {"artist_official", "npc_artist"}:
        return official_artist_avatar(npc or {})
    return account_avatar(account_type=account_type, author_type=author_type)


def is_policy_compliant(post: Mapping[str, Any]) -> bool:
    account_type = str(post.get("account_type") or post.get("author_type") or "").lower()
    avatar = str(post.get("author_avatar") or "")
    if account_type in {"artist_official", "npc_artist", "player"}:
        return True
    return (not avatar) or avatar.startswith(SPACE_AVATAR_BASE + "/")
