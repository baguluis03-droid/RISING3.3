import { useEffect, useRef, useState } from "react";
import { Animated, Modal, Platform, StyleSheet, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";

import { api } from "@/src/api";
import { colors, font } from "@/src/theme";

const ADVANCE_TIPS = [
  "Seu resumo reunirá streams, ouvintes, fãs, royalties e charts.",
  "Músicas antigas continuam vivas quando o catálogo mantém consumo real.",
  "Uma estreia pode entrar, subir, cair, reentrar ou sair dos charts.",
  "Ouvintes mensais representam a atividade estimada das últimas quatro semanas.",
  "O mundo musical, os NPCs e as oportunidades também avançam nesta passagem.",
];

type AdvanceProgress = {
  status?: string;
  progress?: number;
  stage?: string;
  label?: string;
  elapsed_seconds?: number;
};

export function AdvanceLoadingModal({
  visible,
  artistId,
  fromWeek,
}: {
  visible: boolean;
  artistId?: string;
  fromWeek?: number;
}) {
  const [progress, setProgress] = useState<AdvanceProgress>({
    status: "running",
    progress: 1,
    label: "Preparando a simulação semanal",
    elapsed_seconds: 0,
  });
  const [tip, setTip] = useState(0);
  const [localElapsed, setLocalElapsed] = useState(0);
  const pulse = useRef(new Animated.Value(0.4)).current;

  useEffect(() => {
    if (!visible) {
      setProgress({ status: "idle", progress: 0, label: "Pronto para avançar", elapsed_seconds: 0 });
      setTip(0);
      setLocalElapsed(0);
      return;
    }
    const startedAt = Date.now();
    setProgress({ status: "running", progress: 1, label: "Preparando a simulação semanal", elapsed_seconds: 0 });
    const elapsedTimer = setInterval(() => {
      setLocalElapsed(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    }, 500);
    const tipTimer = setInterval(() => {
      setTip((value) => (value + 1) % ADVANCE_TIPS.length);
    }, 4800);
    let cancelled = false;
    const poll = async () => {
      if (!artistId) return;
      try {
        const payload = await api.advanceWeekProgress(artistId) as AdvanceProgress;
        if (!cancelled && payload?.status !== "idle") setProgress(payload);
      } catch {
        // The progress read model is best-effort. The authoritative POST keeps
        // running and the UI continues with elapsed time instead of fake data.
      }
    };
    void poll();
    const pollTimer = setInterval(() => { void poll(); }, 700);
    const animation = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 700, useNativeDriver: Platform.OS !== "web" }),
        Animated.timing(pulse, { toValue: 0.4, duration: 700, useNativeDriver: Platform.OS !== "web" }),
      ])
    );
    animation.start();
    return () => {
      cancelled = true;
      clearInterval(elapsedTimer);
      clearInterval(tipTimer);
      clearInterval(pollTimer);
      animation.stop();
    };
  }, [visible, artistId, pulse]);

  const serverProgress = Math.max(0, Math.min(100, Number(progress.progress || 0)));
  const elapsed = Math.max(localElapsed, Math.floor(Number(progress.elapsed_seconds || 0)));
  const showServerProgress = serverProgress > 1 || progress.status === "completed";

  return (
    <Modal visible={visible} transparent animationType="fade" statusBarTranslucent>
      <View style={ms.backdrop} testID="advance-week-loading-modal">
        <View style={ms.card}>
          <View style={ms.weekRoute}>
            <Text style={ms.weekSmall}>SEMANA</Text>
            <Text style={ms.weekNumber}>{fromWeek || "—"}</Text>
            <Ionicons name="arrow-forward" size={18} color={colors.textMute} />
            <Text style={[ms.weekNumber, { color: colors.cyan }]}>{fromWeek ? fromWeek + 1 : "—"}</Text>
          </View>
          <Animated.View style={[ms.iconWrap, { opacity: pulse, transform: [{ scale: pulse.interpolate({ inputRange: [0.4, 1], outputRange: [0.92, 1.06] }) }] }]}>
            <Ionicons name="musical-notes" size={36} color={colors.cyan} />
          </Animated.View>
          <Text style={ms.title}>O mundo musical está avançando</Text>
          <Text style={ms.step} testID="advance-week-loading-step">
            {progress.label || "Simulando a semana"}
          </Text>
          {showServerProgress ? (
            <View style={ms.progressBlock} testID="advance-week-real-progress">
              <View style={ms.progressMeta}>
                <Text style={ms.progressLabel}>PROGRESSO DO SERVIDOR</Text>
                <Text style={ms.progressPct}>{Math.round(serverProgress)}%</Text>
              </View>
              <View style={ms.progressTrack}>
                <View style={[ms.progressFill, { width: `${serverProgress}%` }]} />
              </View>
            </View>
          ) : (
            <Text style={ms.bestEffort}>Conectando ao progresso real do servidor…</Text>
          )}
          <Text style={ms.elapsed} testID="advance-week-elapsed">{elapsed}s decorridos</Text>
          <View style={ms.tipCard}>
            <Ionicons name="sparkles" size={15} color={colors.yellow} />
            <Text style={ms.tipText}>{ADVANCE_TIPS[tip]}</Text>
          </View>
          <Text style={ms.integrityNote}>A semana só abre quando os sistemas essenciais terminarem.</Text>
        </View>
      </View>
    </Modal>
  );
}

const ms = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.9)",
    alignItems: "center",
    justifyContent: "center",
    padding: 20,
  },
  card: {
    width: "100%",
    maxWidth: 360,
    backgroundColor: "#101119",
    borderRadius: 24,
    padding: 28,
    alignItems: "center",
    borderWidth: 1,
    borderColor: colors.cyan + "44",
  },
  weekRoute: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    backgroundColor: "#171923",
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 8,
    marginBottom: 20,
  },
  weekSmall: {
    color: colors.textMute,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 9,
    letterSpacing: 1.5,
  },
  weekNumber: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 16,
  },
  iconWrap: {
    width: 74,
    height: 74,
    borderRadius: 37,
    backgroundColor: colors.cyan + "18",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 18,
    borderWidth: 1,
    borderColor: colors.cyan + "33",
  },
  title: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 18,
    textAlign: "center",
  },
  step: {
    color: colors.cyan,
    fontFamily: font.body,
    fontSize: 13,
    marginTop: 10,
    minHeight: 20,
    textAlign: "center",
  },
  progressBlock: {
    width: "100%",
    marginTop: 20,
  },
  progressMeta: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 7,
  },
  progressLabel: {
    color: colors.textMute,
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 9,
    letterSpacing: 1.2,
  },
  progressPct: {
    color: colors.cyan,
    fontFamily: font.display,
    fontWeight: "900",
    fontSize: 11,
  },
  progressTrack: {
    width: "100%",
    height: 7,
    borderRadius: 999,
    backgroundColor: "#252734",
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    borderRadius: 999,
    backgroundColor: colors.cyan,
  },
  bestEffort: {
    color: colors.textMute,
    fontFamily: font.body,
    fontSize: 11,
    marginTop: 20,
  },
  elapsed: {
    color: "#fff",
    fontFamily: font.display,
    fontWeight: "800",
    fontSize: 12,
    marginTop: 12,
  },
  tipCard: {
    width: "100%",
    marginTop: 20,
    backgroundColor: "#171923",
    borderRadius: 14,
    padding: 13,
    flexDirection: "row",
    gap: 9,
    alignItems: "flex-start",
    borderWidth: 1,
    borderColor: colors.yellow + "22",
  },
  tipText: {
    flex: 1,
    color: colors.textDim,
    fontFamily: font.body,
    fontSize: 11,
    lineHeight: 16,
  },
  integrityNote: {
    color: colors.textMute,
    fontFamily: font.body,
    fontSize: 9,
    lineHeight: 13,
    marginTop: 14,
    textAlign: "center",
  },
});
