import { useState } from "react";
import { calloutSteps, canSpeak, clampIndex } from "../lib/callout";
import type { AttackPlan } from "../types/api";

/** One instruction at a time with Previous / Next and optional read-aloud (UC-B18). Advice only. */
export function CalloutView({ plan }: { plan: AttackPlan }) {
  const steps = calloutSteps(plan);
  const [i, setI] = useState(0);
  const at = clampIndex(i, steps.length);
  const step = steps[at];
  if (!step) return null;
  const speak = () => {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(`${step.title}. ${step.text}`));
  };
  return (
    <section className="callout" aria-label="Callout view">
      <h3>
        Callout {at + 1}/{steps.length}: {step.title}
      </h3>
      <p className="callout-text" aria-live="polite">
        {step.text}
      </p>
      <div className="actions">
        <button type="button" className="btn" onClick={() => setI(at - 1)} disabled={at === 0}>
          ◀ Previous
        </button>
        <button type="button" className="btn" onClick={() => setI(at + 1)} disabled={at === steps.length - 1}>
          Next ▶
        </button>
        {canSpeak() && (
          <button type="button" className="btn btn-secondary" onClick={speak}>
            🔊 Read aloud
          </button>
        )}
      </div>
      <p className="muted small">Advice only: you make every move in the game yourself.</p>
    </section>
  );
}
