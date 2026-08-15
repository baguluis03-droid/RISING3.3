import { useCallback, useEffect, useMemo, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, TextInput, ActivityIndicator, Alert, Switch, Image, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import { api, getArtistId, GENRES } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { PrimaryButton, GhostButton, Tag, Card } from "@/src/ui";
import { errorMessage, type CampaignLevel, type CreateReleasePayload, type FeaturedArtistCredit, type GameStateResponse, type ReleaseQuoteResponse, type ReleaseRuntimeConfig, type Song } from "@/src/contracts";

const COVER_AI_PLACEHOLDER = "néon noturno, retrato abstrato, mood cinematográfico";

export default function ReleaseWizard() {
  const router = useRouter();
  const [aid, setAid] = useState<string | null>(null);
  const [state, setState] = useState<GameStateResponse | null>(null);
  const [songs, setSongs] = useState<Song[]>([]);
  const [step, setStep] = useState(1);

  // form
  const [releaseType, setReleaseType] = useState<"single" | "ep" | "album">("single");
  const [trackIds, setTrackIds] = useState<string[]>([]);
  const [focusTrackIds, setFocusTrackIds] = useState<string[]>([]);
  const [platforms, setPlatforms] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [genre, setGenre] = useState("Pop");
  const [description, setDescription] = useState("");
  const [explicit, setExplicit] = useState(false);
  const [releaseNow, setReleaseNow] = useState(true);
  const [scheduleOffset, setScheduleOffset] = useState(2);
  const [regions, setRegions] = useState<string[]>([]);

  // Cover
  const [coverMode, setCoverMode] = useState<"ai" | "gallery">("ai");
  const [coverPrompt, setCoverPrompt] = useState("");
  const [coverB64, setCoverB64] = useState<string | null>(null);
  const [coverGenerating, setCoverGenerating] = useState(false);

  const [loading, setLoading] = useState(false);

  // Sprint 3.0D5.2C — all release options and money previews come from backend.
  const [releaseConfig, setReleaseConfig] = useState<ReleaseRuntimeConfig | null>(null);
  const [campaignLevels, setCampaignLevels] = useState<CampaignLevel[]>([]);
  const [campaign, setCampaign] = useState<string>("none");
  const [quote, setQuote] = useState<ReleaseQuoteResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);

  const load = useCallback(async () => {
    const id = await getArtistId();
    if (!id) return;
    setAid(id);
    const [st, sg, config] = await Promise.all([
      api.getState(id),
      api.listSongs(id),
      api.releaseConfig(),
    ]);
    setState(st); setSongs(sg); setReleaseConfig(config);
    setCampaignLevels(config?.campaign_levels || []);
    setPlatforms((current) => current.length ? current : (config?.platforms || []));
  }, []);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  // Songs already have a title/genre. Auto-fill title/genre from chosen tracks.
  type SongWithId = Song & { id: string };
  const songsById = useMemo(() => {
    const m: Record<string, SongWithId> = {};
    for (const song of songs) {
      if (song.id) m[song.id] = song as SongWithId;
    }
    return m;
  }, [songs]);
  const selectedSongs = useMemo(() => trackIds
    .map((id) => songsById[id])
    .filter((song): song is SongWithId => Boolean(song)), [songsById, trackIds]);

  // Auto-derive title and genre based on releaseType and selected tracks
  useEffect(() => {
    if (releaseType === "single") {
      if (selectedSongs.length === 1) {
        setTitle(selectedSongs[0].title || "");
        setGenre(selectedSongs[0].genre || "Pop");
      } else if (selectedSongs.length === 0) {
        setTitle("");
        setGenre("Pop");
      }
    } else {
      // EP / Album: propose majority genre but keep user title editable
      if (selectedSongs.length > 0) {
        const counts: Record<string, number> = {};
        for (const s of selectedSongs) counts[s.genre || "Pop"] = (counts[s.genre || "Pop"] || 0) + 1;
        const majority = Object.entries(counts).sort((a, b) => b[1] - a[1])[0]?.[0];
        if (majority) setGenre(majority);
      }
    }
  }, [releaseType, selectedSongs]);

  useEffect(() => {
    if (!aid || !state || !releaseConfig) return;
    let active = true;
    setQuoteLoading(true);
    api.releaseQuote(aid, regions, campaign)
      .then((result) => { if (active) setQuote(result); })
      .catch(() => { if (active) setQuote(null); })
      .finally(() => { if (active) setQuoteLoading(false); });
    return () => { active = false; };
  }, [aid, state, releaseConfig, regions, campaign]);

  if (!state || !releaseConfig) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;

  const eligibleSongs = songs.filter((sg): sg is SongWithId => Boolean(sg.id) && (sg.stage === "recorded" || sg.stage === "released"));
  const isSongEligibleForType = (sg: Song, type: string) => {
    const hist = sg.release_history || [];
    if (type === "single" && hist.some((history) => history.release_type === "single")) return false;
    return true;
  };

  const focusLimit = Number(releaseConfig?.focus_track_limits?.[releaseType] || (releaseType === "album" ? 2 : 1));

  const toggleTrack = (id: string) => {
    if (trackIds.includes(id)) {
      setTrackIds(trackIds.filter((x) => x !== id));
      setFocusTrackIds(focusTrackIds.filter((x) => x !== id));
    } else {
      const max = releaseType === "single" ? 1 : releaseType === "ep" ? 6 : 30;
      if (trackIds.length >= max) {
        Alert.alert("Limite", `Máximo ${max} faixa(s) para ${releaseType.toUpperCase()}`);
        return;
      }
      // single: only one track at a time. The first selected song is the lead
      // and a default focus; the player can change focus on multi-track projects.
      if (releaseType === "single") {
        setTrackIds([id]);
        setFocusTrackIds([id]);
      } else {
        setTrackIds([...trackIds, id]);
        if (trackIds.length === 0 && focusTrackIds.length === 0) setFocusTrackIds([id]);
      }
    }
  };

  const toggleFocusTrack = (id: string) => {
    if (!trackIds.includes(id)) return;
    if (focusTrackIds.includes(id)) {
      if (focusTrackIds.length <= 1) {
        Alert.alert("Faixa foco", "O projeto precisa manter ao menos uma faixa foco.");
        return;
      }
      setFocusTrackIds(focusTrackIds.filter((value) => value !== id));
      return;
    }
    if (focusTrackIds.length >= focusLimit) {
      Alert.alert("Faixa foco", `${releaseType.toUpperCase()} permite até ${focusLimit} faixa(s) foco.`);
      return;
    }
    setFocusTrackIds([...focusTrackIds, id]);
  };

  const togglePlatform = (p: string) => setPlatforms(platforms.includes(p) ? platforms.filter((x) => x !== p) : [...platforms, p]);
  const toggleRegion = (r: string) => setRegions(regions.includes(r) ? regions.filter((x) => x !== r) : [...regions, r]);

  const minTracks = releaseType === "single" ? 1 : releaseType === "ep" ? 2 : 7;
  const maxTracks = releaseType === "single" ? 1 : releaseType === "ep" ? 6 : 30;
  const validTracks = trackIds.length >= minTracks && trackIds.length <= maxTracks;

  const selectedCampaign = campaignLevels.find((l) => l.id === campaign) || campaignLevels.find((l) => l.id === "none");
  const campaignCost = Number(quote?.total_cost || 0);
  const totalSpend = campaignCost;
  const currentWeek = Number(state.state?.week || state.week || 1);
  const currentMoney = Number(state.state?.money ?? state.money ?? state.balance ?? 0);
  const balanceAfter = Number(quote?.balance_after ?? currentMoney);
  const campaignNeedsMarkets = campaign !== "none" && regions.length === 0;
  const canAffordAll = Boolean(quote?.can_afford) && !campaignNeedsMarkets;

  const next = () => {
    if (step === 2 && !validTracks) { Alert.alert("Faixas inválidas", `Selecione ${minTracks}-${maxTracks} faixa(s).`); return; }
    if (step === 3 && platforms.length === 0) { Alert.alert("Plataformas", "Selecione ao menos uma."); return; }
    if (step === 4 && !title.trim()) { Alert.alert("Título obrigatório", ""); return; }
    setStep(step + 1);
  };

  // Pick cover from gallery (1:1 square crop)
  const pickCoverFromGallery = async () => {
    try {
      if (Platform.OS !== "web") {
        const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!perm.granted) {
          Alert.alert("Permissão necessária", "Conceda acesso à galeria para escolher uma capa.");
          return;
        }
      }
      const res = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.7,
        base64: true,
      });
      if (res.canceled || !res.assets?.[0]?.base64) return;
      setCoverB64(res.assets[0].base64);
    } catch {
      Alert.alert("Erro", "Não foi possível escolher a imagem.");
    }
  };

  // Generate cover via AI (uses backend Gemini Nano Banana flow on create_release)
  const generateCoverPreview = async () => {
    if (!aid) return;
    setCoverGenerating(true);
    try {
      const prompt = (coverPrompt || `${title || "release"}, ${genre}, ${description}`).trim();
      const r = await api.generateCoverPreview(aid, prompt).catch(() => null);
      if (r?.cover_b64) {
        setCoverB64(r.cover_b64);
      } else {
        Alert.alert("Capa", "Não foi possível gerar a capa agora. Tente novamente ou escolha da galeria.");
      }
    } finally {
      setCoverGenerating(false);
    }
  };

  const submit = async (asDraft: boolean) => {
    if (!aid) return;
    if (!asDraft && !quote) {
      Alert.alert("Prévia indisponível", "O backend ainda não confirmou os custos. Tente novamente.");
      return;
    }
    if (!asDraft && !canAffordAll) {
      Alert.alert(
        "Campanha indisponível",
        campaignNeedsMarkets
          ? "Selecione ao menos um mercado para a campanha."
          : `A campanha custa ${fmt.money(totalSpend)} mas seu saldo é ${fmt.money(currentMoney)}.`,
      );
      return;
    }
    setLoading(true);
    try {
      const tracks = trackIds.map((id, i) => ({
        song_id: id,
        order: i + 1,
        is_lead: i === 0,
        is_focus: focusTrackIds.includes(id) || i === 0,
      }));
      const payload: CreateReleasePayload = {
        artist_id: aid,
        release_type: releaseType,
        title: title.trim(),
        genre,
        description,
        explicit,
        tracks,
        platforms,
        schedule_week: releaseNow ? null : currentWeek + scheduleOffset,
        marketing_regions: regions,
        marketing_channels: [],
        campaign_level: campaign,
        cover_prompt: coverPrompt || `${title}, ${genre}`,
        cover_b64: coverB64,
        is_draft: asDraft,
      };
      await api.createRelease(payload);
      const baseMsg = asDraft ? "Draft salvo" : releaseNow ? "Lançado!" : "Agendado!";
      const campaignMsg = !asDraft && campaign !== "none"
        ? `

Campanha: ${selectedCampaign?.label || campaign}
Mercados: ${regions.join(", ")}
Investimento: ${fmt.money(totalSpend)}`
        : "";
      Alert.alert("Sucesso", `${baseMsg}${campaignMsg}`);
      router.replace("/releases");
    } catch (error: unknown) {
      Alert.alert("Erro", errorMessage(error, "Não foi possível criar o lançamento."));
    } finally {
      setLoading(false);
    }
  };

  const Step = ({ n, label }: { n: number; label: string }) => (
    <View style={{ flex: 1, alignItems: "center" }}>
      <View style={[s.stepDot, step >= n && { backgroundColor: colors.cyan }]}>
        <Text style={[s.stepN, step >= n && { color: "#000" }]}>{n}</Text>
      </View>
      <Text style={[s.stepLbl, step >= n && { color: colors.cyan }]}>{label}</Text>
    </View>
  );

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <View style={s.header}>
        <Pressable testID="wizard-back" onPress={() => step > 1 ? setStep(step - 1) : router.back()} style={s.iconBtn}>
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <Text style={s.title}>New Release</Text>
        <View style={{ width: 38 }} />
      </View>
      <View style={s.stepper}>
        <Step n={1} label="Tipo" />
        <Step n={2} label="Faixas" />
        <Step n={3} label="Plataf." />
        <Step n={4} label="Capa" />
        <Step n={5} label="Data" />
        <Step n={6} label="Mkt" />
        <Step n={7} label="Revisar" />
      </View>

      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
        {step === 1 && (
          <>
            <Text style={s.h}>Tipo de release</Text>
            {([
              { id: "single", n: "Single", d: "1 faixa", icon: "musical-note" },
              { id: "ep", n: "EP", d: "2 a 6 faixas", icon: "musical-notes" },
              { id: "album", n: "Álbum", d: "7 a 30 faixas", icon: "albums" },
            ] as const).map((t) => (
              <Pressable key={t.id} testID={`type-${t.id}`} onPress={() => { setReleaseType(t.id); setTrackIds([]); setFocusTrackIds([]); }}
                style={[s.opt, releaseType === t.id && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}>
                <Ionicons name={t.icon} size={28} color={releaseType === t.id ? colors.cyan : colors.textMute} />
                <View style={{ flex: 1 }}>
                  <Text style={s.optT}>{t.n}</Text>
                  <Text style={s.optMeta}>{t.d}</Text>
                </View>
                {releaseType === t.id && <Ionicons name="checkmark-circle" size={22} color={colors.cyan} />}
              </Pressable>
            ))}
          </>
        )}

        {step === 2 && (
          <>
            <Text style={s.h}>Selecione faixas ({minTracks}-{maxTracks})</Text>
            <Text style={s.subH}>Selecionadas: {trackIds.length} · foco: {focusTrackIds.length}/{focusLimit}</Text>
            <Text style={s.helper}>A primeira faixa é a principal. Toque na estrela para definir as faixas foco da campanha e da distribuição inicial.</Text>
            {eligibleSongs.length === 0 && <Text style={s.empty}>Sem músicas gravadas. Vá no Studio para gravar.</Text>}
            {eligibleSongs.map((sg) => {
              const elig = isSongEligibleForType(sg, releaseType);
              const sel = trackIds.includes(sg.id);
              const featured: FeaturedArtistCredit[] = sg.featured_artists || [];
              const featNames = featured.map((credit) => credit.npc_name).filter(Boolean).join(", ");
              return (
                <Pressable key={sg.id} testID={`track-${sg.id}`} disabled={!elig} onPress={() => toggleTrack(sg.id)}
                  style={[s.song, sel && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }, !elig && { opacity: 0.4 }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.songT}>
                      {sg.title}
                      {featNames ? <Text style={{ color: colors.cyan, fontWeight: "700" }}> feat. {featNames}</Text> : null}
                    </Text>
                    <View style={{ flexDirection: "row", gap: 6, marginTop: 4, flexWrap: "wrap" }}>
                      <Tag color={colors.purple}>Q {sg.final_quality}</Tag>
                      <Tag color={colors.cyan}>{sg.genre}</Tag>
                      {(sg.release_history?.length || 0) > 0
                        ? <Tag color={colors.yellow}>{sg.release_history?.length || 0} release(s)</Tag>
                        : <Tag color={colors.green}>UNRELEASED</Tag>}
                      {featNames && <Tag color={colors.cyan}>FEAT</Tag>}
                      {!elig && <Tag color={colors.red}>NOT ELIGIBLE</Tag>}
                    </View>
                  </View>
                  {sel && (
                    <Pressable
                      testID={`focus-${sg.id}`}
                      onPress={(event) => {
                        event.stopPropagation();
                        toggleFocusTrack(sg.id);
                      }}
                      hitSlop={8}
                      style={{ padding: 4 }}
                    >
                      <Ionicons
                        name={focusTrackIds.includes(sg.id) ? "star" : "star-outline"}
                        size={22}
                        color={focusTrackIds.includes(sg.id) ? colors.yellow : colors.textMute}
                      />
                    </Pressable>
                  )}
                  {sel && <Ionicons name="checkmark-circle" size={22} color={colors.cyan} />}
                </Pressable>
              );
            })}
          </>
        )}

        {step === 3 && (
          <>
            <Text style={s.h}>Plataformas</Text>
            {(releaseConfig.platforms || []).map((p: string) => (
              <Pressable key={p} testID={`platform-${p}`} onPress={() => togglePlatform(p)} style={[s.row, platforms.includes(p) && { borderColor: colors.cyan }]}>
                <Text style={s.rowT}>{p}</Text>
                {platforms.includes(p) && <Ionicons name="checkmark" size={20} color={colors.cyan} />}
              </Pressable>
            ))}
          </>
        )}

        {step === 4 && (
          <>
            <Text style={s.h}>Capa do release</Text>
            {/* Cover preview */}
            <View style={s.coverWrap}>
              {coverB64 ? (
                <Image source={{ uri: `data:image/png;base64,${coverB64}` }} style={s.coverImg} />
              ) : (
                <View style={[s.coverImg, s.coverEmpty]}>
                  <Ionicons name="image" size={40} color={colors.textMute} />
                  <Text style={s.coverEmptyT}>Nenhuma capa ainda</Text>
                </View>
              )}
            </View>
            {/* Mode toggle */}
            <View style={s.coverModeRow}>
              <Pressable testID="cover-mode-ai" onPress={() => setCoverMode("ai")} style={[s.coverModeBtn, coverMode === "ai" && s.coverModeBtnActive]}>
                <Ionicons name="sparkles" size={14} color={coverMode === "ai" ? colors.cyan : colors.textMute} />
                <Text style={[s.coverModeT, coverMode === "ai" && { color: colors.cyan }]}>Gerar com IA</Text>
              </Pressable>
              <Pressable testID="cover-mode-gallery" onPress={() => setCoverMode("gallery")} style={[s.coverModeBtn, coverMode === "gallery" && s.coverModeBtnActive]}>
                <Ionicons name="images" size={14} color={coverMode === "gallery" ? colors.cyan : colors.textMute} />
                <Text style={[s.coverModeT, coverMode === "gallery" && { color: colors.cyan }]}>Escolher da galeria</Text>
              </Pressable>
            </View>
            {coverMode === "ai" ? (
              <>
                <TextInput
                  testID="cover-prompt"
                  style={s.input}
                  value={coverPrompt}
                  onChangeText={setCoverPrompt}
                  placeholder={COVER_AI_PLACEHOLDER}
                  placeholderTextColor={colors.textMute}
                />
                <PrimaryButton
                  testID="generate-cover"
                  title={coverGenerating ? "Gerando..." : "Gerar capa"}
                  icon="sparkles"
                  onPress={generateCoverPreview}
                  disabled={coverGenerating}
                />
                <Text style={s.helper}>
                  Se você não escolher uma capa aqui, uma será gerada automaticamente ao lançar.
                </Text>
              </>
            ) : (
              <>
                <PrimaryButton
                  testID="pick-cover-gallery"
                  title="Escolher da galeria"
                  icon="image"
                  onPress={pickCoverFromGallery}
                />
                <Text style={s.helper}>Recorte quadrado 1:1 com zoom e movimento na ferramenta nativa.</Text>
              </>
            )}
            {coverB64 && (
              <Pressable testID="cover-remove" onPress={() => setCoverB64(null)} style={[s.coverRemove, { marginTop: 10 }]}>
                <Text style={s.coverRemoveT}>Remover capa</Text>
              </Pressable>
            )}

            {/* Title & genre — single vs ep/album */}
            {releaseType === "single" ? (
              <>
                <Text style={s.h}>Título do release</Text>
                <View style={s.lockedField}>
                  <Text style={s.lockedT}>{title || "(selecione uma faixa)"}</Text>
                  <Ionicons name="lock-closed" size={14} color={colors.textMute} />
                </View>
                <Text style={s.helper}>O título do single é herdado da música selecionada.</Text>
                <Text style={s.h}>Gênero</Text>
                <View style={s.lockedField}>
                  <Text style={s.lockedT}>{genre}</Text>
                  <Ionicons name="lock-closed" size={14} color={colors.textMute} />
                </View>
                <Text style={s.helper}>O gênero do single é herdado da música selecionada.</Text>
              </>
            ) : (
              <>
                <Text style={s.h}>Título do projeto</Text>
                <TextInput
                  testID="release-title"
                  style={s.input}
                  value={title}
                  onChangeText={setTitle}
                  placeholder="Ex: Era Noturna"
                  placeholderTextColor={colors.textMute}
                  maxLength={60}
                />
                <Text style={s.h}>Gênero principal</Text>
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
                  {GENRES.map((g) => (
                    <Pressable key={g} onPress={() => setGenre(g)} style={[s.chip, genre === g && s.chipActive]}>
                      <Text style={[s.chipT, genre === g && { color: colors.cyan, fontWeight: "700" }]}>{g}</Text>
                    </Pressable>
                  ))}
                </View>
                <Text style={s.helper}>Sugerido automaticamente pelo gênero da maioria das faixas. O gênero individual das faixas não é alterado.</Text>
              </>
            )}

            <Text style={s.h}>Conteúdo explícito</Text>
            <View style={{ flexDirection: "row", alignItems: "center", marginTop: 4 }}>
              <Switch testID="explicit-switch" value={explicit} onValueChange={setExplicit} trackColor={{ true: colors.cyan, false: colors.bg3 }} />
              <Text style={[s.rowT, { marginLeft: 10 }]}>{explicit ? "Explicit" : "Clean"}</Text>
            </View>

            <Text style={s.h}>Conceito</Text>
            <TextInput
              style={[s.input, { height: 80, textAlignVertical: "top", paddingTop: 12 }]}
              multiline
              value={description}
              onChangeText={setDescription}
              placeholder="A história do projeto..."
              placeholderTextColor={colors.textMute}
            />
          </>
        )}

        {step === 5 && (
          <>
            <Text style={s.h}>Quando lançar?</Text>
            <Pressable testID="release-now" onPress={() => setReleaseNow(true)} style={[s.opt, releaseNow && { borderColor: colors.cyan }]}>
              <Ionicons name="flash" size={22} color={releaseNow ? colors.cyan : colors.textMute} />
              <View style={{ flex: 1 }}>
                <Text style={s.optT}>Lançar agora</Text>
                <Text style={s.optMeta}>Semana {currentWeek}</Text>
              </View>
            </Pressable>
            <Pressable testID="release-schedule" onPress={() => setReleaseNow(false)} style={[s.opt, !releaseNow && { borderColor: colors.cyan }]}>
              <Ionicons name="calendar" size={22} color={!releaseNow ? colors.cyan : colors.textMute} />
              <View style={{ flex: 1 }}>
                <Text style={s.optT}>Agendar</Text>
                <Text style={s.optMeta}>Semana {currentWeek + scheduleOffset}</Text>
              </View>
            </Pressable>
            {!releaseNow && (
              <View style={{ flexDirection: "row", gap: 8, marginTop: 14, alignItems: "center", justifyContent: "center" }}>
                <Pressable onPress={() => setScheduleOffset(Math.max(1, scheduleOffset - 1))} style={s.diceBtn}><Ionicons name="remove" size={18} color={colors.cyan} /></Pressable>
                <Text style={{ color: colors.text, fontFamily: font.display, fontSize: 18, fontWeight: "700", minWidth: 80, textAlign: "center" }}>+{scheduleOffset} sem</Text>
                <Pressable onPress={() => setScheduleOffset(scheduleOffset + 1)} style={s.diceBtn}><Ionicons name="add" size={18} color={colors.cyan} /></Pressable>
              </View>
            )}
          </>
        )}

        {step === 6 && (
          <>
            <Text style={s.h}>Plano de divulgação</Text>
            <Text style={s.subH}>
              A campanha compra alcance nos mercados escolhidos. Qualidade, fit e retenção decidem se esse alcance vira público real.
            </Text>

            <Text style={s.h}>Mercados-alvo</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
              {(releaseConfig.regions || []).map((r: string) => (
                <Pressable key={r} testID={`market-${r}`} onPress={() => toggleRegion(r)} style={[s.chip, regions.includes(r) && s.chipActive]}>
                  <Text style={[s.chipT, regions.includes(r) && { color: colors.cyan, fontWeight: "700" }]}>{r}</Text>
                </Pressable>
              ))}
            </View>
            {campaignNeedsMarkets && <Text style={[s.subH, { color: colors.yellow }]}>Selecione ao menos um mercado para esta campanha.</Text>}

            <Text style={s.h}>Intensidade da campanha</Text>
            {campaignLevels.length === 0 ? (
              <Text style={s.empty}>Carregando opções...</Text>
            ) : (
              campaignLevels.map((lv: CampaignLevel) => {
                const active = campaign === lv.id;
                const duration = Number(lv.duration_weeks || 0);
                return (
                  <Pressable
                    key={lv.id}
                    testID={`campaign-${lv.id}`}
                    onPress={() => setCampaign(lv.id)}
                    style={[s.opt, active && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}
                  >
                    <Ionicons
                      name={lv.id === "massive" ? "rocket" : lv.id === "heavy" ? "megaphone" : lv.id === "standard" ? "trending-up" : lv.id === "targeted" ? "locate" : lv.id === "light" ? "flash" : "remove-circle"}
                      size={22}
                      color={active ? colors.cyan : colors.textMute}
                    />
                    <View style={{ flex: 1 }}>
                      <Text style={s.optT}>{lv.label}</Text>
                      <Text style={s.optMeta}>
                        {duration > 0 ? `${duration} semana${duration > 1 ? "s" : ""}` : "Sem investimento pago"}
                        {Number(lv.saturation_gain || 0) > 0 ? `  ·  saturação +${lv.saturation_gain}` : ""}
                      </Text>
                      <Text style={[s.optMeta, { marginTop: 2 }]}>{lv.risk}</Text>
                    </View>
                    {active && <Ionicons name="checkmark-circle" size={22} color={colors.cyan} />}
                  </Pressable>
                );
              })
            )}

            <Card style={{ marginTop: 12 }}>
              <Text style={s.rowT}>Resumo confirmado pelo backend</Text>
              <Text style={s.sumRow}>Investimento: {quoteLoading ? "calculando..." : quote ? fmt.money(totalSpend) : "indisponível"}</Text>
              <Text style={s.sumRow}>Alcance pago estimado: {quote ? fmt.num(Number(quote.estimated_paid_reach || 0)) : "—"}</Text>
              <Text style={s.sumRow}>Duração: {quote ? `${Number(quote.duration_weeks || 0)} semana(s)` : "—"}</Text>
              <Text style={s.sumRow}>Saldo após campanha: {quote ? fmt.money(balanceAfter) : "—"}</Text>
              {(quote?.market_costs || []).map((row) => (
                <View key={row.market} style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 6 }}>
                  <Text style={s.optMeta}>{row.market}</Text>
                  <Text style={s.optT}>{fmt.money(Number(row.cost || 0))}</Text>
                </View>
              ))}
              {quote?.risk && <Text style={[s.optMeta, { marginTop: 10, color: colors.yellow }]}>{quote.risk}</Text>}
            </Card>

            <Text style={[s.subH, { marginTop: 14 }]}>
              Playlist Pitch continua no Streamify. Impulsionamento de post continua no Space. O Release Wizard não duplica essas ações.
            </Text>
          </>
        )}

        {step === 7 && (
          <>
            <Text style={s.h}>Revisar</Text>
            <Card>
              <View style={{ flexDirection: "row", gap: 14, marginBottom: 12 }}>
                {coverB64 ? (
                  <Image source={{ uri: `data:image/png;base64,${coverB64}` }} style={s.reviewCover} />
                ) : (
                  <View style={[s.reviewCover, { backgroundColor: colors.bg3, alignItems: "center", justifyContent: "center" }]}>
                    <Ionicons name="sparkles" size={28} color={colors.textMute} />
                    <Text style={{ color: colors.textMute, fontSize: 9, marginTop: 4, textAlign: "center" }}>Capa será{`\n`}gerada por IA</Text>
                  </View>
                )}
                <View style={{ flex: 1 }}>
                  <Text style={s.sumRow}>{releaseType.toUpperCase()}</Text>
                  <Text style={[s.sumRow, { color: colors.text, fontSize: 17, fontWeight: "700" }]} numberOfLines={2}>{title || "(sem título)"}</Text>
                  <Text style={s.sumRow}>{genre}{explicit ? "  ·  Explicit" : "  ·  Clean"}</Text>
                </View>
              </View>
              <Text style={s.sumRow}>Faixas: {trackIds.length}</Text>
              {selectedSongs.map((sg, i) => {
                const featured: FeaturedArtistCredit[] = sg.featured_artists || [];
                const featNames = featured.map((credit) => credit.npc_name).filter(Boolean).join(", ");
                return (
                  <Text key={sg.id} style={[s.sumRow, { color: colors.text }]}>
                    {`${i + 1}. ${sg.title}`}
                    {featNames ? <Text style={{ color: colors.cyan, fontWeight: "700" }}> feat. {featNames}</Text> : null}
                    {focusTrackIds.includes(sg.id) ? <Text style={{ color: colors.yellow, fontWeight: "700" }}> · FOCO</Text> : null}
                  </Text>
                );
              })}
              <Text style={s.sumRow}>Plataformas: {platforms.length} ({platforms.join(", ")})</Text>
              <Text style={s.sumRow}>Lançamento: {releaseNow ? `Agora (sem ${currentWeek})` : `Sem ${currentWeek + scheduleOffset}`}</Text>
              <Text style={s.sumRow}>Mercados: {regions.length ? regions.join(", ") : "nenhum"}</Text>
              {selectedCampaign && (
                <>
                  <Text style={[s.sumRow, { color: colors.text, fontWeight: "700", marginTop: 4 }]}>
                    Campanha: {selectedCampaign.label}
                  </Text>
                  <Text style={s.sumRow}>Duração: {Number(selectedCampaign.duration_weeks || 0)} semana(s)</Text>
                  <Text style={s.sumRow}>Alcance pago estimado: {fmt.num(Number(quote?.estimated_paid_reach || 0))}</Text>
                </>
              )}
              <Text style={[s.sumRow, { color: colors.yellow, marginTop: 4 }]}>
                Investimento total: {fmt.money(totalSpend)}
              </Text>
              <Text style={[s.sumRow, { color: canAffordAll ? colors.cyan : colors.red, fontWeight: "700" }]}>
                Saldo: {fmt.money(currentMoney)} → após: {fmt.money(balanceAfter)}
              </Text>
              {!canAffordAll && (
                <Text style={[s.sumRow, { color: colors.red, marginTop: 4 }]}>
                  Saldo insuficiente. Volte e escolha uma campanha mais barata.
                </Text>
              )}
            </Card>
            <View style={{ gap: 10, marginTop: spacing.lg }}>
              <PrimaryButton testID="confirm-release" title={loading ? "Enviando..." : (releaseNow ? "Lançar Agora" : "Agendar Lançamento")} icon="rocket" onPress={() => submit(false)} disabled={loading || quoteLoading || !quote || !title.trim() || trackIds.length === 0 || !canAffordAll} />
              <GhostButton title="Salvar como Draft" onPress={() => submit(true)} />
            </View>
          </>
        )}
      </ScrollView>

      {step < 7 && (
        <View style={s.foot}>
          <PrimaryButton testID="wizard-next" title="Próximo" icon="arrow-forward" onPress={next} />
        </View>
      )}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lg, paddingBottom: spacing.sm },
  iconBtn: { width: 38, height: 38, borderRadius: 19, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  title: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 22 },
  stepper: { flexDirection: "row", paddingHorizontal: spacing.md, paddingBottom: 8 },
  stepDot: { width: 28, height: 28, borderRadius: 14, backgroundColor: colors.bg3, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  stepN: { color: colors.textMute, fontFamily: font.display, fontWeight: "800", fontSize: 12 },
  stepLbl: { color: colors.textMute, fontFamily: font.body, fontSize: 9, marginTop: 4 },
  h: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 16, marginTop: spacing.lg, marginBottom: spacing.md },
  subH: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginBottom: spacing.md },
  helper: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 6 },
  opt: { flexDirection: "row", alignItems: "center", gap: 14, padding: 14, borderRadius: radius.md, backgroundColor: colors.bg2, marginBottom: 10, borderWidth: 1, borderColor: colors.border },
  optT: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 15 },
  optMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 2 },
  song: { padding: 12, borderRadius: 12, backgroundColor: colors.bg2, marginBottom: 8, borderWidth: 1, borderColor: colors.border, flexDirection: "row", alignItems: "center", gap: 10 },
  songT: { color: colors.text, fontFamily: font.display, fontWeight: "700" },
  row: { flexDirection: "row", alignItems: "center", padding: 14, borderRadius: 12, backgroundColor: colors.bg2, marginBottom: 8, borderWidth: 1, borderColor: colors.border },
  rowT: { color: colors.text, fontFamily: font.body, fontSize: 14, flex: 1 },
  input: { backgroundColor: colors.bg2, borderRadius: 12, padding: 14, color: colors.text, fontFamily: font.body, fontSize: 15, borderWidth: 1, borderColor: colors.border, marginBottom: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border },
  chipActive: { backgroundColor: colors.cyan + "22", borderColor: colors.cyan },
  chipT: { color: colors.textDim, fontFamily: font.body, fontSize: 12 },
  diceBtn: { width: 44, height: 44, backgroundColor: colors.bg2, borderRadius: 22, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.cyan + "55" },
  empty: { color: colors.textMute, fontStyle: "italic", marginTop: 12 },
  sumRow: { color: colors.textDim, fontFamily: font.body, fontSize: 13, marginVertical: 3 },
  foot: { padding: spacing.lg, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.bg },

  // Cover
  coverWrap: { alignItems: "center", marginBottom: 12 },
  coverImg: { width: 220, height: 220, borderRadius: 12, backgroundColor: colors.bg2 },
  coverEmpty: { alignItems: "center", justifyContent: "center", borderWidth: 1, borderStyle: "dashed", borderColor: colors.border },
  coverEmptyT: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 8 },
  coverModeRow: { flexDirection: "row", gap: 8, marginBottom: 12 },
  coverModeBtn: { flex: 1, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, paddingVertical: 10, borderRadius: 999, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.bg2 },
  coverModeBtnActive: { borderColor: colors.cyan, backgroundColor: colors.cyan + "15" },
  coverModeT: { color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 12 },
  coverRemove: { alignSelf: "flex-start", paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: colors.border },
  coverRemoveT: { color: colors.textMute, fontFamily: font.body, fontSize: 11 },

  // Locked field (single - title/genre read-only)
  lockedField: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: 14, backgroundColor: colors.bg3, borderRadius: 12, borderWidth: 1, borderColor: colors.border, opacity: 0.9 },
  lockedT: { color: colors.text, fontFamily: font.body, fontSize: 15, flex: 1 },

  // Review cover
  reviewCover: { width: 90, height: 90, borderRadius: 8 },
});
