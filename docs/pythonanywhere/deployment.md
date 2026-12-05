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

## Install the API

To build the upload ZIP locally, check out the revision to deploy and run this command from the repository root. The archive contains the committed API source and deployment guides.

```bash
git archive --format=zip --output=trade-backend.zip HEAD -- backend/app backend/pa_site.py backend/requirements-pythonanywhere.txt docs/pythonanywhere/deployment.md docs/pythonanywhere/frontend-integration-report.md docs/vercel/deployment-report.md
```

1. Upload `trade-backend.zip` to your home directory using the Files page. Open a Bash console on PythonAnywhere and run the following. A checkout containing this revision at `~/trade` can start at the `cd` command.

   ```bash
   mkdir -p "$HOME/trade"
   unzip -o "$HOME/trade-backend.zip" -d "$HOME/trade"
   cd "$HOME/trade/backend"
   python3.11 -m venv .venv
   .venv/bin/python -m pip install --no-cache-dir -r requirements-pythonanywhere.txt
   .venv/bin/python -m pip check
   ```

2. Set the domain for your account. US accounts use `$USER.pythonanywhere.com` and EU accounts use `$USER.eu.pythonanywhere.com`. Initialize the state directory with your assigned domain.

   ```bash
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

1. In Google Auth Platform, configure the app audience and create a **Web application** OAuth client. Choose an external audience for personal Gmail accounts. During testing, add each tester to the audience. Register the frontend under **Authorized JavaScript origins**, including the exact scheme and port for local development. Use `https://trade-coral-ten.vercel.app` for the production frontend. [Google web client setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)
2. In `~/trade-data/.env`, set `GOOGLE_CLIENT_ID` to the public web client ID and `AUTH_FRONTEND_ORIGIN=https://trade-coral-ten.vercel.app`. Google Identity Services supplies a signed ID token through its browser button. FastAPI verifies it using Google's public keys. This flow only needs the public client ID. [Google verification requirements](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)
3. Install the updated web requirements, rerun `pa_site.py init` with the site hostname to create the account tables, reload the API, and deploy the matching frontend. For local development, set a file-backed SQLite `DATABASE_URL`, run `python -m app.db.accounts` from `backend/`, and set `AUTH_FRONTEND_ORIGIN` to the registered localhost origin (default `http://localhost:3000`). Browser requests use the existing same-origin Next.js proxy.
4. Open `/login`, choose a Google account, and enter a display name and workspace name. Sign out and back in to verify that the same owned workspace is restored. A second Google account starts its own onboarding. The review demo at `/workspace` continues to use synthetic plans. Browser sessions expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 30); signing out revokes the current session immediately.

### Public and signed-in navigation

Visitors can open Overview, Review demo, AI research and Sign in. A verified Google user can open Account. Completing onboarding also unlocks the Transaction plans and Portfolio briefs. Opening a protected URL while signed out resumes that page after login and setup. FastAPI verifies the browser session for protected page requests and continues to authorize researcher APIs separately. Workspace memberships determine which workspaces appear in Account.

### Local test account

For a local preview, start the API on loopback with `ENVIRONMENT=development`, `LOCAL_TEST_ADMIN_PASSWORD=admin`, and `AUTH_FRONTEND_ORIGIN` set to the local frontend origin. Open `/login` and enter `admin` for both username and password. The first sign-in creates the **Admin test workspace** and its owner membership. Subsequent sign-ins reuse that workspace. Unset the password and restart the API to disable the local login and its sessions. Hosted deployments use Google sign-in.
