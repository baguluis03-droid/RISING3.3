/**
 * Messages 2.0 / 2.1 — shared types, constants and pure helpers.
 *
 * No JSX here. No React state. Just static data + classifier functions
 * so the Messages components can stay small and predictable.
 */

// Sub-views inside the Messages tab.
export type MsgView = "inbox" | "thread" | "select-song" | "select-npc" | "offer";

export type MsgFilter =
  | "all" | "unread" | "action" | "billbowl" | "feats" | "industry"
  | "awards" | "events" | "system";

export const MSG_FILTERS: { id: MsgFilter; label: string; category?: string }[] = [
  { id: "all", label: "Tudo" },
  { id: "unread", label: "Não lidas" },
  { id: "action", label: "Ação" },
  { id: "billbowl", label: "Billbowl", category: "billbowl" },
  { id: "feats", label: "Feats", category: "feats" },
  { id: "industry", label: "Indústria", category: "industry" },
  { id: "awards", label: "Awards", category: "awards" },
  { id: "events", label: "Events", category: "events" },
  { id: "system", label: "System", category: "system" },
];

export const MSG_PRIORITY_COLOR: Record<string, string> = {
  low: "#71768B",
  normal: "#34C759",
  high: "#FF9F0A",
  urgent: "#FF3B30",
};

const MSG_TYPE_ICON: Record<string, string> = {
  system_welcome: "sparkles",
  system_notice: "information-circle",
  billbowl_cover_invite: "newspaper",
  billbowl_cover_update: "newspaper-outline",
  billbowl_cover_congrats: "trophy",
  billbowl_cover_buzz: "flame",
  feat_request: "musical-notes",
  feat_invite: "musical-notes",
  feat_response: "musical-notes",
  industry_outreach: "briefcase",
  label_offer: "business",
  press_request: "mic",
  playlist_placement: "list",
  tour_offer: "airplane",
  festival_invite: "calendar",
  event_invite: "calendar",
  award_nomination: "star",
  award_win: "trophy",
  crisis_notice: "warning",
};

export function msgTypeIcon(mt: string): string {
  return MSG_TYPE_ICON[mt] || "chatbubble-ellipses";
}

export function msgTypeAccent(mt: string): string {
  if (mt.startsWith("billbowl_")) return "#FFB400";
  if (mt.startsWith("feat_")) return "#00E5FF";
  if (mt === "award_win" || mt === "award_nomination") return "#FFD60A";
  if (mt === "crisis_notice") return "#FF3B30";
  if (mt === "label_offer" || mt === "industry_outreach") return "#A855F7";
  if (mt === "tour_offer" || mt === "festival_invite" || mt === "event_invite") return "#34C759";
  return "#7B8FFF";
}

// --- Messages 2.1 — detail mode classification ---------------------------

export type DetailMode = "conversation" | "proposal" | "contract" | "alert";

/** Mirrors backend `message_types.default_detail_mode`.
 * Prefers the backend hint (`msg.detail_mode`); falls back safely.
 */
export function getMessageDetailMode(msg: any): DetailMode {
  const hint = msg?.detail_mode;
  if (hint === "conversation" || hint === "proposal" || hint === "contract" || hint === "alert") {
    return hint;
  }
  const mt = String(msg?.message_type || "");
  const PROPOSAL_TYPES = new Set([
    "label_offer", "festival_invite", "tour_offer", "event_invite",
    "press_request", "playlist_placement", "award_nomination", "industry_outreach",
  ]);
  const CONVERSATION_TYPES = new Set(["system_welcome", "billbowl_cover_invite"]);
  if (PROPOSAL_TYPES.has(mt)) return "proposal";
  if (CONVERSATION_TYPES.has(mt)) return "conversation";
  if (mt === "feat_invite") return "proposal";
  if (mt.startsWith("feat_")) return "proposal";
  // Do not classify manager/team senders as conversation until those
  // systems exist. Existing message_type rules above are the source of truth.
  if (msg?.action_required) return "proposal";
  return "alert";
}

/** Message types that support "Ver contrato" (formal industry proposals). */
export const CONTRACT_TYPES = new Set([
  "label_offer", "festival_invite", "tour_offer", "event_invite",
  "feat_invite", "press_request",
]);

/** Contract-modal header label per message_type. */
export const CONTRACT_HEADER: Record<string, string> = {
  label_offer: "LABEL OFFER SUMMARY",
  festival_invite: "FESTIVAL PERFORMANCE AGREEMENT",
  tour_offer: "TOURING AGREEMENT SUMMARY",
  event_invite: "EVENT PARTICIPATION AGREEMENT",
  feat_invite: "COLLABORATION REQUEST",
  press_request: "PRESS ENGAGEMENT PROPOSAL",
};

/** Default quick replies used inside ConversationDetail. */
export function quickRepliesFor(mt: string): { text: string; action: string }[] {
  if (mt === "system_welcome") {
    return [
      { text: "Vamos comecar.", action: "read" },
      { text: "Me explica o proximo passo.", action: "read" },
      { text: "Agora nao.", action: "dismiss" },
    ];
  }
  if (mt === "billbowl_cover_invite") {
    return [
      { text: "Quero ver a proposta.", action: "open_billbowl" },
      { text: "Abrir Billbowl.", action: "open_billbowl" },
      { text: "Recusar por enquanto.", action: "billbowl_cover_decline" },
    ];
  }
  if (mt === "feat_invite" || mt === "feat_request") {
    return [
      { text: "Tenho interesse.", action: "feat_invite_accept" },
      { text: "Quero negociar.", action: "negotiate" },
      { text: "Recusar.", action: "feat_invite_decline" },
    ];
  }
  return [
    { text: "Entendido.", action: "read" },
    { text: "Ver depois.", action: "read" },
    { text: "Dispensar.", action: "dismiss" },
  ];
}

export const TERMINAL_STATUSES = new Set([
  "accepted", "declined", "completed", "dismissed", "expired",
]);

export function isTerminalStatus(status: string | undefined | null): boolean {
  return !!status && TERMINAL_STATUSES.has(String(status));
}
