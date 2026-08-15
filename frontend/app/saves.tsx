import { useCallback, useState } from "react";
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, setArtistId, getArtistId } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { APP_VERSION, APP_BUILD_LABEL } from "@/src/version";

/**
 * PART 1 — Save Select.
 *
 * 3 slots. Reads /api/saves (server-side source of truth).
 * - Empty slot → opens onboarding (?slot=N) to create a career.
 * - Filled slot → sets the artist_id and routes to Home.
 *
 * Old single-save migration: AsyncStorage `rs_artist_id` already exists;
 * if the corresponding save is returned by /api/saves we keep it visible
 * and consider it Slot 1.
 */
const SLOT_COUNT = 3;

export default function Saves() {
  const router = useRouter();
  const [saves, setSaves] = useState<any[] | null>(null);
  const [currentAid, setCurrentAid] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const bootstrap = await api.bootstrapStatus();
      if (!bootstrap?.ready || !bootstrap?.can_create_save) {
        router.replace("/bootstrap");
        return;
      }
    } catch {
      router.replace("/bootstrap");
      return;
    }
    const aid = await getArtistId();
    setCurrentAid(aid);
    try {
      const res = await api.listSaves();
      setSaves(res.saves || []);
    } catch {
      setSaves([]);
    }
  }, [router]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (saves === null) {
    return (
      <SafeAreaView style={s.center}>
        <ActivityIndicator color={colors.cyan} />
      </SafeAreaView>
    );
  }

  // PART 1 — Slot ordering: the currently active save (if any) goes to Slot 1,
  // remaining saves fill 2..N. Empty slots round out the list.
  const ordered: any[] = [];
  const used = new Set<string>();
  const active = saves.find((s2) => s2.artist_id === currentAid);
  if (active) { ordered.push(active); used.add(active.artist_id); }
  for (const sv of saves) {
    if (used.has(sv.artist_id)) continue;
    if (ordered.length >= SLOT_COUNT) break;
    ordered.push(sv);
    used.add(sv.artist_id);
  }

  const slots = Array.from({ length: SLOT_COUNT }, (_, i) => ordered[i] || null);

  const openSlot = async (slot: any, idx: number) => {
    if (slot) {
      await setArtistId(slot.artist_id);
      router.replace("/(tabs)/home");
    } else {
      router.push({ pathname: "/onboarding", params: { slot: String(idx + 1) } });
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ padding: spacing.xl, paddingBottom: 120 }}>
        <Text style={s.brand}>RISING STAR</Text>
        <Text style={s.subtitle}>music mogul</Text>
        <View style={s.versionPill} testID="app-version-pill">
          <Ionicons name="sparkles" size={12} color={colors.cyan} />
          <Text style={s.versionText}>v{APP_VERSION}</Text>
        </View>
        <Text style={s.versionSub} numberOfLines={1}>{APP_BUILD_LABEL}</Text>
        <Text style={s.h1}>Suas carreiras</Text>
        <Text style={s.h2}>
          Cada slot guarda um artista, uma cronologia e um mundo de 230 NPCs próprio.
        </Text>

        {slots.map((sv, i) => (
          <Pressable
            key={i}
            testID={`save-slot-${i + 1}`}
            onPress={() => openSlot(sv, i)}
            style={[s.slot, !sv && s.slotEmpty]}
          >
            <View style={s.slotHeader}>
              <Text style={s.slotIdx}>SLOT {i + 1}</Text>
              {sv ? (
                <View style={s.slotBadge}>
                  <Ionicons name="play-circle" size={14} color={colors.cyan} />
                  <Text style={s.slotBadgeT}>Continuar</Text>
                </View>
              ) : (
                <View style={[s.slotBadge, { backgroundColor: colors.pink + "22", borderColor: colors.pink }]}>
                  <Ionicons name="add" size={14} color={colors.pink} />
                  <Text style={[s.slotBadgeT, { color: colors.pink }]}>Nova carreira</Text>
                </View>
              )}
            </View>

            {sv ? (
              <>
                <Text style={s.slotName} numberOfLines={1}>{sv.stage_name}</Text>
                <Text style={s.slotMeta}>
                  {(sv.primary_genre || "—")} · {sv.home_market || "—"}
                </Text>
                <View style={s.slotRow}>
                  <Mini icon="calendar" label="Semana" value={`${sv.week}`} />
                  <Mini icon="cash" label="Caixa" value={fmt.money(sv.money)} />
                  <Mini icon="headset" label="Ouvintes" value={fmt.num(sv.monthly_listeners || 0)} />
                </View>
                {sv.fictional_date && (
                  <Text style={s.slotDate}>{sv.fictional_date}</Text>
                )}
              </>
            ) : (
              <>
                <Text style={s.slotEmptyTitle}>Sem carreira</Text>
                <Text style={s.slotEmptyMeta}>
                  Toque para criar seu artista. Começa do zero: 0 ouvintes, 0 fama.
                </Text>
              </>
            )}
          </Pressable>
        ))}

        {saves.length > SLOT_COUNT && (
          <Text style={s.warn} testID="saves-overflow-note">
            Existem mais saves do que slots visíveis ({saves.length}). Mostrando os {SLOT_COUNT} mais recentes/ativos.
          </Text>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function Mini({ icon, label, value }: { icon: any; label: string; value: string }) {
  return (
    <View style={s.mini}>
      <Ionicons name={icon} size={12} color={colors.textMute} />
      <View>
        <Text style={s.miniLabel}>{label}</Text>
        <Text style={s.miniValue} numberOfLines={1}>{value}</Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  brand: { color: colors.cyan, fontFamily: font.display, fontSize: 26, fontWeight: "900", letterSpacing: 2 },
  subtitle: { color: colors.pink, fontFamily: font.display, fontSize: 12, letterSpacing: 6, marginBottom: spacing.sm, textTransform: "uppercase" },
  versionPill: { alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: colors.cyan + "18", borderWidth: 1, borderColor: colors.cyan + "55", marginBottom: 6 },
  versionText: { color: colors.cyan, fontFamily: font.display, fontSize: 11, fontWeight: "900", letterSpacing: 1 },
  versionSub: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginBottom: spacing.md },
  h1: { color: colors.text, fontFamily: font.display, fontSize: 26, fontWeight: "800", marginTop: spacing.md },
  h2: { color: colors.textDim, fontFamily: font.body, fontSize: 13, marginTop: 4, marginBottom: spacing.xl, lineHeight: 18 },
  slot: { backgroundColor: colors.bg2, borderRadius: radius.lg, padding: spacing.lg, marginBottom: spacing.md, borderWidth: 1, borderColor: colors.border, gap: 8 },
  slotEmpty: { borderStyle: "dashed", borderColor: colors.border, backgroundColor: colors.bg2 + "88" },
  slotHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  slotIdx: { color: colors.textMute, fontFamily: font.display, fontSize: 11, letterSpacing: 2, fontWeight: "800" },
  slotBadge: { flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: colors.cyan + "22", borderWidth: 1, borderColor: colors.cyan },
  slotBadgeT: { color: colors.cyan, fontFamily: font.display, fontSize: 11, fontWeight: "800" },
  slotName: { color: colors.text, fontFamily: font.display, fontSize: 22, fontWeight: "800" },
  slotMeta: { color: colors.textDim, fontFamily: font.body, fontSize: 12 },
  slotEmptyTitle: { color: colors.textDim, fontFamily: font.display, fontSize: 18, fontWeight: "700", marginTop: 4 },
  slotEmptyMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 4 },
  slotRow: { flexDirection: "row", gap: 10, marginTop: 8 },
  mini: { flex: 1, flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.bg3, borderRadius: radius.sm, padding: 8 },
  miniLabel: { color: colors.textMute, fontFamily: font.body, fontSize: 10 },
  miniValue: { color: colors.text, fontFamily: font.display, fontSize: 12, fontWeight: "700" },
  slotDate: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 6, fontStyle: "italic" },
  warn: { color: colors.yellow, fontFamily: font.body, fontSize: 11, marginTop: spacing.md, textAlign: "center" },
});
