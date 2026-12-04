import { useState, type FormEvent } from "react";
import { ASK_EXAMPLES, answerQuestion, type AskAnswer } from "../lib/ask";
import type { AttackPlan, Detection } from "../types/api";

interface Props {
  detections: Detection[];
  plan: AttackPlan | null;
  onHighlight: (type: string | null) => void;
}

/** Ask about the scanned base or the plan; matching buildings are highlighted on the map (UC-B8). */
export function AskBox({ detections, plan, onHighlight }: Props) {
  const [q, setQ] = useState("");
  const [answer, setAnswer] = useState<AskAnswer | null>(null);
  const ask = (e: FormEvent) => {
    e.preventDefault();
    const a = answerQuestion(q, detections, plan);
    setAnswer(a);
    onHighlight(a.highlightType);
  };
  return (
    <form className="ask-box" onSubmit={ask} aria-label="Ask box">
      <label className="field">
        Ask about this base
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={ASK_EXAMPLES[0]}
          list="ask-examples"
          aria-describedby="ask-answer"
        />
      </label>
      <datalist id="ask-examples">
        {ASK_EXAMPLES.map((x) => (
          <option key={x} value={x} />
        ))}
      </datalist>
      <button type="submit" className="btn btn-secondary" disabled={!q.trim()}>
        Ask
      </button>
      <p id="ask-answer" className="ask-answer" role="status" aria-live="polite">
        {answer?.text ?? ""}
      </p>
    </form>
  );
}
