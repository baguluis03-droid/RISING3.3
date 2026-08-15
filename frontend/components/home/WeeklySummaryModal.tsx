import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";

import { colors, font, fmt } from "@/src/theme";
import { PrimaryButton } from "@/src/ui";

export function WeeklySummaryModal({
  visible,
  data,
  onClose,
  onOpenBillbowl,
}: {
  visible: boolean;
  data: any | null;
  onClose: () => void;
  onOpenBillbowl: () => void;
}) {
  if (!data) return null;
  const s = data.weekly_summary || {};
  const streaming = s.streaming || data.streaming_summary || {};
  const bb = s.billbowl_highlights || [];
  return (
    <Modal visible={visible} animationType="slide" transparent statusBarTranslucent>
      <View style={ws.backdrop}>
        <View style={ws.sheet} testID="weekly-summary-modal">
          <View style={ws.head}>
            <View style={{ flex: 1 }}>
              <Text style={ws.headBadge}>RESUMO SEMANAL</Text>
              <Text style={ws.headTitle}>Semana {data.week}</Text>
              {Number((data.performance || data.runtime_performance)?.server_elapsed_ms || 0) > 0 ? (
                <Text style={ws.runtimeText}>Simulação concluída em {(Number((data.performance || data.runtime_performance).server_elapsed_ms) / 1000).toFixed(1)}s</Text>
              ) : null}
            </View>
            <Pressable
              onPress={onClose}
              style={ws.closeBtn}
              testID="weekly-summary-close"
            >
              <Ionicons name="close" size={20} color="#fff" />
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 30 }}>
            {/* Streaming */}
            {(streaming.total_streams || 0) > 0 ? (
              <View style={ws.section} testID="ws-streaming">
                <Text style={ws.sectionH}>🎧 Streamify</Text>
                <Text style={ws.line}>
                  {fmt.num(streaming.total_streams || 0)} streams · {fmt.money(streaming.royalties || 0)} royalties
                </Text>
                {streaming.best_release?.title ? (
                  <Text style={ws.line}>
                    Melhor lançamento: {streaming.best_release.title}
                  </Text>
                ) : null}
                {s.main_market ? (
                  <Text style={ws.line}>
                    Mercado principal: {s.main_market.market} — {fmt.num(s.main_market.streams)} streams
                    {s.main_market.estimated_royalties >= 1
                      ? ` · ~${fmt.money(s.main_market.estimated_royalties)}`
                      : ""}
                  </Text>
                ) : null}
              </View>
            ) : (
              <View style={ws.section}>
                <Text style={ws.sectionH}>🎧 Streamify</Text>
                <Text style={ws.empty}>Sem streams ainda essa semana.</Text>
              </View>
            )}

            {/* Listeners / Hype / Fans */}
            <View style={ws.section} testID="ws-audience">
              <Text style={ws.sectionH}>👥 Audiência</Text>
              <View style={ws.pillRow}>
                <View style={ws.pill}>
                  <Text style={ws.pillLbl}>OUVINTES</Text>
                  <Text
                    style={[
                      ws.pillVal,
                      { color: (s.listener_change || 0) >= 0 ? colors.green : colors.red },
                    ]}
                  >
                    {fmt.num(s.current_monthly_listeners || s.audience?.current_monthly_listeners || 0)}
                  </Text>
                  <Text style={ws.pillSub}>
                    {(s.listener_change || 0) >= 0 ? "+" : ""}{fmt.num(s.listener_change || 0)} na janela mensal
                  </Text>
                </View>
                <View style={ws.pill}>
                  <Text style={ws.pillLbl}>HYPE</Text>
                  <Text
                    style={[
                      ws.pillVal,
                      { color: (s.hype_change || 0) >= 0 ? colors.green : colors.red },
                    ]}
                  >
                    {(s.hype_change || 0) >= 0 ? "+" : ""}
                    {Number(s.hype_change || 0).toFixed(1)}
                  </Text>
                </View>
                <View style={ws.pill}>
                  <Text style={ws.pillLbl}>FÃS</Text>
                  <Text style={[ws.pillVal, { color: colors.green }]}>
                    +{fmt.num(s.fans_gained || data.fans_gained || 0)}
                  </Text>
                </View>
              </View>
              {s.audience ? (
                <View style={ws.audienceDetails}>
                  <Text style={ws.line}>
                    {fmt.num(s.audience.weekly_unique_listeners || 0)} pessoas ouviram · {fmt.num(s.audience.repeat_streams || 0)} replays
                  </Text>
                  <Text style={ws.line}>
                    {fmt.num(s.audience.new_weekly_listeners || 0)} novas · {fmt.num(s.audience.returning_weekly_listeners || 0)} recorrentes · {fmt.num(s.audience.reactivated_weekly_listeners || 0)} reativadas
                  </Text>
                </View>
              ) : null}
            </View>

            {/* Work */}
            {s.work || data.work ? (
              <View style={ws.section} testID="ws-work">
                <Text style={ws.sectionH}>
                  {(s.work || data.work).kind === "job" ? "💼 Trabalho" : "🎤 Show"}
                </Text>
                <Text style={ws.line}>
                  {(s.work || data.work).name} · +{fmt.money((s.work || data.work).money_gained)}
                </Text>
              </View>
            ) : null}

            {/* Billbowl highlights */}
            {bb.length > 0 ? (
              <View style={ws.section} testID="ws-billbowl">
                <Text style={ws.sectionH}>
                  <Text style={{ color: "#FFC800" }}>BB</Text> Billbowl Highlights
                </Text>
                {bb.map((h: any, i: number) => (
                  <Text key={i} style={ws.line}>
                    {formatBillbowlHighlight(h)}
                  </Text>
                ))}
                <Pressable
                  onPress={() => {
                    onClose();
                    onOpenBillbowl();
                  }}
                  style={ws.bbBtn}
                  testID="ws-open-billbowl"
                >
                  <Text style={ws.bbBtnTxt}>Abrir Billbowl</Text>
                  <Ionicons name="chevron-forward" size={14} color="#000" />
                </Pressable>
              </View>
            ) : null}

            {/* Hits / Flops */}
            {(data.hits?.length || 0) > 0 ? (
              <View style={ws.section}>
                <Text style={ws.sectionH}>🔥 Hits</Text>
                <Text style={[ws.line, { color: colors.green }]}>
                  {data.hits.join(", ")}
                </Text>
              </View>
            ) : null}
            {(data.flops?.length || 0) > 0 ? (
              <View style={ws.section}>
                <Text style={ws.sectionH}>💔 Baixa</Text>
                <Text style={[ws.line, { color: colors.red }]}>
                  {data.flops.join(", ")}
                </Text>
              </View>
            ) : null}
          </ScrollView>
          <View style={ws.footer}>
            <PrimaryButton
              title="Continuar"
              onPress={onClose}
              testID="weekly-summary-continue"
            />
          </View>
        </View>
      </View>
    </Modal>
  );
}

function formatBillbowlHighlight(h: any): string {
  const chart = h.chart_name || "Billbowl";
  const title = h.title || "";
  if (h.kind === "chart_debut") {
    return `${title || "Você"} estreia no ${chart} em #${h.rank}.`;
  }
  if (h.kind === "chart_number_one") {
    return `${title || "Você"} alcança o #1 no ${chart}!`;
  }
  if (h.kind === "chart_climb") {
    return `${title || "Você"} sobe ${h.delta} posições no ${chart} (agora #${h.rank}).`;
  }
  if (h.kind === "chart_new_peak") {
    return `${title || "Você"} atinge novo pico no ${chart} em #${h.rank}.`;
  }
  if (h.kind === "chart_reentry") {
    return `${title || "Você"} reentra no ${chart} em #${h.rank}.`;
  }
  if (h.kind === "chart_decline") {
    return `${title || "Você"} cai ${Math.abs(Number(h.delta || 0))} posições no ${chart} (agora #${h.rank}).`;
  }
  if (h.kind === "chart_hold") {
    return `${title || "Você"} permanece em #${h.rank} no ${chart}.`;
  }
  if (h.kind === "chart_exit") {
    return `${title || "Você"} sai do ${chart} após ocupar #${h.previous_rank}.`;
  }
  return `${chart}: ${title} ${h.rank ? `#${h.rank}` : ""}`.trim();
}

const ws = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.6)",
    justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: "#0F0F13",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    paddingTop: 20,
    maxHeight: "88%",
    borderTopWidth: 1,
    borderColor: colors.cyan + "22",
  },
  head: {
    flexDirection: "row",
    paddingHorizontal: 20,
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: "#1a1a1a",
    alignItems: "center",
  },
  headBadge: {
    color: colors.cyan,
    fontFamily: font.display,
    fontSize: 10,
    letterSpacing: 2,
    fontWeight: "800",
  },
  headTitle: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 22,
    marginTop: 2,
  },
  runtimeText: {
    color: colors.textMute,
    fontFamily: font.body,
    fontSize: 10,
    marginTop: 3,
  },
  closeBtn: {
    width: 36,
    height: 36,
    borderRadius: 999,
    backgroundColor: "#1a1a1a",
    alignItems: "center",
    justifyContent: "center",
  },
  section: {
    paddingHorizontal: 20,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: "#141419",
  },
  sectionH: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 13,
    letterSpacing: 0.5,
    marginBottom: 8,
  },
  line: {
    color: colors.textDim,
    fontFamily: font.body,
    fontSize: 13,
    marginTop: 3,
  },
  empty: {
    color: colors.textMute,
    fontStyle: "italic",
    fontSize: 12,
  },
  pillRow: {
    flexDirection: "row",
    gap: 10,
  },
  pill: {
    flex: 1,
    backgroundColor: "#151519",
    borderRadius: 10,
    padding: 10,
    alignItems: "center",
  },
  pillLbl: {
    color: colors.textMute,
    fontSize: 9,
    letterSpacing: 1.5,
    fontFamily: font.display,
    fontWeight: "700",
  },
  pillVal: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 16,
    marginTop: 4,
  },
  pillSub: {
    color: colors.textMute,
    fontSize: 8,
    marginTop: 3,
    textAlign: "center",
  },
  audienceDetails: {
    marginTop: 10,
    gap: 3,
  },
  bbBtn: {
    marginTop: 12,
    backgroundColor: "#FFC800",
    borderRadius: 999,
    paddingVertical: 10,
    paddingHorizontal: 16,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    alignSelf: "flex-start",
  },
  bbBtnTxt: {
    color: "#000",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 12,
    letterSpacing: 0.5,
  },
  footer: {
    padding: 20,
    borderTopWidth: 1,
    borderTopColor: "#1a1a1a",
  },
});
