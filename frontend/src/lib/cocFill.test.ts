import { describe, expect, it } from "vitest";
import { EMPTY_ARMY } from "../components/ArmyForm";
import { draftToArmy } from "../components/ArmyForm";
import { applyArmyFill, applyVillageFill, hours, rosterToAttackLines } from "./cocFill";
import { EMPTY } from "./villageDraft";
import type { CocArmyFill, CocRoster, CocVillageFill } from "../types/api";

const army: CocArmyFill = {
  source: "api",
  tag: "#2PP",
  name: "Jaasir",
  town_hall: 15,
  heroes_available: ["barbarian_king", "archer_queen"],
  hero_display_names: ["Barbarian King", "Archer Queen"],
  hero_loadout: [{ name: "barbarian_king", level: 85, equipment: ["rage_vial"], upgrading: false }],
  player_levels: { dragon: 9, barbarian_king: 85 },
  unlocked_equipment: { barbarian_king: ["rage_vial"] },
  notes: [],
};

const village: CocVillageFill = {
  source: "api",
  war_state: "battle",
  war_start_in_minutes: 0,
  war_end_in_minutes: 1080,
  cwl_windows: [{ start: 1920, end: 3360, label: "CWL battle day (api)" }],
  raid_windows: [{ start: 0, end: 4020, label: "Raid Weekend (api)" }],
  gold_pass_ends_in_minutes: 100,
  notes: [],
};

describe("R14 Clash of Clans auto-fill", () => {
  it("R14 army fill sets Town Hall, heroes and API levels but keeps the user's troop counts", () => {
    const start = { ...EMPTY_ARMY, troops: [{ name: "dragon", count: "10" }], army_capacity: "200" };
    const d = applyArmyFill(start, army);
    expect(d.town_hall).toBe("15");
    expect(d.heroes).toBe("barbarian_king, archer_queen");
    expect(d.troops).toEqual([{ name: "dragon", count: "10" }]);
    const a = draftToArmy(d);
    expect(a.player_levels?.dragon).toBe(9);
    expect(a.hero_loadout?.[0].equipment).toEqual(["rage_vial"]);
    expect(a.unlocked_equipment?.barbarian_king).toEqual(["rage_vial"]);
  });
  it("R14 village fill converts minutes to hours and keeps a hero's upgrading time", () => {
    const start = { ...EMPTY, heroes: [{ name: "barbarian king", available: false, hours: "20" }] };
    const d = applyVillageFill(start, village, army);
    expect(d.th).toBe("15");
    expect(d.heroes).toEqual([
      { name: "barbarian king", available: false, hours: "20" },
      { name: "Archer Queen", available: true, hours: "" },
    ]);
    expect([d.warStart, d.warEnd]).toEqual(["0", "18"]);
    expect(d.cwl).toEqual([{ start: "32", end: "56" }]);
    expect(d.raid).toEqual([{ start: "0", end: "67" }]);
  });
  it("R14 no war leaves the war fields empty instead of inventing times", () => {
    const none = { ...village, war_state: "none" as const, war_start_in_minutes: null, war_end_in_minutes: null };
    const d = applyVillageFill(EMPTY, none, null);
    expect([d.warStart, d.warEnd]).toEqual(["", ""]);
    expect(d.heroes).toEqual([]);
    expect(hours(90)).toBe("1.5");
  });
  it("R14 roster attacks become war-score lines", () => {
    const r = {
      source: "api",
      kind: "war",
      state: "inWar",
      notes: [],
      attacks: [
        { attacker: "Foe", side: "them", target_base: "1", stars: 2, destruction: 81 },
        { attacker: "Ally", side: "us", target_base: "2", stars: 3, destruction: 100 },
      ],
    } as CocRoster;
    expect(rosterToAttackLines(r)).toBe("them,1,2,81\nus,2,3,100");
  });
});
