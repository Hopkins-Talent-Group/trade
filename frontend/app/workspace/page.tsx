import type { Metadata } from "next";
import type { QueueFilter } from "@/lib/demo-plans";
import { readAccess } from "@/lib/server-access";
import { SiteHeader } from "../site-header";
import { PlanQueue } from "./plan-queue";

export const metadata: Metadata = { title: "Team workspace demo — Trade Analysis" };

type Params = { status?: string | string[]; plan?: string | string[] };

export default async function Workspace({ searchParams }: { searchParams: Promise<Params> }) {
  const { status, plan } = await searchParams;
  const filter: QueueFilter = status === "pending" || status === "decided" || status === "draft" ? status : "all";
  return (
    <>
      <SiteHeader current="/workspace" access={await readAccess()} />
      <main id="main" className="frame team-workspace">
        <header className="workspace-heading">
          <div className="eyebrow"><span className="short-rule" /> Team workspace demo</div>
          <h1>Plan reviews</h1>
          <p className="intro">Try the analyst and reviewer steps with sample plans. Your changes stay in this tab.</p>
        </header>
        <PlanQueue filter={filter} selectedId={typeof plan === "string" ? plan : undefined} />
        <details className="pilot-terms">
          <summary>Team pilot terms</summary>
          <p>The proposed design-partner pilot runs for four weeks. The quote for the following month is USD 49 per workspace for three active seats.</p>
        </details>
      </main>
    </>
  );
}
