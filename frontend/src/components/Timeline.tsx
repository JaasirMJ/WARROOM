import type { AgentEvent } from "../types/api";
import { Badge, type Tone } from "./Badges";

const TONE: Record<AgentEvent["status"], Tone> = {
  started: "info",
  completed: "info",
  passed: "success",
  failed: "danger",
  revision_requested: "warning",
  info: "special",
};
const ICON: Record<AgentEvent["status"], string> = {
  started: "▶",
  completed: "■",
  passed: "✔",
  failed: "✖",
  revision_requested: "↺",
  info: "◆",
};

/** Real structured events from the backend only (product rule 5). */
export function Timeline({ events, live }: { events: AgentEvent[]; live?: boolean }) {
  if (events.length === 0) return <p className="empty">No agent events yet.</p>;
  return (
    <ol className={`timeline ${live ? "timeline-live" : ""}`} aria-live="polite">
      {events.map((e, i) => (
        <li key={`${e.ts}-${i}`} className={`tl-item tl-${e.status}`}>
          <div className="tl-head">
            <span className="tl-agent">{e.agent}</span>
            <Badge tone={TONE[e.status]}>
              {ICON[e.status]} {e.status.replace("_", " ")}
            </Badge>
            <time className="muted small">{new Date(e.ts * 1000).toLocaleTimeString()}</time>
          </div>
          <div className="tl-summary">{e.summary}</div>
          {e.payload && (
            <details className="tl-payload">
              <summary>payload</summary>
              <pre>{JSON.stringify(e.payload, null, 2)}</pre>
            </details>
          )}
        </li>
      ))}
    </ol>
  );
}
