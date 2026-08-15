import { Dimensions, Image, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { assetUrl } from "@/src/api";
import { font } from "@/src/theme";

export const { width: SCREEN_W, height: SCREEN_H } = Dimensions.get("window");

const VERIFIED_BLUE = "#1DA1F2";
export { VERIFIED_BLUE };
export function VerifiedBadge({ size = 14 }: { size?: number }) {
  return <Ionicons name="checkmark-circle" size={size} color={VERIFIED_BLUE} />;
}

export function CoverBlock({ b64, imageUrl, coverUrl, asset, color = "#7B3CFF", size = 80, title = "" }: any) {
  const rawUrl = imageUrl || coverUrl || asset;
  const url = rawUrl ? assetUrl(rawUrl) : undefined;
  if (b64) {
    const uri = String(b64).startsWith("data:") ? b64 : `data:image/png;base64,${b64}`;
    return <Image source={{ uri }} style={{ width: size, height: size, borderRadius: 8 }} />;
  }
  if (url) return <Image source={{ uri: url }} style={{ width: size, height: size, borderRadius: 8 }} />;
  return (
    <View style={{ width: size, height: size, borderRadius: 8, backgroundColor: color, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      <View style={{ position: "absolute", top: -10, left: -10, width: size * 0.7, height: size * 0.7, borderRadius: size, backgroundColor: "#ffffff22" }} />
      <View style={{ position: "absolute", bottom: -15, right: -15, width: size * 0.6, height: size * 0.6, borderRadius: size, backgroundColor: "#00000044" }} />
      <Text style={{ color: "#fff", fontFamily: font.display, fontSize: size * 0.36, fontWeight: "900" }}>{(title || "?").charAt(0).toUpperCase()}</Text>
    </View>
  );
}

export function Mini({ label, value, color }: any) {
  return (
    <View style={{ flex: 1, backgroundColor: "#0A0A0A", padding: 14, borderRadius: 14, borderWidth: 1, borderColor: color + "55" }}>
      <Text style={{ color: "#888", fontFamily: font.body, fontSize: 11 }}>{label}</Text>
      <Text style={{ color, fontFamily: font.display, fontWeight: "800", fontSize: 20, marginTop: 4 }}>{value}</Text>
    </View>
  );
}
