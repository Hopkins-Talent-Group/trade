"use client";

import { useState, type FormEvent } from "react";
import { workspacePlans } from "@/lib/api";

type Outcome = "approved" | "rejected";

export function DecisionForm({ workspaceId, planId }: { workspaceId: string; planId: string }) {
  const [outcome, setOutcome] = useState<Outcome>("approved");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [decided, setDecided] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await workspacePlans.decide(workspaceId, planId, {
        outcome,
        reason,
      });
      setDecided(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision could not be recorded.");
    } finally {
      setBusy(false);
    }
  }

  if (decided) {
    return (
      <div className="decision-recorded" aria-live="polite">
        <span role="img" aria-hidden="true">
          {"\u2705"}
        </span>{" "}
        Decision recorded.
      </div>
    );
  }

  return (
    <form className="decision-form" onSubmit={submit} aria-label={`Decision for ${planId}`}>
      <fieldset className="decision-choice" disabled={busy}>
        <legend>Decision</legend>
        <label>
          <input
            type="radio"
            name="outcome"
            value="approved"
            checked={outcome === "approved"}
            onChange={() => setOutcome("approved")}
            disabled={busy}
          />
          Approve
        </label>
        <label>
          <input
            type="radio"
            name="outcome"
            value="rejected"
            checked={outcome === "rejected"}
            onChange={() => setOutcome("rejected")}
            disabled={busy}
          />
          Reject
        </label>
      </fieldset>
      <label htmlFor={`decision-reason-${planId}`}>Reason for decision</label>
      <textarea
        id={`decision-reason-${planId}`}
        rows={2}
        required
        maxLength={600}
        value={reason}
        onChange={e => setReason(e.target.value)}
        disabled={busy}
        placeholder="What did the evidence show?"
      />
      {error && <p className="field-error" role="alert">{error}</p>}
      <button
        className="primary-action"
        type="submit"
        disabled={busy || !reason.trim()}
      >
        {busy ? "Recording…" : "Record decision"}
      </button>
    </form>
  );
}
