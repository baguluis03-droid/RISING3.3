/**
 * Rising Star — Artist image + release cover resolvers (frontend mirror).
 *
 * Image priority (artist avatar/card):
 *   1. avatar_external_url
 *   2. avatar_asset (local bundle path string — accepted but rendered as URI
 *      only when it looks like an http(s) url; otherwise we fall through)
 *   3. genre/tier fallback (gradient color)
 *   4. initials fallback (caller decides)
 *
 * Image priority (artist profile/bio):
 *   1. bio_image_external_url
 *   2. avatar_external_url
 *   3. banner_external_url
 *   4. banner_asset
 *   5. fallback
 *
 * Artist banner:
 *   1. banner_external_url
 *   2. banner_asset
 *   3. genre/tier gradient fallback
 *
 * Release cover (mirrors backend/cover_rules.py):
 *   1. track.single_cover_b64 / asset / url   (when track is promoted as single)
 *   2. release.cover_b64 / cover_asset / cover_url
 *   3. artist.default_cover_asset
 *   4. genre fallback / color gradient
 */
import type { ImageSourcePropType } from "react-native";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
export type ArtistLike = {
  avatar_external_url?: string | null;
  avatar_asset?: string | null;
  bio_image_external_url?: string | null;
  banner_external_url?: string | null;
  banner_asset?: string | null;
  default_cover_asset?: string | null;
  profile_image_b64?: string | null;
  banner_image_b64?: string | null;
  bio_image_b64?: string | null;
  visual_palette?: { primary?: string; secondary?: string; accent?: string } | null;
  cover_color?: string | null;
  main_genre?: string | null;
  primary_genre?: string | null;
  tier?: string | null;
  stage_name?: string | null;
  display_name?: string | null;
  name?: string | null;
};

export type ReleaseLike = {
  cover_b64?: string | null;
  cover_asset?: string | null;
  cover_url?: string | null;
  cover_color?: string | null;
  release_type?: string | null;
  genre?: string | null;
};

export type TrackLike = {
  is_single?: boolean;
  promoted_as_single?: boolean;
  cover_b64?: string | null;
  single_cover_b64?: string | null;
  cover_asset?: string | null;
  single_cover_asset?: string | null;
  cover_url?: string | null;
  single_cover_url?: string | null;
  genre?: string | null;
};

export type ResolvedImage = {
  /** Use this in `<Image source={source} />`. null = no image, use fallback view. */
  source: ImageSourcePropType | null;
  /** Either "url", "b64", "asset" or "none". */
  kind: "url" | "b64" | "asset" | "none";
  /** Backup background color for fallback view. */
  color: string;
  /** Raw string value (uri or asset path), useful for debugging. */
  raw?: string | null;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function isHttpUrl(s?: string | null): s is string {
  if (!s) return false;
  return /^https?:\/\//i.test(s);
}

function asUrlSource(url: string): ResolvedImage {
  return { source: { uri: url }, kind: "url", color: "#1A1A1A", raw: url };
}

function asB64Source(b64: string, mime = "image/jpeg"): ResolvedImage {
  return {
    source: { uri: `data:${mime};base64,${b64}` },
    kind: "b64",
    color: "#1A1A1A",
    raw: b64.slice(0, 32) + "...",
  };
}

function fallback(color = "#1A1A1A", raw?: string | null): ResolvedImage {
  return { source: null, kind: "none", color, raw: raw ?? null };
}

function paletteColor(artist?: ArtistLike | null): string {
  return (
    artist?.cover_color ||
    artist?.visual_palette?.primary ||
    "#7B3CFF"
  );
}

// ---------------------------------------------------------------------------
// Public resolvers
// ---------------------------------------------------------------------------

/** Artist avatar/card image. */
export function resolveArtistAvatar(artist?: ArtistLike | null): ResolvedImage {
  if (!artist) return fallback();
  // Player uploads (base64) take precedence when present.
  if (artist.profile_image_b64) return asB64Source(artist.profile_image_b64);
  if (isHttpUrl(artist.avatar_external_url)) return asUrlSource(artist.avatar_external_url!);
  if (isHttpUrl(artist.avatar_asset)) return asUrlSource(artist.avatar_asset!);
  return fallback(paletteColor(artist), artist.avatar_asset);
}

/** Artist bio / profile screen image. */
export function resolveArtistProfileImage(artist?: ArtistLike | null): ResolvedImage {
  if (!artist) return fallback();
  if (artist.bio_image_b64) return asB64Source(artist.bio_image_b64);
  if (isHttpUrl(artist.bio_image_external_url)) return asUrlSource(artist.bio_image_external_url!);
  if (isHttpUrl(artist.avatar_external_url)) return asUrlSource(artist.avatar_external_url!);
  if (isHttpUrl(artist.banner_external_url)) return asUrlSource(artist.banner_external_url!);
  if (isHttpUrl(artist.banner_asset)) return asUrlSource(artist.banner_asset!);
  return fallback(paletteColor(artist));
}

/** Artist banner image. */
export function resolveArtistBanner(artist?: ArtistLike | null): ResolvedImage {
  if (!artist) return fallback();
  if (artist.banner_image_b64) return asB64Source(artist.banner_image_b64);
  if (isHttpUrl(artist.banner_external_url)) return asUrlSource(artist.banner_external_url!);
  if (isHttpUrl(artist.banner_asset)) return asUrlSource(artist.banner_asset!);
  return fallback(paletteColor(artist));
}

/** Release/track cover resolver. Mirrors backend cover_rules_v1.json. */
export function resolveCoverArt(opts: {
  track?: TrackLike | null;
  release?: ReleaseLike | null;
  artist?: ArtistLike | null;
  context?:
    | "single_card"
    | "album_card"
    | "ep_card"
    | "album_track_row"
    | "artist_recent_release"
    | "ranking_row";
}): ResolvedImage {
  const { track, release, artist, context } = opts;
  const trackIsSingle = !!(track?.is_single || track?.promoted_as_single);
  const wantsTrackOverride =
    trackIsSingle && (context === "single_card" || context === "album_track_row");

  // Rule 1: track-as-single override
  if (wantsTrackOverride && track) {
    if (track.single_cover_b64) return asB64Source(track.single_cover_b64, "image/png");
    if (track.cover_b64) return asB64Source(track.cover_b64, "image/png");
    if (isHttpUrl(track.single_cover_url)) return asUrlSource(track.single_cover_url!);
    if (isHttpUrl(track.cover_url)) return asUrlSource(track.cover_url!);
    if (isHttpUrl(track.single_cover_asset)) return asUrlSource(track.single_cover_asset!);
    if (isHttpUrl(track.cover_asset)) return asUrlSource(track.cover_asset!);
  }

  // Rule 2: release cover
  if (release) {
    if (release.cover_b64) return asB64Source(release.cover_b64, "image/png");
    if (isHttpUrl(release.cover_url)) return asUrlSource(release.cover_url!);
    if (isHttpUrl(release.cover_asset)) return asUrlSource(release.cover_asset!);
  }

  // Rule 3: artist default cover
  if (artist?.default_cover_asset && isHttpUrl(artist.default_cover_asset)) {
    return asUrlSource(artist.default_cover_asset);
  }

  // Rule 4: color gradient fallback
  const color =
    (release && (release as any).cover_color) ||
    paletteColor(artist);
  return fallback(color);
}
