import { Platform, StyleSheet, View } from "react-native";
import { BlurView } from "expo-blur";
import { GlassView, isGlassEffectAPIAvailable, isLiquidGlassAvailable } from "expo-glass-effect";
import { LinearGradient } from "expo-linear-gradient";

function alpha(hex: string, opacity: number) {
  const value = String(hex || "#7B3CFF").trim();
  if (/^#[0-9a-f]{6}$/i.test(value)) {
    const a = Math.max(0, Math.min(255, Math.round(opacity * 255))).toString(16).padStart(2, "0");
    return `${value}${a}`;
  }
  return value;
}

function canUseNativeLiquidGlass() {
  if (Platform.OS !== "ios") return false;
  try {
    return Boolean(isLiquidGlassAvailable() && isGlassEffectAPIAvailable());
  } catch {
    return false;
  }
}

/**
 * F6 Home glass material.
 *
 * F6D3.2 uses Apple's real iOS 26 Liquid Glass when the runtime exposes the
 * native API (Expo SDK 54 `expo-glass-effect` / UIVisualEffectView). The
 * handcrafted material is now a compatibility fallback for older iOS,
 * Android and web instead of pretending to be the primary glass engine.
 *
 * Important optical rule: no opaque dark slab and no hard reflection band.
 * The scene must remain visibly alive behind the material. Neon is limited to
 * edge refraction and a very soft color pickup so the native glass can do the
 * lensing/specular work itself.
 */
export function HomeLiquidGlassBackdrop({
  accent = "#7B3CFF",
  radius = 20,
  intensity = 72,
  variant = "card",
}: {
  accent?: string;
  radius?: number;
  intensity?: number;
  variant?: "card" | "control" | "dock";
}) {
  const nativeGlass = canUseNativeLiquidGlass();
  const isDock = variant === "dock";
  const isControl = variant === "control";

  // Clear is deliberately used for broad Home surfaces. It lets the stage
  // remain visible through the material instead of turning cards into smoke.
  const nativeStyle: "clear" | "regular" = isControl ? "regular" : "clear";
  const nativeTint = alpha(accent, isControl ? 0.075 : isDock ? 0.040 : 0.052);

  // Compatibility fallback: noticeably lighter than the old F6D3.1 pass.
  const fallbackBlur = Platform.OS === "ios" ? Math.max(42, intensity - 20) : Math.max(30, intensity - 30);
  const fallbackFill = isControl
    ? "rgba(11,9,22,0.045)"
    : isDock
      ? "rgba(7,6,13,0.024)"
      : "rgba(8,7,16,0.030)";

  const reflectionTop = nativeGlass ? 0.060 : 0.115;
  const reflectionMid = nativeGlass ? 0.022 : 0.048;
  const rimWhite = nativeGlass ? 0.15 : 0.19;
  const accentRim = nativeGlass ? (isDock ? 0.075 : 0.095) : (isDock ? 0.11 : 0.14);

  return (
    <View
      style={[StyleSheet.absoluteFillObject, { borderRadius: radius, overflow: "hidden", pointerEvents: "none" }]}
    >
      {nativeGlass ? (
        <GlassView
          glassEffectStyle={nativeStyle}
          tintColor={nativeTint}
          style={[StyleSheet.absoluteFillObject, { borderRadius: radius }]}
        />
      ) : (
        <>
          <BlurView intensity={fallbackBlur} tint="dark" style={StyleSheet.absoluteFillObject} />
          <View style={[StyleSheet.absoluteFillObject, { backgroundColor: fallbackFill }]} />
        </>
      )}

      {/* Ambient neon pickup: color is refracted, never painted as a slab. */}
      <LinearGradient
        colors={[
          "rgba(255,255,255,0.032)",
          alpha(accent, nativeGlass ? 0.032 : 0.060),
          "rgba(255,255,255,0.006)",
          alpha(accent, nativeGlass ? 0.016 : 0.032),
        ]}
        locations={[0, 0.30, 0.66, 1]}
        start={{ x: 0.03, y: 0.02 }}
        end={{ x: 0.98, y: 0.98 }}
        style={StyleSheet.absoluteFillObject}
      />

      {/*
       * iOS-like specular falloff. The highlight starts at the upper glass
       * edge and continuously dissolves all the way down; there is no middle
       * stripe and therefore no visible horizontal cutoff.
       */}
      <LinearGradient
        colors={[
          `rgba(255,255,255,${reflectionTop})`,
          `rgba(255,255,255,${reflectionMid})`,
          "rgba(255,255,255,0.008)",
          "rgba(255,255,255,0)",
        ]}
        locations={[0, 0.24, 0.58, 1]}
        start={{ x: 0.10, y: 0 }}
        end={{ x: 0.76, y: 1 }}
        style={styles.fullHeightReflection}
      />

      {/* Curved side refraction gives the glass edge optical thickness. */}
      <LinearGradient
        colors={[
          `rgba(255,255,255,${nativeGlass ? 0.075 : 0.105})`,
          "rgba(255,255,255,0.006)",
          "rgba(255,255,255,0)",
          alpha(accent, nativeGlass ? 0.035 : 0.060),
        ]}
        locations={[0, 0.18, 0.64, 1]}
        start={{ x: 0, y: 0.28 }}
        end={{ x: 1, y: 0.72 }}
        style={StyleSheet.absoluteFillObject}
      />

      {/* Optical rims stay thin; they enhance the native lens instead of replacing it. */}
      <View style={[styles.outerRim, { borderRadius: radius, borderColor: `rgba(255,255,255,${rimWhite})` }]} />
      <View
        style={[
          styles.innerRim,
          {
            borderRadius: Math.max(1, radius - 3),
            borderColor: alpha(accent, accentRim),
          },
        ]}
      />
      <View style={[styles.topSpecular, { left: radius * 0.95, right: radius * 0.95, opacity: nativeGlass ? 0.70 : 0.86 }]} />
      <View style={[styles.bottomRefraction, { left: radius * 1.1, right: radius * 1.1, backgroundColor: alpha(accent, nativeGlass ? 0.050 : 0.085) }]} />
      <View style={[styles.caustic, { backgroundColor: `rgba(255,255,255,${nativeGlass ? 0.040 : 0.065})` }]} />
    </View>
  );
}

const styles = StyleSheet.create({
  fullHeightReflection: { ...StyleSheet.absoluteFillObject },
  outerRim: {
    ...StyleSheet.absoluteFillObject,
    borderWidth: StyleSheet.hairlineWidth,
  },
  innerRim: {
    position: "absolute",
    top: 2,
    left: 2,
    right: 2,
    bottom: 2,
    borderWidth: StyleSheet.hairlineWidth,
  },
  topSpecular: {
    position: "absolute",
    top: 1,
    height: StyleSheet.hairlineWidth,
    borderRadius: 99,
    backgroundColor: "rgba(255,255,255,0.62)",
  },
  bottomRefraction: {
    position: "absolute",
    bottom: 1,
    height: StyleSheet.hairlineWidth,
    borderRadius: 99,
  },
  caustic: {
    position: "absolute",
    top: "7%",
    right: "9%",
    width: "18%",
    height: StyleSheet.hairlineWidth,
    borderRadius: 99,
    transform: [{ rotate: "-8deg" }],
  },
});
