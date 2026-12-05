import { describe, expect, it } from "vitest";
import { minutesSince, scheduleLines, upgradeHints, windowsNow } from "./profile";
import type { CocVillageFill } from "../types/api";

const v: CocVillageFill = {
  source: "api",
  war_state: "preparation",
  war_start_in_minutes: 120,
  war_end_in_minutes: 1560,
  cwl_windows: [{ start: 30, end: 90, label: "CWL battle day (api)" }],
  raid_windows: [{ start: 0, end: 4000, label: "Raid Weekend (api)" }],
  gold_pass_ends_in_minutes: 20000,
  notes: [],
};
const T0 = Date.UTC(2026, 11, 5, 12);

describe("Profile schedule (login data stays true over time)", () => {
  it("windowsNow shifts every window by the time since login and drops ended ones", () => {
    const later = windowsNow(v, T0, T0 + 100 * 60000);
    expect(minutesSince(T0, T0 + 100 * 60000)).toBe(100);
    expect([later.war_start_in_minutes, later.war_end_in_minutes, later.war_state]).toEqual([20, 1460, "preparation"]);
    expect(later.cwl_windows).toEqual([]); // ended 10 minutes ago
    expect(later.raid_windows[0]).toEqual({ start: 0, end: 3900, label: "Raid Weekend (api)" });
    const inWar = windowsNow(v, T0, T0 + 200 * 60000);
    expect([inWar.war_start_in_minutes, inWar.war_state]).toEqual([0, "battle"]);
  });
  it("scheduleLines reads as plain language", () => {
    expect(scheduleLines(v)).toEqual([
      "War battle day starts in 2 h",
      "1 CWL battle day(s) ahead, next in 30 min",
      "Raid Weekend ends in 2.8 days",
      "Gold pass season ends in 13.9 days",
    ]);
    const none = { ...v, war_start_in_minutes: null, war_end_in_minutes: null, cwl_windows: [], raid_windows: [] };
    expect(scheduleLines({ ...none, gold_pass_ends_in_minutes: null })).toEqual(["No war scheduled"]);
  });
  it("upgradeHints follow the war rules and never invent a schedule", () => {
    expect(upgradeHints(v).join(" ")).toContain("R9.5-a/b");
    expect(upgradeHints(v).join(" ")).toContain("R9.5-d");
    const calm = { ...v, war_start_in_minutes: null, war_end_in_minutes: null, cwl_windows: [], raid_windows: [] };
    expect(upgradeHints(calm)).toEqual(["No war or CWL ahead: a good window for long hero upgrades."]);
    expect(upgradeHints(null)).toEqual([]);
  });
});
