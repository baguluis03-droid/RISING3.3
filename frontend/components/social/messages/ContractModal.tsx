/**
 * Messages 2.1 — Contract modal / document view.
 *
 * Frontend-only overlay that opens on top of ProposalDetail when the player
 * taps "Ver contrato". Shows a formal industry contract on a cream/gold
 * "paper" background with sections: Parties, Opportunity, Terms,
 * Expected Impact, Decision.
 */
import { View, Text, Pressable, ScrollView, ActivityIndicator, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { normalizeViewChildren } from "@/src/ui";
import { CONTRACT_HEADER } from "./messageUtils";
import { m2 } from "./messageStyles";

interface Props {
  msg: any;
  artist?: any;
  onClose: () => void;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
  actionBusy: string | null;
  disabled: boolean;
}

export function ContractModal({ msg, artist, onClose, onAction, actionBusy, disabled }: Props) {
  const mt = msg.message_type || "";
  const header = CONTRACT_HEADER[mt] || "INDUSTRY PROPOSAL";
  const meta = msg.metadata || {};
  const artistName = artist?.stage_name || "Artist";
  const senderName = msg.sender_name || meta.organization || "Industry Partner";
  const week = msg.created_week ?? "-";
  const payout = meta.payout ? `$${Number(meta.payout).toLocaleString()}` : "-";
  const region = meta.region || meta.market || "-";
  const audience = meta.estimated_audience ? `${Number(meta.estimated_audience).toLocaleString()} pessoas` : "-";
  const deadline = meta.deadline || (meta.expires_week ? `Sem. ${meta.expires_week}` : "-");
  const obligations = meta.requirements || meta.obligations || "Comparecimento pontual e cumprimento do escopo descrito.";
  const busy = (a: string) => actionBusy === a;
  const acceptAction = mt === "billbowl_cover_invite" ? "billbowl_cover_accept" : (mt === "feat_invite" ? "feat_invite_accept" : "accept");
  const declineAction = mt === "billbowl_cover_invite" ? "billbowl_cover_decline" : (mt === "feat_invite" ? "feat_invite_decline" : "decline");

  return (
    <View style={m2.contractOverlay} testID="msg2-contract-modal">
      <Pressable style={StyleSheet.absoluteFillObject} onPress={onClose} />
      <View style={m2.contractDoc}>
        <View style={m2.contractHeader}>
          <View style={{ flex: 1 }}>
            <Text style={m2.contractStamp}>OFFICIAL</Text>
            <Text style={m2.contractHeaderTitle}>{header}</Text>
            <Text style={m2.contractHeaderMeta}>Rising Star - Semana {week}</Text>
          </View>
          <Pressable testID="msg2-contract-close" onPress={onClose} hitSlop={10}>
            <Ionicons name="close" size={22} color="#333" />
          </Pressable>
        </View>

        <ScrollView contentContainerStyle={{ padding: 18, paddingBottom: 8 }} style={{ maxHeight: 460 }}>
          <ContractSection title="Parties">
            <ContractKV k="Artist" v={artistName} />
            <ContractKV k="Counterparty" v={senderName} />
            {meta.organization && meta.organization !== senderName && (
              <ContractKV k="Organization" v={meta.organization} />
            )}
          </ContractSection>

          <ContractSection title="Opportunity">
            <ContractKV k="Type" v={msg.type_label || "Industry"} />
            {meta.project_name && <ContractKV k="Project" v={meta.project_name} />}
            {meta.event_name && <ContractKV k="Event" v={meta.event_name} />}
            <View style={{ marginTop: 8 }}>
              <Text style={m2.contractBody} numberOfLines={5}>{msg.body}</Text>
            </View>
          </ContractSection>

          <ContractSection title="Terms">
            <ContractKV k="Payout" v={payout} />
            <ContractKV k="Region" v={region} />
            <ContractKV k="Audience" v={audience} />
            <ContractKV k="Deadline" v={deadline} />
            <ContractKV k="Obligations" v={obligations} />
          </ContractSection>

          <ContractSection title="Expected Impact">
            <ContractKV k="Hype" v={meta.hype_gain != null ? `+${meta.hype_gain}` : "-"} />
            <ContractKV k="Reputation" v={meta.reputation_gain != null ? `+${meta.reputation_gain}` : "-"} />
            <ContractKV k="Exposure" v={meta.exposure || "-"} />
            <ContractKV k="Fans / Listeners" v={
              meta.fans_gain != null || meta.listeners_gain != null
                ? `${meta.fans_gain != null ? `+${Number(meta.fans_gain).toLocaleString()} fas` : ""}${meta.fans_gain != null && meta.listeners_gain != null ? " - " : ""}${meta.listeners_gain != null ? `+${Number(meta.listeners_gain).toLocaleString()} ouvintes` : ""}`
                : "-"
            } />
          </ContractSection>

          <Text style={m2.contractFinePrint}>
            Este documento e uma representacao de gameplay e nao possui validade juridica.
            Ao aceitar, voce concorda em cumprir os termos descritos acima dentro do universo Rising Star.
          </Text>
        </ScrollView>

        {!disabled && (
          <View style={m2.contractActions}>
            <Pressable
              testID="msg2-contract-accept"
              disabled={!!actionBusy}
              onPress={() => onAction(acceptAction)}
              style={[m2.contractBtnAccept, actionBusy && { opacity: 0.5 }]}
            >
              {busy(acceptAction) ? <ActivityIndicator color="#fff" /> : <Ionicons name="checkmark" size={16} color="#fff" />}
              <Text style={m2.contractBtnAcceptT}>Accept</Text>
            </Pressable>
            <Pressable
              testID="msg2-contract-negotiate"
              disabled={!!actionBusy}
              onPress={() => onAction("negotiate")}
              style={[m2.contractBtnNeg, actionBusy && { opacity: 0.5 }]}
            >
              <Text style={m2.contractBtnNegT}>Negotiate</Text>
            </Pressable>
            <Pressable
              testID="msg2-contract-decline"
              disabled={!!actionBusy}
              onPress={() => onAction(declineAction)}
              style={[m2.contractBtnDec, actionBusy && { opacity: 0.5 }]}
            >
              <Text style={m2.contractBtnDecT}>Decline</Text>
            </Pressable>
          </View>
        )}
        {disabled && (
          <View style={m2.contractActions}>
            <Pressable
              testID="msg2-contract-close-btn"
              onPress={onClose}
              style={m2.contractBtnNeg}
            >
              <Text style={m2.contractBtnNegT}>Fechar</Text>
            </Pressable>
          </View>
        )}
      </View>
    </View>
  );
}

function ContractSection({ title, children }: any) {
  return (
    <View style={m2.contractSection}>
      <Text style={m2.contractSectionTitle}>{title}</Text>
      {normalizeViewChildren(children)}
    </View>
  );
}

function ContractKV({ k, v }: { k: string; v: string }) {
  return (
    <View style={m2.contractKV}>
      <Text style={m2.contractK}>{k}</Text>
      <Text style={m2.contractV} numberOfLines={3}>{v}</Text>
    </View>
  );
}
