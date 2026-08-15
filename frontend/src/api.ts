import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { Platform } from "react-native";
import {
  isJsonObject,
  type ApiErrorBody,
  type ApiMutationResult,
  type ArtistUpdatePayload,
  type BillbowlArticle,
  type BillbowlChart,
  type BillbowlCoverPendingPayload,
  type BillbowlHomeResponse,
  type CareerMessagesResponse,
  type CareerThreadResponse,
  type CreateReleasePayload,
  type CreateReleaseResponse,
  type CoverPreviewResponse,
  type EventsOverviewResponse,
  type FestivalCounterPayload,
  type FestivalDetailResponse,
  type GameStateResponse,
  type JsonObject,
  type MessagesMetaResponse,
  type MusicRelease,
  type ReleaseRuntimeConfig,
  type ReleaseCampaignResponse,
  type ReleaseDetailResponse,
  type ReleaseQuoteResponse,
  type StreamifyArtistPageResponse,
  type StreamifyHomeResponse,
  type StreamifyReleaseResponse,
  type AnalyticsResponse,
  type AppConfigResponse,
  type BillbowlArticlesResponse,
  type BillbowlCoverInviteResponse,
  type BootstrapStatusResponse,
  type CareerMessageActionResponse,
  type ClipsResponse,
  type FeatNpcBucketsResponse,
  type FeatQuoteResponse,
  type InitGameResponse,
  type NegotiationResponse,
  type NewsResponse,
  type NotificationsResponse,
  type PressActionResponse,
  type PressOverviewResponse,
  type PromoteInfoResponse,
  type PromotionResultResponse,
  type PromotionTiersResponse,
  type SavesResponse,
  type SkillTrainingResponse,
  type SkillsOptionsResponse,
  type SocialFeedResponse,
  type SpaceAttachablesResponse,
  type SpaceExploreResponse,
  type SpaceFeedResponse,
  type SpaceMutationResponse,
  type SpaceNotificationsResponse,
  type SpaceProfileResponse,
  type SpaceSearchResponse,
  type SpaceThreadResponse,
  type TitleSuggestionResponse,
  type WorkCancelResponse,
  type WorkOptionsResponse,
  type WorkStartResponse,
  type WorldChallengesResponse,
  type WorldNewReleasesResponse,
  type WorldNotificationsResponse,
  type WorldPlaylistDetailResponse,
  type WorldPlaylistLibraryResponse,
  type WorldPlaylistsResponse,
  type WorldPromotionsResponse,
  type WorldSearchResponse,
  type WorldStoriesResponse,
  type WorldTopArtistsResponse,
  type WorldTopSongsResponse,
  type WorldTrendingResponse,
  type WorldVideosResponse,
  type Song,
} from "./contracts";

const CONFIGURED_BASE = String(process.env.EXPO_PUBLIC_BACKEND_URL || "").replace(/\/+$/, "");
const BOOTSTRAP_REQUEST_TIMEOUT_MS = 5000;
const KEY = "rs_artist_id";

function hostFromRuntimeUri(value?: string | null): string {
  const raw = String(value || "").trim().replace(/^[a-z]+:\/\//i, "");
  const authority = raw.split("/")[0];
  if (!authority) return "";
  if (authority.startsWith("[")) {
    const end = authority.indexOf("]");
    return end >= 0 ? authority.slice(0, end + 1) : "";
  }
  return authority.split(":")[0];
}

function expoDevelopmentBase(): string {
  if (!__DEV__) return "";
  type LegacyExpoConstants = typeof Constants & {
    manifest2?: { extra?: { expoClient?: { hostUri?: string } } };
    manifest?: { hostUri?: string };
  };
  const constants = Constants as LegacyExpoConstants;
  const hostUri = Constants.expoConfig?.hostUri
    || constants.manifest2?.extra?.expoClient?.hostUri
    || constants.manifest?.hostUri;
  const host = hostFromRuntimeUri(hostUri);
  return host ? `http://${host}:8001` : "";
}

function webDevelopmentBase(): string {
  if (!__DEV__ || Platform.OS !== "web" || typeof globalThis === "undefined") return "";
  const runtime = globalThis as typeof globalThis & {
    location?: { hostname?: string; protocol?: string };
  };
  const location = runtime.location;
  const host = String(location?.hostname || "").trim();
  if (!host) return "";
  const protocol = location?.protocol === "https:" ? "https:" : "http:";
  return `${protocol}//${host}:8001`;
}

function initialApiBase(): string {
  if (!__DEV__) return CONFIGURED_BASE;
  const runtimeBase = Platform.OS === "web"
    ? webDevelopmentBase()
    : expoDevelopmentBase();
  return runtimeBase || CONFIGURED_BASE;
}

// Resolve the current Expo/Web host before any route component can issue its
// first GET. Bootstrap fallback remains available, but ordinary Streamify reads
// no longer race an obsolete LAN address during a Playwright/page reload.
let resolvedBase = initialApiBase();

function isPrivateDevelopmentBase(value: string): boolean {
  const host = hostFromRuntimeUri(value);
  return host === "localhost"
    || host === "127.0.0.1"
    || /^10\./.test(host)
    || /^192\.168\./.test(host)
    || /^172\.(1[6-9]|2\d|3[01])\./.test(host);
}

function bootstrapBaseCandidates(): string[] {
  const webBase = webDevelopmentBase();
  const expoBase = expoDevelopmentBase();
  const ordered = Platform.OS === "web"
    ? [webBase, resolvedBase, CONFIGURED_BASE, expoBase]
    : [
        ...(isPrivateDevelopmentBase(expoBase) ? [expoBase] : []),
        resolvedBase,
        CONFIGURED_BASE,
        expoBase,
      ];
  const unique: string[] = [];
  for (const value of ordered) {
    const normalized = String(value || "").replace(/\/+$/, "");
    if (normalized && !unique.includes(normalized)) unique.push(normalized);
  }
  // A relative request is valid on web and intentionally fails fast on
  // native, where the resulting diagnostic tells the player to start the
  // backend instead of returning a misleading null status.
  if (!unique.length) unique.push("");
  return unique;
}

// Sprint 2.4 performance foundation: navigating between apps used to read the
// same artist id from AsyncStorage on every screen mount. Keep a tiny process
// cache while preserving AsyncStorage as the durable source of truth.
let artistIdMemory: string | null | undefined;

export async function getArtistId(): Promise<string | null> {
  if (artistIdMemory !== undefined) return artistIdMemory;
  try {
    artistIdMemory = await AsyncStorage.getItem(KEY);
    return artistIdMemory;
  } catch {
    artistIdMemory = null;
    return null;
  }
}
export async function setArtistId(id: string) {
  artistIdMemory = id;
  await AsyncStorage.setItem(KEY, id);
}
export async function clearArtistId() {
  artistIdMemory = null;
  clearApiMemoryCache();
  await AsyncStorage.removeItem(KEY);
}


export function assetUrl(value?: string | null): string | undefined {
  if (!value) return undefined;
  const v = String(value);
  if (v.startsWith("data:") || v.startsWith("http://") || v.startsWith("https://")) return v;
  if (v.startsWith("/")) return `${resolvedBase}${v}`;
  return `${resolvedBase}/${v}`;
}

type ApiCacheEntry = {
  expiresAt: number;
  staleUntil: number;
  data: unknown;
};
type ApiCachePolicy = {
  ttlMs?: number;
  staleWhileRevalidateMs?: number;
  cache?: boolean;
  timeoutMs?: number;
  developmentHostFallback?: boolean;
};
type ApiPerfEvent = {
  path: string;
  method: string;
  source: "network" | "cache" | "stale" | "inflight";
  elapsedMs: number;
  at: number;
  status?: number;
};

const apiMemoryCache = new Map<string, ApiCacheEntry>();
const apiInflight = new Map<string, Promise<unknown>>();
const apiPerfEvents: ApiPerfEvent[] = [];
let apiCacheGeneration = 0;
const GET_CACHE_TTL_MS = 2500;
const API_CACHE_MAX_ENTRIES = 128;
const API_PERF_MAX_EVENTS = 300;

function recordApiPerf(event: ApiPerfEvent) {
  apiPerfEvents.push(event);
  if (apiPerfEvents.length > API_PERF_MAX_EVENTS) {
    apiPerfEvents.splice(0, apiPerfEvents.length - API_PERF_MAX_EVENTS);
  }
}

export function resetApiPerformanceMetrics() {
  apiPerfEvents.length = 0;
}

export function getApiPerformanceSnapshot() {
  const byPath: Record<string, { requests: number; network: number; cache: number; stale: number; inflight: number; totalMs: number; maxMs: number }> = {};
  for (const event of apiPerfEvents) {
    const key = `${event.method} ${event.path}`;
    const row = byPath[key] || { requests: 0, network: 0, cache: 0, stale: 0, inflight: 0, totalMs: 0, maxMs: 0 };
    row.requests += 1;
    row[event.source] += 1;
    row.totalMs += event.elapsedMs;
    row.maxMs = Math.max(row.maxMs, event.elapsedMs);
    byPath[key] = row;
  }
  return {
    events: apiPerfEvents.slice(),
    byPath: Object.fromEntries(Object.entries(byPath).map(([key, row]) => [key, {
      ...row,
      avgMs: row.requests ? Math.round((row.totalMs / row.requests) * 100) / 100 : 0,
    }])),
    cacheEntries: apiMemoryCache.size,
    inflight: apiInflight.size,
  };
}

export function clearApiMemoryCache() {
  apiCacheGeneration += 1;
  apiMemoryCache.clear();
  apiInflight.clear();
}

function pruneApiCache(now: number) {
  for (const [key, value] of apiMemoryCache) {
    if (value.staleUntil <= now) apiMemoryCache.delete(key);
  }
  while (apiMemoryCache.size > API_CACHE_MAX_ENTRIES) {
    const first = apiMemoryCache.keys().next().value;
    if (!first) break;
    apiMemoryCache.delete(first);
  }
}

async function fetchApi<T>(path: string, options: RequestInit, cacheKey: string, policy: ApiCachePolicy): Promise<T> {
  const method = String(options.method || "GET").toUpperCase();
  const requestGeneration = apiCacheGeneration;
  const candidates = method === "GET" && policy.developmentHostFallback
    ? bootstrapBaseCandidates()
    : [resolvedBase];
  let data: unknown = null;
  let elapsed = 0;
  let lastConnectionError: unknown = null;

  for (const base of candidates) {
    const started = Date.now();
    const controller = policy.timeoutMs ? new AbortController() : null;
    const timer = controller
      ? setTimeout(() => controller.abort(), Math.max(250, Number(policy.timeoutMs)))
      : null;
    try {
      const res = await fetch(`${base}/api${path}`, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
        ...(controller ? { signal: controller.signal } : {}),
      });
      const text = await res.text();
      try { data = text ? JSON.parse(text) : null; } catch { data = text; }
      elapsed = Date.now() - started;
      recordApiPerf({ path, method, source: "network", elapsedMs: elapsed, at: Date.now(), status: res.status });
      if (!res.ok) {
        const errorBody: ApiErrorBody | null = isJsonObject(data) ? data : null;
        const message = typeof errorBody?.detail === "string"
          ? errorBody.detail
          : typeof errorBody?.message === "string"
            ? errorBody.message
            : `HTTP ${res.status}`;
        throw new Error(message);
      }
      resolvedBase = base;
      lastConnectionError = null;
      break;
    } catch (error: unknown) {
      elapsed = Date.now() - started;
      const errorName = error instanceof Error ? error.name : "";
      const errorText = error instanceof Error ? error.message : String(error);
      const connectionFailure = errorName === "AbortError"
        || error instanceof TypeError
        || /network request failed|failed to fetch|load failed/i.test(errorText);
      if (!connectionFailure) throw error;
      lastConnectionError = error;
      recordApiPerf({ path, method, source: "network", elapsedMs: elapsed, at: Date.now() });
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  if (lastConnectionError) {
    const tested = candidates.filter(Boolean).join(" · ") || "URL relativa /api";
    throw new Error(
      `O app não conseguiu alcançar o backend. Confirme que a janela Rising Backend está aberta e que o celular está na mesma rede Wi-Fi. Endereço testado: ${tested}`,
    );
  }
  if (method === "GET" && policy.cache !== false && requestGeneration === apiCacheGeneration) {
    const ttl = Math.max(0, policy.ttlMs ?? GET_CACHE_TTL_MS);
    const staleWindow = Math.max(0, policy.staleWhileRevalidateMs ?? 0);
    apiMemoryCache.set(cacheKey, {
      expiresAt: Date.now() + ttl,
      staleUntil: Date.now() + ttl + staleWindow,
      data,
    });
    pruneApiCache(Date.now());
  }
  if (__DEV__ && elapsed >= 1500) {
    console.warn(`[api slow] ${method} ${path} ${elapsed}ms`);
  }
  return data as T;
}

async function req<T = unknown>(path: string, options: RequestInit = {}, policy: ApiCachePolicy = {}): Promise<T> {
  const method = String(options.method || "GET").toUpperCase();
  const cacheable = method === "GET" && policy.cache !== false;
  const cacheKey = `${method}:${path}`;
  const now = Date.now();

  if (method !== "GET") {
    // Only mutations invalidate shared read models. A non-cached GET is still
    // read-only and must never flush Streamify/Home caches or create a cold
    // waterfall during bootstrap and canonical preview requests.
    clearApiMemoryCache();
    return fetchApi<T>(path, options, cacheKey, { ...policy, cache: false });
  }

  if (!cacheable) {
    // Coalesce concurrent read-only requests without persisting their result.
    // This keeps bootstrap/status authoritative while preventing Strict Mode
    // and nested route guards from issuing duplicate network requests.
    const existing = apiInflight.get(cacheKey);
    if (existing) {
      const started = Date.now();
      const data = await existing;
      recordApiPerf({ path, method, source: "inflight", elapsedMs: Date.now() - started, at: Date.now() });
      return data as T;
    }
    const request = fetchApi<T>(path, options, cacheKey, { ...policy, cache: false })
      .finally(() => apiInflight.delete(cacheKey));
    apiInflight.set(cacheKey, request);
    return request;
  }

  const cached = apiMemoryCache.get(cacheKey);
  if (cached && cached.expiresAt > now) {
    recordApiPerf({ path, method, source: "cache", elapsedMs: 0, at: now });
    return cached.data as T;
  }

  const existing = apiInflight.get(cacheKey);

  // Stale-while-revalidate keeps already-rendered pages responsive during tab
  // switches. Every caller may reuse the stale value immediately while a
  // single shared refresh runs in the background. Mutations clear this cache,
  // so authoritative changes never use stale data.
  if (cached && cached.staleUntil > now) {
    if (!existing) {
      const refresh = fetchApi<T>(path, options, cacheKey, policy)
        .catch(() => cached.data)
        .finally(() => apiInflight.delete(cacheKey));
      apiInflight.set(cacheKey, refresh);
    }
    recordApiPerf({ path, method, source: "stale", elapsedMs: 0, at: now });
    return cached.data as T;
  }

  if (existing) {
    const started = Date.now();
    const data = await existing;
    recordApiPerf({ path, method, source: "inflight", elapsedMs: Date.now() - started, at: Date.now() });
    return data as T;
  }

  const request = fetchApi<T>(path, options, cacheKey, policy)
    .finally(() => apiInflight.delete(cacheKey));
  apiInflight.set(cacheKey, request);
  return request;
}

type ApiPerfBridge = {
  snapshot: typeof getApiPerformanceSnapshot;
  reset: typeof resetApiPerformanceMetrics;
  clearCache: typeof clearApiMemoryCache;
};

if (typeof globalThis !== "undefined") {
  const runtime = globalThis as typeof globalThis & { __RS_API_PERF__?: ApiPerfBridge };
  runtime.__RS_API_PERF__ = {
    snapshot: getApiPerformanceSnapshot,
    reset: resetApiPerformanceMetrics,
    clearCache: clearApiMemoryCache,
  };
}


export interface EconomyCatalogOption {
  name: string;
  cost: number;
  quality_mult?: number;
}

export interface EconomyCatalogResponse {
  version: string;
  economy_version: string;
  currency: { code: string; symbol: string };
  status?: string;
  principles: Record<string, boolean>;
  domain_pricing: {
    recording?: {
      studios?: Record<string, EconomyCatalogOption>;
      producers?: Record<string, EconomyCatalogOption>;
    };
    [domain: string]: unknown;
  };
  income_categories: string[];
  expense_categories: string[];
}

const mutationRequestId = (scope: string): string => {
  const randomPart = Math.random().toString(36).slice(2, 10);
  return `${scope}-${Date.now().toString(36)}-${randomPart}`;
};

export const api = {
  appConfig: () => req<AppConfigResponse>("/config", {}, { ttlMs: 60000, staleWhileRevalidateMs: 300000 }),
  exportHomeLayoutTuner: (report: Record<string, unknown>) => req<{ ok: boolean; filename: string; relative_path: string; latest_relative_path: string; sha256: string; bytes: number }>("/dev/layout/home/export", { method: "POST", body: JSON.stringify({ report }) }),
  economyCatalog: () => req<EconomyCatalogResponse>("/economy/catalog", {}, { ttlMs: 60000, staleWhileRevalidateMs: 300000 }),
  bootstrapStatus: () => req<BootstrapStatusResponse>("/bootstrap/status", {}, {
    ttlMs: 5000,
    timeoutMs: BOOTSTRAP_REQUEST_TIMEOUT_MS,
    developmentHostFallback: true,
  }),
  bootstrapStart: () => req<BootstrapStatusResponse>("/bootstrap/start", { method: "POST" }),
  bootstrapRetry: () => req<BootstrapStatusResponse>("/bootstrap/retry", { method: "POST" }),
  initGame: (stage_name: string, genre: string, opts?: { home_market?: string; age?: number; gender?: string; slot?: number }) =>
    req<InitGameResponse>("/game/init", { method: "POST", body: JSON.stringify({ stage_name, genre, ...(opts || {}) }) }),
  listSaves: () => req<SavesResponse>(`/saves`),
  worldSearch: (artist_id: string, q: string, limit = 25) =>
    req<WorldSearchResponse>(`/world/search/${artist_id}?q=${encodeURIComponent(q)}&limit=${limit}`),
  getState: (id: string) => req<GameStateResponse>(`/game/state/${id}`, {}, { ttlMs: 15000, staleWhileRevalidateMs: 45000 }),
  resetGame: (id: string) => req<ApiMutationResult>(`/game/reset/${id}`, { method: "POST" }),
  compose: (artist_id: string, title: string, genre: string, concept = "") =>
    req("/songs/compose", { method: "POST", body: JSON.stringify({ artist_id, title, genre, concept }) }),
  suggestTitle: (genre: string) => req<TitleSuggestionResponse>(`/songs/title-suggest?genre=${encodeURIComponent(genre)}`),
  record: (artist_id: string, song_id: string, studio: string, producer: string) =>
    req("/songs/record", {
      method: "POST",
      body: JSON.stringify({ artist_id, song_id, studio, producer, request_id: mutationRequestId("record") }),
    }),
  listSongs: (id: string) => req<Song[]>(`/songs/${id}`),
  releaseConfig: () => req<ReleaseRuntimeConfig>("/releases/config", {}, { ttlMs: 60000, staleWhileRevalidateMs: 300000 }),
  releaseQuote: (artist_id: string, marketing_regions: string[], campaign_level: string) => {
    const params = new URLSearchParams({
      marketing_regions: marketing_regions.join(","),
      campaign_level,
    });
    return req<ReleaseQuoteResponse>(`/releases/quote/${artist_id}?${params.toString()}`, {}, { cache: false });
  },
  createRelease: (payload: CreateReleasePayload) => req<CreateReleaseResponse>("/releases/create", {
    method: "POST",
    body: JSON.stringify({ ...payload, request_id: payload.request_id || mutationRequestId("release") }),
  }),
  listReleases: (id: string) => req<MusicRelease[]>(`/releases/${id}`),
  getRelease: (id: string) => req<ReleaseDetailResponse>(`/release/${id}`),
  advanceWeek: (id: string) => req<JsonObject>(`/game/advance-week/${id}`, { method: "POST" }),
  advanceWeekProgress: (id: string) => req<JsonObject>(`/game/advance-week-progress/${id}`, {}, { cache: false, timeoutMs: 4000 }),
  socialPost: (artist_id: string, platform: string, content: string, post_type = "text") =>
    req("/social/post", { method: "POST", body: JSON.stringify({ artist_id, platform, content, post_type }) }),
  socialFeed: (id: string, platform: string) => req<SocialFeedResponse>(`/social/feed/${id}?platform=${platform}`),
  messages: (id: string) => req(`/messages/${id}`),
  news: (id: string) => req<NewsResponse>(`/news/${id}`),
  finances: (id: string) => req(`/finances/${id}`),
  npcs: (id: string) => req(`/npcs/${id}`),
  analytics: (id: string) => req<AnalyticsResponse>(`/analytics/${id}`),
  frontendTruth: (id: string) => req<import("./contracts").CanonicalCareerTruth>(`/frontend-truth/${id}`, {}, { ttlMs: 5000, staleWhileRevalidateMs: 15000 }),
  weeklyReports: (id: string) => req(`/weekly-reports/${id}`),
  weeklyReportById: (id: string, reportId: string) =>
    req<JsonObject>(`/weekly-reports/${id}/report/${encodeURIComponent(reportId)}`, {}, { cache: false }),
  weeklyReportByWeek: (id: string, week: number) =>
    req<JsonObject>(`/weekly-reports/${id}/week/${Math.max(0, Math.trunc(week))}`, {}, { cache: false }),
  worldNotifs: (id: string) => req<WorldNotificationsResponse>(`/world/notifications/${id}`),
  notifications: (id: string, opts: { unread?: boolean; limit?: number } = {}) => {
    const q: string[] = [];
    if (opts.unread !== undefined) q.push(`unread=${opts.unread ? "true" : "false"}`);
    if (opts.limit) q.push(`limit=${opts.limit}`);
    return req<NotificationsResponse>(`/notifications/${id}${q.length ? `?${q.join("&")}` : ""}`);
  },
  notificationRead: (id: string, notification_id: string) =>
    req<ApiMutationResult>(`/notifications/${id}/${notification_id}/read`, { method: "POST" }),
  notificationsReadAll: (id: string) =>
    req<ApiMutationResult>(`/notifications/${id}/read-all`, { method: "POST" }),
  worldTrending: (id: string) => req<WorldTrendingResponse>(`/world/trending/${id}`),
  worldFeed: (id: string, platform: string) => req<SocialFeedResponse>(`/world/feed/${id}?platform=${platform}`),
  worldPlaylists: (id: string) => req<WorldPlaylistsResponse>(`/world/playlists/${id}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldStreamifyHome: (id: string) => req<StreamifyHomeResponse>(`/world/home/${id}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldVideos: (id: string) => req<WorldVideosResponse>(`/world/videos/${id}`),
  worldStories: (id: string) => req<WorldStoriesResponse>(`/world/stories/${id}`),
  worldArtistPage: (id: string, npc_id?: string) => req<StreamifyArtistPageResponse>(`/world/artist-page/${id}${npc_id ? `?npc_id=${npc_id}` : ""}`),
  worldReleaseDetail: (release_id: string) => req<ReleaseDetailResponse>(`/world/release-detail/${release_id}`),
  worldChallenges: (id: string) => req<WorldChallengesResponse>(`/world/challenges/${id}`),
  worldTokAnalytics: (id: string) => req(`/world/tok-analytics/${id}`),
  worldPromotions: (id: string) => req<WorldPromotionsResponse>(`/world/promotions/${id}`),
  worldEditorialPlaylists: () => req(`/world/editorial-playlists`),
  worldPromoteInfo: (id: string, release_id?: string) => req<PromoteInfoResponse>(`/world/promote-info/${id}${release_id ? `?release_id=${release_id}` : ""}`),
  worldPromote: (artist_id: string, release_id: string, playlist_id: string, pitch_note = "") =>
    req<PromotionResultResponse>("/world/promote", {
      method: "POST",
      body: JSON.stringify({ artist_id, release_id, playlist_id, pitch_note, request_id: mutationRequestId("pitch") }),
    }),
  worldTopArtists: (id: string, limit?: number) => req<WorldTopArtistsResponse>(`/world/top-artists/${id}${limit ? `?limit=${limit}` : ""}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldTopSongs: (id: string, limit?: number) => req<WorldTopSongsResponse>(`/world/top-songs/${id}${limit ? `?limit=${limit}` : ""}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldNewReleases: (id: string) => req<WorldNewReleasesResponse>(`/world/new-releases/${id}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldTrendingWeek: (id: string) => req(`/world/trending-this-week/${id}`),
  worldPlaylistDetail: (playlist_id: string, artist_id: string) => req<WorldPlaylistDetailResponse>(`/world/playlist/${playlist_id}?artist_id=${artist_id}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldPlaylistLibrary: (id: string) => req<WorldPlaylistLibraryResponse>(`/world/playlist-library/${id}`, {}, { ttlMs: 45000, staleWhileRevalidateMs: 90000 }),
  worldForArtists: (id: string) => req(`/world/for-artists/${id}`),
  markMsgRead: (mid: string) => req(`/messages/${mid}/read`, { method: "POST" }),
  updateArtist: (id: string, payload: ArtistUpdatePayload) =>
    req(`/artist/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  createClip: (id: string, payload: JsonObject) =>
    req(`/artist/${id}/clip`, { method: "POST", body: JSON.stringify(payload) }),
  listClips: (id: string) => req<ClipsResponse>(`/artist/${id}/clips`),
  deleteClip: (id: string, clip_id: string) =>
    req(`/artist/${id}/clip/${clip_id}`, { method: "DELETE" }),
  generateCoverPreview: (id: string, prompt: string) =>
    req<CoverPreviewResponse>(`/release/cover-preview`, { method: "POST", body: JSON.stringify({ artist_id: id, prompt }) }),

  // Messages Foundation + Feat Negotiations
  careerInbox: (id: string) => req(`/messages/career/${id}`),
  careerThread: (id: string, thread_id: string) => req<CareerThreadResponse>(`/messages/career/${id}/thread/${thread_id}`),

  // Messages 2.0 — flat career inbox
  careerMessages: (
    id: string,
    opts: { unread?: boolean; message_type?: string; category?: string; priority?: string; limit?: number } = {},
  ) => {
    const q: string[] = [];
    if (opts.unread !== undefined) q.push(`unread=${opts.unread ? "true" : "false"}`);
    if (opts.message_type) q.push(`message_type=${encodeURIComponent(opts.message_type)}`);
    if (opts.category) q.push(`category=${encodeURIComponent(opts.category)}`);
    if (opts.priority) q.push(`priority=${encodeURIComponent(opts.priority)}`);
    if (opts.limit) q.push(`limit=${opts.limit}`);
    return req<CareerMessagesResponse>(`/messages/career/${id}/messages${q.length ? `?${q.join("&")}` : ""}`);
  },
  careerMessageRead: (id: string, mid: string) =>
    req<CareerMessageActionResponse>(`/messages/career/${id}/message/${mid}/read`, { method: "POST" }),
  careerMessageAction: (
    id: string, mid: string, action: string, payload?: Record<string, unknown>,
  ) =>
    req<CareerMessageActionResponse>(`/messages/career/${id}/message/${mid}/action`, {
      method: "POST",
      body: JSON.stringify({ action, payload: payload || {} }),
    }),
  messagesMeta: () => req<MessagesMetaResponse>(`/meta/messages`),

  featEligibleSongs: (id: string) => req<Song[]>(`/negotiations/feat/${id}/eligible-songs`),
  featEligibleNpcs: (id: string, song_id?: string) =>
    req<FeatNpcBucketsResponse>(`/negotiations/feat/${id}/eligible-npcs${song_id ? `?song_id=${encodeURIComponent(song_id)}` : ""}`),
  featQuote: (artist_id: string, song_id: string, npc_id: string, offer_tier: string, custom_fee?: number) => {
    const params = new URLSearchParams({ song_id, npc_id, offer_tier });
    if (custom_fee !== undefined) params.set("custom_fee", String(custom_fee));
    return req<FeatQuoteResponse>(`/negotiations/feat/${artist_id}/quote?${params.toString()}`, {}, { cache: false });
  },
  featCreate: (payload: { artist_id: string; song_id: string; npc_id: string; offer_tier: string; custom_fee?: number }) =>
    req<NegotiationResponse>(`/negotiations/feat/create`, { method: "POST", body: JSON.stringify(payload) }),
  listNegotiations: (id: string, status?: string) =>
    req(`/negotiations/${id}${status ? `?status=${status}` : ""}`),
  negotiationDetail: (nid: string) => req(`/negotiations/detail/${nid}`),
  negotiationAcceptCounter: (nid: string, aid: string) =>
    req<NegotiationResponse>(`/negotiations/${nid}/accept-counter?artist_id=${aid}`, { method: "POST" }),
  negotiationDeclineCounter: (nid: string, aid: string) =>
    req<NegotiationResponse>(`/negotiations/${nid}/decline-counter?artist_id=${aid}`, { method: "POST" }),
  negotiationConfirm: (nid: string, aid: string) =>
    req<NegotiationResponse>(`/negotiations/${nid}/confirm?artist_id=${aid}`, { method: "POST" }),
  negotiationCancel: (nid: string, aid: string) =>
    req<NegotiationResponse>(`/negotiations/${nid}/cancel?artist_id=${aid}`, { method: "POST" }),

  // Space — public social network V1
  spaceFeed: (id: string, tab: "foryou" | "following" | "latest" = "foryou", limit = 40) =>
    req<SpaceFeedResponse>(`/space/${id}/feed?tab=${tab}&limit=${limit}`),
  spaceExplore: (id: string) => req<SpaceExploreResponse>(`/space/${id}/explore`),
  spaceNotifs: (id: string, limit = 40) => req<SpaceNotificationsResponse>(`/space/${id}/notifications?limit=${limit}`),
  spaceAgentStatus: (id: string) => req(`/space/${id}/agent-status`),
  spaceProfile: (id: string, profile_id?: string) =>
    req<SpaceProfileResponse>(`/space/${id}/profile${profile_id ? `/${profile_id}` : ""}`),
  spaceAttachables: (id: string) => req<SpaceAttachablesResponse>(`/space/${id}/attachables`),
  spacePost: (id: string, payload: { body: string; related_song_id?: string; related_release_id?: string; tone?: string; image_b64?: string }) =>
    req(`/space/${id}/posts`, { method: "POST", body: JSON.stringify(payload) }),
  spaceThread: (id: string, post_id: string) => req<SpaceThreadResponse>(`/space/${id}/posts/${post_id}/thread`),
  spaceLike: (id: string, post_id: string) =>
    req<SpaceMutationResponse>(`/space/${id}/posts/${post_id}/like`, { method: "POST" }),
  spaceRepost: (id: string, post_id: string) =>
    req<SpaceMutationResponse>(`/space/${id}/posts/${post_id}/repost`, { method: "POST" }),
  spaceReply: (id: string, post_id: string, body: string) =>
    req<SpaceMutationResponse>(`/space/${id}/posts/${post_id}/reply`, { method: "POST", body: JSON.stringify({ body }) }),
  spaceQuote: (id: string, post_id: string, body: string) =>
    req<SpaceMutationResponse>(`/space/${id}/posts/${post_id}/quote`, { method: "POST", body: JSON.stringify({ body }) }),
  spaceFollow: (id: string, profile_id: string) =>
    req<SpaceMutationResponse>(`/space/${id}/follow/${profile_id}`, { method: "POST" }),
  // Space V1.1
  spaceSearch: (id: string, q: string) =>
    req<SpaceSearchResponse>(`/space/${id}/search?q=${encodeURIComponent(q)}`),
  spaceDeletePost: (id: string, post_id: string) =>
    req(`/space/${id}/posts/${post_id}`, { method: "DELETE" }),
  spaceUpdateProfile: (id: string, payload: ArtistUpdatePayload) =>
    req(`/space/${id}/profile`, { method: "PATCH", body: JSON.stringify(payload) }),
  spacePromote: (id: string, post_id: string, tier: string, request_id?: string) =>
    req<SpaceMutationResponse>(`/space/${id}/posts/${post_id}/promote`, {
      method: "POST",
      body: JSON.stringify({ tier, request_id: request_id || mutationRequestId("space-boost") }),
    }),
  // Promotion + Marketing Campaign V1
  promotionTiers: () => req<PromotionTiersResponse>(`/promotion/tiers`),
  releaseCampaignLevels: () => req(`/release-campaign/levels`),
  releaseCampaignQuote: (release_id: string, artist_id: string, marketing_regions: string[], campaign_level: string) => {
    const params = new URLSearchParams({
      artist_id,
      marketing_regions: marketing_regions.join(","),
      campaign_level,
    });
    return req<ReleaseQuoteResponse>(`/releases/${release_id}/campaign/quote?${params.toString()}`, {}, { cache: false });
  },
  releaseCampaign: (release_id: string, artist_id: string, level: string, selected_markets: string[], request_id?: string) =>
    req<ReleaseCampaignResponse>(`/releases/${release_id}/campaign`, {
      method: "POST",
      body: JSON.stringify({ artist_id, level, selected_markets, request_id: request_id || mutationRequestId("campaign") }),
    }),

  // Events / Festival Foundation V1
  eventsOverview: (id: string) => req<EventsOverviewResponse>(`/events/${id}`, {}, { ttlMs: 5000, staleWhileRevalidateMs: 15000 }),
  eventDetail: (artist_id: string, event_id: string) => req<FestivalDetailResponse>(`/events/${artist_id}/detail/${encodeURIComponent(event_id)}`),
  eventApply: (artist_id: string, event_id: string) =>
    req(`/events/${artist_id}/${event_id}/apply`, { method: "POST" }),
  eventAccept: (artist_id: string, event_id: string) =>
    req(`/events/${artist_id}/${event_id}/accept`, { method: "POST" }),
  eventDecline: (artist_id: string, event_id: string) =>
    req(`/events/${artist_id}/${event_id}/decline`, { method: "POST" }),
  eventCounterPreview: (artist_id: string, event_id: string, payload: FestivalCounterPayload) =>
    req<import("./contracts").FestivalCounterPreviewResponse>(`/events/${artist_id}/${event_id}/counter-preview`, { method: "POST", body: JSON.stringify(payload) }),
  eventCounter: (artist_id: string, event_id: string, payload: FestivalCounterPayload) =>
    req(`/events/${artist_id}/${event_id}/counter`, { method: "POST", body: JSON.stringify(payload) }),
  eventAcceptCounter: (artist_id: string, event_id: string) =>
    req(`/events/${artist_id}/${event_id}/accept-counter`, { method: "POST" }),
  eventWithdraw: (artist_id: string, event_id: string) =>
    req(`/events/${artist_id}/${event_id}/withdraw`, { method: "POST" }),

  // Press / Media System V1
  pressOverview: (id: string) => req<PressOverviewResponse>(`/press/${id}`),
  pressOpportunities: (id: string) => req(`/press/${id}/opportunities`),
  pressHistory: (id: string) => req(`/press/${id}/history`),
  pressAccept: (artist_id: string, opportunity_id: string) =>
    req<PressActionResponse>(`/press/${artist_id}/opportunities/${opportunity_id}/accept`, { method: "POST" }),
  pressDecline: (artist_id: string, opportunity_id: string) =>
    req<PressActionResponse>(`/press/${artist_id}/opportunities/${opportunity_id}/decline`, { method: "POST" }),

  // Early Career — Work / Jobs / Local Gigs
  workOptions: (id: string) => req<WorkOptionsResponse>(`/work/options/${id}`),
  workStart: (artist_id: string, kind: "job" | "gig", id: string) =>
    req<WorkStartResponse>(`/work/start`, { method: "POST", body: JSON.stringify({ artist_id, kind, id }) }),
  workCancel: (id: string) =>
    req<WorkCancelResponse>(`/work/cancel/${id}`, { method: "POST" }),

  // Skills V1 — simple training loop
  skillsOptions: (id: string) => req<SkillsOptionsResponse>(`/skills/options/${id}`),
  skillsTrain: (artist_id: string, training_id: string) =>
    req<SkillTrainingResponse>(`/skills/train`, { method: "POST", body: JSON.stringify({ artist_id, training_id }) }),

  // Streamify public (Spotify-style listener view — no analytics fields)
  streamifyRelease: (release_id: string) => req<StreamifyReleaseResponse>(`/streamify/release/${release_id}`),

  // Billbowl Charts + Magazine V1
  billbowlHome: (id: string) => req<BillbowlHomeResponse>(`/billbowl/${id}/home`),
  billbowlCharts: (id: string) => req<BillbowlChart[]>(`/billbowl/${id}/charts`),
  billbowlChartDetail: (id: string, chart_id: string) =>
    req<BillbowlChart>(`/billbowl/${id}/charts/${chart_id}`),
  billbowlArticles: (id: string, limit = 30) =>
    req<BillbowlArticlesResponse>(`/billbowl/${id}/articles?limit=${limit}`),
  billbowlArticle: (id: string, article_id: string) =>
    req<BillbowlArticle>(`/billbowl/${id}/articles/${article_id}`),
  billbowlRegenerate: (id: string) =>
    req(`/billbowl/${id}/regenerate`, { method: "POST" }),
  billbowlDevPlayerCover: (id: string) =>
    req(`/billbowl/${id}/dev/player-cover`, { method: "POST" }),
  billbowlCoverInvite: (id: string) => req<BillbowlCoverInviteResponse>(`/billbowl/${id}/cover-invite`),
  billbowlCoverInviteRespond: (id: string, accept: boolean) =>
    req(`/billbowl/${id}/cover-invite/respond`, {
      method: "POST",
      body: JSON.stringify({ accept }),
    }),
  billbowlCoverPendingUpdate: (id: string, payload: BillbowlCoverPendingPayload) =>
    req(`/billbowl/${id}/cover-pending`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  billbowlCoverPublish: (id: string) =>
    req(`/billbowl/${id}/cover-pending/publish`, { method: "POST" }),
  billbowlDevCoverInvite: (id: string) =>
    req<BillbowlCoverInviteResponse>(`/billbowl/${id}/dev/cover-invite`, { method: "POST" }),
};

// Billbowl is the canonical chart system. Streamify/Career do not expose chart lists.
export const HOME_MARKETS = [
  "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
  "Africa", "Asia", "Japan", "South Korea", "Oceania",
];
export const GENDERS = ["Feminino", "Masculino", "Não-binário", "Prefiro não dizer"];
export const GENRES = ["Pop", "R&B", "Hip-Hop", "Rap", "Dance", "Rock", "Alternative",
  "Latin", "Afrobeat", "Country", "Electronic", "Reggaeton", "Trap", "Soul", "Funk"];
export const STUDIOS = [
  { id: "home", name: "Home Studio", cost: 0, mult: 0.7 },
  { id: "local", name: "Local Studio", cost: 1500, mult: 1.0 },
  { id: "premium", name: "Premium Studio", cost: 15000, mult: 1.3 },
  { id: "legendary", name: "Legendary Studio", cost: 90000, mult: 1.6 },
];
export const PRODUCERS = [
  { id: "self", name: "Produção Própria", cost: 0, mult: 0.8 },
  { id: "local", name: "Produtor Local", cost: 2500, mult: 1.1 },
  { id: "hitmaker", name: "Hitmaker", cost: 35000, mult: 1.4 },
  { id: "legendary", name: "Lendário", cost: 160000, mult: 1.7 },
];
export const PLATFORMS = ["Streamify", "Apple Sound", "VideoTube Music", "TokTok Sounds", "Radio", "Digital Stores"];
// PART 0.1 / PART 7 — Official 11-market list used everywhere in the game
// (onboarding, career, release marketing). Keep aligned with backend.OFFICIAL_MARKETS.
export const REGIONS = [
  "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
  "Africa", "Asia", "Japan", "South Korea", "Oceania",
];
export const MARKETING_CHANNELS = [
  { id: "playlist_pitching", name: "Playlist Pitching", cost: 1500 },
  { id: "social_campaign", name: "Social Campaign", cost: 800 },
  { id: "music_video_teaser", name: "MV Teaser", cost: 2500 },
  { id: "radio_push", name: "Radio Push", cost: 3000 },
  { id: "influencer_challenge", name: "Influencer", cost: 2000 },
  { id: "press_campaign", name: "Press Campaign", cost: 1800 },
];
