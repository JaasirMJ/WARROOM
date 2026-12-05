import { describe, expect, it } from "vitest";
import { MODES, modeOf } from "./modes";

describe("Modes (top bar)", () => {
  it("each page belongs to one mode; Rules stays in the mode you came from", () => {
    expect(modeOf("/battle", null)).toBe("battle");
    expect(modeOf("/war-room", "village")).toBe("battle");
    expect(modeOf("/village", "battle")).toBe("village");
    expect(modeOf("/rules", "village")).toBe("village");
    expect(modeOf("/rules", null)).toBe("battle");
    expect(modeOf("/", "battle")).toBeNull();
  });
  it("the two modes cover all four judging criteria between them", () => {
    const all = [...MODES.battle.covers, ...MODES.village.covers];
    expect(all).toEqual([
      "Battle & Scouting Intelligence",
      "Agent Teamwork & Guardrails",
      "War Room Dashboard & Polish",
      "Upgrade & Economy Planning",
    ]);
  });
});
