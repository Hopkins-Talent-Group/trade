# Google Sign-In Production Incident Findings

**Date:** 2026-12-08  
**Repository:** `vitrixLab/trade`  
**Production frontend:** `https://trade.thekeithhopkins.com`  
**PythonAnywhere backend:** `https://vitrixlab.pythonanywhere.com`  
**Tracking issue:** [#25 — Fix Google Sign-In verification 503 on PythonAnywhere and audit GIS popup integration](https://github.com/vitrixLab/trade/issues/25)  
**Status:** Investigation documented; root cause of credential-verification 503 not yet confirmed.

## 1. Executive summary

Google Sign-In is partially operational in production. The login page loads, the Google account chooser appears, and the backend challenge endpoint successfully issues a nonce and secure challenge cookie. The subsequent credential-verification request to `POST /api/v1/auth/google` fails with HTTP 503 and the frontend displays:

> Google verification is temporarily unavailable.

The deployed verifier explicitly maps `PyJWKClientConnectionError` to this 503 response. However, tests run from the PythonAnywhere Bash virtual environment successfully retrieved Google's JWKS using both `curl` and PyJWT 2.15.1. Therefore, general outbound connectivity failure and a universal PyJWT/JWKS failure are not established. A difference between the live web worker and the tested CLI environment, a worker-specific/transient failure, or another runtime discrepancy remains to be investigated.

The frontend also reports duplicate Google Identity Services initialization and a Cross-Origin-Opener-Policy popup messaging warning. These deserve separate investigation, but neither has been shown to cause the backend 503.

No production code, database, OAuth configuration, dependencies, or PythonAnywhere Web configuration was changed during this investigation.

## 2. Confirmed production configuration

The PythonAnywhere deployment configuration file exists at:

`/home/vitrixlab/trade-data/.env`

Observed permissions and modification time:

- Permissions: `600`
- Modified: `2026-12-05 22:01:42 UTC`

Only key names were inspected; secret values were not displayed. Present keys:

- `GOOGLE_CLIENT_ID`
- `SECRET_KEY`
- `ALLOWED_HOSTS`
- `CORS_ORIGINS`
- `DATABASE_URL`
- `MARKET_DATA_DIR`
- `AUTH_FRONTEND_ORIGIN`

The settings were loaded after setting the working directory to `~/trade-data`, adding `~/trade/backend` to Python's import path, and applying the production environment overrides used by the deployment launcher.

Observed settings:

| Setting | Observed value |
|---|---|
| Environment | `production` |
| Frontend origin | `https://trade.thekeithhopkins.com` |
| CORS origins | Custom domain and legacy `https://trade-coral-ten.vercel.app` |
| Google Client ID | Configured (value not reproduced here) |
| Debug | `False` |
| Database driver | SQLite |
| Database path | `/home/vitrixlab/trade-data/research.sqlite` |

The CLI inspection establishes what the production settings loader reads under that invocation. It does not by itself prove that the running web worker uses the same process environment or database connection.

## 3. Database schema inspection

The production SQLite file was inspected in read-only mode. All five account/authentication tables checked were present:

| Table | Result |
|---|---|
| `users` | Exists |
| `workspaces` | Exists |
| `workspace_members` | Exists |
| `account_sessions` | Exists |
| `google_login_challenges` | Exists |

This rules out absence of these tables in the inspected SQLite file. It does not prove that the live worker is connected to this exact file. No migrations, initialization, or database writes were performed.

## 4. Live endpoint observations

| Request | Result | Interpretation |
|---|---:|---|
| `POST /api/v1/auth/challenge` | 404 | Incorrect/obsolete route tested initially |
| `POST /api/v1/auth/google/challenge` | 200 | Correct challenge route succeeds |
| `GET /api/v1/health` | 200 | Application health route responds |
| `GET /api/v1/auth/google` | 405 | Google route exists; GET is not an allowed method |
| `POST /api/v1/auth/google` | 503 | Credential verification unavailable |
| `GET /api/v1/auth/session` | 401 while logged out | Expected unauthenticated result; not independently a defect |
| `GET /openapi.json` | 404 | Root OpenAPI path is not configured |
| `GET /docs` | 404 | Root docs path is not configured |

The deployed `app/main.py` inspection showed:

- OpenAPI URL: `/api/v1/openapi.json`
- Docs URL: `/api/v1/docs`
- API router mounted with prefix `/api/v1`

The correct challenge route is:

`POST /api/v1/auth/google/challenge`

It is not `/api/v1/auth/challenge`. The initial 404 was caused by testing the wrong path.

### Successful challenge response

The correct challenge request returned HTTP 200 and JSON containing:

- Configured Google Client ID
- A generated nonce

The response set a `trade_google_challenge` cookie with these observed attributes:

- `HttpOnly`
- `Secure`
- `SameSite=Lax`
- `Path=/api/v1/auth`
- `Max-Age=600`

CORS response headers allowed the exact frontend origin and credentials. The cookie value and nonce are deliberately omitted from this report.

## 5. Browser observations

The supplied browser screenshot and accompanying inspection report show:

1. Google account chooser appears.
2. After account selection, `POST /api/v1/auth/google` returns HTTP 503.
3. The UI displays “Google verification is temporarily unavailable.”
4. `GET /api/v1/auth/session` returns 401 when no authenticated session exists.
5. Google Identity Services logs a warning that `google.accounts.id.initialize()` is called multiple times.
6. Browser console reports a Cross-Origin-Opener-Policy warning involving `window.postMessage`.
7. Network panel reports a finish duration of approximately 37.84 seconds.

The 401 is expected before authentication. The GIS initialization warning and COOP warning require frontend investigation but have not been demonstrated to cause the backend 503. The network duration is an observation, not proof of a particular timeout.

## 6. Deployed verifier implementation

The inspected deployed source file is:

`backend/app/api/v1/endpoints/account.py`

The relevant implementation:

- Constructs `jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=15)`.
- Calls `get_signing_key_from_jwt(credential)`.
- Decodes the JWT with RS256.
- Validates the configured Google Client ID as audience.
- Accepts Google issuer values `accounts.google.com` and `https://accounts.google.com`.
- Requires `exp`, `iat`, `sub`, `email`, and `nonce`.
- Uses strict audience validation.
- Maps `PyJWKClientConnectionError` to HTTP 503 with the generic temporary-unavailability message.
- Maps `PyJWTError` to HTTP 401.
- Subsequently checks that the email is verified and that email, subject, and nonce have valid types/lengths.

This mapping explains the observed 503 if the worker raises `PyJWKClientConnectionError`. The browser-facing message does not expose the underlying exception details.

## 7. JWKS and dependency tests from PythonAnywhere CLI

### curl

A request to:

`https://www.googleapis.com/oauth2/v3/certs`

returned HTTP 200 in approximately 0.077 seconds. The response contained a JSON `keys` array.

### PyJWT

Using the PythonAnywhere backend virtual environment:

- PyJWT: `2.15.1`
- PyJWKClient source: `~/trade/backend/.venv/lib/python3.11/site-packages/jwt/jwks_client.py`
- Constructor supports a timeout argument.
- `PyJWKClient.get_jwk_set(refresh=True)` succeeded.
- Two signing keys were returned.

### Installed packages

- PyJWT 2.15.1
- cryptography 51.0.0
- `requests` not installed
- `urllib3` not installed

The direct PyJWT JWKS retrieval succeeded despite the absence of `requests` and `urllib3`; their absence is not, by itself, an explanation for the observed 503.

### Error log search

A grep for Google/JWKS/PyJWK/certificate/timeout terms in:

`/var/log/vitrixlab.pythonanywhere.com.error.log`

returned no matches. This is inconclusive until the PythonAnywhere Web tab's actual worker error-log path and logging destination are confirmed.

## 8. Root-cause assessment

### Confirmed

- Google challenge generation works through the live backend.
- The live backend accepts the configured frontend origin for the challenge request.
- The Google verification endpoint is registered.
- The frontend receives the Google account chooser.
- The credential-verification POST returns 503.
- The deployed code maps JWKS connection errors to that 503.
- JWKS retrieval succeeds from the tested Bash virtual environment.

### Not yet confirmed

- Whether the live web worker uses the same Python executable, virtualenv, installed dependencies, source checkout, environment, and outbound-network path as the Bash CLI.
- Whether the web worker actually raises `PyJWKClientConnectionError` on each failed attempt, or whether a transient failure occurred.
- Whether the worker's JWKS cache or network behavior differs from the CLI test.
- Whether the browser's challenge cookie is included in the credential POST.
- Whether the duplicate GIS initialization warning affects the frontend credential callback.
- Whether the COOP warning affects the selected GIS popup mode.
- Whether the 37.84-second network duration is related to the verifier failure.

### Most useful current hypothesis

A runtime or execution-context discrepancy between the PythonAnywhere web worker and the successful Bash CLI test is the leading investigation path. This is a hypothesis, not a confirmed root cause.

## 9. Recommended remediation plan

### Priority 1 — Identify the live worker runtime

From PythonAnywhere Web tab, record:

- Application type (ASGI/WSGI or platform-specific configuration)
- Python version
- Configured virtualenv path
- Source/code directory
- Startup/WSGI/ASGI configuration file or command
- Actual error-log path
- Last reload time/state

Compare worker runtime and source against the successful CLI environment. The absence of a Git repository in the inspected `~/trade/backend` directory means `git rev-parse` could not establish a deployed revision from that location.

### Priority 2 — Capture sanitized verifier diagnostics

Add narrowly scoped server-side logging around JWKS retrieval and JWT decoding. Capture:

- Exception class
- Safe exception message/context, after reviewing it for secrets
- Whether failure occurred during JWKS retrieval or JWT claim validation
- Worker process/runtime identity sufficient to compare environment and interpreter

Never log the raw Google ID token, credential request body, nonce, challenge cookie, session cookie, secrets, or full authorization headers.

Do not replace the specific exception handling with a generic success path. Preserve the distinction between temporary JWKS unavailability (503) and invalid credentials/claims (401).

### Priority 3 — Validate request/cookie contract

Use browser Network tools to confirm:

- Challenge request goes to `/api/v1/auth/google/challenge`.
- Challenge and credential requests both include credentials (`credentials: "include"` or equivalent).
- The challenge cookie is sent with `POST /api/v1/auth/google`.
- The backend receives the cookie and validates its stored digest/nonce.
- No cookie or token values are copied into logs or issue comments.

### Priority 4 — Audit GIS initialization

Search the frontend for all `google.accounts.id.initialize()` call sites and script-loading callbacks. Ensure initialization is controlled and not repeated unnecessarily across component renders or remounts. Verify that the credential callback submits only once per user action.

### Priority 5 — Review popup security headers

Inspect actual frontend response headers and determine the GIS integration mode. Evaluate whether `Cross-Origin-Opener-Policy: same-origin-allow-popups` is appropriate for the specific popup flow. Do not change headers solely based on a console warning; reproduce and verify the effect.

### Priority 6 — End-to-end regression tests

Test:

- Successful challenge and cookie issuance
- Valid Google token verification
- Wrong audience, issuer, signature, expiry, and nonce
- Missing/expired/replayed challenge
- JWKS network failure and correct 503 mapping
- Session creation, session read, onboarding, logout
- GIS initialization lifecycle and popup callback behavior

Document deployment, smoke-test, and rollback steps.

## 10. Safety and operational constraints

Until the root cause is established:

- Do not reinitialize production storage.
- Do not run migrations merely because authentication fails.
- Do not change Google Cloud OAuth client settings without evidence.
- Do not install unrelated packages as a speculative fix.
- Do not blindly increase JWKS timeouts or suppress 503 errors.
- Do not expose tokens, cookies, nonces, client secrets, or signing material.
- Back up production data before any future schema or storage mutation.

## 11. Current status and tracking

GitHub issue [#25](https://github.com/vitrixLab/trade/issues/25) tracks the investigation, implementation requirements, and acceptance criteria.

**No fix has been applied.** This document records observed evidence and distinguishes confirmed facts from hypotheses. The next required input is the PythonAnywhere Web-tab worker configuration and the corresponding live worker traceback during a failed sign-in.
