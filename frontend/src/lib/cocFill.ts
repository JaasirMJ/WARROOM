/**
 * Merge Clash of Clans API data (R14) into the Battle army draft, the Village draft and the war-score box.
 * Only fields the API really returns are touched; everything else the user typed is kept.
 */
import type { ArmyDraft } from "../components/ArmyForm";
import type { CocArmyFill, CocRoster, CocVillageFill, CocWindow } from "../types/api";
import type { VillageDraft, WinRow } from "./villageDraft";

/** Minutes from now -> the hours string the Village form uses ("1.5"). */
export const hours = (minutes: number | null | undefined): string =>
  minutes == null ? "" : String(Math.round((minutes / 60) * 100) / 100);

const rows = (ws: CocWindow[]): WinRow[] => ws.map((w) => ({ start: hours(w.start), end: hours(w.end) }));

export function applyArmyFill(d: ArmyDraft, f: CocArmyFill): ArmyDraft {
  return {
    ...d,
    town_hall: String(f.town_hall),
    heroes: f.heroes_available.join(", "),
    player_levels: f.player_levels,
    hero_loadout: f.hero_loadout,
    unlocked_equipment: f.unlocked_equipment,
  };
}

/**
 * Village: Town Hall and heroes from the player (optional), war/CWL/raid windows from the clan.
 * Hero rows keep the user's "upgrading" hours when the name matches; new heroes start as available.
 */
export function applyVillageFill(d: VillageDraft, v: CocVillageFill | null, a: CocArmyFill | null): VillageDraft {
  const out: VillageDraft = { ...d };
  if (a) {
    out.th = String(a.town_hall);
    out.heroes = a.hero_display_names.map(
      (name) =>
        d.heroes.find((h) => h.name.toLowerCase() === name.toLowerCase()) ?? { name, available: true, hours: "" },
    );
  }
  if (v) {
    out.warStart = hours(v.war_start_in_minutes);
    out.warEnd = hours(v.war_end_in_minutes);
    out.cwl = rows(v.cwl_windows);
    out.raid = rows(v.raid_windows);
  }
  return out;
}

/** Roster attacks -> the war-score box format: "side,base,stars,destruction" per line. */
export function rosterToAttackLines(r: CocRoster): string {
  return (r.attacks ?? []).map((a) => `${a.side},${a.target_base},${a.stars},${a.destruction}`).join("\n");
}
