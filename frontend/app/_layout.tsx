import { Stack, usePathname, useRouter } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect, useState } from "react";
import { StatusBar } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useIconFonts } from "@/src/hooks/use-icon-fonts";

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const [loaded, error] = useIconFonts();
  const [bootstrapChecked, setBootstrapChecked] = useState(false);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    let alive = true;
    api.bootstrapStatus()
      .then((status) => {
        if (!alive) return;
        if ((!status?.ready || !status?.can_create_save) && pathname !== "/bootstrap") {
          router.replace("/bootstrap");
        }
      })
      .catch(() => {
        if (alive && pathname !== "/bootstrap") router.replace("/bootstrap");
      })
      .finally(() => {
        if (alive) setBootstrapChecked(true);
      });
    return () => { alive = false; };
    // This is deliberately a once-per-app-session gate. Normal navigation
    // must not re-check bootstrap or reintroduce the global loading waterfall.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if ((loaded || error) && bootstrapChecked) SplashScreen.hideAsync();
  }, [loaded, error, bootstrapChecked]);
  // Mount the Stack before any redirect so Expo Router has a navigation tree.
  // The native splash remains visible until the one-time gate finishes.
  if (!loaded && !error) return null;
  return (
    <SafeAreaProvider>
      <StatusBar barStyle="light-content" backgroundColor="#09070F" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: "#09070F" } }} />
    </SafeAreaProvider>
  );
}
