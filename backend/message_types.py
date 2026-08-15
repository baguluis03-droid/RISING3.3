"""Rising Star — canonical message_type + priority + action constants.

Single source of truth used across:

  - feat_system.py         (feat negotiations, inbox helpers)
  - billbowl_v1.py         (cover invites / congrats / buzz)
  - game_core_router.py    (system_welcome)
  - game_loop_router.py    (release/chart/week system notices only)
  - frontend Messages 2.0  (via mapped labels)

Never rename existing values silently — they land in db.career_messages docs
that persist between saves. Add new ones instead.
"""

# --- Message types --------------------------------------------------------
SYSTEM_WELCOME = "system_welcome"
SYSTEM_NOTICE = "system_notice"

BILLBOWL_COVER_INVITE = "billbowl_cover_invite"
BILLBOWL_COVER_UPDATE = "billbowl_cover_update"
BILLBOWL_COVER_CONGRATS = "billbowl_cover_congrats"
BILLBOWL_COVER_BUZZ = "billbowl_cover_buzz"

FEAT_REQUEST = "feat_request"
FEAT_INVITE = "feat_invite"
FEAT_RESPONSE = "feat_response"

INDUSTRY_OUTREACH = "industry_outreach"
LABEL_OFFER = "label_offer"
PRESS_REQUEST = "press_request"
PLAYLIST_PLACEMENT = "playlist_placement"
TOUR_OFFER = "tour_offer"
FESTIVAL_INVITE = "festival_invite"
EVENT_INVITE = "event_invite"

AWARD_NOMINATION = "award_nomination"
AWARD_WIN = "award_win"
CRISIS_NOTICE = "crisis_notice"

# Priority ladder used by UI to rank visual weight.
PRIORITY_LOW = "low"
PRIORITY_NORMAL = "normal"
PRIORITY_HIGH = "high"
PRIORITY_URGENT = "urgent"

VALID_PRIORITIES = {PRIORITY_LOW, PRIORITY_NORMAL, PRIORITY_HIGH, PRIORITY_URGENT}


def default_priority(message_type: str) -> str:
    """Fallback priority when a message doc omits `priority`."""
    if message_type in (CRISIS_NOTICE, AWARD_WIN):
        return PRIORITY_URGENT
    if message_type in (
        BILLBOWL_COVER_INVITE,
        PRESS_REQUEST,
        AWARD_NOMINATION,
        LABEL_OFFER,
        TOUR_OFFER,
        FESTIVAL_INVITE,
    ):
        return PRIORITY_HIGH
    return PRIORITY_NORMAL


# --- Action types (dispatcher) -------------------------------------------
ACTION_READ = "read"
ACTION_DISMISS = "dismiss"
ACTION_OPEN = "open"
ACTION_ACCEPT = "accept"
ACTION_DECLINE = "decline"

# Well-known composite actions surfaced by frontend action buttons.
ACTION_BILLBOWL_COVER_ACCEPT = "billbowl_cover_accept"
ACTION_BILLBOWL_COVER_DECLINE = "billbowl_cover_decline"
ACTION_OPEN_BILLBOWL = "open_billbowl"
ACTION_OPEN_STREAMIFY = "open_streamify"
ACTION_FEAT_INVITE_ACCEPT = "feat_invite_accept"
ACTION_FEAT_INVITE_DECLINE = "feat_invite_decline"

# Messages 2.1 — proposal / contract flow
ACTION_NEGOTIATE = "negotiate"
ACTION_VIEW_CONTRACT = "view_contract"


# --- Detail mode classification (Messages 2.1) ---------------------------
# Frontend also mirrors this logic in getMessageDetailMode(). The backend
# ships a hint via _enrich_message_view so both sides can stay aligned even
# when new message_types appear.
DETAIL_CONVERSATION = "conversation"
DETAIL_PROPOSAL = "proposal"
DETAIL_CONTRACT = "contract"
DETAIL_ALERT = "alert"

# Message types that open as a formal industry proposal document.
PROPOSAL_TYPES = {
    LABEL_OFFER,
    FESTIVAL_INVITE,
    TOUR_OFFER,
    EVENT_INVITE,
    PRESS_REQUEST,
    PLAYLIST_PLACEMENT,
    AWARD_NOMINATION,
    INDUSTRY_OUTREACH,
}

# Message types that always open as a chat/conversation.
CONVERSATION_TYPES = {
    SYSTEM_WELCOME,
    BILLBOWL_COVER_INVITE,  # informal editor invite, chat-style
}

# Message types that carry a formal contract (Ver contrato button).
CONTRACT_TYPES = {
    PRESS_REQUEST,
    LABEL_OFFER,
    FESTIVAL_INVITE,
    TOUR_OFFER,
    EVENT_INVITE,
    FEAT_INVITE,
}


def default_detail_mode(message_type: str, sender_type: str = "",
                         action_required: bool = False) -> str:
    """Pick the detail mode used by the frontend to render this message.

    Falls back conservatively:
      - action_required + no proposal type → proposal (safe formal view)
      - default → alert

    Product rule: Messages is an interface layer, not the owner of future
    systems. Manager/team/label/festival/tour/awards messages must not be
    generated until those systems exist. Future types may remain defined here
    as dormant constants.
    """
    mt = (message_type or "").strip()
    if mt in PROPOSAL_TYPES:
        return DETAIL_PROPOSAL
    if mt in CONVERSATION_TYPES:
        return DETAIL_CONVERSATION
    if mt == FEAT_INVITE:
        # Formal collaboration proposal.
        return DETAIL_PROPOSAL
    if mt in (FEAT_REQUEST, FEAT_RESPONSE):
        # Player-initiated feats route to the legacy negotiation thread from
        # the inbox handler — mode is not really used, but proposal is safest.
        return DETAIL_PROPOSAL
    # Do not classify manager/team senders as conversation until a real
    # Manager/Team system exists. Existing feat messages are classified by
    # message_type above; future systems should update this policy when they
    # are implemented.
    if action_required:
        return DETAIL_PROPOSAL
    return DETAIL_ALERT



# --- Runtime message policy ----------------------------------------------
# These message types are defined so UI/contracts can be built incrementally,
# but they must NOT be generated by the live game until the corresponding
# gameplay system exists. This prevents the inbox from inventing labels,
# festivals, tours, awards, managers, publicists, etc. before they have real
# state/consequences.
DORMANT_FUTURE_MESSAGE_TYPES = {
    INDUSTRY_OUTREACH,
    LABEL_OFFER,
    TOUR_OFFER,
    AWARD_NOMINATION,
    AWARD_WIN,
    CRISIS_NOTICE,
}


def is_dormant_future_message_type(message_type: str) -> bool:
    return (message_type or "").strip() in DORMANT_FUTURE_MESSAGE_TYPES

# --- Sender types ---------------------------------------------------------
SENDER_SYSTEM = "system"
SENDER_PLAYER = "player"
SENDER_NPC_TEAM = "npc_team"
SENDER_INDUSTRY = "industry"
SENDER_EDITORIAL = "editorial"


# --- Frontend label mapping ----------------------------------------------
# The frontend imports this via /api/messages/meta so both sides stay aligned
# without shipping label strings twice.
TYPE_LABELS = {
    SYSTEM_WELCOME: "System",
    SYSTEM_NOTICE: "System",
    BILLBOWL_COVER_INVITE: "Billbowl Cover",
    BILLBOWL_COVER_UPDATE: "Billbowl",
    BILLBOWL_COVER_CONGRATS: "Billbowl",
    BILLBOWL_COVER_BUZZ: "Buzz",
    FEAT_REQUEST: "Collaboration",
    FEAT_INVITE: "Collaboration",
    FEAT_RESPONSE: "Collaboration",
    INDUSTRY_OUTREACH: "Industry",
    LABEL_OFFER: "Label",
    PRESS_REQUEST: "Press",
    PLAYLIST_PLACEMENT: "Playlist",
    TOUR_OFFER: "Tour",
    FESTIVAL_INVITE: "Festival",
    EVENT_INVITE: "Event",
    AWARD_NOMINATION: "Awards",
    AWARD_WIN: "Awards",
    CRISIS_NOTICE: "Crisis",
}


def label_for(message_type: str) -> str:
    return TYPE_LABELS.get(message_type, "Update")


# --- Filter category mapping (used by /messages?category=…) --------------
CATEGORIES = {
    "billbowl": {
        BILLBOWL_COVER_INVITE,
        BILLBOWL_COVER_UPDATE,
        BILLBOWL_COVER_CONGRATS,
        BILLBOWL_COVER_BUZZ,
    },
    "feats": {FEAT_REQUEST, FEAT_INVITE, FEAT_RESPONSE},
    "industry": {
        INDUSTRY_OUTREACH,
        LABEL_OFFER,
        PRESS_REQUEST,
        PLAYLIST_PLACEMENT,
    },
    "awards": {AWARD_NOMINATION, AWARD_WIN},
    "events": {EVENT_INVITE, FESTIVAL_INVITE, TOUR_OFFER},
    "system": {SYSTEM_WELCOME, SYSTEM_NOTICE, CRISIS_NOTICE},
}


def types_for_category(category: str) -> set:
    return CATEGORIES.get((category or "").lower(), set())
