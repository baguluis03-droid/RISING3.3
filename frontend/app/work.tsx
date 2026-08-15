/**
 * Early Career Hub — Work, Local Gigs & Professional Showcases.
 *
 * Canonical separation:
 *   - Work: weekly cash actions, no public-career promise.
 *   - Local gigs: immediate weekly actions that build the home market.
 *   - Showcases & clubs: event-system opportunities with applications,
 *     proposals, contracts, schedule and history.
 *
 * Festivals remain exclusively on /events.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, RefreshControl, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, getArtistId } from "@/src/api";
import { colors, font, radius, spacing } from "@/src/theme";
import { Card, Tag, GhostButton } from "@/src/ui";

type WorkTab = "job" | "gig" | "showcase";
type CareerTab = "applications" | "offers" | "schedule" | "history";

type WorkOption = {
  id: string; kind: "job" | "gig"; name: string; subtitle?: string; icon: string;
  weeks: number; energy_cost: number;
  money_range: [number, number];
  popularity_gain_range: [number, number];
  fans_range: [number, number];
  listeners_range: [number, number];
  hype_range: [number, number];
  inspiration_range: [number, number];
  min_home_pop: number;
  locked: boolean; lock_reason?: string | null; can_afford_energy: boolean;
};

type WorkOptions = {
  home_market: string;
  home_market_popularity: number;
  energy: number;
  money: number;
  active: any | null;
  jobs: WorkOption[];
  gigs: WorkOption[];
};

function isCircuitEvent(row: any) {
  return row?.event_type !== "festival" && !row?.annual_festival && !row?.festival;
}

function formatAudience(value: number) {
  const n = Math.max(0, Number(value || 0));
  if (n >= 1_000_000) return `${Number((n / 1_000_000).toFixed(1))}M+`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}K+`;
  return `${Math.round(n)}+`;
}

function displayOption(opt: WorkOption) {
  const isLegacyFestivalSlot = opt.id === "local_festival_slot" || /festival local/i.test(opt.name || "");
  if (!isLegacyFestivalSlot) return { name: opt.name, subtitle: opt.subtitle };
  return {
    name: "Palco comunitário local",
    subtitle: "Atividade semanal simplificada. Não é candidatura nem participação no sistema oficial de festivais.",
  };
}

export default function WorkScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ tab?: string }>();
  const [data, setData] = useState<WorkOptions | null>(null);
  const [eventsData, setEventsData] = useState<any>(null);
  const [tab, setTab] = useState<WorkTab>(params.tab === "showcases" ? "showcase" : "gig");
  const [careerTab, setCareerTab] = useState<CareerTab>("applications");
  const [busy, setBusy] = useState(false);
  const [loadingCircuit, setLoadingCircuit] = useState(false);
  const [circuitError, setCircuitError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [aid, setAid] = useState<string | null>(null);

  useEffect(() => {
    if (params.tab === "showcases") setTab("showcase");
  }, [params.tab]);

  const resolveArtist = useCallback(async () => {
    const id = await getArtistId();
    if (!id) {
      router.replace("/saves");
      return null;
    }
    setAid(id);
    return id;
  }, [router]);

  const loadWork = useCallback(async () => {
    const id = await resolveArtist();
    if (!id) return;
    try {
      setData(await api.workOptions(id));
    } catch (e: any) {
      Alert.alert("Erro", e?.message || "Falha ao carregar trabalho e shows locais");
    }
  }, [resolveArtist]);

  const loadCircuit = useCallback(async (silent = false) => {
    const id = await resolveArtist();
    if (!id) return;
    if (!silent) setLoadingCircuit(true);
    setCircuitError(null);
    try {
      setEventsData(await api.eventsOverview(id));
    } catch (e: any) {
      setCircuitError(e?.message || "Não foi possível carregar showcases e clubes.");
    } finally {
      setLoadingCircuit(false);
    }
  }, [resolveArtist]);

  useFocusEffect(useCallback(() => {
    loadWork();
    if (tab === "showcase") loadCircuit();
  }, [loadCircuit, loadWork, tab]));

  const selectTab = (next: WorkTab) => {
    setTab(next);
    if (next === "showcase" && !eventsData && !loadingCircuit) loadCircuit();
  };

  const start = async (opt: WorkOption) => {
    if (!aid) return;
    setBusy(true);
    try {
      const r = await api.workStart(aid, opt.kind, opt.id);
      Alert.alert("Marcado!", `${displayOption(opt).name} agendado. Avance a semana para resolver.\nEnergia: ${Math.round(r.energy_after)}%`);
      await loadWork();
    } catch (e: any) {
      Alert.alert("Não foi possível", e?.message || "Falha ao agendar atividade");
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    if (!aid) return;
    setBusy(true);
    try {
      const r = await api.workCancel(aid);
      Alert.alert("Cancelado", `Energia devolvida: +${Math.round(r.refund || 0)}`);
      await loadWork();
    } catch (e: any) {
      Alert.alert("Erro", e?.message || "Falha ao cancelar atividade");
    } finally {
      setBusy(false);
    }
  };

  const opportunities = useMemo(
    () => (eventsData?.available || []).filter(isCircuitEvent),
    [eventsData],
  );
  const circuitCareerRows = useMemo(() => {
    const key = careerTab === "schedule" ? "scheduled" : careerTab;
    return (eventsData?.[key] || []).filter(isCircuitEvent);
  }, [careerTab, eventsData]);

  const openEvent = (event: any) => router.push({ pathname: "/festival-detail", params: { eventId: event.id } });

  if (!data) {
    return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;
  }

  const list = tab === "job" ? data.jobs : data.gigs;

  return (
    <SafeAreaView testID="work-screen-ready" style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <View style={s.header}>
        <Pressable testID="work-back" onPress={() => router.back()} style={s.iconBtn}>
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <Text style={s.title}>Trabalho & Shows</Text>
        <View style={{ width: 38 }} />
      </View>

      <ScrollView
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => {
          setRefreshing(true);
          await loadWork();
          if (tab === "showcase") await loadCircuit(true);
          setRefreshing(false);
        }} tintColor={colors.cyan} />}
      >
        <Card>
          <View style={s.hudRow}>
            <View>
              <Text style={s.meta}>MERCADO NATAL</Text>
              <View style={s.marketRow}>
                <Text style={s.hudVal}>{data.home_market}</Text>
                <Tag color={colors.cyan}>POP {data.home_market_popularity.toFixed(2)}</Tag>
              </View>
            </View>
            <View style={{ alignItems: "flex-end" }}>
              <Text style={s.meta}>ENERGIA</Text>
              <Text style={[s.hudVal, { color: colors.yellow }]}>{Math.round(data.energy)}%</Text>
            </View>
          </View>
        </Card>

        {data.active && (
          <Card style={{ marginTop: spacing.md, borderColor: colors.cyan + "55" }}>
            <Text style={s.activeLabel}>ATIVIDADE DA SEMANA</Text>
            <Text style={s.activeName}>{data.active.name}</Text>
            <Text style={s.activeMeta}>
              {data.active.kind === "job" ? "Trabalho" : "Show local"} · {data.active.weeks} semana(s) · {Math.round(data.active.energy_cost)} energia
            </Text>
            <GhostButton testID="work-cancel" title="Cancelar (devolve 50% da energia)" onPress={cancel} />
          </Card>
        )}

        <View style={s.tabs}>
          <WorkTabButton id="gig" current={tab} icon="mic" label="Shows locais" onPress={selectTab} />
          <WorkTabButton id="showcase" current={tab} icon="sparkles" label="Showcases" onPress={selectTab} />
          <WorkTabButton id="job" current={tab} icon="briefcase" label="Trabalho" onPress={selectTab} />
        </View>

        {tab === "showcase" ? (
          <View testID="work-showcases-ready">
            <Text style={s.intro}>Showcases e clubes usam o sistema profissional de eventos: candidatura, proposta, contrato, agenda e histórico. Festivais continuam em uma área separada.</Text>

            {loadingCircuit && !eventsData ? (
              <View style={s.circuitLoading}><ActivityIndicator color={colors.pink} /><Text style={s.circuitMuted}>Carregando oportunidades profissionais…</Text></View>
            ) : circuitError && !eventsData ? (
              <View style={s.circuitEmpty} testID="work-showcases-error">
                <Ionicons name="alert-circle-outline" size={28} color={colors.pink} />
                <Text style={s.circuitEmptyTitle}>Showcases indisponíveis</Text>
                <Text style={s.circuitEmptyBody}>{circuitError}</Text>
                <Pressable onPress={() => loadCircuit()} style={s.retry}><Text style={s.retryText}>Tentar novamente</Text></Pressable>
              </View>
            ) : (
              <View testID="work-showcases-content-ready">
                <View style={s.sectionHeader}><Text style={s.sectionTitle}>Oportunidades disponíveis</Text><Text style={s.sectionMeta}>{opportunities.length}</Text></View>
                <View style={s.showcaseGrid}>
                  {opportunities.length ? opportunities.map((event: any) => (
                    <Pressable key={event.id} testID={`work-showcase-${event.id}`} onPress={() => openEvent(event)} style={s.showcaseCard}>
                      <LinearGradient colors={[event.visual?.primary || "#7B3CFF", event.visual?.secondary || "#FF3DA5", "#100B18"]} style={StyleSheet.absoluteFillObject} />
                      <View style={s.showcaseShade} />
                      <View style={s.showcaseBadge}><Text style={s.showcaseBadgeText}>TIER {event.tier || 1}</Text></View>
                      <Text style={s.showcaseName}>{event.name}</Text>
                      <Text style={s.showcaseVenue}>{event.venue_name || event.market}</Text>
                      <View style={s.factRow}>
                        <Fact icon="calendar-outline" text={`Semana ${event.event_week}`} />
                        <Fact icon="location-outline" text={event.market || "Mercado local"} />
                        <Fact icon="people-outline" text={formatAudience(event.projected_attendance || event.capacity || 0)} />
                      </View>
                      <View style={s.showcaseAction}><Text style={s.showcaseActionText}>VER OPORTUNIDADE</Text><Ionicons name="chevron-forward" size={14} color="#071018" /></View>
                    </Pressable>
                  )) : (
                    <View style={s.circuitEmpty}>
                      <Ionicons name="mic-outline" size={28} color={colors.textMute} />
                      <Text style={s.circuitEmptyTitle}>Nenhum showcase disponível</Text>
                      <Text style={s.circuitEmptyBody}>Avance a temporada para receber novas oportunidades profissionais.</Text>
                    </View>
                  )}
                </View>

                <View style={s.sectionHeader}><Text style={s.sectionTitle}>Minha carreira nos showcases</Text></View>
                <View style={s.careerTabs}>
                  {(["applications", "offers", "schedule", "history"] as CareerTab[]).map((id) => {
                    const labels: Record<CareerTab, string> = { applications: "Candidaturas", offers: "Propostas", schedule: "Agenda", history: "Histórico" };
                    const key = id === "schedule" ? "scheduled" : id;
                    const count = (eventsData?.[key] || []).filter(isCircuitEvent).length;
                    return (
                      <Pressable key={id} testID={`work-showcase-tab-${id}`} onPress={() => setCareerTab(id)} style={[s.careerTab, careerTab === id && s.careerTabActive]}>
                        <Text style={[s.careerTabText, careerTab === id && s.careerTabTextActive]}>{labels[id]}</Text>
                        {count ? <Text style={s.careerCount}>{count}</Text> : null}
                      </Pressable>
                    );
                  })}
                </View>
                <View style={s.careerList}>
                  {circuitCareerRows.length ? circuitCareerRows.map((row: any) => (
                    <Pressable key={row.id} testID={`work-showcase-career-${row.id}`} onPress={() => openEvent(row)} style={s.careerCard}>
                      <View style={{ flex: 1 }}>
                        <Text style={s.careerName}>{row.name || row.event_name}</Text>
                        <Text style={s.careerMeta}>{row.status_label || row.status || "Oportunidade"} · {row.market || row.venue_name || "Circuito local"}</Text>
                      </View>
                      <Ionicons name="chevron-forward" size={17} color={colors.textMute} />
                    </Pressable>
                  )) : <View style={s.careerEmpty}><Text style={s.careerEmptyText}>Nenhum registro nesta categoria.</Text></View>}
                </View>

                {__DEV__ ? (
                  <Pressable testID="open-contract-showcase-qa" onPress={() => router.push("/qa-contract-showcase")} style={s.qaLink}>
                    <Ionicons name="construct-outline" size={17} color="#D7AE56" />
                    <View style={{ flex: 1 }}><Text style={s.qaTitle}>Ferramenta de contratos — DEV/QA</Text><Text style={s.qaBody}>Amostras determinísticas fora do catálogo público.</Text></View>
                    <Ionicons name="chevron-forward" size={16} color="#D7AE56" />
                  </Pressable>
                ) : null}
              </View>
            )}
          </View>
        ) : (
          <>
            <Text style={s.intro}>
              {tab === "gig"
                ? `Shows locais são atividades semanais imediatas: aumentam sua popularidade em ${data.home_market} e trazem os primeiros fãs e ouvintes.`
                : "Trabalhos servem para fazer caixa enquanto sua música ainda não gera renda suficiente."}
            </Text>

            {list.map((opt) => {
              const lowEnergy = !opt.can_afford_energy;
              const disabled = !!data.active || opt.locked || lowEnergy || busy;
              const display = displayOption(opt);
              return (
                <View key={opt.id} testID={`work-option-${opt.id}`} style={[s.opt, opt.locked && { opacity: 0.55 }]}>
                  <View style={s.optIcon}><Ionicons name={opt.icon as any} size={22} color={colors.cyan} /></View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.optName}>{display.name}</Text>
                    {display.subtitle ? <Text style={s.optSub}>{display.subtitle}</Text> : null}
                    <View style={s.tagRow}>
                      <Tag color={colors.green}>${opt.money_range[0]}-${opt.money_range[1]}</Tag>
                      <Tag color={colors.yellow}>-{opt.energy_cost} ⚡</Tag>
                      {opt.popularity_gain_range[1] > 0 && <Tag color={colors.cyan}>+POP {opt.popularity_gain_range[0]}-{opt.popularity_gain_range[1]}</Tag>}
                      {opt.fans_range[1] > 0 && <Tag color={colors.pink}>+{opt.fans_range[0]}-{opt.fans_range[1]} fãs</Tag>}
                      {opt.listeners_range[1] > 0 && <Tag color={colors.purple}>+{opt.listeners_range[0]}-{opt.listeners_range[1]} ouv.</Tag>}
                    </View>
                    {opt.locked && opt.lock_reason && <Text style={s.lock}>🔒 {opt.lock_reason}</Text>}
                    {!opt.locked && lowEnergy && <Text style={s.lock}>⚡ Energia insuficiente</Text>}
                  </View>
                  <Pressable testID={`work-start-${opt.id}`} disabled={disabled} onPress={() => start(opt)} style={[s.startBtn, disabled && s.startBtnDisabled]}>
                    <Text style={[s.startBtnT, disabled && { color: colors.textMute }]}>Começar</Text>
                  </Pressable>
                </View>
              );
            })}

            <Text style={s.legal}>Uma atividade semanal por save. Shows locais são ações imediatas; showcases usam candidatura e contrato; festivais permanecem no catálogo oficial.</Text>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function WorkTabButton({ id, current, icon, label, onPress }: { id: WorkTab; current: WorkTab; icon: any; label: string; onPress: (tab: WorkTab) => void }) {
  const active = current === id;
  return (
    <Pressable testID={`work-tab-${id}`} onPress={() => onPress(id)} style={[s.tab, active && s.tabActive]}>
      <Ionicons name={icon} size={15} color={active ? colors.cyan : colors.textMute} />
      <Text numberOfLines={1} style={[s.tabT, active && s.tabTActive]}>{label}</Text>
    </Pressable>
  );
}

function Fact({ icon, text }: { icon: any; text: string }) {
  return <View style={s.fact}><Ionicons name={icon} size={13} color="rgba(255,255,255,.85)" /><Text style={s.factText}>{text}</Text></View>;
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lg, paddingBottom: spacing.sm },
  iconBtn: { width: 38, height: 38, borderRadius: 19, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  title: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 22 },
  hudRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  marketRow: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 4 },
  meta: { color: colors.textMute, fontFamily: font.display, fontSize: 10, letterSpacing: 1.6 },
  hudVal: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 18 },
  activeLabel: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", fontSize: 11, letterSpacing: 1.6 },
  activeName: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 16, marginTop: 4 },
  activeMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 2, marginBottom: 10 },
  tabs: { flexDirection: "row", gap: 7, marginTop: spacing.lg },
  tab: { flex: 1, minHeight: 48, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 5, paddingHorizontal: 6, borderRadius: 999, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border },
  tabActive: { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" },
  tabT: { color: colors.textDim, fontFamily: font.display, fontWeight: "700", fontSize: 10 },
  tabTActive: { color: colors.cyan, fontWeight: "900" },
  intro: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 12, marginBottom: 8, lineHeight: 18 },
  opt: { flexDirection: "row", alignItems: "center", gap: 12, padding: 12, borderRadius: radius.md, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border, marginTop: 10 },
  optIcon: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.cyan + "22", alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.cyan + "44" },
  optName: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  optSub: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2, lineHeight: 15 },
  tagRow: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 6 },
  lock: { color: colors.red, fontFamily: font.body, fontSize: 11, marginTop: 6 },
  startBtn: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: 999, backgroundColor: colors.cyan + "22", borderWidth: 1, borderColor: colors.cyan + "66" },
  startBtnDisabled: { backgroundColor: colors.bg3, borderColor: colors.border },
  startBtnT: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", fontSize: 12 },
  legal: { color: colors.textMute, fontFamily: font.body, fontSize: 11, textAlign: "center", marginTop: spacing.xl, lineHeight: 16 },
  circuitLoading: { minHeight: 180, alignItems: "center", justifyContent: "center", gap: 10 },
  circuitMuted: { color: colors.textMute, fontSize: 11 },
  sectionHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 22, marginBottom: 10 },
  sectionTitle: { color: colors.text, fontFamily: font.display, fontSize: 19, fontWeight: "900" },
  sectionMeta: { color: colors.textMute, fontWeight: "800" },
  showcaseGrid: { gap: 12 },
  showcaseCard: { minHeight: 205, borderRadius: 22, overflow: "hidden", padding: 17, justifyContent: "flex-end", borderWidth: 1, borderColor: "rgba(255,255,255,.14)" },
  showcaseShade: { ...StyleSheet.absoluteFillObject, backgroundColor: "rgba(4,3,10,.30)" },
  showcaseBadge: { position: "absolute", top: 15, left: 15, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: "rgba(12,8,20,.78)" },
  showcaseBadgeText: { color: "#fff", fontSize: 9, fontWeight: "900", letterSpacing: 1 },
  showcaseName: { color: "#fff", fontFamily: font.display, fontSize: 23, fontWeight: "900" },
  showcaseVenue: { color: "rgba(255,255,255,.78)", fontSize: 12, marginTop: 3 },
  factRow: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 12 },
  fact: { flexDirection: "row", alignItems: "center", gap: 5 },
  factText: { color: "rgba(255,255,255,.88)", fontSize: 10, fontWeight: "700" },
  showcaseAction: { alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 6, marginTop: 15, paddingHorizontal: 13, paddingVertical: 9, borderRadius: 13, backgroundColor: colors.cyan },
  showcaseActionText: { color: "#071018", fontSize: 10, fontWeight: "900" },
  circuitEmpty: { alignItems: "center", padding: 24, borderRadius: 20, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.bg2 },
  circuitEmptyTitle: { color: colors.text, fontFamily: font.display, fontSize: 17, fontWeight: "900", marginTop: 8, textAlign: "center" },
  circuitEmptyBody: { color: colors.textMute, fontSize: 11, lineHeight: 16, textAlign: "center", marginTop: 5 },
  retry: { marginTop: 10, paddingHorizontal: 18, paddingVertical: 11, backgroundColor: colors.cyan, borderRadius: 14 },
  retryText: { color: "#071018", fontWeight: "900" },
  careerTabs: { flexDirection: "row", gap: 7 },
  careerTab: { flex: 1, minHeight: 46, borderRadius: 14, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center", paddingHorizontal: 4 },
  careerTabActive: { backgroundColor: colors.cyan, borderColor: colors.cyan },
  careerTabText: { color: colors.textMute, fontSize: 8, fontWeight: "900" },
  careerTabTextActive: { color: "#071018" },
  careerCount: { position: "absolute", right: 5, top: 5, color: colors.yellow, fontSize: 8, fontWeight: "900" },
  careerList: { gap: 9, marginTop: 12 },
  careerCard: { minHeight: 72, flexDirection: "row", alignItems: "center", gap: 10, padding: 14, borderRadius: 17, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.bg2 },
  careerName: { color: colors.text, fontFamily: font.display, fontSize: 15, fontWeight: "900" },
  careerMeta: { color: colors.textMute, fontSize: 10, marginTop: 3 },
  careerEmpty: { alignItems: "center", padding: 18, borderRadius: 16, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.bg2 },
  careerEmptyText: { color: colors.textMute, fontSize: 10 },
  qaLink: { flexDirection: "row", alignItems: "center", gap: 10, marginTop: 22, padding: 13, borderRadius: 16, borderWidth: 1, borderColor: "rgba(215,174,86,.32)", backgroundColor: "rgba(17,14,24,.88)" },
  qaTitle: { color: "#F7F1E4", fontSize: 12, fontWeight: "900" },
  qaBody: { color: "#9E95A9", fontSize: 9, marginTop: 2 },
});
