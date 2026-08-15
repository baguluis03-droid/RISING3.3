"""Universal English title banks for Rising Star.

Sprint 2.3D keeps the 750 + 750 capacity introduced in 2.3C, but rebuilds the
combinator layer around safer phrase families.  The result is still broad and
not genre-locked, while avoiding obviously mechanical pairs such as
``After Room`` or ``Afterglow Geography``.

The filename remains ``title_bank_v2_3c.py`` for import compatibility with old
saves and modules; the exported version marker is 2.3D.
"""
from __future__ import annotations

from typing import Iterable, List

TITLE_BANK_VERSION = "2.3D-title-bank-coherence-v2"
TARGET_SONG_TITLES = 750
TARGET_RELEASE_TITLES = 750

# Hand-curated foundation.  These are intentionally universal rather than
# genre buckets: production/context determines genre, not the title itself.
SONG_SEEDS = [
    "After Midnight", "Back To You", "Bad Habit", "Beautiful Damage", "Better Alone",
    "Black Heart", "Blue Lights", "Body Language", "Born Again", "Break The Silence",
    "Broken Paradise", "Burning Slow", "Call It Heaven", "Can We Pretend", "Cherry Rain",
    "City Of Angels", "Close Enough", "Cold Champagne", "Coming Down", "Criminal Love",
    "Dancing In The Dark", "Dead To Me", "Diamond Tears", "Do Not Disturb", "Double Life",
    "Dreaming Out Loud", "Easy Money", "Electric Fever", "Empty Room", "End Of The Night",
    "Every Little Lie", "Falling Forward", "Fast Lane", "Favorite Mistake", "Fire Escape",
    "First Time Again", "Flowers At Midnight", "For The Record", "Forever Maybe", "Ghost Town",
    "Glass Heart", "Golden Hour", "Good Intentions", "Gravity", "Hard To Forget",
    "Heaven Sent", "High On Us", "Hold The Line", "Home By Sunrise", "House Of Cards",
    "I Know Better", "If You Let Me", "In My Head", "Invisible Strings", "Just Like Fever",
    "Keep It Quiet", "Kiss And Tell", "Last First Kiss", "Last Night Alive", "Late Checkout",
    "Leaving New York", "Let It Burn", "Life In Color", "Lights On", "Little Secrets",
    "Long Way Home", "Lost In Stereo", "Love Like Thunder", "Lucky Strike", "Made Of Gold",
    "Make It Hurt", "Midnight Drive", "Miss Me More", "Modern Love", "Monday Morning",
    "Moonlight Over You", "Neon Heaven", "Never Be The Same", "No Angels", "No One Knows",
    "No Sleep", "Nobody Else", "Northern Lights", "Nothing To Lose", "Ocean Floor",
    "Old Flame", "One More Hour", "Out Of Time", "Over You", "Paper Crown",
    "Past Lives", "Perfect Crime", "Pink Champagne", "Plastic Flowers", "Playing With Fire",
    "Poison Honey", "Private Party", "Promise Ring", "Queen Of Nothing", "Quiet Violence",
    "Radio Silence", "Rain On Glass", "Red Lights", "Repeat The Night", "Right Where You Left Me",
    "Riot Heart", "Runaway Season", "Safe With Me", "Second Skin", "Secret Smile",
    "Shadow Work", "Shallow Water", "Silver Lining", "Skin And Smoke", "Slow Dancing",
    "Smoke Signals", "Soft Disaster", "Somebody New", "Sorry In Advance", "Speed Of Love",
    "Stay Dangerous", "Still Want You", "Strange Weather", "Streetlights", "Summer Fever",
    "Sweet Nothing", "Take The Blame", "Talk To Strangers", "Temporary Heaven", "The Last Word",
    "The Way It Goes", "Thick And Thin", "This Time Tomorrow", "Thunder In June", "Too Close",
    "Trouble Looks Good", "Under The Surface", "Unfinished Business", "Velvet Rope", "Waiting For You",
    "Wake Up Famous", "Water And Wine", "We Were Golden", "What If I Stay", "When The Lights Go",
    "White Noise", "Wild At Heart", "Wish You Well", "Without A Warning", "Wrong Side Of Heaven",
    "Young Forever", "Your Favorite Ghost", "Zero Gravity", "All Night Weather", "Almost Honest",
    "Angel Energy", "Bad Decisions", "Beautiful Stranger", "Big Moon", "Bitter Medicine",
    "Blackout Summer", "Blind Faith", "Blood Moon", "Blue Valentine", "Borrowed Time",
    "Burn After Reading", "California Fever", "Cashmere Lies", "Champagne Problems", "Chemical Smile",
    "City Kids", "Clean Break", "Close Friends", "Cold December", "Colorblind",
    "Comfort Zone", "Conversations", "Cruel Summer Nights", "Dark Room", "Daylight Robbery",
    "Dear Tomorrow", "Diamond Dust", "Dirty Mirrors", "Do It Again", "Downtown Crying",
    "Dream Girl Energy", "Easy To Love", "Electric Kiss", "Emergency Contact", "Endless Weekend",
    "Everything I Wanted", "Fake Flowers", "Famous Last Words", "Fever Dream", "Final Scene",
    "First Class Heartbreak", "Foreign Language", "Friday Forever", "Ghost In The Hallway", "Golden Mistake",
    "Goodbye For Now", "Half A Heart", "Haunted By You", "Heaven Can Wait", "Hidden Messages",
    "Holy Water", "Honey On Fire", "How It Ends", "Illegal Love", "In Another Life",
    "Keep The Change", "Last Call", "Late Night Trouble", "Love Me Tomorrow", "Lucky To Lose",
    "Midnight Confession", "Modern Disaster", "Neon Tears", "No Hard Feelings", "No More Heroes",
    "Nothing Personal", "Open Invitation", "Out Of Control", "Paper Hearts", "Perfect Stranger",
    "Private Number", "Quiet Storm", "Red Wine Kisses", "Restless Nights", "Run From Heaven",
    "Secret Language", "Silver Moon", "Slow Motion", "Soft Landing", "Static Between Us",
    "Summer Without You", "Sweet Revenge", "Temporary Love", "Velvet Morning", "Wild Confession",
]

SONG_ADJECTIVES = [
    "Golden", "Silver", "Velvet", "Neon", "Midnight", "Electric", "Wild", "Secret",
    "Broken", "Faded", "Paper", "Plastic", "Crystal", "Black", "Blue", "Red", "White",
    "Pink", "Quiet", "Slow", "Sweet", "Bitter", "Lucky", "Lonely", "Restless", "Royal",
    "Hidden", "Modern", "Endless", "Temporary", "Perfect", "Beautiful", "Dangerous", "Dirty",
    "Holy", "Cold", "Burning", "Soft", "Strange", "Private", "Borrowed", "Lost", "Dream",
    "Static", "Summer", "Cherry", "Diamond", "Cosmic", "Runaway", "Northern", "Haunted",
]

SONG_NOUNS = [
    "Heart", "Hearts", "Fever", "Dream", "Dreams", "Halo", "Crown", "Roses", "Rain",
    "Fire", "Smoke", "Signal", "Signals", "Silence", "Night", "Nights", "Sky", "Skies",
    "Moon", "Sunrise", "Highway", "Boulevard", "Hotel", "Room", "House", "City", "Street",
    "Garden", "Paradise", "Miracle", "Memory", "Memories", "Letters", "Promise", "Promises",
    "Confession", "Confessions", "Chemistry", "Illusion", "Afterglow", "Starlight", "Thunder",
    "Lightning", "Hurricane", "Season", "Radio", "Movie", "Alibi", "Trouble", "Static",
]

SONG_IMAGES = [
    "Heart", "Heaven", "Fire", "Rain", "Night", "Dreams", "Roses", "Smoke", "Silence",
    "City", "Hotel", "Highway", "Moon", "Sunrise", "Paradise", "Memory", "Letters", "Promise",
    "Mirror", "Radio", "Thunder", "Lightning", "Starlight", "Afterglow", "Summer", "Trouble",
]

SONG_SUFFIXES = [
    "After Hours", "At Midnight", "Before Dawn", "In Blue", "In Bloom", "In Motion",
    "In Reverse", "In The Dark", "In The Rain", "On Fire", "On The Run", "Out Loud",
    "Over Me", "Under Glass", "With You", "Without Me", "All Night", "Again", "Forever",
    "Tonight", "Tomorrow", "This Time", "Too Late", "Too Soon", "No More",
]

SONG_VERBS = ["Chasing", "Waiting For", "Running From", "Dancing With", "Falling Into", "Calling It", "Living Without"]

RELEASE_SEEDS = [
    "A Beautiful Exit", "A Case Of Heaven", "A City In Bloom", "A Different Light", "A Life In Color",
    "After The Afterparty", "All The Wrong Places", "American Weather", "Another Life", "Arcade Hearts",
    "Atlas Of Us", "Bad Timing", "Before The Fever", "Between The Lines", "Big Feelings",
    "Black Tie Funeral", "Blue Hour Theory", "Born For This", "Burning Season", "Camera Ready",
    "Casual Miracles", "Cherry Motel", "City Of Soft Alarms", "Close To The Edge", "Cold Open",
    "Comfort In Chaos", "Confessions From The Backseat", "Cruel Little Heaven", "Dancing On The Ceiling", "Daylight Savings",
    "Dear Wild Heart", "Diamond Season", "Digital Paradise", "Dreams Of Leaving", "Electric Afterlife",
    "Endless Static", "Everything In Motion", "Famous For A Night", "Fever Language", "Final Cut",
    "Fire In The Lobby", "First Contact", "Flowers For The Future", "For All The Nights", "Forever Looks Different",
    "Glass Houses", "Golden State Of Mind", "Goodbye Therapy", "Gravity Lessons", "Hard Feelings",
    "Heartbreak Architecture", "Heaven In Public", "High Drama", "Holding The Weather", "Home Video",
    "House Of Mirrors", "How To Disappear", "Iridescent", "Late Night Admissions", "Life After Neon",
    "Love In Reverse", "Lucky Number Seven", "Made For The Exit", "Midnight Economics", "Modern Mythology",
    "Moonlight Department", "Natural Disaster", "Neon Cathedral", "New Romantic Problems", "Night School",
    "No Maps For This", "No Ordinary Damage", "Nobody Sleeps Here", "Northern Exposure", "Notes From The Floor",
    "Nothing Sacred", "Ocean Avenue Stories", "Old Money Feelings", "One Last Summer", "Open Secret",
    "Paradise Is Closed", "Paper Saints", "Permanent Vacation", "Pink Noise", "Plastic Heaven",
    "Private Weather", "Public Secrets", "Radio Days", "Red Room Season", "Romance In Transit",
    "Rooms Without Doors", "Runaway Manual", "Satellite Heart", "Second Nature", "Secret Geography",
    "Shadow Season", "Silver City", "Soft Power", "Somewhere After Dark", "Songs For Strangers",
    "Static Paradise", "Strange Currency", "Summer At The End", "Temporary Empire", "The Afterglow Index",
    "The Art Of Leaving", "The Beautiful Noise", "The Brightest Exit", "The City Was Ours", "The Distance Between Us",
    "The Fever Archive", "The Final Weekend", "The Golden Problem", "The Long Goodbye", "The Midnight Standard",
    "The Night Is Expensive", "The Softest Riot", "The Sound Of Almost", "The Trouble With Heaven", "The Velvet Theory",
    "This Modern Love", "Thunder Studies", "Too Young For Goodbye", "Tourist Season", "Trouble In Paradise",
    "Velvet Weather", "Video Store Romance", "We Had A Good Run", "When Everything Glows", "Wild Grammar",
]

RELEASE_ADJECTIVES = [
    "Beautiful", "Bitter", "Black", "Blue", "Borrowed", "Broken", "Burning", "Careless", "Cherry",
    "Cold", "Cosmic", "Cruel", "Crystal", "Dangerous", "Dark", "Daylight", "Diamond", "Digital",
    "Electric", "Endless", "Faded", "Golden", "Haunted", "Hidden", "Holy", "Invisible", "Lonely",
    "Lost", "Lucky", "Midnight", "Modern", "Neon", "Northern", "Paper", "Perfect", "Pink", "Private",
    "Quiet", "Red", "Restless", "Royal", "Runaway", "Secret", "Shadow", "Silver", "Slow", "Soft",
    "Static", "Strange", "Summer", "Sweet", "Temporary", "Velvet", "White", "Wild", "Young",
]

RELEASE_NOUNS = [
    "Afterlife", "Archive", "Atlas", "Cathedral", "Cinema", "City", "Confessions", "Diary", "Empire",
    "Fiction", "Garden", "Ghosts", "Heaven", "Hours", "Hotel", "House", "Kingdom", "Letters", "Machine",
    "Mirrors", "Motel", "Mythology", "Noise", "Paradise", "Pictures", "Radio", "Rain", "Republic", "Riot",
    "Roads", "Romance", "Rooms", "Season", "Secrets", "Signals", "Skies", "Stories", "Theory", "Thunder",
    "Transit", "Vacation", "Weather", "Weekend", "Windows", "World", "Youth", "Language", "Geography",
]

RELEASE_CONCEPTS = [
    "Desire", "Fire", "Heaven", "Leaving", "Love", "Midnight", "Memory", "Motion", "Noise", "Paradise",
    "Rain", "Romance", "Silence", "Summer", "Tomorrow", "Trouble", "Youth", "Us", "The Future", "The Night",
]

RELEASE_FRAME_NOUNS = ["Architecture", "Language", "History", "Geography", "Theory", "Letters", "Songs", "Stories", "Pictures", "Rules"]


def _clean_title(value: str) -> str:
    return " ".join(str(value or "").strip().split())


def _unique_take(values: Iterable[str], target: int) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for raw in values:
        title = _clean_title(raw)
        key = title.casefold()
        if not title or key in seen:
            continue
        if any(ord(ch) > 127 for ch in title):
            continue
        if key in {"midnight night", "midnight nights", "summer summer", "static static"}:
            continue
        # Reject obvious mechanical repeats such as "Static Static".
        words = [w.casefold().rstrip("s") for w in title.replace("'", "").split()]
        if len(words) >= 2 and words[0] == words[1]:
            continue
        seen.add(key)
        out.append(title)
        if len(out) >= target:
            break
    if len(out) < target:
        raise RuntimeError(f"title bank only built {len(out)} / {target} titles")
    return out


def _build_song_titles() -> List[str]:
    values: List[str] = list(SONG_SEEDS)
    for adjective in SONG_ADJECTIVES:
        for noun in SONG_NOUNS:
            values.append(f"{adjective} {noun}")
    for image in SONG_IMAGES:
        for suffix in SONG_SUFFIXES:
            values.append(f"{image} {suffix}")
    for verb in SONG_VERBS:
        for image in SONG_IMAGES:
            values.append(f"{verb} {image}")
    return _unique_take(values, TARGET_SONG_TITLES)


def _build_release_titles() -> List[str]:
    values: List[str] = list(RELEASE_SEEDS)
    for adjective in RELEASE_ADJECTIVES:
        for noun in RELEASE_NOUNS:
            values.append(f"{adjective} {noun}")
            values.append(f"The {adjective} {noun}")
    for frame in RELEASE_FRAME_NOUNS:
        for concept in RELEASE_CONCEPTS:
            values.append(f"{frame} Of {concept}")
    for concept in RELEASE_CONCEPTS:
        for noun in RELEASE_NOUNS[:24]:
            values.append(f"{concept} In {noun}")
    return _unique_take(values, TARGET_RELEASE_TITLES)


SONG_TITLE_BANK = _build_song_titles()
RELEASE_TITLE_BANK = _build_release_titles()
ALL_TITLE_BANK = SONG_TITLE_BANK + RELEASE_TITLE_BANK


def bank_summary() -> dict[str, object]:
    return {
        "version": TITLE_BANK_VERSION,
        "song_title_count": len(SONG_TITLE_BANK),
        "release_title_count": len(RELEASE_TITLE_BANK),
        "universal_english_pool": True,
        "genre_locked": False,
        "coherence_hardened": True,
    }
