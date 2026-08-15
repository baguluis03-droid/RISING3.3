"""NPC Tracklist V1.2 — modular helper for generating and repairing tracklists
on NPC releases.

Rules:
  - single → 1 track
  - ep → 4–7 tracks
  - album → 8–22 tracks
  - player releases untouched (this module never modifies db.releases; it
    only writes to db.npc_releases).

Tracklist creation is deterministic per NPC-release-id (uses hashlib.sha256
so results are stable across Python restarts — Python's built-in hash()
varies per-process because of PYTHONHASHSEED). Streams are distributed
across tracks with a lead-track bias.
"""
from __future__ import annotations

import hashlib
import random
from typing import Any, Dict, Iterable, List, Optional


def _stable_seed(text: str) -> int:
    """Stable seed from a string. Same input across restarts → same output."""
    h = hashlib.sha256((text or "").encode("utf-8")).hexdigest()
    return int(h[:12], 16)


try:  # streamify title bank
    import streamify_world_v1 as sw
except Exception:  # pragma: no cover
    sw = None  # type: ignore


DURATIONS_POP = ["2:47", "3:05", "3:12", "3:22", "3:30", "3:41", "3:55", "4:08", "4:22"]


def _track_count(rtype: str) -> int:
    if rtype == "album":
        return random.randint(8, 22)
    if rtype == "ep":
        return random.randint(4, 7)
    return 1


def _duration(rng: random.Random) -> str:
    return rng.choice(DURATIONS_POP)


def _dedupe(titles: List[str]) -> List[str]:
    """De-duplicate exact and obvious edition-family collisions locally."""
    seen_exact: set[str] = set()
    seen_family: set[str] = set()
    out: List[str] = []
    for raw in titles:
        base = " ".join(str(raw or "Untitled").strip().split())
        candidate = base
        family = candidate.casefold()
        if sw is not None:
            try:
                from system_agents import title_agent
                family = title_agent.title_family_key(candidate)
            except Exception:
                pass
        i = 2
        while candidate.casefold() in seen_exact or family in seen_family:
            candidate = f"{base} Chapter {i}"
            family = candidate.casefold()
            i += 1
        seen_exact.add(candidate.casefold())
        seen_family.add(family)
        out.append(candidate)
    return out


def _gen_track_titles(
    rng: random.Random,
    count: int,
    *,
    genre: Optional[str],
    release_title: str,
    reserved_titles: Optional[Iterable[str]] = None,
) -> List[str]:
    titles: List[str] = []
    reserved = list(reserved_titles or [])
    # Only the lead track can share the album title, and only occasionally.
    if count > 1 and rng.random() < 0.22:
        titles.append(release_title)
        reserved.append(release_title)

    def _one() -> str:
        if sw is not None:
            try:
                return sw.generate_track_title(
                    reserved + titles,
                    artist={"primary_genre": genre},
                    deterministic_seed=f"tracklist|{release_title}|{len(titles)}|{rng.random()}",
                )  # type: ignore[attr-defined]
            except Exception:
                pass
        fallback = [
            "Golden Hour", "Neon Dreams", "After Rain", "Silent Fire",
            "Overdrive", "Paradise", "Sunset Groove", "Slow Burn",
            "Cascade", "Chosen One", "No Signal", "Voltage",
            "Blue Fever", "Wildfire", "Fade To Gold", "Reflections",
            "Halo Talk", "Prism", "Warp Speed", "Nightfall",
        ]
        for candidate in fallback:
            if candidate.casefold() not in {str(t).casefold() for t in reserved + titles}:
                return candidate
        return rng.choice(fallback)

    guard = 0
    special_used = False
    while len(titles) < count and guard < count * 8:
        title = _one()
        # Structural track labels are rare and limited to one per project.
        if not special_used and count >= 8 and len(titles) >= 5 and rng.random() < 0.035:
            title = f"{title} (Interlude)"
            special_used = True
        elif not special_used and len(titles) == count - 1 and count >= 8 and rng.random() < 0.025:
            title = f"{title} (Outro)"
            special_used = True
        titles.append(title)
        guard += 1
    return _dedupe(titles[:count])

def _distribute_streams(total: int, n: int, rng: random.Random) -> List[int]:
    if n <= 0:
        return []
    if n == 1:
        return [int(max(0, total))]
    # Lead track gets 25–40%, remaining split with jitter.
    lead_share = 0.25 + rng.random() * 0.15
    lead = int(total * lead_share)
    rest_total = max(0, total - lead)
    # Distribute rest with jitter
    weights = [0.6 + rng.random() * 0.9 for _ in range(n - 1)]
    wsum = sum(weights) or 1.0
    rest = [int(rest_total * (w / wsum)) for w in weights]
    # Fix rounding drift
    diff = total - (lead + sum(rest))
    if rest:
        rest[0] += diff
    return [lead] + rest


def build_tracklist(
    *,
    release_id: str,
    release_type: str,
    release_title: str,
    genre: Optional[str],
    total_streams: int,
    reserved_titles: Optional[Iterable[str]] = None,
) -> List[Dict[str, Any]]:
    """Deterministic per-release tracklist. Same release_id → same list."""
    rng = random.Random(_stable_seed(f"tl|{release_id}"))
    n = _track_count(release_type)
    if release_type == "single":
        # Bypass full generator to keep single behavior identical to today.
        return [{
            "id": f"{release_id}-t1",
            "order": 1,
            "title": release_title,
            "duration": "3:30",
            "streams": int(max(0, total_streams)),
            "explicit": False,
            "featured_artists": [],
            "replay_value": 1.0,
            "is_lead": True,
        }]
    # Cap track count deterministically (stable across restarts)
    if release_type == "album":
        n = 8 + _stable_seed(f"n|{release_id}") % 15  # 8..22
    elif release_type == "ep":
        n = 4 + _stable_seed(f"n|{release_id}") % 4   # 4..7
    titles = _gen_track_titles(
        rng, n, genre=genre, release_title=release_title, reserved_titles=reserved_titles
    )
    streams = _distribute_streams(int(max(0, total_streams)), n, rng)
    tracks: List[Dict[str, Any]] = []
    for i, title in enumerate(titles):
        tracks.append({
            "id": f"{release_id}-t{i+1}",
            "order": i + 1,
            "title": title,
            "duration": _duration(rng),
            "streams": int(max(0, streams[i] if i < len(streams) else 0)),
            "explicit": False,
            "featured_artists": [],
            "replay_value": round(0.85 + rng.random() * 0.5, 2),
            "is_lead": i == 0,
        })
    return tracks


def tracklist_structure_valid(release: Dict[str, Any]) -> bool:
    """Return whether an NPC release already carries the expected track count.

    This is intentionally pure so read-only consumers such as Billbowl can
    inspect legacy releases without mutating the catalog during chart builds.
    """
    existing = release.get("tracks") or []
    rtype = release.get("release_type") or "single"
    n = len(existing)
    if rtype == "single":
        return n == 1
    if rtype == "ep":
        return 4 <= n <= 7
    if rtype == "album":
        return 8 <= n <= 22
    return n >= 1


def resolve_npc_tracklist(release: Dict[str, Any]) -> tuple[List[Dict[str, Any]], bool]:
    """Resolve the current tracklist without touching the database.

    Returns ``(tracks, needs_persist)``. The produced tracks intentionally
    match the historical ``ensure_npc_tracklist`` behavior: valid stored
    tracklists keep their titles/durations but have streams renormalized to the
    release total; legacy/missing tracklists are deterministically rebuilt.
    """
    existing = release.get("tracks") or []
    total = int(release.get("total_streams") or 0)

    if existing and tracklist_structure_valid(release):
        normalized = _normalize(existing)
        rng = random.Random(_stable_seed(f"tl-streams|{release['id']}|{total}"))
        new_streams = _distribute_streams(total, len(normalized), rng)
        needs_update = False
        for i, track in enumerate(normalized):
            new_value = int(new_streams[i] if i < len(new_streams) else 0)
            if abs(int(track.get("streams") or 0) - new_value) > max(50, new_value // 20):
                needs_update = True
            track["streams"] = new_value
        return normalized, needs_update

    generated = build_tracklist(
        release_id=release["id"],
        release_type=release.get("release_type") or "single",
        release_title=release.get("title") or "Untitled",
        genre=release.get("genre") or "global",
        total_streams=total,
    )
    return generated, True


def get_npc_tracklist_readonly(release: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return the chart/public-view tracklist without catalog writes.

    Billbowl uses this contract so chart calculation can never become the
    authority that repairs NPC catalog documents. Legacy saves remain fully
    chartable because missing tracklists are rebuilt deterministically in
    memory.
    """
    tracks, _ = resolve_npc_tracklist(release)
    return tracks


async def ensure_npc_tracklist(db, release: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return an NPC release tracklist and persist a repair when required.

    This remains the compatibility API for catalog/detail surfaces that are
    explicitly allowed to repair legacy NPC release documents. Billbowl no
    longer calls it.
    """
    tracks, needs_persist = resolve_npc_tracklist(release)
    if needs_persist:
        try:
            filt = {"id": release["id"]}
            if release.get("artist_id"):
                filt["artist_id"] = release.get("artist_id")
            await db.npc_releases.update_one(filt, {"$set": {"tracks": tracks}})
        except Exception:
            pass
    return tracks


def _normalize(tracks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, t in enumerate(tracks):
        out.append({
            "id": t.get("id") or f"t{i+1}",
            "order": t.get("order", i + 1),
            "title": t.get("title") or f"Track {i+1}",
            "duration": t.get("duration") or "3:30",
            "streams": int(t.get("streams") or 0),
            "explicit": bool(t.get("explicit") or False),
            "featured_artists": t.get("featured_artists") or [],
            "replay_value": float(t.get("replay_value") or 1.0),
            "is_lead": bool(t.get("is_lead") or (i == 0)),
        })
    return out
