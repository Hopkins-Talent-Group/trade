# Deploy the Trade frontend on Vercel

The frontend targets the FastAPI backend at `https://vitrixlab.pythonanywhere.com`. On 3 December 2026 (Manila), the public health endpoint returned HTTP 200 with version `1.0.0`, `research_only: true` and `autonomous_execution: false`. The deployed OpenAPI schema also returned 200. The market collection returned 503 with `Market collection unavailable`. Run the manual collector and verify its published snapshot before relying on collected observations. [Backend health](https://vitrixlab.pythonanywhere.com/api/v1/health) · [Market collection](https://vitrixlab.pythonanywhere.com/api/v1/market/collection)

The PythonAnywhere Free deployment uses one worker, SQLite and manual collection. The optional VPS profile supports PostgreSQL and a five-minute collector. [PythonAnywhere deployment guide](../pythonanywhere/deployment.md)

A local Next.js production build using Vercel's production settings returned the same results through the frontend. The health and schema routes returned 200, and the collection alias returned 503. Verification on a deployed Vercel preview is pending.

## Request paths

| Frontend request | Handler and source |
| --- | --- |
| `GET /api/market/prices` | Next.js returns USD gold, equity and crypto observations with per-quote provenance. The separate Nasdaq Composite close uses index points and a trading date. |
| `GET /api/market/collection` | Next.js rewrites the request to FastAPI at `/api/v1/market/collection`. FastAPI reads the collector's atomically published `latest.json` on the backend host. |
| `/api/v1/*` | Next.js forwards the path to FastAPI. Browser clients use the same origin as the frontend. |

FastAPI serves public health and collected market data. Authenticated researchers can read transactions, positions, and orders, submit transaction plans, and call the research, signal, summarize, and chat endpoints. The running API publishes its route list at `/api/v1/openapi.json`. Transaction plan submissions are for human review. The AI endpoints currently return research placeholders or local strategy output.

## Optional VPS deployment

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

Import the repository with **Root Directory** set to `frontend` and **Framework Preset** set to **Next.js**. Use the framework's default build settings and a supported Node.js runtime (22.13+ or 24 LTS). Preview and Production default to `https://vitrixlab.pythonanywhere.com`. To use a separate API for either environment, set the server-side `BACKEND_ORIGIN` to its bare HTTPS origin before building. Redeploy after changing the setting. [Vercel monorepo setup](https://vercel.com/docs/monorepos)

For bullion, set `METALS_DEV_API_KEY` in the frontend project's server-side environment. The Metals.Dev authority API supplies `lbma_gold_am` and `lbma_gold_pm` in USD per troy ounce. The two London auctions start at 10:30 and 15:00 local time. The panel labels the provider's collection timestamp as “Feed updated” and caches the benchmark response for eight hours. XAU/USD spot is sourced independently from Gold API. Without a key the benchmark rows show “Feed not connected”. For public display, use a subscription with the appropriate benchmark rights. Metals.Dev lists authority rates as a paid feature from 1 January 2027. [Metals.Dev authority API](https://metals.dev/docs) · [LBMA auction prices](https://www.lbma.org.uk/prices-and-data/about-lbma-dauly-auction-prices) · [ICE benchmark licensing](https://www.ice.com/iba/lbma-precious-metals)

The US Stocks panel shows the Nasdaq Composite daily close in points and seven Big Tech stocks in USD. EODHD’s demo token covers AAPL, MSFT, AMZN and TSLA with a 15–20 minute delay. Setting the server-side `EODHD_API_TOKEN` enables requests for the other Big Tech stocks under the subscription. Daily USD prices in the published iShares holdings files fill coverage gaps. Each holding displays its fund source and as-of date. [Nasdaq Composite via FRED](https://fred.stlouisfed.org/series/NASDAQCOM) · [EODHD delayed quotes](https://eodhd.com/financial-apis/live-ohlcv-stocks-api) · [iShares TOPT](https://www.ishares.com/us/products/339779/ishares-top-20-u-s-stocks-etf)

The Overview shows gold spot and the two LBMA benchmarks in one row. The US Stocks section follows with the Nasdaq Composite and Big Tech quotes. Its stock ticker lists Big Tech first, then the USD-priced equities in the latest SOXX holdings file. Overlapping equities appear once. The Nasdaq and holdings files are cached for one hour. [iShares SOXX holdings](https://www.ishares.com/us/products/239705/ishares-semiconductor-etf/latest-holdings.csv)

Crypto shows BTC, ETH, SOL, XRP, DOGE and ADA in a fixed grid. Its ticker adds BNB, BCH, LTC, LINK, AVAX, DOT, XLM and HBAR. Each pair displays the latest Binance.US trade price in USD and its trade time in UTC. [Binance.US recent trades](https://docs.binance.us/#get-recent-trades)

Each ticker has its own Pause and Resume control. Pausing or focusing the quote list freezes its prices and shows them in a stationary, scrollable list. Resume displays the latest quotes. Reduced-motion preferences show the stationary list by default. Screen readers encounter each quote once.

For local development, run `npm ci` and `npm run dev` from `frontend/`. With `BACKEND_ORIGIN` unset, versioned calls reach `http://127.0.0.1:8000`, and the collection handler can read a local collector snapshot. To build against the deployed API outside Vercel, run `npm run lint` and `BACKEND_ORIGIN=https://vitrixlab.pythonanywhere.com npm run build`.

## Verify a preview before promotion

- [ ] Request `/api/v1/health` on both the API and preview origins. Expect HTTP 200, the application version, `status: "ok"`, `research_only: true`, and `autonomous_execution: false`. This is an application health check. A request to `/api/v1/positions` without credentials should return 401.
- [ ] After the collector runs, request `/api/v1/market/collection` directly and `/api/market/collection` through the preview. Both should show XAUUSD from Gold API with a positive `observation.value` and a dated `observation.observedAt`. On the following run, check that `lastAttempt.retrievedAt` advances with status `saved` or `unchanged`. A missing or unreadable hosted snapshot returns 503. On PythonAnywhere, check the manual collector output and `~/trade-data/market/latest.json`. On the VPS, inspect the collector service log.
- [ ] Request `/api/market/prices` through the preview. Verify XAUUSD, both LBMA sessions when configured, the dated Nasdaq Composite close, the Big Tech and semiconductor watchlist, and the 14 USD crypto pairs across the grid and ticker. Check timestamps on trades and dates on daily holdings prices. A provider outage can return a partial response. Confirm the gold unit and equity delay on the overview and the collected gold observation on `/research`.
- [ ] In an isolated preview environment, submit a test plan with a researcher credential. Confirm its returned ID exists in the backend's `research_records` table after restarting the API. Confirm two chat turns with the same conversation ID have separate rows for that user.
- [ ] Record the revision, preview URL, and check time before promotion. Repeat the read-only checks on production. If they regress, restore the last verified Vercel deployment and check the backend and collector services separately.
