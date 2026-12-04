import { useState } from "react";

export function OverrideBar({
  busy,
  hasPlan,
  onReject,
  onEditArmy,
  onRerunCritic,
}: {
  busy: boolean;
  hasPlan: boolean;
  onReject: (reason: string) => void;
  onEditArmy: () => void;
  onRerunCritic: () => void;
}) {
  const [reason, setReason] = useState("");
  return (
    <div className="override-bar" aria-label="Overrides">
      <div className="override-reject">
        <input
          className="input"
          placeholder="Why reject this plan?"
          value={reason}
          maxLength={500}
          aria-label="Reason for rejecting the plan"
          onChange={(e) => setReason(e.target.value)}
        />
        <button
          type="button"
          className="btn btn-danger"
          disabled={busy || !hasPlan || !reason.trim()}
          onClick={() => {
            onReject(reason.trim());
            setReason("");
          }}
        >
          Reject plan
        </button>
      </div>
      <button
        type="button"
        className="btn btn-secondary"
        disabled={busy}
        onClick={onEditArmy}
        title="Re-validates and re-plans with the army currently in the form"
      >
        Edit army
      </button>
      <button type="button" className="btn btn-secondary" disabled={busy || !hasPlan} onClick={onRerunCritic}>
        Re-run Critic
      </button>
    </div>
  );
}
