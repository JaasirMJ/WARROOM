import type { CandidateCategory, VillageInput } from "../types/api";

// All times in the form are HOURS; they are converted to minutes for the API.
export interface BuilderRow {
  name: string;
  hours: string;
  locked: boolean;
}
export interface HeroRow {
  name: string;
  available: boolean;
  hours: string;
}
export interface CandRow {
  name: string;
  category: CandidateCategory;
  hero: string;
  uses: "" | "builder" | "lab" | "pet_house" | "blacksmith" | "none";
  hours: string;
  cost: string;
  resource: string;
  priority: string;
  targetLevel?: string;
  useBook?: boolean;
}
export interface ResRow {
  name: string;
  amount: string;
  cap?: string;
  income?: string;
}
export type RuleKind = "hold_hero_for_war" | "no_hero_upgrade_during_cwl" | "max_builders_on_category";
export interface RuleRow {
  hero: string;
  buffer: string;
  enabled: boolean;
  kind?: RuleKind;
  category?: string;
}
export interface WinRow {
  start: string;
  end: string;
}
export interface Station {
  has: boolean;
  hours: string;
}
export interface VillageDraft {
  builders: BuilderRow[];
  labHours: string;
  heroes: HeroRow[];
  warStart: string;
  warEnd: string;
  candidates: CandRow[];
  resources: ResRow[];
  horizonHours: string;
  rules: RuleRow[];
  th?: string;
  petHouse?: Station;
  blacksmith?: Station;
  cwl?: WinRow[];
  raid?: WinRow[];
  allowHeroWar?: boolean;
  items?: { name: string; count: string }[];
}

export const EMPTY: VillageDraft = {
  builders: [{ name: "B1", hours: "", locked: false }],
  labHours: "",
  heroes: [],
  warStart: "",
  warEnd: "",
  candidates: [],
  resources: [{ name: "gold", amount: "" }],
  horizonHours: "168",
  rules: [],
  th: "",
  petHouse: { has: false, hours: "" },
  blacksmith: { has: false, hours: "" },
  cwl: [],
  raid: [],
  allowHeroWar: false,
  items: [],
};

export const SAMPLE: VillageDraft = {
  builders: [
    { name: "B1", hours: "3", locked: false },
    { name: "B2", hours: "3", locked: false },
  ],
  labHours: "",
  heroes: [{ name: "King", available: true, hours: "" }],
  warStart: "24",
  warEnd: "48",
  candidates: [
    {
      name: "King upgrade",
      category: "hero",
      hero: "King",
      uses: "",
      hours: "72",
      cost: "100",
      resource: "dark",
      priority: "",
    },
    {
      name: "Cannon",
      category: "defense",
      hero: "",
      uses: "",
      hours: "10",
      cost: "50",
      resource: "gold",
      priority: "",
      useBook: true,
    },
    {
      name: "Gold mine",
      category: "economy",
      hero: "",
      uses: "",
      hours: "5",
      cost: "50",
      resource: "elixir",
      priority: "",
    },
    {
      name: "Research",
      category: "lab",
      hero: "",
      uses: "",
      hours: "15",
      cost: "50",
      resource: "elixir",
      priority: "",
    },
  ],
  resources: [
    { name: "gold", amount: "100000" },
    { name: "elixir", amount: "100000" },
    { name: "dark", amount: "100000" },
  ],
  horizonHours: "168",
  rules: [{ hero: "King", buffer: "0", enabled: true, kind: "hold_hero_for_war" }],
  th: "12",
  petHouse: { has: true, hours: "" },
  blacksmith: { has: true, hours: "2" },
  cwl: [{ start: "120", end: "144" }],
  raid: [],
  allowHeroWar: false,
  items: [{ name: "book_of_building", count: "1" }],
};
SAMPLE.candidates.push(
  { name: "Pet upgrade", category: "pet", hero: "", uses: "", hours: "48", cost: "40", resource: "dark", priority: "" },
  {
    name: "Rage Vial",
    category: "equipment",
    hero: "",
    uses: "",
    hours: "1",
    cost: "500",
    resource: "shiny_ore",
    priority: "",
  },
  {
    name: "Wall segment",
    category: "wall",
    hero: "",
    uses: "",
    hours: "8",
    cost: "600",
    resource: "gold",
    priority: "",
  },
);
SAMPLE.resources = [
  { name: "gold", amount: "1000", cap: "1500", income: "50" },
  { name: "elixir", amount: "100000", cap: "", income: "" },
  { name: "dark", amount: "100000", cap: "", income: "" },
  { name: "shiny_ore", amount: "200", cap: "", income: "20" },
];

export const norm = (d: Partial<VillageDraft>): VillageDraft => ({ ...EMPTY, ...d });

export const toMin = (h: string): number | null => (h.trim() === "" ? null : Math.max(0, Math.round(Number(h) * 60)));
const nonNeg = (s: string) => Math.max(0, Math.round(Number(s) || 0));

const win = (rows: WinRow[] | undefined, label: string) =>
  (rows ?? [])
    .filter((w) => w.start !== "" && w.end !== "")
    .map((w) => ({ start: toMin(w.start) ?? 0, end: toMin(w.end) ?? 0, label }));
const numMap = (rows: ResRow[], k: "cap" | "income") =>
  Object.fromEntries(
    rows.filter((r) => r.name.trim() && (r[k] ?? "").trim() !== "").map((r) => [r.name.trim(), nonNeg(r[k] as string)]),
  );

export function draftToInput(d: VillageDraft): VillageInput {
  return {
    town_hall: d.th ? nonNeg(d.th) || null : null,
    pet_house: d.petHouse?.has ? { minutes_remaining: toMin(d.petHouse.hours), source: "manual" } : null,
    blacksmith: d.blacksmith?.has ? { minutes_remaining: toMin(d.blacksmith.hours), source: "manual" } : null,
    cwl_windows: win(d.cwl, "CWL"),
    raid_windows: win(d.raid, "Raid Weekend"),
    allow_hero_upgrade_during_war: !!d.allowHeroWar,
    storage_caps: numMap(d.resources, "cap"),
    income_per_hour: numMap(d.resources, "income"),
    magic_items: Object.fromEntries(
      (d.items ?? []).filter((i) => i.name.trim()).map((i) => [i.name.trim(), nonNeg(i.count)]),
    ),
    builders: d.builders.map((b) => ({
      name: b.name.trim(),
      minutes_remaining: toMin(b.hours),
      locked: b.locked,
      source: "manual",
    })),
    lab: { minutes_remaining: toMin(d.labHours), source: "manual" },
    heroes: d.heroes.map((h) => ({
      name: h.name.trim(),
      available: h.available,
      upgrading_minutes_remaining: toMin(h.hours),
      source: "manual",
    })),
    war_start_in_minutes: toMin(d.warStart),
    war_end_in_minutes: toMin(d.warEnd),
    war_source: "manual",
    candidates: d.candidates.map((c, i) => ({
      id: `c${i + 1}`,
      name: c.name.trim() || `Upgrade ${i + 1}`,
      category: c.category,
      hero: c.category === "hero" ? c.hero.trim() || null : null,
      uses: c.uses || null,
      duration_minutes: Math.max(1, toMin(c.hours) ?? 1),
      cost: nonNeg(c.cost),
      resource: c.resource.trim() || "gold",
      priority: c.priority.trim() === "" ? null : nonNeg(c.priority),
      source: "manual",
      target_level: c.targetLevel ? nonNeg(c.targetLevel) || null : null,
      use_book: !!c.useBook,
    })),
    resources: Object.fromEntries(
      d.resources.filter((r) => r.name.trim()).map((r) => [r.name.trim(), nonNeg(r.amount)]),
    ),
    resources_source: "manual",
    horizon_minutes: Math.max(1, toMin(d.horizonHours) ?? 10080),
    rules: d.rules.map((r, i) => {
      const kind = r.kind ?? "hold_hero_for_war";
      return {
        id: `${kind}_${r.hero.trim() || r.category || "all"}_${i + 1}`,
        kind,
        hero: r.hero.trim() || null,
        value: nonNeg(r.buffer),
        enabled: r.enabled,
        category: r.category || null,
      };
    }),
  };
}
