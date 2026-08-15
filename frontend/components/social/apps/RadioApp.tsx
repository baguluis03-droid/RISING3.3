import { useCallback, useState } from "react";
import { View, Text, ScrollView, ActivityIndicator } from "react-native";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { s } from "./styles";

// =============== RADIO ===============
export function Radio({ aid, state, router }: any) {
  const [truth, setTruth] = useState<any>(null);
  const load = useCallback(async () => setTruth(await api.frontendTruth(aid)), [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!truth) return <View style={s.center}><ActivityIndicator color="#FFB400" /></View>;

  const radio = truth.platforms?.radio || {};
  const spins = metricText(radio.weekly_spins, fmt.num);
  const impressions = metricText(radio.weekly_impressions, fmt.num);
  const stations = radio.stations || [];

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.radHeader}>
        <BackBtn onPress={() => router.back()} />
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
          <Ionicons name="radio" size={22} color="#FFB400" />
          <Text style={s.radLogo}>Radio Hub</Text>
        </View>
        <View style={{ width: 36 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
        <View style={[s.smfA_Big, { backgroundColor: "#FFB400" }]}>
          <Text style={[s.smfA_BigLbl, { color: "#000" }]}>SPINS NA SEMANA</Text>
          <Text style={[s.smfA_BigVal, { color: "#000" }]}>{spins}</Text>
        </View>
        <Text style={s.smfA_Section}>Alcance de airplay</Text>
        <Text style={{ color: "#aaa", fontFamily: font.body }}>{impressions}</Text>

        <Text style={s.smfA_Section}>Estações tocando você</Text>
        {stations.length === 0 ? (
          <Text style={s.empty}>Nenhum dado canônico de estação disponível.</Text>
        ) : stations.map((station: any) => (
          <View key={station.id || station.name} style={s.radStation}>
            <View style={[s.radDot, { backgroundColor: "#FFB400" }]} />
            <View style={{ flex: 1 }}>
              <Text style={s.smfA_T}>{station.name}</Text>
              <Text style={s.smfA_R}>{fmt.num(station.spins || 0)} spins</Text>
            </View>
            <Ionicons name="play-circle" size={28} color="#FFB400" />
          </View>
        ))}

        <Text style={s.smfA_Section}>Lançamentos</Text>
        {(truth.top_releases || []).slice(0, 5).map((release: any, index: number) => (
          <View key={release.release_id || index} style={s.smfA_Song}>
            <Text style={s.smfA_Pos}>{index + 1}</Text>
            <View style={{ flex: 1 }}>
              <Text style={s.smfA_T}>{release.title}</Text>
              <Text style={s.smfA_R}>Airplay separado ainda não registrado</Text>
            </View>
          </View>
        ))}
      </ScrollView>
    </AppShell>
  );
}
