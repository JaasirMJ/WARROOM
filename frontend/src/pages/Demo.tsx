import { useState } from "react";
import { Badge } from "../components/Badges";
import { useAutopilot } from "../components/Autopilot";
import { DEMO_STEPS, SPEEDS } from "../lib/demoScript";
import { canSpeak } from "../lib/speech";

/** Launcher for the judges' demo: the autopilot then drives the real app page by page (D-44). */
export function Demo() {
  const { phase, start } = useAutopilot();
  const [speed, setSpeed] = useState<number>(SPEEDS[0].value);
  const [voice, setVoice] = useState(canSpeak());
  const busy = phase === "running" || phase === "paused";
  return (
    <div className="page demo-page">
      <h1 className="page-title">Live demo: WARROOM on autopilot</h1>
      <section className="card">
        <p>
          Press start and WARROOM operates itself: the cursor opens each page, fills in the real forms, uploads the
          enemy base and presses the real buttons. Every spinner, agent step and result you see comes from the live
          backend. Pause or stop it at any time from the bar at the bottom.
        </p>
        <div className="actions demo-controls">
          <button type="button" className="btn btn-primary btn-lg" onClick={() => start(speed, voice)} disabled={busy}>
            ▶ Start the demo
          </button>
          <label className="field demo-dwell">
            <span>Speed</span>
            <select className="input" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              {SPEEDS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={voice}
              onChange={(e) => setVoice(e.target.checked)}
              disabled={!canSpeak()}
            />{" "}
            Voice narration {!canSpeak() && <span className="muted small">(not supported in this browser)</span>}
          </label>
        </div>
        <p className="muted small">
          Demo inputs: an illustrated enemy base (labelled on the image), a sample army, a sample village and sample war
          attacks. Everything else is the real app.
        </p>
      </section>
      <section className="card">
        <h2>What it will do</h2>
        <ol className="demo-steps" aria-label="Demo stages">
          {DEMO_STEPS.map((s, i) => (
            <li key={s.id} className="demo-step">
              <span className="demo-icon" aria-hidden="true">
                {i + 1}
              </span>
              <span>
                <strong>{s.title}</strong> <Badge tone="info">{s.criterion}</Badge>
                <br />
                <span className="muted small">{s.caption}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
