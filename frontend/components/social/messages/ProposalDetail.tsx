/**
 * Messages 2.1 — Proposal / Industry offer detail view.
 *
 * Used for formal industry proposals (label, festival, tour, event, press,
 * playlist, awards, feat_invite, industry_outreach). Shows a formal document
 * layout with summary + expected impact + accept/negotiate/decline actions.
 *
 * Contract-supporting types get an extra "Ver contrato" button that opens
 * the ContractModal.
 */
import { View, Text, Pressable, ScrollView, ActivityIndicator, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { msgTypeAccent, msgTypeIcon, CONTRACT_TYPES, isTerminalStatus } from "./messageUtils";
import { m2 } from "./messageStyles";

interface Props {
  msg: any;
  actionBusy: string | null;
  actionErr: string | null;
  onClose: () => void;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
}

export function ProposalDetail({ msg, actionBusy, actionErr, onClose, onAction }: Props) {
  const mt = msg.message_type || "industry_outreach";
  const accent = msgTypeAccent(mt);
  const label = msg.type_label || "Industry";
  const status = msg.status;
  const expired = !!msg.expired;
  const terminal = isTerminalStatus(status) || expired;
  const eventContract = mt === "festival_invite" || mt === "event_invite";
  const contractAvailable = msg.contract_available || CONTRACT_TYPES.has(mt);
  const busy = (a: string) => actionBusy === a;
  const acceptAction = mt === "billbowl_cover_invite" ? "billbowl_cover_accept" : (mt === "feat_invite" ? "feat_invite_accept" : "accept");
  const declineAction = mt === "billbowl_cover_invite" ? "billbowl_cover_decline" : (mt === "feat_invite" ? "feat_invite_decline" : "decline");
  const meta = msg.metadata || {};

  const rows: { icon: string; label: string; value: string }[] = [];
  const pushRow = (icon: string, rowLabel: string, value: any) => {
    if (value === null || value === undefined || value === "") return;
    rows.push({ icon, label: rowLabel, value: String(value) });
  };
  pushRow("business", "Organizacao", meta.organization);
  pushRow("person", "Artista", meta.artist_name);
  pushRow("musical-notes", "Projeto", meta.project_name);
  pushRow("calendar", "Evento", meta.event_name);
  pushRow("globe", "Regiao", meta.region || meta.market);
  pushRow("time", "Semana", meta.week || msg.created_week);
  pushRow("cash", "Cache", meta.payout ? `$${Number(meta.payout).toLocaleString()}` : null);
  pushRow("people", "Publico estimado", meta.estimated_audience);
  pushRow("megaphone", "Exposicao", meta.exposure);
  pushRow("checkmark-circle", "Prazo",
    meta.deadline || (meta.expires_week ? `sem ${meta.expires_week}` : null));

  const impactRows: { label: string; value: string; color: string }[] = [];
  if (meta.hype_gain != null) impactRows.push({ label: "Hype", value: `+${meta.hype_gain}`, color: "#FF9F0A" });
  if (meta.reputation_gain != null) impactRows.push({ label: "Reputacao", value: `+${meta.reputation_gain}`, color: "#7B8FFF" });
  if (meta.fans_gain != null) impactRows.push({ label: "Fas", value: `+${Number(meta.fans_gain).toLocaleString()}`, color: "#34C759" });
  if (meta.listeners_gain != null) impactRows.push({ label: "Ouvintes", value: `+${Number(meta.listeners_gain).toLocaleString()}`, color: "#1FDF64" });

  return (
    <View style={m2.sheetOverlay} testID="msg2-proposal-detail">
      <Pressable style={StyleSheet.absoluteFillObject} onPress={onClose} />
      <View style={m2.sheet}>
        <View style={m2.sheetHandle} />
        <View style={m2.sheetHeader}>
          <View style={[m2.cardIconWrap, { backgroundColor: accent + "22", borderColor: accent + "55" }]}>
            <Ionicons name={msgTypeIcon(mt) as any} size={22} color={accent} />
          </View>
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={m2.sheetSender} numberOfLines={1}>{msg.sender_name || label}</Text>
            <Text style={m2.sheetMeta}>{label} - sem {msg.created_week}</Text>
          </View>
          <Pressable testID="msg2-proposal-close" onPress={onClose} hitSlop={10}>
            <Ionicons name="close" size={22} color="#71768B" />
          </Pressable>
        </View>

        <ScrollView
          style={{ maxHeight: 430 }}
          contentContainerStyle={{ paddingBottom: 8 }}
        >
          <View style={m2.sheetBadges}>
            <View style={[m2.badge, { backgroundColor: accent + "22", borderColor: accent + "55" }]}>
              <Text style={[m2.badgeT, { color: accent }]}>{label.toUpperCase()}</Text>
            </View>
            {expired && (
              <View style={[m2.badge, { backgroundColor: "#71768B22", borderColor: "#71768B55" }]}>
                <Text style={[m2.badgeT, { color: "#71768B" }]}>EXPIRED</Text>
              </View>
            )}
            {status && !expired && ["accepted", "declined", "completed", "dismissed", "negotiating"].includes(status) && (
              <View style={[m2.badge, { backgroundColor: "#0C1C28", borderColor: "#1F3140" }]}>
                <Text style={[m2.badgeT, { color: "#9AA5B1" }]}>{String(status).toUpperCase()}</Text>
              </View>
            )}
            {msg.expires_week && !expired && (
              <View style={[m2.badge, { backgroundColor: "#FF9F0A22", borderColor: "#FF9F0A55" }]}>
                <Text style={[m2.badgeT, { color: "#FF9F0A" }]}>Expira sem {msg.expires_week}</Text>
              </View>
            )}
          </View>

          <Text style={m2.proposalTitle}>{meta.title || msg.subject || label}</Text>
          <Text style={m2.sheetBody}>{msg.body}</Text>

          {rows.length > 0 && (
            <View style={m2.proposalBlock}>
              <Text style={m2.proposalBlockHeader}>Resumo da proposta</Text>
              {rows.map((r, i) => (
                <View key={i} style={m2.proposalRow}>
                  <Ionicons name={r.icon as any} size={14} color="#7B8FFF" />
                  <Text style={m2.proposalRowLabel}>{r.label}</Text>
                  <Text style={m2.proposalRowValue} numberOfLines={1}>{r.value}</Text>
                </View>
              ))}
            </View>
          )}

          {impactRows.length > 0 && (
            <View style={m2.proposalBlock}>
              <Text style={m2.proposalBlockHeader}>Impacto esperado</Text>
              <View style={m2.impactGrid}>
                {impactRows.map((r, i) => (
                  <View key={i} style={[m2.impactCell, { borderColor: r.color + "55" }]}>
                    <Text style={[m2.impactValue, { color: r.color }]}>{r.value}</Text>
                    <Text style={m2.impactLabel}>{r.label}</Text>
                  </View>
                ))}
              </View>
            </View>
          )}

          {actionErr && (
            <View style={m2.errBox}>
              <Ionicons name="alert-circle" size={14} color="#FF9F0A" />
              <Text style={m2.errT}>{actionErr}</Text>
            </View>
          )}
        </ScrollView>

        <View style={m2.actionsWrap}>
          {eventContract && !terminal ? (
            <Pressable
              testID="msg2-action-review-event-offer"
              disabled={!!actionBusy}
              onPress={() => onAction("open_event_contract")}
              style={[m2.actionPrimary, { backgroundColor: "#34C759" }, actionBusy && { opacity: 0.5 }]}
            >
              <Ionicons name="document-text" size={18} color="#fff" />
              <Text style={m2.actionPrimaryT}>Revisar oferta</Text>
            </Pressable>
          ) : null}
          {!eventContract && contractAvailable && !terminal && (
            <Pressable
              testID="msg2-action-view-contract"
              disabled={!!actionBusy}
              onPress={() => onAction("view_contract")}
              style={[m2.actionSecondary, actionBusy && { opacity: 0.5 }]}
            >
              <Ionicons name="document-text" size={16} color="#7B8FFF" />
              <Text style={[m2.actionSecondaryT, { color: "#7B8FFF" }]}>Ver contrato</Text>
            </Pressable>
          )}
          {!eventContract && !terminal && (
            <>
              <Pressable
                testID="msg2-action-accept"
                disabled={!!actionBusy}
                onPress={() => onAction(acceptAction)}
                style={[m2.actionPrimary, { backgroundColor: "#34C759" }, actionBusy && { opacity: 0.5 }]}
              >
                {busy(acceptAction) ? <ActivityIndicator color="#fff" /> : <Ionicons name="checkmark" size={18} color="#fff" />}
                <Text style={m2.actionPrimaryT}>Aceitar</Text>
              </Pressable>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <Pressable
                  testID="msg2-action-negotiate"
                  disabled={!!actionBusy}
                  onPress={() => onAction("negotiate")}
                  style={[m2.actionSecondary, { flex: 1 }, actionBusy && { opacity: 0.5 }]}
                >
                  {busy("negotiate") ? <ActivityIndicator color="#FFB400" /> : <Ionicons name="swap-horizontal" size={16} color="#FFB400" />}
                  <Text style={[m2.actionSecondaryT, { color: "#FFB400" }]}>Negociar</Text>
                </Pressable>
                <Pressable
                  testID="msg2-action-decline"
                  disabled={!!actionBusy}
                  onPress={() => onAction(declineAction)}
                  style={[m2.actionSecondary, { flex: 1 }, actionBusy && { opacity: 0.5 }]}
                >
                  {busy(declineAction) ? <ActivityIndicator color="#FF5C5C" /> : <Ionicons name="close" size={16} color="#FF5C5C" />}
                  <Text style={[m2.actionSecondaryT, { color: "#FF5C5C" }]}>Recusar</Text>
                </Pressable>
              </View>
              {mt === "billbowl_cover_invite" && (
                <Pressable
                  testID="msg2-action-open-billbowl"
                  disabled={!!actionBusy}
                  onPress={() => onAction("open_billbowl")}
                  style={[m2.actionSecondary, actionBusy && { opacity: 0.5 }]}
                >
                  <Ionicons name="open-outline" size={16} color="#FFB400" />
                  <Text style={[m2.actionSecondaryT, { color: "#FFB400" }]}>Abrir Billbowl</Text>
                </Pressable>
              )}
            </>
          )}
          {terminal && (
            <Pressable
              testID="msg2-action-dismiss"
              disabled={!!actionBusy}
              onPress={() => onAction("dismiss")}
              style={[m2.actionSecondary, actionBusy && { opacity: 0.5 }]}
            >
              {busy("dismiss") ? <ActivityIndicator color="#71768B" /> : <Ionicons name="checkmark-done" size={16} color="#71768B" />}
              <Text style={m2.actionSecondaryT}>Dispensar</Text>
            </Pressable>
          )}
        </View>
      </View>
    </View>
  );
}
