# Deploy the Trade frontend on Vercel and the API on a VPS

The Next.js frontend runs on Vercel. The VPS runs FastAPI and a five-minute market collector. The preview checks below establish whether both deployments work together. Hosted verification is pending.

## Request paths

| Frontend request | Handler and source |
| --- | --- |
| `GET /api/market/prices` | Next.js fetches the latest BTC/USD and ETH/USD trades from Binance.US. |
| `GET /api/market/collection` | Next.js rewrites the request to FastAPI at `/api/v1/market/collection`. FastAPI reads the collector's atomically published `latest.json` on the VPS. |
| `/api/v1/*` | Next.js forwards the path to FastAPI. Browser clients use the same origin as the frontend. |

FastAPI serves public health and collected market data. Authenticated researchers can read transactions, positions, and orders, submit transaction plans, and call the research, signal, summarize, and chat endpoints. The running API publishes its route list at `/api/v1/openapi.json`. Transaction plan submissions are for human review. The AI endpoints currently return research placeholders or local strategy output.

## Prepare the VPS

Use Python 3.11, PostgreSQL, and an HTTPS reverse proxy such as Caddy or nginx. Create a PostgreSQL database for the application and give its login permission to create tables in the application's schema. Configure the proxy to preserve the public API hostname and forward to `127.0.0.1:8000`.

1. Create the `trade` service account and deploy this revision to `/opt/trade`. Run the following commands as that account from the repository root. Create the environment file on first installation only. Subsequent deployments reuse it.

   ```bash
   cd /opt/trade
   python3.11 -m venv backend/.venv
   backend/.venv/bin/python -m pip install -r backend/requirements.txt
   backend/.venv/bin/python -m pip check
   test -e backend/.env || install -m 0600 backend/.env.example backend/.env
   chmod 0600 backend/.env
   ```

2. Edit `backend/.env` before starting the API. Set `ENVIRONMENT=production`, `DEBUG=false`, and a private `SECRET_KEY` generated with `openssl rand -hex 32`. Set `DATABASE_URL` to the PostgreSQL database, and `ALLOWED_HOSTS` to a JSON array containing the API hostname. For the same-origin frontend proxy, `CORS_ORIGINS=[]` suffices. Add exact HTTPS origins only for direct cross-origin browser clients.

3. Set `MARKET_DATA_DIR` to a persistent directory writable by `trade`. The default in the template is `/opt/trade/data/market`. All API workers read the same snapshot. PostgreSQL stores submitted plans, research records, and individual chat turns. Back up the database and collector directory. Run these checks as `trade` before starting the workers.

   ```bash
   cd /opt/trade/backend
   .venv/bin/python -m app.db.research
   .venv/bin/python -c "from app.main import app; print(app.version)"
   ```

4. Install the units as an administrator. Both use the project virtual environment. The collector runs independently of the API.

   ```bash
   cd /opt/trade
   sudo install -m 0644 backend/trade-api.service backend/trade-collector.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable trade-api trade-collector
   sudo systemctl restart trade-api trade-collector
   sudo systemctl status trade-api trade-collector
   ```

## Configure Vercel

Import the repository with **Root Directory** set to `frontend` and **Framework Preset** set to **Next.js**. Use the framework's default build settings and a supported Node.js runtime (22.13+ or 24 LTS). Set the server-side `BACKEND_ORIGIN` **before the first build** in both Preview and Production to the appropriate API HTTPS origin, for example `https://api.example.com`. Redeploy after changing it. [Vercel monorepo setup](https://vercel.com/docs/monorepos)

For local development, run `npm ci` and `npm run dev` from `frontend/`. With `BACKEND_ORIGIN` unset, versioned calls reach `http://127.0.0.1:8000`, and the collection handler can read a local collector snapshot. Set `BACKEND_ORIGIN` to exercise the hosted proxy path locally. To reproduce a production build, run `npm run lint` and `BACKEND_ORIGIN=https://api.example.com npm run build`.

## Verify a preview before promotion

- [ ] Request `/api/v1/health` on both the API and preview origins. Expect HTTP 200, the application version, `status: "ok"`, `research_only: true`, and `autonomous_execution: false`. This is an application health check. A request to `/api/v1/positions` without credentials should return 401.
- [ ] After the collector runs, request `/api/v1/market/collection` directly and `/api/market/collection` through the preview. Both should show XAUUSD from Gold API with a positive `observation.value` and a dated `observation.observedAt`. On the following run, check that `lastAttempt.retrievedAt` advances with status `saved` or `unchanged`. A missing or unreadable hosted snapshot returns 503. Inspect `journalctl -u trade-collector` and the shared directory if it persists.
- [ ] Request `/api/market/prices` through the preview. Verify both Binance.US symbols, positive USD prices, and trade timestamps. A partial upstream response can contain just one symbol. Confirm the quotes on the overview and the gold observation on `/research`.
- [ ] In a preview environment, submit a test plan with a researcher credential. Confirm its returned ID exists in PostgreSQL's `research_records` after restarting the API. Confirm two chat turns with the same conversation ID have separate rows for that user.
- [ ] Record the revision, preview URL, and check time before promotion. Repeat the read-only checks on production. If they regress, restore the last verified Vercel deployment and check the backend and collector services separately.
