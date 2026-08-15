import { useCallback, useMemo, useState } from "react";
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId, HOME_MARKETS } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { Card, Tag } from "@/src/ui";

type CareerPanel = "overview" | "opportunities" | "skills" | "markets" | "progress";

const PANELS: { id: CareerPanel; label: string; icon: any }[] = [
  { id: "overview", label: "Visão", icon: "grid" },
  { id: "opportunities", label: "Oportunidades", icon: "briefcase" },
  { id: "skills", label: "Skills", icon: "barbell" },
  { id: "markets", label: "Mercados", icon: "earth" },
  { id: "progress", label: "Progresso", icon: "trophy" },
];

export default function Career() {
  const router = useRouter();
  const [data, setData] = useState<any>(null);
  const [skillsData, setSkillsData] = useState<any>(null);
  const [training, setTraining] = useState<string | null>(null);
  const [skillMsg, setSkillMsg] = useState<string>("");
  const [pressData, setPressData] = useState<any>(null);
  const [eventsData, setEventsData] = useState<any>(null);
  const [truthData, setTruthData] = useState<any>(null);
  const [pressBusy, setPressBusy] = useState<string | null>(null);
  const [pressMsg, setPressMsg] = useState<string>("");
  const [activePanel, setActivePanel] = useState<CareerPanel>("overview");

  const load = async () => {
    const id = await getArtistId();
    if (!id) return;
    const [state, truth] = await Promise.all([api.getState(id), api.frontendTruth(id)]);
    setData(state);
    setTruthData(truth);
    try {
      const sk = await api.skillsOptions(id);
      setSkillsData(sk);
    } catch {
      setSkillsData(null);
    }
    try {
      const press = await api.pressOverview(id);
      setPressData(press);
    } catch {
      setPressData(null);
    }
    try {
      const events = await api.eventsOverview(id);
      setEventsData(events);
    } catch {
      setEventsData(null);
    }
  };

  const doTrain = async (training_id: string) => {
    const id = await getArtistId();
    if (!id || training) return;
    setTraining(training_id);
    setSkillMsg("");
    try {
      const r = await api.skillsTrain(id, training_id);
      setSkillMsg(`+${r.gain} ${labelSkill(r.skill).toUpperCase()} · nível ${r.new_level}`);
      await load();
    } catch (e: any) {
      setSkillMsg(e?.message || "Erro no treino");
    } finally {
      setTraining(null);
    }
  };

  const doPressAction = async (opportunityId: string, action: "accept" | "decline") => {
    const id = await getArtistId();
    if (!id || pressBusy) return;
    setPressBusy(`${action}:${opportunityId}`);
    setPressMsg("");
    try {
      const res = action === "accept"
        ? await api.pressAccept(id, opportunityId)
        : await api.pressDecline(id, opportunityId);
      const opp = res?.opportunity || {};
      setPressMsg(action === "accept"
        ? `${opp.outlet_name || "Press"} agendado para a Semana ${opp.scheduled_week || "seguinte"}.`
        : `${opp.outlet_name || "Press"} recusado.`);
      await load();
    } catch (e: any) {
      setPressMsg(e?.message || "Erro na ação de Press");
    } finally {
      setPressBusy(null);
    }
  };

  useFocusEffect(useCallback(() => { load(); }, []));

  // Keep all hooks above any conditional return. React requires the hook order
  // to be identical between the loading render and the loaded Career render.
  const artist = data?.artist || {};
  const state = data?.state || {};
  const skills = useMemo(() => artist.skills || {}, [artist.skills]);
  const regional = useMemo(() => artist.regional_popularity || {}, [artist.regional_popularity]);

  const skillSummary = useMemo(() => summarizeSkills(skills), [skills]);
  const marketSummary = useMemo(() => summarizeMarkets(regional, artist.home_market), [regional, artist.home_market]);
  const careerStage = truthData?.career?.stage_label || "Indisponível";
  const pressHint = getPressHint(pressData?.summary, truthData);

  if (!data) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}>
        <View style={s.headerRow}>
          <View style={{ flex: 1 }}>
            <Text style={s.eyebrow}>CAREER HUB</Text>
            <Text style={s.title}>Career</Text>
            <Text style={s.subtitle}>Gerencie evolução, oportunidades e carreira pública sem poluir a tela.</Text>
          </View>
          <View style={s.weekBadge}>
            <Text style={s.weekLabel}>WEEK</Text>
            <Text style={s.weekValue}>{state?.week ?? 1}</Text>
          </View>
        </View>

        <HeroCard artist={artist} state={state} careerStage={careerStage} />

        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.panelTabs}>
          {PANELS.map((p) => {
            const active = activePanel === p.id;
            return (
              <Pressable
                key={p.id}
                testID={`career-tab-${p.id}`}
                onPress={() => setActivePanel(p.id)}
                style={[s.panelTab, active && s.panelTabActive]}
              >
                <Ionicons name={p.icon} size={15} color={active ? "#000" : colors.textDim} />
                <Text style={[s.panelTabText, active && s.panelTabTextActive]}>{p.label}</Text>
              </Pressable>
            );
          })}
        </ScrollView>

        {activePanel === "overview" && (
          <OverviewPanel
            artist={artist}
            state={state}
            skillSummary={skillSummary}
            marketSummary={marketSummary}
            pressHint={pressHint}
            pressSummary={pressData?.summary}
            eventsSummary={eventsData?.summary}
            onOpenSkills={() => setActivePanel("skills")}
            onOpenMarkets={() => setActivePanel("markets")}
            onOpenOpportunities={() => setActivePanel("opportunities")}
            onOpenProgress={() => setActivePanel("progress")}
          />
        )}

        {activePanel === "opportunities" && (
          <OpportunitiesPanel
            router={router}
            pressHint={pressHint}
            pressData={pressData}
            eventsData={eventsData}
            pressMsg={pressMsg}
            pressBusy={pressBusy}
            onPressAction={doPressAction}
          />
        )}

        {activePanel === "skills" && (
          <SkillsPanel
            skills={skills}
            skillSummary={skillSummary}
            skillsData={skillsData}
            skillMsg={skillMsg}
            training={training}
            onTrain={doTrain}
          />
        )}

        {activePanel === "markets" && (
          <MarketsPanel regional={regional} homeMarket={artist.home_market} marketSummary={marketSummary} />
        )}

        {activePanel === "progress" && (
          <ProgressPanel artist={artist} />
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function HeroCard({ artist, state, careerStage }: any) {
  return (
    <Card style={s.heroCard}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 14 }}>
        <View style={s.avatar}><Text style={s.avatarTxt}>{String(artist.stage_name || "?").charAt(0).toUpperCase()}</Text></View>
        <View style={{ flex: 1 }}>
          <Text style={s.name}>{artist.stage_name}</Text>
          <Text style={s.meta}>{artist.primary_genre} · {careerStage}</Text>
          <View style={s.tagRow}>
            <Tag color={colors.yellow}>FAMA {Math.round(Number(artist.fame || 0))}</Tag>
            <Tag color={colors.green}>REP {Math.round(Number(artist.reputation || 0))}</Tag>
            <Tag color={colors.cyan}>{artist.home_market || "USA"}</Tag>
          </View>
        </View>
      </View>
      <View style={s.resourceGrid}>
        <MiniStat icon="cash" label="Money" value={fmt.money(state?.money || 0)} color={colors.green} />
        <MiniStat icon="flash" label="Energy" value={`${Math.round(Number(state?.energy || 0))}%`} color={colors.yellow} />
        <MiniStat icon="sparkles" label="Inspiration" value={`${Math.round(Number(state?.inspiration || 0))}%`} color={colors.purple} />
        <MiniStat icon="headset" label="Listeners" value={fmt.num(artist.monthly_listeners || artist.current_monthly_listeners || 0)} color={colors.cyan} />
      </View>
    </Card>
  );
}

function OverviewPanel({ artist, state, skillSummary, marketSummary, pressHint, pressSummary, eventsSummary, onOpenSkills, onOpenMarkets, onOpenOpportunities, onOpenProgress }: any) {
  return (
    <View testID="career-panel-overview">
      <SectionHeader title="Resumo da carreira" subtitle="Cards limpos para acessar cada área sem transformar a Career numa lista gigante." />

      <View style={s.hubGrid}>
        <HubCard
          icon="megaphone"
          color={colors.pink}
          title="Public Career"
          value={eventsSummary?.scheduled_count ? `${eventsSummary.scheduled_count} live booking${eventsSummary.scheduled_count > 1 ? "s" : ""}` : eventsSummary?.invite_count ? `${eventsSummary.invite_count} event invite${eventsSummary.invite_count > 1 ? "s" : ""}` : pressSummary?.available_count ? `${pressSummary.available_count} press request${pressSummary.available_count > 1 ? "s" : ""}` : "Press, Events & Media"}
          description={eventsSummary?.available_count ? `${eventsSummary.available_count} live opportunities available · ${pressSummary?.career_stage_hint || pressHint.short}` : pressSummary?.career_stage_hint || pressHint.short}
          onPress={onOpenOpportunities}
          testID="career-open-public-career"
        />
        <HubCard
          icon="barbell"
          color={colors.yellow}
          title="Development"
          value={`${skillSummary.average}/100 avg`}
          description={`Top skill: ${labelSkill(skillSummary.topKey)} ${skillSummary.topValue}`}
          onPress={onOpenSkills}
          testID="career-open-skills"
        />
        <HubCard
          icon="earth"
          color={colors.cyan}
          title="Markets"
          value={marketSummary.strongestMarket}
          description={`${marketSummary.activeCount} mercados ativos · natal ${marketSummary.homeMarket}`}
          onPress={onOpenMarkets}
          testID="career-open-markets"
        />
        <HubCard
          icon="trophy"
          color={colors.green}
          title="Progress"
          value={fmt.num(artist.total_streams || 0)}
          description="Conquistas e marcos da carreira"
          onPress={onOpenProgress}
          testID="career-open-progress"
        />
      </View>

      <SectionHeader title="Próximas ações" subtitle="O que faz sentido resolver agora na carreira." />
      <Card style={s.actionStack}>
        <ActionRow
          icon="briefcase"
          color={colors.cyan}
          title="Trabalho, shows & showcases"
          meta="Ganhe dinheiro, construa base local e avance para oportunidades profissionais."
          onPress={onOpenOpportunities}
        />
        <ActionRow
          icon="barbell"
          color={colors.yellow}
          title="Treinar skills"
          meta={`Ponto fraco atual: ${labelSkill(skillSummary.lowKey)} ${skillSummary.lowValue}.`}
          onPress={onOpenSkills}
        />
        <ActionRow
          icon="calendar"
          color={colors.purple}
          title="Events & Festivals"
          meta={eventsSummary?.invite_count ? `${eventsSummary.invite_count} direct invite${eventsSummary.invite_count > 1 ? "s" : ""} waiting.` : "Apply for live slots or earn organic invitations."}
          onPress={onOpenOpportunities}
        />
        <ActionRow
          icon="newspaper"
          color={colors.pink}
          title="Press & Media"
          meta={pressHint.long}
          onPress={onOpenOpportunities}
          last
        />
      </Card>

      <SectionHeader title="Status público" subtitle="Visão rápida sem trazer charts para Career." />
      <View style={s.metricRow}>
        <MetricCard label="Fãs" value={fmt.num(artist.fans || 0)} icon="heart" color={colors.pink} />
        <MetricCard label="Streams" value={fmt.num(artist.total_streams || 0)} icon="play" color={colors.green} />
      </View>
      <View style={s.metricRow}>
        <MetricCard label="Hype" value={String(Math.round(Number(artist.hype || 0)))} icon="flame" color={colors.yellow} />
        <MetricCard label="Week" value={String(state?.week ?? 1)} icon="calendar" color={colors.cyan} />
      </View>
    </View>
  );
}

function OpportunitiesPanel({ router, pressHint, pressData, eventsData, pressMsg, pressBusy, onPressAction }: any) {
  const available = pressData?.available || [];
  const scheduled = pressData?.scheduled || [];
  const history = pressData?.history || [];
  const summary = pressData?.summary || {};
  return (
    <View testID="career-panel-opportunities">
      <SectionHeader title="Oportunidades" subtitle="Trabalho, shows locais, showcases, festivais e Press/Media dentro da carreira." />

      <Pressable
        testID="career-open-work"
        onPress={() => router.push("/work")}
        style={s.featureCard}
      >
        <View style={[s.featureIcon, { backgroundColor: colors.cyan + "22", borderColor: colors.cyan + "55" }]}>
          <Ionicons name="briefcase" size={24} color={colors.cyan} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={s.featureTitle}>Trabalho, Shows & Showcases</Text>
          <Text style={s.featureMeta}>Um único hub para trabalhos, gigs locais e oportunidades profissionais com candidatura, proposta e contrato.</Text>
          <View style={s.eventsFeatureStats}>
            <Text style={[s.eventsFeatureStat, { color: colors.pink }]}>{(eventsData?.available || []).filter((row: any) => row.event_type !== "festival" && !row.annual_festival).length} showcases disponíveis</Text>
          </View>
        </View>
        <Ionicons name="chevron-forward" size={20} color={colors.textMute} />
      </Pressable>


      <Pressable
        testID="career-open-events"
        onPress={() => router.push("/events")}
        style={[s.featureCard, s.eventsFeatureCard]}
      >
        <View style={s.eventsFeatureGlow} />
        <View style={[s.featureIcon, { backgroundColor: colors.purple + "28", borderColor: colors.purple + "66" }]}>
          <Ionicons name="calendar" size={24} color={colors.purple} />
        </View>
        <View style={{ flex: 1 }}>
          <View style={s.tagRow}>
            <Tag color={colors.purple}>FESTIVAIS</Tag>
            {(eventsData?.summary?.invite_count || 0) > 0 ? <Tag color={colors.yellow}>{eventsData.summary.invite_count} CONVITE</Tag> : null}
          </View>
          <Text style={s.featureTitle}>Festivais</Text>
          <Text style={s.featureMeta}>Catálogo exclusivo das grandes edições, convites, propostas e histórico da sua carreira nos festivais.</Text>
          <View style={s.eventsFeatureStats}>
            <Text style={s.eventsFeatureStat}>{(eventsData?.available || []).filter((row: any) => row.event_type === "festival" || row.annual_festival).length} edições</Text>
            <Text style={s.eventsFeatureDot}>•</Text>
            <Text style={s.eventsFeatureStat}>{eventsData?.summary?.scheduled_count || 0} agendados</Text>
          </View>
        </View>
        <Ionicons name="chevron-forward" size={20} color={colors.purple} />
      </Pressable>

      <SectionHeader
        title="Press & Media"
        subtitle={summary.career_stage_hint || pressHint.long}
      />

      <Card style={s.pressCard}>
        <View style={s.pressTopRow}>
          <View style={[s.featureIcon, { backgroundColor: colors.pink + "22", borderColor: colors.pink + "55" }]}>
            <Ionicons name="newspaper" size={24} color={colors.pink} />
          </View>
          <View style={{ flex: 1 }}>
            <View style={s.tagRow}>
              <Tag color={colors.pink}>PRESS AGENT · 2.7</Tag>
              <Tag color={colors.cyan}>CAREER</Tag>
            </View>
            <Text style={s.featureTitle}>Press Calendar & Media</Text>
            <Text style={s.featureMeta}>Convites surgem de sinais reais, têm prazo, entram no calendário e respeitam estágio, cooldown, relacionamento e fadiga de imprensa.</Text>
          </View>
        </View>
        <View style={s.pressStatsRow}>
          <MiniStat icon="mail-unread" label="Available" value={String(summary.available_count || 0)} color={colors.pink} />
          <MiniStat icon="calendar" label="Scheduled" value={String(summary.scheduled_count || 0)} color={colors.yellow} />
          <MiniStat icon="pulse" label="Fatigue" value={`${Math.round(Number(summary.press_fatigue || 0))}%`} color={colors.purple} />
          <MiniStat icon="people" label="Outlets" value={String(summary.relationship_count || 0)} color={colors.cyan} />
        </View>
        {pressMsg ? (
          <View testID="press-action-msg" style={s.skillMsg}>
            <Ionicons name="information-circle" size={16} color={colors.cyan} />
            <Text style={s.skillMsgT}>{pressMsg}</Text>
          </View>
        ) : null}
      </Card>

      {available.length > 0 ? (
        <>
          <SectionHeader title="Pedidos disponíveis" subtitle="Cada convite mostra alcance, risco, prazo e impacto proporcional ao seu momento." />
          {available.map((opp: any) => (
            <PressOpportunityCard
              key={opp.id}
              opp={opp}
              busy={pressBusy}
              onAccept={() => onPressAction(opp.id, "accept")}
              onDecline={() => onPressAction(opp.id, "decline")}
            />
          ))}
        </>
      ) : (
        <Card style={s.pressEmptyCard}>
          <Text style={s.pressPreviewTitle}>Sem pedidos ativos agora</Text>
          <Text style={s.pressPreviewText}>Lance música, busque playlist momentum ou cresça em mercados para atrair mídia. O sistema gera convites no advance-week.</Text>
        </Card>
      )}

      {scheduled.length > 0 ? (
        <>
          <SectionHeader title="Calendário de mídia" subtitle="Aparições aceitas são distribuídas por semana para evitar conflitos e spam." />
          {scheduled.map((opp: any) => <PressHistoryCard key={opp.id} opp={opp} scheduled />)}
        </>
      ) : null}

      {history.length > 0 ? (
        <>
          <SectionHeader title="Histórico recente" subtitle="Press concluída, recusada ou expirada." />
          {history.slice(0, 4).map((opp: any) => <PressHistoryCard key={opp.id} opp={opp} />)}
        </>
      ) : null}

      <SectionHeader title="Futuro da carreira" subtitle="Cards reservados, sem criar sistemas antes da hora." />
      <View style={s.lockedGrid}>
        <LockedCard icon="business" title="Label" />
        <LockedCard icon="airplane" title="Tour" />
        <LockedCard icon="person" title="Manager" />
      </View>
    </View>
  );
}

function PressOpportunityCard({ opp, busy, onAccept, onDecline }: any) {
  const isBusy = busy?.includes(opp.id);
  const locked = !opp.can_afford_energy;
  return (
    <Card style={s.pressOpportunityCard}>
      <View style={s.pressOpportunityHeader}>
        <View style={[s.smallIcon, { backgroundColor: colors.pink + "22" }]}>
          <Ionicons name={pressIcon(opp.media_kind) as any} size={18} color={colors.pink} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={s.pressOutlet}>{opp.outlet_name}</Text>
          <Text style={s.pressTitle}>{opp.title}</Text>
        </View>
        <Tag color={opp.tier >= 4 ? colors.yellow : colors.cyan}>TIER {opp.tier}</Tag>
      </View>
      <Text style={s.pressDescription}>{opp.description}</Text>
      <View style={s.pressInfoGrid}>
        <InfoPill icon="earth" text={opp.market || "Global"} color={colors.cyan} />
        <InfoPill icon="radio" text={opp.reach_level || "Low reach"} color={colors.green} />
        <InfoPill icon="shield-checkmark" text={`${opp.risk_level || "Low"} risk`} color={colors.purple} />
        <InfoPill icon="flash" text={`-${opp.energy_cost} Energy`} color={colors.yellow} />
        <InfoPill icon="time" text={`Reply W${opp.expires_week}`} color={colors.pink} />
      </View>
      <View style={s.pressImpactBox}>
        <Text style={s.pressImpactTitle}>Impacto estimado</Text>
        <Text style={s.pressImpactText}>{opp.estimated_impact}</Text>
        <Text style={s.pressImpactNumbers}>+{Math.round((opp.impact?.stream_pct || 0) * 100)}% streams · +{opp.impact?.hype || 0} hype · +{opp.impact?.reputation || 0} rep</Text>
        <Text style={s.pressPreviewText}>Why now: {(opp.eligibility_reasons || []).slice(0, 2).join(" · ") || opp.reason || "real campaign signal"}</Text>
      </View>
      {locked ? <Text style={s.skillTrainBlocked}>Energia insuficiente para aceitar agora.</Text> : null}
      <View style={s.pressActions}>
        <Pressable disabled={isBusy} onPress={onDecline} style={[s.pressBtn, s.pressBtnGhost]}>
          <Text style={s.pressBtnGhostText}>Recusar</Text>
        </Pressable>
        <Pressable disabled={isBusy || locked} onPress={onAccept} style={[s.pressBtn, s.pressBtnPrimary, (locked || isBusy) && { opacity: 0.55 }]}>
          {isBusy ? <ActivityIndicator size="small" color="#000" /> : <Text style={s.pressBtnPrimaryText}>Aceitar</Text>}
        </Pressable>
      </View>
    </Card>
  );
}

function PressHistoryCard({ opp, scheduled }: any) {
  const result = opp.result || {};
  return (
    <Card style={s.pressHistoryCard}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
        <View style={[s.smallIcon, { backgroundColor: scheduled ? colors.yellow + "22" : colors.bg3 }]}>
          <Ionicons name={scheduled ? "calendar" : "newspaper"} size={18} color={scheduled ? colors.yellow : colors.textDim} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={s.pressOutlet}>{opp.outlet_name}</Text>
          <Text style={s.pressHistoryMeta}>{opp.type_label} · {opp.status_label || opp.status}{scheduled ? ` · W${opp.scheduled_week}` : opp.completed_week ? ` · completed W${opp.completed_week}` : ""}</Text>
        </View>
      </View>
      {result.bonus_streams ? <Text style={s.pressPreviewText}>Resultado: +{fmt.num(result.bonus_streams)} streams · {result.market} · fatigue {Math.round(Number(result.press_fatigue_after || 0))}%</Text> : null}
    </Card>
  );
}

function InfoPill({ icon, text, color }: any) {
  return (
    <View style={[s.infoPill, { borderColor: color + "44", backgroundColor: color + "12" }]}>
      <Ionicons name={icon} size={13} color={color} />
      <Text style={s.infoPillText}>{text}</Text>
    </View>
  );
}

function SkillsPanel({ skills, skillSummary, skillsData, skillMsg, training, onTrain }: any) {
  return (
    <View testID="career-panel-skills">
      <SectionHeader title="Skills & Training" subtitle="Skills agora ficam concentradas aqui. A página principal mostra só o resumo." />

      <Card style={s.skillSummaryCard}>
        <View style={{ flexDirection: "row", gap: 10 }}>
          <MetricCard label="Média" value={`${skillSummary.average}`} icon="analytics" color={colors.cyan} compact />
          <MetricCard label="Top Skill" value={labelSkill(skillSummary.topKey)} icon="star" color={colors.yellow} compact />
        </View>
        <View style={{ marginTop: spacing.md }}>
          {Object.entries(skills).map(([k, v]: any) => (
            <SkillBar key={k} skillKey={k} value={Number(v || 0)} />
          ))}
        </View>
      </Card>

      <SectionHeader title="Treino de Skills" subtitle="Treine aqui mesmo. Custa Energia/Inspiração e evolui aos poucos." />
      {skillMsg ? (
        <View testID="skill-train-msg" style={s.skillMsg}>
          <Ionicons name="checkmark-circle" size={16} color={colors.green} />
          <Text style={s.skillMsgT}>{skillMsg}</Text>
        </View>
      ) : null}

      {skillsData?.options?.length > 0 ? (
        <View style={s.trainingGrid}>
          {skillsData.options.map((opt: any) => {
            const blocked = !opt.can_afford_energy || !opt.can_afford_inspiration || opt.maxed;
            const reason = opt.maxed
              ? "Skill no máximo"
              : !opt.can_afford_energy
              ? `Precisa ${opt.energy_cost} Energia`
              : !opt.can_afford_inspiration
              ? `Precisa ${opt.inspiration_cost} Inspiração`
              : "";
            return (
              <Pressable
                key={opt.id}
                testID={`skill-train-${opt.id}`}
                disabled={blocked || training === opt.id}
                onPress={() => onTrain(opt.id)}
                style={({ pressed }) => [s.skillTrainCard, blocked && { opacity: 0.5 }, pressed && { transform: [{ scale: 0.99 }] }]}
              >
                <View style={s.skillTrainHeader}>
                  <View style={[s.smallIcon, { backgroundColor: skillColor(opt.skill) + "22" }]}>
                    <Ionicons name={opt.icon as any} size={18} color={skillColor(opt.skill)} />
                  </View>
                  <Text style={s.skillTrainName} numberOfLines={1}>{opt.name}</Text>
                </View>
                <Text style={s.skillTrainMeta}>{labelSkill(opt.skill)} · Nível {opt.current_level}</Text>
                <Text style={s.skillTrainCost}>⚡ {opt.energy_cost}{opt.inspiration_cost > 0 ? `   ✨ ${opt.inspiration_cost}` : ""}</Text>
                {blocked ? (
                  <Text style={s.skillTrainBlocked}>{reason}</Text>
                ) : training === opt.id ? (
                  <ActivityIndicator color={colors.cyan} size="small" style={{ marginTop: 6 }} />
                ) : (
                  <Text style={s.skillTrainReady}>Toque para treinar</Text>
                )}
              </Pressable>
            );
          })}
        </View>
      ) : (
        <Card><Text style={s.empty}>Treinos indisponíveis no momento.</Text></Card>
      )}
    </View>
  );
}

function MarketsPanel({ regional, homeMarket, marketSummary }: any) {
  return (
    <View testID="career-panel-markets">
      <SectionHeader title="Markets" subtitle="Resumo regional compacto. Analytics pesados continuam no Streamify For Artists." />
      <View style={s.metricRow}>
        <MetricCard label="Mais forte" value={marketSummary.strongestMarket} icon="trending-up" color={colors.cyan} />
        <MetricCard label="Ativos" value={String(marketSummary.activeCount)} icon="radio" color={colors.green} />
      </View>
      <Card style={{ marginTop: spacing.md, padding: 0 }}>
        {HOME_MARKETS.map((mk, i) => {
          const rp = Number((regional || {})[mk] ?? 0);
          const isHome = homeMarket === mk;
          return (
            <View key={mk} style={[s.regionRow, i === HOME_MARKETS.length - 1 && { borderBottomWidth: 0 }]}>
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <Text style={s.regionName}>{mk}</Text>
                  {isHome && <Tag color={colors.cyan}>NATAL</Tag>}
                </View>
                <View style={[s.barBg, { marginTop: 6, height: 6 }]}> 
                  <View style={[s.barFill, { width: `${Math.min(100, rp)}%`, backgroundColor: isHome ? colors.cyan : colors.pink }]} />
                </View>
              </View>
              <Text style={s.regionVal}>{Math.round(rp)}</Text>
            </View>
          );
        })}
      </Card>
    </View>
  );
}

function ProgressPanel({ artist }: any) {
  return (
    <View testID="career-panel-progress">
      <SectionHeader title="Conquistas" subtitle="Marcos simples por enquanto. Awards ficam para um sistema futuro." />
      <View style={s.achievementGrid}>
        <Achievement icon="medal" label="Debut" earned={artist.total_streams > 0} />
        <Achievement icon="trophy" label="1º Release" earned={artist.total_streams > 1000} />
        <Achievement icon="star" label="10K Streams" earned={artist.total_streams > 10000} />
        <Achievement icon="diamond" label="100K Streams" earned={artist.total_streams > 100000} />
        <Achievement icon="flame" label="1M Streams" earned={artist.total_streams > 1000000} />
      </View>
    </View>
  );
}

function SectionHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <View style={s.sectionBlock}>
      <Text style={s.sectionTitle}>{title}</Text>
      {subtitle ? <Text style={s.sectionSubtitle}>{subtitle}</Text> : null}
    </View>
  );
}

function MiniStat({ icon, label, value, color }: any) {
  return (
    <View style={s.miniStat}>
      <Ionicons name={icon} size={16} color={color} />
      <Text style={s.miniLabel}>{label}</Text>
      <Text style={s.miniValue}>{value}</Text>
    </View>
  );
}

function MetricCard({ icon, label, value, color, compact }: any) {
  return (
    <View style={[s.metricCard, compact && { minHeight: 78 }]}> 
      <View style={[s.metricIcon, { backgroundColor: color + "22" }]}>
        <Ionicons name={icon} size={18} color={color} />
      </View>
      <Text style={s.metricLabel}>{label}</Text>
      <Text style={s.metricValue} numberOfLines={1}>{value}</Text>
    </View>
  );
}

function HubCard({ icon, color, title, value, description, onPress, testID }: any) {
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [s.hubCard, pressed && { opacity: 0.85 }]}> 
      <View style={[s.hubIcon, { backgroundColor: color + "22", borderColor: color + "55" }]}>
        <Ionicons name={icon} size={22} color={color} />
      </View>
      <Text style={s.hubTitle}>{title}</Text>
      <Text style={s.hubValue} numberOfLines={1}>{value}</Text>
      <Text style={s.hubDesc}>{description}</Text>
    </Pressable>
  );
}

function ActionRow({ icon, color, title, meta, onPress, last }: any) {
  return (
    <Pressable onPress={onPress} style={[s.actionRow, last && { borderBottomWidth: 0 }]}> 
      <View style={[s.actionIcon, { backgroundColor: color + "22" }]}>
        <Ionicons name={icon} size={18} color={color} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={s.actionTitle}>{title}</Text>
        <Text style={s.actionMeta}>{meta}</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={colors.textMute} />
    </Pressable>
  );
}

function SkillBar({ skillKey, value }: any) {
  return (
    <View style={{ marginBottom: 12 }}>
      <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
        <Text style={s.skillName}>{labelSkill(skillKey)}</Text>
        <Text style={s.skillVal}>{Math.round(Number(value || 0))}</Text>
      </View>
      <View style={s.barBg}>
        <View style={[s.barFill, { width: `${Math.min(100, Number(value || 0))}%`, backgroundColor: skillColor(skillKey) }]} />
      </View>
    </View>
  );
}

function LockedCard({ icon, title }: any) {
  return (
    <View style={s.lockedCard}>
      <Ionicons name={icon} size={18} color={colors.textMute} />
      <Text style={s.lockedTitle}>{title}</Text>
      <Text style={s.lockedMeta}>Futuro</Text>
    </View>
  );
}

function Achievement({ icon, label, earned }: any) {
  return (
    <View style={[s.ach, !earned && { opacity: 0.35 }]}>
      <Ionicons name={icon} size={22} color={earned ? colors.yellow : colors.textMute} />
      <Text style={s.achTxt}>{label}</Text>
    </View>
  );
}

function labelSkill(k: string) {
  const m: any = { songwriting: "Songwriting", vocals: "Vocais", production: "Produção", performance: "Performance", charisma: "Carisma", business: "Negócios" };
  return m[k] || k;
}

function skillColor(k: string) {
  const m: any = { songwriting: colors.cyan, vocals: colors.pink, production: colors.purple, performance: colors.yellow, charisma: colors.green, business: colors.blue };
  return m[k] || colors.cyan;
}

function summarizeSkills(skills: any) {
  const entries = Object.entries(skills || {}) as [string, any][];
  if (!entries.length) return { average: 0, topKey: "songwriting", topValue: 0, lowKey: "songwriting", lowValue: 0 };
  const sorted = entries.map(([k, v]) => [k, Number(v || 0)] as [string, number]).sort((a, b) => b[1] - a[1]);
  const low = [...sorted].sort((a, b) => a[1] - b[1])[0];
  const avg = Math.round(sorted.reduce((sum, [, v]) => sum + v, 0) / sorted.length);
  return { average: avg, topKey: sorted[0][0], topValue: Math.round(sorted[0][1]), lowKey: low[0], lowValue: Math.round(low[1]) };
}

function summarizeMarkets(regional: any, homeMarket?: string) {
  const entries = HOME_MARKETS.map((mk) => [mk, Number((regional || {})[mk] ?? 0)] as [string, number]);
  const sorted = [...entries].sort((a, b) => b[1] - a[1]);
  const strongest = sorted[0]?.[1] > 0 ? sorted[0][0] : (homeMarket || "USA");
  return {
    strongestMarket: strongest,
    activeCount: entries.filter(([, v]) => v > 0).length,
    homeMarket: homeMarket || "USA",
  };
}

function getPressHint(summary: any, truth: any) {
  const canonical = String(summary?.career_stage_hint || truth?.career?.diagnosis || "").trim();
  if (canonical) return { short: canonical, long: canonical };
  return {
    short: "Leitura canônica indisponível.",
    long: "O frontend não calcula elegibilidade de mídia. Aguarde o backend publicar essa leitura.",
  };
}

function pressIcon(kind: string) {
  const map: any = { podcast: "mic", radio: "radio", tv: "tv", review: "star", profile: "person-circle", interview: "chatbubbles" };
  return map[kind] || "newspaper";
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  headerRow: { flexDirection: "row", alignItems: "flex-start", gap: 14 },
  eyebrow: { color: colors.cyan, fontFamily: font.display, fontSize: 11, fontWeight: "900", letterSpacing: 1.4 },
  title: { color: colors.text, fontFamily: font.display, fontSize: 30, fontWeight: "900", marginTop: 2 },
  subtitle: { color: colors.textMute, fontFamily: font.body, fontSize: 12, lineHeight: 17, marginTop: 4 },
  weekBadge: { width: 64, borderRadius: radius.lg, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.cyan + "44", paddingVertical: 10, alignItems: "center" },
  weekLabel: { color: colors.textMute, fontFamily: font.display, fontSize: 9, fontWeight: "900", letterSpacing: 1 },
  weekValue: { color: colors.cyan, fontFamily: font.display, fontSize: 22, fontWeight: "900", marginTop: 1 },
  heroCard: { marginTop: spacing.lg, padding: spacing.lg },
  avatar: { width: 62, height: 62, borderRadius: 31, backgroundColor: colors.pink + "33", borderWidth: 2, borderColor: colors.pink, alignItems: "center", justifyContent: "center" },
  avatarTxt: { color: colors.text, fontSize: 25, fontFamily: font.display, fontWeight: "900" },
  name: { color: colors.text, fontSize: 21, fontFamily: font.display, fontWeight: "900" },
  meta: { color: colors.textMute, fontFamily: font.body, fontSize: 12, marginTop: 2 },
  tagRow: { flexDirection: "row", gap: 6, marginTop: 7, flexWrap: "wrap" },
  resourceGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: spacing.lg },
  miniStat: { width: "48%", backgroundColor: colors.bg3, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 11 },
  miniLabel: { color: colors.textMute, fontFamily: font.body, fontSize: 10, marginTop: 6 },
  miniValue: { color: colors.text, fontFamily: font.display, fontSize: 16, fontWeight: "900", marginTop: 1 },
  panelTabs: { gap: 8, paddingVertical: spacing.lg },
  panelTab: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 13, paddingVertical: 9, borderRadius: radius.pill, backgroundColor: colors.bg2, borderWidth: 1, borderColor: colors.border },
  panelTabActive: { backgroundColor: colors.cyan, borderColor: colors.cyan },
  panelTabText: { color: colors.textDim, fontFamily: font.display, fontWeight: "800", fontSize: 12 },
  panelTabTextActive: { color: "#000" },
  sectionBlock: { marginTop: spacing.md, marginBottom: spacing.sm },
  sectionTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 18 },
  sectionSubtitle: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 3 },
  hubGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  hubCard: { width: "48%", minHeight: 148, backgroundColor: colors.bg2, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, padding: 13 },
  hubIcon: { width: 38, height: 38, borderRadius: 19, borderWidth: 1, alignItems: "center", justifyContent: "center", marginBottom: 10 },
  hubTitle: { color: colors.textMute, fontFamily: font.body, fontSize: 11 },
  hubValue: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 15, marginTop: 3 },
  hubDesc: { color: colors.textDim, fontFamily: font.body, fontSize: 11, lineHeight: 15, marginTop: 5 },
  actionStack: { padding: 0, overflow: "hidden" },
  actionRow: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, borderBottomWidth: 1, borderBottomColor: colors.divider },
  actionIcon: { width: 38, height: 38, borderRadius: 19, alignItems: "center", justifyContent: "center" },
  actionTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 14 },
  actionMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 15, marginTop: 2 },
  metricRow: { flexDirection: "row", gap: 10, marginTop: spacing.sm },
  metricCard: { flex: 1, minHeight: 94, backgroundColor: colors.bg2, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, padding: 12 },
  metricIcon: { width: 32, height: 32, borderRadius: 16, alignItems: "center", justifyContent: "center", marginBottom: 8 },
  metricLabel: { color: colors.textMute, fontFamily: font.body, fontSize: 10 },
  metricValue: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 15, marginTop: 3 },
  featureCard: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, backgroundColor: colors.bg2, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.cyan + "33", marginTop: spacing.sm },
  featureIcon: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", borderWidth: 1 },
  featureTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 15 },
  featureMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 3, lineHeight: 16 },
  eventsFeatureCard: { overflow: "hidden", borderColor: colors.purple + "66", backgroundColor: "rgba(32,20,55,0.82)" },
  eventsFeatureGlow: { position: "absolute", width: 150, height: 150, borderRadius: 999, right: -55, top: -72, backgroundColor: colors.purple + "22" },
  eventsFeatureStats: { flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 6, marginTop: 9 },
  eventsFeatureStat: { color: colors.cyan, fontSize: 10, fontWeight: "800" },
  eventsFeatureDot: { color: colors.textMute, fontSize: 10 },
  pressCard: { marginTop: spacing.md, borderColor: colors.pink + "33" },
  pressTopRow: { flexDirection: "row", gap: 12, alignItems: "flex-start" },
  pressPreviewBox: { marginTop: spacing.md, padding: 12, borderRadius: radius.md, backgroundColor: colors.bg3, borderWidth: 1, borderColor: colors.pink + "22" },
  pressPreviewTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 13 },
  pressPreviewText: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 4 },

  pressStatsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: spacing.md },
  pressEmptyCard: { marginTop: spacing.sm, borderColor: colors.border },
  pressOpportunityCard: { marginTop: spacing.sm, borderColor: colors.pink + "33" },
  pressOpportunityHeader: { flexDirection: "row", alignItems: "center", gap: 10 },
  pressOutlet: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 14 },
  pressTitle: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  pressDescription: { color: colors.textDim, fontFamily: font.body, fontSize: 11, lineHeight: 16, marginTop: 10 },
  pressInfoGrid: { flexDirection: "row", flexWrap: "wrap", gap: 7, marginTop: 10 },
  infoPill: { flexDirection: "row", alignItems: "center", gap: 5, borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: 9, paddingVertical: 5 },
  infoPillText: { color: colors.textDim, fontFamily: font.display, fontWeight: "800", fontSize: 10 },
  pressImpactBox: { marginTop: 11, padding: 10, borderRadius: radius.md, backgroundColor: colors.bg3, borderWidth: 1, borderColor: colors.pink + "22" },
  pressImpactTitle: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 12 },
  pressImpactText: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 15, marginTop: 3 },
  pressImpactNumbers: { color: colors.pink, fontFamily: font.display, fontWeight: "900", fontSize: 10, marginTop: 6 },
  pressActions: { flexDirection: "row", gap: 9, marginTop: 12 },
  pressBtn: { flex: 1, minHeight: 40, borderRadius: radius.pill, alignItems: "center", justifyContent: "center", borderWidth: 1 },
  pressBtnGhost: { borderColor: colors.border, backgroundColor: colors.bg3 },
  pressBtnGhostText: { color: colors.textDim, fontFamily: font.display, fontWeight: "900", fontSize: 12 },
  pressBtnPrimary: { borderColor: colors.pink, backgroundColor: colors.pink },
  pressBtnPrimaryText: { color: "#000", fontFamily: font.display, fontWeight: "900", fontSize: 12 },
  pressHistoryCard: { marginTop: spacing.sm, padding: 12 },
  pressHistoryMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  lockedGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  lockedCard: { width: "48%", padding: 12, minHeight: 82, backgroundColor: colors.bg2, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, opacity: 0.72 },
  lockedTitle: { color: colors.textDim, fontFamily: font.display, fontWeight: "800", fontSize: 13, marginTop: 8 },
  lockedMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 10, marginTop: 2 },
  skillSummaryCard: { marginTop: spacing.sm },
  skillName: { color: colors.textDim, fontFamily: font.body, fontSize: 13 },
  skillVal: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  barBg: { height: 8, borderRadius: 4, backgroundColor: colors.bg3, marginTop: 4, overflow: "hidden" },
  barFill: { height: "100%", borderRadius: 4 },
  trainingGrid: { flexDirection: "row", gap: 9, flexWrap: "wrap", marginTop: spacing.sm },
  skillTrainCard: { width: "48%", padding: 12, backgroundColor: colors.bg2, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, minHeight: 128 },
  skillTrainHeader: { flexDirection: "row", alignItems: "center", gap: 7, marginBottom: 7 },
  smallIcon: { width: 30, height: 30, borderRadius: 15, alignItems: "center", justifyContent: "center" },
  skillTrainName: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 13, flex: 1 },
  skillTrainMeta: { color: colors.textDim, fontFamily: font.body, fontSize: 11 },
  skillTrainCost: { color: colors.yellow, fontFamily: font.display, fontSize: 11, marginTop: 6, fontWeight: "900" },
  skillTrainBlocked: { color: colors.pink, fontFamily: font.body, fontSize: 10, marginTop: 7, lineHeight: 14 },
  skillTrainReady: { color: colors.cyan, fontFamily: font.display, fontWeight: "800", fontSize: 10, marginTop: 7 },
  skillMsg: { flexDirection: "row", alignItems: "center", gap: 7, padding: 10, backgroundColor: colors.green + "22", borderRadius: radius.sm, borderWidth: 1, borderColor: colors.green + "55", marginTop: spacing.sm },
  skillMsgT: { color: colors.green, fontFamily: font.display, fontWeight: "800", fontSize: 12, flex: 1 },
  regionRow: { flexDirection: "row", alignItems: "center", paddingVertical: 12, paddingHorizontal: 14, borderBottomWidth: 1, borderBottomColor: colors.divider, gap: 12 },
  regionName: { color: colors.text, fontFamily: font.display, fontWeight: "800", fontSize: 13 },
  regionVal: { color: colors.textDim, fontFamily: font.display, fontWeight: "900", fontSize: 14, minWidth: 28, textAlign: "right" },
  achievementGrid: { flexDirection: "row", gap: 10, flexWrap: "wrap", marginTop: spacing.sm },
  ach: { width: 84, height: 84, backgroundColor: colors.bg2, borderRadius: radius.md, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.border, gap: 5 },
  achTxt: { color: colors.textDim, fontFamily: font.body, fontSize: 10, textAlign: "center" },
  empty: { color: colors.textMute, fontFamily: font.body, fontStyle: "italic" },
});
