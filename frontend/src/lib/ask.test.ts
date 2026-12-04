import { describe, expect, it } from "vitest";
import { answerQuestion, matchType } from "./ask";
import { calloutSteps, canSpeak, clampIndex } from "./callout";
import type { AttackPlan, Detection } from "../types/api";

const det = (id: string, type: string, status: Detection["status"] = "estimated"): Detection =>
  ({ id, type, x: 0.5, y: 0.5, confidence: 0.8, status, source: "screenshot" }) as Detection;

const dets = [det("ad1", "air_defense"), det("ad2", "air_defense", "confirmed"), det("it1", "inferno_tower")];

const plan = {
  summary: "s",
  entry: { point: { x: 0.5, y: 0.9 }, label: "South" },
  funnel: "clear both sides",
  funnel_points: [],
  priority_targets: [],
  threat_responses: [{ detection_id: "it1", response: "freeze it", deployment_orders: [2], explanation: "" }],
  deployment: [
    { order: 2, action: "send healers", target_id: "it1" },
    { order: 1, action: "funnel with wizards", target_id: null },
  ],
  phases: [
    {
      name: "open",
      start: "0:00",
      end: "0:30",
      drops: [{ unit: "wizard", kind: "troop", count: 4, action: "tap", at: { x: 0, y: 0 } }],
      spells: [{ spell: "freeze", at: { x: 0, y: 0 }, trigger: "when inferno locks" }],
      abilities: [],
    },
  ],
} as unknown as AttackPlan;

describe("F-17 Ask box (UC-B8)", () => {
  it("F-17 matches plural and spaced type names", () => {
    expect(matchType("where are the air defenses?", ["air_defense", "air_sweeper"])).toBe("air_defense");
    expect(matchType("Where is the Inferno Tower", ["inferno_tower"])).toBe("inferno_tower");
  });
  it("UC-B8 where-question highlights every match and flags estimates", () => {
    const a = answerQuestion("Where is the air defense?", dets, null);
    expect(a.intent).toBe("where");
    expect(a.highlightType).toBe("air_defense");
    expect(a.matches).toEqual(["ad1", "ad2"]);
    expect(a.text).toContain("1 of them are model estimates");
  });
  it("UC-B8 says none were found instead of guessing", () => {
    const a = answerQuestion("where is the eagle artillery", dets, null);
    expect(a.matches).toEqual([]);
    expect(a.highlightType).toBeNull();
    expect(a.text).toContain("No eagle artillery found");
  });
  it("F-17 counts, first step and threats come from the plan", () => {
    expect(answerQuestion("how many inferno towers", dets, plan).text).toContain("1 inferno tower(s) detected.");
    expect(answerQuestion("What is the first step?", dets, plan).text).toBe("Step 1: funnel with wizards");
    expect(answerQuestion("which threats are answered", dets, plan).text).toBe("it1: freeze it");
    expect(answerQuestion("what is the first step", dets, null).text).toContain("no plan yet");
  });
  it("F-17 unknown question gets the 'I can answer these' help", () => {
    const a = answerQuestion("will I win?", dets, plan);
    expect(a.intent).toBe("help");
    expect(a.text).toContain("I can answer these");
  });
});

describe("F-16 Callout view (UC-B18)", () => {
  it("F-16 steps are entry, ordered deployment, then timed phases", () => {
    const s = calloutSteps(plan);
    expect(s.map((x) => x.title)).toEqual(["Entry", "Step 1", "Step 2", "open (0:00-0:30)"]);
    expect(s[0].text).toBe("Attack from South. Funnel: clear both sides");
    expect(s[3].text).toBe("drop 4 wizard (tap); cast freeze (when inferno locks)");
    expect(calloutSteps(null)).toEqual([]);
  });
  it("F-16 Next/Previous stay in range and read-aloud is hidden when unsupported", () => {
    expect(clampIndex(5, 4)).toBe(3);
    expect(clampIndex(-1, 4)).toBe(0);
    expect(clampIndex(2, 0)).toBe(0);
    expect(canSpeak({})).toBe(false);
    expect(canSpeak({ speechSynthesis: {} })).toBe(true);
  });
});
