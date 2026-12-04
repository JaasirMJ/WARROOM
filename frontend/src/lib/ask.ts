/**
 * "Ask" box (spec UC-B8 / F-17): answers a few fixed question shapes from the scanned base and the plan.
 * Pure string matching on data already on screen: no LLM call, no invented answers.
 */
import { DETECTION_TYPES, type AttackPlan, type Detection } from "../types/api";

export interface AskAnswer {
  intent: "where" | "count" | "first_step" | "threats" | "help";
  text: string;
  /** Detection type to highlight on the map, if any. */
  highlightType: string | null;
  matches: string[];
}

export const ASK_EXAMPLES = [
  "Where is the air defense?",
  "How many inferno towers?",
  "What is the first step?",
  "Which threats does the plan answer?",
];

const HELP = `I can answer these: ${ASK_EXAMPLES.join(" · ")}`;

const norm = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9 ]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

/** "air defenses" / "Air Defense" / "air_defense" all resolve to the detection type "air_defense". */
export function matchType(question: string, types: Iterable<string>): string | null {
  const q = ` ${norm(question)} `;
  let best: string | null = null;
  for (const t of types) {
    const words = t.replace(/_/g, " ");
    const hit = q.includes(` ${words} `) || q.includes(` ${words}s `) || q.includes(` ${words}es `);
    if (hit && (!best || t.length > best.length)) best = t;
  }
  return best;
}

export function answerQuestion(question: string, detections: Detection[], plan: AttackPlan | null): AskAnswer {
  const q = norm(question);
  if (/\b(first|start|begin)\b/.test(q) && /\b(step|do|move)\b/.test(q)) {
    const step = plan ? [...plan.deployment].sort((a, b) => a.order - b.order)[0] : undefined;
    return {
      intent: "first_step",
      text: step ? `Step ${step.order}: ${step.action}` : "There is no plan yet. Run the analysis first.",
      highlightType: null,
      matches: step?.target_id ? [step.target_id] : [],
    };
  }
  if (/\bthreats?\b/.test(q)) {
    const answered = plan?.threat_responses ?? [];
    return {
      intent: "threats",
      text: !plan
        ? "There is no plan yet. Run the analysis first."
        : answered.length
          ? answered.map((t) => `${t.detection_id}: ${t.response}`).join(" · ")
          : "The plan lists no threat responses.",
      highlightType: null,
      matches: answered.map((t) => t.detection_id),
    };
  }
  const wantsWhere = /\b(where|find|show|locate)\b/.test(q);
  const wantsCount = /\bhow many\b|\bcount\b/.test(q);
  if (wantsWhere || wantsCount) {
    const type = matchType(question, DETECTION_TYPES);
    if (!type)
      return { intent: "help", text: `I did not recognise a building type. ${HELP}`, highlightType: null, matches: [] };
    const found = detections.filter((d) => d.type === type);
    const label = type.replace(/_/g, " ");
    if (!found.length) {
      return {
        intent: wantsWhere ? "where" : "count",
        text: `No ${label} found on this base (or the Scout missed it). Tag it by clicking the image if it is there.`,
        highlightType: null,
        matches: [],
      };
    }
    const unsure = found.filter((d) => d.status !== "confirmed").length;
    const note = unsure ? ` ${unsure} of them are model estimates, not confirmed.` : "";
    return {
      intent: wantsWhere ? "where" : "count",
      text: wantsWhere
        ? `${found.length} ${label}(s) highlighted on the map: ${found.map((d) => d.id).join(", ")}.${note}`
        : `${found.length} ${label}(s) detected.${note}`,
      highlightType: type,
      matches: found.map((d) => d.id),
    };
  }
  return { intent: "help", text: HELP, highlightType: null, matches: [] };
}
