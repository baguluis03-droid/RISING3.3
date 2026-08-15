import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable } from "react-native";
import { useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api } from "@/src/api";
import { AppShell, BackBtn } from "@/components/social/_shell";
import { s } from "./styles";
import type { NewsArticle } from "@/src/contracts";

// =============== NEWS ===============
export function News({ aid, state, router }: any) {
  const [news, setNews] = useState<NewsArticle[]>([]);
  const [active, setActive] = useState<NewsArticle | null>(null);
  const load = useCallback(async () => { const n = await api.news(aid); setNews(n); }, [aid]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (active) {
    return (
      <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
        <View style={s.newsHeaderBar}>
          <BackBtn onPress={() => setActive(null)} />
          <Text style={s.newsLogo}>News</Text>
          <View style={{ width: 36 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: 18, paddingBottom: 140 }}>
          <Text style={[s.newsCat, { color: active.category === "hit" ? "#1DB954" : active.category === "flop" ? "#FF5C5C" : "#E100FF" }]}>{(active.category || "música").toUpperCase()}</Text>
          <Text style={s.newsBig}>{active.headline}</Text>
          <Text style={s.newsDate}>SEMANA {active.week}</Text>
          <View style={[s.newsImg, { backgroundColor: active.category === "hit" ? "#1DB95444" : active.category === "flop" ? "#FF5C5C44" : "#E100FF44" }]} />
          <Text style={s.newsArtBody}>{active.body}</Text>
        </ScrollView>
      </AppShell>
    );
  }

  const hero = news[0];
  const rest = news.slice(1);

  return (
    <AppShell dateLabel={state?.state?.fictional_date} week={state?.state?.week}>
      <View style={s.newsHeaderBar}>
        <BackBtn onPress={() => router.back()} />
        <Text style={s.newsLogo}>News</Text>
        <View style={{ width: 36 }} />
      </View>
      <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
        {hero && (
          <Pressable testID={`news-hero`} onPress={() => setActive(hero)} style={s.newsHero}>
            <View style={[s.newsHeroImg, { backgroundColor: hero.category === "hit" ? "#1DB95466" : hero.category === "flop" ? "#FF5C5C66" : "#E100FF66" }]}>
              <Ionicons name="newspaper" size={64} color="#fff" />
            </View>
            <View style={{ padding: 16 }}>
              <Text style={[s.newsCat, { color: hero.category === "hit" ? "#1DB954" : hero.category === "flop" ? "#FF5C5C" : "#E100FF" }]}>{(hero.category || "música").toUpperCase()} · SEMANA {hero.week}</Text>
              <Text style={s.newsHeroTitle}>{hero.headline}</Text>
              <Text style={s.newsHeroBody} numberOfLines={2}>{hero.body}</Text>
            </View>
          </Pressable>
        )}
        <Text style={s.newsSection}>Mais notícias</Text>
        {rest.map((n) => (
          <Pressable testID={`news-${n.id}`} key={n.id} onPress={() => setActive(n)} style={s.newsItem}>
            <View style={{ flex: 1 }}>
              <Text style={s.newsItemT} numberOfLines={2}>{n.headline}</Text>
              <Text style={s.newsItemMeta}>{(n.category || "").toUpperCase()} · sem {n.week}</Text>
            </View>
            <View style={[s.newsItemImg, { backgroundColor: n.category === "hit" ? "#1DB95444" : n.category === "flop" ? "#FF5C5C44" : "#E100FF44" }]} />
          </Pressable>
        ))}
      </ScrollView>
    </AppShell>
  );
}
