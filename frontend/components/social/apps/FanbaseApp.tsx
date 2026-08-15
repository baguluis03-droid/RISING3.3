import { useCallback, useState } from "react";
import { View, Text, ScrollView, ActivityIndicator } from "react-native";
import { useFocusEffect } from "expo-router";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricPercent, metricText } from "@/src/canonicalTruth";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { s } from "./styles";

// =============== FANBASE ===============
export function Fanbase({ aid, state, router }: any) {
  const [data, setData] = useState<any>(null);
  const load = useCallback(async () => {
    const [truth, feed] = await Promise.all([api.frontendTruth(aid), api.socialFeed(aid, "pulse")]);
    setData({ truth, comments: feed.comments || [] });
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!data) return <View style={s.center}><ActivityIndicator color="#7B3CFF" /></View>;

  const audience = data.truth.audience || {};
  const fanbase = data.truth.fanbase || {};

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.fanHeader}>
        <BackBtn onPress={() => router.back()} />
        <Text style={s.fanLogo}>Fanbase</Text>
        <View style={{ width: 36 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
        <View style={s.fanHero}>
          <Text style={s.fanHeroLbl}>SEUS FÃS</Text>
          <Text style={s.fanHeroBig}>{metricText(audience.fans, fmt.num)}</Text>
          <Text style={s.fanHeroSub}>{metricText(audience.monthly_listeners, fmt.num)} ouvintes mensais</Text>
        </View>
        <Text style={s.smfA_Section}>Sinais canônicos</Text>
        <View style={s.hypeBox}>
          <HypeRow label="Animação" metric={fanbase.excitement} color="#FF5C8A" />
          <HypeRow label="Lealdade" metric={fanbase.loyalty} color="#7B3CFF" />
          <HypeRow label="Cobrança por novidades" metric={fanbase.new_music_demand} color="#FFB400" />
        </View>
        <Text style={s.smfA_Section}>Regiões fortes</Text>
        {(fanbase.top_regions || []).length === 0 ? (
          <Text style={s.empty}>Ainda sem audiência regional registrada.</Text>
        ) : (fanbase.top_regions || []).map((row: any) => (
          <View key={row.region} style={s.smfA_Brk}>
            <Text style={s.smfA_BrkL}>{row.region}</Text>
            <Text style={s.smfA_BrkV}>{fmt.num(row.streams)}</Text>
          </View>
        ))}
        <Text style={s.smfA_Section}>O que os fãs estão dizendo</Text>
        {data.comments.slice(0, 10).map((comment: any) => (
          <View key={comment.id} style={s.fanComment}>
            <View style={[s.fanDot, { backgroundColor: comment.type === "fan" ? "#1DB954" : comment.type === "hater" ? "#FF5C5C" : "#FFB400" }]} />
            <View style={{ flex: 1 }}>
              <Text style={s.fanCommentUser}>{comment.username}</Text>
              <Text style={s.fanCommentTxt}>{comment.content}</Text>
            </View>
          </View>
        ))}
      </ScrollView>
    </AppShell>
  );
}

function HypeRow({ label, metric, color }: any) {
  const value = metricPercent(metric);
  return (
    <View style={{ marginBottom: 12 }}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: 6 }}>
        <Text style={{ color: "#fff", fontFamily: font.body, fontSize: 13 }}>{label}</Text>
        <Text style={{ color, fontFamily: font.display, fontWeight: "800" }}>{value === null ? "Indisponível" : `${value}%`}</Text>
      </View>
      {value !== null && <View style={s.barBg}><View style={[s.barFill, { width: `${value}%`, backgroundColor: color }]} /></View>}
    </View>
  );
}
