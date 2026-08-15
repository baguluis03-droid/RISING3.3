import type { JsonObject } from "./common";
import type { ArtistSummary } from "./artists";
import type { MusicRelease, Track } from "./releases";

export interface StreamifyTrack extends Track {
  artist_id?: string;
  artist_name?: string;
  release_id?: string;
  cover_image_url?: string;
  weekly_streams?: number;
  total_streams?: number;
  playlist_reach?: number;
  chart_rank?: number;
}

export interface StreamifyPlaylist extends JsonObject {
  id?: string;
  playlist_id?: string;
  name?: string;
  title?: string;
  description?: string;
  cover_url?: string;
  cover_asset?: string;
  color?: string;
  followers?: number;
  reach?: number;
  tracks?: StreamifyTrack[];
}

export interface StreamifyHomeResponse extends JsonObject {
  artist?: ArtistSummary;
  greeting?: string;
  featured?: StreamifyPlaylist[];
  made_for_you?: StreamifyPlaylist[];
  playlists?: StreamifyPlaylist[];
  top_songs?: StreamifyTrack[];
  new_releases?: MusicRelease[];
  trending?: StreamifyTrack[];
  monthly_listeners?: number;
}

export interface StreamifyArtistPageResponse extends JsonObject {
  artist?: ArtistSummary;
  releases?: MusicRelease[];
  top_songs?: StreamifyTrack[];
  monthly_listeners?: number;
  followers?: number;
  is_player?: boolean;
}

export interface StreamifyReleaseResponse extends JsonObject {
  release?: MusicRelease;
  artist?: ArtistSummary;
  tracks?: StreamifyTrack[];
  total_streams?: number;
  weekly_streams?: number;
}
