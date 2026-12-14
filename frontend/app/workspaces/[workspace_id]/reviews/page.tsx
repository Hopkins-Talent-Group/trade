import Link from "next/link";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { backendOrigin } from "@/lib/backend-origin.mjs";
import { withDestination } from "@/lib/access";
import { readAccess } from "@/lib/server-access";
import { SiteHeader } from "../../../site-header";
import {
  ReviewBoundary,
  DecisionForm,
  EvidenceList,
  type CitedEvidence,
} from "./decision-form";

export const metadata = { title: "Review queue — Trade Analysis" };

type ReviewEligibility = {
  eligible: boolean;
  reason: string;
};

type PendingPlan = {
  plan_id: string;
  workspace_id: string;
  status: string;
  submitted_at: string;
  summary: string;
  submitted_by: string;
  evidence_edition_ids: string[];
  evidence_editions?: CitedEvidence[];
  decision?: {
    outcome: string;
    reason: string;
    reviewer_id: string;
    decided_at: string;
  } | null;
  review_eligibility?: ReviewEligibility;
};
type QueuePage = {
  plans: PendingPlan[];
  total: number;
  next_cursor?: string | null;
};

const statuses = ["pending", "decided", "all"] as const;
type StatusFilter = (typeof statuses)[number];

function statusFilter(value: string | undefined): StatusFilter {
  return statuses.includes(value as StatusFilter) ? (value as StatusFilter) : "pending";
}

function cursorValue(value: string | undefined) {
  return value && /^[A-Za-z0-9_-]{1,128}$/.test(value) ? value : undefined;
}

function reviewPath(workspaceId: string, status: StatusFilter, cursor?: string | null, plan?: string) {
  const params = new URLSearchParams();
  if (status !== "pending") params.set("status", status);
  if (cursor) params.set("cursor", cursor);
  if (plan) params.set("plan", plan);
  const search = params.toString();
  return `/workspaces/${encodeURIComponent(workspaceId)}/reviews${search ? `?${search}` : ""}`;
}

type ReadError = { ok: false; reason: "unauthorized" | "denied" | "missing" | "unavailable" };

async function readPlans<T>(
  workspaceId: string,
  session: string | undefined,
  status: StatusFilter,
  cursor: string | undefined,
  plan?: string
): Promise<{ ok: true; value: T } | ReadError> {
  const params = new URLSearchParams({ status, limit: "20" });
  if (cursor) params.set("cursor", cursor);
  const target = plan ? `/${encodeURIComponent(plan)}` : `?${params}`;
  try {
    const response = await fetch(
      `${backendOrigin().origin}/api/v1/workspaces/${encodeURIComponent(workspaceId)}/plans${target}`,
      {
        headers: session ? { Cookie: `trade_web_session=${session}` } : {},
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(6000),
      }
    );
    if (response.status === 401) return { ok: false, reason: "unauthorized" };
    if (response.status === 403) return { ok: false, reason: "denied" };
    if (response.status === 404) return { ok: false, reason: "missing" };
    if (!response.ok) return { ok: false, reason: "unavailable" };
    return { ok: true, value: (await response.json()) as T };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

function RecordedDecision({ decision }: { decision: NonNullable<PendingPlan["decision"]> }) {
  return (
    <div className="decision-recorded" aria-label="Recorded decision">
      <p><strong>{decision.outcome}</strong>{" "}{decision.reason}</p>
      <p className="field-hint">
        Reviewer · <time dateTime={decision.decided_at}>{decision.decided_at}</time>
      </p>
    </div>
  );
}

function blockedMessage(reason: string | undefined) {
  if (reason === "self_review") {
    return "You submitted this plan. A different reviewer must record the decision.";
  }
  if (reason === "role") {
    return "You do not have reviewer permission in this workspace. An owner can grant reviewer access, or an existing reviewer can decide.";
  }
  return "A different eligible reviewer must record the decision for this plan.";
}

function QueueUnavailable({ workspaceId, status, cursor, access, denied }: {
  workspaceId: string;
  status: StatusFilter;
  cursor: string | undefined;
  access: Awaited<ReturnType<typeof readAccess>>;
  denied?: boolean;
}) {
  return (
    <main id="main" className="frame team-workspace">
      <SiteHeader current={`/workspaces/${workspaceId}/reviews`} access={access} />
      <header className="workspace-heading">
        <div className="eyebrow"><span className="short-rule" /> Team workspace</div>
        <h1>Review queue</h1>
        <p className="intro">
          {denied
            ? "You do not have access to this workspace review queue."
            : "The review queue is temporarily unavailable."}
        </p>
      </header>
      <section className="plan-queue" aria-label="Review queue status">
        <p className="queue-empty" role="alert">
          {denied
            ? "Ask a workspace owner to check your membership, or open your account to review your workspaces."
            : "The workspace service could not be reached. Your session and evidence were not changed."}
        </p>
        <p className="queue-pagination">
          <Link href={reviewPath(workspaceId, status, cursor)}>Retry</Link>
          <Link href="/account">Open account</Link>
        </p>
      </section>
    </main>
  );
}

export default async function ReviewsPage({
  params,
  searchParams,
}: {
  params: Promise<{ workspace_id: string }>;
  searchParams: Promise<{ status?: string; cursor?: string; plan?: string }>;
}) {
  const { workspace_id } = await params;
  const requested = await searchParams;
  const status = statusFilter(requested.status);
  const cursor = cursorValue(requested.cursor);
  const planId = typeof requested.plan === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(requested.plan)
    ? requested.plan : undefined;
  const here = reviewPath(workspace_id, status, cursor, planId);
  const access = await readAccess();

  if (access.unavailable) {
    return (
      <QueueUnavailable
        workspaceId={workspace_id}
        status={status}
        cursor={cursor}
        access={access}
      />
    );
  }
  if (access.role !== "user") {
    redirect(withDestination("/login", here));
  }
  if (access.needsSetup) {
    redirect(withDestination("/account", here));
  }

  const session = (await cookies()).get("trade_web_session")?.value;
  const detail = planId
    ? await readPlans<PendingPlan>(workspace_id, session, status, undefined, planId)
    : null;
  const result = detail && !detail.ok ? detail
    : await readPlans<QueuePage>(workspace_id, session, status, cursor);

  if (!result.ok) {
    if (result.reason === "unauthorized") {
      redirect(withDestination("/login", here));
    }
    if (result.reason === "missing") {
      return notFound();
    }
    return (
      <QueueUnavailable
        workspaceId={workspace_id}
        status={status}
        cursor={cursor}
        access={access}
        denied={result.reason === "denied"}
      />
    );
  }

  const queue = result.value;
  if (cursor && queue.plans.length === 0) {
    // A bookmarked page may disappear after any reviewer decides its last row.
    redirect(reviewPath(workspace_id, status, undefined, planId));
  }
  const selected = detail?.ok ? detail.value : null;
  const isDecided = status === "decided";
  const heading = status === "all" ? "All plans" : isDecided ? "Decided plans" : "Review queue";
  const emptyMessage =
    status === "all"
      ? "No plans in this workspace."
      : isDecided
        ? "No decided plans."
        : "No plans awaiting review.";
  const counts = `${queue.total} plan${queue.total !== 1 ? "s" : ""} ${
    status === "all" ? "in this workspace" : isDecided ? "decided" : "awaiting review"
  }`;

  return (
    <ReviewBoundary key={here}>
    <main id="main" className="frame team-workspace">
      <SiteHeader current={`/workspaces/${workspace_id}/reviews`} access={access} />
      <header className="workspace-heading">
        <div className="eyebrow"><span className="short-rule" /> Team workspace</div>
        <h1>{heading}</h1>
        <p className="intro">
          {counts}
          {queue.plans.length < queue.total
            ? ` · showing ${queue.plans.length} on this page`
            : ""}
        </p>
      </header>
      <nav className="queue-filters" aria-label="Review filters">
        {statuses.map(filter => (
          <Link key={filter} href={reviewPath(workspace_id, filter)}
            aria-current={filter === status ? "page" : undefined}>
            {filter === "pending" ? "Pending" : filter === "decided" ? "Decided" : "All"}
          </Link>
        ))}
      </nav>
      {selected && (
        <section className="queue-row plan-detail" aria-label="Plan detail">
          <div className="queue-row-body">
            <h2>{selected.summary}</h2>
            <p>Submitted <time dateTime={selected.submitted_at}>{selected.submitted_at}</time></p>
            {selected.decision
              ? <RecordedDecision decision={selected.decision} />
              : <p>Awaiting review</p>}
            {!selected.decision && selected.review_eligibility?.eligible &&
              !queue.plans.some(plan => plan.plan_id === selected.plan_id)
              ? <DecisionForm workspaceId={workspace_id} planId={selected.plan_id} detailPath={here}
                  evidence={selected.evidence_editions ?? []} />
              : <EvidenceList evidence={selected.evidence_editions} />}
            <Link href={reviewPath(workspace_id, status, cursor)}>Back to list</Link>
          </div>
        </section>
      )}
      <section className="plan-queue" aria-label={`${heading} plans`}>
        {queue.plans.length === 0 ? (
          <p className="queue-empty">{emptyMessage}</p>
        ) : (
          <ul className="queue-list">
            {queue.plans.map(plan => {
              const decision = plan.decision;
              return (
                <li key={plan.plan_id} id={plan.plan_id} className="queue-row">
                  <div className="queue-row-body">
                    <h2>{plan.summary}</h2>
                    <Link href={reviewPath(workspace_id, status, cursor, plan.plan_id)}>
                      View plan and decision
                    </Link>
                    <p className="field-hint">
                      Submitted{" "}
                      <time dateTime={plan.submitted_at}>
                        {new Date(plan.submitted_at).toLocaleString()}
                      </time>{" "}
                      by {plan.submitted_by}
                    </p>
                    {decision ? (
                      <>
                        <RecordedDecision decision={decision} />
                        <EvidenceList evidence={plan.evidence_editions} />
                      </>
                    ) : plan.review_eligibility?.eligible ? (
                      <DecisionForm
                        workspaceId={workspace_id}
                        planId={plan.plan_id}
                        detailPath={reviewPath(workspace_id, status, cursor, plan.plan_id)}
                        evidence={plan.evidence_editions ?? []}
                      />
                    ) : (
                      <>
                        <p className="field-hint review-readonly" role="status">
                          {blockedMessage(plan.review_eligibility?.reason)}
                        </p>
                        <EvidenceList evidence={plan.evidence_editions} />
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {(queue.next_cursor || cursor) && (
          <nav className="queue-pagination" aria-label="Queue pages">
            {cursor ? <Link href={reviewPath(workspace_id, status)}>First page</Link> : <span />}
            {queue.next_cursor && (
              <Link href={reviewPath(workspace_id, status, queue.next_cursor)}>
                Next page
              </Link>
            )}
          </nav>
        )}
      </section>
    </main>
    </ReviewBoundary>
  );
}
