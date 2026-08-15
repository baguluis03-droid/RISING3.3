import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";

import { api } from "@/src/api";
import { colors, font, radius, spacing } from "@/src/theme";
import type { BootstrapStatusResponse } from "@/src/contracts";

const POLL_MS = 650;
const CONNECTION_RETRY_MS = 3000;

type BootstrapStatus = BootstrapStatusResponse;

export default function BootstrapScreen() {
  const router = useRouter();
  const [status, setStatus] = useState<BootstrapStatus | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const startRequested = useRef(false);

  const refresh = useCallback(async () => {
    try {
      const next = await api.bootstrapStatus();
      setStatus(next);
      setRequestError(null);
      if (next?.ready && next?.can_create_save) {
        router.replace("/saves");
      }
      return next;
    } catch (error: any) {
      setRequestError(error?.message || "Não foi possível verificar o universo.");
      return null;
    }
  }, [router]);

  const begin = useCallback(async (force = false) => {
    if (force) startRequested.current = true;
    setStarting(true);
    setRequestError(null);
    try {
      const next = force ? await api.bootstrapRetry() : await api.bootstrapStart();
      setStatus(next);
    } catch (error: any) {
      startRequested.current = false;
      setRequestError(error?.message || "Não foi possível iniciar a preparação.");
    } finally {
      setStarting(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const cycle = async () => {
      const next = await refresh();
      if (!alive) return;
      // Never issue a mutating bootstrap start when the status request itself
      // failed. That old branch left mobile/web waiting on two unreachable
      // requests while the screen remained silently at 0%.
      if (next && !next.ready && next.status !== "failed" && !startRequested.current) {
        startRequested.current = true;
        await begin(false);
      }
      if (alive && !next?.ready) {
        timer = setTimeout(cycle, next ? POLL_MS : CONNECTION_RETRY_MS);
      }
    };

    cycle();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [begin, refresh]);


  const progress = Math.max(0, Math.min(100, Number(status?.progress || 0)));
  const steps = useMemo(() => status?.steps || [], [status?.steps]);
  const failed = status?.status === "failed";
  const connectionFailed = Boolean(requestError);

  const retry = useCallback(async () => {
    if (failed) {
      await begin(true);
      return;
    }
    setStarting(true);
    try {
      await refresh();
    } finally {
      setStarting(false);
    }
  }, [begin, failed, refresh]);

  return (
    <SafeAreaView style={s.safe} edges={["top", "bottom"]}>
      <View style={s.content}>
        <View style={s.logoWrap}>
          <View style={s.logoOrb}>
            <Ionicons name="musical-notes" size={34} color={colors.cyan} />
          </View>
          <Text style={s.brand}>RISING STAR</Text>
          <Text style={s.subtitle}>PREPARANDO SEU UNIVERSO</Text>
        </View>

        <View style={s.card} testID="world-bootstrap-card">
          <View style={s.cardHead}>
            <View style={{ flex: 1 }}>
              <Text style={s.cardTitle}>
                {connectionFailed
                  ? "Não foi possível conectar ao jogo"
                  : failed
                    ? "A preparação foi interrompida"
                    : "Construindo o mundo completo"}
              </Text>
              <Text style={s.cardSub}>
                {connectionFailed
                  ? "O universo pode estar pronto, mas o app não recebeu a resposta do backend."
                  : failed
                  ? "Nada parcial será liberado. Tente novamente para reconstruir com segurança."
                  : status?.current_step_label || "Verificando a estrutura do jogo..."}
              </Text>
            </View>
            {!failed && !connectionFailed && <ActivityIndicator color={colors.cyan} />}
          </View>

          <View style={s.progressTrack}>
            <View style={[s.progressFill, { width: `${progress}%` }]} />
          </View>
          <View style={s.progressRow}>
            <Text style={s.progressLabel}>{progress}%</Text>
            <Text style={s.progressHint}>Primeira preparação pode demorar mais.</Text>
          </View>

          <View style={s.steps}>
            {steps.map((step) => (
              <View key={step.id} style={s.stepRow}>
                <View style={[
                  s.stepDot,
                  step.status === "done" && s.stepDotDone,
                  step.status === "active" && s.stepDotActive,
                ]}>
                  {step.status === "done" ? (
                    <Ionicons name="checkmark" size={12} color={colors.bg} />
                  ) : step.status === "active" ? (
                    <ActivityIndicator size={10} color={colors.bg} />
                  ) : null}
                </View>
                <Text style={[
                  s.stepText,
                  step.status === "active" && { color: colors.text },
                  step.status === "done" && { color: colors.cyan },
                ]}>{step.label}</Text>
              </View>
            ))}
          </View>

          {(status?.error || requestError) && (
            <Text style={s.error}>{status?.error || requestError}</Text>
          )}

          {(failed || connectionFailed) && (
            <Pressable
              testID="world-bootstrap-retry"
              disabled={starting}
              onPress={retry}
              style={({ pressed }) => [s.retry, pressed && { opacity: 0.8 }]}
            >
              {starting ? (
                <ActivityIndicator color={colors.bg} />
              ) : (
                <>
                  <Ionicons name="refresh" size={17} color={colors.bg} />
                  <Text style={s.retryText}>{connectionFailed ? "Reconectar" : "Tentar novamente"}</Text>
                </>
              )}
            </Pressable>
          )}
        </View>

        <Text style={s.footer}>
          O seletor de saves só será liberado quando NPCs, catálogos, Streamify,
          Billbowl, Space, mercados e estruturas atuais estiverem prontos.
        </Text>
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  content: { flex: 1, justifyContent: "center", paddingHorizontal: spacing.xl, paddingVertical: spacing.xl },
  logoWrap: { alignItems: "center", marginBottom: spacing.xl },
  logoOrb: { width: 74, height: 74, borderRadius: 37, backgroundColor: colors.cyan + "16", borderWidth: 1, borderColor: colors.cyan + "66", alignItems: "center", justifyContent: "center", marginBottom: spacing.md },
  brand: { color: colors.text, fontFamily: font.display, fontWeight: "900", fontSize: 30, letterSpacing: 3 },
  subtitle: { color: colors.pink, fontFamily: font.display, fontWeight: "800", fontSize: 11, letterSpacing: 3, marginTop: 5 },
  card: { backgroundColor: colors.bg2, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, padding: spacing.lg },
  cardHead: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  cardTitle: { color: colors.text, fontFamily: font.display, fontSize: 18, fontWeight: "800" },
  cardSub: { color: colors.textDim, fontFamily: font.body, fontSize: 12, lineHeight: 18, marginTop: 5 },
  progressTrack: { height: 9, borderRadius: 999, backgroundColor: colors.bg3, overflow: "hidden", marginTop: spacing.lg },
  progressFill: { height: "100%", borderRadius: 999, backgroundColor: colors.cyan },
  progressRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 7 },
  progressLabel: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", fontSize: 12 },
  progressHint: { color: colors.textMute, fontFamily: font.body, fontSize: 10 },
  steps: { marginTop: spacing.lg, gap: 10 },
  stepRow: { flexDirection: "row", alignItems: "center", gap: 10 },
  stepDot: { width: 22, height: 22, borderRadius: 11, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.bg3, alignItems: "center", justifyContent: "center" },
  stepDotDone: { backgroundColor: colors.cyan, borderColor: colors.cyan },
  stepDotActive: { backgroundColor: colors.pink, borderColor: colors.pink },
  stepText: { color: colors.textMute, fontFamily: font.body, fontSize: 12, flex: 1 },
  error: { color: colors.red, fontFamily: font.body, fontSize: 12, lineHeight: 17, marginTop: spacing.md },
  retry: { marginTop: spacing.lg, height: 48, borderRadius: radius.md, backgroundColor: colors.cyan, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  retryText: { color: colors.bg, fontFamily: font.display, fontWeight: "900", fontSize: 13 },
  footer: { color: colors.textMute, fontFamily: font.body, fontSize: 11, lineHeight: 16, textAlign: "center", marginTop: spacing.lg, paddingHorizontal: spacing.md },
});
