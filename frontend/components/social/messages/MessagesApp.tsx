/**
 * MessagesApp — the "Messages" tab inside /social.
 *
 * Owns:
 *  - Messages 2.0 inbox (filter chips, cards, empty states, unread count)
 *  - Messages 2.1 detail router (conversation / proposal / contract / alert)
 *  - Legacy feat-negotiation flow (thread, select-song, select-npc, offer)
 *
 * Rendered from `/social/[app].tsx` when `app === "messages"`.
 */
import { useCallback, useEffect, useState } from "react";
import { View, Text, ScrollView, Pressable, ActivityIndicator, TextInput, Alert } from "react-native";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { colors, font } from "@/src/theme";
import { AppShell, BackBtn } from "../_shell";
import { MSG_FILTERS, MsgFilter, MsgView } from "./messageUtils";
import { m2, legacy } from "./messageStyles";
import { MessageCard, MessageEmpty } from "./MessageCard";
import { MessageDetailRouter } from "./MessageDetailRouter";


function buildChatBubblesFromMessage(msg: any): any[] {
  const seed: any[] = [];
  const seedBody = (msg?.body || "").trim();
  if (seedBody) seed.push({ sender: "them", body: seedBody, week: msg.created_week });
  const extraBubbles = msg?.metadata?.thread_messages || msg?.metadata?.conversation;
  if (Array.isArray(extraBubbles)) {
    for (const b of extraBubbles) {
      if (b?.body) {
        seed.push({
          sender: b.sender === "player" || b.sender === "me" ? "me"
            : b.sender === "system" ? "system" : "them",
          body: String(b.body).slice(0, 700),
          week: b.week,
        });
      }
    }
  }
  return seed;
}

export function MessagesApp({ aid, state, router }: any) {
  const [view, setView] = useState<MsgView>("inbox");
  const [messages, setMessages] = useState<any[]>([]);
  const [unread, setUnread] = useState(0);
  const [filter, setFilter] = useState<MsgFilter>("all");
  const [loading, setLoading] = useState(false);
  const [activeMsg, setActiveMsg] = useState<any>(null);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  // Messages 2.1 — thread of chat bubbles rendered inside conversation
  // detail. Each entry: { sender: 'them'|'me'|'system', body, time? }.
  const [chatBubbles, setChatBubbles] = useState<any[]>([]);
  // Messages 2.1 — contract modal state (overlay on top of proposal detail).
  const [contractOpen, setContractOpen] = useState(false);

  // Legacy feat-negotiation flow state (unchanged behaviour)
  const [activeThread, setActiveThread] = useState<any>(null);
  const [eligibleSongs, setEligibleSongs] = useState<any[]>([]);
  const [npcBuckets, setNpcBuckets] = useState<any>({ available: [], difficult: [], unavailable: [] });
  const [pickedSong, setPickedSong] = useState<any>(null);
  const [pickedNpc, setPickedNpc] = useState<any>(null);
  const [offerTier, setOfferTier] = useState<"low" | "fair" | "premium" | "custom">("fair");
  const [customFee, setCustomFee] = useState<string>("");
  const [offerQuote, setOfferQuote] = useState<any>(null);
  const [offerQuoteLoading, setOfferQuoteLoading] = useState(false);
  const [offerQuoteError, setOfferQuoteError] = useState<string | null>(null);
  const [npcFilter, setNpcFilter] = useState<"available" | "difficult" | "unavailable">("available");

  const loadInbox = useCallback(async (opts: { silent?: boolean } = {}) => {
    if (!opts.silent) setLoading(true);
    try {
      const currentFilter = MSG_FILTERS.find((f) => f.id === filter);
      const params: any = { limit: 200 };
      if (filter === "unread") params.unread = true;
      else if (filter !== "all" && filter !== "action" && currentFilter?.category) {
        params.category = currentFilter.category;
      }
      const r = await api.careerMessages(aid, params);
      let items: any[] = r.messages || [];
      if (filter === "action") {
        items = items.filter((m) => m.action_required || m.action_type || m.action_payload);
      }
      setMessages(items);
      setUnread(r.unread_total || 0);
    } catch {
      setMessages([]);
    } finally {
      if (!opts.silent) setLoading(false);
    }
  }, [aid, filter]);

  useFocusEffect(useCallback(() => { loadInbox(); }, [loadInbox]));

  // Sprint 3.0D5.2C — feat money/chance previews come from the same
  // backend helper that creates the negotiation. The UI does no tier math.
  useEffect(() => {
    if (view !== "offer" || !pickedSong?.id || !pickedNpc?.npc_id) return;
    const parsedCustom = offerTier === "custom" ? parseInt(customFee, 10) : undefined;
    if (offerTier === "custom" && (!parsedCustom || parsedCustom < 500)) {
      setOfferQuote(null);
      setOfferQuoteLoading(false);
      setOfferQuoteError("Informe um valor customizado de pelo menos $500.");
      return;
    }
    let active = true;
    setOfferQuote(null);
    setOfferQuoteError(null);
    setOfferQuoteLoading(true);
    const timer = setTimeout(() => {
      api.featQuote(aid, pickedSong.id, pickedNpc.npc_id, offerTier, parsedCustom)
        .then((quote) => {
          if (!active) return;
          if (!quote?.read_only || quote?.offered_fee === undefined) {
            throw new Error("O backend não retornou uma cotação canônica válida.");
          }
          setOfferQuote(quote);
        })
        .catch((error: any) => {
          if (active) setOfferQuoteError(error?.message || "Cotação indisponível.");
        })
        .finally(() => { if (active) setOfferQuoteLoading(false); });
    }, 150);
    return () => { active = false; clearTimeout(timer); };
  }, [aid, view, pickedSong?.id, pickedNpc?.npc_id, offerTier, customFee]);

  const openMessage = async (msg: any) => {
    setActiveMsg(msg);
    setActionErr(null);
    setContractOpen(false);
    // Seed conversation bubbles from persisted backend thread_messages.
    setChatBubbles(buildChatBubblesFromMessage(msg));
    // Legacy feat negotiations (player → NPC) still use the old thread UI.
    // Real incoming feat invites (NPC → player) must open the Messages 2.1
    // Proposal/Contract detail so the player sees the NPC-owned project terms.
    const mt = msg.message_type || "";
    const legacyFeatThread = !!msg.thread_id && (
      mt === "feat_request" || (mt === "feat_response" && !!msg.related_song_id)
    );
    if (legacyFeatThread) {
      try {
        setLoading(true);
        const t = await api.careerThread(aid, msg.thread_id);
        setActiveThread(t);
        setView("thread");
      } catch (e: any) {
        Alert.alert("Erro", e?.message || "Não foi possível abrir a negociação.");
      } finally {
        setLoading(false);
      }
      if (!msg.read) {
        try { await api.careerMessageRead(aid, msg.id); } catch {}
        setUnread((u) => Math.max(0, u - 1));
      }
      return;
    }
    // Non-feat message → open detail sheet, mark read
    if (!msg.read) {
      try {
        const r = await api.careerMessageRead(aid, msg.id);
        if (r?.message) {
          setActiveMsg(r.message);
          setMessages((ms) => ms.map((x) => (x.id === msg.id ? r.message : x)));
          setUnread((u) => Math.max(0, u - 1));
        } else {
          setMessages((ms) => ms.map((x) => (x.id === msg.id ? { ...x, read: true, status: "read" } : x)));
          setUnread((u) => Math.max(0, u - 1));
        }
      } catch {}
    }
  };

  const closeDetail = () => {
    setActiveMsg(null);
    setActionErr(null);
    setContractOpen(false);
    setChatBubbles([]);
  };

  const dispatchAction = async (action: string, payload?: Record<string, unknown>) => {
    if (!activeMsg) return;
    // Frontend-only: view_contract opens the paper modal without touching backend state.
    if (action === "open_event_contract") {
      const eventId = activeMsg?.action_payload?.event_id || activeMsg?.metadata?.event_id;
      if (!eventId) { setActionErr("A oferta não possui um evento vinculado."); return; }
      closeDetail();
      router.push({ pathname: "/festival-detail", params: { eventId: String(eventId), openContract: "1" } });
      return;
    }
    if (action === "view_contract") {
      setContractOpen(true);
      // fire-and-forget so backend can also mark read
      api.careerMessageAction(aid, activeMsg.id, action, payload).catch(() => {});
      return;
    }
    setActionBusy(action);
    setActionErr(null);
    try {
      const r = await api.careerMessageAction(aid, activeMsg.id, action, payload);
      if (r?.message) {
        setActiveMsg(r.message);
        setMessages((ms) => ms.map((x) => (x.id === activeMsg.id ? r.message : x)));
        // Quick replies are persisted by backend in metadata.thread_messages.
        setChatBubbles(buildChatBubblesFromMessage(r.message));
      }
      if (r?.next_route === "billbowl") {
        closeDetail();
        router.push("/social/billbowl");
        return;
      }
      if (r?.next_route === "streamify") {
        closeDetail();
        router.push("/social/streamify");
        return;
      }
      if (r?.next_route === "events") {
        closeDetail();
        router.push("/events");
        return;
      }
      if (r?.supported === false) {
        if (r.reason === "feat_invite_flow_pending") {
          setActionErr("Não foi possível processar este convite de colaboração.");
        } else if (r.reason === "feat_invite_action_failed") {
          setActionErr(r.message_text || "Convite de colaboração indisponível.");
        } else if (r.reason === "negotiation_flow_pending") {
          setActionErr("Fluxo de negociação real chegará em uma próxima atualização.");
        } else {
          setActionErr("Ação ainda não disponível.");
        }
      }
      if (action === "dismiss") {
        closeDetail();
        loadInbox({ silent: true });
      }
    } catch (e: any) {
      setActionErr(e?.message || "Falha ao processar a ação.");
    } finally {
      setActionBusy(null);
    }
  };

  // ---- Legacy feat negotiation handlers (unchanged) ----
  const startNewNegotiation = async () => {
    setLoading(true);
    try {
      const songs = await api.featEligibleSongs(aid);
      setEligibleSongs(songs);
      setView("select-song");
    } catch (e: any) {
      Alert.alert("Erro", e.message);
    } finally { setLoading(false); }
  };

  const pickSong = async (song: any) => {
    if (song.collaboration_status === "pending") {
      Alert.alert("Negociação ativa", "Esta música já tem uma negociação em andamento.");
      return;
    }
    setPickedSong(song);
    setLoading(true);
    try {
      const r = await api.featEligibleNpcs(aid, song.id);
      setNpcBuckets(r);
      setView("select-npc");
    } catch (e: any) {
      Alert.alert("Erro", e.message);
    } finally { setLoading(false); }
  };

  const pickNpc = (npc: any) => {
    if (npc.status === "unavailable") {
      Alert.alert("Indisponível", npc.reason || "Este artista não está aceitando colaborações no momento.");
      return;
    }
    setPickedNpc(npc);
    setOfferTier("fair");
    setCustomFee(String(npc.asking_price));
    setOfferQuote(null);
    setOfferQuoteError(null);
    setView("offer");
  };

  const submitOffer = async () => {
    if (!pickedSong || !pickedNpc) return;
    if (!offerQuote?.read_only || offerQuote.offer_tier !== offerTier) {
      Alert.alert("Cotação indisponível", "Aguarde o backend confirmar a proposta.");
      return;
    }
    setLoading(true);
    try {
      const payload: any = {
        artist_id: aid, song_id: pickedSong.id, npc_id: pickedNpc.npc_id, offer_tier: offerTier,
      };
      if (offerTier === "custom") {
        const fee = parseInt(customFee, 10);
        if (!fee || fee < 500) { Alert.alert("Valor inválido", "Mínimo $500."); setLoading(false); return; }
        payload.custom_fee = fee;
      }
      await api.featCreate(payload);
      Alert.alert("Proposta enviada", "Avance a semana para receber a resposta da equipe.");
      setPickedSong(null); setPickedNpc(null);
      setView("inbox");
      await loadInbox();
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  const refreshActive = async () => {
    if (!activeThread) return;
    const r = await api.careerThread(aid, activeThread.thread_id);
    setActiveThread(r);
  };

  const confirmDeal = async () => {
    const neg = activeThread?.negotiation; if (!neg) return;
    setLoading(true);
    try {
      const r = await api.negotiationConfirm(neg.id, aid);
      Alert.alert("Acordo confirmado!", `Pagamento de $${(r.fee || 0).toLocaleString()} processado. Feat anexado à música.`);
      await refreshActive(); await loadInbox({ silent: true });
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  const acceptCounter = async () => {
    const neg = activeThread?.negotiation; if (!neg) return;
    setLoading(true);
    try {
      await api.negotiationAcceptCounter(neg.id, aid);
      Alert.alert("Contraproposta aceita", "Agora confirme o acordo para pagar e anexar o feat.");
      await refreshActive(); await loadInbox({ silent: true });
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  const declineCounter = async () => {
    const neg = activeThread?.negotiation; if (!neg) return;
    setLoading(true);
    try {
      await api.negotiationDeclineCounter(neg.id, aid);
      await refreshActive(); await loadInbox({ silent: true });
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  const cancelNeg = async () => {
    const neg = activeThread?.negotiation; if (!neg) return;
    setLoading(true);
    try {
      await api.negotiationCancel(neg.id, aid);
      await refreshActive(); await loadInbox({ silent: true });
    } catch (e: any) { Alert.alert("Erro", e.message); }
    finally { setLoading(false); }
  };

  // ====== INBOX (Messages 2.0) ======
  if (view === "inbox") {
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week} headerBg="#06121A">
        <View style={m2.headerWrap} testID="msg2-header">
          <BackBtn onPress={() => router.back()} />
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={m2.title}>Messages</Text>
            <Text style={m2.subtitle}>
              {unread > 0 ? `${unread} não lida${unread === 1 ? "" : "s"} · Career inbox` : "Career inbox · Industry updates"}
            </Text>
          </View>
          <Pressable
            testID="msg2-new-negotiation"
            onPress={startNewNegotiation}
            style={m2.newBtn}
            hitSlop={8}
          >
            <Ionicons name="add" size={22} color="#fff" />
          </Pressable>
        </View>

        <View style={m2.chipsRowWrap}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={m2.chipsRow}
            keyboardShouldPersistTaps="handled"
          >
            {MSG_FILTERS.map((f) => {
              const active = filter === f.id;
              return (
                <Pressable
                  key={f.id}
                  testID={`msg2-chip-${f.id}`}
                  onPress={() => setFilter(f.id)}
                  style={[m2.chip, active && m2.chipActive]}
                >
                  <Text style={[m2.chipT, active && m2.chipTActive]}>{f.label}</Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>

        <ScrollView
          contentContainerStyle={{ paddingBottom: 140 }}
          testID="msg2-list"
        >
          {loading && messages.length === 0 && (
            <View style={{ padding: 30 }}><ActivityIndicator color={colors.cyan} /></View>
          )}
          {!loading && messages.length === 0 && (
            <MessageEmpty filter={filter} />
          )}
          {messages.map((msg) => (
            <MessageCard key={msg.id} msg={msg} onPress={() => openMessage(msg)} />
          ))}
        </ScrollView>

        {activeMsg && (
          <MessageDetailRouter
            msg={activeMsg}
            artist={state?.artist}
            chatBubbles={chatBubbles}
            actionBusy={actionBusy}
            actionErr={actionErr}
            contractOpen={contractOpen}
            onCloseContract={() => setContractOpen(false)}
            onClose={closeDetail}
            onAction={dispatchAction}
          />
        )}
      </AppShell>
    );
  }

  // ====== THREAD (feat negotiation — legacy) ======
  if (view === "thread" && activeThread) {
    const neg = activeThread.negotiation;
    const npcName = neg?.target_npc_name || "Artista";
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week} headerBg="#06121A">
        <View style={legacy.msgChatHeader}>
          <BackBtn onPress={() => { setActiveThread(null); setActiveMsg(null); setView("inbox"); loadInbox({ silent: true }); }} />
          <View style={[legacy.msgAvatar, { backgroundColor: "#34C759" }]}><Text style={legacy.msgAvatarT}>{npcName.charAt(0)}</Text></View>
          <View style={{ flex: 1 }}>
            <Text style={legacy.msgName}>{npcName}</Text>
            <Text style={legacy.msgRole}>{neg?.song_title ? `Feat: ${neg.song_title}` : "Negociação"}</Text>
          </View>
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 30 }}>
          {(activeThread.messages || []).map((mm: any) => {
            const isPlayer = mm.sender_type === "player";
            const isSystem = mm.sender_type === "system";
            return (
              <View key={mm.id} style={{ marginBottom: 10, alignItems: isPlayer ? "flex-end" : "flex-start" }}>
                {!isPlayer && <Text style={{ color: colors.textMute, fontFamily: font.body, fontSize: 10, marginBottom: 4 }}>{mm.sender_name}</Text>}
                <View style={[legacy.msgBubble, isPlayer && { backgroundColor: "#34C75922", borderColor: "#34C75955" }, isSystem && { backgroundColor: "#7B3CFF22", borderColor: "#7B3CFF55" }]}>
                  <Text style={legacy.msgBubbleT}>{mm.body}</Text>
                  <Text style={legacy.msgTime}>Semana {mm.created_week}</Text>
                </View>
              </View>
            );
          })}

          {neg && (
            <View style={{ marginTop: 18, padding: 14, borderRadius: 12, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border }}>
              <Text style={{ color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 11, textTransform: "uppercase", letterSpacing: 1, marginBottom: 8 }}>Contrato</Text>
              <Text style={legacy.msgBubbleT}>Música: {neg.song_title}</Text>
              <Text style={legacy.msgBubbleT}>Asking price: ${(neg.asking_price || 0).toLocaleString()}</Text>
              <Text style={legacy.msgBubbleT}>Oferta: ${(neg.offered_fee || 0).toLocaleString()}</Text>
              {neg.counter_fee && (
                <Text style={[legacy.msgBubbleT, { color: "#FF9F0A", fontWeight: "700" }]}>Contraproposta: ${neg.counter_fee.toLocaleString()}</Text>
              )}
              {neg.final_fee && (
                <Text style={[legacy.msgBubbleT, { color: "#34C759", fontWeight: "700" }]}>Valor final: ${neg.final_fee.toLocaleString()}</Text>
              )}
              <Text style={[legacy.msgBubbleT, { marginTop: 6 }]}>Status: <Text style={{ fontWeight: "700" }}>{neg.status}</Text></Text>

              {neg.status === "accepted" && (
                <View style={{ gap: 8, marginTop: 10 }}>
                  <Pressable testID="confirm-deal-btn" onPress={confirmDeal} disabled={loading} style={[legacy.actionBtn, { backgroundColor: "#34C759" }]}>
                    <Ionicons name="checkmark-circle" size={18} color="#fff" />
                    <Text style={legacy.actionBtnT}>Confirmar acordo e pagar</Text>
                  </Pressable>
                  <Pressable testID="cancel-accepted-neg-btn" onPress={cancelNeg} disabled={loading} style={[legacy.actionBtn, { backgroundColor: colors.bg3, borderWidth: 1, borderColor: "#FF5C5C55" }]}>
                    <Ionicons name="close-circle-outline" size={16} color="#FF5C5C" />
                    <Text style={[legacy.actionBtnT, { color: "#FF5C5C" }]}>Cancelar acordo</Text>
                  </Pressable>
                </View>
              )}
              {neg.status === "countered" && (
                <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
                  <Pressable testID="accept-counter-btn" onPress={acceptCounter} disabled={loading} style={[legacy.actionBtn, { backgroundColor: "#FF9F0A", flex: 1 }]}>
                    <Ionicons name="checkmark" size={16} color="#fff" />
                    <Text style={legacy.actionBtnT}>Aceitar</Text>
                  </Pressable>
                  <Pressable testID="decline-counter-btn" onPress={declineCounter} disabled={loading} style={[legacy.actionBtn, { backgroundColor: "#FF5C5C", flex: 1 }]}>
                    <Ionicons name="close" size={16} color="#fff" />
                    <Text style={legacy.actionBtnT}>Recusar</Text>
                  </Pressable>
                </View>
              )}
              {neg.status === "pending" && (
                <Pressable testID="cancel-neg-btn" onPress={cancelNeg} disabled={loading} style={[legacy.actionBtn, { backgroundColor: colors.bg3, borderWidth: 1, borderColor: colors.border }]}>
                  <Ionicons name="close-circle-outline" size={16} color={colors.textMute} />
                  <Text style={[legacy.actionBtnT, { color: colors.textMute }]}>Cancelar proposta</Text>
                </Pressable>
              )}
              {neg.status === "confirmed" && (
                <View style={{ marginTop: 10, flexDirection: "row", alignItems: "center", gap: 8 }}>
                  <Ionicons name="trophy" size={18} color="#00E5FF" />
                  <Text style={{ color: "#00E5FF", fontFamily: font.body, fontSize: 13 }}>Feat confirmado — pronto para gravar no Studio.</Text>
                </View>
              )}
            </View>
          )}
        </ScrollView>
      </AppShell>
    );
  }

  // ====== SELECT SONG (legacy) ======
  if (view === "select-song") {
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week} headerBg="#06121A">
        <View style={legacy.msgHeader}>
          <BackBtn onPress={() => setView("inbox")} />
          <Text style={legacy.msgLogo}>Escolher música</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
          <Text style={{ color: colors.textMute, fontFamily: font.body, fontSize: 12, marginBottom: 12 }}>
            Selecione uma música composta e ainda não gravada. Após confirmar o feat, a música ficará pronta para gravar.
          </Text>
          {eligibleSongs.length === 0 && (
            <Text style={{ color: colors.textMute, fontFamily: font.body, marginTop: 16, textAlign: "center" }}>
              Nenhuma música elegível. Componha uma no Studio primeiro.
            </Text>
          )}
          {eligibleSongs.map((sg) => {
            const isPending = sg.collaboration_status === "pending";
            return (
              <Pressable testID={`pick-song-${sg.id}`} key={sg.id} onPress={() => pickSong(sg)} disabled={isPending} style={[legacy.songCard, isPending && { opacity: 0.5 }]}>
                <Text style={legacy.songT}>{sg.title}</Text>
                <Text style={legacy.songMeta}>{sg.genre} · qualidade {sg.composition_quality} · sem. {sg.created_week}</Text>
                {isPending && <Text style={{ color: "#FF9F0A", fontFamily: font.body, fontSize: 11, marginTop: 4 }}>Feat pendente</Text>}
              </Pressable>
            );
          })}
        </ScrollView>
      </AppShell>
    );
  }

  // ====== SELECT NPC (legacy) ======
  if (view === "select-npc") {
    const list = (npcBuckets[npcFilter] || []) as any[];
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week} headerBg="#06121A">
        <View style={legacy.msgHeader}>
          <BackBtn onPress={() => setView("select-song")} />
          <Text style={legacy.msgLogo}>Escolher artista</Text>
          <View style={{ width: 36 }} />
        </View>
        <View style={{ flexDirection: "row", paddingHorizontal: 16, gap: 8, marginBottom: 8 }}>
          {(["available", "difficult", "unavailable"] as const).map((k) => {
            const count = (npcBuckets[k] || []).length;
            const color = k === "available" ? "#34C759" : k === "difficult" ? "#FF9F0A" : "#FF5C5C";
            return (
              <Pressable testID={`npc-filter-${k}`} key={k} onPress={() => setNpcFilter(k)}
                style={[legacy.chip, npcFilter === k && { backgroundColor: color + "22", borderColor: color }]}
              >
                <Text style={[legacy.chipT, npcFilter === k && { color, fontWeight: "700" }]}>
                  {k === "available" ? "Disponíveis" : k === "difficult" ? "Difíceis" : "Indisponíveis"} ({count})
                </Text>
              </Pressable>
            );
          })}
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 140 }}>
          {list.length === 0 && (
            <Text style={{ color: colors.textMute, fontFamily: font.body, marginTop: 16, textAlign: "center" }}>Lista vazia.</Text>
          )}
          {list.slice(0, 80).map((npc) => {
            const disabled = npc.status === "unavailable";
            const statusColor = npc.status === "available" ? "#34C759" : npc.status === "difficult" ? "#FF9F0A" : "#FF5C5C";
            return (
              <Pressable testID={`pick-npc-${npc.npc_id}`} key={npc.npc_id} onPress={() => pickNpc(npc)} disabled={disabled} style={[legacy.npcCard, disabled && { opacity: 0.45 }]}>
                <View style={[legacy.msgAvatar, { backgroundColor: npc.cover_color || "#7B3CFF" }]}>
                  <Text style={legacy.msgAvatarT}>{(npc.name || "?").charAt(0)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={legacy.songT} numberOfLines={1}>{npc.name}</Text>
                  <Text style={legacy.songMeta}>{npc.main_genre} · {npc.career_tier} · hype {npc.hype}</Text>
                  <Text style={[legacy.songMeta, { marginTop: 2 }]}>Asking: ${(npc.asking_price || 0).toLocaleString()} · Chance: {npc.estimated_chance_pct}%</Text>
                  {npc.reason && <Text style={{ color: statusColor, fontFamily: font.body, fontSize: 10, marginTop: 2 }}>{npc.reason}</Text>}
                </View>
                <View style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: statusColor + "22", borderWidth: 1, borderColor: statusColor + "55" }}>
                  <Text style={{ color: statusColor, fontFamily: font.display, fontWeight: "700", fontSize: 9, textTransform: "uppercase" }}>{npc.status}</Text>
                </View>
              </Pressable>
            );
          })}
        </ScrollView>
      </AppShell>
    );
  }

  // ====== OFFER FORM (legacy) ======
  if (view === "offer" && pickedSong && pickedNpc) {
    const asking = Number(offerQuote?.asking_price ?? pickedNpc.asking_price ?? 0);
    const balance = Number(offerQuote?.current_balance ?? state?.state?.money ?? 0);
    const tiers = [
      { id: "low" as const, label: "Oferta baixa" },
      { id: "fair" as const, label: "Oferta justa" },
      { id: "premium" as const, label: "Oferta premium" },
    ];
    const fee = offerQuote?.read_only ? Number(offerQuote.offered_fee || 0) : null;
    const insufficient = offerQuote?.read_only ? !offerQuote.can_afford : false;
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week} headerBg="#06121A">
        <View style={legacy.msgHeader}>
          <BackBtn onPress={() => setView("select-npc")} />
          <Text style={legacy.msgLogo}>Montar proposta</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 160 }}>
          <View style={{ padding: 14, borderRadius: 12, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border, marginBottom: 16 }}>
            <Text style={{ color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 10, textTransform: "uppercase", marginBottom: 6 }}>Música</Text>
            <Text style={legacy.songT}>{pickedSong.title}</Text>
            <Text style={legacy.songMeta}>{pickedSong.genre} · qualidade {pickedSong.composition_quality}</Text>
            <Text style={{ color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 10, textTransform: "uppercase", marginTop: 12, marginBottom: 6 }}>Convidado</Text>
            <Text style={legacy.songT}>{pickedNpc.name}</Text>
            <Text style={legacy.songMeta}>Asking price: ${asking.toLocaleString()} · Chance base: {pickedNpc.estimated_chance_pct}%</Text>
          </View>

          <Text style={{ color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 11, textTransform: "uppercase", letterSpacing: 1, marginBottom: 8 }}>Tipo de oferta</Text>
          {tiers.map((tier) => {
            const backendTier = (offerQuote?.tier_quotes || []).find((row: any) => row.id === tier.id);
            return (
              <Pressable testID={`tier-${tier.id}`} key={tier.id} onPress={() => setOfferTier(tier.id)} style={[legacy.opt, offerTier === tier.id && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}>
                <View style={{ flex: 1 }}>
                  <Text style={legacy.optT}>{backendTier?.label || tier.label}</Text>
                  <Text style={legacy.optMeta}>Cotação oficial do backend</Text>
                </View>
                <Text style={legacy.optCost}>{backendTier ? `$${Number(backendTier.offered_fee || 0).toLocaleString()}` : "Indisponível"}</Text>
              </Pressable>
            );
          })}
          <Pressable testID="tier-custom" onPress={() => setOfferTier("custom")} style={[legacy.opt, offerTier === "custom" && { borderColor: colors.cyan, backgroundColor: colors.cyan + "11" }]}>
            <View style={{ flex: 1 }}>
              <Text style={legacy.optT}>Valor customizado</Text>
              <TextInput
                testID="custom-fee-input"
                style={{ backgroundColor: colors.bg3, borderRadius: 8, padding: 8, color: colors.text, fontFamily: font.body, fontSize: 14, marginTop: 6, borderWidth: 1, borderColor: colors.border }}
                keyboardType="numeric" value={customFee}
                onChangeText={(v) => { setOfferTier("custom"); setCustomFee(v.replace(/[^0-9]/g, "")); }}
                placeholder="Ex: 1500" placeholderTextColor={colors.textMute}
              />
            </View>
          </Pressable>

          <View style={{ marginTop: 18, padding: 14, borderRadius: 12, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border }}>
            <Text style={legacy.sumRow}>Oferta: {fee !== null ? `$${fee.toLocaleString()}` : offerQuoteLoading ? "Calculando..." : "Indisponível"}</Text>
            <Text style={legacy.sumRow}>Saldo: ${balance.toLocaleString()}</Text>
            <Text style={legacy.sumRow}>Chance: {offerQuote?.read_only ? `${Number(offerQuote.acceptance_chance || 0)}%` : "Indisponível"}</Text>
            <Text style={{ color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 6 }}>
              O valor e a chance são calculados pelo backend. O valor só será debitado após a confirmação do acordo.
            </Text>
            {offerQuoteError ? <Text style={{ color: colors.red, fontFamily: font.body, fontSize: 11, marginTop: 8 }}>{offerQuoteError}</Text> : null}
          </View>

          <Pressable testID="submit-offer-btn" onPress={submitOffer} disabled={loading || offerQuoteLoading || !offerQuote?.read_only} style={[legacy.actionBtn, { backgroundColor: "#34C759", marginTop: 16 }, (loading || offerQuoteLoading || !offerQuote?.read_only) && { opacity: 0.5 }]}>
            <Ionicons name="paper-plane" size={18} color="#fff" />
            <Text style={legacy.actionBtnT}>{loading ? "Enviando..." : offerQuoteLoading ? "Calculando..." : "Enviar proposta"}</Text>
          </Pressable>
          {insufficient && (
            <Text style={{ color: "#FF9F0A", fontFamily: font.body, fontSize: 11, marginTop: 8, textAlign: "center" }}>
              Atenção: saldo atual insuficiente para confirmar o acordo se a equipe aceitar.
            </Text>
          )}
        </ScrollView>
      </AppShell>
    );
  }

  return null;
}
