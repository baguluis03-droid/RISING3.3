import type { JsonObject } from "./common";
import type { ArtistSummary } from "./artists";
import type { MusicRelease } from "./releases";

export interface ChartEntry extends JsonObject {
  rank?: number;
  position?: number;
  previous_rank?: number | null;
  previous_position?: number | null;
  peak_position?: number;
  weeks_on_chart?: number;
  movement?: string;
  delta?: number;
  artist_id?: string;
  artist_name?: string;
  release_id?: string;
  title?: string;
  weekly_streams?: number;
  points?: number;
  is_player?: boolean;
  artist?: ArtistSummary;
  release?: MusicRelease;
}

export interface BillbowlChart extends JsonObject {
  id?: string;
  chart_id?: string;
  name?: string;
  title?: string;
  tagline?: string;
  week?: number;
  entries?: ChartEntry[];
}

export interface BillbowlArticle extends JsonObject {
  id?: string;
  article_id?: string;
  title?: string;
  headline?: string;
  sub_headline?: string;
  dek?: string;
  body?: string;
  paragraphs?: string[];
  created_week?: number;
  fictional_date?: string;
  category?: string;
  cover_image_url?: string;
  cover_asset?: string;
  related_artist_name?: string;
  related_release_id?: string;
  is_cover_story?: boolean;
}

export interface BillbowlHighlights extends JsonObject {
  hot100?: ChartEntry[];
  billbowl200?: ChartEntry[];
  artist100?: ChartEntry[];
}

export interface BillbowlHomeResponse extends JsonObject {
  week?: number;
  charts?: BillbowlChart[];
  hot100?: ChartEntry[];
  rising_watch?: ChartEntry[];
  articles?: BillbowlArticle[];
  featured?: BillbowlArticle;
  cover?: BillbowlArticle;
  cover_invite?: JsonObject;
  radar_headlines?: BillbowlArticle[];
  highlights?: BillbowlHighlights;
  dev_tools_enabled?: boolean;
}

export interface BillbowlCoverPendingPayload extends JsonObject {
  selected_template?: string;
  selected_theme?: string;
  selected_photo_b64?: string;
  interview_answers?: Record<string, string>;
  selected_primary_typography_style?: string;
  selected_secondary_typography_style?: string;
  selected_primary_text_color?: string;
  selected_secondary_text_color?: string;
}
