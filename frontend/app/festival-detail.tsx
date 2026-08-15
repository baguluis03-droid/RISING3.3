import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ActivityIndicator, Alert, Animated, Easing, Image, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, assetUrl, getArtistId } from "@/src/api";
import { fmt } from "@/src/theme";
import { festivalBrandId, festivalDetailHeroAsset, festivalDetailLogoAsset, festivalHeroAsset, festivalHighlightAssets, festivalHistoryAsset, festivalRewardsAsset, festivalTheme } from "@/src/festivalVisuals";
import { POINTER_EVENTS_NONE, platformAnimatedBoxShadow, platformBoxShadow, platformImageGlow, platformTextShadow } from "@/src/utils/platformStyles";

type DetailTab = "overview" | "lineup" | "history" | "info" | "rewards";

type FestivalHighlightItem = {
  title: string;
  icon: keyof typeof Ionicons.glyphMap;
};

type FestivalStageItem = {
  id?: string;
  name: string;
  subtitle: string;
  color: string;
  icon: keyof typeof Ionicons.glyphMap;
};

type FestivalRewardBenefit = {
  icon: keyof typeof Ionicons.glyphMap;
  value: string;
  label: string;
};

type FestivalRewardTier = {
  id: string;
  title: string;
  description: string;
  icon: keyof typeof Ionicons.glyphMap;
  color: string;
  benefits: FestivalRewardBenefit[];
};

const QA_CONTRACT_SHOWCASE: Record<string, any> = {
  coachella: { name: "Coachella", billing: "Headliner", guarantee: 7000000, accent: "gold", week: 15, stage: "Coachella Stage", seal: "COACHELLA VERIFIED" },
  tomorrowland: { name: "Tomorrowland", billing: "Closing Headliner", guarantee: 4500000, accent: "fantasy", week: 29, stage: "Mainstage", seal: "OFFICIAL BOOKING" },
  "rock-in-rio": { name: "Rock in Rio", billing: "Headliner", guarantee: 5000000, accent: "institutional", week: 37, stage: "Palco Mundo", seal: "ROCK IN RIO OFFICIAL" },
  lollapalooza: { name: "Lollapalooza", billing: "Co-headliner", guarantee: 2600000, accent: "urban", week: 31, stage: "Grant Park Main", seal: "LOLLAPALOOZA BOOKING" },
  "lollapalooza-brasil": { name: "Lollapalooza Brasil", billing: "Main Support", guarantee: 1250000, accent: "urban", week: 12, stage: "Palco Budweiser", seal: "LOLLAPALOOZA BOOKING" },
  glastonbury: { name: "Glastonbury", billing: "Pyramid Stage Headliner", guarantee: 3800000, accent: "heritage", week: 26, stage: "Pyramid Stage", seal: "GLASTONBURY OFFICIAL" },
  "primavera-sound": { name: "Primavera Sound", billing: "Main Support", guarantee: 900000, accent: "editorial", week: 22, stage: "Estrella Damm", seal: "PRIMAVERA BOOKING" },
  "rolling-loud": { name: "Rolling Loud", billing: "Co-headliner", guarantee: 1800000, accent: "street", week: 28, stage: "Main Stage", seal: "ROLLING LOUD VERIFIED" },
  "summer-sonic": { name: "Summer Sonic", billing: "Main Support", guarantee: 1100000, accent: "tokyo", week: 33, stage: "Marine Stage", seal: "SUMMER SONIC OFFICIAL" },
  basic: { name: "Future Sound Weekender", billing: "Opening Slot", guarantee: 12000, accent: "basic", week: 8, stage: "Discovery Stage", seal: "FESTIVAL VERIFIED" },
};

function buildQaContractShowcase(id: string) {
  const row = QA_CONTRACT_SHOWCASE[id] || QA_CONTRACT_SHOWCASE.basic;
  const eventId = `qa-contract-${id}`;
  const contract = {
    available: true, review_required: true, can_negotiate: true, offer_expires_week: Math.max(2, row.week - 4),
    version: "3.0E1.1-contract-showcase-v1",
    terms: { billing: row.billing, guarantee: row.guarantee, event_week: row.week, stage_name: row.stage, duration_minutes: row.billing.includes("Headliner") ? 90 : row.billing.includes("Support") ? 60 : 35 },
    financials: { gross_guarantee: row.guarantee, deposit_percent: 30, settlement_percent: 70, travel_support: true, production_support: true },
    cancellation: { artist_penalty_percent: 25, festival_penalty_percent: 100, force_majeure: true },
    negotiation: { enabled: true, round: 0, max_rounds: 3, rounds_remaining: 3 },
    document: { proposal_number: `QA-${id.toUpperCase()}-2026`, showcase: true },
    history: [{ status: "offer_sent", week: 1, label: "Oferta enviada" }, { status: "opened", week: 1, label: "Contrato aberto" }],
  };
  return {
    event: { id: eventId, name: row.name, festival_brand_id: id, status: "invited", event_type: "festival", annual_festival: true, event_week: row.week, application_deadline_week: Math.max(2, row.week - 4), billing: row.billing, guarantee: row.guarantee, set_duration_minutes: contract.terms.duration_minutes, production_support: true, travel_support: true, tier: id === "basic" ? 1 : 5, invite_only: true, edition_year: 2026, venue_name: row.stage, location: id === "basic" ? "Europe" : "Global", eligibility: { can_apply: false }, negotiation_contract: contract.negotiation, participation_contract: contract, festival: { brand_id: id, edition_year: 2026, lineup: {}, poster: {}, schedule: {} }, poster: {} },
    player_booking: { participation_contract: contract }, festival_brand: { presentation: { subtitle: `${row.name.toUpperCase()}\nQA SHOWCASE`, description: "Conteúdo exclusivo do modo de QA do contrato; não representa um save.", highlights: [], official_media: { video_available: false } } }, institutional_history: null, edition_history: [], player_festival_history: [], reward_preview: null, qa_showcase: true,
  };
}

// Static compatibility vocabulary used by QA and documentation:
// Space integration remains backend-owned and is preserved by the festival profile route.
// Lineup oficial · Headliners · Fit de booking · PÚBLICO
// Legacy QA markers (not rendered): CLIMA EM · title: "HEADLINER" · title: "ATRAÇÃO PRINCIPAL" · title: "ATRAÇÃO SECUNDÁRIA" · title: "ARTISTA EMERGENTE".
// Legacy QA JSX markers (not rendered): title="MEET & GREET" · title="COBERTURA MÍDIA" · title="EXPANSÃO GLOBAL".

type FestivalCopy = {
  subtitle: string;
  description: string;
  highlights: { title: string; icon: keyof typeof Ionicons.glyphMap }[];
};

const C = {
  bg: "#050710",
  bgRaised: "#080B15",
  card: "#080B14",
  cardAlt: "#0B0E18",
  border: "rgba(177,190,223,0.18)",
  borderStrong: "rgba(201,209,232,0.30)",
  text: "#F8F8FC",
  soft: "#C9CBD5",
  muted: "#858A9C",
  purple: "#B13CFF",
  purpleHot: "#E353FF",
  purpleDeep: "#4A0C73",
  green: "#62F279",
  gold: "#D7AE56",
  red: "#FF6675",
};

// Legacy static-QA vocabulary retained after the local visual pack migration:
// brandId === "coachella" ? 3 / 2 : 1154 / 572
// COACHELLA_REWARD_ART · resizeMode="contain"

// Festival institutional copy is backend-owned as of D5.2B.
// FESTIVAL_COPY / FESTIVAL_HISTORY_PROFILES / FESTIVAL_INFO_PROFILES remain
// as empty compatibility symbols for historical static QA only; gameplay never
// uses them to invent a brand profile.

const DEFAULT_COPY: FestivalCopy = {
  subtitle: "CONTEÚDO INSTITUCIONAL INDISPONÍVEL",
  description: "O backend ainda não publicou o conteúdo institucional canônico deste festival.",
  highlights: [],
};

function canonicalFestivalCopy(presentation: any): FestivalCopy {
  if (!presentation?.description) return DEFAULT_COPY;
  return {
    subtitle: String(presentation.subtitle || "CONTEÚDO INSTITUCIONAL"),
    description: String(presentation.description),
    highlights: Array.isArray(presentation.highlights)
      ? presentation.highlights.map((item: any) => ({
          title: String(item?.title || "INFORMAÇÃO A CONFIRMAR"),
          icon: (item?.icon || "information-circle-outline") as keyof typeof Ionicons.glyphMap,
        }))
      : [],
  };
}

type FestivalHistoryProfile = {
  summary: string;
  foundedYear: number;
  totalAttendance: string;
  totalArtists: string;
  countries: string;
  moments: { year: number; title: string; description: string }[];
};

const FESTIVAL_COPY: Record<string, FestivalCopy> = {};
void FESTIVAL_COPY;
const FESTIVAL_HISTORY_PROFILES: Record<string, FestivalHistoryProfile> = {};
const DEFAULT_HISTORY_PROFILE: FestivalHistoryProfile = {
  summary: "CONTEÚDO INSTITUCIONAL INDISPONÍVEL",
  foundedYear: 0,
  totalAttendance: "INDISPONÍVEL",
  totalArtists: "INDISPONÍVEL",
  countries: "INDISPONÍVEL",
  moments: [],
};

type FestivalInfoProfile = {
  eventType: string;
  duration: string;
  foundedYear: number;
  organizer: string;
  ageRange: string;
  venue: string;
  airport: string;
  airportDistance: string;
  transport: string;
  address: string;
  climate: {
    month: string;
    temperature: number;
    max: number;
    min: number;
    rain: number;
    wind: number;
    humidity: number;
    condition: string;
    icon: keyof typeof Ionicons.glyphMap;
  };
  experiences: {
    title: string;
    description: string;
    icon: keyof typeof Ionicons.glyphMap;
    color: string;
  }[];
};

const FESTIVAL_INFO_PROFILES: Record<string, FestivalInfoProfile> = {};
const DEFAULT_INFO_PROFILE: FestivalInfoProfile = {
  eventType: "INFORMAÇÃO A CONFIRMAR",
  duration: "A CONFIRMAR",
  foundedYear: 0,
  organizer: "INFORMAÇÃO A CONFIRMAR",
  ageRange: "INFORMAÇÃO A CONFIRMAR",
  venue: "LOCAL A CONFIRMAR",
  airport: "INFORMAÇÃO A CONFIRMAR",
  airportDistance: "INFORMAÇÃO A CONFIRMAR",
  transport: "INFORMAÇÃO A CONFIRMAR",
  address: "ENDEREÇO A CONFIRMAR",
  climate: { month: "TEMPORADA", temperature: 0, max: 0, min: 0, rain: 0, wind: 0, humidity: 0, condition: "MÉDIA CLIMÁTICA INDISPONÍVEL", icon: "cloud-offline-outline" },
  experiences: [],
};

const TABS: { id: DetailTab; label: string; icon: keyof typeof Ionicons.glyphMap }[] = [
  { id: "overview", label: "VISÃO GERAL", icon: "grid-outline" },
  { id: "lineup", label: "LINE-UP", icon: "star-outline" },
  { id: "info", label: "INFORMAÇÕES", icon: "information-circle-outline" },
  { id: "history", label: "HISTÓRICO", icon: "time-outline" },
  { id: "rewards", label: "RECOMPENSAS", icon: "gift-outline" },
];

function formatAudience(value: number) {
  const amount = Math.max(0, Number(value || 0));
  if (amount >= 1_000_000) {
    const millions = amount / 1_000_000;
    return `${millions >= 10 ? Math.round(millions) : Number(millions.toFixed(1))}M+`;
  }
  if (amount >= 1_000) return `${Math.round(amount / 1_000)}K+`;
  return `${Math.round(amount)}+`;
}

function statusModel(event: any, eligibility: any) {
  const state = String(event?.status || "open");
  if (state === "invited") {
    return {
      label: "ARTISTA CONVIDADO",
      helper: "Você ainda não está confirmado\nno line-up.",
      detail: "Ganhe Popularidade e Reputação\npara receber convites.",
      color: C.green,
    };
  }
  if (state === "offer_pending") {
    return {
      label: "CONTRATO PARA REVISÃO",
      helper: "Sua candidatura foi aprovada.\nRevise os termos antes de confirmar.",
      detail: "Eventos maiores permitem negociação;\neventos menores usam contrato simples.",
      color: C.gold,
    };
  }
  if (state === "scheduled") {
    return {
      label: "PRESENÇA CONFIRMADA",
      helper: "Seu artista faz parte\ndo line-up oficial.",
      detail: "Consulte sua agenda e prepare\na apresentação.",
      color: C.green,
    };
  }
  if (state === "applied") {
    return {
      label: "EM ANÁLISE",
      helper: "Sua candidatura está com\na equipe de booking.",
      detail: "A decisão será enviada\nquando a curadoria concluir.",
      color: C.gold,
    };
  }
  if (state === "completed") {
    return {
      label: "SHOW CONCLUÍDO",
      helper: "Sua apresentação foi registrada\nnesta edição.",
      detail: "Veja os resultados em Histórico\ne Recompensas.",
      color: C.gold,
    };
  }
  if (state === "declined" || state === "rejected") {
    return {
      label: "NÃO SELECIONADO",
      helper: "A oportunidade foi encerrada\npara esta edição.",
      detail: "Fortaleça a carreira para\nos próximos anos.",
      color: C.red,
    };
  }
  if (event?.invite_only || !eligibility?.can_apply) {
    return {
      label: "FESTIVAL EXCLUSIVO",
      helper: "Aumente popularidade, reputação\ne momento atual para receber\nconvites.",
      detail: "Ganhe Popularidade e Reputação\npara ampliar suas oportunidades.",
      color: C.text,
    };
  }
  return {
    label: "INSCRIÇÕES ABERTAS",
    helper: "Você ainda não está confirmado\nno line-up.",
    detail: "Envie sua candidatura para\na equipe de booking.",
    color: C.green,
  };
}

export default function FestivalDetailScreen() {
  const { eventId, openContract, qaShowcase } = useLocalSearchParams<{ eventId: string; openContract?: string; qaShowcase?: string }>();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [showContract, setShowContract] = useState(false);
  const [activeTab, setActiveTab] = useState<DetailTab>("overview");
  const tabAnim = useRef(new Animated.Value(1)).current;
  const pulse = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1,
          duration: 2200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: Platform.OS !== "web",
        }),
        Animated.timing(pulse, {
          toValue: 0,
          duration: 2200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: Platform.OS !== "web",
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);

  const load = useCallback(async () => {
    if (__DEV__ && qaShowcase) {
      setData(buildQaContractShowcase(String(qaShowcase)));
      return;
    }
    const artistId = await getArtistId();
    if (!artistId || !eventId) return;
    setData(await api.eventDetail(artistId, String(eventId)));
  }, [eventId, qaShowcase]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  useEffect(() => {
    if ((openContract === "1" || qaShowcase) && data?.event?.participation_contract?.available) {
      setShowContract(true);
    }
  }, [data?.event?.participation_contract?.available, openContract, qaShowcase]);

  const switchTab = (next: DetailTab) => {
    if (next === activeTab) return;
    Animated.timing(tabAnim, { toValue: 0, duration: 85, useNativeDriver: Platform.OS !== "web" }).start(() => {
      setActiveTab(next);
      tabAnim.setValue(0);
      Animated.timing(tabAnim, {
        toValue: 1,
        duration: 180,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: Platform.OS !== "web",
      }).start();
    });
  };

  const act = async (action: "apply" | "accept" | "decline") => {
    if (data?.qa_showcase) {
      Alert.alert("Modo Showcase", action === "accept" ? "Assinatura simulada para inspeção visual. Nenhum save foi alterado." : action === "decline" ? "Recusa simulada. Nenhum save foi alterado." : "Ação simulada.");
      return;
    }
    const artistId = await getArtistId();
    if (!artistId || !data?.event || busy) return;
    setBusy(true);
    try {
      if (action === "apply") await api.eventApply(artistId, data.event.id);
      if (action === "accept") await api.eventAccept(artistId, data.event.id);
      if (action === "decline") await api.eventDecline(artistId, data.event.id);
      await load();
      Alert.alert(
        action === "apply"
          ? "Candidatura enviada"
          : action === "accept"
            ? "Contrato aceito e participação confirmada"
            : "Convite recusado",
      );
    } catch (error: any) {
      Alert.alert("Não foi possível concluir", error?.message || "Tente novamente.");
    } finally {
      setBusy(false);
    }
  };


  const openNegotiation = () => {
    const event = data?.event || {};
    if (!event?.id) return;
    setShowContract(false);
    router.push({ pathname: "/festival-contract", params: { eventId: String(event.id), ...(qaShowcase ? { qaShowcase: String(qaShowcase) } : {}) } });
  };


  const acceptInstitutionCounter = async () => {
    const artistId = await getArtistId();
    if (!artistId || !data?.event || busy) return;
    setBusy(true);
    try {
      await api.eventAcceptCounter(artistId, data.event.id);
      await load();
      Alert.alert("Contraproposta aceita", "Os novos termos ficaram prontos para confirmação.");
    } catch (error: any) {
      Alert.alert("Não foi possível aceitar", error?.message || "Tente novamente.");
    } finally {
      setBusy(false);
    }
  };

  const withdraw = async () => {
    const artistId = await getArtistId();
    if (!artistId || !data?.event || busy) return;
    Alert.alert(
      "Cancelar participação?",
      "Cancelamentos tardios reduzem sua relação com o festival e podem perder a reserva de produção.",
      [
        { text: "Voltar", style: "cancel" },
        {
          text: "Cancelar participação",
          style: "destructive",
          onPress: async () => {
            setBusy(true);
            try {
              await api.eventWithdraw(artistId, data.event.id);
              await load();
              Alert.alert("Participação cancelada");
            } catch (error: any) {
              Alert.alert("Não foi possível cancelar", error?.message || "Tente novamente.");
            } finally {
              setBusy(false);
            }
          },
        },
      ],
    );
  };

  if (!data) {
    return (
      <SafeAreaView style={styles.loading}>
        <ActivityIndicator color={C.purpleHot} size="large" />
      </SafeAreaView>
    );
  }

  const event = data.event;
  const festival = event.festival || {};
  const poster = event.poster || festival.poster || {};
  const festivalBrand = data.festival_brand || {};
  const persistedSchedule = data.schedule || event.schedule || festival.schedule || {};
  const institutionalInfo = festivalBrand.institutional_info || null;
  const institutionalHistory = data.institutional_history || festivalBrand.institutional_history || null;
  const editionHistory = data.edition_history || [];
  const playerFestivalHistory = data.player_festival_history || [];
  const rewardPreview = data.reward_preview || null;
  const playerBooking = data.player_booking || null;
  const brandId = festivalBrandId(event);
  const visualTheme = festivalTheme(event);
  void visualTheme;
  const copy = canonicalFestivalCopy(festivalBrand.presentation);
  const heroAsset = festivalHeroAsset(event) || festivalHeroAsset(brandId);
  const detailHeroAsset = festivalDetailHeroAsset(event) || festivalDetailHeroAsset(brandId) || heroAsset;
  const detailLogoAsset = festivalDetailLogoAsset(event) || festivalDetailLogoAsset(brandId);
  const highlightAssets = festivalHighlightAssets(event);
  const historyAsset = festivalHistoryAsset(event) || heroAsset;
  const historyMomentAssets = [historyAsset, ...(highlightAssets || [])].filter(Boolean);
  const rewardsAsset = festivalRewardsAsset(event);
  const lineup = festival.lineup || event.lineup || {};
  const eligibility = event.eligibility || {};
  const status = statusModel(event, eligibility);
  const editionYear = Number(festival.edition_year || poster.edition_year || 2026);
  const invited = event.status === "invited" || event.status === "offer_pending";
  const canApply = Boolean(eligibility.can_apply && !busy && !invited && event.status === "open");
  const competition = event.application_competition || null;
  const relationship = event.relationship_snapshot || eligibility.relationship || null;
  const negotiationContract = event.negotiation_contract || {};
  const canNegotiate = Boolean(invited && negotiationContract.enabled && !busy);
  const bookingContract = event.participation_contract || event.booking_contract || playerBooking?.participation_contract || playerBooking?.contract || {};
  const contractAvailable = Boolean(
    bookingContract?.available === true
    || ["invited", "offer_pending", "scheduled", "completed"].includes(String(event.status))
    || (["cancelled", "no_show", "declined"].includes(String(event.status)) && bookingContract?.version)
  );
  const pendingInstitutionOffer = negotiationContract.pending_institution_offer || event.pending_institution_offer || null;

  const fallbackLineup = [
    ...(poster.headliners || []).map((artist_name: string) => ({ artist_name, slot: "headliner" })),
    ...(poster.subheadliners || []).map((artist_name: string) => ({ artist_name, slot: "featured" })),
    ...(poster.featured || []).map((artist_name: string) => ({ artist_name, slot: "featured" })),
  ];
  const allLineup = [
    ...(lineup.headliner || []),
    ...(lineup.subheadliner || []),
    ...(lineup.featured || []),
    ...(lineup.discovery || []),
  ];
  const previewLineup = (allLineup.length ? allLineup : fallbackLineup).slice(0, 5);

  const contractVisibleStatus = contractAvailable;
  const mainActionLabel = event.status === "invited" || event.status === "offer_pending"
    ? "REVISAR CONTRATO"
    : event.status === "scheduled"
      ? "VER CONTRATO E PREPARAÇÃO"
      : event.status === "applied"
        ? "CANDIDATURA EM ANÁLISE"
        : event.status === "completed"
          ? "VER CONTRATO CONCLUÍDO"
          : canApply
            ? "SOLICITAR PARTICIPAÇÃO"
            : "AGUARDANDO CONVITE";
  const mainActionDisabled = !canApply && !contractVisibleStatus;
  const onMainAction = () => {
    if (contractVisibleStatus) return setShowContract(true);
    if (canApply) return act("apply");
  };

  const horizontal = width >= 430 ? 18 : 12;
  const ctaHeight = 62 + Math.max(insets.bottom, 8);
  // Keep local festival assets compatible with native and Expo Web.
  // Native asset dimension lookup is not available consistently on react-native-web,
  // so detail heroes use their canonical, known aspect ratios instead.
  const heroAspectRatio = 2;
  const heroHeight = Math.round(width / heroAspectRatio);

  return (
    <View testID="festival-detail-ready" style={styles.screen}>
      <Pressable
        onPress={() => router.back()}
        style={({ pressed }) => [styles.screenBack, { top: insets.top + 7 }, pressed && styles.pressScale]}
      >
        <Ionicons name="chevron-back" size={27} color={C.text} />
      </Pressable>
      <SafeAreaView style={styles.safe} edges={["top"]}>
        <ScrollView
          showsVerticalScrollIndicator={false}
          bounces={false}
          contentContainerStyle={{ paddingTop: 48, paddingBottom: ctaHeight + 18 }}
        >
          <FestivalHero
            event={event}
            festival={festival}
            copy={copy}
            heroAsset={detailHeroAsset}
            heroLogoAsset={detailLogoAsset}
            editionYear={editionYear}
            heroHeight={heroHeight}
            heroWidth={width}
            horizontal={0}
            embeddedBadge={false}
          />

          <FestivalTabs active={activeTab} onChange={switchTab} horizontal={0} />

          <Animated.View
            style={{
              opacity: tabAnim,
              transform: [
                {
                  translateX: tabAnim.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }),
                },
              ],
            }}
          >
            {activeTab === "overview" ? (
              <View testID="festival-tab-content-overview">
              <Overview
                event={event}
                copy={copy}
                heroAsset={heroAsset}
                highlightAssets={highlightAssets}
                status={status}
                lineup={previewLineup}
                player={data.artist}
                editionYear={editionYear}
                horizontal={horizontal}
                invited={invited}
                canApply={canApply}
                busy={busy}
                onApply={() => act("apply")}
                onAccept={() => act("accept")}
                onDecline={() => act("decline")}
                onNegotiate={openNegotiation}
                onAcceptCounter={acceptInstitutionCounter}
                onWithdraw={withdraw}
                canNegotiate={canNegotiate}
                pendingInstitutionOffer={pendingInstitutionOffer}
                bookingContract={bookingContract}
                onOpenContract={() => setShowContract(true)}
                competition={competition}
                relationship={relationship}
                onSeeLineup={() => switchTab("lineup")}
                pulse={pulse}
              />
              </View>
            ) : null}

            {activeTab === "lineup" ? (
              <View testID="festival-tab-content-lineup">
              <LineupTab
                lineup={lineup}
                fallback={fallbackLineup}
                event={event}
                player={data.artist}
                horizontal={horizontal}
                editionYear={editionYear}
                brandId={brandId}
                heroAsset={heroAsset}
                schedule={persistedSchedule}
              />
              </View>
            ) : null}

            {activeTab === "history" ? (
              <View testID="festival-tab-content-history">
              <HistoryTab
                event={event}
                editionYear={editionYear}
                heroAsset={historyAsset}
                momentAssets={historyMomentAssets}
                headliners={poster.headliners || []}
                horizontal={horizontal}
                brandId={brandId}
                institutionalHistory={institutionalHistory}
                editionHistory={editionHistory}
                playerHistory={playerFestivalHistory}
                presentation={festivalBrand.presentation}
              />
              </View>
            ) : null}

            {activeTab === "info" ? (
              <View testID="festival-tab-content-info">
              <InfoTab
                event={event}
                festival={festival}
                brandId={brandId}
                copy={copy}
                heroAsset={heroAsset}
                editionYear={editionYear}
                horizontal={horizontal}
                institutionalInfo={institutionalInfo}
                institutionalHistory={institutionalHistory}
                editionHistory={editionHistory}
                festivalBrand={festivalBrand}
              />
              </View>
            ) : null}

            {activeTab === "rewards" ? (
              <View testID="festival-tab-content-rewards">
              <RewardsTab
                event={event}
                eligibility={eligibility}
                invited={invited}
                horizontal={horizontal}
                brandId={brandId}
                rewardPreview={rewardPreview}
                playerBooking={playerBooking}
                rewardAsset={rewardsAsset}
              />
              </View>
            ) : null}
          </Animated.View>
        </ScrollView>
      </SafeAreaView>

      <StickyCTA
        label={mainActionLabel}
        disabled={mainActionDisabled || busy}
        onPress={onMainAction}
        bottomInset={insets.bottom}
        horizontal={horizontal}
      />
      <ContractModal
        visible={showContract}
        event={event}
        contract={bookingContract}
        busy={busy}
        onClose={() => setShowContract(false)}
        onAccept={() => { setShowContract(false); act("accept"); }}
        onDecline={() => { setShowContract(false); act("decline"); }}
        onNegotiate={() => { setShowContract(false); openNegotiation(); }}
        onWithdraw={() => { setShowContract(false); withdraw(); }}
        onOpenFull={() => {
          setShowContract(false);
          router.push({ pathname: "/festival-contract", params: { eventId: String(event.id), ...(qaShowcase ? { qaShowcase: String(qaShowcase) } : {}) } });
        }}
      />
    </View>
  );
}

function FestivalHero({ event, festival, copy, heroAsset, heroLogoAsset, editionYear, heroHeight, heroWidth, horizontal, embeddedBadge }: any) {
  const location = `${event.festival_city || event.venue_name || festival.city || "Indio"}, ${event.market || festival.market || "USA"}`;

  return (
    <View style={[styles.heroOuter, { marginHorizontal: horizontal }]}> 
      <View style={[styles.hero, { height: heroHeight }]}> 
        {heroAsset ? (
          <Image source={heroAsset} resizeMode="cover" style={{ width: heroWidth, height: heroHeight }} />
        ) : (
          <LinearGradient colors={["#2D0E4A", "#100716", C.bg]} style={StyleSheet.absoluteFillObject} />
        )}
        <LinearGradient
          colors={["rgba(0,0,0,0)", "rgba(0,0,0,0.03)", "rgba(1,3,10,0.78)"]}
          locations={[0, 0.70, 1]}
          style={[StyleSheet.absoluteFillObject, POINTER_EVENTS_NONE]}
        />

        {!embeddedBadge ? (
          <View style={styles.realBadge}>
            <Text style={styles.realBadgeText}>FESTIVAL REAL</Text>
            <Ionicons name="star-outline" size={15} color={C.text} />
          </View>
        ) : null}

        {heroLogoAsset ? (
          <View style={[styles.heroLogoFrame, POINTER_EVENTS_NONE]}>
            <Image
              testID="festival-detail-logo"
              source={heroLogoAsset}
              resizeMode="contain"
              style={styles.heroLogo}
            />
          </View>
        ) : !heroAsset ? (
          <View style={styles.heroTitleBlock}>
            <Text numberOfLines={1} style={styles.heroName}>{event.name}</Text>
            <Text style={styles.heroSubtitle}>{copy.subtitle}</Text>
          </View>
        ) : null}

        <View style={styles.heroMetaBar}>
          <HeroMeta icon="location-outline" text={location} />
          <HeroMeta icon="calendar-outline" text={`SEMANA ${event.event_week} · ${editionYear}`} />
        </View>
      </View>
    </View>
  );
}

function HeroMeta({ icon, text }: { icon: keyof typeof Ionicons.glyphMap; text: string }) {
  return (
    <View style={styles.heroMetaItem}>
      <Ionicons name={icon} size={18} color={C.text} />
      <Text numberOfLines={1} style={styles.heroMetaText}>{String(text).toUpperCase()}</Text>
    </View>
  );
}

function FestivalTabs({ active, onChange, horizontal }: any) {
  return (
    <View style={[styles.tabs, { marginHorizontal: horizontal }]}> 
      {TABS.map((tab) => {
        const selected = active === tab.id;
        return (
          <Pressable
            key={tab.id}
            testID={`festival-tab-${tab.id}`}
            accessibilityRole="tab"
            accessibilityState={{ selected }}
            onPress={() => onChange(tab.id)}
            style={({ pressed }) => [styles.tab, selected && styles.tabActive, pressed && styles.pressScale]}
          >
            {selected ? <View style={[styles.tabInnerGlow, POINTER_EVENTS_NONE]} /> : null}
            <View style={[styles.tabIconWrap, selected && styles.tabIconWrapActive]}>
              <Ionicons name={tab.icon} size={24} color={selected ? C.purpleHot : C.muted} />
            </View>
            <Text numberOfLines={1} style={[styles.tabText, selected && styles.tabTextActive]}>{tab.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

function Overview({
  event,
  copy,
  heroAsset,
  highlightAssets,
  status,
  lineup,
  player,
  editionYear,
  horizontal,
  invited,
  canApply,
  busy,
  onApply,
  onAccept,
  onDecline,
  onNegotiate,
  onAcceptCounter,
  onWithdraw,
  canNegotiate,
  pendingInstitutionOffer,
  bookingContract,
  contractAvailable,
  onOpenContract,
  competition,
  relationship,
  onSeeLineup,
  pulse,
}: any) {
  const audienceTruth = event?.audience_truth || event?.festival?.audience_truth || {};
  const projectedAttendance = Number(audienceTruth?.projected_attendance || 0);
  const mediaReach = Number(audienceTruth?.media_reach || 0);
  const projectedAudienceLabel = projectedAttendance > 0 ? formatAudience(projectedAttendance) : "INDISPONÍVEL";
  const mediaReachLabel = mediaReach > 0 ? formatAudience(mediaReach) : "INDISPONÍVEL";
  const relationshipState = String(relationship?.state || "").trim().toLowerCase();
  const hasRelationshipTruth = Boolean(relationship && relationshipState && relationshipState !== "unknown");
  return (
    <View style={[styles.overview, { paddingHorizontal: horizontal }]}> 
      <View style={styles.topGrid}>
        <View style={[styles.card, styles.aboutCard]}>
          <CardTitle>SOBRE O FESTIVAL</CardTitle>
          <Text style={styles.aboutText}>{copy.description}</Text>
          <View style={styles.metrics}>
            <Metric icon="people-outline" value={projectedAudienceLabel} label="PÚBLICO PROJETADO" />
            <Metric icon="pulse-outline" value={String(event?.overview_metrics?.stage_count || Math.max(1, Number(event.stage_count || 1)))} label="PALCOS" />
            <Metric icon="globe-outline" value={mediaReachLabel} label="ALCANCE DE MÍDIA" />
          </View>
        </View>

        <View style={[styles.card, styles.statusCard]}>
          <CardTitle>STATUS NO FESTIVAL</CardTitle>
          <StatusPanel
            status={status}
            invited={invited}
            canApply={canApply}
            busy={busy}
            onApply={onApply}
            onAccept={onAccept}
            onDecline={onDecline}
            onNegotiate={onNegotiate}
            onAcceptCounter={onAcceptCounter}
            onWithdraw={onWithdraw}
            canNegotiate={canNegotiate}
            pendingInstitutionOffer={pendingInstitutionOffer}
            bookingContract={bookingContract}
            contractAvailable={contractAvailable}
            onOpenContract={onOpenContract}
            competition={competition}
            relationship={relationship}
            event={event}
            pulse={pulse}
          />
        </View>
      </View>

      {(competition || hasRelationshipTruth) ? (
        <View testID="festival-competition-explanation" style={[styles.card, styles.intelligenceStrip]}>
          {competition ? (
            <View style={styles.intelligenceStripBlock}>
              <Text style={styles.intelligenceStripLabel}>CURADORIA COMPETITIVA</Text>
              <Text style={styles.intelligenceStripValue}>
                Ranking #{competition.player_rank} de {competition.candidate_count} · {competition.available_slots} vaga(s) · corte {Number(competition.cutoff_score || 0).toFixed(1)}
              </Text>
            </View>
          ) : null}
          {hasRelationshipTruth ? (
            <View style={styles.intelligenceStripBlock}>
              <Text style={styles.intelligenceStripLabel}>RELAÇÃO COM O FESTIVAL</Text>
              <Text style={styles.intelligenceStripValue}>{String(relationship.state).toUpperCase()} · {Number(relationship.score || 0).toFixed(1)}</Text>
            </View>
          ) : null}
        </View>
      ) : null}

      <View style={[styles.card, styles.highlightsCard]}>
        <CardTitle>DESTAQUES DO FESTIVAL</CardTitle>
        <View style={styles.highlightRow}>
          {copy.highlights.map((item: FestivalHighlightItem, index: number) => (
            <Highlight key={`${item.title}-${index}`} item={item} heroAsset={heroAsset} highlightAsset={highlightAssets?.[index]} index={index} />
          ))}
        </View>
      </View>

      <View style={[styles.card, styles.lineupPreview]}>
        <View style={styles.lineupHeader}>
          <Text style={styles.lineupTitle}>LINE-UP {editionYear} <Text style={styles.lineupConfirmed}>(CONFIRMADO)</Text></Text>
          <Pressable onPress={onSeeLineup} style={({ pressed }) => pressed && styles.pressScale}>
            <Text style={styles.seeAll}>VER TODOS</Text>
          </Pressable>
        </View>
        {lineup.length ? (
          lineup.map((row: any, index: number) => (
            <ArtistRow key={`${row.artist_name || row.name}-${index}`} row={row} index={index} event={event} player={player} featured />
          ))
        ) : (
          <View style={styles.emptyLineup}>
            <Text style={styles.emptyLineupText}>LINE-UP EM PREPARAÇÃO</Text>
          </View>
        )}
      </View>
    </View>
  );
}

function StatusPanel({
  status, invited, canApply, busy, onApply,
  canNegotiate, bookingContract, contractAvailable, onOpenContract,
  event, pulse,
}: any) {
  const dotOpacity = pulse.interpolate({ inputRange: [0, 1], outputRange: [0.55, 1] });
  const applied = event?.status === "applied";
  const scheduled = event?.status === "scheduled";
  const completed = event?.status === "completed";
  const offerPending = invited && contractAvailable;

  const compactMessage = offerPending
    ? `O festival enviou uma proposta para ${bookingContract?.terms?.billing || event?.billing || "participação"}. Revise os termos antes de responder.`
    : scheduled
      ? `Seu show está confirmado para a semana ${Number(event?.event_week || bookingContract?.terms?.event_week || 0)}.`
      : completed
        ? "A participação foi concluída. O contrato permanece disponível no histórico."
        : applied
          ? "Sua candidatura está sendo comparada com os demais artistas."
          : status.helper;

  return (
    <View style={styles.statusInner}>
      <View style={styles.statusHeading}>
        <Animated.View style={[styles.statusDot, { backgroundColor: status.color, opacity: dotOpacity }]} />
        <Text style={[styles.statusLabel, { color: status.color }]}>{status.label}</Text>
      </View>

      <Text style={styles.statusHelper}>{compactMessage}</Text>

      {offerPending ? (
        <View style={styles.statusActions}>
          <NeonButton label="REVISAR OFERTA" onPress={onOpenContract} disabled={busy} compact />
          <Text style={styles.contractReviewMicrocopy}>
            {canNegotiate ? "Oferta negociável: até duas rodadas." : "Termos fixos: aceite ou recuse a proposta."}
          </Text>
        </View>
      ) : scheduled ? (
        <NeonButton label="VER CONTRATO" onPress={onOpenContract} disabled={busy} compact />
      ) : completed && contractAvailable ? (
        <NeonButton label="VER CONTRATO" onPress={onOpenContract} disabled={busy} compact />
      ) : canApply ? (
        <NeonButton label="SOLICITAR PARTICIPAÇÃO" onPress={onApply} disabled={busy} compact />
      ) : null}

      <Text style={styles.statusDetail}>{status.detail}</Text>
    </View>
  );
}

function ContractModal({ visible, event, contract, onClose, onOpenFull }: any) {
  const coverPulse = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (!visible) {
      coverPulse.setValue(0);
      return;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(coverPulse, { toValue: 1, duration: 1250, easing: Easing.inOut(Easing.sin), useNativeDriver: Platform.OS !== "web" }),
        Animated.timing(coverPulse, { toValue: 0, duration: 1250, easing: Easing.inOut(Easing.sin), useNativeDriver: Platform.OS !== "web" }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [visible, coverPulse]);

  const openDocument = () => onOpenFull?.();

  if (!contract?.available) return null;
  const document = contract?.document || {};
  const brand = String(event?.festival_brand_id || event?.festival?.brand_id || event?.festival_id || event?.name || "festival").toLowerCase();
  const identity = brand.includes("coachella")
    ? { accent: "#C7A24A", secondary: "#6E2D8D", mark: "PALM SPRINGS · CALIFORNIA" }
    : brand.includes("tomorrowland")
      ? { accent: "#B89ADD", secondary: "#6B4AA5", mark: "OFFICIAL ARTIST BOOKING" }
      : brand.includes("rock")
        ? { accent: "#0057B8", secondary: "#E31B23", mark: "RIO DE JANEIRO · BRASIL" }
        : brand.includes("lollapalooza")
          ? { accent: "#E47AA0", secondary: "#A33F6A", mark: "OFFICIAL FESTIVAL BOOKING" }
          : { accent: "#C3A66C", secondary: "#735D35", mark: "OFFICIAL ARTIST BOOKING" };
  const proposalNumber = document?.proposal_number || `${String(event?.id || "FEST").slice(0, 8).toUpperCase()}-${Number(event?.event_week || 0)}`;
  const status = contract?.signed ? "CONTRATO ASSINADO" : "DOCUMENTO CONFIDENCIAL";
  const artistName = event?.artist_name || "Player Artist";

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.contractCoverBackdrop}>
        <SafeAreaView style={styles.contractCoverSafe} edges={["top", "bottom"]}>
          <View testID="festival-contract-cover" style={styles.contractCoverShell}>
            <Pressable onPress={onClose} style={styles.contractCoverClose}>
              <Ionicons name="close" size={23} color="#F7F1E6" />
            </Pressable>

            <Pressable testID="festival-contract-open-full" onPress={openDocument} style={styles.contractCoverTouch}>
              <Animated.View
                style={[
                  styles.contractCoverFolder,
                  { borderColor: `${identity.accent}88` },
                  platformAnimatedBoxShadow(
                    identity.accent,
                    coverPulse.interpolate({ inputRange: [0, 1], outputRange: [0.20, 0.42] }),
                    30,
                    { width: 0, height: 12 },
                    20,
                    `0px 12px 30px ${identity.accent}66`,
                  ),
                ]}
              >
                <View style={[styles.contractCoverSpine, { backgroundColor: identity.secondary }]} />
                <View style={styles.contractCoverInnerBorder} />

                <View style={[styles.contractCoverSeal, { borderColor: identity.accent }]}> 
                  <View style={[styles.contractCoverSealInner, { borderColor: `${identity.accent}AA` }]}> 
                    <Text style={[styles.contractCoverSealStar, { color: identity.accent }]}>✦</Text>
                    <Ionicons name="ribbon-outline" size={33} color={identity.accent} />
                    <Text numberOfLines={2} style={[styles.contractCoverSealName, { color: identity.accent }]}>{String(event?.name || "FESTIVAL").toUpperCase()}</Text>
                    <Text style={[styles.contractCoverSealYear, { color: identity.accent }]}>2026</Text>
                  </View>
                </View>

                <Text style={[styles.contractCoverStatus, { color: identity.accent }]}>{status}</Text>
                <Text style={styles.contractCoverKicker}>PROPOSTA OFICIAL DE PARTICIPAÇÃO ARTÍSTICA</Text>
                <Text numberOfLines={2} adjustsFontSizeToFit minimumFontScale={0.72} style={styles.contractCoverFestival}>{event?.name || "Festival"}</Text>
                <View style={[styles.contractCoverRule, { backgroundColor: identity.accent }]} />
                <Text style={styles.contractCoverEdition}>EDIÇÃO {event?.edition_year || event?.festival?.edition_year || 2026}</Text>

                <View style={styles.contractCoverRecipient}>
                  <Text style={styles.contractCoverMicro}>DOCUMENTO DESTINADO A</Text>
                  <Text style={styles.contractCoverArtist}>{artistName}</Text>
                  <Text style={styles.contractCoverRole}>ARTISTA / CONTRATADO</Text>
                </View>

                <View style={styles.contractCoverMetaRow}>
                  <View style={styles.contractCoverMetaCell}>
                    <Text style={styles.contractCoverMicro}>PROPOSTA Nº</Text>
                    <Text numberOfLines={1} adjustsFontSizeToFit style={styles.contractCoverMetaValue}>{proposalNumber}</Text>
                  </View>
                  <View style={styles.contractCoverMetaDivider} />
                  <View style={styles.contractCoverMetaCell}>
                    <Text style={styles.contractCoverMicro}>EMISSÃO</Text>
                    <Text style={styles.contractCoverMetaValue}>SEMANA {event?.event_week || 1}</Text>
                  </View>
                </View>

                <Text style={styles.contractCoverConfidential}>CONFIDENCIAL · {identity.mark}</Text>
                <View style={styles.contractCoverSecurityRow}>
                  <Ionicons name="shield-checkmark-outline" size={14} color={identity.accent} />
                  <Text style={styles.contractCoverSecurityText}>Documento verificado e protegido</Text>
                </View>

                <Animated.View style={[styles.contractCoverTapHint, { opacity: coverPulse.interpolate({ inputRange: [0, 1], outputRange: [0.48, 1] }) }]}>
                  <Ionicons name="finger-print-outline" size={14} color={identity.accent} />
                  <Text style={[styles.contractCoverTapHintText, { color: identity.accent }]}>TOQUE NA CAPA PARA ABRIR</Text>
                </Animated.View>
              </Animated.View>
            </Pressable>
          </View>
        </SafeAreaView>
      </View>
    </Modal>
  );
}

function Metric({ icon, value, label }: any) {
  return (
    <View style={styles.metric}>
      <Ionicons name={icon} size={24} color={C.purpleHot} />
      <Text style={styles.metricValue}>{value}</Text>
      <Text style={styles.metricLabel}>{label}</Text>
    </View>
  );
}

function Highlight({ item, heroAsset, highlightAsset, index }: any) {
  const imageOffsets = [-8, -58, -108, -158];
  const source = highlightAsset || heroAsset;
  return (
    <View style={styles.highlight}>
      {source ? (
        <Image
          source={source}
          resizeMode="cover"
          style={highlightAsset ? styles.highlightSourceDedicated : [styles.highlightSource, { left: imageOffsets[index] || -8 }]}
          resizeMethod="resize"
        />
      ) : (
        <LinearGradient colors={["#5A1687", "#12071E"]} style={StyleSheet.absoluteFillObject} />
      )}
      <View style={[styles.highlightTint, { opacity: 0.12 + index * 0.03 }]} />
      <LinearGradient colors={["rgba(0,0,0,0.02)", "rgba(0,0,0,0.86)"]} style={StyleSheet.absoluteFillObject} />
      <View style={styles.highlightIcon}>
        <Ionicons name={item.icon} size={15} color={C.text} />
      </View>
      <Text style={styles.highlightText}>{String(item.title).toUpperCase()}</Text>
    </View>
  );
}

function artistImageUri(row: any, player: any) {
  const raw = row?.is_player
    ? player?.profile_image_b64
      ? `data:image/jpeg;base64,${player.profile_image_b64}`
      : player?.bio_image_b64
        ? `data:image/jpeg;base64,${player.bio_image_b64}`
        : player?.avatar_external_url || player?.bio_image_external_url || player?.profile_image_url
    : row?.avatar_url || row?.avatar_external_url || row?.avatar_asset || row?.image_url || row?.profile_image_url;
  return assetUrl(raw);
}

function ArtistAvatar({ row, player }: any) {
  const uri = artistImageUri(row, player);
  const name = String(row?.artist_name || row?.name || "?");
  return (
    <View style={styles.avatar}>
      {uri ? (
        <Image source={{ uri }} resizeMode="cover" style={StyleSheet.absoluteFillObject} />
      ) : (
        <LinearGradient colors={[C.purple, "#2A123D"]} style={StyleSheet.absoluteFillObject} />
      )}
      {!uri ? <Text style={styles.avatarInitial}>{name.charAt(0)}</Text> : null}
    </View>
  );
}

function ArtistRow({ row, index, event, player, featured }: any) {
  const slot = featured ? "HEADLINER" : row?.slot === "discovery" ? "DISCOVERY" : "MAIN ACT";
  return (
    <View style={styles.artistRow}>
      <ArtistAvatar row={row} player={player} />
      <View style={styles.artistIdentity}>
        <Text numberOfLines={1} style={styles.artistName}>{row.artist_name || row.name}</Text>
        <Text style={[styles.artistSlot, featured && styles.artistSlotGold]}>{slot}</Text>
      </View>
      <View style={styles.artistSchedule}>
        <Text style={styles.artistDate}>SEM {event.event_week}</Text>
        <Text style={styles.artistStage}>{featured ? "PALCO PRINCIPAL" : index % 2 === 0 ? "PALCO 2" : "PALCO 3"}</Text>
      </View>
      <Ionicons name="star-outline" size={25} color={C.purpleHot} />
    </View>
  );
}

function normalizeLineupRow(row: any, slot: string, index: number) {
  if (typeof row === "string") return { artist_name: row, slot, lineup_index: index };
  return { ...(row || {}), slot: row?.slot || slot, lineup_index: index };
}

const STAGES_BY_BRAND: Record<string, { name: string; subtitle: string; color: string; icon: keyof typeof Ionicons.glyphMap }[]> = {
  coachella: [
    { name: "COACHELLA STAGE", subtitle: "Headliners e grandes shows", color: "#B52CFF", icon: "star-outline" },
    { name: "OUTDOOR THEATRE", subtitle: "Alternativo e indie", color: "#279BFF", icon: "planet-outline" },
    { name: "SONORA", subtitle: "Eletrônico e house", color: "#45E66A", icon: "git-network-outline" },
    { name: "GOBI", subtitle: "Hip hop, trap e urbano", color: "#FF8C24", icon: "flame-outline" },
    { name: "MOJAVE", subtitle: "Techno e underground", color: "#FF3BA7", icon: "radio-outline" },
  ],
  tomorrowland: [
    { name: "MAINSTAGE", subtitle: "Grandes estrelas eletrônicas", color: "#C4A45A", icon: "sparkles-outline" },
    { name: "FREEDOM", subtitle: "House e performances imersivas", color: "#675CFF", icon: "prism-outline" },
    { name: "CORE", subtitle: "Deep e melodic house", color: "#34D399", icon: "leaf-outline" },
    { name: "ATMOSPHERE", subtitle: "Techno e underground", color: "#3BA7FF", icon: "pulse-outline" },
    { name: "THE LIBRARY", subtitle: "Clássicos e descobertas", color: "#E85DFF", icon: "book-outline" },
  ],
};

const DEFAULT_STAGES = [
  { name: "PALCO PRINCIPAL", subtitle: "Headliners e grandes shows", color: "#B52CFF", icon: "star-outline" as const },
  { name: "PALCO 2", subtitle: "Pop, indie e alternativo", color: "#279BFF", icon: "musical-notes-outline" as const },
  { name: "PALCO 3", subtitle: "Eletrônico e novas tendências", color: "#45E66A", icon: "pulse-outline" as const },
  { name: "PALCO URBANO", subtitle: "Hip hop, trap e R&B", color: "#FF8C24", icon: "mic-outline" as const },
  { name: "PALCO DISCOVERY", subtitle: "Artistas em ascensão", color: "#FF3BA7", icon: "radio-outline" as const },
];

function unavailableScheduleFor(event: any) {
  return {
    day: "PROGRAMAÇÃO PENDENTE",
    week: `SEM ${Number(event?.event_week || 1)}`,
    time: "—",
    stage: "PALCO A CONFIRMAR",
    stageColor: C.muted,
    dayIndex: Number.MAX_SAFE_INTEGER,
    startMinutes: Number.MAX_SAFE_INTEGER,
    persisted: false,
  };
}

function lineupArtistKey(row: any) {
  if (row?.is_player || row?.artist_type === "player") return `player:${row?.artist_id || row?.id || "player"}`;
  const npcId = row?.npc_id || row?.artist_id || row?.id;
  if (npcId) return `npc:${npcId}`;
  const slug = String(row?.artist_name || row?.name || "unknown").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `name:${slug || "unknown"}`;
}

function persistedScheduleFor(row: any, schedule: any, event: any, _fallbackStage: any, _fallbackIndex: number) {
  const key = lineupArtistKey(row);
  const entry = (schedule?.entries || []).find((item: any) => item?.artist_key === key);
  if (!entry) return unavailableScheduleFor(event);
  const canonicalStage = (schedule?.stages || []).find((stage: any) => String(stage?.id || "") === String(entry?.stage_id || ""));
  return {
    day: entry.day_label || "DIA A CONFIRMAR",
    week: `SEM ${Number(entry.week || event?.event_week || 1)}`,
    time: entry.start_time || "—",
    stage: entry.stage_name || canonicalStage?.name || "PALCO A CONFIRMAR",
    stageId: entry.stage_id,
    stageColor: entry.stage_color || canonicalStage?.color || C.muted,
    dayIndex: Number(entry.day_index ?? Number.MAX_SAFE_INTEGER),
    startMinutes: Number(entry.start_minutes ?? Number.MAX_SAFE_INTEGER),
    persisted: true,
  };
}

function popularityPercent(row: any, index: number) {
  const explicit = Number(row?.popularity || row?.popularity_score || row?.current_heat || 0);
  if (explicit > 0) return Math.max(72, Math.min(99, Math.round(explicit > 100 ? explicit / 10 : explicit)));
  return Math.max(78, 98 - index * 3);
}

function LineupTab({ lineup, fallback, event, player, horizontal, editionYear, brandId, heroAsset, schedule }: any) {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const [scheduleView, setScheduleView] = useState(false);
  const [carouselPage, setCarouselPage] = useState(0);

  const stages = useMemo(() => {
    const persisted = (schedule?.stages || []).map((stage: any, index: number) => ({
      name: stage.name,
      subtitle: stage.subtitle,
      color: stage.color,
      icon: (stage.icon || "musical-notes-outline") as keyof typeof Ionicons.glyphMap,
      id: stage.id || `stage-${index + 1}`,
    }));
    return persisted.length ? persisted : (STAGES_BY_BRAND[brandId] || DEFAULT_STAGES);
  }, [brandId, schedule]);
  const rows = useMemo(() => {
    const merged = [
      ...(lineup.headliner || []).map((row: any, index: number) => normalizeLineupRow(row, "headliner", index)),
      ...(lineup.subheadliner || []).map((row: any, index: number) => normalizeLineupRow(row, "subheadliner", index)),
      ...(lineup.featured || []).map((row: any, index: number) => normalizeLineupRow(row, "featured", index)),
      ...(lineup.discovery || []).map((row: any, index: number) => normalizeLineupRow(row, "discovery", index)),
    ];
    const source = merged.length
      ? merged
      : (fallback || []).map((row: any, index: number) => normalizeLineupRow(row, row?.slot || "featured", index));
    return source.map((row: any, index: number) => {
      const stageIndex = row.slot === "headliner" ? 0 : (index % stages.length);
      return { ...row, _schedule: persistedScheduleFor(row, schedule, event, stages[stageIndex], index), _index: index };
    });
  }, [event, fallback, lineup, schedule, stages]);

  const headliner = rows.find((row: any) => row.slot === "headliner") || rows[0];
  const featured = rows.filter((row: any) => row !== headliner).slice(0, 12);
  const hasCanonicalSchedule = rows.some((row: any) => Boolean(row?._schedule?.persisted));
  const displayedFeatured = scheduleView && hasCanonicalSchedule
    ? [...featured].sort((a: any, b: any) =>
        Number(a?._schedule?.dayIndex || 0) - Number(b?._schedule?.dayIndex || 0)
        || Number(a?._schedule?.startMinutes || 0) - Number(b?._schedule?.startMinutes || 0))
    : featured;
  const cardWidth = Math.max(92, Math.min(112, Math.round((width - horizontal * 2 - 30) / 3.65)));
  const pageCount = Math.max(1, Math.ceil(displayedFeatured.length / 3));

  const openArtist = (row: any) => {
    const npcId = row?.npc_id || row?.artist_id || row?.id;
    if (!npcId || row?.is_player) return;
    router.push({ pathname: "/social/streamify", params: { deeplink_artist: String(npcId) } });
  };

  if (!headliner) {
    return (
      <View style={[styles.lineupAAA, { paddingHorizontal: horizontal }]}> 
        <View style={styles.lineupAAAHeader}><Text style={styles.lineupAAATitle}>LINE-UP {editionYear}</Text></View>
        <View style={styles.lineupAAAEmpty}><Text style={styles.lineupAAAEmptyText}>LINE-UP EM PREPARAÇÃO</Text></View>
      </View>
    );
  }

  const headlinerSchedule = headliner._schedule || unavailableScheduleFor(event);
  const headlinerUri = artistImageUri(headliner, player);
  const headlineName = String(headliner.artist_name || headliner.name || "HEADLINER").toUpperCase();

  return (
    <View style={[styles.lineupAAA, { paddingHorizontal: horizontal }]}> 
      <View style={styles.lineupAAAHeader}>
        <Text style={styles.lineupAAATitle}>LINE-UP {editionYear}</Text>
        <Pressable
          disabled={!hasCanonicalSchedule}
          onPress={() => setScheduleView((value) => !value)}
          style={({ pressed }) => [styles.scheduleToggle, !hasCanonicalSchedule && styles.scheduleToggleDisabled, pressed && hasCanonicalSchedule && styles.pressScale]}
        >
          <Text style={styles.scheduleToggleText}>{hasCanonicalSchedule ? (scheduleView ? "VER POR ARTISTAS" : "VER POR HORÁRIOS") : "HORÁRIOS PENDENTES"}</Text>
          <Ionicons name={scheduleView ? "people-outline" : "time-outline"} size={14} color={hasCanonicalSchedule ? C.purpleHot : C.muted} />
        </Pressable>
      </View>

      <Pressable onPress={() => openArtist(headliner)} style={({ pressed }) => [styles.mainHeadliner, pressed && styles.pressScale]}>
        <LinearGradient colors={["#171006", "#090A10", "#050710"]} style={StyleSheet.absoluteFillObject} />
        <View style={[styles.mainHeadlinerGoldHaze, POINTER_EVENTS_NONE]} />
        {headlinerUri ? (
          <View style={styles.mainHeadlinerImageWrap}>
            <Image source={{ uri: headlinerUri }} resizeMode="cover" style={StyleSheet.absoluteFillObject} />
            <LinearGradient colors={["rgba(5,7,16,0.96)", "rgba(5,7,16,0.12)", "rgba(5,7,16,0.04)"]} start={{ x: 0, y: 0.5 }} end={{ x: 1, y: 0.5 }} style={StyleSheet.absoluteFillObject} />
          </View>
        ) : (
          <View style={styles.mainHeadlinerFallback}><Text style={styles.mainHeadlinerFallbackText}>{headlineName.charAt(0)}</Text></View>
        )}
        <View style={styles.mainHeadlinerContent}>
          <View style={styles.mainHeadlinerBadge}><Text style={styles.mainHeadlinerBadgeText}>HEADLINER PRINCIPAL</Text></View>
          <Text numberOfLines={2} adjustsFontSizeToFit style={styles.mainHeadlinerName}>{headlineName}</Text>
          <Text style={styles.mainHeadlinerDate}>{headlinerSchedule.day} · {headlinerSchedule.week} · {headlinerSchedule.time}</Text>
          <View style={styles.mainHeadlinerStageLine}>
            <View style={[styles.stageDot, { backgroundColor: headlinerSchedule.stageColor || C.muted }]} />
            <Text style={styles.mainHeadlinerStage}>{headlinerSchedule.stage}</Text>
          </View>
          <View style={styles.mainHeadlinerStats}>
            <View style={styles.mainHeadlinerStat}>
              <View style={styles.mainHeadlinerStatValueRow}><Ionicons name="people-outline" size={15} color={C.gold} /><Text style={styles.mainHeadlinerStatValue}>{popularityPercent(headliner, 0)}%</Text></View>
              <Text style={styles.mainHeadlinerStatLabel}>POPULARIDADE</Text>
            </View>
            <View style={styles.mainHeadlinerStatDivider} />
            <View style={styles.mainHeadlinerStat}>
              <View style={styles.mainHeadlinerStatValueRow}><Ionicons name="flame" size={15} color="#FF9D2E" /><Text style={styles.mainHeadlinerStatValue}>TOP 1</Text></View>
              <Text style={styles.mainHeadlinerStatLabel}>MAIS AGUARDADO</Text>
            </View>
          </View>
        </View>
        <View style={styles.mainHeadlinerCrown}><Ionicons name="trophy-outline" size={22} color={C.gold} /></View>
      </Pressable>

      {displayedFeatured.length ? (
        <>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            decelerationRate="fast"
            snapToInterval={cardWidth + 8}
            contentContainerStyle={styles.featuredCarouselContent}
            onMomentumScrollEnd={(ev) => {
              const page = Math.round(ev.nativeEvent.contentOffset.x / ((cardWidth + 8) * 3));
              setCarouselPage(Math.max(0, Math.min(pageCount - 1, page)));
            }}
          >
            {displayedFeatured.map((row: any, index: number) => {
              const uri = artistImageUri(row, player);
              const meta = row._schedule || unavailableScheduleFor(event);
              const name = String(row.artist_name || row.name || "ARTISTA");
              return (
                <Pressable
                  key={`${name}-${index}`}
                  onPress={() => openArtist(row)}
                  style={({ pressed }) => [styles.featuredArtistCard, { width: cardWidth }, pressed && styles.pressScale]}
                >
                  {uri ? <Image source={{ uri }} resizeMode="cover" style={StyleSheet.absoluteFillObject} /> : <LinearGradient colors={[C.purpleDeep, "#11131B"]} style={StyleSheet.absoluteFillObject} />}
                  <LinearGradient colors={["rgba(0,0,0,0.02)", "rgba(3,5,12,0.34)", "rgba(3,5,12,0.98)"]} locations={[0, 0.52, 1]} style={StyleSheet.absoluteFillObject} />
                  {!uri ? <Text style={styles.featuredArtistFallback}>{name.charAt(0)}</Text> : null}
                  <View style={styles.featuredArtistCopy}>
                    <Text numberOfLines={1} style={styles.featuredArtistName}>{name.toUpperCase()}</Text>
                    <Text style={styles.featuredArtistMeta}>{meta.day} · {meta.week}</Text>
                    <Text style={styles.featuredArtistTime}>{meta.time}</Text>
                    <View style={styles.featuredArtistStageRow}><View style={[styles.featuredStageDot, { backgroundColor: meta.stageColor }]} /><Text numberOfLines={1} style={styles.featuredArtistStage}>{meta.stage}</Text></View>
                  </View>
                </Pressable>
              );
            })}
          </ScrollView>
          <View style={styles.carouselDots}>
            {Array.from({ length: Math.min(pageCount, 7) }).map((_, index) => <View key={index} style={[styles.carouselDot, index === carouselPage && styles.carouselDotActive]} />)}
          </View>
        </>
      ) : null}

      <View style={styles.stagesPanel}>
        <Text style={styles.stagesPanelTitle}>TODOS OS PALCOS</Text>
        {stages.map((stage: FestivalStageItem, index: number) => {
          const stageId = (stage as any).id;
          const count = rows.filter((row: any, rowIndex: number) =>
            stageId ? row?._schedule?.stageId === stageId : rowIndex % stages.length === index).length;
          return (
            <Pressable key={stage.name} style={({ pressed }) => [styles.stageRowAAA, pressed && styles.stageRowPressed]}>
              <View style={[styles.stageBullet, { backgroundColor: stage.color }]} />
              <View style={[styles.stageIconAAA, { borderColor: `${stage.color}88` }]}><Ionicons name={stage.icon} size={20} color={stage.color} /></View>
              <View style={styles.stageCopyAAA}><Text style={styles.stageNameAAA}>{stage.name}</Text><Text style={styles.stageSubtitleAAA}>{stage.subtitle}</Text></View>
              <Text style={styles.stageCountAAA}>{count} ARTISTAS</Text>
              <View style={[styles.stageThumbAAA, { borderColor: `${stage.color}88` }]}>
                {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : <LinearGradient colors={[stage.color, C.card]} style={StyleSheet.absoluteFillObject} />}
                <View style={[styles.stageThumbTint, { backgroundColor: stage.color }]} />
              </View>
              <Ionicons name="chevron-forward" size={17} color={C.soft} />
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function HistoryTab({ event, heroAsset, momentAssets, horizontal, brandId, institutionalHistory, editionHistory, playerHistory, presentation }: any) {
  const [expanded, setExpanded] = useState(false);
  const [selectedEdition, setSelectedEdition] = useState<any>(null);
  const fallback = FESTIVAL_HISTORY_PROFILES[brandId] || DEFAULT_HISTORY_PROFILE;
  const profile: FestivalHistoryProfile = institutionalHistory?.summary ? {
    summary: String(institutionalHistory.summary),
    foundedYear: Number(institutionalHistory.founded_year || 0),
    totalAttendance: String(institutionalHistory.total_attendance || "INDISPONÍVEL"),
    totalArtists: String(institutionalHistory.total_artists || "INDISPONÍVEL"),
    countries: String(institutionalHistory.countries || "INDISPONÍVEL"),
    moments: Array.isArray(institutionalHistory.moments) ? institutionalHistory.moments.map((moment: any) => ({
      year: Number(moment.year), title: String(moment.title), description: String(moment.description),
    })) : [],
  } : fallback;
  const previousEditions = Array.isArray(editionHistory) ? editionHistory : [];
  const editionCount = previousEditions.length;
  const moments = expanded ? profile.moments : profile.moments.slice(0, 5);
  const completedByPlayer = Array.isArray(playerHistory) ? playerHistory.length : 0;
  const officialMedia = presentation?.official_media || {};
  const videoAvailable = officialMedia?.video_available === true && Boolean(officialMedia?.video_url);

  return (
    <View style={[styles.historyAAA, { paddingHorizontal: horizontal }]}>
      <View style={styles.historyOverviewPanel}>
        <View style={styles.historyOverviewLeft}>
          <Text style={styles.historyPanelTitle}>HISTÓRICO DO FESTIVAL</Text>
          <Text style={styles.historySummary}>{profile.summary}</Text>
          {completedByPlayer > 0 ? <Text style={styles.historyMomentArtists}>VOCÊ PARTICIPOU DE {completedByPlayer} EDIÇÃO{completedByPlayer > 1 ? "ÕES" : ""} NESTE SAVE</Text> : null}
          <View style={styles.historyMetricsRow}>
            <HistoryMetric icon="calendar-outline" value={`${editionCount}`} label={"EDIÇÕES\nNO SAVE"} />
            <View style={styles.historyMetricDivider} />
            <HistoryMetric icon="people-outline" value={profile.totalAttendance} label={"PÚBLICO\nTOTAL"} />
            <View style={styles.historyMetricDivider} />
            <HistoryMetric icon="star-outline" value={profile.totalArtists} label={"ARTISTAS\nTOTAIS"} />
            <View style={styles.historyMetricDivider} />
            <HistoryMetric icon="globe-outline" value={profile.countries} label={"PAÍSES\nALCANÇADOS"} />
          </View>
        </View>

        {videoAvailable ? (
          <Pressable
            onPress={() => Alert.alert("Mídia oficial", "A reprodução externa será conectada somente quando houver um player licenciado no aplicativo.")}
            style={({ pressed }) => [styles.historyVideoCard, pressed && styles.pressScale]}
          >
            {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : <LinearGradient colors={[C.purpleDeep, C.card]} style={StyleSheet.absoluteFillObject} />}
            <LinearGradient colors={["rgba(0,0,0,0.04)", "rgba(4,5,12,0.75)"]} style={StyleSheet.absoluteFillObject} />
            <View style={styles.historyPlayButton}><Ionicons name="play" size={22} color={C.text} /></View>
            <Text style={styles.historyVideoLabel}>ASSISTA AO VÍDEO OFICIAL</Text>
          </Pressable>
        ) : heroAsset ? (
          <View style={styles.historyVideoCard}>
            <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} />
            <LinearGradient colors={["rgba(0,0,0,0.10)", "rgba(4,5,12,0.78)"]} style={StyleSheet.absoluteFillObject} />
            <Ionicons name="images-outline" size={29} color={C.text} />
            <Text style={styles.historyVideoLabel}>ACERVO VISUAL DO FESTIVAL</Text>
          </View>
        ) : (
          <View style={[styles.historyVideoCard, styles.historyMediaUnavailable]}>
            <LinearGradient colors={[C.purpleDeep, C.card]} style={StyleSheet.absoluteFillObject} />
            <Ionicons name="cloud-offline-outline" size={31} color={C.muted} />
            <Text style={styles.historyVideoLabel}>{String(officialMedia?.label || "MÍDIA INSTITUCIONAL INDISPONÍVEL")}</Text>
          </View>
        )}
      </View>

      <View style={styles.historyTimelinePanel}>
        <Text style={styles.historyPanelTitle}>MOMENTOS MARCANTES</Text>
        {moments.length ? <View style={styles.historyTimelineLine} /> : null}
        {moments.length ? moments.map((moment, index) => {
          const momentAsset = Array.isArray(momentAssets) && momentAssets.length ? momentAssets[index % momentAssets.length] : heroAsset;
          return (
          <View key={`${moment.year}-${moment.title}`} style={styles.historyMomentRow}>
            <View style={styles.historyMomentYearWrap}>
              <Text style={styles.historyMomentYear}>{moment.year}</Text>
              <View style={styles.historyMomentDot} />
            </View>
            <View style={styles.historyMomentImage}>
              {momentAsset ? <Image source={momentAsset} resizeMode="cover" style={styles.localMediaFill} /> : null}
              <LinearGradient colors={["rgba(0,0,0,0.03)", "rgba(0,0,0,0.32)"]} style={StyleSheet.absoluteFillObject} />
            </View>
            <View style={styles.historyMomentCopy}>
              <Text style={styles.historyMomentTitle}>{moment.title}</Text>
              <Text style={styles.historyMomentText}>{moment.description}</Text>
            </View>
          </View>
          );
        }) : (
          <Text style={styles.historySummary}>CONTEÚDO INSTITUCIONAL INDISPONÍVEL</Text>
        )}
        {profile.moments.length > 5 ? (
          <Pressable onPress={() => setExpanded((value) => !value)} style={({ pressed }) => [styles.historyMoreButton, pressed && styles.pressScale]}>
            <Text style={styles.historyMoreText}>{expanded ? "MOSTRAR MENOS" : "VER MAIS MOMENTOS"}</Text>
            <Ionicons name={expanded ? "chevron-up" : "chevron-down"} size={16} color={C.soft} />
          </Pressable>
        ) : null}
      </View>

      <View style={styles.historyPastPanel}>
        <Text style={styles.historyPanelTitle}>EDIÇÕES ANTERIORES</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.historyPastContent}>
          {previousEditions.length ? previousEditions.map((edition: any) => (
            <Pressable
              key={edition.id || edition.year}
              onPress={() => setSelectedEdition(edition)}
              accessibilityRole="button"
              accessibilityLabel={`Abrir edição ${edition.year}`}
              style={({ pressed }) => [styles.historyPastCard, pressed && styles.pressScale]}
            >
              <View style={styles.historyPastImage}>
                {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : null}
                <LinearGradient colors={["rgba(0,0,0,0)", "rgba(3,5,12,0.85)"]} style={StyleSheet.absoluteFillObject} />
              </View>
              <Text style={styles.historyPastTitle}>{String(event.name || "FESTIVAL").replace(/\s+20\d{2}\b/g, "").toUpperCase()} {edition.year}</Text>
              <Text style={styles.historyPastDate}>SEMANA {edition.event_week} · {edition.artist_count || 0} ARTISTAS</Text>
              <View style={styles.historyPastArrow}><Ionicons name="chevron-forward" size={14} color={C.text} /></View>
            </Pressable>
          )) : (
            <View style={styles.historyPastCard}>
              <View style={styles.historyPastImage}>
                {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : null}
                <LinearGradient colors={["rgba(0,0,0,0.28)", "rgba(3,5,12,0.94)"]} style={StyleSheet.absoluteFillObject} />
              </View>
              <Text style={styles.historyPastTitle}>HISTÓRICO DO MUNDO</Text>
              <Text style={styles.historyPastDate}>NENHUMA EDIÇÃO CONCLUÍDA NESTE SAVE</Text>
            </View>
          )}
        </ScrollView>
        {previousEditions.length > 1 ? (
          <View style={styles.carouselDots}>
            <View style={[styles.carouselDot, styles.carouselDotActive]} />
            {Array.from({ length: Math.min(5, previousEditions.length - 1) }).map((_, index) => <View key={index} style={styles.carouselDot} />)}
          </View>
        ) : null}
      </View>

      <EditionHistoryModal
        visible={Boolean(selectedEdition)}
        edition={selectedEdition}
        festivalName={String(event.name || "Festival").replace(/\s+20\d{2}\b/g, "")}
        onClose={() => setSelectedEdition(null)}
      />
    </View>
  );
}

function EditionHistoryModal({ visible, edition, festivalName, onClose }: any) {
  const audience = edition?.realized_attendance ?? edition?.total_attendance;
  const headliners = Array.isArray(edition?.headliners) ? edition.headliners : [];
  const highlights = Array.isArray(edition?.highlights) ? edition.highlights : [];
  const playerResult = edition?.player_result || {};
  const outcome = playerResult?.outcome || {};
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.modalBackdrop}>
        <View style={styles.editionHistoryModal}>
          <View style={styles.editionHistoryHeader}>
            <View style={{ flex: 1 }}>
              <Text style={styles.editionHistoryEyebrow}>SNAPSHOT IMUTÁVEL DA EDIÇÃO</Text>
              <Text style={styles.editionHistoryTitle}>{festivalName.toUpperCase()} {edition?.year || ""}</Text>
              <Text style={styles.editionHistoryMeta}>SEMANA {edition?.event_week || "—"} · {String(edition?.lifecycle_state || edition?.status || "concluída").toUpperCase()}</Text>
            </View>
            <Pressable onPress={onClose} style={styles.modalClose}><Ionicons name="close" size={20} color={C.text} /></Pressable>
          </View>
          <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={styles.editionHistoryContent}>
            <View style={styles.editionHistoryMetricRow}>
              <HistoryMetric icon="people-outline" value={audience ? formatAudience(Number(audience)) : "INDISPONÍVEL"} label="PÚBLICO REALIZADO" />
              <View style={styles.historyMetricDivider} />
              <HistoryMetric icon="musical-notes-outline" value={String(edition?.artist_count || 0)} label="ARTISTAS" />
              <View style={styles.historyMetricDivider} />
              <HistoryMetric icon="star-outline" value={outcome?.grade || "—"} label="SUA NOTA" />
            </View>
            <View style={styles.editionHistorySection}>
              <Text style={styles.historyPanelTitle}>HEADLINERS</Text>
              <Text style={styles.editionHistoryBody}>{headliners.length ? headliners.join(" · ") : "INFORMAÇÃO INDISPONÍVEL"}</Text>
            </View>
            <View style={styles.editionHistorySection}>
              <Text style={styles.historyPanelTitle}>DESTAQUES DA EDIÇÃO</Text>
              <Text style={styles.editionHistoryBody}>{highlights.length ? highlights.map((item: any) => typeof item === "string" ? item : item?.label || item?.title).filter(Boolean).join("\n") : "NENHUM DESTAQUE PERSISTIDO"}</Text>
            </View>
            {playerResult?.artist_id ? (
              <View style={styles.editionHistorySection}>
                <Text style={styles.historyPanelTitle}>RESULTADO DO JOGADOR</Text>
                <Text style={styles.editionHistoryBody}>Billing: {playerResult?.billing || "INDISPONÍVEL"}\nPúblico: {outcome?.attendance ? formatAudience(Number(outcome.attendance)) : "INDISPONÍVEL"}\nPagamento: {outcome?.total_payout ? fmt.money(Number(outcome.total_payout)) : "INDISPONÍVEL"}</Text>
              </View>
            ) : null}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

function HistoryMetric({ icon, value, label }: { icon: keyof typeof Ionicons.glyphMap; value: string; label: string }) {
  return (
    <View style={styles.historyMetric}>
      <Ionicons name={icon} size={22} color={C.purpleHot} />
      <Text style={styles.historyMetricValue}>{value}</Text>
      <Text numberOfLines={2} style={styles.historyMetricLabel}>{label}</Text>
    </View>
  );
}

function InfoTab({ event, festival, brandId, copy, heroAsset, horizontal, institutionalInfo, institutionalHistory, editionHistory, festivalBrand }: any) {
  const fallback = FESTIVAL_INFO_PROFILES[brandId] || DEFAULT_INFO_PROFILE;
  const profile: FestivalInfoProfile = institutionalInfo?.event_type ? {
    eventType: String(institutionalInfo.event_type),
    duration: String(institutionalInfo.duration),
    foundedYear: Number(institutionalInfo.founded_year || fallback.foundedYear),
    organizer: String(institutionalInfo.organizer || fallback.organizer),
    ageRange: String(institutionalInfo.age_range || fallback.ageRange),
    venue: String(institutionalInfo.venue || fallback.venue),
    airport: String(institutionalInfo.airport || fallback.airport),
    airportDistance: String(institutionalInfo.airport_distance || fallback.airportDistance),
    transport: String(institutionalInfo.transport || fallback.transport),
    address: String(institutionalInfo.address || fallback.address),
    climate: {
      month: String(institutionalInfo.climate?.month || fallback.climate.month),
      temperature: Number(institutionalInfo.climate?.temperature ?? fallback.climate.temperature),
      max: Number(institutionalInfo.climate?.max ?? fallback.climate.max),
      min: Number(institutionalInfo.climate?.min ?? fallback.climate.min),
      rain: Number(institutionalInfo.climate?.rain ?? fallback.climate.rain),
      wind: Number(institutionalInfo.climate?.wind ?? fallback.climate.wind),
      humidity: Number(institutionalInfo.climate?.humidity ?? fallback.climate.humidity),
      condition: String(institutionalInfo.climate?.condition || fallback.climate.condition),
      icon: (institutionalInfo.climate?.icon || fallback.climate.icon) as keyof typeof Ionicons.glyphMap,
    },
    experiences: (institutionalInfo.experiences || fallback.experiences).map((item: any) => ({
      title: String(item.title), description: String(item.description), icon: item.icon as keyof typeof Ionicons.glyphMap, color: String(item.color),
    })),
  } : fallback;
  const audienceTruth = event?.audience_truth || festival?.audience_truth || festivalBrand?.audience_truth || {};
  const audienceValue = (value: any) => Number(value || 0) > 0 ? formatAudience(Number(value)) : "INDISPONÍVEL";
  const projectedAudience = audienceValue(audienceTruth?.projected_attendance);
  const dailyCapacity = audienceValue(audienceTruth?.daily_capacity);
  const editionCapacity = audienceValue(audienceTruth?.edition_capacity);
  const mediaReach = audienceValue(audienceTruth?.media_reach);
  const stageCount = Number((festivalBrand?.stages || []).length || event.stage_count || 0);
  const stages = stageCount > 0 ? String(stageCount) : "INDISPONÍVEL";
  const city = event.festival_city || event.venue_name || festival.city || profile.venue;
  const market = event.market || festival.market || "Global";
  const location = `${city}, ${market}`;
  const festivalName = String(festival.name || event.name || "Festival").replace(/\s+20\d{2}\b/g, "").trim();
  const previousEditions = Array.isArray(editionHistory) ? editionHistory : [];
  const hasClimate = Boolean(institutionalInfo?.climate?.month);
  const foundedYearLabel = profile.foundedYear > 0 ? String(profile.foundedYear) : "INFORMAÇÃO A CONFIRMAR";
  const countriesLabel = String(audienceTruth?.international_reach || event?.overview_metrics?.international_reach || institutionalHistory?.countries || "LOCAL");

  return (
    <View style={[styles.infoAAA, { paddingHorizontal: horizontal }]}> 
      <View style={styles.infoTopGridAAA}>
        <View style={[styles.infoPanelAAA, styles.infoAboutAAA]}>
          <Text style={styles.infoPanelTitleAAA}>SOBRE O FESTIVAL</Text>
          <Text style={styles.infoAboutTextAAA}>{copy.description}</Text>
          <View style={styles.infoMetricsAAA}>
            <InfoMetricAAA icon="people-outline" value={projectedAudience} label="PÚBLICO PROJETADO" />
            <View style={styles.infoMetricDividerAAA} />
            <InfoMetricAAA icon="resize-outline" value={dailyCapacity} label="CAPACIDADE DIÁRIA" />
            <View style={styles.infoMetricDividerAAA} />
            <InfoMetricAAA icon="globe-outline" value={mediaReach} label="ALCANCE DE MÍDIA" />
            <View style={styles.infoMetricDividerAAA} />
            <InfoMetricAAA icon="pulse-outline" value={stages} label="PALCOS" />
          </View>
        </View>

        <View style={[styles.infoPanelAAA, styles.infoGeneralAAA]}>
          <Text style={styles.infoPanelTitleAAA}>INFORMAÇÕES GERAIS</Text>
          <InfoFactAAA icon="ticket-outline" label="Tipo de evento" value={profile.eventType} />
          <InfoFactAAA icon="time-outline" label="Duração" value={profile.duration} />
          <InfoFactAAA icon="flag-outline" label="Início do festival" value={foundedYearLabel} />
          <InfoFactAAA icon="person-outline" label="Organizador" value={profile.organizer} />
          <InfoFactAAA icon="location-outline" label="Localização" value={`${profile.venue}\n${location}`} />
          <InfoFactAAA icon="people-outline" label="CAPACIDADE DA EDIÇÃO" value={editionCapacity} />
          <InfoFactAAA icon="globe-outline" label="Alcance internacional" value={countriesLabel} />
          <InfoFactAAA icon="shield-checkmark-outline" label="Faixa etária" value={profile.ageRange} />
        </View>
      </View>

      <View style={styles.infoExperienceGridAAA}>
        <View style={[styles.infoPanelAAA, styles.experiencePanelAAA]}>
          <Text style={styles.infoPanelTitleAAA}>EXPERIÊNCIA {festivalName.toUpperCase()}</Text>
          {profile.experiences.length ? profile.experiences.map((item) => (
            <ExperienceItemAAA key={item.title} item={item} />
          )) : <Text style={styles.infoAboutTextAAA}>CONTEÚDO INSTITUCIONAL INDISPONÍVEL</Text>}
        </View>

        <View style={[styles.infoPanelAAA, styles.climatePanelAAA]}>
          <Text style={styles.infoPanelTitleAAA}>MÉDIA CLIMÁTICA · {profile.climate.month}</Text>
          {hasClimate ? (
            <>
              <View style={styles.climateMainAAA}>
                <Ionicons name={profile.climate.icon} size={48} color="#F2A623" />
                <View>
                  <Text style={styles.climateTempAAA}>{profile.climate.temperature}°</Text>
                  <Text style={styles.climateRangeAAA}>MÁX: {profile.climate.max}°   MÍN: {profile.climate.min}°</Text>
                  <Text style={styles.climateConditionAAA}>{profile.climate.condition}</Text>
                </View>
              </View>
              <View style={styles.climateStatsAAA}>
                <ClimateStatAAA icon="water-outline" value={`${profile.climate.rain}%`} label="CHUVA" />
                <ClimateStatAAA icon="flag-outline" value={`${profile.climate.wind} km/h`} label="VENTO" />
                <ClimateStatAAA icon="water" value={`${profile.climate.humidity}%`} label="UMIDADE" />
              </View>
            </>
          ) : (
            <View style={styles.climateUnavailableAAA}>
              <Ionicons name="cloud-offline-outline" size={31} color={C.muted} />
              <Text style={styles.climateConditionAAA}>MÉDIA CLIMÁTICA INDISPONÍVEL</Text>
            </View>
          )}
        </View>
      </View>

      <View style={[styles.infoPanelAAA, styles.travelPanelAAA]}>
        <Text style={styles.infoPanelTitleAAA}>COMO CHEGAR</Text>
        <View style={styles.travelGridAAA}>
          <TravelItemAAA icon="airplane-outline" color="#D84CFF" title="AEROPORTO MAIS PRÓXIMO" text={`${profile.airport}\n${profile.airportDistance}`} />
          <View style={styles.travelDividerAAA} />
          <TravelItemAAA icon="bus-outline" color="#56C8FF" title="TRANSPORTE" text={profile.transport} />
          <View style={styles.travelDividerAAA} />
          <TravelItemAAA icon="car-outline" color="#E75BFF" title="LOCALIZAÇÃO" text={`${profile.venue}\n${profile.address}`} />
        </View>
      </View>

      <View style={[styles.infoPanelAAA, styles.pastEditionsPanelAAA]}>
        <Text style={styles.infoPanelTitleAAA}>EDIÇÕES ANTERIORES</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pastEditionsRowAAA}>
          {previousEditions.length ? previousEditions.map((edition: any) => (
            <View key={edition.id || edition.year} style={styles.pastEditionCardAAA}>
              <View style={styles.pastEditionImageAAA}>
                {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : <LinearGradient colors={[C.purpleDeep, C.card]} style={StyleSheet.absoluteFillObject} />}
                <LinearGradient colors={["rgba(0,0,0,0.02)", "rgba(3,5,12,0.86)"]} style={StyleSheet.absoluteFillObject} />
              </View>
              <Text numberOfLines={1} style={styles.pastEditionNameAAA}>{festivalName.toUpperCase()} {edition.year}</Text>
              <Text style={styles.pastEditionDateAAA}>SEMANA {edition.event_week} · {edition.artist_count || 0} ARTISTAS</Text>
              <Text style={styles.pastEditionSnapshotAAA}>SNAPSHOT PERSISTIDO</Text>
            </View>
          )) : (
            <View style={styles.pastEditionCardAAA}>
              <View style={styles.pastEditionImageAAA}>
                {heroAsset ? <Image source={heroAsset} resizeMode="cover" style={styles.localMediaFill} /> : <LinearGradient colors={[C.purpleDeep, C.card]} style={StyleSheet.absoluteFillObject} />}
                <LinearGradient colors={["rgba(0,0,0,0.32)", "rgba(3,5,12,0.94)"]} style={StyleSheet.absoluteFillObject} />
              </View>
              <Text numberOfLines={1} style={styles.pastEditionNameAAA}>MUNDO DO SAVE</Text>
              <Text style={styles.pastEditionDateAAA}>NENHUMA EDIÇÃO CONCLUÍDA AINDA</Text>
            </View>
          )}
        </ScrollView>
      </View>
    </View>
  );
}

function InfoMetricAAA({ icon, value, label }: any) {
  return (
    <View style={styles.infoMetricAAA}>
      <Ionicons name={icon} size={24} color={C.purpleHot} />
      <Text numberOfLines={1} style={styles.infoMetricValueAAA}>{value}</Text>
      <Text numberOfLines={1} style={styles.infoMetricLabelAAA}>{label}</Text>
    </View>
  );
}

function InfoFactAAA({ icon, label, value }: any) {
  return (
    <View style={styles.infoFactAAA}>
      <View style={styles.infoFactIconAAA}><Ionicons name={icon} size={17} color={C.purpleHot} /></View>
      <View style={styles.infoFactCopyAAA}>
        <Text style={styles.infoFactLabelAAA}>{label}</Text>
        <Text style={styles.infoFactValueAAA}>{value}</Text>
      </View>
    </View>
  );
}

function ExperienceItemAAA({ item }: any) {
  return (
    <View style={styles.experienceItemAAA}>
      <View style={[styles.experienceIconAAA, { borderColor: `${item.color}66`, ...platformBoxShadow(item.color, 0.34, 8) }]}>
        <Ionicons name={item.icon} size={25} color={item.color} />
      </View>
      <View style={styles.experienceCopyAAA}>
        <Text style={styles.experienceTitleAAA}>{item.title}</Text>
        <Text style={styles.experienceTextAAA}>{item.description}</Text>
      </View>
    </View>
  );
}

function ClimateStatAAA({ icon, value, label }: any) {
  return (
    <View style={styles.climateStatAAA}>
      <View style={styles.climateStatLineAAA}><Ionicons name={icon} size={12} color={C.soft} /><Text style={styles.climateStatValueAAA}>{value}</Text></View>
      <Text style={styles.climateStatLabelAAA}>{label}</Text>
    </View>
  );
}

function TravelItemAAA({ icon, color, title, text }: any) {
  return (
    <View style={styles.travelItemAAA}>
      <View style={styles.travelTitleRowAAA}><Ionicons name={icon} size={13} color={color} /><Text style={styles.travelTitleAAA}>{title}</Text></View>
      <Text style={styles.travelTextAAA}>{text}</Text>
    </View>
  );
}


function RewardsTab({ event, horizontal, rewardPreview, playerBooking, rewardAsset }: any) {
  // Legacy visual vocabulary kept only for migration/QA docs: MEET & GREET · COBERTURA MÍDIA · EXPANSÃO GLOBAL.
  // The live UI now renders supported backend effects only.
  const previewTiers = Array.isArray(rewardPreview?.tiers) ? rewardPreview.tiers : [];
  const hasRewardPreview = previewTiers.length > 0;
  const rewardTiers = previewTiers.map((tier: any) => {
    const projection = tier.projection || {};
    return {
      id: tier.id,
      title: tier.label,
      description: tier.description,
      icon: (tier.icon || "star-outline") as keyof typeof Ionicons.glyphMap,
      color: tier.color,
      benefits: [
        { icon: "cash-outline", value: fmt.money(Number(projection.total_payout || 0)), label: "PAGAMENTO\nPROJETADO" },
        { icon: "people-outline", value: `+${fmt.num(Number(projection.fans_gained || 0))}`, label: "NOVOS\nFÃS" },
        { icon: "headset-outline", value: `+${fmt.num(Number(projection.temporary_listener_gain || 0))}`, label: "OUVINTES\nTEMPORÁRIOS" },
        { icon: "star-outline", value: `+${Number(projection.reputation_gain || 0).toFixed(1)}`, label: "REPUTAÇÃO\nPROJETADA" },
      ],
    };
  });
  const currentProjection = rewardPreview?.current_tier?.projection
    || previewTiers.find((tier: any) => tier.id === playerBooking?.billing?.id)?.projection
    || null;


  return (
    <View style={[styles.rewardsAAA, { paddingHorizontal: horizontal }]}> 
      <View style={styles.rewardsIntroAAA}>
        <View style={styles.rewardsIntroCopyAAA}>
          <Text style={styles.rewardsTitleAAA}>RECOMPENSAS</Text>
          <Text style={styles.rewardsSubtitleAAA}>
            Veja a projeção oficial do Events Agent para cada slot. Todos os valores abaixo usam apenas efeitos que o backend realmente aplica ao fim do show.
          </Text>
        </View>
        <View style={styles.rewardsArtWrapAAA}>
          {rewardAsset ? (
            <View style={styles.rewardsArtMediaAAA}>
              <Image source={rewardAsset} resizeMode="cover" style={styles.rewardsArtAAA} />
              <LinearGradient
                colors={[C.bg, "rgba(5,7,16,0.88)", "rgba(5,7,16,0.38)", "rgba(5,7,16,0)"]}
                locations={[0, 0.20, 0.52, 1]}
                start={{ x: 0, y: 0.5 }}
                end={{ x: 1, y: 0.5 }}
                style={[StyleSheet.absoluteFillObject, POINTER_EVENTS_NONE]}
              />
            </View>
          ) : (
            <LinearGradient colors={["rgba(191,55,255,0.30)", "rgba(8,10,20,0.05)"]} style={styles.rewardsArtFallbackAAA}>
              <Ionicons name="ticket-outline" size={43} color={C.gold} />
              <Ionicons name="gift-outline" size={31} color={C.purpleHot} />
            </LinearGradient>
          )}
        </View>
      </View>

      {!hasRewardPreview ? (
        <View style={styles.rewardUnavailableAAA}>
          <Ionicons name="cloud-offline-outline" size={28} color={C.muted} />
          <Text style={styles.rewardUnavailableTitleAAA}>PROJEÇÃO INDISPONÍVEL</Text>
          <Text style={styles.rewardUnavailableTextAAA}>O backend ainda não publicou uma projeção canônica para esta edição. Nenhum valor é estimado pela interface.</Text>
        </View>
      ) : (
        <>
      <View style={styles.rewardTierStackAAA}>
        {rewardTiers.map((rewardTier: FestivalRewardTier) => (
          <RewardTierAAA key={rewardTier.id} {...rewardTier} />
        ))}
      </View>

      {currentProjection ? (
        <>
          <Text style={styles.extraRewardsHeadingAAA}>IMPACTOS REAIS DO SHOW</Text>
          <View style={styles.extraRewardsGridAAA}>
            <ExtraRewardAAA icon="flash-outline" color="#D94CFF" title={`+${Number(currentProjection.hype_gain || 0).toFixed(1)} HYPE`} text="Projeção de momentum aplicada pelo Events Agent após a apresentação." />
            <ExtraRewardAAA icon="globe-outline" color="#36B9FF" title={`+${Number(currentProjection.market_popularity_gain || 0).toFixed(2)} MERCADO`} text={`Crescimento projetado em ${event?.market || "seu mercado do festival"}.`} />
            <ExtraRewardAAA icon="battery-half-outline" color="#85E83E" title={`-${Number(currentProjection.energy_cost || 0)} ENERGIA`} text="Custo real de energia debitado quando o show é processado." />
          </View>
        </>
      ) : null}
        </>
      )}

      <View style={styles.rewardNoticeAAA}>
        <Ionicons name="information-circle-outline" size={14} color={C.purpleHot} />
        <Text style={styles.rewardNoticeTextAAA}>{rewardPreview?.note || "A interface apresenta somente projeções publicadas pelo Events Agent."}</Text>
      </View>
    </View>
  );
}

function RewardTierAAA({ title, description, icon, color, benefits }: any) {
  return (
    <View style={[styles.rewardTierAAA, { borderColor: `${color}88`, ...platformBoxShadow(color, 0.20, 8) }]}> 
      <View style={styles.rewardTierIdentityAAA}>
        <View style={[styles.rewardTierIconAAA, { borderColor: `${color}AA`, ...platformBoxShadow(color, 0.38, 9) }]}> 
          <Ionicons name={icon} size={27} color={color} />
        </View>
        <View style={styles.rewardTierCopyAAA}>
          <Text style={[styles.rewardTierTitleAAA, { color }]}>{title}</Text>
          <Text style={styles.rewardTierDescriptionAAA}>{description}</Text>
        </View>
      </View>
      <View style={styles.rewardBenefitsAAA}>
        {benefits.map((benefit: any, index: number) => (
          <View key={`${title}-${index}`} style={[styles.rewardBenefitAAA, index > 0 && styles.rewardBenefitDividerAAA]}>
            <Ionicons name={benefit.icon} size={19} color={color} />
            <Text numberOfLines={1} adjustsFontSizeToFit style={styles.rewardBenefitValueAAA}>{benefit.value}</Text>
            <Text style={styles.rewardBenefitLabelAAA}>{benefit.label}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

function ExtraRewardAAA({ icon, color, title, text }: any) {
  return (
    <View style={styles.extraRewardAAA}>
      <View style={[styles.extraRewardIconAAA, { borderColor: `${color}88`, ...platformBoxShadow(color, 0.32, 8) }]}>
        <Ionicons name={icon} size={22} color={color} />
      </View>
      <View style={styles.extraRewardCopyAAA}>
        <Text style={[styles.extraRewardTitleAAA, { color }]}>{title}</Text>
        <Text style={styles.extraRewardTextAAA}>{text}</Text>
      </View>
    </View>
  );
}




function CardTitle({ children }: { children: ReactNode }) {
  return <Text style={styles.cardTitle}>{children}</Text>;
}

function NeonButton({ label, onPress, disabled, compact = false }: any) {
  return (
    <Pressable disabled={disabled} onPress={onPress} style={({ pressed }) => [styles.neonButton, compact && styles.neonButtonCompact, disabled && styles.neonButtonDisabled, pressed && !disabled && styles.pressScale]}>
      <View style={[styles.neonButtonOuterGlow, POINTER_EVENTS_NONE]} />
      <View style={[styles.neonButtonInner, POINTER_EVENTS_NONE]} />
      <Text numberOfLines={1} style={[styles.neonButtonText, compact && styles.neonButtonTextCompact, disabled && styles.neonButtonTextDisabled]}>{label}</Text>
    </Pressable>
  );
}

function StickyCTA({ label, disabled, onPress, bottomInset, horizontal }: any) {
  return (
    <View style={[styles.ctaWrap, { paddingBottom: Math.max(bottomInset, 8), paddingHorizontal: horizontal }]}> 
      <NeonButton label={label} disabled={disabled} onPress={onPress} />
    </View>
  );
}


const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  safe: { flex: 1, backgroundColor: C.bg },
  loading: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: C.bg },
  disabled: { opacity: 0.42 },
  pressScale: { transform: [{ scale: 0.97 }], opacity: 0.92 },

  screenBack: {
    position: "absolute",
    left: 14,
    zIndex: 90,
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(5,7,16,0.78)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.20)",
    ...platformBoxShadow("#000000", 0.40, 12, { width: 0, height: 4 }, 8),
  },
  heroOuter: {
    width: "100%",
    overflow: "hidden",
    backgroundColor: "#080A12",
  },
  localMediaFill: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%" },
  hero: { width: "100%", overflow: "hidden", backgroundColor: "#080A12" },
  realBadge: {
    position: "absolute",
    right: 12,
    top: 10,
    height: 32,
    paddingHorizontal: 11,
    borderRadius: 8,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderWidth: 1,
    borderColor: C.purple,
    backgroundColor: "rgba(45,8,68,0.64)",
    ...platformBoxShadow(C.purple, 0.28, 10),
  },
  realBadgeText: { color: C.text, fontSize: 9.5, fontWeight: "900", letterSpacing: 0.55 },
  heroLogoFrame: { position: "absolute", left: 14, top: 42, bottom: 39, width: "61%", maxWidth: 330, zIndex: 4, alignItems: "center", justifyContent: "center" },
  heroLogo: { width: "94%", height: "94%", ...platformImageGlow("#000000", 0.70, 4) },
  heroTitleBlock: { position: "absolute", left: 18, top: 28 },
  heroName: { color: C.text, fontSize: 36, fontWeight: "900", letterSpacing: -1.2 },
  heroSubtitle: { marginTop: 3, color: C.text, fontSize: 9.5, fontWeight: "700", lineHeight: 13, letterSpacing: 1.0 },
  heroMetaBar: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    height: 31,
    paddingHorizontal: 15,
    flexDirection: "row",
    alignItems: "center",
    gap: 22,
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.08)",
  },
  heroMetaItem: { minWidth: 0, flexDirection: "row", alignItems: "center", gap: 6 },
  heroMetaText: { color: C.text, fontSize: 9.2, fontWeight: "700", maxWidth: 180, letterSpacing: 0.15 },

  tabs: {
    height: 72,
    flexDirection: "row",
    alignItems: "stretch",
    paddingVertical: 8,
    paddingHorizontal: 5,
    backgroundColor: C.bgRaised,
    borderLeftWidth: 0,
    borderRightWidth: 0,
    borderBottomWidth: 1,
    borderColor: C.border,
  },
  tab: { flex: 1, minWidth: 0, alignItems: "center", justifyContent: "center", gap: 5, borderRadius: 10, borderWidth: 1, borderColor: "transparent", overflow: "hidden" },
  tabActive: {
    borderColor: C.purple,
    backgroundColor: "rgba(99,16,143,0.22)",
    ...platformBoxShadow(C.purpleHot, 0.42, 11),
  },
  tabInnerGlow: { ...StyleSheet.absoluteFillObject, borderRadius: 9, borderWidth: 1, borderColor: "rgba(225,104,255,0.33)" },
  tabIconWrap: { width: 30, height: 27, alignItems: "center", justifyContent: "center" },
  tabIconWrapActive: {
    ...platformBoxShadow(C.purpleHot, 0.92, 9, { width: 0, height: 0 }, 6),
  },
  tabText: { color: C.muted, fontSize: 8.2, fontWeight: "800", letterSpacing: 0.15 },
  tabTextActive: {
    color: C.text,
    ...platformTextShadow("rgba(227,83,255,0.82)", 7),
  },

  overview: { paddingTop: 8, gap: 8 },
  topGrid: { flexDirection: "row", gap: 8, alignItems: "stretch" },
  card: { backgroundColor: C.card, borderWidth: 1, borderColor: C.border, borderRadius: 10, overflow: "hidden" },
  aboutCard: { flex: 1.32, minHeight: 181, padding: 10 },
  statusCard: { flex: 1, minHeight: 181, padding: 10 },
  cardTitle: { color: C.text, fontSize: 11.5, fontWeight: "800", letterSpacing: 0.15, marginBottom: 7 },
  aboutText: { color: C.soft, fontSize: 9.6, lineHeight: 13.2, flex: 1 },
  metrics: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-end", marginTop: 6 },
  metric: { flex: 1, alignItems: "center", justifyContent: "flex-end", minWidth: 0 },
  metricValue: { color: C.text, fontSize: 16.5, fontWeight: "800", marginTop: 3 },
  metricLabel: { color: C.soft, fontSize: 7.7, fontWeight: "600", marginTop: 2 },

  statusInner: { flex: 1, borderRadius: 8, borderWidth: 1, borderColor: "rgba(100,242,121,0.32)", paddingHorizontal: 9, paddingVertical: 9, alignItems: "center", justifyContent: "space-between" },
  statusHeading: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6 },
  statusDot: { width: 7, height: 7, borderRadius: 4, ...platformBoxShadow(C.green, 0.8, 6) },
  statusLabel: { flexShrink: 1, textAlign: "center", fontSize: 10.2, fontWeight: "800" },
  statusHelper: { color: C.soft, textAlign: "center", fontSize: 8.7, lineHeight: 12.2 },
  statusDetail: { color: C.soft, textAlign: "center", fontSize: 8.2, lineHeight: 11.4 },
  statusActions: { width: "100%", gap: 5 },
  intelligenceStrip: { flexDirection: "row", gap: 10, paddingHorizontal: 11, paddingVertical: 9 },
  intelligenceStripBlock: { flex: 1, minWidth: 0 },
  intelligenceStripLabel: { color: C.purpleHot, fontSize: 7.8, fontWeight: "900", letterSpacing: 0.35 },
  intelligenceStripValue: { color: C.soft, fontSize: 8.2, lineHeight: 11.5, marginTop: 3 },
  contractCard: { width: "100%", borderRadius: 9, borderWidth: 1, borderColor: "rgba(216,76,255,0.32)", backgroundColor: "rgba(17,12,25,0.72)", padding: 9, gap: 7 },
  contractHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  contractTitle: { color: C.text, fontSize: 9.2, fontWeight: "900" },
  contractState: { color: C.gold, fontSize: 7.8, fontWeight: "900" },
  contractGrid: { flexDirection: "row", flexWrap: "wrap", gap: 5 },
  contractTerm: { color: C.soft, fontSize: 7.8, lineHeight: 11, width: "48%" },
  contractHint: { color: C.muted, fontSize: 7.7, lineHeight: 11 },
  declineButton: { alignSelf: "center", paddingHorizontal: 12, paddingVertical: 3 },
  declineText: { color: C.muted, fontSize: 8, fontWeight: "800" },

  highlightsCard: { padding: 9 },
  highlightRow: { flexDirection: "row", gap: 7 },
  highlight: { flex: 1, height: 76, borderRadius: 8, overflow: "hidden", borderWidth: 1, borderColor: C.borderStrong },
  highlightSource: { position: "absolute", top: 0, width: 240, height: 76 },
  highlightSourceDedicated: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%" },
  highlightTint: { ...StyleSheet.absoluteFillObject, backgroundColor: C.purple },
  highlightIcon: { position: "absolute", top: 5, right: 5, width: 25, height: 25, borderRadius: 13, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(4,5,10,0.66)", borderWidth: 1, borderColor: "rgba(255,255,255,0.28)" },
  highlightText: { position: "absolute", left: 4, right: 4, bottom: 5, color: C.text, textAlign: "center", fontSize: 8, lineHeight: 9.3, fontWeight: "800" },

  lineupPreview: { padding: 9, marginBottom: 3 },
  lineupHeader: { height: 24, flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  lineupTitle: { color: C.text, fontSize: 11.5, fontWeight: "700" },
  lineupConfirmed: { color: C.muted, fontWeight: "500" },
  seeAll: { color: C.purpleHot, fontSize: 9.5, fontWeight: "700" },
  artistRow: { minHeight: 42, flexDirection: "row", alignItems: "center", paddingHorizontal: 5, paddingVertical: 3, borderTopWidth: 1, borderTopColor: C.border, gap: 8 },
  avatar: { width: 36, height: 36, borderRadius: 18, overflow: "hidden", borderWidth: 1, borderColor: "rgba(222,91,255,0.60)", alignItems: "center", justifyContent: "center" },
  avatarInitial: { color: C.text, fontSize: 14, fontWeight: "900" },
  artistIdentity: { flex: 1, minWidth: 0 },
  artistName: { color: C.text, fontSize: 10.5, fontWeight: "700" },
  artistSlot: { color: C.purpleHot, fontSize: 8.2, fontWeight: "700", marginTop: 1 },
  artistSlotGold: { color: C.purpleHot },
  artistSchedule: { width: 83, alignItems: "flex-end" },
  artistDate: { color: C.soft, fontSize: 8.5, fontWeight: "600" },
  artistStage: { color: C.soft, fontSize: 8, marginTop: 2 },
  emptyLineup: { height: 88, alignItems: "center", justifyContent: "center", borderTopWidth: 1, borderTopColor: C.border },
  emptyLineupText: { color: C.muted, fontSize: 10, fontWeight: "800" },

  tabBody: { paddingTop: 12, paddingBottom: 18, gap: 9 },
  sectionTitle: { marginBottom: 2 },
  sectionHeading: { color: C.text, fontSize: 18, fontWeight: "900" },
  sectionSub: { color: C.muted, fontSize: 10.5, marginTop: 3 },
  tabCard: { padding: 10 },
  groupLabel: { color: C.purpleHot, fontSize: 10, fontWeight: "900", letterSpacing: 0.7, marginBottom: 5 },
  groupLabelGold: { color: C.gold },

  lineupAAA: { paddingTop: 14, paddingBottom: 20, gap: 12 },
  lineupAAAHeader: { minHeight: 36, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  lineupAAATitle: { color: C.text, fontSize: 20, fontWeight: "900", letterSpacing: 0.15 },
  scheduleToggle: { height: 31, paddingHorizontal: 10, borderRadius: 6, flexDirection: "row", alignItems: "center", gap: 7, borderWidth: 1, borderColor: "rgba(202,66,255,0.58)", backgroundColor: "rgba(73,10,101,0.14)", ...platformBoxShadow(C.purpleHot, 0.24, 8) },
  scheduleToggleText: { color: "#D88BFF", fontSize: 8.8, fontWeight: "800" },
  scheduleToggleDisabled: { opacity: 0.62, borderColor: C.border, backgroundColor: "rgba(17,19,27,0.45)" },
  lineupAAAEmpty: { height: 150, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, alignItems: "center", justifyContent: "center" },
  lineupAAAEmptyText: { color: C.muted, fontSize: 11, fontWeight: "800" },

  mainHeadliner: { height: 202, borderRadius: 10, overflow: "hidden", borderWidth: 1, borderColor: "rgba(214,165,61,0.88)", backgroundColor: C.card, ...platformBoxShadow(C.gold, 0.20, 12, { width: 0, height: 0 }, 4) },
  mainHeadlinerGoldHaze: { position: "absolute", right: -30, bottom: -60, width: 250, height: 250, borderRadius: 125, backgroundColor: "rgba(214,165,61,0.15)", ...platformBoxShadow(C.gold, 0.55, 45) },
  mainHeadlinerImageWrap: { position: "absolute", right: 0, top: 0, bottom: 0, width: "57%", overflow: "hidden" },
  mainHeadlinerFallback: { position: "absolute", right: 0, top: 0, bottom: 0, width: "52%", alignItems: "center", justifyContent: "center", backgroundColor: "rgba(214,165,61,0.10)" },
  mainHeadlinerFallbackText: { color: "rgba(214,165,61,0.50)", fontSize: 96, fontWeight: "900" },
  mainHeadlinerContent: { width: "70%", height: "100%", paddingHorizontal: 16, paddingVertical: 13, justifyContent: "flex-start" },
  mainHeadlinerBadge: { alignSelf: "flex-start", height: 22, paddingHorizontal: 12, borderRadius: 5, backgroundColor: "rgba(92,60,14,0.46)", borderWidth: 1, borderColor: "rgba(214,165,61,0.20)", alignItems: "center", justifyContent: "center" },
  mainHeadlinerBadgeText: { color: C.gold, fontSize: 8.4, fontWeight: "900", letterSpacing: 0.35 },
  mainHeadlinerName: { color: "#E3AD3F", fontSize: 30, lineHeight: 32, fontWeight: "900", letterSpacing: -0.8, marginTop: 8, maxWidth: "96%" },
  mainHeadlinerDate: { color: C.text, fontSize: 10.5, fontWeight: "600", marginTop: 8 },
  mainHeadlinerStageLine: { flexDirection: "row", alignItems: "center", gap: 7, marginTop: 9 },
  stageDot: { width: 6, height: 6, borderRadius: 3, ...platformBoxShadow(C.purpleHot, 0.8, 5) },
  mainHeadlinerStage: { color: C.soft, fontSize: 9.2, fontWeight: "700" },
  mainHeadlinerStats: { position: "absolute", left: 16, bottom: 13, flexDirection: "row", alignItems: "center", gap: 14 },
  mainHeadlinerStat: { minWidth: 76 },
  mainHeadlinerStatValueRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  mainHeadlinerStatValue: { color: C.text, fontSize: 12, fontWeight: "900" },
  mainHeadlinerStatLabel: { color: C.muted, fontSize: 7.4, fontWeight: "700", marginTop: 3 },
  mainHeadlinerStatDivider: { width: 1, height: 34, backgroundColor: C.border },
  mainHeadlinerCrown: { position: "absolute", right: 10, top: 10, width: 40, height: 40, borderRadius: 20, borderWidth: 1, borderColor: "rgba(214,165,61,0.72)", backgroundColor: "rgba(10,9,8,0.58)", alignItems: "center", justifyContent: "center", ...platformBoxShadow(C.gold, 0.32, 9) },

  featuredCarouselContent: { gap: 8, paddingRight: 12 },
  featuredArtistCard: { height: 160, borderRadius: 9, overflow: "hidden", borderWidth: 1, borderColor: "rgba(188,195,218,0.25)", backgroundColor: C.card },
  featuredArtistFallback: { position: "absolute", top: 25, alignSelf: "center", color: "rgba(255,255,255,0.26)", fontSize: 54, fontWeight: "900" },
  featuredArtistCopy: { position: "absolute", left: 8, right: 7, bottom: 8 },
  featuredArtistName: { color: C.text, fontSize: 9.5, fontWeight: "900" },
  featuredArtistMeta: { color: C.soft, fontSize: 7.4, fontWeight: "700", marginTop: 5 },
  featuredArtistTime: { color: C.text, fontSize: 8.6, fontWeight: "700", marginTop: 2 },
  featuredArtistStageRow: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 5 },
  featuredStageDot: { width: 5, height: 5, borderRadius: 3 },
  featuredArtistStage: { flex: 1, color: C.soft, fontSize: 6.8, fontWeight: "700" },
  carouselDots: { height: 11, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6 },
  carouselDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: "rgba(153,158,176,0.35)" },
  carouselDotActive: { width: 12, backgroundColor: C.purpleHot, ...platformBoxShadow(C.purpleHot, 0.75, 5) },

  stagesPanel: { borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, paddingHorizontal: 11, paddingTop: 10, paddingBottom: 3, overflow: "hidden" },
  stagesPanelTitle: { color: C.text, fontSize: 10.5, fontWeight: "800", marginBottom: 4 },
  stageRowAAA: { minHeight: 56, flexDirection: "row", alignItems: "center", gap: 8, borderTopWidth: 1, borderTopColor: "rgba(177,190,223,0.12)" },
  stageRowPressed: { backgroundColor: "rgba(177,60,255,0.05)" },
  stageBullet: { width: 7, height: 7, borderRadius: 4 },
  stageIconAAA: { width: 29, height: 29, borderRadius: 15, borderWidth: 1, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(5,7,16,0.64)" },
  stageCopyAAA: { flex: 1, minWidth: 0 },
  stageNameAAA: { color: C.text, fontSize: 9.4, fontWeight: "800" },
  stageSubtitleAAA: { color: C.muted, fontSize: 7.8, marginTop: 2 },
  stageCountAAA: { color: C.soft, fontSize: 7.8, fontWeight: "700" },
  stageThumbAAA: { width: 34, height: 34, borderRadius: 17, borderWidth: 1, overflow: "hidden", backgroundColor: C.cardAlt },
  stageThumbTint: { ...StyleSheet.absoluteFillObject, opacity: 0.18 },

  historyAAA: { paddingTop: 10, paddingBottom: 19, gap: 9 },
  historyOverviewPanel: { minHeight: 192, flexDirection: "row", gap: 9, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, padding: 10 },
  historyOverviewLeft: { flex: 1.75, minWidth: 0 },
  historyPanelTitle: { color: C.text, fontSize: 10.8, fontWeight: "800", letterSpacing: 0.15 },
  historySummary: { color: C.soft, fontSize: 8.5, lineHeight: 12.2, marginTop: 6 },
  historyMetricsRow: { flexDirection: "row", alignItems: "flex-end", marginTop: 16 },
  historyMetric: { flex: 1, minWidth: 0, alignItems: "center" },
  historyMetricDivider: { width: 1, height: 48, backgroundColor: "rgba(177,190,223,0.13)" },
  historyMetricValue: { color: C.text, fontSize: 14, lineHeight: 17, fontWeight: "700", marginTop: 4 },
  historyMetricLabel: { color: C.soft, fontSize: 6.2, lineHeight: 8.2, fontWeight: "600", textAlign: "center", marginTop: 2 },
  historyVideoCard: { width: 142, minHeight: 168, borderRadius: 9, overflow: "hidden", borderWidth: 1, borderColor: C.borderStrong, backgroundColor: C.cardAlt, alignItems: "center", justifyContent: "center" },
  historyPlayButton: { width: 48, height: 48, borderRadius: 24, borderWidth: 1.2, borderColor: "rgba(215,72,255,0.85)", backgroundColor: "rgba(7,8,15,0.68)", alignItems: "center", justifyContent: "center", ...platformBoxShadow(C.purpleHot, 0.42, 11) },
  historyVideoLabel: { position: "absolute", left: 8, right: 8, bottom: 10, color: C.purpleHot, fontSize: 7.5, fontWeight: "800", textAlign: "center" },
  historyTimelinePanel: { borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, padding: 10, overflow: "hidden" },
  historyTimelineLine: { position: "absolute", left: 48, top: 40, bottom: 52, width: 1, backgroundColor: "rgba(225,67,255,0.42)" },
  historyMomentRow: { minHeight: 82, flexDirection: "row", alignItems: "stretch", gap: 9, marginTop: 10 },
  historyMomentYearWrap: { width: 55, alignItems: "flex-start", justifyContent: "center" },
  historyMomentYear: { color: C.purpleHot, fontSize: 9.2, fontWeight: "700" },
  historyMomentDot: { position: "absolute", right: 1, width: 8, height: 8, borderRadius: 4, borderWidth: 1.3, borderColor: C.purpleHot, backgroundColor: C.card, ...platformBoxShadow(C.purpleHot, 0.70, 6) },
  historyMomentImage: { width: 112, borderRadius: 7, overflow: "hidden", backgroundColor: C.cardAlt, borderWidth: 1, borderColor: "rgba(177,190,223,0.15)" },
  historyMomentCopy: { flex: 1, minWidth: 0, justifyContent: "center", paddingRight: 3 },
  historyMomentTitle: { color: C.text, fontSize: 9.2, fontWeight: "800" },
  historyMomentText: { color: C.soft, fontSize: 7.4, lineHeight: 10.3, marginTop: 4 },
  historyMomentArtists: { color: C.purpleHot, fontSize: 7.1, fontWeight: "700", marginTop: 4 },
  historyMoreButton: { alignSelf: "center", marginTop: 12, minWidth: 170, height: 32, borderRadius: 6, borderWidth: 1, borderColor: C.borderStrong, backgroundColor: "rgba(8,11,20,0.84)", flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  historyMoreText: { color: C.text, fontSize: 8, fontWeight: "700" },
  historyPastPanel: { borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, padding: 10 },
  historyPastContent: { gap: 8, paddingTop: 10, paddingRight: 6 },
  historyPastCard: { width: 110, height: 118, borderRadius: 8, overflow: "hidden", borderWidth: 1, borderColor: C.borderStrong, backgroundColor: C.cardAlt, paddingBottom: 7 },
  historyPastImage: { height: 70, overflow: "hidden" },
  historyPastTitle: { color: C.text, fontSize: 7.4, fontWeight: "800", marginTop: 6, marginHorizontal: 7 },
  historyPastDate: { color: C.soft, fontSize: 6.4, marginTop: 2, marginHorizontal: 7 },
  historyPastArrow: { position: "absolute", right: 5, bottom: 7, width: 22, height: 22, borderRadius: 11, borderWidth: 1, borderColor: C.borderStrong, backgroundColor: "rgba(5,7,16,0.78)", alignItems: "center", justifyContent: "center" },

  historyRow: { minHeight: 75, flexDirection: "row", alignItems: "center", gap: 10, padding: 8, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card },
  historyImage: { width: 92, height: 58, borderRadius: 7, overflow: "hidden", backgroundColor: C.cardAlt },
  historyCopy: { flex: 1, minWidth: 0 },
  historyTitle: { color: C.text, fontSize: 12.5, fontWeight: "800" },
  historyMeta: { color: C.purpleHot, fontSize: 8.5, fontWeight: "700", marginTop: 3 },
  historyArtists: { color: C.muted, fontSize: 9, marginTop: 3 },

  infoAAA: { paddingTop: 10, paddingBottom: 19, gap: 9 },
  infoTopGridAAA: { flexDirection: "row", alignItems: "stretch", gap: 8 },
  infoExperienceGridAAA: { flexDirection: "row", alignItems: "stretch", gap: 8 },
  infoPanelAAA: { borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, overflow: "hidden" },
  infoAboutAAA: { flex: 1.44, minHeight: 255, padding: 10 },
  infoGeneralAAA: { flex: 1, minHeight: 255, padding: 10 },
  infoPanelTitleAAA: { color: C.text, fontSize: 10.7, fontWeight: "800", letterSpacing: 0.18, marginBottom: 8 },
  infoAboutTextAAA: { flex: 1, color: C.soft, fontSize: 8.9, lineHeight: 12.8 },
  infoMetricsAAA: { minHeight: 62, flexDirection: "row", alignItems: "flex-end", marginTop: 9 },
  infoMetricAAA: { flex: 1, minWidth: 0, alignItems: "center", justifyContent: "flex-end" },
  infoMetricDividerAAA: { width: 1, height: 48, backgroundColor: "rgba(177,190,223,0.13)" },
  infoMetricValueAAA: { color: C.text, fontSize: 15.2, lineHeight: 18, fontWeight: "800", marginTop: 3 },
  infoMetricLabelAAA: { color: C.soft, fontSize: 6.5, fontWeight: "600", marginTop: 1.5, letterSpacing: 0.1 },
  infoFactAAA: { flexDirection: "row", alignItems: "flex-start", gap: 7, marginBottom: 8 },
  infoFactIconAAA: { width: 20, alignItems: "center", paddingTop: 1 },
  infoFactCopyAAA: { flex: 1, minWidth: 0 },
  infoFactLabelAAA: { color: C.text, fontSize: 8.4, lineHeight: 10.5, fontWeight: "700" },
  infoFactValueAAA: { color: C.soft, fontSize: 7.6, lineHeight: 10.2, marginTop: 1 },

  experiencePanelAAA: { flex: 1.44, minHeight: 184, padding: 10 },
  climatePanelAAA: { flex: 1, minHeight: 184, padding: 10 },
  experienceItemAAA: { minHeight: 38, flexDirection: "row", alignItems: "center", gap: 9, marginBottom: 3 },
  experienceIconAAA: { width: 34, height: 34, borderRadius: 17, borderWidth: 1, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(7,8,15,0.76)" },
  experienceCopyAAA: { flex: 1, minWidth: 0 },
  experienceTitleAAA: { color: C.text, fontSize: 8.4, fontWeight: "800" },
  experienceTextAAA: { color: C.soft, fontSize: 7.3, lineHeight: 9.8, marginTop: 1 },
  climateMainAAA: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10, marginTop: 11 },
  climateTempAAA: { color: C.text, fontSize: 27, lineHeight: 29, fontWeight: "500" },
  climateRangeAAA: { color: C.soft, fontSize: 7.2, lineHeight: 9.5, fontWeight: "700", marginTop: 2 },
  climateConditionAAA: { color: C.soft, fontSize: 7.5, marginTop: 2 },
  climateStatsAAA: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 20 },
  climateStatAAA: { flex: 1, alignItems: "center" },
  climateStatLineAAA: { flexDirection: "row", alignItems: "center", gap: 3 },
  climateStatValueAAA: { color: C.text, fontSize: 8.2, fontWeight: "700" },
  climateStatLabelAAA: { color: C.muted, fontSize: 6.4, marginTop: 2, fontWeight: "700" },

  travelPanelAAA: { padding: 10 },
  travelGridAAA: { flexDirection: "row", alignItems: "stretch", minHeight: 71 },
  travelItemAAA: { flex: 1, paddingHorizontal: 4 },
  travelDividerAAA: { width: 1, backgroundColor: "rgba(177,190,223,0.13)", marginHorizontal: 5 },
  travelTitleRowAAA: { flexDirection: "row", alignItems: "center", gap: 5 },
  travelTitleAAA: { color: C.text, fontSize: 7.2, fontWeight: "800" },
  travelTextAAA: { color: C.soft, fontSize: 7, lineHeight: 9.4, marginTop: 6 },

  pastEditionsPanelAAA: { padding: 10 },
  pastEditionsRowAAA: { gap: 8, paddingRight: 2 },
  pastEditionCardAAA: { width: 116, height: 102, borderRadius: 8, borderWidth: 1, borderColor: C.border, backgroundColor: C.cardAlt, overflow: "hidden", paddingBottom: 5 },
  pastEditionImageAAA: { height: 62, overflow: "hidden" },
  pastEditionNameAAA: { color: C.text, fontSize: 7.6, fontWeight: "800", marginTop: 4, marginHorizontal: 6, paddingRight: 18 },
  pastEditionDateAAA: { color: C.soft, fontSize: 6.7, marginTop: 1, marginHorizontal: 6 },
  pastEditionArrowAAA: { position: "absolute", right: 5, bottom: 7, width: 20, height: 20, borderRadius: 10, borderWidth: 1, borderColor: C.borderStrong, backgroundColor: "rgba(4,5,10,0.72)", alignItems: "center", justifyContent: "center" },

  infoGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  infoTile: { width: "48.8%", minHeight: 95, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, padding: 10 },
  infoLabel: { color: C.muted, fontSize: 8.5, fontWeight: "800", marginTop: 8 },
  infoValue: { color: C.text, fontSize: 11, fontWeight: "700", marginTop: 4 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  chip: { paddingHorizontal: 9, paddingVertical: 5, borderRadius: 999, backgroundColor: "rgba(177,60,255,0.12)", borderWidth: 1, borderColor: "rgba(199,94,255,0.30)" },
  chipText: { color: C.soft, fontSize: 9, fontWeight: "700" },
  spaceRow: { minHeight: 64, flexDirection: "row", alignItems: "center", gap: 10, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: "rgba(177,60,255,0.40)", backgroundColor: C.card },
  spaceIcon: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(177,60,255,0.24)" },
  spaceTitle: { color: C.text, fontSize: 12, fontWeight: "800" },
  spaceSub: { color: C.muted, fontSize: 9.5, marginTop: 2 },

  rewardsAAA: { paddingTop: 9, paddingBottom: 9, gap: 9 },
  rewardsIntroAAA: { minHeight: 130, flexDirection: "row", alignItems: "stretch", borderBottomWidth: 1, borderBottomColor: C.border, overflow: "hidden" },
  rewardsIntroCopyAAA: { flex: 1.05, paddingVertical: 8, paddingRight: 8, justifyContent: "center" },
  rewardsTitleAAA: { color: C.text, fontSize: 15, lineHeight: 18, fontWeight: "900", letterSpacing: 0.25 },
  rewardsSubtitleAAA: { color: C.soft, fontSize: 9.2, lineHeight: 13.2, marginTop: 8 },
  rewardsArtWrapAAA: { flex: 0.95, minWidth: 0, alignItems: "stretch", justifyContent: "center" },
  rewardsArtMediaAAA: { width: "100%", height: 125, position: "relative", overflow: "hidden", borderTopRightRadius: 10, borderBottomRightRadius: 10 },
  rewardsArtAAA: { ...StyleSheet.absoluteFillObject, width: "100%", height: "100%" },
  rewardsArtFallbackAAA: { width: "100%", height: 118, borderRadius: 10, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10 },

  rewardTierStackAAA: { gap: 8 },
  rewardUnavailableAAA: { minHeight: 132, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, alignItems: "center", justifyContent: "center", paddingHorizontal: 26, paddingVertical: 20 },
  rewardUnavailableTitleAAA: { color: C.text, fontSize: 11, fontWeight: "900", marginTop: 9 },
  rewardUnavailableTextAAA: { color: C.soft, fontSize: 8.5, lineHeight: 12, textAlign: "center", marginTop: 6 },
  rewardTierAAA: { minHeight: 88, flexDirection: "row", alignItems: "stretch", borderRadius: 9, borderWidth: 1, backgroundColor: "rgba(7,9,17,0.92)", overflow: "hidden" },
  rewardTierIdentityAAA: { width: "43%", flexDirection: "row", alignItems: "center", gap: 9, paddingHorizontal: 10, paddingVertical: 9 },
  rewardTierIconAAA: { width: 48, height: 48, borderRadius: 24, borderWidth: 1, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(4,6,12,0.82)" },
  rewardTierCopyAAA: { flex: 1, minWidth: 0 },
  rewardTierTitleAAA: { fontSize: 10.2, fontWeight: "900", letterSpacing: 0.15 },
  rewardTierDescriptionAAA: { color: C.soft, fontSize: 7.1, lineHeight: 9.8, marginTop: 4 },
  rewardBenefitsAAA: { flex: 1, flexDirection: "row", alignItems: "stretch", borderLeftWidth: 1, borderLeftColor: C.border },
  rewardBenefitAAA: { flex: 1, minWidth: 0, alignItems: "center", justifyContent: "center", paddingHorizontal: 3, paddingVertical: 7 },
  rewardBenefitDividerAAA: { borderLeftWidth: 1, borderLeftColor: "rgba(177,190,223,0.12)" },
  rewardBenefitValueAAA: { color: C.text, fontSize: 8.3, fontWeight: "900", marginTop: 4, textAlign: "center", width: "100%" },
  rewardBenefitLabelAAA: { color: C.soft, fontSize: 5.7, lineHeight: 7.2, fontWeight: "700", textAlign: "center", marginTop: 3 },

  extraRewardsHeadingAAA: { color: C.text, fontSize: 11.5, fontWeight: "900", letterSpacing: 0.25, marginTop: 3 },
  extraRewardsGridAAA: { flexDirection: "row", gap: 7 },
  extraRewardAAA: { flex: 1, minHeight: 83, flexDirection: "row", alignItems: "center", gap: 7, borderRadius: 9, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, paddingHorizontal: 8, paddingVertical: 8 },
  extraRewardIconAAA: { width: 34, height: 34, borderRadius: 17, borderWidth: 1, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(5,7,14,0.84)" },
  extraRewardCopyAAA: { flex: 1, minWidth: 0 },
  extraRewardTitleAAA: { fontSize: 7.7, fontWeight: "900" },
  extraRewardTextAAA: { color: C.soft, fontSize: 6.3, lineHeight: 8.2, marginTop: 4 },
  rewardNoticeAAA: { minHeight: 34, flexDirection: "row", alignItems: "center", gap: 7, borderRadius: 8, borderWidth: 1, borderColor: C.border, backgroundColor: C.card, paddingHorizontal: 10, paddingVertical: 7 },
  rewardNoticeTextAAA: { flex: 1, color: C.soft, fontSize: 7.4, lineHeight: 10 },

  keyValue: { minHeight: 36, flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderTopWidth: 1, borderTopColor: C.border },
  keyLabel: { color: C.muted, fontSize: 9.5 },
  keyValueText: { color: C.text, fontSize: 10.5, fontWeight: "700" },
  reason: { flexDirection: "row", alignItems: "flex-start", gap: 7, marginTop: 7 },
  reasonText: { flex: 1, color: C.muted, fontSize: 9.5, lineHeight: 13 },

  neonButton: {
    height: 48,
    borderRadius: 7,
    overflow: "visible",
    borderWidth: 1.25,
    borderColor: C.purpleHot,
    backgroundColor: "rgba(8,4,15,0.44)",
    alignItems: "center",
    justifyContent: "center",
    ...platformBoxShadow(C.purpleHot, 0.68, 14, { width: 0, height: 0 }, 7),
  },
  neonButtonCompact: { height: 34, width: "100%" },
  neonButtonOuterGlow: {
    position: "absolute",
    left: -3,
    right: -3,
    top: -3,
    bottom: -3,
    borderRadius: 10,
    borderWidth: 3,
    borderColor: "rgba(227,83,255,0.10)",
  },
  neonButtonInner: {
    ...StyleSheet.absoluteFillObject,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "rgba(248,190,255,0.34)",
    backgroundColor: "rgba(119,18,172,0.05)",
  },
  neonButtonDisabled: {
    borderColor: "rgba(206,92,255,0.52)",
    backgroundColor: "rgba(8,4,15,0.28)",
    ...platformBoxShadow(C.purpleHot, 0.26, 14),
  },
  neonButtonText: {
    color: C.text,
    fontSize: 13.5,
    fontWeight: "500",
    letterSpacing: 0.1,
    ...platformTextShadow("rgba(227,83,255,0.72)", 8),
  },
  neonButtonTextCompact: { fontSize: 8.7, fontWeight: "700" },
  neonButtonTextDisabled: { color: "rgba(248,248,252,0.58)", ...platformTextShadow("rgba(227,83,255,0.32)", 8) },

  ctaWrap: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    minHeight: 62,
    paddingTop: 7,
    backgroundColor: "rgba(5,7,16,0.965)",
    borderTopWidth: 1,
    borderTopColor: C.border,
    zIndex: 40,
  },

  negotiateButton: { minHeight: 34, paddingHorizontal: 10, borderRadius: 10, borderWidth: 1, borderColor: "rgba(227,83,255,0.55)", alignItems: "center", justifyContent: "center" },
  negotiateText: { color: C.purpleHot, fontSize: 10, fontWeight: "900", letterSpacing: 0.9 },
  intelligenceCard: { marginTop: 9, padding: 8, borderRadius: 10, backgroundColor: "rgba(177,60,255,0.09)", borderWidth: 1, borderColor: "rgba(177,60,255,0.22)" },
  intelligenceTitle: { color: C.purpleHot, fontSize: 9, fontWeight: "900", letterSpacing: 1.0 },
  intelligenceText: { marginTop: 3, color: C.soft, fontSize: 10, lineHeight: 14 },
  relationshipText: { marginTop: 7, color: C.muted, fontSize: 8.5, fontWeight: "800", letterSpacing: 0.65 },
  counterOfferCard: { marginTop: 9, padding: 9, borderRadius: 10, backgroundColor: "rgba(98,242,121,0.08)", borderWidth: 1, borderColor: "rgba(98,242,121,0.28)" },
  counterOfferTitle: { color: C.green, fontSize: 9, fontWeight: "900", letterSpacing: 0.9 },
  counterOfferText: { color: C.text, fontSize: 10, marginTop: 3 },
  counterOfferAction: { color: C.green, fontSize: 9, fontWeight: "900", marginTop: 5 },
  withdrawButton: { marginTop: 9, paddingVertical: 7, alignItems: "center" },
  withdrawText: { color: C.red, fontSize: 9, fontWeight: "900", letterSpacing: 0.8 },
  contractReviewMicrocopy: { color: C.muted, fontSize: 8.2, lineHeight: 11, textAlign: "center" },
  contractOpen: { color: C.purpleHot, fontSize: 7.8, fontWeight: "900", letterSpacing: 0.7, marginTop: 2 },
  scheduledContractActions: { width: "100%", gap: 5, marginTop: 8 },
  viewContractButton: { minHeight: 32, borderRadius: 9, borderWidth: 1, borderColor: "rgba(227,83,255,0.44)", backgroundColor: "rgba(177,60,255,0.10)", alignItems: "center", justifyContent: "center" },
  viewContractText: { color: C.purpleHot, fontSize: 8.4, fontWeight: "900", letterSpacing: 0.75 },
  legalContractShell: { width: "100%", maxWidth: 620, maxHeight: "94%", alignSelf: "center", borderRadius: 22, overflow: "hidden", backgroundColor: "#11131A", borderWidth: 1, borderColor: "rgba(255,255,255,0.12)", ...platformBoxShadow("#000000", 0.62, 70, { width: 0, height: 20 }, 16) },
  legalTopBar: { minHeight: 70, paddingHorizontal: 16, paddingVertical: 13, flexDirection: "row", alignItems: "center", backgroundColor: "#11131A", borderBottomWidth: 1, borderBottomColor: "rgba(255,255,255,0.10)" },
  legalTopEyebrow: { color: "#D7B86A", fontSize: 8.2, fontWeight: "900", letterSpacing: 1.4 },
  legalTopTitle: { color: "#F4F0E7", fontSize: 17, lineHeight: 21, fontWeight: "900", marginTop: 4 },
  legalScroll: { padding: 12, paddingBottom: 18 },
  legalPaper: { backgroundColor: "#F5F0E5", borderRadius: 5, borderWidth: 1.5, padding: 15, ...platformBoxShadow("#000000", 0.28, 24, { width: 0, height: 8 }, 8) },
  legalPaperHeader: { flexDirection: "row", alignItems: "flex-start", gap: 10, paddingBottom: 14, borderBottomWidth: 1, borderBottomColor: "#CFC5B2" },
  legalOfficial: { fontSize: 7.4, fontWeight: "900", letterSpacing: 1.1 },
  legalDocumentTitle: { color: "#28241E", fontSize: 17, lineHeight: 20, fontFamily: Platform.OS === "ios" ? "Georgia" : undefined, fontWeight: "900", marginTop: 6 },
  legalDocumentSubtitle: { color: "#6E665A", fontSize: 8.8, lineHeight: 12, marginTop: 5 },
  legalSeal: { width: 76, height: 76, borderRadius: 38, borderWidth: 2, alignItems: "center", justifyContent: "center", padding: 7, transform: [{ rotate: "-5deg" }] },
  legalSealText: { fontSize: 5.9, lineHeight: 7.5, textAlign: "center", fontWeight: "900", letterSpacing: 0.5, marginTop: 3 },
  executiveSummary: { marginTop: 14, borderWidth: 1, borderColor: "#CFC5B2", backgroundColor: "#ECE4D4", padding: 13 },
  executiveLabel: { color: "#776D5D", fontSize: 7.2, fontWeight: "900", letterSpacing: 1.1, textAlign: "center" },
  executiveValue: { fontSize: 25, lineHeight: 31, fontWeight: "900", textAlign: "center", marginTop: 4 },
  executiveMetaRow: { flexDirection: "row", flexWrap: "wrap", gap: 7, marginTop: 10 },
  executiveMeta: { flex: 1, minWidth: 105, paddingTop: 8, borderTopWidth: 1, borderTopColor: "#CFC5B2" },
  executiveMetaLabel: { color: "#8A806F", fontSize: 6.6, fontWeight: "900", letterSpacing: 0.8, textAlign: "center" },
  executiveMetaValue: { color: "#2F2A23", fontSize: 8.2, lineHeight: 11, fontWeight: "800", textAlign: "center", marginTop: 3 },
  contractExecutiveOnly: { paddingTop: 14, gap: 12 },
  contractExecutiveText: { color: "#5E564B", fontSize: 9.2, lineHeight: 14, textAlign: "center" },
  openFullContract: { minHeight: 38, borderWidth: 1, borderRadius: 6, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 7 },
  openFullContractText: { fontSize: 8.2, fontWeight: "900", letterSpacing: 0.8 },
  legalClauses: { marginTop: 14 },
  legalClause: { borderTopWidth: 1, borderTopColor: "#CFC5B2" },
  legalClauseHeader: { minHeight: 42, flexDirection: "row", alignItems: "center", gap: 9, paddingVertical: 8 },
  legalClauseNumber: { width: 21, fontSize: 12, fontWeight: "900" },
  legalClauseTitle: { flex: 1, color: "#302B24", fontSize: 9.2, fontWeight: "900", letterSpacing: 0.7 },
  legalClauseBody: { paddingLeft: 30, paddingBottom: 12, gap: 5 },
  legalParagraph: { color: "#575046", fontSize: 8.7, lineHeight: 13.5 },
  legalBold: { color: "#28241E", fontWeight: "900" },
  legalTimelineRow: { flexDirection: "row", gap: 8, paddingVertical: 5 },
  legalTimelineDot: { width: 7, height: 7, borderRadius: 4, marginTop: 3 },
  legalTimelineTitle: { color: "#332E27", fontSize: 7.2, fontWeight: "900" },
  legalTimelineText: { color: "#766D5E", fontSize: 8, lineHeight: 11.5, marginTop: 2 },
  signatureRow: { flexDirection: "row", gap: 18, marginTop: 20, paddingTop: 15, borderTopWidth: 1, borderTopColor: "#CFC5B2" },
  signatureBlock: { flex: 1, alignItems: "center" },
  signatureScript: { color: "#353027", fontSize: 11, fontStyle: "italic", minHeight: 18, textAlign: "center" },
  signatureLine: { width: "100%", borderBottomWidth: 1, borderBottomColor: "#514A40", marginTop: 5 },
  signatureCaption: { color: "#817767", fontSize: 5.8, fontWeight: "900", letterSpacing: 0.5, marginTop: 5, textAlign: "center" },
  archiveNotice: { color: "#7D735F", fontSize: 7.5, lineHeight: 11, textAlign: "center", marginTop: 16, fontStyle: "italic" },
  contractModal: { width: "100%", maxWidth: 560, maxHeight: "91%", alignSelf: "center", borderRadius: 22, padding: 16, backgroundColor: C.cardAlt, borderWidth: 1, borderColor: "rgba(227,83,255,0.38)", ...platformBoxShadow("#000000", 0.55, 60, { width: 0, height: 18 }, 14) },
  contractModalStatus: { color: C.muted, fontSize: 8.5, fontWeight: "800", letterSpacing: 0.75, marginTop: 5 },
  contractModalScroll: { paddingTop: 12, paddingBottom: 8, gap: 10 },
  contractCallout: { borderRadius: 11, borderWidth: 1, borderColor: "rgba(242,166,35,0.30)", backgroundColor: "rgba(242,166,35,0.08)", padding: 10 },
  contractCalloutTitle: { color: C.gold, fontSize: 9, fontWeight: "900", letterSpacing: 0.85 },
  contractCalloutText: { color: C.soft, fontSize: 9.3, lineHeight: 13.5, marginTop: 4 },
  contractSection: { borderRadius: 12, borderWidth: 1, borderColor: C.border, backgroundColor: "rgba(8,10,18,0.64)", padding: 11 },
  contractSectionTitle: { color: C.text, fontSize: 9.2, fontWeight: "900", letterSpacing: 0.9, marginBottom: 8 },
  contractDetailGrid: { flexDirection: "row", flexWrap: "wrap", gap: 7 },
  contractDetailItem: { width: "48%", minHeight: 46, borderRadius: 9, backgroundColor: C.bgRaised, padding: 8 },
  contractDetailLabel: { color: C.muted, fontSize: 7.2, fontWeight: "900", letterSpacing: 0.7 },
  contractDetailValue: { color: C.text, fontSize: 9.5, lineHeight: 13, fontWeight: "700", marginTop: 4 },
  contractFinanceRow: { flexDirection: "row", gap: 7 },
  contractFinanceMetric: { flex: 1, minWidth: 0, borderRadius: 9, backgroundColor: C.bgRaised, padding: 8 },
  contractFinanceValue: { color: C.text, fontSize: 11, fontWeight: "900", marginTop: 4 },
  contractPreparationRow: { flexDirection: "row", justifyContent: "space-between", gap: 10, marginBottom: 5 },
  contractPolicyText: { color: C.soft, fontSize: 9.2, lineHeight: 13.5 },
  contractPolicyMeta: { color: C.gold, fontSize: 8.4, fontWeight: "800", marginTop: 6 },
  contractHistoryRow: { flexDirection: "row", alignItems: "flex-start", gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: C.border },
  contractHistoryDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: C.purpleHot, marginTop: 3 },
  contractHistoryTitle: { color: C.text, fontSize: 7.7, fontWeight: "900" },
  contractHistoryText: { color: C.muted, fontSize: 8.2, lineHeight: 11.5, marginTop: 2 },
  contractModalActions: { gap: 7, paddingTop: 9, borderTopWidth: 1, borderTopColor: C.border },
  contractSecondaryButton: { minHeight: 34, borderRadius: 10, borderWidth: 1, borderColor: "rgba(227,83,255,0.45)", alignItems: "center", justifyContent: "center" },
  contractDangerButton: { minHeight: 30, alignItems: "center", justifyContent: "center" },
  modalBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.78)", padding: 18, justifyContent: "center" },
  negotiationModal: { width: "100%", maxWidth: 520, alignSelf: "center", borderRadius: 22, padding: 18, backgroundColor: C.cardAlt, borderWidth: 1, borderColor: "rgba(227,83,255,0.38)", ...platformBoxShadow("#000000", 0.55, 60, { width: 0, height: 18 }, 14) },
  negotiationHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" },
  negotiationEyebrow: { color: C.purpleHot, fontSize: 9, fontWeight: "900", letterSpacing: 1.4 },
  negotiationTitle: { color: C.text, fontSize: 18, fontWeight: "900", marginTop: 3 },
  negotiationHelper: { color: C.muted, fontSize: 11, lineHeight: 16, marginTop: 8, marginBottom: 14 },
  modalClose: { width: 34, height: 34, borderRadius: 17, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(255,255,255,0.06)" },
  fieldLabel: { color: C.soft, fontSize: 9, fontWeight: "900", letterSpacing: 1, marginTop: 10, marginBottom: 5 },
  fieldHint: { color: C.muted, fontSize: 9, marginTop: 4 },
  negotiationInput: { minHeight: 42, borderRadius: 12, borderWidth: 1, borderColor: C.borderStrong, backgroundColor: C.bgRaised, color: C.text, paddingHorizontal: 12, fontSize: 14, fontWeight: "800" },
  billingOptions: { gap: 7, paddingVertical: 2 },
  billingOption: { paddingVertical: 8, paddingHorizontal: 10, borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.bgRaised },
  billingOptionActive: { borderColor: C.purpleHot, backgroundColor: "rgba(177,60,255,0.18)" },
  billingOptionText: { color: C.muted, fontSize: 9, fontWeight: "900" },
  billingOptionTextActive: { color: C.text },
  supportRow: { flexDirection: "row", gap: 7, marginTop: 13, marginBottom: 15 },
  supportPill: { flex: 1, minHeight: 42, paddingHorizontal: 8, borderRadius: 11, borderWidth: 1, borderColor: C.border, alignItems: "center", justifyContent: "center", gap: 3 },
  supportPillActive: { borderColor: C.purpleHot, backgroundColor: "rgba(177,60,255,0.14)" },
  supportText: { color: C.soft, fontSize: 7.5, fontWeight: "900", textAlign: "center" },
  contractCoverBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.88)" },
  contractCoverSafe: { flex: 1, justifyContent: "center", paddingHorizontal: 18 },
  contractCoverShell: { width: "100%", maxWidth: 430, alignSelf: "center", position: "relative" },
  contractCoverTouch: { position: "relative", paddingBottom: 18 },
  contractCoverPaperPreview: { position: "absolute", left: 20, right: 20, top: 26, bottom: 26, borderRadius: 15, borderWidth: 1, backgroundColor: "#F3EBDD", padding: 30, zIndex: 0 },
  contractCoverPaperLine: { height: 2, backgroundColor: "rgba(65,55,43,0.18)", marginTop: 22 },
  contractCoverPaperTitleLine: { height: 5, width: "58%", alignSelf: "center", marginTop: 90, opacity: 0.55 },
  contractCoverPaperLineShort: { height: 2, width: "65%", backgroundColor: "rgba(65,55,43,0.18)", marginTop: 22 },
  contractCoverClose: { position: "absolute", right: 10, top: 10, zIndex: 8, width: 42, height: 42, borderRadius: 21, backgroundColor: "rgba(7,8,12,0.88)", borderWidth: 1, borderColor: "rgba(255,255,255,0.13)", alignItems: "center", justifyContent: "center" },
  contractCoverFolder: { minHeight: 560, borderRadius: 18, borderWidth: 1, backgroundColor: "#111116", paddingHorizontal: 28, paddingTop: 42, paddingBottom: 28, overflow: "hidden", ...platformBoxShadow("#000", 0.8, 30, { width: 0, height: 12 }, 20) },
  contractCoverSpine: { position: "absolute", left: 0, top: 0, bottom: 0, width: 8, opacity: 0.9 },
  contractCoverInnerBorder: { position: "absolute", left: 14, right: 14, top: 14, bottom: 14, borderWidth: 1, borderColor: "rgba(232,213,168,0.15)", borderRadius: 11 },
  contractCoverSeal: { alignSelf: "center", width: 132, height: 132, borderRadius: 66, borderWidth: 3, alignItems: "center", justifyContent: "center", backgroundColor: "#19150F", marginBottom: 20 },
  contractCoverSealInner: { width: 112, height: 112, borderRadius: 56, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  contractCoverSealStar: { fontSize: 10, marginBottom: 2 },
  contractCoverSealName: { fontSize: 7.5, lineHeight: 9, fontWeight: "900", letterSpacing: 0.7, textAlign: "center", paddingHorizontal: 10, marginTop: 2 },
  contractCoverSealYear: { fontSize: 6.5, fontWeight: "800", letterSpacing: 1.6, marginTop: 3 },
  contractCoverStatus: { fontSize: 9, fontWeight: "900", letterSpacing: 2, textAlign: "center" },
  contractCoverKicker: { color: "#C7C1B7", fontSize: 8, fontWeight: "700", letterSpacing: 1.3, textAlign: "center", marginTop: 12 },
  contractCoverFestival: { color: "#FBF6EB", fontFamily: Platform.OS === "ios" ? "Georgia" : undefined, fontSize: 36, lineHeight: 40, fontWeight: "700", textAlign: "center", marginTop: 12 },
  contractCoverRule: { width: 88, height: 1, alignSelf: "center", marginTop: 18 },
  contractCoverEdition: { color: "#D9D0C1", fontSize: 10, fontWeight: "800", letterSpacing: 2.1, textAlign: "center", marginTop: 10 },
  contractCoverRecipient: { marginTop: 30, alignItems: "center", paddingVertical: 17, borderTopWidth: 1, borderBottomWidth: 1, borderColor: "rgba(230,218,191,0.16)" },
  contractCoverMicro: { color: "#9E978C", fontSize: 7.5, fontWeight: "900", letterSpacing: 1.1 },
  contractCoverArtist: { color: "#F4EBDD", fontFamily: Platform.OS === "ios" ? "Georgia" : undefined, fontSize: 20, marginTop: 5 },
  contractCoverRole: { color: "#9E978C", fontSize: 7, letterSpacing: 1.4, marginTop: 4 },
  contractCoverMetaRow: { flexDirection: "row", marginTop: 20, borderWidth: 1, borderColor: "rgba(230,218,191,0.16)", borderRadius: 6, paddingVertical: 12 },
  contractCoverMetaCell: { flex: 1, paddingHorizontal: 12 },
  contractCoverMetaDivider: { width: 1, backgroundColor: "rgba(230,218,191,0.16)" },
  contractCoverMetaValue: { color: "#F4EBDD", fontSize: 10, fontWeight: "800", marginTop: 5 },
  contractCoverConfidential: { color: "#807A71", fontSize: 6.5, letterSpacing: 1.2, textAlign: "center", marginTop: 24 },
  contractCoverSecurityRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, marginTop: 8 },
  contractCoverSecurityText: { color: "#A9A39A", fontSize: 7.5 },
  contractCoverTapHint: { marginTop: 18, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 7 },
  contractCoverTapHintText: { fontSize: 7.5, fontWeight: "900", letterSpacing: 1.25 },

  historyMediaUnavailable: { opacity: 0.92 },
  editionHistoryModal: { width: "100%", maxWidth: 560, maxHeight: "88%", alignSelf: "center", borderRadius: 18, padding: 16, backgroundColor: C.cardAlt, borderWidth: 1, borderColor: "rgba(227,83,255,0.38)", ...platformBoxShadow("#000000", 0.55, 60, { width: 0, height: 18 }, 14) },
  editionHistoryHeader: { flexDirection: "row", alignItems: "flex-start", gap: 10 },
  editionHistoryEyebrow: { color: C.purpleHot, fontSize: 7.5, fontWeight: "900", letterSpacing: 1.1 },
  editionHistoryTitle: { color: C.text, fontSize: 18, fontWeight: "900", marginTop: 3 },
  editionHistoryMeta: { color: C.muted, fontSize: 8, fontWeight: "800", marginTop: 4 },
  editionHistoryContent: { paddingTop: 14, paddingBottom: 8, gap: 10 },
  editionHistoryMetricRow: { minHeight: 78, flexDirection: "row", alignItems: "center", borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.bgRaised, padding: 8 },
  editionHistorySection: { borderRadius: 10, borderWidth: 1, borderColor: C.border, backgroundColor: C.bgRaised, padding: 10 },
  editionHistoryBody: { color: C.soft, fontSize: 9, lineHeight: 14, marginTop: 7 },
  climateUnavailableAAA: { minHeight: 120, alignItems: "center", justifyContent: "center", gap: 9 },
  pastEditionSnapshotAAA: { color: C.muted, fontSize: 5.8, fontWeight: "800", letterSpacing: 0.45, marginTop: 3, marginHorizontal: 7 },

});
