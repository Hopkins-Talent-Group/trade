# Vercel Deployment Report — Trade Frontend

**Date:** 2 December 2026  
**Repository:** `trade`  
**Frontend target:** Vercel (Next.js 14 App Router)  
**Backend target:** Self-hosted VPS  
**Status:** Frontend ready — backend VPS setup pending

---

## 1. Summary

The Next.js frontend has been prepared for Vercel deployment. All five blockers identified in the initial review have been fixed:

| Blocker | Fix |
|---------|-----|
| `openai==1.48.0` conflicts with `langchain-openai==0.2.4` (requires `>=1.52.0`) | Bumped to `openai>=1.52.0,<2` in `backend/requirements.txt` |
| FastAPI 0.115 rejects empty-path route; duplicate `/api/v1/health` | Changed `@router.get("")` to `@router.get("/health")` in `endpoints/health.py`; removed duplicate from `main.py` |
| Insecure defaults (`SECRET_KEY`, `DEBUG`, `CORS_ORIGINS`) | Documented in `backend/.env.example` — set real values on the VPS |
| Next.js 14.2.5 affected by DoS advisory | Upgraded `next` and `eslint-config-next` to `14.2.35` |
| API rewrite mismatch (`/api` vs `/api/v1`, double `/api` prefix) | Rewrite now uses `/api/v1/:path*` → `${BACKEND_ORIGIN}/api/v1/:path*` |

**Build verified:** `npm run build` completes successfully with `BACKEND_ORIGIN` set.

---

## 2. Files Changed

| File | Action | Purpose |
|------|--------|---------|
| `vercel.json` (repo root) | Deleted | Per report guidance — Vercel project root is `frontend/`, so a root-level `vercel.json` is not used and its catch-all rule would capture frontend market handlers |
| `frontend/next.config.js` | Edited | Rewrite source changed to `/api/v1/:path*`; destination uses `BACKEND_ORIGIN` env var; build fails if `BACKEND_ORIGIN` is missing |
| `frontend/package.json` | Edited | `next` and `eslint-config-next` bumped to `14.2.35` |
| `backend/requirements.txt` | Edited | `openai` pinned to `>=1.52.0,<2` |
| `backend/app/api/v1/endpoints/health.py` | Edited | Route path changed from `""` to `"/health"` |
| `backend/app/main.py` | Edited | Removed duplicate `@app.get("/api/v1/health")` handler |
| `backend/.env.example` | Created | VPS backend environment variable template |
| `backend/trade-api.service` | Created | systemd unit for the FastAPI backend on the VPS |
| `backend/trade-collector.service` | Created | systemd unit for the market data collector on the VPS |

---

## 3. Architecture Overview

```
Vercel Edge Network
      |
      v
+---------------------------+
|  Next.js 14 (frontend)    |  Vercel project root: frontend/
|  App Router, Tailwind     |  Build: npm run build
|  Rewrite: /api/v1/* →     |  Env: BACKEND_ORIGIN
|  ${BACKEND_ORIGIN}/api/v1/*|
+---------------------------+
      | (proxy /api/v1/*)
      v  HTTPS
+---------------------------+
|  FastAPI Backend (VPS)    |  Host: your-vps-domain.com:8000
|  Python 3.11 + uvicorn    |  Base path: /api/v1
|  CORS: Vercel origin only |  Health: GET /api/v1/health
+---------------------------+
```

### Frontend route handlers (served by Vercel)

| Route | Method | Purpose |
|-------|--------|---------|
| `/api/market/collection` | GET | Market collection snapshot (XAU/USD, etc.) |
| `/api/market/prices` | GET | Spot prices (BTC/USD, ETH/USD from Binance.US) |

### Backend API (served by VPS)

| Route | Method | Purpose |
|-------|--------|---------|
| `/api/v1/health` | GET | Readiness probe |
| `/api/v1/instruments` | GET | List verified instruments |
| `/api/v1/market/bars` | GET | OHLCV bars |
| `/api/v1/portfolio/snapshots` | GET | Portfolio snapshots |
| `/api/v1/research/findings` | GET | Research findings |
| `/api/v1/transactions` | GET | Transaction ledger |
| `/api/v1/positions` | GET | Position state |
| `/api/v1/orders` | GET | Order status (read-only) |
| `/api/v1/transaction-plans` | POST | Submit plan for human review |
| `/api/v1/ai/*` | POST | AI research/signal/summarize/chat/backtest |

---

## 4. Vercel Project Setup Steps

### Step 1 — Import repository

1. Log in to [vercel.com](https://vercel.com).
2. **Add New → Project** → Import Git repository → select `trade`.
3. **Framework Preset:** Next.js (auto-detected).
4. **Root Directory:** `frontend`
5. **Build Command:** `npm install && npm run build`
6. **Output Directory:** `.next`
7. Click **Deploy**.

### Step 2 — Add environment variables

In **Vercel Dashboard → Project Settings → Environment Variables**, add:

| Variable | Value | Environment |
|----------|-------|-------------|
| `BACKEND_ORIGIN` | `https://your-vps-domain.com` | Production, Preview, Development |

> Set `BACKEND_ORIGIN` to your VPS backend's HTTPS origin with **no path and no trailing slash** (e.g., `https://api.yourdomain.com`, not `https://api.yourdomain.com/`). The frontend `next.config.js` will fail the build if this is missing.

### Step 3 — Configure backend CORS on the VPS

Add your Vercel deployment URL to `CORS_ORIGINS` in the VPS backend's `.env`:

```
CORS_ORIGINS=["https://your-frontend.vercel.app"]
```

Starlette treats wildcard patterns like `https://*.vercel.app` as literal strings — list the exact origin.

---

## 5. VPS Backend Deployment

### Prerequisites on the VPS

- Python 3.11+
- PostgreSQL (for `DATABASE_URL`)
- Redis (for Celery, if used)
- A reverse proxy (nginx or Caddy) for TLS termination on port 443 → 8000

### Step 1 — Deploy code

```bash
# On the VPS
sudo useradd -m -s /bin/bash trade
sudo mkdir -p /opt/trade
sudo chown trade:trade /opt/trade

# As the trade user, clone the repo:
git clone <your-repo-url> /opt/trade
cd /opt/trade
```

### Step 2 — Install Python dependencies

```bash
cd /opt/trade/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip check   # should return no issues
```

### Step 3 — Configure environment

```bash
cp backend/.env.example backend/.env
# Edit backend/.env with real values:
#   SECRET_KEY — generate a random string (openssl rand -hex 32)
#   CORS_ORIGINS — add your Vercel frontend URL
#   DATABASE_URL — point to your PostgreSQL
#   OPENAI_API_KEY / ANTHROPIC_API_KEY — if using AI features
#   MARKET_DATA_DIR — where collector writes data
```

### Step 4 — Install systemd services

```bash
# Copy service files
sudo cp backend/trade-api.service /etc/systemd/system/
sudo cp backend/trade-collector.service /etc/systemd/system/

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable --now trade-api
sudo systemctl enable --now trade-collector   # optional, for market data collection

# Check status
sudo systemctl status trade-api
```

### Step 5 — Verify backend health

```bash
curl https://your-vps-domain.com/api/v1/health
# → {"status":"ok","version":"1.0.0","research_only":true,"autonomous_execution":false}
```

---

## 6. Pre-Deploy Checklist

- [ ] `vercel.json` removed from repo root (not needed; Vercel project root is `frontend/`)
- [ ] `frontend/next.config.js` uses `BACKEND_ORIGIN` with `/api/v1/:path*` rewrite
- [ ] `frontend/package.json` upgraded to Next.js 14.2.35
- [ ] `npm run build` succeeds with `BACKEND_ORIGIN` set
- [ ] `backend/requirements.txt` has `openai>=1.52.0,<2`
- [ ] Backend `pip check` returns no issues
- [ ] Backend health route (`/api/v1/health`) imports and responds
- [ ] VPS `.env` has real `SECRET_KEY`, `DEBUG=false`, correct `CORS_ORIGINS`
- [ ] VPS backend reachable over HTTPS at `BACKEND_ORIGIN`
- [ ] `BACKEND_ORIGIN` set in Vercel dashboard environment variables

---

## 7. Preview Verification

After deploying to Vercel preview, run these checks:

- [ ] `GET https://<preview-url>/api/v1/health` → HTTP 200, `status: "ok"`, `research_only: true`
- [ ] `GET https://<preview-url>/api/market/prices` → `source: "Binance.US"`, `BTCUSD` and `ETHUSD` with positive prices
- [ ] `GET https://<preview-url>/api/market/collection` → `XAUUSD` with positive observation value
- [ ] Open `/research` and confirm gold observation and USD spot quotes display

---

## 8. Rollback / Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Vercel build fails: "BACKEND_ORIGIN is required" | `BACKEND_ORIGIN` not set in Vercel env vars | Add it in Vercel Dashboard → Settings → Environment Variables |
| API calls return CORS error | VPS backend `CORS_ORIGINS` missing Vercel URL | Add exact Vercel deployment URL to `CORS_ORIGINS` on VPS |
| API calls go to wrong path / double `/api` | Old `next.config.js` with `/api/:path*` | Confirm rewrite uses `/api/v1/:path*` → `${BACKEND_ORIGIN}/api/v1/:path*` |
| `pip check` fails on VPS | Dependency conflict | Verify `openai>=1.52.0,<2` in `requirements.txt` |
| FastAPI import fails on empty route | Health route still `@router.get("")` | Confirm changed to `@router.get("/health")` |

---

## 9. Security Notes (Research-Only Posture)

- **No autonomous order placement.** `/api/v1/transaction-plans` submits plans for human review only.
- **No secrets in repo.** `SECRET_KEY`, API keys, and database credentials live in the VPS `.env` and Vercel encrypted env var store — never committed.
- **All AI outputs carry evidence classification labels** (FACT / ESTIMATE / HYPOTHESIS / MODEL OUTPUT / UNKNOWN).
- **Human approval required** before any trade action.
- **Debug mode off** in production (`DEBUG=false`) to prevent unauthenticated access.

---

## 10. Next Steps

1. Deploy the FastAPI backend to your VPS using the systemd service files.
2. Set up TLS (nginx/Caddy) on the VPS so the backend is reachable over HTTPS.
3. Record the backend's public HTTPS URL.
4. Add `BACKEND_ORIGIN` to Vercel environment variables.
5. Trigger a redeploy in Vercel.
6. Run the preview verification checks above before promoting to production.

---

*Deployment report for the `trade` research workspace — frontend on Vercel, backend on self-hosted VPS.*