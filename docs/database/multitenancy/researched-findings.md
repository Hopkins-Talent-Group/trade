# Multi-tenancy database readiness — researched findings

- **Research date** 11 December 2026
- **Planning PR** [vitrixLab/trade #32](https://github.com/vitrixLab/trade/pull/32)
- **Original documentation review** `322a5b7d37aeee43255ea650d7a26179e24db719`
- **Source-code baseline** `dae07d3f2844b0b4db8aab67d23821a336d6420e`

## Executive conclusion

The repository supports a **conditional single-workspace internal pilot**, not independent customer workspace onboarding. The readiness report records 60 passing backend tests against local SQLite. The checked-in integration workflow explicitly configures its backend test job with a temporary SQLite database. Neither fact demonstrates PostgreSQL behavior, deployed database identity, production recovery, or tenant isolation enforced by the database.

The key customer-release blocker is the absence, at the reviewed source baseline, of implemented PostgreSQL RLS migrations and runtime-role enforcement. The architecture direction is sound: PostgreSQL RLS for private rows, a non-owner runtime role, transaction-local tenant context, explicit ownership of legacy research data, concurrency-safe workflows, and rehearsed migration/recovery.

**Decision:** Keep independent customer onboarding disabled until every P2–P4 gate in this document is evidenced and reviewed. Merging PR #32 is acceptance of a planning baseline only; it is not release authorization.

## 1. Evidence classification and scope

This report uses three evidence labels:

- **Repository fact** — directly supported by the cited repository files, PR metadata/body, or workflow definition at the stated revision.
- **External technical fact** — supported by vendor or project documentation.
- **Recommendation / pending evidence** — a proposed control or a verification exercise that has not been demonstrated by the inspected material.

The original review inspected PR #32 at `322a5b7`, PR #24 and PR #31, the architecture and incident documents, and relevant workflow and database files. The follow-up review inspected PR #32 at `7773506`, confirmed the PR bases and states, and checked the packaging job and artifact metadata in GitHub Actions. The source inventory identifies the reviewed files and revisions.

This was a source/documentation review. It did **not** connect to the production database, inspect PythonAnywhere's live WSGI environment, run the backend suite, execute migrations, run PostgreSQL tests, inspect a live backup, or perform a restore. A source file or workflow definition is not proof that a workflow ran successfully or that a deployment occurred.

## 2. Repository findings

### 2.1 PR #24 and PR #31 dependency is real and must be sequenced

**Repository fact.** PR #31 targets the branch for PR #24. Both PRs were open when checked on 11 December 2026. The workflow on PR #31 runs its own `backend` job with the inherited SQLite test configuration, then runs the packaging job in the same workflow run. It uploads `trade-backend.zip` and `trade-backend.zip.sha256` with 30-day retention. [PR #24](https://github.com/vitrixLab/trade/pull/24) · [PR #31](https://github.com/vitrixLab/trade/pull/31) · [Packaging workflow at the branch revision](https://github.com/vitrixLab/trade/blob/9a51747b4a07132b6cbf489fc68beb2ccffee1b0/.github/workflows/integration.yml)

**Verified CI result.** The SQLite backend and PythonAnywhere packaging jobs passed in both the PR-triggered run for PR #31 and the push run for branch commit `9a51747`. GitHub listed an available artifact for each run and reported its SHA-256 archive digest. [PR-triggered run #143](https://github.com/vitrixLab/trade/actions/runs/48278938908) · [Push run #142](https://github.com/vitrixLab/trade/actions/runs/48278921709)

**Package verification is outstanding.** GitHub's digest covers the uploaded Actions artifact archive. Before installation, inspect the contents of the enclosed `trade-backend.zip` from the approved `main` revision and independently compute its SHA-256 to compare with `trade-backend.zip.sha256`. Live deployment remains unverified. [GitHub artifact validation](https://docs.github.com/en/actions/tutorials/store-and-share-data#validating-artifacts)

**External technical fact:** PythonAnywhere's documented deployment workflow requires the web app to be reloaded after code changes; reloading stops and restarts workers. Therefore a CI artifact existing is not evidence that the artifact was installed, that the web app was reloaded, or that the running worker is using the expected code/database.

**Recommendation.** Integrate PR #24 and then PR #31 into `main`. Use a successful backend and packaging run for the approved `main` revision. Reconcile the live worker and initializer database targets before backing up or initializing the database. After reload, confirm the running worker revision, effective database and schema, then exercise sign-in and representative workspace writes. The [integration plan](integration-plan.md#1-verify-the-internal-pilot) gives the sequence and exit checks. [PythonAnywhere deployment procedure](../../pythonanywhere/deployment.md#enable-google-sign-in-and-onboarding)

### 2.2 The 60-test result is local SQLite evidence

**Repository fact:** The readiness report records 60 passing backend tests using `python -m unittest discover -s tests -v`, Python 3.12, and the backend CI dependency file. It explicitly says the suite used local SQLite only.

**Repository fact:** The inspected `.github/workflows/integration.yml` backend job installs `backend/requirements.txt`, sets `DATABASE_URL` to a temporary SQLite file under the runner's temp directory, and runs the same unittest discovery command. The workflow definition contains no PostgreSQL service, PostgreSQL migration job, or RLS isolation job in that backend stage.

**Interpretation:** The 60-test result is meaningful repository-level regression evidence for the tested SQLite configuration. It is not evidence that PostgreSQL migrations work, that RLS policies are complete, that the production runtime role cannot bypass RLS, or that the live PythonAnywhere worker uses the intended database. The workflow file proves intended CI configuration, not the status of a particular workflow run.

**Recommendation:** Keep these evidence classes separate in all readiness summaries:

| Evidence class | What is currently supported | What it does not prove |
| --- | --- | --- |
| Repository/source review | Schema, routes, database engine, deployment configuration, and workflow definitions were inspected at the cited revisions. | Runtime correctness or successful deployment. |
| Local/CI SQLite tests | The readiness report records 60 passing tests; workflow definition runs backend tests against temporary SQLite. | PostgreSQL semantics, RLS, production DB identity, or production recovery. |
| PostgreSQL CI/staging | Not demonstrated by the inspected workflow or supplied test result. | Must be added and executed under the actual non-owner runtime role. |
| Production operational evidence | Not established by this review. The incident report itself says the CLI and live WSGI worker appeared to resolve different database drivers. | Requires fresh worker-side diagnostics and independently captured deployment/database evidence. |

### 2.3 SQLite contention remains a pilot gate

**Repository fact:** The SQLite incident report records a live worker traceback of `sqlite3.OperationalError: database is locked` during a write in the Google challenge handler. It also records a separate interactive-shell diagnostic reporting a PostgreSQL driver. The report correctly treats these as a runtime-configuration mismatch to reconcile, rather than proof that the live worker was using PostgreSQL.

**Repository fact:** The inspected database engine configures SQLite with a 30-second connection timeout, `PRAGMA busy_timeout=30000`, and foreign-key enforcement. The incident report describes the timeout as a bounded wait, not a multi-writer solution. The generic engine also configures a pool with up to 10 base connections and 20 overflow connections.

**Recommendation.** Before opening the pilot, verify that the live PythonAnywhere worker and initializer use the same intended database and validate the expected schema after reload. Identify competing writers and measure transaction duration. Run representative sign-in and workspace-write traffic and compare observed lock errors and latency with the agreed pilot thresholds.

### 2.4 Current architecture has application-level workspace checks but lacks PostgreSQL database enforcement

**Repository fact:** The readiness report identifies workspace membership checks and workspace-scoped query predicates in the reviewed FastAPI paths. It also identifies the absence of PostgreSQL RLS migrations and transaction-local user/workspace context in the inspected database session. The PythonAnywhere requirements inspected for the source baseline include SQLite-compatible dependencies but no PostgreSQL DBAPI driver.

**Repository fact:** The architecture design explicitly proposes PostgreSQL RLS, a separate migration owner and non-owner application role, transaction-local `app.user_id` and `app.workspace_id` settings, and policies on every private table.

**External technical fact:** PostgreSQL applies RLS policies only after RLS is enabled on a table. If RLS is enabled and no applicable policy exists, access is default-deny. Table owners normally bypass RLS unless `FORCE ROW LEVEL SECURITY` is used; superusers and roles with `BYPASSRLS` always bypass it. Policies need to cover both row visibility (`USING`) and permitted inserted/updated values (`WITH CHECK`) as appropriate.

**External technical fact:** PostgreSQL `set_config(name, value, true)` applies a setting only for the current transaction. This is appropriate for tenant context only when the application sets it inside the same transaction as the protected queries and fails closed if the expected context is missing.

**Recommendation:** Implement versioned PostgreSQL migrations and test them as the actual application runtime role, not as the schema owner. The runtime role must not be a superuser, table owner with bypass behavior, or `BYPASSRLS` role. Test all private tables, reads and writes, absent context, cross-workspace identifiers, and context lifecycle after both commit and rollback on reused pooled connections. Keep privileged sign-in, initial workspace creation, and invitation acceptance paths narrowly scoped.

### 2.5 SQLAlchemy pool reset does not replace transaction-local tenant context

**External technical fact:** SQLAlchemy's standard pool reset-on-return calls DBAPI rollback when a connection is returned to the pool. SQLAlchemy's PostgreSQL dialect documentation warns that rollback does not clear all possible session-level server state; additional reset commands may be required for state that persists outside a transaction.

**Recommendation:** Prefer transaction-local PostgreSQL settings for per-request tenant identity. Set them after beginning the transaction and before private queries; do not use session-scoped settings for tenant identity on pooled connections. Add integration tests that deliberately reuse a connection after commit and rollback and prove that no previous user's or workspace's context remains. Treat pool reset as a safety net, not as the tenant-isolation mechanism.

### 2.6 Legacy research records remain an ownership boundary

**Repository fact:** The readiness report identifies legacy AI memo, signal, summary, chat, and transaction-plan paths that persist to `research_records` without a workspace association and use a global researcher/admin authorization path. The report notes that a caller-supplied conversation ID can be stored with a legacy chat turn.

**Recommendation:** Keep these writers internal and outside customer-facing multi-tenant flows until each private record has verified workspace ownership or the route is isolated from customer data. Migrate historical records only with independent ownership evidence. Keep ambiguous records in a restricted holding area and reconcile source counts, imported counts, held counts, and payload fingerprints by record kind. Do not infer ownership solely from an email address or a user who may belong to multiple workspaces.

### 2.7 Workflow races, ownership integrity, and recovery are release work

**Repository fact:** The readiness report identifies concurrency and integrity risks to close: invitation acceptance and membership insertion, role/revocation races against decisions, simultaneous idempotent submissions, missing ownership foreign keys on some private tables, incomplete audit coverage, and workspace-local query correlation requirements.

**Recommendation:** Before customer release:
- Make invitation consumption and membership activation atomic; return the persisted role and define duplicate/inactive acceptance behavior.
- Serialize reviewer revocation against decisions and preserve historical attribution.
- Make same-key/same-payload concurrent submissions converge on one persisted result and audit event; reject same-key/different-payload reuse deterministically.
- Add database ownership constraints to private tables and verify workspace scoping in private queries, counts, exports, and audit reads.
- Audit membership, invitation, evidence, and other security-relevant mutations with actor attribution.
- Rehearse data reconciliation, backup restoration, export, cutover, and rollback including writes made after cutover.

## 3. External technical references

1. [PostgreSQL — Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html): RLS enablement, default-deny behavior, owner/superuser/`BYPASSRLS` exceptions, and policy behavior.
2. [PostgreSQL — System Administration Functions](https://www.postgresql.org/docs/current/functions-admin.html): `set_config` and the `is_local` transaction-local setting behavior.
3. [PostgreSQL — CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html): `USING`, `WITH CHECK`, command-specific policy behavior, and policy composition.
4. [SQLAlchemy 2.0 — PostgreSQL dialect / connection pool reset](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#temporary-table-resource-reset-for-connection-pooling): rollback-on-return and additional session-state reset considerations.
5. [SQLAlchemy 2.0 — Connection FAQ](https://docs.sqlalchemy.org/en/20/faq/connections.html): connection pool rollback behavior and transactional resource release.
6. [PythonAnywhere — Reload web app](https://help.pythonanywhere.com/pages/ReloadWebApp/): worker shutdown/restart behavior when deploying changed code.

## 4. Phase plan and exit evidence

| Phase | Work | Required exit evidence | Release consequence |
| --- | --- | --- | --- |
| **P0 — Planning baseline** | Review PR #32 and inventory tenant-owned data and access paths. | Reviewed inventory, architecture, phase owners, evidence requirements, and recorded deployment assumptions. | Establish the implementation baseline. |
| **P1 — Internal pilot verification** | Integrate PR #24 and PR #31, verify the approved artifact, and reconcile the worker and initializer targets before any production changes. | Independent package verification, tested backup restore, confirmed worker revision and database/schema identity, smoke-test results, and acceptable lock and latency measurements. | Permit only the controlled single-workspace internal pilot. |
| **P2 — PostgreSQL CI and staging** | Add supported PostgreSQL driver/profile, versioned migrations, distinct migration/runtime roles, complete RLS policies, tenant-context lifecycle. | Clean install and upgrade-fixture migrations pass; cross-workspace read/write isolation passes as the non-owner runtime role; absent/stale context denies access; pooled connection reuse tests pass. | No independent customer onboarding until all P2 tests pass. |
| **P3 — Workflow hardening** | Invitation, membership, approval/revocation, idempotency, audit and ownership constraints. | Concurrency tests prove atomic invitation acceptance, deterministic idempotency, one terminal decision, correct role checks, and attributable audit events. | No independent customer onboarding until all P3 tests pass. |
| **P4 — Migration and recovery** | Historical ownership mapping, held-record handling, migration reconciliation, backup and restore, workspace export, and cutover and rollback rehearsal. | Reconciled counts and fingerprints, restricted access to ambiguous records, passing restore and export tests, and a rehearsed rollback that accounts for post-cutover writes and meets recovery objectives. | Obtain operational approval before production cutover. |
| **P5 — Customer onboarding** | Review P2–P4 evidence, production deployment and monitoring, and operational and incident ownership. | Recorded security and operations review and explicit release approval. | Authorize customer workspace onboarding through a separate release decision. |

## 5. Release decision

- **Internal single-workspace pilot:** conditional; only after P1 deployment/database identity and SQLite contention evidence is complete.
- **PostgreSQL multi-workspace staging:** not yet established by the inspected evidence; requires P2 implementation and executed tests.
- **Independent customer workspace onboarding:** **not authorized** until P2, P3, and P4 exit evidence is complete and approved.
- **PR #32 merge:** may establish the planning baseline; it must not be represented as proof of production readiness or permission to onboard customers.

---

## Source inventory — repository evidence

The following repository sources were inspected. The commit-pinned links make the reviewed source baseline explicit.

- [PR #24 — authorization matrix and backend security](https://github.com/vitrixLab/trade/pull/24)
- [PR #31 — onboarding and PythonAnywhere packaging](https://github.com/vitrixLab/trade/pull/31)
- [PR #32 — database readiness documentation](https://github.com/vitrixLab/trade/pull/32)
- [Database readiness report](https://github.com/vitrixLab/trade/blob/322a5b7d37aeee43255ea650d7a26179e24db719/docs/database/multitenancy/database-readiness.md)
- [Integration plan](https://github.com/vitrixLab/trade/blob/322a5b7d37aeee43255ea650d7a26179e24db719/docs/database/multitenancy/integration-plan.md)
- [Multi-tenant architecture design](https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/saas/multi-tenant-database.md)
- [SQLite locking/runtime diagnostic report](https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/docs/google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md)
- [Integration workflow](https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/.github/workflows/integration.yml)
- [SQLAlchemy database engine](https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/app/db/session.py)
- [PythonAnywhere requirements](https://github.com/vitrixLab/trade/blob/dae07d3f2844b0b4db8aab67d23821a336d6420e/backend/requirements-pythonanywhere.txt)
