# Multi-tenancy database integration plan

This plan follows the [database readiness report](database-readiness.md) and the [researched findings](researched-findings.md), which reviewed `main` at `dae07d3`. The report records 60 passing backend tests on local SQLite only. The checked-in integration workflow also configures its backend job to use a temporary SQLite database. Neither result establishes PostgreSQL behavior or live deployment readiness.

Run the single-workspace internal pilot only after confirming the deployed database and resolving the reported SQLite write contention. Start onboarding independent customer workspaces only after PostgreSQL tenant isolation, workflow concurrency, and migration and recovery pass the gates below.

## 0. Agree on scope and evidence

- Inventory private tables and the paths that access them, including API reads and writes, background and scheduled jobs, exports, administrative paths, and legacy writers. Record each path's owner and how it derives and enforces workspace ownership. Separate shared market data and illustrative fixtures from private records in the inventory.
- Record the expected deployment revision and authoritative database, flag assumptions for P1 verification, and agree on phase owners, acceptance criteria, and where to record evidence. [Issue #2 roadmap review](https://github.com/vitrixLab/trade/issues/2#issuecomment-7605593086)

## 1. Verify the internal pilot

1. Merge [PR #24](https://github.com/vitrixLab/trade/pull/24) into `main`. Ensure [PR #31](https://github.com/vitrixLab/trade/pull/31) targets `main` afterward, updating its base and rebasing if needed. Verify its diff contains the intended onboarding and packaging changes before merging it.
2. Use the ZIP from a successful backend and packaging workflow on the approved `main` revision. Record the commit and workflow run. Before installation, inspect the contents of `trade-backend.zip` and independently compute its SHA-256 to compare with the sidecar. [PR #31 packaging evidence](researched-findings.md#21-pr-24-and-pr-31-dependency-is-real-and-must-be-sequenced)
3. Before backing up or running the initializer, reconcile the live worker and initializer database targets. Record the effective driver, database identity and current schema without recording credentials. The documented PythonAnywhere initializer is SQLite-specific. If the worker's target is unresolved or uses PostgreSQL, stop this installation sequence and review the deployment procedure for that target. For SQLite, confirm the actual file and the worker's file access, take a consistent backup, and verify a restore in isolation before changing production. Then install the verified package, initialize the confirmed target and reload the PythonAnywhere app. [SQLite incident report](../../google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md) · [Recovery runbook](../../google/GOOGLE_SIGN_IN_RECOVERY_RUNBOOK.md#restore-from-backup) · [Deployment procedure](../../pythonanywhere/deployment.md#enable-google-sign-in-and-onboarding)
4. After reload, verify the running worker revision, database identity and expected schema. Record the worker's effective database role when using PostgreSQL. Add a readiness endpoint that checks connectivity and schema compatibility. Keep `/healthz` as the liveness endpoint.
5. Run production-safe health, Google sign-in and workspace smoke tests with a designated test workspace. Agree on latency and error thresholds before exercising sign-in alongside plan and evidence writes under representative conditions. Record lock frequency and latency if SQLite is active. Open the pilot after the backup, runtime and smoke-test evidence is reviewed and the agreed thresholds pass.

## 2. Establish PostgreSQL in CI and staging

- Select a supported PostgreSQL version and deployment profile and package its driver. Add versioned migrations with separate migration-owner and non-owner runtime roles. Grant only required privileges. Verify that the runtime role cannot gain ownership, superuser, or `BYPASSRLS` privileges through role membership.
- Enforce row-level security on private tables for both row visibility and permitted writes. For each transaction that accesses private data, set verified user context, resolve active membership, and set workspace context using transaction-local settings. Apply the boundary to background jobs, exports and administrative paths from the P0 inventory. Provide narrowly authorized paths for sign-in, first-workspace creation, and invitation acceptance, which can run before a workspace membership exists. [Database architecture](../../saas/multi-tenant-database.md) · [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) · [Transaction-local settings](https://www.postgresql.org/docs/current/functions-admin.html)
- Run migrations against both an empty database and an upgrade fixture. Test as the deployed runtime role using two workspaces and users with distinct and overlapping memberships. Verify allowed same-workspace operations and cross-workspace isolation for reads, writes, deletes, lists, counts, exports, evidence associations, and audit visibility wherever applicable. Verify that missing or invalid context and inactive membership deny private access, and that pooled connections reused after commit or rollback carry no previous workspace context.

## 3. Harden workspace writes

- Enforce invitation expiry when consuming an invitation and updating membership in one transaction. Return the persisted role and test concurrent and repeat acceptance, expired invitations, and inactive membership. Enforce seat limits in the same transaction when paid limits apply.
- Ensure simultaneous submissions with the same key and payload produce one plan and one audit event. Return a conflict for the same key with a different payload. Verify that decision retries follow the documented idempotency contract. Serialize reviewer revocation against decisions and verify that competing reviewers produce one terminal decision and its audit event.
- Add ownership foreign keys, citation uniqueness, and append-only audit permissions. Audit changes to invitations, membership, and evidence with workspace, actor, action, target, outcome and relevant request identifiers. Exclude secrets and retain historical actor attribution. Preserve existing plan IDs in the first migration and correlate queue queries and counts by workspace and plan.
- Keep legacy research writers internal for the first customer release. Import historical records only when independent evidence establishes workspace ownership. Hold ambiguous records under restricted access. [Legacy research storage](../../../backend/app/db/research.py)

## 4. Rehearse migration, recovery, and cutover

- Restore a representative SQLite backup in an isolated environment and migrate it to staging PostgreSQL. Reconcile row counts and payload fingerprints by workspace and record type. Verify ownership mappings, foreign keys, reconstructed citations, and the inventory of records held back.
- Run a browser journey with two signed-in users through the workspace review route. Verify a PostgreSQL backup restore and a workspace-scoped export. Set recovery time and data-loss targets, then measure the rehearsal against them.
- Document the cutover order, who can stop the cutover, and how rollback accounts for writes made after the switch. Rehearse cutover and rollback in staging, then obtain operational approval before production cutover.

## 5. Release sequencing

Use focused implementation PRs for P1–P4. Link each PR to [PR #32](https://github.com/vitrixLab/trade/pull/32) and [issue #2](https://github.com/vitrixLab/trade/issues/2), state its dependencies and link its tests and evidence. PostgreSQL CI and staging work can proceed in parallel with P1 pilot verification.

For P5, review the completed P2–P4 evidence, the production deployment and monitoring results, and the named owners for operations and incident response. Require a separate release decision by the authorized reviewers before onboarding independent customer workspaces.
