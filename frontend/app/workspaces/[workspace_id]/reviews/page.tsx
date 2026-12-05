import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { backendOrigin } from "@/lib/backend-origin.mjs";
import { readAccess } from "@/lib/server-access";
import { SiteHeader } from "../../../site-header";
import { DecisionForm } from "./decision-form";

export const metadata = { title: "Review queue — Trade Analysis" };

type PendingPlan = {
  plan_id: string;
  workspace_id: string;
  status: string;
  submitted_at: string;
  summary: string;
  submitted_by: string;
  evidence_edition_ids: string[];
};
type QueuePage = { plans: PendingPlan[]; total: number };

async function fetchQueue(workspaceId: string, session: string | undefined) {
  const origin = backendOrigin().origin;
  const response = await fetch(
    `${origin}/api/v1/workspaces/${encodeURIComponent(workspaceId)}/plans?status=pending`,
    {
      headers: session ? { Cookie: `trade_web_session=${session}` } : {},
      cache: "no-store",
      redirect: "error",
    }
  );
  if (response.status === 401 || response.status === 404) return null;
  if (!response.ok) return null;
  return (await response.json()) as QueuePage;
}

export default async function ReviewsPage({
  params,
}: {
  params: Promise<{ workspace_id: string }>;
}) {
  const { workspace_id } = await params;
  const access = await readAccess();
  if (access.role !== "user") {
    redirect(access.role === "public" ? "/login" : "/account");
  }
  const session = (await cookies()).get("trade_web_session")?.value;
  const queue = await fetchQueue(workspace_id, session);

  if (!queue) {
    return notFound();
  }

  return (
    <main id="main" className="frame team-workspace">
      <SiteHeader current={`/workspaces/${workspace_id}/reviews`} access={access} />
      <header className="workspace-heading">
        <div className="eyebrow"><span className="short-rule" /> Team workspace</div>
        <h1>Review queue</h1>
        <p className="intro">
          {queue.total} plan{queue.total !== 1 ? "s" : ""} awaiting review in this workspace.
        </p>
      </header>
      <section className="plan-queue" aria-label="Pending plans">
        {queue.plans.length === 0 ? (
          <p className="queue-empty">No plans awaiting review.</p>
        ) : (
          <ul className="queue-list">
            {queue.plans.map(plan => (
              <li key={plan.plan_id} className="queue-row">
                <div className="queue-row-body">
                  <h3>{plan.summary}</h3>
                  <p className="field-hint">
                    Submitted{" "}
                    <time dateTime={plan.submitted_at}>
                      {new Date(plan.submitted_at).toLocaleString()}
                    </time>{" "}
                    by {plan.submitted_by}
                  </p>
                  <DecisionForm
                    workspaceId={workspace_id}
                    planId={plan.plan_id}
                    evidence={plan.evidence_edition_ids}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
