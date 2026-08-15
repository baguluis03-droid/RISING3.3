import { useCallback, useRef, useState } from "react";
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, RefreshControl, Pressable, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId, clearArtistId } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { Card, StatChip, PrimaryButton, SectionTitle, Tag } from "@/src/ui";
import { AdvanceLoadingModal } from "@/components/home/AdvanceLoadingModal";
import { WeeklySummaryModal } from "@/components/home/WeeklySummaryModal";

export default function Home() {
  const router = useRouter();
  const [data, setData] = useState<any>(null);
  const [appNotifs, setAppNotifs] = useState<Record<string, number>>({});
  const [advancing, setAdvancing] = useState(false);
  const [summary, setSummary] = useState<any>(null);
  const [showSummary, setShowSummary] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const inFlight = useRef(false);

  const load = useCallback(async () => {
    const id = await getArtistId();
    if (!id) { router.replace("/saves"); return; }
    try {
      const [state, n] = await Promise.all([api.getState(id), api.worldNotifs(id)]);
      setData(state);
      setAppNotifs(n || {});
      // Prewarm the expensive Streamify read model while the player is on Home.
      // The cache key includes the current week, so this never serves a stale world.
      void api.worldStreamifyHome(id).catch(() => undefined);
    } catch (e: any) {
      if (String(e.message).includes("Save not found")) {
        await clearArtistId();
        router.replace("/saves");
      }
    }
  }, [router]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const advance = async () => {
    if (!data || inFlight.current) return;
    inFlight.current = true;
    setAdvancing(true);
    try {
      const res = await api.advanceWeek(data.artist.id);
      setSummary(res);
      // The authoritative weekly POST is complete, so the player can read the
      // summary immediately while Home refreshes behind the modal.
      setAdvancing(false);
      setShowSummary(true);
      void load();
    } catch (e: any) {
      setAdvancing(false);
      Alert.alert("Erro", e.message || "Falha ao avançar semana");
    } finally {
      inFlight.current = false;
    }
  };



  if (!data) {
    return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;
  }
  const { artist, state } = data;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <ScrollView
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 200 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} tintColor={colors.cyan} />}
      >
        {/* Header card */}
        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 14 }}>
            <View style={s.avatar}>
              <Text style={s.avatarTxt}>{artist.stage_name.charAt(0).toUpperCase()}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.name} testID="home-artist-name">{artist.stage_name}</Text>
              <View style={{ flexDirection: "row", gap: 6, marginTop: 4, flexWrap: "wrap" }}>
                <Tag color={colors.cyan}>NÍVEL {artist.level}</Tag>
                <Tag color={colors.pink}>{artist.primary_genre.toUpperCase()}</Tag>
                <Tag color={colors.yellow}>FAMA {artist.fame}</Tag>
              </View>
            </View>
            <Pressable testID="home-notifications-button" onPress={() => router.push("/notifications")} style={s.iconBtn}>
              <Ionicons name="notifications" size={18} color={colors.textMute} />
              {(appNotifs.notifications || 0) > 0 ? (
                <View style={s.notifBadge}>
                  <Text style={s.notifBadgeTxt}>{Math.min(99, appNotifs.notifications || 0)}</Text>
                </View>
              ) : null}
            </Pressable>
            <Pressable testID="home-settings-button" onPress={() => router.push("/settings")} style={s.iconBtn}>
              <Ionicons name="settings-outline" size={18} color={colors.textMute} />
            </Pressable>
          </View>
          <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 16 }}>
            <Text style={s.weekLabel}>SEMANA {state.week}</Text>
            <Text style={s.weekDate}>{state.fictional_date}</Text>
          </View>
        </Card>

        <View style={{ flexDirection: "row", gap: 10, marginTop: 14 }}>
          <StatChip testID="stat-money" icon="cash" label="Dinheiro" value={fmt.money(state.money)} color={colors.green} />
          <StatChip testID="stat-energy" icon="flash" label="Energia" value={`${Math.round(state.energy)}%`} color={colors.yellow} />
        </View>
        <View style={{ flexDirection: "row", gap: 10, marginTop: 10 }}>
          <StatChip testID="stat-hype" icon="rocket" label="Hype" value={`${Math.round(Number(artist.hype ?? 0))}`} color={colors.pink} />
          <StatChip testID="stat-inspiration" icon="bulb" label="Inspiração" value={`${Math.round(state.inspiration)}%`} color={colors.purple} />
        </View>

        {/* Compact last-week reminder card */}
        {summary && !showSummary ? (
          <Card style={{ marginTop: spacing.xl, borderColor: colors.cyan + "55" }}>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <View style={{ flex: 1 }}>
                <Text style={s.reportTitle}>Resumo da Semana {summary.week}</Text>
                <Text style={s.reportRow}>
                  {fmt.num(summary.weekly_streams)} streams · {fmt.money(summary.revenue)} royalties · +{fmt.num(summary.fans_gained)} fãs
                </Text>
              </View>
              <Pressable
                onPress={() => setShowSummary(true)}
                style={s.detailBtn}
                testID="home-open-summary-btn"
              >
                <Text style={s.detailBtnTxt}>Ver detalhes</Text>
              </Pressable>
            </View>
          </Card>
        ) : null}

        {/* Quick actions */}
        <SectionTitle>Ações rápidas</SectionTitle>
        <View style={{ flexDirection: "row", gap: 10 }}>
          <Pressable testID="quick-studio" onPress={() => router.push("/(tabs)/studio")} style={[s.quick, { borderColor: colors.cyan + "55" }]}>
            <Ionicons name="mic" size={22} color={colors.cyan} />
            <Text style={s.quickTxt}>Studio</Text>
          </Pressable>
          <Pressable testID="quick-social" onPress={() => router.push("/(tabs)/social")} style={[s.quick, { borderColor: colors.pink + "55" }]}>
            <Ionicons name="apps" size={22} color={colors.pink} />
            <Text style={s.quickTxt}>Social</Text>
          </Pressable>
          <Pressable testID="quick-career" onPress={() => router.push("/(tabs)/career")} style={[s.quick, { borderColor: colors.yellow + "55" }]}>
            <Ionicons name="star" size={22} color={colors.yellow} />
            <Text style={s.quickTxt}>Career</Text>
          </Pressable>
        </View>

        {/* Notifications reality pass */}
        <SectionTitle>Centro da carreira</SectionTitle>
        <Card style={{ borderColor: colors.cyan + "33" }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
            <View style={s.centerIcon}>
              <Ionicons name="notifications" size={22} color={colors.cyan} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.centerTitle}>Notificações agora ficam no sino</Text>
              <Text style={s.centerBody}>Relatórios de semana, streams, charts e alertas informativos não ocupam mais o Messages.</Text>
            </View>
            <Pressable
              onPress={() => router.push("/notifications")}
              style={s.detailBtn}
              testID="home-open-notifications"
            >
              <Text style={s.detailBtnTxt}>Abrir</Text>
            </Pressable>
          </View>
        </Card>
      </ScrollView>

      {/* Sticky Advance Week */}
      <View style={s.stickyWrap}>
        <PrimaryButton
          testID="advance-week-button"
          title={advancing ? "Processando semana..." : `Avançar para Semana ${state.week + 1}`}
          icon="play-forward"
          onPress={advance}
          disabled={advancing}
          style={{ paddingVertical: 18 }}
        />
      </View>

      <AdvanceLoadingModal
        visible={advancing}
        artistId={data?.artist?.id}
        fromWeek={Number(state?.week || 0)}
      />
      <WeeklySummaryModal
        visible={showSummary}
        data={summary}
        onClose={() => setShowSummary(false)}
        onOpenBillbowl={() => router.push("/social/billbowl")}
      />
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  avatar: { width: 60, height: 60, borderRadius: 30, backgroundColor: colors.pink + "33", borderWidth: 2, borderColor: colors.pink, alignItems: "center", justifyContent: "center" },
  avatarTxt: { color: colors.text, fontSize: 26, fontFamily: font.display, fontWeight: "900" },
  name: { color: colors.text, fontSize: 22, fontFamily: font.display, fontWeight: "800" },
  weekLabel: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", fontSize: 12, letterSpacing: 2 },
  weekDate: { color: colors.textMute, fontFamily: font.body, fontSize: 12 },
  iconBtn: { padding: 10, borderRadius: 999, backgroundColor: colors.bg3, position: "relative" },
  notifBadge: { position: "absolute", top: -4, right: -4, minWidth: 17, height: 17, borderRadius: 9, backgroundColor: colors.red, alignItems: "center", justifyContent: "center", paddingHorizontal: 4, borderWidth: 1, borderColor: colors.bg },
  notifBadgeTxt: { color: "#fff", fontFamily: font.display, fontSize: 9, fontWeight: "900" },
  reportTitle: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", marginBottom: 4 },
  reportRow: { color: colors.textDim, fontFamily: font.body, fontSize: 13, marginTop: 2 },
  detailBtn: { paddingHorizontal: 10, paddingVertical: 6, backgroundColor: colors.cyan + "22", borderRadius: 999 },
  detailBtnTxt: { color: colors.cyan, fontSize: 11, fontWeight: "700", fontFamily: font.display },
  quick: { flex: 1, backgroundColor: colors.bg2, borderRadius: radius.md, padding: 14, alignItems: "center", borderWidth: 1, gap: 6 },
  quickTxt: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 12 },
  centerIcon: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.cyan + "18", alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.cyan + "33" },
  centerTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  centerBody: { color: colors.textDim, fontFamily: font.body, fontSize: 12, lineHeight: 17, marginTop: 3 },
  empty: { color: colors.textMute, fontStyle: "italic", marginVertical: 10 },
  newsHead: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  newsBody: { color: colors.textDim, fontFamily: font.body, fontSize: 12, marginTop: 4, lineHeight: 18 },
  newsMeta: { color: colors.textMute, fontSize: 10, marginTop: 6 },
  stickyWrap: { position: "absolute", bottom: 86, left: 0, right: 0, paddingHorizontal: spacing.lg, paddingBottom: spacing.sm },
});

