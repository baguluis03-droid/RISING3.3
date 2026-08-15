import { AVATAR_ASSETS, AVATAR_CATALOG_BY_ID, AVATAR_RIGS } from "./catalog";
import type { Avatar2DState, AvatarAssetFrame, AvatarEquippedMap, AvatarRigId, AvatarSlot, ResolvedAvatarLayer } from "./types";

export function createDefaultAvatarState(rigId: AvatarRigId): Avatar2DState {
  const rig = AVATAR_RIGS[rigId];
  return {
    schema_version: 1,
    setup_complete: false,
    base_rig_id: rig.id,
    skin_tone_id: rig.default_skin_tone_id,
    equipped: { ...rig.default_equipped },
    home_pose_id: "neutral_v1",
    revision: 0,
    updated_at: null,
  };
}

export function coerceAvatarRig(value: unknown, fallback: AvatarRigId = "female_v1"): AvatarRigId {
  return value === "male_v1" || value === "female_v1" ? value : fallback;
}

function hiddenSlotsFor(equipped: AvatarEquippedMap, rigId: AvatarRigId): Set<AvatarSlot> {
  const hidden = new Set<AvatarSlot>();
  for (const itemId of Object.values(equipped)) {
    if (!itemId) continue;
    const item = AVATAR_CATALOG_BY_ID[itemId];
    if (!item || !item.compatible_rigs.includes(rigId)) continue;
    for (const slot of item.hides_slots || []) hidden.add(slot);
    for (const slot of item.conflicts_slots || []) hidden.add(slot);
  }
  return hidden;
}

export function resolveAvatarLayers(input?: Partial<Avatar2DState> | null): ResolvedAvatarLayer[] {
  const rigId = coerceAvatarRig(input?.base_rig_id);
  const rig = AVATAR_RIGS[rigId];
  const equipped: AvatarEquippedMap = { ...rig.default_equipped, ...(input?.equipped || {}) };
  const hidden = hiddenSlotsFor(equipped, rigId);
  const layers: ResolvedAvatarLayer[] = [];

  rig.base_parts.forEach((part, index) => {
    const source = AVATAR_ASSETS[part.asset_key as keyof typeof AVATAR_ASSETS];
    if (!source) return;
    layers.push({ key: `body:${index}:${part.asset_key}`, source, z: part.z, frame: part.frame, slot: "body", item_id: rig.id });
  });

  for (const [slotKey, itemId] of Object.entries(equipped)) {
    const slot = slotKey as AvatarSlot;
    if (!itemId || hidden.has(slot)) continue;
    const item = AVATAR_CATALOG_BY_ID[itemId];
    if (!item || item.slot !== slot || !item.compatible_rigs.includes(rigId)) continue;
    item.parts.forEach((part, index) => {
      const source = AVATAR_ASSETS[part.asset_key as keyof typeof AVATAR_ASSETS];
      if (!source) return;
      layers.push({
        key: `${item.id}:${index}:${part.asset_key}`,
        source,
        z: part.z,
        frame: part.frame,
        slot,
        item_id: item.id,
      });
    });
  }

  return layers.sort((a, b) => a.z - b.z || a.key.localeCompare(b.key));
}

export function frameToPercentStyle(frame?: AvatarAssetFrame) {
  if (!frame) return { left: "0%", top: "0%", width: "100%", height: "100%" } as const;
  return {
    left: `${(frame.x / 1024) * 100}%`,
    top: `${(frame.y / 1536) * 100}%`,
    width: `${(frame.width / 1024) * 100}%`,
    height: `${(frame.height / 1536) * 100}%`,
  } as const;
}
