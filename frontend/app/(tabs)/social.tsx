import { useCallback, useEffect, useRef, useState, ReactNode } from "react";
import { View, Text, StyleSheet, Pressable, Animated, Platform, Easing, Image, ActivityIndicator } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons, FontAwesome5, MaterialCommunityIcons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { BlurView } from "expo-blur";
import * as Haptics from "expo-haptics";
import { api, getArtistId } from "@/src/api";
import { font } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";
import { platformBoxShadow, platformTextShadow } from "@/src/utils/platformStyles";

/**
 * iPhone-style Home Screen for the in-game "Social" tab.
 * Refined: premium iOS wallpaper, animated Dynamic Island, glow effects under icons,
 * pulse-animated badges, page indicator, glass dock with blur.
 */

type AppTileStyle =
  | { kind: "gradient"; colors: string[]; locations?: number[] }
  | { kind: "solid"; bg: string }
  | { kind: "light"; bg: string };

type AppDef = {
  id: string;
  name: string;
  style: AppTileStyle;
  renderGlyph: (size: number) => ReactNode;
  glow: string;
};

const ICON = 60;

// Billbowl app icon — require captured ONCE outside render so the tab
// doesn't remount the image on every focus/re-render. Do NOT change the
// asset itself; the visual is approved.
const BILLBOWL_ICON = require("../../assets/images/billbowl-icon.png");

// Glyph helpers
const fa5Brand = (name: string, size: number, color: string) => (
  <FontAwesome5 name={name as any} size={size} color={color} solid={false} brand />
);
const ion = (name: string, size: number, color: string) => (
  <Ionicons name={name as any} size={size} color={color} />
);
const mci = (name: string, size: number, color: string) => (
  <MaterialCommunityIcons name={name as any} size={size} color={color} />
);

// ── DOCK (4 primary apps) ──
const DOCK_APPS: AppDef[] = [
  {
    id: "streamify",
    name: "Streamify",
    style: { kind: "gradient", colors: ["#1FDF64", "#0DA94A"] },
    renderGlyph: (s) => fa5Brand("spotify", s * 0.7, "#FFFFFF"),
    glow: "#1FDF64",
  },
  {
    id: "messages",
    name: "Messages",
    style: { kind: "gradient", colors: ["#5BE57E", "#0BD318"] },
    renderGlyph: (s) => mci("message-text", s * 0.62, "#FFFFFF"),
    glow: "#34C759",
  },
  {
    id: "lens",
    name: "Lens",
    style: {
      kind: "gradient",
      colors: ["#FEDA75", "#FA7E1E", "#D62976", "#962FBF", "#4F5BD5"],
      locations: [0, 0.25, 0.5, 0.75, 1],
    },
    renderGlyph: (s) => fa5Brand("instagram", s * 0.6, "#FFFFFF"),
    glow: "#D62976",
  },
  {
    id: "pulse",
    name: "Space",
    style: { kind: "gradient", colors: ["#0D1B2A", "#1B263B", "#415A77"] },
    renderGlyph: (s) => ion("planet", s * 0.6, "#FFFFFF"),
    glow: "#7B8FFF",
  },
];

// ── GRID (8 secondary apps, 4 × 2) ──
const GRID_APPS: AppDef[] = [
  {
    id: "applesound",
    name: "Apple Sound",
    style: { kind: "gradient", colors: ["#FB5C74", "#FA243C"] },
    renderGlyph: (s) => ion("musical-notes", s * 0.62, "#FFFFFF"),
    glow: "#FA243C",
  },
  {
    id: "videotube",
    name: "VideoTube",
    style: { kind: "light", bg: "#FFFFFF" },
    renderGlyph: (s) => fa5Brand("youtube", s * 0.7, "#FF0033"),
    glow: "#FF0033",
  },
  {
    id: "toktok",
    name: "TokTok",
    style: { kind: "solid", bg: "#010101" },
    renderGlyph: (s) => fa5Brand("tiktok", s * 0.6, "#FFFFFF"),
    glow: "#FF2F70",
  },
  {
    id: "news",
    name: "News",
    style: { kind: "light", bg: "#FFFFFF" },
    renderGlyph: (s) => ion("newspaper", s * 0.6, "#FF3B30"),
    glow: "#FF3B30",
  },
  {
    id: "videotube-studio",
    name: "VT Studio",
    style: { kind: "gradient", colors: ["#1A1A1A", "#000000"] },
    renderGlyph: (s) => fa5Brand("youtube", s * 0.62, "#FF0033"),
    glow: "#FF0033",
  },
  {
    id: "toktok-center",
    name: "Sound Lab",
    style: { kind: "gradient", colors: ["#1E0A1A", "#000000"] },
    renderGlyph: (s) => mci("waveform", s * 0.7, "#25F4EE"),
    glow: "#FF2F70",
  },
  {
    id: "radio",
    name: "Radio",
    style: { kind: "gradient", colors: ["#FF7A3D", "#D11A3C"] },
    renderGlyph: (s) => ion("radio", s * 0.65, "#FFFFFF"),
    glow: "#FF7A3D",
  },
  {
    id: "fanbase",
    name: "Fanbase",
    style: { kind: "gradient", colors: ["#FF3D8A", "#8B00FF"] },
    renderGlyph: (s) => ion("heart", s * 0.6, "#FFFFFF"),
    glow: "#FF3D8A",
  },
  {
    id: "billbowl",
    name: "Billbowl",
    style: { kind: "solid", bg: "#000000" },
    renderGlyph: (s) => (
      <Image
        source={BILLBOWL_ICON}
        style={{ width: s, height: s }}
        resizeMode="cover"
      />
    ),
    glow: "#FFC800",
  },
];

// ============================================================================
// MAIN
// ============================================================================
export default function SocialPhoneHome() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [notifs, setNotifs] = useState<Record<string, number>>({});
  const [state, setState] = useState<any>(null);
  const [stateLoading, setStateLoading] = useState(true);
  const [stateError, setStateError] = useState(false);
  const [, setTick] = useState(0);

  const load = useCallback(async () => {
    setStateLoading(true);
    setStateError(false);
    const id = await getArtistId();
    if (!id) {
      setStateError(true);
      setStateLoading(false);
      return;
    }
    try {
      const [n, firstState] = await Promise.all([api.worldNotifs(id), api.getState(id)]);
      let resolvedState = firstState;
      // The Social home used to render the permanent "Artist" placeholder
      // when the selected-save state arrived a frame after the route became
      // visible. Retry once and keep the app grid behind a real loading gate.
      if (!resolvedState?.artist?.stage_name) {
        await new Promise((resolve) => setTimeout(resolve, 80));
        resolvedState = await api.getState(id).catch(() => resolvedState);
      }
      setNotifs(n || {});
      setState(resolvedState || null);
      setStateError(!resolvedState?.artist?.stage_name);
    } catch {
      setState(null);
      setStateError(true);
    } finally {
      setStateLoading(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 30000);
    return () => clearInterval(t);
  }, []);

  const openApp = (id: string) => {
    if (Platform.OS !== "web") {
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
    }
    router.push(`/social/${id}`);
  };

  if (stateLoading || !state?.artist?.stage_name) {
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }} testID="phone-home-loading">
        <Wallpaper />
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#FFFFFF" />
          <View style={styles.stateGate}>
            {stateError && !stateLoading ? (
              <>
                <Ionicons name="alert-circle-outline" size={24} color="#FFFFFF" />
                <Text style={styles.stateGateText}>Não foi possível carregar o save selecionado.</Text>
                <Pressable onPress={load} style={styles.stateRetryButton} testID="social-state-retry">
                  <Text style={styles.stateRetryText}>Tentar novamente</Text>
                </Pressable>
              </>
            ) : (
              <>
                <ActivityIndicator color="#FFFFFF" size="small" />
                <Text style={styles.stateGateText}>Carregando seu mundo social…</Text>
              </>
            )}
          </View>
        </SafeAreaView>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: "#000" }} testID="phone-home-screen">
      <Wallpaper />

      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar
          tint="#FFFFFF"
          dateLabel={state?.state?.fictional_date}
          week={state?.state?.week}
        />

        {/* Greeting line under status bar */}
        <View style={styles.greetWrap}>
          <Text style={styles.greetSmall}>{state?.state?.fictional_date || "—"}</Text>
          <Text style={styles.greetBig}>{state?.artist?.stage_name || "Artist"}</Text>
        </View>

        <View style={{ height: 14 }} />

        {/* Apps grid (4 × 2) */}
        <View style={styles.grid}>
          {GRID_APPS.map((app) => (
            <AppTile
              key={app.id}
              app={app}
              badge={notifs[app.id] || 0}
              onPress={() => openApp(app.id)}
            />
          ))}
        </View>

        <View style={{ flex: 1 }} />

        {/* Page indicator */}
        <View style={styles.pageDots}>
          <Ionicons name="search" size={10} color="rgba(255,255,255,0.55)" />
          <View style={[styles.dot, styles.dotActive]} />
          <View style={styles.dot} />
        </View>

        {/* Dock */}
        <View style={[styles.dockOuter, { marginBottom: 86 + Math.max(0, insets.bottom - 18) }]}>
          {Platform.OS === "ios" ? (
            <BlurView intensity={70} tint="dark" style={styles.dockInner}>
              <DockRow apps={DOCK_APPS} notifs={notifs} onPress={openApp} />
            </BlurView>
          ) : (
            <View style={[styles.dockInner, styles.dockFallback]}>
              <DockRow apps={DOCK_APPS} notifs={notifs} onPress={openApp} />
            </View>
          )}
        </View>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// WALLPAPER — premium iOS mesh-gradient style
// ============================================================================
function Wallpaper() {
  return (
    <View style={StyleSheet.absoluteFillObject}>
      <LinearGradient
        colors={["#1A0840", "#0F0426", "#040112", "#000000"]}
        locations={[0, 0.45, 0.85, 1]}
        style={StyleSheet.absoluteFillObject}
      />

      {/* Mesh-style orbs */}
      <View style={[styles.orb, { top: -80, left: -60, backgroundColor: "#7B3CFF", opacity: 0.32 }]} />
      <View style={[styles.orb, { top: 80, right: -90, width: 280, height: 280, backgroundColor: "#E100FF", opacity: 0.20 }]} />
      <View style={[styles.orb, { bottom: 220, left: -80, width: 240, height: 240, backgroundColor: "#00B8FF", opacity: 0.14 }]} />
      <View style={[styles.orb, { bottom: 60, right: -60, width: 200, height: 200, backgroundColor: "#FF3D8A", opacity: 0.16 }]} />

      {/* Subtle film grain via stacked translucent gradients */}
      <LinearGradient
        colors={["rgba(255,255,255,0.04)", "rgba(0,0,0,0)"]}
        style={[StyleSheet.absoluteFillObject, { height: 280 }]}
      />
      <LinearGradient
        colors={["rgba(0,0,0,0.55)", "rgba(0,0,0,0)"]}
        style={[StyleSheet.absoluteFillObject, { height: 120 }]}
      />
    </View>
  );
}

// ============================================================================
// COMPONENTS
// ============================================================================
function DockRow({
  apps,
  notifs,
  onPress,
}: {
  apps: AppDef[];
  notifs: Record<string, number>;
  onPress: (id: string) => void;
}) {
  return (
    <View style={styles.dockRow}>
      {apps.map((app) => (
        <AppTile
          key={app.id}
          app={app}
          badge={notifs[app.id] || 0}
          onPress={() => onPress(app.id)}
          hideLabel
        />
      ))}
    </View>
  );
}

function AppTile({
  app,
  badge,
  onPress,
  hideLabel = false,
}: {
  app: AppDef;
  badge: number;
  onPress: () => void;
  hideLabel?: boolean;
}) {
  const scale = useRef(new Animated.Value(1)).current;
  const badgePulse = useRef(new Animated.Value(1)).current;

  // Pulse animation for badges
  useEffect(() => {
    if (badge <= 0) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(badgePulse, { toValue: 1.18, duration: 850, easing: Easing.inOut(Easing.ease), useNativeDriver: Platform.OS !== "web" }),
        Animated.timing(badgePulse, { toValue: 1, duration: 850, easing: Easing.inOut(Easing.ease), useNativeDriver: Platform.OS !== "web" }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [badge, badgePulse]);

  const pressIn = () =>
    Animated.spring(scale, {
      toValue: 0.88,
      useNativeDriver: Platform.OS !== "web",
      speed: 60,
      bounciness: 0,
    }).start();
  const pressOut = () =>
    Animated.spring(scale, {
      toValue: 1,
      useNativeDriver: Platform.OS !== "web",
      speed: 24,
      bounciness: 8,
    }).start();

  return (
    <Pressable
      testID={`app-icon-${app.id}`}
      onPress={onPress}
      onPressIn={pressIn}
      onPressOut={pressOut}
      style={hideLabel ? styles.dockCell : styles.cell}
    >
      <Animated.View style={{ alignItems: "center", transform: [{ scale }] }}>
        {/* Glow halo */}
        <View style={[styles.glow, { backgroundColor: app.glow, ...platformBoxShadow(app.glow, 0.55, 12) }]} />
        <View style={styles.squircleWrap}>
          <View style={styles.squircle}>
            {app.style.kind === "gradient" ? (
              <LinearGradient
                colors={app.style.colors as any}
                locations={app.style.locations as any}
                start={{ x: 0, y: 1 }}
                end={{ x: 1, y: 0 }}
                style={StyleSheet.absoluteFillObject}
              />
            ) : (
              <View style={[StyleSheet.absoluteFillObject, { backgroundColor: app.style.bg }]} />
            )}
            {/* Glossy highlight */}
            <LinearGradient
              colors={["rgba(255,255,255,0.18)", "rgba(255,255,255,0)"]}
              start={{ x: 0, y: 0 }}
              end={{ x: 0, y: 1 }}
              style={[StyleSheet.absoluteFillObject, { height: "55%" }]}
            />
            <View style={styles.glyphWrap}>{app.renderGlyph(ICON)}</View>
          </View>
          {/* PART 0.6 — Badge is a SIBLING of the squircle (not a child).
              The squircle uses overflow:hidden for the rounded image clip
              which was visually clipping the badge in half. Anchoring the
              badge to the squircleWrap (no overflow) keeps it fully visible. */}
          {badge > 0 ? (
            <Animated.View
              style={[styles.badge, { transform: [{ scale: badgePulse }] }]}
              testID={`app-badge-${app.id}`}
            >
              <Text style={styles.badgeTxt}>{badge > 99 ? "99+" : badge}</Text>
            </Animated.View>
          ) : null}
        </View>
        {!hideLabel ? (
          <Text style={styles.label} numberOfLines={1}>
            {app.name}
          </Text>
        ) : null}
      </Animated.View>
    </Pressable>
  );
}

// ============================================================================
// STYLES
// ============================================================================
const styles = StyleSheet.create({
  orb: { position: "absolute", width: 320, height: 320, borderRadius: 160 },

  greetWrap: { paddingHorizontal: 22, marginTop: 14 },
  greetSmall: { color: "rgba(255,255,255,0.65)", fontFamily: font.body, fontSize: 12, letterSpacing: 1.6, textTransform: "uppercase" },
  greetBig: { color: "#FFFFFF", fontFamily: font.display, fontSize: 28, fontWeight: "800", marginTop: 2, letterSpacing: -0.5,
    ...platformTextShadow("rgba(0,0,0,0.4)", 6, { width: 0, height: 1 }) },

  // Grid
  grid: { flexDirection: "row", flexWrap: "wrap", paddingHorizontal: 14 },
  cell: { width: "25%", alignItems: "center", marginBottom: 24 },

  // Icon squircle + glow
  glow: {
    position: "absolute",
    width: ICON + 8, height: ICON + 8,
    borderRadius: (ICON + 8) / 2,
    opacity: 0.32,
    top: -4,
  },
  squircleWrap: { width: ICON, height: ICON },
  squircle: {
    width: ICON, height: ICON, borderRadius: 14, overflow: "hidden",
    alignItems: "center", justifyContent: "center",
    ...platformBoxShadow("#000", 0.4, 8, { width: 0, height: 4 }, 6, "0 4px 10px rgba(0,0,0,0.45)"),
  },
  glyphWrap: { alignItems: "center", justifyContent: "center" },

  // Label
  label: {
    color: "#FFFFFF", fontFamily: font.body, fontSize: 11.5, marginTop: 7,
    fontWeight: "500", letterSpacing: 0.1,
    ...platformTextShadow("rgba(0,0,0,0.65)", 4, { width: 0, height: 1 }),
  },

  // Badge
  badge: {
    position: "absolute", top: -4, right: -4, minWidth: 20, height: 20,
    borderRadius: 10, backgroundColor: "#FF3B30",
    alignItems: "center", justifyContent: "center", paddingHorizontal: 5,
    borderWidth: 1.6, borderColor: "#0A001A",
    ...platformBoxShadow("#FF3B30", 0.5, 6, { width: 0, height: 0 }, 0, "0 0 8px rgba(255,59,48,0.6)"),
  },
  badgeTxt: { color: "#FFFFFF", fontFamily: font.display, fontWeight: "800", fontSize: 10.5 },

  // Page dots
  pageDots: { flexDirection: "row", alignSelf: "center", gap: 8, marginBottom: 18, alignItems: "center" },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: "rgba(255,255,255,0.3)" },
  dotActive: { backgroundColor: "#FFFFFF" },

  // Dock
  dockOuter: {
    marginHorizontal: 12, borderRadius: 34, overflow: "hidden",
    borderWidth: 1, borderColor: "rgba(255,255,255,0.10)",
    ...platformBoxShadow("#000", 0.4, 18, { width: 0, height: 6 }, 0, "0 10px 30px rgba(0,0,0,0.5)"),
  },
  dockInner: { paddingVertical: 12, paddingHorizontal: 4 },
  dockFallback: { backgroundColor: "rgba(28,28,30,0.78)" },
  dockRow: { flexDirection: "row", justifyContent: "space-around", alignItems: "center" },
  dockCell: { alignItems: "center" },
  stateGate: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    paddingHorizontal: 28,
  },
  stateGateText: {
    color: "rgba(255,255,255,0.82)",
    fontFamily: font.body,
    fontSize: 13,
    textAlign: "center",
  },
  stateRetryButton: {
    marginTop: 4,
    paddingHorizontal: 16,
    paddingVertical: 9,
    borderRadius: 999,
    backgroundColor: "rgba(255,255,255,0.18)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.24)",
  },
  stateRetryText: {
    color: "#FFFFFF",
    fontFamily: font.body,
    fontWeight: "700",
    fontSize: 13,
  },
});
