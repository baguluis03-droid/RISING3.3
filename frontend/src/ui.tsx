import React from "react";
import { Image, View, Text, StyleSheet, Pressable, type StyleProp, type ViewProps, type ViewStyle } from "react-native";
import { colors, radius, spacing, font } from "./theme";
import { Ionicons } from "@expo/vector-icons";

export function normalizeViewChildren(children: React.ReactNode): React.ReactNode {
  // RN Web rejects primitive text nodes directly under <View>. Keep reusable
  // View-backed wrappers safe even when a dynamic caller accidentally passes
  // punctuation or a number instead of a <Text> element.
  return React.Children.map(children, (child, index) => {
    if (typeof child === "string" || typeof child === "number") {
      const label = String(child);
      return label.trim() ? <Text key={`view-text-${index}`}>{label}</Text> : null;
    }
    return child;
  });
}

export function Card({ children, style, ...props }: ViewProps & { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View {...props} style={[s.card, style]}>{normalizeViewChildren(children)}</View>;
}

export function StatChip({ icon, label, value, color = colors.cyan, testID }: {
  icon: any; label: string; value: string; color?: string; testID?: string;
}) {
  return (
    <View style={s.chip} testID={testID}>
      <View style={[s.chipIcon, { backgroundColor: color + "22" }]}>
        <Ionicons name={icon} size={18} color={color} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={s.chipLabel}>{label}</Text>
        <Text style={s.chipValue}>{value}</Text>
      </View>
    </View>
  );
}

export function PrimaryButton({ title, onPress, disabled, color = colors.cyan, icon, testID, style }: any) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      testID={testID}
      style={({ pressed }) => [
        s.btn,
        { backgroundColor: disabled ? colors.bg3 : color, opacity: pressed ? 0.85 : 1 },
        style,
      ]}
    >
      {icon ? <Ionicons name={icon} size={18} color={disabled ? colors.textMute : "#000"} style={{ marginRight: 8 }} /> : null}
      <Text style={[s.btnText, { color: disabled ? colors.textMute : "#000" }]}>{title}</Text>
    </Pressable>
  );
}

export function GhostButton({ title, onPress, icon, testID, style }: any) {
  return (
    <Pressable onPress={onPress} testID={testID} style={({ pressed }) => [s.ghost, style, { opacity: pressed ? 0.7 : 1 }]}>
      {icon ? <Ionicons name={icon} size={16} color={colors.cyan} style={{ marginRight: 6 }} /> : null}
      <Text style={s.ghostText}>{title}</Text>
    </Pressable>
  );
}

export function SectionTitle({ children, action }: any) {
  return (
    <View style={s.sectionRow}>
      <Text style={s.section}>{children}</Text>
      {normalizeViewChildren(action)}
    </View>
  );
}

function inlineText(children: any): string {
  return React.Children.toArray(children)
    .map((child) => (typeof child === "string" || typeof child === "number" ? String(child) : ""))
    .join("");
}

export function Tag({ children, color = colors.cyan, bg }: { children: any; color?: string; bg?: string }) {
  // React Native Web is strict about raw text under <View>. Some dynamic JSX
  // fragments like <Tag>+{x}-{y} ouv.</Tag> can arrive as multiple text nodes,
  // so normalize to one plain string before rendering inside <Text>.
  const label = inlineText(children);
  return (
    <View style={[s.tag, { backgroundColor: bg || color + "22", borderColor: color + "55" }]}>
      <Text style={[s.tagText, { color }]}>{label}</Text>
    </View>
  );
}

export function CoverImg({ b64, color = "#7B3CFF", size = 80, title = "" }: any) {
  if (b64) {
    // Use base64 inline data URL via Image.
    return (
      <Image
        source={{ uri: `data:image/png;base64,${b64}` }}
        style={{ width: size, height: size, borderRadius: 12 }}
      />
    );
  }
  // Placeholder gradient-like
  return (
    <View style={{ width: size, height: size, borderRadius: 12, backgroundColor: color, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <View style={{ position: "absolute", top: -20, left: -20, width: 80, height: 80, borderRadius: 40, backgroundColor: "#ffffff22" }} />
      <View style={{ position: "absolute", bottom: -25, right: -25, width: 70, height: 70, borderRadius: 35, backgroundColor: "#00000033" }} />
      <Text style={{ color: "#fff", fontFamily: font.display, fontSize: size * 0.35, fontWeight: "800" }}>
        {(title || "?").trim().charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: colors.bg2, borderRadius: radius.lg, padding: spacing.lg, borderWidth: 1, borderColor: colors.border },
  chip: { flexDirection: "row", alignItems: "center", backgroundColor: colors.bg3, borderRadius: radius.md, padding: spacing.md, gap: 10, flex: 1 },
  chipIcon: { width: 34, height: 34, borderRadius: 999, alignItems: "center", justifyContent: "center" },
  chipLabel: { color: colors.textMute, fontSize: 11, fontFamily: font.body },
  chipValue: { color: colors.text, fontSize: 16, fontFamily: font.display, fontWeight: "700" },
  btn: { borderRadius: radius.pill, paddingVertical: 14, paddingHorizontal: 22, alignItems: "center", justifyContent: "center", flexDirection: "row" },
  btnText: { fontFamily: font.display, fontWeight: "700", fontSize: 15 },
  ghost: { flexDirection: "row", alignItems: "center", paddingVertical: 8, paddingHorizontal: 12, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.cyan + "55" },
  ghostText: { color: colors.cyan, fontFamily: font.display, fontWeight: "700", fontSize: 13 },
  section: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 18 },
  sectionRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.md, marginTop: spacing.lg },
  tag: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3, borderWidth: 1 },
  tagText: { fontSize: 10, fontFamily: font.display, fontWeight: "700", letterSpacing: 0.5 },
});
