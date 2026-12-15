# Request flows and authorization

[Architecture overview](../../ARCHITECTURE.md) · [Data architecture](data-architecture.md)

This inventory follows `main` at `dae07d3`. FastAPI mounts each API router under `/api/v1`. Its generated OpenAPI and the request models in the handlers describe the implemented API contract. The local test-admin route is deliberately omitted from the generated schema. [Router](../../backend/app/api/v1/router.py) · [Application](../../backend/app/main.py)

## Frontend callers

| Page or caller | Network route and behavior |
| --- | --- |
| `/` and shared market components | `GET /api/market/prices` calls the public Next.js quote aggregation handler. `GET /api/market/collection` rewrites to FastAPI when a backend origin is configured. Otherwise the Next.js collection handler reads a local snapshot. |
| `/login`, `/account`, shared page/header access | The account panel calls the auth routes below via the same-origin rewrite. Next.js `readAccess` also calls FastAPI directly from the server with the browser session cookie and `no-store`. Page authorization controls rendering and navigation. FastAPI independently authorizes API operations. |
| `/research`, `/approvals`, `/dashboard` | The section page renders checked-in review records and browser review state. `/research` is public. `/approvals` and `/dashboard` require a session and completed setup to render. The fixtures are independent of the legacy bearer API. |
| `/workspace` | The public demo uses bundled evidence and a plan queue in `sessionStorage`. It exercises the workstation flow within a browser tab. |
| `/workspaces/{workspace_id}/reviews` | The Next.js server checks the session and fetches the filtered queue directly from FastAPI with the forwarded cookie. The client decision form posts through the rewrite and keeps its retry key for the lifetime of the mounted form. |

[Market components](../../frontend/app) · [Page access rules](../../frontend/lib/access.ts) · [Server access](../../frontend/lib/server-access.ts) · [Section records](../../frontend/lib/review-records.ts) · [API client](../../frontend/lib/api.ts)

## Authentication and workspace review sequence

```mermaid
sequenceDiagram
    actor User as Browser user
    participant Next as Next.js
    participant Google as Google Identity Services
    participant API as FastAPI
    participant DB as Application database
    User->>Next: Request Google challenge
    Next->>API: Rewrite POST auth/google/challenge
    API->>DB: Store challenge digest, nonce and expiry
    API-->>User: Challenge cookie and public login parameters via Next.js
    User->>Google: Sign in using the browser SDK
    Google-->>User: ID token in JavaScript callback
    User->>Next: POST auth/google with ID token and challenge cookie
    Next->>API: Rewrite credential request
    API->>API: Verify signature and claims
    API->>DB: Consume challenge, resolve user and create session
    API-->>User: HttpOnly session cookie via Next.js
    opt First workspace setup
        User->>Next: POST auth/onboarding
        Next->>API: Rewrite with session cookie
        API->>DB: Create workspace and owner membership once
    end
    User->>Next: Open a workspace review URL
    Next->>API: Check session and request scoped plan queue
    API->>DB: Check active membership and read workspace plans
    API-->>Next: Queue or authorization failure
    Next-->>User: Render queue or page error
    opt Reviewer submits a decision
        User->>Next: POST decision with idempotency key
        Next->>API: Rewrite with session cookie
        API->>DB: Check membership, reviewer role and plan, then commit decision and audit
        API-->>User: Recorded decision or API error via Next.js
    end
```

Google sign-in uses the browser SDK's ID-token callback. FastAPI checks Google signing keys and token claims, then consumes the matching unexpired challenge in the login transaction. The current session cookie uses path `/`. The challenge and older session cookie use `/api/v1/auth`. Cookies are HttpOnly and SameSite=Lax, with Secure enabled for the production configuration. Account and workspace responses carry `Cache-Control: private, no-store`. The configured-origin check applies to cookie-backed writes. FastAPI's host and CORS middleware apply at the API boundary. The legacy bearer helper is a separate researcher/admin path. [Account handlers](../../backend/app/api/v1/endpoints/account.py) · [Bearer helper](../../backend/app/core/security.py) · [Middleware](../../backend/app/main.py)

## API inventory

Paths below are relative to `/api/v1` except where stated. Public routes need no account or bearer credential. The API uses the requested workspace ID for selection and looks up active membership from the signed-in user for authorization.

| Method and path | Caller, authorization, and persistence |
| --- | --- |
| `GET /auth/methods` | Account panel. Public configuration flags. The local test option depends on development and loopback gating. |
| `POST /auth/google/challenge`, `POST /auth/google` | Google browser component and account panel. Configured origin. Insert and consume `google_login_challenges`, resolve `users`, create `account_sessions`, and return the signed-in account. |
| `GET /auth/session` | Account panel and server access check. Valid session. Read `account_sessions`, `users`, and active workspace membership. Can refresh the cookie path for an older session. |
| `POST /auth/onboarding`, `POST /auth/logout` | Account panel. Configured origin. Onboarding requires a session and writes `users`, `workspaces`, and `workspace_members`. Logout removes matching session and challenge rows and clears cookies. |
| `POST /auth/test-admin` | Local test UI when enabled. Configured origin, development/loopback checks, and configured test credentials. Sets up the fixture account and session using the account tables. |
| `POST /workspaces/{workspace_id}/invitations` | API/client wrapper. Active owner and configured origin. Create expiring invitation and return its token. |
| `POST /workspaces/{workspace_id}/invitations/{token}/accept` | API/client wrapper. Valid session and configured origin. Match the signed-in email and unexpired unused invitation, then update the invitation and membership in the same transaction. This grants membership to an eligible recipient before normal workspace operations. |
| `GET /workspaces/{workspace_id}/plans`, `GET /workspaces/{workspace_id}/plans/{plan_id}` | Review page uses the queue request. Detail is available through the API/client wrapper. Active member. Read plans, decisions and cited evidence scoped to the workspace. The queue supports status filters and counts. |
| `POST /workspaces/{workspace_id}/evidence` | API/client wrapper. Active owner or analyst and configured origin. Validate dated source metadata and write an evidence edition. |
| `POST /workspaces/{workspace_id}/plans` | API/client wrapper. Active owner or analyst and configured origin. Validate workspace-local evidence and commit plan, citations, optional retry record and submission audit event. |
| `POST /workspaces/{workspace_id}/plans/{plan_id}/decisions` | Review UI and API. Active reviewer different from the submitter and configured origin. Commit decision, plan status, optional retry record and audit event together. |
| `POST /transaction-plans`, `POST /ai/research`, `POST /ai/signal`, `POST /ai/summarize`, `POST /ai/chat` | Legacy researcher/admin bearer API. Frontend helper declarations exist. The inspected pages do not call these helpers. Each handler persists a `research_records` entry under a bearer subject without a workspace key. Chat stores a conversation identifier alongside individual turns. |
| `GET /orders`, `GET /positions`, `GET /transactions` | Legacy researcher/admin bearer API with frontend helper declarations. Read seeded in-memory examples. There is no authoritative ledger write behind these routes. |
| `GET /market/collection` | Public. FastAPI serves the collector's JSON snapshot with `no-store`. Missing or invalid snapshot produces `503`. The separate local Next.js handler returns an empty series if its local file is absent. |
| `GET /health`, `GET /healthz` at root | Public process and API status. Neither samples the database or verifies its schema revision. |
| `GET /openapi.json`, `GET /docs`, `GET /redoc` | Framework-generated public API descriptions and documentation UI. Swagger UI also uses `GET /docs/oauth2-redirect` at root. |

[Workspace handlers](../../backend/app/api/v1/endpoints/workspace_plans.py) · [Legacy plan handler](../../backend/app/api/v1/endpoints/transaction_plans.py) · [Research handlers](../../backend/app/api/v1/endpoints/ai_research.py) · [Market handler](../../backend/app/api/v1/endpoints/market.py)

Validation failures use FastAPI's response contract. Missing/expired sessions can return `401`, unauthorized writes `403`, and an inactive or absent workspace membership `404`. For plan submissions and decisions, the optional `Idempotency-Key` is scoped by workspace, actor, and operation. Replay uses the stored request hash and result. Content or target conflicts return `409`. The database constrains a plan to one terminal decision. Concurrent submission and invitation behavior still needs the hardening tracked in the data architecture. Legacy writers commit each record individually. The API inventory contains no mounted customer export, upload, tenant administration, task-dispatch, or WebSocket endpoint. The collector and Celery tasks have their own entry points and storage. [Task definitions](../../backend/app/tasks)
