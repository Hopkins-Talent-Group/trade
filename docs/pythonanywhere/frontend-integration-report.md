# Frontend–PythonAnywhere Backend Integration Report

**Date:** 3 December 2026  
**Repository:** `trade`  
**Branch:** `feat/market-dashboard-pythonanywhere`  
**Frontend:** Next.js 16.4.6 on Vercel  
**Backend:** FastAPI on PythonAnywhere Free (`vitrixlab.pythonanywhere.com`)  
**Status:** Frontend integrated — health verified, market data pending collector run

---

## 1. Summary

The Next.js frontend has been integrated with the PythonAnywhere-hosted FastAPI backend. The frontend's `next.config.js` already supports a `BACKEND_ORIGIN` environment variable that proxies `/api/v1/*` requests to the backend. With `BACKEND_ORIGIN=https://vitrixlab.pythonanywhere.com`, the frontend successfully reaches the backend health endpoint through the proxy.

**What works:**
- Frontend → PythonAnywhere backend proxy (`/api/v1/health` returns HTTP 200)
- Direct PythonAnywhere backend health returns HTTP 200
- Research-only posture confirmed (`research_only: true`, `autonomous_execution: false`)

**What needs action:**
- Market collection endpoint returns HTTP 503 ("Market collection unavailable") because no collector has run on PythonAnywhere to publish `latest.json`. Run the collector manually on PythonAnywhere to populate the snapshot.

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

| Frontend path | Local (no BACKEND_ORIGIN) | Vercel (BACKEND_ORIGIN set) | Destination |
|---------------|---------------------------|------------------------------|-------------|
| `/api/v1/health` | `http://127.0.0.1:8000/api/v1/health` | `https://vitrixlab.pythonanywhere.com/api/v1/health` | Backend proxy |
| `/api/v1/positions` | `http://127.0.0.1:8000/api/v1/positions` | `https://vitrixlab.pythonanywhere.com/api/v1/positions` | Backend proxy |
| `/api/market/collection` | Local file handler | `https://vitrixlab.pythonanywhere.com/api/v1/market/collection` | Backend proxy |

> On Vercel, `BACKEND_ORIGIN` defaults to `https://vitrixlab.pythonanywhere.com`. For any other backend, set `BACKEND_ORIGIN` to its bare HTTPS origin and redeploy.

---

## 3. Verification Results

Tests run locally on 3 December 2026 with the frontend pointed at PythonAnywhere:

### 3.1 Backend health (via frontend proxy)

```
$ curl -s http://localhost:3000/api/v1/health
{"status":"ok","version":"1.0.0","research_only":true,"autonomous_execution":false}
```
**Result:** ✅ HTTP 200 — research mode enabled, autonomous execution disabled.

### 3.2 Backend health (direct)

```
$ curl -s https://vitrixlab.pythonanywhere.com/api/v1/health
{"status":"ok","version":"1.0.0","research_only":true,"autonomous_execution":false}
```
**Result:** ✅ HTTP 200 — PythonAnywhere backend is live.

### 3.3 Market collection (via frontend proxy)

```
$ curl -s http://localhost:3000/api/v1/market/collection
{"detail":"Market collection unavailable"}
```
**Result:** ⚠️ HTTP 503 — no `latest.json` snapshot published on PythonAnywhere yet.

### 3.4 Market collection (direct to PythonAnywhere)

```
$ curl -s https://vitrixlab.pythonanywhere.com/api/v1/market/collection
{"detail":"Market collection unavailable"}
```
**Result:** ⚠️ HTTP 503 — same as via proxy; the backend itself has no published snapshot.

### 3.5 Frontend home page

```
$ curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/
200
```
**Result:** ✅ HTTP 200 — dashboard loads.

---

## 4. Root Cause of 503

The PythonAnywhere backend's `/api/v1/market/collection` endpoint reads `latest.json` from `MARKET_DATA_DIR` (see `backend/app/api/v1/endpoints/market.py`). That file is created by the collector:

```bash
python3 -m backend.app.market_data collect
```

Until the collector runs at least once on PythonAnywhere, `latest.json` does not exist and the endpoint returns 503. This is expected behavior per the deployment guide:

> "New free accounts require another manual run to refresh this file on the host."

The free PythonAnywhere account has no scheduled tasks, so collection must be run manually from a Bash console whenever fresh data is needed.

---

## 5. Next Steps on PythonAnywhere

### Step 1 — Run the collector

Open a Bash console on PythonAnywhere:

```bash
cd "$HOME/trade/backend"
.venv/bin/python -m app.market_data --directory "$HOME/trade-data/market" collect
```

Expected output (all feeds saved):

```json
[
  {"symbol": "XAUUSD", "retrievalId": 1, "status": "saved", "error": null},
  {"symbol": "EURUSD", "retrievalId": 2, "status": "saved", "error": null},
  {"symbol": "BTCUSD", "retrievalId": 3, "status": "saved", "error": null},
  {"symbol": "ETHUSD", "retrievalId": 4, "status": "saved", "error": null}
]
```

### Step 2 — Verify market collection

```bash
curl -fsS "https://vitrixlab.pythonanywhere.com/api/v1/market/collection"
```

Should return HTTP 200 with `"currency": "USD"` and a `series` array containing XAUUSD, EURUSD, BTCUSD, ETHUSD observations.

### Step 3 — Re-verify through frontend proxy

```bash
curl -s http://localhost:3000/api/v1/market/collection | python3 -m json.tool
```

Should now return the same snapshot data proxied through Vercel.

---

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
npm run dev   # BACKEND_ORIGIN unset → uses http://127.0.0.1:8000
```

---

## 7. Git Status

| Commit | Description |
|--------|-------------|
| `95944a9` | Fix backend: extract DEFAULT_DIR to constants module |
| `b4896b0` | Add free finance API research for featured instruments |

Branch `feat/market-dashboard-pythonanywhere` is ahead of origin by 2 commits. Uncommitted: `frontend/next-env.d.ts` (modified by `next dev`) and `frontend/AGENTS.md` (auto-generated).

---

*Integration report based on live testing against `vitrixlab.pythonanywhere.com` on 3 December 2026.*