import type { ArtistSummary, GameStateResponse } from "./artists";
import type { ApiMutationResult, JsonObject, JsonValue } from "./common";
import type { CareerMessage } from "./messages";
import type { MusicRelease, Song } from "./releases";
import type { StreamifyPlaylist, StreamifyTrack } from "./streamify";

export interface BootstrapStep extends JsonObject {
  id: string;
  label: string;
  status: "pending" | "active" | "done" | string;
}

export interface BootstrapStatusResponse extends ApiMutationResult {
  status: string;
  ready: boolean;
  can_create_save: boolean;
  progress: number;
  current_step_label?: string | null;
  steps?: BootstrapStep[];
  error?: string | null;
  counts?: Record<string, number>;
}

export interface InitGameResponse extends ApiMutationResult {
  artist: ArtistSummary & { id: string };
  artist_id?: string;
  state?: GameStateResponse["state"];
}

export interface SaveSummary extends JsonObject {
  artist_id: string;
  stage_name?: string;
  primary_genre?: string;
  home_market?: string;
  week?: number;
  money?: number;
  fame?: number;
  updated_at?: string;
}

export interface SavesResponse extends JsonObject {
  saves: SaveSummary[];
}

export type WorldNotificationsResponse = Record<string, number>;

export interface TitleSuggestionResponse extends JsonObject {
  title: string;
}

export interface SkillOption extends JsonObject {
  id: string;
  skill?: string;
  label?: string;
  cost?: number;
  gain?: number;
  locked?: boolean;
  lock_reason?: string | null;
}

export interface SkillsOptionsResponse extends JsonObject {
  options?: SkillOption[];
  trainings?: SkillOption[];
}

export interface SkillTrainingResponse extends ApiMutationResult {
  skill: string;
  gain: number;
  new_level: number;
}

export interface PressOpportunity extends JsonObject {
  id?: string;
  opportunity_id?: string;
  outlet_name?: string;
  scheduled_week?: number;
  status?: string;
}

export interface PressSummary extends JsonObject {
  available_count?: number;
  scheduled_count?: number;
  career_stage_hint?: string;
}

export interface PressOverviewResponse extends JsonObject {
  summary?: PressSummary;
  opportunities?: PressOpportunity[];
  history?: PressOpportunity[];
}

export interface PressActionResponse extends ApiMutationResult {
  opportunity?: PressOpportunity;
}

export interface WorkOptionContract extends JsonObject {
  id: string;
  kind: "job" | "gig";
  name: string;
  subtitle?: string;
  icon: string;
  weeks: number;
  energy_cost: number;
  money_range: [number, number];
  popularity_gain_range: [number, number];
  fans_range: [number, number];
  listeners_range: [number, number];
  hype_range: [number, number];
  inspiration_range: [number, number];
  min_home_pop: number;
  locked: boolean;
  lock_reason?: string | null;
  can_afford_energy: boolean;
}

export interface WorkOptionsResponse extends JsonObject {
  home_market: string;
  home_market_popularity: number;
  energy: number;
  money: number;
  active: JsonObject | null;
  jobs: WorkOptionContract[];
  gigs: WorkOptionContract[];
}

export interface WorkStartResponse extends ApiMutationResult {
  energy_after: number;
  active?: JsonObject;
}

export interface WorkCancelResponse extends ApiMutationResult {
  refund?: number;
}

export interface NotificationItem extends JsonObject {
  id: string;
  title?: string;
  body?: string;
  category?: string;
  source_app?: string;
  priority?: string;
  created_week?: number;
  read?: boolean;
  metadata?: JsonObject;
}

export interface NotificationsResponse extends JsonObject {
  notifications: NotificationItem[];
  unread_total: number;
}

export interface SocialPost extends JsonObject {
  id: string;
  author?: string;
  author_id?: string;
  author_type?: string;
  body?: string;
  content?: string;
  caption?: string;
  platform?: string;
  is_player?: boolean;
  likes?: number;
  comments?: number;
  reposts?: number;
  views?: number;
  cover_b64?: string;
  cover_color?: string;
  created_week?: number;
}

export interface SocialComment extends JsonObject {
  id: string;
  username?: string;
  content?: string;
  type?: string;
  week?: number;
}

export interface SocialFeedResponse extends JsonObject {
  items?: SocialPost[];
  feed?: SocialPost[];
  posts?: SocialPost[];
  comments?: SocialComment[];
  week?: number;
}

export interface SocialStory extends JsonObject {
  id: string;
  author?: string;
  cover_b64?: string;
  cover_color?: string;
  body?: string;
}

export interface WorldStoriesResponse extends JsonObject {
  stories: SocialStory[];
}

export interface TrendingItem extends JsonObject {
  id?: string;
  title?: string;
  name?: string;
  tag?: string;
  artist?: string;
  artist_name?: string;
  count?: number;
  uses?: number;
  rank?: number;
}

export interface WorldTrendingResponse extends JsonObject {
  trending?: TrendingItem[];
  trends?: TrendingItem[];
  top_chart?: JsonObject[];
  hashtags?: TrendingItem[];
  sounds?: TrendingItem[];
  challenges?: TrendingItem[];
  week?: number;
}

export interface WorldChallengesResponse extends JsonObject {
  challenges: TrendingItem[];
}

export interface WorldVideosResponse extends JsonObject {
  videos: SocialPost[];
}

export interface WorldPlaylistsResponse extends JsonObject {
  playlists: StreamifyPlaylist[];
}

export interface WorldPlaylistLibraryResponse extends JsonObject {
  playlists?: StreamifyPlaylist[];
  editorial?: StreamifyPlaylist[];
  algorithmic?: StreamifyPlaylist[];
}

export interface WorldPlaylistDetailResponse extends JsonObject {
  playlist?: StreamifyPlaylist;
  tracks?: StreamifyTrack[];
}

export interface WorldTopArtistsResponse extends JsonObject {
  artists?: ArtistSummary[];
  items?: ArtistSummary[];
}

export interface WorldTopSongsResponse extends JsonObject {
  songs?: StreamifyTrack[];
  tracks?: StreamifyTrack[];
  items?: StreamifyTrack[];
}

export interface WorldNewReleasesResponse extends JsonObject {
  releases?: MusicRelease[];
  items?: MusicRelease[];
  albums?: MusicRelease[];
  singles?: MusicRelease[];
  week?: number;
}

export interface WorldSearchResponse extends JsonObject {
  artists?: ArtistSummary[];
  releases?: MusicRelease[];
  songs?: StreamifyTrack[];
  playlists?: StreamifyPlaylist[];
  results?: JsonObject[];
}

export interface WorldPromotionsResponse extends JsonObject {
  pitches?: JsonObject[];
  promotions?: JsonObject[];
}

export interface PromoteInfoResponse extends JsonObject {
  playlist?: StreamifyPlaylist;
  playlists?: StreamifyPlaylist[];
  release?: MusicRelease;
  balance?: number;
  pitch_cost?: number;
  cost?: number;
  chance?: number;
}

export interface PromotionResultResponse extends ApiMutationResult {
  playlist?: StreamifyPlaylist;
  promotion?: JsonObject;
}

export interface PromotionTier extends JsonObject {
  id: string;
  label?: string;
  cost?: number;
  reach?: number;
}

export interface PromotionTiersResponse extends JsonObject {
  tiers?: PromotionTier[];
}

export interface ClipsResponse extends JsonObject {
  clips: JsonObject[];
}

export interface NewsArticle extends JsonObject {
  id?: string;
  headline?: string;
  body?: string;
  category?: string;
  week?: number;
}

export type NewsResponse = NewsArticle[];

export interface AnalyticsResponse extends JsonObject {
  playlists?: StreamifyPlaylist[];
  releases?: MusicRelease[];
  tracks?: StreamifyTrack[];
}

export interface SpaceFeedResponse extends JsonObject {
  posts?: SocialPost[];
  items?: SocialPost[];
  feed?: SocialPost[];
}

export interface SpaceExploreResponse extends JsonObject {
  trending?: SocialPost[];
  suggested_profiles?: ArtistSummary[];
  posts?: SocialPost[];
}

export interface SpaceNotificationsResponse extends JsonObject {
  items: JsonObject[];
  unread_before?: number;
  limit?: number;
}

export interface SpaceProfileResponse extends JsonObject {
  profile?: ArtistSummary;
  posts?: SocialPost[];
  is_following?: boolean;
}

export interface SpaceAttachablesResponse extends JsonObject {
  songs?: Song[];
  releases?: MusicRelease[];
}

export interface SpaceThreadResponse extends JsonObject {
  post?: SocialPost;
  replies?: SocialPost[];
}

export interface SpaceMutationResponse extends ApiMutationResult {
  post?: SocialPost;
  profile?: ArtistSummary;
  following?: boolean;
  promoted?: boolean;
  tier?: string;
  cost?: number;
  views_gained?: number;
  likes_gained?: number;
  reposts_gained?: number;
  awareness_gained?: number;
  balance_after?: number;
}

export interface SpaceSearchResponse extends JsonObject {
  posts?: SocialPost[];
  profiles?: ArtistSummary[];
}

export interface CareerMessageActionResponse extends JsonObject {
  ok?: boolean;
  status?: string;
  detail?: string;
  message?: CareerMessage;
  next_route?: string;
  supported?: boolean;
  reason?: string;
  message_text?: string;
}

export interface FeatQuoteResponse extends JsonObject {
  read_only: boolean;
  offered_fee: number;
  offer_tier?: string;
  acceptance_chance?: number;
  chance?: number;
  reasons?: string[];
}

export interface FeatNpcBucketsResponse extends JsonObject {
  available?: ArtistSummary[];
  difficult?: ArtistSummary[];
  unavailable?: ArtistSummary[];
}

export interface NegotiationResponse extends ApiMutationResult {
  id?: string;
  fee?: number;
  negotiation?: JsonObject;
}

export interface BillbowlFeatureConfig extends JsonObject {
  enabled?: boolean;
  charts?: string[];
  hot100?: boolean;
  billbowl200?: boolean;
  artist100?: boolean;
}

export interface RuntimePublicConfig extends JsonObject {
  environment: "development" | "test" | "production" | string;
  online_required: true;
  backend_authority: "central_fastapi_mongodb";
  cors_policy: "explicit_production_origins" | "local_development_origins" | string;
  request_timing: boolean;
  docs_enabled: boolean;
}

export interface AppConfigResponse extends JsonObject {
  version?: string;
  build_label?: string;
  billbowl_dev_tools_enabled?: boolean;
  dev_tools_enabled?: boolean;
  runtime?: RuntimePublicConfig;
  features?: {
    billbowl?: boolean | BillbowlFeatureConfig;
    [key: string]: JsonValue | undefined;
  };
}

export interface BillbowlArticlesResponse extends JsonObject {
  articles: import("./billbowl").BillbowlArticle[];
}

export interface BillbowlCoverInviteResponse extends JsonObject {
  invite?: JsonObject;
  status?: string;
}

export interface FestivalCounterPreviewResponse extends JsonObject {
  analysis?: JsonObject;
  read_only?: boolean;
}
