import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, ActivityIndicator, TextInput, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { metricText } from "@/src/canonicalTruth";
import { PhoneStatusBar } from "@/src/phone";
import { BackBtn } from "@/components/social/_shell";
import { CoverBlock, SCREEN_H, SCREEN_W } from "./shared";
import { s } from "./styles";

// =============== LENS (Instagram) — Multi-screen ===============
export function Lens({ aid, state, router }: any) {
  const [view, setView] = useState<"feed" | "reels" | "explore" | "profile">("feed");
  const [feed, setFeed] = useState<any[]>([]);
  const [stories, setStories] = useState<any[]>([]);
  const [postOpen, setPostOpen] = useState<any | null>(null);
  const [storyOpen, setStoryOpen] = useState<any | null>(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [text, setText] = useState("");
  const [posting, setPosting] = useState(false);
  const [truth, setTruth] = useState<any>(null);
  const artist = state?.artist;

  const load = useCallback(async () => {
    const [f, st, canonical] = await Promise.all([api.worldFeed(aid, "lens"), api.worldStories(aid), api.frontendTruth(aid)]);
    setFeed(f.items || []); setStories(st.stories || []); setTruth(canonical);
  }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const post = async () => {
    if (!text.trim()) return;
    setPosting(true);
    try { await api.socialPost(aid, "lens", text.trim(), "photo"); setText(""); setComposeOpen(false); await load(); }
    finally { setPosting(false); }
  };

  const playerPosts = feed.filter((p) => p.is_player);

  // Post detail
  if (postOpen) return <LensPostDetail p={postOpen} onBack={() => setPostOpen(null)} state={state} />;
  if (storyOpen) return <LensStoryView story={storyOpen} onBack={() => setStoryOpen(null)} state={state} />;

  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />

        {/* Header */}
        <View style={s.lensHeader}>
          <BackBtn onPress={() => router.back()} />
          <Text style={s.lensLogo}>Lens</Text>
          <Pressable testID="lens-create" onPress={() => setComposeOpen(true)}>
            <Ionicons name="add-circle-outline" size={26} color="#fff" />
          </Pressable>
        </View>

        {/* FEED view */}
        {view === "feed" && (
          <ScrollView contentContainerStyle={{ paddingBottom: 160 }}>
            <FlatList
              data={[{ id: "your", isYou: true }, ...stories]}
              horizontal showsHorizontalScrollIndicator={false}
              keyExtractor={(x) => x.id}
              contentContainerStyle={{ paddingHorizontal: 14, paddingVertical: 12, gap: 14 }}
              style={{ flexGrow: 0, maxHeight: 110 }}
              renderItem={({ item }: any) => (
                <Pressable onPress={() => !item.isYou && setStoryOpen(item)} style={{ alignItems: "center", width: 70 }}>
                  <View style={[s.storyRing, item.isYou && { borderColor: "#444" }]}>
                    <View style={s.storyInner}>
                      {item.isYou ? <Ionicons name="add" size={22} color="#fff" /> : <CoverBlock b64={item.cover_b64} color={item.cover_color} size={62} title={item.author} />}
                    </View>
                  </View>
                  <Text style={s.storyLabel} numberOfLines={1}>{item.isYou ? "Sua story" : item.author}</Text>
                </Pressable>
              )}
            />
            {feed.length === 0 ? <Text style={s.empty}>Avance a semana ou compartilhe uma foto.</Text> :
              feed.map((p) => <LensCard key={p.id} p={p} onPress={() => setPostOpen(p)} />)}
          </ScrollView>
        )}

        {/* REELS view */}
        {view === "reels" && (
          <FlatList
            data={stories.length ? stories : [{ id: "empty", author: "Avance a semana", content: "Reels chegando..." }]}
            pagingEnabled showsVerticalScrollIndicator={false}
            keyExtractor={(x) => x.id}
            renderItem={({ item }) => <LensReel s={item} />}
          />
        )}

        {/* EXPLORE view */}
        {view === "explore" && (
          <ScrollView contentContainerStyle={{ paddingBottom: 160 }}>
            <View style={s.lensGrid}>
              {feed.map((p, i) => (
                <Pressable key={p.id} onPress={() => setPostOpen(p)} style={s.lensGridCell}>
                  <CoverBlock color={["#E1306C", "#7B3CFF", "#FF6B35", "#00E5FF", "#FFB400"][i % 5]} size={(SCREEN_W - 6) / 3} title={p.author} />
                </Pressable>
              ))}
            </View>
          </ScrollView>
        )}

        {/* PROFILE view */}
        {view === "profile" && (
          <ScrollView contentContainerStyle={{ paddingBottom: 160 }}>
            <View style={{ padding: 16, alignItems: "center" }}>
              <View style={s.lensProfRing}>
                <View style={[s.lensProfAvatar, { backgroundColor: "#E1306C" }]}>
                  <Text style={s.lensProfAvatarT}>{(artist?.stage_name || "?").charAt(0)}</Text>
                </View>
              </View>
              <Text style={s.lensProfName}>{artist?.stage_name || "—"}</Text>
              <Text style={s.lensProfHandle}>@{(artist?.stage_name || "").toLowerCase().replace(/\s+/g, "")}</Text>
              <Text style={s.lensProfBio}>{artist?.genre} · construindo um império 🎤</Text>
              <View style={s.lensStatsRow}>
                <View style={{ alignItems: "center" }}><Text style={s.lensStatNum}>{playerPosts.length}</Text><Text style={s.lensStatLbl}>posts</Text></View>
                <View style={{ alignItems: "center" }}><Text style={s.lensStatNum}>{metricText(truth?.platforms?.lens?.followers, fmt.num)}</Text><Text style={s.lensStatLbl}>seguidores</Text></View>
                <View style={{ alignItems: "center" }}><Text style={s.lensStatNum}>{metricText(truth?.platforms?.lens?.following, fmt.num)}</Text><Text style={s.lensStatLbl}>seguindo</Text></View>
              </View>
            </View>
            <View style={s.lensProfTabs}>
              <View style={[s.lensProfTab, { borderBottomColor: "#fff" }]}><Ionicons name="grid" size={18} color="#fff" /></View>
              <View style={s.lensProfTab}><Ionicons name="film-outline" size={18} color="#888" /></View>
              <View style={s.lensProfTab}><Ionicons name="person-outline" size={18} color="#888" /></View>
            </View>
            <View style={s.lensGrid}>
              {playerPosts.length === 0 ? <Text style={s.empty}>Sem posts ainda. Toque em + acima.</Text> :
                playerPosts.map((p, i) => (
                  <Pressable key={p.id} onPress={() => setPostOpen(p)} style={s.lensGridCell}>
                    <CoverBlock color={["#E1306C", "#7B3CFF", "#FF6B35"][i % 3]} size={(SCREEN_W - 6) / 3} title={p.author} />
                  </Pressable>
                ))}
            </View>
          </ScrollView>
        )}

        {/* Bottom tabs */}
        <View style={s.lensBottomTabs}>
          {[["feed","home","Feed"],["reels","film","Reels"],["explore","compass","Explorar"],["profile","person-circle","Perfil"]].map(([k,ic]: any) => (
            <Pressable key={k} testID={`lens-nav-${k}`} onPress={() => setView(k)} style={s.lensNavBtn}>
              <Ionicons name={view === k ? ic : `${ic}-outline` as any} size={24} color={view === k ? "#fff" : "#888"} />
            </Pressable>
          ))}
        </View>

        {composeOpen && (
          <View style={s.composeOverlay}>
            <View style={s.composeBox}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
                <Pressable onPress={() => setComposeOpen(false)}><Text style={{ color: "#fff", fontFamily: font.display, fontSize: 15 }}>Cancelar</Text></Pressable>
                <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>Novo post</Text>
                <Pressable testID="lens-submit" disabled={!text.trim() || posting} onPress={post}>
                  {posting ? <ActivityIndicator color="#E1306C" /> : <Text style={{ color: "#E1306C", fontFamily: font.display, fontWeight: "900", fontSize: 15 }}>Compartilhar</Text>}
                </Pressable>
              </View>
              <View style={{ height: 180, borderRadius: 14, backgroundColor: "#1A1A1A", alignItems: "center", justifyContent: "center", marginBottom: 12 }}>
                <Ionicons name="image-outline" size={42} color="#666" />
                <Text style={{ color: "#666", fontFamily: font.body, marginTop: 6 }}>Pré-visualização</Text>
              </View>
              <TextInput testID="lens-input" multiline autoFocus value={text} onChangeText={setText} placeholder="Escreva uma legenda..." placeholderTextColor="#666" style={s.composeInput} maxLength={2200} />
            </View>
          </View>
        )}
      </SafeAreaView>
    </View>
  );
}

function LensCard({ p, onPress }: any) {
  const colors_ = ["#E1306C", "#7B3CFF", "#FF6B35", "#FFB400", "#00E5FF"];
  const c = colors_[(p.author || "").length % colors_.length];
  return (
    <View style={s.lensPost}>
      <View style={s.lensPostHeader}>
        <View style={[s.lensAvatar, { backgroundColor: c }]}><Text style={s.lensAvatarT}>{(p.author || "?").charAt(0)}</Text></View>
        <View style={{ flex: 1 }}>
          <Text style={s.lensName}>{p.author}{p.is_player && <Text style={{ color: "#E1306C" }}> ✓</Text>}</Text>
          <Text style={s.lensSub}>sem {p.week}</Text>
        </View>
        <Ionicons name="ellipsis-horizontal" size={18} color="#888" />
      </View>
      <Pressable onPress={onPress} style={[s.lensImage, { backgroundColor: c }]}>
        <CoverBlock b64={p.cover_b64} color={c} size={SCREEN_W - 32} title={p.author} />
      </Pressable>
      <View style={s.lensActions}>
        <Ionicons name="heart-outline" size={26} color="#fff" />
        <Ionicons name="chatbubble-outline" size={24} color="#fff" />
        <Ionicons name="paper-plane-outline" size={24} color="#fff" />
        <View style={{ flex: 1 }} />
        <Ionicons name="bookmark-outline" size={24} color="#fff" />
      </View>
      <Text style={s.lensLikes}>{fmt.num(p.likes)} curtidas</Text>
      <Text style={s.lensCap}><Text style={s.lensName}>{p.author}</Text> {p.content}</Text>
      {p.comments > 0 && <Text style={s.lensViewComments}>Ver todos os {fmt.num(p.comments)} comentários</Text>}
    </View>
  );
}

function LensPostDetail({ p, onBack, state }: any) {
  const c = ["#E1306C", "#7B3CFF", "#FF6B35"][(p.author || "").length % 3];
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={s.lensHeader}>
          <BackBtn onPress={onBack} />
          <Text style={s.lensLogo}>Publicação</Text>
          <View style={{ width: 26 }} />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 160 }}>
          <LensCard p={p} onPress={() => {}} />
          <Text style={[s.pulseSection, { paddingHorizontal: 14, paddingTop: 10 }]}>Comentários ({fmt.num(p.comments || 0)})</Text>
          {Array.from({ length: Math.min(p.comments || 0, 6) }).map((_, i) => (
            <View key={i} style={{ flexDirection: "row", gap: 10, padding: 12, paddingHorizontal: 16 }}>
              <View style={[s.lensAvatar, { backgroundColor: c, width: 28, height: 28, borderRadius: 14 }]} />
              <View style={{ flex: 1 }}>
                <Text style={{ color: "#fff", fontFamily: font.body, fontSize: 13 }}><Text style={{ fontWeight: "800" }}>fan_{i + 1}</Text>  amando essa era 🔥🎶</Text>
                <Text style={{ color: "#888", fontFamily: font.body, fontSize: 11, marginTop: 2 }}>sem {p.week}</Text>
              </View>
              <Ionicons name="heart-outline" size={14} color="#888" />
            </View>
          ))}
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

function LensReel({ s: story }: any) {
  const c = ["#E1306C", "#7B3CFF", "#FF6B35"][(story.author || "x").length % 3];
  return (
    <View style={{ width: SCREEN_W, height: SCREEN_H, backgroundColor: c, alignItems: "center", justifyContent: "center", position: "relative" }}>
      <CoverBlock b64={story.cover_b64} color={c} size={SCREEN_W * 0.85} title={story.author} />
      <View style={{ position: "absolute", bottom: 130, left: 16, right: 80 }}>
        <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 }}>@{(story.author || "").toLowerCase().replace(/\s+/g, "")}</Text>
        <Text style={{ color: "#fff", fontFamily: font.body, fontSize: 14, marginTop: 4 }}>{story.content || "—"}</Text>
      </View>
      <View style={{ position: "absolute", right: 12, bottom: 130, alignItems: "center", gap: 18 }}>
        <Ionicons name="heart" size={28} color="#fff" />
        <Ionicons name="chatbubble" size={28} color="#fff" />
        <Ionicons name="paper-plane" size={28} color="#fff" />
        <Ionicons name="ellipsis-horizontal" size={28} color="#fff" />
      </View>
    </View>
  );
}

function LensStoryView({ story, onBack }: any) {
  const c = ["#E1306C", "#7B3CFF", "#FF6B35"][(story.author || "x").length % 3];
  return (
    <View style={{ flex: 1, backgroundColor: "#000" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top", "bottom"]}>
        <View style={{ flexDirection: "row", alignItems: "center", padding: 12, gap: 10 }}>
          <View style={[s.lensAvatar, { backgroundColor: c }]}><Text style={s.lensAvatarT}>{(story.author || "?").charAt(0)}</Text></View>
          <Text style={{ color: "#fff", fontFamily: font.display, fontWeight: "800", flex: 1 }}>{story.author}</Text>
          <Pressable onPress={onBack}><Ionicons name="close" size={26} color="#fff" /></Pressable>
        </View>
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
          <CoverBlock b64={story.cover_b64} color={c} size={SCREEN_W} title={story.author} />
        </View>
        {story.content && (
          <View style={{ padding: 18 }}>
            <Text style={{ color: "#fff", fontFamily: font.body, fontSize: 15, textAlign: "center" }}>{story.content}</Text>
          </View>
        )}
      </SafeAreaView>
    </View>
  );
}
