# Deploy the research API on PythonAnywhere Free

This profile runs FastAPI as one native ASGI worker and keeps research records in a private SQLite database. The frontend and its USD price feed run on Vercel. These instructions target a new free account and Python 3.11. PythonAnywhere describes ASGI hosting as experimental, with limited management UI and provisional pricing. [ASGI hosting guide](https://help.pythonanywhere.com/pages/ASGICommandLine/)

A clean Python 3.11 installation of the web requirements used about 91 MiB locally on Linux ARM64. Budget separately for the PythonAnywhere CLI, SQLite files and backups. Actual usage depends on the host image and architecture.

## Free account limits

Checked 2 December 2026 against the provider's published limits.

| Resource | What it means for this project |
| --- | --- |
| One web app, one worker, one-month expiry | Use the account's HTTPS subdomain. Check the expiry and renew the app monthly. An existing site can occupy the only slot. [Free accounts](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) · [Expiry and renewal](https://blog.pythonanywhere.com/129/) |
| 512 MiB account disk, two consoles | The code, virtual environment, stored data and supporting tools share the quota. Install only the web requirements with pip caching disabled. Check disk usage on the Files page. [Disk quota](https://help.pythonanywhere.com/pages/DiskQuota/) |
| 100 CPU-seconds per day for consoles and tasks | This quota affects installs and manual collection. The web app is outside that particular CPU allowance. [CPU accounting](https://help.pythonanywhere.com/pages/WhatAreCPUSeconds/) |
| SQLite storage | Use the supplied SQLite profile for light write traffic. PythonAnywhere cautions about SQLite on its network filesystem. Hosted PostgreSQL is a paid add-on. New free accounts do not include MySQL. [Database options](https://help.pythonanywhere.com/pages/KindsOfDatabases/) |
| Restricted outbound HTTP(S) | The collector uses `api.gold-api.com`, `api.frankfurter.dev` and `api.binance.us`. All three appear on the free-account allowlist. Verify provider responses from the chosen region. Other quote providers in the Next.js frontend are contacted by Vercel. [Outbound allowlist](https://www.pythonanywhere.com/whitelist/) |
| Background jobs | New free accounts have no scheduled tasks. Always-on workers require a paid account. Accounts created before 15 January 2026 in the US or 8 January 2026 in the EU retain one daily task and MySQL. The five-minute VPS collector, Redis and Celery are outside this profile. [Scheduled tasks](https://help.pythonanywhere.com/pages/ScheduledTasks/) · [Always-on tasks](https://help.pythonanywhere.com/pages/AlwaysOnTasks/) · [Free accounts](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) |

## Sync backend development with Git

Use the [issue #55 console checkout](https://github.com/vitrixLab/trade/issues/55#pythonanywhere-bash-console-sync) in a PythonAnywhere Bash console. For the first checkout only, run the following command. Leave any existing directory intact.

```bash
git clone --depth 1 --single-branch --branch fix/55-pythonanywhere-backend https://github.com/vitrixLab/trade.git "$HOME/trade-sync"
```

For subsequent updates, run this block. It stops on edits, a changed remote or tracking branch, or a history that cannot fast-forward. Compare the printed commit with the PR head. The checkout contains the backend, its launcher and the Python 3.11 web requirements. Syncing leaves the running app, its environment and private SQLite data alone.

```bash
(
  set -eu
  dir="$HOME/trade-sync"
  branch=fix/55-pythonanywhere-backend
  test ! -L "$dir" && test ! -L "$dir/.git" || exit 1
  test -d "$dir/.git"
  cd "$dir"
  test "$(git remote get-url origin)" = https://github.com/vitrixLab/trade.git
  test "$(git symbolic-ref --short HEAD)" = "$branch"
  test "$(git rev-parse --abbrev-ref '@{u}')" = "origin/$branch"
  edits=$(git status --porcelain --untracked-files=all)
  test -z "$edits" || { echo "Preserve local edits before syncing." >&2; exit 1; }
  git fetch --no-tags origin "refs/heads/$branch:refs/remotes/origin/$branch"
  git merge-base --is-ancestor HEAD "origin/$branch"
  git merge --ff-only --no-overwrite-ignore "origin/$branch"
  git rev-parse HEAD
)
```

## Install the API

Only proceed for an approved deployment on a confirmed account with an available ASGI slot. Check both `pa webapp list` and `pa website get`. Preserve any existing WSGI site. Use a separate release checkout at `~/trade` and record the full approved main commit from the successful CI run. Never point the worker at the development checkout.

1. For a new installation, set `RELEASE_SHA` to that full commit. Stop if `~/trade` already exists. Run each installation step only after the previous one succeeds.

   ```bash
   (
     set -eu
     : "${RELEASE_SHA:?Set the approved main commit first}"
     test ! -e "$HOME/trade"
     git clone --single-branch --branch main https://github.com/vitrixLab/trade.git "$HOME/trade"
     cd "$HOME/trade"
     git merge-base --is-ancestor "$RELEASE_SHA" origin/main
     git switch --detach "$RELEASE_SHA"
     test "$(git rev-parse HEAD)" = "$RELEASE_SHA"
     cd backend
     python3.11 -m venv .venv
     .venv/bin/python -m pip install --no-cache-dir -r requirements-pythonanywhere.txt
     .venv/bin/python -m pip check
   )
   ```

2. Set the domain for your account. US accounts use `$USER.pythonanywhere.com` and EU accounts use `$USER.eu.pythonanywhere.com`. Initialize the state directory with your assigned domain.

   ```bash
   cd "$HOME/trade/backend"
   trade_domain="$USER.pythonanywhere.com"  # EU: "$USER.eu.pythonanywhere.com"
   .venv/bin/python pa_site.py init "$trade_domain"
   ```

   Initialization generates a private signing key in `~/trade-data/.env`, restricts accepted hosts to the chosen domain, and creates the `research_records` table in `~/trade-data/research.sqlite`. It runs one market collection if the configured snapshot is missing or malformed. It prints the result for each feed on that run. Repeating initialization preserves the key, existing records and a valid snapshot. The same-origin Vercel proxy works with the generated empty CORS origin list. Back up the private configuration and an SQLite-consistent copy of the database before migrating or replacing the account.

3. Generate a PythonAnywhere API token in **Account → API Token**, then open a **fresh Bash console** so the `pa` CLI can authenticate. Set `trade_domain` again for your region. Check the Web page and `pa website get` for an existing site before allocating the free slot. Use the CLI for the ASGI app. [PythonAnywhere ASGI setup](https://help.pythonanywhere.com/pages/ASGICommandLine/)

   ```bash
   trade_domain="$USER.pythonanywhere.com"  # EU: "$USER.eu.pythonanywhere.com"
   command -v pa || python3.11 -m pip install --user --no-cache-dir pythonanywhere
   pa website get
   pa website create --domain "$trade_domain" --command "$HOME/trade/backend/.venv/bin/python $HOME/trade/backend/pa_site.py serve"
   pa website get --domain "$trade_domain"
   ```

   The launcher binds Uvicorn to the Unix socket supplied by PythonAnywhere in `DOMAIN_SOCKET`. On subsequent code updates, install any changed requirements, rerun `init` and use `pa website reload --domain "$trade_domain"`. The detailed `get` output gives the server and error log paths.

## Collect market observations

Run one collection from Bash. The launcher reads the same `MARKET_DATA_DIR` as the API, stores the observations database there and atomically publishes `latest.json`. The default location is `~/trade-data/market`.

```bash
cd "$HOME/trade/backend"
.venv/bin/python pa_site.py collect
```

Check each symbol's returned status. The command exits with status 1 if any feed is empty or fails. A missing, unreadable or malformed snapshot gives HTTP 503. A published snapshot can have a failed retrieval or an earlier observation for an individual feed. Its source date and last attempt show what is current. New free accounts require another manual run to refresh this file on the host. If five-minute collection is required, run the collector on a separate scheduled host and arrange delivery of its completed snapshot, or use the documented VPS deployment. The Vercel market tickers refresh independently.

## Connect and verify

The deployed hostname is `vitrixlab.pythonanywhere.com`. On 3 December 2026 (Manila), its public health endpoint returned HTTP 200 for version `1.0.0` with research mode enabled and autonomous execution disabled. [Backend health](https://vitrixlab.pythonanywhere.com/api/v1/health) · [Deployed API schema](https://vitrixlab.pythonanywhere.com/api/v1/openapi.json)

Run these checks against your assigned hostname. The expected statuses are 200 for health, 401 for positions without a researcher credential, and 200 for a published collection.

```bash
curl -fsS "https://$trade_domain/api/v1/health"
curl -sS -o /dev/null -w '%{http_code}\n' "https://$trade_domain/api/v1/positions"
curl -fsS "https://$trade_domain/api/v1/market/collection"
```

Vercel builds default to `https://vitrixlab.pythonanywhere.com`. For another backend, set `BACKEND_ORIGIN` to its HTTPS origin in the target environment and redeploy. Check `/api/v1/health`, `/api/v1/positions` and `/api/market/collection` through the Vercel preview before promoting it. The private endpoints require a signed researcher credential. [Frontend deployment](../vercel/deployment-report.md)

## Enable Google sign-in and onboarding

The deployed app uses a Google Identity Services button on Vercel. FastAPI issues a one-time challenge, verifies the signed Google ID token and creates the application's HttpOnly session. The steps below update the existing `vitrixlab` PythonAnywhere site. For a new account, complete **Install the API** first. [Google token verification](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

1. **Create the Google web client.** Open Google Auth Platform. Set the app name and support email under **Branding** and choose **External** under **Audience** for personal Gmail accounts. You can add your Gmail address under **Test users** during rollout. Under **Clients**, create or select a **Web application** and add exactly `https://trade-coral-ten.vercel.app` under **Authorized JavaScript origins**. Leave **Authorized redirect URIs** empty for this flow. Copy the public **Client ID** ending in `.apps.googleusercontent.com`. The browser callback uses the client ID alone. [Google client setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)

2. **Verify the release checkout.** Confirm the registered ASGI command uses `~/trade/backend/pa_site.py serve`. Stop if the location is unmanaged, dirty or points to another repository. Preserve any older installation for a separately approved migration. Record the running revision, virtual environment and effective database. Back up settings and the actual SQLite file privately and verify restore on a copy. Set `RELEASE_SHA` to the full approved main commit and `SQLITE_FILE` to the confirmed database path. Stop writes before updating.

   ```bash
   (
     set -eu
     umask 077
     : "${RELEASE_SHA:?Set approved main commit}" "${SQLITE_FILE:?Set verified SQLite path}"
     cd "$HOME/trade"
     test -d .git
     test "$(git remote get-url origin)" = https://github.com/vitrixLab/trade.git
     edits=$(git status --porcelain)
     test -z "$edits"
     git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
     git merge-base --is-ancestor "$RELEASE_SHA" origin/main
     git merge-base --is-ancestor HEAD "$RELEASE_SHA"
     backup_dir=$(mktemp -d "$HOME/trade-data/backup-google-XXXXXXXX")
     git rev-parse HEAD > "$backup_dir/previous-commit"
     cp -p "$HOME/trade-data/.env" "$backup_dir/.env"
     sqlite3 -readonly "$SQLITE_FILE" ".backup '$backup_dir/research.sqlite'"
     test "$(sqlite3 -readonly "$backup_dir/research.sqlite" 'PRAGMA integrity_check')" = ok
     git switch --detach --no-overwrite-ignore "$RELEASE_SHA"
     test "$(git rev-parse HEAD)" = "$RELEASE_SHA"
     cd backend
     .venv/bin/python -m pip install --no-cache-dir -r requirements-pythonanywhere.txt
     .venv/bin/python -m pip check
   )
   ```

   If checks fail, stop before initialization. For rollback, keep writes paused, switch the release checkout back to the recorded commit, restore the previous environment and settings, and restore the verified database backup if migration requires it. Reload the confirmed ASGI site and recheck health and authentication before resuming writes.

3. **Configure the backend.** Run `nano ~/trade-data/.env`. Add or update the following entries once, replacing the client ID with the one you copied. Keep the generated `SECRET_KEY`, database path, allowed hosts and market settings. The launcher reads this file from `~/trade-data`. Vercel gets the public client ID from the backend's challenge response.

   ```dotenv
   GOOGLE_CLIENT_ID=YOUR_WEB_CLIENT_ID.apps.googleusercontent.com
   AUTH_FRONTEND_ORIGIN=https://trade-coral-ten.vercel.app
   CORS_ORIGINS=["https://trade-coral-ten.vercel.app"]
   ```

4. **Initialize and reload the existing ASGI app.** Run these from the PythonAnywhere Bash console. In Vercel, the production frontend defaults to this backend. If you set `BACKEND_ORIGIN` explicitly, use `https://vitrixlab.pythonanywhere.com` and redeploy Vercel after changing that setting. [PythonAnywhere ASGI reload](https://help.pythonanywhere.com/pages/ASGICommandLine/#reloading) · [Frontend configuration](../../frontend/docs/GOOGLE_SIGN_IN.md)

   ```bash
   cd "$HOME/trade/backend"
   .venv/bin/python pa_site.py init vitrixlab.pythonanywhere.com && \
     pa website reload --domain vitrixlab.pythonanywhere.com
   ```

5. **Verify configuration, then sign in.** Both methods requests should return `{"google":true,"test_admin":false}`. The challenge through Vercel should return HTTP 200. Open the login page, choose your Gmail account, complete the display name and workspace name, then sign out and sign back in. The same workspace should reopen. [Production login](https://trade-coral-ten.vercel.app/login)

   ```bash
   curl -fsS https://vitrixlab.pythonanywhere.com/api/v1/auth/methods
   curl -fsS https://trade-coral-ten.vercel.app/api/v1/auth/methods
   curl -sS -o /dev/null -w 'Challenge HTTP %{http_code}\n' -X POST \
     -H 'Origin: https://trade-coral-ten.vercel.app' \
     https://trade-coral-ten.vercel.app/api/v1/auth/google/challenge
   ```

| What you see | What to check |
| --- | --- |
| PythonAnywhere returns 404 for `/auth/methods` under `/api/v1` | Check the ASGI command and release checkout path, then reload the worker. If only Vercel returns 404, check its production `BACKEND_ORIGIN` and redeploy. |
| The methods endpoint returns `"google":false` | Check the client ID in `~/trade-data/.env` and reload PythonAnywhere. |
| Challenge returns 403, or Google reports an origin mismatch | Match the browser origin, `AUTH_FRONTEND_ORIGIN` and the Google client's authorized JavaScript origin exactly. Use the canonical Vercel URL with no trailing slash in either setting. |
| Login returns 503 with “Google verification is temporarily unavailable” | From PythonAnywhere Bash, run `curl -fsS -o /dev/null -w '%{http_code}\n' https://www.googleapis.com/oauth2/v3/certs`. Expect 200. This is the signing-key endpoint the API needs on the free account. [PythonAnywhere outbound allowlist](https://www.pythonanywhere.com/whitelist/) |

### Public and signed-in navigation

Visitors can open Overview, Review demo, AI research and Sign in. A verified Google user can open Account. Completing onboarding also unlocks the Transaction plans and Portfolio briefs. Opening a protected URL while signed out resumes that page after login and setup. FastAPI verifies the browser session for protected page requests and continues to authorize researcher APIs separately. Workspace memberships determine which workspaces appear in Account.

### Local test account

For a local preview, start the API on loopback with `ENVIRONMENT=development`, `LOCAL_TEST_ADMIN_PASSWORD=admin`, and `AUTH_FRONTEND_ORIGIN` set to the local frontend origin. Open `/login` and enter `admin` for both username and password. The first sign-in creates the **Admin test workspace** and its owner membership. Subsequent sign-ins reuse that workspace. Unset the password and restart the API to disable the local login and its sessions. Hosted deployments use Google sign-in.
