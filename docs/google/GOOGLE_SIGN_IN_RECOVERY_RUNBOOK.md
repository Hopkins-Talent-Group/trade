# Google Sign-In Recovery Runbook

**Project:** Trade Analysis
**Repository:** `vitrixLab/trade`
**Production frontend:** `https://trade.thekeithhopkins.com`
**PythonAnywhere API:** `https://vitrixlab.pythonanywhere.com`
**Prepared:** 6 December 2026

This runbook accompanies [GOOGLE_SIGN_IN_DEPLOYMENT_FINDINGS.md](GOOGLE_SIGN_IN_DEPLOYMENT_FINDINGS.md).
It contains the hardened recovery script for the confirmed blocker: the production SQLite
database has no `google_login_challenges` table, so `POST /api/v1/auth/google/challenge`
returns HTTP 500.

**Status: not yet executed against production.** The script must run on the PythonAnywhere
account that serves the API; it was prepared and syntax-checked in the development checkout.

## What the script does

| Step | Action | Safety property |
| --- | --- | --- |
| 1 | Reads `DATABASE_URL` from `~/trade-data/.env`, backs up the SQLite database with the SQLite backup API, copies `.env` | Handles quoted URLs, ignores query strings, `umask 077`, backups are `chmod 600`; no secrets printed |
| 2 | Prints environment, frontend origin and whether the Google client ID / database URL are configured | Booleans only, never secret values |
| 3 | Stops unless `AUTH_FRONTEND_ORIGIN` is exactly `https://trade.thekeithhopkins.com` | `CORS_ORIGINS` does not authorize Google auth; the origin must match exactly |
| 4 | Runs the supported initializer `pa_site.py init vitrixlab.pythonanywhere.com` | Uses the same migration path as a fresh install; never deletes the database |
| 5 | Confirms `google_login_challenges` now exists | Verifies the actual configured database |
| 6 | Reloads the web app with the `pa` CLI when available | Falls back to a manual Web-tab reload |
| 7 | Re-tests the challenge endpoint with retries, discarding the cookie | No challenge cookie is printed or stored |
| 8 | Checks the advertised auth methods | Reports status and body only |

## Script

Save on the PythonAnywhere account (for example `~/fix_google_signin.sh`), then run
`chmod +x ~/fix_google_signin.sh && ~/fix_google_signin.sh`.

```bash
#!/usr/bin/env bash
# Run on the PythonAnywhere account that serves vitrixlab.pythonanywhere.com
set -euo pipefail
umask 077

APP_DIR="$HOME/trade/backend"
DATA_DIR="$HOME/trade-data"
DOMAIN="vitrixlab.pythonanywhere.com"
FRONTEND_ORIGIN="https://trade.thekeithhopkins.com"
STAMP="$(date +%Y%m%d-%H%M%S)"
PYTHON="$APP_DIR/.venv/bin/python"

[[ -x "$PYTHON" ]] || { echo "Missing interpreter: $PYTHON" >&2; exit 1; }
[[ -f "$DATA_DIR/.env" ]] || { echo "Missing $DATA_DIR/.env" >&2; exit 1; }

# ---------- 1. Back up the database and .env ----------
grep -qE '^DATABASE_URL=' "$DATA_DIR/.env" \
  || { echo "DATABASE_URL not found in $DATA_DIR/.env" >&2; exit 1; }
DB_URL="$(grep -E '^DATABASE_URL=' "$DATA_DIR/.env" | head -n1 | cut -d= -f2-)"
DB_URL="${DB_URL#"${DB_URL%%[![:space:]]*}"}"   # trim leading space
DB_URL="${DB_URL%"${DB_URL##*[![:space:]]}"}"   # trim trailing space
DB_URL="${DB_URL%\"}"; DB_URL="${DB_URL#\"}"    # strip double quotes
DB_URL="${DB_URL%\'}"; DB_URL="${DB_URL#\'}"    # strip single quotes
DB_URL="${DB_URL%%\?*}"; DB_URL="${DB_URL%%#*}" # drop query/fragment

case "$DB_URL" in
  sqlite:///*) DB_PATH="${DB_URL#sqlite:///}" ;;
  *) echo "DATABASE_URL is not SQLite; back it up with the appropriate tool." >&2; exit 1 ;;
esac
[[ "$DB_PATH" = /* ]] || DB_PATH="$DATA_DIR/$DB_PATH"
[[ -f "$DB_PATH" ]] || { echo "Database not found: $DB_PATH" >&2; exit 1; }

BACKUP="$DATA_DIR/research-before-google-init-$STAMP.sqlite"
"$PYTHON" - "$DB_PATH" "$BACKUP" <<'PY'
import sqlite3, sys
source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
print("Backup created:", destination)
PY
chmod 600 "$BACKUP"

ENV_BACKUP="$DATA_DIR/.env.bak.$STAMP"
cp -p "$DATA_DIR/.env" "$ENV_BACKUP"
chmod 600 "$ENV_BACKUP"

# ---------- 2. Check settings without printing secrets ----------
cd "$APP_DIR"
"$PYTHON" - <<'PY'
from app.core.config import settings
print("Environment:", settings.ENVIRONMENT)
print("Frontend origin:", settings.AUTH_FRONTEND_ORIGIN)
print("Google client ID configured:", bool(settings.GOOGLE_CLIENT_ID))
print("Database URL configured:", bool(settings.DATABASE_URL))
PY

ORIGIN="$("$PYTHON" -c 'from app.core.config import settings; print(settings.AUTH_FRONTEND_ORIGIN)')"
if [[ "$ORIGIN" != "$FRONTEND_ORIGIN" ]]; then
  echo "Set AUTH_FRONTEND_ORIGIN=$FRONTEND_ORIGIN (exact, no trailing slash) in $DATA_DIR/.env" >&2
  exit 1
fi

# ---------- 3. Initialize the schema ----------
"$PYTHON" pa_site.py init "$DOMAIN"

"$PYTHON" - "$DB_PATH" <<'PY'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
print("google_login_challenges present:", "google_login_challenges" in names)
PY

# ---------- 4. Reload the web app ----------
if command -v pa >/dev/null 2>&1; then
  pa website reload --domain "$DOMAIN"
else
  echo "pa CLI not found: reload the web app from the Web tab before re-testing." >&2
fi

# ---------- 5. Re-test the challenge endpoint (cookie is discarded) ----------
CHALLENGE_BODY="$(mktemp)"
trap 'rm -f "$CHALLENGE_BODY"' EXIT
STATUS=""
for _ in $(seq 1 15); do
  STATUS="$(curl -s -o "$CHALLENGE_BODY" -w '%{http_code}' \
    -X POST "https://$DOMAIN/api/v1/auth/google/challenge" \
    -H "Origin: $FRONTEND_ORIGIN" \
    -H "Content-Type: application/json" \
    -d '{}')"
  [[ "$STATUS" != "500" ]] && break
  sleep 2
done
echo "challenge: HTTP $STATUS"
cat "$CHALLENGE_BODY"; echo

# ---------- 6. Check advertised methods ----------
curl -s -o "$CHALLENGE_BODY" -w 'methods: HTTP %{http_code}\n' \
  "https://$DOMAIN/api/v1/auth/methods" -H "Origin: $FRONTEND_ORIGIN"
cat "$CHALLENGE_BODY"; echo

echo "Next: complete a real browser sign-in at https://trade.thekeithhopkins.com/login"
```

## Expected successful output

- `Backup created: .../research-before-google-init-<stamp>.sqlite`
- `Environment: production`, `Frontend origin: https://trade.thekeithhopkins.com`,
  both `configured` flags `True`
- `API storage initialized in ... for vitrixlab.pythonanywhere.com`
- `google_login_challenges present: True`
- `challenge: HTTP 200` with JSON containing `client_id` and `nonce`
- `methods: HTTP 200`

A 200 from the challenge endpoint is **not** a completed login. Finish with a real browser
sign-in at `https://trade.thekeithhopkins.com/login`, then confirm the session endpoint
returns the signed-in user and workspace onboarding works.

## Failure handling

| Symptom | Action |
| --- | --- |
| `Set AUTH_FRONTEND_ORIGIN=...` | Edit `~/trade-data/.env` so the value is the exact origin, no path or trailing slash, then rerun |
| Challenge returns 403 | The request `Origin` does not match `AUTH_FRONTEND_ORIGIN`; adding it to `CORS_ORIGINS` is not enough |
| Challenge returns 503 | `GOOGLE_CLIENT_ID` is missing or invalid in `~/trade-data/.env` |
| Challenge still 500 | Read the PythonAnywhere error log; do not delete or recreate the database |
| Init fails validation | Fix the reported setting and rerun; the migration transaction leaves the database unchanged on failure |

## Restore from backup

Only if the initialized database is wrong, and after stopping the web app:

```bash
"$HOME/trade/backend/.venv/bin/python" - "$HOME/trade-data/research-before-google-init-<stamp>.sqlite" \
  "$HOME/trade-data/research.sqlite" <<'PY'
import sqlite3, sys
source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
print("Restored", destination, "from", source)
PY
```

Then reload the web app.

## Completion criteria

- [ ] Production database backup exists and is verified.
- [ ] `pa_site.py init vitrixlab.pythonanywhere.com` completes successfully.
- [ ] `google_login_challenges` exists in the configured database.
- [ ] Challenge POST returns 200 with `client_id` and `nonce`.
- [ ] `https://trade.thekeithhopkins.com` is an authorized JavaScript origin for the Google web client.
- [ ] A real browser Google sign-in succeeds and sets the HttpOnly session cookie.
- [ ] The session endpoint returns the authenticated user; onboarding and repeat sign-in work.

## Security cautions

- Never print or commit `SECRET_KEY`, Google client secrets, ID tokens, session or challenge
  cookies, or database contents.
- Keep backups and `.env` copies private (`chmod 600`).
- Do not drop or recreate the production database to fix a missing table.
- Do not treat `/api/v1/health` returning 200 as proof that auth or market data is healthy.
- Keep autonomous/live trading disabled until data freshness, persistence, authorization
  and risk controls are independently verified.

## References

- [Deployment findings](GOOGLE_SIGN_IN_DEPLOYMENT_FINDINGS.md)
- [PythonAnywhere deployment guide](../pythonanywhere/deployment.md)
- [Frontend Google sign-in guide](../../frontend/docs/GOOGLE_SIGN_IN.md)
- Implementation: `backend/pa_site.py` (`initialize_storage`, `initialize`),
  `backend/app/api/v1/endpoints/account.py`, `backend/app/core/config.py`
