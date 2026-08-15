import { useState } from "react";
import { Platform, StyleSheet, View, type ViewStyle } from "react-native";
import { BlurView } from "expo-blur";
import { LinearGradient } from "expo-linear-gradient";
import Svg, {
  Circle,
  Defs,
  Ellipse,
  Line,
  LinearGradient as SvgLinearGradient,
  RadialGradient,
  Rect,
  Stop,
} from "react-native-svg";

/**
 * RISING STARS — DARK NEON EDGE-LIT GLASS
 * -----------------------------------------------------------------------------
 * Isolated Home-only glass material. This is intentionally NOT the shared
 * `HomeLiquidGlassBackdrop` (which still powers the tab dock and must keep its
 * behaviour). It never uses Apple Liquid Glass so iOS and Android render the
 * exact same handcrafted material.
 *
 * The card is built from several stacked layers so it reads as a real slab of
 * dark translucent glass catching neon light from the stage, instead of a
 * coloured rectangle with a neon border:
 *
 *   OUTER (not clipped)   -> NeonGlassAmbientGlow : localized soft neon haze
 *   CLIPPED SURFACE
 *     1. BlurView               real background blur (scene stays visible)
 *     2. Dark navy tint         ~85-95% of the surface stays navy-black
 *     3. Depth gradient         subtle top-light / bottom-shade (thickness)
 *     4. Internal reflections   large, soft, low-opacity accent/blue hazes
 *     5. Edge-lit border (SVG)  irregular hairline stroke + corner hotspots
 *     6. Specular hairline       tiny polished-glass highlight near the top
 */

export type NeonGlassVariant = "compact" | "large" | "control";

function withAlpha(hex: string, opacity: number): string {
  const value = String(hex || "#7C3CFF").trim();
  if (/^#[0-9a-f]{6}$/i.test(value)) {
    const a = Math.max(0, Math.min(255, Math.round(opacity * 255)))
      .toString(16)
      .padStart(2, "0");
    return `${value}${a}`;
  }
  return value;
}

const COOL = "#BFE9FF"; // bluish-white specular/highlight family

type SurfaceTuning = {
  tint: string;
  blur: number;
  edge: number;
  reflection: number;
  highlight: number;
  strokeWidth: number;
};

function tuningFor(variant: NeonGlassVariant): SurfaceTuning {
  const isIOS = Platform.OS === "ios";
  switch (variant) {
    case "large":
      return {
        tint: "rgba(7,9,22,0.50)",
        blur: isIOS ? 30 : 20,
        edge: 0.9,
        reflection: 0.85,
        highlight: 0.85,
        strokeWidth: 1.0,
      };
    case "control":
      return {
        tint: "rgba(11,9,22,0.34)",
        blur: isIOS ? 24 : 16,
        edge: 1.15,
        reflection: 0.7,
        highlight: 1.0,
        strokeWidth: 0.9,
      };
    case "compact":
    default:
      return {
        tint: "rgba(9,11,26,0.50)",
        blur: isIOS ? 34 : 22,
        edge: 1.1,
        reflection: 1.0,
        highlight: 1.0,
        strokeWidth: 1.1,
      };
  }
}

/**
 * The glass surface itself. Renders as an absolute-fill layer so it can drop
 * straight into an already-clipped container (overflow:"hidden" + borderRadius).
 */
export function NeonGlassBackdrop({
  accent = "#7C3CFF",
  radius = 18,
  variant = "compact",
  glassOpacity,
  edgeLightIntensity = 1,
  reflectionIntensity = 1,
  highlightIntensity = 1,
}: {
  accent?: string;
  radius?: number;
  variant?: NeonGlassVariant;
  glassOpacity?: number;
  edgeLightIntensity?: number;
  reflectionIntensity?: number;
  highlightIntensity?: number;
}) {
  const [size, setSize] = useState({ w: 0, h: 0 });
  const t = tuningFor(variant);
  const edge = t.edge * edgeLightIntensity;
  const refl = t.reflection * reflectionIntensity;
  const high = t.highlight * highlightIntensity;
  const sw = t.strokeWidth;

  const w = size.w;
  const h = size.h;
  const rInner = Math.max(1, radius - sw);

  return (
    <View
      onLayout={(e) => {
        const { width, height } = e.nativeEvent.layout;
        if (Math.abs(width - w) > 0.5 || Math.abs(height - h) > 0.5) {
          setSize({ w: width, h: height });
        }
      }}
      pointerEvents="none"
      style={[StyleSheet.absoluteFillObject, { borderRadius: radius, overflow: "hidden" }]}
    >
      {/* 1. Real background blur — the scene stays alive behind the glass */}
      <BlurView intensity={t.blur} tint="dark" style={StyleSheet.absoluteFillObject} />

      {/* 2. Dark navy translucent tint — most of the surface stays navy-black */}
      <View
        style={[
          StyleSheet.absoluteFillObject,
          { backgroundColor: t.tint, opacity: glassOpacity ?? 1 },
        ]}
      />

      {/* 3. Depth gradient — very subtle top-light to bottom-shade so the slab
             reads as having thickness rather than being flat */}
      <LinearGradient
        colors={[
          "rgba(255,255,255,0.05)",
          withAlpha(accent, 0.05 * refl),
          "rgba(4,6,18,0.10)",
          "rgba(2,3,12,0.28)",
        ]}
        locations={[0, 0.32, 0.72, 1]}
        start={{ x: 0.15, y: 0 }}
        end={{ x: 0.7, y: 1 }}
        style={StyleSheet.absoluteFillObject}
      />

      {w > 1 && h > 1 ? (
        <Svg width={w} height={h} style={StyleSheet.absoluteFillObject}>
          <Defs>
            {/* Internal reflection hazes */}
            <RadialGradient id="reflAccent" cx="82%" cy="12%" r="70%">
              <Stop offset="0" stopColor={accent} stopOpacity={0.20 * refl} />
              <Stop offset="0.55" stopColor={accent} stopOpacity={0.05 * refl} />
              <Stop offset="1" stopColor={accent} stopOpacity={0} />
            </RadialGradient>
            <RadialGradient id="reflCool" cx="8%" cy="92%" r="75%">
              <Stop offset="0" stopColor={COOL} stopOpacity={0.10 * refl} />
              <Stop offset="0.6" stopColor={COOL} stopOpacity={0.025 * refl} />
              <Stop offset="1" stopColor={COOL} stopOpacity={0} />
            </RadialGradient>

            {/* Irregular edge-lit stroke gradient (diagonal). Large transparent
                stretches + localized accent/white hotspots -> not a uniform
                border and not an even rainbow ring. */}
            <SvgLinearGradient id="edgeStroke" x1="0%" y1="0%" x2="100%" y2="100%">
              <Stop offset="0" stopColor={COOL} stopOpacity={0} />
              <Stop offset="0.06" stopColor={COOL} stopOpacity={0.62 * edge} />
              <Stop offset="0.14" stopColor={COOL} stopOpacity={0.05 * edge} />
              <Stop offset="0.30" stopColor={accent} stopOpacity={0.30 * edge} />
              <Stop offset="0.44" stopColor={accent} stopOpacity={0.04 * edge} />
              <Stop offset="0.58" stopColor={accent} stopOpacity={0.02 * edge} />
              <Stop offset="0.74" stopColor={accent} stopOpacity={0.10 * edge} />
              <Stop offset="0.86" stopColor={accent} stopOpacity={0.52 * edge} />
              <Stop offset="0.94" stopColor={COOL} stopOpacity={0.30 * edge} />
              <Stop offset="1" stopColor={accent} stopOpacity={0} />
            </SvgLinearGradient>

            {/* Corner hotspots where neon "hits" the glass edge harder */}
            <RadialGradient id="hotTL" cx="0%" cy="0%" r="60%">
              <Stop offset="0" stopColor={COOL} stopOpacity={0.55 * edge} />
              <Stop offset="1" stopColor={COOL} stopOpacity={0} />
            </RadialGradient>
            <RadialGradient id="hotBR" cx="100%" cy="100%" r="60%">
              <Stop offset="0" stopColor={accent} stopOpacity={0.5 * edge} />
              <Stop offset="1" stopColor={accent} stopOpacity={0} />
            </RadialGradient>
          </Defs>

          {/* Internal reflections (large + soft) */}
          <Ellipse cx={w * 0.82} cy={h * 0.1} rx={w * 0.7} ry={h * 0.6} fill="url(#reflAccent)" />
          <Ellipse cx={w * 0.08} cy={h * 0.94} rx={w * 0.7} ry={h * 0.55} fill="url(#reflCool)" />

          {/* Localized edge hotspots (kept small, never wrap the whole card) */}
          <Circle cx={0} cy={0} r={Math.max(w, h) * 0.42} fill="url(#hotTL)" />
          <Circle cx={w} cy={h} r={Math.max(w, h) * 0.42} fill="url(#hotBR)" />

          {/* The edge-lit hairline itself */}
          <Rect
            x={sw / 2}
            y={sw / 2}
            width={Math.max(0, w - sw)}
            height={Math.max(0, h - sw)}
            rx={rInner}
            ry={rInner}
            fill="none"
            stroke="url(#edgeStroke)"
            strokeWidth={sw}
          />

          {/* Faint inner occlusion at the bottom for glass thickness */}
          <Line
            x1={radius}
            y1={h - sw}
            x2={w - radius}
            y2={h - sw}
            stroke="rgba(2,3,12,0.5)"
            strokeWidth={sw}
          />
        </Svg>
      ) : null}

      {/* 6. Specular polished-glass hairline near the top (partial width) */}
      <View
        pointerEvents="none"
        style={[
          styles.specular,
          {
            left: radius * 0.9,
            right: radius * 1.9,
            opacity: 0.7 * high,
          },
        ]}
      />
    </View>
  );
}

/**
 * Localized ambient neon haze that lives OUTSIDE the clipped surface so it can
 * bleed slightly past the card edges. Not a uniform box-shadow: the glow is
 * concentrated in a couple of spots and fades elsewhere.
 */
export function NeonGlassAmbientGlow({
  accent = "#7C3CFF",
  intensity = 1,
  spread = 16,
}: {
  accent?: string;
  intensity?: number;
  spread?: number;
}) {
  const [size, setSize] = useState({ w: 0, h: 0 });
  const w = size.w;
  const h = size.h;
  return (
    <View
      onLayout={(e) => {
        const { width, height } = e.nativeEvent.layout;
        if (Math.abs(width - w) > 0.5 || Math.abs(height - h) > 0.5) {
          setSize({ w: width, h: height });
        }
      }}
      pointerEvents="none"
      style={{ position: "absolute", top: -spread, left: -spread, right: -spread, bottom: -spread }}
    >
      {w > 1 && h > 1 ? (
        <Svg width={w} height={h} style={StyleSheet.absoluteFillObject}>
          <Defs>
            <RadialGradient id="glowA" cx="26%" cy="20%" r="55%">
              <Stop offset="0" stopColor={accent} stopOpacity={0.26 * intensity} />
              <Stop offset="1" stopColor={accent} stopOpacity={0} />
            </RadialGradient>
            <RadialGradient id="glowB" cx="82%" cy="86%" r="52%">
              <Stop offset="0" stopColor={accent} stopOpacity={0.18 * intensity} />
              <Stop offset="1" stopColor={accent} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Rect x={0} y={0} width={w} height={h} fill="url(#glowA)" />
          <Rect x={0} y={0} width={w} height={h} fill="url(#glowB)" />
        </Svg>
      ) : null}
    </View>
  );
}

/**
 * Convenience wrapper: outer glow + clipped glass surface + children.
 * Ready for future reuse on other screens ONLY when explicitly requested.
 */
export function NeonGlassCard({
  children,
  style,
  contentStyle,
  accent = "#7C3CFF",
  radius = 20,
  variant = "large",
  glowIntensity = 1,
  glowSpread = 16,
  edgeLightIntensity = 1,
  reflectionIntensity = 1,
  highlightIntensity = 1,
}: {
  children?: React.ReactNode;
  style?: ViewStyle | ViewStyle[];
  contentStyle?: ViewStyle | ViewStyle[];
  accent?: string;
  radius?: number;
  variant?: NeonGlassVariant;
  glowIntensity?: number;
  glowSpread?: number;
  edgeLightIntensity?: number;
  reflectionIntensity?: number;
  highlightIntensity?: number;
}) {
  return (
    <View style={[{ borderRadius: radius }, style]}>
      <NeonGlassAmbientGlow accent={accent} intensity={glowIntensity} spread={glowSpread} />
      <View style={[{ borderRadius: radius, overflow: "hidden" }, contentStyle]}>
        <NeonGlassBackdrop
          accent={accent}
          radius={radius}
          variant={variant}
          edgeLightIntensity={edgeLightIntensity}
          reflectionIntensity={reflectionIntensity}
          highlightIntensity={highlightIntensity}
        />
        {children}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  specular: {
    position: "absolute",
    top: 1.5,
    height: StyleSheet.hairlineWidth,
    borderRadius: 99,
    backgroundColor: "rgba(232,244,255,0.75)",
  },
});
