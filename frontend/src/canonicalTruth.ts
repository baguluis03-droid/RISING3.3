import type { CanonicalMetric } from "./contracts";

export type { CanonicalCareerTruth, CanonicalMetric, CanonicalMetricStatus } from "./contracts";

export function hasCanonicalValue(metric?: CanonicalMetric | null): boolean {
  return Boolean(
    metric
    && metric.status !== "unavailable"
    && metric.value !== null
    && metric.value !== undefined,
  );
}

export function metricText(
  metric: CanonicalMetric | null | undefined,
  formatter: (value: number) => string,
  unavailable = "Indisponível",
): string {
  if (!hasCanonicalValue(metric)) return unavailable;
  const value = Number(metric?.value);
  return Number.isFinite(value) ? formatter(value) : unavailable;
}

export function metricPercent(metric?: CanonicalMetric | null): number | null {
  if (!hasCanonicalValue(metric)) return null;
  const value = Number(metric?.value);
  if (!Number.isFinite(value)) return null;
  return Math.max(0, Math.min(100, value));
}
