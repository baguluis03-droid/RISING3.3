import { useCallback, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, Modal, TextInput, ActivityIndicator, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId, GENRES, STUDIOS, PRODUCERS } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { Card, PrimaryButton, GhostButton, SectionTitle } from "@/src/ui";

export default function Studio() {
  const router = useRouter();
  const [artistId, setAId] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);
  const [songs, setSongs] = useState<any[]>([]);
  const [composeOpen, setComposeOpen] = useState(false);
  const [recordOpen, setRecordOpen] = useState(false);
  const [studioOptions, setStudioOptions] = useState(STUDIOS);
  const [producerOptions, setProducerOptions] = useState(PRODUCERS);

  const load = async () => {
    const id = await getArtistId();
    if (!id) return;
    setAId(id);
    const [st, sg, economy] = await Promise.all([
      api.getState(id),
      api.listSongs(id),
      api.economyCatalog().catch(() => null),
    ]);
    const recording = economy?.domain_pricing?.recording;
    if (recording?.studios) {
      setStudioOptions(Object.entries(recording.studios).map(([id, row]) => ({
        id, name: row.name, cost: Number(row.cost || 0), mult: Number(row.quality_mult || 1),
      })));
    }
    if (recording?.producers) {
      setProducerOptions(Object.entries(recording.producers).map(([id, row]) => ({
        id, name: row.name, cost: Number(row.cost || 0), mult: Number(row.quality_mult || 1),
      })));
    }
    setState(st); setSongs(sg);
  };

  useFocusEffect(useCallback(() => { load(); }, []));
  if (!state) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;

  const composed = songs.filter((x) => x.stage === "composed");
  const recorded = songs.filter((x) => x.stage === "recorded");
  const pendingFeats = composed.filter((x) => x.collaboration_status === "pending").length;
  const confirmedFeats = composed.filter((x) => (x.featured_artists || []).length > 0).length;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}>
        <Text style={s.title}>Studio</Text>
        <Text style={s.sub}>Componha, grave e lance.</Text>

        {/* Resource bar */}
        <View style={{ flexDirection: "row", gap: 10, marginTop: spacing.lg }}>
          <Pill icon="flash" color={colors.yellow} label={`${Math.round(state.state.energy)}% energia`} />
          <Pill icon="bulb" color={colors.purple} label={`${Math.round(state.state.inspiration)}% inspiração`} />
          <Pill icon="cash" color={colors.green} label={fmt.money(state.state.money)} />
        </View>

        {/* Actions */}
        <SectionTitle>Criação</SectionTitle>
        <View style={{ gap: 12 }}>
          <BigAction testID="studio-compose" icon="create" color={colors.cyan} title="Compor Música"
            sub={`${composed.length} composições · ${state.state.inspiration >= 10 ? "Pronto" : "Pouca inspiração"}`}
            onPress={() => setComposeOpen(true)} />
          <BigAction testID="studio-record" icon="mic" color={colors.pink} title="Gravar no Estúdio"
            sub={`${composed.length} faixas prontas para gravar${confirmedFeats > 0 ? ` · ${confirmedFeats} c/ feat` : ""}${pendingFeats > 0 ? ` · ${pendingFeats} feat pendente` : ""}`}
            onPress={() => { if (composed.length === 0) Alert.alert("Sem músicas", "Componha primeiro."); else setRecordOpen(true); }} />
          <BigAction testID="studio-releases" icon="albums" color={colors.yellow} title="Releases"
            sub={`${recorded.length} no vault · timeline & wizard`}
            onPress={() => router.push("/releases")} />
        </View>

        {/* Locked features */}
        <SectionTitle>Em breve</SectionTitle>
        <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
          {["Produção & Mix", "Videoclipes", "Colaborações", "Tour"].map((x) => (
            <View key={x} style={s.locked}><Ionicons name="lock-closed" size={12} color={colors.textMute} /><Text style={s.lockedTxt}>{x}</Text></View>
          ))}
        </View>
      </ScrollView>

      <ComposeModal visible={composeOpen} onClose={() => setComposeOpen(false)} onCreated={() => { setComposeOpen(false); load(); }} artistId={artistId!} defaultGenre={state.artist.primary_genre} energy={state.state.energy} inspiration={state.state.inspiration} />
      <RecordModal visible={recordOpen} onClose={() => setRecordOpen(false)} onDone={() => { setRecordOpen(false); load(); }} artistId={artistId!} songs={composed} money={state.state.money} energy={state.state.energy} studios={studioOptions} producers={producerOptions} />
    </SafeAreaView>
  );
}

function Pill({ icon, label, color }: any) {
  return (
    <View style={[s.pill, { borderColor: color + "55" }]}>
      <Ionicons name={icon} size={14} color={color} />
      <Text style={[s.pillTxt, { color }]}>{label}</Text>
    </View>
  );
}

function BigAction({ icon, color, title, sub, onPress, testID }: any) {
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [s.big, { borderColor: color + "55", opacity: pressed ? 0.85 : 1 }]}>
      <View style={[s.bigIcon, { backgroundColor: color + "22" }]}>
        <Ionicons name={icon} size={26} color={color} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={s.bigTitle}>{title}</Text>
        <Text style={s.bigSub}>{sub}</Text>
      </View>
      <Ionicons name="chevron-forward" size={20} color={colors.textMute} />
    </Pressable>
  );
}

function ComposeModal({ visible, onClose, onCreated, artistId, defaultGenre, energy = 0, inspiration = 0 }: any) {
  const [title, setTitle] = useState("");
  const [genre, setGenre] = useState(defaultGenre);
  const [concept, setConcept] = useState("");
  const [loading, setLoading] = useState(false);
  const [titleLoading, setTL] = useState(false);

  const COST_E = 10;
  const COST_I = 8;
  const blocked = energy < COST_E || inspiration < COST_I;

  const suggestT = async () => {
    setTL(true);
    try { const res = await api.suggestTitle(genre); setTitle(res.title); } finally { setTL(false); }
  };
  const submit = async () => {
    if (!title.trim()) { Alert.alert("Erro", "Digite um título"); return; }
    if (blocked) { Alert.alert("Recursos insuficientes", `Compor exige ${COST_E} Energia + ${COST_I} Inspiração.`); return; }
    setLoading(true);
    try { await api.compose(artistId, title.trim(), genre, concept.trim()); setTitle(""); setConcept(""); onCreated(); }
    catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={s.modalBg}>
        <View style={s.modal}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: spacing.lg }}>
            <Text style={s.modalTitle}>Compor Música</Text>
            <Pressable onPress={onClose}><Ionicons name="close" size={24} color={colors.text} /></Pressable>
          </View>
          <ScrollView>
            {/* Cost banner */}
            <View testID="compose-cost-banner" style={[s.costBanner, blocked && s.costBannerBlocked]}>
              <Ionicons name={blocked ? "alert-circle" : "information-circle"} size={16} color={blocked ? colors.pink : colors.cyan} />
              <Text style={[s.costBannerT, blocked && { color: colors.pink }]}>
                Custo: {COST_E} Energia + {COST_I} Inspiração
                {blocked ? " · Recursos insuficientes" : ""}
              </Text>
            </View>
            <Text style={s.costHint}>Sua Inspiração e a skill de Songwriting influenciam a qualidade da composição.</Text>

            <Text style={s.lbl}>Título</Text>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <TextInput testID="compose-title-input" style={[s.input, { flex: 1 }]} value={title} onChangeText={setTitle} placeholder="Ex: Midnight Star" placeholderTextColor={colors.textMute} maxLength={50} />
              <Pressable testID="suggest-title-btn" onPress={suggestT} disabled={titleLoading} style={s.diceBtn}>
                {titleLoading ? <ActivityIndicator color={colors.cyan} /> : <Ionicons name="sparkles" size={20} color={colors.cyan} />}
              </Pressable>
            </View>
            <Text style={s.lbl}>Gênero</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
              {GENRES.map((g) => (
                <Pressable key={g} onPress={() => setGenre(g)} style={[s.chip, genre === g && s.chipActive]}>
                  <Text style={[s.chipT, genre === g && { color: colors.cyan, fontWeight: "700" }]}>{g}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={s.lbl}>Conceito (opcional)</Text>
            <TextInput style={[s.input, { height: 80 }]} multiline value={concept} onChangeText={setConcept} placeholder="Sobre o que é?" placeholderTextColor={colors.textMute} />
            <PrimaryButton testID="compose-submit" title={loading ? "Compondo..." : blocked ? "Recursos insuficientes" : "Compor"} icon="create" onPress={submit} disabled={loading || blocked} style={{ marginTop: spacing.xl }} />
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

function RecordModal({ visible, onClose, onDone, artistId, songs, money, energy = 0, studios = STUDIOS, producers = PRODUCERS }: any) {
  const [step, setStep] = useState(1);
  const [song, setSong] = useState<any>(null);
  const [studio, setStudio] = useState("local");
  const [producer, setProducer] = useState("self");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);

  const COST_ENERGY = 15;
  const studioObj = studios.find((x) => x.id === studio) || studios[0];
  const producerObj = producers.find((x) => x.id === producer) || producers[0];
  const cost = studioObj.cost + producerObj.cost;
  const lowEnergy = energy < COST_ENERGY;

  const close = () => { setStep(1); setSong(null); setResult(null); onClose(); };

  const submit = async () => {
    setLoading(true);
    try {
      const r = await api.record(artistId, song.id, studio, producer);
      setResult(r); setStep(4);
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={close}>
      <View style={s.modalBg}>
        <View style={s.modal}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: spacing.md }}>
            <Text style={s.modalTitle}>Gravar (Step {step}/4)</Text>
            <Pressable onPress={close}><Ionicons name="close" size={24} color={colors.text} /></Pressable>
          </View>
          <ScrollView>
            {step === 1 && (
              <>
                <Text style={s.lbl}>Escolha a faixa para gravar</Text>
                {songs.map((sg: any) => {
                  const featured = (sg.featured_artists || []) as any[];
                  const featNames = featured.map((f: any) => f.npc_name).join(", ");
                  const isPending = sg.collaboration_status === "pending" || sg.collaboration_status === "feat_pending";
                  return (
                    <Pressable
                      key={sg.id}
                      testID={`record-pick-${sg.id}`}
                      disabled={isPending}
                      onPress={() => {
                        if (isPending) {
                          Alert.alert(
                            "Feat pendente",
                            "Aguarde a resposta do artista convidado ou cancele a negociação antes de gravar esta música."
                          );
                          return;
                        }
                        setSong(sg); setStep(2);
                      }}
                      style={[
                        s.songCard,
                        song?.id === sg.id && { borderColor: colors.cyan },
                        isPending && { opacity: 0.55, borderColor: "#FF9F0A" },
                      ]}
                    >
                      <Text style={s.songT}>
                        {sg.title}
                        {featNames ? <Text style={{ color: colors.cyan, fontWeight: "700" }}> feat. {featNames}</Text> : null}
                      </Text>
                      <Text style={s.songMeta}>{sg.genre} · qualidade {sg.composition_quality} · sem. {sg.created_week}</Text>
                      {isPending && (
                        <Text style={{ color: "#FF9F0A", fontFamily: font.body, fontSize: 11, marginTop: 4 }}>
                          🔒 Feat pendente — aguardando resposta. Não gravável até resolver.
                        </Text>
                      )}
                      {featNames && !isPending && (
                        <Text style={{ color: colors.green, fontFamily: font.body, fontSize: 11, marginTop: 4 }}>
                          Ready to record with feature
                        </Text>
                      )}
                    </Pressable>
                  );
                })}
              </>
            )}
            {step === 2 && (
              <>
                {/* Energy cost banner */}
                <View testID="record-cost-banner" style={[s.costBanner, lowEnergy && s.costBannerBlocked]}>
                  <Ionicons name={lowEnergy ? "alert-circle" : "information-circle"} size={16} color={lowEnergy ? colors.pink : colors.cyan} />
                  <Text style={[s.costBannerT, lowEnergy && { color: colors.pink }]}>
                    Gravar custa {COST_ENERGY} Energia (você tem {Math.round(energy)}%)
                  </Text>
                </View>
                <Text style={s.lbl}>Estúdio</Text>
                {studios.map((st) => (
                  <Pressable key={st.id} testID={`studio-pick-${st.id}`} onPress={() => setStudio(st.id)} style={[s.opt, studio === st.id && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}>
                    <View style={{ flex: 1 }}>
                      <Text style={s.optT}>{st.name}</Text>
                      <Text style={s.optMeta}>Multiplicador x{st.mult}</Text>
                    </View>
                    <Text style={s.optCost}>{st.cost === 0 ? "Grátis" : fmt.money(st.cost)}</Text>
                  </Pressable>
                ))}
                <Text style={s.lbl}>Produtor</Text>
                {producers.map((pr) => (
                  <Pressable key={pr.id} testID={`producer-pick-${pr.id}`} onPress={() => setProducer(pr.id)} style={[s.opt, producer === pr.id && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}>
                    <View style={{ flex: 1 }}>
                      <Text style={s.optT}>{pr.name}</Text>
                      <Text style={s.optMeta}>Multiplicador x{pr.mult}</Text>
                    </View>
                    <Text style={s.optCost}>{pr.cost === 0 ? "Grátis" : fmt.money(pr.cost)}</Text>
                  </Pressable>
                ))}
                <View style={{ flexDirection: "row", gap: 10, marginTop: spacing.lg }}>
                  <GhostButton title="Voltar" onPress={() => setStep(1)} />
                  <PrimaryButton title="Revisar" onPress={() => setStep(3)} style={{ flex: 1 }} />
                </View>
              </>
            )}
            {step === 3 && (
              <>
                <Text style={s.lbl}>Resumo</Text>
                <Card>
                  <Text style={s.sumRow}>Faixa: {song?.title}</Text>
                  <Text style={s.sumRow}>Estúdio: {studioObj.name}</Text>
                  <Text style={s.sumRow}>Produtor: {producerObj.name}</Text>
                  <Text style={s.sumRow}>Custo: {fmt.money(cost)} + {COST_ENERGY} Energia</Text>
                  <Text style={s.sumRow}>Saldo: {fmt.money(money)} · Energia: {Math.round(energy)}%</Text>
                </Card>
                <Text style={s.costHint}>Suas skills de Vocais e Produção influenciam a qualidade da gravação.</Text>
                <View style={{ flexDirection: "row", gap: 10, marginTop: spacing.lg }}>
                  <GhostButton title="Voltar" onPress={() => setStep(2)} />
                  <PrimaryButton testID="record-confirm" title={loading ? "Gravando..." : lowEnergy ? "Energia insuficiente" : "Gravar"} icon="mic" disabled={loading || money < cost || lowEnergy} onPress={submit} style={{ flex: 1 }} />
                </View>
                {money < cost && <Text testID="record-low-money" style={{ color: colors.red, marginTop: 10, fontFamily: font.body }}>Saldo insuficiente</Text>}
                {lowEnergy && <Text testID="record-low-energy" style={{ color: colors.red, marginTop: 10, fontFamily: font.body }}>Energia insuficiente (precisa {COST_ENERGY}%, você tem {Math.round(energy)}%).</Text>}
              </>
            )}
            {step === 4 && result && (
              <>
                <Text style={[s.lbl, { color: colors.cyan, fontSize: 18, marginBottom: 12 }]}>Gravação Completa!</Text>
                <Card>
                  <Text style={s.sumRow}>{result.title}</Text>
                  <Text style={s.sumRow}>Composição: {result.composition_quality}</Text>
                  <Text style={s.sumRow}>Gravação: {result.recording_quality}</Text>
                  <Text style={s.sumRow}>Produção: {result.production_quality}</Text>
                  <Text style={[s.sumRow, { color: colors.cyan, fontWeight: "700" }]}>Qualidade Final: {result.final_quality}</Text>
                </Card>
                <PrimaryButton title="Fechar" onPress={() => { onDone(); close(); }} style={{ marginTop: spacing.lg }} />
              </>
            )}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  title: { color: colors.text, fontFamily: font.display, fontSize: 28, fontWeight: "800" },
  sub: { color: colors.textMute, fontFamily: font.body, fontSize: 13, marginTop: 4 },
  pill: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, backgroundColor: colors.bg2 },
  pillTxt: { fontFamily: font.display, fontWeight: "700", fontSize: 11 },
  big: { flexDirection: "row", alignItems: "center", gap: 14, backgroundColor: colors.bg2, padding: 18, borderRadius: radius.lg, borderWidth: 1 },
  bigIcon: { width: 50, height: 50, borderRadius: 25, alignItems: "center", justifyContent: "center" },
  bigTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 16 },
  bigSub: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 2 },
  locked: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.bg2, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, borderWidth: 1, borderColor: colors.border, opacity: 0.6 },
  lockedTxt: { color: colors.textMute, fontFamily: font.body, fontSize: 11 },
  modalBg: { flex: 1, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "flex-end" },
  modal: { backgroundColor: colors.bg, borderTopLeftRadius: 28, borderTopRightRadius: 28, padding: spacing.xl, maxHeight: "92%", borderTopWidth: 1, borderColor: colors.border },
  modalTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 20 },
  lbl: { color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 11, textTransform: "uppercase", letterSpacing: 1, marginTop: spacing.lg, marginBottom: spacing.sm },
  input: { backgroundColor: colors.bg2, borderRadius: 12, padding: 14, color: colors.text, fontFamily: font.body, fontSize: 15, borderWidth: 1, borderColor: colors.border },
  diceBtn: { width: 50, backgroundColor: colors.bg2, borderRadius: 12, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.cyan + "55" },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border },
  chipActive: { backgroundColor: colors.cyan + "22", borderColor: colors.cyan },
  chipT: { color: colors.textDim, fontFamily: font.body, fontSize: 12 },
  songCard: { backgroundColor: colors.bg2, padding: 12, borderRadius: 12, marginBottom: 8, borderWidth: 1, borderColor: colors.border },
  songT: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  songMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 4 },
  opt: { flexDirection: "row", alignItems: "center", padding: 12, borderRadius: 12, backgroundColor: colors.bg2, marginBottom: 8, borderWidth: 1, borderColor: colors.border },
  optT: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  optMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  optCost: { color: colors.yellow, fontFamily: font.display, fontWeight: "700" },
  sumRow: { color: colors.textDim, fontFamily: font.body, fontSize: 13, marginVertical: 3 },
  costBanner: { flexDirection: "row", alignItems: "center", gap: 8, backgroundColor: colors.cyan + "11", borderColor: colors.cyan + "55", borderWidth: 1, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, marginBottom: spacing.sm },
  costBannerBlocked: { backgroundColor: colors.pink + "11", borderColor: colors.pink + "55" },
  costBannerT: { color: colors.cyan, fontFamily: font.display, fontWeight: "700", fontSize: 12, flex: 1 },
  costHint: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginBottom: spacing.sm, paddingHorizontal: 4 },
});
