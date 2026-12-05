/**
 * Voice battle coach (D-45): turns the verified plan into timed commands for the real 3:00 battle and says
 * each one a few seconds before it is due, on the game's own countdown clock ("At 2:40, drop Rage near
 * Inferno Tower 1"). Exact times come from the plan's at_time (checked by the Verifier, R4.1); actions
 * without one are spread evenly through their phase and marked "estimated". Advice only: the player acts.
 */
import type { AttackPlan, Detection, Point } from "../types/api";

export const BATTLE_SECONDS = 180;

export interface CoachCommand {
  /** elapsed seconds since the battle clock started */
  t: number;
  /** the in-game countdown at that moment, e.g. "2:40" */
  clock: string;
  kind: "troop" | "hero" | "cc" | "siege" | "spell" | "ability";
  /** what the coach says */
  say: string;
  phase: string;
  timing: "exact" | "estimated";
}

/** A group of commands due at the same second, spoken as one announcement. */
export interface Announcement {
  /** when to start speaking (elapsed seconds) = due time minus the lead */
  speakAt: number;
  due: number;
  clock: string;
  text: string;
  commands: CoachCommand[];
}

export function elapsedSeconds(mss: string): number {
  const [m, s] = mss.split(":").map(Number);
  return m * 60 + s;
}

/** In-game countdown for an elapsed time: 0 s -> "3:00", 20 s -> "2:40". */
export function gameClock(elapsed: number, total = BATTLE_SECONDS): string {
  const left = Math.max(0, Math.round(total - elapsed));
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
}

const pretty = (s: string) => s.replace(/_/g, " ");

/** "inferno_tower_1" -> "Inferno Tower 1" */
export function buildingName(d: Detection): string {
  const n = d.id.match(/_(\d+)$/)?.[1];
  const words = pretty(d.type).replace(/\b\w/g, (c) => c.toUpperCase());
  return n ? `${words} ${n}` : words;
}

/** Where a point is, in words a player can act on: the nearest building, or the edge of the base. */
export function placeName(p: Point, detections: Detection[]): string {
  let best: Detection | null = null;
  let bestD = Infinity;
  for (const d of detections) {
    const dist = Math.hypot(d.x - p.x, d.y - p.y);
    if (dist < bestD) {
      bestD = dist;
      best = d;
    }
  }
  if (best && bestD <= 0.08) return `near ${buildingName(best)}`;
  const dx = p.x - 0.5;
  const dy = p.y - 0.5;
  const ns = dy > 0.12 ? "south" : dy < -0.12 ? "north" : "";
  const ew = dx > 0.12 ? "east" : dx < -0.12 ? "west" : "";
  const side = ns && ew ? `${ns}-${ew}` : ns || ew || "centre";
  return side === "centre" ? "in the centre" : `on the ${side} edge`;
}

function dropText(unit: string, count: number, action: string, where: string): string {
  const u = pretty(unit);
  switch (action) {
    case "drag":
      return `Drag ${count} ${u} in a line ${where}`;
    case "hold":
      return `Hold to deploy ${count} ${u} ${where}`;
    case "cc_icon":
      return `Drop the Clan Castle troops ${where}`;
    case "siege_icon":
      return `Drop the ${u} siege machine ${where}`;
    case "hero_icon":
      return `Drop the ${u} ${where}`;
    default:
      return `Deploy ${count} ${u} ${where}`;
  }
}

/** Every drop, spell and ability as a timed command, in the order the player should act. */
export function buildCommands(plan: AttackPlan, detections: Detection[], total = BATTLE_SECONDS): CoachCommand[] {
  const out: CoachCommand[] = [];
  for (const ph of plan.phases ?? []) {
    const a = elapsedSeconds(ph.start);
    const b = elapsedSeconds(ph.end);
    const items: { at_time?: string | null; make: () => Omit<CoachCommand, "t" | "clock" | "phase" | "timing"> }[] = [
      ...ph.drops.map((d) => ({
        at_time: d.at_time,
        make: () => ({ kind: d.kind, say: dropText(d.unit, d.count, d.action, placeName(d.at, detections)) }),
      })),
      ...ph.spells.map((c) => ({
        at_time: c.at_time,
        make: () => ({ kind: "spell" as const, say: `Drop ${pretty(c.spell)} spell ${placeName(c.at, detections)}` }),
      })),
      ...ph.abilities.map((x) => ({
        at_time: x.at_time,
        make: () => ({
          kind: "ability" as const,
          say: `Activate the ${pretty(x.hero)} ability${x.trigger ? `, ${x.trigger}` : ""}`,
        }),
      })),
    ];
    const step = items.length ? (b - a) / items.length : 0;
    items.forEach((it, k) => {
      const exact = it.at_time ? elapsedSeconds(it.at_time) : null;
      const t = Math.min(total, exact ?? Math.round(a + k * step));
      out.push({
        ...it.make(),
        t,
        clock: gameClock(t, total),
        phase: ph.name,
        timing: exact == null ? "estimated" : "exact",
      });
    });
  }
  return out.sort((x, y) => x.t - y.t);
}

/**
 * Group commands due within `mergeWithin` seconds into one announcement, spoken `lead` seconds early.
 * The first announcement can never start before the clock does.
 */
export function announcements(cmds: CoachCommand[], lead = 3, mergeWithin = 1): Announcement[] {
  const groups: CoachCommand[][] = [];
  for (const c of cmds) {
    const g = groups[groups.length - 1];
    if (g && c.t - g[0].t <= mergeWithin) g.push(c);
    else groups.push([c]);
  }
  return groups.map((g) => ({
    speakAt: Math.max(0, g[0].t - lead),
    due: g[0].t,
    clock: g[0].clock,
    text: `At ${g[0].clock}: ${g.map((c) => c.say).join(", and ")}.`,
    commands: g,
  }));
}
