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

## Pilot decision

Recruit three design-partner teams through direct outreach to research leads. Ask each to bring one recent research decision and reconstruct it in the workspace with a colleague. Measure activation as the first evidence-backed plan decided by a second member within seven days. Record time from submission to decision, teams returning in the following week, and paid commitments at the quoted price. Count only real team activity in these measures.

A proposed signal to continue is two of three teams completing a second review in a later week and agreeing to pay for the following month, with positive projected contribution at observed usage. If teams complete the first review but do not return, interview the analyst and reviewer separately before adding modules. The product lead owns the pricing decision. Engineering owns the isolation, recovery and audit evidence for external onboarding. [Multi-tenant database architecture](multi-tenant-database.md)
