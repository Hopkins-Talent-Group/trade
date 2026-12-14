"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, CircleAlert, Clock3, Play } from "lucide-react";
import type { WorkerRun } from "@/lib/worker-run-fixture";
import styles from "./worker-runs.module.css";

const route = "/workspace/worker-runs";
const labels = { queued: "Queued", running: "Running", completed: "Completed", failed: "Failed" };

function emptyRun(preview: WorkerRun): WorkerRun {
  return {
    id: preview.id, decisionAt: preview.decisionAt, evidenceLink: preview.evidenceLink,
    elapsedMs: 0, status: "queued", candidatePairs: [],
  };
}

export function RunCard({ preview, enabled }: { preview: WorkerRun; enabled: boolean }) {
  const [run, setRun] = useState(preview);
  const [submitting, setSubmitting] = useState(false);
  const storageKey = "worker-run-" + preview.id;
  const divergent = preview.status === "failed";
  const pending = submitting || run.status === "running" || run.status === "queued";
  const failed = run.status === "failed";
  const rejected = run.error?.code === "REPLAY_VERIFICATION_FAILED";
  const title = rejected ? "Replay rejected" : divergent ? "Divergent archive" : "Pair preparation";
  const Icon = pending ? Clock3 : failed ? CircleAlert : CheckCircle2;

  const unavailable = useCallback(() => {
    sessionStorage.removeItem(storageKey);
    setRun({
      ...emptyRun(preview), status: "failed",
      error: { code: "STATUS_UNAVAILABLE", message: "Run unavailable or expired. Start a new replay." },
    });
  }, [preview, storageKey]);

  useEffect(() => {
    if (!enabled || submitting) return;
    const jobId = run.jobId ?? sessionStorage.getItem(storageKey);
    if (!jobId) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const response = await fetch(route + "/jobs?id=" + jobId, {
          cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        });
        if (!response.ok) throw new Error();
        const update: WorkerRun = await response.json();
        if (controller.signal.aborted) return;
        if (update.id !== preview.id || update.jobId !== jobId) throw new Error();
        setRun(update);
        if (update.status === "queued" || update.status === "running") {
          timer = setTimeout(poll, 200);
        }
      } catch {
        if (!controller.signal.aborted) unavailable();
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [enabled, preview.id, run.jobId, storageKey, submitting, unavailable]);

  async function start() {
    setSubmitting(true);
    setRun(emptyRun(preview));
    try {
      const response = await fetch(route + "/jobs?fixture=" + encodeURIComponent(preview.id), {
        method: "POST", signal: AbortSignal.timeout(10000),
      });
      if (response.status !== 202) throw new Error();
      const submitted: WorkerRun = await response.json();
      if (!submitted.jobId || submitted.id !== preview.id) throw new Error();
      sessionStorage.setItem(storageKey, submitted.jobId);
      setRun(submitted);
    } catch {
      unavailable();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <article className={styles.card} aria-label={title}>
      <div className={styles.status} data-status={run.status} role="status">
        <Icon size={16} aria-hidden="true" /> {labels[run.status]}
        {!run.jobId && !pending && run.error?.code !== "STATUS_UNAVAILABLE" && <span>Recorded preview</span>}
      </div>
      <h2>{title}</h2>
      <dl className={styles.measures}>
        <div><dt>Elapsed</dt><dd>{run.elapsedMs} ms</dd></div>
        <div><dt>Pair candidates</dt><dd>{run.candidatePairs.length}</dd></div>
      </dl>
      {run.research && (
        <div className={styles.research}>
          <h3>{run.research.question}</h3>
          <p>{run.research.method}</p>
        </div>
      )}
      {run.candidatePairs.length > 0 && (
        <ul className={styles.candidates}>
          {run.candidatePairs.map(pair => (
            <li key={pair.legs.join("/")}>
              <strong>{pair.legs.join(" / ")}</strong>
              <span>{pair.alignedObservations} aligned observations</span>
            </li>
          ))}
        </ul>
      )}
      {run.humanReviewRequired && <p className={styles.review}>Human review required</p>}
      {run.error && (
        <div className={styles.failure}>
          <p>{run.error.message}</p>
          <code>{run.error.code}</code>
        </div>
      )}
      <div className={styles.actions}>
        {enabled && (
          <button className={styles.replay} disabled={pending} onClick={start}>
            <Play size={15} aria-hidden="true" /> {divergent ? "Run divergent replay" : "Run verified replay"}
          </button>
        )}
        {!pending && (!failed || rejected) && (
          <Link href={run.jobId ? run.evidenceLink : { pathname: route, query: { evidence: run.id }, hash: "run-evidence" }}
            className={styles.link} aria-label={failed ? "View evidence for failed run" : "View evidence for completed run"}>
            View evidence <ArrowRight size={15} aria-hidden="true" />
          </Link>
        )}
      </div>
    </article>
  );
}
