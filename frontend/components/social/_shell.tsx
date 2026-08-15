/**
 * Shared shell components for the Social apps.
 *
 * `AppShell` — top-level layout used by every app inside /app/social/[app].tsx.
 * `BackBtn`  — chevron-back button used in every app header.
 *
 * Extracted from [app].tsx so Messages (and any future extracted app)
 * can import them without pulling the whole file.
 */
import { View, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { PhoneStatusBar } from "@/src/phone";
import { normalizeViewChildren } from "@/src/ui";

export function AppShell({ children, dateLabel, week, dark = true, headerBg }: any) {
  return (
    <View style={{ flex: 1, backgroundColor: dark ? "#05030B" : "#fff" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={{ backgroundColor: headerBg }}>
          <PhoneStatusBar tint={dark ? "#fff" : "#000"} dateLabel={dateLabel} week={week} />
        </View>
        {normalizeViewChildren(children)}
      </SafeAreaView>
    </View>
  );
}

export function BackBtn({ onPress, tint = "#fff", style }: any) {
  return (
    <Pressable testID="app-back" onPress={onPress} style={[{ width: 36, height: 36, borderRadius: 18, backgroundColor: "rgba(255,255,255,0.1)", alignItems: "center", justifyContent: "center" }, style]}>
      <Ionicons name="chevron-back" size={22} color={tint} />
    </Pressable>
  );
}
