/**
 * Messages 2.1 — Conversation / Chat detail view.
 *
 * Used for real conversation-style messages such as system_welcome and
 * billbowl_cover_invite. Manager/team chat is intentionally dormant until
 * those systems exist. Shows a chat-style overlay with message bubbles and quick-reply
 * chips (no free-text input yet).
 */
import { View, Text, Pressable, ScrollView, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { msgTypeAccent, msgTypeIcon, quickRepliesFor, isTerminalStatus } from "./messageUtils";
import { m2 } from "./messageStyles";

interface Props {
  msg: any;
  chatBubbles: any[];
  actionBusy: string | null;
  actionErr: string | null;
  onClose: () => void;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
  artist?: any;
}

export function ConversationDetail({ msg, chatBubbles, actionBusy, actionErr,
                                     onClose, onAction, artist }: Props) {
  const mt = msg.message_type || "system_notice";
  const accent = msgTypeAccent(mt);
  const label = msg.type_label || "Update";
  const quickReplies = quickRepliesFor(mt);
  const terminal = isTerminalStatus(msg?.status);
  const artistName = artist?.stage_name || "Voce";

  const handleReply = (qr: { text: string; action: string }) => {
    onAction(qr.action, { quick_reply_text: qr.text });
  };

  return (
    <View style={m2.sheetOverlay} testID="msg2-conversation-detail">
      <Pressable style={StyleSheet.absoluteFillObject} onPress={onClose} />
      <View style={[m2.sheet, { paddingHorizontal: 0 }]}>
        <View style={m2.sheetHandle} />
        <View style={[m2.sheetHeader, { paddingHorizontal: 18 }]}>
          <View style={[m2.cardIconWrap, { backgroundColor: accent + "22", borderColor: accent + "55" }]}>
            <Ionicons name={msgTypeIcon(mt) as any} size={22} color={accent} />
          </View>
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={m2.sheetSender} numberOfLines={1}>{msg.sender_name || label}</Text>
            <Text style={m2.sheetMeta}>{label} - sem {msg.created_week}</Text>
          </View>
          <Pressable testID="msg2-conv-close" onPress={onClose} hitSlop={10}>
            <Ionicons name="close" size={22} color="#71768B" />
          </Pressable>
        </View>

        <ScrollView
          style={{ maxHeight: 380 }}
          contentContainerStyle={{ paddingHorizontal: 18, paddingTop: 14, paddingBottom: 8 }}
        >
          {chatBubbles.map((b: any, idx: number) => {
            const isMe = b.sender === "me";
            const isSystem = b.sender === "system";
            return (
              <View
                key={idx}
                style={{ marginBottom: 8, alignItems: isMe ? "flex-end" : "flex-start" }}
              >
                {!isMe && !isSystem && (
                  <Text style={m2.chatSenderLabel}>{msg.sender_name || label}</Text>
                )}
                {isMe && (
                  <Text style={m2.chatSenderLabel}>{artistName}</Text>
                )}
                <View
                  style={[
                    m2.chatBubble,
                    isMe && m2.chatBubbleMe,
                    isSystem && m2.chatBubbleSystem,
                  ]}
                  testID={`msg2-chat-bubble-${idx}`}
                >
                  <Text style={m2.chatBubbleT}>{b.body}</Text>
                </View>
              </View>
            );
          })}
          {actionErr && (
            <View style={m2.errBox}>
              <Ionicons name="alert-circle" size={14} color="#FF9F0A" />
              <Text style={m2.errT}>{actionErr}</Text>
            </View>
          )}
        </ScrollView>

        {!terminal && (
          <View style={m2.quickReplyWrap}>
            <Text style={m2.quickReplyLabel}>Respostas rapidas</Text>
            <View style={m2.quickReplyRow}>
              {quickReplies.map((qr, i) => (
                <Pressable
                  key={i}
                  testID={`msg2-quick-reply-${i}`}
                  disabled={!!actionBusy}
                  onPress={() => handleReply(qr)}
                  style={[m2.quickReplyChip, actionBusy && { opacity: 0.5 }]}
                >
                  <Text style={m2.quickReplyChipT} numberOfLines={2}>{qr.text}</Text>
                </Pressable>
              ))}
            </View>
          </View>
        )}
        {terminal && (
          <View style={{ paddingHorizontal: 18, paddingTop: 8, paddingBottom: 16 }}>
            <Pressable
              testID="msg2-conv-dismiss"
              onPress={() => onAction("dismiss")}
              style={m2.actionSecondary}
            >
              <Ionicons name="checkmark-done" size={16} color="#71768B" />
              <Text style={m2.actionSecondaryT}>Fechar conversa</Text>
            </Pressable>
          </View>
        )}
      </View>
    </View>
  );
}
