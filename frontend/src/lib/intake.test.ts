import { describe, expect, it } from "vitest";
import { intakeQuestions, Q_CAPACITY, Q_IMAGE, Q_TH, Q_TROOPS, Q_UPLOAD, recordToRows, rowsToRecord } from "./intake";
import type { ArmyInput, BaseMap } from "../types/api";

const army = (over: Partial<ArmyInput> = {}): ArmyInput => ({
  town_hall: 10,
  troops: { dragon: 8 },
  spells: {},
  heroes_available: [],
  army_capacity: 200,
  spell_capacity: 5,
  cc_troops: {},
  cc_spells: {},
  cc_troop_capacity: 0,
  cc_spell_capacity: 0,
  ...over,
});
const base = (over: Partial<BaseMap> = {}): BaseMap => ({
  image_ok: true,
  detections: [],
  missing_info: [],
  assumptions: [],
  ...over,
});

describe("intake (I-01..I-05, client copy)", () => {
  it("asks for each missing item in order", () => {
    expect(intakeQuestions(army({ town_hall: 0, troops: {}, army_capacity: 0 }), null)).toEqual([
      Q_TH,
      Q_TROOPS,
      Q_CAPACITY,
      Q_UPLOAD,
    ]);
  });
  it("asks for a clearer image only when nothing was detected", () => {
    expect(intakeQuestions(army(), base({ image_ok: false }))).toEqual([Q_IMAGE]);
    expect(intakeQuestions(army(), base())).toEqual([]);
  });
  it("converts form rows to counts and back, ignoring blanks and non-positive counts", () => {
    expect(
      rowsToRecord([
        { name: " dragon ", count: "3" },
        { name: "dragon", count: "2" },
        { name: "", count: "5" },
        { name: "x", count: "0" },
      ]),
    ).toEqual({ dragon: 5 });
    expect(recordToRows({})).toEqual([{ name: "", count: "" }]);
  });
});
