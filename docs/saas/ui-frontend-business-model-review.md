# UI, frontend and business model integration review

**5 December 2026.** The first frontend milestone is a shared research decision. An analyst submits a plan with dated evidence. A different, signed-in reviewer records an outcome and reason. Both people can return to the same decision history. The SaaS proposal defines this behavior well enough to specify the missing API operations and build one end-to-end pilot journey. [Pilot action plan](action-plan-47f98e7.md) · [SaaS delivery order](plan.md#modules-and-delivery-order)

## Current frontend and API

At the reviewed Trade revision, `/approvals` displays an illustrative record. “Mark as reviewed” saves a personal marker in the browser. The frontend API client can submit a transaction plan, and FastAPI stores it with the authenticated submitter and a status of `submitted`. The existing Chromium test covers the personal marker across a reload. The team workflow will need its own persisted decision and two signed-in sessions. [Approval fixture](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/lib/review-records.ts#L17) · [Submission handler](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/api/v1/endpoints/transaction_plans.py#L23) · [Browser test](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/e2e/workspace.spec.ts#L12)

Next.js already forwards same-origin `/api/v1/:path*` requests to FastAPI. The architecture specifies `Cache-Control: private, no-store` for private responses and permits separate caching for explicitly shared market data. Verify the private header through the existing proxy, including on errors. On logout or workspace switch, clear private data and prevent an outstanding request for the previous workspace from repopulating the screen. [Next.js rewrite](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/next.config.js#L17) · [Workspace boundaries](multi-tenant-database.md#request-and-role-boundaries)

## Contracts for the internal pilot

| User action | Frontend and API behavior to specify |
| --- | --- |
| Sign in and select a workspace | Define sign-in, session expiry, renewal and logout. Show available memberships, carry the selected workspace in the scoped route and restore it on reload after FastAPI confirms active membership. Workspace owners need an invitation flow so a second person can participate. |
| Submit a plan | An analyst attaches a dated evidence edition and submits it. FastAPI derives the submitter from the session, validates membership and role, and returns the saved plan ID. Display the submission in the workspace’s pending queue. |
| Open a queue or plan | Add workspace-scoped reads for the filtered list and count, plan detail, evidence and decision history. A pending count opens a URL with the same filter. Show separate loading, empty, expired-session and unavailable states. |
| Record a decision | The reviewer chooses approve or reject and gives a reason. FastAPI derives the actor from the authenticated session, checks their active reviewer role and enforces a different actor from the stored submitter. In one transaction it writes the decision and audit event against the submitted evidence edition. The UI displays the returned actor, outcome, reason and timestamp. |

The API client currently throws a generic error without a structured HTTP status. Preserve the status so the UI can offer sign-in on 401, explain unavailable actions on 403, and show a neutral unavailable-record state on 404. Reuse the same idempotency key when retrying a decision. If a competing decision wins, handle 409 by loading the recorded decision and refreshing the queue. [API client](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/lib/api.ts#L19) · [Decision and retry rules](multi-tenant-database.md#keys-and-the-review-transaction)

**Acceptance test.** In separate Chromium sessions, have an analyst submit dated evidence and a reviewer decide it. After reload, both people see the same evidence edition, decision and history, and the plan has left the pending queue. Verify that a member of a second workspace cannot list, retrieve or decide the first workspace’s plan. Cover self-review, revoked membership, identical retries and concurrent decisions in the API tests. [Release evidence](multi-tenant-database.md#release-evidence)

## Business model and UI priorities

| Offer or stage | Frontend scope |
| --- | --- |
| Public demo | Use a synthetic observation, sample plan and review timeline. Preserve the existing gold, US stocks and crypto order and ticker pause controls. |
| Design-partner workspace | Start with manual invoicing and dated entitlement grants. Show the owner active members, seats used and available capacity. FastAPI enforces access, seat limits and data rights before returning records or exports. The UI explains unavailable actions. For paid team onboarding, add a workspace-scoped export request and authorized download. |
| Later commercial features | When manual billing warrants automation, choose a checkout provider and update the same grants from verified billing events. Validate demand and cost per successful paper run before choosing a run allowance or designing its usage display. |

The four-week design-partner pilot tests whether research leads will pay for collaboration and decision history. Quote **USD 49 per workspace for three active seats for the month after the pilot**. Measure the first decision by a second member within seven days. The proposed signal to continue is two of three teams completing a second review in a later week and agreeing to pay, with positive projected contribution at observed usage. [Pricing experiment](plan.md#product-and-packaging) · [Pilot decision criteria](plan.md#pilot-decision)

## Review status

The SaaS plan and database architecture were the two files added in `47f98e7`. At the time of this review, downstream PR #9 at `ef360be` contained those two documents, the corrected review report and the action plan. The PR was open for maintainer review with no recorded approval. The implementation references remain pinned to `vitrixLab/trade@ab6fc14`, which resolves locally and on GitHub. [Source verification](review-47f98e7.md#verification-of-pinned-source-links) · [Downstream PR #9](https://github.com/Hopkins-Talent-Group/trade/pull/9)
