"use client";

import { useState, type FormEvent } from "react";
import { workspacePlans } from "@/lib/api";

type Outcome = "approved" | "rejected";

export type CitedEvidence = {
  edition_id: string;
  legacy_edition_id?: string | null;
  source: string;
  observed_at: string | null;
  measures: Array<Array<string>>;
  href: string | null;
  created_by: string;
  created_at: string;
};

export function EvidenceList({ evidence }: { evidence?: CitedEvidence[] }) {
  if (!evidence || evidence.length === 0) return null;
  return (
    <div className="evidence-cited" aria-label="Cited evidence">
      <h4>Cited evidence</h4>
      <ul>
        {evidence.map(edition => (
          <li key={edition.edition_id}>
            <p>{edition.source}</p>
            <p className="field-hint">
              Citation {edition.legacy_edition_id ?? edition.edition_id}
            </p>
            <p className="field-hint">
              {edition.observed_at ? (
                <>
                  Observed{" "}
                  <time dateTime={edition.observed_at}>
                    {new Date(edition.observed_at).toLocaleString()}
                  </time>
                </>
              ) : (
                "Observation time unavailable"
              )}{" "}
              by {edition.created_by}
            </p>
            {edition.measures && edition.measures.length > 0 && (
              <p className="field-hint">
                {edition.measures.map(([name, value]) => `${name}: ${value}`).join(" · ")}
              </p>
            )}
            {edition.href && (
              <a href={edition.href} rel="noreferrer noopener" target="_blank">
                {edition.href}
              </a>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function DecisionForm({
  workspaceId,
  planId,
  evidence,
}: {
  workspaceId: string;
  planId: string;
  evidence: CitedEvidence[];
}) {
  const [outcome, setOutcome] = useState<Outcome>("approved");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [decided, setDecided] = useState(false);
  // Stable per mount: a retry after a lost response reuses the same key.
  const [idempotencyKey] = useState<string>(() =>
    `decide-${planId}-${crypto.randomUUID()}`
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await workspacePlans.decide(workspaceId, planId, { outcome, reason }, {
        "Idempotency-Key": idempotencyKey,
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
      <EvidenceList evidence={evidence} />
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
