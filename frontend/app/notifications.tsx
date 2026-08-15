import { useCallback, useState } from "react";
import { Alert, View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";

import { WeeklySummaryModal } from "@/components/home/WeeklySummaryModal";
import { api, getArtistId } from "@/src/api";
import { colors, font, spacing } from "@/src/theme";
import { Card, Tag } from "@/src/ui";

function iconFor(category?: string, source?: string): any {
  const c = String(category || source || "").toLowerCase();
  if (c.includes("stream")) return "stats-chart";
  if (c.includes("chart")) return "trophy";
  if (c.includes("weekly")) return "calendar";
  if (c.includes("billbowl")) return "newspaper";
  if (c.includes("space")) return "planet";
  if (c.includes("work")) return "cash";
  return "notifications";
}

function colorFor(priority?: string, category?: string): string {
  if (priority === "urgent") return colors.red;
  if (priority === "high") return colors.yellow;
  const c = String(category || "").toLowerCase();
  if (c.includes("stream")) return colors.green;
  if (c.includes("billbowl") || c.includes("chart")) return colors.yellow;
  if (c.includes("space")) return colors.purple;
  return colors.cyan;
}

function isWeeklyReport(n: any): boolean {
  return String(n?.category || n?.metadata?.source_system || "").toLowerCase() === "weekly_report";
}

export default function NotificationsScreen() {
  const router = useRouter();
  const [aid, setAid] = useState<string | null>(null);
  const [items, setItems] = useState<any[]>([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [openingReportId, setOpeningReportId] = useState<string | null>(null);
  const [historicalSummary, setHistoricalSummary] = useState<any | null>(null);
  const [showHistoricalSummary, setShowHistoricalSummary] = useState(false);

  const load = useCallback(async () => {
    const id = await getArtistId();
    if (!id) { router.replace("/saves"); return; }
    setAid(id);
    const res = await api.notifications(id, { limit: 120 });
    setItems(res?.notifications || []);
    setUnread(Number(res?.unread_total || 0));
    setLoading(false);
  }, [router]);

  useFocusEffect(useCallback(() => { load().catch(() => setLoading(false)); }, [load]));

  const markAllRead = async () => {
    if (!aid) return;
    await api.notificationsReadAll(aid);
    await load();
  };

  const markOneRead = async (n: any) => {
    if (!aid || n?.read) return;
    await api.notificationRead(aid, n.id).catch(() => null);
    setItems((xs) => xs.map((x) => x.id === n.id ? { ...x, read: true } : x));
    setUnread((u) => Math.max(0, u - 1));
  };

  const openNotification = async (n: any) => {
    if (!aid || openingReportId) return;
    await markOneRead(n);
    if (!isWeeklyReport(n)) return;

    setOpeningReportId(String(n.id));
    try {
      const metadata = n.metadata || {};
      const reportId = String(metadata.weekly_report_id || "").trim();
      const reportWeek = Number(metadata.report_week ?? n.created_week ?? 0);
      const report = reportId
        ? await api.weeklyReportById(aid, reportId)
        : reportWeek > 0
          ? await api.weeklyReportByWeek(aid, reportWeek)
          : null;
      if (!report) throw new Error("Relatório semanal não encontrado.");
      setHistoricalSummary(report);
      setShowHistoricalSummary(true);
    } catch (error: any) {
      Alert.alert(
        "Relatório indisponível",
        error?.message || "Não foi possível abrir este resumo semanal.",
      );
    } finally {
      setOpeningReportId(null);
    }
  };

  return (
    <SafeAreaView style={s.safe} edges={["top"]}>
      <View style={s.header}>
        <Pressable onPress={() => router.back()} style={s.iconBtn} testID="notifications-back">
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={s.kicker}>CENTRAL</Text>
          <Text style={s.title}>Notificações</Text>
        </View>
        {unread > 0 ? (
          <Pressable onPress={markAllRead} style={s.readAll} testID="notifications-read-all">
            <Text style={s.readAllTxt}>Marcar lidas</Text>
          </Pressable>
        ) : null}
      </View>

      {loading ? (
        <View style={s.center}><ActivityIndicator color={colors.cyan} /></View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} tintColor={colors.cyan} />}
        >
          <Card style={s.infoCard}>
            <Ionicons name="information-circle" size={20} color={colors.cyan} />
            <Text style={s.infoText}>
              Aqui ficam atualizações informativas da carreira. Convites, contratos e decisões continuam no Messages.
            </Text>
          </Card>

          {items.length === 0 ? (
            <View style={s.emptyWrap}>
              <Ionicons name="notifications-off" size={42} color={colors.textMute} />
              <Text style={s.emptyTitle}>Sem notificações ainda</Text>
              <Text style={s.emptyBody}>Avance semanas, lance músicas e acompanhe seus relatórios aqui.</Text>
            </View>
          ) : null}

          {items.map((n) => {
            const accent = colorFor(n.priority, n.category || n.source_app);
            const opening = openingReportId === String(n.id);
            const weekly = isWeeklyReport(n);
            return (
              <Pressable key={n.id} onPress={() => void openNotification(n)} testID={`notification-${n.id}`} disabled={opening}>
                <Card style={[s.item, !n.read && { borderColor: accent + "99" }]}>
                  <View style={[s.itemIcon, { backgroundColor: accent + "22" }]}>
                    {opening ? (
                      <ActivityIndicator size="small" color={accent} />
                    ) : (
                      <Ionicons name={iconFor(n.category, n.source_app)} size={20} color={accent} />
                    )}
                    {!n.read && !opening ? <View style={[s.unreadDot, { backgroundColor: accent }]} /> : null}
                  </View>
                  <View style={{ flex: 1 }}>
                    <View style={s.itemTop}>
                      <Text style={s.itemTitle}>{n.title || "Atualização"}</Text>
                      {n.created_week ? <Tag color={accent}>SEM {n.created_week}</Tag> : null}
                    </View>
                    {n.body ? <Text style={s.itemBody}>{n.body}</Text> : null}
                    <View style={s.itemFooter}>
                      <Text style={s.itemMeta}>{String(n.category || n.source_app || "system").toUpperCase()}</Text>
                      {weekly ? (
                        <View style={s.detailHint}>
                          <Text style={[s.detailHintText, { color: accent }]}>Abrir resumo</Text>
                          <Ionicons name="chevron-forward" size={13} color={accent} />
                        </View>
                      ) : null}
                    </View>
                  </View>
                </Card>
              </Pressable>
            );
          })}
        </ScrollView>
      )}

      <WeeklySummaryModal
        visible={showHistoricalSummary}
        data={historicalSummary}
        onClose={() => setShowHistoricalSummary(false)}
        onOpenBillbowl={() => router.push("/social/billbowl")}
      />
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.lg, paddingVertical: 12, gap: 12, borderBottomWidth: 1, borderBottomColor: colors.border },
  iconBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  kicker: { color: colors.cyan, fontFamily: font.display, fontSize: 11, fontWeight: "900", letterSpacing: 2 },
  title: { color: colors.text, fontFamily: font.display, fontSize: 23, fontWeight: "900" },
  readAll: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999, backgroundColor: colors.cyan + "22", borderWidth: 1, borderColor: colors.cyan + "55" },
  readAllTxt: { color: colors.cyan, fontFamily: font.display, fontSize: 12, fontWeight: "800" },
  infoCard: { flexDirection: "row", gap: 10, alignItems: "flex-start", marginBottom: 14, borderColor: colors.cyan + "33" },
  infoText: { flex: 1, color: colors.textDim, fontFamily: font.body, fontSize: 12, lineHeight: 18 },
  emptyWrap: { alignItems: "center", paddingVertical: 56, paddingHorizontal: 20 },
  emptyTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 18, marginTop: 12 },
  emptyBody: { color: colors.textMute, fontFamily: font.body, fontSize: 13, textAlign: "center", marginTop: 6, lineHeight: 19 },
  item: { flexDirection: "row", gap: 12, marginBottom: 10, alignItems: "flex-start" },
  itemIcon: { width: 42, height: 42, borderRadius: 21, alignItems: "center", justifyContent: "center", position: "relative" },
  unreadDot: { position: "absolute", top: 2, right: 2, width: 9, height: 9, borderRadius: 5, borderWidth: 1, borderColor: colors.bg2 },
  itemTop: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 4 },
  itemTitle: { flex: 1, color: colors.text, fontFamily: font.display, fontSize: 15, fontWeight: "800" },
  itemBody: { color: colors.textDim, fontFamily: font.body, fontSize: 13, lineHeight: 19 },
  itemFooter: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10, marginTop: 8 },
  itemMeta: { flex: 1, color: colors.textMute, fontFamily: font.display, fontSize: 10, letterSpacing: 1.2, fontWeight: "800" },
  detailHint: { flexDirection: "row", alignItems: "center", gap: 2 },
  detailHintText: { fontFamily: font.display, fontSize: 10, fontWeight: "900" },
});
