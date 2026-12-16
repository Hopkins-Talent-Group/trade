# Trade SaaS plan

**Proposal · 4 December 2026.** Sell a shared research and decision record to small investment research teams. The buyer is the research lead who has to answer “What evidence did we have, who reviewed it, and why did we decide that?” The daily users are the analyst assembling the evidence and the reviewer responsible for the decision.

## What to adopt from BookFlow

| BookFlow pattern | How it earns its place in Trade |
| --- | --- |
| A work queue with named actions and a decision history | Give each submitted plan a reviewer queue and a dated decision. A count such as “3 awaiting review” opens the same filtered list, with the filter in its URL. |
| A second person reviews a submission | Record the reviewer, reason and exact evidence edition in one transaction with the decision. This is the first paid team feature. Approval records the team’s research conclusion. Broker execution is outside the product. [Trade operating protocol](../OPERATING_PROTOCOL.md) |
| A shared layout with navigation inside each business module | Keep Trade’s existing typography and market overview. Put queues, evidence and history inside the relevant module. Keep the gold row first, US stocks second and crypto third, with the existing ticker pause controls. [Trade price display](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/app/spot-prices.tsx) |
| Workspace settings for members and plan limits | Show the owner the people and seats covered by the subscription. Enforce capacity on the server using workspace membership, entitlement and billing records. [Database design](multi-tenant-database.md) |

## Product and packaging

| Offer | Who uses it | Scope |
| --- | --- | --- |
| Public demo | A prospective buyer evaluating the workflow | Walk through a synthetic gold observation, a sample plan and its review timeline. Customer records belong exclusively to authenticated workspaces. |
| Team workspace | A research lead and at least one independent reviewer | One private workspace, named seats, evidence-backed plans, filtered queues, decision history and scoped export. Start with one monthly USD subscription per workspace and a small included seat bundle. |
| Paper research add-on, after validation | Teams that repeat the same historical analysis | Save versioned inputs, costs and simulated outcomes from the existing C++ futures and Python USGOLD replay tools. Test a run allowance against measured compute costs and demand. [Futures replay](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/docs/futures-simulation.md) · [Spot gold simulator](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/docs/DIRECTIVE-002.md) |

**Proposed pricing experiment.** Offer design partners a four-week pilot and quote **USD 49 per workspace per month for three active seats** for the following month. This is a willingness-to-pay test. Record acceptance at the quoted price, requests for more seats, reasons for declining, and direct costs per paying workspace. Count data rights, hosting, storage, replay compute and support time. Choose the launch price and included allowances after comparing contribution per workspace with actual repeat usage. Begin with manual invoicing and dated entitlement grants. A later checkout integration can update the same grants.

The subscription buys collaboration and history. Use synthetic data in sales demos. Before including a provider’s observations in a paid screen or export, record which uses its terms permit, the source, delay and attribution. A team may also supply evidence it is entitled to use, restricted to its workspace. [Data source registry](../DATA_SOURCE_REGISTRY.md)

## Modules and delivery order

| Milestone | Business workflow | Evidence needed to advance |
| --- | --- | --- |
| 1. Internal pilot | An owner creates a workspace and invites a reviewer. An analyst attaches a dated source, submits a plan, and a different member approves or rejects it with a reason. Both can reopen the same timeline. | The SQLite pilot passes the two-workspace isolation tests with synthetic tenants. A repeated decision request creates one decision. A browser refresh and a second user session show the same outcome. |
| 2. Paid team pilot | Onboard independent teams on PostgreSQL. Members can find research by instrument and date, see the exact evidence used, export their workspace history, and manage seats. | Validate isolation with real database roles and a restore rehearsal. Confirm rights for the pilot data. The owner can reconcile active seats, invoice and entitlement dates. |
| 3. Portfolio and paper runs | Add private portfolio snapshots, reproducible replays and comparisons between runs. Label each snapshot’s source and each run’s assumptions, fees and simulated results. | A team can reproduce a saved example from its input and engine versions. Measure cost per successful run before offering a paid allowance. |

At the reviewed Trade revision (`ab6fc14`), FastAPI persists submitted plans, and the research page can show collected observations. The frontend’s “Mark as reviewed” is a personal browser flag. The positions endpoint serves a sample holding. Team decisions, customer portfolios and paid entitlements are proposed work. [Plan endpoint](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/api/v1/endpoints/transaction_plans.py) · [Review UI](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/app/review-workspace.tsx) · [Portfolio endpoint](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/api/v1/endpoints/positions.py)

## Backend for frontend integration

**Proposed architecture.** Use the existing Next.js deployment on Vercel as the backend for frontend (BFF). A reviewer opening the first private review screen should see which plans need a decision and the dated evidence behind each one. Next.js owns the screen layout, filters and data shape. FastAPI owns sessions, workspace permissions, research records and the transaction that records a decision.

### Starting point

The current code rewrites browser requests under `/api/v1/*` to FastAPI. Next.js also checks the HTTP-only `trade_web_session` cookie with FastAPI when rendering protected pages. Google onboarding creates a workspace and an owner membership. The public `/workspace` demo keeps its queue in the browser tab. The signed-in Transaction plans and Portfolio pages show illustrative briefs. The existing transaction-plan API uses a researcher bearer credential and stores records without a workspace ID. A private pilot therefore needs new workspace-scoped contracts before customers can share a queue. [Next.js routes](../../frontend/next.config.js) · [Server-side access check](../../frontend/lib/server-access.ts) · [Account API](../../backend/app/api/v1/endpoints/account.py) · [Demo queue](../../frontend/app/workspace/plan-queue.tsx) · [Research storage](../../backend/app/db/research.py)

### Request paths and ownership

```mermaid
flowchart LR
    Browser[Browser] -->|Initial page| Page[Next.js Server Component]
    Browser -->|Queue filter or next page| Handler[Next.js BFF route handler]
    Page --> Adapter[Server-only workspace API client]
    Handler --> Adapter
    Adapter -->|Verified backend origin| API[FastAPI]
    Browser -->|Sign-in or plan mutation| Rewrite[Next.js same-origin rewrite]
    Rewrite --> API
    API -->|Scoped queries and transactions| DB[(Workspace database)]
```

The Server Component and the route handler should call the same typed adapter. This lets the initial render and subsequent filter changes use the same contract without an HTTP round trip from Next.js back to itself. Keep Google challenge, login, onboarding and logout on the existing rewrite. Forward the browser’s `Origin` for FastAPI to validate and preserve each `Set-Cookie` header on the response. For private reads, the adapter sends only the required session cookie to the configured backend origin and refuses redirects. [Backend origin configuration](../../frontend/lib/backend-origin.mjs) · [Current browser API client](../../frontend/lib/api.ts)

### First private workflow

The following routes are proposed. FastAPI paths in the table are relative to `/api/v1/workspaces/{workspace_id}`.

| User action | Proposed contract | Result the user can verify |
| --- | --- | --- |
| Invite the reviewer | The owner sends `POST /invitations` with the intended recipient and workspace role. On acceptance, FastAPI verifies the signed-in recipient, consumes the invitation and allocates the seat in one transaction. | The reviewer sees the workspace in Account after acceptance. Reopening the invitation consumes no additional seat. |
| Open the review queue | Page `/workspaces/{workspace_id}/reviews` and browser `GET /api/bff/workspaces/{workspace_id}/review-queue` use `GET /plans?status=pending&cursor=…`. FastAPI returns a bounded page, the total for that filter and the next cursor. | The count opens the same filtered list. Reload restores the workspace and filter from the URL. The list includes enough summary data to render without fetching each plan. |
| Submit dated evidence | `POST /plans` accepts the plan and immutable evidence edition IDs. FastAPI resolves the submitting owner or analyst from the session and validates that the workspace may use each edition. | A successful submission returns a plan ID and timestamp. The reviewer can open it in a separate session. |
| Inspect and decide | `GET /plans/{plan_id}` returns the evidence editions, timeline and actions available to the caller. `POST /plans/{plan_id}/decisions` accepts an outcome and reason from an active reviewer other than the submitter. | FastAPI commits the decision and audit event together. Both people see the same actor, reason, evidence and time after reload. The plan leaves the pending queue. |

FastAPI must check active membership and role before serving workspace data or accepting a plan or decision. That check covers filtered counts and direct links as well as lists. Site access controls navigation. The active membership grants workspace permissions, including read-only access for a viewer. Apply the configured frontend-origin check to cookie-authenticated writes. Keep the legacy bearer endpoints available to existing clients and hold records with unknown ownership out of tenant results. [Role and migration rules](multi-tenant-database.md) · [Frontend workflow contracts](ui-frontend-business-model-review.md#contracts-for-the-internal-pilot)

### Failure handling and data freshness

- **Writes.** Generate an `Idempotency-Key` per user action and reuse it if the response is lost. FastAPI stores the workspace, actor, operation, key, request hash and result in the write transaction. An identical retry returns the saved result. A changed payload or competing decision returns 409. Refresh the plan and queue before offering another action. [Review transaction](multi-tenant-database.md#keys-and-the-review-transaction)
- **Reads.** Return `Cache-Control: private, no-store` on personalized pages and private API responses, including errors. Cancel pending reads when the workspace changes and discard late responses for the previous workspace. Cache public market responses separately where data rights permit. Preserve each quote’s source and observation time when a feed is delayed. [Market price handler](../../frontend/app/api/market/prices/route.ts) · [Data rights](../DATA_SOURCE_REGISTRY.md)
- **Errors and diagnostics.** Preserve the HTTP status and a typed error code through Next.js. A 401 resumes login at an allowed internal destination. A 403 explains a role restriction, a 404 reports an unavailable record, and a 422 identifies invalid fields. Give upstream reads a deadline and show a retry state for a timeout or 5xx. An empty queue means a successful read with zero results. Carry one request ID through Vercel and FastAPI and record route, status and duration. Exclude credentials and evidence contents from logs.

### Delivery and release checks

1. **Establish the contract.** Publish request and response models in FastAPI’s OpenAPI schema. Check the TypeScript adapter against them in CI. Cover cookies through the rewrite, expired sessions, backend timeouts and private cache headers. Use the local test account for development smoke tests and separate Google test identities for the analyst and reviewer journey. [Integration workflow](../../.github/workflows/integration.yml)
2. **Run the SQLite pilot.** Deliver workspace invitations, then queue reads, submission and decision writes on the single-worker PythonAnywhere profile. In Chromium, complete a decision in two sessions and reload both. Exercise workspace switching during an in-flight read, revoked membership, a foreign workspace URL, duplicate submissions and competing decisions. Confirm one decision and one audit event in storage. [Pilot action plan](action-plan-47f98e7.md) · [Database release checks](multi-tenant-database.md#release-evidence)
3. **Release by workspace.** Deploy the additive FastAPI contracts first, then point a Vercel preview at a matching test API and database. Enable the private workflow for the internal pilot. Measure queue latency, failed writes and decision conflicts by route, and use request IDs to investigate individual failures. If reconciliation fails, disable new pilot writes and preserve committed records for inspection. Before admitting independent paying teams, verify PostgreSQL row-level security, a restored decision history and data rights for each paid view. Schedule exports and replay jobs separately from interactive requests in their later milestones. [Deployment profile](../pythonanywhere/deployment.md) · [Tenant architecture](multi-tenant-database.md)

## Pilot decision

Recruit three design-partner teams through direct outreach to research leads. Ask each to bring one recent research decision and reconstruct it in the workspace with a colleague. Measure activation as the first evidence-backed plan decided by a second member within seven days. Record time from submission to decision, teams returning in the following week, and paid commitments at the quoted price. Count only real team activity in these measures.

A proposed signal to continue is two of three teams completing a second review in a later week and agreeing to pay for the following month, with positive projected contribution at observed usage. If teams complete the first review but do not return, interview the analyst and reviewer separately before adding modules. The product lead owns the pricing decision. Engineering owns the isolation, recovery and audit evidence for external onboarding. [Multi-tenant database architecture](multi-tenant-database.md)
