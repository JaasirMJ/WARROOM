import { describe, expect, it } from "vitest";
import { DEMO_STEPS, nextIndex } from "./demoScript";

describe("Judges' demo script", () => {
  it("covers all four judging criteria", () => {
    expect(new Set(DEMO_STEPS.map((s) => s.criterion))).toEqual(
      new Set([
        "Battle & Scouting Intelligence",
        "Agent Teamwork & Guardrails",
        "War Room Dashboard & Polish",
        "Upgrade & Economy Planning",
      ]),
    );
  });
  it("has twelve uniquely named stages in product order", () => {
    expect(DEMO_STEPS.length).toBe(12);
    expect(new Set(DEMO_STEPS.map((s) => s.id)).size).toBe(12);
    expect(DEMO_STEPS[0].id).toBe("signin");
    expect(DEMO_STEPS[DEMO_STEPS.length - 1].id).toBe("dashboard");
  });
  it("nextIndex stops after the last stage", () => {
    expect(nextIndex(0, 12)).toBe(1);
    expect(nextIndex(11, 12)).toBeNull();
  });
});
