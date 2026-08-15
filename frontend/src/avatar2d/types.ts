import type { ImageSourcePropType } from "react-native";

export type AvatarRigId = "female_v1" | "male_v1";

export type AvatarSlot =
  | "face_shape"
  | "eyes"
  | "eyebrows"
  | "nose"
  | "mouth"
  | "makeup"
  | "hair"
  | "top"
  | "bottom"
  | "dress"
  | "outerwear"
  | "shoes"
  | "headwear"
  | "glasses"
  | "earrings"
  | "necklace"
  | "wrist";

export type AvatarEquippedMap = Partial<Record<AvatarSlot, string | null>>;

export interface Avatar2DState {
  schema_version: 1;
  setup_complete: boolean;
  base_rig_id: AvatarRigId;
  skin_tone_id: string;
  equipped: AvatarEquippedMap;
  home_pose_id: "neutral_v1";
  revision: number;
  updated_at?: string | null;
}

export interface AvatarAssetFrame {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface AvatarPartDefinition {
  asset_key: string;
  z: number;
  frame?: AvatarAssetFrame;
}

export interface AvatarCatalogItem {
  id: string;
  slot: AvatarSlot;
  compatible_rigs: AvatarRigId[];
  parts: AvatarPartDefinition[];
  conflicts_slots?: AvatarSlot[];
  hides_slots?: AvatarSlot[];
  requires_slots?: AvatarSlot[];
}

export interface AvatarRigDefinition {
  id: AvatarRigId;
  logical_canvas: { width: 1024; height: 1536 };
  base_parts: AvatarPartDefinition[];
  default_skin_tone_id: string;
  default_equipped: AvatarEquippedMap;
}

export interface ResolvedAvatarLayer {
  key: string;
  source: ImageSourcePropType;
  z: number;
  frame?: AvatarAssetFrame;
  slot: AvatarSlot | "body";
  item_id: string;
}
