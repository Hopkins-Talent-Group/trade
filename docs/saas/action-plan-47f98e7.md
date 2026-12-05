# SaaS preparation and pilot action plan

## Documentation decision

**Ready for maintainer review as a design proposal.** On 5 December 2026, downstream PR #9 was open at `0045dde`, targeting `Hopkins-Talent-Group/trade:main`. Its four files are the SaaS plan, database architecture, corrected review report and this action plan. The PR description still lists three documents. Update its file summary when preparing the merge. [Downstream PR #9](https://github.com/Hopkins-Talent-Group/trade/pull/9)

Keep the source links pinned to `vitrixLab/trade@ab6fc14`. Verification is complete. The two proposal documents contain 12 references to 10 distinct files, and all 10 file URLs returned HTTP 200. [Verification record](review-47f98e7.md#verification-of-pinned-source-links)

## Establish the implementation baseline

**Verified on the source repository.** The integration run on `vitrixLab/trade:main` at `ab6fc14` passed all three jobs covering the C++ engine and Python replay, the Python API and USGOLD simulator, and the TypeScript frontend with FastAPI in Chromium. [GitHub Actions run 47348491519](https://github.com/vitrixLab/trade/actions/runs/47348491519)

**Pending downstream.** PR #6 carries the research store (`backend/app/db/research.py`) and integration workflow (`.github/workflows/integration.yml`) from `ab6fc14` into `Hopkins-Talent-Group/trade:main`. Both files are absent at the downstream tip `728f1e4`. After PR #6 lands, engineering should record the resulting downstream commit and the successful integration run on that commit, then branch the SQLite pilot from it. Maintainers can review the documentation in PR #9 independently. [PR #6 file changes](https://github.com/Hopkins-Talent-Group/trade/pull/6/files)

## First milestone — one decision shared by two people

**Engineering and QA.** Deliver the review workflow in the internal SQLite pilot. The owner creates a workspace and invites a reviewer. An analyst submits a plan with a dated evidence edition. A different member approves or rejects it with a reason. FastAPI checks active workspace membership and role, then writes the decision and its audit event in one transaction. Enable SQLite foreign keys on every connection and serialize decision writes before checking state. [Decision schema](multi-tenant-database.md#keys-and-the-review-transaction) · [Database enforcement](multi-tenant-database.md#database-enforcement)

| Acceptance test | Passing result |
| --- | --- |
| Open the plan as analyst and reviewer in separate signed-in browser sessions. Submit, decide, and reload both sessions. | Both people see the same evidence edition, reviewer, reason, timestamp and outcome. The pending queue updates. |
| Retry the successful request, then have two eligible reviewers race on a fresh plan. | The retry returns the original result. The race produces exactly one terminal decision and one corresponding audit event. |
| Attempt a decision as the submitter, a viewer and a revoked reviewer. Use a second synthetic workspace to check lists and direct reads and writes. | Disallowed decisions create no rows. A member of the second workspace cannot see or change the first workspace’s private record, even when both workspaces use the same plan ID. |

Capture these results in SQLite integration tests and a Chromium journey. [Release evidence](multi-tenant-database.md#release-evidence)

## External pilot and later modules

| Stage and owner | Action and completion evidence |
| --- | --- |
| External pilot readiness — engineering | Enable PostgreSQL row-level security on private tables and test with the runtime database role, including pooled connection reuse. Rehearse migration, restore and workspace-scoped export. Reconcile legacy records and hold ambiguous ownership for review. Verify seat limits under concurrent invitations. [Migration and recovery](multi-tenant-database.md#billing-migration-and-recovery) |
| Four-week design-partner pilot — product lead | Recruit three teams, confirm rights for the evidence they will use, and start with manual invoicing and dated entitlements. Measure the first decision by a second member within seven days and repeat reviews in later weeks. Quote **USD 49 per workspace for three active seats for the month after the pilot** and record which teams agree to continue at that price. [Pricing experiment](plan.md#product-and-packaging) |
| Pilot decision — product lead | Evaluate whether at least two of three teams complete a second review in a later week and agree to pay for the following month, with positive projected contribution at observed usage. Use that evidence to decide whether to expand. [Pilot decision criteria](plan.md#pilot-decision) |
| Later modules — product and engineering | After validation, add private portfolio snapshots and reproducible paper runs with versioned inputs, fees and tenant-owned results. Introduce automated checkout when needed, with verified, deduplicated billing events updating the same entitlements used for manual invoicing. [Module delivery order](plan.md#modules-and-delivery-order) |
