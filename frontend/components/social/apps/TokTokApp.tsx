import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, FlatList } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { PhoneStatusBar } from "@/src/phone";
import { BackBtn } from "@/components/social/_shell";
import { CoverBlock, SCREEN_H, SCREEN_W } from "./shared";
import { s } from "./styles";

// =============== TOKTOK (TikTok) — Multi-screen ===============
export function TokTok({ aid, state, router }: any) {
  const [view, setView] = useState<"foryou" | "discover" | "inbox" | "profile">("foryou");
  const [topTab, setTopTab] = useState<"foryou" | "following">("foryou");
  const [feed, setFeed] = useState<any[]>([]);
  const [trending, setTrending] = useState<any>(null);
  const [soundOpen, setSoundOpen] = useState<any | null>(null);
  const [truth, setTruth] = useState<any>(null);
  const insets = useSafeAreaInsets();
  const artist = state?.artist;

  const load = useCallback(async () => {
    const [f, t, canonical] = await Promise.all([api.worldFeed(aid, "toktok"), api.worldTrending(aid), api.frontendTruth(aid)]);
    setFeed(f.items || []); setTrending(t); setTruth(canonical);
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (soundOpen) return <TokSoundPage sound={soundOpen} feed={feed} onBack={() => setSoundOpen(null)} state={state} />;

  // ── FOR YOU (vertical feed) ──
  if (view === "foryou") {
    const filtered = topTab === "following" ? feed.filter((p: any) => p.is_player || p.kind === "npc_post") : feed;
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <FlatList
          data={filtered.length > 0 ? filtered : [{ id: "empty", content: "Avance a semana para ver vídeos virais 🎬", author: "TokTok", likes: 0, comments: 0, reposts: 0 }]}
          pagingEnabled
          showsVerticalScrollIndicator={false}
          keyExtractor={(x: any) => x.id}
          snapToInterval={SCREEN_H}
          decelerationRate="fast"
          getItemLayout={(_, i) => ({ length: SCREEN_H, offset: SCREEN_H * i, index: i })}
          renderItem={({ item }: any) => <TokTokVideo p={item} insets={insets} />}
        />
        {/* Top floating header (For You / Following) */}
        <View style={[s.tokFloat, { top: (insets.top || 12) + 6 }]}>
          <BackBtn onPress={() => router.back()} />
          <View style={{ flexDirection: "row", gap: 18 }}>
            {[["following", "Seguindo"], ["foryou", "Para Você"]].map(([k, l]: any) => (
              <Pressable key={k} testID={`tok-top-${k}`} onPress={() => setTopTab(k)}>
                <Text style={[s.tokTabT, topTab === k && { color: "#fff" }]}>{l}</Text>
                {topTab === k && <View style={s.tokTabBar} />}
              </Pressable>
            ))}
          </View>
          <View style={{ width: 36 }} />
        </View>
        {/* Bottom nav */}
        <TokBottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  // ── DISCOVER ──
  if (view === "discover") {
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={s.tokHeader}>
            <BackBtn onPress={() => router.back()} />
            <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>Descobrir</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 100 }}>
            <View style={s.tokSearchBar}>
              <Ionicons name="search" size={18} color="#888" />
              <Text style={{ color: "#888", fontFamily: font.body }}>Buscar sons, criadores, hashtags</Text>
            </View>
            <Text style={[s.tokSection, { marginTop: 22 }]}>Sons em alta</Text>
            {(trending?.sounds || []).slice(0, 12).map((sd: any, i: number) => (
              <Pressable key={i} testID={`tok-sound-${i}`} onPress={() => setSoundOpen(sd)} style={s.tokSoundRow}>
                <Text style={s.tokSoundPos}>#{i + 1}</Text>
                <CoverBlock b64={sd.cover_b64} color={sd.cover_color} size={50} title={sd.title} />
                <View style={{ flex: 1 }}>
                  <Text style={[s.tokSoundT, sd.is_player && { color: "#FF0050" }]} numberOfLines={1}>{sd.title}</Text>
                  <Text style={s.tokSoundArt}>{sd.artist}</Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={s.tokSoundUse}>{fmt.num(sd.streams)}</Text>
                  <Text style={{ color: "#666", fontFamily: font.body, fontSize: 9 }}>streams</Text>
                </View>
              </Pressable>
            ))}
            <Text style={[s.tokSection, { marginTop: 22 }]}>Challenges em alta</Text>
            {(trending?.hashtags || []).slice(0, 5).map((h: any, i: number) => (
              <View key={i} style={s.tokChall}>
                <View style={[s.tokChallIcon, { backgroundColor: ["#FF0050", "#25F4EE", "#FE2C55"][i % 3] }]}>
                  <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900" }}>#</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={s.tokChallT} numberOfLines={1}>{h.tag}</Text>
                  <Text style={s.tokChallM}>{h.category}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color="#888" />
              </View>
            ))}
          </ScrollView>
        </SafeAreaView>
        <TokBottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  // ── INBOX ──
  if (view === "inbox") {
    const interactions = feed.filter((p: any) => p.is_fan || p.kind === "fan_comment").slice(0, 20);
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={s.tokHeader}>
            <BackBtn onPress={() => router.back()} />
            <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>Caixa de entrada</Text>
            <View style={{ width: 36 }} />
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
            {interactions.length === 0 ? (
              <Text style={s.empty}>Sem novidades. Lance um sound para ver atividade aqui.</Text>
            ) : interactions.map((n: any) => (
              <View key={n.id} style={s.tokInboxRow}>
                <View style={[s.lensAvatar, { backgroundColor: "#FF0050" }]}>
                  <Text style={s.lensAvatarT}>{(n.author || "?").charAt(0)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={s.tokInboxT}><Text style={{ fontWeight: "900" }}>{n.author}</Text>: &quot;{n.content}&quot;</Text>
                  <Text style={s.tokInboxW}>sem {n.week}</Text>
                </View>
                <Ionicons name="heart" size={16} color="#FF0050" />
              </View>
            ))}
          </ScrollView>
        </SafeAreaView>
        <TokBottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  // ── PROFILE ──
  if (view === "profile") {
    const myPosts = feed.filter((p: any) => p.is_player);
    const totalLikes = myPosts.reduce((a, b) => a + (b.likes || 0), 0);
    const tokMetrics = truth?.platforms?.toktok || {};
    return (
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
          <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
          <View style={s.tokHeader}>
            <BackBtn onPress={() => router.back()} />
            <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>@{(artist?.stage_name || "").toLowerCase().replace(/\s+/g, "")}</Text>
            <Ionicons name="menu" size={22} color="#fff" />
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
            <View style={{ alignItems: "center", paddingVertical: 18 }}>
              <View style={[s.lensProfRing, { borderColor: "#fff" }]}>
                <View style={[s.lensProfAvatar, { backgroundColor: "#FF0050" }]}>
                  <Text style={s.lensProfAvatarT}>{(artist?.stage_name || "?").charAt(0)}</Text>
                </View>
              </View>
              <Text style={[s.lensProfName, { color: "#fff", marginTop: 12 }]}>{artist?.stage_name || "—"}</Text>
              <Text style={s.lensProfHandle}>@{(artist?.stage_name || "").toLowerCase().replace(/\s+/g, "")}</Text>
              <View style={s.tokStatsRow}>
                <View style={{ alignItems: "center" }}><Text style={s.tokStatNum}>{metricText(tokMetrics.following, fmt.num)}</Text><Text style={s.tokStatLbl}>Seguindo</Text></View>
                <View style={{ width: 1, height: 30, backgroundColor: "#333" }} />
                <View style={{ alignItems: "center" }}><Text style={s.tokStatNum}>{metricText(tokMetrics.followers, fmt.num)}</Text><Text style={s.tokStatLbl}>Seguidores</Text></View>
                <View style={{ width: 1, height: 30, backgroundColor: "#333" }} />
                <View style={{ alignItems: "center" }}><Text style={s.tokStatNum}>{fmt.num(totalLikes)}</Text><Text style={s.tokStatLbl}>Curtidas</Text></View>
              </View>
              <Pressable style={s.tokEditBtn}><Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "800" }}>Editar perfil</Text></Pressable>
              <Text style={[s.lensProfBio, { color: "#fff", marginTop: 12, textAlign: "center" }]}>{artist?.genre} 🎤 · {metricText(tokMetrics.video_views, fmt.num)} views totais</Text>
            </View>
            <View style={s.lensProfTabs}>
              <View style={[s.lensProfTab, { borderBottomColor: "#fff" }]}><Ionicons name="grid" size={18} color="#fff" /></View>
              <View style={s.lensProfTab}><Ionicons name="lock-closed-outline" size={18} color="#888" /></View>
              <View style={s.lensProfTab}><Ionicons name="heart-outline" size={18} color="#888" /></View>
            </View>
            <View style={s.lensGrid}>
              {myPosts.length === 0 ? <Text style={s.empty}>Sem vídeos ainda. Crie posts no Pulse ou avance a semana.</Text> :
                myPosts.map((p: any) => (
                  <View key={p.id} style={[s.lensGridCell, { position: "relative" }]}>
                    <CoverBlock color="#FF0050" size={(SCREEN_W - 6) / 3} title={p.author} />
                    <View style={{ position: "absolute", bottom: 4, left: 6, flexDirection: "row", alignItems: "center", gap: 3 }}>
                      <Ionicons name="play" size={11} color="#fff" />
                      <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 11 }}>{fmt.num(p.likes || 0)}</Text>
                    </View>
                  </View>
                ))}
            </View>
          </ScrollView>
        </SafeAreaView>
        <TokBottomNav view={view} setView={setView} insets={insets} />
      </View>
    );
  }

  return null;
}

function TokBottomNav({ view, setView, insets }: any) {
  return (
    <View style={[s.tokBottomNav, { paddingBottom: 8 + (insets?.bottom || 0) }]}>
      {[["foryou","home","Home"],["discover","compass","Descobrir"],["inbox","chatbubble","Inbox"],["profile","person","Perfil"]].map(([k,ic,l]: any) => (
        <Pressable key={k} testID={`tok-nav-${k}`} onPress={() => setView(k)} style={{ flex: 1, alignItems: "center", gap: 2 }}>
          <Ionicons name={view === k ? ic : `${ic}-outline` as any} size={22} color="#fff" />
          <Text style={[s.tokNavLbl, { color: view === k ? "#fff" : "#888" }]}>{l}</Text>
        </Pressable>
      ))}
    </View>
  );
}

function TokTokVideo({ p, insets }: any) {
  const colors_ = ["#FF0050", "#7B3CFF", "#00E5FF", "#FF6B35", "#1DB954"];
  const c = colors_[(p.author || "x").length % colors_.length];
  return (
    <View style={[s.tokVideo, { height: SCREEN_H }]}>
      <View style={[s.tokBackdrop, { backgroundColor: c }]} />
      <View style={[s.tokBlob, { backgroundColor: "#000", top: 100, left: -100 }]} />
      <View style={[s.tokBlob, { backgroundColor: "#fff", opacity: 0.1, bottom: 200, right: -80 }]} />

      <View style={[s.tokInfo, { bottom: 130 + (insets.bottom || 0) }]}>
        <Text style={s.tokUser}>@{(p.handle || "").replace("@", "") || "user"}</Text>
        <Text style={s.tokDesc}>{p.content}</Text>
        {p.release_ref && (
          <View style={s.tokSoundChip}>
            <Ionicons name="musical-note" size={14} color="#fff" />
            <Text style={s.tokSoundChipT} numberOfLines={1}>{p.release_ref.title}</Text>
          </View>
        )}
      </View>
      <View style={[s.tokActions, { bottom: 150 + (insets.bottom || 0) }]}>
        <TokAction icon="heart" label={fmt.num(p.likes)} />
        <TokAction icon="chatbubble" label={fmt.num(p.comments)} />
        <TokAction icon="arrow-redo" label={fmt.num(p.reposts)} />
        <View style={s.tokAvatarSpin}>
          <View style={[s.tokAvatar, { backgroundColor: c }]}><Text style={s.tokAvatarT}>{(p.author || "?").charAt(0)}</Text></View>
        </View>
      </View>
    </View>
  );
}

function TokAction({ icon, label }: any) {
  return (
    <View style={{ alignItems: "center", marginBottom: 22 }}>
      <Ionicons name={icon} size={32} color="#fff" />
      <Text style={s.tokActionT}>{label}</Text>
    </View>
  );
}

function TokSoundPage({ sound, feed, onBack, state }: any) {
  const usingSound = feed.filter((p: any) => p.release_ref?.title === sound.title);
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={s.tokHeader}>
          <BackBtn onPress={onBack} />
          <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>Som</Text>
          <Ionicons name="share-outline" size={22} color="#fff" />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 100 }}>
          <View style={{ flexDirection: "row", padding: 16, gap: 14, alignItems: "center" }}>
            <CoverBlock b64={sound.cover_b64} color={sound.cover_color || "#FF0050"} size={100} title={sound.title} />
            <View style={{ flex: 1 }}>
              <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 17 }}>{sound.title}</Text>
              <Text style={{ color: "#aaa", fontFamily: font.body, fontSize: 13, marginTop: 4 }}>{sound.artist}</Text>
              <Text style={{ color: "#FF0050", fontFamily: font.display, fontWeight: "800", fontSize: 12, marginTop: 6 }}>{fmt.num(sound.streams || 0)} streams</Text>
            </View>
          </View>
          <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 16, marginBottom: 16 }}>
            <Pressable style={[s.tokEditBtn, { flex: 1, backgroundColor: "#FF0050", borderWidth: 0 }]}>
              <Ionicons name="add" size={18} color="#fff" />
              <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "800", marginLeft: 4 }}>Adicionar aos favoritos</Text>
            </Pressable>
            <Pressable style={[s.tokEditBtn, { paddingHorizontal: 16 }]}>
              <Ionicons name="bookmark" size={18} color="#fff" />
            </Pressable>
          </View>
          <Text style={[s.tokSection, { paddingHorizontal: 16 }]}>Vídeos usando este som</Text>
          <View style={s.lensGrid}>
            {usingSound.length === 0 ? <Text style={s.empty}>Ninguém usou ainda. Seja o primeiro 🎤</Text> :
              usingSound.map((p: any, i: number) => (
                <View key={p.id} style={[s.lensGridCell, { position: "relative" }]}>
                  <CoverBlock color={["#FF0050", "#7B3CFF"][i % 2]} size={(SCREEN_W - 6) / 3} title={p.author} />
                  <View style={{ position: "absolute", bottom: 4, left: 6, flexDirection: "row", alignItems: "center", gap: 3 }}>
                    <Ionicons name="play" size={11} color="#fff" />
                    <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 11 }}>{fmt.num(p.likes || 0)}</Text>
                  </View>
                </View>
              ))}
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}
