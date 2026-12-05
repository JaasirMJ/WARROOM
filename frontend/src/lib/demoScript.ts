/**
 * The judges' demo (D-43): twelve stages, each calling the real backend. This file is the script: what each
 * stage shows, which judging criterion it proves and what the presenter can say. The runner is pages/Demo.tsx.
 */
export type Criterion =
  | "Battle & Scouting Intelligence"
  | "Agent Teamwork & Guardrails"
  | "War Room Dashboard & Polish"
  | "Upgrade & Economy Planning";

export interface DemoStep {
  id:
    | "signin"
    | "scan"
    | "plan"
    | "guardrails"
    | "map"
    | "override"
    | "advisor"
    | "live"
    | "callout"
    | "village"
    | "war"
    | "dashboard";
  title: string;
  criterion: Criterion;
  narration: string;
}

export const DEMO_STEPS: DemoStep[] = [
  {
    id: "signin",
    title: "Sign in",
    criterion: "War Room Dashboard & Polish",
    narration:
      "A player signs in with their tag. In a real session the Clash of Clans API fills Town Hall, heroes, equipment, levels and the clan's war schedule. The demo uses a sample commander.",
  },
  {
    id: "scan",
    title: "Scout reads the enemy base",
    criterion: "Battle & Scouting Intelligence",
    narration:
      "The enemy layout is uploaded. The Scout marks every defense with a confidence and a status: estimated, confirmed by the user, or unknown. Nothing the model says is treated as confirmed.",
  },
  {
    id: "plan",
    title: "Agents plan the attack (live)",
    criterion: "Agent Teamwork & Guardrails",
    narration:
      "Intake, Validator, Tactician, Verifier, Critic and Reviewer run in order. Watch the Critic reject the first draft and the Tactician revise it. Every line below is a real event from the backend.",
  },
  {
    id: "guardrails",
    title: "Verifier and Critic checks",
    criterion: "Agent Teamwork & Guardrails",
    narration:
      "The Verifier runs the HARD rules (army capacity, Clan Castle, deploy zones, timer, building ids). The Critic must cite a rule or a past run for every objection. A plan that still fails a HARD rule is never shown.",
  },
  {
    id: "map",
    title: "Annotated base map",
    criterion: "War Room Dashboard & Polish",
    narration:
      "The plan is drawn on the base: entry, funnel, deployment path, timed phase drops, defense ranges, dead zones and no-deploy tiles. The Ask box highlights every inferno tower.",
  },
  {
    id: "override",
    title: "Human override: reject the plan",
    criterion: "Agent Teamwork & Guardrails",
    narration:
      "The human stays in charge. Rejecting the plan sends the agents back to work, and the override is logged. If the run hits its cost cap, the budget guardrail stops it until a human approves more spend.",
  },
  {
    id: "advisor",
    title: "Advisor: other strategies",
    criterion: "Battle & Scouting Intelligence",
    narration:
      "The Advisor suggests other strategies with the same army and alternative troop sets, each re-checked by the validator.",
  },
  {
    id: "live",
    title: "Live raid calls",
    criterion: "Battle & Scouting Intelligence",
    narration:
      "During the attack the player reports the clock, destruction and what is still standing. WARROOM answers with the next call for that moment of the raid.",
  },
  {
    id: "callout",
    title: "Callout view",
    criterion: "War Room Dashboard & Polish",
    narration:
      "The plan as one instruction per screen, with read-aloud, for use while attacking. Advice only: the player makes every move.",
  },
  {
    id: "village",
    title: "Village Mode: upgrades around war",
    criterion: "Upgrade & Economy Planning",
    narration:
      "Builders, lab, pets and blacksmith are scheduled against resources, income and the war window. Heroes needed for war are held, every skip has a reason, and an independent reviewer approves the schedule.",
  },
  {
    id: "war",
    title: "War score",
    criterion: "Battle & Scouting Intelligence",
    narration:
      "Real attacks (from the API's war roster, or typed in) become the war score: best attack per base, stars and destruction, and who is winning.",
  },
  {
    id: "dashboard",
    title: "Memory, history and cost",
    criterion: "War Room Dashboard & Polish",
    narration:
      "Every run is remembered with its outcome, every scan is listed, and the cost of each run is shown against its budget. The next plan on a similar base cites this one.",
  },
];

/** Seconds the auto-play stays on a finished stage before moving on. */
export const DWELL_OPTIONS = [4, 8, 15] as const;

export function nextIndex(current: number, total: number): number | null {
  return current + 1 < total ? current + 1 : null;
}
