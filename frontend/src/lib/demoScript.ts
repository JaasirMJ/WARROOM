/**
 * The judges' demo script (D-43, D-44). Each stage drives the real app through the autopilot: the same pages,
 * fields and buttons a player uses, with real backend calls, real loading states and real results.
 */
import { byLabel, byText, type Pilot } from "./autopilot";
import { canSpeak } from "./speech";
import type { DemoKit } from "../types/api";

export type Criterion =
  | "Battle & Scouting Intelligence"
  | "Agent Teamwork & Guardrails"
  | "War Room Dashboard & Polish"
  | "Upgrade & Economy Planning";

export interface DemoContext {
  kit: DemoKit;
  baseFile: File;
  /** Signs in with the kit's sample commander (labelled as demo data). */
  signInDemo: () => void;
}

export interface DemoStep {
  id: string;
  title: string;
  criterion: Criterion;
  /** Shown in the caption bar while the stage runs. */
  caption: string;
  run: (p: Pilot, c: DemoContext) => Promise<void>;
}

const nav = (name: string) => () => byText('nav[aria-label="Main"] a', name);
const modeLink = (name: string) => () => byText(".mode-bar a", name);
const button = (name: string | RegExp) => () => byText("button", name);
const q = <T extends Element>(sel: string) => document.querySelector<T>(sel);

/** Wait until the battle run is no longer analysing and a result badge is shown. */
async function waitForRunToFinish(p: Pilot, what: string) {
  await p.waitFor(() => byText("button", "Analysing…") || q(".live-dot"), `${what} to start`, 8000).catch(() => null);
  await p.waitFor(() => !byText("button", "Analysing…") && !q(".live-dot") && q(".result .badge"), what, 180000);
}

export const DEMO_STEPS: DemoStep[] = [
  {
    id: "signin",
    title: "Sign in",
    criterion: "War Room Dashboard & Polish",
    caption:
      "Signing in. A real player tag loads Town Hall, heroes and the clan schedule from the Clash of Clans API; the demo uses a sample commander.",
    run: async (p, c) => {
      await p.click(nav("Home")()!);
      const tag = byLabel("Player tag") as HTMLInputElement | null;
      if (tag) {
        await p.type(tag, "#DEMO");
        await p.sleep(400);
      }
      c.signInDemo();
      await p.waitFor(() => byText("h1", /Commander/), "the dashboard");
      await p.sleep(1200);
    },
  },
  {
    id: "army",
    title: "Battle Mode: choose the army",
    criterion: "Battle & Scouting Intelligence",
    caption: "Opening Battle Mode and filling in the army for this attack.",
    run: async (p) => {
      await p.click(nav("Battle Mode")()!);
      await p.waitFor(() => byText("h1", "Battle Intelligence"), "the Battle page");
      await p.clickWhenReady(button("Use demo army"), "the demo army button");
      await p.sleep(800);
    },
  },
  {
    id: "scan",
    title: "Scout reads the enemy base",
    criterion: "Battle & Scouting Intelligence",
    caption:
      "Uploading the enemy base. The Scout marks every defense with a confidence; nothing is 'confirmed' until a human says so.",
    run: async (p, c) => {
      const input = await p.waitFor(() => q<HTMLInputElement>('input[type="file"]'), "the upload control");
      await p.attachFile(input, c.baseFile, input.closest("label") ?? undefined);
      await p.waitFor(() => document.querySelectorAll(".bp-marker").length > 0, "the Scout's markers", 120000);
      await p.moveTo(q<HTMLElement>(".blueprint")!);
      await p.sleep(1500);
    },
  },
  {
    id: "plan",
    title: "Agents plan the attack",
    criterion: "Agent Teamwork & Guardrails",
    caption:
      "Agents at work: Tactician drafts, Verifier checks the HARD rules, Critic objects, Tactician revises. Every line is a live backend event.",
    run: async (p) => {
      await p.clickWhenReady(button("Confirm and analyze"), "the analyze button");
      const timeline = await p.waitFor(() => q<HTMLElement>(".timeline"), "the agent timeline");
      await p.moveTo(timeline);
      await waitForRunToFinish(p, "the agents' plan");
      await p.sleep(1000);
    },
  },
  {
    id: "result",
    title: "Verified plan on the map",
    criterion: "War Room Dashboard & Polish",
    caption:
      "The approved plan: entry, funnel, timed drops and threat responses, with the Verifier checklist and the Critic's objections.",
    run: async (p) => {
      await p.moveTo(q<HTMLElement>(".result")!);
      await p.sleep(1500);
      const checklist = q<HTMLElement>(".checklist");
      if (checklist) {
        await p.moveTo(checklist);
        await p.sleep(1500);
      }
      await p.moveTo(q<HTMLElement>(".blueprint")!);
      await p.sleep(1500);
    },
  },
  {
    id: "ask",
    title: "Ask about the base",
    criterion: "War Room Dashboard & Polish",
    caption: "Asking the base a question: every matching building is highlighted on the map.",
    run: async (p) => {
      const ask = await p.waitFor(() => byLabel("Ask about this base") as HTMLInputElement | null, "the Ask box");
      await p.type(ask, "Where is the inferno tower?");
      await p.clickWhenReady(() => byText(".ask-box button", "Ask"), "the Ask button");
      await p.waitFor(() => q(".bp-highlight"), "the highlighted buildings");
      await p.moveTo(q<HTMLElement>(".blueprint")!);
      await p.sleep(1800);
    },
  },
  {
    id: "override",
    title: "Human override: reject the plan",
    criterion: "Agent Teamwork & Guardrails",
    caption:
      "The human stays in charge: rejecting the plan sends the agents back to work, and the override is logged. The cost cap may pause the run until a human approves more spend.",
    run: async (p) => {
      const reason = await p.waitFor(
        () => byLabel("Reason for rejecting the plan") as HTMLInputElement | null,
        "the reject box",
      );
      await p.type(reason, "Try a different entry");
      await p.clickWhenReady(button("Reject plan"), "the Reject plan button");
      await waitForRunToFinish(p, "the new plan");
      const confirm = byText("[role=dialog] button", "Confirm to continue");
      if (confirm) {
        await p.sleep(1500); // let the audience read the budget guardrail
        await p.click(confirm);
        await waitForRunToFinish(p, "the plan after the budget override");
      }
      await p.moveTo(q<HTMLElement>(".timeline")!);
      await p.sleep(1500);
    },
  },
  {
    id: "advisor",
    title: "Advisor: other strategies",
    criterion: "Battle & Scouting Intelligence",
    caption:
      "The Advisor suggests other strategies with the same army and alternative troop sets, each re-checked by the validator.",
    run: async (p) => {
      await p.clickWhenReady(button(/Suggest strategies and troop sets|Ask again/), "the Advisor button");
      await p.waitFor(
        () => byText("button", "Ask again") || q(".card-ai [role=alert], .card-ai .banner"),
        "the Advisor's answer",
        120000,
      );
      await p.moveTo(q<HTMLElement>(".card-ai")!);
      await p.sleep(2000);
    },
  },
  {
    id: "live",
    title: "Live raid calls",
    criterion: "Battle & Scouting Intelligence",
    caption:
      "During the raid the player starts the clock and reports destruction; WARROOM answers with the next call for that moment.",
    run: async (p) => {
      await p.clickWhenReady(button("Start battle clock"), "the battle clock");
      const slider = await p.waitFor(() => q<HTMLInputElement>('input[type="range"]'), "the destruction slider");
      await p.setValue(slider, "45");
      await p.waitFor(() => byText("*", /★ now/), "a live call", 20000);
      await p.sleep(2500);
      const pause = byText("button", "Pause");
      if (pause) await p.click(pause);
    },
  },
  {
    id: "coach",
    title: "Voice battle coach",
    criterion: "Battle & Scouting Intelligence",
    caption:
      "Voice coach: started with the 3:00 battle clock, it says every drop, spell and ability three seconds before it is due.",
    run: async (p) => {
      // let the narration finish so the coach's own voice is heard on time
      await p
        .waitFor(() => !canSpeak() || !window.speechSynthesis.speaking, "the narration to finish", 20000)
        .catch(() => null);
      const coach = await p.waitFor(() => q<HTMLElement>('[aria-label="Voice battle coach"]'), "the voice coach");
      await p.moveTo(coach);
      await p.clickWhenReady(button("▶ Start voice coach"), "Start voice coach");
      await p.waitFor(() => q(".coach-done"), "the first coach command", 20000);
      await p.sleep(9000);
      await p.clickWhenReady(button("■ Stop coach"), "Stop coach");
    },
  },
  {
    id: "callout",
    title: "Callout view",
    criterion: "War Room Dashboard & Polish",
    caption: "The plan as one instruction per screen, with read-aloud. Advice only: the player makes every move.",
    run: async (p) => {
      for (let i = 0; i < 3; i++) {
        await p.clickWhenReady(() => byText('[aria-label="Callout view"] button', "Next ▶"), "the callout Next button");
        await p.sleep(900);
      }
    },
  },
  {
    id: "warroom",
    title: "War Room: agent reasoning",
    criterion: "Agent Teamwork & Guardrails",
    caption: "The War Room keeps the full trail for this run: every agent step, payload and override.",
    run: async (p) => {
      await p.click(modeLink("War Room")()!);
      await p.waitFor(() => q(".tl-item"), "the War Room timeline");
      await p.sleep(2500);
    },
  },
  {
    id: "village",
    title: "Village Mode: upgrades around war",
    criterion: "Upgrade & Economy Planning",
    caption:
      "Planning upgrades: builders, lab, pets and blacksmith against resources and the war window. Heroes needed for war are held; a reviewer checks the schedule.",
    run: async (p) => {
      await p.click(nav("Village Mode")()!);
      await p.clickWhenReady(button("Load sample"), "Load sample");
      await p.sleep(600);
      await p.clickWhenReady(button("Plan upgrades"), "Plan upgrades");
      await p.waitFor(() => byText("*", /reviewer (approved|rejected)/), "the upgrade schedule", 60000);
      const gantt = q<HTMLElement>(".gantt-bar")?.closest<HTMLElement>("section, .card");
      if (gantt) await p.moveTo(gantt);
      await p.sleep(2500);
    },
  },
  {
    id: "war",
    title: "War score",
    criterion: "Battle & Scouting Intelligence",
    caption: "Scoring the war from real attacks (in a live session they come from the API's war roster).",
    run: async (p, c) => {
      await p.click(nav("Battle Mode")()!);
      await p.click(modeLink("Intel")()!);
      const box = await p.waitFor(() => byLabel("War attacks") as HTMLTextAreaElement | null, "the war score box");
      const lines = c.kit.war.attacks.map((a) => `${a.side},${a.target_base},${a.stars},${a.destruction}`).join("\n");
      await p.type(box, lines, 12);
      const bases = byLabel("Bases per side") as HTMLInputElement | null;
      if (bases) await p.setValue(bases, String(c.kit.war.bases_per_side));
      await p.clickWhenReady(button("Score war"), "Score war");
      await p.waitFor(() => byText(".badge", /^winner:/), "the war score", 15000);
      await p.sleep(2000);
    },
  },
  {
    id: "dashboard",
    title: "Dashboard: memory, history and cost",
    criterion: "War Room Dashboard & Polish",
    caption:
      "Back on the dashboard: this run is in the battle history, the scan is listed, and the cost is shown against its budget.",
    run: async (p) => {
      await p.click(nav("Home")()!);
      await p.waitFor(() => byText("h2", "Scan history"), "the dashboard");
      for (const h of ["War Room glimpse", "Battle history", "Scan history", "System status"]) {
        const el = byText("h2", h);
        if (el) {
          await p.moveTo(el.closest<HTMLElement>(".card") ?? el);
          await p.sleep(1100);
        }
      }
    },
  },
];

export const SPEEDS = [
  { label: "Normal", value: 1 },
  { label: "Fast", value: 2 },
] as const;

export function nextIndex(current: number, total: number): number | null {
  return current + 1 < total ? current + 1 : null;
}
