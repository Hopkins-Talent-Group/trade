"use client";

import {
  createContext, useContext, useEffect, useRef, useState, type FormEvent, type ReactNode,
} from "react";
import { withDestination } from "@/lib/access";
import { ApiError, workspacePlans } from "@/lib/api";

const Denial = createContext<(status: number) => void>(() => {});

// A denial invalidates the whole view, including other cards and open evidence.
export function ReviewBoundary({ children }: { children: ReactNode }) {
  const [denial, setDenial] = useState<number>();
  const view = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const hide = () => { if (view.current) view.current.hidden = true; };
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    // A cached document must reauthorize before revealing its snapshot.
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
    };
  }, []);
  return (
    <Denial.Provider value={setDenial}>
      <div ref={view}>
        {denial ? (
          <main id="main" className="frame">
            <h1>Review queue</h1>
            <p role="alert">{denial === 403
              ? "Permission to decide is unavailable. Check your role with the workspace owner."
              : "This review is unavailable."}</p>
            <button className="primary-action" onClick={() => window.location.reload()}>
              Recheck access
            </button>
          </main>
        ) : children}
      </div>
    </Denial.Provider>
  );
}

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
      <h3>Cited evidence</h3>
      <ul>
        {evidence.map(edition => (
          <li key={edition.edition_id}>
            <p>{edition.source}</p>
            <p className="field-hint">
              Citation {edition.edition_id}{edition.legacy_edition_id && ` (legacy ${edition.legacy_edition_id})`}
            </p>
            <p className="field-hint">
              {edition.observed_at ? (
                <>
                  Observed{" "}
                  <time dateTime={edition.observed_at}>
                    {edition.observed_at}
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
  detailPath,
  evidence,
}: {
  workspaceId: string;
  planId: string;
  detailPath: string;
  evidence: CitedEvidence[];
}) {
  const [outcome, setOutcome] = useState<Outcome | "">("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const deny = useContext(Denial);
  const active = useRef(false);
  const intent = useRef<{ payload: string; key: string } | null>(null);
  const [uncertain, setUncertain] = useState(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  function accessLost(err: unknown) {
    if (!(err instanceof ApiError) || ![401, 403, 404].includes(err.status)) return false;
    deny(err.status);
    if (err.status === 401) window.location.replace(withDestination("/login", detailPath));
    return true;
  }

  async function reconcile(conflict: boolean) {
    setBusy(true);
    try {
      const plan = await workspacePlans.get(workspaceId, planId);
      if (!active.current) return;
      if (plan.decision) {
        // Never infer who won from a display name or from matching content.
        window.location.replace(detailPath);
        return;
      }
      setUncertain(false);
      setError(conflict
        ? "Conflict. No decision is recorded. Check the plan before trying again."
        : "No decision found. Check your inputs and retry when ready.");
    } catch (err) {
      if (active.current && !accessLost(err)) {
        setUncertain(true);
        setError("Cannot confirm the result. Check the plan before retrying.");
      }
    } finally {
      if (active.current) setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || uncertain) return;
    setError(null);
    if (!outcome) return setError("Choose Approve or Reject.");
    if (!reason.trim()) return setError("Add a reason for the decision.");
    const body = { outcome, reason: reason.trim() };
    const payload = JSON.stringify(body);
    if (intent.current?.payload !== payload) {
      intent.current = { payload, key: crypto.randomUUID() };
    }
    setBusy(true);
    // Reload after an interrupted response must perform a fresh plan GET.
    window.history.replaceState(null, "", detailPath);
    try {
      await workspacePlans.decide(workspaceId, planId, body, {
        "Idempotency-Key": intent.current.key,
      });
      if (active.current) window.location.replace(detailPath);
    } catch (err) {
      if (!active.current || accessLost(err)) return;
      if (err instanceof ApiError && err.status === 422) {
        const issues = Array.isArray(err.detail) ? err.detail : [];
        const fields = issues.map(issue => issue?.loc?.at(-1))
          .filter(field => field === "reason" || field === "outcome");
        setError(`Check ${fields.join(", ") || "outcome and reason"} and try again.`);
        setBusy(false);
        return;
      }
      await reconcile(err instanceof ApiError && err.status === 409);
    }
  }

  return (
    <form className="decision-form" onSubmit={submit} noValidate aria-label={`Decision for ${planId}`}>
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
            required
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
            required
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
      {error && <>
        <p className="field-error" role="alert">{error}</p>
        <button type="button" disabled={busy} onClick={() => reconcile(false)}>Check plan</button>
      </>}
      <button
        className="primary-action"
        type="submit"
        disabled={busy || uncertain}
      >
        {busy ? "Recording…" : "Record decision"}
      </button>
    </form>
  );
}
