# Frontend–PythonAnywhere Backend Integration Report

| Deployment | Value |
| --- | --- |
| Checked | 3 December 2026 (Manila) |
| Routing revision | `6a0aecb` on `feat/vercel-pythonanywhere-routing` in `vitrixLab/trade` |
| Frontend | Next.js 16.4.6 at [trade-coral-ten.vercel.app](https://trade-coral-ten.vercel.app) |
| Backend | FastAPI on PythonAnywhere Free at [vitrixlab.pythonanywhere.com](https://vitrixlab.pythonanywhere.com/api/v1/health) |
| Production status | API reachable, saved market collection unavailable |

---

## 1. Summary

The deployed Vercel frontend reaches the PythonAnywhere research API. Vercel preview and production builds default to PythonAnywhere. `BACKEND_ORIGIN` overrides the destination at build time. The dashboard's independent price endpoint returned HTTP 200. The saved observations panel received HTTP 503 from its collection endpoint.

---

## 2. Frontend Configuration

### `frontend/next.config.js` — rewrite rules

```js
module.exports = {
  reactStrictMode: true,
  async rewrites() {
    const hostedOnVercel = process.env.VERCEL === "1" && process.env.VERCEL_ENV !== "development";
    const backendOrigin = process.env.BACKEND_ORIGIN ||
      (hostedOnVercel ? "https://vitrixlab.pythonanywhere.com" : undefined);
    if (!backendOrigin && process.env.NODE_ENV === "production") {
      throw new Error("Set BACKEND_ORIGIN for a production build outside Vercel.");
    }
    const origin = new URL(backendOrigin || "http://127.0.0.1:8000");
    if (!["https:", "http:"].includes(origin.protocol) || origin.pathname !== "/" ||
        origin.username || origin.password || origin.search || origin.hash ||
        (hostedOnVercel && origin.protocol !== "https:")) {
      throw new Error("BACKEND_ORIGIN must be a bare HTTP(S) origin. Vercel requires HTTPS.");
    }
    const beforeFiles = [
      { source: "/api/v1/:path*", destination: origin.origin + "/api/v1/:path*" },
    ];
    if (backendOrigin) {
      beforeFiles.push({
        source: "/api/market/collection",
        destination: origin.origin + "/api/v1/market/collection",
      });
    }
    return { beforeFiles, afterFiles: [], fallback: [] };
  },
};
```

### Routing behavior

| Frontend path | Local (no BACKEND_ORIGIN) | Vercel (default) | Destination |
|---------------|---------------------------|------------------------------|-------------|
| `/api/v1/health` | `http://127.0.0.1:8000/api/v1/health` | `https://vitrixlab.pythonanywhere.com/api/v1/health` | Backend proxy |
| `/api/v1/positions` | `http://127.0.0.1:8000/api/v1/positions` | `https://vitrixlab.pythonanywhere.com/api/v1/positions` | Backend proxy |
| `/api/market/collection` | Local file handler | `https://vitrixlab.pythonanywhere.com/api/v1/market/collection` | Backend proxy |

> On Vercel, `BACKEND_ORIGIN` defaults to `https://vitrixlab.pythonanywhere.com`. For any other backend, set `BACKEND_ORIGIN` to its bare HTTPS origin and redeploy.

---

## 3. Verification Results

Public HTTPS checks on 3 December 2026 (Manila) returned these results.

| Production request | HTTP | Response |
| --- | --- | --- |
| [Vercel homepage](https://trade-coral-ten.vercel.app/) | 200 | HTML dashboard |
| [Vercel health](https://trade-coral-ten.vercel.app/api/v1/health) and [PythonAnywhere health](https://vitrixlab.pythonanywhere.com/api/v1/health) | 200 | Both returned `status: ok`, version `1.0.0`, `research_only: true`, and `autonomous_execution: false` |
| [Vercel OpenAPI schema](https://trade-coral-ten.vercel.app/api/v1/openapi.json) | 200 | JSON schema endpoint |
| [Vercel dashboard prices](https://trade-coral-ten.vercel.app/api/market/prices) | 200 | JSON response from the frontend price handler. Individual quotes were outside this status check. |
| [Vercel collection alias](https://trade-coral-ten.vercel.app/api/market/collection) and [PythonAnywhere collection](https://vitrixlab.pythonanywhere.com/api/v1/market/collection) | 503 | Both returned `{"detail":"Market collection unavailable"}` |

## 4. What the collection response establishes

FastAPI reads `latest.json` from its configured `MARKET_DATA_DIR`. A missing or unreadable file, invalid JSON, or an unexpected currency or series structure produces the same 503. Establishing which condition occurred requires checking the configured directory and snapshot on the host. The public response does not establish when the collector last ran. [Collection handler](../../backend/app/api/v1/endpoints/market.py)

## 5. Recover and verify on PythonAnywhere

The release used for the production checks can recover immediately from a missing or malformed snapshot. In a PythonAnywhere Bash console, run the existing collector with the directory configured in `~/trade-data/.env`. This command uses the standard location.

```bash
cd "$HOME/trade/backend"
.venv/bin/python -m app.market_data --directory "$HOME/trade-data/market" collect
```

The backend update makes `pa_site.py init` collect once when the snapshot is missing or invalid. Repeating initialization preserves a readable, valid snapshot. After installing the update, use `.venv/bin/python pa_site.py collect` from the backend directory for manual refreshes. It reads the same settings as the web worker and prints each provider's result. For a filesystem permission error, check that the API account can read the snapshot and that the collector can write its parent directory. New free accounts use manual refreshes. Older eligible accounts can run one daily task. [Deployment guide](deployment.md) · [PythonAnywhere scheduled tasks](https://help.pythonanywhere.com/pages/ScheduledTasks/)

Verify the backend and the exact alias requested by the dashboard.

```bash
curl -fsS https://vitrixlab.pythonanywhere.com/api/v1/market/collection
curl -fsS https://trade-coral-ten.vercel.app/api/market/collection
```

On HTTP 200, inspect each of XAUUSD, EURUSD, BTCUSD and ETHUSD. A successful retrieval has `lastAttempt.status` of `saved` or `unchanged`. Check the positive `observation.value`, its source time or trading date in `observation.observedAt`, and the retrieval time in `lastAttempt.retrievedAt`. An `empty` or `error` attempt can coexist with a previously saved observation. A symbol with no successful retrieval has a null observation.

### Local verification of the backend update

On 3 December, a local deployment of the packaged backend with the pinned PythonAnywhere dependencies saved real observations for all four feeds. A second initialization preserved the snapshot. A manual refresh reported three saved observations and one unchanged EURUSD reference rate. The local Uvicorn worker returned HTTP 200 for health and served the refreshed snapshot over its Unix socket. Production recovery still requires an on-host collection and an HTTP check through Vercel.

## 6. Local Development Reference

For local development without PythonAnywhere:

| Variable | Value | Effect |
|----------|-------|--------|
| `BACKEND_ORIGIN` | unset | Frontend rewrites to `http://127.0.0.1:8000` (local backend) |
| `BACKEND_ORIGIN` | `https://vitrixlab.pythonanywhere.com` | Frontend rewrites to PythonAnywhere backend |

To run locally against the PythonAnywhere backend:

```bash
cd frontend
BACKEND_ORIGIN=https://vitrixlab.pythonanywhere.com npm run dev
```

To run locally against a local backend:

```bash
# Terminal 1 — backend
cd backend
DATABASE_URL="sqlite:////tmp/trade_test.db" \
MARKET_DATA_DIR="/tmp/trade_market_data" \
DEBUG=false \
SECRET_KEY="dev-secret-key-that-is-at-least-32-chars-long-xyz" \
ENVIRONMENT=development \
CORS_ORIGINS='["http://localhost:3000"]' \
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — frontend
cd frontend
MARKET_DATA_DIR="/tmp/trade_market_data" npm run dev   # Local snapshot handler and local API
```

---

## 7. Revision history

Downstream PR #9 merged routing commit `6a0aecb` from `feat/vercel-pythonanywhere-routing` into `vitrixLab/trade:main`. Commit `ca43742` added the original integration report on the routing branch. The API health response identifies the application version only. [Downstream PR #9](https://github.com/vitrixLab/trade/pull/9)
