# Multi-tenancy database integration plan

This plan follows the [database readiness report](database-readiness.md) and the [researched findings](researched-findings.md), which reviewed `main` at `dae07d3`. The report records 60 passing backend tests on local SQLite only. The checked-in integration workflow also configures its backend job to use a temporary SQLite database. Neither result establishes PostgreSQL behavior or live deployment readiness.

The PR #31 packaging dependency must be completed in order: (1) merge [PR #24](https://github.com/vitrixLab/trade/pull/24); (2) rebase/integrate [PR #31](https://github.com/vitrixLab/trade/pull/31) onto the resulting `main`; (3) verify its CI result, `trade-backend.zip`, and SHA-256 sidecar; (4) deploy/install the package and reload the PythonAnywhere web app; and (5) independently verify the running worker revision, effective database identity, and schema revision. PR #31 produces an artifact; it does not deploy production.

Run the single-workspace internal pilot only after confirming the deployed database and resolving the reported SQLite write contention. Start onboarding independent customer workspaces only after PostgreSQL tenant isolation, workflow concurrency, and migration and recovery pass the gates below.

## 1. Verify the internal pilot

- Complete the PR #24 → PR #31 dependency and deployment sequence above. Confirm that the live PythonAnywhere worker and initializer use the same intended database and expected schema. Record the driver and schema revision without exposing connection credentials. A generated artifact or successful CI run is not deployment evidence.
- Add a readiness endpoint that checks database connectivity and schema compatibility. Keep `/healthz` as the liveness endpoint.
- Exercise Google sign-in while submitting plans and writing evidence. Agree on latency and error thresholds before the run. Record lock errors and latency and confirm the deployed configuration meets those thresholds before opening the pilot. [SQLite incident report](../../google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md)
- Keep the 60-test result labelled as local SQLite evidence. Do not use it as acceptance evidence for PostgreSQL, production database identity, or recovery.

## 2. Establish PostgreSQL in CI and staging

- Select a supported PostgreSQL deployment profile and package its driver. Add versioned migrations with separate migration-owner and non-owner runtime roles. Give the runtime role only the privileges it needs and exclude `BYPASSRLS`.
- Enforce row-level security on private tables. In each request transaction, set verified user context, resolve active membership, and set workspace context using transaction-local settings. Provide narrowly authorized paths for sign-in, first-workspace creation, and invitation acceptance, which can run before a workspace membership exists. [Database architecture](../../saas/multi-tenant-database.md) · [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) · [Transaction-local settings](https://www.postgresql.org/docs/current/functions-admin.html)
- Run migrations against both an empty database and an upgrade fixture. Test as the deployed runtime role using two workspaces and users with distinct and overlapping memberships. Verify isolation for reads, writes, counts, evidence associations, and audit visibility. Verify that missing context denies private access and that commit and rollback clear context before pooled connections are reused.

## 3. Harden workspace writes

- Consume invitations and update membership in one transaction. Return the persisted role and define the outcomes for repeat acceptance, inactive membership, and concurrent acceptance. Enforce seat limits in the same transaction when paid limits apply.
- Ensure simultaneous submissions with the same key and payload produce one plan and one audit event. Return a conflict for the same key with a different payload. Serialize reviewer revocation against decisions and verify that competing reviewers produce one terminal decision and its audit event.
- Add ownership foreign keys, citation uniqueness, and append-only audit permissions. Audit changes to invitations, membership, and evidence while retaining historical actor attribution. Preserve existing plan IDs in the first migration and correlate queue queries and counts by workspace and plan.
- Keep legacy research writers internal for the first customer release. Import historical records only when independent evidence establishes workspace ownership. Hold ambiguous records under restricted access. [Legacy research storage](../../../backend/app/db/research.py)

## 4. Rehearse migration, recovery, and cutover

- Restore a representative SQLite backup in an isolated environment and migrate it to staging PostgreSQL. Reconcile row counts and payload fingerprints by workspace and record type. Verify ownership mappings, foreign keys, reconstructed citations, and the inventory of records held back.
- Run a browser journey with two signed-in users through the workspace review route. Verify a PostgreSQL backup restore and a workspace-scoped export. Set recovery time and data-loss targets, then measure the rehearsal against them.
- Document the cutover order, who can stop the cutover, and how rollback accounts for writes made after the switch. Rehearse the rollback before enabling customer onboarding. Enable onboarding once the isolation, concurrency, migration, and recovery checks pass.

## 5. Release sequencing

Treat PR #32 as the planning baseline. Complete P1 internal-pilot verification after the PR #24 → PR #31 integration and deployment-evidence sequence. PostgreSQL CI and staging work can proceed in parallel under P2. Complete workflow concurrency hardening under P3 and migration/recovery rehearsals under P4. Independent customer onboarding is P5 and requires a separate release decision after every P2–P4 gate has passed. Merging PR #32 does not authorize customer onboarding.
