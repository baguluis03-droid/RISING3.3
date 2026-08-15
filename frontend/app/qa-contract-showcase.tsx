import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { colors, font } from "@/src/theme";

const CONTRACTS = [
  ["coachella", "Coachella"], ["tomorrowland", "Tomorrowland"], ["rock-in-rio", "Rock in Rio"],
  ["lollapalooza", "Lollapalooza"], ["lollapalooza-brasil", "Lolla Brasil"], ["glastonbury", "Glastonbury"],
  ["primavera-sound", "Primavera"], ["rolling-loud", "Rolling Loud"], ["summer-sonic", "Summer Sonic"], ["basic", "Festival básico"],
];

export default function ContractShowcaseQaScreen() {
  const router = useRouter();
  if (!__DEV__) {
    return <SafeAreaView style={s.screen}><View style={s.unavailable}><Ionicons name="lock-closed-outline" size={28} color={colors.textMute} /><Text style={s.title}>Ferramenta indisponível</Text><Text style={s.body}>Esta rota existe somente no ambiente local de DEV/QA.</Text></View></SafeAreaView>;
  }
  return (
    <SafeAreaView testID="contract-showcase-qa-ready" style={s.screen}>
      <View style={s.header}>
        <Pressable onPress={() => router.back()} style={s.back}><Ionicons name="chevron-back" size={22} color="#fff" /></Pressable>
        <View style={{ flex: 1 }}><Text style={s.eyebrow}>DEV / QA · NÃO ALTERA O SAVE</Text><Text style={s.title}>Showcase de contratos</Text></View>
      </View>
      <ScrollView contentContainerStyle={s.content}>
        <Text style={s.body}>Abra propostas determinísticas para comparar documento, selo, billing, cachê e cláusulas. Esta ferramenta fica fora do catálogo público de festivais.</Text>
        <View style={s.grid}>
          {CONTRACTS.map(([id, label]) => (
            <Pressable key={id} testID={`contract-showcase-${id}`} onPress={() => router.push({ pathname: "/festival-detail", params: { eventId: `qa-contract-${id}`, qaShowcase: id, openContract: "1" } })} style={s.card}>
              <Ionicons name="documents-outline" size={20} color="#D7AE56" />
              <Text style={s.cardText}>{label}</Text>
              <Ionicons name="open-outline" size={15} color="#F7F1E4" />
            </Pressable>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#08060D" },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 18, paddingTop: 10 },
  back: { width: 38, height: 38, borderRadius: 19, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(255,255,255,.07)" },
  eyebrow: { color: "#D7AE56", fontSize: 9, fontWeight: "900", letterSpacing: 1.2 },
  title: { color: "#fff", fontFamily: font.display, fontSize: 25, fontWeight: "900", marginTop: 2 },
  content: { padding: 18, paddingBottom: 80 },
  body: { color: colors.textMute, fontSize: 12, lineHeight: 18 },
  grid: { gap: 10, marginTop: 18 },
  card: { flexDirection: "row", alignItems: "center", gap: 11, padding: 15, borderRadius: 16, borderWidth: 1, borderColor: "rgba(215,174,86,.28)", backgroundColor: "rgba(255,255,255,.05)" },
  cardText: { flex: 1, color: "#F7F1E4", fontSize: 14, fontWeight: "900" },
  unavailable: { flex: 1, alignItems: "center", justifyContent: "center", padding: 28, gap: 10 },
});
