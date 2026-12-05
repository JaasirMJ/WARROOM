import { useEffect, useMemo, useRef, useState } from "react";
import { announcements, BATTLE_SECONDS, buildCommands, gameClock } from "../lib/battleCoach";
import { canSpeak, speak, stopSpeaking } from "../lib/speech";
import type { AttackPlan, Detection } from "../types/api";
import { Badge } from "./Badges";

const LEADS = [2, 3, 5];

/**
 * Voice battle coach (D-45). Start it the moment the in-game battle clock starts; it counts down 3:00 with the
 * game and says every drop, spell and ability `lead` seconds before it is due. Advice only: the player acts.
 */
export function BattleCoach({ plan, detections }: { plan: AttackPlan; detections: Detection[] }) {
  const [lead, setLead] = useState(3);
  const [voice, setVoice] = useState(true);
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);
  const startedAt = useRef(0);
  const spoken = useRef(new Set<number>());
  const commands = useMemo(() => buildCommands(plan, detections), [plan, detections]);
  const plan_ = useMemo(() => announcements(commands, lead), [commands, lead]);
  const estimated = commands.filter((c) => c.timing === "estimated").length;

  useEffect(() => {
    if (!running) return;
    const tick = setInterval(() => {
      const t = (performance.now() - startedAt.current) / 1000;
      setElapsed(Math.min(t, BATTLE_SECONDS));
      plan_.forEach((a, i) => {
        if (t >= a.speakAt && !spoken.current.has(i)) {
          spoken.current.add(i);
          if (voice) speak(a.text);
        }
      });
      if (t >= BATTLE_SECONDS) {
        setRunning(false);
        if (voice) speak("Time. Battle over.");
      }
    }, 100);
    return () => clearInterval(tick);
  }, [running, plan_, voice]);

  useEffect(() => () => stopSpeaking(), []);

  const start = () => {
    spoken.current = new Set();
    startedAt.current = performance.now();
    setElapsed(0);
    setRunning(true);
    if (voice) speak("Battle clock started. Three minutes.", { interrupt: true });
  };
  const stop = () => {
    setRunning(false);
    stopSpeaking();
  };
  const reset = () => {
    stop();
    setElapsed(0);
    spoken.current = new Set();
  };

  const next = plan_.find((a) => a.due >= elapsed);
  const inSec = next ? Math.max(0, Math.ceil(next.due - elapsed)) : null;
  return (
    <section className="card coach" aria-label="Voice battle coach">
      <div className="card-title-row">
        <h3>Voice battle coach</h3>
        <span className="coach-clock" aria-label="Battle clock">
          {gameClock(elapsed)}
        </span>
      </div>
      <p className="muted small">
        Press start the moment the 3:00 clock starts in the game. Every command is spoken {lead} seconds before its
        time, on the game&apos;s own countdown. {estimated > 0 && `${estimated} time(s) are estimated from the phase.`}{" "}
        Advice only: you make every move.
      </p>
      <div className="actions coach-controls">
        {!running ? (
          <button type="button" className="btn btn-primary" onClick={start}>
            ▶ Start voice coach
          </button>
        ) : (
          <button type="button" className="btn btn-secondary" onClick={stop}>
            ■ Stop coach
          </button>
        )}
        <button type="button" className="btn btn-ghost btn-sm" onClick={reset}>
          Reset
        </button>
        <label className="field coach-lead">
          <span>Say it early by</span>
          <select className="input" value={lead} onChange={(e) => setLead(Number(e.target.value))} disabled={running}>
            {LEADS.map((l) => (
              <option key={l} value={l}>
                {l} s
              </option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          <input type="checkbox" checked={voice} onChange={(e) => setVoice(e.target.checked)} /> Voice{" "}
          {!canSpeak() && <span className="muted small">(not supported in this browser: read the list)</span>}
        </label>
      </div>
      {next && (
        <p className="coach-next" aria-live="assertive">
          <Badge tone="gold">next at {next.clock}</Badge> {inSec !== null && <strong>in {inSec}s:</strong>}{" "}
          {next.commands.map((c) => c.say).join(", and ")}
        </p>
      )}
      <ol className="coach-list">
        {plan_.map((a, i) => {
          const done = elapsed >= a.due;
          const soon = !done && elapsed >= a.speakAt;
          return (
            <li key={i} className={`coach-item ${done ? "coach-done" : ""} ${soon ? "coach-soon" : ""}`}>
              <span className="coach-time">{a.clock}</span>
              <span>
                {a.commands.map((c, j) => (
                  <span key={j} className="block">
                    {c.say}{" "}
                    {c.timing === "estimated" && (
                      <Badge tone="warning" title="No exact time in the plan: spread evenly through the phase">
                        estimated
                      </Badge>
                    )}{" "}
                    <span className="muted small">({c.phase})</span>
                  </span>
                ))}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
