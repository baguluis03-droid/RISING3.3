import { useCallback, useState } from "react";
import { View, Text, ScrollView, ActivityIndicator } from "react-native";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { Mini } from "./shared";
import { s } from "./styles";

// =============== TOKTOK CENTER (sound analytics) ===============
export function TokTokCenter({ aid, state, router }: any) {
  const [truth, setTruth] = useState<any>(null);
  const load = useCallback(async () => setTruth(await api.frontendTruth(aid)), [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!truth) return <View style={s.center}><ActivityIndicator color="#FF0050" /></View>;
  const metrics = truth.platforms?.toktok || {};

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.tokcHeader}>
        <BackBtn onPress={() => router.back()} />
        <Text style={s.tokcLogo}>Sound Lab</Text>
        <View style={{ width: 36 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
        <View style={[s.smfA_Big, { backgroundColor: "#FF0050" }]}>
          <Text style={s.smfA_BigLbl}>VIEWS DE VÍDEOS</Text>
          <Text style={s.smfA_BigVal}>{metricText(metrics.video_views, fmt.num)}</Text>
        </View>
        <View style={{ flexDirection: "row", gap: 10, marginTop: 12 }}>
          <Mini label="Sound Usage" value={metricText(metrics.sound_uses, fmt.num)} color="#FF0050" />
          <Mini label="Shares" value={metricText(metrics.shares, fmt.num)} color="#FF0050" />
        </View>
        <Text style={s.smfA_Section}>Seus sons</Text>
        {(truth.top_releases || []).map((release: any, index: number) => (
          <View key={release.release_id || index} style={s.tokcSound}>
            <Text style={s.smfA_Pos}>{index + 1}</Text>
            <View style={[s.tokcSoundArt, { backgroundColor: "#FF0050" }]}>
              <Ionicons name="musical-note" size={20} color="#fff" />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.smfA_T} numberOfLines={1}>{release.title}</Text>
              <Text style={s.smfA_R}>Uso por criadores ainda não registrado</Text>
            </View>
          </View>
        ))}
      </ScrollView>
    </AppShell>
  );
}
