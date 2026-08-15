"""Build the deterministic 230-artist NPC behavior profile snapshot for Sprint 2.8.

This script intentionally preserves the real roster names and current avatar mappings.
It does not attempt to clone private facts or personalities. Profiles are gameplay
approximations derived from the existing roster plus broad, publicly observable career
patterns such as release cadence, catalog weight, collaboration frequency and campaign style.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from artist_reality_contract import (  # noqa: E402
    ARTIST_REALITY_CONTRACT_VERSION,
    BASE_TIER_LABELS,
    base_tier_from_legacy_score,
)

ROSTER = ROOT / "data" / "npc_master_roster_v2.json"
OUTPUT = ROOT / "data" / "npc_behavior_profiles_v1.json"
VERSION = "3.0D1.3-canonical-artist-reality-profile-v1"

# Broad public-career pattern groups. These are gameplay archetypes, not claims
# about the artists' private lives.
LEGACY_ICONS: Set[str] = {
    "Taylor Swift", "Drake", "The Weeknd", "Beyoncé", "Rihanna", "Ariana Grande",
    "Bad Bunny", "Bruno Mars", "Lady Gaga", "Ed Sheeran", "BTS", "BLACKPINK",
    "Kendrick Lamar", "Eminem", "Nicki Minaj", "Justin Bieber", "Adele",
    "Shakira", "Mariah Carey", "Madonna", "Janet Jackson", "Usher", "Coldplay",
    "Jennifer Lopez", "P!nk", "Christina Aguilera", "Lil Wayne", "Kanye West",
    "Calvin Harris", "David Guetta", "Tiësto", "Armin van Buuren", "Skrillex",
    "Foo Fighters", "Green Day", "Linkin Park", "Shania Twain", "Chris Stapleton",
    "Jorge & Mateus", "Henrique & Juliano", "Gusttavo Lima", "Wesley Safadão",
    "Luan Santana", "Hikaru Utada",
}

PRESTIGE_ARTISTS: Set[str] = {
    "Beyoncé", "Kendrick Lamar", "Billie Eilish", "SZA", "Lana Del Rey",
    "Tyler, The Creator", "J. Cole", "Little Simz", "Kacey Musgraves", "Rosalía",
    "Charli XCX", "RAYE", "H.E.R.", "Victoria Monét", "Tems", "Stromae",
    "Hozier", "Arctic Monkeys", "Paramore", "The 1975", "FKA twigs",
    "Alicia Keys", "Adele", "Lorde", "Hikaru Utada", "Kanye West",
}

PROLIFIC_RAPPERS: Set[str] = {
    "Drake", "Future", "Lil Baby", "Lil Wayne", "21 Savage", "Yeat", "Rod Wave",
    "Gunna", "Young Thug", "A Boogie wit da Hoodie", "Don Toliver", "Playboi Carti",
    "Central Cee", "Duki", "Anuel AA", "Matuê", "Veigh", "Filipe Ret",
}

RARE_RELEASE_ARTISTS: Set[str] = {
    "Rihanna", "Adele", "Bruno Mars", "Lorde", "Frank Ocean", "Beyoncé",
    "BLACKPINK", "Harry Styles", "Justin Bieber", "Lana Del Rey", "Kendrick Lamar",
}

PRODUCER_HITMAKERS: Set[str] = {
    "Metro Boomin", "Calvin Harris", "David Guetta", "Tiësto", "DJ Snake",
    "Bizarrap", "Alok", "Vintage Culture", "Dennis DJ", "Peggy Gou",
    "Armin van Buuren", "Martin Garrix", "Marshmello", "Skrillex", "Diplo",
    "The Chainsmokers", "Kygo", "Swedish House Mafia", "Fred again..",
}

CURRENT_HEAT_OVERRIDES: Dict[str, int] = {
    # 2025 global-consumption leaders and major active catalog forces.
    "Taylor Swift": 97, "Stray Kids": 95, "Bad Bunny": 95, "Drake": 93,
    "The Weeknd": 93, "Kendrick Lamar": 94, "Morgan Wallen": 92,
    "Sabrina Carpenter": 94, "Billie Eilish": 92, "Lady Gaga": 91,
    "Bruno Mars": 94, "Justin Bieber": 88, "Rihanna": 86,
    # Strong recent breakout/current-cycle acts.
    "Chappell Roan": 91, "Benson Boone": 88, "Tate McRae": 88,
    "Shaboozey": 85, "Alex Warren": 84, "Gracie Abrams": 86,
    "Teddy Swims": 84, "Olivia Rodrigo": 88, "SZA": 92,
    "Karol G": 91, "Peso Pluma": 87, "Rauw Alejandro": 86,
    "Feid": 87, "Tyla": 86, "Tems": 84, "Rema": 85,
    "ROSÉ": 90, "JENNIE": 90, "Jung Kook": 89, "aespa": 88,
    "SEVENTEEN": 89, "ENHYPEN": 87, "NewJeans": 83,
    "GloRilla": 86, "Charli XCX": 84, "Rosalía": 80, "Dua Lipa": 82,
    "Fred again..": 84, "Hozier": 84, "Zach Bryan": 87, "Luke Combs": 84,
    "Chris Stapleton": 80, "Jelly Roll": 82, "Noah Kahan": 83,
    "Central Cee": 84, "Tyler, The Creator": 88, "Travis Scott": 90,
    "Doja Cat": 88, "Future": 88, "Playboi Carti": 90,
    "Usher": 70, "Linkin Park": 78, "Kesha": 72,
    "(G)I-DLE": 82, "BABYMONSTER": 83, "Ado": 78, "IVE": 82,
    "ATEEZ": 82, "LE SSERAFIM": 82, "XG": 78, "YOASOBI": 80,
    "Snow Man": 78, "NCT DREAM": 80, "TWICE": 80,
    "Bring Me The Horizon": 75, "Maiara & Maraisa": 70,
    "Maren Morris": 45, "Kelsea Ballerini": 55, "Latto": 72,
    "Sexyy Red": 70, "Camila Cabello": 60, "H.E.R.": 58,
}

QUIET_HEAT_OVERRIDES: Dict[str, int] = {
    "Madonna": 42, "Janet Jackson": 36, "Christina Aguilera": 42,
    "Mariah Carey": 58, "Jennifer Lopez": 45, "Katy Perry": 54,
    "Normani": 48, "Lorde": 55, "Alicia Keys": 48, "Shania Twain": 45,
}

SOCIAL_RESERVED: Set[str] = {
    "Adele", "Beyoncé", "Rihanna", "Kendrick Lamar", "Lana Del Rey", "Lorde",
    "Frank Ocean", "The Weeknd", "Billie Eilish", "Hozier", "SZA", "Bruno Mars",
}

SOCIAL_ACTIVE: Set[str] = {
    "Cardi B", "Nicki Minaj", "Doja Cat", "Megan Thee Stallion", "Lil Nas X",
    "Anitta", "Pabllo Vittar", "Gloria Groove", "Luísa Sonza", "Kesha",
    "Sexyy Red", "Ice Spice", "GloRilla", "Young Miko", "MC Ryan SP",
}

COLLAB_SELECTIVE: Set[str] = {
    "Taylor Swift", "Beyoncé", "Rihanna", "Adele", "Kendrick Lamar", "Billie Eilish",
    "Lana Del Rey", "Bruno Mars", "The Weeknd", "Harry Styles", "Coldplay",
}

COLLAB_OPEN: Set[str] = {
    "Drake", "Future", "Lil Wayne", "Nicki Minaj", "Cardi B", "Megan Thee Stallion",
    "Metro Boomin", "David Guetta", "Calvin Harris", "DJ Snake", "Diplo",
    "Bad Bunny", "Rauw Alejandro", "Feid", "J Balvin", "Maluma", "Bizarrap",
    "Anitta", "Alok", "Burna Boy", "Wizkid", "Davido", "Ty Dolla $ign",
}

COMEBACK_LEGACY: Set[str] = {
    "Rihanna", "Adele", "Madonna", "Janet Jackson", "Christina Aguilera",
    "Jennifer Lopez", "Katy Perry", "Kesha", "Mariah Carey", "Shania Twain",
    "Linkin Park", "Green Day", "Foo Fighters", "Usher",
}


# Curated historical-status calibration. The source roster contained several
# intentionally synthetic/random legacy values, so the behavior layer uses a
# separate gameplay seed. These values describe broad public career stature,
# not private traits or a precise real-world ranking.
LEGACY_SCORE_OVERRIDES: Dict[str, int] = {
    "Madonna": 100, "Mariah Carey": 99, "Beyoncé": 98, "Eminem": 98,
    "Taylor Swift": 97, "Rihanna": 97, "Janet Jackson": 96, "Shakira": 96,
    "Coldplay": 95, "Kanye West": 95, "Drake": 94, "Lady Gaga": 94,
    "Lil Wayne": 94, "Adele": 93, "Kendrick Lamar": 93, "Usher": 92,
    "Nicki Minaj": 91, "The Weeknd": 91, "Bruno Mars": 90, "Ed Sheeran": 90,
    "BTS": 89, "Bad Bunny": 89, "P!nk": 88, "Justin Bieber": 87,
    "Christina Aguilera": 86, "Jennifer Lopez": 85, "David Guetta": 86,
    "Tiësto": 87, "Calvin Harris": 84, "BLACKPINK": 84, "Ariana Grande": 86,
    "Miley Cyrus": 84, "Skrillex": 82, "Foo Fighters": 91, "Green Day": 92,
    "Linkin Park": 92, "Shania Twain": 91, "Chris Stapleton": 78,
    "Dua Lipa": 78, "Post Malone": 80, "Travis Scott": 82, "SZA": 76,
    "Billie Eilish": 78, "Karol G": 73, "Morgan Wallen": 72,
    "21 Savage": 69, "Sabrina Carpenter": 48, "Chappell Roan": 30,
    "Tate McRae": 31, "Benson Boone": 26, "Alex Warren": 20,
    "Gracie Abrams": 34, "Shaboozey": 24, "GloRilla": 34,
    "Ice Spice": 30, "Sexyy Red": 27, "BABYMONSTER": 18, "ZEROBASEONE": 18,
}

RECENT_BREAKOUTS: Set[str] = {
    "Sabrina Carpenter", "Chappell Roan", "Tate McRae", "Benson Boone",
    "Alex Warren", "Gracie Abrams", "Shaboozey", "GloRilla", "Ice Spice",
    "Sexyy Red", "Coco Jones", "Leon Thomas", "Teddy Swims", "Tyla",
    "BABYMONSTER", "ZEROBASEONE", "Kenya Grace", "Young Miko",
}

# Artist-specific behavior corrections for high-salience cases. The general
# archetype engine still covers all 230 rows; these bounded overrides keep the
# most visible artists from feeling interchangeable.
SPECIFIC_PROFILE_OVERRIDES: Dict[str, Dict[str, Any]] = {
    "Taylor Swift": {"album_cycle_years": [1, 3], "singles_per_year": [1, 4], "features_per_year": [0, 2], "collaboration_openness": 30, "social_activity": 46},
    "Beyoncé": {"album_cycle_years": [3, 6], "singles_per_year": [0, 2], "features_per_year": [0, 2], "social_activity": 18, "media_openness": 24},
    "Rihanna": {"current_heat_seed": 62, "career_state_seed": "comeback_window", "album_cycle_years": [4, 8], "singles_per_year": [0, 2], "features_per_year": [0, 2], "social_activity": 20, "media_openness": 30},
    "Drake": {"album_cycle_years": [1, 3], "singles_per_year": [4, 9], "features_per_year": [3, 8], "collaboration_openness": 84},
    "The Weeknd": {"album_cycle_years": [2, 4], "features_per_year": [0, 3], "social_activity": 22},
    "Bad Bunny": {"album_cycle_years": [1, 3], "singles_per_year": [3, 8], "features_per_year": [2, 6]},
    "Kendrick Lamar": {"album_cycle_years": [3, 6], "singles_per_year": [0, 3], "features_per_year": [0, 3], "social_activity": 18, "media_openness": 28},
    "Bruno Mars": {"album_cycle_years": [3, 7], "singles_per_year": [0, 3], "features_per_year": [0, 3], "collaboration_openness": 46},
    "Adele": {"album_cycle_years": [4, 8], "singles_per_year": [0, 2], "features_per_year": [0, 1], "social_activity": 18, "media_openness": 32},
    "Frank Ocean": {"album_cycle_years": [5, 9], "singles_per_year": [0, 1], "features_per_year": [0, 1], "social_activity": 12, "media_openness": 18},
    "Nicki Minaj": {"singles_per_year": [2, 6], "features_per_year": [2, 7], "social_activity": 84},
    "Cardi B": {"album_cycle_years": [3, 7], "singles_per_year": [2, 6], "features_per_year": [2, 6], "social_activity": 86},
    "Charli XCX": {"current_heat_seed": 84, "career_state_seed": "active_era", "experimental_tendency": 90, "commercial_tendency": 65},
    "Rosalía": {"current_heat_seed": 80, "career_state_seed": "active_era", "genre_flexibility": 82, "experimental_tendency": 88},
    "Dua Lipa": {"current_heat_seed": 82, "album_cycle_years": [2, 4], "singles_per_year": [2, 5]},
    "BLACKPINK": {"album_cycle_years": [3, 7], "singles_per_year": [0, 3], "features_per_year": [0, 2]},
    "BTS": {"album_cycle_years": [2, 4], "singles_per_year": [1, 4], "features_per_year": [1, 4]},
    "Mariah Carey": {"career_state_seed": "comeback_window", "catalog_dependence": 96, "album_cycle_years": [4, 8], "singles_per_year": [0, 3]},
}

GROUP_NAMES: Set[str] = {
    "BTS", "BLACKPINK", "Stray Kids", "SEVENTEEN", "NewJeans", "TWICE", "ENHYPEN",
    "aespa", "TOMORROW X TOGETHER", "Arctic Monkeys", "Coldplay", "Imagine Dragons",
    "Måneskin", "The Chainsmokers", "Swedish House Mafia", "Grupo Frontera",
    "Henrique & Juliano", "Jorge & Mateus", "Zé Neto & Cristiano", "Matheus & Kauan",
    "Grupo Menos É Mais", "Maiara & Maraisa", "The 1975", "Twenty One Pilots",
    "Paramore", "Foo Fighters", "Green Day", "Linkin Park", "Bring Me The Horizon",
    "Snow Man", "XG", "IVE", "LE SSERAFIM", "(G)I-DLE", "BABYMONSTER",
    "NCT DREAM", "ATEEZ", "ZEROBASEONE",
}


def clamp(value: float, low: int = 0, high: int = 100) -> int:
    return int(max(low, min(high, round(value))))


def legacy_score_for(row: Dict[str, Any]) -> int:
    """Calibrated historical-status seed, separate from current popularity.

    The old roster's legacy_score_base was intentionally synthetic and could
    place recent acts above multi-decade icons. We keep it as a weak signal but
    make tier, career archetype and curated high-salience corrections dominant.
    """
    name = row["display_name"]
    if name in LEGACY_SCORE_OVERRIDES:
        return clamp(LEGACY_SCORE_OVERRIDES[name])
    tier = row.get("tier") or "BBB+"
    raw = int(row.get("legacy_score_base") or 0)
    base_by_tier = {
        "AAA+++": 80, "AAA++": 69, "AAA+": 59, "AAA": 49,
        "BBB+++": 41, "BBB++": 34, "BBB+": 27,
    }
    value = base_by_tier.get(tier, 45) * 0.78 + raw * 0.22
    if name in LEGACY_ICONS:
        value = max(value, 88)
    if name in RECENT_BREAKOUTS:
        value = min(value, 48)
    return clamp(value)


def legacy_floor_for(row: Dict[str, Any]) -> int:
    score = legacy_score_for(row)
    # Legacy is durable, but the floor stays below the opening seed so the
    # simulation can still represent reputation erosion without erasing history.
    return clamp(score * (0.82 if score >= 85 else 0.72 if score >= 60 else 0.58))


def legacy_tier_for(score: int) -> str:
    if score >= 94:
        return "AAA+++"
    if score >= 86:
        return "AAA++"
    if score >= 76:
        return "AAA+"
    if score >= 66:
        return "AAA"
    if score >= 54:
        return "BBB+++"
    if score >= 42:
        return "BBB++"
    return "BBB+"


def archetype_for(row: Dict[str, Any]) -> str:
    name = row["display_name"]
    genre = str(row.get("main_genre") or "Pop").lower()
    if name in PRODUCER_HITMAKERS:
        return "producer_hitmaker"
    if "k-pop" in genre or "j-pop" in genre:
        return "group_campaign" if name in GROUP_NAMES else "idol_solo_campaign"
    if name in COMEBACK_LEGACY:
        return "legacy_comeback"
    if name in PROLIFIC_RAPPERS:
        return "prolific_rapper"
    if name in PRESTIGE_ARTISTS:
        return "prestige_album_artist"
    if name in RARE_RELEASE_ARTISTS:
        return "rare_event_artist"
    if genre in {"latin urban", "latin pop", "regional mexican"}:
        return "regional_global_hitmaker"
    if genre in {"sertanejo", "funk brasileiro", "forró/piseiro", "pagode", "brazilian pop"}:
        return "regional_giant"
    if genre in {"afrobeats", "afropop", "amapiano/pop"}:
        return "cross_market_breakout"
    if genre in {"country"}:
        return "catalog_touring_artist" if name in LEGACY_ICONS else "country_storyteller"
    if genre in {"rock", "alternative", "folk/alternative", "alternative pop"}:
        return "alternative_album_artist"
    if genre in {"hip-hop/rap"}:
        return "rap_hitmaker"
    if row.get("release_behavior") == "viral_artist":
        return "streaming_hitmaker"
    return "mainstream_album_artist"


def release_behavior_for(row: Dict[str, Any], archetype: str) -> str:
    name = row["display_name"]
    if archetype in {"group_campaign", "idol_solo_campaign"}:
        return "kpop_campaign"
    if archetype == "producer_hitmaker":
        return "single_machine"
    if archetype == "prolific_rapper":
        return "rapper_mixtape_mode"
    if archetype in {"regional_global_hitmaker", "regional_giant", "cross_market_breakout"}:
        return "latin_single_cycle" if str(row.get("main_genre")).lower() in {"latin urban", "latin pop", "regional mexican", "funk brasileiro"} else "viral_artist"
    if archetype == "legacy_comeback":
        return "comeback_artist"
    if archetype in {"prestige_album_artist", "alternative_album_artist"}:
        return "experimental_artist" if name in PRESTIGE_ARTISTS else "album_focused"
    if archetype == "rare_event_artist":
        return "comeback_artist"
    if archetype in {"rap_hitmaker", "streaming_hitmaker"}:
        return "single_machine"
    return "album_focused"


def plan_shape(archetype: str, name: str) -> Dict[str, Any]:
    table = {
        "producer_hitmaker": ((3, 6), (4, 9), (2, 6), 0.14, 0.05),
        "group_campaign": ((1, 3), (2, 5), (1, 4), 0.65, 0.08),
        "idol_solo_campaign": ((2, 4), (2, 5), (1, 4), 0.35, 0.12),
        "prolific_rapper": ((2, 4), (4, 9), (3, 8), 0.32, 0.07),
        "rap_hitmaker": ((2, 5), (3, 7), (2, 6), 0.18, 0.10),
        "prestige_album_artist": ((2, 5), (1, 3), (0, 3), 0.10, 0.24),
        "alternative_album_artist": ((2, 5), (1, 3), (0, 3), 0.20, 0.22),
        "rare_event_artist": ((3, 7), (0, 2), (0, 2), 0.06, 0.42),
        "legacy_comeback": ((3, 7), (0, 3), (0, 3), 0.08, 0.38),
        "regional_global_hitmaker": ((2, 5), (3, 8), (2, 7), 0.15, 0.08),
        "regional_giant": ((2, 4), (3, 8), (2, 7), 0.18, 0.08),
        "cross_market_breakout": ((2, 5), (3, 7), (2, 6), 0.22, 0.10),
        "catalog_touring_artist": ((3, 6), (0, 3), (0, 3), 0.05, 0.28),
        "country_storyteller": ((1, 4), (2, 6), (1, 5), 0.12, 0.10),
        "streaming_hitmaker": ((2, 5), (3, 7), (2, 7), 0.20, 0.08),
        "mainstream_album_artist": ((2, 4), (1, 4), (1, 4), 0.10, 0.16),
    }
    album, singles, feats, ep, hiatus = table.get(archetype, table["mainstream_album_artist"])
    if name in RARE_RELEASE_ARTISTS:
        album, singles, feats, ep, hiatus = (3, 7), (0, 2), (0, 2), 0.05, max(hiatus, 0.38)
    return {
        "album_cycle_years": list(album),
        "singles_per_year": list(singles),
        "features_per_year": list(feats),
        "ep_chance": round(ep, 3),
        "hiatus_probability": round(hiatus, 3),
    }


def build_profile(row: Dict[str, Any]) -> Dict[str, Any]:
    name = row["display_name"]
    archetype = archetype_for(row)
    release_behavior = release_behavior_for(row, archetype)
    legacy_score_seed = legacy_score_for(row)
    legacy_floor = legacy_floor_for(row)
    raw_heat = int(row.get("hype_base") or 50)
    heat = CURRENT_HEAT_OVERRIDES.get(name, QUIET_HEAT_OVERRIDES.get(name, raw_heat))
    tier_heat_floor = {
        "AAA+++": 86, "AAA++": 80, "AAA+": 74, "AAA": 68,
        "BBB+++": 61, "BBB++": 54, "BBB+": 48,
    }.get(str(row.get("tier") or "BBB+"), 50)
    if name not in CURRENT_HEAT_OVERRIDES and name not in QUIET_HEAT_OVERRIDES:
        if archetype in {"group_campaign", "idol_solo_campaign"}:
            heat = max(heat, tier_heat_floor)
        elif archetype == "regional_giant":
            heat = max(heat, tier_heat_floor - 3)
        elif archetype == "producer_hitmaker":
            heat = max(heat, tier_heat_floor - 6)
    if archetype == "legacy_comeback" and name not in CURRENT_HEAT_OVERRIDES:
        heat = min(heat, 62)
    heat = clamp(heat)

    social_activity = 50
    if name in SOCIAL_RESERVED:
        social_activity = 24
    elif name in SOCIAL_ACTIVE:
        social_activity = 82
    elif archetype in {"group_campaign", "idol_solo_campaign"}:
        social_activity = 72
    elif archetype in {"producer_hitmaker", "regional_global_hitmaker", "regional_giant"}:
        social_activity = 64

    collab_score = 55
    if name in COLLAB_SELECTIVE:
        collab_score = 34
    elif name in COLLAB_OPEN:
        collab_score = 82
    elif archetype in {"producer_hitmaker", "prolific_rapper", "regional_global_hitmaker"}:
        collab_score = 74
    elif archetype in {"prestige_album_artist", "rare_event_artist"}:
        collab_score = 40

    selectivity = clamp(35 + int(row.get("tier_rank") or 4) * -2 + legacy_score_seed * 0.55)
    if name in COLLAB_SELECTIVE:
        selectivity = max(selectivity, 88)
    if name in COLLAB_OPEN:
        selectivity = min(selectivity, 65)

    commercial = 72
    experimental = 34
    prestige = 55
    if archetype in {"prestige_album_artist", "alternative_album_artist"}:
        commercial, experimental, prestige = 52, 82, 91
    elif archetype in {"producer_hitmaker", "streaming_hitmaker", "regional_global_hitmaker"}:
        commercial, experimental, prestige = 90, 38, 50
    elif archetype == "prolific_rapper":
        commercial, experimental, prestige = 78, 48, 54
    elif archetype in {"legacy_comeback", "rare_event_artist", "catalog_touring_artist"}:
        commercial, experimental, prestige = 70, 45, 84
    elif archetype in {"group_campaign", "idol_solo_campaign"}:
        commercial, experimental, prestige = 88, 52, 58

    plan = plan_shape(archetype, name)
    media_openness = 62
    if name in SOCIAL_RESERVED:
        media_openness = 35
    elif archetype in {"legacy_comeback", "rare_event_artist"}:
        media_openness = 42
    elif archetype in {"producer_hitmaker", "regional_global_hitmaker", "group_campaign"}:
        media_openness = 74

    if heat >= 85:
        career_state = "active_era"
    elif heat >= 68:
        career_state = "stable"
    elif heat >= 50:
        career_state = "between_eras"
    else:
        career_state = "quiet_period"
    if name in RARE_RELEASE_ARTISTS and heat < 75:
        career_state = "quiet_period"
    if name in COMEBACK_LEGACY and 45 <= heat < 70:
        career_state = "comeback_window"

    personality = "controlled"
    media_personality = "professional"
    social_voice = "campaign_focused"
    if archetype in {"prestige_album_artist", "alternative_album_artist"}:
        personality, media_personality, social_voice = "artistic", "selective", "minimalist"
    elif archetype == "prolific_rapper":
        personality, media_personality, social_voice = "competitive", "direct", "high_frequency"
    elif archetype == "producer_hitmaker":
        personality, media_personality, social_voice = "networked", "open", "collaboration_led"
    elif archetype in {"regional_global_hitmaker", "regional_giant"}:
        personality, media_personality, social_voice = "audience_connected", "open", "market_focused"
    elif archetype in {"group_campaign", "idol_solo_campaign"}:
        personality, media_personality, social_voice = "polished", "managed", "campaign_focused"
    elif archetype in {"legacy_comeback", "rare_event_artist"}:
        personality, media_personality, social_voice = "selective", "prestige_first", "event_only"

    profile = {
        "npc_id": row["id"],
        "display_name": name,
        "primary_archetype": archetype,
        "secondary_archetypes": [],
        "release_behavior": release_behavior,
        "career_strategy": {
            "group_campaign": "coordinated_group_campaign",
            "idol_solo_campaign": "polished_solo_campaign",
            "producer_hitmaker": "collaboration_led_single_strategy",
            "prolific_rapper": "high_frequency_release_and_feature_strategy",
            "prestige_album_artist": "prestige_album_cycle",
            "alternative_album_artist": "slow_burn_album_cycle",
            "rare_event_artist": "scarcity_event_release_strategy",
            "legacy_comeback": "selective_comeback_strategy",
            "regional_global_hitmaker": "regional_to_global_single_strategy",
            "regional_giant": "home_market_dominance_strategy",
            "cross_market_breakout": "cross_market_growth_strategy",
            "catalog_touring_artist": "catalog_and_touring_strategy",
            "country_storyteller": "album_and_touring_storytelling",
            "rap_hitmaker": "single_and_feature_strategy",
            "streaming_hitmaker": "streaming_first_single_strategy",
            "mainstream_album_artist": "mainstream_era_strategy",
        }.get(archetype, "balanced_career_strategy"),
        "career_state_seed": career_state,
        "legacy_score_seed": legacy_score_seed,
        "legacy_floor": legacy_floor,
        "legacy_tier": legacy_tier_for(legacy_score_seed),
        "current_heat_seed": heat,
        "heat_volatility": clamp(55 - legacy_score_seed * 0.25 + (18 if archetype in {"streaming_hitmaker", "cross_market_breakout"} else 0), 12, 78),
        "catalog_dependence": clamp(legacy_score_seed * 0.75 + (18 if archetype in {"legacy_comeback", "catalog_touring_artist", "rare_event_artist"} else 0)),
        "commercial_tendency": commercial,
        "experimental_tendency": experimental,
        "marketing_aggressiveness": clamp(commercial * 0.82 + social_activity * 0.18),
        "social_activity": social_activity,
        "media_openness": media_openness,
        "prestige_preference": prestige,
        "collaboration_openness": collab_score,
        "tier_selectivity": selectivity,
        "genre_flexibility": clamp(40 + collab_score * 0.35 + (15 if archetype == "producer_hitmaker" else 0)),
        "controversy_risk": clamp(18 + (24 if personality == "competitive" else 0) + (10 if social_activity >= 75 else 0)),
        "comeback_probability": clamp(20 + legacy_score_seed * 0.45 + (20 if archetype in {"legacy_comeback", "rare_event_artist"} else 0)),
        "media_personality": media_personality,
        "social_voice": social_voice,
        "personality_profile": personality,
        **plan,
        "profile_source": "curated_roster_plus_public_career_patterns",
        "profile_version": VERSION,
    }
    profile.update(SPECIFIC_PROFILE_OVERRIDES.get(name, {}))
    # Keep derived tier synchronized when a specific override changes legacy.
    final_legacy_seed = int(profile.get("legacy_score_seed") or legacy_score_seed)
    profile["legacy_tier"] = legacy_tier_for(final_legacy_seed)
    profile["base_tier"] = base_tier_from_legacy_score(final_legacy_seed)
    profile["base_tier_label"] = BASE_TIER_LABELS[profile["base_tier"]]
    profile["base_tier_locked"] = True
    profile["artist_reality_contract_version"] = ARTIST_REALITY_CONTRACT_VERSION
    return profile


def main() -> None:
    roster = json.loads(ROSTER.read_text(encoding="utf-8"))
    artists: List[Dict[str, Any]] = roster["artists"]
    profiles = [build_profile(row) for row in artists]
    payload = {
        "version": VERSION,
        "identity_policy": "preserve_real_artist_names_and_existing_profile_images",
        "purpose": "Deterministic gameplay behavior profiles for the 230 main NPC artists.",
        "total_profiles": len(profiles),
        "profiles": profiles,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT} ({len(profiles)} profiles)")


if __name__ == "__main__":
    main()
