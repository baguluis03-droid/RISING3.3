import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Image, RefreshControl, Modal, Animated, Easing, TextInput, Alert, Platform } from "react-native";
import * as ImagePicker from "expo-image-picker";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, getArtistId, assetUrl } from "@/src/api";
import { font } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";
import { POINTER_EVENTS_NONE, platformBoxShadow, platformTextShadow } from "@/src/utils/platformStyles";

/**
 * Billbowl — Sprint 2.6 Chart & Editorial Agent V2
 * - Keeps all V1.1 functionality: charts (Hot 100, Billbowl 200, Artist 100,
 *   Rising Watch), preview cards, chart detail sheet, article opening,
 *   View on Streamify, View Artist deeplink, weekly cache.
 * - Redesigned masthead with editorial ticker, editorial tab bar,
 *   featured Magazine hero, and a hybrid Article Detail that shifts to a
 *   light editorial reading canvas.
 * - Cover Story visual foundation is ready (dramatic hero, badge, larger
 *   title, prepared sidebar/interview styles).
 */

const BLACK = "#0A0A0A";
const YELLOW = "#FFC800";
const ACCENT = "#FF3D3D";
const RULE_DARK = "#1a1a1a";

const _truthyFrontendFlag = (value: any) =>
  String(value || "").trim().toLowerCase() === "true" ||
  String(value || "").trim() === "1" ||
  String(value || "").trim().toLowerCase() === "yes" ||
  String(value || "").trim().toLowerCase() === "on";

const FRONTEND_DEV_TOOLS_ENABLED =
  _truthyFrontendFlag(process.env.EXPO_PUBLIC_BILLBOWL_ENABLE_DEV_TOOLS);

const CHART_ORDER = ["hot100", "billbowl200", "artist100", "rising_watch"];

const CHART_META_FRONT: Record<
  string,
  { id: string; name: string; short: string; accent: string; tagline: string; kind: string }
> = {
  hot100: {
    id: "hot100", name: "Billbowl Hot 100", short: "Hot 100",
    accent: "#FF3DA5", tagline: "As 100 músicas mais quentes da semana", kind: "song",
  },
  billbowl200: {
    id: "billbowl200", name: "Billbowl 200", short: "Billbowl 200",
    accent: "#7B3CFF", tagline: "Os 200 maiores projetos do momento", kind: "album",
  },
  artist100: {
    id: "artist100", name: "Billbowl Artist 100", short: "Artist 100",
    accent: "#00E5FF", tagline: "Os 100 artistas mais influentes da semana", kind: "artist",
  },
  rising_watch: {
    id: "rising_watch", name: "Billbowl Rising Watch", short: "Rising Watch",
    accent: "#00E5FF", tagline: "Nomes em ascensão no radar Billbowl", kind: "rising",
  },
};

// ─── HELPERS ───────────────────────────────────────────────
function fmtCompact(n: number) {
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(1)}B`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n || 0);
}

function formatCategory(c?: string) {
  if (!c) return "Billbowl";
  const map: Record<string, string> = {
    chart_watch: "Chart Watch",
    weekly_recap: "Weekly Recap",
    new_number_one: "New #1",
    hot_shot_debut: "Hot Shot Debut",
    hot_shot_spotlight: "Hot Shot Spotlight",
    biggest_gainer: "Biggest Gainer",
    album_of_the_week: "Album of the Week",
    artist_on_the_rise: "Artist on the Rise",
    chart_battle: "Chart Battle",
    comeback_watch: "Comeback Watch",
    momentum_report: "Momentum Report",
    rising_watch_feature: "Rising Watch",
    breakthrough: "Breakthrough Track",
    playlist_impact: "Playlist Impact",
    festival_performance: "Festival Report",
    player_spotlight: "Player Spotlight",
    player_spotlight_debut: "Player Spotlight",
    player_spotlight_number_one: "Player Spotlight",
    player_spotlight_new_peak: "Player Spotlight",
    player_spotlight_climb: "Player Spotlight",
    cover_story: "Cover Story",
  };
  return map[c] || c.replace(/_/g, " ").toUpperCase();
}


// ─── MAGAZINE COVER TEXT HELPERS ───────────────────────────
function getCoverFirstName(name?: any): string {
  const clean = String(name || "")
    .replace(/^@+/, "")
    .replace(/[\n\r\t]+/g, " ")
    .trim();
  if (!clean || clean === "—" || clean.toLowerCase() === "player") return "ARTISTA";
  const first = (clean.split(/\s+/)[0] || clean).replace(/[^A-Za-zÀ-ÿ0-9'’-]/g, "");
  return (first || clean).toUpperCase();
}

function cleanMagazineLine(value: any, fallback: string, max = 52): string {
  const raw = String(value || "")
    .replace(/[\n\r\t]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const safe = raw || fallback;
  return safe.length > max ? `${safe.slice(0, max - 1).trim()}…` : safe;
}

function stackMagazineLine(value: any, fallback: string, maxWords = 5): string {
  const line = cleanMagazineLine(value, fallback, 44).toUpperCase();
  const words = line.split(/\s+/).filter(Boolean).slice(0, maxWords);
  if (words.length <= 2) return words.join("\n");
  if (words.length === 3) return `${words[0]}\n${words[1]}\n${words[2]}`;
  if (words.length === 4) return `${words[0]} ${words[1]}\n${words[2]}\n${words[3]}`;
  return `${words[0]} ${words[1]}\n${words[2]} ${words[3]}\n${words[4]}`;
}



function compactCoverKey(value: any): string {
  return String(value || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "")
    .slice(0, 52);
}

function extractCoverArtistFromText(value: any): string {
  let text = String(value || "")
    .replace(/[\n\r\t]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!text) return "";
  text = text
    .replace(/^Weekly Recap\s*[—:-]\s*Semana\s*\d+/i, "")
    .replace(/^Rising Watch\s*[—:-]\s*/i, "")
    .replace(/^Streaming Surge\s*[—:-]\s*/i, "")
    .replace(/^Chart Battle\s*[—:-]\s*/i, "")
    .replace(/^Hot 100\s*[—:-]\s*/i, "")
    .replace(/^Billbowl\s*[—:-]\s*/i, "")
    .trim();
  const m = text.match(/^([A-ZÀ-Ý][\wÀ-ÿ'’.-]+(?:\s+[A-ZÀ-Ý][\wÀ-ÿ'’.-]+){0,2})\b/);
  return (m?.[1] || "").trim();
}

function normalizeBillbowlArticleHeadline(article: any, coverArtistName?: string): string | null {
  if (!article || article?.category === "cover_story" || article?.is_cover_story) return null;
  const category = String(article.category || article.type || "").toLowerCase();
  const raw = String(
    article.side_title ||
    article.title ||
    article.headline ||
    article.sub_headline ||
    article.dek ||
    article.subtitle ||
    "",
  )
    .replace(/[\n\r\t]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!raw) return null;

  const title = raw
    .replace(/^Cover Story\s*[:—-]\s*/i, "")
    .replace(/^Billbowl\s*[:—-]\s*/i, "")
    .replace(/^ANÁLISE DE DADOS\s*[:—-]?\s*/i, "")
    .replace(/\bBillbowl\b/gi, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!title || /^(player|artista)$/i.test(title)) return null;

  const artist = extractCoverArtistFromText(title) || extractCoverArtistFromText(article.artist_name || article.related_artist_name || "");
  const artistShort = artist ? getCoverFirstName(artist) : "";
  const coverShort = coverArtistName ? getCoverFirstName(coverArtistName) : "";
  const artistForDek = artistShort && artistShort !== coverShort ? artistShort : "";

  if (/weekly recap/i.test(title) || /weekly[_\s-]?recap/i.test(category)) {
    return "A SEMANA NAS CHARTS";
  }
  if (/rising watch/i.test(title) || /rising[_\s-]?watch/i.test(category)) {
    return artistForDek ? `RISING WATCH: ${artistForDek}` : "RISING WATCH";
  }
  if (/streaming surge/i.test(title) || /streaming[_\s-]?surge|playlist/i.test(category)) {
    return artistForDek ? `STREAMING SURGE: ${artistForDek}` : "STREAMING SURGE";
  }
  if (/chart battle/i.test(title) || /chart[_\s-]?battle/i.test(category)) {
    return "CHART BATTLE";
  }
  if (/hot\s*100|#\s*1|n[ºo]?\s*1|topo da hot/i.test(title)) {
    return "DO TOPO DA HOT 100";
  }
  if (/billbowl\s*200|album|álbum|ep\b/i.test(title)) {
    return "BILLBOWL 200 EM FOCO";
  }
  if (/escolha da redação|escolha editorial|cover issue/i.test(title)) {
    return null;
  }

  const noPrefix = title
    .replace(/^[A-ZÀ-Ý ]{3,24}\s*[—:-]\s*/i, "")
    .replace(/\s+[—-]\s+Semana\s*\d+$/i, "")
    .trim();
  return cleanMagazineLine(noPrefix, "", 38).toUpperCase() || null;
}

function buildCoverLinesFromBillbowlNews(articles: any[], fallbackLines: string[], coverArtistName?: string): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  const seenArtists = new Set<string>();
  const add = (line: any, artistHint?: any) => {
    const clean = String(line || "").replace(/\s+/g, " ").trim();
    if (!clean || /escolha da redação|escolha editorial|cover issue/i.test(clean)) return;
    const artistKey = compactCoverKey(artistHint || extractCoverArtistFromText(clean));
    if (artistKey && seenArtists.has(artistKey)) return;
    const key = compactCoverKey(clean);
    if (!key || seen.has(key)) return;
    seen.add(key);
    if (artistKey) seenArtists.add(artistKey);
    out.push(clean.toUpperCase());
  };

  for (const article of Array.isArray(articles) ? articles : []) {
    const line = normalizeBillbowlArticleHeadline(article, coverArtistName);
    if (!line) continue;
    add(line, article?.artist_name || article?.related_artist_name);
    if (out.length >= 3) break;
  }
  for (const line of fallbackLines || []) {
    if (out.length >= 3) break;
    const normalized = normalizeBillbowlArticleHeadline({ title: line }, coverArtistName) || cleanMagazineLine(line, "", 38);
    add(normalized);
  }
  const premiumFallbacks = ["A SEMANA NAS CHARTS", "STREAMING SURGE", "O FUTURO DO POP"];
  for (const line of premiumFallbacks) {
    if (out.length >= 3) break;
    add(line);
  }
  return out.slice(0, 3);
}

function sanitizeCoverFeatureHeadline(value: any, artistFirstName: string): string {
  const raw = String(value || "").replace(/[\n\r\t]+/g, " ").replace(/\s+/g, " ").trim();
  if (!raw || /player|artista|escolha da redação|escolha editorial/i.test(raw)) {
    return `${artistFirstName} NO CENTRO DO POP`;
  }
  return raw
    .replace(/\bBillbowl\b/gi, "")
    .replace(/\s+/g, " ")
    .trim();
}

function normalizeCoverHexColor(value: any, fallback: string): string {
  const raw = String(value || "").trim();
  if (/^#[0-9A-Fa-f]{6}$/.test(raw)) return raw.toUpperCase();
  return fallback;
}

function buildEditorialCoverLines(input: {
  artistFirstName: string;
  headline: string;
  subheadline?: string;
  coverLines: string[];
}) {
  const lines = Array.isArray(input.coverLines) ? input.coverLines : [];
  const h = sanitizeCoverFeatureHeadline(input.headline, input.artistFirstName);
  const sub = cleanMagazineLine(input.subheadline, "O momento que virou capa", 56);
  const l0 = cleanMagazineLine(lines[0], "A SEMANA NAS CHARTS", 54);
  const l1 = cleanMagazineLine(lines[1], "STREAMING SURGE", 54);
  const l2 = cleanMagazineLine(lines[2], "O FUTURO DO POP", 54);
  return {
    leftMain: stackMagazineLine(l0, "A SEMANA NAS CHARTS", 5),
    leftDek: cleanMagazineLine(sub, "O MOMENTO QUE VIROU CAPA", 72).toUpperCase(),
    smallLabel: stackMagazineLine(l1, "HOT 100 BREAKOUTS", 4),
    smallDek: cleanMagazineLine(l1, "OS NÚMEROS QUE MOVERAM A SEMANA", 58).toUpperCase(),
    rightMain: stackMagazineLine(l2, "INSIDE THE HYPE MACHINE", 5),
    rightDek: cleanMagazineLine(l2, "FANDOM, STREAMING E MOMENTO CULTURAL", 64).toUpperCase(),
    future: stackMagazineLine(h, `${input.artistFirstName} NO CENTRO DO POP`, 5),
    futureDek: `SUPERFANS.
SUPERSTREAMS.
SUPERSTARS.
WHAT'S NEXT?`,
    artistMeta: "CONFIDENCE. CHAOS. CHARTS.",
  };}

// ─── COVER ART ─────────────────────────────────────────────
function CoverArt({
  b64, imageUrl, color = "#7B3CFF", size = 56, title = "", radius = 6, kind = "song",
}: {
  b64?: string | null;
  imageUrl?: string | null;
  color?: string;
  size?: number;
  title?: string;
  radius?: number;
  kind?: string;
}) {
  const [failed, setFailed] = useState(false);
  const uri = !failed && (
    b64 ? `data:image/png;base64,${b64}` :
    imageUrl ? assetUrl(imageUrl) : null
  );
  const isArtist = kind === "artist";
  const finalRadius = isArtist ? size / 2 : radius;
  if (uri) {
    return (
      <Image
        source={{ uri }}
        style={{ width: size, height: size, borderRadius: finalRadius, backgroundColor: color }}
        resizeMode="cover"
        onError={() => setFailed(true)}
      />
    );
  }
  return (
    <View
      style={{
        width: size, height: size, borderRadius: finalRadius,
        backgroundColor: color, alignItems: "center", justifyContent: "center",
      }}
    >
      <Text style={{
        color: "#fff", fontWeight: "800", fontSize: size * 0.36,
        fontFamily: font.display,
      }}>
        {(title || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}

// ─── HERO IMAGE (article detail) ───────────────────────────
function HeroImage({ b64, imageUrl, color, title, height = 240 }: any) {
  const [failed, setFailed] = useState(false);
  const uri = !failed && (
    b64 ? `data:image/png;base64,${b64}` :
    imageUrl ? assetUrl(imageUrl) : null
  );
  return (
    <View style={{ height, backgroundColor: color || "#111", overflow: "hidden" }}>
      {uri ? (
        <Image
          source={{ uri }}
          style={{ width: "100%", height: "100%" }}
          resizeMode="cover"
          onError={() => setFailed(true)}
        />
      ) : (
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
          <Text style={{
            color: "#fff", fontFamily: font.display, fontWeight: "900",
            fontSize: 84, opacity: 0.25,
          }}>
            {(title || "B").charAt(0).toUpperCase()}
          </Text>
        </View>
      )}
    </View>
  );
}

// Approved Billbowl icon asset (kept in the module for the Social grid;
// intentionally not rendered inside the in-app masthead per V1.2.4 spec).
// ─── CARD THUMB (fills parent, clean crop, letter fallback) ─
function CardThumb({ b64, imageUrl, color, title }: any) {
  const [failed, setFailed] = useState(false);
  const uri = !failed && (
    b64 ? `data:image/png;base64,${b64}` :
    imageUrl ? assetUrl(imageUrl) : null
  );
  return (
    <View style={{
      width: "100%", height: "100%",
      backgroundColor: color || "#141414",
      alignItems: "center", justifyContent: "center",
    }}>
      {uri ? (
        <Image
          source={{ uri }}
          style={{ width: "100%", height: "100%" }}
          resizeMode="cover"
          onError={() => setFailed(true)}
        />
      ) : (
        <Text style={{
          color: "#fff", fontFamily: font.display, fontWeight: "900",
          fontSize: 40, opacity: 0.3,
        }}>
          {(title || "B").charAt(0).toUpperCase()}
        </Text>
      )}
    </View>
  );
}

// ─── CHART BATTLE COLLAGE (2–3 artist columns) ─────────────
function ChartBattleCollage({ artists }: { artists: any[] }) {
  const list = (artists || []).filter(Boolean).slice(0, 3);
  return (
    <View
      style={{ width: "100%", height: "100%", flexDirection: "row" }}
      testID="billbowl-chart-battle-collage"
    >
      {list.map((a: any, i: number) => (
        <View
          key={`${a.artist_name || i}-${i}`}
          style={{
            flex: 1,
            borderLeftWidth: i > 0 ? 1 : 0,
            borderLeftColor: "#000",
            overflow: "hidden",
          }}
        >
          <CardThumb
            b64={a.avatar_b64 || a.cover_b64}
            imageUrl={a.avatar_url || a.cover_image_url || a.cover_asset}
            color={a.cover_color}
            title={a.artist_name}
          />
        </View>
      ))}
      {/* Subtle unifying dark overlay */}
      <View
        style={[StyleSheet.absoluteFillObject, { backgroundColor: "#00000026" }, POINTER_EVENTS_NONE]}
      />
    </View>
  );
}

function hasBattleCollage(article: any): boolean {
  return (
    article?.category === "chart_battle" &&
    Array.isArray(article?.related_artists) &&
    article.related_artists.filter(Boolean).length >= 2
  );
}


const BARCODE_BARS = Array.from({ length: 22 }, (_, i) => ((i * 37 + 11) % 3) + 1);

// ─── V1.4 — Cover typography + independent text colors ─────
type CoverTypographyRoleStyle = {
  fontFamily?: string;
  fontWeight?: any;
  fontStyle?: "normal" | "italic";
  letterSpacing?: number;
  textTransform?: "none" | "uppercase" | "lowercase" | "capitalize";
  fontSize?: number;
  lineHeight?: number;
};
type CoverTypographyStyle = {
  artist?: CoverTypographyRoleStyle;
  headline?: CoverTypographyRoleStyle;
  coverLines?: CoverTypographyRoleStyle;
  bottomLine?: CoverTypographyRoleStyle;
  issueLabel?: CoverTypographyRoleStyle;
  subheadline?: CoverTypographyRoleStyle;
};

const COVER_FONT_FAMILIES = {
  editorialSerif: "Georgia",
  newspaper: "Times New Roman",
  fashion: "Didot",
  roman: "Bodoni 72",
  pop: font.display,
  clean: font.body,
  condensed: "Avenir Next Condensed",
  industry: "Arial Narrow",
  mono: "Courier New",
  soft: "Palatino",
};

function makeCoverTypography(opts: {
  primary: string;
  secondary: string;
  artistWeight?: any;
  headlineWeight?: any;
  smallWeight?: any;
  artistItalic?: boolean;
  headlineItalic?: boolean;
  artistSpacing?: number;
  headlineSpacing?: number;
  smallSpacing?: number;
  artistSize?: number;
  headlineSize?: number;
  headlineLineHeight?: number;
}): CoverTypographyStyle {
  return {
    artist: {
      fontFamily: opts.primary,
      fontWeight: opts.artistWeight || "900",
      fontStyle: opts.artistItalic ? "italic" : "normal",
      letterSpacing: opts.artistSpacing ?? -0.6,
      textTransform: "uppercase",
      ...(opts.artistSize ? { fontSize: opts.artistSize } : null),
    },
    headline: {
      fontFamily: opts.primary,
      fontWeight: opts.headlineWeight || "800",
      fontStyle: opts.headlineItalic ? "italic" : "normal",
      letterSpacing: opts.headlineSpacing ?? -0.2,
      textTransform: "uppercase",
      ...(opts.headlineSize ? { fontSize: opts.headlineSize } : null),
      ...(opts.headlineLineHeight ? { lineHeight: opts.headlineLineHeight } : null),
    },
    coverLines: {
      fontFamily: opts.secondary,
      fontWeight: opts.smallWeight || "800",
      letterSpacing: opts.smallSpacing ?? 1.3,
      textTransform: "uppercase",
    },
    bottomLine: {
      fontFamily: opts.secondary,
      fontWeight: opts.smallWeight || "800",
      letterSpacing: (opts.smallSpacing ?? 1.3) + 0.9,
      textTransform: "uppercase",
    },
    issueLabel: {
      fontFamily: opts.secondary,
      fontWeight: opts.smallWeight || "800",
      letterSpacing: (opts.smallSpacing ?? 1.3) + 0.8,
      textTransform: "uppercase",
    },
    subheadline: {
      fontFamily: opts.secondary,
      fontWeight: opts.smallWeight || "800",
      letterSpacing: opts.smallSpacing ?? 1.2,
      textTransform: "uppercase",
    },
  };
}

const COVER_TYPOGRAPHY_STYLES: Record<string, CoverTypographyStyle> = {
  editorial_serif: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.editorialSerif,
    secondary: COVER_FONT_FAMILIES.clean,
    artistWeight: "700",
    headlineWeight: "700",
    smallWeight: "800",
    headlineSpacing: -0.8,
    artistSpacing: -1.1,
    headlineSize: 25,
    headlineLineHeight: 26,
  }),
  newspaper_serif: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.newspaper,
    secondary: COVER_FONT_FAMILIES.industry,
    artistWeight: "700",
    headlineWeight: "700",
    smallWeight: "900",
    headlineSpacing: -1.2,
    artistSpacing: -1.4,
    smallSpacing: 1.7,
    headlineSize: 26,
    headlineLineHeight: 26,
  }),
  fashion_luxe: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.fashion,
    secondary: COVER_FONT_FAMILIES.clean,
    artistWeight: "700",
    headlineWeight: "600",
    artistItalic: true,
    headlineItalic: true,
    artistSpacing: 0.2,
    headlineSpacing: 0.4,
    smallSpacing: 1.8,
  }),
  modern_pop: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.pop,
    secondary: COVER_FONT_FAMILIES.clean,
    artistWeight: "900",
    headlineWeight: "900",
    smallWeight: "900",
    artistSpacing: -1.7,
    headlineSpacing: -0.8,
    smallSpacing: 1.1,
    artistSize: 48,
    headlineSize: 23,
    headlineLineHeight: 24,
  }),
  condensed_charts: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.condensed,
    secondary: COVER_FONT_FAMILIES.industry,
    artistWeight: "900",
    headlineWeight: "900",
    smallWeight: "900",
    artistSpacing: 0.4,
    headlineSpacing: 0.2,
    smallSpacing: 2.2,
    headlineSize: 24,
    headlineLineHeight: 24,
  }),
  clean_sans: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.clean,
    secondary: COVER_FONT_FAMILIES.clean,
    artistWeight: "800",
    headlineWeight: "700",
    smallWeight: "700",
    artistSpacing: 0.8,
    headlineSpacing: 0.4,
    smallSpacing: 1.5,
  }),
  industrial_mono: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.mono,
    secondary: COVER_FONT_FAMILIES.mono,
    artistWeight: "800",
    headlineWeight: "800",
    smallWeight: "800",
    artistSpacing: -1.2,
    headlineSpacing: -0.8,
    smallSpacing: 0.4,
    headlineSize: 20,
    headlineLineHeight: 21,
  }),
  soft_magazine: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.soft,
    secondary: COVER_FONT_FAMILIES.clean,
    artistWeight: "700",
    headlineWeight: "700",
    smallWeight: "700",
    artistItalic: true,
    headlineSpacing: -0.3,
    artistSpacing: -0.5,
    smallSpacing: 1.4,
  }),
  classic_roman: makeCoverTypography({
    primary: COVER_FONT_FAMILIES.roman,
    secondary: COVER_FONT_FAMILIES.industry,
    artistWeight: "700",
    headlineWeight: "700",
    smallWeight: "900",
    headlineSpacing: -0.9,
    artistSpacing: -1.0,
    smallSpacing: 2.0,
  }),
  street_bold: makeCoverTypography({
    primary: "Impact",
    secondary: COVER_FONT_FAMILIES.pop,
    artistWeight: "900",
    headlineWeight: "900",
    smallWeight: "900",
    artistSpacing: 0.4,
    headlineSpacing: 0.4,
    smallSpacing: 1.0,
    headlineSize: 23,
    headlineLineHeight: 24,
  }),

  // Legacy aliases kept for old saves/invites.
  classic_editorial: makeCoverTypography({ primary: COVER_FONT_FAMILIES.editorialSerif, secondary: COVER_FONT_FAMILIES.clean, artistWeight: "700", headlineWeight: "700", smallWeight: "800" }),
  bold_pop: makeCoverTypography({ primary: COVER_FONT_FAMILIES.pop, secondary: COVER_FONT_FAMILIES.clean, artistWeight: "900", headlineWeight: "900", smallWeight: "900" }),
  condensed_industry: makeCoverTypography({ primary: COVER_FONT_FAMILIES.condensed, secondary: COVER_FONT_FAMILIES.industry, artistWeight: "900", headlineWeight: "900", smallWeight: "900" }),
  minimal_clean: makeCoverTypography({ primary: COVER_FONT_FAMILIES.clean, secondary: COVER_FONT_FAMILIES.clean, artistWeight: "600", headlineWeight: "500", smallWeight: "600" }),
};
const COVER_TYPOGRAPHY_STYLE_KEYS = [
  "editorial_serif",
  "newspaper_serif",
  "fashion_luxe",
  "modern_pop",
  "condensed_charts",
  "clean_sans",
  "industrial_mono",
  "soft_magazine",
  "classic_roman",
  "street_bold",
];

type CoverTextPalette = {
  primary?: string;
  secondary?: string;
  artistName?: string;
  headline?: string;
  mainTitle?: string;
  subheadline?: string;
  coverLines?: string;
  issueLabel?: string;
  bottomLine?: string;
  sideLabel?: string;
  exclusiveLabel?: string;
  barcode?: string;
  accent?: string;
  shadow?: string;
  overlayStrength?: number;
};

type CoverTextColorChoice = { label: string; value: string };
const COVER_TEXT_COLOR_CHOICES: Record<string, CoverTextColorChoice> = {
  white: { label: "WHITE", value: "#F7F7F2" },
  cream: { label: "CREAM", value: "#FFF6E0" },
  black: { label: "BLACK", value: "#0A0A0A" },
  ink: { label: "INK", value: "#2A2A2A" },
  gold: { label: "GOLD", value: "#D6B35A" },
  champagne: { label: "CHAMPAGNE", value: "#F5E4B0" },
  rose: { label: "ROSE", value: "#E8A9BA" },
  hot_pink: { label: "PINK", value: "#FF2D95" },
  red: { label: "RED", value: "#FF2C2C" },
  burgundy: { label: "BURGUNDY", value: "#B93A4A" },
  blue: { label: "BLUE", value: "#8FB0FF" },
  cyan: { label: "CYAN", value: "#00E5FF" },
  emerald: { label: "EMERALD", value: "#8AE0B0" },
  violet: { label: "VIOLET", value: "#E9CBFF" },
};

function _makePalette(input: {
  primary: string;
  secondary: string;
  accent?: string;
  barcode?: string;
  shadow?: string;
  overlayStrength?: number;
}): CoverTextPalette {
  const primary = input.primary;
  const secondary = input.secondary;
  const accent = input.accent || secondary || primary;
  return {
    primary,
    secondary,
    artistName: primary,
    headline: primary,
    mainTitle: primary,
    subheadline: secondary,
    coverLines: secondary,
    issueLabel: secondary,
    bottomLine: secondary,
    sideLabel: secondary,
    exclusiveLabel: secondary,
    barcode: input.barcode || primary,
    accent,
    shadow: input.shadow,
    overlayStrength: input.overlayStrength,
  };
}

function buildCoverTextPalette(primary: any, secondary: any, fallback?: CoverTextPalette): CoverTextPalette {
  const fallbackPrimary = fallback?.primary || fallback?.artistName || "#F7F7F2";
  const fallbackSecondary = fallback?.secondary || fallback?.coverLines || "#E8A9BA";
  const p = normalizeCoverHexColor(primary, fallbackPrimary);
  const s2 = normalizeCoverHexColor(secondary, fallbackSecondary);
  const darkPrimary = p === "#0A0A0A" || p === "#2A2A2A";
  return _makePalette({
    primary: p,
    secondary: s2,
    accent: s2,
    barcode: darkPrimary ? p : "#0A0A0A",
    shadow: darkPrimary ? "rgba(255,255,255,0.5)" : "rgba(0,0,0,0.58)",
    overlayStrength: darkPrimary ? 0.16 : (fallback?.overlayStrength ?? 0.5),
  });
}

const COVER_TEXT_COLOR_STYLES: Record<string, CoverTextPalette> = {
  champagne_gold: _makePalette({ primary: "#F5E4B0", secondary: "#FFF6E0", accent: "#D6B35A", barcode: "#F5E4B0", shadow: "rgba(0,0,0,0.55)", overlayStrength: 0.55 }),
  silver_black: _makePalette({ primary: "#FFFFFF", secondary: "#B8B8BE", accent: "#E4E4E7", barcode: "#FFFFFF", shadow: "rgba(0,0,0,0.6)", overlayStrength: 0.6 }),
  deep_burgundy: _makePalette({ primary: "#FFE9D2", secondary: "#E8A77A", accent: "#8E1B2A", barcode: "#FFE9D2", shadow: "rgba(30,0,10,0.7)", overlayStrength: 0.65 }),
  royal_blue: _makePalette({ primary: "#FFFFFF", secondary: "#8FB0FF", accent: "#2A4BFF", barcode: "#DDE7FF", shadow: "rgba(0,10,50,0.65)", overlayStrength: 0.55 }),
  emerald_luxury: _makePalette({ primary: "#F1E4B8", secondary: "#8AE0B0", accent: "#0F8A55", barcode: "#F1E4B8", shadow: "rgba(0,25,15,0.65)", overlayStrength: 0.6 }),
  hot_pink_pop: _makePalette({ primary: "#FF2D95", secondary: "#FFFFFF", accent: "#FF2D95", barcode: "#FFFFFF", shadow: "rgba(0,0,0,0.55)", overlayStrength: 0.45 }),
  ice_blue: _makePalette({ primary: "#EAF9FF", secondary: "#9ADCFF", accent: "#00C6FF", barcode: "#EAF9FF", shadow: "rgba(0,20,40,0.55)", overlayStrength: 0.5 }),
  cream_editorial: _makePalette({ primary: "#FFFAE8", secondary: "#C2A667", accent: "#C2A667", barcode: "#FFFAE8", shadow: "rgba(20,10,0,0.6)", overlayStrength: 0.55 }),
  violet_neon: _makePalette({ primary: "#E9CBFF", secondary: "#FFFFFF", accent: "#8A2BE2", barcode: "#E9CBFF", shadow: "rgba(10,0,30,0.65)", overlayStrength: 0.55 }),
  red_heat: _makePalette({ primary: "#FF2C2C", secondary: "#FFF3E4", accent: "#FF2C2C", barcode: "#FFF3E4", shadow: "rgba(0,0,0,0.6)", overlayStrength: 0.5 }),
  monochrome_white: _makePalette({ primary: "#FFFFFF", secondary: "#C4C4CA", accent: "#FFFFFF", barcode: "#FFFFFF", shadow: "rgba(0,0,0,0.7)", overlayStrength: 0.6 }),
  black_ink: _makePalette({ primary: "#0A0A0A", secondary: "#3F3F46", accent: "#0A0A0A", barcode: "#0A0A0A", shadow: "rgba(255,255,255,0.6)", overlayStrength: 0.12 }),
};

const TYPOGRAPHY_SHORT_LABELS: Record<string, string> = {
  editorial_serif: "SERIF",
  newspaper_serif: "NEWSPAPER",
  fashion_luxe: "FASHION",
  modern_pop: "POP",
  condensed_charts: "CHARTS",
  clean_sans: "CLEAN",
  industrial_mono: "MONO",
  soft_magazine: "SOFT",
  classic_roman: "ROMAN",
  street_bold: "STREET",
  classic_editorial: "CLASSIC",
  bold_pop: "POP",
  condensed_industry: "INDUSTRY",
  minimal_clean: "MINIMAL",
};
const TEXT_COLOR_SHORT_LABELS: Record<string, string> = Object.fromEntries(
  Object.entries(COVER_TEXT_COLOR_CHOICES).map(([k, v]) => [k, v.label]),
);

// ─── EDITORIAL SECTION HEADER (yellow rule + label) ────────
function EditorialSectionHead({ label, accent = YELLOW, kicker }: { label: string; accent?: string; kicker?: string }) {
  return (
    <View style={s.sectionHeadWrap}>
      <View style={[s.sectionHeadRule, { backgroundColor: accent }]} />
      {kicker ? <Text style={[s.sectionHeadKicker, { color: accent }]}>{kicker}</Text> : null}
      <Text style={s.sectionHeadLabel}>{label}</Text>
    </View>
  );
}

// ─── RADAR TICKER (pulsing dot + true right-to-left marquee) ─
function RadarTicker({ items }: { items: string[] }) {
  const list = useMemo(
    () => (items && items.length ? items : ["This week's edition"]),
    [items],
  );
  const pulse = useRef(new Animated.Value(0)).current;
  const scroll = useRef(new Animated.Value(0)).current;
  const [textWidth, setTextWidth] = useState(0);

  // Build one joined marquee sentence and duplicate it for a seamless loop.
  // V1.3 — star separator between headlines (editorial ticker look).
  const joined = useMemo(
    () => list.join("   ✦   ") + "   ✦   ",
    [list],
  );

  // Reset the measured width when the content changes so the marquee
  // restarts cleanly with the new headline set (e.g. week change).
  useEffect(() => {
    // Start with a conservative text-width estimate so the ticker never sits
    // frozen while RN Web waits to report layout. Real measurements below
    // replace the estimate as soon as the track is mounted.
    setTextWidth(Math.max(320, joined.length * 7.4));
    scroll.setValue(0);
  }, [joined, scroll]);

  // Pulsing dot: black -> red -> black, subtle & premium.
  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1,
          duration: 900,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: false,
        }),
        Animated.timing(pulse, {
          toValue: 0,
          duration: 900,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: false,
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);

  // Marquee: translate one full text-width to the left, then loop.
  // Depends on joined so it resets cleanly when items change.
  useEffect(() => {
    if (!textWidth) return;
    scroll.setValue(0);
    // Speed: ~60 px/s — smooth and readable.
    const duration = Math.max(6000, textWidth * 22);
    const loop = Animated.loop(
      Animated.timing(scroll, {
        toValue: -textWidth,
        duration,
        easing: Easing.linear,
        // React Native Web can freeze transform animations when the native
        // driver is requested inside a non-scrolling horizontal ScrollView.
        // Native keeps the driver; web uses the reliable JS driver.
        useNativeDriver: Platform.OS !== "web",
        isInteraction: false,
      }),
    );
    loop.start();
    return () => loop.stop();
  }, [textWidth, scroll, joined]);

  const dotBg = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: ["#0A0A0A", "#E60000"],
  });
  const haloScale = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: [1, 1.9],
  });
  const haloOpacity = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: [0.55, 0],
  });

  return (
    <View style={s.ticker} testID="billbowl-ticker">
      {/* Fixed left cluster: pulsing dot + ON THE RADAR label */}
      <View style={s.tickerFixed}>
        <View style={s.tickerDotWrap}>
          <Animated.View
            style={[
              s.tickerDotHalo,
              { transform: [{ scale: haloScale }], opacity: haloOpacity },
            ]}
          />
          <Animated.View
            style={[s.tickerDot, { backgroundColor: dotBg }]}
            testID="billbowl-ticker-dot"
          />
        </View>
        <Text style={s.tickerLabel}>ON THE RADAR</Text>
        <View style={s.tickerSep} />
      </View>

      {/* Marquee viewport — horizontal ScrollView gives the Text an
          unbounded width constraint on BOTH native and web, so the full
          joined sentence renders (no ellipsis clip at viewport width and
          no "stuck on the first headline" effect). Scrolling is disabled;
          the translateX animation does the movement. */}
      <View style={s.tickerViewport}>
        <ScrollView
          horizontal
          scrollEnabled={false}
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={{ alignItems: "center", flexGrow: 0 }}
          style={[{ flexGrow: 0 }, POINTER_EVENTS_NONE]}
          onContentSizeChange={(width) => {
            // Two identical copies live in the track. Content-size is a more
            // reliable measurement on RN Web than Text.onLayout alone.
            const single = Number(width || 0) / 2;
            if (single > 1 && Math.abs(single - textWidth) > 1) setTextWidth(single);
          }}
        >
          <Animated.View
            key={joined}
            style={[
              s.tickerTrack,
              { transform: [{ translateX: scroll }] },
            ]}
            testID="billbowl-ticker-track"
          >
            {/* First copy (measured) */}
            <Text
              style={s.tickerText}
              numberOfLines={1}
              onLayout={(e) => {
                const w = e.nativeEvent.layout.width;
                if (w && Math.abs(w - textWidth) > 1) setTextWidth(w);
              }}
              testID="billbowl-ticker-text"
            >
              {joined}
            </Text>
            {/* Duplicated copy for seamless loop */}
            <Text style={s.tickerText} numberOfLines={1}>
              {joined}
            </Text>
          </Animated.View>
        </ScrollView>
      </View>
    </View>
  );
}

// ─── HEADER / MASTHEAD ─────────────────────────────────────
function BillbowlHeader({ label, radarItems, showTicker, onBack }: any) {
  const router = useRouter();
  return (
    <View testID="billbowl-header">
      {/* Live marquee radar ticker */}
      {showTicker ? <RadarTicker items={radarItems || []} /> : null}

      {/* Masthead — lowercase wordmark only, no icon */}
      <View style={s.masthead}>
        <Pressable
          onPress={onBack || (() => router.back())}
          testID="billbowl-back-btn"
          style={s.backBtn}
          hitSlop={8}
        >
          <Ionicons name="chevron-back" size={22} color="#fff" />
        </Pressable>

        <View style={s.mastheadCenter}>
          <Text style={s.logoWordmark} testID="billbowl-logo">billbowl</Text>
          {label ? (
            <View style={s.mastheadSubRow}>
              <View style={s.mastheadSubRule} />
              <Text style={s.headerSub}>{label}</Text>
              <View style={s.mastheadSubRule} />
            </View>
          ) : null}
        </View>

        <View style={{ width: 32 }} />
      </View>

      {/* Thin bottom accent line for a serious masthead feel */}
      <View style={s.mastheadAccent} />
    </View>
  );
}

// ─── EDITORIAL NAV ─────────────────────────────────────────
function TabBar({ current, onChange }: any) {
  const tabs = [
    { id: "home", label: "Home" },
    { id: "charts", label: "Charts" },
    { id: "magazine", label: "Magazine" },
  ];
  return (
    <View style={s.tabBar} testID="billbowl-tab-bar">
      {tabs.map((t) => {
        const active = current === t.id;
        return (
          <Pressable
            key={t.id}
            onPress={() => onChange(t.id)}
            style={s.tabBtn}
            testID={`billbowl-tab-${t.id}`}
          >
            <Text style={[s.tabTxt, active && s.tabTxtActive]}>
              {t.label.toUpperCase()}
            </Text>
            <View style={[s.tabRule, active && s.tabRuleActive]} />
          </Pressable>
        );
      })}
    </View>
  );
}

// ─── STATUS BADGES ─────────────────────────────────────────
const STATUS_LABEL: Record<string, { label: string; color: string }> = {
  number_one: { label: "#1", color: "#FFC800" },
  top_10: { label: "TOP 10", color: "#FF3DA5" },
  new: { label: "NEW", color: ACCENT },
  re_entry: { label: "RE", color: "#FF7A3D" },
  new_peak: { label: "NEW PEAK", color: "#00E5FF" },
  biggest_gainer: { label: "BIGGEST GAINER", color: "#1DB954" },
  hot_shot_debut: { label: "HOT SHOT DEBUT", color: "#FF7A3D" },
  breakout: { label: "BREAKOUT", color: "#00E5FF" },
  falling_fast: { label: "FALLING FAST", color: "#E45050" },
  steady_hit: { label: "STEADY HIT", color: "#7B3CFF" },
};

function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_LABEL[status];
  if (!cfg) return null;
  return (
    <View
      style={{
        backgroundColor: cfg.color + "22",
        borderColor: cfg.color,
        borderWidth: 1,
        paddingHorizontal: 8,
        paddingVertical: 3,
        borderRadius: 999,
      }}
    >
      <Text style={{
        color: cfg.color, fontFamily: font.display, fontWeight: "800",
        fontSize: 9, letterSpacing: 0.5,
      }}>
        {cfg.label}
      </Text>
    </View>
  );
}

// ─── MOVEMENT BADGE ────────────────────────────────────────
function MovementBadge({ movement, delta }: any) {
  const cfg: Record<string, { bg: string; label: string }> = {
    new: { bg: ACCENT, label: "NEW" },
    re: { bg: "#FF7A3D", label: "RE" },
    same: { bg: "#3F3F46", label: "=" },
  };
  if (movement === "up" && typeof delta === "number") {
    return (
      <View style={[s.moveBadge, { backgroundColor: "#1DB954" }]}>
        <Text style={s.moveTxt}>▲{delta}</Text>
      </View>
    );
  }
  if (movement === "down" && typeof delta === "number") {
    return (
      <View style={[s.moveBadge, { backgroundColor: "#E45050" }]}>
        <Text style={s.moveTxt}>▼{Math.abs(delta)}</Text>
      </View>
    );
  }
  const c = cfg[movement || ""] || { bg: "#3F3F46", label: "—" };
  return (
    <View style={[s.moveBadge, { backgroundColor: c.bg }]}>
      <Text style={s.moveTxt}>{c.label}</Text>
    </View>
  );
}

// ─── CHART ROW ─────────────────────────────────────────────
function ChartRow({ entry, kind, onPress }: any) {
  const isRising = kind === "rising";
  const isArtist = !isRising && kind === "artist";
  const isSongOrAlbum = !isRising && !isArtist;

  const primary = isArtist ? entry.artist_name : entry.title || entry.artist_name;

  const subtitleFallback =
    entry.peak_position && entry.weeks_on_chart
      ? `Peak #${entry.peak_position} · ${entry.weeks_on_chart}w${entry.momentum_label ? ` · ${entry.momentum_label}` : ""}`
      : entry.artist_name || "";
  let subtitle: string;
  if (isRising) {
    const tag = entry.momentum_tag || entry.momentum_label || "";
    subtitle = entry.reason
      ? tag ? `${entry.reason} · ${tag}` : entry.reason
      : entry.editorial_subtitle || subtitleFallback;
  } else if (isArtist) {
    subtitle = entry.editorial_subtitle || subtitleFallback;
  } else {
    subtitle = entry.artist_name || "";
  }

  const rankStr = String(entry.rank || "•");

  return (
    <Pressable
      onPress={onPress}
      style={s.chartRow}
      testID={`billbowl-chart-row-${entry.rank}`}
    >
      <View style={s.rankCol}>
        <Text
          style={[
            s.rankNum,
            rankStr.length >= 3 && { fontSize: 15 },
          ]}
        >
          {rankStr}
        </Text>
        {isRising ? null : <MovementBadge movement={entry.movement} delta={entry.delta} />}
      </View>
      <CoverArt
        b64={entry.cover_b64}
        imageUrl={entry.cover_image_url || entry.cover_asset}
        color={entry.cover_color}
        title={primary}
        size={52}
        kind={isArtist ? "artist" : "song"}
      />
      <View style={{ flex: 1, marginLeft: 12 }}>
        <Text
          style={s.rowTitle}
          numberOfLines={1}
          testID={`billbowl-row-title-${entry.rank}`}
        >
          {primary}
          {entry.is_player ? "  ★" : ""}
        </Text>
        <Text style={s.rowArtist} numberOfLines={isRising ? 2 : 1}>
          {isRising && entry.blurb ? entry.blurb : subtitle}
        </Text>
        <View style={{ flexDirection: "row", gap: 8, marginTop: 3, alignItems: "center", flexWrap: "wrap" }}>
          {entry.peak_position ? (
            <>
              <Text style={s.rowMeta}>peak #{entry.peak_position}</Text>
              <Text style={s.rowMeta}>·</Text>
              <Text style={s.rowMeta}>{entry.weeks_on_chart}w</Text>
            </>
          ) : null}
          {isArtist && typeof entry.chart_influence === "number" ? (
            <>
              {entry.peak_position ? <Text style={s.rowMeta}>·</Text> : null}
              <Text style={[s.rowMeta, { color: "#00E5FF" }]}>
                Influence {entry.chart_influence.toFixed(0)}
              </Text>
            </>
          ) : null}
          {isSongOrAlbum && (entry.weekly_streams || 0) > 0 ? (
            <>
              {entry.peak_position ? <Text style={s.rowMeta}>·</Text> : null}
              <Text style={s.rowMeta}>{fmtCompact(entry.weekly_streams)}</Text>
            </>
          ) : null}
          {isRising && entry.momentum_tag ? (
            <View style={s.risingTag}>
              <Text style={s.risingTagTxt}>{entry.momentum_tag}</Text>
            </View>
          ) : null}
        </View>
      </View>
      <Ionicons name="chevron-forward" size={16} color="#666" />
    </Pressable>
  );
}

// ─── DETAIL SHEET ──────────────────────────────────────────
function EntryDetailSheet({
  entry, chartMeta, onClose, onOpenStreamify, onOpenArtist,
}: any) {
  if (!entry) return null;
  const isRising = chartMeta?.kind === "rising";
  const isArtist = !isRising && chartMeta?.kind === "artist";
  const accent = chartMeta?.accent || YELLOW;

  const primary = isArtist ? entry.artist_name : entry.title || entry.artist_name;
  const secondary = isRising
    ? (entry.reason ? `${entry.reason}${entry.momentum_tag ? ` · ${entry.momentum_tag}` : ""}` : "")
    : isArtist
      ? (entry.editorial_subtitle || (entry.momentum_label || ""))
      : entry.artist_name;

  return (
    <Modal
      visible={!!entry}
      transparent
      animationType="slide"
      statusBarTranslucent
      onRequestClose={onClose}
    >
      <View style={ds.backdrop}>
        <Pressable
          style={StyleSheet.absoluteFillObject}
          onPress={onClose}
          testID="billbowl-detail-backdrop"
        />
        <View style={ds.sheet} testID="billbowl-entry-detail">
          <View style={{ alignItems: "center", paddingTop: 12 }}>
            <View style={ds.grabber} />
          </View>
          <View style={ds.head}>
            <View style={{ flex: 1 }}>
              <Text style={[ds.chartName, { color: accent }]}>
                {chartMeta?.name || "Billbowl"}
              </Text>
              <Text style={ds.week}>Semana {entry.week ?? "—"}</Text>
            </View>
            <Pressable
              onPress={onClose}
              style={ds.closeBtn}
              testID="billbowl-detail-close"
            >
              <Ionicons name="close" size={20} color="#fff" />
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={{ paddingBottom: 30 }}>
            <View style={ds.heroWrap}>
              {!isRising ? (
                <View style={[ds.rankBig, { backgroundColor: accent + "20" }]}>
                  <Text style={[ds.rankBigTxt, { color: accent }]}>
                    #{entry.rank}
                  </Text>
                  <MovementBadge movement={entry.movement} delta={entry.delta} />
                </View>
              ) : (
                <View style={[ds.rankBig, { backgroundColor: accent + "20" }]}>
                  <Text style={[ds.rankBigTxt, { color: accent, fontSize: 14, letterSpacing: 2 }]}>
                    {(entry.momentum_tag || "RISING").toUpperCase()}
                  </Text>
                </View>
              )}
              <CoverArt
                b64={entry.cover_b64}
                imageUrl={entry.cover_image_url || entry.cover_asset}
                color={entry.cover_color}
                title={primary}
                size={120}
                radius={12}
                kind={isArtist ? "artist" : "song"}
              />
              <Text
                style={ds.title}
                numberOfLines={2}
                testID="billbowl-detail-title"
              >
                {primary}
              </Text>
              {!isArtist && entry.artist_name && entry.artist_name !== primary ? (
                <Text style={ds.artist}>{entry.artist_name}</Text>
              ) : null}
              {secondary ? (
                <Text style={ds.artist}>{secondary}</Text>
              ) : null}
              {isRising && entry.blurb ? (
                <Text style={ds.risingBlurb}>{entry.blurb}</Text>
              ) : null}
            </View>

            {(entry.statuses || []).length > 0 ? (
              <View style={ds.badgeRow}>
                {(entry.statuses || []).map((st: string) => (
                  <StatusBadge key={st} status={st} />
                ))}
              </View>
            ) : null}

            <View style={ds.statsGrid}>
              {!isRising ? (
                <>
                  <Stat label="POSIÇÃO" value={`#${entry.rank}`} />
                  <Stat
                    label="ANTERIOR"
                    value={entry.previous_rank ? `#${entry.previous_rank}` : "—"}
                  />
                </>
              ) : null}
              {entry.peak_position ? <Stat label="PICO" value={`#${entry.peak_position}`} /> : null}
              {entry.weeks_on_chart ? <Stat label="SEMANAS" value={`${entry.weeks_on_chart}`} /> : null}
              {typeof entry.chart_influence === "number" ? (
                <Stat label="INFLUENCE" value={entry.chart_influence.toFixed(1)} />
              ) : null}
              {(entry.momentum_label || entry.momentum_tag) && !isRising ? (
                <Stat label="MOMENTUM" value={entry.momentum_label || entry.momentum_tag} />
              ) : null}
              {typeof entry.points === "number" && !isArtist ? (
                <Stat label="PONTOS" value={entry.points.toFixed(1)} />
              ) : null}
              {entry.release_type ? (
                <Stat label="TIPO" value={String(entry.release_type).toUpperCase()} />
              ) : null}
              {isRising && entry.source_chart ? (
                <Stat label="FONTE" value={String(entry.source_chart).toUpperCase()} />
              ) : null}
            </View>

            {!isRising && ((entry.movement_reasons?.up || []).length > 0 || (entry.movement_reasons?.down || []).length > 0) ? (
              <View style={ds.explainCard} testID="billbowl-movement-explanation">
                <Text style={ds.explainKicker}>POR QUE SE MOVEU</Text>
                {(entry.movement_reasons?.up || []).map((reason: string, index: number) => (
                  <View key={`up-${index}`} style={ds.explainRow}>
                    <Ionicons name="trending-up" size={14} color="#1DB954" />
                    <Text style={ds.explainText}>{reason}</Text>
                  </View>
                ))}
                {(entry.movement_reasons?.down || []).map((reason: string, index: number) => (
                  <View key={`down-${index}`} style={ds.explainRow}>
                    <Ionicons name="trending-down" size={14} color="#E45050" />
                    <Text style={ds.explainText}>{reason}</Text>
                  </View>
                ))}
              </View>
            ) : null}

            <View style={ds.actions}>
              {entry.release_id && !entry.chart_only ? (
                <Pressable
                  style={[ds.actionBtn, { backgroundColor: "#1DB954" }]}
                  onPress={() => onOpenStreamify(entry.release_id)}
                  testID="billbowl-detail-open-streamify"
                >
                  <Ionicons name="play" size={16} color="#000" />
                  <Text style={ds.actionBtnTxt}>View on Streamify</Text>
                </Pressable>
              ) : null}
              {(isArtist || isRising || entry.chart_only) && (entry.npc_id || entry.artist_id) ? (
                <Pressable
                  style={[ds.actionBtn, { backgroundColor: accent }]}
                  onPress={() => onOpenArtist(entry)}
                  testID="billbowl-detail-open-artist"
                >
                  <Ionicons name="person" size={16} color="#000" />
                  <Text style={ds.actionBtnTxt}>View Artist</Text>
                </Pressable>
              ) : null}
              <Pressable
                style={[ds.actionBtn, { backgroundColor: "#1a1a1a" }]}
                onPress={onClose}
                testID="billbowl-detail-close-btn"
              >
                <Text style={[ds.actionBtnTxt, { color: "#fff" }]}>Fechar</Text>
              </Pressable>
            </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <View style={ds.stat}>
      <Text style={ds.statLbl}>{label}</Text>
      <Text style={ds.statVal}>{value}</Text>
    </View>
  );
}

// ─── ARCHIVE ARTICLE CARD (Magazine list) ──────────────────
function ArticleCard({ article, onPress }: any) {
  const battle = hasBattleCollage(article);
  return (
    <Pressable
      onPress={onPress}
      style={s.articleCard}
      testID={`billbowl-article-${article.id}`}
    >
      <View style={{
        width: 92, height: 92, overflow: "hidden", borderRadius: 4,
        backgroundColor: article.cover_color || "#111",
      }}>
        {battle ? (
          <ChartBattleCollage artists={article.related_artists} />
        ) : (
          <CoverArt
            b64={article.cover_b64}
            imageUrl={article.cover_image_url || article.cover_asset}
            color={article.cover_color}
            title={article.related_artist_name}
            size={92}
            radius={4}
          />
        )}
      </View>
      <View style={{ flex: 1, marginLeft: 14, justifyContent: "space-between" }}>
        <View>
          <Text style={s.articleCategory}>{formatCategory(article.category)}</Text>
          <Text style={s.articleTitle} numberOfLines={2}>{article.title}</Text>
          <Text style={s.articleSub} numberOfLines={2}>
            {article.dek || article.subtitle}
          </Text>
        </View>
        <Text style={s.articleMeta}>
          BY {(article.byline || "BILLBOWL STAFF").toUpperCase()} · SEM. {article.week}
        </Text>
      </View>
    </Pressable>
  );
}

// ─── MAGAZINE FEATURED CARD ────────────────────────────────
function FeaturedCard({ article, onPress }: any) {
  const isCover = article.category === "cover_story" || !!article.is_cover_story;
  const battle = hasBattleCollage(article);
  return (
    <Pressable
      onPress={onPress}
      style={s.featured}
      testID={`billbowl-featured-${article.id}`}
    >
      <View style={{ position: "relative" }}>
        {battle ? (
          <View style={{ height: 220 }}>
            <ChartBattleCollage artists={article.related_artists} />
          </View>
        ) : (
          <HeroImage
            b64={article.cover_b64}
            imageUrl={article.cover_image_url || article.cover_asset}
            color={article.cover_color}
            title={article.related_artist_name}
            height={220}
          />
        )}
        <LinearGradient
          colors={["#00000000", "#00000099", "#000000EE"]}
          style={StyleSheet.absoluteFillObject}
        />
        <View style={s.featuredOverlay}>
          <View style={[
            s.featuredCategoryPill,
            isCover && { backgroundColor: YELLOW },
          ]}>
            <Text style={s.featuredCategoryTxt}>
              {isCover ? "COVER STORY" : formatCategory(article.category).toUpperCase()}
            </Text>
          </View>
          <Text style={s.featuredTitle} numberOfLines={3}>{article.title}</Text>
        </View>
      </View>
      <View style={s.featuredBody}>
        <Text style={s.featuredDek} numberOfLines={2}>
          {article.dek || article.subtitle}
        </Text>
        <View style={s.featuredMetaRow}>
          <Text style={s.featuredMeta}>
            BY {(article.byline || "BILLBOWL STAFF").toUpperCase()}
          </Text>
          <View style={s.featuredMetaDot} />
          <Text style={s.featuredMeta}>SEMANA {article.week}</Text>
        </View>
      </View>
    </Pressable>
  );
}

// ─── SECONDARY MAGAZINE CARD (medium) ──────────────────────
function SecondaryCard({ article, onPress }: any) {
  const battle = hasBattleCollage(article);
  return (
    <Pressable
      onPress={onPress}
      style={s.secondaryCard}
      testID={`billbowl-secondary-${article.id}`}
    >
      <View style={{ position: "relative" }}>
        {battle ? (
          <View style={{ height: 140 }}>
            <ChartBattleCollage artists={article.related_artists} />
          </View>
        ) : (
          <HeroImage
            b64={article.cover_b64}
            imageUrl={article.cover_image_url || article.cover_asset}
            color={article.cover_color}
            title={article.related_artist_name}
            height={140}
          />
        )}
        <LinearGradient
          colors={["#00000000", "#000000CC"]}
          style={StyleSheet.absoluteFillObject}
        />
        <View style={s.secondaryOverlay}>
          <Text style={s.secondaryCategory}>
            {formatCategory(article.category).toUpperCase()}
          </Text>
        </View>
      </View>
      <View style={s.secondaryBody}>
        <Text style={s.secondaryTitle} numberOfLines={2}>{article.title}</Text>
        <Text style={s.secondaryMeta}>SEMANA {article.week}</Text>
      </View>
    </Pressable>
  );
}

// ─── HOME NEWS CARD (2-col editorial thumb card) ───────────
function HomeNewsCard({ article, onPress }: any) {
  const battle = hasBattleCollage(article);
  return (
    <Pressable
      onPress={onPress}
      style={s.newsCard}
      testID={`billbowl-article-${article.id}`}
    >
      <View style={s.newsThumbWrap}>
        {battle ? (
          <ChartBattleCollage artists={article.related_artists} />
        ) : (
          <CardThumb
            b64={article.cover_b64}
            imageUrl={article.cover_image_url || article.cover_asset}
            color={article.cover_color}
            title={article.related_artist_name}
          />
        )}
        <LinearGradient
          colors={["#00000000", "#00000099"]}
          style={StyleSheet.absoluteFillObject}
        />
        <View style={s.newsThumbTag}>
          <Text style={s.newsThumbTagTxt} numberOfLines={1}>
            {formatCategory(article.category).toUpperCase()}
          </Text>
        </View>
      </View>
      <View style={s.newsBody}>
        <Text style={s.newsTitle} numberOfLines={3}>{article.title}</Text>
        {article.dek || article.subtitle ? (
          <Text style={s.newsDek} numberOfLines={2}>
            {article.dek || article.subtitle}
          </Text>
        ) : null}
        <Text style={s.newsMeta}>
          BY BILLBOWL STAFF · SEM. {article.week}
        </Text>
      </View>
    </Pressable>
  );
}

// ─── ARTIST WIDGET ROW (compact, no cover) ─────────────────
function ArtistWidgetRow({ entry, accent, onPress }: any) {
  const rank = String(entry.rank || "•");
  const name = entry.artist_name || entry.name || "—";
  const influence =
    typeof entry.chart_influence === "number"
      ? entry.chart_influence.toFixed(0)
      : null;
  const peak = entry.peak_position ? `Peak #${entry.peak_position}` : null;
  const weeks = entry.weeks_on_chart ? `${entry.weeks_on_chart}w` : null;
  const status =
    entry.movement === "up" ? "Up" :
    entry.movement === "down" ? "Down" :
    entry.movement ? "Holding" : "Holding";
  const metaParts = [peak, weeks, status].filter(Boolean);
  return (
    <Pressable
      onPress={onPress}
      style={s.widgetRow}
      testID={`billbowl-widget-artist-row-${entry.rank}`}
    >
      <Text style={[s.widgetRank, { color: accent }]}>{rank}</Text>
      <View style={{ flex: 1, marginLeft: 10 }}>
        <Text style={s.widgetName} numberOfLines={1}>{name}</Text>
        {metaParts.length ? (
          <Text style={s.widgetMeta} numberOfLines={1}>
            {metaParts.join(" · ")}
          </Text>
        ) : null}
      </View>
      {influence ? (
        <View style={s.widgetMetric}>
          <Text style={[s.widgetMetricVal, { color: accent }]}>{influence}</Text>
          <Text style={s.widgetMetricLbl}>INFLUENCE</Text>
        </View>
      ) : null}
    </Pressable>
  );
}

// ─── RISING WIDGET ROW ─────────────────────────────────────
function RisingWidgetRow({ entry, onPress }: any) {
  const rank = String(entry.rank || "•");
  const name = entry.artist_name || entry.name || "—";
  const blurb = entry.blurb || entry.reason || entry.editorial_subtitle || "";
  const peak = entry.peak_position ? `peak #${entry.peak_position}` : null;
  const weeks = entry.weeks_on_chart ? `${entry.weeks_on_chart}w` : null;
  const meta = [peak, weeks].filter(Boolean).join(" · ");
  const badge = entry.momentum_tag || entry.momentum_label || "New Peak";
  return (
    <Pressable
      onPress={onPress}
      style={s.widgetRow}
      testID={`billbowl-widget-rising-row-${entry.rank}`}
    >
      <Text style={[s.widgetRank, { color: "#00E5FF" }]}>{rank}</Text>
      <View style={{ flex: 1, marginLeft: 10 }}>
        <Text style={s.widgetName} numberOfLines={1}>{name}</Text>
        {blurb ? (
          <Text style={s.widgetBlurb} numberOfLines={2}>{blurb}</Text>
        ) : null}
        {meta ? (
          <Text style={s.widgetMeta} numberOfLines={1}>{meta}</Text>
        ) : null}
      </View>
      <View style={s.risingBadge}>
        <Text style={s.risingBadgeTxt} numberOfLines={1}>
          {String(badge).toUpperCase()}
        </Text>
      </View>
    </Pressable>
  );
}

// ─── SNAPSHOT ROW (compact, for Hot 100 / Billbowl 200) ────
function SnapshotRow({ entry, accent, onPress }: any) {
  const rank = String(entry.rank || "•");
  const title = entry.title || entry.artist_name || "—";
  const artist = entry.artist_name || "";
  const streams =
    (entry.weekly_streams || 0) > 0 ? fmtCompact(entry.weekly_streams) + " streams" : null;
  return (
    <Pressable
      onPress={onPress}
      style={s.snapRow}
      testID={`billbowl-snap-row-${entry.rank}`}
    >
      <Text style={[s.snapRowRank, { color: accent }]}>{rank}</Text>
      <View style={s.snapRowThumb}>
        <CoverArt
          b64={entry.cover_b64}
          imageUrl={entry.cover_image_url || entry.cover_asset}
          color={entry.cover_color}
          title={title}
          size={42}
          radius={2}
          kind="song"
        />
      </View>
      <View style={{ flex: 1, marginLeft: 10 }}>
        <Text style={s.snapRowTitle} numberOfLines={1}>{title}</Text>
        {artist && artist !== title ? (
          <Text style={s.snapRowArtist} numberOfLines={1}>{artist}</Text>
        ) : null}
        {streams ? (
          <Text style={s.snapRowMeta} numberOfLines={1}>{streams}</Text>
        ) : null}
      </View>
    </Pressable>
  );
}

// ─── MAGAZINE COVER CARD (portrait editorial issue) ──────────
// Portrait 3:4 cover card — meant to feel like a physical/digital magazine
// front page, NOT a horizontal hero. Renders full-bleed artwork with an
// editorial overlay: masthead, issue label, "COVER STORY" kicker, artist
// name, main headline, 3 cover lines and the "BILLBOWL COVER ISSUE" seal.
function MagazineCoverCard({
  cover,
  fallbackWeek,
  onPress,
  issueArticles = [],
}: {
  cover: any;
  fallbackWeek: number | string;
  onPress: () => void;
  issueArticles?: any[];
}) {
  const mc = cover?.magazine_cover || {};
  const rawArtistName = (
    mc.artist_name ||
    cover?.related_artist_name ||
    cover?.title ||
    "ARTISTA"
  ).toString();
  const artistName = rawArtistName.toUpperCase();
  const artistFirstName = getCoverFirstName(rawArtistName);
  const issueLabel = (mc.issue_label || `SEMANA ${cover?.week ?? fallbackWeek} · ED. 01`).toString().toUpperCase();
  const kicker = (mc.cover_kicker || "COVER STORY").toString().toUpperCase();
  const headline = (mc.main_headline || `${artistName}
ASSUME O CENTRO
DA SEMANA`).toString().toUpperCase();
  const subheadline = (mc.subheadline || cover?.dek || cover?.subtitle || "").toString();
  const bottomLine = (mc.bottom_line || "BILLBOWL COVER ISSUE").toString().toUpperCase();
  const baseCoverLines: string[] = Array.isArray(mc.cover_lines) && mc.cover_lines.length
    ? mc.cover_lines.slice(0, 3)
    : [
        "Do topo da Hot 100 à conversa cultural",
        "Os números que explicam a nova liderança",
        "Dentro da semana mais decisiva do mês",
      ];

  const b64 = mc.cover_image_b64 || cover?.cover_b64;
  const imageUrl = mc.cover_image_url || cover?.cover_image_url || cover?.cover_asset;
  const color = mc.cover_color || cover?.cover_color || "#7B3CFF";

  // ── V1.3 theme + template system ──
  const tc = mc.theme_colors || {};
  const hasTheme = !!mc.theme;
  const themeAccent = tc.accent || YELLOW;
  const mastheadColor = tc.masthead || "#fff";
  const themeHeadlineColor = tc.headline || "#fff";
  const lineColor = tc.line || YELLOW;
  const borderColor = tc.border || null;
  const themeBarcodeColor = tc.barcode || "#fff";
  const overlayStrength = typeof tc.overlay === "number" ? tc.overlay : 0.55;
  const template = mc.template || "billbowl_top_logo";
  const isLuxury = template === "luxury_frame";
  const isVertical = template === "vertical_logo_editorial";
  const isMinimal = template === "minimal";
  const isSplit = template === "split_cover";
  const isPoster = template === "poster_editorial";
  const isBillbowl = template === "billbowl_top_logo";
  const coverLines: string[] = isBillbowl
    ? buildCoverLinesFromBillbowlNews(issueArticles, baseCoverLines, rawArtistName)
    : baseCoverLines;
  const barcode = mc.barcode || null;

  // ── V1.4 typography + independent primary/secondary colors ──
  const legacyTypographyKey: string =
    mc.typography_style && COVER_TYPOGRAPHY_STYLES[mc.typography_style]
      ? mc.typography_style
      : "editorial_serif";
  const primaryTypographyKey: string =
    mc.primary_typography_style && COVER_TYPOGRAPHY_STYLES[mc.primary_typography_style]
      ? mc.primary_typography_style
      : legacyTypographyKey;
  const secondaryTypographyKey: string =
    mc.secondary_typography_style && COVER_TYPOGRAPHY_STYLES[mc.secondary_typography_style]
      ? mc.secondary_typography_style
      : legacyTypographyKey;
  const primaryTypography = COVER_TYPOGRAPHY_STYLES[primaryTypographyKey] || {};
  const secondaryTypography = COVER_TYPOGRAPHY_STYLES[secondaryTypographyKey] || primaryTypography;
  const typography: CoverTypographyStyle = {
    artist: primaryTypography.artist,
    headline: primaryTypography.headline,
    coverLines: secondaryTypography.coverLines,
    bottomLine: secondaryTypography.bottomLine,
    issueLabel: secondaryTypography.issueLabel,
    subheadline: secondaryTypography.subheadline,
  };
  const textPaletteKey: string | null =
    mc.text_color_style && COVER_TEXT_COLOR_STYLES[mc.text_color_style]
      ? mc.text_color_style
      : null;
  const legacyTextPalette: CoverTextPalette =
    (textPaletteKey ? COVER_TEXT_COLOR_STYLES[textPaletteKey] : {}) || {};
  const textPalette: CoverTextPalette = buildCoverTextPalette(
    mc.primary_text_color || mc.selected_primary_text_color,
    mc.secondary_text_color || mc.selected_secondary_text_color,
    legacyTextPalette,
  );

  const artistNameColor = textPalette.artistName || themeHeadlineColor;
  const headlineColor = textPalette.headline || themeHeadlineColor;
  const coverLinesColor = textPalette.coverLines || "#fff";
  const issueLabelColor = textPalette.issueLabel || themeAccent;
  const bottomLineColor = textPalette.bottomLine || themeAccent;
  const sideLabelColor = textPalette.sideLabel || textPalette.secondary || themeAccent;
  const barcodeColor = textPalette.barcode || themeBarcodeColor;
  const accent = textPalette.accent || themeAccent;
  const barcodeRenderColor = isBillbowl ? "#0A0A0A" : barcodeColor;

  // V1.3.5 — paleta controla a sombra dos textos e a força do overlay.
  // • primaryTextShadow  → aplicado em artistName / headline / mainTitle.
  // • secondaryTextShadow → aplicado em coverLines / issueLabel / bottomLine /
  //   sideLabel / exclusiveLabel.
  // • paletteOverlay      → substitui o overlay do tema quando a paleta traz
  //   sua própria força, ex: preto tinta usa véu muito claro.
  const shadowColor = textPalette.shadow || "rgba(0,0,0,0.55)";
  const primaryTextShadow = platformTextShadow(shadowColor, 6, { width: 0, height: 2 });
  const secondaryTextShadow = platformTextShadow(shadowColor, 3, { width: 0, height: 1 });
  const paletteOverlay =
    typeof textPalette.overlayStrength === "number"
      ? textPalette.overlayStrength
      : overlayStrength;

  // Overlay strength varies per template — SPLIT keeps the top photo bright
  // because typography lives in a dedicated dark panel below.
  const bottomOverlayStrength = isSplit
    ? Math.max(0.15, paletteOverlay - 0.35)
    : isPoster || isMinimal
      ? Math.min(0.85, paletteOverlay + 0.25)
      : Math.min(0.95, paletteOverlay + 0.35);
  const overlayBottom = `rgba(0,0,0,${bottomOverlayStrength})`;
  const overlayTop = `rgba(0,0,0,${Math.max(0.18, paletteOverlay - 0.2)})`;

  // Panel color for split_cover — dark editorial swatch coloured by theme.
  const splitPanelColor = tc.border || tc.accent || "#0a0a0a";
  const splitPanelText = tc.headline || "#ffffff";
  const splitPanelAccent = tc.accent || YELLOW;

  const shortHeadline = headline.split("\n").slice(0, isMinimal || isPoster ? 2 : 4).join("\n");
  const editorialCoverLines = buildEditorialCoverLines({
    artistFirstName,
    headline,
    subheadline,
    coverLines,
  });

  return (
    <Pressable
      onPress={onPress}
      style={[
        s.magCoverCard,
        hasTheme && borderColor ? { borderWidth: 2, borderColor } : null,
      ]}
      testID="billbowl-magazine-cover"
    >
      {/* Full-bleed cover image */}
      <View style={s.magCoverImageWrap}>
        <HeroImage
          b64={b64}
          imageUrl={imageUrl}
          color={color}
          title={artistName}
          height={520}
        />
        {/* Editorial darkening gradient — Billbowl editorial uses a cleaner magazine veil. */}
        {isBillbowl ? (
          <LinearGradient
            colors={["rgba(44,44,44,0.14)", "rgba(0,0,0,0.02)", "rgba(0,0,0,0.12)", "rgba(0,0,0,0.72)"]}
            locations={[0, 0.28, 0.58, 1]}
            style={[StyleSheet.absoluteFillObject, POINTER_EVENTS_NONE]}
          />
        ) : !isSplit ? (
          <LinearGradient
            colors={[overlayTop, "#00000033", "#00000055", overlayBottom]}
            locations={[0, 0.32, 0.55, 1]}
            style={[StyleSheet.absoluteFillObject, POINTER_EVENTS_NONE]}
          />
        ) : (
          <LinearGradient
            colors={["#00000055", "#00000000"]}
            locations={[0, 0.6]}
            style={[StyleSheet.absoluteFillObject, POINTER_EVENTS_NONE]}
          />
        )}

        {/* Split-cover dark editorial panel (bottom 40%) */}
        {isSplit ? (
          <View
            style={[s.magCoverSplitPanel, { backgroundColor: splitPanelColor }, POINTER_EVENTS_NONE]}
          />
        ) : null}

        {/* Premium inner hairline (double-frame) — luxury / themed borders */}
        {hasTheme && borderColor && isLuxury ? (
          <View
            style={[
              s.magCoverInnerFrame,
              POINTER_EVENTS_NONE,
              { borderColor: `${borderColor}88` },
              isLuxury && { borderWidth: 1.5 },
            ]}
          />
        ) : null}

        {/* Editorial rules — only on billbowl/luxury. Vertical/minimal/split/
            poster suppress the yellow lines so their own layout can breathe. */}
        {false && isBillbowl ? (
          <>
            <View style={[s.magCoverRule, s.magCoverRuleTop, { backgroundColor: lineColor, top: 108 }]} />
            <View style={[s.magCoverRule, s.magCoverRuleBottom, { backgroundColor: lineColor }]} />
          </>
        ) : null}

        {/* L corners — only when no premium border and only for billbowl.
            The other templates use whitespace / panel to define composition. */}
        {false && isBillbowl && !(hasTheme && borderColor) ? (
          <>
            <View style={[s.magCoverCornerL, s.magCoverCornerTL]} />
            <View style={[s.magCoverCornerL, s.magCoverCornerTR]} />
            <View style={[s.magCoverCornerL, s.magCoverCornerBL]} />
            <View style={[s.magCoverCornerL, s.magCoverCornerBR]} />
          </>
        ) : null}

        {/* ─── MASTHEAD ROW (varies dramatically per template) ─── */}
        {isVertical ? (
          <>
            {/* Reformed vertical rail: fixed alignment, no broken letters. */}
            <View style={[s.tplVerticalRail, { borderRightColor: accent }, POINTER_EVENTS_NONE]}>
              <View style={s.tplVerticalWordmarkWrap}>
                <Text style={[s.tplVerticalWordmark, { color: mastheadColor }]}>billbowl</Text>
              </View>
            </View>
            <View style={s.tplVerticalIssueTop}>
              <Text
                style={[s.magCoverIssueTxt, typography.issueLabel, secondaryTextShadow, { color: issueLabelColor }]}
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.7}
              >
                {issueLabel}
              </Text>
            </View>
          </>
        ) : isMinimal ? (
          <View style={s.tplMinimalTop}>
            <Text style={[s.tplMinimalMasthead, { color: mastheadColor }]}>billbowl</Text>
            <Text style={[s.magCoverIssueTxt, typography.issueLabel, secondaryTextShadow, { color: issueLabelColor, marginTop: 6 }]}>
              {issueLabel}
            </Text>
          </View>
        ) : isSplit ? (
          <View style={[s.tplSplitMastheadRow, POINTER_EVENTS_NONE]}>
            <Text style={[s.tplSplitMasthead, { color: splitPanelText }]}>billbowl</Text>
            <View style={s.tplSplitIssuePill}>
              <Text style={[s.magCoverIssueTxt, typography.issueLabel, { color: issueLabelColor }]}>
                {issueLabel}
              </Text>
            </View>
          </View>
        ) : isPoster ? (
          <View style={s.tplPosterTop}>
            <Text style={[s.tplPosterMasthead, { color: mastheadColor }]}>billbowl</Text>
            <Text style={[s.magCoverIssueTxt, typography.issueLabel, secondaryTextShadow, { color: issueLabelColor, marginTop: 4, alignSelf: "center" }]}>
              {issueLabel} · COVER ISSUE
            </Text>
          </View>
        ) : isLuxury ? (
          <View style={[s.magCoverTop, { alignItems: "center", left: 24, right: 24 }]}>
            <Text style={[s.tplLuxuryMasthead, { color: mastheadColor }]}>billbowl</Text>
            <View style={s.magCoverIssueRow}>
              <Text style={[s.magCoverIssueTxt, typography.issueLabel, secondaryTextShadow, { color: issueLabelColor }]}>{issueLabel}</Text>
              <View style={[s.magCoverIssueDot, { backgroundColor: accent }]} />
              <Text style={[s.magCoverIssueTxt, typography.issueLabel, secondaryTextShadow, { color: issueLabelColor }]}>COVER ISSUE</Text>
            </View>
          </View>
        ) : (
          /* BILLBOWL EDITORIAL — top masthead mirrors a premium charts magazine. */
          <View style={[s.tplBillbowlEditorialTop, POINTER_EVENTS_NONE]}>
            <View style={s.tplBillbowlEditorialMetaRow}>
              <Text
                style={[s.tplBillbowlEditorialTagline, typography.issueLabel, secondaryTextShadow, { color: coverLinesColor }]}
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.7}
              >
                THE VOICE OF MUSIC CHARTS + CULTURE
              </Text>
              <View style={s.tplBillbowlEditorialIssueBox}>
                <Text
                  style={[s.tplBillbowlEditorialIssueTxt, typography.issueLabel, secondaryTextShadow, { color: coverLinesColor }]}
                  numberOfLines={1}
                  adjustsFontSizeToFit
                  minimumFontScale={0.65}
                >
                  {issueLabel}
                </Text>
                <Text style={[s.tplBillbowlEditorialIssueTxt, typography.issueLabel, { color: coverLinesColor }]}>COVER ISSUE</Text>
              </View>
            </View>
            <Text
              style={s.tplBillbowlEditorialMasthead}
              numberOfLines={1}
              adjustsFontSizeToFit
              minimumFontScale={0.72}
            >
              BILLBOWL
            </Text>
          </View>
        )}

        {/* BILLBOWL EDITORIAL cover lines — same template slot, new visual language. */}
        {isBillbowl ? (
          <>
            <View style={[s.tplBillbowlLeftCoverLines, POINTER_EVENTS_NONE]}>
              <Text style={[s.tplBillbowlLeftHeadline, typography.headline, primaryTextShadow, { color: headlineColor }]} numberOfLines={4} adjustsFontSizeToFit minimumFontScale={0.7}>
                {editorialCoverLines.leftMain}
              </Text>
              <Text style={[s.tplBillbowlLeftDek, typography.subheadline, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={4}>
                {editorialCoverLines.leftDek}
              </Text>
              <Text style={[s.tplBillbowlPlus, { color: accent }]}>＋</Text>
              <Text style={[s.tplBillbowlHot100, typography.headline, primaryTextShadow, { color: headlineColor }]} numberOfLines={3} adjustsFontSizeToFit minimumFontScale={0.7}>
                {editorialCoverLines.smallLabel}
              </Text>
              <Text style={[s.tplBillbowlSmallDek, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={3}>
                {editorialCoverLines.smallDek}
              </Text>
            </View>
            <View style={[s.tplBillbowlRightCoverLines, POINTER_EVENTS_NONE]}>
              <Text style={[s.tplBillbowlRightHeadline, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={4} adjustsFontSizeToFit minimumFontScale={0.68}>
                {editorialCoverLines.rightMain}
              </Text>
              <View style={[s.tplBillbowlPinkRule, { backgroundColor: accent }]} />
              <Text style={[s.tplBillbowlRightDek, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={4}>
                {editorialCoverLines.rightDek}
              </Text>
              <Text style={[s.tplBillbowlFuture, typography.headline, primaryTextShadow, { color: headlineColor }]} numberOfLines={5} adjustsFontSizeToFit minimumFontScale={0.62}>
                {editorialCoverLines.future}
              </Text>
              <Text style={[s.tplBillbowlRightDek, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={4}>
                {editorialCoverLines.futureDek}
              </Text>
            </View>
          </>
        ) : isLuxury ? (
          <View style={s.tplLuxurySide}>
            <Text style={[s.magCoverSideTxt, typography.subheadline, secondaryTextShadow, { opacity: 0.9, color: sideLabelColor }]}> 
              THE CHARTS ISSUE
            </Text>
          </View>
        ) : null}

        {/* ─── BOTTOM EDITORIAL BLOCK (highly varied) ─── */}
        {isMinimal ? (
          <View style={s.tplMinimalBottom}>
            <Text style={[s.tplMinimalArtist, typography.artist, primaryTextShadow, { color: artistNameColor }]} numberOfLines={2}>
              {artistName}
            </Text>
            <Text style={[s.tplMinimalHeadline, typography.headline, primaryTextShadow, { color: headlineColor }]} numberOfLines={2}>
              {shortHeadline}
            </Text>
          </View>
        ) : isSplit ? (
          <View style={s.tplSplitBody}>
            <View style={[s.magCoverKickerPill, { backgroundColor: splitPanelAccent }]}>
              <Text style={s.magCoverKickerTxt}>{kicker}</Text>
            </View>
            <Text style={[s.tplSplitArtist, typography.artist, { color: artistNameColor }]} numberOfLines={2}>
              {artistName}
            </Text>
            <Text style={[s.tplSplitHeadline, typography.headline, { color: headlineColor }]} numberOfLines={3}>
              {shortHeadline}
            </Text>
            {coverLines.slice(0, 2).map((line, idx) => (
              <View key={idx} style={s.magCoverLineRow}>
                <View style={[s.magCoverLineDot, { backgroundColor: splitPanelAccent }]} />
                <Text
                  style={[s.magCoverLineTxt, typography.coverLines, { color: coverLinesColor, opacity: 0.92 }]}
                  numberOfLines={2}
                >
                  {line}
                </Text>
              </View>
            ))}
          </View>
        ) : isPoster ? (
          <View style={[s.tplPosterCenter, POINTER_EVENTS_NONE]}>
            <Text style={[s.tplPosterArtist, typography.artist, primaryTextShadow, { color: artistNameColor }]} numberOfLines={3}>
              {artistName}
            </Text>
          </View>
        ) : isVertical ? (
          <View style={s.tplVerticalBottom}>
            <View style={[s.magCoverKickerPill, hasTheme ? { backgroundColor: accent } : null]}>
              <Text style={s.magCoverKickerTxt}>{kicker}</Text>
            </View>
            <Text style={[s.tplVerticalArtist, typography.artist, primaryTextShadow, { color: artistNameColor }]} numberOfLines={2}>
              {artistName}
            </Text>
            <Text style={[s.tplVerticalHeadline, typography.headline, primaryTextShadow, { color: headlineColor }]} numberOfLines={3}>
              {shortHeadline}
            </Text>
            <View style={{ marginTop: 10 }}>
              {coverLines.slice(0, 2).map((line, idx) => (
                <View key={idx} style={s.magCoverLineRow}>
                  <View style={[s.magCoverLineDot, { backgroundColor: accent }]} />
                  <Text style={[s.magCoverLineTxt, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={2}>
                    {line}
                  </Text>
                </View>
              ))}
            </View>
          </View>
        ) : isBillbowl ? (
          <View style={[s.tplBillbowlEditorialBottom, POINTER_EVENTS_NONE]}>
            <View style={[s.tplBillbowlCoverStoryBox, { borderColor: accent }]}> 
              <Text style={[s.tplBillbowlCoverStoryTxt, typography.issueLabel, { color: accent }]}>{kicker}</Text>
            </View>
            <Text
              style={[s.tplBillbowlEditorialArtist, typography.artist, primaryTextShadow, { color: artistNameColor }]}
              numberOfLines={1}
              adjustsFontSizeToFit
              minimumFontScale={0.38}
            >
              {artistFirstName}
            </Text>
            <Text style={[s.tplBillbowlEditorialArtistMeta, typography.bottomLine, secondaryTextShadow, { color: accent }]} numberOfLines={1}>
              {editorialCoverLines.artistMeta}
            </Text>
            <Text style={[s.tplBillbowlEditorialBottomDek, typography.subheadline, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={2}>
              {shortHeadline.split("\n").join(" ")}
            </Text>
          </View>
        ) : (
          /* LUXURY and legacy fallback keep the previous premium frame hierarchy. */
          <View style={[s.magCoverBottom, isLuxury && { bottom: 28, left: 26, right: 26 }]}>
            <View style={[s.magCoverKickerPill, hasTheme ? { backgroundColor: accent } : null]}>
              <Text style={s.magCoverKickerTxt}>{kicker}</Text>
            </View>
            <Text
              style={[
                isLuxury ? s.tplLuxuryArtist : s.tplBillbowlArtist,
                typography.artist,
                primaryTextShadow,
                { color: artistNameColor },
              ]}
              numberOfLines={2}
            >
              {artistName}
            </Text>
            <Text
              style={[
                isLuxury ? s.tplLuxuryHeadline : s.tplBillbowlHeadline,
                typography.headline,
                primaryTextShadow,
                { color: headlineColor },
              ]}
              numberOfLines={3}
            >
              {shortHeadline}
            </Text>
            <View style={s.magCoverLinesWrap}>
              {coverLines.slice(0, isLuxury ? 2 : 2).map((line, idx) => (
                <View key={idx} style={s.magCoverLineRow}>
                  <View style={[s.magCoverLineDot, { backgroundColor: accent }]} />
                  <Text style={[s.magCoverLineTxt, typography.coverLines, secondaryTextShadow, { color: coverLinesColor }]} numberOfLines={2}>
                    {line}
                  </Text>
                </View>
              ))}
            </View>
            <View style={s.magCoverFooter}>
              <Text style={s.tplFooterChartsTxt}>
                HOT 100 · ARTIST 100 · BILLBOWL 200
              </Text>
              <Text style={[s.tplFooterBottomLine, typography.bottomLine, secondaryTextShadow, { color: bottomLineColor }]}> 
                {bottomLine}
              </Text>
            </View>
          </View>
        )}

        {/* ─── FAKE BARCODE (position varies per template) ─── */}
        {barcode ? (
          <View
            style={[
              s.barcodeWrap,
              isVertical && { bottom: 12, right: 12 },
              isMinimal && { bottom: 14, right: 14 },
              isSplit && { bottom: 12, right: 14 },
              isPoster && { left: 0, right: 0, bottom: 12, alignItems: "center" },
              isLuxury && { bottom: 18, right: 22 },
              isBillbowl && { bottom: 16, right: 16 },
              isBillbowl && s.tplBillbowlBarcode,
              POINTER_EVENTS_NONE,
            ]}
          >
            <View style={{ flexDirection: "row", alignItems: "flex-end" }}>
              {(isVertical ? BARCODE_BARS.slice(0, 14) : BARCODE_BARS).map((w, i) => (
                <View
                  key={i}
                  style={{
                    width: isVertical ? Math.max(1, w - 0.5) : w,
                    height: isVertical ? 8 : 14,
                    backgroundColor: barcodeRenderColor,
                    marginRight: isVertical ? 1 : 1.5,
                  }}
                />
              ))}
            </View>
            <Text
              style={[
                s.barcodeTxt,
                { color: barcodeRenderColor },
                isVertical && { fontSize: 5.5, marginTop: 2, letterSpacing: 1.1 },
              ]}
            >
              {(barcode.label || "BILLBOWL")} · {(barcode.issue || "ISSUE 01")}
            </Text>
          </View>
        ) : null}
      </View>
    </Pressable>
  );
}

// ─── COVER STORY SUMMARY (dark panel below the cover card) ────
function CoverStorySummary({
  cover,
  onPress,
}: {
  cover: any;
  onPress: () => void;
}) {
  const title =
    cover?.title ||
    cover?.magazine_cover?.subheadline ||
    "Cover Story da semana";
  const dek =
    cover?.dek ||
    cover?.subtitle ||
    "Análise editorial completa por trás da capa desta edição.";
  return (
    <View style={s.coverSummary} testID="billbowl-cover-summary">
      <Text style={s.coverSummaryKicker}>ANÁLISE DE DADOS</Text>
      <Text style={s.coverSummaryTitle} numberOfLines={3}>
        {title}
      </Text>
      <Text style={s.coverSummaryDek} numberOfLines={4}>
        {dek}
      </Text>
      <Pressable
        onPress={onPress}
        style={s.coverSummaryBtn}
        testID="billbowl-cover-summary-cta"
      >
        <Text style={s.coverSummaryBtnTxt}>LER ARTIGO DE CAPA</Text>
        <Ionicons name="chevron-forward" size={13} color="#000" style={{ marginLeft: 4 }} />
      </Pressable>
    </View>
  );
}

// ─── COVER STORY V3 — INVITE BANNER (Home block) ───────────
// Rendered when the current cycle has an active invite (status "invited").
// The two CTAs post to /cover-invite/respond. Declining publishes an NPC
// editorial fallback for the same cycle so the Home block never goes empty.
function CoverInviteBanner({
  invite,
  onAccept,
  onDecline,
  busy,
}: {
  invite: any;
  onAccept: () => void;
  onDecline: () => void;
  busy: boolean;
}) {
  return (
    <View style={s.inviteBanner} testID="billbowl-cover-invite-banner">
      <Text style={s.inviteKicker}>BILLBOWL EDITORIAL</Text>
      <Text style={s.inviteTitle} numberOfLines={2}>
        Billbowl quer você na capa
      </Text>
      <Text style={s.inviteBody} numberOfLines={4}>
        Sua semana virou assunto. A equipe editorial da Billbowl quer preparar
        uma Cover Story especial sobre sua ascensão na edição {invite?.cycle_id || invite?.week || "atual"}. Aceite para escolher foto,
        modelo, tema e responder à entrevista de capa.
      </Text>
      <View style={s.inviteBtnRow}>
        <Pressable
          onPress={onAccept}
          disabled={busy}
          style={[s.inviteBtnPrimary, busy && { opacity: 0.6 }]}
          testID="billbowl-cover-invite-accept"
        >
          {busy ? (
            <ActivityIndicator color="#000" size="small" />
          ) : (
            <>
              <Ionicons name="checkmark" size={14} color="#000" />
              <Text style={s.inviteBtnPrimaryTxt}>ACEITAR CAPA</Text>
            </>
          )}
        </Pressable>
        <Pressable
          onPress={onDecline}
          disabled={busy}
          style={[s.inviteBtnGhost, busy && { opacity: 0.6 }]}
          testID="billbowl-cover-invite-decline"
        >
          <Text style={s.inviteBtnGhostTxt}>RECUSAR</Text>
        </Pressable>
      </View>
    </View>
  );
}

// ─── COVER STORY V3 — ACCEPTED PROMPT (Home block) ─────────
// Shown when the invite is accepted but not yet published. Opens the
// prep sheet where the player picks photo/template/theme and answers the
// interview before publishing.
function CoverPrepPrompt({
  invite,
  onOpen,
}: {
  invite: any;
  onOpen: () => void;
}) {
  const hasPhoto = !!invite?.has_photo;
  const hasTheme = !!invite?.selected_theme;
  const hasTemplate = !!invite?.selected_template;
  const answered = Object.keys(invite?.interview_answers || {}).length;
  const done = hasPhoto && hasTheme && hasTemplate && answered >= 3;
  return (
    <Pressable
      onPress={onOpen}
      style={s.inviteBanner}
      testID="billbowl-cover-prep-prompt"
    >
      <Text style={s.inviteKicker}>BILLBOWL EDITORIAL</Text>
      <Text style={s.inviteTitle} numberOfLines={2}>
        Sua capa está em preparação
      </Text>
      <Text style={s.inviteBody} numberOfLines={3}>
        {done
          ? "Tudo pronto para publicar. Abra para revisar e publicar a sua Cover Story."
          : "Escolha a foto, o modelo, o tema e responda à entrevista. Você pode salvar e voltar depois."}
      </Text>
      <View style={s.inviteBtnRow}>
        <View style={s.inviteBtnPrimary}>
          <Ionicons name="brush" size={14} color="#000" />
          <Text style={s.inviteBtnPrimaryTxt}>
            {done ? "REVISAR E PUBLICAR" : "PREPARAR CAPA"}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

// ─── COVER STORY V3 — PREP SHEET (photo + template + theme + interview) ──
// Full-flow modal driving billbowlCoverPendingUpdate + billbowlCoverPublish.
// A tiny live MagazineCoverCard preview keeps the player anchored on the
// visual choices while filling in the interview.
function CoverPrepSheet({
  visible,
  aid,
  invite,
  optionsPayload,
  onClose,
  onPublished,
}: {
  visible: boolean;
  aid: string;
  invite: any;
  optionsPayload: any;
  onClose: () => void;
  onPublished: () => void;
}) {
  const questions: any[] = (invite?.questions && invite.questions.length)
    ? invite.questions
    : (optionsPayload?.questions || []);
  const themes = useMemo<string[]>(() => optionsPayload?.themes || [], [optionsPayload]);
  const themeColors = useMemo<Record<string, any>>(() => optionsPayload?.theme_colors || {}, [optionsPayload]);
  const templates = useMemo<string[]>(() => optionsPayload?.templates || [], [optionsPayload]);
  const typographyStylesList: string[] =
    (optionsPayload?.typography_styles as string[]) || COVER_TYPOGRAPHY_STYLE_KEYS;
  const primaryTypographyStylesList: string[] =
    (optionsPayload?.primary_typography_styles as string[]) || typographyStylesList;
  const secondaryTypographyStylesList: string[] =
    (optionsPayload?.secondary_typography_styles as string[]) || typographyStylesList;
  const textColorStylesList: string[] =
    (optionsPayload?.text_color_styles as string[]) ||
    Object.keys(COVER_TEXT_COLOR_STYLES);
  const textColorPalettes: Record<string, CoverTextPalette> =
    optionsPayload?.text_color_palettes || COVER_TEXT_COLOR_STYLES;
  const textColorChoices: Record<string, CoverTextColorChoice> =
    optionsPayload?.text_color_choices || COVER_TEXT_COLOR_CHOICES;
  const textColorChoiceKeys: string[] =
    (optionsPayload?.text_color_choice_keys as string[]) || Object.keys(textColorChoices);
  const legacyInvitePalette: CoverTextPalette =
    textColorPalettes[invite?.selected_text_color_style] || COVER_TEXT_COLOR_STYLES.champagne_gold;

  const [photoB64, setPhotoB64] = useState<string | null>(null);
  const [template, setTemplate] = useState<string>(invite?.selected_template || templates[0] || "billbowl_top_logo");
  const [theme, setTheme] = useState<string>(invite?.selected_theme || themes[0] || "classic_black_gold");
  const [primaryTypographyStyle, setPrimaryTypographyStyle] = useState<string>(
    invite?.selected_primary_typography_style || invite?.selected_typography_style || primaryTypographyStylesList[0] || "editorial_serif",
  );
  const [secondaryTypographyStyle, setSecondaryTypographyStyle] = useState<string>(
    invite?.selected_secondary_typography_style || invite?.selected_typography_style || secondaryTypographyStylesList[1] || secondaryTypographyStylesList[0] || "clean_sans",
  );
  const [textColorStyle, setTextColorStyle] = useState<string>(
    invite?.selected_text_color_style || textColorStylesList[0] || "champagne_gold",
  );
  const [primaryTextColor, setPrimaryTextColor] = useState<string>(
    normalizeCoverHexColor(invite?.selected_primary_text_color, legacyInvitePalette.primary || "#F7F7F2"),
  );
  const [secondaryTextColor, setSecondaryTextColor] = useState<string>(
    normalizeCoverHexColor(invite?.selected_secondary_text_color, legacyInvitePalette.secondary || "#E8A9BA"),
  );
  const [answers, setAnswers] = useState<Record<string, string>>(
    (invite?.interview_answers as Record<string, string>) || {},
  );
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [errorTxt, setErrorTxt] = useState<string>("");

  // Sync when a fresh invite arrives (e.g. new cycle).
  useEffect(() => {
    if (!visible) return;
    setPhotoB64(null);
    setTemplate(invite?.selected_template || templates[0] || "billbowl_top_logo");
    setTheme(invite?.selected_theme || themes[0] || "classic_black_gold");
    setPrimaryTypographyStyle(
      invite?.selected_primary_typography_style || invite?.selected_typography_style || primaryTypographyStylesList[0] || "editorial_serif",
    );
    setSecondaryTypographyStyle(
      invite?.selected_secondary_typography_style || invite?.selected_typography_style || secondaryTypographyStylesList[1] || secondaryTypographyStylesList[0] || "clean_sans",
    );
    setTextColorStyle(
      invite?.selected_text_color_style || textColorStylesList[0] || "champagne_gold",
    );
    const legacyPalette = textColorPalettes[invite?.selected_text_color_style] || COVER_TEXT_COLOR_STYLES.champagne_gold;
    setPrimaryTextColor(
      normalizeCoverHexColor(invite?.selected_primary_text_color, legacyPalette.primary || "#F7F7F2"),
    );
    setSecondaryTextColor(
      normalizeCoverHexColor(invite?.selected_secondary_text_color, legacyPalette.secondary || "#E8A9BA"),
    );
    setAnswers((invite?.interview_answers as Record<string, string>) || {});
    setErrorTxt("");
  }, [visible, invite, templates, themes, primaryTypographyStylesList, secondaryTypographyStylesList, textColorStylesList, textColorPalettes]);

  const pickPhoto = useCallback(async () => {
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) {
        setErrorTxt("Sem permissão para acessar a galeria.");
        return;
      }
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: "images" as any,
        allowsEditing: true,
        aspect: [3, 4],
        quality: 0.75,
        base64: true,
      });
      if (result.canceled || !result.assets?.[0]?.base64) return;
      setPhotoB64(result.assets[0].base64);
    } catch {
      setErrorTxt("Falha ao selecionar imagem.");
    }
  }, []);

  const save = useCallback(async () => {
    setSaving(true);
    setErrorTxt("");
    try {
      const payload: any = {
        selected_theme: theme,
        selected_template: template,
        selected_typography_style: primaryTypographyStyle,
        selected_primary_typography_style: primaryTypographyStyle,
        selected_secondary_typography_style: secondaryTypographyStyle,
        selected_text_color_style: textColorStyle,
        selected_primary_text_color: primaryTextColor,
        selected_secondary_text_color: secondaryTextColor,
        interview_answers: answers,
      };
      if (photoB64) payload.selected_photo_b64 = photoB64;
      await api.billbowlCoverPendingUpdate(aid, payload);
    } catch (e: any) {
      setErrorTxt(e?.message || "Falha ao salvar.");
    } finally {
      setSaving(false);
    }
  }, [aid, theme, template, primaryTypographyStyle, secondaryTypographyStyle, textColorStyle, primaryTextColor, secondaryTextColor, answers, photoB64]);

  const publish = useCallback(async () => {
    setPublishing(true);
    setErrorTxt("");
    try {
      // Always persist latest choices before publishing.
      const payload: any = {
        selected_theme: theme,
        selected_template: template,
        selected_typography_style: primaryTypographyStyle,
        selected_primary_typography_style: primaryTypographyStyle,
        selected_secondary_typography_style: secondaryTypographyStyle,
        selected_text_color_style: textColorStyle,
        selected_primary_text_color: primaryTextColor,
        selected_secondary_text_color: secondaryTextColor,
        interview_answers: answers,
      };
      if (photoB64) payload.selected_photo_b64 = photoB64;
      await api.billbowlCoverPendingUpdate(aid, payload);
      await api.billbowlCoverPublish(aid);
      onPublished();
    } catch (e: any) {
      setErrorTxt(e?.message || "Falha ao publicar.");
    } finally {
      setPublishing(false);
    }
  }, [aid, theme, template, primaryTypographyStyle, secondaryTypographyStyle, textColorStyle, primaryTextColor, secondaryTextColor, answers, photoB64, onPublished]);

  // Live preview cover object (mirrors what the backend produces at publish)
  const previewCover = useMemo(() => {
    return {
      week: invite?.created_week,
      magazine_cover: {
        artist_name: "VOCÊ",
        issue_label: `SEMANA ${invite?.created_week ?? ""} · ED. ${(invite?.cover_cycle ?? 1).toString().padStart(2, "0")}`,
        cover_kicker: "COVER STORY",
        main_headline: "SUA\nERA\nCOMEÇA AGORA",
        bottom_line: "BILLBOWL COVER ISSUE",
        cover_lines: [
          answers?.q1 ? String(answers.q1).slice(0, 60) : "Momento que definiu a era",
          answers?.q2 ? String(answers.q2).slice(0, 60) : "O que essa conquista representa",
          answers?.q5 ? String(answers.q5).slice(0, 60) : "O que vem depois da capa",
        ],
        theme,
        theme_colors: themeColors[theme] || {},
        template,
        typography_style: primaryTypographyStyle,
        primary_typography_style: primaryTypographyStyle,
        secondary_typography_style: secondaryTypographyStyle,
        text_color_style: textColorStyle,
        primary_text_color: primaryTextColor,
        secondary_text_color: secondaryTextColor,
        text_color_palette: buildCoverTextPalette(primaryTextColor, secondaryTextColor, textColorPalettes[textColorStyle] || null),
        barcode: { label: "BILLBOWL", issue: `ISSUE ${(invite?.cover_cycle ?? 1).toString().padStart(2, "0")}` },
        cover_image_b64: photoB64 || undefined,
      },
      cover_b64: photoB64,
    };
  }, [invite, theme, template, primaryTypographyStyle, secondaryTypographyStyle, textColorStyle, primaryTextColor, secondaryTextColor, textColorPalettes, answers, photoB64, themeColors]);

  const answeredCount = Object.values(answers).filter((v) => (v || "").trim().length >= 1).length;
  const interviewComplete = questions.length > 0 && answeredCount >= questions.length;
  const canPublish = interviewComplete && !!template && !!theme;

  return (
    <Modal
      visible={visible}
      animationType="slide"
      transparent
      onRequestClose={onClose}
    >
      <View style={s.prepBackdrop}>
        <View style={s.prepSheet} testID="billbowl-cover-prep-sheet">
          <View style={s.prepHeader}>
            <Text style={s.prepHeaderTitle}>PREPARAR CAPA</Text>
            <Pressable onPress={onClose} hitSlop={10} testID="billbowl-cover-prep-close">
              <Ionicons name="close" size={22} color="#fff" />
            </Pressable>
          </View>

          <ScrollView
            contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: 40, paddingTop: 10 }}
            keyboardShouldPersistTaps="handled"
          >
            {/* LIVE PREVIEW */}
            <Text style={s.prepSectionLabel}>PREVIEW</Text>
            <View style={{ transform: [{ scale: 0.72 }], marginBottom: -80, marginTop: -30, alignItems: "center" }}>
              <View style={{ width: "100%" }}>
                <MagazineCoverCard
                  cover={previewCover}
                  fallbackWeek={invite?.created_week ?? "—"}
                  onPress={() => {}}
                />
              </View>
            </View>

            {/* PHOTO */}
            <Text style={s.prepSectionLabel}>FOTO DA CAPA</Text>
            <View style={s.prepPhotoRow}>
              <Pressable
                onPress={pickPhoto}
                style={s.prepPhotoBtn}
                testID="billbowl-cover-prep-photo"
              >
                <Ionicons name="image" size={14} color="#fff" />
                <Text style={s.prepPhotoBtnTxt}>
                  {photoB64 ? "TROCAR FOTO" : invite?.has_photo ? "ATUALIZAR FOTO" : "ESCOLHER DA GALERIA"}
                </Text>
              </Pressable>
              {(photoB64 || invite?.has_photo) ? (
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                  <Ionicons name="checkmark-circle" size={16} color="#D6B35A" />
                  <Text style={{ color: "#D6B35A", fontFamily: font.display, fontWeight: "800", fontSize: 10, letterSpacing: 1 }}>
                    FOTO OK
                  </Text>
                </View>
              ) : (
                <Text style={{ color: "#5a5a63", fontFamily: font.body, fontSize: 11 }}>
                  Opcional — usaremos seu avatar como fallback.
                </Text>
              )}
            </View>

            {/* TEMPLATE */}
            <Text style={s.prepSectionLabel}>MODELO DA CAPA</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {templates.map((t) => {
                const active = template === t;
                const meta: Record<string, { label: string; icon: string }> = {
                  billbowl_top_logo: { label: "BILLBOWL", icon: "newspaper" },
                  vertical_logo_editorial: { label: "VERTICAL", icon: "reader" },
                  luxury_frame: { label: "LUXURY", icon: "diamond" },
                  minimal: { label: "MINIMAL", icon: "remove-circle-outline" },
                  split_cover: { label: "SPLIT", icon: "layers" },
                  poster_editorial: { label: "POSTER", icon: "image" },
                };
                const m = meta[t] || { label: t.toUpperCase(), icon: "star" };
                return (
                  <Pressable
                    key={t}
                    onPress={() => setTemplate(t)}
                    style={[s.prepTemplateCard, active && s.prepTemplateCardActive]}
                    testID={`billbowl-cover-prep-template-${t}`}
                  >
                    <Ionicons name={m.icon as any} size={20} color={active ? "#D6B35A" : "#a1a1aa"} />
                    <Text style={[s.prepTemplateName, active && { color: "#D6B35A" }]}>{m.label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* THEME */}
            <Text style={s.prepSectionLabel}>TEMA VISUAL</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12 }}
            >
              {themes.map((th) => {
                const c = themeColors[th] || {};
                const active = theme === th;
                const label = th.replace(/_/g, " ").toUpperCase();
                return (
                  <Pressable
                    key={th}
                    onPress={() => setTheme(th)}
                    style={[s.prepThemeChip, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-theme-${th}`}
                  >
                    <View style={{ width: 12, height: 12, backgroundColor: c.border || c.accent || "#D6B35A" }} />
                    <Text style={[s.prepThemeChipTxt, active && { color: "#fff" }]}>{label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* PRIMARY TYPOGRAPHY */}
            <Text style={s.prepSectionLabel}>TIPOGRAFIA PRIMÁRIA</Text>
            <Text style={s.prepSectionHint}>Nome do artista e manchetes grandes.</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {primaryTypographyStylesList.map((ts) => {
                const active = primaryTypographyStyle === ts;
                const label = TYPOGRAPHY_SHORT_LABELS[ts] || ts.replace(/_/g, " ").toUpperCase();
                const previewFont = COVER_TYPOGRAPHY_STYLES[ts]?.headline?.fontFamily || font.display;
                return (
                  <Pressable
                    key={`primary-${ts}`}
                    onPress={() => setPrimaryTypographyStyle(ts)}
                    style={[s.prepThemeChip, { flexShrink: 0 }, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-primary-typography-${ts}`}
                  >
                    <Ionicons name="text" size={12} color={active ? "#fff" : "#a1a1aa"} />
                    <Text style={[s.prepThemeChipTxt, { fontFamily: previewFont }, active && { color: "#fff" }]}>{label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* SECONDARY TYPOGRAPHY */}
            <Text style={s.prepSectionLabel}>TIPOGRAFIA SECUNDÁRIA</Text>
            <Text style={s.prepSectionHint}>Chamadas menores, issue, captions e detalhes editoriais.</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {secondaryTypographyStylesList.map((ts) => {
                const active = secondaryTypographyStyle === ts;
                const label = TYPOGRAPHY_SHORT_LABELS[ts] || ts.replace(/_/g, " ").toUpperCase();
                const previewFont = COVER_TYPOGRAPHY_STYLES[ts]?.coverLines?.fontFamily || font.body;
                return (
                  <Pressable
                    key={`secondary-${ts}`}
                    onPress={() => setSecondaryTypographyStyle(ts)}
                    style={[s.prepThemeChip, { flexShrink: 0 }, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-secondary-typography-${ts}`}
                  >
                    <Ionicons name="text-outline" size={12} color={active ? "#fff" : "#a1a1aa"} />
                    <Text style={[s.prepThemeChipTxt, { fontFamily: previewFont }, active && { color: "#fff" }]}>{label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* TEXT COLORS */}
            <Text style={s.prepSectionLabel}>COR PRIMÁRIA DO TEXTO</Text>
            <Text style={s.prepSectionHint}>Nome do artista e manchetes principais.</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {textColorChoiceKeys.map((key) => {
                const choice = textColorChoices[key] || { label: key.toUpperCase(), value: "#FFFFFF" };
                const choiceColor = choice.value;
                const active = normalizeCoverHexColor(primaryTextColor, "#FFFFFF") === normalizeCoverHexColor(choiceColor, "#FFFFFF");
                return (
                  <Pressable
                    key={`primary-color-${key}`}
                    onPress={() => setPrimaryTextColor(choiceColor)}
                    style={[s.prepThemeChip, { flexShrink: 0 }, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-primary-color-${key}`}
                  >
                    <View style={[s.prepColorDot, { backgroundColor: choiceColor }]} />
                    <Text style={[s.prepThemeChipTxt, active && { color: "#fff" }]}>{choice.label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            <Text style={s.prepSectionLabel}>COR SECUNDÁRIA DO TEXTO</Text>
            <Text style={s.prepSectionHint}>Chamadas laterais, detalhes, linhas e acentos.</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {textColorChoiceKeys.map((key) => {
                const choice = textColorChoices[key] || { label: key.toUpperCase(), value: "#FFFFFF" };
                const choiceColor = choice.value;
                const active = normalizeCoverHexColor(secondaryTextColor, "#E8A9BA") === normalizeCoverHexColor(choiceColor, "#E8A9BA");
                return (
                  <Pressable
                    key={`secondary-color-${key}`}
                    onPress={() => setSecondaryTextColor(choiceColor)}
                    style={[s.prepThemeChip, { flexShrink: 0 }, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-secondary-color-${key}`}
                  >
                    <View style={[s.prepColorDot, { backgroundColor: choiceColor }]} />
                    <Text style={[s.prepThemeChipTxt, active && { color: "#fff" }]}>{choice.label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* Legacy palette remains as a one-tap preset/fallback. */}
            <Text style={s.prepSectionLabel}>PRESET RÁPIDO</Text>
            <Text style={s.prepSectionHint}>Opcional: aplica uma combinação pronta de primária + secundária.</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingRight: 12, gap: 8 }}
            >
              {textColorStylesList.map((cs) => {
                const active = textColorStyle === cs;
                const palette = textColorPalettes[cs] || {};
                const swatch = palette.accent || palette.artistName || "#D6B35A";
                const label = TEXT_COLOR_SHORT_LABELS[cs] || cs.replace(/_/g, " ").toUpperCase();
                return (
                  <Pressable
                    key={cs}
                    onPress={() => {
                      setTextColorStyle(cs);
                      const pal = textColorPalettes[cs] || {};
                      setPrimaryTextColor(normalizeCoverHexColor(pal.primary || pal.artistName, primaryTextColor));
                      setSecondaryTextColor(normalizeCoverHexColor(pal.secondary || pal.coverLines, secondaryTextColor));
                    }}
                    style={[s.prepThemeChip, { flexShrink: 0 }, active && s.prepThemeChipActive]}
                    testID={`billbowl-cover-prep-textcolor-${cs}`}
                  >
                    <View style={[s.prepColorDot, { backgroundColor: swatch }]} />
                    <Text style={[s.prepThemeChipTxt, active && { color: "#fff" }]}>{label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* INTERVIEW */}
            <Text style={s.prepSectionLabel}>
              ENTREVISTA DE CAPA · {answeredCount}/{questions.length}
            </Text>
            {questions.map((q: any) => (
              <View key={q.key}>
                <Text style={s.prepQuestion}>{q.question}</Text>
                <TextInput
                  style={s.prepInput}
                  value={answers[q.key] || ""}
                  onChangeText={(v) => setAnswers((prev) => ({ ...prev, [q.key]: v }))}
                  placeholder="Sua resposta"
                  placeholderTextColor="#5a5a63"
                  multiline
                  numberOfLines={2}
                  maxLength={280}
                  testID={`billbowl-cover-prep-answer-${q.key}`}
                />
              </View>
            ))}

            {errorTxt ? (
              <Text style={{ color: "#ff6b6b", marginTop: 14, fontFamily: font.body, fontSize: 12 }}>
                {errorTxt}
              </Text>
            ) : null}

            {/* ACTIONS */}
            <View style={{ flexDirection: "row", gap: 10, marginTop: 20 }}>
              <Pressable
                onPress={save}
                disabled={saving || publishing}
                style={[s.inviteBtnGhost, { flex: 1 }, (saving || publishing) && { opacity: 0.6 }]}
                testID="billbowl-cover-prep-save"
              >
                {saving ? (
                  <ActivityIndicator color="#fff" size="small" />
                ) : (
                  <Text style={s.inviteBtnGhostTxt}>SALVAR RASCUNHO</Text>
                )}
              </Pressable>
              <Pressable
                onPress={publish}
                disabled={!canPublish || publishing}
                style={[s.prepPublishBtn, { flex: 1, marginTop: 0 }, (!canPublish || publishing) && { opacity: 0.5 }]}
                testID="billbowl-cover-prep-publish"
              >
                {publishing ? (
                  <ActivityIndicator color="#000" size="small" />
                ) : (
                  <>
                    <Ionicons name="rocket" size={14} color="#000" />
                    <Text style={s.prepPublishTxt}>PUBLICAR CAPA</Text>
                  </>
                )}
              </Pressable>
            </View>
            {!canPublish ? (
              <Text style={{ color: "#a1a1aa", fontFamily: font.body, fontSize: 11, marginTop: 8 }}>
                {!interviewComplete
                  ? "Responda todas as perguntas para publicar a capa."
                  : "Escolha modelo e tema para publicar."}
                {" Foto é opcional — usaremos seu avatar como fallback."}
              </Text>
            ) : null}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

// ─── HOME TAB ──────────────────────────────────────────────
function HomeTab({ data, onOpenChart, onOpenEntry, onOpenArticle, onOpenMagazine, onDevForceCover, onDevForceInvite, coverInvite, onAcceptInvite, onDeclineInvite, onOpenPrep, inviteBusy, devToolsEnabled }: any) {
  const highlights = data?.highlights || {};
  const articles = data?.articles || [];
  const activeCover = data?.active_cover_story || null;
  const heroArticle = activeCover ? null : articles[0];
  const rising = data?.rising_watch || [];
  const week = data?.week ?? "—";

  // News grid — when there's an active cover the whole articles list is
  // available for the news section (no hero to skip); otherwise skip slot 0.
  const newsGrid = activeCover ? articles.slice(0, 4) : articles.slice(1, 5);
  // Widgets
  const artist100 = (highlights.artist100 || []).slice(0, 3);
  const risingWatch = rising.slice(0, 3).map((e: any, i: number) => ({
    ...e, rank: e.rank || i + 1,
  }));
  // Snapshots (module) — Hot 100 + Billbowl 200 only
  const hot100 = (highlights.hot100 || []).slice(0, 3);
  const bb200 = (highlights.billbowl200 || []).slice(0, 3);

  const hot100Meta = CHART_META_FRONT.hot100;
  const bb200Meta = CHART_META_FRONT.billbowl200;
  const artistMeta = CHART_META_FRONT.artist100;
  const risingMeta = CHART_META_FRONT.rising_watch;

  const heroTitle = heroArticle?.title || "";
  const heroDek = heroArticle?.dek || heroArticle?.subtitle || "";
  const heroTag = "FEATURED STORY";
  const heroSideTitle =
    heroArticle?.side_title ||
    heroArticle?.sub_headline ||
    heroDek ||
    "Análise editorial das tabelas Billbowl desta semana.";
  const heroSideDesc =
    heroArticle?.side_dek ||
    heroArticle?.editorial_note ||
    "Descobre os números, as margens apertadas e as previsões que poderão ditar a próxima liderança nas tabelas mais importantes do jogo.";
  const heroBattle = hasBattleCollage(heroArticle);

  return (
    <View>
      {/* COVER STORY V3 — Invite banner OR prep prompt (Home block) */}
      {coverInvite && coverInvite.status === "invited" && !coverInvite.declined ? (
        <CoverInviteBanner
          invite={coverInvite}
          onAccept={onAcceptInvite}
          onDecline={onDeclineInvite}
          busy={!!inviteBusy}
        />
      ) : null}
      {coverInvite && coverInvite.status === "accepted" ? (
        <CoverPrepPrompt invite={coverInvite} onOpen={onOpenPrep} />
      ) : null}

      {/* COVER STORY V2 — Magazine Cover (portrait) + Summary block */}
      {activeCover ? (
        <View style={s.coverBlock}>
          <MagazineCoverCard
            cover={activeCover}
            fallbackWeek={week}
            issueArticles={articles}
            onPress={() => onOpenArticle(activeCover.id)}
          />
          <CoverStorySummary
            cover={activeCover}
            onPress={() => onOpenArticle(activeCover.id)}
          />
        </View>
      ) : null}

      {/* FEATURED STORY fallback (only shown when no active cover) */}
      {!activeCover && heroArticle ? (
        <View style={s.hero} testID="billbowl-hero-article">
          {/* Yellow L corners (top-left + bottom-right) */}
          <View style={[s.heroCornerL, s.heroCornerLTL]} />
          <View style={[s.heroCornerL, s.heroCornerLBR]} />

          {/* Top block: image with tag / title / dek / meta */}
          <Pressable
            onPress={() => onOpenArticle(heroArticle.id)}
            style={s.heroTop}
            testID="billbowl-hero-image"
          >
            {heroBattle ? (
              <View style={{ height: 260 }}>
                <ChartBattleCollage artists={heroArticle.related_artists} />
              </View>
            ) : (
              <HeroImage
                b64={heroArticle.cover_b64}
                imageUrl={heroArticle.cover_image_url || heroArticle.cover_asset}
                color={heroArticle.cover_color}
                title={heroArticle.related_artist_name}
                height={260}
              />
            )}
            <LinearGradient
              colors={["#00000033", "#00000088", "#000000EE"]}
              style={StyleSheet.absoluteFillObject}
            />
            <View style={s.heroTopWeek}>
              <Text style={s.heroTopWeekTxt}>SEMANA {heroArticle.week ?? week}</Text>
            </View>
            <View style={s.heroTopBody}>
              <View style={s.heroTagPill}>
                <Text style={s.heroTagTxt}>{heroTag}</Text>
              </View>
              <Text style={s.heroTitle} numberOfLines={3}>{heroTitle}</Text>
              {heroDek ? (
                <Text style={s.heroDek} numberOfLines={2}>{heroDek}</Text>
              ) : null}
              <View style={s.heroMetaRow}>
                <Text style={s.heroMetaTxt}>BY BILLBOWL STAFF</Text>
                <View style={s.heroMetaDot} />
                <Text style={s.heroMetaTxt}>READ FEATURE</Text>
                <Ionicons name="chevron-forward" size={11} color={YELLOW} style={{ marginLeft: 2 }} />
              </View>
            </View>
          </Pressable>

          {/* Bottom block: dark panel with kicker / side title / desc / CTA */}
          <View style={s.heroSide}>
            <Text style={s.heroSideKicker}>ANÁLISE DE DADOS</Text>
            <Text style={s.heroSideTitle} numberOfLines={4}>{heroSideTitle}</Text>
            <Text style={s.heroSideDesc} numberOfLines={4}>{heroSideDesc}</Text>
            <Pressable
              onPress={() => onOpenArticle(heroArticle.id)}
              style={s.heroSideBtn}
              testID="billbowl-hero-cta"
            >
              <Text style={s.heroSideBtnTxt}>LER MATÉRIA</Text>
            </Pressable>
          </View>
        </View>
      ) : null}

      {/* DEV: temporary Player Cover test action (hidden in release). */}
      {devToolsEnabled && (onDevForceCover || onDevForceInvite) ? (
        <View style={s.devBar} testID="billbowl-dev-bar">
          {onDevForceInvite ? (
            <Pressable
              onPress={onDevForceInvite}
              style={s.devBtn}
              testID="billbowl-dev-force-cover-invite"
            >
              <Ionicons name="mail" size={12} color="#000" />
              <Text style={s.devBtnTxt}>DEV: TESTAR CONVITE DE CAPA</Text>
            </Pressable>
          ) : null}
          {onDevForceCover ? (
            <Pressable
              onPress={onDevForceCover}
              style={s.devBtn}
              testID="billbowl-dev-force-player-cover"
            >
              <Ionicons name="flash" size={12} color="#000" />
              <Text style={s.devBtnTxt}>DEV: FORÇAR CAPA DO JOGADOR</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {/* ÚLTIMAS NOTÍCIAS — editorial section (2-col grid) */}
      {newsGrid.length > 0 ? (
        <View style={s.newsSection}>
          <View style={s.newsSectionHead}>
            <Text style={s.newsSectionTitle}>ÚLTIMAS NOTÍCIAS</Text>
            <Pressable
              onPress={() => onOpenMagazine && onOpenMagazine()}
              hitSlop={8}
              testID="billbowl-latest-more"
            >
              <Text style={s.newsSectionMore}>VER MAIS →</Text>
            </Pressable>
          </View>
          <View style={s.newsGrid}>
            {newsGrid.map((a: any) => (
              <HomeNewsCard
                key={a.id}
                article={a}
                onPress={() => onOpenArticle(a.id)}
              />
            ))}
          </View>
        </View>
      ) : null}

      {/* ARTIST 100 + RISING WATCH — 2 compact widgets */}
      {artist100.length > 0 || risingWatch.length > 0 ? (
        <View style={s.widgetsRow}>
          {/* Billbowl Artist 100 widget */}
          {artist100.length > 0 ? (
            <View
              style={s.widgetCard}
              testID="billbowl-snapshot-artist100"
            >
              <Pressable
                onPress={() => onOpenChart("artist100")}
                style={s.widgetHeadRow}
              >
                <Text style={[s.widgetHeadTitle, { color: artistMeta.accent }]}>
                  BILLBOWL ARTIST 100
                </Text>
                <Text style={s.widgetHeadMore}>VER TODOS →</Text>
              </Pressable>
              <View style={s.widgetDivider} />
              {artist100.map((e: any) => (
                <ArtistWidgetRow
                  key={`a100-${e.rank}`}
                  entry={e}
                  accent={artistMeta.accent}
                  onPress={() => onOpenEntry(e, artistMeta)}
                />
              ))}
            </View>
          ) : null}

          {/* Billbowl Rising Watch widget */}
          {risingWatch.length > 0 ? (
            <View
              style={s.widgetCard}
              testID="billbowl-snapshot-rising_watch"
            >
              <Pressable
                onPress={() => onOpenChart("rising_watch")}
                style={s.widgetHeadRow}
              >
                <Text style={[s.widgetHeadTitle, { color: "#d4d4d8" }]}>
                  BILLBOWL RISING WATCH
                </Text>
                <Text style={s.widgetHeadMore}>VER TODOS →</Text>
              </Pressable>
              <View style={s.widgetDivider} />
              {risingWatch.map((e: any) => (
                <RisingWidgetRow
                  key={`rw-${e.rank}`}
                  entry={e}
                  onPress={() => onOpenEntry(e, risingMeta)}
                />
              ))}
            </View>
          ) : null}
        </View>
      ) : null}

      {/* CHART SNAPSHOTS — premium module with white border */}
      {hot100.length > 0 || bb200.length > 0 ? (
        <View style={s.snapshotsModule} testID="billbowl-snapshots-module">
          {/* Floating "CHART SNAPSHOTS" label pill */}
          <View style={s.snapModuleLabelPill}>
            <Text style={s.snapModuleLabelPillTxt}>CHART SNAPSHOTS</Text>
          </View>

          {/* Snapshot 1: Hot 100 */}
          {hot100.length > 0 ? (
            <View style={s.snapBlock} testID="billbowl-snapshot-hot100">
              <Pressable
                onPress={() => onOpenChart("hot100")}
                style={s.snapBlockHead}
              >
                <Text style={[s.snapBlockTitleSerif, { color: hot100Meta.accent }]}>
                  Billbowl Hot 100
                </Text>
                <Text style={s.snapBlockMore}>VER TODOS</Text>
              </Pressable>
              <View style={s.snapBlockDivider} />
              {hot100.map((e: any) => (
                <SnapshotRow
                  key={`h100-${e.rank}`}
                  entry={e}
                  accent={hot100Meta.accent}
                  onPress={() => onOpenEntry(e, hot100Meta)}
                />
              ))}
            </View>
          ) : null}

          {/* Snapshot 2: Billbowl 200 */}
          {bb200.length > 0 ? (
            <View style={s.snapBlock} testID="billbowl-snapshot-billbowl200">
              <Pressable
                onPress={() => onOpenChart("billbowl200")}
                style={s.snapBlockHead}
              >
                <Text style={[s.snapBlockTitleSerif, { color: bb200Meta.accent }]}>
                  Billbowl 200
                </Text>
                <Text style={s.snapBlockMore}>VER TODOS</Text>
              </Pressable>
              <View style={s.snapBlockDivider} />
              {bb200.map((e: any) => (
                <SnapshotRow
                  key={`bb200-${e.rank}`}
                  entry={e}
                  accent={bb200Meta.accent}
                  onPress={() => onOpenEntry(e, bb200Meta)}
                />
              ))}
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

// ─── CHARTS TAB ────────────────────────────────────────────
type ChartCache = Record<string, { week: number; data: any }>;

function ChartsTab({ aid, week, onOpenEntry, cacheRef, initialChart }: any) {
  const [selected, setSelected] = useState<string>(
    initialChart && CHART_META_FRONT[initialChart] ? initialChart : "hot100",
  );
  const [status, setStatus] = useState<"loading" | "ok" | "error" | "empty">("loading");
  const [data, setData] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");

  // Sync from parent when it requests a specific chart (e.g. "Ver todos").
  useEffect(() => {
    if (initialChart && CHART_META_FRONT[initialChart]) {
      setSelected(initialChart);
    }
  }, [initialChart]);

  const load = useCallback(async () => {
    const cached = cacheRef.current?.[selected];
    if (cached && cached.week === week && cached.data) {
      setData(cached.data);
      setStatus(cached.data.entries?.length ? "ok" : "empty");
      return;
    }
    setStatus("loading");
    setData(null);
    setErrorMsg("");
    try {
      const d = await api.billbowlChartDetail(aid, selected);
      const entries = d?.entries || [];
      const nextData = { ...d, entries };
      cacheRef.current[selected] = { week, data: nextData };
      setData(nextData);
      setStatus(entries.length ? "ok" : "empty");
    } catch (e: any) {
      setErrorMsg(e?.message || "Falha na conexão");
      setStatus("error");
    }
  }, [aid, selected, week, cacheRef]);

  useEffect(() => { load(); }, [load]);

  const meta = CHART_META_FRONT[selected];

  return (
    <View>
      {/* Chart selector — horizontal chip row */}
      <View style={{ height: 56, marginBottom: 4 }}>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={s.chipRow}
          testID="billbowl-chart-selector"
        >
          {CHART_ORDER.map((cid) => {
            const active = cid === selected;
            const m = CHART_META_FRONT[cid];
            return (
              <Pressable
                key={cid}
                onPress={() => setSelected(cid)}
                style={[
                  s.chip,
                  active && { backgroundColor: m.accent + "22", borderColor: m.accent },
                ]}
                testID={`billbowl-chip-${cid}`}
              >
                <Text style={[s.chipTxt, active && { color: m.accent }]} numberOfLines={1}>
                  {m.short}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      {/* Editorial chart header */}
      <View style={s.chartHeader}>
        <View style={[s.chartHeaderRule, { backgroundColor: meta.accent }]} />
        <Text style={[s.chartHeaderKicker, { color: meta.accent }]}>OFFICIAL BILLBOWL CHART</Text>
        <Text style={[s.chartTitle, { color: meta.accent }]}>{meta.name.toUpperCase()}</Text>
        <Text style={s.chartTagline}>{meta.tagline}</Text>
        <View style={s.chartWeekRow}>
          <View style={s.chartWeekBar} />
          <Text style={s.chartWeek}>SEMANA {data?.week || week}</Text>
          <View style={s.chartWeekBar} />
        </View>
      </View>

      {status === "loading" ? (
        <View style={{ padding: 40, alignItems: "center" }}>
          <ActivityIndicator color={YELLOW} />
        </View>
      ) : status === "error" ? (
        <View style={{ padding: 40, alignItems: "center" }} testID="billbowl-chart-error">
          <Ionicons name="cloud-offline-outline" size={38} color="#666" />
          <Text style={s.errorTxt}>Não foi possível carregar esta chart.</Text>
          <Text style={s.errorSub}>{errorMsg}</Text>
          <Pressable
            onPress={load}
            style={s.retryBtn}
            testID="billbowl-chart-retry"
          >
            <Ionicons name="refresh" size={14} color="#000" />
            <Text style={s.retryTxt}>Tentar novamente</Text>
          </Pressable>
        </View>
      ) : status === "empty" ? (
        <View style={{ padding: 40, alignItems: "center" }}>
          <Text style={s.empty} testID="billbowl-chart-empty">
            Sem dados para essa chart ainda.
          </Text>
        </View>
      ) : (
        <View style={{ paddingHorizontal: 8 }}>
          {(data?.entries || []).map((e: any) => (
            <ChartRow
              key={`${selected}-${e.rank}-${e.entity_id}`}
              entry={e}
              kind={meta.kind}
              onPress={() => onOpenEntry(e, meta)}
            />
          ))}
        </View>
      )}
    </View>
  );
}

// ─── MAGAZINE TAB (redesign) ───────────────────────────────
function MagazineTab({ aid, onOpenArticle }: any) {
  const [articles, setArticles] = useState<any[]>([]);
  const [status, setStatus] = useState<"loading" | "ok" | "error" | "empty">("loading");
  const [errorMsg, setErrorMsg] = useState<string>("");

  const load = useCallback(async () => {
    setStatus("loading");
    setErrorMsg("");
    try {
      const d = await api.billbowlArticles(aid, 40);
      const list = d?.articles || [];
      setArticles(list);
      setStatus(list.length ? "ok" : "empty");
    } catch (e: any) {
      setErrorMsg(e?.message || "Falha na conexão");
      setStatus("error");
    }
  }, [aid]);

  useEffect(() => { load(); }, [load]);

  if (status === "loading") {
    return (
      <View style={{ padding: 40, alignItems: "center" }}>
        <ActivityIndicator color={YELLOW} />
      </View>
    );
  }
  if (status === "error") {
    return (
      <View style={{ padding: 40, alignItems: "center" }}>
        <Text style={s.errorTxt}>Falha ao carregar magazine.</Text>
        <Text style={s.errorSub}>{errorMsg}</Text>
        <Pressable onPress={load} style={s.retryBtn}>
          <Ionicons name="refresh" size={14} color="#000" />
          <Text style={s.retryTxt}>Tentar novamente</Text>
        </Pressable>
      </View>
    );
  }
  if (status === "empty") {
    return <Text style={s.empty}>Sem artigos ainda.</Text>;
  }

  // V1.2.7 — Featured + up to 4 More Stories + Archive.
  // Deduplicate by id so a cover_story that lands in slot 0 is never
  // repeated in More Stories or Archive.
  const featured = articles[0] || null;
  const seenIds = new Set<string>();
  if (featured?.id) seenIds.add(featured.id);
  const moreStories = articles
    .filter((a: any) => a?.id && !seenIds.has(a.id))
    .slice(0, 4);
  moreStories.forEach((a: any) => { if (a?.id) seenIds.add(a.id); });
  const archive = articles.filter((a: any) => a?.id && !seenIds.has(a.id));

  return (
    <View style={{ paddingTop: 8 }} testID="billbowl-magazine-tab">
      {/* Magazine masthead line */}
      <View style={s.magHeader}>
        <View style={s.magHeaderRule} />
        <Text style={s.magHeaderKicker}>THE BILLBOWL MAGAZINE</Text>
        <Text style={s.magHeaderLabel}>This Week&apos;s Edition</Text>
      </View>

      {/* Featured story */}
      {featured ? (
        <FeaturedCard
          article={featured}
          onPress={() => onOpenArticle(featured.id)}
        />
      ) : null}

      {/* More Stories — 2-column grid, up to 4 cards */}
      {moreStories.length > 0 ? (
        <>
          <EditorialSectionHead label="More Stories" kicker="ALSO THIS WEEK" />
          <View style={s.secondaryGrid} testID="billbowl-magazine-more-stories">
            {moreStories.map((a: any) => (
              <SecondaryCard
                key={a.id}
                article={a}
                onPress={() => onOpenArticle(a.id)}
              />
            ))}
          </View>
        </>
      ) : null}

      {/* Archive list */}
      {archive.length > 0 ? (
        <>
          <EditorialSectionHead label="From The Archive" kicker="EVERY STORY" />
          {archive.map((a: any) => (
            <ArticleCard
              key={a.id}
              article={a}
              onPress={() => onOpenArticle(a.id)}
            />
          ))}
        </>
      ) : null}
    </View>
  );
}

// ─── ARTICLE DETAIL (major redesign) ───────────────────────
function ArticleDetail({ aid, articleId, onBack, onOpenStreamify }: any) {
  const [a, setA] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    (async () => {
      try {
        const d = await api.billbowlArticle(aid, articleId);
        setA(d);
      } catch (e: any) {
        setErr(e?.message || "Falha ao carregar artigo");
      }
    })();
  }, [aid, articleId]);

  const readTime = useMemo(() => {
    if (!a) return null;
    const paragraphs: string[] = a.paragraphs && a.paragraphs.length
      ? a.paragraphs
      : (a.body ? [a.body] : []);
    const words = paragraphs.join(" ").split(/\s+/).filter(Boolean).length
      + (a.dek || "").split(/\s+/).filter(Boolean).length;
    if (words < 20) return null;
    const minutes = Math.max(1, Math.round(words / 220));
    return `${minutes} MIN READ`;
  }, [a]);

  if (err) {
    return (
      <View style={{ padding: 40, alignItems: "center" }}>
        <Text style={s.errorTxt}>{err}</Text>
        <Pressable onPress={onBack} style={s.retryBtn}>
          <Text style={s.retryTxt}>Voltar</Text>
        </Pressable>
      </View>
    );
  }
  if (!a) {
    return (
      <View style={{ padding: 40, alignItems: "center" }}>
        <ActivityIndicator color={YELLOW} />
      </View>
    );
  }

  const dek: string = a.dek || a.subtitle || "";
  const byline: string = a.byline || "Billbowl Staff";
  const pullQuote: string | undefined = a.pull_quote;
  const paragraphs: string[] = a.paragraphs && a.paragraphs.length
    ? a.paragraphs
    : (a.body ? [a.body] : []);
  const statsContext: { label?: string; value?: string; k?: string; v?: string }[] = a.stats_context || [];
  const whyItMatters: string | undefined = a.why_it_matters;
  const whatToWatchNext: string | undefined = a.what_to_watch_next;
  const isCoverStory: boolean = a.category === "cover_story" || !!a.is_cover_story;
  const isChartBattle: boolean = a.category === "chart_battle" &&
    Array.isArray(a.related_artists) &&
    (a.related_artists as any[]).filter(Boolean).length >= 2;
  const heroHeight = isCoverStory ? 400 : 320;

  return (
    <ScrollView
      contentContainerStyle={{ paddingBottom: 60, backgroundColor: BLACK }}
      style={{ backgroundColor: BLACK }}
      testID="billbowl-article-detail"
    >
      {/* Back row */}
      <View style={ad.backRow}>
        <Pressable
          onPress={onBack}
          style={ad.backLink}
          testID="billbowl-article-back"
          hitSlop={8}
        >
          <Ionicons name="chevron-back" size={16} color={YELLOW} />
          <Text style={ad.backLinkTxt}>VOLTAR À PÁGINA ANTERIOR</Text>
        </Pressable>
      </View>

      {/* Editorial FEATURE card (bordered masthead card) */}
      <View style={[ad.featureCard, isCoverStory && ad.featureCardCover]}>
        {/* corner accents */}
        <View style={[ad.corner, ad.cornerTL]} />
        <View style={[ad.corner, ad.cornerTR]} />
        <View style={[ad.corner, ad.cornerBL]} />
        <View style={[ad.corner, ad.cornerBR]} />

        <View style={ad.featureImageWrap}>
          {isChartBattle ? (
            <View style={{ height: heroHeight }}>
              <ChartBattleCollage artists={a.related_artists} />
            </View>
          ) : (
            <HeroImage
              b64={a.cover_b64}
              imageUrl={a.cover_image_url || a.cover_asset}
              color={a.cover_color}
              title={a.related_artist_name}
              height={heroHeight}
            />
          )}
          <LinearGradient
            colors={["#00000000", "#00000066", "#000000FA"]}
            style={StyleSheet.absoluteFillObject}
          />
          <View style={ad.featureImageOverlay}>
            {isCoverStory ? (
              <View style={ad.coverBadge} testID="billbowl-cover-badge">
                <Text style={ad.coverBadgeTxt}>COVER STORY</Text>
              </View>
            ) : (
              <View style={ad.categoryPill}>
                <Text style={ad.categoryPillTxt}>
                  {formatCategory(a.category).toUpperCase()}
                </Text>
              </View>
            )}
          </View>
        </View>

        <View style={ad.featureBody}>
          <Text style={[ad.title, isCoverStory && { fontSize: 34, lineHeight: 38 }]}>
            {a.title}
          </Text>

          {dek ? (
            <Text style={ad.sub} testID="billbowl-article-dek">{dek}</Text>
          ) : null}

          <View style={ad.bylineRow}>
            <View style={ad.bylineRule} />
            <View style={{ paddingHorizontal: 10, alignItems: "center" }}>
              <Text style={ad.byline} testID="billbowl-article-byline">
                BY {byline.toUpperCase()}
              </Text>
              <View style={ad.bylineMetaRow}>
                <Text style={ad.bylineMeta}>SEMANA {a.week}</Text>
                {readTime ? (
                  <>
                    <View style={ad.bylineMetaDot} />
                    <Text style={ad.bylineMeta}>{readTime}</Text>
                  </>
                ) : null}
              </View>
            </View>
            <View style={ad.bylineRule} />
          </View>
        </View>
      </View>

      {/* BODY (dark, off-white text) */}
      <View style={ad.body}>
        {paragraphs.map((p, i) => {
          if (i === 0 && p && p.length > 3) {
            const first = p.charAt(0);
            const rest = p.slice(1);
            return (
              <View key={i} style={{ flexDirection: "row", marginTop: 2 }}>
                <Text style={ad.dropCap}>{first}</Text>
                <Text style={[ad.para, { flex: 1, marginTop: 4 }]}>{rest}</Text>
              </View>
            );
          }
          return <Text key={i} style={ad.para}>{p}</Text>;
        })}

        {/* Pull quote */}
        {pullQuote ? (
          <View style={ad.pullQuote} testID="billbowl-article-pullquote">
            <View style={ad.pullQuoteRule} />
            <Text style={ad.pullQuoteTxt}>&ldquo;{pullQuote}&rdquo;</Text>
            <View style={ad.pullQuoteRuleBottom} />
            <Text style={ad.pullQuoteAttr}>— BILLBOWL EDITORIAL</Text>
          </View>
        ) : null}

        {/* By The Numbers */}
        {statsContext && statsContext.length > 0 ? (
          <View style={ad.statsBox} testID="billbowl-article-stats">
            <View style={ad.statsHead}>
              <View style={ad.statsHeadRule} />
              <Text style={ad.statsHeadTxt}>BY THE NUMBERS</Text>
              <View style={ad.statsHeadRule} />
            </View>
            <View style={ad.statsGrid}>
              {statsContext.map((sc: any, i: number) => {
                const label = sc.label || sc.k || "";
                const value = sc.value || sc.v || "";
                return (
                  <View key={`sc-${i}`} style={ad.statCell}>
                    <Text style={ad.statCellVal}>{value}</Text>
                    <Text style={ad.statCellLbl}>{String(label).toUpperCase()}</Text>
                  </View>
                );
              })}
            </View>
          </View>
        ) : null}

        {/* Editorial sidebars */}
        {whyItMatters ? (
          <View style={ad.calloutBox} testID="billbowl-article-why">
            <View style={ad.calloutBar} />
            <View style={{ flex: 1 }}>
              <Text style={ad.calloutHead}>WHY IT MATTERS</Text>
              <Text style={ad.calloutBody}>{whyItMatters}</Text>
            </View>
          </View>
        ) : null}

        {whatToWatchNext ? (
          <View style={ad.calloutBox} testID="billbowl-article-next">
            <View style={[ad.calloutBar, { backgroundColor: "#00E5FF" }]} />
            <View style={{ flex: 1 }}>
              <Text style={[ad.calloutHead, { color: "#00E5FF" }]}>
                WHAT TO WATCH NEXT
              </Text>
              <Text style={ad.calloutBody}>{whatToWatchNext}</Text>
            </View>
          </View>
        ) : null}

        {/* Footer */}
        <View style={ad.footer}>
          <View style={ad.footerRule} />
          <Text style={ad.meta}>
            BILLBOWL · SEMANA {a.week}
            {a.related_artist_name ? `  ·  ${a.related_artist_name.toUpperCase()}` : ""}
          </Text>
          {a.related_release_id ? (
            <Pressable
              onPress={() => onOpenStreamify(a.related_release_id)}
              style={ad.streamifyBtn}
              testID="billbowl-article-open-streamify"
            >
              <Ionicons name="play" size={14} color="#000" />
              <Text style={ad.streamifyTxt}>View on Streamify</Text>
            </Pressable>
          ) : null}

          <Text style={ad.colophon}>
            THE OFFICIAL MUSIC PUBLICATION{"\n"}OF THE WORLD OF RISING
          </Text>
        </View>
      </View>
    </ScrollView>
  );
}

// ─── MAIN SCREEN ───────────────────────────────────────────
export default function BillbowlApp() {
  const router = useRouter();
  const [aid, setAid] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);
  const [home, setHome] = useState<any>(null);
  const [homeStatus, setHomeStatus] = useState<"loading" | "ok" | "error">("loading");
  const [homeErr, setHomeErr] = useState<string>("");
  const [tab, setTab] = useState<"home" | "charts" | "magazine">("home");
  const [openArticle, setOpenArticle] = useState<string | null>(null);
  const [openEntry, setOpenEntry] = useState<{ entry: any; meta: any } | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [initialChart, setInitialChart] = useState<string>("hot100");
  const chartCacheRef = useRef<ChartCache>({});

  // Cover Story V3 — invite / prep state
  const [prepOpen, setPrepOpen] = useState(false);
  const [invitePayload, setInvitePayload] = useState<any>(null);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [devToolsEnabled, setDevToolsEnabled] = useState(FRONTEND_DEV_TOOLS_ENABLED);

  const loadInvitePayload = useCallback(async (id: string) => {
    try {
      const data = await api.billbowlCoverInvite(id);
      setInvitePayload(data);
    } catch (e: any) {
      // Non-fatal — home still renders. Log so silent regressions are visible.
      console.warn(
        "[Billbowl] loadInvitePayload failed for artist",
        id,
        "→",
        e?.message || e,
      );
    }
  }, []);

  const loadHome = useCallback(async (id: string) => {
    setHomeStatus("loading");
    setHomeErr("");
    try {
      const first = await api.billbowlHome(id);
      let resolved = first;
      if (!first?.articles?.length) {
        try { await api.billbowlRegenerate(id); } catch {}
        resolved = await api.billbowlHome(id);
      }
      const hasEditorialContent = Boolean(
        resolved && (
          resolved?.articles?.length ||
          resolved?.radar_headlines?.length ||
          resolved?.highlights?.hot100?.length ||
          resolved?.highlights?.billbowl200?.length ||
          resolved?.highlights?.artist100?.length
        )
      );
      if (!hasEditorialContent) {
        throw new Error("O backend respondeu sem conteúdo editorial do Billbowl.");
      }
      setHome(resolved);
      setHomeStatus("ok");
    } catch (e: any) {
      setHome(null);
      setHomeErr(e?.message || "Falha ao carregar");
      setHomeStatus("error");
    }
  }, []);

  useEffect(() => {
    (async () => {
      const id = await getArtistId();
      if (!id) return;
      setAid(id);
      const st = await api.getState(id).catch(() => null);
      setState(st);
      const cfg = await api.appConfig().catch(() => null);
      setDevToolsEnabled(Boolean(
        FRONTEND_DEV_TOOLS_ENABLED ||
        cfg?.billbowl_dev_tools_enabled ||
        cfg?.dev_tools_enabled
      ));
      await loadHome(id);
      await loadInvitePayload(id);
    })();
  }, [loadHome, loadInvitePayload]);

  const openReleasePublic = (release_id: string) => {
    if (!release_id) return;
    router.push({ pathname: "/streamify-release", params: { id: release_id } });
  };

  const openArtistProfile = (entry: any) => {
    const npc_id = entry.npc_id;
    if (npc_id) {
      router.push({ pathname: "/social/streamify", params: { deeplink_artist: npc_id } });
    }
  };

  const week = home?.week ?? state?.state?.week ?? 1;

  // Build radar items — prefer backend-generated `radar_headlines` (V1.2.7),
  // which returns 6–8 full editorial sentences per week. Falls back to the
  // legacy client-side heuristic if the backend didn't emit them.
  const radarItems = useMemo(() => {
    if (openArticle) return [];
    const wk = state?.state?.week ?? week;

    // Preferred: backend-generated headlines (already deduped + clipped).
    const backendItems: string[] = Array.isArray(home?.radar_headlines)
      ? home.radar_headlines.filter((s: any) => typeof s === "string" && s.trim().length > 0)
      : [];
    if (backendItems.length > 0) {
      // Uppercase for the ticker look; keep punctuation and full sentences.
      return backendItems.slice(0, 8).map((t) => t.replace(/\s+/g, " ").trim().toUpperCase());
    }

    // Legacy fallback (no backend headlines yet).
    const h = home?.highlights || {};
    const raw: string[] = [];

    const weekArticles = (home?.articles || []).filter(
      (a: any) => (a?.week ?? wk) === wk,
    );
    weekArticles.slice(0, 4).forEach((a: any) => {
      if (a?.title) raw.push(String(a.title));
    });

    const hot = h.hot100?.[0];
    if (hot?.title) {
      raw.push(`#1 ${hot.title} — ${hot.artist_name || ""}`.trim());
    }
    const alb = h.billbowl200?.[0];
    if (alb?.title) {
      raw.push(`${alb.title} lidera o Billbowl 200`);
    }
    const artist = h.artist100?.[0];
    if (artist?.artist_name) {
      raw.push(`${artist.artist_name} lidera o Artist 100`);
    }
    const rising = home?.rising_watch?.[0];
    if (rising?.artist_name) {
      raw.push(`Rising Watch acompanha ${rising.artist_name}`);
    }
    if (raw.length === 0) {
      raw.push(`THIS WEEK’S EDITION · SEMANA ${wk}`);
    }

    const seen = new Set<string>();
    const out: string[] = [];
    raw.forEach((t) => {
      const norm = t.replace(/\s+/g, " ").trim().toLowerCase();
      if (!norm) return;
      if (seen.has(norm)) return;
      seen.add(norm);
      out.push(t.replace(/\s+/g, " ").trim().toUpperCase());
    });
    return out.slice(0, 8);
  }, [home, state, week, openArticle]);

  if (!aid) {
    return (
      <View style={s.centerScreen}>
        <ActivityIndicator color={YELLOW} />
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: BLACK }} testID="billbowl-app">
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar
          tint="#fff"
          dateLabel={state?.state?.fictional_date}
          week={state?.state?.week}
        />
        <BillbowlHeader
          label={openArticle ? undefined : `SEMANA ${state?.state?.week ?? ""}  ·  ED. ${state?.state?.week ?? "01"}`}
          radarItems={radarItems}
          showTicker={!openArticle}
          onBack={
            openArticle
              ? () => setOpenArticle(null)
              : () => router.replace("/(tabs)/social")
          }
        />

        {openArticle ? (
          <ArticleDetail
            aid={aid}
            articleId={openArticle}
            onBack={() => setOpenArticle(null)}
            onOpenStreamify={openReleasePublic}
          />
        ) : (
          <>
            <TabBar current={tab} onChange={(v: any) => setTab(v)} />
            <ScrollView
              contentContainerStyle={{ paddingBottom: 100 }}
              refreshControl={
                <RefreshControl
                  refreshing={refreshing}
                  onRefresh={async () => {
                    setRefreshing(true);
                    chartCacheRef.current = {};
                    await loadHome(aid);
                    setRefreshing(false);
                  }}
                  tintColor={YELLOW}
                />
              }
            >
              {tab === "home" ? (
                homeStatus === "loading" ? (
                  <View style={{ padding: 40, alignItems: "center" }}>
                    <ActivityIndicator color={YELLOW} />
                  </View>
                ) : homeStatus === "error" ? (
                  <View style={{ padding: 40, alignItems: "center" }} testID="billbowl-home-error">
                    <Ionicons name="cloud-offline-outline" size={38} color="#666" />
                    <Text style={s.errorTxt}>Não foi possível carregar o Billbowl.</Text>
                    <Text style={s.errorSub}>{homeErr}</Text>
                    <Pressable onPress={() => loadHome(aid)} style={s.retryBtn}>
                      <Ionicons name="refresh" size={14} color="#000" />
                      <Text style={s.retryTxt}>Tentar novamente</Text>
                    </Pressable>
                  </View>
                ) : (
                  <View testID="billbowl-home-ready">
                  <HomeTab
                    data={home}
                    onOpenChart={(chartId: string) => {
                      if (chartId && CHART_META_FRONT[chartId]) {
                        setInitialChart(chartId);
                      }
                      setTab("charts");
                    }}
                    onOpenMagazine={() => setTab("magazine")}
                    onOpenEntry={(entry: any, meta: any) => setOpenEntry({ entry, meta })}
                    onOpenArticle={(id: string) => setOpenArticle(id)}
                    coverInvite={home?.cover_invite}
                    inviteBusy={inviteBusy}
                    devToolsEnabled={devToolsEnabled}
                    onAcceptInvite={async () => {
                      if (!aid) return;
                      setInviteBusy(true);
                      try {
                        await api.billbowlCoverInviteRespond(aid, true);
                        await loadHome(aid);
                        await loadInvitePayload(aid);
                        setPrepOpen(true);
                      } catch (e: any) {
                        console.warn(
                          "[Billbowl] accept invite failed →",
                          e?.message || e,
                        );
                        Alert.alert(
                          "Aceitar capa falhou",
                          e?.message ||
                            "Não foi possível aceitar o convite de capa. Verifique o backend/console.",
                        );
                      } finally {
                        setInviteBusy(false);
                      }
                    }}
                    onDeclineInvite={async () => {
                      if (!aid) return;
                      setInviteBusy(true);
                      try {
                        await api.billbowlCoverInviteRespond(aid, false);
                        await loadHome(aid);
                      } catch (e: any) {
                        console.warn(
                          "[Billbowl] decline invite failed →",
                          e?.message || e,
                        );
                        Alert.alert(
                          "Recusar capa falhou",
                          e?.message ||
                            "Não foi possível recusar o convite de capa. Verifique o backend/console.",
                        );
                      } finally {
                        setInviteBusy(false);
                      }
                    }}
                    onOpenPrep={async () => {
                      if (!aid) return;
                      await loadInvitePayload(aid);
                      setPrepOpen(true);
                    }}
                    onDevForceCover={async () => {
                      if (!aid) return;
                      try {
                        await api.billbowlDevPlayerCover(aid);
                        await loadHome(aid);
                      } catch (e: any) {
                        console.warn(
                          "[Billbowl] DEV force player cover failed →",
                          e?.message || e,
                        );
                        Alert.alert(
                          "DEV capa do jogador falhou",
                          e?.message ||
                            "Não foi possível forçar a capa do jogador. Verifique o backend/console.",
                        );
                      }
                    }}
                    onDevForceInvite={async () => {
                      if (!aid) return;
                      setInviteBusy(true);
                      try {
                        // DEV helper should recreate the original test flow:
                        // create a real invite, refresh Home so the Accept/Decline
                        // banner appears, and preload the payload. The editor opens
                        // only after the player taps "ACEITAR CAPA".
                        console.log(
                          "[Billbowl] DEV force cover invite → POST /api/billbowl/" +
                            aid +
                            "/dev/cover-invite",
                        );
                        const res = await api.billbowlDevCoverInvite(aid);
                        const invite = res?.invite || null;
                        if (invite) {
                          setHome((prev: any) => ({ ...(prev || {}), cover_invite: invite }));
                        }
                        await loadHome(aid);
                        await loadInvitePayload(aid);
                        setPrepOpen(false);
                      } catch (e: any) {
                        console.warn(
                          "[Billbowl] DEV force cover invite failed →",
                          e?.message || e,
                        );
                        Alert.alert(
                          "DEV convite falhou",
                          e?.message ||
                            "Não foi possível criar o convite de capa. Verifique o backend/console.",
                        );
                      } finally {
                        setInviteBusy(false);
                      }
                    }}
                  />
                  </View>
                )
              ) : tab === "charts" ? (
                <ChartsTab
                  aid={aid}
                  week={week}
                  cacheRef={chartCacheRef}
                  initialChart={initialChart}
                  onOpenEntry={(entry: any, meta: any) => setOpenEntry({ entry, meta })}
                />
              ) : (
                <MagazineTab
                  aid={aid}
                  onOpenArticle={(id: string) => setOpenArticle(id)}
                />
              )}
            </ScrollView>
          </>
        )}
      </SafeAreaView>

      <EntryDetailSheet
        entry={openEntry?.entry || null}
        chartMeta={openEntry?.meta || null}
        onClose={() => setOpenEntry(null)}
        onOpenStreamify={(rid: string) => {
          setOpenEntry(null);
          openReleasePublic(rid);
        }}
        onOpenArtist={(entry: any) => {
          setOpenEntry(null);
          openArtistProfile(entry);
        }}
      />

      <CoverPrepSheet
        visible={prepOpen && !!aid && !!invitePayload?.invite}
        aid={aid || ""}
        invite={invitePayload?.invite}
        optionsPayload={invitePayload}
        onClose={() => setPrepOpen(false)}
        onPublished={async () => {
          setPrepOpen(false);
          if (aid) {
            await loadHome(aid);
            await loadInvitePayload(aid);
          }
        }}
      />
    </View>
  );
}

// ─── STYLES ────────────────────────────────────────────────
const s = StyleSheet.create({
  centerScreen: {
    flex: 1, backgroundColor: BLACK,
    alignItems: "center", justifyContent: "center",
  },

  // Ticker
  ticker: {
    height: 30,
    backgroundColor: YELLOW,
    flexDirection: "row",
    alignItems: "center",
    paddingLeft: 12,
    paddingRight: 0,
    overflow: "hidden",
  },
  tickerFixed: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingRight: 10,
    height: "100%",
  },
  tickerDotWrap: {
    width: 10, height: 10, alignItems: "center", justifyContent: "center",
  },
  tickerDot: {
    width: 7, height: 7, borderRadius: 999,
  },
  tickerDotHalo: {
    position: "absolute",
    width: 7, height: 7, borderRadius: 999,
    backgroundColor: "#E60000",
  },
  tickerLabel: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2.2,
  },
  tickerSep: {
    width: 1, height: 12, backgroundColor: BLACK, opacity: 0.35,
    marginLeft: 4,
  },
  tickerViewport: {
    flex: 1, overflow: "hidden", height: "100%",
    justifyContent: "center",
  },
  tickerTrack: {
    flexDirection: "row",
    alignItems: "center",
  },
  tickerText: {
    color: BLACK, fontFamily: font.display, fontWeight: "700",
    fontSize: 10.5, letterSpacing: 1.3,
    flexShrink: 0,
  },

  // Masthead
  masthead: {
    height: 82,
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    backgroundColor: BLACK,
  },
  mastheadAccent: {
    height: 2,
    backgroundColor: YELLOW,
    opacity: 0.9,
  },
  backBtn: {
    width: 32, height: 32, alignItems: "center", justifyContent: "center",
    borderRadius: 999, backgroundColor: "#1a1a1a",
  },
  mastheadCenter: { flex: 1, alignItems: "center" },
  logoWordmark: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 42, letterSpacing: -1.8, fontStyle: "italic",
    lineHeight: 46, textTransform: "lowercase",
  },
  mastheadSubRow: {
    flexDirection: "row", alignItems: "center",
    marginTop: 6, gap: 8,
  },
  mastheadSubRule: {
    width: 16, height: 1, backgroundColor: YELLOW,
  },
  headerSub: {
    color: YELLOW, fontSize: 9, fontFamily: font.display,
    letterSpacing: 2.8, fontWeight: "800",
  },

  // Tabs
  tabBar: {
    flexDirection: "row",
    paddingHorizontal: 12,
    backgroundColor: BLACK,
    borderBottomWidth: 1,
    borderBottomColor: RULE_DARK,
  },
  tabBtn: {
    paddingTop: 14,
    paddingHorizontal: 18,
    alignItems: "center",
  },
  tabTxt: {
    color: "#5a5a5a",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 12,
    letterSpacing: 2,
    marginBottom: 10,
  },
  tabTxtActive: { color: "#fff" },
  tabRule: {
    height: 3,
    width: "100%",
    backgroundColor: "transparent",
  },
  tabRuleActive: { backgroundColor: YELLOW },

  // Cover Story V2 block — MagazineCoverCard + Summary
  coverBlock: {
    marginTop: 14,
    marginBottom: 24,
  },
  magCoverCard: {
    marginHorizontal: 14,
    backgroundColor: "#050505",
    borderWidth: 1,
    borderColor: "#2a2a2a",
    overflow: "hidden",
    // Slight lift so it feels like a magazine sitting on the table.
    ...platformBoxShadow("#000", 0.5, 12, { width: 0, height: 8 }, 8),
  },
  magCoverImageWrap: {
    width: "100%",
    // Portrait 3:4 aspect via explicit height on HeroImage (520). We rely on
    // the child height so the overlay siblings stack correctly.
    position: "relative",
  },
  magCoverRule: {
    position: "absolute",
    left: 12, right: 12,
    height: 2,
    backgroundColor: YELLOW,
  },
  magCoverRuleTop: { top: 96 },
  magCoverRuleBottom: { bottom: 66 },
  magCoverCornerL: {
    position: "absolute",
    width: 18, height: 18,
    borderColor: YELLOW,
  },
  magCoverCornerTL: { top: 10, left: 10, borderTopWidth: 2, borderLeftWidth: 2 },
  magCoverCornerTR: { top: 10, right: 10, borderTopWidth: 2, borderRightWidth: 2 },
  magCoverCornerBL: { bottom: 10, left: 10, borderBottomWidth: 2, borderLeftWidth: 2 },
  magCoverCornerBR: { bottom: 10, right: 10, borderBottomWidth: 2, borderRightWidth: 2 },
  magCoverTop: {
    position: "absolute",
    top: 40, left: 20, right: 20,
    alignItems: "flex-start",
  },
  magCoverMasthead: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 40,
    letterSpacing: -1.2,
    lineHeight: 42,
    textTransform: "lowercase",
  },
  magCoverIssueRow: {
    marginTop: 16,
    flexDirection: "row",
    alignItems: "center",
  },
  magCoverIssueTxt: {
    color: YELLOW,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 10,
    letterSpacing: 1.6,
  },
  magCoverIssueDot: {
    width: 4, height: 4, borderRadius: 2,
    backgroundColor: YELLOW,
    marginHorizontal: 6,
  },
  // V1.3 — premium cover extras
  magCoverInnerFrame: {
    position: "absolute",
    top: 7, left: 7, right: 7, bottom: 7,
    borderWidth: 1,
  },
  magCoverVerticalWordmarkWrap: {
    position: "absolute",
    left: -34, top: "42%",
    transform: [{ rotate: "-90deg" }],
  },
  magCoverVerticalWordmark: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 30,
    letterSpacing: -0.8,
    textTransform: "lowercase",
  },
  magCoverTopRight: {
    position: "absolute",
    top: 20, right: 18,
    alignItems: "flex-end",
  },

  // ─── V1.3.2 template-specific styles ────────────────────

  // BILLBOWL — huge masthead spanning full width, tight bottom hierarchy.
  tplBillbowlMasthead: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 56,
    lineHeight: 58,
    letterSpacing: -2.4,
    textTransform: "lowercase",
    alignSelf: "stretch",
    color: "#fff",
  },
  tplBillbowlArtist: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 32,
    lineHeight: 32,
    letterSpacing: -0.8,
    color: "#fff",
    marginBottom: 6,
  },
  tplBillbowlHeadline: {
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 18,
    lineHeight: 21,
    letterSpacing: -0.2,
    color: "#fff",
    marginBottom: 10,
    opacity: 0.95,
  },
  tplBillbowlSide: {
    position: "absolute",
    right: -34,
    top: "42%",
    transform: [{ rotate: "90deg" }],
    alignItems: "center",
  },

  // BILLBOWL EDITORIAL — replacement visual for the legacy billbowl_top_logo template.
  tplBillbowlEditorialTop: {
    position: "absolute",
    top: 7,
    left: 5,
    right: 5,
  },
  tplBillbowlEditorialMetaRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    marginBottom: 2,
  },
  tplBillbowlEditorialTagline: {
    color: "#F7F7F2",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 5.8,
    lineHeight: 7,
    letterSpacing: 1.35,
    maxWidth: "53%",
  },
  tplBillbowlEditorialIssueBox: {
    alignItems: "flex-end",
    marginLeft: 8,
    maxWidth: "42%",
  },
  tplBillbowlEditorialIssueTxt: {
    color: "#F7F7F2",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 5.8,
    letterSpacing: 0.85,
    lineHeight: 7.2,
    textAlign: "right",
  },
  tplBillbowlEditorialMasthead: {
    color: "#F7F7F2",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 54,
    lineHeight: 55,
    letterSpacing: 3.1,
    textAlign: "center",
    textTransform: "uppercase",
    includeFontPadding: false,
  },
  tplBillbowlLeftCoverLines: {
    position: "absolute",
    top: 112,
    left: 12,
    width: "39%",
  },
  tplBillbowlLeftHeadline: {
    color: "#E8A9BA",
    fontFamily: "Georgia",
    fontWeight: "700",
    fontSize: 25,
    lineHeight: 25.5,
    letterSpacing: -0.9,
  },
  tplBillbowlLeftDek: {
    marginTop: 5,
    color: "#F8F8F4",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 8.5,
    lineHeight: 12,
    letterSpacing: 1.2,
  },
  tplBillbowlPlus: {
    marginTop: 22,
    marginBottom: 8,
    color: "#E8A9BA",
    fontFamily: font.display,
    fontWeight: "300",
    fontSize: 26,
    lineHeight: 28,
  },
  tplBillbowlHot100: {
    color: "#F7F7F2",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 16,
    lineHeight: 18,
    letterSpacing: -0.2,
  },
  tplBillbowlSmallDek: {
    marginTop: 7,
    color: "#F8F8F4",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 7.5,
    lineHeight: 11,
    letterSpacing: 1.3,
  },
  tplBillbowlRightCoverLines: {
    position: "absolute",
    top: 126,
    right: 12,
    width: "34%",
    alignItems: "flex-end",
  },
  tplBillbowlRightHeadline: {
    color: "#F7F7F2",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 19,
    lineHeight: 21,
    letterSpacing: 0.4,
    textAlign: "right",
  },
  tplBillbowlPink: {
    color: "#E8A9BA",
  },
  tplBillbowlPinkRule: {
    width: 48,
    height: 1.5,
    backgroundColor: "#E8A9BA",
    marginTop: 12,
    marginBottom: 10,
  },
  tplBillbowlRightDek: {
    color: "#F8F8F4",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 7.5,
    lineHeight: 11.5,
    letterSpacing: 1.35,
    textAlign: "right",
  },
  tplBillbowlFuture: {
    marginTop: 42,
    color: "#F7F7F2",
    fontFamily: "Georgia",
    fontWeight: "700",
    fontSize: 16,
    lineHeight: 17.5,
    letterSpacing: -0.5,
    textAlign: "right",
  },
  tplBillbowlEditorialBottom: {
    position: "absolute",
    left: 12,
    right: 116,
    bottom: 18,
  },
  tplBillbowlCoverStoryBox: {
    alignSelf: "flex-start",
    borderWidth: 1,
    borderColor: "#E8A9BA",
    paddingHorizontal: 8,
    paddingVertical: 3,
    marginBottom: 7,
    backgroundColor: "rgba(0,0,0,0.18)",
  },
  tplBillbowlCoverStoryTxt: {
    color: "#E8A9BA",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 8,
    letterSpacing: 2.1,
  },
  tplBillbowlEditorialArtist: {
    color: "#F7F7F2",
    fontFamily: "Georgia",
    fontWeight: "700",
    fontSize: 50,
    lineHeight: 52,
    letterSpacing: -1.6,
    textTransform: "uppercase",
    includeFontPadding: false,
    ...platformTextShadow("rgba(0,0,0,0.42)", 5, { width: 0, height: 2 }),
  },
  tplBillbowlEditorialArtistMeta: {
    marginTop: 4,
    color: "#E8A9BA",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 8.5,
    lineHeight: 11,
    letterSpacing: 2.5,
  },
  tplBillbowlEditorialBottomDek: {
    marginTop: 8,
    color: "#F8F8F4",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 9.5,
    lineHeight: 13.5,
    letterSpacing: 1.5,
  },
  tplBillbowlBarcode: {
    backgroundColor: "#FFFFFF",
    paddingHorizontal: 6,
    paddingTop: 6,
    paddingBottom: 4,
    alignItems: "center",
    opacity: 0.96,
  },

  // LUXURY — elegant centered typography inside gold frame.
  tplLuxuryMasthead: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 52,
    lineHeight: 54,
    letterSpacing: -1.8,
    textTransform: "lowercase",
    color: "#fff",
  },
  tplLuxuryArtist: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 30,
    lineHeight: 32,
    letterSpacing: -0.6,
    color: "#fff",
    marginBottom: 6,
  },
  tplLuxuryHeadline: {
    fontFamily: font.display,
    fontWeight: "700",
    fontSize: 16,
    lineHeight: 19,
    letterSpacing: 0,
    color: "#fff",
    marginBottom: 8,
    opacity: 0.92,
  },
  tplLuxurySide: {
    position: "absolute",
    right: -30,
    top: "50%",
    transform: [{ rotate: "90deg" }],
    alignItems: "center",
  },

  // VERTICAL — reformed editorial rail, fewer elements and safer alignment.
  tplVerticalRail: {
    position: "absolute",
    left: 0,
    top: 0,
    bottom: 0,
    width: 54,
    backgroundColor: "rgba(0,0,0,0.34)",
    borderRightWidth: 1.5,
  },
  tplVerticalWordmarkWrap: {
    position: "absolute",
    left: -88,
    top: 244,
    width: 230,
    alignItems: "center",
    transform: [{ rotate: "-90deg" }],
  },
  tplVerticalWordmark: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 40,
    lineHeight: 42,
    letterSpacing: -0.6,
    textTransform: "lowercase",
    color: "#fff",
  },
  tplVerticalIssueTop: {
    position: "absolute",
    top: 18,
    right: 16,
    left: 76,
    alignItems: "flex-end",
  },
  tplVerticalBottom: {
    position: "absolute",
    left: 76, right: 18, bottom: 28,
    paddingRight: 58,
  },
  tplVerticalArtist: {
    fontFamily: "Georgia",
    fontWeight: "700",
    fontSize: 34,
    lineHeight: 35,
    letterSpacing: -0.9,
    color: "#fff",
    marginTop: 10,
  },
  tplVerticalHeadline: {
    fontFamily: font.body,
    fontWeight: "800",
    fontSize: 13.5,
    lineHeight: 17,
    letterSpacing: 0.6,
    color: "#fff",
    opacity: 0.92,
    marginTop: 8,
    textTransform: "uppercase",
  },

  // MINIMAL — huge whitespace, only masthead + artist + one headline.
  tplMinimalTop: {
    position: "absolute",
    top: 30, left: 24, right: 24,
    alignItems: "flex-start",
  },
  tplMinimalMasthead: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 46,
    lineHeight: 48,
    letterSpacing: -1.6,
    textTransform: "lowercase",
    color: "#fff",
  },
  tplMinimalBottom: {
    position: "absolute",
    left: 24, right: 24, bottom: 34,
  },
  tplMinimalArtist: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 30,
    lineHeight: 32,
    letterSpacing: -0.8,
    color: "#fff",
    marginBottom: 6,
  },
  tplMinimalHeadline: {
    fontFamily: font.display,
    fontWeight: "700",
    fontSize: 14,
    lineHeight: 17,
    letterSpacing: 0,
    color: "#fff",
    opacity: 0.9,
  },

  // SPLIT COVER — photo on top, dark editorial panel bottom.
  magCoverSplitPanel: {
    position: "absolute",
    left: 0, right: 0, bottom: 0,
    height: "38%",
    backgroundColor: "#0a0a0a",
  },
  tplSplitMastheadRow: {
    position: "absolute",
    left: 20, right: 20, top: 20,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-end",
  },
  tplSplitMasthead: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 40,
    lineHeight: 42,
    letterSpacing: -1.4,
    textTransform: "lowercase",
    color: "#fff",
  },
  tplSplitIssuePill: {
    paddingHorizontal: 6,
    paddingVertical: 3,
    backgroundColor: "#00000055",
    marginBottom: 8,
  },
  tplSplitBody: {
    position: "absolute",
    left: 20, right: 20, bottom: 26,
  },
  tplSplitArtist: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 26,
    lineHeight: 28,
    letterSpacing: -0.6,
    color: "#fff",
    marginTop: 6,
    marginBottom: 4,
  },
  tplSplitHeadline: {
    fontFamily: font.display,
    fontWeight: "700",
    fontSize: 14,
    lineHeight: 17,
    color: "#fff",
    marginBottom: 8,
    opacity: 0.9,
  },

  // POSTER EDITORIAL — very large centered wordmark + artist, minimal chrome.
  tplPosterTop: {
    position: "absolute",
    top: 34, left: 12, right: 12,
    alignItems: "center",
  },
  tplPosterMasthead: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 62,
    lineHeight: 64,
    letterSpacing: -2.6,
    textTransform: "lowercase",
    color: "#fff",
  },
  tplPosterCenter: {
    position: "absolute",
    left: 12, right: 12, bottom: 60,
    alignItems: "center",
  },
  tplPosterArtist: {
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 44,
    lineHeight: 44,
    letterSpacing: -1.2,
    textTransform: "uppercase",
    textAlign: "center",
    color: "#fff",
  },

  // Shared footer typography — smaller than V1.3 so it never invades barcode.
  tplFooterChartsTxt: {
    color: YELLOW,
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 8,
    letterSpacing: 1.4,
    marginBottom: 3,
  },
  tplFooterBottomLine: {
    color: "#fff",
    opacity: 0.75,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 8,
    letterSpacing: 1.6,
    marginRight: 100, // safety gutter for barcode (bottom-right)
  },

  barcodeWrap: {
    position: "absolute",
    right: 14, bottom: 12,
    alignItems: "flex-end",
    opacity: 0.92,
  },
  barcodeTxt: {
    marginTop: 3,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 6.5,
    letterSpacing: 1.4,
  },

  // V1.3 — Cover Story V3 invite banner
  inviteBanner: {
    marginHorizontal: 14,
    marginTop: 14,
    marginBottom: 4,
    backgroundColor: "#0F0C02",
    borderWidth: 1,
    borderColor: "#D6B35A66",
    padding: 16,
  },
  inviteKicker: {
    color: "#D6B35A", fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2.2,
  },
  inviteTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 18, letterSpacing: -0.3, marginTop: 6,
  },
  inviteBody: {
    color: "#a1a1aa", fontFamily: font.body, fontSize: 12,
    lineHeight: 17, marginTop: 6,
  },
  inviteBtnRow: {
    flexDirection: "row", gap: 10, marginTop: 14,
  },
  inviteBtnPrimary: {
    flex: 1, minHeight: 44, backgroundColor: "#D6B35A",
    alignItems: "center", justifyContent: "center",
    flexDirection: "row", gap: 6,
  },
  inviteBtnPrimaryTxt: {
    color: "#000", fontFamily: font.display, fontWeight: "900",
    fontSize: 11, letterSpacing: 1.4,
  },
  inviteBtnGhost: {
    flex: 1, minHeight: 44, borderWidth: 1, borderColor: "#3a3a3a",
    alignItems: "center", justifyContent: "center",
  },
  inviteBtnGhostTxt: {
    color: "#a1a1aa", fontFamily: font.display, fontWeight: "800",
    fontSize: 11, letterSpacing: 1.4,
  },

  // V1.3 — Cover prep modal
  prepBackdrop: {
    flex: 1, backgroundColor: "#000000CC",
    justifyContent: "flex-end",
  },
  prepSheet: {
    maxHeight: "92%",
    backgroundColor: "#0A0A0A",
    borderTopWidth: 2,
    borderTopColor: "#D6B35A",
  },
  prepHeader: {
    flexDirection: "row", alignItems: "center",
    paddingHorizontal: 16, paddingVertical: 14,
    borderBottomWidth: 1, borderBottomColor: "#1f1f1f",
  },
  prepHeaderTitle: {
    flex: 1, color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 15, letterSpacing: -0.2,
  },
  prepSectionLabel: {
    color: "#D6B35A", fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2, marginBottom: 6, marginTop: 20,
  },
  prepSectionHint: {
    color: "#8A8A93", fontFamily: font.body, fontSize: 10.5,
    lineHeight: 14, marginBottom: 10,
  },
  prepColorDot: {
    width: 12, height: 12, borderRadius: 6,
    borderWidth: 1, borderColor: "rgba(255,255,255,0.42)",
  },
  prepPhotoRow: {
    flexDirection: "row", gap: 10, alignItems: "center",
  },
  prepPhotoBtn: {
    flexDirection: "row", alignItems: "center", gap: 6,
    borderWidth: 1, borderColor: "#3a3a3a",
    paddingHorizontal: 12, minHeight: 44,
    justifyContent: "center",
  },
  prepPhotoBtnTxt: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 10.5, letterSpacing: 0.8,
  },
  prepTemplateRow: {
    flexDirection: "row", gap: 10,
  },
  prepTemplateCard: {
    flex: 1, borderWidth: 1, borderColor: "#2a2a2a",
    backgroundColor: "#101010", padding: 10, alignItems: "center",
    minHeight: 92, justifyContent: "center", gap: 6,
  },
  prepTemplateCardActive: {
    borderColor: "#D6B35A", backgroundColor: "#171204",
  },
  prepTemplateName: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 9, letterSpacing: 0.8, textAlign: "center",
  },
  prepThemeChip: {
    flexDirection: "row", alignItems: "center", gap: 6,
    borderWidth: 1, borderColor: "#2a2a2a",
    paddingHorizontal: 10, height: 34, marginRight: 8,
    backgroundColor: "#101010",
  },
  prepThemeChipActive: {
    borderColor: "#D6B35A", backgroundColor: "#171204",
  },
  prepThemeChipTxt: {
    color: "#d4d4d8", fontFamily: font.display, fontWeight: "700",
    fontSize: 9.5, letterSpacing: 0.6,
  },
  prepQuestion: {
    color: "#e4e4e7", fontFamily: font.body, fontSize: 12.5,
    marginBottom: 6, marginTop: 12,
  },
  prepInput: {
    borderWidth: 1, borderColor: "#2a2a2a", backgroundColor: "#101010",
    color: "#fff", fontFamily: font.body, fontSize: 13,
    paddingHorizontal: 12, paddingVertical: 10, minHeight: 44,
  },
  prepPublishBtn: {
    marginTop: 24, minHeight: 50, backgroundColor: "#D6B35A",
    alignItems: "center", justifyContent: "center",
    flexDirection: "row", gap: 8,
  },
  prepPublishTxt: {
    color: "#000", fontFamily: font.display, fontWeight: "900",
    fontSize: 12, letterSpacing: 1.6,
  },
  magCoverSide: {
    position: "absolute",
    right: 4,
    top: "38%",
    transform: [{ rotate: "90deg" }],
    alignItems: "center",
  },
  magCoverSideTxt: {
    color: "#fff",
    opacity: 0.6,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 9,
    letterSpacing: 2,
    marginBottom: 6,
  },
  magCoverBottom: {
    position: "absolute",
    bottom: 20, left: 20, right: 20,
  },
  magCoverKickerPill: {
    alignSelf: "flex-start",
    backgroundColor: YELLOW,
    paddingHorizontal: 8,
    paddingVertical: 3,
    marginBottom: 10,
  },
  magCoverKickerTxt: {
    color: "#000",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 10,
    letterSpacing: 1.6,
  },
  magCoverHeadline: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 34,
    lineHeight: 34,
    letterSpacing: -0.6,
    marginBottom: 14,
  },
  magCoverLinesWrap: {
    marginBottom: 14,
  },
  magCoverLineRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    marginBottom: 6,
  },
  magCoverLineDot: {
    width: 6, height: 6, borderRadius: 3,
    backgroundColor: YELLOW,
    marginTop: 6,
    marginRight: 8,
  },
  magCoverLineTxt: {
    flex: 1,
    color: "#f2f2f2",
    fontFamily: font.body,
    fontSize: 13,
    lineHeight: 17,
  },
  magCoverFooter: {
    borderTopWidth: 1,
    borderTopColor: "#ffffff33",
    paddingTop: 10,
  },
  magCoverChartsTxt: {
    color: YELLOW,
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 10,
    letterSpacing: 1.4,
    marginBottom: 4,
  },
  magCoverBottomLine: {
    color: "#fff",
    opacity: 0.8,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 10,
    letterSpacing: 2,
  },

  // Cover Story summary (dark panel below the magazine cover)
  coverSummary: {
    marginTop: 14,
    marginHorizontal: 14,
    padding: 16,
    backgroundColor: "#0A0A0A",
    borderWidth: 1,
    borderColor: "#2a2a2a",
  },
  coverSummaryKicker: {
    color: YELLOW,
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 10,
    letterSpacing: 1.6,
    marginBottom: 6,
  },
  coverSummaryTitle: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 20,
    lineHeight: 24,
    letterSpacing: -0.4,
    marginBottom: 6,
  },
  coverSummaryDek: {
    color: "#d8d8d8",
    fontFamily: font.body,
    fontSize: 13,
    lineHeight: 18,
    marginBottom: 14,
  },
  coverSummaryBtn: {
    alignSelf: "flex-start",
    backgroundColor: YELLOW,
    paddingHorizontal: 14,
    paddingVertical: 10,
    flexDirection: "row",
    alignItems: "center",
  },
  coverSummaryBtnTxt: {
    color: "#000",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 11,
    letterSpacing: 1.4,
  },

  // DEV-only bar (hidden in release builds)
  devBar: {
    marginHorizontal: 14,
    marginBottom: 16,
    alignItems: "flex-start",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  devBtn: {
    backgroundColor: YELLOW,
    borderWidth: 1,
    borderColor: "#000",
    paddingHorizontal: 10,
    paddingVertical: 6,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  devBtnTxt: {
    color: "#000",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 10,
    letterSpacing: 1.2,
  },

  // Home hero — editorial cover card
  hero: {
    marginHorizontal: 14,
    marginTop: 14,
    marginBottom: 22,
    overflow: "hidden",
    backgroundColor: "#0A0A0A",
    borderWidth: 1,
    borderColor: "#2a2a2a",
    position: "relative",
  },
  // Yellow L corners (top-left + bottom-right only)
  heroCornerL: {
    position: "absolute",
    width: 26, height: 26,
    borderColor: "rgba(255,200,0,0.45)",
    zIndex: 3,
    pointerEvents: "none",
  },
  heroCornerLTL: { top: 10, left: 10, borderTopWidth: 2, borderLeftWidth: 2 },
  heroCornerLBR: { bottom: 10, right: 10, borderBottomWidth: 2, borderRightWidth: 2 },

  // Top image block
  heroTop: {
    position: "relative",
    overflow: "hidden",
    minHeight: 260,
    justifyContent: "flex-end",
    backgroundColor: "#141018",
  },
  heroTopWeek: {
    position: "absolute",
    top: 16, right: 16,
    backgroundColor: "#00000099",
    paddingHorizontal: 8,
    paddingVertical: 4,
    zIndex: 4,
  },
  heroTopWeekTxt: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2.5,
  },
  heroTopBody: {
    padding: 20,
    paddingBottom: 22,
  },
  heroTagPill: {
    alignSelf: "flex-start",
    backgroundColor: YELLOW,
    paddingHorizontal: 10,
    paddingVertical: 5,
    marginBottom: 12,
  },
  heroTagTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2.5,
  },
  heroTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 30, letterSpacing: -0.8, lineHeight: 32,
    fontStyle: "italic",
  },
  heroDek: {
    color: "#c8c8c8", fontFamily: font.body, fontSize: 13,
    marginTop: 8, lineHeight: 18, fontWeight: "300",
  },
  heroMetaRow: {
    flexDirection: "row", alignItems: "center", gap: 8, marginTop: 14,
  },
  heroMetaTxt: {
    color: YELLOW, fontFamily: font.display, fontWeight: "800",
    fontSize: 9, letterSpacing: 2,
  },
  heroMetaDot: {
    width: 3, height: 3, borderRadius: 999, backgroundColor: YELLOW, opacity: 0.7,
  },

  // Bottom side panel (dark)
  heroSide: {
    backgroundColor: "#000",
    borderTopWidth: 1,
    borderTopColor: "#1a1a1a",
    padding: 22,
    gap: 10,
  },
  heroSideKicker: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 3,
  },
  heroSideTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 18, lineHeight: 23, letterSpacing: -0.2,
  },
  heroSideDesc: {
    color: "#9c9c9c", fontFamily: font.body, fontSize: 12,
    lineHeight: 17, fontWeight: "400",
  },
  heroSideBtn: {
    marginTop: 6,
    backgroundColor: "#fff",
    paddingVertical: 14,
    paddingHorizontal: 16,
    alignItems: "center",
    justifyContent: "center",
  },
  heroSideBtnTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 11, letterSpacing: 2.5,
  },

  // Section head (editorial)
  sectionHeadWrap: {
    paddingHorizontal: 16, paddingTop: 22, paddingBottom: 10,
  },
  sectionHeadRule: {
    height: 3, width: 32, backgroundColor: YELLOW, marginBottom: 8,
  },
  sectionHeadKicker: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2.5,
  },
  sectionHeadLabel: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 22, marginTop: 3, letterSpacing: -0.4, fontStyle: "italic",
  },

  // Chart Snapshots premium module (white 4px border, floating label)
  snapshotsModule: {
    marginHorizontal: 14,
    marginTop: 8,
    marginBottom: 24,
    backgroundColor: "#000",
    borderWidth: 3,
    borderColor: "#fff",
    position: "relative",
    paddingTop: 22,
    paddingHorizontal: 14,
    paddingBottom: 14,
  },
  snapModuleLabelPill: {
    position: "absolute",
    top: -12,
    left: 18,
    backgroundColor: "#fff",
    paddingHorizontal: 12,
    paddingVertical: 5,
    zIndex: 5,
  },
  snapModuleLabelPillTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2.5,
  },
  snapBlock: {
    marginTop: 6,
    paddingBottom: 8,
    marginBottom: 8,
  },
  snapBlockHead: {
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "space-between",
    paddingVertical: 6,
  },
  snapBlockTitleSerif: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 22, letterSpacing: -0.3,
    fontStyle: "italic",
  },
  snapBlockMore: {
    color: "#71717a", fontFamily: font.display, fontWeight: "800",
    fontSize: 9, letterSpacing: 1.8,
  },
  snapBlockDivider: {
    height: 1,
    backgroundColor: "#27272a",
    marginBottom: 4,
  },
  // Snapshot row (Hot 100 / Billbowl 200)
  snapRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 8,
    paddingHorizontal: 2,
  },
  snapRowRank: {
    width: 28,
    textAlign: "center",
    fontFamily: font.display, fontWeight: "900",
    fontSize: 18, letterSpacing: -0.5,
  },
  snapRowThumb: {
    width: 42, height: 42, overflow: "hidden",
    borderRadius: 2, marginLeft: 6,
    backgroundColor: "#111",
  },
  snapRowTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 13, letterSpacing: -0.2,
  },
  snapRowArtist: {
    color: "#a1a1aa", fontFamily: font.body, fontSize: 11,
    marginTop: 1,
  },
  snapRowMeta: {
    color: "#6b6b74", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 1, marginTop: 2,
  },

  // ─── ÚLTIMAS NOTÍCIAS section ─────────────────────────────
  newsSection: {
    marginTop: 6,
    marginBottom: 20,
    paddingHorizontal: 14,
  },
  newsSectionHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-end",
    borderBottomWidth: 2,
    borderBottomColor: "#fff",
    paddingBottom: 6,
    marginBottom: 14,
  },
  newsSectionTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 12, letterSpacing: 2.8,
  },
  newsSectionMore: {
    color: "#71717a", fontFamily: font.display, fontWeight: "800",
    fontSize: 10, letterSpacing: 1.8,
  },
  newsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  newsCard: {
    width: "48.5%",
    backgroundColor: "#0A0A0A",
    borderWidth: 1,
    borderColor: "#1f1f1f",
    overflow: "hidden",
  },
  newsThumbWrap: {
    width: "100%",
    aspectRatio: 16 / 9,
    position: "relative",
    backgroundColor: "#111",
    overflow: "hidden",
  },
  newsThumbTag: {
    position: "absolute",
    left: 8, top: 8,
    backgroundColor: YELLOW,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  newsThumbTagTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 8, letterSpacing: 1.5,
  },
  newsBody: {
    padding: 10,
    gap: 6,
  },
  newsTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 13, letterSpacing: -0.2, lineHeight: 17,
  },
  newsDek: {
    color: "#a1a1aa", fontFamily: font.body, fontSize: 11,
    lineHeight: 14, fontStyle: "italic",
  },
  newsMeta: {
    color: "#5a5a63", fontFamily: font.display, fontWeight: "700",
    fontSize: 8, letterSpacing: 1.4, marginTop: 2,
  },

  // ─── Artist100 / Rising Watch widgets ─────────────────────
  widgetsRow: {
    marginHorizontal: 14,
    marginBottom: 14,
    gap: 14,
  },
  widgetCard: {
    backgroundColor: "#0A0A0A",
    borderWidth: 1,
    borderColor: "#1f1f1f",
    padding: 14,
  },
  widgetHeadRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingBottom: 8,
  },
  widgetHeadTitle: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 11, letterSpacing: 2.2,
  },
  widgetHeadMore: {
    color: "#71717a", fontFamily: font.display, fontWeight: "800",
    fontSize: 9, letterSpacing: 1.5,
  },
  widgetDivider: {
    height: 1,
    backgroundColor: "#27272a",
    marginBottom: 4,
  },
  widgetRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 8,
  },
  widgetRank: {
    width: 22,
    fontFamily: font.display, fontWeight: "900",
    fontSize: 18, letterSpacing: -0.5,
    textAlign: "center",
  },
  widgetName: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 13, letterSpacing: -0.2,
  },
  widgetBlurb: {
    color: "#a1a1aa", fontFamily: font.body, fontSize: 10,
    lineHeight: 13, marginTop: 2, fontStyle: "italic",
  },
  widgetMeta: {
    color: "#6b6b74", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 1, marginTop: 2,
  },
  widgetMetric: {
    marginLeft: 8,
    alignItems: "flex-end",
    minWidth: 62,
  },
  widgetMetricVal: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 18, letterSpacing: -0.5,
  },
  widgetMetricLbl: {
    color: "#6b6b74", fontFamily: font.display, fontWeight: "700",
    fontSize: 7, letterSpacing: 1.4, marginTop: 1,
  },
  risingBadge: {
    marginLeft: 8,
    backgroundColor: "#00E5FF22",
    borderWidth: 1,
    borderColor: "#00E5FF66",
    paddingHorizontal: 6,
    paddingVertical: 3,
  },
  risingBadgeTxt: {
    color: "#00E5FF", fontFamily: font.display, fontWeight: "900",
    fontSize: 8, letterSpacing: 1.2,
  },

  // Chart row
  chartRow: {
    flexDirection: "row", alignItems: "center",
    padding: 10, paddingLeft: 12,
    borderTopWidth: 1, borderTopColor: RULE_DARK,
  },
  rankCol: { width: 40, alignItems: "center", marginRight: 10, gap: 4 },
  rankNum: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 20, letterSpacing: -1,
  },
  moveBadge: {
    paddingHorizontal: 6, paddingVertical: 2, borderRadius: 2,
    minWidth: 34, alignItems: "center",
  },
  moveTxt: {
    color: "#fff", fontSize: 9, fontWeight: "800",
    fontFamily: font.display, letterSpacing: 0.5,
  },
  rowTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 14,
  },
  rowArtist: {
    color: "#aaa", fontFamily: font.body, fontSize: 12, marginTop: 2,
  },
  rowMeta: { color: "#666", fontFamily: font.body, fontSize: 10 },

  // Article card (archive)
  articleCard: {
    flexDirection: "row", padding: 12,
    marginHorizontal: 12, marginBottom: 10,
    backgroundColor: "#0F0F13", borderRadius: 4,
    borderWidth: 1, borderColor: RULE_DARK,
  },
  articleCategory: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2,
  },
  articleTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 15, marginTop: 6, letterSpacing: -0.3, lineHeight: 19,
  },
  articleSub: {
    color: "#bbb", fontFamily: font.body, fontSize: 12,
    marginTop: 5, lineHeight: 16, fontStyle: "italic",
  },
  articleMeta: {
    color: "#666", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 1.5, marginTop: 8,
  },

  // Magazine featured
  magHeader: {
    alignItems: "center",
    paddingVertical: 20,
    paddingHorizontal: 20,
    borderBottomWidth: 3,
    borderBottomColor: YELLOW,
    marginBottom: 14,
  },
  magHeaderRule: {
    width: 32, height: 2, backgroundColor: YELLOW, marginBottom: 8,
  },
  magHeaderKicker: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 3,
  },
  magHeaderLabel: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 22, marginTop: 4, letterSpacing: -0.4, fontStyle: "italic",
  },

  featured: {
    marginHorizontal: 12,
    marginBottom: 16,
    backgroundColor: "#0F0F13",
    borderRadius: 4,
    borderWidth: 1,
    borderColor: RULE_DARK,
    overflow: "hidden",
  },
  featuredOverlay: {
    position: "absolute", left: 16, right: 16, bottom: 14,
  },
  featuredCategoryPill: {
    alignSelf: "flex-start",
    backgroundColor: YELLOW,
    paddingHorizontal: 8,
    paddingVertical: 3,
    marginBottom: 8,
  },
  featuredCategoryTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2.5,
  },
  featuredTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 22, letterSpacing: -0.5, lineHeight: 26,
  },
  featuredBody: {
    padding: 16,
  },
  featuredDek: {
    color: "#ccc", fontFamily: font.body, fontSize: 13,
    lineHeight: 19, fontStyle: "italic",
  },
  featuredMetaRow: {
    flexDirection: "row", alignItems: "center", gap: 8, marginTop: 10,
  },
  featuredMeta: {
    color: "#888", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 1.5,
  },
  featuredMetaDot: {
    width: 3, height: 3, borderRadius: 999, backgroundColor: "#666",
  },

  secondaryGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    paddingHorizontal: 12,
    gap: 10,
    marginBottom: 8,
  },
  secondaryCard: {
    // 2 columns, gap:10 → each card ~48% of the row.
    width: "48%",
    flexGrow: 0,
    backgroundColor: "#0F0F13",
    borderRadius: 4,
    borderWidth: 1,
    borderColor: RULE_DARK,
    overflow: "hidden",
  },
  secondaryOverlay: {
    position: "absolute", left: 10, right: 10, bottom: 8,
  },
  secondaryCategory: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 8, letterSpacing: 2,
  },
  secondaryBody: {
    padding: 10,
  },
  secondaryTitle: {
    color: "#fff", fontFamily: font.display, fontWeight: "800",
    fontSize: 13, lineHeight: 16, letterSpacing: -0.2,
  },
  secondaryMeta: {
    color: "#666", fontFamily: font.display, fontWeight: "700",
    fontSize: 8, letterSpacing: 1.5, marginTop: 6,
  },

  // Charts (chips + header)
  chipRow: {
    paddingHorizontal: 12, paddingVertical: 10, gap: 8, alignItems: "center",
  },
  chip: {
    height: 36, paddingHorizontal: 14, borderRadius: 999,
    backgroundColor: "#111", borderWidth: 1, borderColor: "#222",
    alignItems: "center", justifyContent: "center", flexShrink: 0,
  },
  chipTxt: {
    color: "#aaa", fontFamily: font.display, fontWeight: "800",
    fontSize: 11, letterSpacing: 1.5,
  },
  chartHeader: {
    paddingHorizontal: 16, marginBottom: 10, alignItems: "flex-start",
  },
  chartHeaderRule: {
    height: 3, width: 32, marginBottom: 8,
  },
  chartHeaderKicker: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2.5,
  },
  chartTitle: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 24, letterSpacing: -0.5, marginTop: 4, fontStyle: "italic",
  },
  chartTagline: {
    color: "#888", fontFamily: font.body, fontSize: 12, marginTop: 3,
  },
  chartWeekRow: {
    flexDirection: "row", alignItems: "center", gap: 8, marginTop: 8,
  },
  chartWeekBar: {
    height: 1, width: 14, backgroundColor: YELLOW,
  },
  chartWeek: {
    color: YELLOW, fontFamily: font.display, fontSize: 9,
    letterSpacing: 2.5, fontWeight: "800",
  },

  empty: {
    color: "#666", textAlign: "center", padding: 20,
    fontFamily: font.body, fontSize: 13,
  },
  errorTxt: {
    color: "#fff", fontFamily: font.display, fontWeight: "700",
    fontSize: 14, marginTop: 12, textAlign: "center",
  },
  errorSub: {
    color: "#888", fontFamily: font.body, fontSize: 11,
    marginTop: 4, textAlign: "center", paddingHorizontal: 20,
  },
  retryBtn: {
    marginTop: 16, backgroundColor: YELLOW, borderRadius: 999,
    paddingHorizontal: 16, paddingVertical: 10,
    flexDirection: "row", gap: 6, alignItems: "center",
  },
  retryTxt: {
    color: "#000", fontFamily: font.display, fontWeight: "800",
    fontSize: 12, letterSpacing: 0.5,
  },
  risingTag: {
    paddingHorizontal: 6, paddingVertical: 2, borderRadius: 2,
    backgroundColor: "#00E5FF22", borderWidth: 1, borderColor: "#00E5FF",
  },
  risingTagTxt: {
    color: "#00E5FF", fontFamily: font.display, fontWeight: "800",
    fontSize: 9, letterSpacing: 0.5,
  },
});

const ds = StyleSheet.create({
  backdrop: {
    flex: 1, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: "#0F0F13",
    borderTopLeftRadius: 24, borderTopRightRadius: 24,
    maxHeight: "92%", paddingBottom: 12,
    borderTopWidth: 1, borderColor: YELLOW + "33",
  },
  grabber: {
    width: 44, height: 4, borderRadius: 999, backgroundColor: "#333", marginBottom: 8,
  },
  head: {
    flexDirection: "row", paddingHorizontal: 20, paddingBottom: 12, alignItems: "center",
    borderBottomWidth: 1, borderBottomColor: "#1a1a1a",
  },
  chartName: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 16, letterSpacing: -0.3,
  },
  week: {
    color: YELLOW, fontFamily: font.display,
    fontSize: 10, letterSpacing: 2, marginTop: 2, fontWeight: "700",
  },
  closeBtn: {
    width: 36, height: 36, borderRadius: 999,
    backgroundColor: "#1a1a1a",
    alignItems: "center", justifyContent: "center",
  },
  heroWrap: {
    alignItems: "center", padding: 24, gap: 12,
  },
  rankBig: {
    paddingHorizontal: 14, paddingVertical: 8, borderRadius: 12,
    flexDirection: "row", alignItems: "center", gap: 8,
  },
  rankBigTxt: {
    fontFamily: font.display, fontWeight: "900",
    fontSize: 26, letterSpacing: -0.5,
  },
  title: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 22, textAlign: "center", letterSpacing: -0.5, marginTop: 8,
    paddingHorizontal: 20,
  },
  artist: {
    color: "#aaa", fontFamily: font.body, fontSize: 13, marginTop: 2,
  },
  badgeRow: {
    flexDirection: "row", flexWrap: "wrap", gap: 8,
    paddingHorizontal: 20, marginBottom: 12,
    justifyContent: "center",
  },
  statsGrid: {
    flexDirection: "row", flexWrap: "wrap", paddingHorizontal: 16,
  },
  stat: {
    width: "33.33%", padding: 8, alignItems: "center",
  },
  statLbl: {
    color: "#666", fontFamily: font.display,
    fontSize: 9, letterSpacing: 1.5, fontWeight: "700",
  },
  statVal: {
    color: "#fff", fontFamily: font.display,
    fontWeight: "900", fontSize: 15, marginTop: 4,
  },
  explainCard: {
    marginHorizontal: 20, marginTop: 14, padding: 14, borderRadius: 14,
    backgroundColor: "#15151B", borderWidth: 1, borderColor: "#262631", gap: 8,
  },
  explainKicker: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 1.8, marginBottom: 2,
  },
  explainRow: {
    flexDirection: "row", alignItems: "flex-start", gap: 8,
  },
  explainText: {
    flex: 1, color: "#D3D3DA", fontFamily: font.body, fontSize: 12,
    lineHeight: 17,
  },
  actions: {
    padding: 20, gap: 10,
  },
  actionBtn: {
    paddingVertical: 14, borderRadius: 12,
    flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6,
  },
  actionBtnTxt: {
    color: "#000", fontFamily: font.display, fontWeight: "800",
    fontSize: 13, letterSpacing: 0.3,
  },
  risingBlurb: {
    color: "#cfd8e0", fontFamily: font.body, fontSize: 13,
    lineHeight: 19, textAlign: "center", marginTop: 6, paddingHorizontal: 24,
  },
});

// Article Detail — Dark Editorial (Gemini-inspired)
const ad = StyleSheet.create({
  backRow: {
    paddingHorizontal: 16, paddingTop: 12, paddingBottom: 4,
    backgroundColor: BLACK,
  },
  backLink: {
    flexDirection: "row", alignItems: "center", gap: 6,
    alignSelf: "flex-start",
  },
  backLinkTxt: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 2,
  },

  // Editorial feature card
  featureCard: {
    marginHorizontal: 14,
    marginTop: 8,
    marginBottom: 6,
    backgroundColor: "#0C0C10",
    borderWidth: 1,
    borderColor: "#2a2a2a",
    padding: 10,
    position: "relative",
  },
  featureCardCover: {
    borderColor: YELLOW + "88",
  },
  corner: {
    position: "absolute",
    width: 12, height: 12,
    borderColor: YELLOW,
  },
  cornerTL: { top: -1, left: -1, borderTopWidth: 2, borderLeftWidth: 2 },
  cornerTR: { top: -1, right: -1, borderTopWidth: 2, borderRightWidth: 2 },
  cornerBL: { bottom: -1, left: -1, borderBottomWidth: 2, borderLeftWidth: 2 },
  cornerBR: { bottom: -1, right: -1, borderBottomWidth: 2, borderRightWidth: 2 },

  featureImageWrap: {
    position: "relative", overflow: "hidden",
  },
  featureImageOverlay: {
    position: "absolute", left: 14, right: 14, bottom: 14,
  },
  categoryPill: {
    alignSelf: "flex-start",
    borderWidth: 1,
    borderColor: YELLOW,
    backgroundColor: "#00000088",
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  categoryPillTxt: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 9, letterSpacing: 2.5,
  },
  coverBadge: {
    backgroundColor: YELLOW, paddingHorizontal: 10, paddingVertical: 5,
    alignSelf: "flex-start",
  },
  coverBadgeTxt: {
    color: BLACK, fontFamily: font.display, fontWeight: "900",
    fontSize: 11, letterSpacing: 3, fontStyle: "italic",
  },

  featureBody: {
    paddingHorizontal: 6, paddingTop: 16, paddingBottom: 10,
  },
  title: {
    color: "#fff", fontFamily: font.display, fontWeight: "900",
    fontSize: 30, letterSpacing: -0.9, lineHeight: 34,
    fontStyle: "italic",
  },
  sub: {
    color: "#c4c4c4", fontFamily: font.body, fontSize: 15,
    lineHeight: 22, marginTop: 10,
    fontStyle: "italic", fontWeight: "500",
  },
  bylineRow: {
    flexDirection: "row", alignItems: "center", justifyContent: "center",
    marginTop: 18, marginBottom: 4,
  },
  bylineRule: {
    flex: 1, height: 1, backgroundColor: "#2a2a2a",
  },
  byline: {
    color: "#eaeaea", fontFamily: font.display, fontWeight: "800",
    fontSize: 10, letterSpacing: 2.2,
  },
  bylineMetaRow: {
    flexDirection: "row", alignItems: "center", gap: 8, marginTop: 5,
  },
  bylineMeta: {
    color: "#888", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 2,
  },
  bylineMetaDot: {
    width: 3, height: 3, borderRadius: 999, backgroundColor: "#666",
  },

  // Body
  body: {
    paddingHorizontal: 24, paddingTop: 24, paddingBottom: 12,
    backgroundColor: BLACK,
  },
  dropCap: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 62, lineHeight: 58, letterSpacing: -2.5,
    marginRight: 10, marginTop: -2, fontStyle: "italic",
  },
  para: {
    color: "#d5d5d5", fontFamily: font.body, fontSize: 15.5,
    lineHeight: 25, marginTop: 14,
  },

  // Pull quote
  pullQuote: {
    marginVertical: 28,
    paddingVertical: 16,
  },
  pullQuoteRule: {
    height: 2, backgroundColor: YELLOW, marginBottom: 16,
  },
  pullQuoteRuleBottom: {
    height: 1, backgroundColor: "#333", marginTop: 16,
  },
  pullQuoteTxt: {
    color: "#fff", fontFamily: font.display, fontStyle: "italic",
    fontSize: 22, lineHeight: 30, fontWeight: "700",
    letterSpacing: -0.4, textAlign: "center",
  },
  pullQuoteAttr: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 3, marginTop: 12,
    textAlign: "center",
  },

  // By The Numbers
  statsBox: {
    marginTop: 24,
    marginHorizontal: -8,
    padding: 18,
    backgroundColor: "#0C0C10",
    borderWidth: 1,
    borderColor: "#2a2a2a",
  },
  statsHead: {
    flexDirection: "row", alignItems: "center",
    gap: 10, justifyContent: "center",
    marginBottom: 16,
  },
  statsHeadRule: {
    flex: 1, height: 1, backgroundColor: YELLOW,
  },
  statsHeadTxt: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 10, letterSpacing: 3,
  },
  statsGrid: {
    flexDirection: "row", flexWrap: "wrap", marginHorizontal: -6,
  },
  statCell: {
    width: "50%", padding: 6, marginBottom: 8, alignItems: "flex-start",
  },
  statCellVal: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 22, letterSpacing: -0.5, fontStyle: "italic",
  },
  statCellLbl: {
    color: "#a5a5a5", fontFamily: font.display, fontWeight: "700",
    fontSize: 9, letterSpacing: 2, marginTop: 4,
  },

  // Editorial sidebars
  calloutBox: {
    marginTop: 22,
    padding: 16,
    backgroundColor: "#0C0C10",
    borderWidth: 1,
    borderColor: "#1e1e1e",
    flexDirection: "row",
    gap: 14,
  },
  calloutBar: {
    width: 3, backgroundColor: YELLOW, alignSelf: "stretch",
  },
  calloutHead: {
    color: YELLOW, fontFamily: font.display, fontWeight: "900",
    fontSize: 11, letterSpacing: 2.5,
    marginBottom: 8,
  },
  calloutBody: {
    color: "#d5d5d5", fontFamily: font.body, fontSize: 14,
    lineHeight: 22,
  },

  // Footer
  footer: {
    marginTop: 30, paddingTop: 20,
    borderTopWidth: 1, borderTopColor: "#1a1a1a",
    alignItems: "flex-start",
  },
  footerRule: {
    height: 2, backgroundColor: YELLOW, width: 40, marginBottom: 12,
  },
  meta: {
    color: "#888", fontFamily: font.display, fontWeight: "800",
    fontSize: 10, letterSpacing: 2,
  },
  streamifyBtn: {
    marginTop: 16, backgroundColor: "#1DB954",
    paddingVertical: 12, paddingHorizontal: 18, borderRadius: 999,
    flexDirection: "row", alignItems: "center", gap: 6,
    alignSelf: "flex-start",
  },
  streamifyTxt: {
    color: "#000", fontFamily: font.display, fontWeight: "800",
    fontSize: 12, letterSpacing: 1,
  },
  colophon: {
    marginTop: 28,
    color: "#5a5a5a",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 9,
    letterSpacing: 3,
    lineHeight: 14,
    textTransform: "uppercase",
  },
});
