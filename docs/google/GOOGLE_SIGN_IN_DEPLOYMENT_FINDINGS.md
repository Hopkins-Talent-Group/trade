# Google Sign-In Deployment Progress and Findings

**Project:** Trade Analysis  
**Repository:** `vitrixLab/trade`  
**Production frontend under investigation:** `https://trade.thekeithhopkins.com`  
**PythonAnywhere API:** `https://vitrixlab.pythonanywhere.com`  
**Report date:** 6 December 2026 (Manila)

## Executive summary

The custom-domain login page has been observed serving a sign-in page, and the PythonAnywhere API is reachable. Google sign-in is **not yet verified or working end to end**.

The immediate, confirmed blocker is a missing SQLite table:

```text
sqlalchemy.exc.OperationalError:
(sqlite3.OperationalError) no such table: google_login_challenges
```

The Google challenge handler reaches its database cleanup statement and fails because the production database schema has not been initialized/upgraded to include the Google account tables. The repository's supported initializer, `backend/pa_site.py init`, calls `initialize_storage()`, which creates the account metadata and runs the schema migration. This initialization has been recommended but has **not been confirmed as executed** in the production environment.

A separate configuration issue was also encountered: the market collector initially failed during settings validation because `AUTH_FRONTEND_ORIGIN` was absent or invalid. A later request reached the Google challenge handler, so configuration validation was no longer preventing that request from entering the endpoint. The exact current environment values have not been independently inspected.

## Deployment and investigation timeline

### 1. Frontend/backend connectivity and market-data symptoms

Production access logs supplied during investigation showed:

- `GET /api/v1/health` returned HTTP 200.
- Multiple `GET /api/v1/market/collection` requests returned HTTP 503 quickly.
- A request to `/` returned HTTP 502.
- Another market collection request returned HTTP 502 after approximately 40.8 seconds.

Interpretation:

- The health endpoint responding does not establish that market-data storage or collection is healthy.
- The fast 503 responses are consistent with the documented API behavior when the market snapshot is missing, unreadable, or malformed.
- The 40.8-second 502 indicates a separate slow/upstream failure requiring the PythonAnywhere error log for diagnosis.
- These log entries alone do not identify the cause of the 502.

The deployment guide documents manual market collection on the PythonAnywhere Free profile:

```bash
cd ~/trade/backend
.venv/bin/python pa_site.py collect
```

### 2. Collector blocked by production configuration validation

The first reported collector invocation failed while importing `app.core.config.settings`:

```text
pydantic_core.ValidationError
Set AUTH_FRONTEND_ORIGIN to the exact HTTPS frontend origin or local development origin
```

This is a startup/configuration validation failure. It occurs before market collection begins, so it is not evidence of a provider outage.

The production custom-domain frontend origin is:

```dotenv
AUTH_FRONTEND_ORIGIN=https://trade.thekeithhopkins.com
```

The origin must be exact: scheme and hostname only, with no path or trailing slash.

**Important implementation detail:** `backend/app/api/v1/endpoints/account.py` uses `from_frontend()` to compare the request's `Origin` header to the single configured `AUTH_FRONTEND_ORIGIN`. Adding a domain to `CORS_ORIGINS` does not make it an accepted Google-auth origin. If the Vercel domain and custom domain both need to initiate sign-in, the current exact-single-origin check must be deliberately extended or one canonical sign-in origin selected. Do not assume that listing both origins in CORS enables both for authentication.

### 3. Google challenge route method confirmed

A GET request to:

```text
GET /api/v1/auth/google/challenge
```

returned:

```http
HTTP/1.1 405 Method Not Allowed
allow: POST
```

This is expected: the route is declared as `@router.post("/google/challenge")`. The 405 confirms the path is registered and advertises POST as the allowed method; it does not validate Google credentials or authentication.

### 4. Correct POST request exposed a server error

The following request was made from the user's terminal:

```bash
curl -i -X POST \
  https://vitrixlab.pythonanywhere.com/api/v1/auth/google/challenge \
  -H "Origin: https://trade.thekeithhopkins.com" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Observed response:

```http
HTTP/1.1 500 Internal Server Error
Content-Type: text/plain; charset=utf-8

Internal Server Error
```

### 5. PythonAnywhere traceback identified the root cause

The supplied error log identifies the failing operation in:

```text
backend/app/api/v1/endpoints/account.py
challenge()
line 120
```

The database operation attempts to remove expired or duplicate challenges:

```sql
DELETE FROM google_login_challenges
WHERE google_login_challenges.expires <= ?
   OR google_login_challenges.digest = ?
```

SQLite reports:

```text
sqlite3.OperationalError: no such table: google_login_challenges
```

**Confirmed immediate cause:** the SQLite database selected by the running application does not contain the `google_login_challenges` table. The traceback does not indicate an invalid Google redirect URI, rejected Google token, or frontend JavaScript failure.

## Relevant implementation findings

### Google sign-in flow

The repository implements Google Identity Services using an ID-token flow:

1. The frontend requests a one-time challenge with POST `/api/v1/auth/google/challenge`.
2. The backend generates a random challenge key and nonce, stores the challenge digest/nonce/expiry, and sets an HttpOnly challenge cookie.
3. Google Identity Services returns a signed ID credential to the browser.
4. The frontend posts that credential to POST `/api/v1/auth/google`.
5. The backend validates Google's signature, issuer, audience, expiry, nonce and verified email.
6. The backend creates/loads the user, establishes an HttpOnly application session, and clears the challenge cookie.
7. First-time users complete workspace onboarding.

Relevant source: `backend/app/api/v1/endpoints/account.py`.

### OAuth client configuration

For this ID-token / Google Identity Services button flow:

- Configure the OAuth client as a **Web application**.
- Add the frontend origin under **Authorized JavaScript origins**.
- **Authorized redirect URIs are not required** for this implementation; leave them empty unless the application is changed to an authorization-code redirect flow.
- The backend's `GOOGLE_CLIENT_ID` must match the web client ID used by the frontend challenge response.
- The client ID is public configuration; client secrets, session cookies, signing keys and tokens must never be committed or shared.

The existing deployment guide currently documents `https://trade-coral-ten.vercel.app` as the JavaScript origin and `AUTH_FRONTEND_ORIGIN`. The live logs and test request also show use of `https://trade.thekeithhopkins.com`. Ensure the deployed frontend, configured origin check, and Google JavaScript origins agree. The repository's current backend origin check accepts only the one exact `AUTH_FRONTEND_ORIGIN` value.

### Database initialization

The supported deployment initializer is:

```bash
cd ~/trade/backend
.venv/bin/python pa_site.py init vitrixlab.pythonanywhere.com
```

In the current repository implementation:

- `initialize_storage(engine)` creates the research records table.
- It creates all tables in `app.db.accounts.metadata`, including the Google login challenge table.
- It applies the plan/workspace schema migration and checks foreign-key integrity in a transaction.
- The initializer uses the database configured by `DATABASE_URL`.
- It reads `~/trade-data/.env` because `pa_site.py` changes the working directory to `~/trade-data` before loading settings.

Do not manually create `google_login_challenges`; use the application initializer so the complete account schema and constraints are created consistently.

## Recommended recovery procedure

The steps below are **pending actions**, not completed fixes.

### Step 1 — Confirm the database path and back it up

Inspect the database setting without printing the whole environment file or any secrets:

```bash
grep '^DATABASE_URL=' ~/trade-data/.env
```

The documented standard path is `~/trade-data/research.sqlite`. If `DATABASE_URL` points elsewhere, back up that actual SQLite database.

For the documented path, use SQLite's backup API rather than copying a live database file:

```bash
python3.11 - "$HOME/trade-data/research.sqlite" \
  "$HOME/trade-data/research-before-google-init-$(date +%Y%m%d-%H%M%S).sqlite" <<'PY'
import sqlite3
import sys

source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src:
    with sqlite3.connect(destination) as dst:
        src.backup(dst)
print("Backup created:", destination)
PY
```

Also preserve `~/trade-data/.env` securely. It contains private configuration and must not be pasted into chat or committed.

### Step 2 — Check required settings safely

```bash
cd ~/trade/backend
.venv/bin/python - <<'PY'
from app.core.config import settings

print("Environment:", settings.ENVIRONMENT)
print("Frontend origin:", settings.AUTH_FRONTEND_ORIGIN)
print("Google client ID configured:", bool(settings.GOOGLE_CLIENT_ID))
print("Database URL configured:", bool(settings.DATABASE_URL))
PY
```

Do not print the full database URL if it contains credentials. Confirm the frontend origin is exactly `https://trade.thekeithhopkins.com` if this is the intended canonical login domain.

### Step 3 — Initialize the application schema

After verifying the database path and creating the backup:

```bash
cd ~/trade/backend
.venv/bin/python pa_site.py init vitrixlab.pythonanywhere.com
```

The initializer validates settings before migration. If it fails, stop and inspect the error; do not delete or recreate the production database.

### Step 4 — Reload the web app

Only after successful initialization:

```bash
pa website reload --domain vitrixlab.pythonanywhere.com
```

### Step 5 — Re-test the challenge endpoint

```bash
curl -i -X POST \
  https://vitrixlab.pythonanywhere.com/api/v1/auth/google/challenge \
  -H "Origin: https://trade.thekeithhopkins.com" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Expected result after the schema and configuration are correct:

- HTTP 200.
- JSON response containing `client_id` and a generated `nonce`.
- A `Set-Cookie` header for the HttpOnly Google challenge cookie.

If the endpoint instead returns 503 with `Google sign-in has not been configured`, verify that `GOOGLE_CLIENT_ID` is set correctly in `~/trade-data/.env`. If it returns 403, check the exact `Origin` header against `AUTH_FRONTEND_ORIGIN`.

### Step 6 — Verify methods and complete a real browser login

Check the advertised methods:

```bash
curl -i https://vitrixlab.pythonanywhere.com/api/v1/auth/methods \
  -H "Origin: https://trade.thekeithhopkins.com"
```

Then, in a browser:

1. Open `https://trade.thekeithhopkins.com/login`.
2. Open Developer Tools → Network and Console.
3. Confirm the challenge POST succeeds.
4. Complete Google sign-in with an authorized/test user.
5. Confirm the credential POST succeeds and the application sets its HttpOnly session cookie.
6. Confirm the session endpoint returns the signed-in user.
7. Complete first-time workspace onboarding if prompted.
8. Sign out and sign back in to confirm the session lifecycle.

Do not use a bare curl challenge response as proof of a completed login; a real browser sign-in is required to validate the Google credential and cookie exchange.

## Current status matrix

| Area | Finding | Status |
|---|---|---|
| Custom-domain login page | Previously observed serving the sign-in page | Partially verified |
| PythonAnywhere health route | User logs show HTTP 200 | Verified at reported timestamp |
| Market collection | Repeated 503; collector initially blocked by settings validation | Unresolved |
| Root/upstream 502 | One 40.8-second request in supplied logs | Unresolved |
| Google challenge route | GET returns 405 with Allow: POST | Route/method confirmed |
| Google challenge POST | Returns HTTP 500 | Failing |
| Root cause of challenge 500 | Missing `google_login_challenges` SQLite table | Confirmed |
| Production schema initialization | Recommended; no successful run output supplied yet | Pending |
| Google client ID | Not independently inspected | Unverified |
| Google JavaScript origin | Must include custom login origin | Needs confirmation |
| Google redirect URI | Not required by current ID-token flow | Confirmed by implementation |
| Google credential verification | No successful browser exchange supplied | Unverified |
| HttpOnly session and onboarding | No successful end-to-end evidence supplied | Unverified |

## Completion criteria

Google sign-in should only be marked operational after all of the following are observed:

- [ ] Production database backup exists and is verified.
- [ ] `pa_site.py init vitrixlab.pythonanywhere.com` completes successfully against the intended database.
- [ ] The challenge POST returns HTTP 200 with a client ID and nonce.
- [ ] The Google client ID is the intended Web application client.
- [ ] The custom-domain JavaScript origin is authorized in Google Cloud.
- [ ] The custom-domain request origin passes backend validation.
- [ ] A real Google sign-in completes successfully in the browser.
- [ ] The backend issues an HttpOnly session cookie.
- [ ] The session endpoint returns the authenticated user.
- [ ] First-time workspace onboarding and subsequent sign-in both work.

## Security and operational cautions

- Never expose `SECRET_KEY`, Google client secrets, ID tokens, session cookies, challenge cookies, or private database contents.
- Do not drop or recreate the production SQLite database to resolve a missing table.
- Back up the database before initialization/migration.
- Do not treat HTTP 200 from `/api/v1/health` as proof that authentication or market data is healthy.
- Keep autonomous/live trading disabled until market-data freshness, persistence, authorization and risk controls are independently verified.

## Evidence and source references

- User-provided PythonAnywhere access logs dated 5 December 2026.
- User-provided collector traceback showing `AUTH_FRONTEND_ORIGIN` validation failure.
- User-provided GET challenge response: HTTP 405, `Allow: POST`.
- User-provided POST challenge response: HTTP 500.
- User-provided PythonAnywhere error-log traceback identifying missing `google_login_challenges`.
- Repository implementation: `backend/app/api/v1/endpoints/account.py`.
- Repository implementation: `backend/app/core/config.py`.
- Repository implementation: `backend/pa_site.py` (`initialize_storage`, `initialize`, `init` command).
- Deployment guide: `docs/pythonanywhere/deployment.md`.
- Frontend sign-in guide: `frontend/docs/GOOGLE_SIGN_IN.md`.

---

**Final assessment:** The current failure is localized to production database schema initialization. The next safe action is to back up the configured SQLite database and run the repository's supported `pa_site.py init` command. No successful migration or end-to-end Google sign-in has yet been evidenced, so this report deliberately records the fix as pending rather than complete.
