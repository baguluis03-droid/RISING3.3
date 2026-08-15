import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, ActivityIndicator, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { fmt } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";
import { BackBtn } from "@/components/social/_shell";
import { Mini } from "./shared";
import { s } from "./styles";

// =============== STREAMIFY (Spotify) ===============
export function Streamify({ aid, state, router }: any) {
  const [data, setData] = useState<any>(null);
  const [showArtist, setShowArtist] = useState(false);

  const load = useCallback(async () => {
    const [pl, an] = await Promise.all([api.worldPlaylists(aid), api.analytics(aid)]);
    setData({ playlists: pl.playlists || [], analytics: an });
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (!data) return <View style={s.center}><ActivityIndicator color="#1DB954" /></View>;

  if (showArtist) return <StreamifyForArtists data={data} state={state} onBack={() => setShowArtist(false)} router={router} />;

  const hour = new Date().getHours();
  const greet = hour < 12 ? "Bom dia" : hour < 18 ? "Boa tarde" : "Boa noite";

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <View style={s.smfHeader}>
            <BackBtn onPress={() => router.back()} />
            <Text style={s.smfGreet}>{greet}</Text>
            <Pressable testID="smf-artist-mode" onPress={() => setShowArtist(true)} style={s.smfGearBtn}>
              <Ionicons name="briefcase" size={18} color="#1DB954" />
            </Pressable>
          </View>

          {/* Quick row */}
          <View style={s.smfQuick}>
            {(data.playlists.slice(0, 6)).map((pl: any) => (
              <Pressable key={pl.id} style={s.smfQuickItem}>
                <View style={[s.smfQuickCover, { backgroundColor: pl.color }]} />
                <Text style={s.smfQuickT} numberOfLines={2}>{pl.name}</Text>
              </Pressable>
            ))}
          </View>

          {/* Made for You row */}
          <Text style={s.smfSection}>Feito para você</Text>
          <FlatList
            data={data.playlists}
            horizontal showsHorizontalScrollIndicator={false}
            keyExtractor={(x) => x.id}
            contentContainerStyle={{ paddingHorizontal: 16, gap: 14 }}
            style={{ flexGrow: 0 }}
            renderItem={({ item }) => (
              <Pressable testID={`smf-pl-${item.id}`} style={s.smfPl}>
                <View style={[s.smfPlCover, { backgroundColor: item.color }]}>
                  <View style={[s.smfPlBlob, { backgroundColor: "#000" }]} />
                  <Ionicons name="musical-notes" size={36} color="#fff" style={{ zIndex: 2 }} />
                </View>
                <Text style={s.smfPlName} numberOfLines={1}>{item.name}</Text>
                <Text style={s.smfPlDesc} numberOfLines={2}>{item.description}</Text>
              </Pressable>
            )}
          />

          {/* Charts */}
          <Text style={s.smfSection}>Top Charts</Text>
          {(data.playlists[0]?.tracks || []).slice(0, 8).map((t: any) => (
            <View key={`${t.position}-${t.title}`} style={s.smfTrack}>
              <Text style={[s.smfTrackPos, t.is_player && { color: "#1DB954" }]}>{t.position}</Text>
              <View style={[s.smfTrackArt, { backgroundColor: t.is_player ? "#1DB954" : "#444" }]}>
                <Text style={s.smfTrackArtT}>{(t.title || "?").charAt(0)}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={[s.smfTrackT, t.is_player && { color: "#1DB954" }]} numberOfLines={1}>{t.title}</Text>
                <Text style={s.smfTrackArtist} numberOfLines={1}>{t.artist}</Text>
              </View>
              <Ionicons name="ellipsis-horizontal" size={18} color="#888" />
            </View>
          ))}
        </ScrollView>

        {/* Now Playing bar */}
        <View style={s.smfNowPlaying}>
          <View style={[s.smfTrackArt, { backgroundColor: "#1DB954", width: 38, height: 38 }]}>
            <Ionicons name="musical-note" size={18} color="#fff" />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={s.smfNpT} numberOfLines={1}>{data.playlists[0]?.tracks?.[0]?.title || "—"}</Text>
            <Text style={s.smfNpA} numberOfLines={1}>{data.playlists[0]?.tracks?.[0]?.artist || "—"}</Text>
          </View>
          <Ionicons name="play" size={26} color="#fff" />
        </View>
      </SafeAreaView>
    </View>
  );
}

function StreamifyForArtists({ data, state, onBack }: any) {
  const a = data.analytics || {};
  const artist = state?.artist;
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={s.smfA_Header}>
          <BackBtn onPress={onBack} />
          <View style={{ alignItems: "center" }}>
            <Text style={s.smfA_Title}>Streamify for Artists</Text>
            <Text style={s.smfA_Sub}>{artist?.stage_name}</Text>
          </View>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
          <View style={[s.smfA_Big, { backgroundColor: "#1DB954" }]}>
            <Text style={s.smfA_BigLbl}>OUVINTES MENSAIS</Text>
            <Text style={s.smfA_BigVal}>{fmt.num(artist?.monthly_listeners || 0)}</Text>
          </View>
          <View style={{ flexDirection: "row", gap: 10, marginTop: 12 }}>
            <Mini label="Streams Sem." value={fmt.num(a.weekly_streams)} color="#1DB954" />
            <Mini label="Streams Total" value={fmt.num(a.total_streams)} color="#1DB954" />
          </View>
          <Text style={s.smfA_Section}>Top Songs</Text>
          {(a.top_songs || []).map((sg: any, i: number) => (
            <View key={i} style={s.smfA_Song}>
              <Text style={s.smfA_Pos}>{i + 1}</Text>
              <View style={{ flex: 1 }}>
                <Text style={s.smfA_T}>{sg.title}</Text>
                <Text style={s.smfA_R}>{sg.release}</Text>
              </View>
              <Text style={s.smfA_S}>{fmt.num(sg.streams)}</Text>
            </View>
          ))}
          <Text style={s.smfA_Section}>Por Plataforma</Text>
          {Object.entries(a.platform_breakdown || {}).map(([p, v]: any) => (
            <View key={p} style={s.smfA_Brk}>
              <Text style={s.smfA_BrkL}>{p}</Text>
              <Text style={s.smfA_BrkV}>{fmt.num(v)}</Text>
            </View>
          ))}
          <Text style={s.smfA_Section}>Por Região</Text>
          {Object.entries(a.region_breakdown || {}).map(([reg, v]: any) => (
            <View key={reg} style={s.smfA_Brk}>
              <Text style={s.smfA_BrkL}>{reg}</Text>
              <Text style={s.smfA_BrkV}>{fmt.num(v)}</Text>
            </View>
          ))}
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}
