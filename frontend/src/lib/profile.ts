/**
 * The signed-in player: what the Clash of Clans API returned at login (R14), kept in localStorage.
 * "Login" here only means "whose data to load": there is no password and nothing is sent anywhere else.
 */
import type { CocArmyFill, CocVillageFill, CocWindow } from "../types/api";

export interface Profile {
  guest: boolean;
  player: CocArmyFill | null;
  village: CocVillageFill | null;
  loadedAt: number;
  /** Shown when part of the login failed (e.g. the clan's war log is private). */
  warnings: string[];
}

export const PROFILE_KEY = "warroom.profile";
export const PLAYER_TAG_KEY = "warroom.playerTag";
export const CLAN_TAG_KEY = "warroom.clanTag";

export const GUEST: Profile = { guest: true, player: null, village: null, loadedAt: 0, warnings: [] };

/** Minutes elapsed since the profile was loaded, so "war starts in 300 min" stays true an hour later. */
export function minutesSince(loadedAt: number, now: number): number {
  return Math.max(0, Math.floor((now - loadedAt) / 60000));
}

function shift(w: CocWindow, by: number): CocWindow | null {
  if (w.end - by <= 0) return null;
  return { ...w, start: Math.max(0, w.start - by), end: w.end - by };
}

/** The API windows as they stand now: shifted by the time since login, ended windows dropped. */
export function windowsNow(v: CocVillageFill, loadedAt: number, now: number): CocVillageFill {
  const by = minutesSince(loadedAt, now);
  const war =
    v.war_start_in_minutes != null && v.war_end_in_minutes != null
      ? shift({ start: v.war_start_in_minutes, end: v.war_end_in_minutes, label: "war" }, by)
      : null;
  const keep = (ws: CocWindow[]) => ws.map((w) => shift(w, by)).filter((w): w is CocWindow => w !== null);
  return {
    ...v,
    war_state: war ? (war.start > 0 ? "preparation" : "battle") : "none",
    war_start_in_minutes: war ? war.start : null,
    war_end_in_minutes: war ? war.end : null,
    cwl_windows: keep(v.cwl_windows),
    raid_windows: keep(v.raid_windows),
    gold_pass_ends_in_minutes:
      v.gold_pass_ends_in_minutes == null ? null : Math.max(0, v.gold_pass_ends_in_minutes - by),
  };
}

const span = (m: number) =>
  m < 60 ? `${m} min` : m < 2880 ? `${Math.round(m / 6) / 10} h` : `${Math.round(m / 144) / 10} days`;

/** Plain-language schedule lines for the dashboard. */
export function scheduleLines(v: CocVillageFill): string[] {
  const out: string[] = [];
  if (v.war_start_in_minutes != null && v.war_end_in_minutes != null) {
    out.push(
      v.war_start_in_minutes > 0
        ? `War battle day starts in ${span(v.war_start_in_minutes)}`
        : `War battle day ends in ${span(v.war_end_in_minutes)}`,
    );
  } else {
    out.push("No war scheduled");
  }
  if (v.cwl_windows.length)
    out.push(`${v.cwl_windows.length} CWL battle day(s) ahead, next in ${span(v.cwl_windows[0].start)}`);
  if (v.raid_windows.length) out.push(`Raid Weekend ends in ${span(v.raid_windows[0].end)}`);
  if (v.gold_pass_ends_in_minutes != null) out.push(`Gold pass season ends in ${span(v.gold_pass_ends_in_minutes)}`);
  return out;
}

/** Upgrade advice that follows directly from the schedule (R9.5); the planner does the real scheduling. */
export function upgradeHints(v: CocVillageFill | null): string[] {
  if (!v) return [];
  const hints: string[] = [];
  const nextFight = Math.min(
    ...[v.war_start_in_minutes, ...v.cwl_windows.map((w) => w.start)].filter((m): m is number => m != null),
  );
  if (Number.isFinite(nextFight)) {
    hints.push(
      `Next battle day in ${span(nextFight)}: a hero upgrade still running then is held by the planner (R9.5-a/b).`,
    );
    hints.push("Defense and wall upgrades during war are fine: the war base is a copy (R9.5-c).");
  } else {
    hints.push("No war or CWL ahead: a good window for long hero upgrades.");
  }
  if (v.raid_windows.length) hints.push("Raid Weekend is on: spend Capital Gold before it ends (R9.5-d).");
  return hints;
}
