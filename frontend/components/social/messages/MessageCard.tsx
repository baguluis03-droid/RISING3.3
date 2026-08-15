/**
 * Messages 2.0 — inbox card + empty state.
 */
import { View, Text, Pressable } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { msgTypeAccent, msgTypeIcon, MSG_PRIORITY_COLOR, MsgFilter } from "./messageUtils";
import { m2 } from "./messageStyles";

export function MessageCard({ msg, onPress }: any) {
  const mt = msg.message_type || "system_notice";
  const accent = msgTypeAccent(mt);
  const priority = msg.priority || "normal";
  const isUnread = !msg.read;
  const label = msg.type_label || "Update";
  const actionRequired = !!msg.action_required;
  const isExpired = !!msg.expired || msg.status === "expired";
  return (
    <Pressable
      testID={`msg2-card-${msg.id}`}
      onPress={onPress}
      style={[
        m2.card,
        isUnread && m2.cardUnread,
        actionRequired && m2.cardAction,
        priority === "urgent" && { borderLeftColor: MSG_PRIORITY_COLOR.urgent },
        priority === "high" && !actionRequired && { borderLeftColor: MSG_PRIORITY_COLOR.high },
      ]}
    >
      <View style={[m2.cardIconWrap, { backgroundColor: accent + "22", borderColor: accent + "55" }]}>
        <Ionicons name={msgTypeIcon(mt) as any} size={20} color={accent} />
        {isUnread && <View style={m2.cardUnreadDot} />}
      </View>
      <View style={{ flex: 1 }}>
        <View style={m2.cardTopRow}>
          <Text style={[m2.cardSender, isUnread && { color: "#fff" }]} numberOfLines={1}>
            {msg.sender_name || label}
          </Text>
          <Text style={m2.cardWeek}>sem {msg.created_week}</Text>
        </View>
        <Text style={m2.cardBody} numberOfLines={2}>{msg.body}</Text>
        <View style={m2.cardBadgeRow}>
          <View style={[m2.badge, { backgroundColor: accent + "18", borderColor: accent + "44" }]}>
            <Text style={[m2.badgeT, { color: accent }]}>{label}</Text>
          </View>
          {(priority === "high" || priority === "urgent") && (
            <View style={[m2.badge, { backgroundColor: MSG_PRIORITY_COLOR[priority] + "22", borderColor: MSG_PRIORITY_COLOR[priority] + "55" }]}>
              <Text style={[m2.badgeT, { color: MSG_PRIORITY_COLOR[priority] }]}>{priority.toUpperCase()}</Text>
            </View>
          )}
          {actionRequired && !isExpired && (
            <View style={[m2.badge, { backgroundColor: "#FF9F0A22", borderColor: "#FF9F0A55" }]}>
              <Text style={[m2.badgeT, { color: "#FF9F0A" }]}>AÇÃO</Text>
            </View>
          )}
          {isExpired && (
            <View style={[m2.badge, { backgroundColor: "#71768B22", borderColor: "#71768B55" }]}>
              <Text style={[m2.badgeT, { color: "#71768B" }]}>EXPIRED</Text>
            </View>
          )}
          {msg.status && ["accepted", "declined", "completed", "dismissed"].includes(msg.status) && (
            <View style={[m2.badge, { backgroundColor: "#0C1C28", borderColor: "#1F3140" }]}>
              <Text style={[m2.badgeT, { color: "#9AA5B1" }]}>{msg.status.toUpperCase()}</Text>
            </View>
          )}
        </View>
      </View>
      <Ionicons name="chevron-forward" size={16} color="#3A4055" style={{ marginLeft: 4 }} />
    </Pressable>
  );
}

export function MessageEmpty({ filter }: { filter: MsgFilter }) {
  const map: Record<MsgFilter, { icon: string; title: string; body: string }> = {
    all: { icon: "mail-open", title: "Nenhuma mensagem ainda.", body: "Quando a indústria quiser falar com você, vai aparecer aqui." },
    unread: { icon: "checkmark-done-circle", title: "Tudo lido.", body: "Nenhuma mensagem pendente." },
    action: { icon: "flash-off", title: "Nenhuma decisão pendente.", body: "Ações que exigem sua resposta aparecem aqui." },
    billbowl: { icon: "newspaper", title: "Sem novidades da Billbowl.", body: "Convites e capas caem aqui." },
    feats: { icon: "musical-notes", title: "Nenhuma colaboração ativa.", body: "Toque em + para propor um feat." },
    industry: { icon: "briefcase", title: "Sem contato da indústria.", body: "Ofertas de gravadora e placement aparecem aqui." },
    awards: { icon: "trophy", title: "Sem indicações ainda.", body: "Prêmios são anunciados após lançamentos fortes." },
    events: { icon: "calendar", title: "Nenhum convite ativo.", body: "Turnês e festivais aparecem aqui." },
    system: { icon: "settings", title: "Sem avisos do sistema.", body: "Recados do jogo aparecem aqui." },
  };
  const e = map[filter];
  return (
    <View style={m2.empty} testID={`msg2-empty-${filter}`}>
      <Ionicons name={e.icon as any} size={44} color="#3A4055" />
      <Text style={m2.emptyTitle}>{e.title}</Text>
      <Text style={m2.emptyBody}>{e.body}</Text>
    </View>
  );
}
