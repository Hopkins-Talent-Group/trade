# Multi-tenancy database readiness

[Integration plan](integration-plan.md) · [System architecture](../../../ARCHITECTURE.md) · [Data and tenant-isolation inventory](../data-architecture.md)

**Verdict.** The database supports a controlled, single-workspace internal pilot of plan and evidence review, subject to verifying the deployed database and resolving the reported SQLite write contention. Hold onboarding of independent customer workspaces and keep customer data out of the legacy research routes. The main gaps are database-enforced row isolation, tenant ownership for legacy research, and a tested production migration and restore. [Proposed architecture][design] · [SQLite incident report][incident]

**Review scope.** `vitrixLab/trade` on `main` at `dae07d3f2844b0b4db8aab67d23821a336d6420e`. This review covers schema, authentication and authorization, persistence, migration, and operational evidence. I reviewed repository code and deployment documentation and ran the full backend suite against disposable local SQLite databases. PostgreSQL behavior, the deployed database and schema, live Google sign-in, and the live frontend were outside runtime verification. [Reviewed revision][revision]

## What is in place

| Area | Current behavior |
| --- | --- |
| Workspace identity and access | Verified Google subjects map to internal users. Browser sessions are stored as digests with expiry. Workspaces and users are linked by a membership keyed on `(workspace_id, user_id)`. Workspace routes resolve active membership for the requested workspace and check roles for writes. Account listings filter to the caller's active memberships. Authenticated workspace responses and the frontend review fetch use `no-store`. [Account schema][accounts] · [Account routes][account] · [Membership check][membership] · [Cache headers][main] · [Frontend fetch][frontend] |
| Review integrity | Composite foreign keys bind a plan to its submitting member, a citation to a same-workspace plan and evidence edition, and a decision to the original plan submitter and a same-workspace reviewer. The decision constraints enforce one decision per plan, a different reviewer, an allowed outcome, and a nonblank reason. The service commits each decision with its audit record and status update. The SQLite application engine enables foreign keys on each connection. [Plan schema][plan-schema] · [Decision transaction][decision] · [Database engine][engine] |
| SQLite upgrades | The PythonAnywhere initializer creates and repairs tables in an explicit transaction with a final foreign-key check. It reconstructs older evidence links, preserves unresolved citations as workspace-scoped placeholders, and quarantines certain invalid historical decisions. The tests cover populated upgrades, repeat runs, and rollback on integrity failures. This upgrades the existing workspace schema and leaves `research_records` in its legacy shape. [Citation migration][citations] · [Decision quarantine][quarantine] · [SQLite initializer][initializer] · [Migration tests][migration-tests] |
| Shared and illustrative data | Market collection publishes a shared snapshot. Positions, orders, and transactions currently return seeded illustrative data from process-wide stores. Keep those endpoints and the shared market snapshot distinct from any future customer-owned portfolio data. [Market endpoint][market] · [Positions][positions] · [Orders][orders] · [Transactions][transactions] |

## Release findings

### Blocker 1. Private rows have no database-enforced read boundary

Workspace plan access relies on FastAPI membership checks and query predicates. The checked-in database session has no transaction-local user or workspace context, and the repository contains no PostgreSQL row-level security (RLS) migrations or role grants. The PostgreSQL URL in the generic configuration is a connection default. PythonAnywhere's initializer uses SQLite-specific SQL and its web requirements omit the PostgreSQL driver. The current schema's foreign keys protect specific relationships. The database still needs a policy that restricts which rows each runtime transaction can read or write. [Database engine][engine] · [Database default][config] · [PythonAnywhere requirements][pa-requirements] · [SQLite initializer][initializer] · [Proposed PostgreSQL policies][pg-design]

**Release requirement.** Ship versioned PostgreSQL migrations with separate migration-owner and non-owner runtime roles. Set transaction-local user context, resolve active membership, then set workspace context for private operations. Enforce RLS on private tables with fail-closed behavior when context is absent, and give authentication and invitation acceptance narrowly scoped access paths. Verify isolation as the actual runtime role, including on pooled connections reused after commit and rollback.

### Blocker 2. Legacy research writes have no workspace owner

AI memos, signals, summaries, chat turns and legacy transaction-plan submissions still write to `research_records`. That table stores a bearer subject, an optional conversation ID, and a payload without a workspace association. Its routes are mounted alongside the workspace routes and authorize a global researcher/admin role. Legacy chat accepts a caller-supplied conversation ID and stores it with the turn. These paths do not establish tenant ownership for later retrieval, export, or deletion. The reviewed routes establish a persistence and ownership gap. [Route registration][router] · [Bearer authorization][bearer] · [Research storage][research] · [AI routes][ai] · [Legacy plan route][legacy-plans]

**Release requirement.** Require a verified workspace context for private writes, or restrict the legacy writers to an isolated internal deployment. For historical data, map records and conversation groups using independent ownership evidence, hold ambiguous data under restricted access, and reconcile counts and payload fingerprints by workspace and record kind before cutover. Keep customer uploads and replay artifacts behind the same ownership rules if those features are offered. [Ownership and cutover design][cutover] · [Replay worker][replay]

### High 3. Invitation and approval transactions need explicit concurrency guarantees

Invitation acceptance checks the session, recipient email, expiry, and unused status. The membership insert catches an integrity error and immediately queries the same transaction without a savepoint or rollback. PostgreSQL would abort that transaction after the error. The response also uses the invitation role even when it finds an already-active membership, and the update that marks the invitation consumed does not recheck unused status. For decisions, the role and active membership check precedes the write without locking the membership row. The decision foreign key verifies membership exists and does not check its current role or status. [Invitation acceptance][invite] · [Membership check][membership] · [Decision transaction][decision] · [Decision constraints][decision-schema]

**Release requirement.** Atomically consume invitations and insert or resolve memberships, return the persisted role, and define what happens for duplicate acceptance and inactive membership. Serialize decisions against reviewer role changes or revocation and preserve historical attribution. Where paid seat limits apply, enforce allocation inside the membership transaction. [Membership and seat design][cutover]

### High 4. Simultaneous submissions can fail instead of replaying

Plan submission looks up the idempotency key before inserting the plan and key. A unique constraint prevents duplicate keys by workspace, actor, and operation. If concurrent requests both miss the lookup, the handler rolls the losing transaction back and re-raises the integrity error. The existing sequential retry tests cover saved results but do not establish the expected response to a simultaneous duplicate. [Idempotency schema][idempotency-schema] · [Submission transaction][submission] · [Retry tests][retry-tests]

**Release requirement.** Handle the unique-key race as part of the transaction design. Simultaneous identical submissions should resolve to one plan and one audit event, and a conflicting request should return a deterministic conflict. Validate key length against the storage contract.

### High 5. Tenant integrity and audit coverage are incomplete

Several workspace-owned tables carry `workspace_id` without a workspace or membership foreign key, including evidence editions, invitations, audit events, and idempotency keys. `plan_evidence` has composite foreign keys and relies on application deduplication for association uniqueness. Audit records are written for plan submission and decision, with no corresponding writes in the reviewed invitation acceptance, invitation creation, and evidence creation handlers. The filtered queue uses a decision subquery keyed only on `plan_id`. Current globally unique plan IDs and the decision foreign key preserve the match today. To support the design's workspace-local IDs, the queue filter and counts must correlate on both workspace and plan IDs. [Workspace tables][plan-schema] · [Invitation handlers][invite-handlers] · [Audit helper][audit] · [Evidence handler][evidence] · [Queue query][queue] · [Design acceptance cases][design-tests]

**Release requirement.** Define database ownership foreign keys and deletion behavior for every private table, add citation association uniqueness, and use workspace-aware joins and subqueries. Choose and document the plan ID contract before importing data. Add append-only audit permissions and auditable membership changes, with retained actor attribution when a member leaves.

### High 6. Production migration, recovery, and readiness remain unverified

The repository records a SQLite lock failure in the Google challenge write and reports different database drivers in an interactive shell and the failing worker. The bundled SQLite timeout can absorb short lock waits. The worker and initializer still need to be shown to target the same intended database. Both health routes report application status without validating connectivity or schema revision. The SQLite recovery runbook documents a consistent backup and integrity checks. This review found no executed PostgreSQL cutover or restore rehearsal. [SQLite lock report][incident] · [Database engine][engine] · [Health endpoint][health] · [Liveness endpoint][main] · [SQLite recovery runbook][recovery]

**Release requirement.** Verify the effective database and schema version from the running service and migration process using redacted diagnostics. Add a readiness check for connectivity and schema compatibility. Rehearse import, reconciliation, rollback, and recovery on restored data. Capture availability and restore targets, lock and conflict rates, and PostgreSQL capacity under concurrent sign-in and review traffic.

## Verification and release gates

**Executed — local SQLite only.** The repository's backend integration command, `python -m unittest discover -s tests -v`, passed all **60 tests** using Python 3.12 and the backend CI dependency file (`backend/requirements.txt`). The suite used local SQLite only. It covers account setup, role checks, rejection of foreign evidence, competing reviewer decisions, sequential retry behavior, and SQLite migration integrity. The workspace tests typically inject their own SQLite engine and enable foreign keys explicitly in the constraint test. The configured browser team-workspace test exercises the demo flow. [CI workflow][ci] · [Workspace test setup][workspace-tests] · [Foreign-key test][fk-test] · [Browser demo test][browser-tests]

| Evidence class | Status at this review | What it establishes |
| --- | --- | --- |
| Repository/source verification | Reviewed at `dae07d3f2844b0b4db8aab67d23821a336d6420e`. | Inspected schema, routes, authorization, persistence, migration code, deployment configuration, and workflow definitions. |
| Local backend integration | **60 tests passed on local SQLite.** | Regression evidence for the tested SQLite configuration only. Not PostgreSQL or production acceptance. |
| CI workflow configuration | Backend job explicitly sets a temporary SQLite `DATABASE_URL`. | The workflow definition describes SQLite test execution; it does not prove a particular CI run succeeded. |
| PostgreSQL CI/staging | **Not verified.** | No PostgreSQL RLS or runtime-role test result was part of this review. |
| Production operations | **Not verified.** | No independent live worker/database identity, production schema, deployment, or restore evidence was collected. |

The 60-test result must not be presented as evidence of PostgreSQL tenant isolation or production database readiness. See the [researched findings](researched-findings.md) for source classification and external technical references.

| Gate | Evidence required to clear it |
| --- | --- |
| Tenant isolation | Run as the PostgreSQL runtime role. With two workspaces and users with distinct or overlapping memberships, prove scoped lists, totals, reads, writes, evidence associations and audit visibility. Verify that missing or stale database context denies private access and that pooled sessions clear context after commit and rollback. Add a two-user signed-in browser journey for the real review route. |
| Workflow concurrency | Verify simultaneous invitation acceptance, plan submission with the same key, reviewer revocation during a pending decision, and competing approvals. Assert persisted role, one terminal decision and its audit event, deterministic retry responses, and last-seat allocation when seats are sold. |
| Migration and recovery | Restore a representative SQLite snapshot in isolation, review ownership mappings and held records, compare row counts and fingerprints, and verify foreign keys and reconstructed citations. Run the production PostgreSQL migrations from a clean database and against an upgrade fixture. Rehearse cutover and a rollback that accounts for new writes. Verify a PostgreSQL restore and workspace-scoped export before opening customer access. |

[Repository acceptance criteria][design-tests]

[revision]: https://github.com/vitrixLab/trade/commit/dae07d3f2844b0b4db8aab67d23821a336d6420e
[design]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/saas/multi-tenant-database.md#L1-L15
[incident]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md#L8-L29
[accounts]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/accounts.py#L7-L38
[account]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/account.py#L73-L198
[membership]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L47-L87
[main]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/main.py#L45-L60
[frontend]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/frontend/app/workspaces/%5Bworkspace_id%5D/reviews/page.tsx#L32-L69
[plan-schema]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/plans.py#L29-L162
[decision]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L770-L884
[engine]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/session.py#L10-L39
[citations]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/pa_site.py#L177-L222
[quarantine]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/pa_site.py#L98-L137
[initializer]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/pa_site.py#L350-L450
[migration-tests]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/tests/test_deployment.py#L161-L354
[market]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/market.py#L11-L20
[positions]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/positions.py#L13-L57
[orders]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/orders.py#L14-L73
[transactions]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/transactions.py#L15-L84
[config]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/core/config.py#L29-L32
[pa-requirements]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/requirements-pythonanywhere.txt#L1-L9
[pg-design]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/saas/multi-tenant-database.md#L93-L119
[router]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/router.py#L17-L27
[bearer]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/core/security.py#L15-L55
[research]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/research.py#L10-L41
[ai]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/ai_research.py#L42-L246
[legacy-plans]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/transaction_plans.py#L23-L64
[cutover]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/saas/multi-tenant-database.md#L121-L124
[replay]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/tasks/ai_tasks.py#L36-L59
[invite]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L370-L437
[decision-schema]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/plans.py#L110-L132
[idempotency-schema]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/plans.py#L135-L150
[submission]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L589-L681
[retry-tests]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/tests/test_workspace_plans.py#L470-L530
[invite-handlers]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L328-L437
[audit]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L283-L299
[evidence]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L894-L941
[queue]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/workspace_plans.py#L440-L519
[design-tests]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/saas/multi-tenant-database.md#L126-L136
[health]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/api/v1/endpoints/health.py#L8-L15
[recovery]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/google/GOOGLE_SIGN_IN_RECOVERY_RUNBOOK.md#L96-L130
[ci]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/.github/workflows/integration.yml#L32-L79
[workspace-tests]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/tests/test_workspace_plans.py#L42-L65
[fk-test]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/tests/test_workspace_plans.py#L868-L886
[browser-tests]: https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/frontend/e2e/team-workspace.spec.ts#L1-L37
