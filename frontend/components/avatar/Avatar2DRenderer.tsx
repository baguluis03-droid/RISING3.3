import { Image, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";

import { resolveAvatarLayers, frameToPercentStyle } from "@/src/avatar2d/resolver";
import type { Avatar2DState } from "@/src/avatar2d/types";

export function Avatar2DRenderer({
  avatar,
  style,
  testID = "avatar-2d-renderer",
}: {
  avatar?: Partial<Avatar2DState> | null;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}) {
  const layers = resolveAvatarLayers(avatar);
  return (
    <View style={[s.canvas, s.nonInteractive, style]} testID={testID}>
      {layers.map((layer) => (
        <Image
          key={layer.key}
          source={layer.source}
          resizeMode="stretch"
          style={[s.layer, frameToPercentStyle(layer.frame), { zIndex: layer.z }]}
          testID={`${testID}-layer-${layer.item_id}-${layer.z}`}
        />
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  canvas: {
    width: "100%",
    aspectRatio: 2 / 3,
    position: "relative",
    overflow: "visible",
  },
  layer: {
    position: "absolute",
  },
  nonInteractive: {
    pointerEvents: "none",
  },
});
