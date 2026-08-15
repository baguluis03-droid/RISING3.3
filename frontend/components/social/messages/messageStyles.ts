/**
 * Messages 2.0/2.1 stylesheet.
 *
 * `m2` — the modern Messages 2.0/2.1 UI (inbox chips, cards, sheets,
 * conversation bubbles, proposal blocks, contract "paper" modal).
 *
 * `legacy` — styles for the legacy feat-negotiation views (thread chat,
 * select-song / select-npc / offer forms) that live under the same
 * Messages tab. Kept here so `[app].tsx` no longer needs to own them.
 */
import { StyleSheet } from "react-native";
import { font } from "@/src/theme";

export const m2 = StyleSheet.create({
  headerWrap: { flexDirection: "row", alignItems: "center", paddingHorizontal: 14, paddingTop: 8, paddingBottom: 12, backgroundColor: "#06121A" },
  title: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 22, letterSpacing: 0.2 },
  subtitle: { color: "#71768B", fontFamily: font.body, fontSize: 12, marginTop: 2 },
  newBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: "#34C759", alignItems: "center", justifyContent: "center" },

  chipsRowWrap: { backgroundColor: "#06121A", borderBottomWidth: 0.5, borderBottomColor: "#0C2330" },
  chipsRow: { paddingHorizontal: 14, paddingVertical: 12, gap: 8, alignItems: "center" },
  chip: { flexShrink: 0, height: 36, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: "#1F3140", backgroundColor: "#0C1C28", justifyContent: "center" },
  chipActive: { backgroundColor: "#7B8FFF22", borderColor: "#7B8FFF" },
  chipT: { color: "#9AA5B1", fontFamily: font.display, fontSize: 12.5, fontWeight: "600" },
  chipTActive: { color: "#7B8FFF", fontWeight: "800" },

  card: { flexDirection: "row", alignItems: "flex-start", gap: 12, paddingHorizontal: 14, paddingVertical: 14, borderBottomWidth: 0.5, borderBottomColor: "#0C2330", borderLeftWidth: 3, borderLeftColor: "transparent" },
  cardUnread: { backgroundColor: "#0A1620" },
  cardAction: { borderLeftColor: "#FF9F0A" },
  cardIconWrap: { width: 44, height: 44, borderRadius: 12, alignItems: "center", justifyContent: "center", borderWidth: 1, position: "relative" },
  cardUnreadDot: { position: "absolute", top: -3, right: -3, width: 12, height: 12, borderRadius: 6, backgroundColor: "#FF3B30", borderWidth: 2, borderColor: "#05060A" },
  cardTopRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  cardSender: { color: "#C8D1DA", fontFamily: font.display, fontWeight: "800", fontSize: 14, flex: 1 },
  cardWeek: { color: "#71768B", fontFamily: font.body, fontSize: 11 },
  cardBody: { color: "#9AA5B1", fontFamily: font.body, fontSize: 13, lineHeight: 18, marginTop: 4 },
  cardBadgeRow: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 8 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, borderWidth: 1 },
  badgeT: { fontFamily: font.display, fontWeight: "800", fontSize: 10, letterSpacing: 0.4 },

  empty: { alignItems: "center", paddingVertical: 70, paddingHorizontal: 24 },
  emptyTitle: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 15, marginTop: 14, textAlign: "center" },
  emptyBody: { color: "#71768B", fontFamily: font.body, fontSize: 12.5, marginTop: 6, textAlign: "center", lineHeight: 18 },

  sheetOverlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.72)", justifyContent: "flex-end" },
  sheet: { backgroundColor: "#0A1620", borderTopLeftRadius: 22, borderTopRightRadius: 22, paddingTop: 8, paddingBottom: 24, paddingHorizontal: 18 },
  sheetHandle: { alignSelf: "center", width: 44, height: 4, borderRadius: 2, backgroundColor: "#1F3140", marginBottom: 10 },
  sheetHeader: { flexDirection: "row", alignItems: "center", paddingBottom: 12, borderBottomWidth: 0.5, borderBottomColor: "#0C2330" },
  sheetSender: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  sheetMeta: { color: "#71768B", fontFamily: font.body, fontSize: 12, marginTop: 2 },
  sheetBadges: { flexDirection: "row", gap: 6, marginTop: 14, flexWrap: "wrap" },
  sheetBody: { color: "#E5E7EB", fontFamily: font.body, fontSize: 15, lineHeight: 22, marginTop: 14 },
  metaBox: { marginTop: 16, padding: 12, borderRadius: 12, backgroundColor: "#06121A", borderWidth: 1, borderColor: "#1F3140" },
  metaLine: { color: "#9AA5B1", fontFamily: font.body, fontSize: 12.5, marginVertical: 2 },
  metaVal: { color: "#fff", fontWeight: "700" },
  errBox: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 12, padding: 10, borderRadius: 10, backgroundColor: "#FF9F0A18", borderWidth: 1, borderColor: "#FF9F0A44" },
  errT: { color: "#FF9F0A", fontFamily: font.body, fontSize: 12, flex: 1 },
  actionsWrap: { gap: 8, paddingTop: 14, borderTopWidth: 0.5, borderTopColor: "#0C2330", marginTop: 6 },
  actionPrimary: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, backgroundColor: "#7B8FFF", paddingVertical: 12, borderRadius: 12 },
  actionPrimaryT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  actionSecondary: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, backgroundColor: "#0C1C28", borderWidth: 1, borderColor: "#1F3140", paddingVertical: 11, borderRadius: 12 },
  actionSecondaryT: { color: "#9AA5B1", fontFamily: font.display, fontWeight: "800", fontSize: 13 },

  // Messages 2.1 — Conversation styles
  chatSenderLabel: { color: "#71768B", fontFamily: font.body, fontSize: 10.5, marginBottom: 3, marginHorizontal: 6 },
  chatBubble: { maxWidth: "80%", paddingHorizontal: 12, paddingVertical: 9, borderRadius: 14, borderTopLeftRadius: 4, backgroundColor: "#101E2A", borderWidth: 1, borderColor: "#1F3140" },
  chatBubbleMe: { backgroundColor: "#7B8FFF22", borderColor: "#7B8FFF55", borderTopLeftRadius: 14, borderTopRightRadius: 4 },
  chatBubbleSystem: { backgroundColor: "#0C1C28", borderColor: "#1F3140", borderTopLeftRadius: 14 },
  chatBubbleT: { color: "#E5E7EB", fontFamily: font.body, fontSize: 14, lineHeight: 20 },
  quickReplyWrap: { paddingHorizontal: 18, paddingTop: 10, paddingBottom: 16, borderTopWidth: 0.5, borderTopColor: "#0C2330", backgroundColor: "#08131C" },
  quickReplyLabel: { color: "#71768B", fontFamily: font.display, fontSize: 10.5, fontWeight: "800", letterSpacing: 0.6, textTransform: "uppercase", marginBottom: 8 },
  quickReplyRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  quickReplyChip: { paddingHorizontal: 12, paddingVertical: 9, borderRadius: 999, backgroundColor: "#0C1C28", borderWidth: 1, borderColor: "#7B8FFF55", flexShrink: 1 },
  quickReplyChipT: { color: "#C9D1F5", fontFamily: font.body, fontSize: 13, fontWeight: "600" },

  // Messages 2.1 — Proposal styles
  proposalTitle: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 20, marginTop: 12, marginBottom: 8, letterSpacing: 0.2 },
  proposalBlock: { marginTop: 16, padding: 14, borderRadius: 14, backgroundColor: "#06121A", borderWidth: 1, borderColor: "#1F3140" },
  proposalBlockHeader: { color: "#7B8FFF", fontFamily: font.display, fontSize: 11, fontWeight: "800", letterSpacing: 0.8, textTransform: "uppercase", marginBottom: 10 },
  proposalRow: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 6, borderBottomWidth: 0.5, borderBottomColor: "#0C2330" },
  proposalRowLabel: { color: "#71768B", fontFamily: font.body, fontSize: 12.5, width: 130 },
  proposalRowValue: { color: "#E5E7EB", fontFamily: font.body, fontSize: 13.5, fontWeight: "700", flex: 1, textAlign: "right" },
  impactGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  impactCell: { flexGrow: 1, minWidth: 100, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 12, borderWidth: 1, backgroundColor: "#08131C" },
  impactValue: { fontFamily: font.display, fontWeight: "900", fontSize: 18 },
  impactLabel: { color: "#71768B", fontFamily: font.body, fontSize: 11, marginTop: 2 },

  // Messages 2.1 — Contract modal styles
  contractOverlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.85)", justifyContent: "center", alignItems: "center", padding: 16 },
  contractDoc: { width: "100%", maxWidth: 380, borderRadius: 16, backgroundColor: "#F5F1E8", overflow: "hidden", borderWidth: 1, borderColor: "#D4C9A8" },
  contractHeader: { flexDirection: "row", alignItems: "flex-start", padding: 18, backgroundColor: "#EDE6D0", borderBottomWidth: 2, borderBottomColor: "#B8AA7E" },
  contractStamp: { color: "#8B7A3F", fontFamily: font.display, fontSize: 9, fontWeight: "900", letterSpacing: 2, marginBottom: 3 },
  contractHeaderTitle: { color: "#1A1A1A", fontFamily: font.display, fontSize: 15, fontWeight: "900", letterSpacing: 0.5 },
  contractHeaderMeta: { color: "#8B7A3F", fontFamily: font.body, fontSize: 11, marginTop: 3 },
  contractSection: { marginBottom: 16, paddingBottom: 12, borderBottomWidth: 0.5, borderBottomColor: "#D4C9A8" },
  contractSectionTitle: { color: "#8B7A3F", fontFamily: font.display, fontSize: 10.5, fontWeight: "900", letterSpacing: 1.2, textTransform: "uppercase", marginBottom: 8 },
  contractKV: { flexDirection: "row", alignItems: "flex-start", paddingVertical: 3, gap: 10 },
  contractK: { color: "#666", fontFamily: font.body, fontSize: 12, width: 100, fontWeight: "600" },
  contractV: { color: "#1A1A1A", fontFamily: font.body, fontSize: 12.5, fontWeight: "700", flex: 1 },
  contractBody: { color: "#333", fontFamily: font.body, fontSize: 13, lineHeight: 19 },
  contractFinePrint: { color: "#8B7A3F", fontFamily: font.body, fontSize: 10, lineHeight: 14, marginTop: 8, fontStyle: "italic" },
  contractActions: { flexDirection: "row", gap: 8, padding: 14, backgroundColor: "#EDE6D0", borderTopWidth: 2, borderTopColor: "#B8AA7E" },
  contractBtnAccept: { flex: 1, flexDirection: "row", justifyContent: "center", alignItems: "center", gap: 6, backgroundColor: "#2F7A3E", paddingVertical: 12, borderRadius: 8 },
  contractBtnAcceptT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 13, letterSpacing: 0.5 },
  contractBtnNeg: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#F5F1E8", borderWidth: 1, borderColor: "#B8AA7E", paddingVertical: 12, borderRadius: 8 },
  contractBtnNegT: { color: "#8B7A3F", fontFamily: font.display, fontWeight: "800", fontSize: 13, letterSpacing: 0.5 },
  contractBtnDec: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#F5F1E8", borderWidth: 1, borderColor: "#B0525C", paddingVertical: 12, borderRadius: 8 },
  contractBtnDecT: { color: "#B0525C", fontFamily: font.display, fontWeight: "800", fontSize: 13, letterSpacing: 0.5 },
});

// Legacy feat-negotiation view styles (thread, select-song, select-npc, offer).
// Copied verbatim from the previous `s.*` block so `[app].tsx` no longer
// carries them — Messages owns them now.
export const legacy = StyleSheet.create({
  msgHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 16, paddingVertical: 12, backgroundColor: "#06121A" },
  msgLogo: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 18 },
  msgAvatar: { width: 50, height: 50, borderRadius: 25, alignItems: "center", justifyContent: "center", position: "relative" },
  msgAvatarT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 18 },
  msgName: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  msgRole: { color: "#00E5FF", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  msgTime: { color: "#666", fontFamily: font.body, fontSize: 10 },
  msgChatHeader: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: "#06121A", borderBottomWidth: 0.5, borderBottomColor: "#0C2330" },
  msgBubble: { backgroundColor: "#10202A", padding: 14, borderRadius: 18, borderTopLeftRadius: 4, maxWidth: "85%", alignSelf: "flex-start" },
  msgBubbleT: { color: "#fff", fontFamily: font.body, fontSize: 14, lineHeight: 19 },

  songCard: { backgroundColor: "#10202A", padding: 14, borderRadius: 12, marginBottom: 10, borderWidth: 1, borderColor: "#1F3140" },
  songT: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 15 },
  songMeta: { color: "#9AA5B1", fontFamily: font.body, fontSize: 11, marginTop: 4 },
  npcCard: { flexDirection: "row", alignItems: "center", gap: 12, padding: 12, borderRadius: 12, backgroundColor: "#10202A", marginBottom: 10, borderWidth: 1, borderColor: "#1F3140" },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999, backgroundColor: "#10202A", borderWidth: 1, borderColor: "#1F3140" },
  chipT: { color: "#9AA5B1", fontFamily: font.body, fontSize: 12 },
  opt: { flexDirection: "row", alignItems: "center", padding: 14, borderRadius: 12, backgroundColor: "#10202A", marginBottom: 8, borderWidth: 1, borderColor: "#1F3140" },
  optT: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  optMeta: { color: "#9AA5B1", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  optCost: { color: "#FFD60A", fontFamily: font.display, fontWeight: "700" },
  sumRow: { color: "#C8D1DA", fontFamily: font.body, fontSize: 13, marginVertical: 3 },
  actionBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 12, marginTop: 10 },
  actionBtnT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
});
