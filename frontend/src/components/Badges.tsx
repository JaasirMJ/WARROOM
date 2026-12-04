import type { ReactNode } from "react";
import type { Source, Status } from "../types/api";

export type Tone = "success" | "warning" | "danger" | "info" | "special" | "muted" | "gold";

export function Badge({ tone, children, title }: { tone: Tone; children: ReactNode; title?: string }) {
  return (
    <span className={`badge badge-${tone}`} title={title}>
      {children}
    </span>
  );
}

const STATUS_TONE: Record<Status, Tone> = { confirmed: "success", estimated: "warning", unknown: "muted" };
const STATUS_ICON: Record<Status, string> = { confirmed: "●", estimated: "◌", unknown: "?" };

export function StatusBadge({ status }: { status: Status }) {
  return (
    <Badge tone={STATUS_TONE[status]} title={`status: ${status}`}>
      {STATUS_ICON[status]} {status}
    </Badge>
  );
}

const SOURCE_TONE: Record<Source, Tone> = {
  screenshot: "info",
  manual: "success",
  game_data: "gold",
  api: "info",
  simulated: "special",
};

export function SourceBadge({ source }: { source: Source }) {
  return (
    <Badge tone={SOURCE_TONE[source]} title="where this value came from">
      src: {source}
    </Badge>
  );
}

export function ReportStatusBadge({ status }: { status: string }) {
  const tone: Tone =
    status === "approved"
      ? "success"
      : status === "rejected"
        ? "danger"
        : status === "budget_exceeded"
          ? "warning"
          : "info";
  const icon = status === "approved" ? "✔" : status === "rejected" ? "✖" : status === "budget_exceeded" ? "$" : "?";
  return (
    <Badge tone={tone}>
      {icon} {status.replace("_", " ")}
    </Badge>
  );
}

export function ConfidenceBadge({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone: Tone = pct >= 60 ? "success" : pct >= 35 ? "warning" : "danger";
  return (
    <Badge tone={tone} title="computed in code from the targeted detections and the Critic verdict">
      confidence {pct}%
    </Badge>
  );
}
