import { describe, expect, it } from "vitest";
import { draftToInput, EMPTY, norm, SAMPLE } from "./villageDraft";

describe("village form conversion (hours -> minutes)", () => {
  it("converts the sample to the API shape", () => {
    const v = draftToInput(norm(SAMPLE));
    expect(v.war_start_in_minutes).toBe(24 * 60);
    expect(v.cwl_windows?.[0]).toEqual({ start: 120 * 60, end: 144 * 60, label: "CWL" });
    expect(v.pet_house).toEqual({ minutes_remaining: null, source: "manual" });
    expect(v.storage_caps).toEqual({ gold: 1500 });
    expect(v.income_per_hour).toEqual({ gold: 50, shiny_ore: 20 });
    expect(v.magic_items).toEqual({ book_of_building: 1 });
    expect(v.candidates.find((c) => c.name === "Cannon")?.use_book).toBe(true);
    expect(v.rules[0].kind).toBe("hold_hero_for_war");
  });
  it("leaves stations out when the player does not have them and fills old saved drafts", () => {
    const v = draftToInput(norm({ ...EMPTY, petHouse: undefined }));
    expect(v.pet_house).toBeNull();
    expect(v.blacksmith).toBeNull();
    expect(v.horizon_minutes).toBe(168 * 60);
  });
});
