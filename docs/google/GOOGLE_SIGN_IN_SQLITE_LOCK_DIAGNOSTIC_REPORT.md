# Google Sign-In: SQLite Locking and Runtime Configuration Report

**Project:** Trade Analysis  
**Repository:** `vitrixLab/trade`  
**Production frontend:** https://trade.thekeithhopkins.com  
**PythonAnywhere API:** https://vitrixlab.pythonanywhere.com  
**Prepared:** 6 December 2026  
**Status:** Root cause narrowed to SQLite write contention in the live worker; runtime database configuration mismatch remains to be verified.

## Executive summary

The Google sign-in challenge endpoint has reached two distinct states during recovery:

1. An earlier production error reported that `google_login_challenges` did not exist.
2. After the recovery procedure initialized the table and the challenge endpoint returned HTTP 200, a fresh PythonAnywhere error-log capture showed `sqlite3.OperationalError: database is locked` in `POST /api/v1/auth/google/challenge`.

The current fresh traceback is raised while the challenge handler executes a `DELETE` against `google_login_challenges`, before the browser submits a Google credential. It is therefore a database write-contention failure, not evidence of a Google ID-token or Google signing-key verification failure.

A separate interactive-shell diagnostic reported the configured SQLAlchemy driver as PostgreSQL, while the live web-worker traceback proves that the request handling that failure was using SQLite. Those observations cannot describe the same effective engine configuration at the same time. The PythonAnywhere web app's environment and WSGI startup path must be compared with the CLI's environment before any database migration, restore, or database URL change is attempted.

## Evidence and chronology

| Observation | What it establishes | What it does not establish |
| --- | --- | --- |
| Earlier log: `no such table: google_login_challenges` | A worker attempted the challenge operation against a SQLite database without that table | Which current worker/database configuration was active later |
| Recovery script output: backup integrity checks passed; initializer completed; challenge table existed; challenge endpoint returned HTTP 200; methods endpoint returned `google=true` | The recovery command's resolved database and the endpoint checks passed at that time | That the CLI and the live WSGI worker always use the same database |
| Fresh log capture: `sqlite3.OperationalError: database is locked` in the challenge handler's `DELETE` | The failing request was using SQLite and could not obtain the required write lock | Which other process/connection held the lock or for how long |
| Interactive CLI settings diagnostic: `postgresql+psycopg2` | That particular shell process resolved PostgreSQL settings | The effective database URL inside the PythonAnywhere web worker |
| Direct Google cert URL and PyJWT JWK fetch tests succeeded at test time | Google signing-key retrieval was reachable from the tested shell at that time | That every production login will pass Google verification |

## Request path and failure boundary

The frontend calls `POST /api/v1/auth/google/challenge` before invoking the Google Identity Services credential flow. The backend challenge handler:

1. Checks that Google sign-in is configured and that the request Origin matches `AUTH_FRONTEND_ORIGIN`.
2. Creates a random challenge key and nonce.
3. Opens a database transaction.
4. Deletes expired or superseded challenge rows.
5. Inserts the new challenge and returns the client ID and nonce.

The observed lock exception occurs during step 4. The request does not reach `verify_google()`, which fetches Google's public signing keys and validates the ID token. Repeatedly testing Google's cert endpoint will not resolve this specific SQLite lock error.

## Code-level mitigation

The SQLAlchemy engine previously used a default SQLite lock wait and configured a pool of up to 30 connections. The SQLite connection setup enabled foreign keys but did not set an explicit busy timeout.

The accompanying code change:

- Detects SQLite from the parsed SQLAlchemy URL, without changing non-SQLite behavior.
- Sets SQLite's connection timeout to 30 seconds.
- Sets `PRAGMA busy_timeout=30000` for each new SQLite connection.
- Retains foreign-key enforcement.

SQLite still permits only one writer at a time. This is a bounded wait for a transient lock, not a multi-writer solution. A persistent lock, long-running transaction, or multiple processes continuously writing to the same SQLite file still requires process/transaction investigation. Do not enable WAL or change the production database URL as an unreviewed emergency action.

## Required runtime configuration reconciliation

The CLI and WSGI worker must be shown to resolve the same intended database before any further schema operation.

### 1. Check the CLI's effective settings without printing secrets

Run from the PythonAnywhere Bash console:

```bash
cd "$HOME/trade-data"
export PYTHONPATH="$HOME/trade/backend${PYTHONPATH:+:$PYTHONPATH}"
"$HOME/trade/backend/.venv/bin/python" - <<'PY'
import os
from pathlib import Path
from app.core.config import settings
from app.db.session import engine

print("cwd:", Path.cwd())
print("DATABASE_URL environment override present:", bool(os.environ.get("DATABASE_URL")))
print("effective driver:", engine.dialect.name)
print("effective database configured:", bool(engine.url.database))
if engine.dialect.name == "sqlite" and engine.url.database:
    db = Path(engine.url.database)
    if not db.is_absolute():
        db = Path.cwd() / db
    print("effective SQLite file exists:", db.exists())
    print("effective SQLite file name:", db.name)
print("environment:", settings.ENVIRONMENT)
print("Google client ID configured:", bool(settings.GOOGLE_CLIENT_ID))
PY
```

This intentionally avoids printing the database URL, credentials, Google client ID, or secret values.

### 2. Inspect the PythonAnywhere web-app configuration privately

In the PythonAnywhere **Web** tab, inspect the environment variables configured for the web app. Check whether `DATABASE_URL`, `ENVIRONMENT`, or other settings overrides are present. Record only the database driver (SQLite or PostgreSQL), not the URL or credentials.

Inspect the configured WSGI file for its working-directory changes, `sys.path`, dotenv loading, and environment assignments. Do not paste raw configuration output into an issue or chat: WSGI files can contain secrets. Compare the web worker's intended database driver and database file identity with the CLI result above.

### 3. Check for competing processes and open handles

```bash
ps -eo pid,ppid,etime,comm | grep -E '[p]ython|[u]vicorn|[g]unicorn'
fuser -v "$HOME/trade-data/research.sqlite" 2>&1 || true
```

Use the exact SQLite path established by the web app configuration; do not assume it is `research.sqlite`. A process listing or `fuser` result is diagnostic evidence, not permission to kill processes. Identify the owner and purpose of any writer before stopping it.

## Local CLI workflow for the code change

From a local checkout with Git and the project's Python dependencies installed:

```bash
git fetch origin
git switch fix/google-signin-sqlite-locking
git pull --ff-only origin fix/google-signin-sqlite-locking

# Review the implementation and run the backend test suite.
git diff origin/main...HEAD
cd backend
python -m pytest
```

If the local environment uses a different test command, follow the repository's documented backend test instructions. Do not point local tests or migrations at the production database.

After the change is merged, update the deployment checkout and reload the PythonAnywhere web app using the repository's deployment procedure. Confirm the deployed revision before testing.

## Verification checklist

- [ ] CLI diagnostic reports the expected database driver and a configured database.
- [ ] PythonAnywhere Web-tab environment and WSGI startup resolve the same intended database as the CLI.
- [ ] Any process holding the SQLite file has been identified; no process was killed blindly.
- [ ] Backend test suite passes.
- [ ] Deployed worker is running the commit containing the SQLite timeout change.
- [ ] `POST /api/v1/auth/google/challenge` returns HTTP 200 with non-empty `client_id` and `nonce`.
- [ ] `GET /api/v1/auth/methods` returns HTTP 200 with `google: true`.
- [ ] A real browser Google sign-in completes, sets the HttpOnly session cookie, and `GET /api/v1/auth/session` returns the authenticated account.
- [ ] First-time onboarding and repeat sign-in both work.

A successful challenge response alone is not proof of a completed login.

## Operational cautions

- Do not switch the production database between SQLite and PostgreSQL until the WSGI/CLI mismatch is understood and a separately reviewed migration plan exists.
- Do not delete, recreate, or restore the production database to clear a lock.
- Do not blindly kill Python, Uvicorn, Gunicorn, collector, or scheduler processes.
- Do not share `.env`, full database URLs, credentials, Google tokens, cookies, or raw WSGI configuration.
- If lock errors persist after the timeout change, inspect transaction duration and identify concurrent writers. Consider WAL only after confirming filesystem and deployment suitability.
- Keep autonomous/live trading disabled until data freshness, persistence, authorization, and risk controls are independently verified.

## Related documentation and implementation

- [Google Sign-In Recovery Runbook](GOOGLE_SIGN_IN_RECOVERY_RUNBOOK.md)
- [Google Sign-In Deployment Findings](GOOGLE_SIGN_IN_DEPLOYMENT_FINDINGS.md)
- [Backend database engine](../../backend/app/db/session.py)
- [Google sign-in endpoint](../../backend/app/api/v1/endpoints/account.py)
- [Application settings](../../backend/app/core/config.py)
