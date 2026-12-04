// Blueprint overlay (spec 11). Draws ONLY backend-supplied coordinates on the processed image.
// Lines and polygons are SVG in a 0 0 1 1 viewBox; markers and labels are HTML positioned in %,
// so they stay round and readable at any aspect ratio.
import { useState, type KeyboardEvent, type MouseEvent } from "react";
import { clickToNorm, deploymentPath, imageToTile, polygonPoints } from "../lib/geometry";
import type { AttackPlan, Detection, GridCalibration, GridOverlay } from "../types/api";

export interface Layers {
  grid: boolean;
  ranges: boolean;
  deploy: boolean;
  footprints: boolean;
  drops: boolean;
  spells: boolean;
}
export const DEFAULT_LAYERS: Layers = {
  grid: true,
  ranges: true,
  deploy: true,
  footprints: true,
  drops: true,
  spells: true,
};
const RANGE_CLASS: Record<string, string> = { ground: "bp-range-ground", air: "bp-range-air", both: "bp-range-both" };

const SHORT: Record<string, string> = {
  town_hall: "TH",
  clan_castle: "CC",
  inferno_tower: "INF",
  scattershot: "SCT",
  air_defense: "AD",
  eagle_artillery: "EA",
  x_bow: "XB",
  wizard_tower: "WIZ",
  air_sweeper: "SWP",
};

const pct = (v: number) => `${(v * 100).toFixed(3)}%`;

interface Props {
  imageUrl: string | null;
  width: number;
  height: number;
  detections: Detection[];
  plan?: AttackPlan | null;
  selectedId?: string | null;
  highlightType?: string | null;
  onSelect?: (id: string) => void;
  onAddAt?: (p: { x: number; y: number }) => void;
  noImageNote?: string;
  overlay?: GridOverlay | null;
  layers?: Layers;
  calibration?: Partial<GridCalibration> | null;
  selectedDrop?: { phase: number; drop: number } | null;
  onSelectDrop?: (d: { phase: number; drop: number }) => void;
}

export function Blueprint({
  imageUrl,
  width,
  height,
  detections,
  plan,
  selectedId,
  highlightType,
  onSelect,
  onAddAt,
  noImageNote,
  overlay,
  layers = DEFAULT_LAYERS,
  calibration,
  selectedDrop,
  onSelectDrop,
}: Props) {
  const priority = new Set(plan?.priority_targets ?? []);
  const path = plan ? deploymentPath(plan.entry.point, plan.deployment) : [];
  const m = overlay?.matrix;
  const phases = plan?.phases ?? [];
  const dropValid = (pi: number, di: number) => overlay?.drops.find((d) => d.phase === pi && d.drop === di);
  const phaseHeads = phases.map((ph) => ph.drops[0]?.at).filter(Boolean) as { x: number; y: number }[];
  const [cursor, setCursor] = useState<{ x: number; y: number } | null>(null);
  const onClick = (e: MouseEvent<HTMLDivElement>) => {
    if (!onAddAt || (e.target as HTMLElement).closest(".bp-marker, .bp-drop")) return;
    onAddAt(clickToNorm(e.clientX, e.clientY, e.currentTarget.getBoundingClientRect()));
  };
  /** Keyboard placement: arrows move a crosshair (Shift = 5 %), Enter/Space places, Escape hides it. */
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!onAddAt || e.target !== e.currentTarget) return;
    const step = e.shiftKey ? 0.05 : 0.01;
    const c = cursor ?? { x: 0.5, y: 0.5 };
    const move: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    };
    if (move[e.key]) {
      e.preventDefault();
      setCursor({
        x: Math.min(1, Math.max(0, c.x + move[e.key][0])),
        y: Math.min(1, Math.max(0, c.y + move[e.key][1])),
      });
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onAddAt(c);
    } else if (e.key === "Escape") {
      setCursor(null);
    }
  };
  return (
    <div className="blueprint-frame">
      <div
        className={`blueprint ${imageUrl ? "" : "blueprint-grid"} ${onAddAt ? "blueprint-add" : ""}`}
        style={{ aspectRatio: `${width || 4} / ${height || 3}` }}
        onClick={onClick}
        onKeyDown={onKeyDown}
        onFocus={() => onAddAt && !cursor && setCursor({ x: 0.5, y: 0.5 })}
        tabIndex={onAddAt ? 0 : undefined}
        role={onAddAt ? "application" : "group"}
        aria-label={
          onAddAt
            ? "Base map. Arrow keys move the crosshair (Shift moves faster), Enter places the point, Escape hides it."
            : "Enemy base with detected buildings and the attack plan overlay"
        }
      >
        {imageUrl && <img src={imageUrl} alt="Processed enemy base screenshot" draggable={false} />}
        {!imageUrl && noImageNote && <div className="bp-noimage">{noImageNote}</div>}

        <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="bp-svg" aria-hidden="true">
          <defs>
            <marker
              id="bp-arrow"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="5"
              markerHeight="5"
              orient="auto-start-reverse"
            >
              <path d="M0,0 L10,5 L0,10 z" className="bp-arrowhead" />
            </marker>
          </defs>
          {m && overlay && (
            <g transform={`matrix(${m.join(" ")})`}>
              {layers.deploy &&
                overlay.blocked.map(([x, y]) => (
                  <rect key={`b${x}-${y}`} x={x} y={y} width={1} height={1} className="bp-nodeploy" />
                ))}
              {layers.grid && (
                <rect
                  x={0}
                  y={0}
                  width={overlay.n}
                  height={overlay.n}
                  className="bp-gridline"
                  vectorEffect="non-scaling-stroke"
                />
              )}
              {layers.footprints &&
                overlay.footprints.map((f) => (
                  <rect
                    key={`f${f.id}`}
                    x={f.x}
                    y={f.y}
                    width={f.w}
                    height={f.h}
                    className="bp-footprint"
                    vectorEffect="non-scaling-stroke"
                  />
                ))}
              {layers.ranges &&
                overlay.ranges.map((r) => (
                  <g key={`r${r.id}`}>
                    <circle
                      cx={r.cx}
                      cy={r.cy}
                      r={r.range_max}
                      className={`bp-range ${RANGE_CLASS[r.targets] ?? "bp-range-both"}`}
                      vectorEffect="non-scaling-stroke"
                    />
                    {r.range_min > 0 && (
                      <circle
                        cx={r.cx}
                        cy={r.cy}
                        r={r.range_min}
                        className="bp-deadzone"
                        vectorEffect="non-scaling-stroke"
                      />
                    )}
                  </g>
                ))}
              {layers.spells &&
                phases.flatMap((ph, pi) =>
                  ph.spells.map((sp, si) => {
                    const t = imageToTile(sp.at, m);
                    const r = overlay.spell_radius[sp.spell] ?? overlay.spell_radius.default ?? 4;
                    return (
                      <circle
                        key={`s${pi}-${si}`}
                        cx={t.x}
                        cy={t.y}
                        r={r}
                        className="bp-spell"
                        vectorEffect="non-scaling-stroke"
                      />
                    );
                  }),
                )}
            </g>
          )}
          {layers.drops &&
            phaseHeads
              .slice(1)
              .map((p, i) => (
                <line
                  key={`ph-${i}`}
                  x1={phaseHeads[i].x}
                  y1={phaseHeads[i].y}
                  x2={p.x}
                  y2={p.y}
                  className="bp-phase-arrow"
                  vectorEffect="non-scaling-stroke"
                  markerEnd="url(#bp-arrow)"
                />
              ))}
          {layers.drops &&
            phases.flatMap((ph, pi) =>
              ph.drops
                .filter((d) => d.to)
                .map((d, di) => (
                  <line
                    key={`drag-${pi}-${di}`}
                    x1={d.at.x}
                    y1={d.at.y}
                    x2={(d.to as { x: number }).x}
                    y2={(d.to as { y: number }).y}
                    className="bp-drag"
                    vectorEffect="non-scaling-stroke"
                  />
                )),
            )}
          {plan?.possible_trap_zones.map((z, i) => (
            <polygon
              key={`trap-${i}`}
              points={polygonPoints(z.polygon)}
              className="bp-trap"
              vectorEffect="non-scaling-stroke"
            />
          ))}
          {plan && plan.funnel_points.length > 0 && (
            <polyline
              points={polygonPoints(plan.funnel_points)}
              className="bp-funnel"
              vectorEffect="non-scaling-stroke"
            />
          )}
          {path.slice(1).map((p, i) => (
            <line
              key={`seg-${i}`}
              x1={path[i].x}
              y1={path[i].y}
              x2={p.x}
              y2={p.y}
              className="bp-path"
              vectorEffect="non-scaling-stroke"
              markerEnd="url(#bp-arrow)"
            />
          ))}
        </svg>

        {plan?.possible_trap_zones.map((z, i) => {
          const cx = z.polygon.reduce((s, p) => s + p.x, 0) / z.polygon.length;
          const cy = z.polygon.reduce((s, p) => s + p.y, 0) / z.polygon.length;
          return (
            <span key={`tl-${i}`} className="bp-label bp-label-trap" style={{ left: pct(cx), top: pct(cy) }}>
              ⚠ {z.label}
            </span>
          );
        })}

        {detections.map((d) => (
          <button
            key={d.id}
            type="button"
            className={`bp-marker bp-${d.status} ${priority.has(d.id) ? "bp-priority" : ""} ${selectedId === d.id ? "bp-selected" : ""} ${highlightType && d.type === highlightType ? "bp-highlight" : ""}`}
            style={{ left: pct(d.x), top: pct(d.y) }}
            onClick={() => onSelect?.(d.id)}
            title={`${d.id} · ${d.type} · ${d.status} · ${Math.round(d.confidence * 100)}% · ${d.source}`}
            aria-label={`${d.type} ${d.status}`}
          >
            <span className="bp-dot">{d.status === "unknown" ? "?" : ""}</span>
            <span className="bp-tag">
              {SHORT[d.type] ?? d.type}
              {priority.has(d.id) ? " ★" : ""}
            </span>
          </button>
        ))}

        {plan?.deployment
          .filter((s) => s.x != null && s.y != null)
          .map((s) => (
            <span
              key={`step-${s.order}`}
              className="bp-step"
              style={{ left: pct(s.x as number), top: pct(s.y as number) }}
              title={s.action}
            >
              {s.order}
            </span>
          ))}

        {layers.drops &&
          phases.map((ph, pi) =>
            ph.drops.map((d, di) => {
              const v = dropValid(pi, di);
              const sel = selectedDrop?.phase === pi && selectedDrop?.drop === di;
              return (
                <button
                  key={`d${pi}-${di}`}
                  type="button"
                  className={`bp-drop ${v ? (v.valid ? "bp-drop-ok" : "bp-drop-bad") : ""} ${sel ? "bp-drop-sel" : ""}`}
                  style={{ left: pct(d.at.x), top: pct(d.at.y) }}
                  title={`${ph.name} ${ph.start}-${ph.end}: ${d.count}× ${d.unit} (${d.action})${v ? ` · ${v.reason}` : ""}`}
                  aria-label={`Drop ${d.unit} in ${ph.name}${v ? (v.valid ? ", valid" : ", invalid") : ""}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectDrop?.({ phase: pi, drop: di });
                  }}
                >
                  {v && !v.valid ? "✖" : "▼"}
                  <span className="bp-drop-tag">
                    {d.kind === "hero" ? "H" : d.kind === "cc" ? "CC" : d.kind === "siege" ? "S" : d.count}
                  </span>
                </button>
              );
            }),
          )}

        {onAddAt && cursor && (
          <span className="bp-cursor" style={{ left: pct(cursor.x), top: pct(cursor.y) }} aria-hidden="true">
            +
          </span>
        )}
        {calibration &&
          Object.entries(calibration)
            .filter(([k]) => k !== "source")
            .map(
              ([k, p]) =>
                p &&
                typeof p === "object" && (
                  <span
                    key={`cal-${k}`}
                    className="bp-corner"
                    style={{ left: pct((p as { x: number }).x), top: pct((p as { y: number }).y) }}
                  >
                    {k}
                  </span>
                ),
            )}

        {plan && (
          <span className="bp-entry" style={{ left: pct(plan.entry.point.x), top: pct(plan.entry.point.y) }}>
            ⚑ Entry: {plan.entry.label}
          </span>
        )}
      </div>
      <ul className="bp-legend" aria-label="Legend">
        <li>
          <span className="lg lg-confirmed" /> confirmed (human)
        </li>
        <li>
          <span className="lg lg-estimated" /> estimated (model)
        </li>
        <li>
          <span className="lg lg-unknown">?</span> unknown type
        </li>
        {plan && (
          <li>
            <span className="lg lg-priority" /> priority target ★
          </li>
        )}
        {plan && (
          <li>
            <span className="lg lg-trap" /> possible trap zone (uncertain)
          </li>
        )}
        {overlay && (
          <li>
            <span className="lg lg-nodeploy" /> no-deploy tiles (footprint + 1)
          </li>
        )}
        {overlay && (
          <li>
            <span className="lg lg-range" /> defense range · dashed = dead zone
          </li>
        )}
        {phases.length > 0 && (
          <li>
            <span className="lg lg-drop">▼</span> drop point (✖ = invalid)
          </li>
        )}
      </ul>
    </div>
  );
}
