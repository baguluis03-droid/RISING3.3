import { useEffect, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Image } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, assetUrl } from "@/src/api";
import { font } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";

/**
 * Streamify Public Release Page — Spotify-style listener view.
 * Standalone route for deeplinks from Billbowl / other apps.
 * Uses /api/streamify/release which excludes analytics fields.
 */

function fmtNum(n: number) {
  if (n >= 1_000_000_000) return `${(n / 1e9).toFixed(1)}B`;
  if (n >= 1_000_000) return `${(n / 1e6).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1e3).toFixed(1)}K`;
  return String(n || 0);
}

function CoverArt({
  b64,
  imageUrl,
  color = "#1DB954",
  size = 200,
  title = "",
}: any) {
  const uri = b64
    ? `data:image/png;base64,${b64}`
    : imageUrl
    ? assetUrl(imageUrl)
    : null;
  if (uri) {
    return (
      <Image
        source={{ uri }}
        style={{ width: size, height: size, borderRadius: 8 }}
      />
    );
  }
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: 8,
        backgroundColor: color,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Text
        style={{
          color: "#fff",
          fontWeight: "900",
          fontSize: size * 0.36,
          fontFamily: font.display,
        }}
      >
        {(title || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}

export default function StreamifyReleasePublic() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    (async () => {
      try {
        const d = await api.streamifyRelease(String(id));
        setData(d);
      } catch (e: any) {
        setErr(e.message || "Erro ao carregar");
      }
    })();
  }, [id]);

  if (err) {
    return (
      <View style={s.center}>
        <Text style={{ color: "#fff" }}>{err}</Text>
      </View>
    );
  }
  if (!data) {
    return (
      <View style={s.center}>
        <ActivityIndicator color="#1DB954" />
      </View>
    );
  }

  const color = data.cover_color || "#1DB954";

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }} testID="streamify-public-release-standalone">
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" />
        <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
          <View style={[s.hero, { backgroundColor: color }]}>
            <LinearGradient
              colors={[color + "00", "#0A0A0A"]}
              style={StyleSheet.absoluteFillObject}
            />
            <Pressable
              onPress={() => router.back()}
              style={s.back}
              testID="streamify-standalone-back"
            >
              <Ionicons name="chevron-back" size={26} color="#fff" />
            </Pressable>
            <View style={{ alignItems: "center", paddingTop: 30 }}>
              <CoverArt
                b64={data.cover_b64}
                imageUrl={data.cover_image_url || data.cover_asset}
                color={color}
                size={200}
                title={data.title}
              />
              <Text style={s.type}>{data.release_type?.toUpperCase()}</Text>
              <Text style={s.title} numberOfLines={2} testID="streamify-standalone-title">
                {data.title}
              </Text>
              <Text style={s.artist} testID="streamify-standalone-artist">
                {data.artist_name}
              </Text>
            </View>
          </View>

          <View style={s.actionRow}>
            <Ionicons name="heart-outline" size={26} color="#aaa" />
            <Ionicons name="download-outline" size={26} color="#aaa" />
            <Ionicons name="ellipsis-horizontal" size={26} color="#aaa" />
            <View style={{ flex: 1 }} />
            <Pressable style={s.shuffle} testID="streamify-standalone-shuffle">
              <Ionicons name="shuffle" size={22} color="#1DB954" />
            </Pressable>
            <Pressable style={s.play} testID="streamify-standalone-play">
              <Ionicons name="play" size={26} color="#000" />
            </Pressable>
          </View>

          <View style={{ paddingHorizontal: 16, marginTop: 12 }}>
            {(data.tracks || []).map((t: any, i: number) => (
              <View key={i} style={s.row}>
                <Text style={s.order}>{t.order}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={s.trackTitle}>
                    {t.title}
                    {(t.featured_artists || []).length > 0 && (
                      <Text style={{ color: "#1DB954" }}>
                        {" "}(feat. {(t.featured_artists || []).join(", ")})
                      </Text>
                    )}
                    {t.explicit && <Text style={{ color: "#888" }}> ⓔ</Text>}
                  </Text>
                  <Text style={s.trackStreams}>
                    {fmtNum(t.total_streams ?? t.streams)} streams
                    {t.weekly_streams ? ` · ${fmtNum(t.weekly_streams)} nesta semana` : ""}
                    {t.is_focus ? " · ★ foco" : ""}
                  </Text>
                </View>
                <Text style={s.dur}>{t.duration}</Text>
              </View>
            ))}
            <Text style={s.foot}>
              {data.release_week > 0 ? `Semana ${data.release_week} · ` : ""}
              {fmtNum(data.total_streams)} streams totais
            </Text>
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

const s = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#0A0A0A",
  },
  hero: { paddingTop: 20, paddingBottom: 30, alignItems: "center" },
  back: {
    position: "absolute",
    top: 12,
    left: 12,
    width: 40,
    height: 40,
    borderRadius: 999,
    backgroundColor: "#00000088",
    alignItems: "center",
    justifyContent: "center",
    zIndex: 1,
  },
  type: {
    color: "#aaa",
    letterSpacing: 3,
    fontSize: 10,
    fontWeight: "700",
    marginTop: 16,
    fontFamily: font.display,
  },
  title: {
    color: "#fff",
    fontFamily: font.display,
    fontSize: 24,
    fontWeight: "900",
    marginTop: 8,
    textAlign: "center",
    paddingHorizontal: 20,
  },
  artist: { color: "#ccc", fontSize: 14, marginTop: 6, fontFamily: font.body },
  actionRow: {
    paddingHorizontal: 16,
    marginTop: 8,
    flexDirection: "row",
    alignItems: "center",
    gap: 20,
  },
  shuffle: { padding: 6 },
  play: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: "#1DB954",
    alignItems: "center",
    justifyContent: "center",
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#1a1a1a",
    gap: 12,
  },
  order: { color: "#666", width: 24, textAlign: "center", fontFamily: font.body },
  trackTitle: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  trackStreams: { color: "#666", fontSize: 11, marginTop: 2 },
  dur: { color: "#888", fontSize: 11 },
  foot: { color: "#666", marginTop: 20, textAlign: "center", fontSize: 11 },
});
