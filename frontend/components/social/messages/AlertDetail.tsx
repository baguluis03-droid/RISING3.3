/**
 * Messages 2.1 — Alert (informational) detail view.
 *
 * Used for billbowl cover congrats/buzz, system notices, chart milestones,
 * and other informational messages that don't require a formal decision.
 */
import { View, Text, Pressable, ScrollView, ActivityIndicator, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { msgTypeAccent, msgTypeIcon, MSG_PRIORITY_COLOR } from "./messageUtils";
import { m2 } from "./messageStyles";

interface Props {
  msg: any;
  actionBusy: string | null;
  actionErr: string | null;
  onClose: () => void;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
}

export function AlertDetail({ msg, actionBusy, actionErr, onClose, onAction }: Props) {
  const mt = msg.message_type || "system_notice";
  const accent = msgTypeAccent(mt);
  const label = msg.type_label || "Update";
  const priority = msg.priority || "normal";
  const status = msg.status;
  const isBillbowl = mt.startsWith("billbowl_");
  const busy = (a: string) => actionBusy === a;
  return (
    <View style={m2.sheetOverlay} testID="msg2-alert-detail">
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
          <Pressable testID="msg2-alert-close" onPress={onClose} hitSlop={10}>
            <Ionicons name="close" size={22} color="#71768B" />
          </Pressable>
        </View>

        <ScrollView contentContainerStyle={{ paddingBottom: 20 }} style={{ maxHeight: 380 }}>
          <View style={m2.sheetBadges}>
            {(priority === "high" || priority === "urgent") && (
              <View style={[m2.badge, { backgroundColor: MSG_PRIORITY_COLOR[priority] + "22", borderColor: MSG_PRIORITY_COLOR[priority] + "55" }]}>
                <Text style={[m2.badgeT, { color: MSG_PRIORITY_COLOR[priority] }]}>{priority.toUpperCase()}</Text>
              </View>
            )}
            {status && (
              <View style={[m2.badge, { backgroundColor: "#0C1C28", borderColor: "#1F3140" }]}>
                <Text style={[m2.badgeT, { color: "#9AA5B1" }]}>{String(status).toUpperCase()}</Text>
              </View>
            )}
          </View>
          <Text style={m2.sheetBody}>{msg.body}</Text>
          {msg.metadata && (msg.metadata.buzz_level || msg.metadata.hype_gain != null || msg.metadata.reputation_gain != null || msg.metadata.cover_cycle != null) && (
            <View style={m2.metaBox}>
              {msg.metadata.buzz_level && (
                <Text style={m2.metaLine}>Buzz level: <Text style={m2.metaVal}>{msg.metadata.buzz_level}</Text></Text>
              )}
              {msg.metadata.hype_gain != null && (
                <Text style={m2.metaLine}>Hype: <Text style={m2.metaVal}>+{msg.metadata.hype_gain}</Text></Text>
              )}
              {msg.metadata.reputation_gain != null && (
                <Text style={m2.metaLine}>Reputacao: <Text style={m2.metaVal}>+{msg.metadata.reputation_gain}</Text></Text>
              )}
              {msg.metadata.cover_cycle != null && (
                <Text style={m2.metaLine}>Ciclo de capa: <Text style={m2.metaVal}>#{msg.metadata.cover_cycle}</Text></Text>
              )}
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
          {isBillbowl && (
            <Pressable
              testID="msg2-action-open-billbowl"
              disabled={!!actionBusy}
              onPress={() => onAction("open_billbowl")}
              style={[m2.actionPrimary, { backgroundColor: "#FFB400" }, actionBusy && { opacity: 0.5 }]}
            >
              {busy("open_billbowl") ? <ActivityIndicator color="#0c0c0c" /> : <Ionicons name="open-outline" size={18} color="#0c0c0c" />}
              <Text style={[m2.actionPrimaryT, { color: "#0c0c0c" }]}>Abrir Billbowl</Text>
            </Pressable>
          )}
          <Pressable
            testID="msg2-action-dismiss"
            disabled={!!actionBusy}
            onPress={() => onAction("dismiss")}
            style={[m2.actionSecondary, actionBusy && { opacity: 0.5 }]}
          >
            {busy("dismiss") ? <ActivityIndicator color="#71768B" /> : <Ionicons name="checkmark-done" size={16} color="#71768B" />}
            <Text style={m2.actionSecondaryT}>Dispensar</Text>
          </Pressable>
        </View>
      </View>
    </View>
  );
}
