/**
 * Profile Editor — Spotify for Artists-style editing.
 * Manage Profile bottom sheet, Edit Profile screen, Artist Pick selector, Publish Clip.
 *
 * Public components:
 *   - <ManageProfileSheet visible onClose onOpenEdit onOpenPick onOpenClip />
 *   - <EditProfileScreen aid initial onBack onSaved />
 *   - <ArtistPickScreen aid releases current onBack onSaved />
 *   - <PublishClipScreen aid onBack onPublished />
 *
 * Styling reuses the Streamify (Spotify-feel) look. Local StyleSheet only.
 */
import { useCallback, useEffect, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, TextInput, Image, Modal, ActivityIndicator, Platform, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import * as ImagePicker from "expo-image-picker";
import { api } from "@/src/api";

const SF = Platform.select({ ios: "System", android: "sans-serif" }) as string;
const SF_MED = Platform.select({ ios: "System", android: "sans-serif-medium" }) as string;

const BIO_MAX = 500;

const DEFAULT_BIO = (stage_name: string, genre: string, fans: number, streams: number) =>
  `${stage_name} é um artista de ${genre || "música"} que está construindo um império musical desde 2026. Já acumula ${streams.toLocaleString()} streams e ${fans.toLocaleString()} fãs ao redor do mundo.`;

// ---------------------------------------------------------------------------
// Image picker (with platform-aware cropping)
// ---------------------------------------------------------------------------
async function pickAndCrop(aspect: [number, number]): Promise<string | null> {
  try {
    if (Platform.OS !== "web") {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) return null;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: "images" as any,
      allowsEditing: true,
      aspect,
      quality: 0.7,
      base64: true,
    });
    if (result.canceled || !result.assets?.[0]) return null;
    const a = result.assets[0];
    if (a.base64) return a.base64;
    return null;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Bottom Sheet — Manage Profile
// ---------------------------------------------------------------------------
export function ManageProfileSheet({
  visible,
  onClose,
  onOpenEdit,
  onOpenPick,
  onOpenClip,
}: {
  visible: boolean;
  onClose: () => void;
  onOpenEdit: () => void;
  onOpenPick: () => void;
  onOpenClip: () => void;
}) {
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <Pressable testID="manage-sheet-backdrop" style={SS.backdrop} onPress={onClose} />
      <View style={SS.sheet}>
        <View style={SS.sheetGrab} />
        <Text style={SS.sheetTitle}>Gerenciar Perfil</Text>
        <ManageRow
          testID="manage-artist-pick"
          icon="star"
          title="Artist Pick"
          subtitle="Destaque um lançamento, EP, álbum ou playlist no topo do perfil"
          onPress={() => { onClose(); setTimeout(onOpenPick, 80); }}
        />
        <ManageRow
          testID="manage-publish-clip"
          icon="videocam"
          title="Publicar Clip"
          subtitle="Compartilhe vídeos e conteúdos para os fãs"
          onPress={() => { onClose(); setTimeout(onOpenClip, 80); }}
        />
        <ManageRow
          testID="manage-edit-profile"
          icon="create"
          title="Editar Perfil"
          subtitle="Banner, foto, biografia e redes sociais"
          onPress={() => { onClose(); setTimeout(onOpenEdit, 80); }}
        />
        <Pressable testID="manage-close" onPress={onClose} style={SS.cancelBtn}>
          <Text style={SS.cancelT}>Cancelar</Text>
        </Pressable>
      </View>
    </Modal>
  );
}

function ManageRow({ testID, icon, title, subtitle, onPress }: any) {
  return (
    <Pressable testID={testID} onPress={onPress} style={SS.mrow}>
      <View style={SS.mrowIcon}><Ionicons name={icon} size={20} color="#1DB954" /></View>
      <View style={{ flex: 1 }}>
        <Text style={SS.mrowT}>{title}</Text>
        <Text style={SS.mrowS}>{subtitle}</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color="#666" />
    </Pressable>
  );
}

// ---------------------------------------------------------------------------
// Edit Profile Screen (Spotify for Artists feel)
// ---------------------------------------------------------------------------
type EditInitial = {
  stage_name: string;
  primary_genre?: string;
  fans?: number;
  monthly_listeners?: number;
  total_streams?: number;
  bio?: string;
  profile_image_b64?: string | null;
  banner_image_b64?: string | null;
  bio_image_b64?: string | null;
  social_links?: Record<string, string>;
};

export function EditProfileScreen({
  aid,
  initial,
  onBack,
  onSaved,
}: {
  aid: string;
  initial: EditInitial;
  onBack: () => void;
  onSaved: () => void;
}) {
  const defaultBio = DEFAULT_BIO(
    initial.stage_name,
    initial.primary_genre || "música",
    initial.fans || 0,
    initial.total_streams || 0,
  );
  const [bio, setBio] = useState<string>(initial.bio || defaultBio);
  const [profile, setProfile] = useState<string | null>(initial.profile_image_b64 || null);
  const [banner, setBanner] = useState<string | null>(initial.banner_image_b64 || null);
  const [bioImg, setBioImg] = useState<string | null>(initial.bio_image_b64 || null);
  const [social, setSocial] = useState<Record<string, string>>({
    instagram: initial.social_links?.instagram || "",
    tiktok: initial.social_links?.tiktok || "",
    twitter: initial.social_links?.twitter || "",
    youtube: initial.social_links?.youtube || "",
    website: initial.social_links?.website || "",
  });
  const [saving, setSaving] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const onPickProfile = async () => {
    const b = await pickAndCrop([1, 1]);
    if (b) setProfile(b);
  };
  const onPickBanner = async () => {
    const b = await pickAndCrop([16, 9]);
    if (b) setBanner(b);
  };
  const onPickBio = async () => {
    const b = await pickAndCrop([4, 3]);
    if (b) setBioImg(b);
  };

  const onSave = useCallback(async () => {
    setSaving(true);
    setMsg(null);
    try {
      await api.updateArtist(aid, {
        bio,
        profile_image_b64: profile,
        banner_image_b64: banner,
        bio_image_b64: bioImg,
        social_links: social,
      });
      onSaved();
    } catch (e: any) {
      setMsg(e?.message || "Erro ao salvar.");
    } finally {
      setSaving(false);
    }
  }, [aid, bio, profile, banner, bioImg, social, onSaved]);

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={SS.header}>
          <Pressable testID="edit-back" onPress={onBack} style={SS.headerBtn}>
            <Ionicons name="chevron-back" size={22} color="#fff" />
          </Pressable>
          <Text style={SS.headerT}>Editar Perfil</Text>
          <Pressable testID="edit-save" onPress={onSave} disabled={saving} style={[SS.saveBtn, saving && { opacity: 0.5 }]}>
            {saving ? <ActivityIndicator color="#000" size="small" /> : <Text style={SS.saveT}>Salvar</Text>}
          </Pressable>
        </View>

        <ScrollView contentContainerStyle={{ paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
          {msg && (
            <View style={SS.msgBar}><Text style={SS.msgT}>{msg}</Text></View>
          )}

          {/* Banner */}
          <Text style={SS.sectionT}>Banner do perfil</Text>
          <Text style={SS.helper}>Aparece no topo do perfil público. Recorte horizontal.</Text>
          <Pressable testID="edit-banner-pick" onPress={onPickBanner} style={SS.bannerPreview}>
            {banner ? (
              <Image source={{ uri: `data:image/jpeg;base64,${banner}` }} style={SS.bannerImg} />
            ) : (
              <View style={[SS.bannerImg, SS.emptyImg]}>
                <Ionicons name="image" size={32} color="#555" />
                <Text style={SS.emptyT}>Toque para escolher banner</Text>
              </View>
            )}
            <View style={SS.pickOverlay}>
              <Ionicons name="camera" size={16} color="#000" />
              <Text style={SS.pickT}>Escolher</Text>
            </View>
          </Pressable>
          {banner && (
            <Pressable testID="edit-banner-remove" onPress={() => setBanner(null)} style={SS.removeBtn}>
              <Text style={SS.removeT}>Remover banner</Text>
            </Pressable>
          )}

          {/* Bio image */}
          <Text style={SS.sectionT}>Foto do card &quot;Sobre&quot;</Text>
          <Text style={SS.helper}>Imagem usada como fundo da seção Sobre no perfil público.</Text>
          <Pressable testID="edit-bioimg-pick" onPress={onPickBio} style={SS.bioImgPreview}>
            {bioImg ? (
              <Image source={{ uri: `data:image/jpeg;base64,${bioImg}` }} style={SS.bioImg} />
            ) : (
              <View style={[SS.bioImg, SS.emptyImg]}>
                <Ionicons name="image" size={28} color="#555" />
                <Text style={SS.emptyT}>Toque para escolher imagem</Text>
              </View>
            )}
            <View style={SS.pickOverlay}>
              <Ionicons name="camera" size={16} color="#000" />
              <Text style={SS.pickT}>Escolher</Text>
            </View>
          </Pressable>
          {bioImg && (
            <Pressable testID="edit-bioimg-remove" onPress={() => setBioImg(null)} style={SS.removeBtn}>
              <Text style={SS.removeT}>Remover imagem</Text>
            </Pressable>
          )}

          {/* Profile picture */}
          <Text style={SS.sectionT}>Foto de Perfil</Text>
          <Text style={SS.helper}>
            Usada em todos os lugares: busca, playlists, Top 100, comentários, Artist Pick e mais.
          </Text>
          <View style={{ alignItems: "center", marginTop: 12 }}>
            <Pressable testID="edit-profile-pick" onPress={onPickProfile} style={SS.avatarWrap}>
              {profile ? (
                <Image source={{ uri: `data:image/jpeg;base64,${profile}` }} style={SS.avatarImg} />
              ) : (
                <View style={[SS.avatarImg, { backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center" }]}>
                  <Text style={{ color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 64 }}>
                    {(initial.stage_name || "?").charAt(0).toUpperCase()}
                  </Text>
                </View>
              )}
              <View style={SS.avatarBadge}>
                <Ionicons name="camera" size={16} color="#000" />
              </View>
            </Pressable>
            {profile && (
              <Pressable testID="edit-profile-remove" onPress={() => setProfile(null)} style={[SS.removeBtn, { alignSelf: "center" }]}>
                <Text style={SS.removeT}>Remover foto</Text>
              </Pressable>
            )}
          </View>

          {/* Bio editor */}
          <Text style={SS.sectionT}>Biografia</Text>
          <View style={SS.bioBox}>
            <TextInput
              testID="edit-bio-input"
              value={bio}
              onChangeText={(t) => setBio(t.slice(0, BIO_MAX))}
              multiline
              placeholder="Conte sua história..."
              placeholderTextColor="#555"
              style={SS.bioInput}
            />
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 8 }}>
              <Pressable testID="edit-bio-restore" onPress={() => setBio(defaultBio)}>
                <Text style={SS.restoreT}>Restaurar padrão</Text>
              </Pressable>
              <Text style={SS.charCount}>{bio.length}/{BIO_MAX}</Text>
            </View>
          </View>

          {/* Social links */}
          <Text style={SS.sectionT}>Redes sociais</Text>
          <Text style={SS.helper}>Aparecem automaticamente na seção Sobre do perfil público.</Text>
          {([
            ["instagram", "Instagram", "logo-instagram", "@usuario"],
            ["tiktok", "TikTok", "logo-tiktok", "@usuario"],
            ["twitter", "X (Twitter)", "logo-twitter", "@usuario"],
            ["youtube", "YouTube", "logo-youtube", "@canal"],
            ["website", "Site oficial", "globe-outline", "https://seusite.com"],
          ] as const).map(([key, label, icon, ph]) => (
            <View key={key} style={SS.socialRow}>
              <Ionicons name={icon as any} size={20} color="#1DB954" />
              <View style={{ flex: 1 }}>
                <Text style={SS.socialLbl}>{label}</Text>
                <TextInput
                  testID={`edit-social-${key}`}
                  value={social[key] || ""}
                  onChangeText={(t) => setSocial((s) => ({ ...s, [key]: t }))}
                  placeholder={ph}
                  placeholderTextColor="#555"
                  autoCapitalize="none"
                  autoCorrect={false}
                  style={SS.socialInput}
                />
              </View>
            </View>
          ))}

          {/* Preview */}
          <Pressable testID="edit-preview" onPress={() => setShowPreview(true)} style={SS.previewBtn}>
            <Ionicons name="eye-outline" size={18} color="#fff" />
            <Text style={SS.previewT}>Pré-visualizar perfil</Text>
          </Pressable>

          {/* Save bottom */}
          <Pressable testID="edit-save-bottom" onPress={onSave} disabled={saving} style={[SS.saveBig, saving && { opacity: 0.5 }]}>
            {saving ? <ActivityIndicator color="#000" /> : <Text style={SS.saveBigT}>Salvar alterações</Text>}
          </Pressable>
        </ScrollView>
      </SafeAreaView>

      {/* Preview modal */}
      <Modal visible={showPreview} animationType="slide" onRequestClose={() => setShowPreview(false)}>
        <PreviewModal
          stage_name={initial.stage_name}
          banner={banner}
          profile={profile}
          bioImg={bioImg}
          bio={bio}
          monthly={initial.monthly_listeners || 0}
          social={social}
          onClose={() => setShowPreview(false)}
        />
      </Modal>
    </View>
  );
}

function PreviewModal({ stage_name, banner, profile, bioImg, bio, monthly, social, onClose }: any) {
  const initials = (stage_name || "?").charAt(0).toUpperCase();
  const socialItems = Object.entries(social).filter(([_, v]) => !!v);
  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={SS.header}>
          <Pressable testID="preview-close" onPress={onClose} style={SS.headerBtn}>
            <Ionicons name="close" size={22} color="#fff" />
          </Pressable>
          <Text style={SS.headerT}>Pré-visualização</Text>
          <View style={{ width: 60 }} />
        </View>
        <ScrollView>
          <View style={{ height: 240, backgroundColor: "#1DB954" }}>
            {banner ? <Image source={{ uri: `data:image/jpeg;base64,${banner}` }} style={{ position: "absolute", width: "100%", height: "100%" }} /> : null}
            <LinearGradient colors={["#0000", "#0A0A0A"]} style={StyleSheet.absoluteFillObject as any} />
            <View style={{ position: "absolute", bottom: 16, left: 18, right: 18 }}>
              <Text style={SS.previewName} numberOfLines={1}>{stage_name}</Text>
              <Text style={SS.previewSub}>{(monthly || 0).toLocaleString()} ouvintes mensais</Text>
            </View>
          </View>
          {/* About card preview */}
          <View style={[SS.previewAbout]}>
            <View style={SS.previewBioBg}>
              {bioImg ? <Image source={{ uri: `data:image/jpeg;base64,${bioImg}` }} style={{ position: "absolute", width: "100%", height: "100%" }} /> : null}
              <LinearGradient colors={["#00000022", "#000000DD"]} style={StyleSheet.absoluteFillObject as any} />
              <View style={SS.previewBioContent}>
                <View style={SS.previewAvatarRow}>
                  {profile ? (
                    <Image source={{ uri: `data:image/jpeg;base64,${profile}` }} style={SS.previewAvatar} />
                  ) : (
                    <View style={[SS.previewAvatar, { backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center" }]}>
                      <Text style={{ color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 28 }}>{initials}</Text>
                    </View>
                  )}
                  <View style={{ flex: 1 }}>
                    <Text style={SS.previewName2} numberOfLines={1}>{stage_name}</Text>
                    <Text style={SS.previewSub}>{(monthly || 0).toLocaleString()} ouvintes mensais</Text>
                  </View>
                </View>
                <Text style={SS.previewBioT}>{bio}</Text>
                {socialItems.length > 0 && (
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 14 }}>
                    {socialItems.map(([k]) => (
                      <View key={k} style={SS.previewSocial}>
                        <Ionicons name={k === "instagram" ? "logo-instagram" : k === "tiktok" ? "logo-tiktok" : k === "twitter" ? "logo-twitter" : k === "youtube" ? "logo-youtube" : "globe-outline"} size={14} color="#fff" />
                        <Text style={SS.previewSocialT}>{k === "website" ? "Site" : "@" + k}</Text>
                      </View>
                    ))}
                  </View>
                )}
              </View>
            </View>
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Artist Pick Selector
// ---------------------------------------------------------------------------
export function ArtistPickScreen({
  aid,
  releases,
  current,
  onBack,
  onSaved,
}: {
  aid: string;
  releases: any[];
  current?: string | null;
  onBack: () => void;
  onSaved: () => void;
}) {
  const [selected, setSelected] = useState<string | null>(current || null);
  const [saving, setSaving] = useState(false);

  const onSave = async () => {
    setSaving(true);
    try {
      await api.updateArtist(aid, { artist_pick_release_id: selected || "" });
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={SS.header}>
          <Pressable testID="pick-back" onPress={onBack} style={SS.headerBtn}>
            <Ionicons name="chevron-back" size={22} color="#fff" />
          </Pressable>
          <Text style={SS.headerT}>Artist Pick</Text>
          <Pressable testID="pick-save" onPress={onSave} disabled={saving} style={[SS.saveBtn, saving && { opacity: 0.5 }]}>
            {saving ? <ActivityIndicator size="small" color="#000" /> : <Text style={SS.saveT}>Salvar</Text>}
          </Pressable>
        </View>
        <Text style={SS.helperBig}>
          Escolha um single, EP, álbum ou playlist para destacar no topo do seu perfil.
        </Text>
        {releases.length === 0 ? (
          <View style={SS.empty}>
            <Ionicons name="musical-notes-outline" size={32} color="#555" />
            <Text style={SS.emptyT2}>Solte um lançamento primeiro.</Text>
          </View>
        ) : (
          <FlatList
            data={[{ id: "__none", title: "Sem destaque", release_type: "—" }, ...releases]}
            keyExtractor={(r: any) => r.id}
            contentContainerStyle={{ padding: 16 }}
            renderItem={({ item }: any) => {
              const isNone = item.id === "__none";
              const sel = isNone ? !selected : selected === item.id;
              return (
                <Pressable
                  testID={`pick-rel-${item.id}`}
                  onPress={() => setSelected(isNone ? null : item.id)}
                  style={[SS.pickRow, sel && { borderColor: "#1DB954", backgroundColor: "#1DB95422" }]}
                >
                  {isNone ? (
                    <View style={[SS.pickCover, { backgroundColor: "#333" }]}>
                      <Ionicons name="close" size={26} color="#aaa" />
                    </View>
                  ) : item.cover_b64 ? (
                    <Image source={{ uri: `data:image/png;base64,${item.cover_b64}` }} style={SS.pickCover} />
                  ) : (
                    <View style={[SS.pickCover, { backgroundColor: item.cover_color || "#1DB954" }]}>
                      <Text style={{ color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 24 }}>
                        {(item.title || "?").charAt(0)}
                      </Text>
                    </View>
                  )}
                  <View style={{ flex: 1 }}>
                    <Text style={SS.pickName} numberOfLines={1}>{item.title}</Text>
                    <Text style={SS.pickMeta}>{(item.release_type || "single").toUpperCase()}{item.release_week ? `  ·  sem ${item.release_week}` : ""}</Text>
                  </View>
                  <Ionicons name={sel ? "checkmark-circle" : "ellipse-outline"} size={22} color={sel ? "#1DB954" : "#555"} />
                </Pressable>
              );
            }}
          />
        )}
      </SafeAreaView>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Publish Clip
// ---------------------------------------------------------------------------
export function PublishClipScreen({
  aid,
  onBack,
  onPublished,
}: {
  aid: string;
  onBack: () => void;
  onPublished: () => void;
}) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [img, setImg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [clips, setClips] = useState<any[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await api.listClips(aid).catch(() => ({ clips: [] }));
    setClips(r.clips || []);
  }, [aid]);
  useEffect(() => { load(); }, [load]);

  const pickImage = async () => {
    const b = await pickAndCrop([4, 5]);
    if (b) setImg(b);
  };

  const onPublish = async () => {
    if (!title.trim()) { setMsg("Dê um título ao clip."); return; }
    setSaving(true); setMsg(null);
    try {
      await api.createClip(aid, { title: title.trim(), text: text.trim(), image_b64: img });
      setTitle(""); setText(""); setImg(null);
      await load();
      onPublished();
    } catch (e: any) {
      setMsg(e?.message || "Erro ao publicar.");
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async (clip_id: string) => {
    await api.deleteClip(aid, clip_id).catch(() => {});
    await load();
  };

  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A" }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={SS.header}>
          <Pressable testID="clip-back" onPress={onBack} style={SS.headerBtn}>
            <Ionicons name="chevron-back" size={22} color="#fff" />
          </Pressable>
          <Text style={SS.headerT}>Publicar Clip</Text>
          <View style={{ width: 60 }} />
        </View>
        <ScrollView contentContainerStyle={{ paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
          {msg && (<View style={SS.msgBar}><Text style={SS.msgT}>{msg}</Text></View>)}
          <Text style={SS.helperBig}>Compartilhe novidades, bastidores, vídeos e imagens com seus fãs.</Text>

          <Pressable testID="clip-pick-image" onPress={pickImage} style={SS.clipImgWrap}>
            {img ? (
              <Image source={{ uri: `data:image/jpeg;base64,${img}` }} style={SS.clipImg} />
            ) : (
              <View style={[SS.clipImg, SS.emptyImg]}>
                <Ionicons name="image" size={32} color="#555" />
                <Text style={SS.emptyT}>Adicionar imagem (opcional)</Text>
              </View>
            )}
          </Pressable>
          {img && (
            <Pressable testID="clip-remove-image" onPress={() => setImg(null)} style={SS.removeBtn}>
              <Text style={SS.removeT}>Remover imagem</Text>
            </Pressable>
          )}

          <Text style={SS.sectionT}>Título</Text>
          <TextInput
            testID="clip-title"
            value={title}
            onChangeText={(t) => setTitle(t.slice(0, 80))}
            placeholder="Ex: Bastidores do videoclipe"
            placeholderTextColor="#555"
            style={SS.input}
          />

          <Text style={SS.sectionT}>Mensagem</Text>
          <TextInput
            testID="clip-text"
            value={text}
            onChangeText={(t) => setText(t.slice(0, 500))}
            placeholder="Conte para seus fãs..."
            placeholderTextColor="#555"
            multiline
            style={[SS.input, { minHeight: 120, textAlignVertical: "top", paddingTop: 12 }]}
          />
          <Text style={[SS.charCount, { textAlign: "right", paddingHorizontal: 16, marginTop: 4 }]}>{text.length}/500</Text>

          <Pressable testID="clip-publish" onPress={onPublish} disabled={saving} style={[SS.saveBig, saving && { opacity: 0.5 }]}>
            {saving ? <ActivityIndicator color="#000" /> : <Text style={SS.saveBigT}>Publicar</Text>}
          </Pressable>

          {clips.length > 0 && (
            <>
              <Text style={SS.sectionT}>Seus clips</Text>
              {clips.map((c) => (
                <View key={c.id} style={SS.clipCard}>
                  {c.image_b64 && (
                    <Image source={{ uri: `data:image/jpeg;base64,${c.image_b64}` }} style={SS.clipCardImg} />
                  )}
                  <View style={{ flex: 1, padding: 12 }}>
                    <Text style={SS.clipCardT} numberOfLines={1}>{c.title}</Text>
                    {!!c.text && <Text style={SS.clipCardS} numberOfLines={3}>{c.text}</Text>}
                    <Text style={SS.clipCardMeta}>sem {c.week}</Text>
                  </View>
                  <Pressable testID={`clip-delete-${c.id}`} onPress={() => onDelete(c.id)} style={SS.clipDel}>
                    <Ionicons name="trash" size={16} color="#FF5C5C" />
                  </Pressable>
                </View>
              ))}
            </>
          )}
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Styles
// ---------------------------------------------------------------------------
const SS = StyleSheet.create({
  // Bottom sheet
  backdrop: { flex: 1, backgroundColor: "#000B" },
  sheet: { backgroundColor: "#171717", paddingHorizontal: 16, paddingBottom: 28, paddingTop: 12, borderTopLeftRadius: 20, borderTopRightRadius: 20 },
  sheetGrab: { alignSelf: "center", width: 36, height: 4, borderRadius: 2, backgroundColor: "#444", marginBottom: 14 },
  sheetTitle: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 18, marginBottom: 10 },
  mrow: { flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 14, borderBottomWidth: 0.5, borderBottomColor: "#262626" },
  mrowIcon: { width: 38, height: 38, borderRadius: 10, backgroundColor: "#1DB95422", alignItems: "center", justifyContent: "center" },
  mrowT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 15 },
  mrowS: { color: "#888", fontFamily: SF, fontSize: 12, marginTop: 2 },
  cancelBtn: { paddingVertical: 14, alignItems: "center", marginTop: 6 },
  cancelT: { color: "#aaa", fontFamily: SF_MED, fontWeight: "700", fontSize: 14 },

  // Header (edit/pick/clip)
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: "#1f1f1f" },
  headerBtn: { width: 40, height: 40, alignItems: "center", justifyContent: "center", borderRadius: 20 },
  headerT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 17 },
  saveBtn: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 999, backgroundColor: "#1DB954", minWidth: 60, alignItems: "center" },
  saveT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 13 },
  saveBig: { backgroundColor: "#1DB954", marginHorizontal: 16, marginTop: 22, paddingVertical: 16, borderRadius: 999, alignItems: "center" },
  saveBigT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 15, letterSpacing: 0.3 },

  sectionT: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 16, marginTop: 22, paddingHorizontal: 16 },
  helper: { color: "#888", fontFamily: SF, fontSize: 12, paddingHorizontal: 16, marginTop: 4 },
  helperBig: { color: "#aaa", fontFamily: SF, fontSize: 13, paddingHorizontal: 16, marginTop: 14, lineHeight: 18 },

  msgBar: { backgroundColor: "#1DB95422", marginHorizontal: 16, marginTop: 14, padding: 10, borderRadius: 8 },
  msgT: { color: "#1DB954", fontFamily: SF, fontSize: 13 },

  // Banner
  bannerPreview: { marginHorizontal: 16, marginTop: 12, borderRadius: 14, overflow: "hidden", position: "relative" },
  bannerImg: { width: "100%", height: 180, backgroundColor: "#141414" },
  pickOverlay: { position: "absolute", right: 12, bottom: 12, flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: "#1DB954" },
  pickT: { color: "#000", fontFamily: SF_MED, fontWeight: "900", fontSize: 12 },
  emptyImg: { alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: "#222", borderStyle: "dashed" },
  emptyT: { color: "#666", fontFamily: SF, fontSize: 12, marginTop: 6 },
  removeBtn: { marginHorizontal: 16, marginTop: 8, alignSelf: "flex-start", paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: "#333" },
  removeT: { color: "#aaa", fontFamily: SF_MED, fontWeight: "700", fontSize: 11 },

  // Bio image
  bioImgPreview: { marginHorizontal: 16, marginTop: 12, borderRadius: 14, overflow: "hidden", position: "relative" },
  bioImg: { width: "100%", height: 200, backgroundColor: "#141414" },

  // Avatar
  avatarWrap: { width: 160, height: 160, borderRadius: 80, overflow: "visible", position: "relative" },
  avatarImg: { width: 160, height: 160, borderRadius: 80 },
  avatarBadge: { position: "absolute", right: 8, bottom: 8, width: 38, height: 38, borderRadius: 19, backgroundColor: "#1DB954", alignItems: "center", justifyContent: "center", borderWidth: 3, borderColor: "#0A0A0A" },

  // Bio textarea
  bioBox: { marginHorizontal: 16, marginTop: 10, backgroundColor: "#141414", borderRadius: 12, padding: 12 },
  bioInput: { color: "#fff", fontFamily: SF, fontSize: 14, minHeight: 120, textAlignVertical: "top", lineHeight: 20 },
  restoreT: { color: "#1DB954", fontFamily: SF_MED, fontWeight: "700", fontSize: 12 },
  charCount: { color: "#666", fontFamily: SF, fontSize: 11 },

  // Social
  socialRow: { flexDirection: "row", alignItems: "center", gap: 10, marginHorizontal: 16, marginTop: 10, backgroundColor: "#141414", borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10 },
  socialLbl: { color: "#888", fontFamily: SF, fontSize: 10, textTransform: "uppercase", letterSpacing: 1 },
  socialInput: { color: "#fff", fontFamily: SF, fontSize: 13, paddingVertical: 4 },

  previewBtn: { marginHorizontal: 16, marginTop: 22, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", paddingVertical: 14, borderRadius: 999, borderWidth: 1.5, borderColor: "#fff" },
  previewT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 13 },

  // Preview modal
  previewName: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 32, letterSpacing: -1 },
  previewName2: { color: "#fff", fontFamily: SF_MED, fontWeight: "900", fontSize: 18, letterSpacing: -0.3 },
  previewSub: { color: "#fff", fontFamily: SF, fontSize: 13, marginTop: 4, opacity: 0.85 },
  previewAbout: { padding: 16 },
  previewBioBg: { height: 320, borderRadius: 20, overflow: "hidden", backgroundColor: "#1DB95433", position: "relative" },
  previewBioContent: { flex: 1, padding: 20, justifyContent: "flex-end" },
  previewAvatarRow: { flexDirection: "row", alignItems: "center", gap: 12, marginBottom: 12 },
  previewAvatar: { width: 60, height: 60, borderRadius: 30 },
  previewBioT: { color: "#fff", fontFamily: SF, fontSize: 14, lineHeight: 21, opacity: 0.95 },
  previewSocial: { flexDirection: "row", alignItems: "center", gap: 5, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: "#FFFFFF22" },
  previewSocialT: { color: "#fff", fontFamily: SF_MED, fontWeight: "700", fontSize: 11 },

  // Pick screen
  empty: { padding: 40, alignItems: "center" },
  emptyT2: { color: "#888", fontFamily: SF, fontSize: 13, marginTop: 12 },
  pickRow: { flexDirection: "row", alignItems: "center", gap: 12, padding: 10, borderRadius: 12, marginBottom: 8, borderWidth: 1.5, borderColor: "#222", backgroundColor: "#141414" },
  pickCover: { width: 56, height: 56, borderRadius: 6, alignItems: "center", justifyContent: "center" },
  pickName: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 14 },
  pickMeta: { color: "#888", fontFamily: SF, fontSize: 11, marginTop: 2 },

  // Clip
  clipImgWrap: { marginHorizontal: 16, marginTop: 14, borderRadius: 14, overflow: "hidden" },
  clipImg: { width: "100%", height: 240, backgroundColor: "#141414" },
  input: { marginHorizontal: 16, marginTop: 10, backgroundColor: "#141414", color: "#fff", fontFamily: SF, fontSize: 14, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12 },
  clipCard: { flexDirection: "row", marginHorizontal: 16, marginTop: 10, backgroundColor: "#141414", borderRadius: 12, overflow: "hidden", alignItems: "center" },
  clipCardImg: { width: 70, height: 70 },
  clipCardT: { color: "#fff", fontFamily: SF_MED, fontWeight: "800", fontSize: 14 },
  clipCardS: { color: "#aaa", fontFamily: SF, fontSize: 12, marginTop: 3 },
  clipCardMeta: { color: "#666", fontFamily: SF, fontSize: 10, marginTop: 4 },
  clipDel: { padding: 14 },
});
