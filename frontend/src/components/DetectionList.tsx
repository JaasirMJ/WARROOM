import { DETECTION_TYPES, type Detection, type DetectionType } from "../types/api";
import { SourceBadge, StatusBadge } from "./Badges";

interface Props {
  detections: Detection[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onChange: (d: Detection) => void;
  onDelete: (id: string) => void;
}

/** Edits are shown as manual/confirmed immediately; the server enforces the same rule. */
export function DetectionList({ detections, selectedId, onSelect, onChange, onDelete }: Props) {
  if (detections.length === 0) {
    return <p className="empty">No buildings yet. Click the image to tag one manually.</p>;
  }
  const edit = (d: Detection, patch: Partial<Detection>) =>
    onChange({ ...d, ...patch, source: "manual", status: "confirmed", confidence: 1 });
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Building</th>
            <th>Level</th>
            <th>Conf.</th>
            <th>Status</th>
            <th>Source</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {detections.map((d) => (
            <tr key={d.id} className={selectedId === d.id ? "row-selected" : ""} onClick={() => onSelect(d.id)}>
              <td>
                <select
                  className="input input-sm"
                  value={d.type}
                  aria-label={`Type of ${d.id}`}
                  onChange={(e) => edit(d, { type: e.target.value as DetectionType })}
                >
                  {DETECTION_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
                <div className="muted small">{d.id}</div>
              </td>
              <td>
                <input
                  className="input input-sm input-num"
                  type="number"
                  min={1}
                  value={d.level ?? ""}
                  aria-label={`Level of ${d.id}`}
                  placeholder="?"
                  onChange={(e) => edit(d, { level: e.target.value ? Math.max(1, Number(e.target.value)) : null })}
                />
              </td>
              <td>{Math.round(d.confidence * 100)}%</td>
              <td>
                <StatusBadge status={d.status} />
              </td>
              <td>
                <SourceBadge source={d.source} />
              </td>
              <td>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDelete(d.id);
                  }}
                  aria-label={`Delete ${d.id}`}
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
