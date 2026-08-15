import { Ionicons } from "@expo/vector-icons";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import {
  HOME_LAYOUT_TARGETS,
  type HomeLayoutMap,
  type HomeLayoutTargetId,
} from "@/src/homeLayoutTuner";
import { colors, font } from "@/src/theme";
import { platformBoxShadow } from "@/src/utils/platformStyles";
import { HomeLiquidGlassBackdrop } from "@/components/ui/HomeLiquidGlass";

type Props = {
  visible: boolean;
  collapsed: boolean;
  selected: HomeLayoutTargetId;
  layout: HomeLayoutMap;
  historyCount: number;
  exporting: boolean;
  lowerCardsVisible: boolean;
  onToggleCollapsed: () => void;
  onClose: () => void;
  onSelect: (id: HomeLayoutTargetId) => void;
  onNudge: (axis: "x" | "y", amount: number) => void;
  onScale: (amount: number) => void;
  onToggleLock: () => void;
  onResetTarget: () => void;
  onResetAll: () => void;
  onSave: () => void;
  onExport: () => void;
  onToggleLowerCards: () => void;
};

function MiniButton({ label, onPress, disabled = false }: { label: string; onPress: () => void; disabled?: boolean }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} style={({ pressed }) => [s.miniButton, pressed && !disabled && s.pressed, disabled && s.disabled]}>
      <Text style={s.miniButtonText}>{label}</Text>
    </Pressable>
  );
}

export function HomeLayoutTunerPanel(props: Props) {
  if (!props.visible) return null;
  const current = props.layout[props.selected];
  return (
    <View style={[s.shell, props.collapsed && s.shellCollapsed]} testID="home-layout-tuner-panel">
      <HomeLiquidGlassBackdrop accent={colors.purple} radius={22} intensity={72} variant="dock" />
      <View style={s.gloss} />
      <View style={s.header}>
        <View style={{ flex: 1 }}>
          <Text style={s.eyebrow}>F6D.2.8 · VISUAL LAYOUT TUNER</Text>
          <Text style={s.title}>Editar Home no próprio jogo</Text>
        </View>
        <Pressable onPress={props.onToggleCollapsed} style={s.iconButton} testID="home-layout-tuner-collapse">
          <Ionicons name={props.collapsed ? "chevron-up" : "chevron-down"} size={19} color={colors.text} />
        </Pressable>
        <Pressable onPress={props.onClose} style={s.iconButton} testID="home-layout-tuner-close">
          <Ionicons name="close" size={20} color={colors.text} />
        </Pressable>
      </View>

      {props.collapsed ? (
        <View style={s.collapsedRow}>
          <Text style={s.collapsedText}>Selecionado: {HOME_LAYOUT_TARGETS.find((item) => item.id === props.selected)?.label}</Text>
          <Text style={s.collapsedValue}>X {current.x.toFixed(1)} · Y {current.y.toFixed(1)} · {Math.round(current.scale * 100)}%</Text>
        </View>
      ) : (
        <>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.targets}>
            {HOME_LAYOUT_TARGETS.map((target) => {
              const active = target.id === props.selected;
              return (
                <Pressable
                  key={target.id}
                  onPress={() => props.onSelect(target.id)}
                  style={[s.targetChip, active && s.targetChipActive]}
                  testID={`home-layout-target-${target.id}`}
                >
                  <Text style={[s.targetText, active && s.targetTextActive]}>{target.label}</Text>
                </Pressable>
              );
            })}
          </ScrollView>

          <View style={s.valuesRow}>
            <View style={s.valueCard}><Text style={s.valueLabel}>X</Text><Text style={s.value}>{current.x.toFixed(1)}</Text></View>
            <View style={s.valueCard}><Text style={s.valueLabel}>Y</Text><Text style={s.value}>{current.y.toFixed(1)}</Text></View>
            <View style={s.valueCard}><Text style={s.valueLabel}>ESCALA</Text><Text style={s.value}>{Math.round(current.scale * 100)}%</Text></View>
            <View style={s.valueCard}><Text style={s.valueLabel}>MOVIMENTOS</Text><Text style={s.value}>{props.historyCount}</Text></View>
          </View>

          <Text style={s.hint}>Arraste o elemento selecionado com 1 dedo. Use 2 dedos para aumentar/diminuir. Os botões abaixo fazem ajuste fino.</Text>

          <View style={s.controlRow}>
            <View style={s.controlGroup}>
              <Text style={s.controlLabel}>X</Text>
              <MiniButton label="−5" onPress={() => props.onNudge("x", -5)} />
              <MiniButton label="−1" onPress={() => props.onNudge("x", -1)} />
              <MiniButton label="+1" onPress={() => props.onNudge("x", 1)} />
              <MiniButton label="+5" onPress={() => props.onNudge("x", 5)} />
            </View>
            <View style={s.controlGroup}>
              <Text style={s.controlLabel}>Y</Text>
              <MiniButton label="−5" onPress={() => props.onNudge("y", -5)} />
              <MiniButton label="−1" onPress={() => props.onNudge("y", -1)} />
              <MiniButton label="+1" onPress={() => props.onNudge("y", 1)} />
              <MiniButton label="+5" onPress={() => props.onNudge("y", 5)} />
            </View>
            <View style={s.controlGroup}>
              <Text style={s.controlLabel}>Escala</Text>
              <MiniButton label="−5%" onPress={() => props.onScale(-0.05)} />
              <MiniButton label="−1%" onPress={() => props.onScale(-0.01)} />
              <MiniButton label="+1%" onPress={() => props.onScale(0.01)} />
              <MiniButton label="+5%" onPress={() => props.onScale(0.05)} />
            </View>
          </View>

          <View style={s.actions}>
            <Pressable onPress={props.onToggleLock} style={[s.action, current.locked && s.actionLocked]} testID="home-layout-tuner-lock">
              <Ionicons name={current.locked ? "lock-closed" : "lock-open-outline"} size={16} color={current.locked ? colors.yellow : colors.text} />
              <Text style={s.actionText}>{current.locked ? "Desbloquear" : "Bloquear"}</Text>
            </Pressable>
            <Pressable onPress={props.onResetTarget} style={s.action}><Ionicons name="refresh-outline" size={16} color={colors.text} /><Text style={s.actionText}>Reset alvo</Text></Pressable>
            <Pressable onPress={props.onResetAll} style={s.action}><Ionicons name="reload-outline" size={16} color={colors.text} /><Text style={s.actionText}>Reset tudo</Text></Pressable>
            <Pressable onPress={props.onToggleLowerCards} style={[s.action, !props.lowerCardsVisible && s.actionHidden]} testID="home-layout-tuner-toggle-lower-cards"><Ionicons name={props.lowerCardsVisible ? "eye-outline" : "eye-off-outline"} size={16} color={props.lowerCardsVisible ? colors.text : colors.pink} /><Text style={s.actionText}>{props.lowerCardsVisible ? "Ocultar cards" : "Mostrar cards"}</Text></Pressable>
            <Pressable onPress={props.onSave} style={[s.action, s.actionPrimary]} testID="home-layout-tuner-save"><Ionicons name="save-outline" size={16} color="#071018" /><Text style={s.actionPrimaryText}>Salvar</Text></Pressable>
            <Pressable onPress={props.onExport} disabled={props.exporting} style={[s.action, s.actionExport, props.exporting && s.disabled]} testID="home-layout-tuner-export"><Ionicons name="document-text-outline" size={16} color="#fff" /><Text style={s.actionText}>{props.exporting ? "Exportando..." : "Exportar JSON"}</Text></Pressable>
          </View>
        </>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  shell: {
    position: "absolute",
    left: 10,
    right: 10,
    bottom: 86,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: "rgba(142,91,255,0.48)",
    overflow: "hidden",
    padding: 12,
    zIndex: 1000,
    ...platformBoxShadow("#7A35FF", 0.34, 22, { width: 0, height: 10 }, 0),
  },
  shellCollapsed: { paddingBottom: 10 },
  gloss: { position: "absolute", left: 28, right: 28, top: 1, height: StyleSheet.hairlineWidth, backgroundColor: "rgba(255,255,255,0.34)", borderRadius: 99 },
  header: { flexDirection: "row", alignItems: "center", gap: 8 },
  eyebrow: { color: colors.cyan, fontFamily: font.display, fontSize: 8, fontWeight: "900", letterSpacing: 1.2 },
  title: { color: colors.text, fontFamily: font.display, fontSize: 14, fontWeight: "900", marginTop: 2 },
  iconButton: { width: 34, height: 34, borderRadius: 17, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(255,255,255,0.06)", borderWidth: 1, borderColor: "rgba(255,255,255,0.10)" },
  collapsedRow: { marginTop: 8, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  collapsedText: { color: colors.textDim, fontFamily: font.body, fontSize: 10, flex: 1 },
  collapsedValue: { color: colors.cyan, fontFamily: font.display, fontSize: 9, fontWeight: "900" },
  targets: { gap: 6, paddingVertical: 10 },
  targetChip: { paddingHorizontal: 10, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: "rgba(255,255,255,0.10)", backgroundColor: "rgba(255,255,255,0.04)" },
  targetChipActive: { borderColor: colors.cyan + "88", backgroundColor: colors.cyan + "1A" },
  targetText: { color: colors.textMute, fontFamily: font.display, fontSize: 9, fontWeight: "800" },
  targetTextActive: { color: colors.cyan },
  valuesRow: { flexDirection: "row", gap: 6 },
  valueCard: { flex: 1, minWidth: 0, borderRadius: 10, paddingHorizontal: 7, paddingVertical: 7, backgroundColor: "rgba(255,255,255,0.045)", borderWidth: 1, borderColor: "rgba(255,255,255,0.07)" },
  valueLabel: { color: colors.textMute, fontFamily: font.display, fontSize: 6.5, fontWeight: "900", letterSpacing: 0.6 },
  value: { color: colors.text, fontFamily: font.display, fontSize: 11, fontWeight: "900", marginTop: 2 },
  hint: { color: colors.textMute, fontFamily: font.body, fontSize: 9, lineHeight: 12, marginTop: 8 },
  controlRow: { marginTop: 8, gap: 6 },
  controlGroup: { flexDirection: "row", alignItems: "center", gap: 4 },
  controlLabel: { width: 38, color: colors.textDim, fontFamily: font.display, fontSize: 8, fontWeight: "900" },
  miniButton: { minWidth: 38, paddingHorizontal: 7, height: 28, borderRadius: 9, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(255,255,255,0.06)", borderWidth: 1, borderColor: "rgba(255,255,255,0.10)" },
  miniButtonText: { color: colors.text, fontFamily: font.display, fontSize: 9, fontWeight: "900" },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 10 },
  action: { minHeight: 32, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 5, paddingHorizontal: 9, borderRadius: 10, backgroundColor: "rgba(255,255,255,0.06)", borderWidth: 1, borderColor: "rgba(255,255,255,0.10)" },
  actionLocked: { borderColor: colors.yellow + "66", backgroundColor: colors.yellow + "12" },
  actionHidden: { borderColor: colors.pink + "66", backgroundColor: colors.pink + "12" },
  actionPrimary: { backgroundColor: colors.cyan, borderColor: colors.cyan },
  actionExport: { backgroundColor: "rgba(131,62,255,0.42)", borderColor: "rgba(176,116,255,0.58)" },
  actionText: { color: colors.text, fontFamily: font.display, fontSize: 8.5, fontWeight: "900" },
  actionPrimaryText: { color: "#071018", fontFamily: font.display, fontSize: 8.5, fontWeight: "900" },
  pressed: { opacity: 0.72 },
  disabled: { opacity: 0.48 },
});
