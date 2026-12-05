import { recordToRows, rowsToRecord } from "../lib/intake";
import type { ArmyInput } from "../types/api";

export interface Row {
  name: string;
  count: string;
}

export interface ArmyDraft {
  town_hall: string;
  army_capacity: string;
  spell_capacity: string;
  heroes: string;
  troops: Row[];
  spells: Row[];
  cc_troops: Row[];
  cc_spells: Row[];
  cc_troop_capacity: string;
  cc_spell_capacity: string;
  /** Filled from the Clash of Clans API (source "api"); not edited in the form. */
  player_levels?: Record<string, number>;
  hero_loadout?: ArmyInput["hero_loadout"];
  unlocked_equipment?: Record<string, string[]>;
}

export const EMPTY_ARMY: ArmyDraft = {
  town_hall: "",
  army_capacity: "",
  spell_capacity: "",
  heroes: "",
  troops: [{ name: "", count: "" }],
  spells: [{ name: "", count: "" }],
  cc_troops: [{ name: "", count: "" }],
  cc_spells: [{ name: "", count: "" }],
  cc_troop_capacity: "0",
  cc_spell_capacity: "0",
};

const int = (s: string) => {
  const n = Number.parseInt(s, 10);
  return Number.isFinite(n) && n > 0 ? n : 0;
};

export function draftToArmy(d: ArmyDraft): ArmyInput {
  return {
    town_hall: int(d.town_hall),
    army_capacity: int(d.army_capacity),
    spell_capacity: int(d.spell_capacity),
    troops: rowsToRecord(d.troops),
    spells: rowsToRecord(d.spells),
    heroes_available: Array.from(
      new Set(
        d.heroes
          .split(",")
          .map((h) => h.trim())
          .filter(Boolean),
      ),
    ),
    cc_troops: rowsToRecord(d.cc_troops),
    cc_spells: rowsToRecord(d.cc_spells),
    cc_troop_capacity: int(d.cc_troop_capacity),
    cc_spell_capacity: int(d.cc_spell_capacity),
    ...(d.player_levels ? { player_levels: d.player_levels } : {}),
    ...(d.hero_loadout ? { hero_loadout: d.hero_loadout } : {}),
    ...(d.unlocked_equipment ? { unlocked_equipment: d.unlocked_equipment } : {}),
  };
}

export function armyToDraft(a: ArmyInput): ArmyDraft {
  return {
    town_hall: String(a.town_hall),
    army_capacity: String(a.army_capacity),
    spell_capacity: String(a.spell_capacity),
    heroes: a.heroes_available.join(", "),
    troops: recordToRows(a.troops),
    spells: recordToRows(a.spells),
    cc_troops: recordToRows(a.cc_troops),
    cc_spells: recordToRows(a.cc_spells),
    cc_troop_capacity: String(a.cc_troop_capacity),
    cc_spell_capacity: String(a.cc_spell_capacity),
    player_levels: a.player_levels,
    hero_loadout: a.hero_loadout,
    unlocked_equipment: a.unlocked_equipment,
  };
}

function Rows({
  label,
  rows,
  onChange,
  hint,
}: {
  label: string;
  rows: Row[];
  onChange: (r: Row[]) => void;
  hint: string;
}) {
  const set = (i: number, patch: Partial<Row>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <fieldset className="fieldset">
      <legend>{label}</legend>
      {rows.map((r, i) => (
        <div className="row-inputs" key={i}>
          <input
            className="input"
            placeholder={hint}
            value={r.name}
            aria-label={`${label} name ${i + 1}`}
            onChange={(e) => set(i, { name: e.target.value })}
          />
          <input
            className="input input-num"
            type="number"
            min={0}
            placeholder="count"
            value={r.count}
            aria-label={`${label} count ${i + 1}`}
            onChange={(e) => set(i, { count: e.target.value })}
          />
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            aria-label={`Remove ${label} row ${i + 1}`}
            onClick={() => onChange(rows.length > 1 ? rows.filter((_, j) => j !== i) : [{ name: "", count: "" }])}
          >
            ✕
          </button>
        </div>
      ))}
      <button
        type="button"
        className="btn btn-secondary btn-sm"
        onClick={() => onChange([...rows, { name: "", count: "" }])}
      >
        + Add row
      </button>
    </fieldset>
  );
}

export function ArmyForm({ value, onChange }: { value: ArmyDraft; onChange: (d: ArmyDraft) => void }) {
  const set = (patch: Partial<ArmyDraft>) => onChange({ ...value, ...patch });
  const num = (key: keyof ArmyDraft, label: string) => (
    <label className="field">
      <span>{label}</span>
      <input
        className="input input-num"
        type="number"
        min={0}
        value={value[key] as string}
        onChange={(e) => set({ [key]: e.target.value } as Partial<ArmyDraft>)}
      />
    </label>
  );
  return (
    <div className="army-form">
      <div className="grid-3">
        {num("town_hall", "Town Hall")}
        {num("army_capacity", "Army capacity")}
        {num("spell_capacity", "Spell capacity")}
      </div>
      <div className="grid-2">
        <Rows label="Troops" rows={value.troops} hint="e.g. dragon" onChange={(troops) => set({ troops })} />
        <Rows label="Spells" rows={value.spells} hint="e.g. rage" onChange={(spells) => set({ spells })} />
      </div>
      <label className="field">
        <span>Heroes available (comma separated)</span>
        <input
          className="input"
          value={value.heroes}
          placeholder="e.g. barbarian_king, archer_queen"
          onChange={(e) => set({ heroes: e.target.value })}
        />
      </label>
      <details className="cc-details">
        <summary>Clan Castle (enter capacities from the game)</summary>
        <div className="grid-2">
          {num("cc_troop_capacity", "CC troop capacity")}
          {num("cc_spell_capacity", "CC spell capacity")}
        </div>
        <div className="grid-2">
          <Rows
            label="CC troops"
            rows={value.cc_troops}
            hint="donated troop"
            onChange={(cc_troops) => set({ cc_troops })}
          />
          <Rows
            label="CC spells"
            rows={value.cc_spells}
            hint="donated spell"
            onChange={(cc_spells) => set({ cc_spells })}
          />
        </div>
      </details>
      <p className="muted small">
        Names must match the game-data file (lowercase, underscores). Troop levels are not checked.
      </p>
    </div>
  );
}
