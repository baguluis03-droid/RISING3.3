import { useCallback, useState } from "react";
import { View, Text, StyleSheet, ScrollView, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getArtistId } from "@/src/api";
import { colors, font, radius, spacing, fmt } from "@/src/theme";
import { Card, SectionTitle, StatChip, Tag } from "@/src/ui";

const CATEGORY_ICONS: Record<string, any> = {
  streaming_revenue: "musical-notes",
  show_income: "mic",
  work_income: "briefcase",
  career_bonus: "gift",
  other_income: "trending-up",
  recording_cost: "headset",
  feat_fee: "people",
  marketing_campaign: "megaphone",
  promoted_post: "rocket",
  promoted_pitch: "list",
  artwork_cost: "image",
  other_expense: "trending-down",
};

export default function Finances() {
  const [data, setData] = useState<any>(null);

  const load = async () => {
    const id = await getArtistId();
    if (!id) return;
    const f = await api.finances(id);
    setData(f);
  };
  useFocusEffect(useCallback(() => { load(); }, []));

  if (!data) return <SafeAreaView style={s.center}><ActivityIndicator color={colors.cyan} /></SafeAreaView>;

  const labels = data.category_labels || {};
  const byCategory: [string, any][] = Object.entries(data.by_category || {});
  byCategory.sort((a: any, b: any) => (b[1].income + b[1].expense) - (a[1].income + a[1].expense));

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}>
        <Text style={s.title}>Finanças</Text>

        <Card style={{ marginTop: spacing.lg, alignItems: "center", paddingVertical: 28 }}>
          <Text style={s.balLabel}>SALDO ATUAL</Text>
          <Text testID="finance-balance" style={s.bal}>{fmt.money(data.balance)}</Text>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
            <Tag color={colors.green}>+ {fmt.money(data.weekly_income)}/sem</Tag>
            <Tag color={colors.red}>- {fmt.money(data.weekly_expense)}/sem</Tag>
            <Tag color={data.weekly_net >= 0 ? colors.cyan : colors.red}>
              {data.weekly_net >= 0 ? "+" : ""}{fmt.money(data.weekly_net)} líquido
            </Tag>
          </View>
        </Card>

        <View style={{ flexDirection: "row", gap: 10, marginTop: spacing.md }}>
          <StatChip icon="trending-up" label="Receita Total" value={fmt.money(data.total_income)} color={colors.green} />
          <StatChip icon="trending-down" label="Gastos Totais" value={fmt.money(data.total_expense)} color={colors.red} />
        </View>
        <View style={{ flexDirection: "row", gap: 10, marginTop: 10 }}>
          <StatChip icon="podium" label="Lucro" value={fmt.money(data.profit)} color={data.profit >= 0 ? colors.cyan : colors.red} />
          <StatChip icon="cash" label="Royalties Sem." value={fmt.money(data.weekly_income)} color={colors.pink} />
        </View>

        {data.top_revenue_source && (
          <View style={s.summaryRow}>
            <View style={[s.summaryCard, { borderColor: colors.green + "55" }]}>
              <Text style={s.sumLbl}>MAIOR RECEITA</Text>
              <Text style={s.sumVal} numberOfLines={1}>{data.top_revenue_source.label}</Text>
              <Text style={[s.sumAmt, { color: colors.green }]}>+ {fmt.money(data.top_revenue_source.amount)}</Text>
            </View>
            {data.biggest_expense && (
              <View style={[s.summaryCard, { borderColor: colors.red + "55" }]}>
                <Text style={s.sumLbl}>MAIOR GASTO</Text>
                <Text style={s.sumVal} numberOfLines={1}>{data.biggest_expense.reason}</Text>
                <Text style={[s.sumAmt, { color: colors.red }]}>- {fmt.money(data.biggest_expense.amount)}</Text>
              </View>
            )}
          </View>
        )}

        {byCategory.length > 0 && (
          <>
            <SectionTitle>Por categoria</SectionTitle>
            {byCategory.map(([cat, agg]: any) => {
              const isIncome = agg.income > agg.expense;
              const total = isIncome ? agg.income : agg.expense;
              return (
                <View key={cat} style={s.catRow} testID={`finance-cat-${cat}`}>
                  <View style={[s.catIcon, { backgroundColor: (isIncome ? colors.green : colors.red) + "22" }]}>
                    <Ionicons name={CATEGORY_ICONS[cat] || "ellipse"} size={16} color={isIncome ? colors.green : colors.red} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.catLbl}>{labels[cat] || cat}</Text>
                    <Text style={s.catSub}>{agg.count} transação{agg.count === 1 ? "" : "s"}</Text>
                  </View>
                  <Text style={[s.catAmt, { color: isIncome ? colors.green : colors.red }]}>
                    {isIncome ? "+" : "-"}{fmt.money(total)}
                  </Text>
                </View>
              );
            })}
          </>
        )}

        {data.weekly_summary && data.weekly_summary.length > 0 && (
          <>
            <SectionTitle>Resumo semanal</SectionTitle>
            {data.weekly_summary.slice().reverse().map((w: any) => (
              <View key={w.week} style={s.weekRow}>
                <Text style={s.weekLbl}>Semana {w.week}</Text>
                <Text style={[s.weekIncome]}>+ {fmt.money(w.income)}</Text>
                <Text style={[s.weekExp]}>- {fmt.money(w.expense)}</Text>
                <Text style={[s.weekNet, { color: w.net >= 0 ? colors.cyan : colors.red }]}>
                  {w.net >= 0 ? "+" : ""}{fmt.money(w.net)}
                </Text>
              </View>
            ))}
          </>
        )}

        <SectionTitle>Histórico de transações</SectionTitle>
        {data.transactions.length === 0 && <Text style={s.empty}>Sem transações ainda.</Text>}
        {data.transactions.map((t: any) => (
          <View key={t.id} style={s.tx} testID={`tx-${t.id}`}>
            <View style={[s.txIcon, { backgroundColor: (t.type === "income" ? colors.green : colors.red) + "22" }]}>
              <Ionicons name={CATEGORY_ICONS[t.category] || (t.type === "income" ? "arrow-up" : "arrow-down")} size={16} color={t.type === "income" ? colors.green : colors.red} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.txReason} numberOfLines={1}>{t.reason}</Text>
              <Text style={s.txMeta}>Sem. {t.week} · {labels[t.category] || t.category || ""}</Text>
            </View>
            <Text style={[s.txAmt, { color: t.type === "income" ? colors.green : colors.red }]}>
              {t.type === "income" ? "+" : "-"}{fmt.money(t.amount)}
            </Text>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  title: { color: colors.text, fontFamily: font.display, fontSize: 28, fontWeight: "800" },
  balLabel: { color: colors.textMute, fontFamily: font.display, fontWeight: "700", letterSpacing: 2, fontSize: 11 },
  bal: { color: colors.cyan, fontFamily: font.display, fontWeight: "900", fontSize: 44, marginTop: 8 },
  empty: { color: colors.textMute, fontStyle: "italic" },
  tx: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, backgroundColor: colors.bg2, borderRadius: radius.md, marginBottom: 8, borderWidth: 1, borderColor: colors.border },
  txIcon: { width: 32, height: 32, borderRadius: 16, alignItems: "center", justifyContent: "center" },
  txReason: { color: colors.text, fontFamily: font.body, fontSize: 13 },
  txMeta: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  txAmt: { fontFamily: font.display, fontWeight: "800", fontSize: 14 },

  summaryRow: { flexDirection: "row", gap: 10, marginTop: 14 },
  summaryCard: { flex: 1, backgroundColor: colors.bg2, borderRadius: radius.md, borderWidth: 1, padding: 12 },
  sumLbl: { color: colors.textMute, fontFamily: font.display, fontWeight: "700", fontSize: 10, letterSpacing: 1.4 },
  sumVal: { color: colors.text, fontFamily: font.body, fontSize: 12, marginTop: 4 },
  sumAmt: { fontFamily: font.display, fontWeight: "900", fontSize: 18, marginTop: 6 },

  catRow: { flexDirection: "row", alignItems: "center", gap: 12, padding: 12, backgroundColor: colors.bg2, borderRadius: radius.md, marginBottom: 8, borderWidth: 1, borderColor: colors.border },
  catIcon: { width: 32, height: 32, borderRadius: 16, alignItems: "center", justifyContent: "center" },
  catLbl: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 13.5 },
  catSub: { color: colors.textMute, fontFamily: font.body, fontSize: 11, marginTop: 2 },
  catAmt: { fontFamily: font.display, fontWeight: "800", fontSize: 14 },

  weekRow: { flexDirection: "row", alignItems: "center", paddingVertical: 8, borderBottomWidth: 0.5, borderBottomColor: colors.border },
  weekLbl: { color: colors.text, fontFamily: font.display, fontWeight: "700", fontSize: 12, width: 90 },
  weekIncome: { color: colors.green, fontFamily: font.body, fontSize: 12, width: 80, textAlign: "right" },
  weekExp: { color: colors.red, fontFamily: font.body, fontSize: 12, width: 80, textAlign: "right" },
  weekNet: { fontFamily: font.display, fontWeight: "800", fontSize: 13, flex: 1, textAlign: "right" },
});
