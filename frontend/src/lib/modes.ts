// Battle Mode and Village Mode: which pages belong to each and which judging criteria each covers.

export type Mode = "battle" | "village";

/** Each mode lists its pages and the judging criteria it covers (shown in the mode bar). */
export const MODES: Record<
  Mode,
  {
    label: string;
    icon: string;
    home: string;
    pages: { path: string; label: string; icon: string }[];
    covers: string[];
  }
> = {
  battle: {
    label: "Battle Mode",
    icon: "⚔",
    home: "/battle",
    pages: [
      { path: "/battle", label: "Scout & Plan", icon: "⚔" },
      { path: "/war-room", label: "War Room", icon: "◈" },
      { path: "/intel", label: "Intel", icon: "◎" },
      { path: "/history", label: "History", icon: "⌛" },
      { path: "/rules", label: "Rules", icon: "§" },
    ],
    covers: ["Battle & Scouting Intelligence", "Agent Teamwork & Guardrails", "War Room Dashboard & Polish"],
  },
  village: {
    label: "Village Mode",
    icon: "⚒",
    home: "/village",
    pages: [
      { path: "/village", label: "Upgrade Planner", icon: "⚒" },
      { path: "/rules", label: "Rules", icon: "§" },
    ],
    covers: ["Upgrade & Economy Planning"],
  },
};

/** Which mode a page belongs to. Rules serve both modes and stay in the mode you came from. */
export function modeOf(path: string, previous: Mode | null): Mode | null {
  if (path === "/village") return "village";
  if (path === "/rules") return previous ?? "battle";
  if (["/battle", "/war-room", "/intel", "/history"].includes(path)) return "battle";
  return null;
}
