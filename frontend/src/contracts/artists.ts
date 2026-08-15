import type { JsonObject } from "./common";
import type { Avatar2DState } from "../avatar2d/types";

export interface ArtistSummary extends JsonObject {
  id?: string;
  artist_id?: string;
  npc_id?: string;
  name?: string;
  stage_name?: string;
  artist_name?: string;
  genre?: string;
  main_genre?: string;
  career_stage?: string;
  popularity?: number;
  popularity_score?: number;
  hype?: number;
  reputation?: number;
  fans?: number;
  monthly_listeners?: number;
  avatar_url?: string;
  avatar_asset?: string;
  profile_image_url?: string;
  profile_image_b64?: string;
  avatar_2d?: Avatar2DState;
  cover_color?: string;
  is_player?: boolean;
}

export interface ArtistUpdatePayload extends JsonObject {
  stage_name?: string;
  genre?: string;
  home_market?: string;
  age?: number;
  gender?: string;
  bio?: string;
  avatar_b64?: string | null;
  profile_image_b64?: string | null;
  banner_image_b64?: string | null;
  bio_image_b64?: string | null;
  social_links?: Record<string, string>;
}

export interface GameStateResponse extends JsonObject {
  artist?: ArtistSummary;
  week?: number;
  year?: number;
  balance?: number;
  money?: number;
  state?: { money?: number; week?: number; year?: number };
  game_state?: JsonObject;
  career?: JsonObject;
}
