// The three leaf-feeding pests on the Approval Sheet; keys match the YOLO11n class names.
// These are the only classes the turret sprays. Order = model class id 0, 1, 2.
export const PEST_TYPES = ["looper", "armyworm_cutworm", "aphid_colony"] as const;
export type PestType = (typeof PEST_TYPES)[number];

// Model class 3: any other insect or bug (ladybug, bee, ant, fly, spider, ...). The model
// names it instead of forcing it into one of the three pests. It is logged, never sprayed.
export const NON_TARGET = "other_insect";
export type DetectedClass = PestType | typeof NON_TARGET;

export interface PestInfo {
  label: string;
  scientific: string;
  note: string;
  color: string;
}

export const PESTS: Record<DetectedClass, PestInfo> = {
  armyworm_cutworm: {
    label: "Armyworm / cutworm",
    scientific: "Spodoptera litura, Agrotis spp.",
    note: "Smooth caterpillar with dark side stripes. Feeds mostly at dusk and at night, chewing large holes and leaf edges.",
    color: "var(--pest-army)",
  },
  looper: {
    label: "Looper",
    scientific: "Trichoplusia ni",
    note: "Green caterpillar that arches its body as it moves. Chews ragged holes.",
    color: "var(--pest-looper)",
  },
  aphid_colony: {
    label: "Aphid colony",
    scientific: "Aphididae",
    note: "Colonies of tiny soft-bodied insects on the leaves and new growth.",
    color: "var(--pest-aphid)",
  },
  other_insect: {
    label: "Other insect",
    scientific: "Not a target pest",
    note: "An insect that is not one of the three pests, for example a ladybug, bee, ant or fly. It is logged but never sprayed.",
    color: "var(--pest-other)",
  },
};

/** Class names used before the approved pest list (kept so old logs still open). */
export const RENAMED_PESTS: Record<string, PestType> = { diamondback_larva: "armyworm_cutworm", aphid_cluster: "aphid_colony" };

/** True for the three target pests only (the ones that may be sprayed). */
export function isPestType(value: unknown): value is PestType {
  return typeof value === "string" && (PEST_TYPES as readonly string[]).includes(value);
}

/** True for anything the model can report: a target pest or another insect. */
export function isDetectedClass(value: unknown): value is DetectedClass {
  return value === NON_TARGET || isPestType(value);
}
