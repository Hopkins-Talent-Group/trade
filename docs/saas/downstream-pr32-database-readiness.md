# Downstream synchronization: upstream PR #32 database readiness

**Date:** 11 December 2026  
**Downstream repository:** [Hopkins-Talent-Group/trade](https://github.com/Hopkins-Talent-Group/trade)  
**Downstream base:** `main`  
**Upstream planning PR:** [vitrixLab/trade#32](https://github.com/vitrixLab/trade/pull/32)  
**Upstream reviewed commit:** `61cd63ce2a73a0918e196ee95c563b8f90b95e35`  
**Related upstream implementation PRs:** [#24](https://github.com/vitrixLab/trade/pull/24) and [#31](https://github.com/vitrixLab/trade/pull/31)

## Purpose

Record the downstream impact of upstream PR #32, which documents multi-tenancy database readiness and the evidence required before independent customer workspaces can be enabled.

This is a documentation and coordination sync. It does not port the upstream FastAPI/Next.js SaaS application, implement PostgreSQL multi-tenancy in this downstream repository, or authorize a production deployment.

## Upstream PR #32 contents

The upstream PR adds and updates three documents:

- [Researched findings](https://github.com/vitrixLab/trade/blob/61cd63ce2a73a0918e196ee95c563b8f90b95e35/docs/database/multitenancy/researched-findings.md)
- [Database readiness report](https://github.com/vitrixLab/trade/blob/61cd63ce2a73a0918e196ee95c563b8f90b95e35/docs/database/multitenancy/database-readiness.md)
- [Integration plan](https://github.com/vitrixLab/trade/blob/61cd63ce2a73a0918e196ee95c563b8f90b95e35/docs/database/multitenancy/integration-plan.md)

The research distinguishes repository evidence, external technical requirements, and recommendations/pending evidence. Its central conclusion is that the reviewed implementation may support a conditional single-workspace internal pilot after P1 verification, but it does not establish PostgreSQL-enforced tenant isolation or authorize independent customer onboarding.

## Key findings and release gates

1. **Evidence boundary:** The readiness report records 60 backend tests on local SQLite. The inspected CI backend job also uses temporary SQLite. These results do not prove PostgreSQL behavior, RLS enforcement, production database identity, or recovery readiness.
2. **Upstream implementation dependency:** PR #31 is based on PR #24's authentication/backend-hardening branch. Preserve the order: integrate PR #24 first, then PR #31 (or perform an equivalent reviewed rebase after #24 lands).
3. **Deployment is separate from packaging:** PR #31's CI runs #142 and #143 completed successfully, including backend/SQLite and packaging jobs. GitHub published a backend artifact. Archive contents, independent checksum validation, installation, PythonAnywhere reload, and live worker/database identity remain separate verification tasks.
4. **P1 internal pilot:** Reconcile the live worker and initializer database targets, deploy only an approved verified package, confirm the running revision and schema, and measure the reported SQLite write contention before enabling a controlled single-workspace pilot.
5. **P2 PostgreSQL isolation:** Add versioned migrations, separate migration-owner and non-owner runtime roles, RLS policies for every private table, transaction-local tenant context, and cross-workspace tests as the actual runtime role. Test missing context and pooled connection reuse after commit and rollback.
6. **P3 workflow integrity:** Prove concurrency-safe invitation/membership changes, reviewer revocation versus decisions, idempotent submissions, ownership constraints, and attributable audit events.
7. **P4 migration and recovery:** Reconcile historical ownership, quarantine ambiguous records, and rehearse migration, export, backup restore, cutover, and rollback including post-cutover writes.
8. **P5 customer onboarding:** Requires a separate release decision after P2–P4 evidence is complete and approved. Merging planning documentation is not release authorization.

## Downstream repository applicability

Downstream `main` is a trading/research-engine repository and does not currently contain the upstream SaaS account/auth application and PythonAnywhere backend. The existing downstream synchronization work tracks upstream implementation separately; see [downstream PR #21](https://github.com/Hopkins-Talent-Group/trade/pull/21) for the related PR #31 onboarding sync and [downstream PR #17](https://github.com/Hopkins-Talent-Group/trade/pull/17) for the broader upstream-main synchronization.

For that reason, this PR records the database-readiness decision and links to the authoritative upstream documents rather than copying backend implementation files or presenting the downstream tree as a deployed SaaS service. The upstream architecture and source baseline are authoritative for implementation details.

## Required downstream coordination

1. Track upstream PR #32 as the authoritative readiness/release-gate document.
2. Preserve the PR #24 → PR #31 dependency when reviewing upstream implementation and packaging changes.
3. Keep PostgreSQL tenant isolation, workflow concurrency, and migration/recovery as separate acceptance gates; do not infer them from SQLite tests or a successful ZIP build.
4. Do not deploy, reload a production worker, change OAuth settings, or alter production data as part of this documentation sync.
5. When upstream PR #32 and its implementation dependencies are merged or materially changed, update downstream tracking with final commit references and the evidence actually collected.

## Acceptance / non-claims

- [x] Downstream repository layout and existing synchronization approach reviewed.
- [x] Upstream PR #32 and reviewed commit recorded.
- [x] Upstream researched findings, readiness report, and integration plan linked.
- [x] PR #24 → PR #31 dependency and CI/package evidence boundary recorded.
- [x] P1–P5 phases and the customer-onboarding restriction summarized.
- [ ] Upstream PR #32 merged and final merge commit recorded.
- [ ] Upstream PR #24 and PR #31 merged in the required order.
- [ ] PostgreSQL CI/staging RLS and runtime-role isolation evidence accepted.
- [ ] Workflow concurrency and migration/recovery gates completed.
- [ ] Separate release decision authorizes independent customer onboarding.

This PR is a downstream documentation/coordination sync only. It does not claim that PostgreSQL tenant isolation is implemented, that production deployment or recovery has been verified, or that customer onboarding is authorized.
