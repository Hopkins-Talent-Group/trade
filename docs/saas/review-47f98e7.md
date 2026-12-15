# Review report: commit 47f98e7

**Commit:** `47f98e7` — Document the SaaS pilot and multi-tenant database architecture
**Author:** abstract⁷ <vitrixlabph@gmail.com>
**Date:** Fri Dec 4 22:16:32 2026 +0800
**Branch:** `docs/saas-workspace-plan` (pushed to `origin`)
**Status on 4 December 2026.** Downstream PR #9 is open from `vitrixLab:docs/saas-workspace-plan` at `47f98e7` into `Hopkins-Talent-Group/trade:main` at `728f1e4`. The local checkout used for this review is on `feat/vercel-pythonanywhere-routing` at `ca43742`. [Downstream PR #9](https://github.com/Hopkins-Talent-Group/trade/pull/9)
**Change type:** Documentation only — 2 new files, 176 insertions, 0 deletions.

## Files added

| File | Lines | Purpose |
|------|-------|---------|
| `docs/saas/multi-tenant-database.md` | 136 | Multi-tenant database architecture: schema, RLS, migration, cutover, release evidence |
| `docs/saas/plan.md` | 40 | Trade SaaS plan: product, packaging, pricing experiment, modules, pilot decision |

## Summary

This commit proposes a multi-tenant SaaS architecture for Trade. A **workspace is the tenant**, and every private business row carries a required `workspace_id`. Each workspace assigns its own owner, analyst, reviewer and viewer roles. The design targets SQLite for the internal pilot and PostgreSQL with row-level security (RLS) for production.

The SaaS plan proposes a four-week design-partner pilot. To test willingness to pay, teams receive a quote of **USD 49 per workspace for three active seats for the following month**. [Pricing experiment](plan.md#product-and-packaging)

## Strengths

- **Tenant isolation is explicit and consistent.** Every private table is scoped by `workspace_id`; reads require explicit tenant filters; access is revalidated at export/run start and download time.
- **Correct HTTP semantics.** 401 missing auth, 404 inaccessible workspace/record, 403 active member lacking permission; external IDs, error details, and aggregate counts must not leak across workspaces.
- **Decision constraints.** The primary key `(workspace_id, plan_id)` on `plan_decisions` permits at most one terminal decision per plan. Its composite foreign key to `transaction_plans` binds the decision to the original workspace, plan and submitter. The check `reviewer_id <> submitted_by` prevents self-review. [Schema](multi-tenant-database.md#keys-and-the-review-transaction)
- **PostgreSQL RLS.** The example lets an authenticated user look up their own memberships before choosing a workspace. The plan policy requires both the selected workspace and active membership. It uses transaction-local context, forced RLS and a non-owner runtime role without `BYPASSRLS`. [Database enforcement](multi-tenant-database.md#database-enforcement)
- **Release-evidence table is testable.** Concrete acceptance criteria: two-workspace isolation, racing reviewers / exactly one terminal decision, connection reuse after commit/rollback, last-seat concurrency, billing replay idempotency, migration idempotency, and scoped exports.

## Verification of pinned source links

Both documents cite `vitrixLab/trade` at `ab6fc14`, the tip of that repository’s `main` branch on 4 December 2026. The commit was absent from the local checkout’s fetched history, so the review checked GitHub directly. All **12 references** point to files in the commit tree. Each of the **10 distinct file URLs** returned HTTP 200. [Reviewed Trade commit](https://github.com/vitrixLab/trade/commit/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5)

| File | Line | Reference |
|------|------|-----------|
| `docs/saas/multi-tenant-database.md` | 7 | "At the reviewed Trade revision (`ab6fc14`)" + 3 blob links |
| `docs/saas/multi-tenant-database.md` | 85 | Blob links to `transaction_plans.py` and `review-workspace.tsx` |
| `docs/saas/multi-tenant-database.md` | 136 | Blob link to `.github/workflows/integration.yml` |
| `docs/saas/plan.md` | 11 | Blob link to `spot-prices.tsx` |
| `docs/saas/plan.md` | 20 | Blob links to `futures-simulation.md`, `DIRECTIVE-002.md` |
| `docs/saas/plan.md` | 34 | "At the reviewed Trade revision (`ab6fc14`)" + 3 blob links |

Keep the links pinned to `ab6fc14`. Two of the cited files are absent from the local feature revision `ca43742`, and five are absent from the documentation branch tip `47f98e7`.

## Design observations (not blockers)

- With `PRIMARY KEY (workspace_id, plan_id)` on `plan_decisions` and "a revision is a new plan", a revised plan starts with a clean decision slate — consistent with the doc.
- `PRAGMA foreign_keys = ON` must be set per SQLAlchemy connection; the doc correctly notes asserting this in CI.
- The PostgreSQL claim "`USING` applies to new rows when `WITH CHECK` is omitted in an `ALL` policy" is correct per PostgreSQL semantics.
- No code changes are introduced; this is a proposal document only.

## Verdict

**Ready to merge as a design proposal.** The schema, RLS policies, isolation tests and pilot workflows are implementation work for subsequent changes.
