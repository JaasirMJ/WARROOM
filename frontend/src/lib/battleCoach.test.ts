import { describe, expect, it } from "vitest";
import { announcements, buildCommands, buildingName, elapsedSeconds, gameClock, placeName } from "./battleCoach";
import type { AttackPlan, Detection } from "../types/api";

const det = (id: string, type: string, x: number, y: number) =>
  ({ id, type, x, y, confidence: 0.8, status: "estimated" }) as Detection;
const dets = [det("inferno_tower_1", "inferno_tower", 0.4, 0.5), det("town_hall_1", "town_hall", 0.5, 0.45)];

const plan = {
  phases: [
    {
      name: "funnel",
      start: "0:00",
      end: "0:20",
      drops: [
        { unit: "dragon", kind: "troop", count: 3, action: "drag", at: { x: 0.8, y: 0.8 }, at_time: "0:02" },
        { unit: "balloon", kind: "troop", count: 4, action: "tap", at: { x: 0.2, y: 0.8 } },
      ],
      spells: [],
      abilities: [],
    },
    {
      name: "main",
      start: "0:20",
      end: "1:30",
      drops: [],
      spells: [{ spell: "rage", at: { x: 0.41, y: 0.5 }, trigger: "", at_time: "0:20" }],
      abilities: [{ hero: "archer_queen", trigger: "when HP drops below half", at_time: "0:21" }],
    },
  ],
} as unknown as AttackPlan;

describe("D-45 voice battle coach", () => {
  it("uses the game's countdown clock", () => {
    expect(elapsedSeconds("2:05")).toBe(125);
    expect(gameClock(0)).toBe("3:00");
    expect(gameClock(20)).toBe("2:40");
    expect(gameClock(200)).toBe("0:00");
  });
  it("names places the player can act on", () => {
    expect(buildingName(dets[0])).toBe("Inferno Tower 1");
    expect(placeName({ x: 0.41, y: 0.5 }, dets)).toBe("near Inferno Tower 1");
    expect(placeName({ x: 0.8, y: 0.8 }, dets)).toBe("on the south-east edge");
    expect(placeName({ x: 0.5, y: 0.1 }, [])).toBe("on the north edge");
  });
  it("orders commands by time, exact where the plan gives at_time, estimated otherwise", () => {
    const c = buildCommands(plan, dets);
    expect(c.map((x) => [x.clock, x.timing])).toEqual([
      ["2:58", "exact"],
      ["2:50", "estimated"],
      ["2:40", "exact"],
      ["2:39", "exact"],
    ]);
    expect(c[0].say).toBe("Drag 3 dragon in a line on the south-east edge");
    expect(c[2].say).toBe("Drop rage spell near Inferno Tower 1");
    expect(c[3].say).toBe("Activate the archer queen ability, when HP drops below half");
  });
  it("announces each command `lead` seconds early and merges commands due together", () => {
    const a = announcements(buildCommands(plan, dets), 3);
    expect(a.map((x) => [x.speakAt, x.due])).toEqual([
      [0, 2],
      [7, 10],
      [17, 20],
    ]);
    expect(a[2].text).toBe(
      "At 2:40: Drop rage spell near Inferno Tower 1, and Activate the archer queen ability, when HP drops below half.",
    );
  });
});
