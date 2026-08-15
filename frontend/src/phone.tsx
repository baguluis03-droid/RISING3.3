
import { View, Text, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { font } from "./theme";

/**
 * iOS-style status bar with a centered Dynamic Island.
 * Layout:
 *   [HH:MM]        [⚫⚫⚫⚫⚫⚫ DYNAMIC ISLAND ⚫⚫⚫⚫⚫⚫]        [signal · wifi · battery]
 */
export function PhoneStatusBar({
  tint = "#FFFFFF",
  dateLabel,
  week,
}: {
  tint?: string;
  dateLabel?: string;
  week?: number;
}) {
  const now = new Date();
  const h = String(now.getHours()).padStart(2, "0");
  const m = String(now.getMinutes()).padStart(2, "0");

  // Compact label for inside the Dynamic Island
  const islandLabel =
    week && dateLabel
      ? `SEM ${week}`
      : dateLabel
      ? dateLabel.slice(5) // "01-05" if "2026-01-05"
      : "";

  return (
    <View style={s.wrap} testID="phone-status-bar">
      {/* Left: time */}
      <View style={s.side}>
        <Text style={[s.time, { color: tint }]} testID="phone-status-time">
          {h}:{m}
        </Text>
      </View>

      {/* Center: Dynamic Island */}
      <View style={s.center}>
        <View style={s.island} testID="dynamic-island">
          <View style={s.islandDot} />
          {islandLabel ? <Text style={s.islandTxt}>{islandLabel}</Text> : null}
        </View>
      </View>

      {/* Right: signal · wifi · battery */}
      <View style={s.side}>
        <View style={s.signal}>
          <View style={[s.sigDot, { backgroundColor: tint, height: 3 }]} />
          <View style={[s.sigDot, { backgroundColor: tint, height: 5 }]} />
          <View style={[s.sigDot, { backgroundColor: tint, height: 7 }]} />
          <View style={[s.sigDot, { backgroundColor: tint, height: 9 }]} />
        </View>
        <Ionicons name="wifi" size={15} color={tint} style={{ marginLeft: 5 }} />
        <View style={[s.batt, { borderColor: tint }]}>
          <View style={[s.battFill, { backgroundColor: tint }]} />
        </View>
        <View style={[s.battNub, { backgroundColor: tint }]} />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 22,
    height: 44, // bigger to fit the Dynamic Island
  },
  side: {
    flexDirection: "row",
    alignItems: "center",
    minWidth: 78,
    gap: 4,
  },
  time: {
    fontFamily: font.display,
    fontWeight: "700",
    fontSize: 15,
    letterSpacing: -0.2,
  },

  // ── Dynamic Island ──
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  island: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#000000",
    height: 32,
    minWidth: 110,
    paddingHorizontal: 14,
    borderRadius: 18,
    gap: 8,
  },
  islandDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: "#FF453A",
  },
  islandTxt: {
    color: "#FFFFFF",
    fontFamily: font.display,
    fontWeight: "700",
    fontSize: 11,
    letterSpacing: 1.2,
  },

  // ── Signal / Wi-Fi / Battery ──
  signal: { flexDirection: "row", alignItems: "flex-end", gap: 1.5, height: 10 },
  sigDot: { width: 3, borderRadius: 1 },
  batt: {
    width: 26,
    height: 12,
    borderWidth: 1.2,
    borderRadius: 3.5,
    padding: 1.2,
    marginLeft: 5,
    justifyContent: "center",
  },
  battFill: { height: "100%", width: "88%", borderRadius: 1.2 },
  battNub: {
    width: 1.6,
    height: 5,
    borderRadius: 1,
    marginLeft: 1,
  },
});
