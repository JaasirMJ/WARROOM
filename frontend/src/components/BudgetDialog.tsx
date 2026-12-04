import { useEffect, useRef, type KeyboardEvent } from "react";
import type { CostSummary } from "../types/api";
import { CostCard } from "./ResultView";

export function BudgetDialog({
  cost,
  explanation,
  busy,
  onConfirm,
  onCancel,
}: {
  cost: CostSummary | null;
  explanation: string;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    confirmRef.current?.focus();
    return () => previous?.focus(); // give focus back to whatever opened the dialog
  }, []);
  /** Escape cancels; Tab cycles inside the dialog (focus trap). */
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape" && !busy) {
      e.preventDefault();
      onCancel();
      return;
    }
    if (e.key !== "Tab" || !dialogRef.current) return;
    const items = Array.from(dialogRef.current.querySelectorAll<HTMLElement>("button:not([disabled])"));
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };
  return (
    <div className="modal-backdrop" role="presentation">
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="budget-title"
        ref={dialogRef}
        onKeyDown={onKeyDown}
      >
        <h3 id="budget-title">Budget reached</h3>
        <p>{explanation}</p>
        {cost && <CostCard cost={cost} />}
        <p className="muted small">
          Confirming doubles this run's budget and call cap. Spend so far is kept, and the override is logged.
        </p>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button type="button" ref={confirmRef} className="btn btn-primary" onClick={onConfirm} disabled={busy}>
            {busy ? "Continuing…" : "Confirm to continue"}
          </button>
        </div>
      </div>
    </div>
  );
}
