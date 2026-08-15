import { useEffect, useRef, useState } from "react";
import { View, Text, StyleSheet, TextInput, ScrollView, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, GENRES, HOME_MARKETS, GENDERS, setArtistId } from "@/src/api";
import { colors, spacing, radius, font } from "@/src/theme";
import { PrimaryButton } from "@/src/ui";

/**
 * PART 2 — Improved artist creation.
 *
 * Fields:
 *   - Stage Name (required, public name across Streamify/profile/releases)
 *   - Home Market (official markets list — context, no automatic fame)
 *   - Age (optional, 14–60)
 *   - Gender / Presentation (optional)
 *   - Main Genre
 *
 * Player starts with 0 monthly listeners and 0 regional popularity in every
 * market (enforced by the backend). Home market only defines starting
 * context — no automatic fame.
 */
export default function Onboarding() {
  const router = useRouter();
  const params = useLocalSearchParams<{ slot?: string }>();
  const slot = Math.max(1, Math.min(3, Number(params.slot || 1)));
  const [name, setName] = useState("");
  const [genre, setGenre] = useState("Pop");
  const [market, setMarket] = useState("USA");
  const [age, setAge] = useState<string>("22");
  const [gender, setGender] = useState<string>(GENDERS[0]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bootstrapChecked = useRef(false);

  useEffect(() => {
    // React Strict Mode mounts effects twice in development. Keep this read
    // single-shot so QA and real devices do not duplicate bootstrap traffic.
    if (bootstrapChecked.current) return;
    bootstrapChecked.current = true;
    api.bootstrapStatus()
      .then((status) => {
        if (!status?.ready || !status?.can_create_save) router.replace("/bootstrap");
      })
      .catch(() => router.replace("/bootstrap"));
  }, [router]);

  const start = async () => {
    if (!name.trim()) { setError("Digite seu nome artístico"); return; }
    const ageNum = parseInt(age, 10);
    setLoading(true); setError(null);
    try {
      const res = await api.initGame(name.trim(), genre, {
        home_market: market,
        age: Number.isFinite(ageNum) ? ageNum : undefined,
        gender,
        slot,
      });
      await setArtistId(res.artist.id);
      router.replace("/(tabs)/home");
    } catch (e: any) {
      setError(e.message || "Erro ao criar artista");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScrollView contentContainerStyle={{ padding: spacing.xl, paddingBottom: spacing.xxxl }}>
        <Pressable testID="onboarding-back" onPress={() => router.back()} style={s.backBtn}>
          <Ionicons name="chevron-back" size={20} color={colors.textDim} />
          <Text style={s.backT}>Voltar</Text>
        </Pressable>

        <Text style={s.brand}>RISING STAR</Text>
        <Text style={s.subtitle}>music mogul</Text>
        <Text style={s.hero}>Crie seu artista. Comece do zero, conquiste o mundo.</Text>

        {/* Stage Name */}
        <Text style={s.label}>Nome artístico</Text>
        <Text style={s.helper}>Esse é o nome público que aparece em Streamify, charts, lançamentos e Space.</Text>
        <TextInput
          testID="onboarding-name-input"
          placeholder="Ex: Luna Vega"
          placeholderTextColor={colors.textMute}
          value={name}
          onChangeText={setName}
          style={s.input}
          maxLength={40}
        />

        {/* Home Market */}
        <Text style={s.label}>Mercado natal</Text>
        <Text style={s.helper}>Define seu contexto inicial e oportunidades locais. Não dá fama automática.</Text>
        <View style={s.chips}>
          {HOME_MARKETS.map((m) => (
            <Pressable
              key={m}
              testID={`market-chip-${m.replace(/\s+/g, "-")}`}
              onPress={() => setMarket(m)}
              style={[s.chip, market === m && s.chipActive]}
            >
              <Text style={[s.chipT, market === m && s.chipTA]}>{m}</Text>
            </Pressable>
          ))}
        </View>

        {/* Age */}
        <Text style={s.label}>Idade</Text>
        <TextInput
          testID="onboarding-age-input"
          placeholder="22"
          placeholderTextColor={colors.textMute}
          value={age}
          onChangeText={(t) => setAge(t.replace(/[^0-9]/g, "").slice(0, 2))}
          keyboardType="number-pad"
          style={[s.input, { width: 100 }]}
          maxLength={2}
        />

        {/* Gender */}
        <Text style={s.label}>Apresentação</Text>
        <View style={s.chips}>
          {GENDERS.map((g) => (
            <Pressable
              key={g}
              testID={`gender-chip-${g.replace(/\s+/g, "-")}`}
              onPress={() => setGender(g)}
              style={[s.chip, gender === g && s.chipActive]}
            >
              <Text style={[s.chipT, gender === g && s.chipTA]}>{g}</Text>
            </Pressable>
          ))}
        </View>

        {/* Genre */}
        <Text style={s.label}>Gênero principal</Text>
        <View style={s.chips}>
          {GENRES.map((g) => (
            <Pressable
              key={g}
              testID={`genre-chip-${g}`}
              onPress={() => setGenre(g)}
              style={[s.chip, genre === g && s.chipActive, { borderColor: genre === g ? colors.pink : colors.border }, genre === g && { backgroundColor: colors.pink + "22" }]}
            >
              <Text style={[s.chipT, genre === g && { color: colors.pink, fontWeight: "700" }]}>{g}</Text>
            </Pressable>
          ))}
        </View>

        {error && <Text style={s.error}>{error}</Text>}

        <PrimaryButton
          testID="start-career-button"
          title={loading ? "Criando..." : "Iniciar Carreira"}
          icon="rocket"
          onPress={start}
          disabled={loading}
          style={{ marginTop: spacing.xl }}
        />
        {loading && <ActivityIndicator color={colors.cyan} style={{ marginTop: spacing.md }} />}

        <Text style={s.legal}>
          Você começa com 0 ouvintes mensais e 0 popularidade regional em todos os mercados. Bora construir do zero.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  backBtn: { flexDirection: "row", alignItems: "center", gap: 4, alignSelf: "flex-start", marginBottom: spacing.lg },
  backT: { color: colors.textDim, fontFamily: font.body, fontSize: 13 },
  brand: { color: colors.cyan, fontFamily: font.display, fontSize: 32, fontWeight: "900", letterSpacing: 2 },
  subtitle: { color: colors.pink, fontFamily: font.display, fontSize: 14, letterSpacing: 6, marginBottom: spacing.lg, textTransform: "uppercase" },
  hero: { color: colors.textDim, fontSize: 15, lineHeight: 22, marginBottom: spacing.xxl, fontFamily: font.body },
  label: { color: colors.textMute, fontSize: 12, textTransform: "uppercase", letterSpacing: 1, marginTop: spacing.lg, marginBottom: 4, fontFamily: font.display, fontWeight: "700" },
  helper: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginBottom: spacing.sm, lineHeight: 16 },
  input: { backgroundColor: colors.bg2, borderRadius: radius.md, padding: spacing.md, color: colors.text, fontSize: 16, fontFamily: font.display, borderWidth: 1, borderColor: colors.border },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: 999, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border, flexShrink: 0 },
  chipActive: { backgroundColor: colors.cyan + "22", borderColor: colors.cyan },
  chipT: { color: colors.textDim, fontFamily: font.body, fontSize: 13 },
  chipTA: { color: colors.cyan, fontWeight: "700" },
  error: { color: colors.red, marginTop: spacing.md, fontFamily: font.body },
  legal: { color: colors.textMute, fontFamily: font.body, fontSize: 11, textAlign: "center", marginTop: spacing.lg, lineHeight: 16 },
});
