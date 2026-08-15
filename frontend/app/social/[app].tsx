import { useEffect, useState } from "react";
import { View, ActivityIndicator } from "react-native";
import { useLocalSearchParams, useRouter } from "expo-router";
import { api, getArtistId } from "@/src/api";
import { colors } from "@/src/theme";
import { MessagesApp } from "@/components/social/messages/MessagesApp";
import { Pulse, Lens, TokTok, VideoTube, Streamify, AppleSound, VideoTubeStudio, TokTokCenter, Radio, News, Fanbase } from "@/components/social/apps";

// =============== APP ROUTER ===============
export default function SocialAppScreen() {
  const { app, profileId } = useLocalSearchParams<{ app: string; profileId?: string }>();
  const router = useRouter();
  const [aid, setAid] = useState<string | null>(null);
  const [state, setState] = useState<any>(null);

  useEffect(() => {
    (async () => {
      const id = await getArtistId();
      if (!id) return;
      setAid(id);
      const st = await api.getState(id).catch(() => null);
      setState(st);
    })();
  }, []);

  if (!aid) return <View style={{ flex: 1, backgroundColor: "#000", alignItems: "center", justifyContent: "center" }}><ActivityIndicator color={colors.cyan} /></View>;

  const props = { aid, state, router, initialProfileId: profileId };
  switch (app) {
    case "pulse": return <Pulse {...props} />;
    case "lens": return <Lens {...props} />;
    case "toktok": return <TokTok {...props} />;
    case "videotube": return <VideoTube {...props} />;
    case "streamify": return <Streamify {...props} />;
    case "applesound": return <AppleSound {...props} />;
    case "videotube-studio": return <VideoTubeStudio {...props} />;
    case "toktok-center": return <TokTokCenter {...props} />;
    case "radio": return <Radio {...props} />;
    case "messages": return <MessagesApp {...props} />;
    case "news": return <News {...props} />;
    case "fanbase": return <Fanbase {...props} />;
    default: return null;
  }
}
