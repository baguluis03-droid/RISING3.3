export type HomeLayoutTargetId =
  | "background"
  | "identity"
  | "avatar"
  | "resources"
  | "lower_cards"
  | "advance";

export type HomeLayoutTransform = {
  x: number;
  y: number;
  scale: number;
  locked: boolean;
};

export type HomeLayoutMap = Record<HomeLayoutTargetId, HomeLayoutTransform>;

export type HomeLayoutHistoryEntry = {
  at: string;
  target: HomeLayoutTargetId;
  action: "drag" | "pinch" | "nudge" | "scale" | "reset" | "lock";
  before: HomeLayoutTransform;
  after: HomeLayoutTransform;
};

export type HomeLayoutTunerState = {
  revision: 1;
  layout: HomeLayoutMap;
  history: HomeLayoutHistoryEntry[];
};

export const HOME_LAYOUT_TUNER_STORAGE_KEY = "risingstars:f6:home-layout-tuner:v2";
export const HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY = "risingstars:f6:home-layout-tuner:visibility:v2";

export const HOME_LAYOUT_TARGETS: { id: HomeLayoutTargetId; label: string }[] = [
  { id: "background", label: "Background" },
  { id: "identity", label: "Nome / Semana" },
  { id: "avatar", label: "Avatar" },
  { id: "resources", label: "Recursos" },
  { id: "lower_cards", label: "Cards inferiores" },
  { id: "advance", label: "Avançar semana" },
];

export const HOME_LAYOUT_REFERENCE_VIEWPORT = { width: 430, height: 932 } as const;

// F6D3.2: exact layout tuned by the user on iPhone 430x932 and exported by the in-game Tuner.
export const DEFAULT_HOME_LAYOUT: HomeLayoutMap = {
  background: { x: 0, y: -140, scale: 0.95, locked: false },
  identity: { x: -26, y: -10, scale: 0.8, locked: false },
  avatar: { x: 24.7, y: -88.2, scale: 1.25, locked: false },
  resources: { x: 0.7, y: -35.6, scale: 0.95, locked: false },
  lower_cards: { x: 0, y: 16, scale: 0.948, locked: false },
  advance: { x: 0, y: 10, scale: 1, locked: false },
};

export function responsiveHomeLayout(viewportWidth: number, viewportHeight: number): HomeLayoutMap {
  const sx = Math.max(0.72, Math.min(1.18, Number(viewportWidth || HOME_LAYOUT_REFERENCE_VIEWPORT.width) / HOME_LAYOUT_REFERENCE_VIEWPORT.width));
  const sy = Math.max(0.72, Math.min(1.18, Number(viewportHeight || HOME_LAYOUT_REFERENCE_VIEWPORT.height) / HOME_LAYOUT_REFERENCE_VIEWPORT.height));
  return Object.fromEntries(Object.entries(DEFAULT_HOME_LAYOUT).map(([key, value]) => [key, {
    ...value,
    x: Math.round(value.x * sx * 10) / 10,
    y: Math.round(value.y * sy * 10) / 10,
  }])) as HomeLayoutMap;
}

const TARGET_IDS = new Set(HOME_LAYOUT_TARGETS.map((target) => target.id));

export function clampLayoutScale(value: number) {
  if (!Number.isFinite(value)) return 1;
  return Math.max(0.45, Math.min(1.8, Math.round(value * 1000) / 1000));
}

export function sanitizeLayoutTransform(value: Partial<HomeLayoutTransform> | null | undefined): HomeLayoutTransform {
  return {
    x: Number.isFinite(Number(value?.x)) ? Math.round(Number(value?.x) * 10) / 10 : 0,
    y: Number.isFinite(Number(value?.y)) ? Math.round(Number(value?.y) * 10) / 10 : 0,
    scale: clampLayoutScale(Number(value?.scale ?? 1)),
    locked: Boolean(value?.locked),
  };
}

export function sanitizeHomeLayout(value: unknown): HomeLayoutMap {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const next = { ...DEFAULT_HOME_LAYOUT } as HomeLayoutMap;
  for (const target of HOME_LAYOUT_TARGETS) {
    const raw = input[target.id];
    next[target.id] = sanitizeLayoutTransform(raw && typeof raw === "object" ? raw as Partial<HomeLayoutTransform> : undefined);
  }
  return next;
}

export function sanitizeTunerState(value: unknown): HomeLayoutTunerState {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const rawHistory = Array.isArray(input.history) ? input.history : [];
  const history: HomeLayoutHistoryEntry[] = rawHistory
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .filter((entry) => TARGET_IDS.has(String(entry.target) as HomeLayoutTargetId))
    .slice(-250)
    .map((entry) => ({
      at: String(entry.at || new Date().toISOString()),
      target: String(entry.target) as HomeLayoutTargetId,
      action: (["drag", "pinch", "nudge", "scale", "reset", "lock"].includes(String(entry.action)) ? String(entry.action) : "drag") as HomeLayoutHistoryEntry["action"],
      before: sanitizeLayoutTransform(entry.before && typeof entry.before === "object" ? entry.before as Partial<HomeLayoutTransform> : undefined),
      after: sanitizeLayoutTransform(entry.after && typeof entry.after === "object" ? entry.after as Partial<HomeLayoutTransform> : undefined),
    }));
  return { revision: 1, layout: sanitizeHomeLayout(input.layout), history };
}

export function transformStyle(transform: HomeLayoutTransform) {
  return {
    transform: [
      { translateX: transform.x },
      { translateY: transform.y },
      { scale: transform.scale },
    ],
  } as const;
}
