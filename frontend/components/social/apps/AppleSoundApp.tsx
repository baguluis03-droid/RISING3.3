import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { PhoneStatusBar } from "@/src/phone";
import { BackBtn } from "@/components/social/_shell";
import { Mini } from "./shared";
import { s } from "./styles";

// =============== APPLE SOUND (Apple Music) ===============
export function AppleSound({ aid, state, router }: any) {
  const [data, setData] = useState<any>(null);
  const [proMode, setProMode] = useState(false);
  const load = useCallback(async () => {
    const [playlists, truth] = await Promise.all([api.worldPlaylists(aid), api.frontendTruth(aid)]);
    setData({ playlists: playlists?.playlists || [], truth });
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!data) return <View style={s.center}><ActivityIndicator color="#FA243C" /></View>;

  if (proMode) {
    const metrics = data.truth.platforms?.apple_sound || {};
    const audience = data.truth.audience || {};
    return (
      <View style={{ flex: 1, backgroundColor: "#1C0007" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={s.smfA_Header}>
            <BackBtn onPress={() => setProMode(false)} />
            <Text style={s.smfA_Title}>For Artists</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
            <View style={[s.smfA_Big, { backgroundColor: "#FA243C" }]}>
              <Text style={s.smfA_BigLbl}>PLAYS</Text>
              <Text style={s.smfA_BigVal}>{metricText(metrics.plays, fmt.num)}</Text>
            </View>
            <View style={{ flexDirection: "row", gap: 10, marginTop: 12 }}>
              <Mini label="Ouvintes" value={metricText(audience.monthly_listeners, fmt.num)} color="#FA243C" />
              <Mini label="Shazams" value={metricText(metrics.shazams, fmt.num)} color="#FA243C" />
            </View>
            <Text style={s.smfA_Section}>Top mercados</Text>
            {(metrics.top_regions || []).length === 0 ? (
              <Text style={{ color: "#aaa", fontFamily: font.body }}>Ainda sem streams regionais registrados.</Text>
            ) : (metrics.top_regions || []).map((row: any) => (
              <View key={row.region} style={s.smfA_Brk}>
                <Text style={s.smfA_BrkL}>{row.region}</Text>
                <Text style={s.smfA_BrkV}>{fmt.num(row.streams)}</Text>
              </View>
            ))}
            <Text style={s.smfA_Section}>Editorial Playlists</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {data.playlists.slice(0, 8).map((playlist: any) => (
                <View key={playlist.id || playlist.name} style={{ paddingHorizontal: 14, paddingVertical: 8, backgroundColor: "#FA243C22", borderRadius: 999, borderWidth: 1, borderColor: "#FA243C55" }}>
                  <Text style={{ color: "#FA243C", fontFamily: font.display, fontWeight: "700" }}>{playlist.name}</Text>
                </View>
              ))}
            </View>
          </ScrollView>
        </SafeAreaView>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: "#0F0307" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={s.appleHeader}>
          <BackBtn onPress={() => router.back()} />
          <Text style={s.appleLogo}>Apple Sound</Text>
          <Pressable testID="apple-pro" onPress={() => setProMode(true)} style={s.smfGearBtn}>
            <Ionicons name="briefcase" size={18} color="#FA243C" />
          </Pressable>
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
          <Text style={s.appleHero}>Ouvir Agora</Text>
          {data.playlists[0] && (
            <View style={[s.appleFeature, { backgroundColor: data.playlists[0].color + "33", borderColor: data.playlists[0].color + "55" }]}>
              <Text style={s.appleFeatureCat}>EM DESTAQUE</Text>
              <Text style={s.appleFeatureT}>{data.playlists[0].name}</Text>
              <Text style={s.appleFeatureD}>{data.playlists[0].description}</Text>
              <View style={[s.appleFeatureCover, { backgroundColor: data.playlists[0].color }]}>
                <Ionicons name="musical-notes" size={48} color="#fff" />
              </View>
            </View>
          )}
          <Text style={s.appleSection}>Top Charts</Text>
          {(data.playlists[0]?.tracks || []).slice(0, 10).map((track: any) => (
            <View key={`${track.position}-${track.title}`} style={s.appleTrack}>
              <View style={[s.appleTrackArt, { backgroundColor: track.is_player ? "#FA243C" : "#444" }]}>
                <Text style={s.smfTrackArtT}>{(track.title || "?").charAt(0)}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={[s.appleTrackT, track.is_player && { color: "#FA243C" }]} numberOfLines={1}>{track.title}</Text>
                <Text style={s.appleTrackA} numberOfLines={1}>{track.artist}</Text>
              </View>
              <Text style={s.appleRank}>#{track.position}</Text>
            </View>
          ))}
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}
