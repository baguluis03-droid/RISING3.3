import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, ActivityIndicator, FlatList } from "react-native";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { fmt } from "@/src/theme";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { CoverBlock, SCREEN_W } from "./shared";
import { s } from "./styles";

// =============== VIDEOTUBE (YouTube) ===============
// =============== VIDEOTUBE (YouTube) ===============
export function VideoTube({ aid, state, router }: any) {
  const [videos, setVideos] = useState<any[]>([]);
  const [cat, setCat] = useState<string>("All");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const v = await api.worldVideos(aid);
    setVideos(v.videos || []);
    setLoading(false);
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const cats = ["All", "Music", "Live", "Visualizer", "Recent"];
  const filtered = cat === "All" ? videos : cat === "Music" ? videos.filter((v) => v.category !== "ep") : cat === "Recent" ? videos.slice(0, 10) : videos;

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.vtHeader}>
        <BackBtn onPress={() => router.back()} />
        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <Ionicons name="logo-youtube" size={26} color="#FF0000" />
          <Text style={s.vtLogo}>VideoTube</Text>
        </View>
        <Ionicons name="search" size={22} color="#fff" />
      </View>
      <FlatList
        data={cats}
        horizontal
        showsHorizontalScrollIndicator={false}
        keyExtractor={(x) => x}
        contentContainerStyle={{ paddingHorizontal: 14, gap: 8, paddingVertical: 10 }}
        style={{ flexGrow: 0, maxHeight: 56 }}
        renderItem={({ item }) => (
          <Pressable testID={`vt-cat-${item}`} onPress={() => setCat(item)} style={[s.vtChip, cat === item && { backgroundColor: "#fff" }]}>
            <Text style={[s.vtChipT, cat === item && { color: "#000" }]}>{item}</Text>
          </Pressable>
        )}
      />
      <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
        {loading ? <ActivityIndicator color="#FF0000" style={{ marginTop: 40 }} /> :
          filtered.length === 0 ? <Text style={s.empty}>Sem vídeos. Lance um clipe.</Text> :
          filtered.map((v) => <VTVideo key={v.id} v={v} />)}
      </ScrollView>
    </AppShell>
  );
}
function VTVideo({ v }: any) {
  return (
    <View style={s.vtVideo}>
      <View style={{ position: "relative" }}>
        <CoverBlock b64={v.cover_b64} color={v.cover_color} size={SCREEN_W} title={v.title} />
        {/* Override since size square; use height aspect */}
        <View style={s.vtThumb}>
          <CoverBlock b64={v.cover_b64} color={v.cover_color} size={SCREEN_W} title={v.title} />
          <View style={s.vtDur}><Text style={s.vtDurT}>{v.duration}</Text></View>
        </View>
      </View>
      <View style={{ flexDirection: "row", padding: 12, gap: 10 }}>
        <View style={[s.vtChan, v.is_player && { backgroundColor: "#FF0000" }]}>
          <Text style={s.vtChanT}>{(v.channel || "?").charAt(0)}</Text>
        </View>
        <View style={{ flex: 1 }}>
          <Text style={s.vtTitle} numberOfLines={2}>{v.title}</Text>
          <Text style={s.vtMeta}>{v.channel}{v.is_player && " ✓"} · {fmt.num(v.views)} views · sem {v.week}</Text>
        </View>
        <Ionicons name="ellipsis-vertical" size={16} color="#999" />
      </View>
    </View>
  );
}
