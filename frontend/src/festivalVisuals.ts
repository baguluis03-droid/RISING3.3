export type FestivalEffect = "dust" | "magic" | "lasers" | "leaves" | "shimmer" | "confetti" | "smoke" | "sonic" | "tropical";

export type FestivalVisualTheme = {
  id: string;
  label: string;
  primary: string;
  secondary: string;
  accent: string;
  background: [string, string, string];
  surface: string;
  surfaceSoft: string;
  border: string;
  buttonText: string;
  effect: FestivalEffect;
  prestige: string;
};

export const FESTIVAL_HERO_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-card-thumbnail.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-card-thumbnail.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-card-thumbnail.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-card-thumbnail.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-card-thumbnail.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-card-thumbnail.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-card-thumbnail.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-card-thumbnail.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-card-thumbnail.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-card-thumbnail.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-card-thumbnail.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-card-thumbnail.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-card-thumbnail.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-card-thumbnail.jpg"),
};

export const FESTIVAL_FEATURED_HERO_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-featured-hero.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-featured-hero.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-featured-hero.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-featured-hero.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-featured-hero.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-featured-hero.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-featured-hero.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-featured-hero.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-featured-hero.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-featured-hero.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-featured-hero.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-featured-hero.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-featured-hero.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-featured-hero.jpg"),
};

export const FESTIVAL_CARD_THUMBNAIL_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-card-thumbnail.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-card-thumbnail.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-card-thumbnail.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-card-thumbnail.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-card-thumbnail.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-card-thumbnail.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-card-thumbnail.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-card-thumbnail.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-card-thumbnail.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-card-thumbnail.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-card-thumbnail.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-card-thumbnail.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-card-thumbnail.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-card-thumbnail.jpg"),
};

export const FESTIVAL_DETAIL_HERO_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-detail-hero.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-detail-hero.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-detail-hero.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-detail-hero.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-detail-hero.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-detail-hero.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-detail-hero.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-detail-hero.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-detail-hero.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-detail-hero.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-detail-hero.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-detail-hero.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-detail-hero.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-detail-hero.jpg"),
};

export const FESTIVAL_HIGHLIGHT_ASSETS: Record<string, any[]> = {
  coachella: [
    require("@/assets/festivals/coachella/coachella-highlight-atmosphere.jpg"),
    require("@/assets/festivals/coachella/coachella-highlight-production.jpg"),
    require("@/assets/festivals/coachella/coachella-highlight-global-audience.jpg"),
    require("@/assets/festivals/coachella/coachella-highlight-full-experience.jpg"),
  ],
  tomorrowland: [
    require("@/assets/festivals/tomorrowland/tomorrowland-highlight-atmosphere.jpg"),
    require("@/assets/festivals/tomorrowland/tomorrowland-highlight-production.jpg"),
    require("@/assets/festivals/tomorrowland/tomorrowland-highlight-global-audience.jpg"),
    require("@/assets/festivals/tomorrowland/tomorrowland-highlight-full-experience.jpg"),
  ],
  "rock-in-rio": [
    require("@/assets/festivals/rock-in-rio/rock-in-rio-highlight-atmosphere.jpg"),
    require("@/assets/festivals/rock-in-rio/rock-in-rio-highlight-production.jpg"),
    require("@/assets/festivals/rock-in-rio/rock-in-rio-highlight-global-audience.jpg"),
    require("@/assets/festivals/rock-in-rio/rock-in-rio-highlight-full-experience.jpg"),
  ],
  glastonbury: [
    require("@/assets/festivals/glastonbury/glastonbury-highlight-atmosphere.jpg"),
    require("@/assets/festivals/glastonbury/glastonbury-highlight-production.jpg"),
    require("@/assets/festivals/glastonbury/glastonbury-highlight-global-audience.jpg"),
    require("@/assets/festivals/glastonbury/glastonbury-highlight-full-experience.jpg"),
  ],
  "primavera-sound": [
    require("@/assets/festivals/primavera-sound/primavera-sound-highlight-atmosphere.jpg"),
    require("@/assets/festivals/primavera-sound/primavera-sound-highlight-production.jpg"),
    require("@/assets/festivals/primavera-sound/primavera-sound-highlight-global-audience.jpg"),
    require("@/assets/festivals/primavera-sound/primavera-sound-highlight-full-experience.jpg"),
  ],
  lollapalooza: [
    require("@/assets/festivals/lollapalooza/lollapalooza-highlight-atmosphere.jpg"),
    require("@/assets/festivals/lollapalooza/lollapalooza-highlight-production.jpg"),
    require("@/assets/festivals/lollapalooza/lollapalooza-highlight-global-audience.jpg"),
    require("@/assets/festivals/lollapalooza/lollapalooza-highlight-full-experience.jpg"),
  ],
  "lollapalooza-brasil": [
    require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-highlight-atmosphere.jpg"),
    require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-highlight-production.jpg"),
    require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-highlight-global-audience.jpg"),
    require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-highlight-full-experience.jpg"),
  ],
  "rolling-loud": [
    require("@/assets/festivals/rolling-loud/rolling-loud-highlight-atmosphere.jpg"),
    require("@/assets/festivals/rolling-loud/rolling-loud-highlight-production.jpg"),
    require("@/assets/festivals/rolling-loud/rolling-loud-highlight-global-audience.jpg"),
    require("@/assets/festivals/rolling-loud/rolling-loud-highlight-full-experience.jpg"),
  ],
  "summer-sonic": [
    require("@/assets/festivals/summer-sonic/summer-sonic-highlight-atmosphere.jpg"),
    require("@/assets/festivals/summer-sonic/summer-sonic-highlight-production.jpg"),
    require("@/assets/festivals/summer-sonic/summer-sonic-highlight-global-audience.jpg"),
    require("@/assets/festivals/summer-sonic/summer-sonic-highlight-full-experience.jpg"),
  ],
  "future-sound-weekender": [
    require("@/assets/festivals/future-sound-weekender/future-sound-weekender-highlight-atmosphere.jpg"),
    require("@/assets/festivals/future-sound-weekender/future-sound-weekender-highlight-production.jpg"),
    require("@/assets/festivals/future-sound-weekender/future-sound-weekender-highlight-global-audience.jpg"),
    require("@/assets/festivals/future-sound-weekender/future-sound-weekender-highlight-full-experience.jpg"),
  ],
  "pulse-district": [
    require("@/assets/festivals/pulse-district/pulse-district-highlight-atmosphere.jpg"),
    require("@/assets/festivals/pulse-district/pulse-district-highlight-production.jpg"),
    require("@/assets/festivals/pulse-district/pulse-district-highlight-global-audience.jpg"),
    require("@/assets/festivals/pulse-district/pulse-district-highlight-full-experience.jpg"),
  ],
  "new-horizon-festival": [
    require("@/assets/festivals/new-horizon-festival/new-horizon-festival-highlight-atmosphere.jpg"),
    require("@/assets/festivals/new-horizon-festival/new-horizon-festival-highlight-production.jpg"),
    require("@/assets/festivals/new-horizon-festival/new-horizon-festival-highlight-global-audience.jpg"),
    require("@/assets/festivals/new-horizon-festival/new-horizon-festival-highlight-full-experience.jpg"),
  ],
  "skyline-live": [
    require("@/assets/festivals/skyline-live/skyline-live-highlight-atmosphere.jpg"),
    require("@/assets/festivals/skyline-live/skyline-live-highlight-production.jpg"),
    require("@/assets/festivals/skyline-live/skyline-live-highlight-global-audience.jpg"),
    require("@/assets/festivals/skyline-live/skyline-live-highlight-full-experience.jpg"),
  ],
  "monument-music-festival": [
    require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-highlight-atmosphere.jpg"),
    require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-highlight-production.jpg"),
    require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-highlight-global-audience.jpg"),
    require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-highlight-full-experience.jpg"),
  ],
};

export const FESTIVAL_HISTORY_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-history-cover.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-history-cover.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-history-cover.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-history-cover.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-history-cover.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-history-cover.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-history-cover.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-history-cover.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-history-cover.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-history-cover.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-history-cover.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-history-cover.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-history-cover.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-history-cover.jpg"),
};

export const FESTIVAL_REWARDS_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-rewards-side-art.jpg"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-rewards-side-art.jpg"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-rewards-side-art.jpg"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-rewards-side-art.jpg"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-rewards-side-art.jpg"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-rewards-side-art.jpg"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-rewards-side-art.jpg"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-rewards-side-art.jpg"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-rewards-side-art.jpg"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-rewards-side-art.jpg"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-rewards-side-art.jpg"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-rewards-side-art.jpg"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-rewards-side-art.jpg"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-rewards-side-art.jpg"),
};

export const FESTIVAL_DETAIL_LOGO_ASSETS: Record<string, any> = {
  coachella: require("@/assets/festivals/coachella/coachella-logo.png"),
  tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-logo.png"),
  "rock-in-rio": require("@/assets/festivals/rock-in-rio/rock-in-rio-logo.png"),
  glastonbury: require("@/assets/festivals/glastonbury/glastonbury-logo.png"),
  "primavera-sound": require("@/assets/festivals/primavera-sound/primavera-sound-logo.png"),
  lollapalooza: require("@/assets/festivals/lollapalooza/lollapalooza-logo.png"),
  "lollapalooza-brasil": require("@/assets/festivals/lollapalooza-brasil/lollapalooza-brasil-logo.png"),
  "rolling-loud": require("@/assets/festivals/rolling-loud/rolling-loud-logo.png"),
  "summer-sonic": require("@/assets/festivals/summer-sonic/summer-sonic-logo.png"),
  "future-sound-weekender": require("@/assets/festivals/future-sound-weekender/future-sound-weekender-logo.png"),
  "pulse-district": require("@/assets/festivals/pulse-district/pulse-district-logo.png"),
  "new-horizon-festival": require("@/assets/festivals/new-horizon-festival/new-horizon-festival-logo.png"),
  "skyline-live": require("@/assets/festivals/skyline-live/skyline-live-logo.png"),
  "monument-music-festival": require("@/assets/festivals/monumentum-music-festival/monumentum-music-festival-logo.png"),
};

const DEFAULT_THEME: FestivalVisualTheme = {
  id: "default",
  label: "Festival Global",
  primary: "#7B3CFF",
  secondary: "#FF3DA5",
  accent: "#F2D77B",
  background: ["#09070F", "#181024", "#09070F"],
  surface: "#17131F",
  surfaceSoft: "rgba(123,60,255,.14)",
  border: "rgba(255,255,255,.14)",
  buttonText: "#FFFFFF",
  effect: "shimmer",
  prestige: "ÍCONE GLOBAL",
};

export const FESTIVAL_THEMES: Record<string, FestivalVisualTheme> = {
  coachella: {
    id: "coachella", label: "Luxury Desert Sunset", primary: "#D9B957", secondary: "#C96B4A", accent: "#FFF0C7",
    background: ["#0D0909", "#2B1714", "#0B080B"], surface: "#211613", surfaceSoft: "rgba(217,185,87,.13)", border: "rgba(242,215,123,.32)", buttonText: "#17100A", effect: "dust", prestige: "FESTIVAL LENDÁRIO",
  },
  tomorrowland: {
    id: "tomorrowland", label: "Fantasy Kingdom", primary: "#C9A85A", secondary: "#5F4DE2", accent: "#F7E6A5",
    background: ["#06091B", "#17113D", "#080916"], surface: "#11142D", surfaceSoft: "rgba(95,77,226,.16)", border: "rgba(247,230,165,.30)", buttonText: "#111126", effect: "magic", prestige: "REINO GLOBAL",
  },
  "rock-in-rio": {
    id: "rock-in-rio", label: "Stadium Show", primary: "#FF1A4D", secondary: "#245BFF", accent: "#FFFFFF",
    background: ["#080712", "#17102D", "#070810"], surface: "#151221", surfaceSoft: "rgba(255,26,77,.13)", border: "rgba(255,255,255,.22)", buttonText: "#FFFFFF", effect: "lasers", prestige: "PALCO MUNDIAL",
  },
  glastonbury: {
    id: "glastonbury", label: "Freedom Fields", primary: "#A8C870", secondary: "#D7A64A", accent: "#FFF1B8",
    background: ["#08110C", "#172518", "#080D0A"], surface: "#142019", surfaceSoft: "rgba(168,200,112,.13)", border: "rgba(206,226,164,.24)", buttonText: "#17200F", effect: "leaves", prestige: "LENDA CULTURAL",
  },
  "primavera-sound": {
    id: "primavera-sound", label: "Mediterranean Editorial", primary: "#C270E8", secondary: "#E784A8", accent: "#A9E5FF",
    background: ["#0B0818", "#251438", "#090914"], surface: "#1C1427", surfaceSoft: "rgba(194,112,232,.14)", border: "rgba(225,185,244,.25)", buttonText: "#FFFFFF", effect: "shimmer", prestige: "ÍCONE EDITORIAL",
  },
  lollapalooza: {
    id: "lollapalooza", label: "Urban Color", primary: "#2CBCC7", secondary: "#E7528F", accent: "#F6C85F",
    background: ["#071014", "#10252A", "#090A12"], surface: "#112024", surfaceSoft: "rgba(44,188,199,.13)", border: "rgba(128,232,238,.24)", buttonText: "#061316", effect: "confetti", prestige: "FESTIVAL GLOBAL",
  },
  "lollapalooza-brasil": {
    id: "lollapalooza-brasil", label: "Brasil Urbano", primary: "#00C66B", secondary: "#F4C430", accent: "#FF6D8A",
    background: ["#07110C", "#10291B", "#090C0A"], surface: "#112019", surfaceSoft: "rgba(0,198,107,.13)", border: "rgba(120,240,175,.22)", buttonText: "#07150C", effect: "tropical", prestige: "DESTAQUE NACIONAL",
  },
  "rolling-loud": {
    id: "rolling-loud", label: "Street Luxury", primary: "#FF3A25", secondary: "#171717", accent: "#D9D9D9",
    background: ["#050505", "#180B0A", "#050505"], surface: "#151111", surfaceSoft: "rgba(255,58,37,.12)", border: "rgba(255,96,76,.26)", buttonText: "#FFFFFF", effect: "smoke", prestige: "RAP MAINSTAGE",
  },
  "summer-sonic": {
    id: "summer-sonic", label: "Asian Summer", primary: "#00D6F2", secondary: "#FFB52E", accent: "#F4FCFF",
    background: ["#04121B", "#08283A", "#071016"], surface: "#0C1E29", surfaceSoft: "rgba(0,214,242,.12)", border: "rgba(100,226,244,.24)", buttonText: "#041318", effect: "sonic", prestige: "ÍCONE ASIÁTICO",
  },
  "future-sound-weekender": {
    id: "future-sound-weekender", label: "Discovery Weekender", primary: "#FF6B35", secondary: "#FFD600", accent: "#FFF4D8",
    background: ["#120A08", "#2B160D", "#09070F"], surface: "#21140F", surfaceSoft: "rgba(255,107,53,.14)", border: "rgba(255,214,110,.28)", buttonText: "#1A0D08", effect: "confetti", prestige: "FESTIVAL DE DESCOBERTA",
  },
  "pulse-district": {
    id: "pulse-district", label: "Regional Pulse", primary: "#00C8FF", secondary: "#7A3CFF", accent: "#EAFBFF",
    background: ["#051018", "#101D36", "#080812"], surface: "#101B29", surfaceSoft: "rgba(0,200,255,.13)", border: "rgba(120,220,255,.25)", buttonText: "#041118", effect: "lasers", prestige: "CIRCUITO REGIONAL",
  },
  "new-horizon-festival": {
    id: "new-horizon-festival", label: "Rising Horizon", primary: "#00D18F", secondary: "#FFB02E", accent: "#F4FFF9",
    background: ["#06120D", "#10281D", "#0A0B0A"], surface: "#112119", surfaceSoft: "rgba(0,209,143,.13)", border: "rgba(117,239,193,.24)", buttonText: "#06150E", effect: "shimmer", prestige: "FESTIVAL EM ASCENSÃO",
  },
  "skyline-live": {
    id: "skyline-live", label: "National Skyline", primary: "#7B3CFF", secondary: "#00B8FF", accent: "#FFFFFF",
    background: ["#080713", "#17102D", "#070810"], surface: "#151221", surfaceSoft: "rgba(123,60,255,.14)", border: "rgba(171,153,255,.26)", buttonText: "#FFFFFF", effect: "sonic", prestige: "PALCO NACIONAL",
  },
  "monument-music-festival": {
    id: "monument-music-festival", label: "Monumentum Axis", primary: "#F0C96A", secondary: "#4A66FF", accent: "#FFF7DD",
    background: ["#050710", "#0B1023", "#050710"], surface: "#101528", surfaceSoft: "rgba(74,102,255,.15)", border: "rgba(240,201,106,.30)", buttonText: "#080B15", effect: "lasers", prestige: "ÁPICE GLOBAL",
  },

};

const FESTIVAL_VISUAL_ID_ALIASES: Record<string, string> = {
  "monumentum-music-festival": "monument-music-festival",
};

function canonicalFestivalVisualId(id: string): string {
  return FESTIVAL_VISUAL_ID_ALIASES[id] || id;
}

export function festivalBrandId(event: any): string {
  const explicit = event?.festival?.brand_id || event?.brand_id;
  if (explicit) return String(explicit);
  const raw = String(event?.festival?.display_name || event?.name || event?.festival_id || event?.id || "default")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const aliases: Record<string, string> = {
    "rock-in-rio-festival": "rock-in-rio",
    "primavera-sound-festival": "primavera-sound",
    "glastonbury-festival": "glastonbury",
    "lollapalooza-festival": "lollapalooza",
    "tomorrowland-festival": "tomorrowland",
    "coachella-music-and-arts-festival": "coachella",
    "monumentum-music-festival": "monument-music-festival",
  };
  const alias = aliases[raw];
  if (alias) return alias;
  return Object.keys(FESTIVAL_THEMES).find((id) => raw.includes(id)) || raw || "default";
}

export function festivalTheme(eventOrId: any): FestivalVisualTheme {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_THEMES[id] || DEFAULT_THEME;
}

export function festivalHeroAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_HERO_ASSETS[id];
}

export function festivalFeaturedHeroAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_FEATURED_HERO_ASSETS[id] || FESTIVAL_HERO_ASSETS[id];
}

export function festivalCardThumbnailAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_CARD_THUMBNAIL_ASSETS[id] || FESTIVAL_HERO_ASSETS[id];
}

export function festivalHighlightAssets(eventOrId: any): any[] {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_HIGHLIGHT_ASSETS[id] || [];
}

export function festivalHistoryAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_HISTORY_ASSETS[id] || FESTIVAL_HERO_ASSETS[id];
}

export function festivalRewardsAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_REWARDS_ASSETS[id];
}

export function festivalDetailHeroAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_DETAIL_HERO_ASSETS[id] || FESTIVAL_HERO_ASSETS[id];
}

export function festivalDetailLogoAsset(eventOrId: any) {
  const id = canonicalFestivalVisualId(typeof eventOrId === "string" ? eventOrId : festivalBrandId(eventOrId));
  return FESTIVAL_DETAIL_LOGO_ASSETS[id];
}
