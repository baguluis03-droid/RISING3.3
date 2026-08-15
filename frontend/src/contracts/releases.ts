import type { ApiMutationResult, JsonObject } from "./common";
import type { ArtistSummary } from "./artists";

export type ReleaseType = "single" | "ep" | "album" | string;
export type ReleaseStatus = "draft" | "scheduled" | "released" | string;

export interface CoverTemplate extends JsonObject {
  style?: string;
  primary?: string;
  secondary?: string;
  accent?: string;
}

export interface FeaturedArtistCredit extends JsonObject {
  npc_id?: string;
  npc_name?: string;
  artist_name?: string;
  fee?: number;
}

export interface SongReleaseHistoryEntry extends JsonObject {
  release_id?: string;
  release_type?: ReleaseType;
}

export interface Song extends Track {
  stage?: string;
  genre?: string;
  release_history?: SongReleaseHistoryEntry[];
  featured_artists?: FeaturedArtistCredit[];
}

export interface Track extends JsonObject {
  id?: string;
  song_id?: string;
  title?: string;
  display_title?: string;
  order?: number;
  streams?: number;
  duration?: string;
  replay_value?: number;
  explicit?: boolean;
  quality?: number;
  quality_score?: number;
  weekly_streams?: number;
  canonical_song_weekly_streams?: number;
  project_attributed_weekly_streams?: number;
  total_streams?: number;
  stream_share?: number;
  replay_score?: number;
  hook_strength?: number;
  skip_rate_estimate?: number;
  completion_rate_estimate?: number;
  is_lead?: boolean;
  is_focus?: boolean;
  prior_single?: boolean;
  canonical_primary_release_id?: string;
  linked_release_ids?: string[];
}

export interface PlaylistPlacement extends JsonObject {
  playlist_id?: string;
  playlist_name?: string;
  playlist_color?: string;
  playlist_reach?: number;
  streams_boost?: number;
  status?: string;
}

export interface MusicRelease extends JsonObject {
  id?: string;
  release_id?: string;
  artist_id?: string;
  artist_name?: string;
  title?: string;
  release_type?: ReleaseType;
  type?: ReleaseType;
  status?: ReleaseStatus;
  genre?: string;
  release_date?: string;
  release_week?: number;
  cover_color?: string;
  cover_b64?: string;
  cover_image_url?: string;
  cover_url?: string;
  cover_asset?: string;
  cover_template?: CoverTemplate;
  revenue?: number;
  total_streams?: number;
  weekly_streams?: number;
  peak_streams?: number;
  platform_breakdown?: Record<string, number>;
  tracks?: Track[];
  featured_artists?: ArtistSummary[];
  campaigns?: JsonObject[];
  marketing_spend?: number;
  marketing_cost?: number;
  marketing_regions?: string[];
  marketing_channels?: string[];
  campaign_level?: string;
  marketing_model_version?: string;
  marketing_saturation_by_market?: Record<string, number>;
  marketing_last_report?: JsonObject;
  marketing_last_campaign_week?: number;
  space_buzz?: number;
  space_reach?: number;
  space_promotion_spend?: number;
  promoted_post_count?: number;
}

export interface ReleaseDetailResponse extends JsonObject {
  release?: MusicRelease;
  artist_name?: string;
  is_player?: boolean;
  tracks?: Track[];
  cover_template?: CoverTemplate;
  cover_image_url?: string;
  playlist_placements?: PlaylistPlacement[];
  revenue_by_market?: Record<string, number>;
  platform_breakdown?: Record<string, number>;
  total_streams?: number;
  weekly_streams?: number;
  peak_streams?: number;
  weeks_since_release?: number;
  net_revenue_estimate?: number;
  streamify_rank?: number;
  chart_eligible?: boolean;
}

export interface CreateReleaseTrack extends JsonObject {
  song_id: string;
  order: number;
  is_lead?: boolean;
  is_focus?: boolean;
}

export interface CreateReleasePayload extends JsonObject {
  artist_id: string;
  title: string;
  release_type: ReleaseType;
  track_ids?: string[];
  tracks?: CreateReleaseTrack[];
  genre?: string;
  description?: string;
  explicit?: boolean;
  platforms?: string[];
  schedule_week?: number | null;
  cover_b64?: string | null;
  cover_prompt?: string;
  is_draft?: boolean;
  marketing_regions?: string[];
  marketing_channels?: string[];
  campaign_level?: string;
  featured_artists?: string[];
  request_id?: string;
}

export interface MarketingMarketQuote extends JsonObject {
  market: string;
  standard_cost?: number;
  cost: number;
  paid_reach?: number;
  familiarity?: number;
  discovery_factor?: number;
  projected_trials?: number;
  saturation_before?: number;
  saturation_after?: number;
}

export interface ReleaseQuoteResponse extends JsonObject {
  version?: string;
  balance?: number;
  current_balance?: number;
  marketing_cost?: number;
  campaign_cost?: number;
  total_cost?: number;
  balance_after?: number;
  can_afford?: boolean;
  campaign_level?: string;
  campaign?: CampaignLevel;
  selected_markets?: string[];
  marketing_regions?: string[];
  market_costs?: MarketingMarketQuote[];
  duration_weeks?: number;
  estimated_paid_reach?: number;
  average_familiarity?: number;
  risk_code?: string;
  risk?: string;
}

export interface ReleaseConfigResponse extends JsonObject {
  campaign_levels?: CampaignLevel[];
  regions?: string[];
  channels?: JsonObject[];
  release_types?: string[];
  standard_market_costs?: Record<string, number>;
  specialized_actions?: Record<string, string>;
  project_track_truth_version?: string;
  focus_track_limits?: Record<string, number>;
}

export interface MarketingChannel extends JsonObject {
  id: string;
  name: string;
  cost: number;
}

export interface CampaignLevel extends JsonObject {
  id: string;
  label: string;
  cost_multiplier?: number;
  reach_efficiency?: number;
  duration_weeks?: number;
  saturation_gain?: number;
  conversion_multiplier?: number;
  risk?: string;
}

export interface ReleaseRuntimeConfig extends ReleaseConfigResponse {
  platforms?: string[];
  marketing_channels?: MarketingChannel[]; // legacy; new config returns []
  campaign_levels?: CampaignLevel[];
  standard_market_costs?: Record<string, number>;
  specialized_actions?: Record<string, string>;
}

export interface CreateReleaseResponse extends ApiMutationResult {
  id?: string;
  release_id?: string;
}

export interface CoverPreviewResponse extends JsonObject {
  cover_b64?: string;
  cover_image_url?: string;
}

export interface ReleaseCampaignResponse extends ApiMutationResult {
  campaign?: CampaignLevel & {
    selected_markets?: string[];
    phase?: string;
    duration_weeks?: number;
    paid_reach_total?: number;
  };
  quote?: ReleaseQuoteResponse;
  cost?: number;
  balance?: number;
  replayed?: boolean;
  release?: MusicRelease;
}
