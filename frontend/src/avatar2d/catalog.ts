import type { AvatarCatalogItem, AvatarRigDefinition, AvatarRigId } from "./types";

export const AVATAR_SCHEMA_VERSION = 1 as const;
export const AVATAR_LOGICAL_CANVAS = { width: 1024, height: 1536 } as const;

export const AVATAR_ASSETS = {
  female_body_dev: require("@/assets/avatar2d/dev/female_body.png"),
  female_hair_back_dev: require("@/assets/avatar2d/dev/female_hair_back.png"),
  female_hair_front_dev: require("@/assets/avatar2d/dev/female_hair_front.png"),
  female_top_dev: require("@/assets/avatar2d/dev/female_top.png"),
  female_bottom_dev: require("@/assets/avatar2d/dev/female_bottom.png"),
  female_shoes_dev: require("@/assets/avatar2d/dev/female_shoes.png"),
  male_body_dev: require("@/assets/avatar2d/dev/male_body.png"),
  male_hair_back_dev: require("@/assets/avatar2d/dev/male_hair_back.png"),
  male_hair_front_dev: require("@/assets/avatar2d/dev/male_hair_front.png"),
  male_top_dev: require("@/assets/avatar2d/dev/male_top.png"),
  male_bottom_dev: require("@/assets/avatar2d/dev/male_bottom.png"),
  male_shoes_dev: require("@/assets/avatar2d/dev/male_shoes.png"),
} as const;

export type AvatarAssetKey = keyof typeof AVATAR_ASSETS;

export const AVATAR_CATALOG: AvatarCatalogItem[] = [
  {
    id: "f_hair_dev_01",
    slot: "hair",
    compatible_rigs: ["female_v1"],
    parts: [
      { asset_key: "female_hair_back_dev", z: 15 },
      { asset_key: "female_hair_front_dev", z: 95 },
    ],
  },
  { id: "f_top_dev_01", slot: "top", compatible_rigs: ["female_v1"], parts: [{ asset_key: "female_top_dev", z: 50 }] },
  { id: "f_bottom_dev_01", slot: "bottom", compatible_rigs: ["female_v1"], parts: [{ asset_key: "female_bottom_dev", z: 45 }] },
  { id: "f_shoes_dev_01", slot: "shoes", compatible_rigs: ["female_v1"], parts: [{ asset_key: "female_shoes_dev", z: 60 }] },
  {
    id: "m_hair_dev_01",
    slot: "hair",
    compatible_rigs: ["male_v1"],
    parts: [
      { asset_key: "male_hair_back_dev", z: 15 },
      { asset_key: "male_hair_front_dev", z: 95 },
    ],
  },
  { id: "m_top_dev_01", slot: "top", compatible_rigs: ["male_v1"], parts: [{ asset_key: "male_top_dev", z: 50 }] },
  { id: "m_bottom_dev_01", slot: "bottom", compatible_rigs: ["male_v1"], parts: [{ asset_key: "male_bottom_dev", z: 45 }] },
  { id: "m_shoes_dev_01", slot: "shoes", compatible_rigs: ["male_v1"], parts: [{ asset_key: "male_shoes_dev", z: 60 }] },
];

export const AVATAR_RIGS: Record<AvatarRigId, AvatarRigDefinition> = {
  female_v1: {
    id: "female_v1",
    logical_canvas: AVATAR_LOGICAL_CANVAS,
    base_parts: [{ asset_key: "female_body_dev", z: 20 }],
    default_skin_tone_id: "skin_03",
    default_equipped: {
      hair: "f_hair_dev_01",
      top: "f_top_dev_01",
      bottom: "f_bottom_dev_01",
      shoes: "f_shoes_dev_01",
    },
  },
  male_v1: {
    id: "male_v1",
    logical_canvas: AVATAR_LOGICAL_CANVAS,
    base_parts: [{ asset_key: "male_body_dev", z: 20 }],
    default_skin_tone_id: "skin_03",
    default_equipped: {
      hair: "m_hair_dev_01",
      top: "m_top_dev_01",
      bottom: "m_bottom_dev_01",
      shoes: "m_shoes_dev_01",
    },
  },
};

export const AVATAR_CATALOG_BY_ID = Object.fromEntries(
  AVATAR_CATALOG.map((item) => [item.id, item]),
) as Record<string, AvatarCatalogItem>;
