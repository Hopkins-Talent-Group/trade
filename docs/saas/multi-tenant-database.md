# Multi-tenant database architecture

**Proposed design · 4 December 2026.** A workspace is the tenant, subscription owner and boundary for private research. A person can belong to several workspaces with a different role in each. Use a shared relational schema with a required `workspace_id` on every private business row. This fits the existing FastAPI service and makes membership, evidence and decisions enforceable with database constraints. [SaaS plan](plan.md)

## Deployment and ownership

At the reviewed Trade revision (`ab6fc14`), FastAPI stores research payloads with a submitter and optional conversation ID in `research_records`. The PythonAnywhere profile initializes SQLite and serves a single worker. Its bearer helper checks a global role. These are the starting points for migration. Use SQLite for development and one internal pilot. The proposed production target for independent customer workspaces is PostgreSQL with row-level security (RLS), tested restores and an application role separate from the migration owner. [Research table](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/db/research.py) · [Authentication helper](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/core/security.py) · [Deployment profile](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/docs/pythonanywhere/deployment.md)

| Scope | Proposed tables or assets | Ownership rule |
| --- | --- | --- |
| Platform | `users`, `workspaces`, `plan_catalog` | Identify people by stable internal ID with unique identity-provider `(issuer, subject)`. Email can change. The public catalog describes offers. Workspace enumeration requires membership. |
| Workspace administration | `workspace_members`, `invitations`, `workspace_subscriptions`, `entitlements`, `usage_events` | One membership per workspace and user. Preserve revoked memberships for attribution. The owner manages seats and invitations. Features and limits are read from effective, dated grants. |
| Shared reference | Instrument definitions, provider metadata, licensed observations | Share only data cleared for the relevant audience and use. Keep observation time, retrieval time, units, source and rights. Subscription or provider restrictions apply to API responses and exports. |
| Private research | `research_records`, `conversations`, `evidence_editions`, `transaction_plans`, `plan_evidence`, `plan_decisions`, `audit_events` | Every row belongs to one workspace. A plan links to immutable evidence editions. An edition can cite a shared observation. A customer upload, annotation or restricted feed stays private. |
| Private portfolio and replay | `portfolio_snapshots`, `paper_runs`, input and result artifacts | Record source, as-of time, engine version, parameters and input hashes. Prefix artifact paths with the workspace and check membership before issuing download URLs. Only publish synthetic fixtures in the demo. |

```mermaid
erDiagram
    USERS ||--o{ WORKSPACE_MEMBERS : joins
    WORKSPACES ||--o{ WORKSPACE_MEMBERS : contains
    WORKSPACE_MEMBERS ||--o{ TRANSACTION_PLANS : submits
    TRANSACTION_PLANS ||--|{ PLAN_EVIDENCE : cites
    EVIDENCE_EDITIONS ||--o{ PLAN_EVIDENCE : supports
    TRANSACTION_PLANS ||--o| PLAN_DECISIONS : receives
    WORKSPACE_MEMBERS ||--o{ PLAN_DECISIONS : reviews
```

## Request and role boundaries

1. Authenticate at FastAPI and resolve the verified issuer and subject to an internal user. Take the requested workspace from an explicit route, such as `/api/v1/workspaces/{workspace_id}/plans`. Treat that ID as a selection. Resolve an active membership and workspace status on the server before reading or writing private data.
2. The **owner** manages access and may submit plans. An **analyst** submits plans. A **reviewer** decides another member’s submission. A **viewer** reads workspace research. All four can see the team decision history. Membership, role and effective entitlement are separate checks. Preserve at least one active owner when transferring ownership or revoking seats.
3. Pass the resolved workspace and actor into every query, including counts, joins, search, pagination, exports, replay jobs and audit reads. Revalidate access when a queued user-requested export or run starts and when its result is downloaded. Private API responses use `Cache-Control: private, no-store` on the Vercel proxy path. Clear private client state on logout or workspace switch. Explicitly shared market data can use its own cache.
4. Return 401 for missing authentication, 404 for an inaccessible workspace or record, and 403 when an active member lacks permission for an action. Keep external IDs, error details and aggregate counts from disclosing another workspace’s records.

## Keys and the review transaction

The following SQL illustrates the core constraints on both SQLite and PostgreSQL. IDs are opaque text so existing plan identifiers can survive migration. Timestamps below are UTC strings in one canonical format. The schema excerpt covers membership and decisions. Payloads, evidence associations and operational columns follow the ownership table above.

```sql
CREATE TABLE users (
    user_id TEXT PRIMARY KEY NOT NULL,
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    UNIQUE (issuer, subject)
);
CREATE TABLE workspaces (
    workspace_id TEXT PRIMARY KEY NOT NULL
);
CREATE TABLE workspace_members (
    workspace_id TEXT NOT NULL REFERENCES workspaces (workspace_id),
    user_id TEXT NOT NULL REFERENCES users (user_id),
    role TEXT NOT NULL CHECK (role IN ('owner', 'analyst', 'reviewer', 'viewer')),
    status TEXT NOT NULL CHECK (status IN ('active', 'revoked')),
    PRIMARY KEY (workspace_id, user_id)
);
CREATE TABLE transaction_plans (
    workspace_id TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    submitted_by TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, plan_id),
    UNIQUE (workspace_id, plan_id, submitted_by),
    FOREIGN KEY (workspace_id, submitted_by)
        REFERENCES workspace_members (workspace_id, user_id)
);
CREATE TABLE plan_decisions (
    workspace_id TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    submitted_by TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')),
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    decided_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, plan_id),
    CHECK (reviewer_id <> submitted_by),
    FOREIGN KEY (workspace_id, plan_id, submitted_by)
        REFERENCES transaction_plans (workspace_id, plan_id, submitted_by),
    FOREIGN KEY (workspace_id, reviewer_id)
        REFERENCES workspace_members (workspace_id, user_id)
);
CREATE INDEX plans_by_submission
    ON transaction_plans (workspace_id, submitted_at, plan_id);
```

A submitted plan is immutable. Write its contents, evidence edition links and submission event together. To decide it, verify an active reviewer in the same transaction, take the submitter from the stored plan, insert the decision and append the audit event. The composite foreign key binds the copied submitter to the original. The primary key permits one terminal decision per plan. Derive the pending queue from plans with no matching decision, joining on **both** keys. A revision is a new plan with a same-workspace reference to its predecessor. The existing request’s `human_approval` flag and browser review markers supply no independent reviewer identity. [Current submission handler](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/backend/app/api/v1/endpoints/transaction_plans.py) · [Current browser state](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/frontend/app/review-workspace.tsx)

Apply the same composite-key rule to plan/evidence links, conversation turns, snapshot/run links and their indexes. Scope idempotency records by workspace, actor, operation and client key. Store a request hash and result reference in the same transaction as the write. A retry with identical content returns the recorded result. A reused key with different content or a competing terminal decision returns 409. Keep the audit trail append-only for the application role. Record the actor, action, target, timestamp and request ID. Keep credentials and raw customer evidence out of audit text.

## Database enforcement

**SQLite pilot.** Enable `PRAGMA foreign_keys = ON` on every SQLAlchemy connection before starting transactions and assert it in CI. Composite foreign keys protect relationships. Reads still need explicit tenant filters. Serialize short decisions, invite acceptances and last-seat changes with a write transaction before checking membership or capacity. A bounded retry repeats the entire transaction on lock contention. [SQLite foreign keys](https://www.sqlite.org/foreignkeys.html)

**PostgreSQL production.** Start each request transaction by setting `app.user_id` with parameter-bound `set_config(..., true)`. Look up the caller’s own active membership in the requested workspace, then set `app.workspace_id` the same way. Transaction-local settings expire on commit or rollback when pooled connections are reused. Make the runtime role a non-owner with no superuser or `BYPASSRLS` privilege. Grant only the table operations each role needs. Run schema changes and restores under separate credentials. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) · [Transaction-local settings](https://www.postgresql.org/docs/current/functions-admin.html#FUNCTIONS-ADMIN-SET)

This policy pair illustrates the membership lookup and plan isolation for the runtime role `trade_app`. The plan policy also checks active membership. PostgreSQL applies its `USING` expression to new rows when `WITH CHECK` is omitted in an `ALL` policy. Apply equivalent policies to **every** private table before granting access. Membership administration needs a separate narrowly authorized write path. For reviewer decisions, lock the active membership row through commit so concurrent revocation and the decision have a defined order.

```sql
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members FORCE ROW LEVEL SECURITY;
CREATE POLICY read_own_memberships ON workspace_members
    FOR SELECT TO trade_app
    USING (user_id = nullif(current_setting('app.user_id', true), ''));

ALTER TABLE transaction_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE transaction_plans FORCE ROW LEVEL SECURITY;
CREATE POLICY plans_in_current_workspace ON transaction_plans
    FOR ALL TO trade_app
    USING (
        workspace_id = nullif(current_setting('app.workspace_id', true), '')
        AND EXISTS (
            SELECT 1 FROM workspace_members AS m
            WHERE m.workspace_id = transaction_plans.workspace_id
              AND m.user_id = nullif(current_setting('app.user_id', true), '')
              AND m.status = 'active'
        )
    );
```

## Billing, migration and recovery

- **Seats and subscriptions.** Accept an expiring, single-use invitation for a verified identity in the same transaction that checks the seat grant and activates membership. Lock the workspace row on PostgreSQL so simultaneous acceptances cannot claim the last seat twice. Apply the same rule to reactivation. For future billing webhooks, verify the provider signature, deduplicate the provider event ID, map its customer ID to a stored workspace subscription, and update effective grants transactionally. Preserve existing decisions and history when seat capacity is reduced.
- **Existing records.** Take and restore-test a consistent SQLite backup. Inventory record IDs, kinds, payload fingerprints, conversation IDs and submitters. Construct a reviewed ownership map from independent evidence. An actor may belong to several workspaces. Keep ambiguous records, including ambiguous conversation groups, in a restricted migration holding area. Reconcile `source = mapped + held` by kind. Import each mapped plan once with its original ID, payload and submission time. Other research records and conversation turns retain their IDs and order. An evidenced historical decision would need a distinct attributable reviewer. Seeded positions and browser flags stay out of customer history. [SQLite backup API](https://www.sqlite.org/backup.html)
- **Cutover.** Rehearse on a restored copy. Stop legacy writes for the final copy, reconcile counts, payloads, evidence links and foreign keys, then switch one application version and its database together. Route longstanding unscoped clients through a verified single-workspace mapping or require explicit workspace selection. Apply this to AI writers, plan submissions and read endpoints. Disable legacy access to unscoped private data before onboarding customers. Keep the pre-cutover snapshot read-only. Before new writes, rollback can switch back to the verified snapshot. After new writes, preserve and reconcile the delta before any rollback.
- **Operations.** Encrypt backups, restrict restore credentials, and practice restoring to an isolated database. Fulfill a workspace export from scoped queries. For offboarding, revoke sessions and invitations, stop jobs, and purge private rows and artifacts under the agreed retention policy. Track backup expiry and reapply deletion records before reopening a restored system. Agree retention, restore-time and acceptable data-loss targets with pilot customers before setting a paid service commitment.

## Release evidence

| Exercise | Required result |
| --- | --- |
| Two workspaces reuse a plan ID. A user belongs to both with different roles. A second user belongs only to A. | Lists, counts, direct reads, decisions, evidence links and downloads respect the selected workspace. Switching workspaces changes the allowed actions. A submitted foreign-workspace association fails in the database. |
| The submitter, a viewer and a revoked reviewer attempt decisions. Two valid reviewers race, then the winner retries. | Disallowed decisions write no rows. Exactly one terminal decision and its audit event persist. An identical retry returns the original response. |
| Run SQL as the production application role, reuse a connection after commit and rollback, and omit the workspace filter in a query. | Missing context yields no private rows. Workspace B cannot read or write workspace A. A revoked member cannot reuse stale context. |
| Two people accept the last seat concurrently. A billing event is replayed. | One seat is allocated. A retry cannot double-charge usage or extend an entitlement twice. |
| Run migration twice on a restored fixture containing unowned legacy data. Export A and restore a backup. | Counts and fingerprints reconcile, held records stay inaccessible, the export contains only A’s private data, and a restored workspace reproduces its decision timeline. |

Extend the existing GitHub Actions suite with SQLite and PostgreSQL isolation tests and a Chromium journey with two signed-in users. Run C++ and Python replay against tenant-owned inputs and verify result ownership at the API and artifact boundaries. [Integration workflow](https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/.github/workflows/integration.yml)
