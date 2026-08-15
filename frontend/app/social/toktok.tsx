import { useCallback, useEffect, useRef, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, FlatList, Dimensions, Animated, Image, Easing, Platform } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { PhoneStatusBar } from "@/src/phone";

const { width: SCREEN_W, height: SCREEN_H } = Dimensions.get("window");

// Shared utilities
function CoverBlock({ b64, color = "#FF0050", size = 80, title = "" }: any) {
  if (b64) return <Image source={{ uri: `data:image/png;base64,${b64}` }} style={{ width: size, height: size, borderRadius: 6 }} />;
  return (
    <View style={{ width: size, height: size, borderRadius: 6, backgroundColor: color, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <View style={{ position: "absolute", top: -10, left: -10, width: size * 0.7, height: size * 0.7, borderRadius: size, backgroundColor: "#ffffff22" }} />
      <View style={{ position: "absolute", bottom: -15, right: -15, width: size * 0.6, height: size * 0.6, borderRadius: size, backgroundColor: "#00000044" }} />
      <Text style={{ color: "#fff", fontFamily: font.display, fontSize: size * 0.36, fontWeight: "900" }}>
        {(title || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}

function BackBtn({ onPress, tint = "#fff" }: any) {
  return (
    <Pressable testID="app-back" onPress={onPress} style={S.backBtn}>
      <Ionicons name="chevron-back" size={22} color={tint} />
    </Pressable>
  );
}

// ============================================================================
// ROUTE
// ============================================================================
export default function TokTokRoute() {
  const router = useRouter();
  const [aid, setAid] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);
  useEffect(() => { (async () => {
    const id = await getArtistId(); if (!id) return;
    setAid(id);
    const st = await api.getState(id).catch(() => null); setState(st);
  })(); }, []);
  if (!aid) return <View style={S.center}><ActivityIndicator color="#FF0050" /></View>;
  return <TokTok aid={aid} state={state} router={router} />;
}

// ============================================================================
// MAIN
// ============================================================================
type Tab = "foryou" | "discover" | "sounds" | "challenges" | "live" | "inbox" | "profile" | "analytics";

function TokTok({ aid, state, router }: any) {
  const [view, setView] = useState<Tab>("foryou");
  const [topTab, setTopTab] = useState<"foryou" | "following">("foryou");
  const [feed, setFeed] = useState<any[]>([]);
  const [trending, setTrending] = useState<any>(null);
  const [challenges, setChallenges] = useState<any[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [soundOpen, setSoundOpen] = useState<any | null>(null);
  const [challengeOpen, setChallengeOpen] = useState<any | null>(null);
  const insets = useSafeAreaInsets();
  const artist = state?.artist;

  const load = useCallback(async () => {
    const [f, t, ch, an] = await Promise.all([
      api.worldFeed(aid, "toktok"),
      api.worldTrending(aid),
      api.worldChallenges(aid),
      api.frontendTruth(aid),
    ]);
    setFeed(f.items || []);
    setTrending(t);
    setChallenges(ch.challenges || []);
    setAnalytics(an);
  }, [aid]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  // Sub-screens
  if (soundOpen) return <SoundPage sound={soundOpen} feed={feed} onBack={() => setSoundOpen(null)} state={state} />;
  if (challengeOpen) return <ChallengePage challenge={challengeOpen} onBack={() => setChallengeOpen(null)} state={state} />;

  // FOR YOU vertical video feed
  if (view === "foryou") {
    const filtered = topTab === "following" ? feed.filter((p: any) => p.is_player || p.kind === "npc_post") : feed;
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <FlatList
          data={filtered.length > 0 ? filtered : [{ id: "empty", content: "Avance a semana para ver vídeos virais 🎬", author: "TokTok" }]}
          pagingEnabled
          showsVerticalScrollIndicator={false}
          keyExtractor={(x: any) => x.id}
          snapToInterval={SCREEN_H}
          decelerationRate="fast"
          renderItem={({ item }: any) => <TokVideo p={item} insets={insets} />}
        />
        <View style={[S.float, { top: (insets.top || 12) + 6 }]}>
          <BackBtn onPress={() => router.back()} />
          <View style={{ flexDirection: "row", gap: 18 }}>
            {[["following", "Seguindo"], ["foryou", "Para Você"]].map(([k, l]: any) => (
              <Pressable key={k} testID={`tok-top-${k}`} onPress={() => setTopTab(k)}>
                <Text style={[S.tabT, topTab === k && { color: "#fff" }]}>{l}</Text>
                {topTab === k && <View style={S.tabBar} />}
              </Pressable>
            ))}
          </View>
          <View style={{ width: 36 }} />
        </View>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "discover") {
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => router.back()} />
            <Text style={S.headerT}>Descobrir</Text>
            <Pressable testID="tok-go-analytics" onPress={() => setView("analytics")}>
              <Ionicons name="bar-chart" size={22} color="#FF0050" />
            </Pressable>
          </View>
          {/* Sub-tabs */}
          <View style={S.subTabs}>
            {[
              ["sounds", "Sons em alta", "musical-note"],
              ["challenges", "Challenges", "flame"],
              ["live", "Ao vivo", "radio"],
            ].map(([k, l, ic]: any) => (
              <Pressable key={k} onPress={() => setView(k)} style={S.subTab}>
                <Ionicons name={ic} size={20} color="#fff" />
                <Text style={S.subTabT}>{l}</Text>
              </Pressable>
            ))}
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 100 }}>
            <Text style={S.section}>Tags em alta</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {(trending?.hashtags || []).slice(0, 12).map((h: any, i: number) => (
                <View key={i} style={[S.tagChip, { backgroundColor: ["#FF0050", "#25F4EE", "#FE2C55"][i % 3] }]}>
                  <Text style={S.tagChipT}>{h.tag}</Text>
                </View>
              ))}
            </View>
            <Text style={S.section}>Vídeos em destaque</Text>
            {feed.slice(0, 8).map((v: any) => (
              <View key={v.id} style={S.featRow}>
                <View style={[S.smallAvatar, { backgroundColor: "#FF0050" }]}>
                  <Text style={S.avT}>{(v.author || "?").charAt(0)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={S.featAuthor}>{v.author}</Text>
                  <Text style={S.featDesc} numberOfLines={1}>{v.content}</Text>
                </View>
                <Text style={S.featLikes}>♥ {fmt.num(v.likes)}</Text>
              </View>
            ))}
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "sounds") {
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => setView("discover")} />
            <Text style={S.headerT}>Sons em alta</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 100 }}>
            {(trending?.sounds || []).length === 0 ? (
              <Text style={S.empty}>Avance a semana ou lance uma música para ver sons em alta.</Text>
            ) : (trending?.sounds || []).map((sd: any, i: number) => (
              <Pressable key={i} testID={`tok-sound-${i}`} onPress={() => setSoundOpen(sd)} style={S.soundRow}>
                <Text style={[S.soundPos, sd.is_player && { color: "#FF0050" }]}>#{i + 1}</Text>
                <CoverBlock b64={sd.cover_b64} color={sd.cover_color} size={56} title={sd.title} />
                <View style={{ flex: 1 }}>
                  <Text style={[S.soundT, sd.is_player && { color: "#FF0050" }]} numberOfLines={1}>{sd.title}</Text>
                  <Text style={S.soundArt}>{sd.artist}</Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={S.soundUses}>{fmt.num(sd.streams)}</Text>
                  <Text style={S.soundUsesL}>streams</Text>
                </View>
              </Pressable>
            ))}
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "challenges") {
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => setView("discover")} />
            <Text style={S.headerT}>Challenges</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 100 }}>
            {challenges.length === 0 ? (
              <Text style={S.empty}>Sem challenges ainda. Lance uma música e veja a internet entrar na trend.</Text>
            ) : challenges.map((ch: any) => (
              <Pressable key={ch.id} onPress={() => setChallengeOpen(ch)} style={S.challCard}>
                <View style={[S.challIcon, { backgroundColor: ch.color }]}>
                  <Text style={S.challIconT}>#</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[S.challT, ch.is_player && { color: "#FF0050" }]} numberOfLines={1}>{ch.tag}</Text>
                  <Text style={S.challM}>{ch.sound} · {ch.artist}</Text>
                  <Text style={S.challStat}>{fmt.num(ch.videos)} vídeos</Text>
                </View>
                <Ionicons name="chevron-forward" size={20} color="#888" />
              </Pressable>
            ))}
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "live") {
    const liveItems = feed.slice(0, 6);
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => setView("discover")} />
            <Text style={S.headerT}>Ao vivo agora</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ padding: 12, paddingBottom: 100 }}>
            <View style={{ flexDirection: "row", flexWrap: "wrap" }}>
              {liveItems.map((it: any, i: number) => {
                const c = ["#FF0050", "#25F4EE", "#FE2C55", "#7B3CFF"][i % 4];
                return (
                  <View key={it.id} style={S.liveCard}>
                    <CoverBlock color={c} size={(SCREEN_W - 36) / 2} title={it.author} />
                    <View style={S.liveBadge}>
                      <Text style={S.liveBadgeT}>● AO VIVO</Text>
                    </View>
                    <View style={S.liveInfo}>
                      <Text style={S.liveAuthor} numberOfLines={1}>{it.author}</Text>
                      <Text style={S.liveViewers}>{Number.isFinite(Number(it.live_viewers)) ? `${fmt.num(Number(it.live_viewers))} ouvindo` : "Indisponível"}</Text>
                    </View>
                  </View>
                );
              })}
            </View>
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "inbox") {
    const interactions = feed.filter((p: any) => p.is_fan || p.kind === "fan_comment").slice(0, 30);
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => router.back()} />
            <Text style={S.headerT}>Caixa de entrada</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
            {interactions.length === 0 ? <Text style={S.empty}>Sem atividade. Lance um sound para iniciar.</Text> :
              interactions.map((n: any) => (
                <View key={n.id} style={S.inboxRow}>
                  <View style={[S.smallAvatar, { backgroundColor: "#FF0050" }]}>
                    <Text style={S.avT}>{(n.author || "?").charAt(0)}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={S.inboxT}><Text style={{ fontWeight: "900" }}>{n.author}</Text>: {`"${n.content}"`}</Text>
                    <Text style={S.inboxW}>sem {n.week}</Text>
                  </View>
                  <Ionicons name="heart" size={16} color="#FF0050" />
                </View>
              ))}
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "profile") {
    const myPosts = feed.filter((p: any) => p.is_player);
    const totalLikes = myPosts.reduce((a, b) => a + (b.likes || 0), 0);
    const tokMetrics = analytics?.platforms?.toktok || {};
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={S.header}>
            <BackBtn onPress={() => router.back()} />
            <Text style={S.headerT}>@{(artist?.stage_name || "").toLowerCase().replace(/\s+/g, "")}</Text>
            <Pressable testID="tok-analytics-gear" onPress={() => setView("analytics")}>
              <Ionicons name="bar-chart" size={22} color="#FF0050" />
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
            <View style={{ alignItems: "center", paddingVertical: 18 }}>
              <View style={S.profileRing}>
                <View style={[S.profileAvatar, { backgroundColor: "#FF0050" }]}>
                  <Text style={S.profileAvatarT}>{(artist?.stage_name || "?").charAt(0)}</Text>
                </View>
              </View>
              <Text style={S.profileName}>{artist?.stage_name || "—"}</Text>
              <Text style={S.profileHandle}>@{(artist?.stage_name || "").toLowerCase().replace(/\s+/g, "")}</Text>
              <View style={S.statsRow}>
                <View style={{ alignItems: "center" }}><Text style={S.statNum}>{metricText(tokMetrics.following, fmt.num)}</Text><Text style={S.statL}>Seguindo</Text></View>
                <View style={S.statDiv} />
                <View style={{ alignItems: "center" }}><Text style={S.statNum}>{metricText(tokMetrics.followers, fmt.num)}</Text><Text style={S.statL}>Seguidores</Text></View>
                <View style={S.statDiv} />
                <View style={{ alignItems: "center" }}><Text style={S.statNum}>{fmt.num(totalLikes)}</Text><Text style={S.statL}>Curtidas</Text></View>
              </View>
              <Pressable style={S.editBtn}><Text style={S.editBtnT}>Editar perfil</Text></Pressable>
              <Text style={S.profileBio}>{artist?.primary_genre || artist?.genre} · {metricText(tokMetrics.video_views, fmt.num)} views totais</Text>
            </View>
            <View style={S.profTabs}>
              <View style={[S.profTab, { borderBottomColor: "#fff" }]}><Ionicons name="grid" size={18} color="#fff" /></View>
              <View style={S.profTab}><Ionicons name="lock-closed-outline" size={18} color="#888" /></View>
              <View style={S.profTab}><Ionicons name="heart-outline" size={18} color="#888" /></View>
            </View>
            <View style={S.grid}>
              {myPosts.length === 0 ? <Text style={S.empty}>Sem vídeos ainda. Crie posts no Pulse ou avance a semana.</Text> :
                myPosts.map((p: any) => (
                  <View key={p.id} style={[S.gridCell, { position: "relative" }]}>
                    <CoverBlock color="#FF0050" size={(SCREEN_W - 6) / 3} title={p.author} />
                    <View style={S.gridStat}>
                      <Ionicons name="play" size={11} color="#fff" />
                      <Text style={S.gridStatT}>{fmt.num(p.likes || 0)}</Text>
                    </View>
                  </View>
                ))}
            </View>
          </ScrollView>
        </SafeAreaView>
        <BottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  if (view === "analytics") {
    return <CreatorAnalytics analytics={analytics} state={state} onBack={() => setView("profile")} />;
  }

  return null;
}

function BottomNav({ view, setView, insets }: any) {
  return (
    <View style={[S.bottomNav, { paddingBottom: 8 + (insets?.bottom || 0) }]}>
      {[["foryou", "home", "Home"], ["discover", "compass", "Descobrir"], ["inbox", "chatbubble", "Inbox"], ["profile", "person", "Perfil"]].map(([k, ic, l]: any) => (
        <Pressable key={k} testID={`tok-nav-${k}`} onPress={() => setView(k)} style={{ flex: 1, alignItems: "center", gap: 2 }}>
          <Ionicons name={view === k ? ic : `${ic}-outline`} size={22} color="#fff" />
          <Text style={[S.navL, { color: view === k ? "#fff" : "#888" }]}>{l}</Text>
        </Pressable>
      ))}
    </View>
  );
}

// ============================================================================
// VIDEO CARD (For You)
// ============================================================================
function TokVideo({ p, insets }: any) {
  const colors = ["#FF0050", "#7B3CFF", "#00E5FF", "#FF6B35", "#1DB954"];
  const c = colors[(p.author || "x").length % colors.length];
  const spin = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.timing(spin, { toValue: 1, duration: 8000, easing: Easing.linear, useNativeDriver: Platform.OS !== "web" }));
    loop.start();
    return () => loop.stop();
  }, [spin]);
  const rot = spin.interpolate({ inputRange: [0, 1], outputRange: ["0deg", "360deg"] });
  return (
    <View style={[S.video, { height: SCREEN_H }]}>
      <View style={[S.backdrop, { backgroundColor: c }]} />
      <View style={[S.blob, { backgroundColor: "#000", top: 100, left: -100 }]} />
      <View style={[S.blob, { backgroundColor: "#fff", opacity: 0.1, bottom: 200, right: -80 }]} />
      <View style={[S.info, { bottom: 130 + (insets.bottom || 0) }]}>
        <Text style={S.userN}>@{(p.handle || "").replace("@", "") || "user"}</Text>
        <Text style={S.desc}>{p.content}</Text>
        {p.release_ref && (
          <View style={S.soundChip}>
            <Ionicons name="musical-note" size={14} color="#fff" />
            <Text style={S.soundChipT} numberOfLines={1}>{p.release_ref.title}</Text>
          </View>
        )}
      </View>
      <View style={[S.actions, { bottom: 150 + (insets.bottom || 0) }]}>
        <Action icon="heart" label={fmt.num(p.likes)} />
        <Action icon="chatbubble" label={fmt.num(p.comments)} />
        <Action icon="arrow-redo" label={fmt.num(p.reposts)} />
        <Animated.View style={[S.spinAv, { transform: [{ rotate: rot }] }]}>
          <View style={[S.avSpin, { backgroundColor: c }]}>
            <Text style={S.avSpinT}>{(p.author || "?").charAt(0)}</Text>
          </View>
        </Animated.View>
      </View>
    </View>
  );
}

function Action({ icon, label }: any) {
  return (
    <View style={{ alignItems: "center", marginBottom: 22 }}>
      <Ionicons name={icon} size={32} color="#fff" />
      <Text style={S.actionT}>{label}</Text>
    </View>
  );
}

// ============================================================================
// SOUND PAGE
// ============================================================================
function SoundPage({ sound, feed, onBack, state }: any) {
  const usingSound = feed.filter((p: any) => p.release_ref?.title === sound.title);
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.header}>
          <BackBtn onPress={onBack} />
          <Text style={S.headerT}>Som</Text>
          <Ionicons name="share-outline" size={22} color="#fff" />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
          <View style={{ flexDirection: "row", padding: 16, gap: 14, alignItems: "center" }}>
            <CoverBlock b64={sound.cover_b64} color={sound.cover_color || "#FF0050"} size={120} title={sound.title} />
            <View style={{ flex: 1 }}>
              <Text style={[S.soundBigT, sound.is_player && { color: "#FF0050" }]}>{sound.title}</Text>
              <Text style={S.soundBigA}>{sound.artist}</Text>
              <Text style={S.soundBigC}>{fmt.num(sound.streams || 0)} streams</Text>
            </View>
          </View>
          <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 16, marginBottom: 16 }}>
            <Pressable style={[S.editBtn, { flex: 1, backgroundColor: "#FF0050", borderWidth: 0 }]}>
              <Ionicons name="add" size={18} color="#fff" />
              <Text style={S.editBtnT}>  Usar este som</Text>
            </Pressable>
            <Pressable style={[S.editBtn, { paddingHorizontal: 16 }]}>
              <Ionicons name="bookmark" size={18} color="#fff" />
            </Pressable>
          </View>
          <Text style={[S.section, { paddingHorizontal: 16 }]}>Vídeos usando este som</Text>
          <View style={S.grid}>
            {usingSound.length === 0 ? <Text style={S.empty}>Seja o primeiro 🎤</Text> :
              usingSound.map((p: any, i: number) => (
                <View key={p.id} style={[S.gridCell, { position: "relative" }]}>
                  <CoverBlock color={["#FF0050", "#7B3CFF"][i % 2]} size={(SCREEN_W - 6) / 3} title={p.author} />
                  <View style={S.gridStat}>
                    <Ionicons name="play" size={11} color="#fff" />
                    <Text style={S.gridStatT}>{fmt.num(p.likes || 0)}</Text>
                  </View>
                </View>
              ))}
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// CHALLENGE PAGE
// ============================================================================
function ChallengePage({ challenge, onBack, state }: any) {
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.header}>
          <BackBtn onPress={onBack} />
          <Text style={S.headerT}>Challenge</Text>
          <Ionicons name="share-outline" size={22} color="#fff" />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
          <View style={[S.challHero, { backgroundColor: challenge.color }]}>
            <View style={S.challHeroOrb} />
            <View style={[S.challHeroOrb, { right: -30, top: 60, backgroundColor: "#00000033" }]} />
            <Text style={S.challTag}>{challenge.tag}</Text>
            <Text style={S.challSound}>♪ {challenge.sound}</Text>
            <Text style={S.challArt}>{challenge.artist}</Text>
            <Text style={S.challVids}>{fmt.num(challenge.videos)} vídeos · sem {challenge.week}</Text>
          </View>
          <View style={{ paddingHorizontal: 16, paddingTop: 18 }}>
            <Pressable style={[S.editBtn, { backgroundColor: "#FF0050", borderWidth: 0, justifyContent: "center" }]}>
              <Ionicons name="add" size={18} color="#fff" />
              <Text style={S.editBtnT}>  Participar do challenge</Text>
            </Pressable>
            <Text style={[S.section, { paddingHorizontal: 0, marginTop: 22 }]}>Highlights</Text>
          </View>
          <View style={S.grid}>
            {Array.from({ length: 9 }).map((_, i) => (
              <View key={i} style={[S.gridCell, { position: "relative" }]}>
                <CoverBlock color={challenge.color} size={(SCREEN_W - 6) / 3} title={String(i + 1)} />
                <View style={S.gridStat}>
                  <Ionicons name="play" size={11} color="#fff" />
                  <Text style={S.gridStatT}>—</Text>
                </View>
              </View>
            ))}
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// CREATOR ANALYTICS
// ============================================================================
function CreatorAnalytics({ analytics, state, onBack }: any) {
  if (!analytics) return <View style={S.center}><ActivityIndicator color="#FF0050" /></View>;
  const metrics = analytics.platforms?.toktok || {};
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={S.header}>
          <BackBtn onPress={onBack} />
          <Text style={S.headerT}>Creator Center</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
          <View style={S.analyticsHero}>
            <Text style={S.analyticsHeroL}>VIDEO VIEWS</Text>
            <Text style={S.analyticsHeroV}>{metricText(metrics.video_views, fmt.num)}</Text>
            <View style={{ flexDirection: "row", gap: 14, marginTop: 12 }}>
              <View><Text style={S.miniL}>Usos de som</Text><Text style={S.miniV}>{metricText(metrics.sound_uses, fmt.num)}</Text></View>
              <View><Text style={S.miniL}>Followers</Text><Text style={S.miniV}>{metricText(metrics.followers, fmt.num)}</Text></View>
              <View><Text style={S.miniL}>Shares</Text><Text style={S.miniV}>{metricText(metrics.shares, fmt.num)}</Text></View>
            </View>
          </View>
          <Text style={S.section}>Seus sons</Text>
          {(analytics.top_releases || []).length === 0 ? <Text style={S.empty}>Nenhum som disponível ainda. Lance uma música.</Text> :
            (analytics.top_releases || []).map((release: any) => (
              <View key={release.release_id} style={S.analyRow}>
                <View style={{ flex: 1 }}>
                  <Text style={S.analyT}>{release.title}</Text>
                  <Text style={S.analyS}>Métricas de uso ainda não registradas pelo backend.</Text>
                </View>
              </View>
            ))}
          <Text style={S.section}>Contrato de verdade</Text>
          <View style={S.statCard}>
            <Text style={S.statCardL}>Fonte</Text>
            <Text style={S.statCardV}>Backend</Text>
          </View>
          <View style={S.statCard}>
            <Text style={S.statCardL}>Versão</Text>
            <Text style={S.statCardV}>{analytics.version}</Text>
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ============================================================================
// STYLES
// ============================================================================
const S = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", alignItems: "center", backgroundColor: "#000" },
  backBtn: { width: 36, height: 36, borderRadius: 18, backgroundColor: "rgba(255,255,255,0.1)", alignItems: "center", justifyContent: "center" },
  empty: { color: "#666", fontFamily: font.body, padding: 24, textAlign: "center" },

  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, paddingVertical: 12 },
  headerT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  section: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16, marginTop: 18, marginBottom: 10, paddingHorizontal: 16 },

  float: { position: "absolute", left: 16, right: 16, flexDirection: "row", alignItems: "center", zIndex: 10, justifyContent: "space-between" },
  tabT: { color: "#fff8", fontFamily: font.display, fontWeight: "800", fontSize: 16 },
  tabBar: { height: 3, backgroundColor: "#fff", marginTop: 4, borderRadius: 2, width: "100%" },

  subTabs: { flexDirection: "row", paddingHorizontal: 16, gap: 8, paddingBottom: 4 },
  subTab: { flex: 1, backgroundColor: "#141414", paddingVertical: 12, borderRadius: 10, alignItems: "center", gap: 4 },
  subTabT: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 11 },

  tagChip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999 },
  tagChipT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 12 },

  featRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 10 },
  smallAvatar: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  avT: { color: "#fff", fontFamily: font.display, fontWeight: "900" },
  featAuthor: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  featDesc: { color: "#888", fontFamily: font.body, fontSize: 12, marginTop: 1 },
  featLikes: { color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 12 },

  soundRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 10 },
  soundPos: { color: "#666", fontFamily: font.display, fontWeight: "900", fontSize: 18, width: 36 },
  soundT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  soundArt: { color: "#888", fontFamily: font.body, fontSize: 12, marginTop: 2 },
  soundUses: { color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  soundUsesL: { color: "#666", fontFamily: font.body, fontSize: 10 },
  soundBigT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 20 },
  soundBigA: { color: "#aaa", fontFamily: font.body, fontSize: 14, marginTop: 4 },
  soundBigC: { color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 13, marginTop: 6 },

  challCard: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  challIcon: { width: 50, height: 50, borderRadius: 10, alignItems: "center", justifyContent: "center" },
  challIconT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 22 },
  challT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  challM: { color: "#aaa", fontFamily: font.body, fontSize: 12, marginTop: 2 },
  challStat: { color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 11, marginTop: 4 },
  challHero: { padding: 22, paddingTop: 28, position: "relative", overflow: "hidden", margin: 16, borderRadius: 14 },
  challHeroOrb: { position: "absolute", width: 180, height: 180, borderRadius: 100, top: -50, left: -50, backgroundColor: "#ffffff22" },
  challTag: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 22 },
  challSound: { color: "#fff", fontFamily: font.body, fontSize: 14, marginTop: 8 },
  challArt: { color: "#fff", fontFamily: font.body, fontSize: 13, opacity: 0.8 },
  challVids: { color: "#fff", fontFamily: font.display, fontWeight: "800", marginTop: 12 },

  liveCard: { width: (SCREEN_W - 36) / 2, margin: 6, borderRadius: 8, overflow: "hidden", position: "relative" },
  liveBadge: { position: "absolute", top: 10, left: 10, backgroundColor: "#FF0050", paddingHorizontal: 8, paddingVertical: 3, borderRadius: 4 },
  liveBadgeT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 10 },
  liveInfo: { position: "absolute", bottom: 10, left: 10, right: 10 },
  liveAuthor: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  liveViewers: { color: "#fff", fontFamily: font.body, fontSize: 11, opacity: 0.9, marginTop: 2 },

  inboxRow: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  inboxT: { color: "#fff", fontFamily: font.body, fontSize: 13 },
  inboxW: { color: "#666", fontFamily: font.body, fontSize: 11, marginTop: 2 },

  bottomNav: { flexDirection: "row", backgroundColor: "#000", borderTopWidth: 0.5, borderTopColor: "#222", paddingVertical: 8, position: "absolute", bottom: 0, left: 0, right: 0 },
  navL: { fontFamily: font.body, fontSize: 10, fontWeight: "600" },

  // Profile
  profileRing: { padding: 3, borderWidth: 3, borderColor: "#fff", borderRadius: 60 },
  profileAvatar: { width: 100, height: 100, borderRadius: 50, alignItems: "center", justifyContent: "center" },
  profileAvatarT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 42 },
  profileName: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 18, marginTop: 12 },
  profileHandle: { color: "#aaa", fontFamily: font.body, fontSize: 13, marginTop: 2 },
  statsRow: { flexDirection: "row", alignItems: "center", gap: 14, marginTop: 14 },
  statDiv: { width: 1, height: 30, backgroundColor: "#333" },
  statNum: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  statL: { color: "#aaa", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  editBtn: { borderWidth: 1, borderColor: "#333", paddingHorizontal: 22, paddingVertical: 8, borderRadius: 8, marginTop: 14, flexDirection: "row", alignItems: "center" },
  editBtnT: { color: "#fff", fontFamily: font.display, fontWeight: "800" },
  profileBio: { color: "#fff", fontFamily: font.body, fontSize: 13, marginTop: 14, textAlign: "center", paddingHorizontal: 32 },
  profTabs: { flexDirection: "row", borderBottomWidth: 0.5, borderBottomColor: "#222" },
  profTab: { flex: 1, paddingVertical: 12, alignItems: "center", borderBottomWidth: 2, borderBottomColor: "transparent" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 2, padding: 2 },
  gridCell: { width: (SCREEN_W - 6) / 3, height: (SCREEN_W - 6) / 3 },
  gridStat: { position: "absolute", bottom: 4, left: 6, flexDirection: "row", alignItems: "center", gap: 3 },
  gridStatT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 11 },

  // Video
  video: { width: SCREEN_W, position: "relative", overflow: "hidden" },
  backdrop: { ...StyleSheet.absoluteFillObject, opacity: 0.5 },
  blob: { position: "absolute", width: 200, height: 200, borderRadius: 120 },
  info: { position: "absolute", left: 16, right: 80 },
  userN: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  desc: { color: "#fff", fontFamily: font.body, fontSize: 14, marginTop: 8, opacity: 0.95 },
  soundChip: { flexDirection: "row", alignItems: "center", gap: 6, marginTop: 14, backgroundColor: "#0008", paddingHorizontal: 10, paddingVertical: 6, borderRadius: 14, alignSelf: "flex-start" },
  soundChipT: { color: "#fff", fontFamily: font.body, fontSize: 12, maxWidth: 200 },
  actions: { position: "absolute", right: 14, alignItems: "center" },
  actionT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 11, marginTop: 4 },
  spinAv: { marginTop: 8 },
  avSpin: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: "#fff" },
  avSpinT: { color: "#fff", fontFamily: font.display, fontWeight: "900" },

  // Analytics
  analyticsHero: { backgroundColor: "#1A0A18", margin: 16, padding: 18, borderRadius: 14, borderWidth: 1, borderColor: "#FF005044" },
  analyticsHeroL: { color: "#888", fontFamily: font.display, fontWeight: "800", fontSize: 11, letterSpacing: 1 },
  analyticsHeroV: { color: "#FF0050", fontFamily: font.display, fontWeight: "900", fontSize: 32, marginTop: 6 },
  miniL: { color: "#888", fontFamily: font.body, fontSize: 11 },
  miniV: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16, marginTop: 2 },
  analyRow: { flexDirection: "row", gap: 12, padding: 14, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  analyT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  analyS: { color: "#888", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  viralBar: { height: 4, backgroundColor: "#222", borderRadius: 2, marginTop: 8, overflow: "hidden" },
  viralFill: { height: "100%", backgroundColor: "#FF0050" },
  viralLbl: { color: "#aaa", fontFamily: font.body, fontSize: 10, marginTop: 4 },
  statCard: { flexDirection: "row", justifyContent: "space-between", paddingHorizontal: 16, paddingVertical: 14, borderBottomWidth: 0.5, borderBottomColor: "#222" },
  statCardL: { color: "#fff", fontFamily: font.body, fontSize: 14 },
  statCardV: { color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
});
