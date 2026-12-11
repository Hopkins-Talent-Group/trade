#!/usr/bin/env bash
# Run on the PythonAnywhere account after uploading the verified ZIP.
# Usage: ./deploy_verified_zip.sh ~/trade-backend.zip
set -euo pipefail
umask 077

APP_ROOT="$HOME/trade"
APP_DIR="$APP_ROOT/backend"
DATA_DIR="$HOME/trade-data"
DOMAIN="vitrixlab.pythonanywhere.com"
FRONTEND_ORIGIN="https://trade.thekeithhopkins.com"
ZIP="${1:-$HOME/trade-backend.zip}"
# Artifact built from 92cf42b; rebuild and update this value when the backend changes.
EXPECTED_SHA="f24c9a6b85900d60559dd924da016527fc735ca0e7ed9c128c4a2f1a127fd9d0"
PYTHON="$APP_DIR/.venv/bin/python"
STAMP="$(date +%Y%m%d-%H%M%S)"

[[ -f "$ZIP" ]] || { echo "ZIP not found: $ZIP" >&2; exit 1; }
[[ -x "$PYTHON" ]] || { echo "Missing interpreter: $PYTHON" >&2; exit 1; }

# ---------- 1. Verify the artifact ----------
ACTUAL_SHA="$(sha256sum "$ZIP" | cut -d' ' -f1)"
if [[ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]]; then
  echo "Checksum mismatch: $ACTUAL_SHA" >&2
  echo "Expected:          $EXPECTED_SHA" >&2
  exit 1
fi
echo "ZIP checksum verified: $ACTUAL_SHA"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
"$PYTHON" -m zipfile -e "$ZIP" "$STAGE"
grep -q 'busy_timeout=30000' "$STAGE/backend/app/db/session.py" \
  || { echo "ZIP does not contain the SQLite busy_timeout fix." >&2; exit 1; }
echo "SQLite busy_timeout fix present in the ZIP."

# ---------- 2. Inspect the active web app startup (privately) ----------
PA_REPORT="$DATA_DIR/pa-website-$STAMP.txt"
if command -v pa >/dev/null 2>&1; then
  pa website get --domain "$DOMAIN" > "$PA_REPORT"
  chmod 600 "$PA_REPORT"
  echo "Saved private web-app config to: $PA_REPORT"
  sed -E 's#(://)[^@ ]*@#\1***@#g; s#((SECRET|TOKEN|KEY|PASSWORD)[A-Z_]*=)[^ ]+#\1***#gi' "$PA_REPORT" \
    | grep -iE 'command|source|working|virtualenv|database|sqlite|postgres|env' || true
else
  echo "pa CLI not found: inspect the Web tab manually." >&2
fi

# ---------- 3. Back up the database and the old code ----------
grep -qE '^DATABASE_URL=' "$DATA_DIR/.env" \
  || { echo "DATABASE_URL not found in $DATA_DIR/.env" >&2; exit 1; }
DB_URL="$(grep -E '^DATABASE_URL=' "$DATA_DIR/.env" | head -n1 | cut -d= -f2-)"
DB_URL="${DB_URL%\"}"; DB_URL="${DB_URL#\"}"; DB_URL="${DB_URL%\'}"; DB_URL="${DB_URL#\'}"
DB_URL="${DB_URL%%\?*}"
case "$DB_URL" in
  sqlite:///*) DB_PATH="${DB_URL#sqlite:///}" ;;
  *) echo "DATABASE_URL is not SQLite." >&2; exit 1 ;;
esac
[[ "$DB_PATH" = /* ]] || DB_PATH="$DATA_DIR/$DB_PATH"
[[ -f "$DB_PATH" ]] || { echo "Database not found: $DB_PATH" >&2; exit 1; }

DB_BACKUP="$DATA_DIR/research-before-deploy-$STAMP.sqlite"
"$PYTHON" - "$DB_PATH" "$DB_BACKUP" <<'PY'
import sqlite3, sys
source, destination = sys.argv[1:3]
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
print("Database backup:", destination)
PY
chmod 600 "$DB_BACKUP"

CODE_BACKUP="$DATA_DIR/backend-before-$STAMP.tgz"
tar -C "$APP_ROOT" -czf "$CODE_BACKUP" --exclude='backend/.venv' backend
chmod 600 "$CODE_BACKUP"
echo "Code backup: $CODE_BACKUP"

# ---------- 4. Deploy the ZIP over the code (the venv is untouched) ----------
cp -a "$STAGE/backend/." "$APP_DIR/"
"$PYTHON" -m pip install -q -r "$APP_DIR/requirements-pythonanywhere.txt"
echo "Code replaced and requirements installed."

# ---------- 5. Ensure the schema, then reload ----------
cd "$APP_DIR"
"$PYTHON" pa_site.py init "$DOMAIN"
if command -v pa >/dev/null 2>&1; then
  pa website reload --domain "$DOMAIN"
else
  echo "pa CLI not found: reload from the Web tab." >&2
fi

# ---------- 6. Reconcile CLI settings with the worker ----------
cd "$DATA_DIR"
export PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}"
"$PYTHON" - <<'PY'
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
    if db.exists():
        st = db.stat()
        print("effective SQLite device:inode:", f"{st.st_dev}:{st.st_ino}")
print("environment:", settings.ENVIRONMENT)
print("Google client ID configured:", bool(settings.GOOGLE_CLIENT_ID))
PY

# ---------- 7. Endpoint checks (cookies discarded) ----------
BODY="$(mktemp)"
trap 'rm -rf "$STAGE" "$BODY"' EXIT
curl -s -o "$BODY" -w 'health: HTTP %{http_code}\n' "https://$DOMAIN/api/v1/health"
curl -s -o "$BODY" -w 'challenge: HTTP %{http_code} in %{time_total}s\n' \
  -X POST "https://$DOMAIN/api/v1/auth/google/challenge" \
  -H "Origin: $FRONTEND_ORIGIN" -H "Content-Type: application/json" -d '{}'
cat "$BODY"; echo
curl -s -o "$BODY" -w 'methods: HTTP %{http_code}\n' \
  "https://$DOMAIN/api/v1/auth/methods" -H "Origin: $FRONTEND_ORIGIN"
cat "$BODY"; echo

echo "Next: in a browser, sign in at https://trade.thekeithhopkins.com/login,"
echo "check /api/v1/auth/session, then sign out and back in."
