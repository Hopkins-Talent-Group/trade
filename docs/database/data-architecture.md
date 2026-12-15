# Data architecture and tenant isolation

[Architecture overview](../../ARCHITECTURE.md) · [Request and API inventory](request-flows.md) · [Issue #33](https://github.com/vitrixLab/trade/issues/33)

Source baseline `dae07d3`. The [matching integration run](https://github.com/vitrixLab/trade/actions/runs/47911386265) passed the backend suite with temporary SQLite, the C++/Python suite, and Chromium integration. A configured profile describes intended settings. Live status in this document requires separate runtime evidence.

## Environment matrix

| Environment | Configured or documented behavior | Evidence and open checks |
| --- | --- | --- |
| Local FastAPI and Next.js | Generic `DATABASE_URL` defaults to PostgreSQL. Overrides can select SQLite. Without a configured backend origin, local Next.js points versioned routes to the loopback API and can serve a local collector file. | [Settings](../../backend/app/core/config.py) · [Origin selection](../../frontend/lib/backend-origin.mjs). Developer overrides vary. |
| GitHub Actions | Backend unit/integration job sets a temporary SQLite application database. The browser job uses local FastAPI and synthetic collection data. | [Workflow](../../.github/workflows/integration.yml) · [Browser harness](../../frontend/playwright.config.ts). No PostgreSQL tenant-isolation run in this baseline. |
| Vercel and PythonAnywhere | Vercel targets the configured API origin with a PythonAnywhere default. The documented PythonAnywhere profile initializes and upgrades a SQLite application file and runs collection manually. | The incident report records a SQLite worker lock and a separate shell reporting a PostgreSQL driver. Current live revision, worker database/schema, file access, and initializer agreement are pending P1. [Profile](../pythonanywhere/deployment.md) · [Incident](../google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md) |
| Optional VPS | The guide describes a PostgreSQL application database, API and collector services, and local collector storage. | [VPS guide](../vercel/deployment-report.md). A configured profile alone does not establish a live instance. |
| PostgreSQL staging for customer tenancy | Proposed for migration, runtime role, and isolation verification. | No staging deployment or successful PostgreSQL RLS test identified in the inspected baseline. [Readiness assessment](multitenancy/database-readiness.md) |

## Application database

The diagram shows declared foreign keys. Workspace IDs on tables without those keys still have application meaning. `plan_id` and `edition_id` are globally unique in this schema. `RETRIEVALS`, `OBSERVATIONS`, `LAST_SEEN`, and `BARS` belong to the separate collector database and have no joins to application tables.

```mermaid
erDiagram
    USERS ||--o{ ACCOUNT_SESSIONS : has
    USERS ||--o{ WORKSPACE_MEMBERS : joins
    WORKSPACES ||--o{ WORKSPACE_MEMBERS : includes
    WORKSPACE_MEMBERS ||--o{ TRANSACTION_PLANS : submits
    WORKSPACE_MEMBERS ||--o{ PLAN_DECISIONS : reviews
    TRANSACTION_PLANS ||--o| PLAN_DECISIONS : receives
    TRANSACTION_PLANS ||--o{ PLAN_EVIDENCE : cites
    EVIDENCE_EDITIONS ||--o{ PLAN_EVIDENCE : supports
    RETRIEVALS ||--o{ OBSERVATIONS : yields
    OBSERVATIONS ||--o| LAST_SEEN : tracks
    RETRIEVALS ||--o{ LAST_SEEN : refreshes
    USERS { string user_id PK }
    ACCOUNT_SESSIONS { string digest PK }
    WORKSPACES { string workspace_id PK }
    WORKSPACE_MEMBERS {
        string workspace_id PK, FK
        string user_id PK, FK
    }
    TRANSACTION_PLANS {
        string plan_id PK
        string workspace_id FK
        string submitted_by FK
    }
    PLAN_DECISIONS {
        string plan_id PK, FK
        string workspace_id FK
        string submitted_by FK
        string reviewer_id FK
    }
    PLAN_EVIDENCE {
        string workspace_id FK
        string plan_id FK
        string edition_id FK
    }
    EVIDENCE_EDITIONS { string edition_id PK }
    GOOGLE_LOGIN_CHALLENGES { string digest PK }
    WORKSPACE_INVITATIONS { string invitation_id PK }
    IDEMPOTENCY_KEYS { string client_key }
    AUDIT_EVENTS { string event_id PK }
    RESEARCH_RECORDS { string record_id PK }
    PLAN_DECISIONS_QUARANTINE { string plan_id }
    RETRIEVALS { int id PK }
    OBSERVATIONS {
        int id PK
        int retrieval_id FK
    }
    LAST_SEEN {
        int observation_id PK, FK
        int retrieval_id FK
    }
    BARS {
        string symbol PK
        string interval PK
        int open_ms PK
        string raw PK
    }
```

| Table and classification | Keys, constraints, and indexes | Access and lifecycle |
| --- | --- | --- |
| `users` · identity | PK `user_id`, unique `google_subject` | Account handlers resolve or update identity and setup state. Workspaces share the identity through membership. No user-deletion API. |
| `workspaces` · ownership root | PK `workspace_id` | Onboarding creates the workspace. Account views join through active membership. No workspace deletion or archival API. |
| `workspace_members` · workspace access | PK and FKs on `workspace_id` and `user_id` | Setup and invitation acceptance create memberships. Account and workspace handlers read role and status. The FKs identify the member and workspace. Application code checks active status. |
| `account_sessions` · authentication | PK `digest`, FK `user_id`, index `expires` | Account handlers store a hashed session token and check expiry. Logout removes matching rows and session creation clears expired rows. |
| `google_login_challenges` · authentication | PK `digest`, index `expires` | Challenge handler creates one-time nonce state. Login consumes it, and expiry and cleanup are applied by account handlers. |
| `workspace_invitations` · workspace private | PK `invitation_id`, unique/indexed `token`, indexes `workspace_id` and `expires`. No workspace or actor FK. | Owner creates within the workspace. Recipient accepts using token plus workspace and verified email. Consumed rows record `consumed_at`. No historical purge policy in the API. |
| `evidence_editions` · workspace private | PK `edition_id`, unique `(workspace_id, edition_id)`, index `workspace_id`. No workspace or creator FK. | Owner or analyst creates an edition. Plan reads retrieve cited metadata. Source, measures, observation time and optional URL are relational fields. `legacy_edition_id` identifies reconstructed placeholders. There is no edit or deletion route. |
| `transaction_plans` · workspace private | PK `plan_id`. Unique `(workspace_id, plan_id)` and `(workspace_id, plan_id, submitted_by)`. FK `(workspace_id, submitted_by)` to membership. Indexes `workspace_id` and `submitted_at`. | Owner or analyst submits. Active members read within the workspace. Decision sets status to decided. No archive or delete route. |
| `plan_evidence` · workspace private | FKs `(workspace_id, plan_id)` and `(workspace_id, edition_id)` enforce same-workspace citations. All three columns are indexed separately. No PK or unique association constraint. | Plan submission deduplicates input and writes citations. List/detail reads follow them. Initializer can reconstruct them from older payloads. |
| `plan_decisions` · workspace private | PK `plan_id`. Source-plan FK includes workspace and submitter. Reviewer FK includes workspace. Index `workspace_id`. Checks require distinct reviewer, allowed outcome, and nonblank reason. | Reviewer records a single terminal decision per plan. Read with the plan. Initializer can quarantine older invalid decisions. No public mutation after recording. |
| `idempotency_keys` · workspace operational | Unique `(workspace_id, actor_id, operation, client_key)`. Indexes `workspace_id`, `client_key`, and `target_plan_id`. No PK or ownership FK. | Plan and decision writes store request hashes and result references for replay. Upgrades can reserve invalidated decision keys. No API expiry policy. |
| `audit_events` · workspace audit | PK `event_id`, indexes `workspace_id` and `request_id`. No workspace or actor FK. | Plan submission and decision append events within their write transactions. Other workspace mutations have limited audit coverage. No audit export route or database-enforced append-only role at this baseline. |
| `research_records` · legacy | PK `record_id`, index `conversation_id`. JSON payload with kind, timestamp and bearer subject. No workspace key or ownership FK. | Legacy research and transaction-plan handlers append records. No customer-scoped read, export, migration mapping, or deletion contract is established. |
| `plan_decisions_quarantine` · SQLite upgrade holding table | Initializer-created columns for workspace, plan, submitter, reviewer, outcome, reason, decision time and quarantine time. No declared PK or FK. | Initializer copies incompatible historical decisions during upgrade. No mounted read route. Retention and disposition need an operational owner. |

The [account models](../../backend/app/db/accounts.py) and [workspace models](../../backend/app/db/plans.py) share metadata. [Research records](../../backend/app/db/research.py) use separate metadata. The [PythonAnywhere initializer](../../backend/pa_site.py) creates missing tables and repairs older constraints and citations in a SQLite transaction with a final foreign-key check. It can recreate stricter tables, create missing evidence placeholders, and quarantine incompatible decisions. The quarantine table can be absent on a clean install. Runtime SQLite connections enable foreign keys and a bounded busy wait. [Engine](../../backend/app/db/session.py) · [Upgrade tests](../../backend/tests/test_deployment.py)

## Collector, files, and other state

| Store and class | Writers, readers, and lifecycle |
| --- | --- |
| `observations.sqlite` · shared market data | Collector `retrievals` stores source, retrieval timestamp, status, error and raw payload per attempt, indexed by symbol/time/id. `observations` references the retrieval and deduplicates symbol/provider/time/source/value, with a symbol/time/id index. `last_seen` uses observation ID as PK and FK and references the latest retrieval. Optional ingestion creates `bars` with PK `(symbol, interval, open_ms, raw)`. The collector and ingest tasks write the store. No workspace ownership or enforced retention policy is documented. |
| `latest.json` · derived snapshot | The collector atomically replaces the published JSON. The FastAPI market endpoint reads it. The local Next.js collection handler can read its local copy. Public consumers see the shared snapshot. |
| `futures-bars.jsonl` and replay output · shared research input and derived result | The optional Celery replay task reads the configured archive and invokes the C++ CLI. It returns the result via the task backend. Local replay and spot-gold tools use supplied files and simulated outputs. No customer ownership or durable customer artifact contract is shown. |
| Next.js provider cache and browser state · derived and demo | The prices handler obtains shared quotes and caches selected provider results. Local review flags use `localStorage`. Tab-scoped demo plans use `sessionStorage`. Neither browser store is the server's workspace system of record. |
| Seeded order, transaction and position data · illustrative | Read endpoints serve process-local fixtures to researcher bearer callers. No broker ledger or durable position store is mounted behind these endpoints. |
| Celery broker/results and host logs · operational | Worker config declares broker and result backend and registers tasks. Host logs can provide incident evidence. Verify active services, log access and retention per environment. The PythonAnywhere free profile excludes Celery and Redis. |
| Evidence links, object storage and exports · metadata and open scope | Evidence rows can hold an external URL. No mounted workspace upload, object storage integration or customer export is established in the inspected API. Treat attachments or exports as separate private data paths if introduced. |

[Market storage and publisher](../../backend/app/market_data.py) · [Data tasks](../../backend/app/tasks/data_tasks.py) · [Replay task](../../backend/app/tasks/ai_tasks.py) · [Worker configuration](../../backend/app/worker.py) · [Browser demo queue](../../frontend/app/workspace/plan-queue.tsx) · [Browser review state](../../frontend/app/review-workspace.tsx)

## Tenant enforcement

```mermaid
flowchart TB
    subgraph Current["Current workspace API"]
        C1["Verify application session"] --> C2["Resolve active membership for requested workspace"]
        C2 --> C3["Apply role and origin rules for writes"]
        C3 --> C4["Run workspace-scoped queries and writes"]
        C4 --> C5["Database checks declared keys and relationships"]
    end
    subgraph Proposed["Proposed PostgreSQL runtime"]
        P1["Begin transaction as non-owner runtime role"] --> P2["Set verified user context and resolve active membership"]
        P2 -->|"Valid membership"| P3["Set transaction-local workspace context"]
        P2 -->|"Missing or invalid membership"| Stop["Deny private access"]
        P3 --> P4["RLS checks row visibility and permitted writes"]
        P4 --> P5["Commit or roll back before pooled connection reuse"]
    end
```

Today the workspace lookup and private query predicates run in application code. Composite FKs constrain selected cross-row relationships. The legacy bearer writers follow the separate path in the [API inventory](request-flows.md#api-inventory). No PostgreSQL RLS migration or transaction-local context is implemented at the baseline.

The [proposed database design](../saas/multi-tenant-database.md) uses a separate migration owner and a least-privilege runtime role without ownership or bypass privileges. Policies must cover row visibility (`USING`) and permitted inserted or updated rows (`WITH CHECK`). Requests and workers must supply verified transaction-local context. Authentication, first-workspace creation, invitations and authorized administrative operations need narrowly scoped entry points. Missing or invalid context fails closed. Verify grant and policy coverage under the actual runtime role across protected tables, jobs, API paths, exports and reused connections after commit and rollback. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) · [Transaction-local settings](https://www.postgresql.org/docs/current/functions-admin.html#FUNCTIONS-ADMIN-SET)

## Lifecycle, migration, and recovery

```mermaid
flowchart TD
    A["Current lifecycle: create workspace and evidence"] --> B["Submit plan with citations"]
    B --> C["Record reviewer decision and audit event"]
    D["Proposed migration: verify source and restore backup in isolation"] --> E["Map historical records using independent ownership evidence"]
    E --> F["Import verified workspace records to PostgreSQL staging"]
    E --> G["Hold ambiguous records under restricted access"]
    F --> H["Reconcile counts, fingerprints, constraints and isolation"]
    G --> H
    H --> I{"Recovery rehearsal and operational approval complete?"}
    I -->|"No"| J["Keep current deployment and resolve gaps"]
    I -->|"Yes"| K["Approve and execute cutover"]
    K --> L{"Post-cutover checks pass?"}
    L -->|"No"| M["Reconcile new writes and execute rehearsed rollback"]
    L -->|"Yes"| N["Monitor and submit separate customer release review"]
```

The [SQLite recovery procedure](../google/GOOGLE_SIGN_IN_RECOVERY_RUNBOOK.md) documents consistent backup, integrity checks, and restoration. The audit has no live restore evidence. Before PostgreSQL cutover, inventory source tables and records, select a plan ID contract, preserve documented historical attribution, and account for every source record as imported or held. Verify reads, writes, audit and export boundaries under the target runtime role. Rehearse rollback with an explicit treatment of writes made after cutover and validate against agreed recovery objectives. Keep customer onboarding subject to the [separate P5 release decision](multitenancy/integration-plan.md#5-release-sequencing).

## Decisions and open evidence

| Decision or gap | Current evidence and proposed action | Tracking and closure evidence |
| --- | --- | --- |
| Frontend boundary | Confirmed Next.js rewrites, server requests, and public handlers. Keep the current boundary unless a specific new requirement warrants a separate BFF. | [Issue #33](https://github.com/vitrixLab/trade/issues/33). Review the [caller map](request-flows.md) against the source and generated routes. |
| Live database and package | Checked-in SQLite profile and contradictory live-worker/shell evidence. Reconcile worker and initializer, verify the package and a restored backup before production changes. | [Issue #25](https://github.com/vitrixLab/trade/issues/25), [PR #24](https://github.com/vitrixLab/trade/pull/24), [PR #31](https://github.com/vitrixLab/trade/pull/31), and [P1 pilot verification](multitenancy/integration-plan.md#1-verify-the-internal-pilot). Deployment owner records redacted revision, driver, database identity, schema and smoke-test results. |
| Runtime isolation | SQLAlchemy and SQLite constraints are verified in source. PostgreSQL migrations, roles and policies are proposed. | [P2 PostgreSQL verification](multitenancy/integration-plan.md#2-establish-postgresql-in-ci-and-staging). Backend/database owners need a focused implementation PR with PostgreSQL fresh/upgrade runs and two-workspace tests under the deployed role. |
| Concurrency, ownership and audit | Role checks, submission and decision audit events and some retry constraints exist. Invitation and submission races, reviewer revocation ordering, and ownership/audit coverage are open. | [P3 workspace write hardening](multitenancy/integration-plan.md#3-harden-workspace-writes). Capture race tests, ownership constraints and evidence of one durable outcome for simultaneous writes. |
| Legacy data, exports, recovery and release | Legacy records are unscoped. Historical mappings, customer export authorization, verified backups, cutover and rollback are pending. | [P4 migration and recovery](multitenancy/integration-plan.md#4-rehearse-migration-recovery-and-cutover). Data and operations owners attest to the reconciliation, restore, isolation and rollback evidence before separately approving release. |
| Worker, storage and retention evidence | Task definitions, market files and local browser state are verified in source. Hosted worker scheduling, retention, and access to operational logs are environment-specific and unverified. | Operations owner records active services, schedules, access and retention by environment. Assign any new customer-facing storage or export implementation a separate owner and review. |

The owner roles above identify who should record evidence. Individual assignments and implementation PRs for P2–P5 are pending.
