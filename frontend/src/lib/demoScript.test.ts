import { describe, expect, it } from "vitest";
import { DEMO_STEPS, nextIndex } from "./demoScript";

describe("Judges' demo script (autopilot)", () => {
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
  it("runs uniquely named stages in product order, from sign-in to the dashboard", () => {
    const ids = DEMO_STEPS.map((s) => s.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids[0]).toBe("signin");
    expect(ids[ids.length - 1]).toBe("dashboard");
    expect(ids.indexOf("scan") < ids.indexOf("plan") && ids.indexOf("plan") < ids.indexOf("override")).toBe(true);
    expect(DEMO_STEPS.every((s) => s.caption.length > 20 && typeof s.run === "function")).toBe(true);
  });
  it("nextIndex stops after the last stage", () => {
    expect(nextIndex(0, DEMO_STEPS.length)).toBe(1);
    expect(nextIndex(DEMO_STEPS.length - 1, DEMO_STEPS.length)).toBeNull();
  });
});
