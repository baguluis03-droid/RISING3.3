import { useCallback, useState } from "react";
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";

import { api, clearArtistId, getArtistId } from "@/src/api";
import { colors, font, radius, spacing } from "@/src/theme";
import { APP_BUILD_LABEL, APP_VERSION } from "@/src/version";

export default function SettingsScreen() {
  const router = useRouter();
  const [data, setData] = useState<any | null>(null);
  const [resetting, setResetting] = useState(false);

  const load = useCallback(async () => {
    const artistId = await getArtistId();
    if (!artistId) {
      router.replace("/saves");
      return;
    }
    try {
      setData(await api.getState(artistId));
    } catch (error: any) {
      if (String(error?.message || error).includes("Save not found")) {
        await clearArtistId();
        router.replace("/saves");
      }
    }
  }, [router]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const switchSave = () => router.push("/saves");

  const resetCurrentSave = () => {
    if (!data?.artist?.id || resetting) return;
    Alert.alert(
      "Resetar este save?",
      `Todo o progresso de ${data.artist.stage_name || "este artista"} será apagado. Esta ação não pode ser desfeita.`,
      [
        { text: "Cancelar", style: "cancel" },
        {
          text: "Apagar save",
          style: "destructive",
          onPress: async () => {
            setResetting(true);
            try {
              await api.resetGame(data.artist.id);
              await clearArtistId();
              router.replace("/saves");
            } catch (error: any) {
              Alert.alert("Não foi possível resetar", error?.message || "Tente novamente.");
            } finally {
              setResetting(false);
            }
          },
        },
      ],
    );
  };

  if (!data) {
    return (
      <SafeAreaView style={s.center}>
        <ActivityIndicator color={colors.cyan} />
      </SafeAreaView>
    );
  }

  const week = Number(data?.state?.week ?? data?.week ?? 0);

  return (
    <SafeAreaView style={s.safe} edges={["top"]}>
      <View style={s.header}>
        <Pressable onPress={() => router.back()} style={s.iconBtn} testID="settings-back">
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={s.eyebrow}>RISING STARS</Text>
          <Text style={s.title}>Configurações</Text>
        </View>
      </View>

      <ScrollView contentContainerStyle={s.content}>
        <View style={s.saveCard} testID="settings-current-save">
          <View style={s.saveIcon}>
            <Ionicons name="musical-notes" size={22} color={colors.cyan} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={s.saveLabel}>SAVE ATUAL</Text>
            <Text style={s.saveName} numberOfLines={1}>{data.artist.stage_name}</Text>
            <Text style={s.saveMeta}>Semana {week} · {data.artist.primary_genre || "—"}</Text>
          </View>
        </View>

        <Text style={s.sectionTitle}>EXPERIÊNCIA F6</Text>
        <Pressable style={[s.row, { borderColor: colors.purple + "55" }]} onPress={() => router.push("/(tabs)/home-preview")} testID="settings-home-preview">
          <View style={[s.rowIcon, { backgroundColor: colors.purple + "18" }]}>
            <Ionicons name="sparkles-outline" size={20} color={colors.purple} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={s.rowTitle}>Prévia da nova Home</Text>
            <Text style={s.rowBody}>Validar a nova Home e usar o ícone de ferramentas para mover/ajustar elementos e exportar o JSON do layout.</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={colors.textMute} />
        </Pressable>

        <Text style={s.sectionTitle}>GERENCIAMENTO</Text>
        <Pressable style={s.row} onPress={switchSave} testID="settings-switch-save">
          <View style={[s.rowIcon, { backgroundColor: colors.cyan + "18" }]}>
            <Ionicons name="swap-horizontal" size={20} color={colors.cyan} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={s.rowTitle}>Trocar save</Text>
            <Text style={s.rowBody}>Voltar para a seleção de carreiras.</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={colors.textMute} />
        </Pressable>

        <Text style={s.sectionTitle}>DADOS DO JOGO</Text>
        <Pressable
          style={[s.row, s.dangerRow]}
          onPress={resetCurrentSave}
          disabled={resetting}
          testID="settings-reset-save"
        >
          <View style={[s.rowIcon, { backgroundColor: colors.red + "18" }]}>
            {resetting ? <ActivityIndicator size="small" color={colors.red} /> : <Ionicons name="trash-outline" size={20} color={colors.red} />}
          </View>
          <View style={{ flex: 1 }}>
            <Text style={[s.rowTitle, { color: colors.red }]}>Resetar este save</Text>
            <Text style={s.rowBody}>Apaga permanentemente esta carreira e o mundo associado.</Text>
          </View>
        </Pressable>

        <Text style={s.sectionTitle}>SOBRE</Text>
        <View style={s.aboutCard} testID="settings-version">
          <Text style={s.aboutVersion}>v{APP_VERSION}</Text>
          <Text style={s.aboutBuild}>{APP_BUILD_LABEL}</Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: spacing.lg, paddingVertical: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  iconBtn: { width: 42, height: 42, borderRadius: 21, backgroundColor: colors.bg3, alignItems: "center", justifyContent: "center" },
  eyebrow: { color: colors.cyan, fontFamily: font.display, fontSize: 9, fontWeight: "900", letterSpacing: 2 },
  title: { color: colors.text, fontFamily: font.display, fontSize: 24, fontWeight: "900", marginTop: 2 },
  content: { padding: spacing.lg, paddingBottom: 80 },
  saveCard: { flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: colors.bg2, borderRadius: radius.lg, padding: spacing.lg, borderWidth: 1, borderColor: colors.cyan + "33", marginBottom: spacing.xl },
  saveIcon: { width: 46, height: 46, borderRadius: 23, backgroundColor: colors.cyan + "18", alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.cyan + "33" },
  saveLabel: { color: colors.textMute, fontFamily: font.display, fontSize: 9, fontWeight: "900", letterSpacing: 1.5 },
  saveName: { color: colors.text, fontFamily: font.display, fontSize: 19, fontWeight: "900", marginTop: 2 },
  saveMeta: { color: colors.textDim, fontFamily: font.body, fontSize: 12, marginTop: 3 },
  sectionTitle: { color: colors.textMute, fontFamily: font.display, fontSize: 10, fontWeight: "900", letterSpacing: 1.8, marginBottom: 8, marginTop: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, padding: spacing.md, backgroundColor: colors.bg2, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, marginBottom: spacing.lg },
  dangerRow: { borderColor: colors.red + "33" },
  rowIcon: { width: 42, height: 42, borderRadius: 13, alignItems: "center", justifyContent: "center" },
  rowTitle: { color: colors.text, fontFamily: font.display, fontSize: 14, fontWeight: "800" },
  rowBody: { color: colors.textDim, fontFamily: font.body, fontSize: 12, lineHeight: 17, marginTop: 3 },
  aboutCard: { backgroundColor: colors.bg2, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.border },
  aboutVersion: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", fontSize: 14 },
  aboutBuild: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 4 },
});
