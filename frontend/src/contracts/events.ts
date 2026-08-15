import type { JsonObject } from "./common";
import type { ArtistSummary } from "./artists";

export type EventStatus = "available" | "invited" | "applied" | "offer_pending" | "scheduled" | "completed" | "declined" | "withdrawn" | string;

export interface EventEligibility extends JsonObject {
  can_apply?: boolean;
  reason?: string;
  score?: number;
  cutoff_score?: number;
}

export interface FestivalVisual extends JsonObject {
  hero_url?: string;
  logo_url?: string;
  image_url?: string;
  accent?: string;
}

export interface FestivalAudienceTruth extends JsonObject {
  audience_label?: string;
  audience_reference?: string;
  daily_capacity?: number;
  edition_capacity?: number;
  projected_attendance?: number;
  realized_attendance?: number;
  media_reach?: number;
}

export interface FestivalIdentity extends JsonObject {
  id?: string;
  brand_id?: string;
  name?: string;
  city?: string;
  country?: string;
  visual?: FestivalVisual;
  audience_truth?: FestivalAudienceTruth;
}

export interface EventDiscovery extends JsonObject {
  featured?: boolean;
  source?: string;
  audience_reference?: number;
  audience_label?: string;
}

export interface EventScheduleEntry extends JsonObject {
  artist_id?: string;
  artist_key?: string;
  artist_name?: string;
  artist_type?: string;
  npc_id?: string;
  billing?: string;
  billing_order?: number;
  stage_id?: string;
  stage_name?: string;
  stage_color?: string;
  day_index?: number;
  day_label?: string;
  week?: number;
  year?: number;
  start_time?: string;
  start_minutes?: number;
  end_time?: string;
  end_minutes?: number;
  duration_minutes?: number;
  status?: string;
  artist?: ArtistSummary;
}

export interface EventSchedule extends JsonObject {
  version?: string;
  brand_id?: string;
  year?: number;
  event_week?: number;
  entries?: EventScheduleEntry[];
  days?: JsonObject[];
  stages?: JsonObject[];
  changeover_minutes?: number;
  persistent?: boolean;
}

export interface FestivalEvent extends JsonObject {
  id: string;
  event_id?: string;
  event_type?: string;
  annual_festival?: boolean;
  name?: string;
  city?: string;
  festival_city?: string;
  market?: string;
  venue_name?: string;
  status?: EventStatus;
  status_label?: string;
  tier?: number;
  prestige?: number;
  event_week?: number;
  year?: number;
  invite_only?: boolean;
  discovery?: EventDiscovery;
  eligibility?: EventEligibility;
  festival?: FestivalIdentity;
  festival_brand?: FestivalIdentity;
  festival_brand_id?: string;
  brand_id?: string;
  visual?: FestivalVisual;
  audience_truth?: FestivalAudienceTruth;
  schedule?: EventSchedule;
  lineup?: EventScheduleEntry[];
  location?: string;
  billing?: string;
  guarantee?: number;
  application_deadline_week?: number;
  production_cost?: number;
  projected_attendance?: number;
  participation_contract?: FestivalBookingContract;
  booking_contract?: FestivalBookingContract;
  negotiation_contract?: FestivalContractTerms;
  original_contract_offer?: FestivalContractTerms;
}

export interface EventsOverviewResponse extends JsonObject {
  week?: number;
  year?: number;
  available?: FestivalEvent[];
  applications?: FestivalEvent[];
  offers?: FestivalEvent[];
  scheduled?: FestivalEvent[];
  history?: FestivalEvent[];
}

export interface FestivalCounterPayload extends JsonObject {
  guarantee?: number;
  billing?: string;
  merchandising_percent?: number;
  deposit_percent?: number;
  cancellation_penalty_percent?: number;
  artist_cancellation_penalty_percent?: number;
  travel_support?: string;
  production_support?: string;
  exclusivity_days?: number;
  brand_activation?: boolean;
}

export interface FestivalContractTerms extends FestivalCounterPayload {
  status?: string;
  acceptance_chance?: number;
  acceptance_pressure_score?: number;
  acceptance_pressure_label?: string;
  deadline_week?: number;
  application_deadline_week?: number;
}


export interface FestivalFinancials extends JsonObject {
  gross_guarantee?: number;
  player_production_commitment?: number;
  production_cost?: number;
  estimated_net_after_production?: number;
  deposit_percent?: number;
  settlement_percent?: number;
  production_support?: boolean;
  travel_support?: boolean;
}

export interface FestivalBookingContract extends JsonObject {
  available?: boolean;
  review_required?: boolean;
  can_negotiate?: boolean;
  offer_expires_week?: number;
  signed?: boolean;
  signed_at?: string;
  version?: string;
  terms?: FestivalContractTerms;
  financials?: FestivalFinancials;
  original_contract_offer?: FestivalContractTerms;
  canonical_preview?: JsonObject;
  cancellation?: JsonObject;
  negotiation?: JsonObject;
  negotiation_access?: JsonObject;
  history?: JsonObject[];
  document?: JsonObject;
}

export interface PlayerFestivalBooking extends JsonObject {
  participation_contract?: FestivalBookingContract;
  booking_contract?: FestivalBookingContract;
}

export interface FestivalDetailResponse extends FestivalEvent {
  event?: FestivalEvent;
  booking_contract?: FestivalBookingContract;
  negotiation_contract?: FestivalContractTerms;
  contract?: FestivalBookingContract;
  player_booking?: PlayerFestivalBooking;
  reward_preview?: JsonObject;
  edition_history?: JsonObject[];
  player_festival_history?: JsonObject[];
  relationship_snapshot?: JsonObject;
  institutional_info?: JsonObject;
  institutional_history?: JsonObject;
  official_media?: JsonObject;
}
