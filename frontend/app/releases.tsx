import { useCallback, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { Card, PrimaryButton, Tag, CoverImg } from "@/src/ui";

const FILTERS = ["All", "Albums", "EPs", "Singles", "Drafts", "Scheduled", "Vault"];

export default function ReleasesScreen() {
  const router = useRouter();
  const [releases, setReleases] = useState<any[]>([]);
  const [songs, setSongs] = useState<any[]>([]);
  const [filter, setFilter] = useState("All");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    const id = await getArtistId();
    if (!id) return;
    setLoading(true);
    const [rs, sg] = await Promise.all([api.listReleases(id), api.listSongs(id)]);
    setReleases(rs); setSongs(sg);
    setLoading(false);
  };

  useFocusEffect(useCallback(() => { load(); }, []));

  const vaultSongs = songs.filter((sg) => sg.stage === "recorded" && (sg.release_history || []).length === 0);

  // group by year
  const byYear: Record<string, any[]> = {};
  releases.forEach((r) => {
    if (filter === "Albums" && r.release_type !== "album") return;
    if (filter === "EPs" && r.release_type !== "ep") return;
    if (filter === "Singles" && r.release_type !== "single") return;
    if (filter === "Drafts" && r.status !== "draft") return;
    if (filter === "Scheduled" && r.status !== "scheduled") return;
    if (filter === "Vault") return;
    const y = (r.release_date || "").slice(0, 4) || "2026";
    if (!byYear[y]) byYear[y] = [];
    byYear[y].push(r);
  });
  const years = Object.keys(byYear).sort().reverse();

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <View style={s.header}>
        <Pressable testID="releases-back" onPress={() => router.back()} style={s.iconBtn}>
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <Text style={s.title}>Releases</Text>
        <Pressable testID="new-release-btn" onPress={() => router.push("/release-wizard")} style={[s.iconBtn, { backgroundColor: colors.cyan }]}>
          <Ionicons name="add" size={22} color="#000" />
        </Pressable>
      </View>

      <FlatList
        data={FILTERS}
        horizontal
        showsHorizontalScrollIndicator={false}
        keyExtractor={(x) => x}
        contentContainerStyle={{ gap: 8, paddingHorizontal: spacing.lg }}
        style={{ flexGrow: 0, maxHeight: 56, paddingVertical: 10 }}
        renderItem={({ item }) => (
          <Pressable testID={`filter-${item}`} onPress={() => setFilter(item)} style={[s.filter, filter === item && s.filterActive]}>
            <Text style={[s.filterT, filter === item && { color: colors.cyan, fontWeight: "700" }]}>{item}</Text>
          </Pressable>
        )}
      />

      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}>
        {loading && <ActivityIndicator color={colors.cyan} />}

        {filter === "Vault" ? (
          <>
            <Text style={s.year}>VAULT</Text>
            <Text style={s.empty}>{vaultSongs.length === 0 ? "Vault vazio. Grave músicas no Studio." : `${vaultSongs.length} faixas prontas para lançar`}</Text>
            {vaultSongs.map((sg) => (
              <Card key={sg.id} style={{ marginBottom: 10, flexDirection: "row", alignItems: "center", gap: 12 }}>
                <CoverImg title={sg.title} size={56} color={colors.purple} />
                <View style={{ flex: 1 }}>
                  <Text style={s.relTitle}>{sg.title}</Text>
                  <Text style={s.relMeta}>{sg.genre} · Qualidade {sg.final_quality}</Text>
                </View>
                <Tag color={colors.cyan}>RECORDED</Tag>
              </Card>
            ))}
          </>
        ) : releases.length === 0 ? (
          <View style={{ alignItems: "center", padding: spacing.xl, marginTop: 40 }}>
            <Ionicons name="musical-notes" size={64} color={colors.textMute} />
            <Text style={s.empty}>Sem releases. Toque + para lançar o primeiro.</Text>
            <PrimaryButton testID="empty-new-release" title="Criar Release" icon="add" onPress={() => router.push("/release-wizard")} style={{ marginTop: 20 }} />
          </View>
        ) : (
          years.map((y) => (
            <View key={y}>
              <Text style={s.year}>{y}</Text>
              {byYear[y].map((r) => <ReleaseCard key={r.id} r={r} onPress={() => router.push(`/release-detail?id=${r.id}`)} />)}
            </View>
          ))
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function ReleaseCard({ r, onPress }: any) {
  const isAlbum = r.release_type === "album";
  const isEP = r.release_type === "ep";
  const size = isAlbum ? 100 : isEP ? 80 : 64;
  const status = r.status;
  const statusColor = status === "released" ? colors.green : status === "scheduled" ? colors.yellow : colors.textMute;

  return (
    <Pressable testID={`release-card-${r.id}`} onPress={onPress} style={({ pressed }) => [s.relCard, isAlbum && s.relCardLarge, { opacity: pressed ? 0.85 : 1 }]}>
      <CoverImg b64={r.cover_b64} color={r.cover_color} size={size} title={r.title} />
      <View style={{ flex: 1 }}>
        <View style={{ flexDirection: "row", gap: 6, marginBottom: 4 }}>
          <Tag color={isAlbum ? colors.pink : isEP ? colors.purple : colors.cyan}>{r.release_type.toUpperCase()}</Tag>
          <Tag color={statusColor}>{status.toUpperCase()}</Tag>
        </View>
        <Text style={[s.relTitle, isAlbum && { fontSize: 18 }]} numberOfLines={1}>{r.title}</Text>
        <Text style={s.relMeta}>{r.tracks?.length || 0} faixa{(r.tracks?.length || 0) !== 1 ? "s" : ""} · {r.genre}</Text>
        {r.status === "released" && (
          <View style={{ flexDirection: "row", gap: 12, marginTop: 6 }}>
            <Text style={s.relStat}>▶ {fmt.num(r.total_streams)}</Text>
            <Text style={s.relStat}>💰 {fmt.money(r.revenue)}</Text>
          </View>
        )}
      </View>
      <Ionicons name="chevron-forward" size={18} color={colors.textMute} />
    </Pressable>
  );
}

const s = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lg, paddingBottom: spacing.sm },
  iconBtn: { width: 38, height: 38, borderRadius: 19, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  title: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 22 },
  filter: { paddingHorizontal: 14, height: 36, borderRadius: 18, backgroundColor: colors.bg2, justifyContent: "center", borderWidth: 1, borderColor: colors.border, flexShrink: 0 },
  filterActive: { backgroundColor: colors.cyan + "22", borderColor: colors.cyan },
  filterT: { color: colors.textDim, fontFamily: font.body, fontSize: 12 },
  year: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", letterSpacing: 2, fontSize: 12, marginTop: spacing.lg, marginBottom: spacing.md },
  relCard: { flexDirection: "row", alignItems: "center", gap: 12, padding: 12, backgroundColor: colors.bg2, borderRadius: radius.lg, marginBottom: 10, borderWidth: 1, borderColor: colors.border },
  relCardLarge: { padding: 14, borderColor: colors.pink + "55" },
  relTitle: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 15 },
  relMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  relStat: { color: colors.textDim, fontFamily: font.display, fontWeight: "600", fontSize: 11 },
  empty: { color: colors.textMute, marginTop: 12, fontStyle: "italic", textAlign: "center" },
});
