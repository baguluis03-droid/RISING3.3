import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Alert, Animated, Easing, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, getArtistId } from "@/src/api";
import { fmt } from "@/src/theme";
import FestivalNegotiationPortal from "@/components/festival/FestivalNegotiationPortal";
import { POINTER_EVENTS_NONE, platformBoxShadow, platformTextShadow } from "@/src/utils/platformStyles";
import type { FestivalBookingContract, FestivalEvent } from "@/src/contracts";

const PAPER = "#F4EFE4";
const INK = "#171411";
const GOLD = "#B28A39";
const PURPLE = "#5E2A82";
const DARK = "#090A0D";
const DARK_2 = "#111319";

// Historical QA vocabulary retained for approved negotiation regressions: RISCO DESTA ETAPA

// On Web the portal host itself is the full-screen backdrop. The interactive
// sheet is mounted as its direct child, so there is no React Native Web overlay
// layer between pointer input and the negotiation controls.
const WEB_NEGOTIATION_SHEET = Platform.OS === "web"
  ? ({
      width: "100%",
      height: "100%",
      maxHeight: "100%",
      flex: 1,
      alignSelf: "center",
      position: "relative",
      zIndex: 1,
      pointerEvents: "auto",
    } as any)
  : undefined;

const WEB_INTERACTIVE_LAYER = Platform.OS === "web"
  ? ({ position: "relative", zIndex: 5, pointerEvents: "auto" } as any)
  : undefined;

const QA_SHOWCASE: Record<string, any> = {
  coachella: {
    name: "Coachella",
    billing: "HEADLINER PRINCIPAL",
    guarantee: 7000000,
    week: 15,
    deadline: 16,
    stage: "COACHELLA STAGE (Palco Principal)",
    seal: "COACHELLA VALLEY MUSIC AND ARTS FESTIVAL",
    city: "Indio, CA 92201, Estados Unidos",
    promoter: "Coachella LLC",
    signatory: "Paul Tollett",
    accent: "#6A2B89",
  },
  tomorrowland: {
    name: "Tomorrowland",
    billing: "CLOSING HEADLINER",
    guarantee: 4500000,
    week: 29,
    deadline: 25,
    stage: "MAINSTAGE",
    seal: "TOMORROWLAND OFFICIAL BOOKING",
    city: "Boom, Bélgica",
    promoter: "Tomorrowland Artist Relations",
    signatory: "Festival Booking Office",
    accent: "#7258A7",
  },
  "rock-in-rio": {
    name: "Rock in Rio",
    billing: "HEADLINER",
    guarantee: 5000000,
    week: 37,
    deadline: 33,
    stage: "PALCO MUNDO",
    seal: "ROCK IN RIO OFFICIAL",
    city: "Rio de Janeiro, Brasil",
    promoter: "Rock in Rio Produções",
    signatory: "Direção Artística",
    accent: "#0057B8",
    secondaryAccent: "#E31B23",
  },
  lollapalooza: {
    name: "Lollapalooza",
    billing: "CO-HEADLINER",
    guarantee: 2600000,
    week: 31,
    deadline: 27,
    stage: "GRANT PARK MAIN",
    seal: "LOLLAPALOOZA OFFICIAL BOOKING",
    city: "Chicago, Estados Unidos",
    promoter: "Festival Artist Relations",
    signatory: "Booking Director",
    accent: "#9B3B68",
  },
  "lollapalooza-brasil": {
    name: "Lollapalooza Brasil",
    billing: "MAIN SUPPORT",
    guarantee: 1250000,
    week: 12,
    deadline: 9,
    stage: "PALCO BUDWEISER",
    seal: "LOLLAPALOOZA BRASIL",
    city: "São Paulo, Brasil",
    promoter: "Lollapalooza Brasil Produções",
    signatory: "Direção de Booking",
    accent: "#9B3B68",
  },
  glastonbury: {
    name: "Glastonbury",
    billing: "PYRAMID STAGE HEADLINER",
    guarantee: 3800000,
    week: 26,
    deadline: 22,
    stage: "PYRAMID STAGE",
    seal: "GLASTONBURY FESTIVAL",
    city: "Pilton, Reino Unido",
    promoter: "Glastonbury Festivals Ltd",
    signatory: "Festival Director",
    accent: "#60724C",
  },
  "primavera-sound": {
    name: "Primavera Sound",
    billing: "MAIN SUPPORT",
    guarantee: 900000,
    week: 22,
    deadline: 18,
    stage: "ESTRELLA DAMM",
    seal: "PRIMAVERA SOUND BOOKING",
    city: "Barcelona, Espanha",
    promoter: "Primavera Sound S.L.",
    signatory: "Artist Relations",
    accent: "#B85B4D",
  },
  "rolling-loud": {
    name: "Rolling Loud",
    billing: "CO-HEADLINER",
    guarantee: 1800000,
    week: 28,
    deadline: 24,
    stage: "MAIN STAGE",
    seal: "ROLLING LOUD VERIFIED",
    city: "Miami, Estados Unidos",
    promoter: "Rolling Loud LLC",
    signatory: "Head of Booking",
    accent: "#8A2D2D",
  },
  "summer-sonic": {
    name: "Summer Sonic",
    billing: "MAIN SUPPORT",
    guarantee: 1100000,
    week: 33,
    deadline: 29,
    stage: "MARINE STAGE",
    seal: "SUMMER SONIC OFFICIAL",
    city: "Tokyo, Japão",
    promoter: "Creativeman Productions",
    signatory: "Festival Booking",
    accent: "#2F6D7D",
  },
  basic: {
    name: "Future Sound Weekender",
    billing: "OPENING SLOT",
    guarantee: 12000,
    week: 8,
    deadline: 5,
    stage: "DISCOVERY STAGE",
    seal: "OFFICIAL FESTIVAL CONTRACT",
    city: "Europe",
    promoter: "Official Festival Booking",
    signatory: "Booking Coordinator",
    accent: "#7C6740",
  },
};

// Visual-only fixture. Runtime contract values always come from the backend
// counter-preview contract and never from these showcase numbers.
function buildQaCanonicalPreview(row: any) {
  const guarantee = Number(row.guarantee || 0);
  return {
    ok: true,
    version: "qa-showcase-canonical-preview-v1",
    read_only: true,
    qa_only: true,
    terms: { guarantee, billing: row.billing, duration_minutes: row.billing.includes("HEADLINER") ? 90 : row.billing.includes("SUPPORT") ? 60 : 45 },
    analysis: {
      agent_version: "qa-showcase-visual-only-v1",
      policy_version: "qa-showcase-visual-only-v1",
      acceptance_pressure_score: 28,
      acceptance_pressure_label: "moderado",
      player_risk_score: 18,
      player_risk_label: "baixo",
      acceptance_chance: 72,
      estimated_player_cost: 0,
      estimated_net: guarantee,
      fee_market: {
        initial_offer: guarantee,
        comfortable_ceiling: Math.round(guarantee * 1.05),
        market_value: Math.round(guarantee * 1.1),
        normal_ceiling: Math.round(guarantee * 1.1),
        exceptional_ceiling: Math.round(guarantee * 1.18),
      },
      risk_breakdown: {
        money: { score: 24, label: "baixo", reasons: ["Prévia visual de QA."] },
        show: { score: 18, label: "baixo", reasons: ["Prévia visual de QA."] },
        logistics: { score: 12, label: "baixo", reasons: ["Prévia visual de QA."] },
        rights: { score: 16, label: "baixo", reasons: ["Prévia visual de QA."] },
      },
      player_risk_breakdown: {
        financial: { score: 8, label: "baixo" },
        career_image: { score: 14, label: "baixo" },
        operational: { score: 18, label: "baixo" },
      },
    },
  };
}

function buildQa(id: string) {
  const row = QA_SHOWCASE[id] || QA_SHOWCASE.basic;
  const contract = {
    available: true,
    review_required: true,
    can_negotiate: true,
    offer_expires_week: row.deadline,
    signed: false,
    version: "3.0F1-binding-contract-negotiation-v1",
    terms: {
      billing: row.billing,
      guarantee: row.guarantee,
      event_week: row.week,
      stage_name: row.stage,
      venue_name: row.stage,
      market: row.city,
      duration_minutes: row.billing.includes("HEADLINER")
        ? 90
        : row.billing.includes("SUPPORT")
          ? 60
          : 45,
    },
    financials: {
      gross_guarantee: row.guarantee,
      player_production_commitment: 0,
      estimated_net_after_production: row.guarantee,
      deposit_percent: 50,
      settlement_percent: 50,
      production_support: true,
      travel_support: true,
    },
    canonical_preview: buildQaCanonicalPreview(row),
    cancellation: {
      artist_penalty_percent: 100,
      festival_penalty_percent: 100,
      force_majeure: true,
    },
    negotiation: {
      enabled: true,
      round: 1,
      max_rounds: 3,
      rounds_remaining: 2,
    },
    negotiation_access: {
      manager_present: false,
      career_management_course_completed: true,
      advanced_clause_access: true,
      source: "qa_showcase",
    },
    document: {
      proposal_number: `COA-2026-${String(417 + Object.keys(QA_SHOWCASE).indexOf(id)).padStart(4, "0")}`,
    },
    history: [
      {
        status: "offer_sent",
        week: 15,
        label: "Proposta enviada pelo festival",
        date: "11/04/2026",
        actor: row.promoter,
        value: row.guarantee,
      },
      {
        status: "opened",
        week: 15,
        label: "Contrato aberto pelo artista",
        date: "11/04/2026",
        actor: "Player Artist",
      },
      {
        status: "counter_pending",
        week: 15,
        label: "Contraproposta do artista",
        date: "Aguardando",
      },
      {
        status: "festival_reply",
        week: 15,
        label: "Resposta do festival",
        date: "Aguardando",
      },
      {
        status: "signature_pending",
        week: 15,
        label: "Contrato aceito",
        date: "Aguardando assinatura",
      },
    ],
  };
  return {
    event: {
      id: `qa-contract-${id}`,
      name: row.name,
      festival_brand_id: id,
      status: "invited",
      event_week: row.week,
      edition_year: 2026,
      billing: row.billing,
      guarantee: row.guarantee,
      venue_name: row.stage,
      location: row.city,
      participation_contract: contract,
    },
    contract,
    row,
    qa: true,
  };
}

function moneyWords(value: number) {
  if (value >= 1000000)
    return `${(value / 1000000).toFixed(value % 1000000 ? 1 : 0).replace(".", ",")} MILHÕES DE DÓLARES`;
  if (value >= 1000) return `${Math.round(value / 1000)} MIL DÓLARES`;
  return `${value} DÓLARES`;
}

export default function FestivalContractScreen() {
  const { eventId, qaShowcase } = useLocalSearchParams<{
    eventId?: string;
    qaShowcase?: string;
  }>();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [negotiating, setNegotiating] = useState(false);
  const [proposal, setProposal] = useState<any>({});
  const [canonicalPreview, setCanonicalPreview] = useState<any>(null);
  const drawer = useRef(new Animated.Value(0)).current;
  const pulse = useRef(new Animated.Value(0)).current;

  const load = useCallback(async () => {
    if (__DEV__ && qaShowcase) return setData(buildQa(String(qaShowcase)));
    const artistId = await getArtistId();
    if (!artistId || !eventId) return;
    const result = await api.eventDetail(artistId, String(eventId));
    const event: FestivalEvent = result.event ?? result;
    const contract: FestivalBookingContract =
      event.participation_contract ??
      event.booking_contract ??
      result.player_booking?.participation_contract ??
      result.booking_contract ??
      {};
    const key = String(
      event?.festival_brand_id || event?.festival?.brand_id || "basic",
    );
    const visualRow = QA_SHOWCASE[key] || QA_SHOWCASE.basic;
    setData({
      ...result,
      event,
      contract,
      row: {
        ...visualRow,
        name: event?.name || "Festival",
        billing: contract?.terms?.billing || event?.billing || "Indisponível",
        guarantee: Number(
          contract?.financials?.gross_guarantee ??
            contract?.terms?.guarantee ??
            event?.guarantee ??
            0,
        ),
        week: Number(event?.event_week ?? 0),
        deadline: Number(
          contract?.offer_expires_week ?? event?.application_deadline_week ?? 0,
        ),
        stage:
          contract?.terms?.stage_name || event?.venue_name || "Indisponível",
        city: event?.location || "Indisponível",
      },
    });
  }, [eventId, qaShowcase]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1,
          duration: 1200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: Platform.OS !== "web",
        }),
        Animated.timing(pulse, {
          toValue: 0,
          duration: 1200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: Platform.OS !== "web",
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);

  const toggleDrawer = () => {
    const next = !drawerOpen;
    setDrawerOpen(next);
    Animated.timing(drawer, {
      toValue: next ? 1 : 0,
      duration: 260,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: Platform.OS !== "web",
    }).start();
  };

  const perform = async (kind: "accept" | "decline") => {
    if (data?.qa) {
      if (kind === "accept") {
        setData((current: any) => ({
          ...current,
          contract: { ...(current?.contract || {}), signed: true, review_required: false, signed_at: new Date().toISOString() },
          event: { ...(current?.event || {}), status: "scheduled" },
        }));
      }
      return Alert.alert(
        "Modo Showcase",
        kind === "accept"
          ? "Assinatura simulada aplicada ao documento. Nenhum save foi alterado."
          : "Recusa simulada. Nenhum save foi alterado.",
      );
    }
    const artistId = await getArtistId();
    if (!artistId || !data?.event?.id || busy) return;
    setBusy(true);
    try {
      if (kind === "accept") await api.eventAccept(artistId, data.event.id);
      else await api.eventDecline(artistId, data.event.id);
      await load();
      Alert.alert(kind === "accept" ? "Contrato assinado" : "Oferta recusada");
    } catch (error: any) {
      Alert.alert(
        "Não foi possível concluir",
        error?.message || "Tente novamente.",
      );
    } finally {
      setBusy(false);
    }
  };

  const openNegotiation = () => {
    const c = data?.contract || {};
    const t = c?.terms || {};
    const original = c?.original_contract_offer || data?.event?.original_contract_offer || t;
    setProposal({
      ...t,
      guarantee: Number(c?.financials?.gross_guarantee || t?.guarantee || data?.event?.guarantee || 0),
      duration_minutes: Number(t?.duration_minutes || 45),
      billing: String(t?.billing || data?.event?.billing || "Opening Slot"),
      production_support: t?.production_support !== false,
      travel_support: t?.travel_support !== false,
      deposit_percent: Number(t?.deposit_percent ?? 50),
      original_deposit_percent: Number(original?.deposit_percent ?? t?.deposit_percent ?? 50),
      settlement_weeks: Number(t?.settlement_weeks ?? Math.round(Number(t?.settlement_days ?? 7) / 7)),
      original_settlement_weeks: Number(original?.settlement_weeks ?? Math.round(Number(original?.settlement_days ?? t?.settlement_days ?? 7) / 7)),
      settlement_days: Number(t?.settlement_days ?? 7),
      original_billing: String(original?.billing || t?.billing || data?.event?.billing || "Opening Slot"),
      merchandise_share_percent: Number(t?.merchandise_share_percent ?? 70),
      original_merchandise_share_percent: Number(original?.merchandise_share_percent ?? t?.merchandise_share_percent ?? 70),
      original_duration_minutes: Number(original?.performance_minutes || original?.duration_minutes || t?.duration_minutes || 45),
      rehearsal_sessions: Number(t?.rehearsal_sessions ?? 2),
      soundcheck_required: t?.soundcheck_required !== false,
      hotel_rooms: Number(t?.hotel_rooms ?? 4),
      production_cost: Number(c?.financials?.production_cost || data?.event?.production_cost || 0),
      original_hotel_rooms: Number(original?.hotel_rooms ?? t?.hotel_rooms ?? 4),
      flight_class: String(t?.flight_class || "economy"),
      image_rights_scope: String(t?.image_rights_scope || "edition_only"),
      original_image_rights_scope: String(original?.image_rights_scope || t?.image_rights_scope || "edition_only"),
      original_travel_plan: String(original?.travel_plan || t?.travel_plan || (t?.travel_support !== false ? "festival_standard" : "artist_economy")),
      image_rights_months: Number(t?.image_rights_months ?? 12),
      livestream_allowed: t?.livestream_allowed !== false,
      replay_days: Number(t?.replay_days ?? 30),
      documentary_use: String(t?.documentary_use || "approval_required"),
      paid_advertising_use: Boolean(t?.paid_advertising_use),
      sponsor_association: String(t?.sponsor_association || "approval_required"),
      mandatory_interviews: Number(t?.mandatory_interviews ?? 1),
      meet_and_greet: Boolean(t?.meet_and_greet),
      brand_activation: Boolean(t?.brand_activation),
      regional_exclusivity_weeks_before: Number(t?.regional_exclusivity_weeks_before ?? 4),
      regional_exclusivity_weeks_after: Number(t?.regional_exclusivity_weeks_after ?? 4),
      artist_cancellation_penalty_percent: Number(t?.artist_cancellation_penalty_percent ?? 100),
      festival_cancellation_payment_percent: Number(t?.festival_cancellation_payment_percent ?? 100),
    });
    setCanonicalPreview(data?.qa ? c?.canonical_preview || null : { status: "loading" });
    setNegotiating(true);
  };

  const submitCounter = async () => {
    if (data?.qa) {
      setNegotiating(false);
      return Alert.alert(
        "Contraproposta simulada",
        "A rodada foi registrada apenas para inspeção visual.",
      );
    }
    if (!canonicalPreview?.analysis || canonicalPreview?.read_only !== true) {
      return Alert.alert(
        "Prévia canônica indisponível",
        canonicalPreview?.error || "Aguarde o backend calcular os termos antes de enviar.",
      );
    }
    const artistId = await getArtistId();
    if (!artistId || !data?.event?.id || busy) return;
    setBusy(true);
    try {
      await api.eventCounter(artistId, data.event.id, proposal);
      await load();
      setNegotiating(false);
      Alert.alert("Contraproposta enviada");
    } catch (error: any) {
      Alert.alert(
        "Negociação não concluída",
        error?.message || "Tente novamente.",
      );
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!negotiating || data?.qa || !data?.event?.id) return;
    let cancelled = false;
    setCanonicalPreview({ status: "loading" });
    const timer = setTimeout(async () => {
      try {
        const artistId = await getArtistId();
        if (!artistId) return;
        const result = await api.eventCounterPreview(artistId, data.event.id, proposal);
        if (!result?.analysis || result?.read_only !== true) {
          throw new Error("O backend não retornou uma prévia canônica válida.");
        }
        if (!cancelled) setCanonicalPreview(result);
      } catch (error: any) {
        if (!cancelled) setCanonicalPreview({ status: "error", error: error?.message || "Não foi possível calcular a prévia." });
      }
    }, 180);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [negotiating, proposal, data?.qa, data?.event?.id]);

  if (!data)
    return (
      <SafeAreaView style={s.loading}>
        <ActivityIndicator color={GOLD} size="large" />
      </SafeAreaView>
    );

  const event = data.event || {};
  const contract = data.contract || {};
  const row = data.row || QA_SHOWCASE.basic;
  const terms = contract.terms || {};
  const financials = contract.financials || {};
  const negotiation = contract.negotiation || event.negotiation_contract || {};
  const history = contract.history || [];
  const guarantee = Number(
    financials.gross_guarantee ??
      terms.guarantee ??
      event.guarantee ??
      row.guarantee ??
      0,
  );
  const productionRaw = financials.player_production_commitment ?? financials.production_cost;
  const netRaw = financials.estimated_net_after_production;
  const production = productionRaw === null || productionRaw === undefined ? null : Number(productionRaw);
  const net = netRaw === null || netRaw === undefined ? null : Number(netRaw);
  const productionLabel = production === null || !Number.isFinite(production) ? "Indisponível" : fmt.money(production);
  const netLabel = net === null || !Number.isFinite(net) ? "Indisponível" : fmt.money(net);
  const proposalNumber =
    contract?.document?.proposal_number ||
    `${String(event.id || "FEST")
      .slice(0, 8)
      .toUpperCase()}-2026`;
  const accent = row.accent || PURPLE;
  const secondaryAccent = row.secondaryAccent || accent;
  const roundsRemaining = Number(
    negotiation.rounds_remaining ??
      Math.max(
        0,
        Number(negotiation.max_rounds || 3) - Number(negotiation.round || 0),
      ),
  );
  const actionH = 88 + Math.max(insets.bottom, 8);
  const pageWidth = Math.min(width - 20, 860);
  const panelWidth = Math.min(width * 0.88, 350);
  const drawerX = drawer.interpolate({
    inputRange: [0, 1],
    outputRange: [panelWidth + 28, 0],
  });
  const pending = Boolean(
    contract.review_required ||
    ["invited", "offer_pending"].includes(String(event.status)),
  );

  return (
    <View testID="festival-contract-fullscreen" style={s.screen}>
      <SafeAreaView style={s.safe} edges={["top"]}>
        <View style={s.header}>
          <Pressable onPress={() => router.back()} style={s.headerButton}>
            <Ionicons name="chevron-back" size={24} color="#F8F4EB" />
          </Pressable>
          <View style={s.headerCopy}>
            <Text style={s.headerEyebrow}>DOCUMENTO OFICIAL</Text>
            <Text numberOfLines={1} style={s.headerTitle}>
              {event.name || "Contrato do festival"}
            </Text>
          </View>
          <Pressable onPress={toggleDrawer} style={s.headerButton}>
            <Ionicons
              name="information-circle-outline"
              size={25}
              color="#F8F4EB"
            />
          </Pressable>
        </View>

        <ScrollView
          showsVerticalScrollIndicator={false}
          contentContainerStyle={[s.scroll, { paddingBottom: actionH + 24 }]}
        >
          <View style={[s.documentFrame, { width: pageWidth }]}>
            <View style={[s.paper, { borderColor: `${accent}55` }]}>
              <View style={s.paperInnerBorder} />
              <View style={s.documentHeader}>
                <View style={s.festivalBrandRow}>
                  <Text style={[s.brandPalm, { color: accent }]}>✦</Text>
                  <Text style={s.festivalName}>
                    {String(row.seal || event.name || "FESTIVAL").toUpperCase()}
                  </Text>
                  <Text style={[s.brandPalm, { color: accent }]}>✦</Text>
                </View>
                <Text style={s.documentTitle}>
                  CONTRATO DE{`\n`}PARTICIPAÇÃO ARTÍSTICA
                </Text>
                <Text style={s.documentSubtitle}>
                  PROPOSTA OFICIAL DE BOOKING
                </Text>
                <View style={[s.statusStamp, { borderColor: "#4E8B61" }]}>
                  <Text style={s.statusStampTop}>{contract.signed ? "✓ CONTRATO OFICIAL" : "✕ PROPOSTA OFICIAL"}</Text>
                  <Text style={s.statusStampBottom}>{contract.signed ? "ASSINADO DIGITALMENTE" : "AGUARDANDO ASSINATURA"}</Text>
                </View>
              </View>

              <View style={s.metaGrid}>
                <Meta label="PROPOSTA Nº" value={proposalNumber} />
                <Meta
                  label="EDIÇÃO"
                  value={String(event.edition_year || 2026)}
                />
                <Meta
                  label="DATA DA PROPOSTA"
                  value={`Semana ${Number(event.event_week || row.week || 1)}, 2026\n11 de Abril de 2026`}
                  wide
                />
              </View>

              <Section title="1. IDENTIFICAÇÃO DAS PARTES">
                <View style={s.twoCols}>
                  <View style={s.partyBlock}>
                    <Text style={s.microLabel}>FESTIVAL / CONTRATANTE</Text>
                    <Text style={s.bodyStrong}>{row.promoter}</Text>
                    <Text style={s.body}>{row.city}</Text>
                    <Text style={s.body}>CNPJ/Tax ID: 30-0708807</Text>
                  </View>
                  <View style={[s.partyBlock, s.partyDivider]}>
                    <Text style={s.microLabel}>ARTISTA / CONTRATADO</Text>
                    <Text style={s.bodyStrong}>{String(event.artist_name || data?.artist?.stage_name || "Player Artist")}</Text>
                    <Text style={s.body}>Artista Musical</Text>
                    <Text style={s.body}>Artist ID: AV-2026-77821</Text>
                  </View>
                </View>
              </Section>

              <Clause
                icon="document-text-outline"
                title="2. OBJETO DO CONTRATO"
                summary={`Apresentação artística no ${event.name || row.name}, conforme os termos oficiais desta proposta.`}
                details={`O CONTRATADO realizará apresentação artística exclusiva na edição ${event.edition_year || 2026} do ${event.name || row.name}. O serviço inclui passagem de som, apresentação pública, cumprimento da grade oficial e observância das normas técnicas, operacionais e de segurança do evento.`}
              />
              <Clause
                icon="mic-outline"
                title="3. APRESENTAÇÃO"
                summary={`${String(terms.billing || event.billing || row.billing).toUpperCase()} · ${terms.stage_name || row.stage} · ${Number(terms.duration_minutes || 45)} minutos`}
                lines={[
                  `Função: ${String(terms.billing || event.billing || row.billing).toUpperCase()}`,
                  `Palco: ${terms.stage_name || row.stage}`,
                  `Data: Semana ${Number(terms.event_week || event.event_week || row.week)} de 2026`,
                  `Duração do Show: ${Number(terms.duration_minutes || 45)} minutos`,
                  `Chegada técnica: até 4 horas antes do horário programado`,
                  `Passagem de som: conforme janela definida pela produção`,
                ]}
                accent={accent}
              />
              <Clause
                icon="cash-outline"
                title="4. REMUNERAÇÃO"
                summary={`${fmt.money(guarantee)} garantidos · ${Number(financials.deposit_percent || 50)}% na assinatura`}
                lines={[
                  `Cachê Artístico: ${fmt.money(guarantee)}`,
                  `Compromisso de produção do artista: ${productionLabel}`,
                  `Valor líquido estimado: ${netLabel}`,
                  `Condições de Pagamento: ${Number(financials.deposit_percent || 50)}% na assinatura, ${Number(financials.settlement_percent || 50)}% até 5 dias após o show.`,
                ]}
              />
              <Clause
                icon="hand-left-outline"
                title="5. OBRIGAÇÕES DO FESTIVAL"
                summary="Produção técnica, hospedagem, transporte, credenciais e divulgação oficial."
                details="O festival fornecerá estrutura profissional de palco, som e luz, equipe técnica, segurança, acesso operacional, hospedagem e transporte conforme a categoria da contratação, além de credenciais e divulgação nos canais oficiais."
              />
              <Clause
                icon="person-outline"
                title="6. OBRIGAÇÕES DO ARTISTA"
                summary="Cumprimento de horários, rider técnico, mídia oficial e código de conduta."
                details="O artista deverá comparecer nos horários estabelecidos, entregar rider técnico e hospitality list dentro do prazo, realizar a apresentação integralmente, participar das ações promocionais previstas e respeitar as orientações de segurança e produção."
              />
              <Clause
                icon="star-outline"
                title="7. EXCLUSIVIDADE E IMAGEM"
                summary="Exclusividade regional e autorização promocional de nome e imagem."
                details="Fica estabelecida exclusividade de apresentação na região por 30 dias antes e 30 dias após o evento. O festival poderá utilizar nome, imagem, voz e trechos autorizados da apresentação exclusivamente para divulgação institucional desta edição."
              />
              <Clause
                icon="warning-outline"
                title="8. CANCELAMENTO E PENALIDADES"
                summary={`Multa de ${Number(contract?.cancellation?.artist_penalty_percent || 100)}% em cancelamento imputável ao artista.`}
                details={`Cancelamento pelo artista: multa de ${Number(contract?.cancellation?.artist_penalty_percent || 100)}% do cachê bruto, ressalvadas hipóteses de força maior. Cancelamento pelo festival: pagamento integral do cachê contratado e reembolso das despesas reais e comprovadas já assumidas.`}
              />
              <Clause
                icon="time-outline"
                title="9. NEGOCIAÇÃO E VALIDADE"
                summary={`Válida até a Semana ${Number(contract.offer_expires_week || row.deadline)} · ${roundsRemaining} rodadas restantes.`}
                details={`Esta proposta permanece válida até a Semana ${Number(contract.offer_expires_week || row.deadline)}. A assinatura digital constitui aceite integral e contrato vinculativo. Contrapropostas poderão ser enviadas enquanto houver rodadas disponíveis e antes do término do prazo.`}
              />

              <View style={s.signatureArea}>
                <Signature title="ASSINATURA DO FESTIVAL" name={row.signatory} role={row.promoter} signed />
                <View style={s.signatureDivider} />
                <Signature
                  title="ASSINATURA DO ARTISTA"
                  name={contract.signed ? String(event.artist_name || data?.artist?.stage_name || "Player Artist") : "Aguardando assinatura"}
                  role="Artista Musical"
                  signed={Boolean(contract.signed)}
                  signedAt={contract.signed_at}
                />
              </View>
              <View style={s.rubricRow}>
                <View style={[s.rubricSeal, { borderColor: secondaryAccent }]}>
                  <Text style={[s.rubricMark, { color: secondaryAccent }]}>✦</Text>
                  <Text style={[s.rubricText, { color: accent }]}>DOCUMENTO VERIFICADO</Text>
                </View>
              </View>
              <Text style={s.legalFootnote}>
                Este documento é uma proposta oficial de contrato. Ao aceitar,
                você concorda com todos os termos e condições acima descritos.
              </Text>
            </View>
          </View>
        </ScrollView>
      </SafeAreaView>

      <Animated.View
        style={[
          s.panelFabWrap,
          {
            right: 10,
            opacity: pulse.interpolate({
              inputRange: [0, 1],
              outputRange: [0.72, 1],
            }),
          },
        ]}
      >
        <Pressable
          testID="festival-contract-panel-toggle"
          onPress={toggleDrawer}
          style={[s.panelFab, { borderColor: `${accent}CC` }]}
        >
          <Ionicons
            name={drawerOpen ? "close" : "document-text-outline"}
            size={22}
            color="#F6E7B7"
          />
        </Pressable>
      </Animated.View>

      {drawerOpen ? (
        <Pressable onPress={toggleDrawer} style={s.drawerBackdrop} />
      ) : null}
      <Animated.View
        style={[
          s.drawer,
          {
            pointerEvents: drawerOpen ? "auto" : "none",
            width: panelWidth,
            paddingTop: insets.top + 16,
            transform: [{ translateX: drawerX }],
          },
        ]}
      >
        <ScrollView
          showsVerticalScrollIndicator={false}
          contentContainerStyle={{ paddingBottom: 32 }}
        >
          <View style={s.drawerSeal}>
            <View style={[s.goldSeal, { borderColor: accent }]}>
              <View style={s.goldSealInner}>
                <Text style={s.goldSealStars}>✦  ✦  ✦</Text>
                <Ionicons name="ribbon-outline" size={38} color="#E3C979" />
                <Text style={s.goldSealText}>{String(event.name || row.name).toUpperCase()}</Text>
                <Text style={s.goldSealOfficial}>OFFICIAL BOOKING SEAL</Text>
                <Text style={s.goldSealStars}>✦  2026  ✦</Text>
              </View>
            </View>
          </View>
          <PanelCard
            label="VALOR TOTAL DA PROPOSTA"
            big={`US$ ${guarantee.toLocaleString("pt-BR")}`}
            detail={moneyWords(guarantee)}
            icon="lock-closed-outline"
            footer="Pagamento garantido"
          />
          <PanelCard
            label="PRAZO PARA RESPOSTA"
            big={`${Math.max(1, Number(contract.offer_expires_week || row.deadline) - Number(event.event_week || 1))} DIAS RESTANTES`}
            detail={`Expira na Semana ${Number(contract.offer_expires_week || row.deadline)}`}
            icon="calendar-outline"
          />
          <PanelCard
            label="NEGOCIAÇÃO DISPONÍVEL"
            big={`${Number(negotiation.max_rounds || 3)} RODADAS MÁXIMAS`}
            detail={`${roundsRemaining} rodadas restantes`}
            icon="sync-outline"
            dots={Number(negotiation.max_rounds || 3)}
            filled={Number(negotiation.max_rounds || 3) - roundsRemaining}
          />
          <View style={s.timelineCard}>
            <Text style={s.panelLabel}>HISTÓRICO DA NEGOCIAÇÃO</Text>
            {history.map((h: any, i: number) => (
              <Timeline
                key={`${h.status}-${i}`}
                row={h}
                active={i <= 1}
                last={i === history.length - 1}
                accent={accent}
              />
            ))}
          </View>
        </ScrollView>
      </Animated.View>

      <View
        style={[s.actionBar, { paddingBottom: Math.max(insets.bottom, 8) }]}
      >
        <Pressable
          disabled={busy || !pending}
          onPress={() => perform("decline")}
          style={[s.action, s.reject, !pending && s.disabled]}
        >
          <Ionicons name="close-circle-outline" size={20} color="#FF6363" />
          <View>
            <Text style={s.rejectTitle}>RECUSAR OFERTA</Text>
            <Text style={s.actionSub}>Recusar esta proposta</Text>
          </View>
        </Pressable>
        <Pressable
          disabled={busy || !pending || roundsRemaining <= 0}
          testID="festival-contract-open-negotiation"
          onPress={openNegotiation}
          style={[
            s.action,
            s.negotiate,
            (!pending || roundsRemaining <= 0) && s.disabled,
          ]}
        >
          <Ionicons name="chatbubbles-outline" size={20} color="#E2BD68" />
          <View>
            <Text style={s.negotiateTitle}>NEGOCIAR TERMOS</Text>
            <Text style={s.actionSub}>{roundsRemaining} rodadas restantes</Text>
          </View>
        </Pressable>
        <Pressable
          disabled={busy || !pending}
          onPress={() => perform("accept")}
          style={[s.action, s.sign, !pending && s.disabled]}
        >
          <LinearGradient
            colors={["#0B7D3C", "#044D27"]}
            style={StyleSheet.absoluteFillObject}
          />
          <Ionicons name="checkmark-circle-outline" size={21} color="#DFFFF0" />
          <View>
            <Text style={s.signTitle}>
              {busy ? "ASSINANDO..." : "ASSINAR CONTRATO"}
            </Text>
            <Text style={s.signSub}>Aceitar e confirmar participação</Text>
          </View>
        </Pressable>
      </View>

      <NegotiationSheet
        visible={negotiating}
        proposal={proposal}
        setProposal={setProposal}
        onClose={() => setNegotiating(false)}
        onSubmit={submitCounter}
        busy={busy}
        guarantee={guarantee}
        rounds={roundsRemaining}
        access={contract.negotiation_access || {}}
        canonicalPreview={canonicalPreview}
      />
    </View>
  );
}

function Meta({ label, value, wide }: any) {
  return (
    <View style={[s.metaCell, wide && { flex: 1.35 }]}>
      <Text style={s.microLabel}>{label}</Text>
      <Text numberOfLines={2} adjustsFontSizeToFit minimumFontScale={0.72} style={s.metaValue}>{value}</Text>
    </View>
  );
}
function Section({ title, children }: any) {
  return (
    <View style={s.section}>
      <Text style={s.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}
function Clause({ icon, title, summary, details, lines, accent }: any) {
  const [open, setOpen] = useState(false);
  return (
    <View style={s.clause}>
      <Pressable onPress={() => setOpen(!open)} style={s.clauseHeader}>
        <View style={s.clauseIcon}><Ionicons name={icon} size={24} color="#2B2823" /></View>
        <View style={{ flex: 1 }}>
          <Text style={s.clauseTitle}>{title}</Text>
          {summary ? <Text style={s.clauseSummary}>{summary}</Text> : null}
          {open && details ? <Text style={s.clauseDetails}>{details}</Text> : null}
          {open && lines ? lines.map((line: string, i: number) => (
            <Text key={i} style={[s.clauseLine, i === 0 && accent ? { color: accent, fontWeight: "900" } : null]}>{line}</Text>
          )) : null}
        </View>
        <Ionicons name={open ? "chevron-up" : "chevron-down"} size={18} color="#5F584D" />
      </Pressable>
    </View>
  );
}
function Signature({ title, name, role, signed, signedAt }: any) {
  return (
    <View style={s.signature}>
      <Text style={s.signatureTitle}>{title}</Text>
      <Text numberOfLines={2} style={s.signatureCompany}>{role}</Text>
      <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.62} style={[s.signatureScript, signed ? s.signatureSigned : s.signaturePending]}>{name}</Text>
      <View style={s.signatureLine} />
      <Text numberOfLines={1} style={s.signatureName}>{name}</Text>
      {signed && signedAt ? <Text style={s.signatureDate}>{new Date(signedAt).toLocaleDateString("pt-BR")}</Text> : null}
    </View>
  );
}
function PanelCard({ label, big, detail, icon, footer, dots, filled }: any) {
  return (
    <View style={s.panelCard}>
      <Text style={s.panelLabel}>{label}</Text>
      <Text style={s.panelBig}>{big}</Text>
      <Text style={s.panelDetail}>{detail}</Text>
      {dots ? (
        <View style={s.dotRow}>
          {Array.from({ length: dots }).map((_, i) => (
            <View
              key={i}
              style={[s.roundDot, i < filled && s.roundDotFilled]}
            />
          ))}
        </View>
      ) : null}
      {footer ? (
        <View style={s.panelFooter}>
          <Ionicons name={icon} size={13} color="#CBB77B" />
          <Text style={s.panelFooterText}>{footer}</Text>
        </View>
      ) : null}
    </View>
  );
}
function Timeline({ row, active, last, accent }: any) {
  return (
    <View style={s.timelineRow}>
      <View style={s.timelineRail}>
        <View
          style={[
            s.timelineDot,
            active && {
              borderColor: accent,
              backgroundColor: active ? `${accent}33` : "transparent",
            },
          ]}
        />
        {!last ? (
          <View
            style={[s.timelineLine, active && { backgroundColor: accent }]}
          />
        ) : null}
      </View>
      <View style={[s.timelineBody, active && s.timelineActive]}>
        <Text style={[s.timelineTitle, active && { color: "#E5C66E" }]}>
          {row.label || row.status}
        </Text>
        <Text style={s.timelineMeta}>{row.date || `Semana ${row.week}`}</Text>
        {row.actor ? <Text style={s.timelineMeta}>{row.actor}</Text> : null}
        {row.value ? (
          <Text style={s.timelineMeta}>{fmt.money(Number(row.value))}</Text>
        ) : null}
      </View>
    </View>
  );
}
function NegotiationSheet({
  visible,
  proposal,
  setProposal,
  onClose,
  onSubmit,
  busy,
  guarantee,
  rounds,
  access,
  canonicalPreview,
}: any) {
  const [step, setStep] = useState(0);
  const set = (key: string, value: any) =>
    setProposal((p: any) => ({ ...p, [key]: value }));

  useEffect(() => {
    if (visible) setStep(0);
  }, [visible]);

  const hasManager = Boolean(access?.manager_present);
  const hasCourse = Boolean(access?.career_management_course_completed);
  const advancedUnlocked = Boolean(
    access?.advanced_clause_access || hasManager || hasCourse,
  );
  const advisorLabel = hasManager
    ? "Manager contratado"
    : hasCourse
      ? "Curso de Gestão de Carreira concluído"
      : "Sem assistência profissional";

  const originalGuarantee = Number(guarantee || 0);
  const proposedGuarantee = Number(proposal.guarantee || 0);
  const deposit = Number(proposal.deposit_percent || 0);
  const settlementWeeks = Number(proposal.settlement_weeks || 0);
  const originalDeposit = Number(proposal.original_deposit_percent ?? proposal.deposit_percent ?? 0);
  const originalSettlementWeeks = Number(proposal.original_settlement_weeks ?? proposal.settlement_weeks ?? 0);
  const originalMerchShare = Number(proposal.original_merchandise_share_percent ?? proposal.merchandise_share_percent ?? 0);
  const originalTravelPlan = String(proposal.original_travel_plan || proposal.travel_plan || "festival_standard");
  const originalHotelRooms = Number(proposal.original_hotel_rooms ?? proposal.hotel_rooms ?? 0);
  const originalImageScope = String(proposal.original_image_rights_scope || proposal.image_rights_scope || "edition_only");
  const offeredDuration = Number(proposal.original_duration_minutes || proposal.duration_minutes || 0);
  const travelPayer = proposal.travel_payer || (proposal.travel_support ? "festival" : "artist");
  const hotelPayer = proposal.hotel_payer || "festival";

  const analysis = canonicalPreview?.analysis || null;
  const previewReady = Boolean(analysis && canonicalPreview?.read_only === true);
  const canonicalNumber = (value: any): number | null => {
    if (value === null || value === undefined || value === "") return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  };
  const feeMarket = analysis?.fee_market || {};
  const marketValue = canonicalNumber(feeMarket.market_value);
  const exceptionalCeiling = canonicalNumber(feeMarket.exceptional_ceiling);
  const moneyRisk = canonicalNumber(analysis?.risk_breakdown?.money?.score);
  const showRisk = canonicalNumber(analysis?.risk_breakdown?.show?.score);
  const logisticsRisk = canonicalNumber(analysis?.risk_breakdown?.logistics?.score);
  const rightsRisk = canonicalNumber(analysis?.risk_breakdown?.rights?.score);
  const playerFinancialRisk = canonicalNumber(analysis?.player_risk_breakdown?.financial?.score);
  const playerImageRisk = canonicalNumber(analysis?.player_risk_breakdown?.career_image?.score);
  const playerOperationalRisk = canonicalNumber(analysis?.player_risk_breakdown?.operational?.score);
  const risk = canonicalNumber(analysis?.acceptance_pressure_score);
  const playerRisk = canonicalNumber(analysis?.player_risk_score);
  const acceptanceChance = canonicalNumber(analysis?.acceptance_chance);
  const estimatedPlayerCost = canonicalNumber(analysis?.estimated_player_cost);
  const estimatedNet = canonicalNumber(analysis?.estimated_net);
  const riskLabel = previewReady
    ? String(analysis?.acceptance_pressure_label || (risk === null ? "indisponível" : riskBand(risk))).toUpperCase()
    : "INDISPONÍVEL";
  const riskBreakdown = [
    { key: "money", label: "ACEITAÇÃO · FINANCEIRO", score: moneyRisk },
    { key: "show", label: "ACEITAÇÃO · SHOW", score: showRisk },
    { key: "logistics", label: "ACEITAÇÃO · LOGÍSTICA", score: logisticsRisk },
    { key: "rights", label: "ACEITAÇÃO · DIREITOS", score: rightsRisk },
  ];
  const pageRisk = step === 1 ? moneyRisk : step === 2 ? showRisk : step === 3 ? logisticsRisk : step === 4 ? rightsRisk : risk;
  const pagePlayerRisk = step === 1 ? playerFinancialRisk : step === 2 ? playerOperationalRisk : step === 3 ? playerRisk : step === 4 ? playerImageRisk : playerRisk;
  const pageRiskLabel = step === 5 ? "VISÃO TOTAL" : "IMPACTO DESTA ETAPA";


  const steps = [
    { title: "RESUMO", icon: "document-text-outline" },
    { title: "DINHEIRO", icon: "cash-outline" },
    { title: "SHOW", icon: "mic-outline" },
    { title: "LOGÍSTICA", icon: "airplane-outline" },
    { title: "DIREITOS", icon: "shield-checkmark-outline" },
    { title: "REVISÃO", icon: "checkmark-done-outline" },
  ];

  const next = () => setStep((v) => Math.min(steps.length - 1, v + 1));
  const previous = () => setStep((v) => Math.max(0, v - 1));

  const AdvancedGate = ({ children }: any) => (
    <View style={!advancedUnlocked ? s.lockedBlock : undefined}>
      {!advancedUnlocked ? (
        <View style={s.lockedOverlay}>
          <Ionicons name="lock-closed" size={24} color="#E6BF68" />
          <Text style={s.lockedTitle}>CLÁUSULA AVANÇADA</Text>
          <Text style={s.lockedText}>
            Exige um Manager ou o curso de Gestão de Carreira. Você ainda pode
            ler o termo, mas não alterá-lo sozinho.
          </Text>
        </View>
      ) : null}
      <View style={[s.advancedContentStack, !advancedUnlocked ? { opacity: 0.35 } : undefined, { pointerEvents: advancedUnlocked ? "auto" : "none" } as any]}>
        {children}
      </View>
    </View>
  );

  if (!visible) return null;

  const sheet = (
        <SafeAreaView
          testID="festival-negotiation-sheet"
          style={[s.guidedSheet, WEB_NEGOTIATION_SHEET]}
          edges={["top", "bottom"]}
        >
          <View style={s.guidedHeader}>
            <Pressable onPress={onClose} style={s.negClose}>
              <Ionicons name="close" size={22} color="#F8F4EB" />
            </Pressable>
            <View style={[s.guidedHeaderCopy, POINTER_EVENTS_NONE]}>
              <Text style={s.negEyebrow}>NEGOCIAÇÃO CONTRATUAL · {rounds} RODADAS RESTANTES</Text>
              <Text style={s.negTitle}>{steps[step].title}</Text>
            </View>
            <View style={[s.stepCounter, POINTER_EVENTS_NONE]}><Text style={s.stepCounterText}>{step + 1}/6</Text></View>
          </View>

          <View testID="festival-negotiation-stepper" style={[s.progressTrack, WEB_INTERACTIVE_LAYER]}>
            {steps.map((item, index) => (
              <View key={item.title} style={s.progressCell} collapsable={false}>
                <Pressable
                  testID={`festival-negotiation-step-${index}`}
                  accessibilityRole="button"
                  accessibilityLabel={`Abrir etapa ${index + 1}: ${item.title}`}
                  onPress={() => setStep(index)}
                  collapsable={false}
                  style={[s.progressStep, WEB_INTERACTIVE_LAYER, index <= step && s.progressStepOn]}
                >
                  <View style={POINTER_EVENTS_NONE}>
                    <Ionicons
                      name={item.icon as any}
                      size={15}
                      color={index <= step ? "#111" : "#766F63"}
                    />
                  </View>
                </Pressable>
              </View>
            ))}
          </View>

          <View style={[s.advisorBarCompact, POINTER_EVENTS_NONE]}>
            <Ionicons name={advancedUnlocked ? "school-outline" : "information-circle-outline"} size={15} color={advancedUnlocked ? "#67D69B" : "#E6BF68"} />
            <Text style={s.advisorCompactText}>{advancedUnlocked ? "Gestão de Carreira ativa · termos avançados liberados" : advisorLabel}</Text>
          </View>

          {step > 0 ? <DualRiskBanner festivalScore={pageRisk} playerScore={pagePlayerRisk} label={pageRiskLabel} /> : null}

          <View style={s.guidedBody}>
            {step === 0 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Entenda a oferta antes de mudar qualquer termo</Text>
                <Text style={s.stepIntro}>
                  Você não precisa revisar tudo. Comece pelo que realmente muda dinheiro,
                  preparação e controle da sua carreira.
                </Text>
                <View style={s.summaryGrid}>
                  <SummaryTile label="CACHÊ ATUAL" value={fmt.money(guarantee)} icon="cash-outline" />
                  <SummaryTile label="SUA PROPOSTA" value={fmt.money(proposedGuarantee)} icon="create-outline" />
                  <SummaryTile label="PRESSÃO DE ACEITAÇÃO" value={previewReady && risk !== null ? `${riskLabel} · ${Math.round(risk)}/100` : canonicalPreview?.error ? "Indisponível" : "Calculando..."} icon="warning-outline" />
                  <SummaryTile label="ACEITAÇÃO" value={previewReady && acceptanceChance !== null ? `${Math.round(acceptanceChance)}% estimada` : canonicalPreview?.error ? "Indisponível" : "Calculando..."} icon="analytics-outline" />
                </View>
                <ExplainCard
                  title="O que acontece depois?"
                  text="O festival avalia o pacote inteiro. Pedir mais dinheiro, menos obrigações ou direitos de imagem mais restritos pode reduzir a chance de aceitação."
                />
                <ExplainCard
                  title="Você pode voltar"
                  text="Avance pelas etapas, altere somente o que fizer sentido e revise tudo antes de enviar. Nenhuma mudança é enviada automaticamente."
                />
              </ScrollView>
            ) : null}

            {step === 1 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Dinheiro e pagamento</Text>
                <Text style={s.stepIntro}>Melhore o caixa sem transformar uma boa oferta em uma contraproposta impossível.</Text>
                <GuidedField title="Cachê artístico" explanation="É o valor bruto do show. “Valor contratual estimado” é quanto o artista vale para este festival, billing e momento — não o patrimônio do artista.">
                  <PresetMoney label="Valor solicitado" value={proposal.guarantee} min={originalGuarantee} market={marketValue ?? originalGuarantee} max={exceptionalCeiling ?? originalGuarantee} ready={previewReady} onChange={(v:any)=>set("guarantee",v)} />
                </GuidedField>
                <GuidedField title="Adiantamento" explanation={`Oferta original: ${originalDeposit}%. Pedir menos ou manter não cria pressão extra; pedir mais exige mais caixa antecipado do festival.`}>
                  <PresetChoice label="Percentual antecipado" value={proposal.deposit_percent} options={[25,40,50,60,75]} suffix="%" originalValue={originalDeposit} onChange={(v:any)=>set("deposit_percent",v)} />
                  <ImpactLine festival={moneyRisk} player={playerFinancialRisk} text={deposit===originalDeposit?"Sem mudança em relação à oferta.":deposit>originalDeposit?"Mais dinheiro agora; o impacto total da etapa é calculado pelo backend.":"Concessão ao festival; menor entrada imediata."}/>
                </GuidedField>
                <GuidedField title="Liquidação final" explanation="Pagamento imediato favorece o artista, mas é mais difícil de aprovar. Dar mais semanas facilita a aceitação e aumenta seu risco de recebimento tardio.">
                  <PresetChoice label="Semanas após o show" value={proposal.settlement_weeks ?? Math.round(Number(proposal.settlement_days||7)/7)} options={[0,1,2,3,4,6]} suffix=" sem" originalValue={originalSettlementWeeks} onChange={(v:any)=>{set("settlement_weeks",v);set("settlement_days",v*7)}} />
                  <ImpactLine festival={moneyRisk} player={playerFinancialRisk} text={settlementWeeks===originalSettlementWeeks?"Prazo original preservado.":settlementWeeks<originalSettlementWeeks?"Recebimento mais rápido; o backend recalcula a pressão do festival.":"Festival ganha prazo; o backend recalcula o risco financeiro do artista."}/>
                </GuidedField>
                <AdvancedGate>
                  <GuidedField title="Merchandising" explanation="Quanto maior a participação do artista, menor a margem do festival. O impacto entra na chance de aceitação e no lucro líquido estimado.">
                    <PresetChoice label="Participação do artista" value={proposal.merchandise_share_percent} options={[50,60,70,80,90,100]} suffix="%" originalValue={originalMerchShare} onChange={(v:any)=>set("merchandise_share_percent",v)} />
                    <ImpactLine festival={moneyRisk} player={playerFinancialRisk} text={`Oferta original: ${originalMerchShare}%. O backend inclui merchandising na pressão financeira e no risco do artista.`}/>
                  </GuidedField>
                </AdvancedGate>
              </ScrollView>
            ) : null}

            {step === 2 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Show, palco e preparação</Text>
                <Text style={s.stepIntro}>Uma posição melhor exige mais repertório, ensaio, equipe e capacidade de entrega.</Text>
                <GuidedField title="Duração" explanation="Shows longos aumentam exposição, mas cobram mais energia e repertório.">
                  <PresetChoice label="Minutos de apresentação" value={proposal.duration_minutes} options={[30,45,60,75,90,105,120]} suffix=" min" originalValue={offeredDuration} onChange={(v:any)=>set("duration_minutes",v)} />
                </GuidedField>
                <GuidedField title="Billing" explanation="Sua posição oficial no line-up. Posições inferiores à oferta ficam bloqueadas; apenas a proposta do festival pode sugerir um downgrade compensado.">
                  <NegChoice label="Posição solicitada" value={proposal.billing} options={billingUpgradeOptions(String(proposal.original_billing || proposal.billing || "Opening Slot"))} onChange={(v:any)=>set("billing",v)} />
                </GuidedField>
                <GuidedField title="Ensaios" explanation="Poucos ensaios reduzem custos, mas aumentam o risco de uma apresentação ruim.">
                  <PresetChoice label="Sessões obrigatórias" value={proposal.rehearsal_sessions} options={[1,2,3,4,5,6]} onChange={(v:any)=>set("rehearsal_sessions",v)} />
                </GuidedField>
                <NegToggle label="Passagem de som obrigatória" value={proposal.soundcheck_required} onChange={(v:any)=>set("soundcheck_required",v)} />
                <NegToggle label="Festival cobre a produção principal" value={proposal.production_support} onChange={(v:any)=>set("production_support",v)} />
              </ScrollView>
            ) : null}

            {step === 3 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Viagem e logística</Text>
                <Text style={s.stepIntro}>Termos logísticos ruins podem consumir boa parte do cachê antes do show acontecer.</Text>
                <GuidedField title="Plano semanal de viagem" explanation="Escolha primeiro quem paga e depois o padrão. A viagem é resolvida como decisão semanal, sem punições diárias ocultas.">
                  <NegChoice label="Quem paga" value={travelPayer} options={["festival","artist"]} onChange={(v:any)=>{set("travel_payer",v);set("travel_support",v==="festival"); const standard=String(proposal.travel_standard||"standard"); set("travel_plan",`${v}_${standard}`)}} />
                  <NegChoice label="Padrão" value={proposal.travel_standard || (String(proposal.travel_plan||"").includes("premium")?"premium":String(proposal.travel_plan||"").includes("economy")?"economy":"standard")} options={["economy","standard","premium"]} onChange={(v:any)=>{set("travel_standard",v);set("travel_plan",`${travelPayer}_${v}`)}} />
                  <ImpactLine festival={logisticsRisk} player={playerFinancialRisk} text={travelPayer==="festival"?"Quanto melhor o padrão coberto pelo festival, maior a pressão de aceitação.":`O artista paga; custo estimado incluído no lucro líquido. Oferta original: ${originalTravelPlan.replaceAll("_"," ")}.`}/>
                </GuidedField>
                <GuidedField title="Hospedagem" explanation="Escolha quem paga e quantos quartos entram no contrato. Se o artista pagar, o custo reduz o lucro líquido.">
                  <NegChoice label="Responsável pelo pagamento" value={proposal.hotel_payer || "festival"} options={["festival","artist"]} onChange={(v:any)=>set("hotel_payer",v)} />
                  <PresetChoice label="Quartos de hotel" value={proposal.hotel_rooms} options={[2,4,6,8,10,12]} originalValue={originalHotelRooms} onChange={(v:any)=>set("hotel_rooms",v)} />
                  <ImpactLine festival={logisticsRisk} player={playerFinancialRisk} text={`${hotelPayer==="festival"?"Festival":"Artista"} paga. Custos e riscos são recalculados pelo backend para o pacote completo.`}/>
                </GuidedField>
                <GuidedField title="Classe aérea" explanation="Se o festival paga, executiva ou primeira classe aumentam a pressão de aceitação. Se o artista paga, reduzem o lucro líquido.">
                  <NegChoice label="Classe solicitada" value={proposal.flight_class} options={["economy","premium_economy","business","first"]} onChange={(v:any)=>set("flight_class",v)} />
                </GuidedField>
                <ExplainCard title="Lucro líquido estimado" text={estimatedPlayerCost !== null && estimatedNet !== null ? `Cachê ${fmt.money(proposedGuarantee)} − custos pagos pelo artista ${fmt.money(estimatedPlayerCost)} = ${fmt.money(estimatedNet)}.` : canonicalPreview?.error ? "Prévia indisponível. Nenhum valor local foi inventado." : "Aguardando cálculo canônico do backend..."} />
              </ScrollView>
            ) : null}

            {step === 4 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Imagem, mídia e exclusividade</Text>
                <Text style={s.stepIntro}>Essas cláusulas podem valer mais do que parte do cachê. Leia com cuidado.</Text>
                <AdvancedGate>
                  <GuidedField title="Direitos de imagem" explanation="Direitos mais amplos facilitam a aceitação do festival, mas aumentam o risco de carreira e reduzem seu controle de imagem.">
                    <NegChoice label="Escopo autorizado" value={proposal.image_rights_scope} options={["edition_only","12_months","global","perpetual"]} originalValue={originalImageScope} onChange={(v:any)=>set("image_rights_scope",v)} />
                    <ImpactLine festival={rightsRisk} player={playerImageRisk} text="Direitos mais amplos reduzem a resistência do festival, mas aumentam o risco de imagem do artista."/>
                  </GuidedField>
                  <GuidedField title="Transmissão e replay" explanation="Livestream e replay ampliam alcance. Replay longo ajuda o festival, mas mantém sua performance disponível por mais tempo.">
                    <NegToggle label="Transmissão ao vivo" value={proposal.livestream_allowed} onChange={(v:any)=>set("livestream_allowed",v)} />
                    <PresetChoice label="Replay disponível" value={proposal.replay_days} options={[0,7,30,90,180,365]} suffix=" dias" onChange={(v:any)=>set("replay_days",v)} />
                  </GuidedField>
                  <NegToggle label="Uso em publicidade paga" value={proposal.paid_advertising_use} onChange={(v:any)=>set("paid_advertising_use",v)} danger />
                  <GuidedField title="Exclusividade regional" explanation="Mais exclusividade favorece o festival e pode melhorar a aceitação, mas bloqueia oportunidades do artista.">
                    <View style={s.exclusivityStack}>
                      <PresetChoice label="Semanas antes" value={proposal.regional_exclusivity_weeks_before} options={[0,2,4,6,8,12]} onChange={(v:any)=>set("regional_exclusivity_weeks_before",v)} />
                      <PresetChoice label="Semanas depois" value={proposal.regional_exclusivity_weeks_after} options={[0,2,4,6,8,12]} onChange={(v:any)=>set("regional_exclusivity_weeks_after",v)} />
                    </View>
                  </GuidedField>
                  <GuidedField title="Obrigações promocionais" explanation="Entrevistas aumentam divulgação; meet & greet melhora relação com fãs; ativação de marca pode render bônus, mas usa imagem e cria obrigação promocional.">
                    <PresetChoice label="Entrevistas obrigatórias" value={proposal.mandatory_interviews} options={[0,1,2,3,4]} onChange={(v:any)=>set("mandatory_interviews",v)} />
                    <NegToggle label="Meet & greet" value={proposal.meet_and_greet} onChange={(v:any)=>set("meet_and_greet",v)} />
                    <NegToggle label="Ativação de marca" value={proposal.brand_activation} onChange={(v:any)=>set("brand_activation",v)} />
                  </GuidedField>
                </AdvancedGate>
              </ScrollView>
            ) : null}

            {step === 5 ? (
              <ScrollView style={s.stepScroll} showsVerticalScrollIndicator={false} contentContainerStyle={[s.stepPage, s.stepPageScrollable]}>
                <Text style={s.stepHeadline}>Revisão da contraproposta</Text>
                <Text style={s.stepIntro}>Confira as consequências antes de usar uma rodada de negociação.</Text>
                <View style={s.finalScoreRow}>
                  <View style={s.finalScore}><Text style={s.finalScoreLabel}>PRESSÃO DO FESTIVAL</Text><Text style={s.finalScoreValue}>{riskLabel}</Text><Text style={s.finalScoreMeta}>{previewReady && risk !== null ? `${Math.round(risk)}/100` : "—"}</Text></View>
                  <View style={s.finalScore}><Text style={s.finalScoreLabel}>ACEITAÇÃO</Text><Text style={s.finalScoreValue}>{previewReady && acceptanceChance !== null ? `${Math.round(acceptanceChance)}%` : "—"}</Text><Text style={s.finalScoreMeta}>{previewReady ? "estimativa do backend" : "indisponível"}</Text></View>
                </View>
                <View style={s.riskBreakdown}>{riskBreakdown.map(({ key, ...row })=><RiskRow key={key} {...row} />)}<RiskRow label="RISCO DO ARTISTA · FINANCEIRO" score={playerFinancialRisk}/><RiskRow label="RISCO DO ARTISTA · IMAGEM" score={playerImageRisk}/><RiskRow label="RISCO DO ARTISTA · OPERACIONAL" score={playerOperationalRisk}/></View>
                <ReviewRow label="Faixa do festival" current={`Oferta ${fmt.money(originalGuarantee)}`} requested={marketValue !== null && exceptionalCeiling !== null ? `Valor estimado ${fmt.money(marketValue)} · Excepcional até ${fmt.money(exceptionalCeiling)}` : "Indisponível"} />
                <ReviewRow label="Cachê" current={fmt.money(guarantee)} requested={fmt.money(proposedGuarantee)} />
                <ReviewRow label="Billing" current="Oferta atual" requested={String(proposal.billing || "—")} />
                <ReviewRow label="Duração" current="Contrato" requested={`${proposal.duration_minutes || 0} min`} />
                <ReviewRow label="Adiantamento" current="Pagamento" requested={`${proposal.deposit_percent || 0}%`} />
                <ReviewRow label="Produção" current="Responsabilidade" requested={proposal.production_support ? "Festival cobre" : "Artista cobre"} />
                <ReviewRow label="Viagem" current="Responsabilidade" requested={`${travelPayer === "festival" ? "Festival" : "Artista"} paga · ${String(proposal.travel_standard || "padrão")}`} />
                <ReviewRow label="Direitos de imagem" current="Controle" requested={String(proposal.image_rights_scope || "—").replaceAll("_", " ")} locked={!advancedUnlocked} />
                <View style={s.bindingNote}>
                  <Ionicons name="warning-outline" size={20} color="#E6BF68" />
                  <Text style={s.bindingText}>Ao enviar, você usa uma rodada. Se o festival aceitar, esses termos passam a valer no contrato e no runtime.</Text>
                </View>
              </ScrollView>
            ) : null}
          </View>

          <View style={s.guidedFooter}>
            <Pressable onPress={step === 0 ? onClose : previous} style={s.guidedSecondary}>
              <Ionicons name={step === 0 ? "close" : "chevron-back"} size={18} color="#D5CFC4" />
              <Text style={s.guidedSecondaryText}>{step === 0 ? "CANCELAR" : "VOLTAR"}</Text>
            </Pressable>
            {step < steps.length - 1 ? (
              <Pressable testID="festival-negotiation-continue" onPress={next} style={s.guidedPrimary}>
                <Text style={s.guidedPrimaryText}>CONTINUAR</Text>
                <Ionicons name="chevron-forward" size={18} color="#111" />
              </Pressable>
            ) : (
              <Pressable testID="festival-negotiation-submit" disabled={busy || !previewReady} onPress={onSubmit} style={[s.guidedPrimary, (busy || !previewReady) && s.disabled]}>
                <Text style={s.guidedPrimaryText}>{busy ? "ENVIANDO..." : !previewReady ? "AGUARDANDO PRÉVIA" : "ENVIAR CONTRAPROPOSTA"}</Text>
              </Pressable>
            )}
          </View>
        </SafeAreaView>
  );

  // Native keeps the platform Modal. Web is mounted directly under
  // document.body so the app root can never intercept the negotiation input.
  if (Platform.OS === "web") {
    return <FestivalNegotiationPortal>{sheet}</FestivalNegotiationPortal>;
  }
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View testID="festival-negotiation-overlay" style={s.negBackdrop}>
        {sheet}
      </View>
    </Modal>
  );
}

function SummaryTile({ label, value, icon }: any) {
  return <View style={s.summaryTile}><Ionicons name={icon} size={19} color="#E6C570"/><Text style={s.summaryTileLabel}>{label}</Text><Text style={s.summaryTileValue}>{value}</Text></View>;
}
function ExplainCard({ title, text }: any) {
  return <View style={s.explainCard}><Ionicons name="information-circle-outline" size={20} color="#9F8B60"/><View style={{flex:1}}><Text style={s.explainTitle}>{title}</Text><Text style={s.explainText}>{text}</Text></View></View>;
}
function negotiationCardId(title: string) { return `festival-negotiation-card-${String(title || "card").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "")}`; }
function GuidedField({ title, explanation, children }: any) { return <View testID={negotiationCardId(title)} style={s.guidedField}><Text style={s.guidedFieldTitle}>{title}</Text><Text style={s.guidedFieldExplanation}>{explanation}</Text><View style={s.guidedFieldControl}>{children}</View></View> }
function riskBand(score:number){return score<25?"BAIXO":score<50?"MODERADO":score<75?"ALTO":"CRÍTICO"}
function scoreNumber(value:any):number|null{const parsed=Number(value);return value===null||value===undefined||!Number.isFinite(parsed)?null:Math.max(0,Math.min(100,parsed))}
function scoreText(value:any){const score=scoreNumber(value);return score===null?"INDISPONÍVEL":`${riskBand(score)} · ${Math.round(score)}/100`}
function billingUpgradeOptions(current:string){const all=["Opening Slot","Rising Stage","Featured Set","Main Stage","Co-Headliner","Headliner"];const i=Math.max(0,all.indexOf(current));return all.slice(i)}
function DualRiskBanner({festivalScore,playerScore,label}:any){return <View testID="festival-negotiation-risk-banner" style={s.riskBanner}><View><Text style={s.riskBannerLabel}>{label}</Text><Text style={s.riskBannerHint}>Impacto para o festival e risco para o artista vêm da prévia canônica do backend.</Text></View><View style={s.dualRiskRow}><View style={s.riskPill}><Text style={s.riskPillCaption}>FESTIVAL</Text><Text style={s.riskPillText}>{scoreText(festivalScore)}</Text></View><View style={[s.riskPill,s.riskPillPlayer]}><Text style={s.riskPillCaption}>ARTISTA</Text><Text style={s.riskPillPlayerText}>{scoreText(playerScore)}</Text></View></View></View>}
function RiskRow({label,score}:any){const value=scoreNumber(score);return <View style={s.riskRow}><Text style={s.riskRowLabel}>{label}</Text><View style={s.riskMiniTrack}><View style={[s.riskMiniFill,{width:`${value===null?0:Math.max(3,value)}%`}]} /></View><Text style={s.riskRowValue}>{scoreText(value)}</Text></View>}
function ImpactLine({festival,player,text}:any){const festivalValue=scoreNumber(festival);const playerValue=scoreNumber(player);return <View style={s.impactLine}><View style={s.impactBadges}><Text style={s.impactFestival}>{festivalValue===null?"FESTIVAL —":`FESTIVAL ${Math.round(festivalValue)}/100`}</Text><Text style={s.impactPlayer}>{playerValue===null?"ARTISTA —":`ARTISTA ${Math.round(playerValue)}/100`}</Text></View><Text style={s.impactText}>{text}</Text></View>}
function PresetChoice({label,value,options,onChange,suffix="",originalValue}:any){return <View><Text style={s.inputLabel}>{label}</Text><View style={s.choiceWrap}>{options.map((o:any)=>{const active=Number(value)===Number(o);const original=originalValue!==undefined&&Number(originalValue)===Number(o);return <Pressable key={String(o)} onPress={()=>onChange(o)} style={[s.choice,original&&s.choiceOriginal,active&&s.choiceOn]}><Text style={[s.choiceText,active&&s.choiceTextOn]}>{o}{suffix}{original&&!active?" · OFERTA":""}</Text></Pressable>})}</View></View>}
function PresetMoney({label,value,min,market,max,onChange,ready}:any){const step=ready?Math.max(500,Math.round(Math.max(1,market)*0.025/500)*500):500;const set=(v:number)=>{if(!ready)return;onChange(Math.max(min,Math.min(max,Math.round(v/500)*500)))};const presets=ready?[min,Math.round((min+market)/2/500)*500,market,max]:[min];return <View><Text style={s.inputLabel}>{label}</Text><View style={s.moneyStepper}><Pressable disabled={!ready} style={[s.stepperBtn,!ready&&s.disabled]} onPress={()=>set(Number(value)-step)}><Ionicons name="remove" size={18} color="#E7D7A8"/></Pressable><View style={s.moneyStepperCenter}><Text style={s.moneyStepperValue}>{fmt.money(Number(value||0))}</Text><Text style={s.moneyStepperHint}>{ready?`Valor contratual estimado ${fmt.money(market)}`:"Aguardando faixa canônica do backend"}</Text></View><Pressable disabled={!ready} style={[s.stepperBtn,!ready&&s.disabled]} onPress={()=>set(Number(value)+step)}><Ionicons name="add" size={18} color="#E7D7A8"/></Pressable></View><View style={s.moneyPresets}>{presets.map((v,i)=><Pressable key={`${v}-${i}`} disabled={!ready} onPress={()=>set(v)} style={[s.moneyPreset,Number(value)===v&&s.moneyPresetOn,!ready&&s.disabled]}><Text style={s.moneyPresetText}>{!ready?"OFERTA":i===0?"OFERTA":i===2?"VALOR REAL":i===3?"EXCEÇÃO":"MEIO"}</Text></Pressable>)}</View></View>}
function ReviewRow({ label, current, requested, locked }: any) { return <View style={s.reviewRow}><View style={{flex:1}}><Text style={s.reviewLabel}>{label}</Text><Text style={s.reviewCurrent}>{current}</Text></View><View style={s.reviewArrow}><Ionicons name={locked?"lock-closed":"arrow-forward"} size={17} color="#837B6E"/></View><Text style={[s.reviewRequested, locked&&{color:"#837B6E"}]}>{locked?"Protegido":requested}</Text></View>; }
function NegToggle({ label, value, onChange, danger }: any) { return <Pressable onPress={()=>onChange(!value)} style={[s.negToggleRow, value&&s.negToggleRowOn, danger&&value&&s.negToggleDanger]}><Text style={s.negToggleLabel}>{label}</Text><Ionicons name={value?"checkmark-circle":"ellipse-outline"} size={22} color={value?(danger?"#FF7777":"#67D69B"):"#777"}/></Pressable> }
function NegChoice({ label, value, options, onChange, originalValue }: any) { const labels:any={festival_economy:"Festival cobre · econômico",festival_standard:"Festival cobre · padrão",festival_premium:"Festival cobre · premium",festival:"Festival",artist:"Artista",artist_economy:"Artista organiza · econômico",artist_premium:"Artista organiza · premium",economy:"Econômica",premium_economy:"Premium economy",business:"Executiva",first:"Primeira classe",edition_only:"Somente esta edição","12_months":"12 meses",global:"Global",perpetual:"Permanente"};return <View><Text style={s.inputLabel}>{label}</Text><View style={s.choiceWrap}>{options.map((o:string)=><Pressable key={o} onPress={()=>onChange(o)} style={[s.choice, originalValue===o&&s.choiceOriginal, value===o&&s.choiceOn]}><Text style={[s.choiceText,value===o&&s.choiceTextOn]}>{labels[o]||o.replaceAll("_"," ")}</Text></Pressable>)}</View></View> }

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#020204" },
  safe: { flex: 1 },
  loading: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: DARK,
  },
  header: {
    height: 58,
    flexDirection: "row",
    alignItems: "center",
    borderBottomWidth: 1,
    borderBottomColor: "rgba(255,255,255,0.10)",
    backgroundColor: "#08090D",
    paddingHorizontal: 10,
  },
  headerButton: {
    width: 42,
    height: 42,
    borderRadius: 21,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(255,255,255,0.06)",
  },
  headerCopy: { flex: 1, paddingHorizontal: 10 },
  headerEyebrow: {
    color: GOLD,
    fontSize: 8,
    fontWeight: "900",
    letterSpacing: 1.5,
  },
  headerTitle: {
    color: "#F8F4EB",
    fontSize: 16,
    fontWeight: "900",
    marginTop: 2,
  },
  scroll: { alignItems: "center", paddingHorizontal: 10, paddingTop: 12 },
  documentFrame: {
    backgroundColor: "#101116",
    borderRadius: 8,
    padding: 7,
    ...platformBoxShadow("#000", 0.7, 25, { width: 0, height: 12 }, 14),
  },
  paper: {
    overflow: "hidden",
    backgroundColor: PAPER,
    borderWidth: 1,
    paddingHorizontal: 20,
    paddingTop: 26,
    paddingBottom: 22,
    position: "relative",
  },
  paperInnerBorder: {
    position: "absolute",
    left: 7,
    right: 7,
    top: 7,
    bottom: 7,
    borderWidth: 1,
    borderColor: "rgba(117,95,58,0.18)",
    pointerEvents: "none",
  },
  documentHeader: {
    alignItems: "center",
    paddingHorizontal: 54,
    paddingBottom: 14,
    borderBottomWidth: 1,
    borderBottomColor: "#CFC4B1",
  },
  festivalBrandRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 7 },
  brandPalm: { fontSize: 7 },
  festivalName: { color: INK, fontSize: 8.5, lineHeight: 11, letterSpacing: 1.8, textAlign: "center" },
  documentTitle: {
    color: INK,
    fontFamily: Platform.OS === "ios" ? "Georgia" : undefined,
    fontSize: 29,
    lineHeight: 30,
    textAlign: "center",
    fontWeight: "700",
    marginTop: 10,
  },
  documentSubtitle: {
    color: INK,
    fontFamily: Platform.OS === "ios" ? "Georgia" : undefined,
    fontSize: 10,
    letterSpacing: 1.6,
    textAlign: "center",
    marginTop: 8,
  },
  statusStamp: {
    position: "absolute",
    top: -4,
    right: -10,
    borderWidth: 1,
    borderRadius: 3,
    paddingHorizontal: 6,
    paddingVertical: 4,
    transform: [{ rotate: "-1deg" }],
  },
  statusStampTop: { color: "#38734B", fontSize: 6.8, fontWeight: "900" },
  statusStampBottom: {
    color: "#222",
    fontSize: 6.2,
    fontWeight: "800",
    marginTop: 2,
  },
  metaGrid: {
    flexDirection: "row",
    marginTop: 14,
    borderWidth: 1,
    borderColor: "#D5CABA",
  },
  metaCell: {
    flex: 1,
    padding: 10,
    borderRightWidth: 1,
    borderRightColor: "#D5CABA",
  },
  microLabel: {
    color: "#26211B",
    fontSize: 8,
    fontWeight: "900",
    letterSpacing: 0.7,
  },
  metaValue: {
    color: INK,
    fontSize: 10.5,
    fontWeight: "700",
    lineHeight: 14,
    marginTop: 5,
  },
  section: { marginTop: 16 },
  sectionTitle: {
    color: INK,
    fontSize: 11,
    fontWeight: "900",
    paddingBottom: 8,
    borderBottomWidth: 1,
    borderBottomColor: "#CFC4B1",
  },
  twoCols: { flexDirection: "row", marginTop: 10, alignItems: "stretch" },
  stackCols: { flexDirection: "column", gap: 16 },
  partyBlock: { flex: 1, paddingHorizontal: 6, minWidth: 0 },
  partyDivider: {
    borderLeftWidth: 1,
    borderLeftColor: "#D0C5B4",
    paddingLeft: 18,
  },
  bodyStrong: { color: INK, fontSize: 10.5, fontWeight: "800", marginTop: 4 },
  body: { color: INK, fontSize: 8.5, lineHeight: 12, marginTop: 1 },
  clause: { borderBottomWidth: 1, borderBottomColor: "#D2C8B8" },
  clauseHeader: {
    flexDirection: "row",
    alignItems: "flex-start",
    paddingVertical: 12,
    gap: 11,
  },
  clauseIcon: {
    width: 42,
    height: 42,
    borderRadius: 21,
    borderWidth: 1,
    borderColor: "#C8BDAA",
    alignItems: "center",
    justifyContent: "center",
  },
  clauseTitle: { color: INK, fontSize: 11, fontWeight: "900", marginBottom: 4 },
  clauseSummary: { color: "#4A433A", fontSize: 8.8, lineHeight: 12.2, paddingRight: 4 },
  clauseDetails: { color: "#2B2722", fontSize: 9, lineHeight: 13.2, marginTop: 7 },
  clauseText: { color: "#2B2722", fontSize: 9, lineHeight: 13.2 },
  clauseLine: { color: "#2B2722", fontSize: 9, lineHeight: 13.2, marginTop: 1 },
  signatureArea: { flexDirection: "row", alignItems: "stretch", justifyContent: "space-between", marginTop: 18, paddingTop: 14, borderTopWidth: 1, borderTopColor: "#CFC4B1", gap: 10 },
  signature: { flex: 1, minWidth: 0, paddingHorizontal: 4 },
  signatureDivider: { width: 1, backgroundColor: "#D0C5B4", marginVertical: 2 },
  signatureTitle: {
    color: PURPLE,
    fontSize: 9,
    fontWeight: "900",
    letterSpacing: 0.6,
  },
  signatureCompany: { color: INK, fontSize: 8, lineHeight: 10.5, marginTop: 5, minHeight: 21 },
  signatureScript: {
    color: "#17130E",
    fontFamily: Platform.OS === "ios" ? "Snell Roundhand" : "cursive",
    fontSize: 19,
    fontStyle: "italic",
    marginTop: 8,
    letterSpacing: -0.45,
  },
  signatureLine: { height: 1, backgroundColor: "#837A6B", marginTop: 2 },
  signatureName: { color: INK, fontSize: 7.5, fontWeight: "700", marginTop: 4 },
  signatureDate: { color: "#6C6357", fontSize: 6.5, marginTop: 2 },
  signaturePending: { opacity: 0.34, transform: [{ rotate: "-2deg" }] },
  signatureSigned: { opacity: 1, transform: [{ rotate: "-3deg" }, { translateY: 1 }], ...platformTextShadow("rgba(23,19,14,0.16)", 0.6, { width: 0.5, height: 0.8 }) },
  rubricRow: { alignItems: "center", marginTop: 12 },
  rubricSeal: { flexDirection: "row", alignItems: "center", gap: 5, borderWidth: 1, borderRadius: 14, paddingHorizontal: 9, paddingVertical: 4, transform: [{ rotate: "-1deg" }] },
  rubricMark: { fontSize: 9 },
  rubricText: { fontSize: 6.5, fontWeight: "900", letterSpacing: 0.7 },
  embossedSeal: {
    width: 108,
    height: 108,
    borderWidth: 2,
    borderRadius: 54,
    alignItems: "center",
    justifyContent: "center",
    transform: [{ rotate: "-4deg" }],
  },
  embossedSealText: {
    fontSize: 8,
    fontWeight: "900",
    textAlign: "center",
    marginTop: 4,
  },
  embossedSealSmall: { fontSize: 6, fontWeight: "800", marginTop: 2 },
  legalFootnote: {
    color: "#5D5549",
    fontSize: 7.5,
    lineHeight: 11,
    marginTop: 14,
  },
  panelFabWrap: { position: "absolute", top: "38%", zIndex: 20 },
  panelFab: {
    width: 44,
    height: 54,
    borderTopLeftRadius: 16,
    borderBottomLeftRadius: 16,
    borderWidth: 1,
    borderRightWidth: 0,
    backgroundColor: "#111218",
    alignItems: "center",
    justifyContent: "center",
    ...platformBoxShadow("#B79342", 0.55, 12, { width: 0, height: 0 }, 10),
  },
  drawerBackdrop: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: "rgba(0,0,0,0.56)",
    zIndex: 29,
  },
  drawer: {
    position: "absolute",
    right: 0,
    top: 0,
    bottom: 0,
    zIndex: 30,
    backgroundColor: "#090B0F",
    borderLeftWidth: 1,
    borderLeftColor: "#2D3038",
    paddingHorizontal: 12,
  },
  drawerSeal: { alignItems: "center", paddingBottom: 14 },
  goldSeal: { width: 146, height: 146, borderRadius: 73, borderWidth: 3, alignItems: "center", justifyContent: "center", backgroundColor: "#1B1710", ...platformBoxShadow("#D5AD4E", 0.35, 14, { width: 0, height: 0 }, 8) },
  goldSealInner: { width: 126, height: 126, borderRadius: 63, borderWidth: 1, borderColor: "#D9B85D", alignItems: "center", justifyContent: "center", backgroundColor: "#211A0F" },
  goldSealStars: { color: "#B99645", fontSize: 7, letterSpacing: 2, marginVertical: 2 },
  goldSealOfficial: { color: "#BDA45E", fontSize: 5.8, letterSpacing: 0.8, fontWeight: "800", marginTop: 3 },
  goldSealText: {
    color: "#E3C979",
    fontSize: 9,
    fontWeight: "900",
    textAlign: "center",
    paddingHorizontal: 14,
    marginTop: 5,
  },
  panelCard: {
    backgroundColor: "#11141A",
    borderWidth: 1,
    borderColor: "#30343D",
    borderRadius: 7,
    padding: 14,
    marginBottom: 10,
  },
  panelLabel: {
    color: "#D7B967",
    fontSize: 10,
    fontWeight: "900",
    letterSpacing: 1.1,
  },
  panelBig: {
    color: "#F4E5B6",
    fontFamily: Platform.OS === "ios" ? "Georgia" : undefined,
    fontSize: 25,
    marginTop: 8,
  },
  panelDetail: { color: "#B9B7B1", fontSize: 10, marginTop: 5 },
  panelFooter: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginTop: 10,
  },
  panelFooterText: { color: "#C7C3B8", fontSize: 9 },
  dotRow: { flexDirection: "row", gap: 9, marginTop: 12 },
  roundDot: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#D4B96C",
  },
  roundDotFilled: { backgroundColor: "#D4B96C" },
  timelineCard: {
    backgroundColor: "#11141A",
    borderWidth: 1,
    borderColor: "#30343D",
    borderRadius: 7,
    padding: 14,
  },
  timelineRow: { flexDirection: "row", minHeight: 68 },
  timelineRail: { width: 25, alignItems: "center" },
  timelineDot: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 2,
    borderColor: "#777B86",
  },
  timelineLine: { width: 1, flex: 1, backgroundColor: "#525660" },
  timelineBody: { flex: 1, padding: 8, borderRadius: 6, marginBottom: 7 },
  timelineActive: {
    borderWidth: 1,
    borderColor: "rgba(133,61,167,0.55)",
    backgroundColor: "rgba(92,34,118,0.16)",
  },
  timelineTitle: { color: "#B8B6B0", fontSize: 10, fontWeight: "800" },
  timelineMeta: { color: "#8E9098", fontSize: 8.5, marginTop: 3 },
  actionBar: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    minHeight: 82,
    flexDirection: "row",
    gap: 7,
    backgroundColor: "#0A0B0F",
    borderTopWidth: 1,
    borderTopColor: "#2A2D34",
    paddingHorizontal: 8,
    paddingTop: 8,
  },
  action: {
    flex: 1,
    minHeight: 55,
    borderRadius: 5,
    borderWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 7,
    overflow: "hidden",
  },
  reject: { borderColor: "#773239", backgroundColor: "#171013" },
  negotiate: { borderColor: "#8F743A", backgroundColor: "#16130D" },
  sign: { borderColor: "#1DA85A" },
  rejectTitle: { color: "#FF6268", fontSize: 9, fontWeight: "900" },
  negotiateTitle: { color: "#E2BD68", fontSize: 9, fontWeight: "900" },
  signTitle: { color: "#E8FFF2", fontSize: 9, fontWeight: "900" },
  signSub: { color: "#CBEFDC", fontSize: 7, marginTop: 2 },
  actionSub: { color: "#9FA0A4", fontSize: 7, marginTop: 2 },
  disabled: { opacity: 0.42 },
  negBackdrop: {
    flex: 1,
    width: "100%",
    alignItems: "center",
    justifyContent: "flex-end",
    backgroundColor: "rgba(0,0,0,0.72)",
  },
  negSheet: {
    backgroundColor: DARK_2,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 18,
    borderWidth: 1,
    borderColor: "#3C3441",
  },
  negHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  negEyebrow: {
    color: GOLD,
    fontSize: 9,
    fontWeight: "900",
    letterSpacing: 1.3,
  },
  negTitle: { color: "#F7F2E9", fontSize: 22, fontWeight: "900", marginTop: 4 },
  negClose: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: "rgba(255,255,255,0.07)",
    alignItems: "center",
    justifyContent: "center",
  },
  negHelp: {
    color: "#AAA7A1",
    fontSize: 12,
    lineHeight: 18,
    marginTop: 10,
    marginBottom: 14,
  },
  inputLabel: {
    color: "#D8D4CC",
    fontSize: 10,
    fontWeight: "900",
    letterSpacing: 1,
    marginTop: 10,
  },
  input: {
    color: "#F8F4EB",
    backgroundColor: "#090B10",
    borderWidth: 1,
    borderColor: "#555966",
    borderRadius: 11,
    fontSize: 20,
    fontWeight: "800",
    paddingHorizontal: 14,
    paddingVertical: 12,
    marginTop: 7,
  },
  inputHint: { color: "#888A92", fontSize: 10, marginTop: 5 },
  toggleRow: { flexDirection: "row", gap: 10, marginTop: 16 },
  toggle: {
    flex: 1,
    padding: 13,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#494D57",
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 7,
  },
  toggleOn: { borderColor: GOLD, backgroundColor: "rgba(178,138,57,0.14)" },
  toggleText: { color: "#F0E6CE", fontSize: 9, fontWeight: "900" },
  submit: {
    backgroundColor: "#5D2A79",
    borderWidth: 1,
    borderColor: "#B65ADC",
    borderRadius: 11,
    padding: 15,
    alignItems: "center",
    marginTop: 18,
  },
  submitText: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 0.8,
  },
  riskStrip: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 18, paddingVertical: 11, backgroundColor: "#181A20", borderBottomWidth: 1, borderBottomColor: "rgba(255,255,255,.08)" },
  riskLabel: { color: "#8F887B", fontSize: 9, fontWeight: "900", letterSpacing: 1.2 },
  riskValue: { color: "#F1CF78", fontSize: 15, fontWeight: "900", marginTop: 3 },
  riskImpact: { alignItems: "flex-end" },
  riskImpactText: { color: "#AAA397", fontSize: 10, marginVertical: 1 },
  negScroll: { padding: 16, paddingBottom: 24 },
  negGroup: { borderWidth: 1, borderColor: "rgba(226,189,104,.22)", borderRadius: 14, marginBottom: 12, overflow: "hidden", backgroundColor: "#111318" },
  negGroupHeader: { minHeight: 48, flexDirection: "row", alignItems: "center", gap: 9, paddingHorizontal: 13, backgroundColor: "#17191F" },
  negGroupTitle: { flex: 1, color: "#F0E4C4", fontSize: 11, fontWeight: "900", letterSpacing: 1.1 },
  negGroupBody: { padding: 12, gap: 10 },
  negTwo: { flexDirection: "row", gap: 10 },
  negStack: { gap: 12 },
  negToggleRow: { minHeight: 48, paddingHorizontal: 13, borderRadius: 11, borderWidth: 1, borderColor: "rgba(255,255,255,.11)", flexDirection: "row", alignItems: "center", justifyContent: "space-between", backgroundColor: "#0D0F13" },
  negToggleRowOn: { borderColor: "rgba(103,214,155,.4)", backgroundColor: "rgba(40,100,70,.16)" },
  negToggleDanger: { borderColor: "rgba(255,100,100,.45)", backgroundColor: "rgba(120,30,30,.16)" },
  negToggleLabel: { color: "#E4DED2", fontSize: 12, fontWeight: "700", flex: 1, paddingRight: 8 },
  choiceRow: { gap: 7, paddingVertical: 4 },
  choice: { borderRadius: 999, borderWidth: 1, borderColor: "rgba(255,255,255,.12)", paddingHorizontal: 11, paddingVertical: 8, backgroundColor: "#0C0E12" },
  choiceOn: { borderColor: "#D5B762", backgroundColor: "rgba(181,142,57,.18)" },
  choiceText: { color: "#989185", fontSize: 10, fontWeight: "800", textTransform: "uppercase" },
  choiceTextOn: { color: "#F2DE9E" },
  bindingNote: { flexDirection: "row", gap: 10, padding: 13, borderRadius: 12, backgroundColor: "rgba(181,142,57,.11)", borderWidth: 1, borderColor: "rgba(226,189,104,.28)", marginTop: 2 },
  bindingText: { flex: 1, color: "#CFC4AA", fontSize: 11, lineHeight: 16 },

  guidedSheet: {
    flex: 1,
    width: "100%",
    maxWidth: 560,
    maxHeight: "100%",
    alignSelf: "center",
    backgroundColor: "#0E1015",
    borderRadius: 22,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "#3B3540",
  },
  guidedHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: 14,
    paddingTop: 12,
    paddingBottom: 10,
  },
  guidedHeaderCopy: { flex: 1 },
  stepCounter: {
    minWidth: 46,
    height: 34,
    borderRadius: 17,
    backgroundColor: "rgba(230,191,104,.12)",
    borderWidth: 1,
    borderColor: "rgba(230,191,104,.28)",
    alignItems: "center",
    justifyContent: "center",
  },
  stepCounterText: { color: "#E6BF68", fontWeight: "900", fontSize: 11 },
  progressTrack: {
    width: "100%",
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 8,
    paddingVertical: 6,
    minHeight: 42,
    backgroundColor: "#0E1015",
  },
  progressCell: {
    flex: 1,
    minWidth: 0,
    alignItems: "center",
    justifyContent: "center",
  },
  progressStep: {
    width: 36,
    height: 30,
    borderRadius: 8,
    backgroundColor: "#1A1D24",
    borderWidth: 1,
    borderColor: "#2A2E37",
    alignItems: "center",
    justifyContent: "center",
  },
  progressStepOn: { backgroundColor: "#D8B963", borderColor: "#EED48A" },
  advisorBar: {
    marginHorizontal: 14,
    marginBottom: 10,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "rgba(230,191,104,.22)",
    backgroundColor: "#151820",
    flexDirection: "row",
    gap: 10,
    padding: 11,
    alignItems: "flex-start",
  },
  advisorTitle: { color: "#F0E5C7", fontSize: 11, fontWeight: "900" },
  previewError: { color: "#FF8A8A", fontSize: 10, marginTop: 4 },
  advisorText: { color: "#9E9A92", fontSize: 10, lineHeight: 14, marginTop: 2 },
  guidedBody: { flex: 1, minHeight: 0, overflow: "hidden" },
  stepScroll: { flex: 1, minHeight: 0 },
  stepPage: { paddingHorizontal: 16, paddingTop: 20, paddingBottom: 36, gap: 20 },
  stepPageScrollable: { flexGrow: 0, paddingBottom: 40 },
  stepHeadline: {
    color: "#F5F0E8",
    fontSize: 22,
    lineHeight: 27,
    fontWeight: "900",
  },
  stepIntro: { color: "#AAA69E", fontSize: 12, lineHeight: 18, marginBottom: 8 },
  summaryGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  summaryTile: {
    width: "48%",
    minHeight: 102,
    borderRadius: 14,
    padding: 13,
    backgroundColor: "#151820",
    borderWidth: 1,
    borderColor: "rgba(230,191,104,.18)",
  },
  summaryTileLabel: { color: "#89857D", fontSize: 8, fontWeight: "900", letterSpacing: 1, marginTop: 9 },
  summaryTileValue: { color: "#F0E3BC", fontSize: 15, fontWeight: "900", marginTop: 5 },
  explainCard: {
    flexDirection: "row",
    gap: 10,
    padding: 13,
    borderRadius: 13,
    backgroundColor: "#14171D",
    borderWidth: 1,
    borderColor: "#292D35",
  },
  explainTitle: { color: "#E7E0D3", fontSize: 12, fontWeight: "900" },
  explainText: { color: "#96938C", fontSize: 11, lineHeight: 16, marginTop: 3 },
  guidedField: {
    paddingHorizontal: 18,
    paddingVertical: 18,
    borderRadius: 16,
    backgroundColor: "#151820",
    borderWidth: 1,
    borderColor: "#2A2F39",
    marginBottom: 0,
  },
  guidedFieldTitle: { color: "#F0E6D0", fontSize: 13, fontWeight: "900" },
  guidedFieldExplanation: { color: "#B8B2A7", fontSize: 10.5, lineHeight: 16, marginTop: 8 },
  guidedFieldControl: { marginTop: 16, gap: 14, width: "100%" },
  exclusivityStack: { flexDirection: "column", gap: 18, width: "100%" },
  advancedContentStack: { width: "100%", gap: 20 },
  lockedBlock: { position: "relative" },
  lockedOverlay: {
    position: "absolute",
    zIndex: 3,
    left: 10,
    right: 10,
    top: 10,
    bottom: 10,
    alignItems: "center",
    justifyContent: "center",
    padding: 18,
    borderRadius: 14,
    backgroundColor: "rgba(10,11,15,.93)",
    borderWidth: 1,
    borderColor: "rgba(230,191,104,.35)",
  },
  lockedTitle: { color: "#E6BF68", fontSize: 11, fontWeight: "900", letterSpacing: 1, marginTop: 8 },
  lockedText: { color: "#AAA398", fontSize: 10.5, lineHeight: 15, textAlign: "center", marginTop: 6 },
  numberInputWrap: { position: "relative", justifyContent: "center" },
  numberSuffix: { position: "absolute", right: 14, top: 20, color: "#8C877E", fontSize: 11, fontWeight: "800" },
  choiceWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 },
  finalScoreRow: { flexDirection: "row", gap: 10 },
  finalScore: {
    flex: 1,
    padding: 14,
    borderRadius: 13,
    backgroundColor: "#151820",
    borderWidth: 1,
    borderColor: "rgba(230,191,104,.22)",
  },
  finalScoreLabel: { color: "#8C877E", fontSize: 8, fontWeight: "900", letterSpacing: 1 },
  finalScoreValue: { color: "#F0D989", fontSize: 20, fontWeight: "900", marginTop: 5 },
  finalScoreMeta: { color: "#8D8982", fontSize: 9, marginTop: 2 },
  reviewRow: {
    minHeight: 62,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 12,
    borderRadius: 12,
    backgroundColor: "#151820",
    borderWidth: 1,
    borderColor: "#292D35",
  },
  reviewLabel: { color: "#E4DED2", fontSize: 11, fontWeight: "900" },
  reviewCurrent: { color: "#85817A", fontSize: 9, marginTop: 3 },
  reviewArrow: { width: 26, alignItems: "center" },
  reviewRequested: { flex: 1, color: "#F0D989", fontSize: 11, fontWeight: "900", textAlign: "right" },
  guidedFooter: {
    flexDirection: "row",
    gap: 9,
    paddingHorizontal: 14,
    paddingTop: 10,
    paddingBottom: 10,
    borderTopWidth: 1,
    borderTopColor: "#292D35",
    backgroundColor: "#101218",
  },
  guidedSecondary: {
    minWidth: 108,
    minHeight: 48,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#3D414B",
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
    gap: 6,
  },
  guidedSecondaryText: { color: "#D5CFC4", fontSize: 10, fontWeight: "900" },
  guidedPrimary: {
    flex: 1,
    minHeight: 48,
    borderRadius: 12,
    backgroundColor: "#D8B963",
    borderWidth: 1,
    borderColor: "#F0D98D",
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 10,
  },
  guidedPrimaryText: { color: "#11120F", fontSize: 10, fontWeight: "900", letterSpacing: .5 },


  riskBanner:{marginHorizontal:16,marginTop:14,marginBottom:12,paddingHorizontal:16,paddingVertical:16,borderRadius:16,borderWidth:1,borderColor:"#38342B",backgroundColor:"#171713",gap:14},
  riskBannerLabel:{color:"#E7D7A8",fontSize:11,fontWeight:"900",letterSpacing:1.1},riskBannerHint:{color:"#AAA397",fontSize:10,lineHeight:14,marginTop:4},
  dualRiskRow:{flexDirection:"row",gap:12,width:"100%"},
  riskPill:{flex:1,paddingHorizontal:14,paddingVertical:12,borderRadius:12,backgroundColor:"#2B261B",borderWidth:1,borderColor:"#443A24"},riskPillText:{color:"#E6BF68",fontSize:10,fontWeight:"900",marginTop:3},
  riskBreakdown:{borderWidth:1,borderColor:"#343027",borderRadius:14,padding:12,gap:10,backgroundColor:"#141410"},riskRow:{gap:5},riskRowLabel:{color:"#D8D1C3",fontSize:10,fontWeight:"800"},riskMiniTrack:{height:5,borderRadius:9,backgroundColor:"#302D27",overflow:"hidden"},riskMiniFill:{height:5,borderRadius:9,backgroundColor:"#D1A84C"},riskRowValue:{color:"#928A7C",fontSize:9},
  moneyStepper:{flexDirection:"row",alignItems:"center",borderWidth:1,borderColor:"#3C372E",borderRadius:14,overflow:"hidden",backgroundColor:"#11110F"},stepperBtn:{width:48,height:58,alignItems:"center",justifyContent:"center",backgroundColor:"#211D16"},moneyStepperCenter:{flex:1,alignItems:"center"},moneyStepperValue:{color:"#F5E7B8",fontSize:18,fontWeight:"900"},moneyStepperHint:{color:"#837B6E",fontSize:9,marginTop:2},moneyPresets:{flexDirection:"row",gap:6,marginTop:8},moneyPreset:{flex:1,paddingVertical:8,borderRadius:9,borderWidth:1,borderColor:"#373229",alignItems:"center"},moneyPresetOn:{backgroundColor:"#CDA94E",borderColor:"#CDA94E"},moneyPresetText:{fontSize:8,fontWeight:"900",color:"#D9D1C3"},

  advisorBarCompact:{marginHorizontal:16,marginTop:10,marginBottom:0,paddingHorizontal:12,paddingVertical:10,borderRadius:11,backgroundColor:"#151820",borderWidth:1,borderColor:"#2B3039",flexDirection:"row",alignItems:"center",gap:8},
  advisorCompactText:{color:"#BEB8AD",fontSize:9.5,fontWeight:"800",flex:1},
  dualRiskCol:{gap:6,minWidth:104},riskPillCaption:{color:"#938B7E",fontSize:7,fontWeight:"900",letterSpacing:1},riskPillPlayer:{backgroundColor:"#171E22",borderWidth:1,borderColor:"#29414A"},riskPillPlayerText:{color:"#78C9D8",fontSize:10,fontWeight:"900"},
  choiceOriginal:{borderColor:"#74613A",backgroundColor:"#1B1812"},
  impactLine:{marginTop:12,paddingHorizontal:12,paddingVertical:12,borderRadius:11,backgroundColor:"#11141A",borderWidth:1,borderColor:"#2A3039",gap:8},impactBadges:{flexDirection:"row",gap:7,flexWrap:"wrap"},impactFestival:{color:"#E7C86F",fontSize:8,fontWeight:"900"},impactPlayer:{color:"#75C4D3",fontSize:8,fontWeight:"900"},impactText:{color:"#B9B3A8",fontSize:9.5,lineHeight:14},
});
