import { Platform } from "react-native";

export const POINTER_EVENTS_NONE = { pointerEvents: "none" } as const;
export const POINTER_EVENTS_BOX_NONE = { pointerEvents: "box-none" } as const;

export function platformBoxShadow(
  color: string,
  opacity: number,
  radius: number,
  offset: { width: number; height: number } = { width: 0, height: 0 },
  elevation = 0,
  webShadow?: string,
) {
  if (Platform.OS === "web") {
    const cssColor = normalizeShadowColor(color, opacity);
    return { boxShadow: webShadow || `${offset.width}px ${offset.height}px ${radius}px ${cssColor}` } as any;
  }
  return {
    shadowColor: color,
    shadowOpacity: opacity,
    shadowRadius: radius,
    shadowOffset: offset,
    elevation,
  };
}

export function platformAnimatedBoxShadow(
  color: string,
  opacity: any,
  radius: number,
  offset: { width: number; height: number } = { width: 0, height: 0 },
  elevation = 0,
  webShadow?: string,
) {
  if (Platform.OS === "web") {
    return { boxShadow: webShadow || `${offset.width}px ${offset.height}px ${radius}px ${color}` } as any;
  }
  return {
    shadowColor: color,
    shadowOpacity: opacity,
    shadowRadius: radius,
    shadowOffset: offset,
    elevation,
  };
}


export function platformImageGlow(
  color = "#FFFFFF",
  opacity = 0.34,
  blur = 18,
) {
  if (Platform.OS === "web") {
    const inner = normalizeShadowColor(color, opacity);
    const outer = normalizeShadowColor(color, opacity * 0.42);
    return {
      filter: `drop-shadow(0px 0px ${Math.max(1, Math.round(blur * 0.55))}px ${inner}) drop-shadow(0px 0px ${blur}px ${outer})`,
    } as any;
  }

  if (Platform.OS === "android") {
    return {
      filter: [
        {
          dropShadow: {
            offsetX: 0,
            offsetY: 0,
            standardDeviation: Math.max(1, blur * 0.55),
            color: normalizeShadowColor(color, opacity),
          },
        },
      ],
    } as any;
  }

  return {
    shadowColor: color,
    shadowOpacity: opacity,
    shadowRadius: blur,
    shadowOffset: { width: 0, height: 0 },
  };
}

export function platformTextShadow(
  color: string,
  radius: number,
  offset: { width: number; height: number } = { width: 0, height: 0 },
) {
  if (Platform.OS === "web") {
    return { textShadow: `${offset.width}px ${offset.height}px ${radius}px ${color}` } as any;
  }
  return {
    textShadowColor: color,
    textShadowRadius: radius,
    textShadowOffset: offset,
  };
}

function normalizeShadowColor(color: string, opacity: number): string {
  const value = String(color || "#000").trim();
  const rgba = value.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$/i);
  if (rgba) {
    const alpha = Math.max(0, Math.min(1, Number(rgba[4] ?? 1) * opacity));
    return `rgba(${rgba[1]},${rgba[2]},${rgba[3]},${alpha})`;
  }
  if (/^hsla?\(/i.test(value)) return value;
  const hex = value.replace(/^#/, "");
  if (/^[0-9a-f]{3}$/i.test(hex)) {
    const [r, g, b] = hex.split("").map((ch) => parseInt(ch + ch, 16));
    return `rgba(${r},${g},${b},${opacity})`;
  }
  if (/^[0-9a-f]{6}$/i.test(hex)) {
    const r = parseInt(hex.slice(0, 2), 16);
    const g = parseInt(hex.slice(2, 4), 16);
    const b = parseInt(hex.slice(4, 6), 16);
    return `rgba(${r},${g},${b},${opacity})`;
  }
  return value;
}
