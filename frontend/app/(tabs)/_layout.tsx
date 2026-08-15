import { Tabs, usePathname } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, font } from "@/src/theme";
import { HomeLiquidGlassBackdrop } from "@/components/ui/HomeLiquidGlass";
import { platformBoxShadow } from "@/src/utils/platformStyles";

const ICONS: Record<string, [any, any]> = {
  home: ["home", "home-outline"],
  studio: ["mic", "mic-outline"],
  career: ["star", "star-outline"],
  social: ["apps", "apps-outline"],
  finances: ["wallet", "wallet-outline"],
};

export default function TabsLayout() {
  const pathname = usePathname();
  const insets = useSafeAreaInsets();
  const previewIsHome = pathname.includes("home-preview");
  return (
    <Tabs
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarActiveTintColor: colors.cyan,
        tabBarInactiveTintColor: colors.textMute,
        tabBarLabelStyle: { fontFamily: font.display, fontWeight: "700", fontSize: 11 },
        tabBarLabel: ({ focused, color }) => {
          const effectiveFocused = focused || (route.name === "home" && previewIsHome);
          const label = route.name === "career" ? "Career" : route.name.charAt(0).toUpperCase() + route.name.slice(1);
          return <Text style={{ color: effectiveFocused ? colors.cyan : color, fontFamily: font.display, fontWeight: "700", fontSize: 11 }}>{label}</Text>;
        },
        tabBarStyle: {
          position: "absolute",
          left: 22,
          right: 22,
          bottom: Math.max(8, insets.bottom > 0 ? insets.bottom - 14 : 8),
          backgroundColor: "transparent",
          borderTopWidth: 0,
          height: 72,
          paddingBottom: 10,
          paddingTop: 8,
          borderRadius: 28,
          ...platformBoxShadow("#7C3CFF", 0.24, 18, { width: 0, height: 8 }, 0),
        },
        tabBarBackground: () => (
          <View style={dockStyles.shell}>
            <HomeLiquidGlassBackdrop accent={colors.purple} radius={30} intensity={88} variant="dock" />
          </View>
        ),
        tabBarIcon: ({ focused, color }) => {
          const effectiveFocused = focused || (route.name === "home" && previewIsHome);
          const [a, b] = ICONS[route.name] || ["help", "help-outline"];
          return <Ionicons name={effectiveFocused ? a : b} size={effectiveFocused ? 26 : 22} color={effectiveFocused ? colors.cyan : color} />;
        },
      })}
    >
      <Tabs.Screen name="home" options={{ title: "Home" }} />
      <Tabs.Screen name="studio" options={{ title: "Studio" }} />
      <Tabs.Screen name="career" options={{ title: "Career" }} />
      <Tabs.Screen name="social" options={{ title: "Social" }} />
      <Tabs.Screen name="finances" options={{ title: "Finances" }} />
      <Tabs.Screen name="home-preview" options={{ href: null }} />
    </Tabs>
  );
}


const dockStyles = StyleSheet.create({
  shell: {
    flex: 1,
    borderRadius: 30,
    overflow: "hidden",
    backgroundColor: "rgba(8,7,16,0.04)",
  },
});
