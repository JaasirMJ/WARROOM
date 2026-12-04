import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { AttackPlan, BaseMap, GridOverlay } from "../types/api";

/** Tile-space overlay (footprints, no-deploy tiles, ranges, drop validity) for a calibrated base. */
export function useGridOverlay(base: BaseMap | null, plan: AttackPlan | null | undefined): GridOverlay | null {
  const [overlay, setOverlay] = useState<GridOverlay | null>(null);
  useEffect(() => {
    if (!base?.grid) {
      setOverlay(null);
      return;
    }
    let alive = true;
    api
      .gridOverlay(base, plan ?? null)
      .then((o) => alive && setOverlay(o))
      .catch(() => alive && setOverlay(null));
    return () => {
      alive = false;
    };
  }, [base, plan]);
  return overlay;
}
