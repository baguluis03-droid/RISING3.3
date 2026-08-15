import { useCallback, useEffect, useRef, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, TextInput, FlatList, Dimensions, Image, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect, useLocalSearchParams, usePathname } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, getArtistId, GENRES, assetUrl } from "@/src/api";
import { fmt } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";
import { storage } from "@/src/utils/storage";
import { platformBoxShadow } from "@/src/utils/platformStyles";
import { resolveArtistBanner } from "@/src/visuals";
import { ManageProfileSheet, EditProfileScreen, ArtistPickScreen, PublishClipScreen } from "@/src/profile-editor";

const { width: SCREEN_W } = Dimensions.get("window");
const RECENT_SEARCH_KEY = "smf_recent_searches";

// ── Streamify-specific typography (Spotify-feel: SF Pro on iOS, Roboto on Android, system on web) ──
// We deliberately bypass the global Space Grotesk / Outfit pair and use platform sans-serif
// so the app looks modern and clean like a real streaming app.
const SF = Platform.select({
  ios: "System",
  android: "sans-serif",
  default: undefined as unknown as string,
}) as string | undefined;
const SF_MED = Platform.select({
  ios: "System",
  android: "sans-serif-medium",
  default: undefined as unknown as string,
}) as string | undefined;


const PLAYLIST_LOGOS: Record<string, any> = {
  "ed-todays-top": require("../../assets/streamify/playlist-logos/ed-todays-top.png"),
  "ed-new-music-friday": require("../../assets/streamify/playlist-logos/ed-new-music-friday.png"),
  "ed-global-hits": require("../../assets/streamify/playlist-logos/ed-global-hits.png"),
  "ed-viral-hits": require("../../assets/streamify/playlist-logos/ed-viral-hits.png"),
  "ed-pop-hits": require("../../assets/streamify/playlist-logos/ed-pop-hits.png"),
  "ed-pop-rising": require("../../assets/streamify/playlist-logos/ed-pop-rising.png"),
  "ed-dance-pop": require("../../assets/streamify/playlist-logos/ed-dance-pop.png"),
  "ed-rap-caviar": require("../../assets/streamify/playlist-logos/ed-rap-caviar.png"),
  "ed-most-necessary": require("../../assets/streamify/playlist-logos/ed-most-necessary.png"),
  "ed-beast-mode": require("../../assets/streamify/playlist-logos/ed-beast-mode.png"),
  "ed-viva-latino": require("../../assets/streamify/playlist-logos/ed-viva-latino.png"),
  "ed-baila-reggaeton": require("../../assets/streamify/playlist-logos/ed-baila-reggaeton.png"),
  "ed-top-brasil": require("../../assets/streamify/playlist-logos/ed-top-brasil.png"),
  "ed-asia-rising": require("../../assets/streamify/playlist-logos/ed-asia-rising.png"),
  "ed-afrohouse": require("../../assets/streamify/playlist-logos/ed-afrohouse.png"),
  "ed-rnb-now": require("../../assets/streamify/playlist-logos/ed-rnb-now.png"),
  "ed-dance-hits": require("../../assets/streamify/playlist-logos/ed-dance-hits.png"),
  "ed-fresh-finds": require("../../assets/streamify/playlist-logos/ed-fresh-finds.png"),
  "ed-on-the-rise": require("../../assets/streamify/playlist-logos/ed-on-the-rise.png"),
  "ed-chill-hits": require("../../assets/streamify/playlist-logos/ed-chill-hits.png"),
  "ed-mood-booster": require("../../assets/streamify/playlist-logos/ed-mood-booster.png"),
  "ed-rock-this": require("../../assets/streamify/playlist-logos/ed-rock-this.png"),
};

const PLAYLIST_ALIAS_TO_LOGO_KEY: Record<string, string> = {
  "pl-global-hot-100": "ed-todays-top",
  "pl-new-releases": "ed-new-music-friday",
  "pl-brazil-top-100": "ed-top-brasil",
  "pl-latin-top-100": "ed-viva-latino",
  "pl-viral-songs": "ed-viral-hits",
  "pl-streaming-songs": "ed-pop-rising",
  "global hot 100": "ed-todays-top",
  "today's top hits": "ed-todays-top",
  "new music friday": "ed-new-music-friday",
  "brazil top 100": "ed-top-brasil",
  "top brasil": "ed-top-brasil",
  "latin top 100": "ed-viva-latino",
  "viva latino": "ed-viva-latino",
  "viral songs": "ed-viral-hits",
  "viral hits": "ed-viral-hits",
  "streaming songs": "ed-pop-rising",
  "pop rising": "ed-pop-rising",
};

function getPlaylistLogoSource(item: any) {
  const rawCandidates = [item?.id, item?.playlist_template_id, item?.name]
    .filter(Boolean)
    .map((x: any) => String(x).toLowerCase().trim());

  for (const key of rawCandidates) {
    const direct = PLAYLIST_LOGOS[key];
    if (direct) return direct;
    const alias = PLAYLIST_ALIAS_TO_LOGO_KEY[key];
    if (alias && PLAYLIST_LOGOS[alias]) return PLAYLIST_LOGOS[alias];
  }

  const byName = rawCandidates.find((key: string) => PLAYLIST_ALIAS_TO_LOGO_KEY[key]);
  if (byName) {
    const alias = PLAYLIST_ALIAS_TO_LOGO_KEY[byName];
    if (alias && PLAYLIST_LOGOS[alias]) return PLAYLIST_LOGOS[alias];
  }
  return null;
}

function PlaylistLogoOverlay({ item, size, compact = false }: { item: any; size: number; compact?: boolean }) {
  const logo = getPlaylistLogoSource(item);
  if (!logo) return null;
  return (
    <Image
      source={logo}
      resizeMode="contain"
      style={{
        position: "absolute",
        // SPRINT 0.7 polish: keep the editorial title treatment readable,
        // but smaller so the artist/photo cover remains visible behind it.
        // This is ~20% smaller than the previous 0.74 overlay width.
        left: size * 0.205,
        bottom: compact ? size * 0.11 : size * 0.12,
        width: size * 0.59,
        height: compact ? size * 0.53 : size * 0.56,
        zIndex: 3,
      }}
    />
  );
}


const MARKET_LABELS: Record<string, string> = {
  USA: "Estados Unidos",
  Canada: "Canadá",
  UK: "Reino Unido",
  Brazil: "Brasil",
  "Latin America": "América Latina",
  Europe: "Europa",
  Africa: "África",
  Asia: "Ásia",
  Japan: "Japão",
  "South Korea": "Coreia do Sul",
  Oceania: "Oceania",
};

function marketLabel(m?: string) {
  return m ? (MARKET_LABELS[m] || m) : "—";
}

function pctShare(v: any) {
  const n = Math.max(0, Math.min(100, Math.round(Number(v || 0) * 100)));
  return `${n}%`;
}

function momentumLabel(momentum?: string) {
  if (momentum === "rising") return "Subindo";
  if (momentum === "cooling") return "Esfriando";
  if (momentum === "active") return "Ativo";
  return "Estável";
}

// ============================================================================
// SHARED
// ============================================================================
// Style → linear-gradient angle (in degrees, CSS-style; we approximate via
// LinearGradient start/end coords below)
function _templateGradient(template: any) {
  const style = template?.style || "linear-diag";
  const map: Record<string, { start: { x: number; y: number }; end: { x: number; y: number } }> = {
    "radial":       { start: { x: 0.2, y: 0.2 }, end: { x: 0.9, y: 0.9 } },
    "linear-diag":  { start: { x: 0,   y: 0   }, end: { x: 1,   y: 1   } },
    "linear-vert":  { start: { x: 0.5, y: 0   }, end: { x: 0.5, y: 1   } },
    "split":        { start: { x: 0,   y: 0.5 }, end: { x: 1,   y: 0.5 } },
  };
  return map[style] || map["linear-diag"];
}

function CoverBlock({ b64, imageUrl, color = "#7B3CFF", size = 80, title = "", template }: any) {
  if (b64) return <Image source={{ uri: `data:image/png;base64,${b64}` }} style={{ width: size, height: size, borderRadius: 6, backgroundColor: "#111" }} resizeMode="contain" />;
  const resolvedImageUrl = assetUrl(imageUrl);
  if (resolvedImageUrl) {
    return <Image source={{ uri: resolvedImageUrl }} style={{ width: size, height: size, borderRadius: 6, backgroundColor: "#111" }} resizeMode="contain" />;
  }
  // Cover Art V1 template: render gradient with secondary color overlay shapes.
  if (template && template.primary && template.secondary) {
    const grad = _templateGradient(template);
    const pattern = template.pattern || "dots";
    const showInitial = size >= 60;
    return (
      <View style={{ width: size, height: size, borderRadius: 6, overflow: "hidden", backgroundColor: template.primary }}>
        <LinearGradient
          colors={[template.primary, template.secondary]}
          start={grad.start}
          end={grad.end}
          style={{ position: "absolute", left: 0, top: 0, right: 0, bottom: 0 }}
        />
        {pattern === "dots" && (
          <>
            <View style={{ position: "absolute", top: size * 0.10, left: size * 0.62, width: size * 0.18, height: size * 0.18, borderRadius: size, backgroundColor: "#ffffff33" }} />
            <View style={{ position: "absolute", top: size * 0.55, left: size * 0.18, width: size * 0.14, height: size * 0.14, borderRadius: size, backgroundColor: "#ffffff22" }} />
          </>
        )}
        {pattern === "lines" && (
          <>
            <View style={{ position: "absolute", top: size * 0.20, left: 0, right: 0, height: 2, backgroundColor: "#ffffff33" }} />
            <View style={{ position: "absolute", top: size * 0.55, left: 0, right: 0, height: 2, backgroundColor: "#ffffff22" }} />
            <View style={{ position: "absolute", top: size * 0.78, left: 0, right: 0, height: 2, backgroundColor: "#ffffff22" }} />
          </>
        )}
        {pattern === "blocks" && (
          <>
            <View style={{ position: "absolute", top: -size * 0.15, right: -size * 0.10, width: size * 0.55, height: size * 0.55, backgroundColor: "#ffffff20" }} />
            <View style={{ position: "absolute", bottom: -size * 0.10, left: -size * 0.10, width: size * 0.40, height: size * 0.40, backgroundColor: "#00000033" }} />
          </>
        )}
        {pattern === "blur" && (
          <View style={{ position: "absolute", top: size * 0.25, left: size * 0.25, width: size * 0.55, height: size * 0.55, borderRadius: size, backgroundColor: "#ffffff22" }} />
        )}
        {pattern === "grain" && (
          <>
            <View style={{ position: "absolute", inset: 0 as any, backgroundColor: "#00000022" }} />
            <View style={{ position: "absolute", top: size * 0.35, left: size * 0.35, width: size * 0.30, height: size * 0.30, backgroundColor: "#ffffff15" }} />
          </>
        )}
        {showInitial && (
          <Text style={{ position: "absolute", left: 8, bottom: 4, color: "#ffffffEE", fontFamily: SF_MED, fontSize: size * 0.18, fontWeight: "800" }} numberOfLines={1}>
            {(title || "").toUpperCase().slice(0, 14)}
          </Text>
        )}
      </View>
    );
  }
  // Fallback: solid color + letter
  return (
    <View style={{ width: size, height: size, borderRadius: 6, backgroundColor: color, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <View style={{ position: "absolute", top: -10, left: -10, width: size * 0.7, height: size * 0.7, borderRadius: size, backgroundColor: "#ffffff22" }} />
      <View style={{ position: "absolute", bottom: -15, right: -15, width: size * 0.6, height: size * 0.6, borderRadius: size, backgroundColor: "#00000044" }} />
      <Text style={{ color: "#fff", fontFamily: SF_MED, fontSize: size * 0.36, fontWeight: "900" }}>
        {(title || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}


function PlaylistCoverBlock({ item, size = 158 }: { item: any; size?: number }) {
  // Official Streamify playlist covers are artist/profile-led, not single/album
  // covers. Track/release artwork is reserved for the songs inside the playlist.
  const artistImage = item?.cover_artist_bio_image_url || item?.cover_artist_avatar_url || item?.cover_artist_banner_url;
  const logo = getPlaylistLogoSource(item);
  if (artistImage) {
    return (
      <View style={{ width: size, height: size, borderRadius: 8, overflow: "hidden", backgroundColor: item?.color || "#111" }}>
        <Image
          source={{ uri: assetUrl(artistImage) || artistImage }}
          style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
          resizeMode="cover"
        />
        <LinearGradient
          colors={["#00000010", "#000000A8", "#000000E0"]}
          locations={[0, 0.62, 1]}
          style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
        />
        <PlaylistLogoOverlay item={item} size={size} />
        {!logo && <Text style={S.smfPlOverlayName} numberOfLines={2}>{item?.name}</Text>}
      </View>
    );
  }

  // Player-created/profile image fallback for playlist covers. This should be
  // a profile/bio image supplied by the backend, never track art.
  if (item?.cover_b64) {
    return (
      <View style={{ width: size, height: size, borderRadius: 8, overflow: "hidden", backgroundColor: item?.color || "#111" }}>
        <Image
          source={{ uri: `data:image/png;base64,${item.cover_b64}` }}
          style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
          resizeMode="cover"
        />
        <LinearGradient
          colors={["#00000010", "#000000A8", "#000000E0"]}
          locations={[0, 0.62, 1]}
          style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
        />
        <PlaylistLogoOverlay item={item} size={size} />
        {!logo && <Text style={S.smfPlOverlayName} numberOfLines={2}>{item?.name}</Text>}
      </View>
    );
  }

  return (
    <View style={{ width: size, height: size, borderRadius: 8, overflow: "hidden", backgroundColor: item?.color || "#1DB954", alignItems: "center", justifyContent: "center" }}>
      <LinearGradient
        colors={[item?.color || "#1DB954", "#000000BB"]}
        style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
      />
      <View style={[S.smfPlBlob, { backgroundColor: "#000", opacity: 0.25 }]} />
      <PlaylistLogoOverlay item={item} size={size} compact />
      {!logo && <Text style={S.smfPlOverlayName} numberOfLines={2}>{item?.name}</Text>}
    </View>
  );
}

// Circular artist avatar. Uses uploaded photo if available, falls back to colored letter.
// Now ALSO supports external image URLs (avatar_external_url from the master roster).
function ArtistAvatar({
  b64,
  url,
  color = "#1DB954",
  size = 56,
  name = "",
  textColor = "#000",
}: { b64?: string | null; url?: string | null; color?: string; size?: number; name?: string; textColor?: string }) {
  const [failed, setFailed] = useState(false);
  if (b64) {
    return (
      <Image
        source={{ uri: `data:image/jpeg;base64,${b64}` }}
        style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: "#222" }}
      />
    );
  }
  if (url && !failed && /^https?:\/\//i.test(url)) {
    return (
      <Image
        source={{ uri: url }}
        onError={() => setFailed(true)}
        style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: "#222" }}
      />
    );
  }
  return (
    <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: color, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <Text style={{ color: textColor, fontFamily: SF_MED, fontSize: size * 0.42, fontWeight: "900" }}>
        {(name || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}

function BackBtn({ onPress, tint = "#fff" }: any) {
  return (
    <Pressable testID="app-back" onPress={onPress} style={S.backBtn}>
      <Ionicons name="chevron-back" size={22} color={tint} />
    </Pressable>
  );
}

function MoveArrow({ movement, delta }: { movement?: string; delta?: number }) {
  if (movement === "up") return <Text style={[S.moveArrow, { color: "#1DB954" }]}>↑ {delta || ""}</Text>;
  if (movement === "down") return <Text style={[S.moveArrow, { color: "#FF5C5C" }]}>↓ {delta || ""}</Text>;
  return <Text style={[S.moveArrow, { color: "#888" }]}>=</Text>;
}

function SparkBars({ data, color = "#1DB954", height = 50 }: { data: number[]; color?: string; height?: number }) {
  if (!data.length) return null;
  const max = Math.max(...data, 1);
  return (
    <View style={{ flexDirection: "row", alignItems: "flex-end", gap: 4, height }}>
      {data.map((v, i) => (
        <View key={i} style={{ flex: 1, height: Math.max(4, (v / max) * height), backgroundColor: color, borderRadius: 2, opacity: 0.4 + (i / data.length) * 0.6 }} />
      ))}
    </View>
  );
}

const GENRE_TILE_COLORS: Record<string, string> = {
  Pop: "#E100FF", "R&B": "#7B3CFF", "Hip-Hop": "#FF0050", Rap: "#FF6B35",
  Dance: "#00E5FF", Rock: "#D11A3C", Alternative: "#8B00FF", Latin: "#FA243C",
  Afrobeat: "#FF7A3D", Country: "#FFB400", Electronic: "#00FFA3", Reggaeton: "#FF3D8A",
  Trap: "#1A1A1A", Soul: "#FF6F00", Funk: "#9CFF1A",
};

// ============================================================================
// ROUTE ENTRY
// ============================================================================
export default function StreamifyRoute() {
  const router = useRouter();
  const params = useLocalSearchParams<{ deeplink_artist?: string; tab?: string }>();
  const pathname = usePathname();
  const deeplinkArtist = typeof params.deeplink_artist === "string" ? params.deeplink_artist : undefined;
  const requestedTab = typeof params.tab === "string" ? params.tab : undefined;
  const initialTab = pathname?.includes("streamify-search")
    ? "search"
    : requestedTab === "promote" || requestedTab === "artists" || requestedTab === "search"
      ? requestedTab
      : "home";
  const [aid, setAid] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);

  useEffect(() => {
    (async () => {
      const id = await getArtistId();
      if (!id) return;
      setAid(id);
      const st = await api.getState(id).catch(() => null);
      setState(st);
    })();
  }, []);

  if (!aid) return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;

  return <Streamify aid={aid} state={state} router={router} deeplinkArtist={deeplinkArtist} initialTab={initialTab} />;
}

// ============================================================================
// MAIN APP
// ============================================================================
type StreamifyView =
  | { kind: "tab"; tab: "home" | "search" | "promote" | "artists"; playlist_id?: string }
  | { kind: "artist"; npc_id?: string }
  | { kind: "release"; release_id: string }
  | { kind: "playlist"; playlist_id: string }
  | { kind: "library" }
  | { kind: "top-songs" }
  | { kind: "top-artists" }
  | { kind: "for-artists" }
  | { kind: "edit-profile" }
  | { kind: "artist-pick" }
  | { kind: "publish-clip" };

function Streamify({ aid, state, router, deeplinkArtist, initialTab = "home" }: any) {
  const normalizeTab = (tab: any): "home" | "search" | "promote" | "artists" =>
    tab === "search" || tab === "promote" || tab === "artists" ? tab : "home";
  const [view, setView] = useState<StreamifyView>({ kind: "tab", tab: normalizeTab(initialTab) });
  const [profileRefreshKey, setProfileRefreshKey] = useState(0);
  const go = (v: StreamifyView) => setView(v);
  const goTab = (tab: any, extra: any = {}) => setView({ kind: "tab", tab, ...extra });
  const goPromote = (playlist_id?: string) => setView({ kind: "tab", tab: "promote", playlist_id });
  const bumpRefresh = () => setProfileRefreshKey((k) => k + 1);

  useEffect(() => {
    const nextTab = normalizeTab(initialTab);
    setView((current) => {
      if (current.kind === "tab" && current.tab !== nextTab) return { kind: "tab", tab: nextTab };
      return current;
    });
  }, [initialTab]);

  // Billbowl deeplink → open Streamify artist profile directly.
  // Consumed once via ref-tracked id so we don't re-navigate on every render
  // (which would trap the user in an infinite loop back to the artist page).
  const consumedDeeplinkRef = useRef<string | null>(null);
  useEffect(() => {
    if (deeplinkArtist && consumedDeeplinkRef.current !== deeplinkArtist) {
      consumedDeeplinkRef.current = deeplinkArtist;
      setView({ kind: "artist", npc_id: deeplinkArtist });
    }
  }, [deeplinkArtist]);

  // Fetched once when entering edit/pick/clip flows
  const [profileData, setProfileData] = useState<any>(null);
  const [releasesForPick, setReleasesForPick] = useState<any[]>([]);
  useEffect(() => {
    if (view.kind === "edit-profile" || view.kind === "artist-pick") {
      (async () => {
        const d = await api.worldArtistPage(aid).catch(() => null);
        setProfileData(d);
        if (view.kind === "artist-pick") {
          const list = await api.listReleases(aid).catch(() => []);
          setReleasesForPick((list || []).filter((r: any) => r.status === "released"));
        }
      })();
    }
  }, [view.kind, aid]);

  if (view.kind === "edit-profile") {
    if (!profileData) return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;
    const a = profileData.artist || {};
    return (
      <EditProfileScreen
        aid={aid}
        initial={{
          stage_name: a.stage_name,
          primary_genre: a.primary_genre,
          fans: a.fans || 0,
          monthly_listeners: profileData.monthly_listeners || 0,
          total_streams: profileData.total_streams || 0,
          bio: profileData.bio,
          profile_image_b64: profileData.profile_image_b64,
          banner_image_b64: profileData.banner_image_b64,
          bio_image_b64: profileData.bio_image_b64,
          social_links: profileData.social_links || {},
        }}
        onBack={() => go({ kind: "artist" })}
        onSaved={() => { bumpRefresh(); go({ kind: "artist" }); }}
      />
    );
  }
  if (view.kind === "artist-pick") {
    if (!profileData) return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;
    return (
      <ArtistPickScreen
        aid={aid}
        releases={releasesForPick}
        current={profileData.artist?.artist_pick_release_id || profileData.artist_pick?.id}
        onBack={() => go({ kind: "artist" })}
        onSaved={() => { bumpRefresh(); go({ kind: "artist" }); }}
      />
    );
  }
  if (view.kind === "publish-clip") {
    return (
      <PublishClipScreen
        aid={aid}
        onBack={() => go({ kind: "artist" })}
        onPublished={() => { bumpRefresh(); }}
      />
    );
  }

  if (view.kind === "artist") {
    return <ArtistPage
      aid={aid}
      npc_id={view.npc_id}
      state={state}
      refreshKey={profileRefreshKey}
      onBack={() => goTab("home")}
      onOpenRelease={(rid: string) => go({ kind: "release", release_id: rid })}
      onOpenNpc={(nid?: string) => go({ kind: "artist", npc_id: nid })}
      onOpenForArtists={() => go({ kind: "for-artists" })}
      onOpenEdit={() => go({ kind: "edit-profile" })}
      onOpenPick={() => go({ kind: "artist-pick" })}
      onOpenClip={() => go({ kind: "publish-clip" })}
    />;
  }
  if (view.kind === "release") {
    // Public Streamify release page: listener-facing Spotify-style page.
    // The analytics /release-detail route remains available for Releases/Career.
    return <ReleasePage release_id={view.release_id} state={state} onBack={() => goTab("home")} />;
  }
  if (view.kind === "playlist") {
    return <PlaylistPage aid={aid} playlist_id={view.playlist_id} state={state} onBack={() => goTab("home")} onPitch={() => goPromote(view.playlist_id)} />;
  }
  if (view.kind === "library") {
    return <PlaylistLibraryPage aid={aid} state={state} onBack={() => goTab("home")}
      onOpenPlaylist={(pid: string) => go({ kind: "playlist", playlist_id: pid })} />;
  }
  if (view.kind === "top-songs") {
    return <TopSongsListPage aid={aid} state={state} onBack={() => goTab("home")} />;
  }
  if (view.kind === "top-artists") {
    return <TopArtistsListPage aid={aid} state={state} onBack={() => goTab("home")} onOpenArtist={(nid?: string) => go({ kind: "artist", npc_id: nid })} />;
  }
  if (view.kind === "for-artists") {
    return (
      <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <ForArtistsTab aid={aid} state={state} onBack={() => go({ kind: "artist" })} onOpenArtist={() => go({ kind: "artist" })} />
        </SafeAreaView>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        {view.tab === "home" && <HomeTab aid={aid} state={state} onBack={() => router.back()} go={go} />}
        {view.tab === "search" && <SearchTab aid={aid} state={state} onBack={() => router.back()} go={go} />}
        {view.tab === "promote" && <PromoteTab aid={aid} state={state} onBack={() => router.back()} initialPlaylistId={(view as any).playlist_id} />}
        {view.tab === "artists" && (
          <ArtistPage
            aid={aid}
            state={state}
            asTab
            refreshKey={profileRefreshKey}
            onBack={() => router.back()}
            onOpenRelease={(rid: string) => go({ kind: "release", release_id: rid })}
            onOpenNpc={(nid: string) => go({ kind: "artist", npc_id: nid })}
            onOpenForArtists={() => go({ kind: "for-artists" })}
            onOpenEdit={() => go({ kind: "edit-profile" })}
            onOpenPick={() => go({ kind: "artist-pick" })}
            onOpenClip={() => go({ kind: "publish-clip" })}
          />
        )}

        <View style={S.bottomTabs}>
          {[
            ["home", "home", "Início"],
            ["search", "search", "Buscar"],
            ["promote", "rocket", "Promover"],
            ["artists", "person", "Artist"],
          ].map(([k, ic, l]: any) => (
            <Pressable key={k} testID={`smf-nav-${k}`} onPress={() => goTab(k)} style={S.navBtn}>
              <Ionicons name={view.kind === "tab" && view.tab === k ? ic : `${ic}-outline`} size={22} color={view.kind === "tab" && view.tab === k ? "#fff" : "#888"} />
              <Text style={[S.navLbl, view.kind === "tab" && view.tab === k && { color: "#fff" }]}>{l}</Text>
            </Pressable>
          ))}
        </View>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// HOME TAB
// ============================================================================
async function prewarmStreamifySearch(aid: string) {
  // D4.1: warm Search read models after the consolidated Home is visible.
  // The normal [api slow] gate remains active and will still catch cold misses.
  await Promise.allSettled([
    api.worldPlaylists(aid),
    api.worldTopArtists(aid, 100),
    api.worldTopSongs(aid, 100),
    api.worldNewReleases(aid),
  ]);
}

function HomeTab({ aid, state, onBack, go }: any) {
  const [data, setData] = useState<any>({ playlists: [], top_artists: [], top_songs: [], new_releases: [], trending: null });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const home = await api.worldStreamifyHome(aid);
      setData({
        playlists: home.playlists || [],
        top_artists: home.top_artists || [],
        top_songs: home.top_songs || [],
        new_releases: home.new_releases || [],
        albums: home.albums || [],
        singles: home.singles || [],
        trending: home.trending || null,
      });
      void prewarmStreamifySearch(aid);
    } catch (error) {
      console.warn("Streamify home load failed", error);
      setData({ playlists: [], top_artists: [], top_songs: [], new_releases: [], albums: [], singles: [], trending: null });
    } finally { setLoading(false); }
  }, [aid]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const artist = state?.artist;

  // Split playlists: first 6 → "Feito para você" (curated). Remaining → "Playlists editoriais".
  // This avoids duplicating the same list twice in the Home.
  const madeForYouPlaylists = data.playlists.slice(0, 6);
  const editorialPlaylists = data.playlists.slice(6, 14);

  // Split new_releases by release type — Novos Álbuns vs Novos Singles.
  // PART 7.2 — backend now also returns pre-split `albums`/`singles` arrays
  // with independent fallback windows so neither section starves.
  const newAlbums = (data.albums && data.albums.length ? data.albums : (data.new_releases || []).filter((r: any) => r.release_type === "album" || r.release_type === "ep"));
  const newSingles = (data.singles && data.singles.length ? data.singles : (data.new_releases || []).filter((r: any) => !r.release_type || r.release_type === "single"));

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
      {!loading ? <View testID="streamify-home-ready" style={{ width: 1, height: 1 }} /> : null}
      <View style={S.smfHeader}>
        <BackBtn onPress={onBack} />
        <Text style={S.smfTitle}>Streamify</Text>
        <View style={{ width: 36 }} />
      </View>

      {/* 1) Feito para você (Made For You) */}
      <Pressable testID="smf-section-fy" onPress={() => go({ kind: "library" })} style={S.sectionHeaderRow}>
        <Text style={S.smfSectionInline}>Feito para você</Text>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
          <Text style={S.seeAllT}>Ver tudo</Text>
          <Ionicons name="chevron-forward" size={16} color="#1DB954" />
        </View>
      </Pressable>
      <Text style={S.smfHelper}>Curadoria baseada em {artist?.primary_genre || "seu gênero"} e na sua carreira</Text>
      {loading ? <ActivityIndicator color="#1DB954" style={{ marginTop: 20 }} /> : (
        <FlatList
          data={madeForYouPlaylists}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any) => x.id}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item }: any) => (
            <Pressable testID={`smf-pl-${item.id}`} onPress={() => go({ kind: "playlist", playlist_id: item.id })} style={S.smfPl}>
              <PlaylistCoverBlock item={item} size={158} />
              <Text style={S.smfPlName} numberOfLines={1}>{item.name}</Text>
              <Text style={S.smfPlDesc} numberOfLines={2}>{item.description}</Text>
            </Pressable>
          )}
        />
      )}

      {/* 2) Mais tocadas agora — Streamify activity, not an official chart */}
      <Pressable testID="smf-section-top-songs" onPress={() => go({ kind: "top-songs" })} style={S.sectionHeaderRow}>
        <Text style={S.smfSectionInline}>Mais tocadas agora</Text>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
          <Text style={S.seeAllT}>Ver tudo</Text>
          <Ionicons name="chevron-forward" size={16} color="#1DB954" />
        </View>
      </Pressable>
      {(data.top_songs || []).length === 0 ? (
        <Text style={S.empty}>Sem músicas populares ainda. Lance músicas e avance semanas.</Text>
      ) : (
        <FlatList
          data={(data.top_songs || []).slice(0, 10)}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any, i: number) => `tsg-${i}-${x.title}`}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 12 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item: sg }: any) => (
            <Pressable
              testID={`smf-top-song-${sg.position}`}
              onPress={() => go({ kind: "top-songs" })}
              style={S.topSongHTile}
            >
              <CoverBlock b64={sg.cover_b64} imageUrl={sg.cover_image_url || sg.cover_url || sg.cover_asset} color={sg.cover_color || "#1DB954"} size={110} title={sg.title} template={sg.cover_template} />
              <View style={S.topSongHPosBadge}>
                <Text style={S.topSongHPosT}>#{sg.position}</Text>
              </View>
              <Text style={[S.topSongHTitle, sg.is_player && { color: "#1DB954" }]} numberOfLines={1}>{sg.title}</Text>
              <Text style={S.topSongHArtist} numberOfLines={1}>{sg.artist}</Text>
              <Text style={S.topSongHStreams} numberOfLines={1}>{fmt.num(sg.streams)} streams</Text>
            </Pressable>
          )}
        />
      )}

      {/* 3) Novos Álbuns — horizontal carousel (albums + EPs) */}
      <Text style={S.smfSection}>Novos Álbuns</Text>
      {newAlbums.length === 0 ? (
        <View style={S.placeholderCard}>
          <Ionicons name="albums-outline" size={28} color="#1DB95488" />
          <Text style={S.placeholderT}>Nenhum álbum por aqui ainda.</Text>
        </View>
      ) : (
        <FlatList
          data={newAlbums}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any) => `alb-${x.id}`}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item }: any) => (
            <Pressable
              testID={`smf-new-album-${item.id}`}
              onPress={() => go({ kind: "release", release_id: item.id })}
              style={{ width: 140 }}
            >
              <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color} size={140} title={item.title} template={item.cover_template} />
              <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
              <Text style={S.albumMeta} numberOfLines={1}>{item.artist}</Text>
              <Text style={S.albumMeta} numberOfLines={1}>Semana {item.week}</Text>
            </Pressable>
          )}
        />
      )}

      {/* 4) Novos Singles — horizontal carousel */}
      <Text style={S.smfSection}>Novos Singles</Text>
      {newSingles.length === 0 ? (
        <View style={S.placeholderCard}>
          <Ionicons name="musical-note-outline" size={28} color="#1DB95488" />
          <Text style={S.placeholderT}>Nenhum single por aqui ainda.</Text>
        </View>
      ) : (
        <FlatList
          data={newSingles}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any) => `sng-${x.id}`}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item }: any) => (
            <Pressable
              testID={`smf-new-single-${item.id}`}
              onPress={() => go({ kind: "release", release_id: item.id })}
              style={{ width: 140 }}
            >
              <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color} size={140} title={item.title} template={item.cover_template} />
              <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
              <Text style={S.albumMeta} numberOfLines={1}>{item.artist}</Text>
            </Pressable>
          )}
        />
      )}

      {/* 6) Playlists editoriais (distinct list, no overlap with "Feito para você") */}
      {editorialPlaylists.length > 0 && (
        <>
          <Pressable testID="smf-section-ed" onPress={() => go({ kind: "library" })} style={S.sectionHeaderRow}>
            <Text style={S.smfSectionInline}>Playlists editoriais</Text>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
              <Text style={S.seeAllT}>Ver tudo</Text>
              <Ionicons name="chevron-forward" size={16} color="#1DB954" />
            </View>
          </Pressable>
          <Text style={S.smfHelper}>Curadoria oficial do Streamify</Text>
          <FlatList
            data={editorialPlaylists}
            horizontal showsHorizontalScrollIndicator={false}
            keyExtractor={(x: any) => `ed-${x.id}`}
            contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
            style={{ flexGrow: 0 }}
            renderItem={({ item }: any) => (
              <Pressable onPress={() => go({ kind: "playlist", playlist_id: item.id })} style={S.smfPl}>
                <PlaylistCoverBlock item={item} size={158} />
                <Text style={S.smfPlName} numberOfLines={1}>{item.name}</Text>
                <Text style={S.smfPlDesc} numberOfLines={1}>Editorial · {item.track_count ?? item.tracks?.length ?? 0} faixas</Text>
              </Pressable>
            )}
          />
        </>
      )}

      {/* 7) Top 10 Global Artistas — horizontal carousel (Fans Also Like style) */}
      <Pressable testID="smf-section-top-artists" onPress={() => go({ kind: "top-artists" })} style={S.sectionHeaderRow}>
        <Text style={S.smfSectionInline}>Top 10 Global Artistas</Text>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
          <Text style={S.seeAllT}>Ver tudo</Text>
          <Ionicons name="chevron-forward" size={16} color="#1DB954" />
        </View>
      </Pressable>
      <Text style={S.smfHelper}>Os artistas mais ouvidos do mundo nesta semana</Text>
      {(data.top_artists || []).length === 0 ? (
        <Text style={S.empty}>Sem dados ainda. Avance a semana.</Text>
      ) : (
        <FlatList
          data={(data.top_artists || []).slice(0, 10)}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any) => `ta-${x.position}-${x.name}`}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item: a }: any) => (
            <Pressable
              testID={`smf-top-artist-${a.position}`}
              onPress={() => go({ kind: "artist", npc_id: a.is_player ? undefined : a.npc_id })}
              style={S.topArtistTile}
            >
              <View style={S.topArtistTileAvatarWrap}>
                <ArtistAvatar b64={a.profile_b64} url={a.avatar_external_url || a.bio_image_external_url} color={a.cover_color} size={96} name={a.name} textColor="#fff" />
                <View style={S.topArtistTilePosBadge}>
                  <Text style={S.topArtistTilePosT}>#{a.position}</Text>
                </View>
              </View>
              <Text style={[S.topArtistTileName, a.is_player && { color: "#1DB954" }]} numberOfLines={1}>{a.name}</Text>
              <Text style={S.topArtistTileMeta} numberOfLines={1}>{fmt.num(a.monthly_listeners)} ouvintes</Text>
            </Pressable>
          )}
        />
      )}
    </ScrollView>
  );
}

// ============================================================================
// TOP 100 LISTS (full screens)
// ============================================================================
function TopSongsListPage({ aid, state, onBack }: any) {
  const [songs, setSongs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => { (async () => {
    try {
      const ts = await api.worldTopSongs(aid, 100);
      setSongs(ts.songs || []);
    } finally { setLoading(false); }
  })(); }, [aid]);

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.smfHeader}>
          <BackBtn onPress={onBack} />
          <Text style={S.smfTitle}>100 mais tocadas</Text>
          <View style={{ width: 36 }} />
        </View>
        {loading ? <ActivityIndicator color="#1DB954" style={{ marginTop: 40 }} /> : (
          <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
            {songs.length === 0 ? <Text style={S.empty}>Sem dados ainda. Avance a semana.</Text> : songs.map((sg: any, i: number) => (
              <View key={`s100-${i}-${sg.title}`} style={S.smfTrack}>
                <Text style={[S.smfTrackPos, sg.is_player && { color: "#1DB954" }]}>{sg.position}</Text>
                <CoverBlock b64={sg.cover_b64} imageUrl={sg.cover_image_url || sg.cover_url || sg.cover_asset} color={sg.cover_color || "#1DB954"} size={44} title={sg.title} template={sg.cover_template} />
                <View style={{ flex: 1 }}>
                  <Text style={[S.smfTrackT, sg.is_player && { color: "#1DB954" }]} numberOfLines={1}>{sg.title}</Text>
                  <Text style={S.smfTrackArtist} numberOfLines={1}>{sg.artist}</Text>
                </View>
                <Text style={S.streamsT}>{fmt.num(sg.streams)}</Text>
              </View>
            ))}
          </ScrollView>
        )}
      </SafeAreaView>
    </View>
  );
}

function TopArtistsListPage({ aid, state, onBack, onOpenArtist }: any) {
  const [artists, setArtists] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => { (async () => {
    try {
      const ta = await api.worldTopArtists(aid, 100);
      setArtists(ta.artists || []);
    } finally { setLoading(false); }
  })(); }, [aid]);

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.smfHeader}>
          <BackBtn onPress={onBack} />
          <Text style={S.smfTitle}>100 mais ouvidos</Text>
          <View style={{ width: 36 }} />
        </View>
        {loading ? <ActivityIndicator color="#1DB954" style={{ marginTop: 40 }} /> : (
          <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
            {artists.length === 0 ? <Text style={S.empty}>Sem dados ainda. Avance a semana.</Text> : artists.map((a: any) => (
              <Pressable
                key={`a100-${a.position}-${a.name}`}
                onPress={() => onOpenArtist && onOpenArtist(a.is_player ? undefined : a.npc_id)}
                style={S.topArtistRow}
              >
                <Text style={S.topArtistPos}>{a.position}</Text>
                <ArtistAvatar b64={a.profile_b64} url={a.avatar_external_url || a.bio_image_external_url} color={a.cover_color} size={48} name={a.name} textColor="#fff" />
                <View style={{ flex: 1 }}>
                  <Text style={[S.topArtistName, a.is_player && { color: "#1DB954" }]} numberOfLines={1}>{a.name}</Text>
                  <Text style={S.topArtistMeta} numberOfLines={1}>{fmt.num(a.monthly_listeners)} ouvintes mensais</Text>
                </View>
                <MoveArrow movement={a.movement} delta={a.delta} />
              </Pressable>
            ))}
          </ScrollView>
        )}
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// SEARCH TAB — Sprint 3.0A clean RN tree
// ============================================================================
function SearchArtwork({ item, size = 50, round = false }: any) {
  const [failed, setFailed] = useState(false);
  const b64 = item?.profile_b64 || item?.cover_b64;
  const rawUrl = item?.cover_artist_avatar_url || item?.cover_artist_bio_image_url || item?.cover_artist_banner_url || item?.avatar_external_url || item?.bio_image_external_url || item?.cover_image_url || item?.cover_url || item?.cover_asset;
  const url = rawUrl ? assetUrl(rawUrl) : null;
  const source = b64 ? { uri: `data:image/jpeg;base64,${b64}` } : url && !failed ? { uri: url } : null;
  const label = String(item?.name || item?.title || "?").trim();
  const radiusValue = round ? size / 2 : 10;
  if (source) {
    return (
      <Image
        source={source}
        onError={() => setFailed(true)}
        style={{ width: size, height: size, borderRadius: radiusValue, backgroundColor: "#202020" }}
      />
    );
  }
  return (
    <View style={{ width: size, height: size, borderRadius: radiusValue, backgroundColor: item?.cover_color || item?.color || "#7B3CFF", alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <View style={{ position: "absolute", width: size * 0.8, height: size * 0.8, borderRadius: size, right: -size * 0.25, bottom: -size * 0.25, backgroundColor: "#00000033" }} />
      <Text style={{ color: "#fff", fontFamily: SF_MED, fontSize: Math.max(16, size * 0.36), fontWeight: "900" }}>{label.charAt(0).toUpperCase() || "?"}</Text>
    </View>
  );
}

function SearchSectionTitle({ children }: { children: string }) {
  return <Text style={S.smfSection}>{children}</Text>;
}

function SearchTab({ aid, onBack, go }: any) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "artist" | "song" | "album" | "playlist">("all");
  const [recent, setRecent] = useState<string[]>([]);
  const [data, setData] = useState<any>({ playlists: [], top_artists: [], top_songs: [], new_releases: [], albums: [], singles: [] });
  const [searchArtists, setSearchArtists] = useState<any[]>([]);
  const [searchPlaylists, setSearchPlaylists] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [plRes, taRes, tsRes, nrRes] = await Promise.allSettled([
        api.worldPlaylists(aid),
        api.worldTopArtists(aid, 100),
        api.worldTopSongs(aid, 100),
        api.worldNewReleases(aid),
      ]);
      const pl = plRes.status === "fulfilled" ? plRes.value : { playlists: [] };
      const ta = taRes.status === "fulfilled" ? taRes.value : { artists: [] };
      const ts = tsRes.status === "fulfilled" ? tsRes.value : { songs: [] };
      const nr = nrRes.status === "fulfilled" ? nrRes.value : { items: [], albums: [], singles: [] };
      if (nrRes.status === "rejected") console.warn("Streamify search new releases load failed", nrRes.reason);
      setData({
        playlists: pl.playlists || [],
        top_artists: ta.artists || [],
        top_songs: ts.songs || [],
        new_releases: nr.items || [],
        albums: nr.albums || [],
        singles: nr.singles || [],
      });
      const stored = await storage.getItem(RECENT_SEARCH_KEY, "");
      setRecent(stored ? String(stored).split("|").filter(Boolean).slice(0, 8) : []);
    } finally {
      setLoading(false);
    }
  }, [aid]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  useEffect(() => {
    const term = q.trim();
    if (!term) {
      setSearchArtists([]);
      setSearchPlaylists([]);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const response = await api.worldSearch(aid, term, 25);
        if (!cancelled) {
          setSearchArtists(response.artists || []);
          setSearchPlaylists(response.playlists || []);
        }
      } catch {
        if (!cancelled) {
          setSearchArtists([]);
          setSearchPlaylists([]);
        }
      }
    }, 220);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [q, aid]);

  const commitSearch = async (term: string) => {
    const clean = term.trim();
    if (!clean) return;
    const next = [clean, ...recent.filter((item) => item.toLowerCase() !== clean.toLowerCase())].slice(0, 8);
    setRecent(next);
    await storage.setItem(RECENT_SEARCH_KEY, next.join("|"));
  };

  const clearRecent = async () => {
    setRecent([]);
    await storage.removeItem(RECENT_SEARCH_KEY);
  };

  const query = q.trim().toLowerCase();
  const releasePool = [...(data.albums || []), ...(data.singles || []), ...(data.new_releases || [])];
  const songs = query ? (data.top_songs || []).filter((song: any) => String(song.title || "").toLowerCase().includes(query) || String(song.artist || "").toLowerCase().includes(query)) : [];
  const albums = query ? releasePool.filter((release: any) => String(release.title || "").toLowerCase().includes(query) || String(release.artist || "").toLowerCase().includes(query)).filter((release: any, index: number, rows: any[]) => rows.findIndex((row: any) => row.id === release.id) === index) : [];
  const playlists = query ? [...searchPlaylists, ...(data.playlists || []).filter((playlist: any) => String(playlist.name || "").toLowerCase().includes(query) && !searchPlaylists.some((row: any) => row.id === playlist.id))] : [];
  const show = (kind: string) => filter === "all" || filter === kind;
  const hasResults = (show("artist") && searchArtists.length > 0) || (show("song") && songs.length > 0) || (show("album") && albums.length > 0) || (show("playlist") && playlists.length > 0);

  return (
    <ScrollView testID="streamify-search-ready" contentContainerStyle={{ paddingBottom: 140 }} keyboardShouldPersistTaps="handled">
      {!loading ? <View testID="streamify-search-data-ready" style={{ width: 1, height: 1 }} /> : null}
      <View style={S.smfHeader}>
        <BackBtn onPress={onBack} />
        <Text style={S.smfTitle}>Buscar</Text>
        <View style={{ width: 36 }} />
      </View>

      <View style={S.searchBar}>
        <Ionicons name="search" size={18} color="#444" />
        <TextInput
          testID="smf-search-input"
          placeholder="Artistas, músicas, álbuns, playlists"
          placeholderTextColor="#666"
          value={q}
          onChangeText={setQ}
          onSubmitEditing={() => commitSearch(q)}
          style={{ flex: 1, color: "#000", fontFamily: SF }}
        />
        {q.length > 0 ? (
          <Pressable testID="smf-search-clear" onPress={() => setQ("")}>
            <Ionicons name="close-circle" size={18} color="#666" />
          </Pressable>
        ) : null}
      </View>

      <FlatList
        data={[{ id: "all", label: "Tudo" }, { id: "artist", label: "Artista" }, { id: "song", label: "Música" }, { id: "album", label: "Álbum" }, { id: "playlist", label: "Playlist" }]}
        horizontal
        showsHorizontalScrollIndicator={false}
        keyExtractor={(item) => item.id}
        contentContainerStyle={{ paddingHorizontal: 16, gap: 8, paddingVertical: 12 }}
        style={{ flexGrow: 0 }}
        renderItem={({ item }) => {
          const active = filter === item.id;
          return (
            <Pressable testID={`smf-filter-${item.id}`} onPress={() => setFilter(item.id as any)} style={[S.filterChip, active && { backgroundColor: "#1DB954", borderColor: "#1DB954" }]}>
              <Text style={[S.filterChipT, active && { color: "#000" }]}>{item.label}</Text>
            </Pressable>
          );
        }}
      />

      {loading ? <ActivityIndicator color="#1DB954" style={{ marginTop: 28 }} /> : null}

      {query ? (
        <View testID="streamify-search-results">
          {show("artist") && searchArtists.length > 0 ? (
            <View>
              <SearchSectionTitle>Artistas</SearchSectionTitle>
              {searchArtists.map((artist: any, index: number) => (
                <Pressable key={`artist-${artist.npc_id || artist.id || index}`} testID={`smf-res-artist-${index}`} onPress={() => { commitSearch(artist.name || ""); go({ kind: "artist", npc_id: artist.is_player ? undefined : artist.npc_id }); }} style={S.smfTrack}>
                  <SearchArtwork item={artist} size={50} round />
                  <View style={{ flex: 1 }}>
                    <Text style={[S.smfTrackT, artist.is_player && { color: "#1DB954" }]} numberOfLines={1}>{artist.name}</Text>
                    <Text style={S.smfTrackArtist} numberOfLines={1}>{artist.is_player ? "Você" : "Artista"}{artist.main_genre ? ` · ${artist.main_genre}` : ""}{Number(artist.monthly_listeners || 0) > 0 ? ` · ${fmt.num(artist.monthly_listeners)} ouvintes` : ""}</Text>
                  </View>
                </Pressable>
              ))}
            </View>
          ) : null}

          {show("song") && songs.length > 0 ? (
            <View>
              <SearchSectionTitle>Músicas</SearchSectionTitle>
              {songs.map((song: any, index: number) => (
                <View key={`song-${song.id || song.position || index}`} style={S.smfTrack}>
                  <SearchArtwork item={song} size={50} />
                  <View style={{ flex: 1 }}>
                    <Text style={[S.smfTrackT, song.is_player && { color: "#1DB954" }]} numberOfLines={1}>{song.title}</Text>
                    <Text style={S.smfTrackArtist} numberOfLines={1}>{`Música · ${song.artist || "Unknown"}`}</Text>
                  </View>
                  <Text style={S.streamsT}>{`#${song.position || "—"}`}</Text>
                </View>
              ))}
            </View>
          ) : null}

          {show("album") && albums.length > 0 ? (
            <View>
              <SearchSectionTitle>Álbuns e projetos</SearchSectionTitle>
              {albums.map((release: any, index: number) => (
                <Pressable key={`release-${release.id || index}`} onPress={() => go({ kind: "release", release_id: release.id })} style={S.smfTrack}>
                  <SearchArtwork item={release} size={50} />
                  <View style={{ flex: 1 }}>
                    <Text style={[S.smfTrackT, release.is_player && { color: "#1DB954" }]} numberOfLines={1}>{release.title}</Text>
                    <Text style={S.smfTrackArtist} numberOfLines={1}>{`${String(release.release_type || "release").toUpperCase()} · ${release.artist || "Unknown"}`}</Text>
                  </View>
                </Pressable>
              ))}
            </View>
          ) : null}

          {show("playlist") && playlists.length > 0 ? (
            <View>
              <SearchSectionTitle>Playlists</SearchSectionTitle>
              {playlists.map((p: any, index: number) => (
                <Pressable key={`playlist-${p.id || index}`} onPress={() => { commitSearch(p.name || ""); go({ kind: "playlist", playlist_id: p.id }); }} style={S.smfTrack}>
                  <SearchArtwork item={{ ...p, title: p.name }} size={50} />
                  <View style={{ flex: 1 }}>
                    <Text style={S.smfTrackT} numberOfLines={1}>{p.name}</Text>
                    <Text style={S.smfTrackArtist}>{`Playlist · ${p.track_count ?? p.tracks?.length ?? 0} faixas`}</Text>
                  </View>
                </Pressable>
              ))}
            </View>
          ) : null}

          {!loading && !hasResults ? (
            <View style={{ alignItems: "center", paddingHorizontal: 30, paddingVertical: 46 }}>
              <Ionicons name="search-outline" size={34} color="#555" />
              <Text style={[S.smfTrackT, { marginTop: 12 }]}>Nenhum resultado encontrado</Text>
              <Text style={[S.smfTrackArtist, { textAlign: "center", marginTop: 5 }]}>Tente outro artista, música, projeto ou playlist.</Text>
            </View>
          ) : null}
        </View>
      ) : (
        <View testID="streamify-search-discovery">
          {recent.length > 0 ? (
            <View>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                <SearchSectionTitle>Buscas recentes</SearchSectionTitle>
                <Pressable onPress={clearRecent} style={{ paddingRight: 16 }}><Text style={S.clearT}>Limpar</Text></Pressable>
              </View>
              {recent.map((term, index) => (
                <Pressable key={`recent-${index}-${term}`} testID={`smf-recent-${index}`} onPress={() => setQ(term)} style={S.recentRow}>
                  <Ionicons name="time-outline" size={18} color="#888" />
                  <Text style={S.recentT}>{term}</Text>
                </Pressable>
              ))}
            </View>
          ) : null}

          <SearchSectionTitle>Buscas em alta</SearchSectionTitle>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, paddingHorizontal: 16 }}>
            {(data.top_artists || []).slice(0, 6).map((artist: any, index: number) => (
              <Pressable key={`trend-${artist.npc_id || artist.position || index}`} testID={`smf-trending-${index}`} onPress={() => setQ(artist.name || "")} style={S.trendingPill}>
                <Ionicons name="trending-up" size={14} color="#1DB954" style={{ marginRight: 6 }} />
                <Text style={S.trendingPillT}>{artist.name}</Text>
              </Pressable>
            ))}
          </View>

          <SearchSectionTitle>Artistas mais ouvidos</SearchSectionTitle>
          <FlatList
            data={(data.top_artists || []).slice(0, 8)}
            horizontal
            showsHorizontalScrollIndicator={false}
            keyExtractor={(item: any, index) => String(item.npc_id || item.position || index)}
            contentContainerStyle={{ paddingHorizontal: 16, gap: 12 }}
            style={{ flexGrow: 0 }}
            renderItem={({ item }: any) => (
              <Pressable onPress={() => go({ kind: "artist", npc_id: item.is_player ? undefined : item.npc_id })} style={S.artistCard}>
                <SearchArtwork item={item} size={80} round />
                <Text style={[S.artistCardName, item.is_player && { color: "#1DB954" }]} numberOfLines={1}>{item.name}</Text>
                <Text style={S.artistCardMeta}>{`#${item.position || "—"}`}</Text>
              </Pressable>
            )}
          />

          <SearchSectionTitle>Músicas mais tocadas</SearchSectionTitle>
          {(data.top_songs || []).slice(0, 6).map((song: any, index: number) => (
            <View key={`top-song-${song.id || song.position || index}`} style={S.smfTrack}>
              <Text style={[S.smfTrackPos, song.is_player && { color: "#1DB954" }]}>{song.position}</Text>
              <SearchArtwork item={song} size={42} />
              <View style={{ flex: 1 }}>
                <Text style={[S.smfTrackT, song.is_player && { color: "#1DB954" }]} numberOfLines={1}>{song.title}</Text>
                <Text style={S.smfTrackArtist} numberOfLines={1}>{song.artist}</Text>
              </View>
            </View>
          ))}

          <SearchSectionTitle>Álbuns em alta</SearchSectionTitle>
          <FlatList
            data={((data.albums || []).length ? data.albums : data.new_releases || []).slice(0, 8)}
            horizontal
            showsHorizontalScrollIndicator={false}
            keyExtractor={(item: any, index) => String(item.id || index)}
            contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
            style={{ flexGrow: 0 }}
            renderItem={({ item }: any) => (
              <Pressable onPress={() => item.id && go({ kind: "release", release_id: item.id })} style={{ width: 130 }}>
                <SearchArtwork item={item} size={130} />
                <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
                <Text style={S.albumMeta} numberOfLines={1}>{item.artist}</Text>
              </Pressable>
            )}
          />

          <SearchSectionTitle>Playlists em alta</SearchSectionTitle>
          <FlatList
            data={(data.playlists || []).slice(0, 8)}
            horizontal
            showsHorizontalScrollIndicator={false}
            keyExtractor={(item: any, index) => String(item.id || index)}
            contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
            style={{ flexGrow: 0 }}
            renderItem={({ item }: any) => (
              <Pressable onPress={() => go({ kind: "playlist", playlist_id: item.id })} style={{ width: 130 }}>
                <SearchArtwork item={{ ...item, title: item.name }} size={130} />
                <Text style={S.albumName} numberOfLines={1}>{item.name}</Text>
              </Pressable>
            )}
          />

          <SearchSectionTitle>Navegar por gênero</SearchSectionTitle>
          <View style={S.genreGrid}>
            {GENRES.map((genre) => (
              <Pressable key={genre} testID={`smf-genre-${genre}`} onPress={() => setQ(genre)} style={[S.genreTile, { backgroundColor: GENRE_TILE_COLORS[genre] || "#7B3CFF" }]}>
                <Text style={S.genreT}>{genre}</Text>
                <View style={S.genreImg}>
                  <Ionicons name="musical-notes" size={32} color="#ffffff44" />
                </View>
              </Pressable>
            ))}
          </View>
        </View>
      )}
    </ScrollView>
  );
}


// ============================================================================
// PROMOTE TAB
// ============================================================================
function PromoteTab({ aid, onBack, initialPlaylistId }: any) {
  const [editorials, setEditorials] = useState<any[]>([]);
  const [releases, setReleases] = useState<any[]>([]);
  const [pitches, setPitches] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedRelease, setSelectedRelease] = useState<any | null>(null);
  const [submitting, setSubmitting] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async (releaseId?: string) => {
    setLoading(true);
    try {
      const [rs, pr, pi] = await Promise.all([
        api.listReleases(aid),
        api.worldPromotions(aid),
        api.worldPromoteInfo(aid, releaseId),
      ]);
      const nextPlaylists = pi.playlists || [];
      setEditorials(initialPlaylistId ? [...nextPlaylists].sort((a: any, b: any) => (a.id === initialPlaylistId ? -1 : b.id === initialPlaylistId ? 1 : 0)) : nextPlaylists);
      const released = (rs || []).filter((r: any) => r.status === "released");
      setReleases(released);
      if (!releaseId && released[0]) setSelectedRelease(released[0]);
      setPitches(pr.pitches || []);
    } finally { setLoading(false); }
  }, [aid, initialPlaylistId]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const onSelectRelease = async (r: any) => {
    setSelectedRelease(r);
    await load(r.id);
  };

  const submitPitch = async (pl: any) => {
    if (!selectedRelease) { setMsg("Selecione um lançamento."); return; }
    setSubmitting(pl.id); setMsg(null);
    try {
      await api.worldPromote(aid, selectedRelease.id, pl.id);
      setMsg(`Pitch enviado para ${pl.name}!`);
      await load(selectedRelease.id);
    } catch (e: any) {
      setMsg(e.message || "Erro ao enviar pitch.");
    } finally {
      setSubmitting(null);
    }
  };

  if (loading) return <ActivityIndicator color="#1DB954" style={{ marginTop: 60 }} />;

  return (
    <ScrollView testID="streamify-promote-ready" contentContainerStyle={{ paddingBottom: 140 }}>
      <View style={S.smfHeader}>
        <BackBtn onPress={onBack} />
        <Text style={S.smfTitle}>Promover</Text>
        <View style={{ width: 36 }} />
      </View>

      <Text style={S.smfSection}>Escolha o lançamento</Text>
      {releases.length === 0 ? (
        <Text style={S.empty}>Você ainda não tem lançamentos. Solte uma faixa primeiro.</Text>
      ) : (
        <FlatList
          data={releases}
          horizontal showsHorizontalScrollIndicator={false}
          keyExtractor={(x: any) => x.id}
          contentContainerStyle={{ paddingHorizontal: 16, gap: 12 }}
          style={{ flexGrow: 0 }}
          renderItem={({ item }: any) => (
            <Pressable
              testID={`smf-release-${item.id}`}
              onPress={() => onSelectRelease(item)}
              style={[S.releaseChip, selectedRelease?.id === item.id && { borderColor: "#1DB954", backgroundColor: "#1DB95422" }]}
            >
              <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color || "#1DB954"} size={48} title={item.title} template={item.cover_template} />
              <View style={{ flex: 1 }}>
                <Text style={S.releaseChipT} numberOfLines={1}>{item.title}</Text>
                <Text style={S.releaseChipS}>{item.release_type?.toUpperCase()} · {fmt.num(item.total_streams || 0)}</Text>
              </View>
            </Pressable>
          )}
        />
      )}

      {msg && (
        <View style={S.msgBar}>
          <Text style={S.msgT}>{msg}</Text>
        </View>
      )}

      <Text style={S.smfSection}>Playlists editoriais</Text>
      <Text style={S.smfHelper}>Pitch pago para consideração editorial. Curadoria orgânica continua gratuita. Pagamento adiantado; entrada não é garantida. Resultado em 1 semana.</Text>
      {editorials.map((pl) => {
        const already = pitches.find((p) => p.playlist_id === pl.id && p.release_id === selectedRelease?.id && p.status === "pending");
        const chancePct = Math.round((pl.chance || 0) * 100);
        return (
          <View key={pl.id} style={S.editorialCard}>
            <View style={S.editorialCardHead}>
              <View style={[S.editorialCover, { backgroundColor: pl.color }]}>
                <Ionicons name="musical-notes" size={26} color="#fff" />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={S.editorialName}>{pl.name}</Text>
                <Text style={S.editorialDesc} numberOfLines={2}>{pl.description}</Text>
                <Text style={S.editorialMeta}>{fmt.num(pl.followers)} seguidores · Alcance {fmt.num(pl.reach)}</Text>
              </View>
            </View>
            <View style={S.editorialChips}>
              {(pl.genres || []).map((g: string) => (
                <View key={g} style={[S.gChip, { borderColor: pl.color }]}>
                  <Text style={[S.gChipT, { color: pl.color }]}>{g}</Text>
                </View>
              ))}
              <View style={S.gChip}><Text style={S.gChipT}>{pl.curator}</Text></View>
            </View>
            <View style={S.editorialStats}>
              <View style={S.statCol}><Text style={S.statColL}>Custo</Text><Text style={S.statColV}>{fmt.money(pl.cost)}</Text></View>
              <View style={S.statCol}><Text style={S.statColL}>Chance</Text><Text style={[S.statColV, { color: chancePct >= 40 ? "#1DB954" : chancePct >= 20 ? "#FFB400" : "#FF5C5C" }]}>{chancePct}%</Text></View>
              <View style={S.statCol}><Text style={S.statColL}>Dificuldade</Text><Text style={S.statColV}>{pl.difficulty_label || pl.difficulty}</Text></View>
              <View style={S.statCol}><Text style={S.statColL}>Espera</Text><Text style={S.statColV}>{pl.waiting_weeks}sem</Text></View>
            </View>
            {/* V1 hotfix: fit/competition/selectivity chips explain the chance. */}
            {(pl.genre_fit != null || pl.npc_competition != null || pl.selectivity != null) && (
              <View style={S.editorialChips} testID={`smf-pitch-meta-${pl.id}`}>
                {pl.genre_fit != null && (
                  <View style={[S.gChip, { borderColor: pl.genre_fit >= 0.85 ? "#1DB954" : pl.genre_fit >= 0.5 ? "#FFB400" : "#FF5C5C" }]}>
                    <Text style={[S.gChipT, { color: pl.genre_fit >= 0.85 ? "#1DB954" : pl.genre_fit >= 0.5 ? "#FFB400" : "#FF5C5C" }]}>
                      Fit: {pl.genre_fit >= 0.85 ? "Alto" : pl.genre_fit >= 0.5 ? "Médio" : "Baixo"}
                    </Text>
                  </View>
                )}
                {pl.npc_competition != null && (
                  <View style={[S.gChip, { borderColor: pl.npc_competition >= 0.6 ? "#FF5C5C" : pl.npc_competition >= 0.3 ? "#FFB400" : "#9aa3ab" }]}>
                    <Text style={[S.gChipT, { color: pl.npc_competition >= 0.6 ? "#FF5C5C" : pl.npc_competition >= 0.3 ? "#FFB400" : "#9aa3ab" }]}>
                      Concorrência: {pl.npc_competition >= 0.6 ? "Alta" : pl.npc_competition >= 0.3 ? "Média" : "Baixa"}
                    </Text>
                  </View>
                )}
                {pl.selectivity != null && (
                  <View style={[S.gChip, { borderColor: pl.selectivity >= 0.6 ? "#FF5C5C" : pl.selectivity >= 0.3 ? "#FFB400" : "#9aa3ab" }]}>
                    <Text style={[S.gChipT, { color: pl.selectivity >= 0.6 ? "#FF5C5C" : pl.selectivity >= 0.3 ? "#FFB400" : "#9aa3ab" }]}>
                      Seletividade: {pl.selectivity >= 0.6 ? "Alta" : pl.selectivity >= 0.3 ? "Média" : "Baixa"}
                    </Text>
                  </View>
                )}
                {pl.playlist_rotation && (
                  <View style={[S.gChip, { borderColor: "#1DB954" }]}>
                    <Text style={[S.gChipT, { color: "#1DB954" }]}>Rotação: {pl.playlist_rotation}</Text>
                  </View>
                )}
                {pl.open_slots != null && (
                  <View style={S.gChip}>
                    <Text style={S.gChipT}>Vagas: ~{pl.open_slots}/sem</Text>
                  </View>
                )}
              </View>
            )}
            {Array.isArray(pl.reasons) && pl.reasons.length > 0 && (
              <View style={{ paddingHorizontal: 14, paddingBottom: 4 }} testID={`smf-pitch-reasons-${pl.id}`}>
                {pl.reasons.slice(0, 3).map((reason: string, i: number) => (
                  <Text key={i} style={{ color: "#9aa3ab", fontSize: 12, fontFamily: SF_MED, marginBottom: 2 }}>
                    • {reason}
                  </Text>
                ))}
              </View>
            )}
            <View style={S.editorialStats}>
              <View style={S.statCol}><Text style={S.statColL}>Streams esperados</Text><Text style={S.statColV}>{fmt.num(pl.expected_streams_low)}–{fmt.num(pl.expected_streams_high)}</Text></View>
              <View style={S.statCol}><Text style={S.statColL}>Followers</Text><Text style={S.statColV}>+{fmt.num(pl.expected_followers)}</Text></View>
            </View>
            <Pressable
              testID={`smf-pitch-${pl.id}`}
              disabled={!selectedRelease || submitting === pl.id || !!already}
              onPress={() => submitPitch(pl)}
              style={[S.pitchBtnBig, (submitting === pl.id || !!already) && { opacity: 0.5 }]}
            >
              {submitting === pl.id ? <ActivityIndicator color="#000" size="small" /> :
                already ? <Text style={S.pitchBtnT}>Já enviado</Text> :
                <Text style={S.pitchBtnT}>Enviar pitch · {fmt.money(pl.cost)}</Text>}
            </Pressable>
          </View>
        );
      })}

      <Text style={S.smfSection}>Suas submissões</Text>
      {pitches.length === 0 ? (
        <Text style={S.empty}>Nenhum pitch ainda.</Text>
      ) : pitches.map((p) => (
        <View key={p.id} style={S.pitchCard}>
          <View style={[S.editorialCover, { backgroundColor: p.playlist_color, width: 44, height: 44 }]}>
            <Ionicons name="musical-notes" size={18} color="#fff" />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={S.pitchCardT}>{p.playlist_name}</Text>
            <Text style={S.pitchCardS}>{p.release_title} · sem {p.pitched_week}</Text>
            {p.status === "accepted" && <Text style={[S.pitchStatus, { color: "#1DB954" }]}>✓ Aceito — +{fmt.num(p.streams_boost)} streams iniciais · {p.placement_duration_weeks || 1}sem gerando impacto</Text>}
            {p.status === "rejected" && <Text style={[S.pitchStatus, { color: "#FF5C5C" }]}>✗ Rejeitado</Text>}
            {p.status === "pending" && <Text style={[S.pitchStatus, { color: "#FFB400" }]}>⏳ Pendente · {Math.round((p.chance || 0) * 100)}% chance · disputa editorial</Text>}
          </View>
          <Text style={S.pitchCost}>{fmt.money(p.cost)}</Text>
        </View>
      ))}
    </ScrollView>
  );
}

// ============================================================================
// FOR ARTISTS TAB
// ============================================================================
function ForArtistsTab({ aid, state, onBack, onOpenArtist }: any) {
  const [data, setData] = useState<any>(null);
  const load = useCallback(async () => {
    const a = await api.worldForArtists(aid).catch(() => null);
    setData(a);
  }, [aid]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  if (!data) return <ActivityIndicator color="#1DB954" style={{ marginTop: 60 }} />;
  const artist = state?.artist;
  const growthVals = (data.growth || []).map((g: any) => g.streams);
  const regionalSummary = data.regional_summary || {};
  const marketRows = data.market_breakdown || [];
  const topMarkets = (data.top_markets || marketRows || []).slice(0, 6);
  const marketInsights = data.market_insights || [];
  const releaseMarkets = data.release_market_performance || data.latest_releases || [];
  const maxMarketStreams = Math.max(1, ...marketRows.map((m: any) => Number(m.total_streams || m.weekly_streams || 0)));

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
      <View style={S.smfHeader}>
        <BackBtn onPress={onBack} />
        <View style={{ alignItems: "center" }}>
          <Text style={S.smfTitle}>For Artists</Text>
          <Text style={S.smfTitleSub}>{artist?.stage_name}</Text>
        </View>
        <Pressable onPress={onOpenArtist}>
          <Ionicons name="person-circle" size={28} color="#1DB954" />
        </Pressable>
      </View>

      <View style={[S.bigStat, { backgroundColor: "#1DB954" }]}>
        <Text style={S.bigStatLbl}>OUVINTES MENSAIS</Text>
        <Text style={S.bigStatVal}>{fmt.num(data.monthly_listeners)}</Text>
        <SparkBars data={growthVals.length ? growthVals : [0]} color="#000" height={40} />
      </View>

      <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 16, marginTop: 12 }}>
        <Mini label="Diário" value={fmt.num(data.daily_streams)} color="#1DB954" />
        <Mini label="Semanal" value={fmt.num(data.weekly_streams)} color="#1DB954" />
        <Mini label="Total" value={fmt.num(data.total_streams)} color="#1DB954" />
      </View>
      <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 16, marginTop: 10 }}>
        <Mini label="Seguidores" value={fmt.num(data.followers)} color="#1DB954" />
        <Mini label="Releases" value={String((data.latest_releases || []).length)} color="#1DB954" />
        <Mini label="Playlists" value={String((data.playlist_placements || []).length)} color="#1DB954" />
      </View>

      <View style={S.marketHeroCard} testID="for-artists-regional-summary">
        <View style={{ flex: 1 }}>
          <Text style={S.marketHeroKicker}>Mercado principal</Text>
          <Text style={S.marketHeroTitle}>{regionalSummary.primary_market_label || marketLabel(regionalSummary.primary_market)}</Text>
          <Text style={S.marketHeroBody}>Baseado em streams, ouvintes e popularidade regional do seu catálogo.</Text>
        </View>
        <View style={S.marketHeroSide}>
          <Text style={S.marketHeroNum}>{regionalSummary.active_markets || 0}</Text>
          <Text style={S.marketHeroSmall}>mercados ativos</Text>
        </View>
      </View>

      {topMarkets.length > 0 && (
        <View style={S.marketTopStrip}>
          {topMarkets.slice(0, 3).map((m: any) => (
            <View key={m.market} style={S.marketTopChip}>
              <Text style={S.marketTopName}>{marketLabel(m.market)}</Text>
              <Text style={S.marketTopMeta}>{pctShare(m.share)} dos streams</Text>
            </View>
          ))}
        </View>
      )}

      {growthVals.length > 0 && (
        <View style={S.graphCard}>
          <Text style={S.graphT}>Crescimento (últimas {growthVals.length} semanas)</Text>
          <SparkBars data={growthVals} color="#1DB954" height={80} />
          <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 6 }}>
            <Text style={S.graphM}>Semana {data.growth[0]?.week || 1}</Text>
            <Text style={S.graphM}>Semana {data.growth[growthVals.length - 1]?.week || data.week}</Text>
          </View>
        </View>
      )}

      <Text style={S.smfSection}>Top músicas</Text>
      {(data.top_songs || []).map((sg: any, i: number) => (
        <View key={i} style={S.smfTrack}>
          <Text style={S.smfTrackPos}>{i + 1}</Text>
          <View style={[S.smfTrackArt, { backgroundColor: "#1DB954" }]}>
            <Ionicons name="musical-note" size={18} color="#fff" />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={S.smfTrackT}>{sg.title}</Text>
            <Text style={S.smfTrackArtist}>{sg.release}</Text>
          </View>
          <Text style={S.streamsT}>{fmt.num(sg.streams)}</Text>
        </View>
      ))}

      <Text style={S.smfSection}>Mercados</Text>
      {marketRows.length === 0 ? (
        <Text style={S.empty}>Ainda não há dados regionais suficientes. Lance músicas e avance semanas para revelar seus mercados.</Text>
      ) : marketRows.slice(0, 8).map((m: any) => (
        <View key={m.market} style={S.marketRow} testID={`for-artists-market-${m.market}`}>
          <View style={{ flex: 1 }}>
            <View style={S.marketRowTop}>
              <Text style={S.marketName}>#{m.rank} {m.label || marketLabel(m.market)}</Text>
              <Text style={S.marketShare}>{pctShare(m.share)}</Text>
            </View>
            <View style={S.marketBar}><View style={[S.marketBarFill, { width: `${Math.max(4, Math.min(100, (Number(m.total_streams || m.weekly_streams || 0) / maxMarketStreams) * 100))}%` }]} /></View>
            <Text style={S.marketMeta}>{fmt.num(m.listeners || 0)} ouvintes · {momentumLabel(m.momentum)}{m.weekly_streams ? ` · ${fmt.num(m.weekly_streams)} esta semana` : ""}</Text>
          </View>
          <Text style={S.marketStreams}>{fmt.num(m.total_streams || 0)}</Text>
        </View>
      ))}

      {marketInsights.length > 0 && (
        <>
          <Text style={S.smfSection}>Insights regionais</Text>
          <View style={S.insightWrap}>
            {marketInsights.map((ins: any, i: number) => (
              <View key={`${ins.kind}-${i}`} style={S.insightCard}>
                <Text style={S.insightTitle}>{ins.title}</Text>
                <Text style={S.insightBody}>{ins.body}</Text>
              </View>
            ))}
          </View>
        </>
      )}

      <Text style={S.smfSection}>Países aproximados</Text>
      {(data.countries || []).slice(0, 8).map((c: any) => (
        <View key={c.country} style={S.brk}>
          <Text style={S.brkL}>{c.country}<Text style={{ color: "#666", fontSize: 11 }}>  ({c.market_label || marketLabel(c.region)})</Text></Text>
          <Text style={S.brkV}>{fmt.num(c.streams)}</Text>
        </View>
      ))}
      <Text style={S.sectionHint}>Os países são uma leitura aproximada dos mercados oficiais, não charts regionais.</Text>

      <Text style={S.smfSection}>Plataformas</Text>
      {Object.entries(data.platform_breakdown || {}).map(([p, v]: any) => (
        <View key={p} style={S.brk}>
          <Text style={S.brkL}>{p}</Text>
          <Text style={S.brkV}>{fmt.num(v)}</Text>
        </View>
      ))}

      <Text style={S.smfSection}>Demografia</Text>
      <View style={S.demoBox}>
        <Text style={S.demoSub}>Idade</Text>
        {(data.demographics?.age || []).map((a: any) => (
          <View key={a.label} style={S.demoRow}>
            <Text style={S.demoL}>{a.label}</Text>
            <View style={S.demoBar}><View style={[S.demoFill, { width: `${a.pct}%` }]} /></View>
            <Text style={S.demoV}>{a.pct}%</Text>
          </View>
        ))}
        <Text style={[S.demoSub, { marginTop: 14 }]}>Gênero</Text>
        {(data.demographics?.gender || []).map((g: any) => (
          <View key={g.label} style={S.demoRow}>
            <Text style={S.demoL}>{g.label}</Text>
            <View style={S.demoBar}><View style={[S.demoFill, { width: `${g.pct}%` }]} /></View>
            <Text style={S.demoV}>{g.pct}%</Text>
          </View>
        ))}
      </View>

      <Text style={S.smfSection}>Playlists em que você está</Text>
      {(data.playlist_placements || []).length === 0 ? (
        <Text style={S.empty}>Nenhuma playlist aceita ainda. Tente Promote.</Text>
      ) : (data.playlist_placements || []).map((p: any, i: number) => (
        <View key={i} style={S.brk}>
          <View style={{ flex: 1 }}>
            <Text style={S.brkL}>{p.playlist}</Text>
            <Text style={{ color: "#888", fontSize: 11, fontFamily: SF }}>{p.release} · sem {p.week}</Text>
            {p.current_stream_impact > 0 && (
              <Text style={{ color: "#1DB954", fontSize: 11, fontFamily: SF_MED }}>impacto atual +{fmt.num(p.current_stream_impact)} streams/sem</Text>
            )}
          </View>
          <Text style={[S.brkV, { color: "#1DB954" }]}>+{fmt.num(p.boost)}</Text>
        </View>
      ))}

      <Text style={S.smfSection}>Performance por lançamento</Text>
      {(releaseMarkets || []).slice(0, 5).map((r: any) => (
        <View key={`market-${r.id}`} style={S.releaseMarketCard}>
          <CoverBlock b64={r.cover_b64} imageUrl={r.cover_image_url || r.cover_url || r.cover_asset} color={r.cover_color} size={52} title={r.title} template={r.cover_template} />
          <View style={{ flex: 1 }}>
            <Text style={S.releaseMarketTitle} numberOfLines={1}>{r.title}</Text>
            <Text style={S.releaseMarketMeta}>{(r.release_type || "release").toUpperCase()} · mercado principal: {r.primary_market_label || marketLabel(r.primary_market)}</Text>
            <Text style={S.releaseMarketSub} numberOfLines={1}>{(r.top_markets || []).slice(0, 3).map((m: any) => `${marketLabel(m.market)} ${pctShare(m.share)}`).join(" · ") || "Sem dados regionais ainda"}</Text>
          </View>
          <Text style={S.releaseMarketStreams}>{fmt.num(r.weekly_streams || r.total_streams || 0)}</Text>
        </View>
      ))}

      <Text style={S.smfSection}>Últimos lançamentos</Text>
      <FlatList
        data={data.latest_releases || []}
        horizontal showsHorizontalScrollIndicator={false}
        keyExtractor={(x: any) => x.id}
        contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
        style={{ flexGrow: 0 }}
        renderItem={({ item }: any) => (
          <View style={{ width: 140 }}>
            <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color} size={140} title={item.title} template={item.cover_template} />
            <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
            <Text style={S.albumMeta}>{(item.release_type || "").toUpperCase()} · {fmt.num(item.total_streams)}{item.primary_market ? ` · ${marketLabel(item.primary_market)}` : ""}</Text>
          </View>
        )}
      />
    </ScrollView>
  );
}

// ============================================================================
// ARTIST PAGE (supports player + NPC)
// ============================================================================
function ArtistPage({ aid, npc_id, state, refreshKey, onBack, onOpenRelease, onOpenNpc, onOpenForArtists, onOpenEdit, onOpenPick, onOpenClip, asTab }: any) {
  const [data, setData] = useState<any>(null);
  const [manageOpen, setManageOpen] = useState(false);
  const load = useCallback(async () => {
    const d = await api.worldArtistPage(aid, npc_id).catch(() => null);
    setData(d);
  }, [aid, npc_id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  useEffect(() => { load(); }, [refreshKey, load]);
  if (!data) return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;

  const a = data.artist;
  const heroColor = data.latest_release?.cover_color || (data.is_npc ? "#7B3CFF" : "#1DB954");
  const isPlayer = !data.is_npc;
  const showForArtistsBtn = isPlayer && !!onOpenForArtists;
  const bannerB64 = isPlayer ? data.banner_image_b64 : null;
  const profileB64 = isPlayer ? data.profile_image_b64 : null;
  const bioImgB64 = isPlayer ? data.bio_image_b64 : null;
  // NPC visual resolvers — pulled from the master roster image fields.
  const npcBanner = !isPlayer ? resolveArtistBanner(a) : null;
  const worldRank = data.world_rank;
  const socialLinks: Record<string, string> = (isPlayer && data.social_links) || {};
  const socialEntries = Object.entries(socialLinks).filter(([_, v]) => !!v);
  const artistPick = data.artist_pick;
  const clips = (isPlayer && data.clips) || [];

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={asTab ? [] : ["top"]}>
        {!asTab && <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />}
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <View style={[S.artistBanner, { backgroundColor: heroColor }]}>
            {bannerB64 ? (
              <Image source={{ uri: `data:image/jpeg;base64,${bannerB64}` }} style={StyleSheet.absoluteFillObject as any} />
            ) : null}
            {!isPlayer && npcBanner?.source ? (
              <Image source={npcBanner.source as any} style={StyleSheet.absoluteFillObject as any} />
            ) : null}
            <LinearGradient colors={[heroColor + "00", "#0A0A0A"]} style={StyleSheet.absoluteFillObject} />
            {!asTab && (
              <Pressable testID="artist-back" onPress={onBack} style={S.artistBackBtn}>
                <Ionicons name="chevron-back" size={26} color="#fff" />
              </Pressable>
            )}
            {showForArtistsBtn && (
              <Pressable testID="artist-open-for-artists" onPress={onOpenForArtists} style={S.artistBriefcaseBtn}>
                <Ionicons name="briefcase" size={20} color="#fff" />
              </Pressable>
            )}
            {!bannerB64 && !(npcBanner?.source) && (
              <>
                <View style={S.artistBannerOrb} />
                <View style={[S.artistBannerOrb, { right: -50, top: 40, backgroundColor: "#00000044" }]} />
              </>
            )}
            <View style={S.artistBannerBottom}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                {data.verified && <Ionicons name="checkmark-circle" size={16} color="#3B9EFF" />}
                <Text style={S.verifiedTxt}>{data.verified ? "Artista verificado" : "Artista"}</Text>
              </View>
              <Text style={S.artistName} numberOfLines={1}>{a?.stage_name}</Text>
              <Text style={S.monthlyListeners}>{fmt.num(data.monthly_listeners)} ouvintes mensais</Text>
            </View>
          </View>

          {/* Actions */}
          <View style={S.actionRow}>
            <Pressable style={S.followBtn}><Text style={S.followBtnT}>Seguir</Text></Pressable>
            {isPlayer && (onOpenEdit || onOpenPick || onOpenClip) ? (
              <Pressable
                testID="artist-manage-menu"
                onPress={() => setManageOpen(true)}
                hitSlop={10}
              >
                <Ionicons name="ellipsis-horizontal" size={22} color="#aaa" />
              </Pressable>
            ) : (
              <Pressable><Ionicons name="ellipsis-horizontal" size={22} color="#aaa" /></Pressable>
            )}
            <View style={{ flex: 1 }} />
            <Pressable style={S.shuffleBtn}><Ionicons name="shuffle" size={22} color="#1DB954" /></Pressable>
            <Pressable style={S.playBigBtn}><Ionicons name="play" size={26} color="#000" /></Pressable>
          </View>

          {/* Popular Songs */}
          <Text style={S.smfSection}>Populares</Text>
          {(data.popular_songs || []).map((sg: any, i: number) => (
            <Pressable key={i} onPress={() => sg.release_id && onOpenRelease(sg.release_id)} style={S.popularRow}>
              <Text style={S.popularPos}>{i + 1}</Text>
              <CoverBlock b64={sg.cover_b64} imageUrl={sg.cover_image_url || sg.cover_url || sg.cover_asset} color={sg.cover_color || "#1DB954"} size={48} title={sg.title} template={sg.cover_template} />
              <View style={{ flex: 1 }}>
                <Text style={S.popularT} numberOfLines={1}>{sg.title}</Text>
                <Text style={S.popularS}>{fmt.num(sg.streams)} plays</Text>
              </View>
              <Ionicons name="ellipsis-horizontal" size={18} color="#888" />
            </Pressable>
          ))}
          {(data.popular_songs || []).length === 0 && <Text style={S.empty}>Lance uma música para aparecer aqui.</Text>}

          {/* Artist Pick (custom or latest release) */}
          {artistPick && (
            <>
              <Text style={S.smfSection}>Artist Pick</Text>
              <Pressable onPress={() => onOpenRelease(artistPick.id)} style={S.pickCard}>
                <CoverBlock b64={artistPick.cover_b64} imageUrl={artistPick.cover_image_url || artistPick.cover_url || artistPick.cover_asset} color={artistPick.cover_color || "#1DB954"} size={120} title={artistPick.title} template={artistPick.cover_template} />
                <View style={{ flex: 1, marginLeft: 14 }}>
                  <Text style={S.pickTag}>{isPlayer ? "ESCOLHIDO POR VOCÊ" : "ESCOLHIDO PELO ARTISTA"}</Text>
                  <Text style={S.pickTitle} numberOfLines={2}>{artistPick.title}</Text>
                  <Text style={S.pickMeta}>{(artistPick.release_type || "single").toUpperCase()}{artistPick.release_week ? `  ·  sem ${artistPick.release_week}` : ""}</Text>
                </View>
              </Pressable>
            </>
          )}

          {/* Clips (only for player) */}
          {isPlayer && clips.length > 0 && (
            <>
              <Text style={S.smfSection}>Clips</Text>
              <FlatList
                data={clips}
                horizontal
                showsHorizontalScrollIndicator={false}
                keyExtractor={(c: any) => c.id}
                contentContainerStyle={{ paddingHorizontal: 16, gap: 12 }}
                style={{ flexGrow: 0 }}
                renderItem={({ item }: any) => (
                  <View style={S.clipTile}>
                    {item.image_b64 ? (
                      <Image source={{ uri: `data:image/jpeg;base64,${item.image_b64}` }} style={S.clipTileImg} />
                    ) : (
                      <View style={[S.clipTileImg, { backgroundColor: "#1DB95433", alignItems: "center", justifyContent: "center" }]}>
                        <Ionicons name="videocam" size={32} color="#1DB954" />
                      </View>
                    )}
                    <LinearGradient colors={["#0000", "#000C"]} style={StyleSheet.absoluteFillObject as any} />
                    <View style={S.clipTileBottom}>
                      <Text style={S.clipTileT} numberOfLines={2}>{item.title}</Text>
                      <Text style={S.clipTileM}>sem {item.week}</Text>
                    </View>
                  </View>
                )}
              />
            </>
          )}

          {/* Popular Releases (albums) */}
          {data.albums?.length > 0 && (
            <>
              <Text style={S.smfSection}>Álbuns populares</Text>
              <FlatList
                data={data.albums}
                horizontal showsHorizontalScrollIndicator={false}
                keyExtractor={(x: any) => x.id}
                contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
                style={{ flexGrow: 0 }}
                renderItem={({ item }: any) => (
                  <Pressable onPress={() => isPlayer && onOpenRelease(item.id)} style={{ width: 140 }}>
                    <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color} size={140} title={item.title} template={item.cover_template} />
                    <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
                    <Text style={S.albumMeta}>Álbum · sem {item.release_week}</Text>
                  </Pressable>
                )}
              />
            </>
          )}

          {/* Singles & EPs */}
          {data.singles_eps?.length > 0 && (
            <>
              <Text style={S.smfSection}>Singles e EPs</Text>
              <FlatList
                data={data.singles_eps}
                horizontal showsHorizontalScrollIndicator={false}
                keyExtractor={(x: any) => x.id}
                contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
                style={{ flexGrow: 0 }}
                renderItem={({ item }: any) => (
                  <Pressable onPress={() => isPlayer && onOpenRelease(item.id)} style={{ width: 140 }}>
                    <CoverBlock b64={item.cover_b64} imageUrl={item.cover_image_url || item.cover_url || item.cover_asset} color={item.cover_color} size={140} title={item.title} template={item.cover_template} />
                    <Text style={S.albumName} numberOfLines={1}>{item.title}</Text>
                    <Text style={S.albumMeta}>{(item.release_type || "single").toUpperCase()} · sem {item.release_week}</Text>
                  </Pressable>
                )}
              />
            </>
          )}

          {/* Appears on */}
          {data.appears_on?.length > 0 && (
            <>
              <Text style={S.smfSection}>Aparece em</Text>
              <FlatList
                data={data.appears_on}
                horizontal showsHorizontalScrollIndicator={false}
                keyExtractor={(x: any) => x.id}
                contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
                style={{ flexGrow: 0 }}
                renderItem={({ item }: any) => (
                  <View style={{ width: 120 }}>
                    <View style={[S.appearsCover, { backgroundColor: item.color }]}>
                      <Ionicons name="musical-notes" size={32} color="#fff" />
                    </View>
                    <Text style={S.albumName} numberOfLines={2}>{item.name}</Text>
                  </View>
                )}
              />
            </>
          )}

          {/* Featured appearances / collaborations */}
          {(data.featuring || []).length > 0 && (
            <>
              <Text style={S.smfSection}>{isPlayer ? "Participações" : "Participações com este artista"}</Text>
              {(data.featuring || []).map((f: any, i: number) => (
                <Pressable
                  key={f.id || i}
                  onPress={() => f.release_id && onOpenRelease(f.release_id)}
                  style={S.smfTrack}
                >
                  <CoverBlock
                    b64={f.cover_b64}
                    imageUrl={f.cover_image_url || f.cover_url || f.cover_asset}
                    color={f.cover_color || "#1DB954"}
                    size={44}
                    title={f.title}
                    template={f.cover_template}
                  />
                  <View style={{ flex: 1 }}>
                    <Text style={S.smfTrackT} numberOfLines={1}>{f.title}</Text>
                    <Text style={S.smfTrackArtist} numberOfLines={1}>com {f.artist}{f.release_week ? ` · sem ${f.release_week}` : ""}</Text>
                  </View>
                  <Ionicons name="people" size={18} color="#1DB954" />
                </Pressable>
              ))}
            </>
          )}

          {/* Fans Also Like */}
          {data.similar_artists?.length > 0 && (
            <>
              <Text style={S.smfSection}>Fãs também gostam</Text>
              <FlatList
                data={data.similar_artists}
                horizontal showsHorizontalScrollIndicator={false}
                keyExtractor={(x: any) => x.id}
                contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
                style={{ flexGrow: 0 }}
                renderItem={({ item }: any) => (
                  <Pressable onPress={() => onOpenNpc && onOpenNpc(item.id)} style={{ width: 120, alignItems: "center" }}>
                    <ArtistAvatar
                      b64={item.profile_b64}
                      url={item.avatar_external_url || item.bio_image_external_url}
                      color={GENRE_TILE_COLORS[item.genre] || "#7B3CFF"}
                      size={110}
                      name={item.name}
                      textColor="#fff"
                    />
                    <Text style={S.albumName} numberOfLines={1}>{item.name}</Text>
                    <Text style={S.albumMeta}>{fmt.num(item.fanbase)} fãs</Text>
                  </Pressable>
                )}
              />
            </>
          )}

          {/* Achievements */}
          {(data.achievements || []).length > 0 && (
            <>
              <Text style={S.smfSection}>Conquistas</Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, paddingHorizontal: 16 }}>
                {data.achievements.map((ach: any, i: number) => (
                  <View key={i} style={S.achBadge}>
                    <Ionicons name={ach.icon as any} size={14} color="#FFD700" />
                    <Text style={S.achT}>{ach.title}</Text>
                  </View>
                ))}
              </View>
            </>
          )}

          {/* About — premium streaming card */}
          <Text style={S.smfSection}>Sobre</Text>
          <View style={S.aboutHero}>
            {bioImgB64 ? (
              <Image source={{ uri: `data:image/jpeg;base64,${bioImgB64}` }} style={StyleSheet.absoluteFillObject as any} />
            ) : !isPlayer && (a?.bio_image_external_url || a?.avatar_external_url || a?.banner_external_url) ? (
              <Image
                source={{ uri: a.bio_image_external_url || a.avatar_external_url || a.banner_external_url }}
                style={StyleSheet.absoluteFillObject as any}
              />
            ) : (
              <LinearGradient
                colors={[heroColor, "#1A1226"]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 1 }}
                style={StyleSheet.absoluteFillObject as any}
              />
            )}
            {/* dark overlay for readability */}
            <LinearGradient colors={["#00000040", "#000000F2"]} style={StyleSheet.absoluteFillObject as any} />

            {/* Ranking badge top-right — Spotify-style premium seal */}
            <View style={[S.rankBadge, !worldRank && S.rankBadgeMuted]}>
              {worldRank ? (
                <>
                  <Text style={S.rankNum}>#{worldRank}</Text>
                  <Text style={S.rankLbl}>ouvintes</Text>
                </>
              ) : (
                <Text style={S.rankLblOut}>Sem ranking{`\n`}de ouvintes</Text>
              )}
            </View>

            <View style={S.aboutHeroContent}>
              <View style={S.aboutHeroAvatarRow}>
                <ArtistAvatar
                  b64={profileB64}
                  url={!isPlayer ? (a?.avatar_external_url || a?.bio_image_external_url) : undefined}
                  color={heroColor}
                  size={64}
                  name={a?.stage_name}
                  textColor="#000"
                />
                <View style={{ flex: 1 }}>
                  <Text style={S.aboutHeroName} numberOfLines={1}>{a?.stage_name}</Text>
                  <Text style={S.aboutHeroSub}>{fmt.num(data.monthly_listeners)} ouvintes mensais</Text>
                </View>
              </View>
              <Text style={S.aboutHeroBio}>{data.bio || a?.bio || `${a?.stage_name} é um artista de ${a?.primary_genre || "música"}.`}</Text>
              {socialEntries.length > 0 && (
                <View style={S.aboutSocialRow}>
                  {socialEntries.map(([k]) => (
                    <View key={k} style={S.aboutSocialChip}>
                      <Ionicons
                        name={
                          k === "instagram" ? "logo-instagram" :
                          k === "tiktok" ? "logo-tiktok" :
                          k === "twitter" ? "logo-twitter" :
                          k === "youtube" ? "logo-youtube" :
                          "globe-outline"
                        }
                        size={14}
                        color="#fff"
                      />
                      <Text style={S.aboutSocialT}>{k === "website" ? "Site" : k === "twitter" ? "X" : k.charAt(0).toUpperCase() + k.slice(1)}</Text>
                    </View>
                  ))}
                </View>
              )}
            </View>
          </View>

          {/* About details (country/label/debut/awards) */}
          <View style={S.aboutCard}>
            <View style={S.aboutRow}><Text style={S.aboutRL}>País</Text><Text style={S.aboutRV}>{data.country || a?.country || "—"}</Text></View>
            <View style={S.aboutRow}><Text style={S.aboutRL}>Label</Text><Text style={S.aboutRV}>{data.label || a?.label || "Indie"}</Text></View>
            <View style={S.aboutRow}><Text style={S.aboutRL}>Debut</Text><Text style={S.aboutRV}>{data.debut_year || a?.debut_year || "—"}</Text></View>
            {(data.awards || []).length > 0 && (
              <>
                <View style={{ height: 10 }} />
                <Text style={S.aboutRL}>Prêmios</Text>
                {(data.awards || []).map((aw: any, i: number) => (
                  <Text key={i} style={S.aboutAw}>🏆 {aw.name} ({aw.year})</Text>
                ))}
              </>
            )}
          </View>
        </ScrollView>

        {/* Manage profile bottom sheet */}
        <ManageProfileSheet
          visible={manageOpen}
          onClose={() => setManageOpen(false)}
          onOpenEdit={() => onOpenEdit && onOpenEdit()}
          onOpenPick={() => onOpenPick && onOpenPick()}
          onOpenClip={() => onOpenClip && onOpenClip()}
        />
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// RELEASE PAGE
// ============================================================================

function ReleasePage({ release_id, state, onBack }: any) {
  const [data, setData] = useState<any>(null);
  useEffect(() => { (async () => {
    // Streamify public release page — clean listener-facing view. No
    // royalties/revenue_by_market/replay_value/chart_eligible. Analytics
    // remain on /release-detail via worldReleaseDetail (Career only).
    const d = await api.streamifyRelease(release_id).catch(() => null);
    setData(d);
  })(); }, [release_id]);

  if (!data) return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;

  const r = data;  // public payload is flat (no .release wrapper)
  const color = r.cover_color || "#1DB954";

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }} testID="streamify-public-release">
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <View style={[S.releaseHero, { backgroundColor: color }]}>
            <LinearGradient colors={[color + "00", "#0A0A0A"]} style={StyleSheet.absoluteFillObject} />
            <Pressable onPress={onBack} style={S.artistBackBtn} testID="streamify-release-back">
              <Ionicons name="chevron-back" size={26} color="#fff" />
            </Pressable>
            <View style={{ alignItems: "center", paddingTop: 30 }}>
              <CoverBlock b64={r.cover_b64} imageUrl={r.cover_image_url || r.cover_asset} color={color} size={200} title={r.title} template={r.cover_template} />
              <Text style={S.releaseType}>{r.release_type?.toUpperCase()}</Text>
              <Text style={S.releaseTitle} numberOfLines={2} testID="streamify-release-title">{r.title}</Text>
              <Text style={S.releaseArtist} testID="streamify-release-artist">{r.artist_name}</Text>
            </View>
          </View>
          <View style={S.actionRow}>
            <Ionicons name="heart-outline" size={26} color="#aaa" />
            <Ionicons name="download-outline" size={26} color="#aaa" />
            <Ionicons name="ellipsis-horizontal" size={26} color="#aaa" />
            <View style={{ flex: 1 }} />
            <Pressable style={S.shuffleBtn} testID="streamify-release-shuffle"><Ionicons name="shuffle" size={22} color="#1DB954" /></Pressable>
            <Pressable style={S.playBigBtn} testID="streamify-release-play"><Ionicons name="play" size={26} color="#000" /></Pressable>
          </View>
          <View style={{ paddingHorizontal: 16, marginTop: 12 }}>
            {(r.tracks || []).map((t: any, i: number) => (
              <View key={i} style={S.trackRow}>
                <Text style={S.trackOrder}>{t.order}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={S.trackT}>
                    {t.title}
                    {(t.featured_artists || []).length > 0 && (
                      <Text style={{ color: "#1DB954" }}> (feat. {(t.featured_artists || []).join(", ")})</Text>
                    )}
                    {t.explicit && <Text style={{ color: "#888" }}>  ⓔ</Text>}
                  </Text>
                  <Text style={S.trackS}>{fmt.num(t.streams)} streams</Text>
                </View>
                <Text style={S.trackDur}>{t.duration}</Text>
              </View>
            ))}
            <Text style={S.releaseFoot}>sem {r.release_week} · {fmt.num(r.total_streams)} streams totais</Text>
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// PLAYLIST LIBRARY PAGE
// ============================================================================
function PlaylistLibraryPage({ aid, state, onBack, onOpenPlaylist }: any) {
  const [data, setData] = useState<any>(null);
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const d = await api.worldPlaylistLibrary(aid);
        if (cancelled) return;
        setData(d);
        setStatus("ok");
      } catch {
        if (!cancelled) setStatus("error");
      }
    })();
    return () => { cancelled = true; };
  }, [aid]);

  if (status === "loading") return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;
  if (status === "error" || !data) {
    return (
      <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.smfHeader}>
            <BackBtn onPress={onBack} />
            <Text style={S.smfTitle}>Playlists</Text>
            <View style={{ width: 36 }} />
          </View>
          <View style={S.center}>
            <Text style={{ color: "#fff" }}>Não foi possível carregar a biblioteca.</Text>
          </View>
        </SafeAreaView>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.smfHeader}>
          <BackBtn onPress={onBack} />
          <Text style={S.smfTitle}>Playlists</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <Text style={[S.smfSection, { marginTop: 6 }]} testID="smf-library-total">
            {data.total} playlists editoriais
          </Text>
          {(data.groups || []).map((g: any) => (
            <View key={g.category}>
              <Text style={[S.smfSection, { marginTop: 22 }]} testID={`smf-library-cat-${g.category}`}>
                {g.category}
              </Text>
              <Text style={S.smfHelper}>{g.playlists.length} playlists</Text>
              <View style={{ paddingHorizontal: 16, flexDirection: "row", flexWrap: "wrap", gap: 12, marginTop: 6 }}>
                {g.playlists.map((p: any) => (
                  <Pressable
                    key={p.id}
                    testID={`smf-library-pl-${p.id}`}
                    onPress={() => onOpenPlaylist(p.id)}
                    style={{ width: "47%" }}
                  >
                    <PlaylistCoverBlock item={p} size={130} />
                    <Text style={S.smfPlDesc} numberOfLines={2}>{p.description}</Text>
                    <Text style={{ color: "#1DB954", fontSize: 11, marginTop: 2 }}>{(p.followers || p.reach || 0).toLocaleString("pt-BR")} seguidores</Text>
                  </Pressable>
                ))}
              </View>
            </View>
          ))}
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}


// ============================================================================
// PLAYLIST PAGE (enriched)
// ============================================================================
function PlaylistPage({ aid, playlist_id, state, onBack, onPitch }: any) {
  const [data, setData] = useState<any>(null);
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  useEffect(() => {
    let cancelled = false;
    (async () => {
      setStatus("loading");
      try {
        const d = await api.worldPlaylistDetail(playlist_id, aid);
        if (cancelled) return;
        if (d && d.playlist) { setData(d); setStatus("ok"); }
        else { setStatus("error"); }
      } catch {
        if (!cancelled) setStatus("error");
      }
    })();
    return () => { cancelled = true; };
  }, [aid, playlist_id]);

  if (status === "loading") return <View style={S.center}><ActivityIndicator color="#1DB954" /></View>;
  if (status === "error" || !data) {
    return (
      <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.smfHeader}>
            <BackBtn onPress={onBack} />
            <Text style={S.smfTitle}>Playlist</Text>
            <View style={{ width: 36 }} />
          </View>
          <View style={[S.center, { paddingHorizontal: 32 }]} testID="smf-playlist-error">
            <Ionicons name="warning-outline" size={36} color="#FF5C5C" />
            <Text style={{ color: "#fff", marginTop: 12, fontSize: 16, fontFamily: SF_MED, textAlign: "center" }}>
              Playlist não encontrada
            </Text>
            <Text style={{ color: "#9aa3ab", marginTop: 6, fontSize: 13, textAlign: "center" }}>
              Esta playlist pode não estar disponível agora.
            </Text>
            <Pressable onPress={onBack} style={{ marginTop: 20, paddingHorizontal: 24, paddingVertical: 12, backgroundColor: "#1DB954", borderRadius: 24 }}>
              <Text style={{ color: "#000", fontFamily: SF_MED, fontWeight: "700" }}>Voltar</Text>
            </Pressable>
          </View>
        </SafeAreaView>
      </View>
    );
  }

  const p = data.playlist;
  const topStreamed = [...(data.tracks || [])].sort((a: any, b: any) => (b.streams || 0) - (a.streams || 0)).slice(0, 3);

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <View style={[S.releaseHero, { backgroundColor: p.color }]}>
            <LinearGradient colors={[p.color + "00", "#0A0A0A"]} style={StyleSheet.absoluteFillObject} />
            <Pressable onPress={onBack} style={S.artistBackBtn}>
              <Ionicons name="chevron-back" size={26} color="#fff" />
            </Pressable>
            <View style={{ alignItems: "center", paddingTop: 30 }}>
              <View style={[S.playlistBigCover, { backgroundColor: p.color }]}> 
                {(p.cover_artist_bio_image_url || p.cover_artist_avatar_url || p.cover_artist_banner_url) ? (
                  <>
                    <Image
                      source={{ uri: assetUrl(p.cover_artist_bio_image_url || p.cover_artist_avatar_url || p.cover_artist_banner_url) || (p.cover_artist_bio_image_url || p.cover_artist_avatar_url || p.cover_artist_banner_url) }}
                      style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
                      resizeMode="cover"
                    />
                    <LinearGradient
                      colors={["#00000010", "#000000A8", "#000000E8"]}
                      locations={[0, 0.62, 1]}
                      style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
                    />
                    <PlaylistLogoOverlay item={p} size={200} />
                    {!getPlaylistLogoSource(p) && <Text style={S.playlistBigOverlayName} numberOfLines={2}>{p.name}</Text>}
                  </>
                ) : p.cover_b64 ? (
                  <>
                    <Image source={{ uri: `data:image/png;base64,${p.cover_b64}` }} style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]} resizeMode="cover" />
                    <LinearGradient
                      colors={["#00000010", "#000000A8", "#000000E8"]}
                      locations={[0, 0.62, 1]}
                      style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
                    />
                    <PlaylistLogoOverlay item={p} size={200} />
                    {!getPlaylistLogoSource(p) && <Text style={S.playlistBigOverlayName} numberOfLines={2}>{p.name}</Text>}
                  </>
                ) : (
                  <>
                    <LinearGradient
                      colors={[p.color || "#1DB954", "#000000BB"]}
                      style={[StyleSheet.absoluteFillObject as any, { borderRadius: 8 }]}
                    />
                    <View style={[S.smfPlBlob, { backgroundColor: "#000", width: 110, height: 110, bottom: -20, right: -20, opacity: 0.24 }]} />
                    <PlaylistLogoOverlay item={p} size={200} compact />
                    {!getPlaylistLogoSource(p) && <Ionicons name="musical-notes" size={64} color="#fff" style={{ zIndex: 2 }} />}
                  </>
                )}
              </View>
              <Text style={S.releaseType}>PLAYLIST</Text>
              <Text style={S.releaseTitle} numberOfLines={2}>{p.name}</Text>
              <Text style={S.releaseArtist}>{p.curator}</Text>
            </View>
          </View>

          <View style={{ paddingHorizontal: 16, paddingTop: 10 }}>
            <Text style={S.plDesc}>{p.description}</Text>
            <View style={S.plMetaRow}>
              <View style={{ flexDirection: "row", gap: 6, flexWrap: "wrap" }}>
                {(p.genres || []).map((g: string) => (
                  <View key={g} style={[S.gChip, { borderColor: p.color }]}>
                    <Text style={[S.gChipT, { color: p.color }]}>{g}</Text>
                  </View>
                ))}
                {p.mood && <View style={S.gChip}><Text style={S.gChipT}>{p.mood}</Text></View>}
              </View>
            </View>
            <View style={S.plStats}>
              <Text style={S.plStatT}>{fmt.num(p.followers || 0)} seguidores  ·  {(data.tracks || []).length} faixas  ·  {Math.floor((data.duration_minutes || 0) / 60)}h {(data.duration_minutes || 0) % 60}min</Text>
            </View>
          </View>

          <View style={S.actionRow}>
            <Ionicons name="heart-outline" size={26} color="#aaa" />
            <Ionicons name="download-outline" size={26} color="#aaa" />
            <Ionicons name="ellipsis-horizontal" size={26} color="#aaa" />
            <View style={{ flex: 1 }} />
            <Pressable style={S.shuffleBtn}><Ionicons name="shuffle" size={22} color="#1DB954" /></Pressable>
            <Pressable style={S.playBigBtn}><Ionicons name="play" size={26} color="#000" /></Pressable>
          </View>

          <View style={{ paddingHorizontal: 16, paddingBottom: 6 }}>
            <Pressable testID="smf-playlist-pitch-cta" onPress={onPitch} style={S.playlistPitchCta}>
              <Ionicons name="rocket" size={18} color="#000" />
              <View style={{ flex: 1 }}>
                <Text style={S.playlistPitchCtaT}>Enviar pitch para esta playlist</Text>
                <Text style={S.playlistPitchCtaS}>Pitch pago para disputar uma vaga; curadoria orgânica é gratuita</Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color="#000" />
            </Pressable>
          </View>

          {topStreamed.length > 0 && (
            <>
              <Text style={S.smfSection}>Mais ouvidas</Text>
              {topStreamed.map((t: any, i: number) => (
                <View key={`top-${i}`} style={S.smfTrack}>
                  <Ionicons name="trending-up" size={18} color="#1DB954" />
                  <View style={{ marginLeft: 8 }}>
                    <CoverBlock b64={t.cover_b64} imageUrl={t.cover_image_url || t.cover_url || t.cover_asset} color={t.cover_color || (t.is_player ? "#1DB954" : "#444")} size={42} title={t.title} template={t.cover_template} />
                  </View>
                  <View style={{ flex: 1, marginLeft: 10 }}>
                    <Text style={[S.smfTrackT, t.is_player && { color: "#1DB954" }]} numberOfLines={1}>{t.title}</Text>
                    <Text style={S.smfTrackArtist}>{t.artist}</Text>
                  </View>
                  <Text style={S.streamsT}>{fmt.num(t.streams)}</Text>
                </View>
              ))}
            </>
          )}

          <Text style={S.smfSection}>Todas as faixas</Text>
          <View style={{ paddingHorizontal: 16, marginTop: 4 }}>
            {(data.tracks || []).map((t: any, i: number) => (
              <View key={i} style={S.trackRow}>
                <Text style={S.trackOrder}>{t.position}</Text>
                <View style={{ marginRight: 10 }}>
                  <CoverBlock b64={t.cover_b64} imageUrl={t.cover_image_url || t.cover_url || t.cover_asset} color={t.cover_color || (t.is_player ? "#1DB954" : "#444")} size={42} title={t.title} template={t.cover_template} />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[S.trackT, t.is_player && { color: "#1DB954" }]} numberOfLines={1}>{t.title}</Text>
                  <Text style={S.trackS}>{t.artist}</Text>
                </View>
                {t.streams ? <Text style={S.streamsT}>{fmt.num(t.streams)}</Text> : null}
              </View>
            ))}
            {(data.tracks || []).length === 0 && (
              <Text style={S.empty}>Nenhuma faixa ainda. Volte após avançar a semana.</Text>
            )}
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

function Mini({ label, value, color }: any) {
  return (
    <View style={{ flex: 1, backgroundColor: "#141414", padding: 12, borderRadius: 12, borderWidth: 1, borderColor: color + "44" }}>
      <Text style={{ color: "#888", fontFamily: SF, fontSize: 10 }}>{label}</Text>
      <Text style={{ color, fontFamily: SF_MED, fontWeight: "800", fontSize: 16, marginTop: 4 }}>{value}</Text>
    </View>
  );
}

// ============================================================================
// STYLES
// ============================================================================
const S = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", alignItems: "center", backgroundColor: "#0A0A0A" },
  backBtn: { width: 36, height: 36, borderRadius: 18, backgroundColor: "rgba(255,255,255,0.1)", alignItems: "center", justifyContent: "center" },
  empty: { color: "#666", fontFamily: SF, padding: 20, textAlign: "center" },

  smfHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, paddingVertical: 12 },
  smfGreet: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 22 },
  smfTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 18 },
  smfTitleSub: { color: "#888", fontFamily: SF, fontSize: 11 },
  smfSection: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 18, marginTop: 22, marginBottom: 6, paddingHorizontal: 16 },
  smfHelper: { color: "#888", fontFamily: SF, fontSize: 12, paddingHorizontal: 16, marginBottom: 10 },

  profileCard: { marginHorizontal: 16, marginTop: 4, padding: 14, borderRadius: 14, flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: "#141414", overflow: "hidden" },
  profileAvatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center" },
  profileAvatarT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 22 },
  profileName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 16 },
  profileSub: { color: "#aaa", fontFamily: SF, fontSize: 12, marginTop: 2 },

  smfPl: { width: 158 },
  smfPlCover: { width: 158, height: 158, borderRadius: 8, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  smfPlBlob: { position: "absolute", width: 110, height: 110, borderRadius: 60, bottom: -30, right: -30, opacity: 0.4 },
  smfPlName: { color: "#fff", fontFamily: SF_MED, fontSize: 13, fontWeight: "800", marginTop: 8 },
  smfPlDesc: { color: "#aaa", fontFamily: SF, fontSize: 11, marginTop: 2 },
  smfPlOverlayName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 16, paddingHorizontal: 12, textAlign: "left", alignSelf: "flex-start", position: "absolute", bottom: 10, left: 4, right: 4, zIndex: 3 },
  playlistBigOverlayName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 22, paddingHorizontal: 14, textAlign: "center", position: "absolute", bottom: 16, left: 0, right: 0, zIndex: 3 },

  smfTrack: { flexDirection: "row", alignItems: "center", paddingHorizontal: 16, paddingVertical: 7, gap: 12 },
  smfTrackPos: { color: "#888", fontFamily: SF_MED, fontWeight: "800", width: 22, textAlign: "center" },
  smfTrackArt: { width: 40, height: 40, borderRadius: 4, alignItems: "center", justifyContent: "center" },
  smfTrackArtT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900" },
  smfTrackT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 13 },
  smfTrackArtist: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 1 },
  streamsT: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "800", fontSize: 12 },

  // Artist card (horizontal row)
  artistCard: { width: 110, alignItems: "center" },
  artistCardPhoto: { width: 90, height: 90, borderRadius: 45, alignItems: "center", justifyContent: "center", position: "relative" },
  artistCardPhotoT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 36 },
  artistCardRank: { position: "absolute", bottom: -4, right: -4, backgroundColor: "#000", borderColor: "#1DB954", borderWidth: 2, borderRadius: 12, paddingHorizontal: 6, paddingVertical: 2 },
  artistCardRankT: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "900", fontSize: 11 },
  artistCardName: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 12, marginTop: 8, textAlign: "center" },
  artistCardMeta: { color: "#888", fontFamily: SF, fontSize: 10, marginTop: 2 },
  moveArrow: { fontFamily: SF_MED, fontWeight: "900", fontSize: 11, marginTop: 3 },

  // Song card (horizontal row)
  songCard: { width: 130 },
  songCardT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 12, marginTop: 6 },
  songCardA: { color: "#aaa", fontFamily: SF, fontSize: 11, marginTop: 2 },
  songCardChart: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "900", fontSize: 11 },
  songCardMeta: { color: "#666", fontFamily: SF, fontSize: 10 },

  // Trending rows
  trendRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  trendT: { color: "#aaa", fontFamily: SF, fontSize: 10, textTransform: "uppercase", letterSpacing: 1 },
  trendS: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13, marginTop: 2 },
  trendDelta: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "900", fontSize: 14 },

  // Search
  searchBar: { flexDirection: "row", marginHorizontal: 16, backgroundColor: "#fff", borderRadius: 8, paddingHorizontal: 12, paddingVertical: 12, gap: 8, alignItems: "center" },
  filterChip: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, borderWidth: 1, borderColor: "#333", backgroundColor: "#141414" },
  filterChipT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },
  recentRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 16, paddingVertical: 8 },
  recentT: { color: "#fff", fontFamily: SF, fontSize: 13 },
  clearT: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },
  trendingPill: { backgroundColor: "#141414", paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, borderWidth: 1, borderColor: "#333" },
  trendingPillT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },
  genreGrid: { flexDirection: "row", flexWrap: "wrap", paddingHorizontal: 12 },
  genreTile: { width: (SCREEN_W - 32 - 12) / 2, height: 92, marginHorizontal: 4, marginBottom: 8, borderRadius: 8, overflow: "hidden", padding: 12, position: "relative" },
  genreT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 16, zIndex: 2 },
  genreImg: { position: "absolute", right: -10, bottom: -10, transform: [{ rotate: "25deg" }] },

  bottomTabs: { flexDirection: "row", borderTopWidth: 0.5, borderTopColor: "#222", backgroundColor: "#000C", paddingVertical: 8, position: "absolute", bottom: 0, left: 0, right: 0, paddingBottom: 24 },
  navBtn: { flex: 1, alignItems: "center", gap: 3 },
  navLbl: { color: "#888", fontFamily: SF, fontSize: 10, fontWeight: "600" },

  // Promote
  releaseChip: { flexDirection: "row", alignItems: "center", gap: 10, padding: 8, borderRadius: 10, borderWidth: 1.5, borderColor: "#333", backgroundColor: "#141414", width: 220 },
  releaseChipT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13 },
  releaseChipS: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },
  msgBar: { backgroundColor: "#1DB95422", marginHorizontal: 16, marginTop: 12, padding: 10, borderRadius: 8 },
  msgT: { color: "#1DB954", fontFamily: SF, fontSize: 13 },
  editorialCard: { marginHorizontal: 16, marginBottom: 16, padding: 18, borderRadius: 18, backgroundColor: "#15151A", borderWidth: 1, borderColor: "#262630" },
  editorialCardHead: { flexDirection: "row", gap: 14, alignItems: "flex-start", marginBottom: 10 },
  editorialCover: { width: 60, height: 60, borderRadius: 12, alignItems: "center", justifyContent: "center" },
  editorialName: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 17, letterSpacing: -0.3 },
  editorialDesc: { color: "#bdbdc7", fontFamily: SF, fontSize: 13, marginTop: 4, lineHeight: 18 },
  editorialMeta: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 6 },
  editorialChips: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: 10, marginTop: 4 },
  gChip: { paddingHorizontal: 11, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: "#3a3a45", backgroundColor: "#0d0d12" },
  gChipT: { color: "#cdcdd5", fontFamily: SF_MED, fontWeight: "600", fontSize: 11 },
  editorialStats: { flexDirection: "row", justifyContent: "space-between", marginTop: 6, paddingVertical: 10, borderTopWidth: 0.5, borderTopColor: "#262630", borderBottomWidth: 0.5, borderBottomColor: "#262630" },
  statCol: { alignItems: "center", flex: 1 },
  statColL: { color: "#7a7a85", fontFamily: SF, fontSize: 10, marginBottom: 4, textAlign: "center", letterSpacing: 0.3 },
  statColV: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 14, textAlign: "center" },
  playlistPitchCta: { backgroundColor: "#1DB954", borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, flexDirection: "row", alignItems: "center", gap: 10 },
  playlistPitchCtaT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 14 },
  playlistPitchCtaS: { color: "#063b18", fontFamily: SF, fontSize: 11, marginTop: 1 },
  pitchBtnBig: { backgroundColor: "#1DB954", paddingVertical: 14, borderRadius: 999, alignItems: "center", marginTop: 12 },
  pitchBtnT: { color: "#000", fontFamily: SF_MED, fontWeight: "800", fontSize: 14, letterSpacing: 0.2 },
  pitchCard: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  pitchCardT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 14 },
  pitchCardS: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },
  pitchStatus: { fontFamily: SF_MED, fontWeight: "700", fontSize: 11, marginTop: 4 },
  pitchCost: { color: "#FFB400", fontFamily: SF_MED, fontWeight: "700", fontSize: 13 },

  // For Artists
  bigStat: { marginHorizontal: 16, marginTop: 16, padding: 18, borderRadius: 14 },
  bigStatLbl: { color: "#000A", fontFamily: SF_MED, fontWeight: "800", fontSize: 11, letterSpacing: 1 },
  bigStatVal: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 32, marginTop: 4, marginBottom: 8 },
  brk: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  brkL: { color: "#fff", fontFamily: SF, fontSize: 14 },
  brkV: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "800", fontSize: 14 },
  graphCard: { marginHorizontal: 16, marginTop: 16, padding: 14, borderRadius: 14, backgroundColor: "#141414" },
  graphT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13, marginBottom: 10 },
  graphM: { color: "#666", fontFamily: SF, fontSize: 10 },
  demoBox: { marginHorizontal: 16, padding: 14, borderRadius: 14, backgroundColor: "#141414" },
  demoSub: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "800", fontSize: 12, marginBottom: 8 },
  demoRow: { flexDirection: "row", alignItems: "center", gap: 8, marginVertical: 3 },
  demoL: { color: "#fff", fontFamily: SF, fontSize: 12, width: 70 },
  demoBar: { flex: 1, height: 8, backgroundColor: "#222", borderRadius: 4, overflow: "hidden" },
  demoFill: { height: "100%", backgroundColor: "#1DB954" },
  demoV: { color: "#888", fontFamily: SF_MED, fontWeight: "800", fontSize: 12, width: 38, textAlign: "right" },
  marketHeroCard: { marginHorizontal: 16, marginTop: 16, padding: 16, borderRadius: 18, backgroundColor: "#101915", borderWidth: 1, borderColor: "#1DB95444", flexDirection: "row", gap: 14, alignItems: "center" },
  marketHeroKicker: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "900", fontSize: 11, textTransform: "uppercase", letterSpacing: 1 },
  marketHeroTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 24, marginTop: 4, letterSpacing: -0.5 },
  marketHeroBody: { color: "#AEB7B1", fontFamily: SF, fontSize: 12, lineHeight: 17, marginTop: 6 },
  marketHeroSide: { width: 88, minHeight: 88, borderRadius: 18, backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center", padding: 8 },
  marketHeroNum: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 28, letterSpacing: -1 },
  marketHeroSmall: { color: "#000B", fontFamily: SF_MED, fontWeight: "800", fontSize: 10, textAlign: "center", marginTop: 2 },
  marketTopStrip: { flexDirection: "row", gap: 8, paddingHorizontal: 16, marginTop: 10 },
  marketTopChip: { flex: 1, padding: 10, borderRadius: 14, backgroundColor: "#151515", borderWidth: 1, borderColor: "#242424" },
  marketTopName: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 12 },
  marketTopMeta: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 10, marginTop: 4 },
  marketRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 11, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  marketRowTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 6 },
  marketName: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13 },
  marketShare: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "900", fontSize: 12 },
  marketBar: { height: 7, borderRadius: 999, backgroundColor: "#242424", overflow: "hidden" },
  marketBarFill: { height: "100%", borderRadius: 999, backgroundColor: "#1DB954" },
  marketMeta: { color: "#858585", fontFamily: SF, fontSize: 11, marginTop: 5 },
  marketStreams: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 13, minWidth: 64, textAlign: "right" },
  insightWrap: { paddingHorizontal: 16, gap: 8 },
  insightCard: { backgroundColor: "#141414", borderRadius: 14, padding: 13, borderWidth: 1, borderColor: "#262626" },
  insightTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 13 },
  insightBody: { color: "#aaa", fontFamily: SF, fontSize: 12, lineHeight: 17, marginTop: 5 },
  sectionHint: { color: "#666", fontFamily: SF, fontSize: 11, lineHeight: 16, paddingHorizontal: 16, marginTop: 4 },
  releaseMarketCard: { flexDirection: "row", alignItems: "center", gap: 12, marginHorizontal: 16, marginBottom: 10, padding: 10, borderRadius: 14, backgroundColor: "#141414", borderWidth: 1, borderColor: "#242424" },
  releaseMarketTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13 },
  releaseMarketMeta: { color: "#aaa", fontFamily: SF, fontSize: 11, marginTop: 2 },
  releaseMarketSub: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 10, marginTop: 4 },
  releaseMarketStreams: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 12, maxWidth: 76, textAlign: "right" },

  // Artist Page
  artistBanner: { height: 320, position: "relative" },
  artistBannerOrb: { position: "absolute", width: 220, height: 220, borderRadius: 120, top: -40, left: -50, backgroundColor: "#ffffff22" },
  artistBackBtn: { position: "absolute", top: 14, left: 14, width: 36, height: 36, borderRadius: 18, backgroundColor: "#0008", alignItems: "center", justifyContent: "center", zIndex: 5 },
  artistBannerBottom: { position: "absolute", bottom: 18, left: 18, right: 18 },
  verifiedTxt: { color: "#fff", fontFamily: SF, fontWeight: "700", fontSize: 12 },
  artistName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 40, marginTop: 4, letterSpacing: -1 },
  monthlyListeners: { color: "#fff", fontFamily: SF, fontSize: 13, marginTop: 4, opacity: 0.85 },
  metaStrip: { flexDirection: "row", paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  metaCol: { flex: 1 },
  metaL: { color: "#888", fontFamily: SF, fontSize: 9, textTransform: "uppercase", letterSpacing: 1 },
  metaV: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13, marginTop: 2 },

  actionRow: { flexDirection: "row", alignItems: "center", gap: 16, paddingHorizontal: 18, paddingVertical: 12 },
  followBtn: { borderWidth: 1.5, borderColor: "#fff", paddingHorizontal: 18, paddingVertical: 6, borderRadius: 20 },
  followBtnT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13 },
  shuffleBtn: { padding: 6 },
  playBigBtn: { width: 56, height: 56, borderRadius: 28, backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center" },
  popularRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 8 },
  popularPos: { color: "#aaa", fontFamily: SF_MED, fontWeight: "900", width: 18, fontSize: 13 },
  popularT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 14 },
  popularS: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 1 },

  pickCard: { flexDirection: "row", paddingHorizontal: 16, gap: 8, alignItems: "flex-end" },
  pickTag: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "800", fontSize: 10, letterSpacing: 1 },
  pickTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 18, marginTop: 4 },
  pickMeta: { color: "#888", fontFamily: SF, fontSize: 12, marginTop: 4 },

  albumName: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 13, marginTop: 8 },
  albumMeta: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },
  appearsCover: { width: 120, height: 120, borderRadius: 6, alignItems: "center", justifyContent: "center" },
  similarAvatar: { width: 110, height: 110, borderRadius: 55, alignItems: "center", justifyContent: "center" },
  similarAvatarT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 40 },
  achBadge: { flexDirection: "row", alignItems: "center", gap: 5, paddingHorizontal: 10, paddingVertical: 6, backgroundColor: "#141414", borderRadius: 999, borderWidth: 1, borderColor: "#FFD70044" },
  achT: { color: "#FFD700", fontFamily: SF_MED, fontWeight: "700", fontSize: 11 },

  aboutCard: { marginHorizontal: 16, backgroundColor: "#141414", padding: 18, borderRadius: 14 },
  aboutBig: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 36 },
  aboutLbl: { color: "#888", fontFamily: SF_MED, fontWeight: "800", fontSize: 11, letterSpacing: 1, marginTop: 2 },
  aboutBody: { color: "#ddd", fontFamily: SF, fontSize: 13, lineHeight: 19 },
  aboutRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 },
  aboutRL: { color: "#888", fontFamily: SF, fontSize: 12 },
  aboutRV: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },
  aboutAw: { color: "#fff", fontFamily: SF, fontSize: 12, marginTop: 4 },

  // About — premium streaming hero card (image bg + overlay + rank badge)
  aboutHero: {
    marginHorizontal: 16,
    height: 340,
    borderRadius: 22,
    overflow: "hidden",
    backgroundColor: "#1A1226",
    position: "relative",
    marginBottom: 12,
  },
  aboutHeroContent: { flex: 1, padding: 22, justifyContent: "flex-end" },
  aboutHeroAvatarRow: { flexDirection: "row", alignItems: "center", gap: 12, marginBottom: 14 },
  aboutHeroName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 22, letterSpacing: -0.5 },
  aboutHeroSub: { color: "#fff", fontFamily: SF, fontSize: 13, opacity: 0.85, marginTop: 3 },
  aboutHeroBio: { color: "#fff", fontFamily: SF, fontSize: 14, lineHeight: 22, opacity: 0.95 },
  rankBadge: {
    position: "absolute",
    top: -18,
    right: 16,
    width: 78,
    height: 78,
    borderRadius: 39,
    backgroundColor: "#1E66FF",
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 2.5,
    borderColor: "#FFFFFF",
    ...platformBoxShadow("#000", 0.5, 10, { width: 0, height: 6 }, 10),
  },
  rankBadgeMuted: {
    backgroundColor: "#1a2d5a",
    borderColor: "#FFFFFF88",
    ...platformBoxShadow("#000", 0.3, 10, { width: 0, height: 6 }, 10),
  },
  rankNum: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 22, letterSpacing: -1, lineHeight: 24 },
  rankLbl: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 9, marginTop: 1, letterSpacing: 0.4, opacity: 0.95 },
  rankLblOut: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 9, lineHeight: 12, textAlign: "center", paddingHorizontal: 6 },
  aboutSocialRow: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 14 },
  aboutSocialChip: { flexDirection: "row", alignItems: "center", gap: 5, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: "#FFFFFF1F", borderWidth: 1, borderColor: "#FFFFFF22" },
  aboutSocialT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 11 },

  // Clip tiles on artist page
  clipTile: { width: 140, height: 200, borderRadius: 14, overflow: "hidden", backgroundColor: "#141414", position: "relative" },
  clipTileImg: { width: "100%", height: "100%" },
  clipTileBottom: { position: "absolute", bottom: 10, left: 12, right: 12 },
  clipTileT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 13, letterSpacing: -0.2 },
  clipTileM: { color: "#FFFFFFAA", fontFamily: SF, fontSize: 10, marginTop: 4 },

  // Release / Playlist
  releaseHero: { paddingBottom: 24, paddingTop: 30, position: "relative" },
  releaseType: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 11, letterSpacing: 2, marginTop: 12, opacity: 0.85 },
  releaseTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 24, marginTop: 6, textAlign: "center", paddingHorizontal: 18 },
  releaseArtist: { color: "#fff", fontFamily: SF, fontSize: 14, opacity: 0.85, marginTop: 4 },
  trackRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8 },
  trackOrder: { color: "#888", fontFamily: SF_MED, fontWeight: "800", width: 22, textAlign: "center" },
  trackT: { color: "#fff", fontFamily: SF, fontSize: 14 },
  trackS: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 1 },
  trackDur: { color: "#888", fontFamily: SF, fontSize: 12 },
  releaseFoot: { color: "#666", fontFamily: SF, fontSize: 12, marginTop: 20, textAlign: "center" },
  playlistBigCover: { width: 200, height: 200, borderRadius: 8, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  plDesc: { color: "#ddd", fontFamily: SF, fontSize: 13, lineHeight: 18, marginTop: 4 },
  plMetaRow: { marginTop: 10 },
  plStats: { marginTop: 8 },
  plStatT: { color: "#888", fontFamily: SF, fontSize: 12 },

  // ── New Home v2 elements ──
  sectionHeaderRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, marginTop: 26, marginBottom: 8 },
  smfSectionInline: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 19, letterSpacing: -0.3 },
  seeAllT: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },

  // Streamify popular songs compact grid (2 columns)
  topSongsGrid: { paddingHorizontal: 12, flexDirection: "row", flexWrap: "wrap" },
  topSongTile: {
    width: (SCREEN_W - 24 - 8) / 2,
    marginHorizontal: 4,
    marginBottom: 8,
    backgroundColor: "#16161A",
    borderRadius: 10,
    padding: 8,
    flexDirection: "row",
    alignItems: "center",
  },
  topSongTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 13 },
  topSongMeta: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },
  topSongStreams: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 11, marginTop: 2 },

  // Streamify popular songs — horizontal carousel tile (~3 visible)
  topSongHTile: { width: 110, position: "relative" },
  topSongHPosBadge: {
    position: "absolute", top: 6, left: 6,
    backgroundColor: "#000C", paddingHorizontal: 7, paddingVertical: 2,
    borderRadius: 8, borderWidth: 1, borderColor: "#FFFFFF22",
  },
  topSongHPosT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 11 },
  topSongHTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 13, marginTop: 8 },
  topSongHArtist: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },
  topSongHStreams: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 11, marginTop: 2 },

  // Top Artists vertical row
  topArtistRow: { flexDirection: "row", alignItems: "center", paddingHorizontal: 16, paddingVertical: 10, gap: 12 },
  topArtistPos: { color: "#aaa", fontFamily: SF_MED, fontWeight: "800", fontSize: 14, width: 24, textAlign: "center" },
  topArtistAvatar: { width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center" },
  topArtistAvatarT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 20 },
  topArtistName: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 15 },
  topArtistMeta: { color: "#888", fontFamily: SF, fontSize: 12, marginTop: 2 },

  // Top Artists — horizontal carousel tile (Fans Also Like style)
  topArtistTile: { width: 110, alignItems: "center" },
  topArtistTileAvatarWrap: { position: "relative", width: 96, height: 96 },
  topArtistTilePosBadge: {
    position: "absolute", bottom: -2, right: -2,
    minWidth: 30, paddingHorizontal: 6, paddingVertical: 2,
    backgroundColor: "#1DB954", borderRadius: 12,
    borderWidth: 2, borderColor: "#0A0A0A",
    alignItems: "center", justifyContent: "center",
  },
  topArtistTilePosT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 11 },
  topArtistTileName: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 13, marginTop: 10, textAlign: "center" },
  topArtistTileMeta: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2, textAlign: "center" },

  // Placeholder for empty sections
  placeholderCard: { marginHorizontal: 16, marginTop: 6, padding: 18, borderRadius: 12, backgroundColor: "#141414", alignItems: "center", justifyContent: "center", gap: 8, borderWidth: 1, borderColor: "#1f1f1f" },
  placeholderT: { color: "#888", fontFamily: SF, fontSize: 13, textAlign: "center" },

  // Briefcase (For Artists) button on artist banner
  artistBriefcaseBtn: { position: "absolute", top: 14, right: 14, width: 38, height: 38, borderRadius: 19, backgroundColor: "#0009", alignItems: "center", justifyContent: "center", zIndex: 5, borderWidth: 1, borderColor: "#ffffff22" },
});
