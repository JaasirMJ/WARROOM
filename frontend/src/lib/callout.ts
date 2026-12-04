/**
 * Callout view (spec UC-B18 / F-16): the plan as one short instruction per screen, in order.
 * Advice only: the user performs every action in the game themselves.
 */
import type { AttackPlan } from "../types/api";

export interface Callout {
  title: string;
  text: string;
}

export function calloutSteps(plan: AttackPlan | null): Callout[] {
  if (!plan) return [];
  const steps: Callout[] = [{ title: "Entry", text: `Attack from ${plan.entry.label}. Funnel: ${plan.funnel}` }];
  for (const s of [...plan.deployment].sort((a, b) => a.order - b.order)) {
    steps.push({ title: `Step ${s.order}`, text: s.action });
  }
  for (const ph of plan.phases ?? []) {
    const drops = ph.drops.map((d) => `${d.count} ${d.unit} (${d.action})`).join(", ");
    const spells = (ph.spells ?? []).map((c) => `${c.spell} (${c.trigger})`).join(", ");
    const parts = [drops && `drop ${drops}`, spells && `cast ${spells}`].filter(Boolean).join("; ");
    steps.push({ title: `${ph.name} (${ph.start}-${ph.end})`, text: parts || "no drops in this phase" });
  }
  return steps;
}

/** Read-aloud is offered only where the browser supports speech synthesis. */
export function canSpeak(w: { speechSynthesis?: unknown } | undefined = globalThis as never): boolean {
  return !!w && typeof w === "object" && "speechSynthesis" in w && !!w.speechSynthesis;
}

export function clampIndex(i: number, n: number): number {
  return n <= 0 ? 0 : Math.min(Math.max(i, 0), n - 1);
}
