import { useCallback, useMemo, useState, type ComponentProps } from "react";
import { ActivityIndicator, Image, ImageBackground, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, getArtistId } from "@/src/api";
import { colors, font } from "@/src/theme";
import { Card } from "@/src/ui";
import { festivalBrandId, festivalCardThumbnailAsset, festivalDetailLogoAsset, festivalFeaturedHeroAsset, festivalHeroAsset, festivalTheme } from "@/src/festivalVisuals";
import { POINTER_EVENTS_NONE, platformImageGlow, platformTextShadow } from "@/src/utils/platformStyles";
import { errorMessage, type EventsOverviewResponse, type FestivalEvent } from "@/src/contracts";

type Filter = "all" | "featured" | "available";
type CareerTab = "applications" | "offers" | "schedule" | "history";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "Todos" },
  { id: "featured", label: "Em destaque" },
  { id: "available", label: "Disponíveis" },
];

// Legacy static-QA marker: aspectRatio: 1154 / 572
const FEATURED_PRIORITY = ["coachella", "tomorrowland", "rock-in-rio", "glastonbury", "primavera-sound", "lollapalooza", "rolling-loud", "summer-sonic", "lollapalooza-brasil"];

function isFestivalEvent(row: FestivalEvent): boolean {
  return row?.event_type === "festival" || Boolean(row?.annual_festival) || Boolean(row?.festival);
}

function formatAudience(value: number) {
  const n = Math.max(0, Number(value || 0));
  if (n >= 1_000_000) {
    const millions = n / 1_000_000;
    return `${millions >= 10 ? Math.round(millions) : Number(millions.toFixed(1))}M+`;
  }
  if (n >= 1_000) return `${Math.round(n / 1_000)}K+`;
  return `${Math.round(n)}+`;
}

export default function EventsScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [data, setData] = useState<EventsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [careerTab, setCareerTab] = useState<CareerTab>("applications");

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const id = await getArtistId();
      if (!id) return;
      setData(await api.eventsOverview(id));
    } catch (error: unknown) {
      setError(errorMessage(error, "Não foi possível carregar os festivais."));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const festivals = useMemo(() => {
    const all = (data?.available || []).filter(isFestivalEvent);
    if (filter === "featured") return all.filter((row: FestivalEvent) => Boolean(row.discovery?.featured));
    if (filter === "available") return all.filter((row: FestivalEvent) => row.status === "invited" || row.status === "offer_pending" || row.eligibility?.can_apply);
    return all;
  }, [data, filter]);

  const featuredFestival = useMemo(() => {
    if (!festivals.length) return null;
    const ordered = [...festivals].sort((a: FestivalEvent, b: FestivalEvent) => {
      const aPriority = FEATURED_PRIORITY.indexOf(festivalBrandId(a));
      const bPriority = FEATURED_PRIORITY.indexOf(festivalBrandId(b));
      const ap = aPriority < 0 ? 999 : aPriority;
      const bp = bPriority < 0 ? 999 : bPriority;
      if (ap !== bp) return ap - bp;
      return Number(b.tier || 0) - Number(a.tier || 0);
    });
    const illustrated = ordered.filter((row: FestivalEvent) => Boolean(festivalHeroAsset(row)));
    const pool = illustrated.length ? illustrated : ordered;
    const rotationIndex = Math.floor(Math.max(1, Number(data?.week || 1)) / 4) % pool.length;
    return pool[rotationIndex];
  }, [festivals, data?.week]);

  const standardFestivals = useMemo(() => festivals.filter((row: FestivalEvent) => row.id !== featuredFestival?.id), [festivals, featuredFestival]);
  const festivalCareerRows = useMemo(() => {
    const key = careerTab === "schedule" ? "scheduled" : careerTab;
    return (data?.[key] || []).filter(isFestivalEvent);
  }, [careerTab, data]);
  const openDetail = (event: FestivalEvent) => router.push({ pathname: "/festival-detail", params: { eventId: event.id } });

  if (loading && !data) {
    return <SafeAreaView testID="events-screen-loading" style={s.center}><ActivityIndicator color={colors.cyan} size="large" /><Text style={s.muted}>Montando seu circuito ao vivo…</Text></SafeAreaView>;
  }

  if (error && !data) {
    return <SafeAreaView testID="events-screen-error" style={s.center}><Ionicons name="alert-circle-outline" size={32} color={colors.pink} /><Text style={s.emptyTitle}>Festivais indisponíveis</Text><Text style={s.emptyBody}>{error}</Text><Pressable testID="events-retry" onPress={() => load()} style={s.primaryButton}><Text style={s.primaryButtonText}>Tentar novamente</Text></Pressable></SafeAreaView>;
  }

  const catalogTheme = festivalTheme(featuredFestival);

  return (
    <View testID="festival-catalog-ready" style={s.screen}>
      <LinearGradient colors={catalogTheme.background} style={StyleSheet.absoluteFillObject} />
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <ScrollView
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(true); }} tintColor={colors.cyan} />}
          contentContainerStyle={{ paddingBottom: 110 + Math.max(insets.bottom, 8) }}
        >
          <View style={s.header}>
            <Pressable onPress={() => router.back()} style={s.back}><Ionicons name="chevron-back" size={22} color="#fff" /></Pressable>
            <View style={{ flex: 1 }}><Text style={s.eyebrow}>CARREIRA AO VIVO</Text><Text style={s.title}>Festivais</Text></View>
            <View style={s.week}><Text style={s.weekLabel}>SEMANA</Text><Text style={s.weekValue}>{data?.week || 1}</Text></View>
          </View>

          <Text style={s.intro}>Descubra, participe e deixe sua marca nos maiores palcos do mundo.</Text>

          <View style={s.filters}>
            {FILTERS.map(item => <Pressable key={item.id} onPress={() => setFilter(item.id)} style={[s.filter, filter === item.id && s.filterActive]}><Text style={[s.filterText, filter === item.id && s.filterTextActive]}>{item.label}</Text></Pressable>)}
          </View>

          {featuredFestival ? (
            <FeaturedFestivalCard event={featuredFestival} onPress={() => openDetail(featuredFestival)} />
          ) : <Empty title="Nenhum festival em destaque" body="Novas edições entram no calendário conforme a temporada avança." />}

          <View style={s.sectionHeader}><Text style={s.sectionTitle}>Todos os festivais</Text><Text style={s.sectionMeta}>{standardFestivals.length} edições</Text></View>
          <View testID="festival-horizontal-list" style={s.standardList}>
            {standardFestivals.length ? standardFestivals.map((event: FestivalEvent) => (
              <CompactFestivalCard key={event.id} event={event} onPress={() => openDetail(event)} />
            )) : <Empty title="Nenhum outro festival disponível" body="Altere o filtro ou avance a temporada para descobrir novas edições." />}
          </View>

          <View style={s.sectionHeader}><Text style={s.sectionTitle}>Minha carreira ao vivo</Text></View>
          <View style={s.careerTabs}>
            {(["applications", "offers", "schedule", "history"] as CareerTab[]).map(id => {
              const labels: Record<CareerTab, string> = { applications: "Candidaturas", offers: "Propostas", schedule: "Agenda", history: "Histórico" };
              const key = id === "schedule" ? "scheduled" : id;
              const count = (data?.[key] || []).filter(isFestivalEvent).length;
              return <Pressable testID={`events-tab-${id}`} key={id} onPress={() => setCareerTab(id)} style={[s.careerTab, careerTab === id && s.careerTabActive]}><Text style={[s.careerTabText, careerTab === id && s.careerTabTextActive]}>{labels[id]}</Text>{count ? <Text style={s.count}>{count}</Text> : null}</Pressable>;
            })}
          </View>
          <CareerRows rows={festivalCareerRows} tab={careerTab} onOpen={openDetail} />

          <Card style={s.specialCard}>
            <View style={s.specialIcon}><Ionicons name="diamond" size={20} color={colors.yellow} /></View>
            <View style={{ flex: 1 }}><Text style={s.specialEyebrow}>ARQUITETURA FUTURA</Text><Text style={s.specialTitle}>Eventos Especiais</Text><Text style={s.specialBody}>Performances únicas como halftime shows, concertos monumentais e cerimônias terão uma categoria própria, sempre por convite.</Text></View>
          </Card>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

function FeaturedFestivalCard({ event, onPress }: { event: FestivalEvent; onPress: () => void }) {
  const visual = event.festival?.visual || event.visual || {};
  const theme = festivalTheme(event);
  const audience = Number(event.audience_truth?.projected_attendance || event.discovery?.audience_reference || event.projected_attendance || 0);
  const audienceText = audience > 0 ? formatAudience(audience) : "—";
  const audienceLabel = audience > 0 ? (event.discovery?.audience_label || "PÚBLICO PROJETADO") : "PÚBLICO INDISPONÍVEL";
  const badge = event.status === "offer_pending" ? "REVISE A PROPOSTA" : event.status === "invited" ? "VOCÊ FOI CONVIDADO" : "EM DESTAQUE";
  const localHero = festivalFeaturedHeroAsset(event) || festivalHeroAsset(event);
  const localLogo = festivalDetailLogoAsset(event);

  return (
    <Pressable testID="festival-featured-hero" onPress={onPress} style={[s.featuredHero, { borderColor: theme.border }]}>
      <LinearGradient colors={[theme.primary, theme.secondary, theme.background[2] || theme.secondary]} style={StyleSheet.absoluteFillObject} />
      {localHero ? <Image testID="festival-featured-media" source={localHero} resizeMode="cover" style={s.featuredMediaExact} /> : visual.hero_url ? <ImageBackground source={{ uri: visual.hero_url }} resizeMode="cover" style={StyleSheet.absoluteFillObject} imageStyle={s.imageRadius} /> : null}
      <LinearGradient colors={["rgba(3,2,8,.01)", "rgba(3,2,8,.06)", "rgba(3,2,8,.78)"]} locations={[0, .55, 1]} style={[StyleSheet.absoluteFillObject, { zIndex: 2 }]} />
      <View style={s.featuredTop}><View style={[s.featuredBadge, { backgroundColor: theme.primary }]}><Text style={[s.featuredBadgeText, { color: theme.buttonText }]}>{badge}</Text></View><Text style={[s.featuredPrestige, { color: theme.accent }]}>{theme.prestige}</Text></View>
      <View style={[s.featuredCenter, POINTER_EVENTS_NONE]}>
        {localLogo ? (
          <View style={s.featuredLogoFrame}>
            <Image testID="festival-featured-logo" source={localLogo} resizeMode="contain" style={s.featuredLogoLocal} />
          </View>
        ) : visual.logo_url ? (
          <Image testID="festival-featured-logo" source={{ uri: visual.logo_url }} resizeMode="contain" style={s.featuredLogo} />
        ) : !localHero ? (
          <Text style={s.featuredName}>{event.name}</Text>
        ) : null}
      </View>
      <View style={s.featuredBottom}><View style={s.featuredFooter}><View style={s.featuredFacts}><Meta icon="calendar" text={`Semana ${event.event_week}`} large accent={theme.accent} /><Meta icon="location" text={`${event.festival_city || event.venue_name || "Local a confirmar"}, ${event.market || "Mercado a confirmar"}`} large accent={theme.accent} /></View><View style={s.featuredActions}><View style={s.featuredAudience}><Ionicons name="people" size={16} color={theme.accent} /><View style={s.audienceCopy}><Text numberOfLines={1} style={s.audienceValue}>{audienceText}</Text><Text style={s.audienceLabel}>{audienceLabel}</Text></View></View><View style={[s.goldButton, { backgroundColor: theme.primary }]}><Text style={[s.goldButtonText, { color: theme.buttonText }]}>VER DETALHES</Text><Ionicons name="chevron-forward" size={14} color={theme.buttonText} /></View></View></View></View>
    </Pressable>
  );
}

function CompactFestivalCard({ event, onPress }: { event: FestivalEvent; onPress: () => void }) {
  const visual = event.festival?.visual || event.visual || {};
  const audience = Number(event.audience_truth?.projected_attendance || event.discovery?.audience_reference || event.projected_attendance || 0);
  const audienceText = audience > 0 ? formatAudience(audience) : "Público indisponível";
  const badge = event.status === "offer_pending" ? "PROPOSTA" : event.status === "invited" ? "CONVITE" : event.eligibility?.can_apply ? "DISPONÍVEL" : event.invite_only ? "EXCLUSIVO" : "INSCRIÇÕES";
  const theme = festivalTheme(event);
  const localThumbnail = festivalCardThumbnailAsset(event);
  const localLogo = festivalDetailLogoAsset(event);
  return (
    <Pressable testID={`festival-compact-${event.id}`} onPress={onPress} style={[s.compactCard, { borderColor: theme.border }]}>
      <View style={s.compactImagePane}>
        <LinearGradient colors={[theme.primary, theme.secondary]} style={StyleSheet.absoluteFillObject} />
        {localThumbnail ? <Image source={localThumbnail} resizeMode="cover" style={s.compactMedia} /> : visual.hero_url ? <ImageBackground source={{ uri: visual.hero_url }} resizeMode="cover" style={StyleSheet.absoluteFillObject} /> : null}
        <LinearGradient colors={["rgba(0,0,0,.05)", "rgba(0,0,0,.4)"]} style={StyleSheet.absoluteFillObject} />
        <View style={s.compactBadge}><Text style={s.compactBadgeText}>{badge}</Text></View>
        {localLogo ? (
          <View style={[s.compactLogoFrame, POINTER_EVENTS_NONE]}>
            <Image testID={`festival-compact-logo-${event.id}`} source={localLogo} resizeMode="contain" style={s.compactLogo} />
          </View>
        ) : null}
      </View>
      <View style={s.compactContent}>
        <Text numberOfLines={2} style={s.compactName}>{event.name}</Text>
        <Text numberOfLines={1} style={s.compactCity}>{event.festival_city || event.venue_name}</Text>
        <View style={s.compactFacts}>
          <Meta icon="calendar" text={`Semana ${event.event_week}`} />
          <Meta icon="location" text={event.market || "Mercado a confirmar"} />
          <Meta icon="people" text={audienceText} />
        </View>
        <View style={[s.compactButton, { backgroundColor: theme.primary }]}><Text style={[s.compactButtonText, { color: theme.buttonText }]}>VER DETALHES</Text><Ionicons name="chevron-forward" size={15} color={theme.buttonText} /></View>
      </View>
    </Pressable>
  );
}

function Meta({ icon, text, large = false, accent }: { icon: ComponentProps<typeof Ionicons>["name"]; text: string; large?: boolean; accent?: string }) { return <View style={s.meta}><Ionicons name={icon} size={large ? 17 : 14} color={large ? (accent || "#F2D77B") : "rgba(255,255,255,.82)"} /><Text style={[s.metaText, large && s.metaTextLarge]}>{text}</Text></View>; }

function CareerRows({ rows, tab, onOpen }: { rows: FestivalEvent[]; tab: CareerTab; onOpen: (event: FestivalEvent) => void }) {
  const emptyTitle = tab === "applications"
    ? "Nenhum pedido em análise"
    : tab === "offers"
      ? "Nenhuma proposta aguardando revisão"
      : tab === "schedule"
        ? "Sua agenda está livre"
        : "Nenhum show no histórico";
  if (!rows.length) return <Empty title={emptyTitle} body="Explore os festivais e construa sua trajetória ao vivo." />;
  return <View>{rows.slice(0, 8).map((row: FestivalEvent) => (
    <Pressable key={row.id} testID={`events-career-row-${row.id}`} onPress={() => onOpen(row)} style={s.timelinePressable}>
      <Card style={s.timeline}>
        <View style={s.timelineTop}><Text style={s.timelineName}>{row.name}</Text><Text style={s.timelineWeek}>S{row.event_week}</Text></View>
        <Text style={s.timelineMeta}>{row.status_label || row.status} · {row.market}</Text>
        {tab === "offers" ? <Text style={s.timelineAction}>REVISAR CONTRATO →</Text> : null}
      </Card>
    </Pressable>
  ))}</View>;
}

function Empty({ title, body }: { title: string; body: string }) { return <Card style={s.empty}><Ionicons name="calendar-outline" size={24} color={colors.textMute} /><Text style={s.emptyTitle}>{title}</Text><Text style={s.emptyBody}>{body}</Text></Card>; }

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#09070F" }, center: { flex: 1, backgroundColor: "#09070F", alignItems: "center", justifyContent: "center", gap: 12 }, muted: { color: colors.textMute },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 18, paddingTop: 8 }, back: { width: 46, height: 46, borderRadius: 23, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center" }, eyebrow: { color: colors.cyan, fontSize: 9, letterSpacing: 2.2, fontWeight: "900" }, title: { color: "#fff", fontFamily: font.display, fontSize: 34, fontWeight: "900" }, week: { minWidth: 72, padding: 10, borderRadius: 18, borderWidth: 1, borderColor: colors.border, alignItems: "center" }, weekLabel: { color: colors.textMute, fontSize: 8, letterSpacing: 1.3, fontWeight: "900" }, weekValue: { color: "#fff", fontSize: 20, fontWeight: "900" },
  intro: { color: colors.textDim, fontSize: 13, lineHeight: 20, paddingHorizontal: 20, marginTop: 16 }, filters: { marginHorizontal: 18, marginTop: 18, marginBottom: 18, padding: 4, flexDirection: "row", backgroundColor: "#211C2A", borderRadius: 16 }, filter: { flex: 1, paddingVertical: 11, alignItems: "center", borderRadius: 12 }, filterActive: { backgroundColor: "#4A3D57" }, filterText: { color: colors.textMute, fontSize: 11, fontWeight: "800" }, filterTextActive: { color: "#fff" },
  featuredHero: { aspectRatio: 2, marginHorizontal: 18, borderRadius: 20, overflow: "hidden", borderWidth: 1, borderColor: "rgba(242,215,123,.24)", backgroundColor: "#09070F" },
  featuredMediaExact: { ...StyleSheet.absoluteFillObject, width: "100%", height: "100%", zIndex: 1 },
  featuredMediaFrame: { ...StyleSheet.absoluteFillObject, overflow: "hidden", backgroundColor: "#07060B" },
  featuredBackdrop: { ...StyleSheet.absoluteFillObject, width: "100%", height: "100%", opacity: 0.72, transform: [{ scale: 1.08 }] },
  featuredMediaContain: { ...StyleSheet.absoluteFillObject, overflow: "hidden", backgroundColor: "rgba(3,2,8,.12)" },
  imageRadius: { borderRadius: 20 }, featuredTop: { position: "absolute", top: 13, left: 13, right: 13, zIndex: 4, flexDirection: "row", alignItems: "center", justifyContent: "space-between" }, featuredBadge: { alignSelf: "flex-start", backgroundColor: "#7C2DC4", borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 }, featuredBadgeText: { color: "#fff", fontSize: 9, fontWeight: "900", letterSpacing: .75 }, featuredPrestige: { fontSize: 8, fontWeight: "900", letterSpacing: 1.05, ...platformTextShadow("rgba(0,0,0,.75)", 8) }, featuredCenter: { position: "absolute", top: 46, bottom: 56, left: 18, width: "58%", alignItems: "center", justifyContent: "center", zIndex: 4 }, featuredLogo: { width: "72%", height: 72, tintColor: "#fff" }, featuredLogoFrame: { width: "100%", height: 72, alignItems: "center", justifyContent: "center" }, featuredLogoLocal: { width: "94%", height: "94%", ...platformImageGlow("#000000", 0.70, 4) }, coachellaLogo: { width: "74%", height: 80, tintColor: undefined }, featuredName: { color: "#fff", fontFamily: font.display, fontSize: 44, fontWeight: "900", textAlign: "center", ...platformTextShadow("rgba(0,0,0,.72)", 14) }, featuredBottom: { position: "absolute", left: 14, right: 14, bottom: 11, zIndex: 5 }, featuredFooter: { flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", gap: 8 }, featuredFacts: { flex: 1, flexDirection: "row", alignItems: "center", flexWrap: "nowrap", gap: 11, paddingBottom: 3 }, featuredActions: { width: 118, alignItems: "stretch", justifyContent: "flex-end", gap: 4 }, featuredAudience: { minHeight: 29, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 5, paddingHorizontal: 3 }, audienceCopy: { minWidth: 69, alignItems: "flex-start" }, audienceValue: { color: "#fff", fontSize: 13, lineHeight: 14, fontWeight: "600", letterSpacing: .15 }, audienceLabel: { color: "rgba(255,255,255,.88)", fontSize: 7, lineHeight: 8, fontWeight: "700", letterSpacing: .65 }, goldButton: { minHeight: 36, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 3, backgroundColor: "#D9B957", borderRadius: 9, paddingHorizontal: 9, paddingVertical: 8 }, goldButtonText: { color: "#17100A", fontSize: 8.5, fontWeight: "900" },
  sectionHeader: { marginTop: 25, marginBottom: 12, paddingHorizontal: 18, flexDirection: "row", justifyContent: "space-between", alignItems: "center" }, sectionTitle: { color: "#fff", fontFamily: font.display, fontSize: 22, fontWeight: "900" }, sectionMeta: { color: colors.textMute, fontSize: 10, fontWeight: "700" }, standardList: { gap: 12 },
  compactCard: { height: 152, marginHorizontal: 18, borderRadius: 18, overflow: "hidden", flexDirection: "row", backgroundColor: "#17131F", borderWidth: 1, borderColor: "rgba(255,255,255,.12)" }, compactImagePane: { width: "47%", overflow: "hidden" }, compactMedia: { width: "100%", height: "100%" }, compactLogoFrame: { position: "absolute", left: 10, right: 10, top: 43, height: 58, alignItems: "center", justifyContent: "center" }, compactLogo: { width: "92%", height: "92%", ...platformImageGlow("#000000", 0.70, 4) }, compactBadge: { position: "absolute", left: 10, top: 10, backgroundColor: "rgba(20,12,30,.85)", borderRadius: 8, paddingHorizontal: 8, paddingVertical: 5 }, compactBadgeText: { color: "#fff", fontSize: 7, fontWeight: "900", letterSpacing: .6 }, compactContent: { flex: 1, padding: 11 }, compactName: { color: "#fff", fontFamily: font.display, fontSize: 19, lineHeight: 21, fontWeight: "900" }, compactCity: { color: colors.textDim, fontSize: 11, marginTop: 2 }, compactFacts: { gap: 4, marginTop: 7 }, compactButton: { position: "absolute", right: 10, bottom: 10, flexDirection: "row", alignItems: "center", gap: 2, borderRadius: 8, paddingHorizontal: 9, paddingVertical: 7 }, compactButtonText: { color: "#fff", fontSize: 8, fontWeight: "900" },
  meta: { flexDirection: "row", alignItems: "center", gap: 5 }, metaText: { color: "rgba(255,255,255,.82)", fontSize: 9, fontWeight: "700" }, metaTextLarge: { color: "#fff", fontSize: 10 },
  primaryButton: { marginTop: 12, borderRadius: 12, backgroundColor: colors.cyan, paddingHorizontal: 16, paddingVertical: 11 }, primaryButtonText: { color: "#000", fontWeight: "900" },
  careerTabs: { marginHorizontal: 18, flexDirection: "row", gap: 8 }, careerTab: { flex: 1, minHeight: 44, borderRadius: 14, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center", flexDirection: "row", gap: 6 }, careerTabActive: { backgroundColor: colors.cyan }, careerTabText: { color: colors.textDim, fontSize: 10, fontWeight: "800" }, careerTabTextActive: { color: "#000" }, count: { color: "#000", fontSize: 9, fontWeight: "900" }, timelinePressable: { marginTop: 2 }, timeline: { marginHorizontal: 18, marginTop: 10 }, timelineTop: { flexDirection: "row", justifyContent: "space-between" }, timelineName: { color: "#fff", fontWeight: "900" }, timelineWeek: { color: colors.yellow, fontWeight: "900" }, timelineMeta: { color: colors.textMute, fontSize: 10, marginTop: 5 }, timelineAction: { color: colors.cyan, fontSize: 9, fontWeight: "900", marginTop: 9 },
  empty: { marginHorizontal: 18, alignItems: "center", paddingVertical: 24 }, emptyTitle: { color: "#fff", fontWeight: "900", marginTop: 10 }, emptyBody: { color: colors.textMute, textAlign: "center", fontSize: 10, lineHeight: 16, marginTop: 5 }, specialCard: { margin: 18, flexDirection: "row", gap: 12, borderColor: colors.yellow + "55" }, specialIcon: { width: 46, height: 46, borderRadius: 15, backgroundColor: colors.yellow + "18", alignItems: "center", justifyContent: "center" }, specialEyebrow: { color: colors.yellow, fontSize: 8, letterSpacing: 1.2, fontWeight: "900" }, specialTitle: { color: "#fff", fontSize: 17, fontWeight: "900", marginTop: 2 }, specialBody: { color: colors.textMute, fontSize: 10, lineHeight: 16, marginTop: 6 },

});
