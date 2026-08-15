import type { JsonObject, JsonValue } from "./common";

export type CanonicalMetricStatus = "canonical" | "estimated" | "unavailable";

export interface CanonicalMetric<T extends number | string | null = number | string | null> extends JsonObject {
  value: T;
  status: CanonicalMetricStatus;
  source?: string;
  unit?: string;
  reason?: string;
}

export interface CanonicalCareerTruth extends JsonObject {
  version?: string;
  artist_id?: string;
  week?: number;
  career_stage?: string;
  stage_name?: string;
  hype?: CanonicalMetric<number | null>;
  popularity?: CanonicalMetric<number | null>;
  reputation?: CanonicalMetric<number | null>;
  legacy?: CanonicalMetric<number | null>;
  fans?: CanonicalMetric<number | null>;
  monthly_listeners?: CanonicalMetric<number | null>;
  social_followers?: CanonicalMetric<number | null>;
  regional_strength?: Record<string, number>;
  metrics?: Record<string, CanonicalMetric>;
  surfaces?: Record<string, JsonValue>;
}
