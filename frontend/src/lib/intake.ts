// Client copy of backend intake rules (spec 8.6). The server is the authority.
import type { ArmyInput, BaseMap } from "../types/api";

export const Q_TH = "What is your Town Hall level?";
export const Q_TROOPS = "Which troops are in your army?";
export const Q_CAPACITY = "What is your army camp capacity?";
export const Q_IMAGE = "The screenshot could not be read. Please upload a clearer image or tag the buildings manually.";
export const Q_UPLOAD = "Upload a screenshot or video of the enemy base.";

export function intakeQuestions(army: ArmyInput, base: BaseMap | null): string[] {
  const q: string[] = [];
  if (!(army.town_hall > 0)) q.push(Q_TH);
  if (!Object.values(army.troops).some((n) => n > 0)) q.push(Q_TROOPS);
  if (!(army.army_capacity > 0)) q.push(Q_CAPACITY);
  if (!base) q.push(Q_UPLOAD);
  else if (!base.image_ok && base.detections.length === 0) q.push(Q_IMAGE);
  return q;
}

export function rowsToRecord(rows: { name: string; count: string }[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const r of rows) {
    const name = r.name.trim();
    const n = Number.parseInt(r.count, 10);
    if (name && Number.isFinite(n) && n > 0) out[name] = (out[name] ?? 0) + n;
  }
  return out;
}

export function recordToRows(rec: Record<string, number>): { name: string; count: string }[] {
  const rows = Object.entries(rec).map(([name, n]) => ({ name, count: String(n) }));
  return rows.length ? rows : [{ name: "", count: "" }];
}
