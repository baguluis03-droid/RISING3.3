import { useCallback, useState } from "react";
import { View, Text, ScrollView, ActivityIndicator } from "react-native";
import { useFocusEffect } from "expo-router";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricPercent, metricText } from "@/src/canonicalTruth";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { Mini } from "./shared";
import { s } from "./styles";

// =============== VIDEOTUBE STUDIO (creator dashboard) ===============
export function VideoTubeStudio({ aid, state, router }: any) {
  const [data, setData] = useState<any>(null);
  const load = useCallback(async () => {
    const [truth, clips] = await Promise.all([api.frontendTruth(aid), api.listClips(aid)]);
    setData({ truth, clips: clips?.clips || [] });
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!data) return <View style={s.center}><ActivityIndicator color="#FF4444" /></View>;

  const metrics = data.truth.platforms?.videotube || {};
  const retention = metricPercent(metrics.retention_pct);

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.studioHeader}>
        <BackBtn onPress={() => router.back()} />
        <Text style={s.studioLogo}>VT Studio</Text>
        <View style={{ width: 36 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
        <View style={[s.smfA_Big, { backgroundColor: "#FF4444" }]}>
          <Text style={s.smfA_BigLbl}>VIEWS TOTAL</Text>
          <Text style={s.smfA_BigVal}>{metricText(metrics.views, fmt.num)}</Text>
        </View>
        <View style={{ flexDirection: "row", gap: 10, marginTop: 12 }}>
          <Mini label="Inscritos" value={metricText(metrics.subscribers, fmt.num)} color="#FF4444" />
          <Mini label="Likes" value={metricText(metrics.likes, fmt.num)} color="#FF4444" />
        </View>
        <Text style={s.smfA_Section}>Seus vídeos publicados</Text>
        {data.clips.length === 0 && <Text style={s.empty}>Sem vídeos publicados no sistema canônico.</Text>}
        {data.clips.map((clip: any) => (
          <View key={clip.id} style={s.studioVid}>
            <View style={{ flex: 1 }}>
              <Text style={s.smfA_T} numberOfLines={1}>{clip.title}</Text>
              <Text style={s.smfA_R}>Semana {clip.week} · métricas ainda indisponíveis</Text>
            </View>
          </View>
        ))}
        <Text style={s.smfA_Section}>Retenção Média</Text>
        {retention === null ? (
          <Text style={{ color: "#aaa", marginTop: 6, fontFamily: font.body }}>Indisponível — o backend ainda não registra retenção.</Text>
        ) : (
          <>
            <View style={s.barBg}><View style={[s.barFill, { width: `${retention}%`, backgroundColor: "#FF4444" }]} /></View>
            <Text style={{ color: "#aaa", marginTop: 6, fontFamily: font.body }}>{retention}%</Text>
          </>
        )}
      </ScrollView>
    </AppShell>
  );
}
