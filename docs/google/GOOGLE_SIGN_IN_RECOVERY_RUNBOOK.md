# Google Sign-In Recovery Runbook

**Project:** Trade Analysis  
**Repository:** `vitrixLab/trade`  
**Production frontend:** `https://trade.thekeithhopkins.com`  
**PythonAnywhere API:** `https://vitrixlab.pythonanywhere.com`  
**Prepared:** 6 December 2026

This runbook addresses the confirmed production blocker: the configured SQLite database
does not contain `google_login_challenges`, causing
`POST /api/v1/auth/google/challenge` to return HTTP 500.

**Status: not yet executed against production.** Run the script on the PythonAnywhere
account serving the API. It is deliberately fail-closed: it resolves the database using
the same Python settings/SQLAlchemy engine as the initializer, backs up that exact
database, verifies the backup, and refuses to report success unless both auth checks pass.

## Recovery procedure

1. Save the script below as `~/fix_google_signin.sh`.
2. Review `~/trade-data/.env` privately. Confirm `AUTH_FRONTEND_ORIGIN` is exactly
   `https://trade.thekeithhopkins.com`, and `GOOGLE_CLIENT_ID` is populated. Do not paste
   or share the file.
3. Run the script. It will stop if configuration, backup, schema, reload, or endpoint
   verification fails.
4. Complete an actual Google sign-in in a browser and verify the session and onboarding.

## Recovery script

The script expects the standard deployment layout:
- application: `~/trade/backend`
- production settings file: `~/trade-data/.env`
- PythonAnywhere domain: `vitrixlab.pythonanywhere.com`

It uses SQLAlchemy's resolved `engine.url.database`, not a hand-parsed copy of
`DATABASE_URL`. This accounts for environment-variable overrides and SQLAlchemy URL
parsing. The settings helper runs with `~/trade-data` as its working directory, matching
`pa_site.py`.

Save and run:

```bash
cat > "$HOME/fix_google_signin.sh" <<'BASH'
#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

APP_DIR="$HOME/trade/backend"
DATA_DIR="$HOME/trade-data"
DOMAIN="vitrixlab.pythonanywhere.com"
FRONTEND_ORIGIN="https://trade.thekeithhopkins.com"
PYTHON="$APP_DIR/.venv/bin/python"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$DATA_DIR/research-before-google-init-$STAMP.sqlite"
ENV_BACKUP="$DATA_DIR/.env.before-google-init-$STAMP"

fail() { echo "ERROR: $*" >&2; exit 1; }

[[ -x "$PYTHON" ]] || fail "Python interpreter not found: $PYTHON"
[[ -f "$DATA_DIR/.env" ]] || fail "Missing $DATA_DIR/.env"
[[ -f "$APP_DIR/pa_site.py" ]] || fail "Missing $APP_DIR/pa_site.py"
command -v curl >/dev/null 2>&1 || fail "curl is required"

# Match pa_site.py: it changes to DATA_DIR before loading Settings.
cd "$DATA_DIR"
export PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}"
export ENVIRONMENT=production
export DEBUG=false

# Resolve the database through the actual settings and SQLAlchemy engine.
DB_PATH="$("$PYTHON" - <<'PY'
from pathlib import Path
from app.core.config import settings
from app.db.session import engine

if settings.ENVIRONMENT != "production":
    raise SystemExit("ENVIRONMENT is not production")
if settings.AUTH_FRONTEND_ORIGIN != "https://trade.thekeithhopkins.com":
    raise SystemExit("AUTH_FRONTEND_ORIGIN must exactly equal https://trade.thekeithhopkins.com")
if not settings.GOOGLE_CLIENT_ID.strip():
    raise SystemExit("GOOGLE_CLIENT_ID is empty in the effective production settings")
if engine.dialect.name != "sqlite":
    raise SystemExit(f"Expected SQLite, got {engine.dialect.name}")
database = engine.url.database
if not database or database == ":memory:":
    raise SystemExit("SQLite database path is empty or in-memory")
path = Path(database)
if not path.is_absolute():
    path = Path.cwd() / path
print(path.resolve())
PY
)" || fail "Could not resolve/validate effective production settings"

[[ -f "$DB_PATH" ]] || fail "Configured database file does not exist: $DB_PATH"
echo "Effective database: $DB_PATH"
echo "Frontend origin: $FRONTEND_ORIGIN"
echo "Google client ID: configured (value not displayed)"

# Back up the exact database the initializer will use.
cp -p "$DATA_DIR/.env" "$ENV_BACKUP"
chmod 600 "$ENV_BACKUP"
"$PYTHON" - "$DB_PATH" "$BACKUP" <<'PY'
import sqlite3, sys
source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
with sqlite3.connect(destination) as check:
    result = check.execute("PRAGMA integrity_check").fetchone()[0]
if result != "ok":
    raise SystemExit(f"Backup integrity check failed: {result}")
print("Verified SQLite backup:", destination)
PY
chmod 600 "$BACKUP"
[[ -s "$BACKUP" ]] || fail "Backup file is missing or empty"
echo "Environment backup: $ENV_BACKUP"

# Confirm the backup is a valid copy of the configured database before mutation.
"$PYTHON" - "$DB_PATH" "$BACKUP" <<'PY'
import sqlite3, sys
for path in sys.argv[1:]:
    with sqlite3.connect(path) as db:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise SystemExit(f"SQLite integrity check failed for {path}: {result}")
print("Source and backup integrity checks: ok")
PY

# Initialize through the supported, transactional application migration path.
cd "$APP_DIR"
"$PYTHON" pa_site.py init "$DOMAIN"

# Verify the schema in the exact same database resolved before initialization.
cd "$DATA_DIR"
"$PYTHON" - "$DB_PATH" <<'PY'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    found = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        ("google_login_challenges",),
    ).fetchone()
if not found:
    raise SystemExit("google_login_challenges is still missing from the configured database")
print("Schema verification: google_login_challenges exists")
PY

# Reload the PythonAnywhere web worker. Do not test against a potentially stale worker.
if command -v pa >/dev/null 2>&1; then
    pa website reload --domain "$DOMAIN"
else
    echo "PythonAnywhere 'pa' CLI not found."
    echo "Reload $DOMAIN from the PythonAnywhere Web tab now."
    read -r -p "Type RELOADED after the Web tab confirms the reload: " answer
    [[ "$answer" == "RELOADED" ]] || fail "Web app reload was not confirmed"
fi

TMP_BODY="$(mktemp "$DATA_DIR/google-auth-check.XXXXXX")"
trap 'rm -f "$TMP_BODY"' EXIT

# Challenge endpoint: retry transient startup/upstream errors, but require HTTP 200
# and the two expected non-empty JSON fields. curl never saves or prints Set-Cookie.
STATUS=""
for attempt in $(seq 1 15); do
    if STATUS="$(curl --silent --show-error --connect-timeout 10 --max-time 20 \
        --output "$TMP_BODY" --write-out '%{http_code}' \
        --request POST "https://$DOMAIN/api/v1/auth/google/challenge" \
        --header "Origin: $FRONTEND_ORIGIN" \
        --header "Content-Type: application/json" --data '{}')"; then
        :
    else
        STATUS="000"
    fi

    if [[ "$STATUS" == "200" ]]; then
        "$PYTHON" - "$TMP_BODY" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception as exc:
    raise SystemExit(f"Challenge returned HTTP 200 but invalid JSON: {exc}")
if not isinstance(data, dict) or not data.get("client_id") or not data.get("nonce"):
    raise SystemExit("Challenge JSON lacks a non-empty client_id or nonce")
print("Challenge verification: HTTP 200; client_id and nonce present")
PY
        break
    fi

    echo "Challenge attempt $attempt returned HTTP $STATUS"
    case "$STATUS" in
        000|500|502|503) sleep 2 ;;
        *) cat "$TMP_BODY"; fail "Challenge endpoint returned HTTP $STATUS" ;;
    esac
done
[[ "$STATUS" == "200" ]] || {
    cat "$TMP_BODY"
    fail "Challenge endpoint did not return HTTP 200 after retries"
}

# Auth methods must also return HTTP 200 and explicitly advertise Google.
METHOD_STATUS="$(curl --silent --show-error --connect-timeout 10 --max-time 20 \
    --output "$TMP_BODY" --write-out '%{http_code}' \
    "https://$DOMAIN/api/v1/auth/methods" \
    --header "Origin: $FRONTEND_ORIGIN")" || fail "Could not reach auth methods endpoint"
[[ "$METHOD_STATUS" == "200" ]] || {
    cat "$TMP_BODY"
    fail "Auth methods endpoint returned HTTP $METHOD_STATUS"
}
"$PYTHON" - "$TMP_BODY" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception as exc:
    raise SystemExit(f"Auth methods returned invalid JSON: {exc}")
if not isinstance(data, dict) or data.get("google") is not True:
    raise SystemExit("Auth methods did not advertise google=true")
print("Auth methods verification: HTTP 200; google=true")
PY

echo
echo "RECOVERY CHECKS PASSED"
echo "Database: $DB_PATH"
echo "SQLite backup: $BACKUP"
echo "Environment backup: $ENV_BACKUP"
echo "Next: complete a real browser sign-in at https://trade.thekeithhopkins.com/login"
BASH

chmod 700 "$HOME/fix_google_signin.sh"
"$HOME/fix_google_signin.sh"
```

## Expected successful checks

The script must finish with all of the following:
- A verified SQLite backup of the effective configured database.
- `pa_site.py init vitrixlab.pythonanywhere.com` completes successfully.
- `google_login_challenges` exists in that same database.
- The web app reload is confirmed.
- Challenge POST returns HTTP 200 with non-empty `client_id` and `nonce`.
- `/api/v1/auth/methods` returns HTTP 200 with `google: true`.

A challenge response is **not** a completed login. After the script passes, sign in at
`https://trade.thekeithhopkins.com/login`. Confirm the browser receives the HttpOnly
`trade_web_session` cookie and `GET /api/v1/auth/session` returns the signed-in account.
Then test first-time onboarding and a repeat sign-in.

## Failure handling

| Symptom | Meaning / action |
| --- | --- |
| Effective origin validation fails | Correct `AUTH_FRONTEND_ORIGIN` in `~/trade-data/.env`; exact origin, no path or trailing slash |
| Google client ID empty | Set the Google Web client ID in `~/trade-data/.env`; do not print or share it |
| Effective DB path is not SQLite | Stop. Use a separately reviewed backup/recovery procedure for that database type |
| Backup integrity check fails | Stop; do not initialize or modify the database |
| Challenge HTTP 403 | Request Origin does not match `AUTH_FRONTEND_ORIGIN`; `CORS_ORIGINS` alone does not authorize it |
| Challenge HTTP 503 | The backend sees an empty `GOOGLE_CLIENT_ID`; an invalid but non-empty ID may fail later in Google GIS/browser initialization |
| Challenge remains 500 | Inspect the PythonAnywhere error log; do not drop or recreate the database |
| Challenge HTTP 200 but missing fields | Treat as failure; inspect backend response and logs |
| Methods endpoint does not return `google: true` | Treat as failure; check effective production settings and deployed worker |
| Initializer fails | Stop and inspect its error. The schema migration runs transactionally; do not assume it changed nothing without checking logs and database state |

## Restore from backup

Only restore if the migration caused a verified database problem. Stop the web app first.
Use the exact `DB_PATH` and `BACKUP` paths printed by the recovery script; do not assume
the database is named `research.sqlite`.

```bash
# Replace these with the exact paths printed by the successful backup step.
DB_PATH="$HOME/trade-data/research.sqlite"
BACKUP="$HOME/trade-data/research-before-google-init-YYYYMMDD-HHMMSS.sqlite"

"$HOME/trade/backend/.venv/bin/python" - "$BACKUP" "$DB_PATH" <<'PY'
import sqlite3, sys
source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
with sqlite3.connect(destination) as check:
    result = check.execute("PRAGMA integrity_check").fetchone()[0]
if result != "ok":
    raise SystemExit(f"Restored database integrity check failed: {result}")
print("Restore integrity check: ok")
PY
```

Reload the web app after restoring. The restore command intentionally requires the operator
to supply the exact paths rather than guessing a production database filename.

## Completion criteria

- [ ] Backup of the effective production database exists and passes SQLite integrity check.
- [ ] Supported initializer completes.
- [ ] Challenge table exists in the effective configured database.
- [ ] PythonAnywhere web app reload is confirmed.
- [ ] Challenge POST returns HTTP 200 with `client_id` and `nonce`.
- [ ] Auth methods endpoint returns HTTP 200 with `google: true`.
- [ ] Google web client has `https://trade.thekeithhopkins.com` under Authorized JavaScript origins.
- [ ] Real browser Google sign-in succeeds and sets the HttpOnly session cookie.
- [ ] Session endpoint returns the authenticated user; onboarding and repeat sign-in work.

## Security cautions

- Never print or commit `SECRET_KEY`, Google client secrets, ID tokens, session/challenge
  cookies, or database contents.
- Keep database and `.env` backups private; the script uses `umask 077` and mode `600`.
- Do not drop or recreate the production database to fix a missing table.
- Do not treat `/api/v1/health` returning 200 as proof that auth or market data is healthy.
- Keep autonomous/live trading disabled until data freshness, persistence, authorization,
  and risk controls are independently verified.

## References

- [Deployment findings](GOOGLE_SIGN_IN_DEPLOYMENT_FINDINGS.md)
- [PythonAnywhere deployment guide](../pythonanywhere/deployment.md)
- [Frontend Google sign-in guide](../../frontend/docs/GOOGLE_SIGN_IN.md)
- Implementation: `backend/pa_site.py` (`initialize_storage`, `initialize`),
  `backend/app/api/v1/endpoints/account.py`, `backend/app/core/config.py`
