/**
 * Release Detail V1 — bound to GET /api/world/release-detail/{id}.
 *
 * Supports both player releases AND NPC releases. Renders:
 *   - cover_template gradient (V1 cover art system, no AI)
 *   - title, artist, type, genre, weeks_since_release
 *   - total/weekly/peak streams, royalties, revenue_by_market
 *   - tracklist with per-track streams + replay_value
 *   - accepted playlist placements
 *   - clean empty/error states (no infinite spinner)
 */
import { useCallback, useEffect, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Image, Modal, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, assetUrl } from "@/src/api";
import { colors, font, spacing, fmt } from "@/src/theme";
import { Card, Tag } from "@/src/ui";
import type { CoverTemplate, MusicRelease, PlaylistPlacement, ReleaseDetailResponse, ReleaseQuoteResponse, ReleaseRuntimeConfig, Track } from "@/src/contracts";

// Mirror of the gradient style mapping in streamify.tsx CoverBlock.
function templateGradient(template?: CoverTemplate) {
  const style = template?.style || "linear-diag";
  const map: Record<string, { start: { x: number; y: number }; end: { x: number; y: number } }> = {
    "radial":      { start: { x: 0.2, y: 0.2 }, end: { x: 0.9, y: 0.9 } },
    "linear-diag": { start: { x: 0,   y: 0   }, end: { x: 1,   y: 1   } },
    "linear-vert": { start: { x: 0.5, y: 0   }, end: { x: 0.5, y: 1   } },
    "split":       { start: { x: 0,   y: 0.5 }, end: { x: 1,   y: 0.5 } },
  };
  return map[style] || map["linear-diag"];
}

function CoverV1({ template, color, b64, imageUrl, size, title }: { template?: CoverTemplate; color?: string; b64?: string; imageUrl?: string; size: number; title?: string }) {
  if (b64) {
    return (
      <Image
        testID="cover-b64"
        source={{ uri: b64.startsWith("data:") ? b64 : `data:image/png;base64,${b64}` }}
        style={{ width: size, height: size, borderRadius: 8 }}
        resizeMode="cover"
      />
    );
  }
  const resolvedImageUrl = assetUrl(imageUrl);
  if (resolvedImageUrl) {
    return (
      <Image
        testID="cover-asset"
        source={{ uri: resolvedImageUrl }}
        style={{ width: size, height: size, borderRadius: 8 }}
        resizeMode="cover"
      />
    );
  }
  if (template?.primary && template?.secondary) {
    const grad = templateGradient(template);
    return (
      <View style={{ width: size, height: size, borderRadius: 8, overflow: "hidden", backgroundColor: template.primary }} testID="cover-template">
        <LinearGradient
          colors={[template.primary, template.secondary]}
          start={grad.start}
          end={grad.end}
          style={{ position: "absolute", left: 0, top: 0, right: 0, bottom: 0 }}
        />
        <Text style={{ position: "absolute", left: 12, bottom: 10, color: "#fff", fontFamily: font.display, fontSize: size * 0.10, fontWeight: "800" }} numberOfLines={1}>
          {(title || "").toUpperCase().slice(0, 18)}
        </Text>
      </View>
    );
  }
  return (
    <View style={{ width: size, height: size, borderRadius: 8, backgroundColor: color || "#7B3CFF", alignItems: "center", justifyContent: "center" }}>
      <Text style={{ color: "#fff", fontFamily: font.display, fontSize: size * 0.32, fontWeight: "800" }}>
        {(title || "?").charAt(0).toUpperCase()}
      </Text>
    </View>
  );
}


export default function ReleaseDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<ReleaseDetailResponse | null>(null);
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  const [campaignOpen, setCampaignOpen] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setStatus("loading");
    try {
      const v1 = await api.worldReleaseDetail(id as string);
      if (v1 && v1.release) { setData(v1); setStatus("ok"); return; }
      setStatus("error");
    } catch {
      setStatus("error");
    }
  }, [id]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (status === "loading") {
    return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;
  }
  if (status === "error" || !data) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
        <View style={s.header}>
          <Pressable onPress={() => router.back()} style={s.iconBtn}>
            <Ionicons name="chevron-back" size={22} color={colors.text} />
          </Pressable>
          <Text style={s.title} numberOfLines={1}>Lançamento</Text>
          <View style={{ width: 38 }} />
        </View>
        <View style={[s.center, { paddingHorizontal: 32, gap: 12 }]} testID="release-not-found">
          <Ionicons name="warning-outline" size={36} color="#FF5C5C" />
          <Text style={{ color: colors.text, fontFamily: font.display, fontSize: 16 }}>Lançamento não encontrado</Text>
          <Pressable onPress={() => router.back()} style={{ marginTop: 12, paddingHorizontal: 24, paddingVertical: 12, backgroundColor: colors.cyan, borderRadius: 24 }}>
            <Text style={{ color: "#000", fontFamily: font.display, fontWeight: "800" }}>Voltar</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  const r = data.release || {};
  const tracks = data.tracks || [];
  const template = data.cover_template || r.cover_template;
  const placements = data.playlist_placements || [];
  const byMarket = data.revenue_by_market || {};
  const totalStreams = data.total_streams || 0;
  const weekly = data.weekly_streams || 0;
  const peak = data.peak_streams || weekly;
  const wsr = data.weeks_since_release ?? 0;
  const royaltyEst = data.net_revenue_estimate || r.revenue || 0;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <View style={s.header}>
        <Pressable onPress={() => router.back()} style={s.iconBtn} testID="release-back">
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </Pressable>
        <Text style={s.title} numberOfLines={1}>{r.title || "Lançamento"}</Text>
        <View style={{ width: 38 }} />
      </View>

      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 140 }}>
        {/* Hero */}
        <View style={{ alignItems: "center", marginBottom: spacing.lg }} testID="release-hero">
          <CoverV1 template={template} color={r.cover_color} b64={r.cover_b64} imageUrl={r.cover_image_url || data.cover_image_url || r.cover_url || r.cover_asset} size={220} title={r.title} />
          <Text style={s.bigTitle}>{r.title}</Text>
          <Text style={s.bigMeta}>
            {(r.release_type || "single").toUpperCase()} · {(r.genre || "Pop")} · {data.artist_name || "—"}
          </Text>
          <View style={{ flexDirection: "row", gap: 6, marginTop: 8, flexWrap: "wrap", justifyContent: "center" }}>
            <Tag color={data.is_player ? colors.cyan : colors.pink}>{data.is_player ? "VOCÊ" : "ARTISTA"}</Tag>
            {wsr > 0 && <Tag color={colors.yellow}>{wsr === 1 ? "Há 1 semana" : `Há ${wsr} semanas`}</Tag>}
            {data.chart_eligible && <Tag color={colors.green}>CHART-ELIGIBLE</Tag>}
          </View>
        </View>

        {/* Streaming stats */}
        <Card testID="release-stats">
          <View style={{ flexDirection: "row", justifyContent: "space-around" }}>
            <Stat label="Total" value={fmt.num(totalStreams)} />
            <Stat label="Semana" value={fmt.num(weekly)} />
            <Stat label="Pico" value={fmt.num(peak)} />
          </View>
          <View style={{ height: 1, backgroundColor: colors.divider, marginVertical: 12 }} />
          <View style={{ flexDirection: "row", justifyContent: "space-around" }}>
            <Stat label="Royalties" value={fmt.money(royaltyEst)} />
            {Number(data.streamify_rank || 0) > 0 && <Stat label="Rank" value={`#${data.streamify_rank}`} />}
            <Stat label="Faixas" value={String(tracks.length || 1)} />
          </View>
        </Card>

        {/* Tracklist */}
        <Text style={s.section}>FAIXAS</Text>
        {tracks.length === 0 ? (
          <Text style={s.empty}>Nenhuma faixa encontrada.</Text>
        ) : (
          tracks.map((t: Track, i: number) => (
            <View key={`${t.title}-${i}`} style={s.track} testID={`release-track-${i}`}>
              <Text style={s.trackN}>{t.order || (i + 1)}</Text>
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                  <Text style={[s.trackT, { flexShrink: 1 }]} numberOfLines={1}>{t.display_title || t.title}</Text>
                  {t.is_focus && <Ionicons name="star" size={13} color={colors.yellow} />}
                  {t.prior_single && <Tag color={colors.pink}>SINGLE</Tag>}
                </View>
                <Text style={s.trackMeta}>
                  {fmt.num(t.total_streams ?? t.streams ?? 0)} total · {fmt.num(t.weekly_streams || 0)} semana · {t.duration || "3:30"}
                </Text>
                {(Number(t.skip_rate_estimate || 0) > 0 || Number(t.completion_rate_estimate || 0) > 0) && (
                  <Text style={s.trackMeta}>
                    {Number(t.completion_rate_estimate || 0) > 0 ? `Conclusão ${(Number(t.completion_rate_estimate) * 100).toFixed(0)}%` : ""}
                    {Number(t.skip_rate_estimate || 0) > 0 ? ` · Skip ${(Number(t.skip_rate_estimate) * 100).toFixed(0)}%` : ""}
                  </Text>
                )}
              </View>
              {t.explicit && <Tag color={colors.red}>E</Tag>}
            </View>
          ))
        )}

        {/* Playlist placements */}
        {placements.length > 0 && (
          <>
            <Text style={s.section}>PLAYLISTS</Text>
            {placements.map((p: PlaylistPlacement, i: number) => (
              <View key={p.playlist_id || i} style={s.placement} testID={`release-placement-${i}`}>
                <View style={{ width: 12, height: 36, backgroundColor: p.playlist_color || colors.cyan, borderRadius: 4 }} />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={s.placementName}>{p.playlist_name || p.playlist_id}</Text>
                  <Text style={s.placementMeta}>
                    {fmt.num(p.playlist_reach || 0)} alcance
                    {p.streams_boost ? `  · +${fmt.num(p.streams_boost)} streams` : ""}
                  </Text>
                </View>
              </View>
            ))}
          </>
        )}

        {data.is_player && (
          <>
            <Text style={s.section}>MARKETING</Text>
            <Card testID="release-marketing-card">
              <View style={s.marketingHeader}>
                <View style={{ flex: 1 }}>
                  <Text style={s.marketingTitle}>Campanhas do lançamento</Text>
                  <Text style={s.marketingMeta}>
                    Investimento acumulado: {fmt.money(Number(r.marketing_spend || 0))}
                  </Text>
                </View>
                <Tag color={colors.yellow}>{(r.campaigns || []).length} campanha(s)</Tag>
              </View>
              {r.marketing_last_report ? (
                <View style={s.marketingReport}>
                  <Text style={s.marketingReportTitle}>Último resultado: {String(r.marketing_last_report.outcome || "—").replace(/_/g, " ")}</Text>
                  <Text style={s.marketingMeta}>
                    Alcance pago {fmt.num(Number(r.marketing_last_report.paid_reach || 0))} · streams atribuídos {fmt.num(Number(r.marketing_last_report.attributed_streams || 0))}
                  </Text>
                </View>
              ) : (
                <Text style={s.marketingMeta}>A campanha compra alcance; o desempenho real aparece após avançar a semana.</Text>
              )}
              <Pressable testID="release-new-campaign" onPress={() => setCampaignOpen(true)} style={s.marketingCta}>
                <Ionicons name="megaphone" size={18} color="#000" />
                <Text style={s.marketingCtaText}>Iniciar nova campanha</Text>
              </Pressable>
              <Text style={s.marketingFootnote}>Playlist Pitch é feito no Streamify. Posts são impulsionados no Space.</Text>
            </Card>
          </>
        )}

        {/* Revenue by market */}
        {Object.keys(byMarket).length > 0 && (
          <>
            <Text style={s.section}>RECEITA POR MERCADO</Text>
            {Object.entries(byMarket)
              .sort(([, a], [, b]) => b - a)
              .map(([market, value]) => (
                <View key={market} style={s.brkRow}>
                  <Text style={s.brkLbl}>{market}</Text>
                  <Text style={s.brkVal}>{fmt.money(value)}</Text>
                </View>
              ))}
          </>
        )}

        {/* Platform breakdown (player releases) */}
        {r.platform_breakdown && Object.keys(r.platform_breakdown).length > 0 && (
          <>
            <Text style={s.section}>POR PLATAFORMA</Text>
            {Object.entries(r.platform_breakdown).map(([p, v]) => (
              <View key={p} style={s.brkRow}>
                <Text style={s.brkLbl}>{p}</Text>
                <Text style={s.brkVal}>{fmt.num(v)}</Text>
              </View>
            ))}
          </>
        )}
      </ScrollView>
      {data.is_player && (
        <CampaignSheet
          visible={campaignOpen}
          release={r}
          onClose={() => setCampaignOpen(false)}
          onApplied={async () => { setCampaignOpen(false); await load(); }}
        />
      )}
    </SafeAreaView>
  );
}

function CampaignSheet({
  visible,
  release,
  onClose,
  onApplied,
}: {
  visible: boolean;
  release: MusicRelease;
  onClose: () => void;
  onApplied: () => Promise<void> | void;
}) {
  const [config, setConfig] = useState<ReleaseRuntimeConfig | null>(null);
  const [selectedMarkets, setSelectedMarkets] = useState<string[]>([]);
  const [selectedLevel, setSelectedLevel] = useState("standard");
  const [quote, setQuote] = useState<ReleaseQuoteResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [applying, setApplying] = useState(false);

  const releaseId = String(release.id || release.release_id || "");
  const artistId = String(release.artist_id || "");

  useEffect(() => {
    if (!visible) return;
    let active = true;
    api.releaseConfig()
      .then((value) => {
        if (!active) return;
        setConfig(value);
        const paid = (value.campaign_levels || []).filter((level) => level.id && level.id !== "none");
        if (paid.length) {
          setSelectedLevel((current) => paid.some((level) => level.id === current) ? current : String(paid[0].id));
        }
      })
      .catch(() => { if (active) setConfig(null); });
    return () => { active = false; };
  }, [visible]);

  useEffect(() => {
    if (!visible || !releaseId || !artistId || selectedMarkets.length === 0) {
      setQuote(null);
      return;
    }
    let active = true;
    setQuoteLoading(true);
    api.releaseCampaignQuote(releaseId, artistId, selectedMarkets, selectedLevel)
      .then((value) => { if (active) setQuote(value); })
      .catch(() => { if (active) setQuote(null); })
      .finally(() => { if (active) setQuoteLoading(false); });
    return () => { active = false; };
  }, [visible, releaseId, artistId, selectedMarkets, selectedLevel]);

  const toggleMarket = (market: string) => {
    setSelectedMarkets((current) => current.includes(market)
      ? current.filter((value) => value !== market)
      : [...current, market]);
  };

  const apply = async () => {
    if (!releaseId || !artistId || selectedMarkets.length === 0 || !quote) return;
    if (!quote.can_afford) {
      Alert.alert("Saldo insuficiente", `Esta campanha custa ${fmt.money(Number(quote.total_cost || 0))}.`);
      return;
    }
    setApplying(true);
    try {
      const requestId = `${releaseId}:${selectedLevel}:${[...selectedMarkets].sort().join(",")}:${Date.now()}`;
      const result = await api.releaseCampaign(releaseId, artistId, selectedLevel, selectedMarkets, requestId);
      const campaign = result.campaign;
      Alert.alert(
        "Campanha iniciada",
        `${campaign?.label || "Campanha"} aplicada em ${selectedMarkets.join(", ")} por ${fmt.money(Number(result.quote?.total_cost || result.cost || 0))}. Avance a semana para ver alcance, conversão e retorno.`,
      );
      setSelectedMarkets([]);
      setQuote(null);
      await onApplied();
    } catch (error) {
      const message = error instanceof Error ? error.message : "Não foi possível iniciar a campanha.";
      Alert.alert("Campanha indisponível", message);
    } finally {
      setApplying(false);
    }
  };

  const paidLevels = (config?.campaign_levels || []).filter((level) => level.id && level.id !== "none");
  const selected = paidLevels.find((level) => level.id === selectedLevel);

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={s.sheetOverlay}>
        <View style={s.sheet}>
          <View style={s.sheetTop}>
            <View style={{ flex: 1 }}>
              <Text style={s.sheetTitle}>Nova onda de campanha</Text>
              <Text style={s.sheetSubtitle}>Compre alcance em mercados específicos. Qualidade, fit e retenção determinam o resultado.</Text>
            </View>
            <Pressable onPress={onClose} style={s.sheetClose} testID="campaign-close">
              <Ionicons name="close" size={22} color={colors.text} />
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={s.sheetContent}>
            <Text style={s.sheetSection}>MERCADOS-ALVO</Text>
            <View style={s.sheetChips}>
              {(config?.regions || []).map((market) => {
                const active = selectedMarkets.includes(market);
                return (
                  <Pressable
                    key={market}
                    testID={`post-campaign-market-${market}`}
                    onPress={() => toggleMarket(market)}
                    style={[s.sheetChip, active && s.sheetChipActive]}
                  >
                    <Text style={[s.sheetChipText, active && s.sheetChipTextActive]}>{market}</Text>
                  </Pressable>
                );
              })}
            </View>

            <Text style={s.sheetSection}>INTENSIDADE</Text>
            {paidLevels.map((level) => {
              const active = selectedLevel === level.id;
              return (
                <Pressable
                  key={level.id}
                  testID={`post-campaign-level-${level.id}`}
                  onPress={() => setSelectedLevel(level.id)}
                  style={[s.sheetLevel, active && s.sheetLevelActive]}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={[s.sheetLevelTitle, active && { color: colors.cyan }]}>{level.label}</Text>
                    <Text style={s.sheetLevelMeta}>{Number(level.duration_weeks || 0)} semana(s) · {level.risk || "Resultado depende da resposta do público."}</Text>
                  </View>
                  <Ionicons name={active ? "radio-button-on" : "radio-button-off"} size={20} color={active ? colors.cyan : colors.textMute} />
                </Pressable>
              );
            })}

            <Card style={s.sheetQuote} testID="post-campaign-quote">
              <Text style={s.sheetQuoteTitle}>Prévia canônica</Text>
              {selectedMarkets.length === 0 ? (
                <Text style={s.sheetLevelMeta}>Selecione ao menos um mercado para calcular custo, alcance e saturação.</Text>
              ) : quoteLoading ? (
                <ActivityIndicator color={colors.cyan} />
              ) : quote ? (
                <>
                  <View style={s.sheetQuoteRow}><Text style={s.sheetQuoteLabel}>Campanha</Text><Text style={s.sheetQuoteValue}>{selected?.label || selectedLevel}</Text></View>
                  <View style={s.sheetQuoteRow}><Text style={s.sheetQuoteLabel}>Investimento</Text><Text style={s.sheetQuoteValue}>{fmt.money(Number(quote.total_cost || 0))}</Text></View>
                  <View style={s.sheetQuoteRow}><Text style={s.sheetQuoteLabel}>Alcance pago estimado</Text><Text style={s.sheetQuoteValue}>{fmt.num(Number(quote.estimated_paid_reach || 0))}</Text></View>
                  <View style={s.sheetQuoteRow}><Text style={s.sheetQuoteLabel}>Duração</Text><Text style={s.sheetQuoteValue}>{Number(quote.duration_weeks || 0)} semana(s)</Text></View>
                  <View style={s.sheetQuoteRow}><Text style={s.sheetQuoteLabel}>Saldo após</Text><Text style={[s.sheetQuoteValue, { color: quote.can_afford ? colors.cyan : colors.red }]}>{fmt.money(Number(quote.balance_after || 0))}</Text></View>
                  {(quote.market_costs || []).map((row) => (
                    <View key={row.market} style={s.sheetMarketRow}>
                      <View>
                        <Text style={s.sheetQuoteLabel}>{row.market}</Text>
                        <Text style={s.sheetMarketMeta}>saturação {Number(row.saturation_before || 0).toFixed(0)}% → {Number(row.saturation_after || 0).toFixed(0)}%</Text>
                      </View>
                      <Text style={s.sheetQuoteValue}>{fmt.money(Number(row.cost || 0))}</Text>
                    </View>
                  ))}
                  {quote.risk ? <Text style={s.sheetRisk}>{quote.risk}</Text> : null}
                </>
              ) : (
                <Text style={[s.sheetLevelMeta, { color: colors.red }]}>A prévia não pôde ser carregada.</Text>
              )}
            </Card>

            <Text style={s.marketingFootnote}>Playlist Pitch continua no Streamify. Impulsionamento de publicação continua no Space.</Text>
          </ScrollView>

          <View style={s.sheetFooter}>
            <Pressable
              testID="post-campaign-apply"
              onPress={() => void apply()}
              disabled={applying || quoteLoading || !quote || !quote.can_afford || selectedMarkets.length === 0}
              style={[s.sheetApply, (applying || quoteLoading || !quote || !quote.can_afford || selectedMarkets.length === 0) && s.sheetApplyDisabled]}
            >
              {applying ? <ActivityIndicator color="#000" /> : <Ionicons name="megaphone" size={18} color="#000" />}
              <Text style={s.sheetApplyText}>{applying ? "Aplicando..." : "Iniciar campanha"}</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ alignItems: "center" }}>
      <Text style={{ color: colors.cyan, fontFamily: font.display, fontWeight: "800", fontSize: 18 }}>{value}</Text>
      <Text style={{ color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 }}>{label}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lg, paddingBottom: spacing.sm },
  iconBtn: { width: 38, height: 38, borderRadius: 19, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  title: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 18, flex: 1, textAlign: "center" },
  bigTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 22, marginTop: 14, textAlign: "center" },
  bigMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 4 },
  section: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", letterSpacing: 2, fontSize: 11, marginTop: spacing.xl, marginBottom: spacing.sm },
  empty: { color: colors.textMute, fontFamily: font.body, fontSize: 13, textAlign: "center", marginTop: 12 },
  track: { flexDirection: "row", alignItems: "center", gap: 12, padding: 12, backgroundColor: colors.bg2, borderRadius: 12, marginBottom: 6, borderWidth: 1, borderColor: colors.border },
  trackN: { color: colors.textMute, fontFamily: font.display, fontWeight: "700", width: 24, textAlign: "center" },
  trackT: { color: colors.text, fontFamily: font.body, fontSize: 14 },
  trackMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  placement: { flexDirection: "row", alignItems: "center", padding: 12, backgroundColor: colors.bg2, borderRadius: 12, marginBottom: 6, borderWidth: 1, borderColor: colors.border },
  placementName: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 14 },
  placementMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },

  marketingHeader: { flexDirection: "row", alignItems: "flex-start", gap: 10 },
  marketingTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 15 },
  marketingMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 4, lineHeight: 17 },
  marketingReport: { marginTop: 12, padding: 12, borderRadius: 12, backgroundColor: colors.bg3, borderWidth: 1, borderColor: colors.border },
  marketingReportTitle: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 13, textTransform: "capitalize" },
  marketingCta: { marginTop: 14, minHeight: 46, borderRadius: 23, backgroundColor: colors.cyan, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  marketingCtaText: { color: "#000", fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  marketingFootnote: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 10 },
  sheetOverlay: { flex: 1, backgroundColor: "rgba(0,0,0,0.78)", justifyContent: "flex-end" },
  sheet: { maxHeight: "92%", backgroundColor: colors.bg, borderTopLeftRadius: 24, borderTopRightRadius: 24, borderWidth: 1, borderColor: colors.border, overflow: "hidden" },
  sheetTop: { flexDirection: "row", alignItems: "flex-start", gap: 12, padding: spacing.lg, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  sheetTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 19 },
  sheetSubtitle: { color: colors.textMute, fontFamily: font.body, fontSize: 12, lineHeight: 17, marginTop: 4 },
  sheetClose: { width: 38, height: 38, borderRadius: 19, backgroundColor: colors.bg2, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border },
  sheetContent: { padding: spacing.lg, paddingBottom: spacing.xl },
  sheetSection: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", letterSpacing: 1.5, fontSize: 11, marginBottom: 10, marginTop: 8 },
  sheetChips: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 18 },
  sheetChip: { paddingHorizontal: 12, paddingVertical: 9, borderRadius: 999, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border },
  sheetChipActive: { backgroundColor: colors.cyan + "22", borderColor: colors.cyan },
  sheetChipText: { color: colors.textDim, fontFamily: font.body, fontSize: 12 },
  sheetChipTextActive: { color: colors.cyan, fontWeight: "700" },
  sheetLevel: { flexDirection: "row", alignItems: "center", gap: 12, padding: 13, borderRadius: 14, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border, marginBottom: 8 },
  sheetLevelActive: { borderColor: colors.cyan, backgroundColor: colors.cyan + "12" },
  sheetLevelTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  sheetLevelMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 3 },
  sheetQuote: { marginTop: 16 },
  sheetQuoteTitle: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 14, marginBottom: 10 },
  sheetQuoteRow: { flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 6 },
  sheetQuoteLabel: { color: colors.textMute, fontFamily: font.body, fontSize: 12 },
  sheetQuoteValue: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 12, textAlign: "right" },
  sheetMarketRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 12, borderTopWidth: 1, borderTopColor: colors.divider, paddingVertical: 8, marginTop: 4 },
  sheetMarketMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 10, marginTop: 2 },
  sheetRisk: { color: colors.yellow, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 8 },
  sheetFooter: { padding: spacing.lg, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.bg },
  sheetApply: { minHeight: 50, borderRadius: 25, backgroundColor: colors.cyan, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  sheetApplyDisabled: { opacity: 0.42 },
  sheetApplyText: { color: "#000", fontFamily: font.display, fontWeight: "800", fontSize: 14 },
  brkRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: colors.divider },
  brkLbl: { color: colors.textDim, fontFamily: font.body, fontSize: 13 },
  brkVal: { color: colors.text, fontFamily: font.display, fontWeight: "700" },
});
