import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  PanResponder,
  PixelRatio,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";

import AsyncStorage from "@react-native-async-storage/async-storage";

import { HomeLayoutTunerPanel } from "@/components/dev/HomeLayoutTunerPanel";
import { HomeLiquidGlassBackdrop } from "@/components/ui/HomeLiquidGlass";
import { NeonGlassBackdrop } from "@/components/home/NeonGlassCard";
import { AdvanceLoadingModal } from "@/components/home/AdvanceLoadingModal";
import { WeeklySummaryModal } from "@/components/home/WeeklySummaryModal";
import { api, clearArtistId, getArtistId } from "@/src/api";
import type { MusicRelease } from "@/src/contracts/releases";
import { colors, fmt, font, radius, spacing } from "@/src/theme";
import { platformBoxShadow } from "@/src/utils/platformStyles";
import {
  responsiveHomeLayout,
  HOME_LAYOUT_TUNER_STORAGE_KEY,
  HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY,
  clampLayoutScale,
  sanitizeTunerState,
  transformStyle,
  type HomeLayoutHistoryEntry,
  type HomeLayoutMap,
  type HomeLayoutTargetId,
  type HomeLayoutTransform,
} from "@/src/homeLayoutTuner";

const AVATAR_PREVIEW = require("@/assets/avatar2d/reference/female_home_preview_visual_bounds.png");
const AVATAR_VISUAL_WIDTH = 455;
const AVATAR_VISUAL_HEIGHT = 1474;
const AVATAR_VISUAL_ASPECT = AVATAR_VISUAL_WIDTH / AVATAR_VISUAL_HEIGHT;
const HOME_STAGE_BG = require("@/assets/home/home_stage_premium_v2.jpg");
const HOME_STAGE_BG_ASPECT = 1872 / 1056;
const HOME_ROOT_BG = "#07060D";
const MONTHS = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"];

type FocusCard = {
  eyebrow: string;
  title: string;
  body: string;
  icon: keyof typeof Ionicons.glyphMap;
  color: string;
  route: string;
};

function formatFictionalDate(value: unknown) {
  const raw = String(value || "");
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
  if (!match) return raw || "DATA A CONFIRMAR";
  const [, year, month, day] = match;
  return `${day} ${MONTHS[Math.max(0, Math.min(11, Number(month) - 1))]} ${year}`;
}

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Bom dia,";
  if (hour < 18) return "Boa tarde,";
  return "Boa noite,";
}

function normalizeCoverUri(release?: MusicRelease | null) {
  const b64 = typeof release?.cover_b64 === "string" ? release.cover_b64.trim() : "";
  if (b64) return b64.startsWith("data:") ? b64 : `data:image/jpeg;base64,${b64}`;
  for (const key of ["cover_image_url", "cover_url"] as const) {
    const candidate = release?.[key];
    if (typeof candidate === "string" && candidate.trim()) return candidate.trim();
  }
  return null;
}

function releaseWeek(release: MusicRelease) {
  return Number(release.release_week ?? Number.MAX_SAFE_INTEGER);
}

function chooseFeaturedRelease(releases: MusicRelease[], week: number) {
  const scheduled = releases
    .filter((r) => String(r.status || "").toLowerCase() === "scheduled" && releaseWeek(r) >= week)
    .sort((a, b) => releaseWeek(a) - releaseWeek(b));
  if (scheduled[0]) return scheduled[0];

  const draft = releases.find((r) => String(r.status || "").toLowerCase() === "draft");
  if (draft) return draft;

  return [...releases]
    .filter((r) => String(r.status || "").toLowerCase() === "released")
    .sort((a, b) => releaseWeek(b) - releaseWeek(a))[0] || releases[0] || null;
}

function projectStatus(release: MusicRelease | null, week: number) {
  if (!release) return "Nenhum projeto ativo";
  const status = String(release.status || "").toLowerCase();
  if (status === "scheduled") {
    const delta = Math.max(0, releaseWeek(release) - week);
    if (delta === 0) return "Lança esta semana";
    return `Lança em ${delta} semana${delta === 1 ? "" : "s"}`;
  }
  if (status === "draft") return "Em preparação";
  if (status === "released") {
    const streams = Number(release.weekly_streams ?? release.total_streams ?? 0);
    return streams > 0 ? `${fmt.num(streams)} streams` : "Já lançado";
  }
  return status ? status.replace(/_/g, " ") : "Projeto ativo";
}

function focusFor(release: MusicRelease | null, week: number): FocusCard {
  if (!release) {
    return {
      eyebrow: "PRÓXIMO FOCO",
      title: "Grave sua próxima faixa",
      body: "Seu próximo passo está no Studio.",
      icon: "mic-outline",
      color: colors.cyan,
      route: "/(tabs)/studio",
    };
  }
  const status = String(release.status || "").toLowerCase();
  if (status === "scheduled") {
    const delta = Math.max(0, releaseWeek(release) - week);
    return {
      eyebrow: "AGORA NA CARREIRA",
      title: delta === 0 ? "Semana de lançamento" : "Lançamento próximo",
      body: delta === 0 ? `${release.title || "Seu projeto"} chega agora.` : `${release.title || "Seu projeto"} · ${delta} sem.`,
      icon: "calendar-outline",
      color: colors.yellow,
      route: "/releases",
    };
  }
  if (status === "draft") {
    return {
      eyebrow: "PRÓXIMO FOCO",
      title: "Projeto em produção",
      body: `Continue ${release.title || "seu projeto"} no Studio.`,
      icon: "musical-notes-outline",
      color: colors.pink,
      route: "/releases",
    };
  }
  return {
    eyebrow: "AGORA NA CARREIRA",
    title: "Lançamento no ar",
    body: `${release.title || "Seu projeto"} já está disponível.`,
    icon: "stats-chart-outline",
    color: colors.purple,
    route: "/social/streamify",
  };
}

function BrandMark() {
  return (
    <View testID="home-preview-brand">
      <View style={s.brandRow}>
        <Text style={s.brandWord}>RISING</Text>
        <Ionicons name="star" size={14} color={colors.pink} style={{ marginLeft: 2 }} />
      </View>
      <Text style={s.brandWord}>STARS</Text>
      <Text style={s.brandSub}>MUSIC MOGUL</Text>
    </View>
  );
}

function ResourceCard({ icon, label, value, color, onPress, testID }: {
  icon: keyof typeof Ionicons.glyphMap;
  label: string;
  value: string;
  color: string;
  onPress?: () => void;
  testID: string;
}) {
  const glass = (
    <View style={s.resourceCardOuter}>
      <View style={s.resourceCardClip}>
        <NeonGlassBackdrop accent={color} radius={18} variant="compact" />
        <View style={[s.resourceIcon, { borderColor: color + "2E" }]}>
          <NeonGlassBackdrop accent={color} radius={17} variant="control" />
          <Ionicons name={icon} size={21} color={color} />
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={s.resourceLabel} numberOfLines={1}>{label}</Text>
          <Text style={s.resourceValue} numberOfLines={1} adjustsFontSizeToFit>{value}</Text>
        </View>
        {onPress ? <Ionicons name="chevron-forward" size={14} color="rgba(238,233,255,0.82)" /> : null}
      </View>
    </View>
  );
  if (!onPress) return <View testID={testID}>{glass}</View>;
  return <Pressable onPress={onPress} testID={testID}>{glass}</Pressable>;
}

function FeaturedProjectCard({ release, week, compact, onPress }: { release: MusicRelease | null; week: number; compact: boolean; onPress: () => void }) {
  const cover = normalizeCoverUri(release);
  const kind = String(release?.release_type || release?.type || "projeto").toUpperCase();
  return (
    <Pressable onPress={onPress} style={[s.lowerCardOuter, s.featuredCard, compact && s.lowerCardCompact]} testID="home-preview-featured-project">
      <View style={s.lowerCardClip}>
      <NeonGlassBackdrop accent={colors.cyan} radius={20} variant="large" edgeLightIntensity={0.85} reflectionIntensity={0.8} />
      <Text style={s.cardEyebrow}>PROJETO EM DESTAQUE</Text>
      <View style={s.projectBody}>
        <View style={s.projectCover}>
          {cover ? (
            <Image source={{ uri: cover }} style={StyleSheet.absoluteFillObject} resizeMode="cover" />
          ) : (
            <LinearGradient colors={["#140F31", "#5917A8", "#00B8FF"]} style={StyleSheet.absoluteFillObject}>
              <View style={s.coverFallback}>
                <Ionicons name="musical-note" size={28} color="#fff" />
              </View>
            </LinearGradient>
          )}
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={s.projectTitle} numberOfLines={1} adjustsFontSizeToFit>{release?.title || "Novo projeto"}</Text>
          <View style={s.projectMetaRow}>
            <Text style={s.projectType}>{kind}</Text>
          </View>
          <Text style={s.projectStatus} numberOfLines={2}>{projectStatus(release, week)}</Text>
        </View>
        <Ionicons name="chevron-forward" size={20} color={colors.cyan} />
      </View>
      </View>
    </Pressable>
  );
}

function FocusPanel({ focus, compact, onPress }: { focus: FocusCard; compact: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[s.lowerCardOuter, s.focusCard, compact && s.lowerCardCompact]} testID="home-preview-next-focus">
      <View style={s.lowerCardClip}>
      <NeonGlassBackdrop accent={focus.color} radius={20} variant="large" edgeLightIntensity={0.9} reflectionIntensity={0.85} />
      <Text style={[s.cardEyebrow, { color: focus.color }]}>{focus.eyebrow}</Text>
      <View style={s.focusBody}>
        <View style={[s.focusIcon, { borderColor: focus.color + "2E" }]}>
          <NeonGlassBackdrop accent={focus.color} radius={14} variant="control" />
          <Ionicons name={focus.icon} size={23} color={focus.color} />
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={s.focusTitle} numberOfLines={2}>{focus.title}</Text>
          <Text style={s.focusText} numberOfLines={2}>{focus.body}</Text>
        </View>
        <Ionicons name="chevron-forward" size={18} color={focus.color} />
      </View>
      </View>
    </Pressable>
  );
}

function TunerSelectionFrame({ active, label }: { active: boolean; label: string }) {
  if (!active) return null;
  return (
    <View style={s.tunerSelectionFrame}>
      <View style={s.tunerSelectionLabel}><Text style={s.tunerSelectionLabelText}>{label}</Text></View>
    </View>
  );
}

export default function HomePreviewScreen() {
  const router = useRouter();
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const compact = width < 360;
  const responsiveDefaults = useMemo(() => responsiveHomeLayout(width, height), [width, height]);
  const [data, setData] = useState<any>(null);
  const [releases, setReleases] = useState<MusicRelease[]>([]);
  const [appNotifs, setAppNotifs] = useState<Record<string, number>>({});
  const [advancing, setAdvancing] = useState(false);
  const [summary, setSummary] = useState<any>(null);
  const [showSummary, setShowSummary] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [tunerOpen, setTunerOpen] = useState(false);
  const [tunerCollapsed, setTunerCollapsed] = useState(false);
  const [selectedTarget, setSelectedTarget] = useState<HomeLayoutTargetId>("avatar");
  const [layout, setLayout] = useState<HomeLayoutMap>(() => responsiveHomeLayout(width, height));
  const [layoutHistory, setLayoutHistory] = useState<HomeLayoutHistoryEntry[]>([]);
  const [exportingLayout, setExportingLayout] = useState(false);
  const [lowerCardsVisible, setLowerCardsVisible] = useState(true);
  const inFlight = useRef(false);
  const layoutRef = useRef<HomeLayoutMap>(responsiveHomeLayout(width, height));
  const historyRef = useRef<HomeLayoutHistoryEntry[]>([]);
  const gestureStartRef = useRef<HomeLayoutTransform | null>(null);
  const pinchDistanceRef = useRef<number | null>(null);
  const pinchScaleRef = useRef(1);
  const gesturePinchedRef = useRef(false);

  const setLayoutState = useCallback((next: HomeLayoutMap) => {
    layoutRef.current = next;
    setLayout(next);
  }, []);

  const setHistoryState = useCallback((next: HomeLayoutHistoryEntry[]) => {
    const trimmed = next.slice(-250);
    historyRef.current = trimmed;
    setLayoutHistory(trimmed);
  }, []);

  const persistTunerState = useCallback(async (nextLayout?: HomeLayoutMap, nextHistory?: HomeLayoutHistoryEntry[]) => {
    const payload = { revision: 1 as const, layout: nextLayout || layoutRef.current, history: nextHistory || historyRef.current };
    await AsyncStorage.setItem(HOME_LAYOUT_TUNER_STORAGE_KEY, JSON.stringify(payload));
  }, []);

  useEffect(() => {
    let alive = true;
    void AsyncStorage.getItem(HOME_LAYOUT_TUNER_STORAGE_KEY).then((raw) => {
      if (!alive || !raw) return;
      try {
        const parsed = sanitizeTunerState(JSON.parse(raw));
        setLayoutState(parsed.layout);
        setHistoryState(parsed.history);
      } catch {
        // A broken DEV tuning payload must never block the Home preview.
      }
    });
    return () => { alive = false; };
  }, [setHistoryState, setLayoutState]);

  useEffect(() => {
    let alive = true;
    void AsyncStorage.getItem(HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY).then((raw) => {
      if (!alive || raw == null) return;
      setLowerCardsVisible(raw !== "hidden");
    });
    return () => { alive = false; };
  }, []);

  const toggleLowerCards = useCallback(() => {
    setLowerCardsVisible((current) => {
      const next = !current;
      void AsyncStorage.setItem(HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY, next ? "visible" : "hidden");
      return next;
    });
  }, []);

  const appendHistory = useCallback((entry: HomeLayoutHistoryEntry, nextLayout?: HomeLayoutMap) => {
    const nextHistory = [...historyRef.current, entry].slice(-250);
    setHistoryState(nextHistory);
    void persistTunerState(nextLayout || layoutRef.current, nextHistory);
  }, [persistTunerState, setHistoryState]);

  const transformChanged = useCallback((a: HomeLayoutTransform, b: HomeLayoutTransform) => {
    return Math.abs(a.x - b.x) >= 0.05 || Math.abs(a.y - b.y) >= 0.05 || Math.abs(a.scale - b.scale) >= 0.001 || a.locked !== b.locked;
  }, []);

  const updateTargetLive = useCallback((target: HomeLayoutTargetId, transform: HomeLayoutTransform) => {
    const next = { ...layoutRef.current, [target]: transform };
    setLayoutState(next);
  }, [setLayoutState]);

  const commitTarget = useCallback((target: HomeLayoutTargetId, before: HomeLayoutTransform, after: HomeLayoutTransform, action: HomeLayoutHistoryEntry["action"]) => {
    if (!transformChanged(before, after)) return;
    appendHistory({ at: new Date().toISOString(), target, action, before: { ...before }, after: { ...after } }, layoutRef.current);
  }, [appendHistory, transformChanged]);

  const nudgeTarget = useCallback((axis: "x" | "y", amount: number) => {
    const before = { ...layoutRef.current[selectedTarget] };
    if (before.locked) return;
    const after = { ...before, [axis]: Math.round((before[axis] + amount) * 10) / 10 };
    updateTargetLive(selectedTarget, after);
    commitTarget(selectedTarget, before, after, "nudge");
  }, [commitTarget, selectedTarget, updateTargetLive]);

  const scaleTarget = useCallback((amount: number) => {
    const before = { ...layoutRef.current[selectedTarget] };
    if (before.locked) return;
    const after = { ...before, scale: clampLayoutScale(before.scale + amount) };
    updateTargetLive(selectedTarget, after);
    commitTarget(selectedTarget, before, after, "scale");
  }, [commitTarget, selectedTarget, updateTargetLive]);

  const toggleTargetLock = useCallback(() => {
    const before = { ...layoutRef.current[selectedTarget] };
    const after = { ...before, locked: !before.locked };
    updateTargetLive(selectedTarget, after);
    commitTarget(selectedTarget, before, after, "lock");
  }, [commitTarget, selectedTarget, updateTargetLive]);

  const resetTarget = useCallback(() => {
    const before = { ...layoutRef.current[selectedTarget] };
    const after = { ...responsiveDefaults[selectedTarget] };
    updateTargetLive(selectedTarget, after);
    commitTarget(selectedTarget, before, after, "reset");
  }, [commitTarget, responsiveDefaults, selectedTarget, updateTargetLive]);

  const resetAllTargets = useCallback(() => {
    const beforeLayout = layoutRef.current;
    const next = Object.fromEntries(Object.entries(responsiveDefaults).map(([key, value]) => [key, { ...value }])) as HomeLayoutMap;
    setLayoutState(next);
    const entries: HomeLayoutHistoryEntry[] = (Object.keys(next) as HomeLayoutTargetId[])
      .filter((target) => transformChanged(beforeLayout[target], next[target]))
      .map((target) => ({ at: new Date().toISOString(), target, action: "reset" as const, before: { ...beforeLayout[target] }, after: { ...next[target] } }));
    const nextHistory = [...historyRef.current, ...entries].slice(-250);
    setHistoryState(nextHistory);
    setLowerCardsVisible(true);
    void AsyncStorage.setItem(HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY, "visible");
    void persistTunerState(next, nextHistory);
  }, [persistTunerState, responsiveDefaults, setHistoryState, setLayoutState, transformChanged]);

  const pointDistance = (touches: readonly { pageX: number; pageY: number }[]) => {
    if (touches.length < 2) return null;
    const dx = Number(touches[0].pageX) - Number(touches[1].pageX);
    const dy = Number(touches[0].pageY) - Number(touches[1].pageY);
    return Math.sqrt(dx * dx + dy * dy);
  };

  const tunerPanResponder = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => tunerOpen && !layoutRef.current[selectedTarget].locked,
    onMoveShouldSetPanResponder: () => tunerOpen && !layoutRef.current[selectedTarget].locked,
    onPanResponderGrant: (evt) => {
      const start = { ...layoutRef.current[selectedTarget] };
      gestureStartRef.current = start;
      pinchScaleRef.current = start.scale;
      pinchDistanceRef.current = pointDistance(evt.nativeEvent.touches as any);
      gesturePinchedRef.current = Boolean(pinchDistanceRef.current);
    },
    onPanResponderMove: (evt, gesture) => {
      const start = gestureStartRef.current;
      if (!start || layoutRef.current[selectedTarget].locked) return;
      const touches = evt.nativeEvent.touches as any;
      const distance = pointDistance(touches);
      if (distance && touches.length >= 2) {
        if (!pinchDistanceRef.current) {
          pinchDistanceRef.current = distance;
          pinchScaleRef.current = layoutRef.current[selectedTarget].scale;
        }
        gesturePinchedRef.current = true;
        const ratio = distance / Math.max(1, pinchDistanceRef.current);
        updateTargetLive(selectedTarget, { ...layoutRef.current[selectedTarget], scale: clampLayoutScale(pinchScaleRef.current * ratio) });
        return;
      }
      updateTargetLive(selectedTarget, { ...start, x: Math.round((start.x + gesture.dx) * 10) / 10, y: Math.round((start.y + gesture.dy) * 10) / 10 });
    },
    onPanResponderRelease: () => {
      const before = gestureStartRef.current;
      const after = { ...layoutRef.current[selectedTarget] };
      if (before) commitTarget(selectedTarget, before, after, gesturePinchedRef.current ? "pinch" : "drag");
      gestureStartRef.current = null;
      pinchDistanceRef.current = null;
      gesturePinchedRef.current = false;
    },
    onPanResponderTerminate: () => {
      const before = gestureStartRef.current;
      const after = { ...layoutRef.current[selectedTarget] };
      if (before) commitTarget(selectedTarget, before, after, gesturePinchedRef.current ? "pinch" : "drag");
      gestureStartRef.current = null;
      pinchDistanceRef.current = null;
      gesturePinchedRef.current = false;
    },
  }), [commitTarget, selectedTarget, tunerOpen, updateTargetLive]);

  const handlersFor = useCallback((target: HomeLayoutTargetId) => tunerOpen && selectedTarget === target && !layout[target].locked ? tunerPanResponder.panHandlers : {}, [layout, selectedTarget, tunerOpen, tunerPanResponder.panHandlers]);

  const saveTuner = useCallback(async () => {
    await persistTunerState();
    Alert.alert("Layout salvo", "Os ajustes DEV desta Home foram salvos neste aparelho.");
  }, [persistTunerState]);

  const load = useCallback(async () => {
    const id = await getArtistId();
    if (!id) { router.replace("/saves"); return; }
    try {
      const [state, n, releaseRows] = await Promise.all([
        api.getState(id),
        api.worldNotifs(id),
        api.listReleases(id).catch(() => []),
      ]);
      setData(state);
      setAppNotifs(n || {});
      setReleases(Array.isArray(releaseRows) ? releaseRows : []);
    } catch (error: any) {
      if (String(error?.message || error).includes("Save not found")) {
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
      const result = await api.advanceWeek(data.artist.id);
      setSummary(result);
      setAdvancing(false);
      setShowSummary(true);
      void load();
    } catch (error: any) {
      setAdvancing(false);
      Alert.alert("Erro", error?.message || "Falha ao avançar semana");
    } finally {
      inFlight.current = false;
    }
  };

  const week = Number(data?.state?.week ?? data?.week ?? 0);
  const featured = useMemo(() => chooseFeaturedRelease(releases, week), [releases, week]);
  const focus = useMemo(() => focusFor(featured, week), [featured, week]);
  const contentInset = compact ? 12 : spacing.lg;
  const heroHeight = compact ? 462 : Math.min(505, Math.max(486, width * 1.20));
  // F6D2.9: one free background layer spans the full Home canvas. The image is
  // no longer clipped by the old hero/card boundary and its Tuner frame shares
  // the same center-anchored geometry as the visible artwork.
  const backgroundBaseWidth = width * 1.06;
  const backgroundBaseHeight = backgroundBaseWidth * HOME_STAGE_BG_ASPECT;
  const backgroundBaseLeft = (width - backgroundBaseWidth) / 2;
  const backgroundBaseTop = compact ? 72 : 78;
  const backgroundScale = layout.background.scale;
  const backgroundScaledWidth = backgroundBaseWidth * backgroundScale;
  const backgroundScaledHeight = backgroundBaseHeight * backgroundScale;
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const backgroundTunedGeometry = {
    width: backgroundScaledWidth,
    height: backgroundScaledHeight,
    left: backgroundBaseLeft + layout.background.x + (backgroundBaseWidth - backgroundScaledWidth) / 2,
    top: backgroundBaseTop + layout.background.y + (backgroundBaseHeight - backgroundScaledHeight) / 2,
  };
  // F6D2.8.2: the Tuner must frame the *visible* avatar, not the original
  // 1024x1536 source canvas (which contains large transparent side margins).
  // We use a derived transparent crop that contains the real alpha bounds and keep
  // one center-anchored wrapper as the single source of geometry for image, frame,
  // hitbox, drag and pinch. No independent transform is applied to the Image.
  const avatarHeight = compact ? 330 : Math.min(374, Math.max(348, width * 0.94));
  const avatarWidth = avatarHeight * AVATAR_VISUAL_ASPECT;
  const legacyAvatarWidth = compact ? 198 : Math.min(232, width * 0.57);
  const legacyAvatarLeft = compact ? Math.max(48, width * 0.16) : Math.max(62, width * 0.17);
  const avatarBaseCenterX = legacyAvatarLeft + legacyAvatarWidth / 2;
  const avatarLeft = avatarBaseCenterX - avatarWidth / 2;
  const avatarTop = compact ? 126 : 128;
  const avatarScale = layout.avatar.scale;
  const avatarScaledWidth = avatarWidth * avatarScale;
  const avatarScaledHeight = avatarHeight * avatarScale;
  const avatarTunedGeometry = {
    width: avatarScaledWidth,
    height: avatarScaledHeight,
    left: avatarLeft + layout.avatar.x + (avatarWidth - avatarScaledWidth) / 2,
    top: avatarTop + layout.avatar.y + (avatarHeight - avatarScaledHeight) / 2,
  };
  const railWidth = compact ? 100 : Math.min(124, width * 0.31);
  const railTop = compact ? 164 : 170;

  const exportTunerReport = useCallback(async () => {
    if (!data || exportingLayout) return;
    setExportingLayout(true);
    try {
      await persistTunerState();
      const currentLayout = layoutRef.current;
      const normalized = Object.fromEntries(Object.entries(currentLayout).map(([target, transform]) => [target, {
        ...transform,
        x_percent_of_viewport: Math.round((transform.x / Math.max(1, width)) * 10000) / 100,
        y_percent_of_viewport: Math.round((transform.y / Math.max(1, height)) * 10000) / 100,
      }]));
      const report: Record<string, unknown> = {
        kind: "rising-stars-home-layout-tuner",
        schema_version: 1,
        sprint: "3.0D5.5F6D3.2",
        generated_at: new Date().toISOString(),
        artist: {
          id: String(data?.artist?.id || ""),
          stage_name: String(data?.artist?.stage_name || ""),
          week,
        },
        device: {
          platform: Platform.OS,
          viewport_width: width,
          viewport_height: height,
          pixel_ratio: PixelRatio.get(),
          safe_area: { top: insets.top, right: insets.right, bottom: insets.bottom, left: insets.left },
        },
        base_geometry: {
          compact,
          content_inset: contentInset,
          hero: { height: heroHeight },
          background: { left: backgroundBaseLeft, top: backgroundBaseTop, width: backgroundBaseWidth, height: backgroundBaseHeight, anchor: "center", rendered: backgroundTunedGeometry, free_layer: true, clipped_by_hero: false },
          identity: { top: 8, left: contentInset + 6, width: compact ? 168 : Math.min(194, width * 0.50) },
          avatar: {
            left: avatarLeft, top: avatarTop, width: avatarWidth, height: avatarHeight, anchor: "center",
            rendered: { left: avatarTunedGeometry.left, top: avatarTunedGeometry.top, width: avatarScaledWidth, height: avatarScaledHeight },
          },
          resources: { right: contentInset, top: railTop, width: railWidth },
          lower_cards: { layout: compact ? "column" : "row", margin_top: 5, visible: lowerCardsVisible },
          advance: { margin_top: 9, min_height: 58 },
        },
        layout: currentLayout,
        visibility: { lower_cards: lowerCardsVisible },
        normalized_layout: normalized,
        movement_history: historyRef.current,
        instructions_for_implementation: [
          "Use layout as the exact DEV tuning delta over the F6D3.2 native Liquid Glass Home canvas.",
          "Avatar uses the alpha-trimmed visual asset; selection frame, visible PNG, hitbox, drag and pinch share one bounding box.",
          "Background is a free full-Home layer with the same frame/image/gesture geometry and no hero clipping.",
          `Lower cards visibility in this design pass: ${lowerCardsVisible ? "visible" : "hidden"}.`,
          "Convert device-specific X/Y deltas to responsive rules using normalized_layout and the captured viewport.",
          "Do not persist this tuner state as gameplay/avatar state; it is design tooling only.",
        ],
      };
      let serverResult: any = null;
      try {
        serverResult = await api.exportHomeLayoutTuner(report);
      } catch (error: any) {
        console.warn("Home Layout Tuner server export failed", error?.message || error);
      }
      const pretty = JSON.stringify(report, null, 2);
      try {
        await Share.share({
          title: serverResult?.filename || "HOME_LAYOUT_TUNER.json",
          message: pretty,
        });
      } catch {
        // Server-side JSON is still generated even when the native share sheet is dismissed/unavailable.
      }
      if (serverResult?.relative_path) {
        Alert.alert(
          "Relatório criado",
          `${serverResult.relative_path}\n\nSHA-256: ${serverResult.sha256}\n\nO arquivo LATEST_HOME_LAYOUT_TUNER.json também foi atualizado.`,
        );
      } else {
        Alert.alert("JSON preparado", "O compartilhamento contém os valores exatos. O backend não conseguiu gravar o arquivo em docs nesta tentativa.");
      }
    } finally {
      setExportingLayout(false);
    }
  }, [avatarHeight, avatarLeft, avatarScaledHeight, avatarScaledWidth, avatarTop, avatarTunedGeometry.left, avatarTunedGeometry.top, avatarWidth, backgroundBaseHeight, backgroundBaseLeft, backgroundBaseTop, backgroundBaseWidth, backgroundTunedGeometry, compact, contentInset, data, exportingLayout, height, heroHeight, insets.bottom, insets.left, insets.right, insets.top, lowerCardsVisible, persistTunerState, railTop, railWidth, week, width]);

  if (!data) {
    return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;
  }

  const artist = data.artist || {};
  const state = data.state || {};

  return (
    <SafeAreaView style={s.safe} edges={["top"]} testID="home-preview-screen">
      <View style={s.rootBackground} />
      <ScrollView
        contentContainerStyle={s.scrollContent}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} tintColor={colors.cyan} />}
      >
        <View style={s.homeCanvas}>
          <View
            style={[s.freeBackgroundLayer, backgroundTunedGeometry]}
            {...handlersFor("background")}
            testID="home-layout-gesture-background"
          >
            <Image source={HOME_STAGE_BG} resizeMode="cover" style={s.freeBackgroundImage} testID="home-preview-premium-background" />
            <TunerSelectionFrame active={tunerOpen && selectedTarget === "background"} label="BACKGROUND" />
          </View>

          <LinearGradient
            colors={[HOME_ROOT_BG, "rgba(7,6,13,0.96)", "rgba(7,6,13,0.72)", "rgba(7,6,13,0.30)", "rgba(7,6,13,0)"]}
            locations={[0, 0.30, 0.56, 0.80, 1]}
            start={{ x: 0.5, y: 0 }}
            end={{ x: 0.5, y: 1 }}
            style={[s.topOnlyVignette, s.backgroundOverlayNoPointer, { top: -(insets.top + 8), height: insets.top + 190 }]}
            testID="home-preview-top-vignette"
          />

          <View style={[s.topbar, { paddingHorizontal: contentInset }]}>
            <BrandMark />
            <View style={s.topActions}>
              <Pressable style={[s.topIconOuter, platformBoxShadow(colors.purple, 0.24, 16)]} onPress={() => router.push("/notifications")} testID="home-preview-notifications">
                <View style={s.topIconClip}>
                <HomeLiquidGlassBackdrop accent={colors.purple} radius={21} intensity={76} variant="control" />
                <Ionicons name="notifications-outline" size={21} color={colors.text} />
                </View>
                {(appNotifs.notifications || 0) > 0 ? (
                  <View style={s.notifBadge}><Text style={s.notifBadgeText}>{Math.min(99, appNotifs.notifications || 0)}</Text></View>
                ) : null}
              </Pressable>
              <Pressable style={[s.topIconOuter, platformBoxShadow(colors.purple, 0.24, 16)]} onPress={() => router.push("/settings")} testID="home-preview-settings">
                <View style={s.topIconClip}>
                  <HomeLiquidGlassBackdrop accent={colors.purple} radius={21} intensity={76} variant="control" />
                  <Ionicons name="settings-outline" size={21} color={colors.text} />
                </View>
              </Pressable>
              <Pressable style={[s.topIconOuter, tunerOpen ? platformBoxShadow(colors.cyan, 0.32, 18) : platformBoxShadow(colors.purple, 0.24, 16)]} onPress={() => setTunerOpen((value) => !value)} testID="home-preview-layout-tuner">
                <View style={s.topIconClip}>
                  <HomeLiquidGlassBackdrop accent={tunerOpen ? colors.cyan : colors.purple} radius={21} intensity={76} variant="control" />
                  <Ionicons name="construct-outline" size={21} color={tunerOpen ? colors.cyan : colors.text} />
                </View>
              </Pressable>
            </View>
          </View>

          <View style={[s.hero, { height: heroHeight }]}>
            <View
              style={[s.identity, { left: contentInset + 6, width: compact ? 168 : Math.min(194, width * 0.50) }, transformStyle(layout.identity)]}
              {...handlersFor("identity")}
              testID="home-layout-gesture-identity"
            >
              <Text style={s.greeting}>{greeting()}</Text>
              <Text style={[s.artistName, { fontSize: compact ? 31 : 38 }]} numberOfLines={1} adjustsFontSizeToFit testID="home-preview-artist-name">
                {artist.stage_name || "Artista"}
              </Text>
              <View style={s.tags}>
                <View style={[s.tag, { borderColor: colors.cyan + "88" }]}><Text style={[s.tagText, { color: colors.cyan }]}>NÍVEL {artist.level ?? 1}</Text></View>
                <View style={[s.tag, { borderColor: colors.pink + "88" }]}><Text style={[s.tagText, { color: colors.pink }]}>{String(artist.primary_genre || "POP").toUpperCase()}</Text></View>
                <View style={[s.tag, { borderColor: colors.yellow + "88" }]}><Text style={[s.tagText, { color: colors.yellow }]}>FAMA {Math.round(Number(artist.fame ?? 0))}</Text></View>
              </View>
              <View style={s.weekBlock}>
                <View style={s.weekRow}><Ionicons name="calendar-outline" size={15} color={colors.cyan} /><Text style={s.weekText}>SEMANA {week}</Text></View>
                <Text style={s.dateText}>{formatFictionalDate(state.fictional_date)}</Text>
              </View>
              <TunerSelectionFrame active={tunerOpen && selectedTarget === "identity"} label="NOME / SEMANA" />
            </View>

            <View
              style={[s.avatarTunerWrap, avatarTunedGeometry]}
              {...handlersFor("avatar")}
              testID="home-layout-gesture-avatar"
            >
              <Image
                source={AVATAR_PREVIEW}
                resizeMode="stretch"
                fadeDuration={0}
                style={s.avatarVisualImage}
                testID="home-preview-avatar"
              />
              <TunerSelectionFrame active={tunerOpen && selectedTarget === "avatar"} label="AVATAR" />
            </View>

            <View
              style={[s.resourceRail, { width: railWidth, top: railTop, right: contentInset }, transformStyle(layout.resources)]}
              {...handlersFor("resources")}
              testID="home-layout-gesture-resources"
            >
              <ResourceCard icon="cash-outline" label="DINHEIRO" value={fmt.money(Number(state.money ?? 0))} color={colors.green} onPress={() => router.push("/(tabs)/finances")} testID="home-preview-money" />
              <ResourceCard icon="flash" label="ENERGIA" value={`${Math.round(Number(state.energy ?? 0))}%`} color={colors.yellow} testID="home-preview-energy" />
              <ResourceCard icon="bulb-outline" label="INSPIRAÇÃO" value={`${Math.round(Number(state.inspiration ?? 0))}%`} color={colors.purple} testID="home-preview-inspiration" />
              <ResourceCard icon="flame" label="HYPE" value={`${Math.round(Number(artist.hype ?? 0))}`} color={colors.pink} testID="home-preview-hype" />
              <TunerSelectionFrame active={tunerOpen && selectedTarget === "resources"} label="RECURSOS" />
            </View>
          </View>

          {lowerCardsVisible ? (
            <View
              style={[s.lowerGrid, { marginHorizontal: contentInset }, compact && { flexDirection: "column" }, transformStyle(layout.lower_cards)]}
              {...handlersFor("lower_cards")}
              testID="home-layout-gesture-lower-cards"
            >
              <FeaturedProjectCard release={featured} week={week} compact={compact} onPress={() => router.push("/releases")} />
              <FocusPanel focus={focus} compact={compact} onPress={() => router.push(focus.route as never)} />
              <TunerSelectionFrame active={tunerOpen && selectedTarget === "lower_cards"} label="CARDS INFERIORES" />
            </View>
          ) : null}

          <View style={[s.advanceWrap, { marginHorizontal: contentInset }, transformStyle(layout.advance)]} {...handlersFor("advance")} testID="home-layout-gesture-advance">
            <Pressable onPress={advance} disabled={advancing} testID="home-preview-advance-week">
              <LinearGradient
                colors={advancing ? ["#1D1830", "#29213E"] : ["#00D7F2", "#5A45FF", "#E100FF"]}
                start={{ x: 0, y: 0 }} end={{ x: 1, y: 0 }} style={s.advanceButton}
              >
                <View style={s.advanceGloss} />
                <Ionicons name="play-forward" size={23} color="#09070F" />
                <Text style={s.advanceText}>{advancing ? "Processando semana..." : `Avançar para Semana ${week + 1}`}</Text>
              </LinearGradient>
            </Pressable>
            <TunerSelectionFrame active={tunerOpen && selectedTarget === "advance"} label="AVANÇAR SEMANA" />
          </View>
        </View>
      </ScrollView>

      <AdvanceLoadingModal visible={advancing} artistId={artist.id} fromWeek={week} />
      <WeeklySummaryModal visible={showSummary} data={summary} onClose={() => setShowSummary(false)} onOpenBillbowl={() => router.push("/social/billbowl")} />
      <HomeLayoutTunerPanel
        visible={tunerOpen}
        collapsed={tunerCollapsed}
        selected={selectedTarget}
        layout={layout}
        historyCount={layoutHistory.length}
        exporting={exportingLayout}
        lowerCardsVisible={lowerCardsVisible}
        onToggleCollapsed={() => setTunerCollapsed((value) => !value)}
        onClose={() => setTunerOpen(false)}
        onSelect={setSelectedTarget}
        onNudge={nudgeTarget}
        onScale={scaleTarget}
        onToggleLock={toggleTargetLock}
        onResetTarget={resetTarget}
        onResetAll={resetAllTargets}
        onSave={() => void saveTuner()}
        onExport={() => void exportTunerReport()}
        onToggleLowerCards={toggleLowerCards}
      />
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: HOME_ROOT_BG },
  rootBackground: { ...StyleSheet.absoluteFillObject, backgroundColor: HOME_ROOT_BG },
  center: { flex: 1, backgroundColor: HOME_ROOT_BG, alignItems: "center", justifyContent: "center" },
  scrollContent: { paddingTop: 8, paddingBottom: 112 },
  homeCanvas: { position: "relative", width: "100%", overflow: "visible", backgroundColor: "transparent" },
  topbar: { minHeight: 64, flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 4, zIndex: 40, backgroundColor: "transparent" },
  brandRow: { flexDirection: "row", alignItems: "center", height: 17 },
  brandWord: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 16, lineHeight: 17, letterSpacing: 1.4, fontStyle: "italic" },
  brandSub: { color: colors.cyan, fontFamily: font.display, fontSize: 7, fontWeight: "800", letterSpacing: 2.1, marginTop: 4 },
  topActions: { flexDirection: "row", gap: 8 },
  topIconOuter: { width: 42, height: 42, borderRadius: 21 },
  topIconClip: { flex: 1, borderRadius: 21, alignItems: "center", justifyContent: "center", overflow: "hidden", backgroundColor: "rgba(10,8,20,0.08)" },
  notifBadge: { position: "absolute", top: -3, right: -2, minWidth: 17, height: 17, borderRadius: 9, paddingHorizontal: 4, alignItems: "center", justifyContent: "center", backgroundColor: colors.red, borderWidth: 1, borderColor: colors.bg },
  notifBadgeText: { color: "#fff", fontFamily: font.display, fontSize: 9, fontWeight: "900" },
  hero: { position: "relative", overflow: "visible", backgroundColor: "transparent", marginTop: 0, zIndex: 10 },
  freeBackgroundLayer: { position: "absolute", zIndex: 0, overflow: "visible", backgroundColor: "transparent" },
  freeBackgroundImage: { ...StyleSheet.absoluteFillObject, width: "100%", height: "100%", opacity: 0.98 },
  backgroundOverlayNoPointer: { pointerEvents: "none" },
  topOnlyVignette: { position: "absolute", left: 0, right: 0, zIndex: 3 },
  identity: { position: "absolute", top: 8, zIndex: 10 },
  greeting: { color: colors.textDim, fontFamily: font.body, fontSize: 14, marginBottom: -1 },
  artistName: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", lineHeight: 40, letterSpacing: -1.2 },
  tags: { flexDirection: "row", flexWrap: "wrap", gap: 5, marginTop: 4 },
  tag: { paddingHorizontal: 9, paddingVertical: 4, borderWidth: 1, borderRadius: radius.pill, backgroundColor: "rgba(9,7,15,0.62)" },
  tagText: { fontFamily: font.display, fontSize: 8.5, fontWeight: "900", letterSpacing: 0.65 },
  weekBlock: { marginTop: 10 },
  weekRow: { flexDirection: "row", alignItems: "center", gap: 7 },
  weekText: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", fontSize: 10.5, letterSpacing: 1.05 },
  dateText: { color: colors.textMute, fontFamily: font.body, fontSize: 10.5, marginTop: 3 },
  avatarTunerWrap: { position: "absolute", zIndex: 4, overflow: "hidden" },
  avatarVisualImage: { width: "100%", height: "100%" },
  resourceRail: { position: "absolute", gap: 8, zIndex: 12 },
  resourceCardOuter: { minHeight: 68, borderRadius: 18 },
  resourceCardClip: { minHeight: 68, padding: 9, borderRadius: 18, flexDirection: "row", alignItems: "center", gap: 7, overflow: "hidden", backgroundColor: "rgba(10,8,20,0.06)" },
  resourceIcon: { width: 33, height: 33, borderRadius: 17, alignItems: "center", justifyContent: "center", borderWidth: 1, overflow: "hidden", backgroundColor: "rgba(255,255,255,0.025)" },
  resourceLabel: { color: colors.textMute, fontFamily: font.display, fontSize: 7.5, fontWeight: "900", letterSpacing: 0.7 },
  resourceValue: { color: colors.text, fontFamily: font.display, fontSize: 17, fontWeight: "900", marginTop: 1 },
  lowerGrid: { flexDirection: "row", gap: 10, marginTop: 5, zIndex: 24, position: "relative" },
  lowerCardOuter: { minHeight: 108, borderRadius: 20 },
  lowerCardClip: { flex: 1, borderRadius: 20, padding: 11, overflow: "hidden", backgroundColor: "rgba(10,8,20,0.06)" },
  featuredCard: { flex: 1.18 },
  focusCard: { flex: 0.82 },
  lowerCardCompact: { flex: undefined, width: "100%", minHeight: 100 },
  cardEyebrow: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", fontSize: 8.4, letterSpacing: 1.0 },
  projectBody: { flexDirection: "row", alignItems: "center", gap: 9, marginTop: 8 },
  projectCover: { width: 48, height: 48, borderRadius: 12, overflow: "hidden", backgroundColor: colors.bg3, borderWidth: 1, borderColor: colors.purple + "44" },
  coverFallback: { flex: 1, alignItems: "center", justifyContent: "center" },
  projectTitle: { color: colors.text, fontFamily: font.display, fontSize: 14.5, fontWeight: "900" },
  projectMetaRow: { flexDirection: "row", marginTop: 4 },
  projectType: { color: colors.pink, fontFamily: font.display, fontSize: 8, fontWeight: "900", letterSpacing: 0.8 },
  projectStatus: { color: colors.textDim, fontFamily: font.body, fontSize: 10, marginTop: 2, lineHeight: 13 },
  focusBody: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 8 },
  focusIcon: { width: 39, height: 39, borderRadius: 14, alignItems: "center", justifyContent: "center", borderWidth: 1, overflow: "hidden", backgroundColor: "rgba(255,255,255,0.02)" },
  focusTitle: { color: colors.text, fontFamily: font.display, fontSize: 12, fontWeight: "900", lineHeight: 14.5 },
  focusText: { color: colors.textDim, fontFamily: font.body, fontSize: 9.2, lineHeight: 12, marginTop: 2 },
  advanceWrap: { marginTop: 9, marginBottom: 2, zIndex: 26, position: "relative" },
  advanceButton: { minHeight: 58, borderRadius: 29, alignItems: "center", justifyContent: "center", flexDirection: "row", gap: 10, overflow: "hidden", ...platformBoxShadow(colors.pink, 0.36, 16) },
  advanceGloss: { position: "absolute", top: 1, left: 28, right: 28, height: 1, borderRadius: 99, backgroundColor: "rgba(255,255,255,0.46)" },
  advanceText: { color: "#09070F", fontFamily: font.display, fontSize: 16, fontWeight: "900" },
  tunerSelectionFrame: {
    ...StyleSheet.absoluteFillObject,
    borderWidth: 1.5,
    borderStyle: "dashed",
    borderColor: colors.cyan,
    borderRadius: 10,
    backgroundColor: "rgba(0,216,242,0.035)",
    zIndex: 90,
    pointerEvents: "none",
  },
  tunerSelectionLabel: {
    position: "absolute",
    left: 4,
    top: 4,
    paddingHorizontal: 6,
    paddingVertical: 3,
    borderRadius: 6,
    backgroundColor: "rgba(0,216,242,0.92)",
  },
  tunerSelectionLabelText: { color: "#051017", fontFamily: font.display, fontSize: 7, fontWeight: "900", letterSpacing: 0.6 },
});
