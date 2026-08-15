import { useCallback, useEffect, useRef, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, TextInput, Image, Alert, KeyboardAvoidingView, Platform, Modal } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import { api, assetUrl } from "@/src/api";
import { font, fmt } from "@/src/theme";
import { PhoneStatusBar } from "@/src/phone";
import { BackBtn } from "@/components/social/_shell";
import { CoverBlock, SCREEN_W, VerifiedBadge, VERIFIED_BLUE } from "./shared";
import { POINTER_EVENTS_NONE, platformBoxShadow } from "@/src/utils/platformStyles";

// =============== SPACE — public social network V1 ===============
export function Pulse({ aid, state, router, initialProfileId }: any) {
  return <Space aid={aid} state={state} router={router} initialProfileId={initialProfileId} />;
}

type SpaceView = "home" | "explore" | "notifications" | "profile";
type SpaceTab = "foryou" | "following" | "latest";

function imgUri(value?: string | null): string | undefined {
  if (!value) return undefined;
  const v = String(value);
  if (v.startsWith("data:") || v.startsWith("http://") || v.startsWith("https://")) return v;
  if (v.startsWith("/")) return assetUrl(v);
  return `data:image/png;base64,${v}`;
}

function avatarInitial(name?: string | null): string {
  return (name || "?").trim().charAt(0).toUpperCase() || "?";
}

// Regex for detecting @mentions (letters/digits/underscore, min 2 chars). We
// intentionally accept unicode letters via a broad pattern that still keeps
// separators safe (spaces, punctuation).
const MENTION_RE = /(@[A-Za-z0-9_][A-Za-z0-9_.]{1,29})/g;
const MENTION_BLUE = "#1DA1F2";

function renderBodyWithMentions(body: string, baseStyle: any, mentionStyle?: any) {
  if (!body) return null;
  const parts = body.split(MENTION_RE);
  return parts.map((seg, idx) => {
    if (idx % 2 === 1) {
      return <Text key={idx} style={[baseStyle, mentionStyle || { color: MENTION_BLUE, fontWeight: "700" }]}>{seg}</Text>;
    }
    return <Text key={idx} style={baseStyle}>{seg}</Text>;
  });
}

function Space({ aid, state, router, initialProfileId }: any) {
  const [view, setView] = useState<SpaceView>("home");
  const [tab, setTab] = useState<SpaceTab>("foryou");
  const [feed, setFeed] = useState<any[]>([]);
  const [explore, setExplore] = useState<any>(null);
  const [notifs, setNotifs] = useState<any[]>([]);
  const [profile, setProfile] = useState<any>(null);
  const [selectedProfileId, setSelectedProfileId] = useState<string | null>(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [editProfileOpen, setEditProfileOpen] = useState(false);
  const [promoteTargetPost, setPromoteTargetPost] = useState<any | null>(null);
  const [activePost, setActivePost] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [profileTab, setProfileTab] = useState<"posts" | "replies" | "media" | "releases">("posts");
  const loadedViews = useRef({ feed: false, explore: false, notifications: false, profile: false });
  const loadedFeedTab = useRef<SpaceTab | null>(null);
  const insets = useSafeAreaInsets();

  // Sprint 2.4 performance fix: Space previously fetched feed + explore +
  // notifications + profile on every focus, even when the player only opened
  // Home. Load the visible surface first and defer the other heavy payloads.
  const loadFeed = useCallback(async (force = false) => {
    if (!force && loadedViews.current.feed && loadedFeedTab.current === tab) return;
    setLoading(true);
    try {
      const f = await api.spaceFeed(aid, tab, 40);
      setFeed(f.items || []);
      loadedViews.current.feed = true;
      loadedFeedTab.current = tab;
    } catch (e) {
      console.warn("space feed", e);
    } finally {
      setLoading(false);
    }
  }, [aid, tab]);

  const loadExplore = useCallback(async (force = false) => {
    if (!force && loadedViews.current.explore && explore) return;
    setLoading(true);
    try {
      setExplore(await api.spaceExplore(aid));
      loadedViews.current.explore = true;
    } catch (e) {
      console.warn("space explore", e);
    } finally {
      setLoading(false);
    }
  }, [aid, explore]);

  const loadNotifications = useCallback(async (force = false) => {
    if (!force && loadedViews.current.notifications) return;
    setLoading(true);
    try {
      const n = await api.spaceNotifs(aid, 40);
      setNotifs(n.items || []);
      loadedViews.current.notifications = true;
    } catch (e) {
      console.warn("space notifications", e);
    } finally {
      setLoading(false);
    }
  }, [aid]);

  const loadSelfProfile = useCallback(async (force = false) => {
    if (!force && loadedViews.current.profile && profile && !selectedProfileId) return;
    setLoading(true);
    try {
      setProfile(await api.spaceProfile(aid));
      loadedViews.current.profile = true;
    } catch (e) {
      console.warn("space self profile", e);
    } finally {
      setLoading(false);
    }
  }, [aid, profile, selectedProfileId]);

  const refreshFeed = async () => {
    try {
      const f = await api.spaceFeed(aid, tab, 40);
      setFeed(f.items || []);
      loadedViews.current.feed = true;
      loadedFeedTab.current = tab;
    } catch {}
  };

  const openProfile = useCallback(async (profileId?: string | null) => {
    const normalized = profileId || null;
    setSelectedProfileId(normalized);
    setProfileTab("posts");
    setView("profile");
    setLoading(true);
    try {
      const p = await api.spaceProfile(aid, normalized || undefined);
      setProfile(p);
    } catch (e) {
      console.warn("space profile", e);
    } finally {
      setLoading(false);
    }
  }, [aid]);

  useFocusEffect(useCallback(() => {
    if (initialProfileId) {
      void openProfile(String(initialProfileId));
      return;
    }
    void loadFeed();
  }, [initialProfileId, loadFeed, openProfile]));

  const handleFollowProfile = async (profileId: string) => {
    try {
      const r = await api.spaceFollow(aid, profileId);
      const p = await api.spaceProfile(aid, profileId);
      setProfile({ ...p, is_following: r.following });
    } catch (e) {
      console.warn("space follow", e);
    }
  };

  const handleLike = async (post_id: string) => {
    try {
      await api.spaceLike(aid, post_id);
      refreshFeed();
    } catch {}
  };
  const handleRepost = async (post_id: string) => {
    try {
      await api.spaceRepost(aid, post_id);
      refreshFeed();
    } catch {}
  };
  const handleDelete = async (post_id: string) => {
    try {
      await api.spaceDeletePost(aid, post_id);
      await loadFeed(true);
      if (view === "profile") await loadSelfProfile(true);
      setActivePost(null);
    } catch (e: any) {
      Alert.alert("Erro", e?.message || "Não foi possível apagar.");
    }
  };
  const handlePromote = (post: any) => setPromoteTargetPost(post);

  if (activePost) {
    return (
      <SpacePostDetail
        aid={aid}
        state={state}
        post={activePost}
        onBack={() => { setActivePost(null); refreshFeed(); }}
        onLike={handleLike}
        onRepost={handleRepost}
      />
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: "#05060A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />

        {/* Header: Space logo */}
        <View style={sp.header}>
          <BackBtn onPress={() => router.back()} />
          <View style={sp.brandWrap}>
            <Ionicons name="planet" size={20} color="#7B8FFF" />
            <Text style={sp.brand}>Space</Text>
          </View>
          <View style={{ width: 36 }} />
        </View>

        {/* HOME */}
        {view === "home" && (
          <>
            <View style={sp.tabs}>
              {(["foryou", "following", "latest"] as const).map((k) => {
                const labels: any = { foryou: "Para Você", following: "Seguindo", latest: "Recente" };
                return (
                  <Pressable key={k} testID={`space-tab-${k}`} onPress={() => setTab(k)} style={sp.tab}>
                    <Text style={[sp.tabLbl, tab === k && sp.tabLblActive]}>{labels[k]}</Text>
                    {tab === k ? <View style={sp.tabBar} /> : null}
                  </Pressable>
                );
              })}
            </View>
            <ScrollView contentContainerStyle={{ paddingBottom: 180 }}>
              {loading ? (
                <ActivityIndicator color="#7B8FFF" style={{ marginTop: 50 }} />
              ) : feed.length === 0 ? (
                <View style={sp.emptyWrap}>
                  <Ionicons name="planet-outline" size={48} color="#3A4055" />
                  <Text style={sp.emptyT}>Seu feed está em silêncio.</Text>
                  <Text style={sp.emptyP}>Avance a semana ou crie seu primeiro post.</Text>
                </View>
              ) : (
                feed.map((p: any) => (
                  <SpacePost
                    key={p.id}
                    post={p}
                    onPress={() => setActivePost(p)}
                    onLike={() => handleLike(p.id)}
                    onRepost={() => handleRepost(p.id)}
                    onPromote={() => handlePromote(p)}
                    onDelete={() => handleDelete(p.id)}
                    onOpenProfile={() => openProfile(p.author_id || p.related_npc_id)}
                  />
                ))
              )}
            </ScrollView>
          </>
        )}

        {/* EXPLORE */}
        {view === "explore" && loading && !explore ? (
          <ActivityIndicator color="#7B8FFF" style={{ marginTop: 50 }} />
        ) : view === "explore" ? (
          <SpaceExplore
            aid={aid}
            explore={explore}
            onOpenPost={setActivePost}
            onOpenProfile={openProfile}
            onLike={handleLike}
            onRepost={handleRepost}
          />
        ) : null}

        {/* NOTIFICATIONS */}
        {view === "notifications" && loading && !loadedViews.current.notifications ? (
          <ActivityIndicator color="#7B8FFF" style={{ marginTop: 50 }} />
        ) : view === "notifications" ? (
          <ScrollView contentContainerStyle={{ paddingBottom: 180 }}>
            <Text style={[sp.section, { marginTop: 16 }]}>Notificações</Text>
            {notifs.length === 0 ? (
              <View style={sp.emptyWrap}>
                <Ionicons name="notifications-outline" size={42} color="#3A4055" />
                <Text style={sp.emptyT}>Sem novidades por aqui.</Text>
                <Text style={sp.emptyP}>Lance algo e o Space vai reagir.</Text>
              </View>
            ) : (
              notifs.map((n: any) => <SpaceNotif key={n.id} n={n} />)
            )}
          </ScrollView>
        ) : null}

        {/* PROFILE */}
        {view === "profile" && loading && (
          <ActivityIndicator color="#7B8FFF" style={{ marginTop: 50 }} />
        )}

        {view === "profile" && !loading && profile?.profile && (
          <ScrollView contentContainerStyle={{ paddingBottom: 180 }}>
            {selectedProfileId && (
              <Pressable testID="space-profile-back" onPress={() => { setSelectedProfileId(null); setView("explore"); }} style={sp.profileBackRow}>
                <Ionicons name="chevron-back" size={18} color="#D1D5DB" />
                <Text style={sp.profileBackText}>Voltar para Explore</Text>
              </Pressable>
            )}
            <View style={sp.banner}>
              {imgUri(profile.profile.banner_b64 || profile.profile.banner) ? (
                <Image
                  source={{ uri: imgUri(profile.profile.banner_b64 || profile.profile.banner) }}
                  style={sp.bannerImage}
                />
              ) : (
                <>
                  <View style={[sp.bannerBlob, { backgroundColor: profile.profile.primary_color || "#7B8FFF" }]} />
                  <View style={[sp.bannerBlob, { backgroundColor: "#E100FF", right: -50, bottom: -25, opacity: 0.55 }]} />
                </>
              )}
            </View>
            <View style={{ paddingHorizontal: 16, marginTop: -48 }}>
              <View style={[sp.profAvatar, { backgroundColor: profile.profile.primary_color || "#7B8FFF" }]}>
                {imgUri(profile.profile.avatar_b64 || profile.profile.avatar) ? (
                  <Image
                    source={{ uri: imgUri(profile.profile.avatar_b64 || profile.profile.avatar) }}
                    style={sp.profAvatarImg}
                    resizeMode="cover"
                  />
                ) : (
                  <Text style={sp.profAvatarT}>{avatarInitial(profile.profile.display_name)}</Text>
                )}
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginTop: 12 }}>
                <Text style={sp.profName}>{profile.profile.display_name}</Text>
                {profile.profile.verified && <VerifiedBadge size={18} />}
              </View>
              <Text style={sp.profHandle}>{profile.profile.handle}</Text>
              <Text style={sp.profBio}>{profile.profile.bio}</Text>
              <View style={{ flexDirection: "row", gap: 8, marginTop: 6, flexWrap: "wrap" }}>
                {profile.profile.country && profile.profile.country !== "—" && (
                  <View style={sp.profMetaChip}><Ionicons name="location" size={12} color="#71768B" /><Text style={sp.profMetaT}>{profile.profile.country}</Text></View>
                )}
                {profile.profile.website && (
                  <View style={sp.profMetaChip}><Ionicons name="link" size={12} color="#71768B" /><Text style={sp.profMetaT}>{profile.profile.website}</Text></View>
                )}
                {profile.profile.joined_week && (
                  <View style={sp.profMetaChip}><Ionicons name="calendar" size={12} color="#71768B" /><Text style={sp.profMetaT}>Entrou na semana {profile.profile.joined_week}</Text></View>
                )}
              </View>
              <View style={sp.profStatsRow}>
                <Text style={sp.profStatNum}>{fmt.num(profile.profile.followers)}<Text style={sp.profStatLbl}> Seguidores</Text></Text>
                <Text style={sp.profStatNum}>{fmt.num(profile.profile.following)}<Text style={sp.profStatLbl}> Seguindo</Text></Text>
                <Text style={sp.profStatNum}>{fmt.num(profile.profile.post_count)}<Text style={sp.profStatLbl}> Posts</Text></Text>
              </View>
              <View style={{ flexDirection: "row", gap: 8, marginTop: 12, flexWrap: "wrap" }}>
                {profile.is_self !== false ? (
                  <Pressable style={sp.profBtn} testID="space-edit-profile" onPress={() => setEditProfileOpen(true)}>
                    <Text style={sp.profBtnT}>Editar perfil</Text>
                  </Pressable>
                ) : (
                  <Pressable
                    style={[sp.profBtn, profile.is_following && { backgroundColor: "#7B8FFF", borderColor: "#7B8FFF" }]}
                    testID="space-follow-profile"
                    onPress={() => handleFollowProfile(profile.profile.id)}
                  >
                    <Ionicons name={profile.is_following ? "checkmark" : "person-add"} size={14} color="#fff" />
                    <Text style={sp.profBtnT}>{profile.is_following ? "Seguindo" : "Seguir"}</Text>
                  </Pressable>
                )}
                {profile.profile.monthly_listeners > 0 && (
                  <View style={[sp.profBtn, { backgroundColor: "#1DB95422", borderColor: "#1DB95455" }]}>
                    <Ionicons name="musical-notes" size={14} color="#1DB954" />
                    <Text style={[sp.profBtnT, { color: "#1DB954" }]}>{fmt.num(profile.profile.monthly_listeners)} ouvintes</Text>
                  </View>
                )}
              </View>
            </View>

            <View style={sp.profTabs}>
              {(["posts", "replies", "media", "releases"] as const).map((k) => {
                const labels: any = { posts: "Posts", replies: "Respostas", media: "Mídia", releases: "Releases" };
                return (
                  <Pressable key={k} testID={`space-prof-${k}`} onPress={() => setProfileTab(k)} style={sp.profTab}>
                    <Text style={[sp.profTabLbl, profileTab === k && sp.profTabLblActive]}>{labels[k]}</Text>
                    {profileTab === k ? <View style={sp.profTabBar} /> : null}
                  </Pressable>
                );
              })}
            </View>

            {profileTab === "posts" && (
              profile.posts.length === 0 ? (
                <View style={sp.emptyWrap}>
                  <Text style={sp.emptyT}>{profile.is_self !== false ? "Você ainda não postou nada." : "Ainda não há conversa pública aqui."}</Text>
                  <Text style={sp.emptyP}>{profile.is_self !== false ? "Divulgue sua próxima era no Space." : "Lançamentos e eventos futuros vão movimentar este perfil."}</Text>
                  {profile.is_self !== false && (
                    <Pressable testID="space-empty-create" onPress={() => setComposeOpen(true)} style={[sp.profBtn, { backgroundColor: "#7B8FFF", borderColor: "#7B8FFF", marginTop: 14 }]}>
                      <Ionicons name="create" size={14} color="#fff" />
                      <Text style={[sp.profBtnT, { color: "#fff" }]}>Criar post</Text>
                    </Pressable>
                  )}
                </View>
              ) : profile.posts.map((p: any) => (
                <SpacePost key={p.id} post={p} onPress={() => setActivePost(p)} onLike={() => handleLike(p.id)} onRepost={() => handleRepost(p.id)} onPromote={() => handlePromote(p)} onDelete={() => handleDelete(p.id)} />
              ))
            )}
            {profileTab === "replies" && (
              profile.replies.length === 0 ? <Text style={sp.smallEmpty}>Nenhuma resposta ainda.</Text>
              : profile.replies.map((p: any) => <SpacePost key={p.id} post={p} onPress={() => setActivePost(p)} onLike={() => handleLike(p.id)} onRepost={() => handleRepost(p.id)} compact />)
            )}
            {profileTab === "media" && (
              profile.media.length === 0 ? <Text style={sp.smallEmpty}>Sem posts com mídia ainda.</Text>
              : profile.media.map((p: any) => <SpacePost key={p.id} post={p} onPress={() => setActivePost(p)} onLike={() => handleLike(p.id)} onRepost={() => handleRepost(p.id)} />)
            )}
            {profileTab === "releases" && (
              profile.releases.length === 0 ? <Text style={sp.smallEmpty}>Nenhum lançamento ainda.</Text>
              : profile.releases.map((r: any) => (
                <View key={r.id} style={sp.relRow}>
                  <CoverBlock b64={r.cover_b64} imageUrl={r.cover_image_url || r.cover_asset} color={r.cover_color || "#7B8FFF"} size={56} title={r.title} />
                  <View style={{ flex: 1, marginLeft: 12 }}>
                    <Text style={sp.relTitle} numberOfLines={1}>{r.title}</Text>
                    <Text style={sp.relMeta}>{(r.release_type || "single").toUpperCase()} · sem {r.release_week}</Text>
                  </View>
                </View>
              ))
            )}
          </ScrollView>
        )}

        {/* Bottom nav */}
        <View style={[sp.bottomNav, { paddingBottom: Math.max(8, insets.bottom) }]}>
          {([
            ["home", "home", "Home"],
            ["explore", "compass", "Explore"],
            ["notifications", "notifications", "Notif."],
            ["profile", "person", "Perfil"],
          ] as const).map(([k, ic, l]) => (
            <Pressable
              key={k}
              testID={`space-nav-${k}`}
              onPress={() => {
                if (k === "profile") {
                  setSelectedProfileId(null);
                  setProfileTab("posts");
                  setView("profile");
                  loadSelfProfile();
                  return;
                }
                setView(k as SpaceView);
                if (k === "home") loadFeed();
                if (k === "explore") loadExplore();
                if (k === "notifications") loadNotifications();
              }}
              style={sp.navBtn}
            >
              <Ionicons name={(view === k ? ic : `${ic}-outline`) as any} size={22} color={view === k ? "#7B8FFF" : "#71768B"} />
              <Text style={[sp.navLbl, view === k && { color: "#7B8FFF" }]}>{l}</Text>
            </Pressable>
          ))}
        </View>

        {/* FAB */}
        <Pressable testID="space-compose-fab" onPress={() => setComposeOpen(true)} style={sp.fab}>
          <Ionicons name="add" size={28} color="#fff" />
        </Pressable>

        {composeOpen && (
          <SpaceComposer
            aid={aid}
            artistName={profile?.profile?.display_name || state?.artist?.stage_name}
            onClose={() => setComposeOpen(false)}
            onPosted={async () => { setComposeOpen(false); loadedViews.current.feed = false; loadedViews.current.profile = false; await loadFeed(true); }}
          />
        )}

        {editProfileOpen && profile?.profile && profile.is_self !== false && (
          <SpaceEditProfile
            aid={aid}
            profile={profile.profile}
            onClose={() => setEditProfileOpen(false)}
            onSaved={async () => { setEditProfileOpen(false); loadedViews.current.profile = false; await loadSelfProfile(true); }}
          />
        )}

        {promoteTargetPost && (
          <SpacePromoteSheet
            aid={aid}
            post={promoteTargetPost}
            onClose={() => setPromoteTargetPost(null)}
            onDone={async () => { setPromoteTargetPost(null); loadedViews.current.feed = false; await loadFeed(true); }}
          />
        )}
      </SafeAreaView>
    </View>
  );
}

// ── SPACE POST CARD ──
function SpacePost({ post, onPress, onLike, onRepost, onPromote, onDelete, onOpenProfile, compact = false }: any) {
  const typeColor: Record<string, string> = {
    player: "#7B8FFF",
    npc_artist: "#E100FF",
    fan: "#00E5FF",
    fanbase: "#FF6B35",
    chart_account: "#FFB400",
    critic: "#34C759",
    insider: "#A855F7",
    pop_culture: "#FF3D8A",
    system: "#71768B",
  };
  const tint = typeColor[post.author_type] || "#71768B";
  const initial = avatarInitial(post.author_name);
  const authorAvatarUri = imgUri(post.author_avatar || post.author_avatar_b64);
  const card = post.attached_music_card;
  const isPlayer = post.author_type === "player";
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <Pressable testID={`space-post-${post.id}`} onPress={onPress} style={[sp.post, compact && { paddingVertical: 10 }]}>
      <Pressable onPress={(e: any) => { e?.stopPropagation?.(); onOpenProfile?.(); }} disabled={!onOpenProfile} style={[sp.avatar, { backgroundColor: tint }]}>
        {authorAvatarUri ? <Image source={{ uri: authorAvatarUri }} style={sp.avatarImg} /> : <Text style={sp.avatarT}>{initial}</Text>}
      </Pressable>
      <View style={{ flex: 1 }}>
        <View style={sp.postHeaderRow}>
          <Pressable onPress={(e: any) => { e?.stopPropagation?.(); onOpenProfile?.(); }} disabled={!onOpenProfile} style={{ flexDirection: "row", alignItems: "center", minWidth: 0 }}>
            <Text style={sp.postName} numberOfLines={1}>{post.author_name}</Text>
            {post.author_verified && <VerifiedBadge size={13} />}
          </Pressable>
          <Text style={sp.postHandle} numberOfLines={1}>{post.author_handle} · sem {post.created_week}</Text>
          {isPlayer && (onPromote || onDelete) && (
            <Pressable testID={`space-post-menu-${post.id}`} onPress={() => setMenuOpen((v) => !v)} style={{ paddingHorizontal: 6 }} hitSlop={10}>
              <Ionicons name="ellipsis-horizontal" size={16} color="#71768B" />
            </Pressable>
          )}
        </View>
        {post.promoted && (
          <View style={sp.promotedTag}>
            <Ionicons name="rocket" size={11} color={VERIFIED_BLUE} />
            <Text style={sp.promotedT}>Impulsionado</Text>
          </View>
        )}
        <Text style={sp.postBody}>{renderBodyWithMentions(post.body || "", sp.postBody)}</Text>
        {post.media?.kind === "image" && post.media?.b64 ? (
          <Image
            source={{ uri: imgUri(post.media.b64) }}
            style={sp.postImage}
            resizeMode="cover"
            testID={`space-post-image-${post.id}`}
          />
        ) : null}
        {card && (
          <View style={sp.musicCard}>
            <CoverBlock b64={card.cover_b64} imageUrl={card.cover_image_url || card.cover_asset} color={card.cover_color || "#7B8FFF"} size={48} title={card.title} />
            <View style={{ flex: 1, marginLeft: 10 }}>
              <Text style={sp.musicTitle} numberOfLines={1}>
                {card.title}
                {(card.featured_artists || []).length > 0 && (
                  <Text style={{ color: "#7B8FFF" }}> feat. {(card.featured_artists || []).join(", ")}</Text>
                )}
              </Text>
              <Text style={sp.musicMeta} numberOfLines={1}>{(card.type || "song").toUpperCase()} · {card.artist}</Text>
            </View>
            <Ionicons name="play-circle" size={22} color="#7B8FFF" />
          </View>
        )}
        <View style={sp.actions}>
          <Pressable testID={`space-reply-${post.id}`} onPress={onPress} style={sp.actionBtn}>
            <Ionicons name="chatbubble-outline" size={14} color="#71768B" />
            <Text style={sp.actionT}>{fmt.num(post.comments || 0)}</Text>
          </Pressable>
          <Pressable testID={`space-repost-${post.id}`} onPress={onRepost} style={sp.actionBtn}>
            <Ionicons name="repeat" size={15} color="#71768B" />
            <Text style={sp.actionT}>{fmt.num(post.reposts || 0)}</Text>
          </Pressable>
          <Pressable testID={`space-like-${post.id}`} onPress={onLike} style={sp.actionBtn}>
            <Ionicons name="heart-outline" size={14} color="#71768B" />
            <Text style={sp.actionT}>{fmt.num(post.likes || 0)}</Text>
          </Pressable>
          <View style={sp.actionBtn}>
            <Ionicons name="bar-chart-outline" size={14} color="#71768B" />
            <Text style={sp.actionT}>{fmt.num(post.views || 0)}</Text>
          </View>
          {isPlayer && onPromote && (
            <Pressable testID={`space-promote-${post.id}`} onPress={onPromote} style={[sp.actionBtn, sp.promoteBtn]}>
              <Ionicons name="rocket" size={13} color={VERIFIED_BLUE} />
              <Text style={[sp.actionT, { color: VERIFIED_BLUE, fontWeight: "700" }]}>Impulsionar</Text>
            </Pressable>
          )}
        </View>
        {menuOpen && isPlayer && (
          <View style={sp.postMenu}>
            {onDelete && (
              <Pressable testID={`space-delete-${post.id}`} onPress={() => { setMenuOpen(false); Alert.alert("Apagar post?", "Essa ação não pode ser desfeita.", [
                { text: "Cancelar", style: "cancel" },
                { text: "Apagar", style: "destructive", onPress: onDelete },
              ]); }} style={sp.postMenuItem}>
                <Ionicons name="trash" size={14} color="#FF6B6B" />
                <Text style={[sp.postMenuT, { color: "#FF6B6B" }]}>Apagar</Text>
              </Pressable>
            )}
          </View>
        )}
      </View>
    </Pressable>
  );
}

function SpaceNotif({ n }: any) {
  const iconMap: Record<string, string> = {
    post_viral: "flame",
    hashtag_trending: "trending-up",
    music_buzz: "musical-notes",
    follower_gained: "person-add",
    chart_mention: "stats-chart",
    critic_review: "star",
    like_received: "heart",
    repost_received: "repeat",
    reply_received: "chatbubble",
    quote_received: "share",
  };
  const colorMap: Record<string, string> = {
    post_viral: "#FF6B35",
    hashtag_trending: "#7B8FFF",
    music_buzz: "#1DB954",
    follower_gained: "#00E5FF",
    chart_mention: "#FFB400",
    critic_review: "#A855F7",
  };
  const ic = (iconMap[n.notification_type] || "notifications") as any;
  const c = colorMap[n.notification_type] || "#7B8FFF";
  return (
    <View style={sp.notif}>
      <View style={[sp.notifIcon, { backgroundColor: c + "22", borderColor: c + "55" }]}>
        <Ionicons name={ic} size={18} color={c} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={sp.notifBody}>{n.body}</Text>
        <Text style={sp.notifWeek}>sem {n.created_week}</Text>
      </View>
    </View>
  );
}

function SpacePostDetail({ aid, state, post, onBack, onLike, onRepost }: any) {
  const [thread, setThread] = useState<any>(null);
  const [reply, setReply] = useState("");
  const [posting, setPosting] = useState(false);
  const load = useCallback(async () => {
    try {
      const t = await api.spaceThread(aid, post.id);
      setThread(t);
    } catch {}
  }, [aid, post.id]);
  useEffect(() => { load(); }, [load]);

  const submit = async () => {
    if (!reply.trim()) return;
    setPosting(true);
    try {
      await api.spaceReply(aid, post.id, reply.trim());
      setReply("");
      await load();
    } finally { setPosting(false); }
  };

  return (
    <View style={{ flex: 1, backgroundColor: "#05060A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <PhoneStatusBar tint="#fff" dateLabel={state?.state?.fictional_date} week={state?.state?.week} />
        <View style={sp.header}>
          <BackBtn onPress={onBack} />
          <Text style={sp.brand}>Post</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 160 }}>
          <SpacePost post={thread?.post || post} onPress={() => {}} onLike={() => onLike(post.id)} onRepost={() => onRepost(post.id)} />
          <View style={sp.statsBar}>
            <Text style={sp.statsT}>
              <Text style={sp.statsNum}>{fmt.num(post.views || 0)}</Text> visualizações  ·  <Text style={sp.statsNum}>{fmt.num(post.likes || 0)}</Text> curtidas
            </Text>
          </View>
          <Text style={[sp.section, { paddingHorizontal: 14 }]}>Respostas</Text>
          {(thread?.replies || []).length === 0 ? (
            <Text style={sp.smallEmpty}>Sem respostas ainda. Seja o primeiro.</Text>
          ) : (
            thread.replies.map((r: any) => <SpacePost key={r.id} post={r} onPress={() => {}} onLike={() => onLike(r.id)} onRepost={() => onRepost(r.id)} compact />)
          )}
        </ScrollView>
        <View style={sp.replyBar}>
          <TextInput
            testID="space-reply-input"
            value={reply}
            onChangeText={setReply}
            placeholder="Responda ao post..."
            placeholderTextColor="#71768B"
            style={sp.replyInput}
            maxLength={280}
          />
          <Pressable testID="space-reply-submit" disabled={!reply.trim() || posting} onPress={submit} style={[sp.replyBtn, (!reply.trim() || posting) && { opacity: 0.4 }]}>
            {posting ? <ActivityIndicator color="#fff" /> : <Ionicons name="arrow-up" size={18} color="#fff" />}
          </Pressable>
        </View>
      </SafeAreaView>
    </View>
  );
}

function SpaceComposer({ aid, artistName, onClose, onPosted }: any) {
  const [text, setText] = useState("");
  const [attach, setAttach] = useState<any | null>(null);
  const [attachables, setAttachables] = useState<any>({ releases: [], songs: [] });
  const [pickerOpen, setPickerOpen] = useState(false);
  const [posting, setPosting] = useState(false);
  const [imageB64, setImageB64] = useState<string | null>(null);
  const insets = useSafeAreaInsets();

  useEffect(() => {
    (async () => {
      try {
        const a = await api.spaceAttachables(aid);
        setAttachables(a);
      } catch {}
    })();
  }, [aid]);

  const pickImage = async () => {
    try {
      if (Platform.OS !== "web") {
        const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!perm.granted) {
          Alert.alert("Permissão necessária", "Conceda acesso à galeria para anexar imagens.");
          return;
        }
      }
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: "images" as any,
        allowsEditing: false,
        quality: 0.7,
        base64: true,
      });
      if (result.canceled || !result.assets?.[0]?.base64) return;
      setImageB64(result.assets[0].base64);
    } catch {
      Alert.alert("Erro", "Não foi possível escolher a imagem.");
    }
  };

  const submit = async () => {
    if (!text.trim() && !imageB64) return;
    setPosting(true);
    try {
      await api.spacePost(aid, {
        body: text.trim(),
        related_release_id: attach?.kind === "release" ? attach.id : undefined,
        related_song_id: attach?.kind === "song" ? attach.id : undefined,
        image_b64: imageB64 || undefined,
      });
      await onPosted();
    } catch (e: any) {
      Alert.alert("Erro", e.message || "Não foi possível postar.");
    } finally { setPosting(false); }
  };

  const canPost = (text.trim().length > 0 || !!imageB64) && !posting;

  return (
    <Modal visible animationType="slide" transparent onRequestClose={onClose}>
      <View style={sp.composeOverlay}>
        <KeyboardAvoidingView
          behavior={Platform.OS === "ios" ? "padding" : undefined}
          style={{ flex: 1 }}
        >
          <View style={[sp.composeBox, { paddingBottom: Math.max(16, insets.bottom) }]}>
            <View style={sp.composeHeader}>
              <Pressable onPress={onClose} testID="space-compose-cancel" hitSlop={10}>
                <Text style={sp.composeCancel}>Cancelar</Text>
              </Pressable>
              <Text style={sp.composeTitle}>Novo post</Text>
              <Pressable
                testID="space-submit"
                disabled={!canPost}
                onPress={submit}
                style={[sp.composeBtn, !canPost && { opacity: 0.4 }]}
              >
                {posting ? <ActivityIndicator color="#fff" /> : <Text style={sp.composeBtnT}>Postar</Text>}
              </Pressable>
            </View>
            <Text style={sp.composeHint}>{artistName} · público</Text>
            <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: 12 }}>
              {/* Composer input with @mention highlight overlay */}
              <View style={sp.composeInputWrap}>
                <Text
                  style={[sp.composeInput, sp.composeInputMirror, POINTER_EVENTS_NONE]}
                >
                  {renderBodyWithMentions(text || "", sp.composeInput)}
                </Text>
                <TextInput
                  testID="space-input"
                  multiline
                  autoFocus
                  value={text}
                  onChangeText={setText}
                  placeholder="O que está rolando?"
                  placeholderTextColor="#71768B"
                  selectionColor="#7B8FFF"
                  style={[sp.composeInput, { color: "transparent" }]}
                  maxLength={280}
                />
              </View>

              {imageB64 && (
                <View style={sp.composeImagePreview}>
                  <Image source={{ uri: imgUri(imageB64) }} style={sp.composeImagePreviewImg} resizeMode="cover" />
                  <Pressable
                    testID="space-image-remove"
                    onPress={() => setImageB64(null)}
                    hitSlop={10}
                    style={sp.composeImageRemove}
                  >
                    <Ionicons name="close-circle" size={26} color="#fff" />
                  </Pressable>
                </View>
              )}

              {attach ? (
                <View style={sp.composeAttach}>
                  <CoverBlock b64={attach.cover_b64} imageUrl={attach.cover_image_url || attach.cover_asset} color={attach.cover_color || "#7B8FFF"} size={44} title={attach.title} />
                  <View style={{ flex: 1, marginLeft: 10 }}>
                    <Text style={sp.musicTitle} numberOfLines={1}>{attach.title}</Text>
                    <Text style={sp.musicMeta}>{(attach.type || attach.kind || "song").toUpperCase()}</Text>
                  </View>
                  <Pressable onPress={() => setAttach(null)} testID="space-attach-remove" hitSlop={10}>
                    <Ionicons name="close-circle" size={22} color="#71768B" />
                  </Pressable>
                </View>
              ) : null}

              <View style={sp.composeActionsRow}>
                <Pressable testID="space-attach-image" onPress={pickImage} style={sp.composeIconBtn} hitSlop={8}>
                  <Ionicons name="image" size={20} color="#7B8FFF" />
                </Pressable>
                <Pressable testID="space-attach-music" onPress={() => setPickerOpen(true)} style={sp.composeIconBtn} hitSlop={8}>
                  <Ionicons name="musical-notes" size={20} color="#7B8FFF" />
                </Pressable>
                <View style={{ flex: 1 }} />
                <Text style={sp.charCount}>{280 - text.length}</Text>
              </View>
            </ScrollView>
          </View>
        </KeyboardAvoidingView>

        {/* Music/album picker rendered outside KeyboardAvoidingView so it stays above the keyboard */}
        <Modal visible={pickerOpen} animationType="slide" transparent onRequestClose={() => setPickerOpen(false)}>
          <View style={sp.pickerOverlay}>
            <Pressable style={StyleSheet.absoluteFillObject} onPress={() => setPickerOpen(false)} />
            <View style={[sp.pickerBox, { paddingBottom: Math.max(20, insets.bottom + 8) }]}>
              <View style={sp.pickerHandle} />
              <Text style={sp.pickerHeader}>Anexar do seu catálogo</Text>
              <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: 14 }}>
                {(attachables.releases || []).length === 0 && (attachables.songs || []).length === 0 ? (
                  <Text style={sp.smallEmpty}>Nada para anexar ainda. Lance ou grave uma música.</Text>
                ) : (
                  <>
                    {(attachables.releases || []).map((r: any) => (
                      <Pressable
                        key={r.id}
                        testID={`space-pick-release-${r.id}`}
                        onPress={() => { setAttach(r); setPickerOpen(false); }}
                        style={sp.pickRow}
                      >
                        <CoverBlock b64={r.cover_b64} imageUrl={r.cover_image_url || r.cover_asset} color={r.cover_color || "#7B8FFF"} size={40} title={r.title} />
                        <View style={{ flex: 1, marginLeft: 10 }}>
                          <Text style={sp.musicTitle} numberOfLines={1}>{r.title}</Text>
                          <Text style={sp.musicMeta}>{(r.type || "single").toUpperCase()} · {r.status}</Text>
                        </View>
                      </Pressable>
                    ))}
                    {(attachables.songs || []).map((sng: any) => (
                      <Pressable
                        key={sng.id}
                        testID={`space-pick-song-${sng.id}`}
                        onPress={() => { setAttach(sng); setPickerOpen(false); }}
                        style={sp.pickRow}
                      >
                        <CoverBlock b64={sng.cover_b64} imageUrl={sng.cover_image_url || sng.cover_asset} color={sng.cover_color || "#E100FF"} size={40} title={sng.title} />
                        <View style={{ flex: 1, marginLeft: 10 }}>
                          <Text style={sp.musicTitle} numberOfLines={1}>{sng.title}</Text>
                          <Text style={sp.musicMeta}>SONG · {sng.stage}{(sng.featured_artists || []).length > 0 ? ` · feat. ${sng.featured_artists.join(", ")}` : ""}</Text>
                        </View>
                      </Pressable>
                    ))}
                  </>
                )}
              </ScrollView>
            </View>
          </View>
        </Modal>
      </View>
    </Modal>
  );
}

// ── SPACE EXPLORE — Perfis em alta, Posts populares, Trends ──
function SpaceExplore({ aid, explore, onOpenPost, onOpenProfile, onLike, onRepost }: any) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<any | null>(null);
  const [searching, setSearching] = useState(false);
  const profiles = explore?.trending_profiles || explore?.top_artists || [];
  const fandoms = explore?.fandoms_in_motion || [];
  const popularPosts = explore?.popular_posts || [];

  const runSearch = async (q: string) => {
    setQuery(q);
    if (q.trim().length < 2) { setResults(null); return; }
    setSearching(true);
    try {
      const r = await api.spaceSearch(aid, q.trim());
      setResults(r);
    } catch {} finally { setSearching(false); }
  };

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: 180 }} keyboardShouldPersistTaps="handled">
      <View style={sp.searchBar}>
        <Ionicons name="search" size={18} color="#71768B" />
        <TextInput
          testID="space-search"
          placeholder="Buscar no Space"
          placeholderTextColor="#71768B"
          style={sp.searchInput}
          value={query}
          onChangeText={runSearch}
          returnKeyType="search"
        />
        {query.length > 0 && (
          <Pressable testID="space-search-clear" onPress={() => runSearch("")} hitSlop={10}>
            <Ionicons name="close-circle" size={18} color="#71768B" />
          </Pressable>
        )}
      </View>

      {/* Search results */}
      {results !== null && (
        <View>
          {searching && <ActivityIndicator color="#7B8FFF" style={{ marginTop: 14 }} />}
          {(results.profiles || []).length > 0 && (
            <>
              <Text style={sp.section}>Perfis</Text>
              {results.profiles.map((p: any) => (
                <Pressable key={`${p.profile_type}-${p.id}`} onPress={() => p.profile_type === "npc_artist" && onOpenProfile?.(p.id)} style={sp.trendingProfile}>
                  <View style={[sp.artistAvatar, { backgroundColor: p.color }]}>
                    {imgUri(p.avatar_url || p.avatar_external_url || p.bio_image_external_url || p.avatar) ? (
                      <Image source={{ uri: imgUri(p.avatar_url || p.avatar_external_url || p.bio_image_external_url || p.avatar) }} style={sp.avatarImg} />
                    ) : (
                      <Text style={sp.artistAvatarT}>{(p.display_name || "?").charAt(0)}</Text>
                    )}
                  </View>
                  <View style={{ flex: 1, marginLeft: 12 }}>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                      <Text style={sp.tpName} numberOfLines={1}>{p.display_name}</Text>
                      {p.verified && <VerifiedBadge size={12} />}
                    </View>
                    <Text style={sp.tpHandle} numberOfLines={1}>{p.handle} · {p.subtitle}</Text>
                  </View>
                </Pressable>
              ))}
            </>
          )}
          {(results.posts || []).length > 0 && (
            <>
              <Text style={sp.section}>Posts</Text>
              {results.posts.map((p: any) => (
                <SpacePost key={p.id} post={p} onPress={() => onOpenPost(p)} onLike={() => onLike(p.id)} onRepost={() => onRepost(p.id)} compact />
              ))}
            </>
          )}
          {(results.hashtags || []).length > 0 && (
            <>
              <Text style={sp.section}>Hashtags</Text>
              {results.hashtags.map((t: any) => (
                <View key={t.id} style={sp.trend}>
                  <Text style={sp.trendCat}>Trending · {t.category}</Text>
                  <Text style={sp.trendTag}>{t.hashtag}</Text>
                  <Text style={sp.trendCount}>{fmt.num(t.post_count)} posts</Text>
                </View>
              ))}
            </>
          )}
          {!searching && (results.posts || []).length === 0 && (results.profiles || []).length === 0 && (results.hashtags || []).length === 0 && (
            <Text style={sp.smallEmpty}>Nada encontrado no Space.</Text>
          )}
        </View>
      )}

      {results === null && (
        <>
          <Text style={sp.section}>O que está rolando</Text>
          {(!explore?.trends || explore.trends.length === 0) ? (
            <Text style={sp.smallEmpty}>Trends aparecem com o passar das semanas.</Text>
          ) : (
            explore.trends.map((t: any) => (
              <View key={t.id} style={sp.trend}>
                <Text style={sp.trendCat}>Trending · {t.category}</Text>
                <Text style={sp.trendTag}>{t.hashtag}</Text>
                <Text style={sp.trendCount}>{fmt.num(t.post_count)} posts</Text>
              </View>
            ))
          )}

          <Text style={sp.section}>Perfis em alta</Text>
          {profiles.length === 0 ? (
            <Text style={sp.smallEmpty}>Avance algumas semanas pra ver perfis em alta.</Text>
          ) : (
            profiles.map((item: any) => (
              <Pressable key={`${item.profile_type || "x"}-${item.id}`} onPress={() => item.profile_type === "npc_artist" && onOpenProfile?.(item.id)} style={sp.trendingProfile}>
                <View style={[sp.artistAvatar, { backgroundColor: item.color }]}>
                  {imgUri(item.avatar_url || item.avatar_external_url || item.bio_image_external_url || item.avatar) ? (
                    <Image source={{ uri: imgUri(item.avatar_url || item.avatar_external_url || item.bio_image_external_url || item.avatar) }} style={sp.avatarImg} />
                  ) : (
                    <Text style={sp.artistAvatarT}>{(item.display_name || item.name || "?").charAt(0)}</Text>
                  )}
                </View>
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                    <Text style={sp.tpName} numberOfLines={1}>{item.display_name || item.name}</Text>
                    {item.verified && <VerifiedBadge size={12} />}
                  </View>
                  <Text style={sp.tpHandle} numberOfLines={1}>{item.handle} · {item.type_label || item.subtitle || item.tier}</Text>
                  {item.reason && <Text style={sp.tpReason} numberOfLines={1}>{item.reason}</Text>}
                </View>
                {typeof item.followers === "number" && (
                  <Text style={sp.tpFollow}>{fmt.num(item.followers)}</Text>
                )}
              </Pressable>
            ))
          )}

          {fandoms.length > 0 && (
            <>
              <Text style={sp.section}>Fandoms em movimento</Text>
              {fandoms.map((f: any) => (
                <View key={f.handle} style={sp.fandomRow}>
                  <Ionicons name="flame" size={16} color="#FF6B35" />
                  <View style={{ flex: 1, marginLeft: 10 }}>
                    <Text style={sp.tpName}>{f.name}</Text>
                    <Text style={sp.tpHandle}>{f.handle} · {f.posts} posts · {fmt.num(f.engagement)} interações</Text>
                  </View>
                </View>
              ))}
            </>
          )}

          <Text style={sp.section}>Posts populares</Text>
          {popularPosts.length === 0 ? (
            <Text style={sp.smallEmpty}>Os posts mais comentados aparecem aqui.</Text>
          ) : (
            popularPosts.slice(0, 6).map((p: any) => (
              <SpacePost key={p.id} post={p} onPress={() => onOpenPost(p)} onLike={() => onLike(p.id)} onRepost={() => onRepost(p.id)} compact />
            ))
          )}
        </>
      )}
    </ScrollView>
  );
}

// ── SPACE EDIT PROFILE ──
function SpaceEditProfile({ aid, profile, onClose, onSaved }: any) {
  const insets = useSafeAreaInsets();
  const [displayName, setDisplayName] = useState(profile.display_name || "");
  const [handle, setHandle] = useState((profile.handle || "@").replace(/^@/, ""));
  const [bio, setBio] = useState(profile.bio || "");
  const [country, setCountry] = useState(profile.country && profile.country !== "—" ? profile.country : "");
  const [website, setWebsite] = useState(profile.website || "");
  const [avatarB64, setAvatarB64] = useState(profile.avatar_b64 || profile.avatar || "");
  const [bannerB64, setBannerB64] = useState(profile.banner_b64 || profile.banner || "");
  const [saving, setSaving] = useState(false);

  const pickImage = async (kind: "avatar" | "banner") => {
    try {
      if (Platform.OS !== "web") {
        const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!perm.granted) {
          Alert.alert("Permissão necessária", "Conceda acesso à galeria para editar o perfil.");
          return;
        }
      }
      // Banner is rendered at aspect 3:1 → keep the cropper identical.
      // Avatar is a circle → 1:1.
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: "images" as any,
        allowsEditing: true,
        aspect: kind === "banner" ? [3, 1] : [1, 1],
        quality: kind === "banner" ? 0.75 : 0.82,
        base64: true,
      });
      if (result.canceled || !result.assets?.[0]?.base64) return;
      if (kind === "banner") setBannerB64(result.assets[0].base64);
      else setAvatarB64(result.assets[0].base64);
    } catch {
      Alert.alert("Erro", "Não foi possível escolher a imagem.");
    }
  };

  const cleanHandle = (handle || "").trim().replace(/\s+/g, "").replace(/^@/, "").replace(/[^A-Za-z0-9_.]/g, "");
  const handleValid = cleanHandle.length >= 2 && cleanHandle.length <= 24;
  const nameValid = displayName.trim().length >= 1;
  const canSave = nameValid && handleValid && !saving;

  const submit = async () => {
    if (!nameValid) { Alert.alert("Nome inválido", "Nome não pode ficar vazio."); return; }
    if (!handleValid) { Alert.alert("Username inválido", "Use 2-24 caracteres. Letras, números, _ ou ."); return; }
    setSaving(true);
    try {
      await api.spaceUpdateProfile(aid, {
        display_name: displayName.trim(),
        handle: cleanHandle,
        bio: bio.trim(),
        country: country.trim(),
        website: website.trim(),
        avatar_b64: avatarB64 || undefined,
        banner_b64: bannerB64 || undefined,
      });
      await onSaved();
    } catch (e: any) {
      Alert.alert("Erro", e?.message || "Falha ao salvar.");
    } finally { setSaving(false); }
  };

  const avatarUri = imgUri(avatarB64);
  const bannerUri = imgUri(bannerB64);

  return (
    <Modal visible animationType="slide" presentationStyle="fullScreen" onRequestClose={onClose}>
      <View style={sp.editProfileRoot}>
        <SafeAreaView edges={["top"]} style={sp.editTopSafe}>
          <View style={sp.editTopBar}>
            <Pressable onPress={onClose} hitSlop={12} testID="edit-profile-cancel" style={sp.editTopAction}>
              <Text style={sp.editCancelText}>Cancelar</Text>
            </Pressable>
            <Text style={sp.editScreenTitle}>Editar perfil</Text>
            <Pressable
              testID="edit-profile-submit"
              disabled={!canSave}
              onPress={submit}
              hitSlop={12}
              style={[sp.editSaveBtn, !canSave && sp.editSaveBtnDisabled]}
            >
              {saving ? <ActivityIndicator color="#fff" /> : <Text style={sp.editSaveBtnText}>Salvar</Text>}
            </Pressable>
          </View>
        </SafeAreaView>

        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === "ios" ? "padding" : undefined}
          keyboardVerticalOffset={0}
        >
          <ScrollView
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{ paddingBottom: Math.max(48, insets.bottom + 24) }}
          >
            {/* Banner preview + edit — SAME 3:1 aspect as visible profile banner */}
            <View style={sp.editHero}>
              {bannerUri ? (
                <Image source={{ uri: bannerUri }} style={sp.editHeroImage} resizeMode="cover" />
              ) : (
                <View style={sp.editHeroFallback}>
                  <View style={[sp.editHeroBlob, { backgroundColor: profile.primary_color || "#7B8FFF" }]} />
                  <View style={[sp.editHeroBlob, { backgroundColor: "#E100FF", left: undefined, right: -60, top: 34, opacity: 0.45 }]} />
                </View>
              )}
              <View style={sp.editHeroDim} />
              <Pressable testID="edit-profile-banner" onPress={() => pickImage("banner")} style={sp.editBannerPill}>
                <Ionicons name="camera" size={18} color="#fff" />
                <Text style={sp.editBannerPillT}>Trocar banner</Text>
              </Pressable>
            </View>

            {/* Avatar preview + edit */}
            <View style={sp.editAvatarZone}>
              <Pressable testID="edit-profile-avatar" onPress={() => pickImage("avatar")} style={sp.editAvatarCircle}>
                {avatarUri ? (
                  <Image source={{ uri: avatarUri }} style={sp.editAvatarImage} resizeMode="cover" />
                ) : (
                  <View style={[sp.editAvatarFallback, { backgroundColor: profile.primary_color || "#7B8FFF" }]}>
                    <Text style={sp.editAvatarInitial}>{avatarInitial(displayName)}</Text>
                  </View>
                )}
                <View style={sp.editAvatarDim} />
                <View style={sp.editAvatarPill}>
                  <Ionicons name="camera" size={16} color="#fff" />
                </View>
              </Pressable>
            </View>

            {/* Fields */}
            <View style={sp.editFieldsWrap}>
              <View style={sp.editFieldCard}>
                <Text style={sp.editFieldLabel}>Nome</Text>
                <TextInput
                  testID="edit-profile-name"
                  value={displayName}
                  onChangeText={setDisplayName}
                  maxLength={40}
                  style={sp.editFieldInput}
                  placeholder="Nome do artista"
                  placeholderTextColor="#4A5061"
                />
              </View>

              <View style={sp.editFieldCard}>
                <Text style={sp.editFieldLabel}>Username</Text>
                <View style={sp.editHandleRow}>
                  <Text style={sp.editHandlePrefix}>@</Text>
                  <TextInput
                    testID="edit-profile-handle"
                    value={handle}
                    onChangeText={(v) => setHandle(v.replace(/[^A-Za-z0-9_.]/g, "").slice(0, 24))}
                    maxLength={24}
                    autoCapitalize="none"
                    autoCorrect={false}
                    style={sp.editHandleInput}
                    placeholder="seuhandle"
                    placeholderTextColor="#4A5061"
                  />
                </View>
                {!handleValid && handle.length > 0 && (
                  <Text style={sp.editFieldError}>2-24 caracteres · letras, números, _ ou .</Text>
                )}
              </View>

              <View style={sp.editFieldCard}>
                <Text style={sp.editFieldLabel}>Bio</Text>
                <TextInput
                  testID="edit-profile-bio"
                  value={bio}
                  onChangeText={setBio}
                  maxLength={200}
                  multiline
                  style={[sp.editFieldInput, sp.editBioInput]}
                  placeholder="Conte sua história em poucas palavras"
                  placeholderTextColor="#4A5061"
                />
                <Text style={sp.editFieldHint}>{200 - bio.length} restantes</Text>
              </View>

              <View style={sp.editFieldCard}>
                <Text style={sp.editFieldLabel}>Localização</Text>
                <TextInput
                  testID="edit-profile-country"
                  value={country}
                  onChangeText={setCountry}
                  maxLength={40}
                  style={sp.editFieldInput}
                  placeholder="Cidade, país"
                  placeholderTextColor="#4A5061"
                />
              </View>

              <View style={sp.editFieldCard}>
                <Text style={sp.editFieldLabel}>Website</Text>
                <TextInput
                  testID="edit-profile-website"
                  value={website}
                  onChangeText={setWebsite}
                  maxLength={120}
                  autoCapitalize="none"
                  autoCorrect={false}
                  keyboardType="url"
                  style={sp.editFieldInput}
                  placeholder="artist.link/era"
                  placeholderTextColor="#4A5061"
                />
              </View>
            </View>
          </ScrollView>
        </KeyboardAvoidingView>
      </View>
    </Modal>
  );
}

// ── SPACE PROMOTE SHEET ──
function SpacePromoteSheet({ aid, post, onClose, onDone }: any) {
  const [tiers, setTiers] = useState<any[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [pendingRequestIds, setPendingRequestIds] = useState<Record<string, string>>({});

  useEffect(() => {
    (async () => {
      try { const t = await api.promotionTiers(); setTiers(t.tiers || []); } catch {}
    })();
  }, []);

  const promote = async (tier: string) => {
    setBusy(tier);
    const existingRequestId = pendingRequestIds[tier];
    const requestId = existingRequestId || `space-boost-${post.id}-${tier}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    if (!existingRequestId) {
      setPendingRequestIds((current) => ({ ...current, [tier]: requestId }));
    }
    try {
      const r = await api.spacePromote(aid, post.id, tier, requestId);
      setPendingRequestIds((current) => {
        const next = { ...current };
        delete next[tier];
        return next;
      });
      Alert.alert("Boost aplicado", `+${fmt.num(Number(r.views_gained || 0))} views · -$${Number(r.cost || 0).toLocaleString()}`);
      await onDone();
    } catch (e: any) {
      // Keep the same request id so a user retry resumes the paid operation.
      Alert.alert("Erro", e?.message || "Não foi possível impulsionar.");
    } finally { setBusy(null); }
  };

  return (
    <View style={sp.promoteOverlay}>
      <View style={sp.promoteBox}>
        <View style={sp.composeHeader}>
          <Pressable onPress={onClose}><Text style={sp.composeCancel}>Fechar</Text></Pressable>
          <Text style={sp.composeTitle}>Impulsionar post</Text>
          <View style={{ width: 70 }} />
        </View>
        <Text style={sp.composeHint}>{post.body?.slice(0, 70)}{(post.body?.length || 0) > 70 ? "…" : ""}</Text>
        {post.promoted_boost_count > 0 && (
          <Text style={sp.diminishHint}>Boost #{(post.promoted_boost_count || 0) + 1} · retorno reduzido por reuso</Text>
        )}
        <ScrollView contentContainerStyle={{ paddingBottom: 30 }}>
          {tiers.map((t) => (
            <Pressable
              key={t.id}
              testID={`promote-tier-${t.id}`}
              disabled={busy !== null}
              onPress={() => promote(t.id)}
              style={[sp.tierCard, busy === t.id && { opacity: 0.6 }]}
            >
              <View style={[sp.tierBadge, { backgroundColor: VERIFIED_BLUE + "22", borderColor: VERIFIED_BLUE + "55" }]}>
                <Ionicons name="rocket" size={16} color={VERIFIED_BLUE} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={sp.tierLbl}>{t.label}</Text>
                <Text style={sp.tierMeta}>~{Math.round((t.view_multiplier - 1) * 100)}% views · +{t.awareness_gain} awareness</Text>
              </View>
              <Text style={sp.tierCost}>${t.cost.toLocaleString()}</Text>
              {busy === t.id && <ActivityIndicator size="small" color="#fff" style={{ marginLeft: 8 }} />}
            </Pressable>
          ))}
          {tiers.length === 0 && <ActivityIndicator color="#7B8FFF" style={{ marginTop: 16 }} />}
        </ScrollView>
      </View>
    </View>
  );
}

const sp = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  profileBackRow: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E", backgroundColor: "#070912" },
  profileBackText: { color: "#D1D5DB", fontFamily: font.body, fontSize: 13, fontWeight: "700" },
  brandWrap: { flexDirection: "row", alignItems: "center", gap: 6 },
  brand: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 18, letterSpacing: 0.4 },
  tabs: { flexDirection: "row", borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  tab: { flex: 1, alignItems: "center", paddingVertical: 14 },
  tabLbl: { color: "#71768B", fontFamily: font.body, fontSize: 13.5, fontWeight: "600" },
  tabLblActive: { color: "#fff" },
  tabBar: { position: "absolute", bottom: 0, height: 3, width: 40, borderRadius: 1.5, backgroundColor: "#7B8FFF" },

  emptyWrap: { alignItems: "center", paddingVertical: 60, paddingHorizontal: 28 },
  emptyT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 16, marginTop: 12, textAlign: "center" },
  emptyP: { color: "#71768B", fontFamily: font.body, fontSize: 13, marginTop: 6, textAlign: "center" },
  smallEmpty: { color: "#71768B", fontFamily: font.body, fontSize: 13, padding: 18, textAlign: "center" },

  searchBar: { flexDirection: "row", alignItems: "center", gap: 8, marginHorizontal: 14, marginTop: 14, paddingHorizontal: 12, paddingVertical: 10, borderRadius: 999, backgroundColor: "#10131F" },
  searchInput: { flex: 1, color: "#fff", fontFamily: font.body, fontSize: 14 },
  section: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 17, marginTop: 22, paddingHorizontal: 14, marginBottom: 10 },

  trend: { paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  trendCat: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginBottom: 2 },
  trendTag: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 15 },
  trendCount: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 2 },

  artistChip: { width: 130, paddingVertical: 12, paddingHorizontal: 10, borderRadius: 14, borderWidth: 1, alignItems: "center" },
  artistAvatar: { width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", marginBottom: 8, overflow: "hidden" },
  artistAvatarT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 19 },
  artistName: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 12.5 },
  artistMeta: { color: "#71768B", fontFamily: font.body, fontSize: 10.5, marginTop: 2 },

  trendingProfile: { flexDirection: "row", alignItems: "center", paddingHorizontal: 14, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  tpName: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  tpHandle: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 2 },
  tpReason: { color: "#7B8FFF", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  tpFollow: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 12 },
  fandomRow: { flexDirection: "row", alignItems: "center", paddingHorizontal: 14, paddingVertical: 12, gap: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },

  promotedTag: { flexDirection: "row", alignItems: "center", gap: 4, alignSelf: "flex-start", paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: "#1DA1F222", marginBottom: 6 },
  promotedT: { color: VERIFIED_BLUE, fontFamily: font.body, fontSize: 10.5, fontWeight: "700" },
  promoteBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: "#1DA1F211", borderWidth: 1, borderColor: "#1DA1F244" },

  postMenu: { marginTop: 8, alignSelf: "flex-start", backgroundColor: "#10131F", borderRadius: 10, borderWidth: 1, borderColor: "#1A1F2E", overflow: "hidden" },
  postMenuItem: { flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 14, paddingVertical: 10 },
  postMenuT: { fontFamily: font.body, fontSize: 13, color: "#fff" },

  profMetaChip: { flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 999, backgroundColor: "#10131F", borderWidth: 1, borderColor: "#1A1F2E" },
  profMetaT: { color: "#71768B", fontFamily: font.body, fontSize: 11 },

  fieldLbl: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 14, marginBottom: 6, paddingHorizontal: 16, fontWeight: "700", letterSpacing: 0.4 },
  fieldInput: { backgroundColor: "#10131F", marginHorizontal: 14, borderRadius: 12, borderWidth: 1, borderColor: "#1A1F2E", paddingHorizontal: 14, paddingVertical: 12, color: "#fff", fontFamily: font.body, fontSize: 14 },
  diminishHint: { color: "#FFB400", fontFamily: font.body, fontSize: 12, paddingHorizontal: 16, marginTop: 4 },
  tierCard: { flexDirection: "row", alignItems: "center", gap: 12, marginHorizontal: 14, marginTop: 14, padding: 14, borderRadius: 14, borderWidth: 1, borderColor: "#1A1F2E", backgroundColor: "#0B0E18" },
  tierBadge: { width: 36, height: 36, borderRadius: 18, alignItems: "center", justifyContent: "center", borderWidth: 1 },
  tierLbl: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  tierMeta: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 3 },
  tierCost: { color: VERIFIED_BLUE, fontFamily: font.display, fontWeight: "900", fontSize: 14 },

  soundRow: { flexDirection: "row", alignItems: "center", paddingHorizontal: 14, paddingVertical: 8 },
  soundPos: { color: "#71768B", fontFamily: font.display, fontWeight: "800", fontSize: 14, width: 32 },
  soundTitle: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 13.5 },
  soundArtist: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 2 },
  soundStreams: { color: "#7B8FFF", fontFamily: font.display, fontWeight: "800", fontSize: 12 },

  post: { flexDirection: "row", paddingHorizontal: 14, paddingVertical: 14, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E", gap: 12 },
  avatar: { width: 42, height: 42, borderRadius: 21, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  avatarImg: { width: "100%", height: "100%", borderRadius: 999 },
  avatarT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  postHeaderRow: { flexDirection: "row", alignItems: "center", gap: 4, marginBottom: 4 },
  postName: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14, maxWidth: 160 },
  postHandle: { color: "#71768B", fontFamily: font.body, fontSize: 12, marginLeft: 2, flexShrink: 1 },
  postBody: { color: "#E5E7EB", fontFamily: font.body, fontSize: 14, lineHeight: 19 },
  musicCard: { flexDirection: "row", alignItems: "center", padding: 8, marginTop: 10, borderRadius: 12, backgroundColor: "#10131F", borderWidth: 1, borderColor: "#1A1F2E" },
  musicTitle: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 13.5 },
  musicMeta: { color: "#71768B", fontFamily: font.body, fontSize: 11, marginTop: 2 },
  postImage: { width: "100%", aspectRatio: 4 / 3, marginTop: 10, borderRadius: 14, backgroundColor: "#10131F", maxHeight: 380 },
  actions: { flexDirection: "row", gap: 18, marginTop: 10 },
  actionBtn: { flexDirection: "row", alignItems: "center", gap: 4 },
  actionT: { color: "#71768B", fontFamily: font.body, fontSize: 12 },

  notif: { flexDirection: "row", paddingHorizontal: 14, paddingVertical: 12, gap: 12, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E", alignItems: "center" },
  notifIcon: { width: 38, height: 38, borderRadius: 12, alignItems: "center", justifyContent: "center", borderWidth: 1 },
  notifBody: { color: "#fff", fontFamily: font.body, fontSize: 13.5, lineHeight: 18 },
  notifWeek: { color: "#71768B", fontFamily: font.body, fontSize: 11, marginTop: 4 },

  banner: { aspectRatio: 3, width: "100%", overflow: "hidden", position: "relative", backgroundColor: "#151515" },
  bannerImage: { width: "100%", height: "100%" },
  bannerBlob: { position: "absolute", width: 220, height: 220, borderRadius: 110, top: -40, left: -40, opacity: 0.6 },
  profAvatar: { width: 96, height: 96, borderRadius: 48, alignItems: "center", justifyContent: "center", borderWidth: 4, borderColor: "#05060A", overflow: "hidden" },
  profAvatarImg: { width: "100%", height: "100%", borderRadius: 48 },
  profAvatarT: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 36 },
  profName: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 22 },
  profHandle: { color: "#71768B", fontFamily: font.body, fontSize: 13, marginTop: 2 },
  profBio: { color: "#D1D5DB", fontFamily: font.body, fontSize: 13.5, marginTop: 8, lineHeight: 18 },
  profStatsRow: { flexDirection: "row", gap: 18, marginTop: 12 },
  profStatNum: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 14 },
  profStatLbl: { color: "#71768B", fontFamily: font.body, fontWeight: "400", fontSize: 13 },
  profBtn: { flexDirection: "row", alignItems: "center", gap: 6, paddingVertical: 8, paddingHorizontal: 16, borderRadius: 999, borderWidth: 1, borderColor: "#2A2F3E", backgroundColor: "#10131F" },
  profBtnT: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 12.5 },

  profTabs: { flexDirection: "row", marginTop: 22, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  profTab: { flex: 1, alignItems: "center", paddingVertical: 12 },
  profTabLbl: { color: "#71768B", fontFamily: font.body, fontSize: 13, fontWeight: "600" },
  profTabLblActive: { color: "#fff" },
  profTabBar: { position: "absolute", bottom: 0, height: 3, width: 32, borderRadius: 1.5, backgroundColor: "#7B8FFF" },

  relRow: { flexDirection: "row", alignItems: "center", paddingHorizontal: 14, paddingVertical: 10 },
  relTitle: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  relMeta: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 2 },

  bottomNav: { position: "absolute", left: 0, right: 0, bottom: 0, flexDirection: "row", paddingVertical: 8, backgroundColor: "#070912", borderTopWidth: 0.5, borderTopColor: "#1A1F2E" },
  navBtn: { flex: 1, alignItems: "center", gap: 2 },
  navLbl: { color: "#71768B", fontFamily: font.body, fontSize: 11 },

  fab: { position: "absolute", right: 16, bottom: 78, width: 54, height: 54, borderRadius: 27, backgroundColor: "#7B8FFF", alignItems: "center", justifyContent: "center", ...platformBoxShadow("#7B8FFF", 0.6, 12, { width: 0, height: 4 }, 8) },

  // Edit Profile — full-screen premium editor
  editProfileRoot: { flex: 1, backgroundColor: "#05060A" },
  editTopSafe: { backgroundColor: "#05060A" },
  editTopBar: {
    minHeight: 54,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: "#05060A",
    borderBottomWidth: 0.5,
    borderBottomColor: "#151A27",
  },
  editTopAction: { minHeight: 40, minWidth: 60, justifyContent: "center" },
  editCancelText: { color: "#D1D5DB", fontFamily: font.body, fontSize: 15 },
  editScreenTitle: { flex: 1, color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 17, letterSpacing: 0.2, textAlign: "center" },
  editSaveBtn: {
    minWidth: 76,
    minHeight: 36,
    paddingHorizontal: 16,
    borderRadius: 999,
    backgroundColor: "#7B8FFF",
    alignItems: "center",
    justifyContent: "center",
  },
  editSaveBtnDisabled: { backgroundColor: "#252A38" },
  editSaveBtnText: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  editHero: { aspectRatio: 3, width: "100%", backgroundColor: "#151515", overflow: "hidden", position: "relative" },
  editHeroImage: { width: "100%", height: "100%" },
  editHeroFallback: { width: "100%", height: "100%", backgroundColor: "#171717", overflow: "hidden" },
  editHeroBlob: { position: "absolute", width: SCREEN_W * 0.62, height: SCREEN_W * 0.62, borderRadius: SCREEN_W, top: -68, left: -46, opacity: 0.7 },
  editHeroDim: { ...StyleSheet.absoluteFillObject, backgroundColor: "rgba(0,0,0,0.34)" },
  editBannerPill: {
    position: "absolute",
    alignSelf: "center",
    top: "40%",
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.35)",
    backgroundColor: "rgba(0,0,0,0.45)",
  },
  editBannerPillT: { color: "#fff", fontFamily: font.display, fontWeight: "700", fontSize: 13, letterSpacing: 0.2 },
  editAvatarZone: { paddingHorizontal: 20, marginBottom: 10 },
  editAvatarCircle: {
    width: 108,
    height: 108,
    borderRadius: 54,
    marginTop: -54,
    overflow: "hidden",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#10131F",
    borderWidth: 4,
    borderColor: "#05060A",
  },
  editAvatarImage: { width: "100%", height: "100%" },
  editAvatarFallback: { width: "100%", height: "100%", alignItems: "center", justifyContent: "center" },
  editAvatarInitial: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 42 },
  editAvatarDim: { ...StyleSheet.absoluteFillObject, backgroundColor: "rgba(0,0,0,0.22)" },
  editAvatarPill: {
    position: "absolute",
    alignSelf: "center",
    bottom: 8,
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: "rgba(0,0,0,0.55)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.35)",
    alignItems: "center",
    justifyContent: "center",
  },
  editFieldsWrap: { paddingHorizontal: 16, paddingTop: 8, gap: 12 },
  editFieldCard: {
    backgroundColor: "#0B0F1A",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#1A1F2E",
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  editFieldLabel: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, fontWeight: "700", letterSpacing: 0.6, textTransform: "uppercase", marginBottom: 6 },
  editFieldInput: { color: "#F5F7FF", fontFamily: font.body, fontSize: 16, minHeight: 26, paddingVertical: 0 },
  editFieldError: { color: "#FF6B6B", fontFamily: font.body, fontSize: 11.5, marginTop: 6 },
  editFieldHint: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 6, alignSelf: "flex-end" },
  editBioInput: { minHeight: 72, textAlignVertical: "top" },
  editHandleRow: { flexDirection: "row", alignItems: "center" },
  editHandlePrefix: { color: "#71768B", fontFamily: font.body, fontSize: 16, marginRight: 2 },
  editHandleInput: { flex: 1, color: "#F5F7FF", fontFamily: font.body, fontSize: 16, paddingVertical: 0 },

  statsBar: { paddingHorizontal: 14, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  statsT: { color: "#71768B", fontFamily: font.body, fontSize: 12 },
  statsNum: { color: "#fff", fontFamily: font.display, fontWeight: "800" },
  replyBar: { position: "absolute", left: 0, right: 0, bottom: 0, flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 12, paddingVertical: 10, paddingBottom: 18, backgroundColor: "#070912", borderTopWidth: 0.5, borderTopColor: "#1A1F2E" },
  replyInput: { flex: 1, color: "#fff", fontFamily: font.body, fontSize: 14, paddingHorizontal: 14, paddingVertical: 9, backgroundColor: "#10131F", borderRadius: 999 },
  replyBtn: { width: 38, height: 38, borderRadius: 19, backgroundColor: "#7B8FFF", alignItems: "center", justifyContent: "center" },

  composeOverlay: { flex: 1, backgroundColor: "rgba(0,0,0,0.78)" },
  composeBox: { flex: 1, marginTop: 60, backgroundColor: "#05060A", borderTopLeftRadius: 22, borderTopRightRadius: 22, padding: 16, paddingTop: 14 },
  // Legacy absolute-positioned overlay/box kept for the Promote sheet.
  promoteOverlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.78)", zIndex: 50 },
  promoteBox: { position: "absolute", left: 0, right: 0, bottom: 0, top: 60, backgroundColor: "#05060A", borderTopLeftRadius: 22, borderTopRightRadius: 22, padding: 16, paddingTop: 14 },
  composeHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingBottom: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
  composeCancel: { color: "#71768B", fontFamily: font.body, fontSize: 14 },
  composeTitle: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 16 },
  composeBtn: { paddingHorizontal: 18, paddingVertical: 8, borderRadius: 999, backgroundColor: "#7B8FFF" },
  composeBtnT: { color: "#fff", fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  composeHint: { color: "#71768B", fontFamily: font.body, fontSize: 12, marginTop: 10 },
  composeInput: { color: "#fff", fontFamily: font.body, fontSize: 17, lineHeight: 23, minHeight: 130, marginTop: 12, textAlignVertical: "top" },
  composeInputWrap: { position: "relative" },
  composeInputMirror: { position: "absolute", top: 0, left: 0, right: 0, color: "#fff", zIndex: 1 },
  composeImagePreview: { marginTop: 12, borderRadius: 14, overflow: "hidden", backgroundColor: "#10131F", position: "relative" },
  composeImagePreviewImg: { width: "100%", aspectRatio: 4 / 3, maxHeight: 320 },
  composeImageRemove: { position: "absolute", top: 8, right: 8, backgroundColor: "rgba(0,0,0,0.55)", borderRadius: 14 },
  composeActionsRow: { flexDirection: "row", alignItems: "center", gap: 10, marginTop: 14, paddingTop: 12, borderTopWidth: 0.5, borderTopColor: "#1A1F2E" },
  composeIconBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: "#7B8FFF15", borderWidth: 1, borderColor: "#7B8FFF44", alignItems: "center", justifyContent: "center" },
  composeAttach: { flexDirection: "row", alignItems: "center", padding: 10, borderRadius: 12, backgroundColor: "#10131F", borderWidth: 1, borderColor: "#1A1F2E", marginTop: 12 },
  attachBtn: { flexDirection: "row", alignItems: "center", gap: 6, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 999, backgroundColor: "#7B8FFF15", borderWidth: 1, borderColor: "#7B8FFF55", alignSelf: "flex-start", marginTop: 8 },
  attachBtnT: { color: "#7B8FFF", fontFamily: font.display, fontWeight: "700", fontSize: 12.5 },
  charCount: { color: "#71768B", fontFamily: font.body, fontSize: 11.5, marginTop: 10, alignSelf: "flex-end" },

  pickerOverlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "flex-end", zIndex: 200 },
  pickerBox: { backgroundColor: "#10131F", borderTopLeftRadius: 22, borderTopRightRadius: 22, padding: 14, maxHeight: "70%" },
  pickerHandle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: "#2A2F3E", marginBottom: 8 },
  pickerHeader: { color: "#fff", fontFamily: font.display, fontWeight: "900", fontSize: 15, marginBottom: 12 },
  pickRow: { flexDirection: "row", alignItems: "center", paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: "#1A1F2E" },
});
