# Codebase and issue synthesis — repository findings

**Repository:** [vitrixLab/trade](https://github.com/vitrixLab/trade)  
**Reviewed:** 2026-12-06  
**Default branch:** `main`  
**Tree revision:** `6bc1ae8a07a51496851526b566c313cfa136d2d2`  
**Issue scope:** all repository issues returned by GitHub search — #1 (closed) and #2 (open). Pull requests are not counted as issues in this inventory.

## Executive assessment

The repository is no longer just the research-documentation scaffold described in earlier review notes. It contains a multi-layer application: a FastAPI backend, Next.js frontend, workspace-scoped plan/evidence/decision workflow, C++20 futures research engine, Python research/simulation modules, JSON schemas, examples, and CI integration jobs.

The strongest implemented slice is the **workspace review workflow**: session-backed membership, workspace roles, invitations, evidence editions, plan submission, reviewer decisions, idempotency and audit-oriented tables are present in the backend and surfaced in the frontend. This is materially more developed than the older bearer-token research endpoints.

The largest gap is not absence of all architecture; it is **uneven maturity and mismatched claims**. Some workflows are implemented and tested, while AI generation remains placeholder output, order/position endpoints contain in-memory illustrative data, provider ingestion is only partly connected, and the C++ strategy/risk engine is a research scaffold rather than a production execution system. Documentation must label those boundaries accurately.

No code or issue state was changed by this review itself. This report is a repository snapshot, not a runtime, security, financial-model, or deployment certification.

## 1. Repository inventory and implemented layers

### 1.1 Repository structure

The default-branch tree contains 191 files. Major areas include:

- `backend/app/`: FastAPI routes, account/security, SQLAlchemy persistence, market collection, AI task hooks, baseline strategies and USGOLD paper simulation.
- `frontend/app/` and `frontend/lib/`: Next.js application, account/sign-in, market views, workspace review pages, evidence display, plan queue and decision form.
- `src/`, `include/`, `schemas/`, `tests/`: C++20 manifest/trading foundation, JSON contracts and C++/Python tests.
- `docs/`: operating protocol, data registry, research/strategy, futures and USGOLD simulation, SaaS/workspace plans, deployment reports, Google sign-in recovery reports and Alinea research.
- `.github/workflows/integration.yml`: C++/Python, backend and frontend integration jobs.

### 1.2 Backend/API

Observed implementation:

- `backend/app/main.py` creates the FastAPI app, registers trusted-host middleware outside DEBUG, CORS, API router and private/no-store cache headers for auth/workspace paths.
- `backend/app/api/v1/router.py` mounts account, health, market, transaction, order, position, transaction-plan, workspace-plan and AI-research routers.
- `backend/app/api/v1/endpoints/transaction_plans.py` requires researcher authorization and `human_approval=True`, persists a submitted research record, and explicitly does not execute an order.
- `backend/app/api/v1/endpoints/workspace_plans.py` implements workspace invitations, evidence, plans and reviewer decisions. The workflow enforces active membership and role checks and documents the submitter/reviewer separation.
- `backend/app/db/plans.py` defines workspace-scoped tables and composite constraints for plans and evidence, plus decision, invitation, audit and idempotency structures.
- `backend/app/db/session.py` configures SQLite foreign keys and a 30-second busy timeout. This is a useful concurrency mitigation, not proof that all lock/contention cases are solved.
- `backend/app/gold_paper.py` performs offline USGOLD signal validation, quote freshness/tick checks, risk-budget sizing and simulated replay. It is not a broker adapter.
- `backend/app/market_data.py` and the data tasks support a collector/snapshot path; the macro refresh task currently supports the EURUSD reference series only.
- `backend/app/strategies/baseline.py` includes a moving-average trend signal. `cost_model.py` provides an illustrative PSE cost model.

Important maturity distinctions:

- The legacy `orders.py` endpoint uses a module-level in-memory store seeded with an explicitly unverified example order. It is not a durable order ledger or broker-synchronized status feed.
- AI Celery tasks in `backend/app/tasks/ai_tasks.py` still return placeholder memo/signal values. The backtest task can invoke the configured C++ futures replay binary, but that is a distinct implemented path.
- The bearer-token security helper in `backend/app/core/security.py` explicitly describes itself as a placeholder. DEBUG mode accepts a missing token as a development researcher. Production identity assurance depends on configuration and the separate account/session workflow; do not treat this helper as a finished identity-provider integration.
- The database layer is SQLAlchemy and is configured for SQLite deployments; the architecture document's PostgreSQL/TimescaleDB and Redis/Celery technology table is aspirational/inconsistent in places and must not be read as proof those services are deployed.

### 1.3 Frontend

The tree contains login/account and Google sign-in components, authenticated account routes, public research/workspace pages, market collection/prices routes, workspace review pages, evidence display, plan queue and a reviewer decision form.

The API client uses same-origin `/api` routes and exposes transaction, order, position, transaction-plan, workspace-plan and AI-research calls. The decision form sends an idempotency key and requires a reason. The access helper separates public pages from user-only destinations.

The frontend is therefore a real application surface, but UI availability does not prove backend data completeness or that every navigation item has a fully implemented production workflow. Validate each page against its API contract and deployment environment.

### 1.4 C++20 research engine

The C++ source includes manifest hashing/scanning and trading modules for configuration, session filtering, AI/regime filtering, entry validation, risk management, strategy evaluation and an IBKR interface header/implementation.

Observed trading-engine behavior in `src/trading/strategy/Engine.cpp`:

- Validates symbol/price/tick inputs.
- Runs deterministic daily-loss and trade-count checks before the AI regime gate.
- Uses a simple current-price-versus-VWAP directional rule.
- Applies a regime/risk veto.
- Derives stop/target distances from fixed symbol-family percentages and sizes contracts through the risk manager.

Observed risk behavior in `src/trading/risk/Manager.cpp`:

- Checks daily loss, projected loss, trade count and kill-switch state.
- Sizes contracts against per-trade risk and a margin limit.
- Arms a kill switch when recorded session loss reaches the configured threshold.

These are useful deterministic foundations, not evidence of a production-grade strategy. In particular, the helper `computeVWAP(high, low, close)` returns the typical price `(H+L+C)/3`, not volume-weighted average price. The strategy's price-versus-VWAP rule therefore needs a clearly defined source of true session VWAP (or a rename to avoid overstating the calculation). Also verify how projected-loss checks, trade recording, session resets, market calendars, partial fills and restart recovery are connected in the executable path.

The IBKR-named module must not be interpreted as permission or proof of live order placement. The repository's stated posture remains research/paper only.

### 1.5 CI and tests

The workflow defines three jobs:

1. C++ build/CTest and Python research/collector tests against the built CLI.
2. Backend unittest suite using SQLite.
3. Frontend lint/build and Playwright integration against local FastAPI.

Test files cover manifest hashing/scanning, trading framework, futures research, market data, accounts, deployment, USGOLD paper behavior and workspace plans. CI configuration is a strong base. A passing workflow would still need to be observed on the exact revision before claiming a green build; this review did not execute CI.

## 2. Material code/documentation gaps

### P0 — resolve before treating the app as an operational trading system

1. **Security boundary and auth claims.** Replace or explicitly isolate the placeholder bearer JWT helper; document which endpoints use cookie/session identity versus bearer identity, issuer/audience/expiry/key-rotation requirements, CSRF/origin controls, role mapping, and production DEBUG guarantees. Add negative tests for missing, expired, wrong-audience, wrong-role and cross-workspace credentials.
2. **Durable order and position state.** Replace or explicitly label the in-memory seeded order/position data. Define the canonical order lifecycle, broker/user evidence status, fills, fees, amendments, cancellations, reconciliation and immutable event history. Do not present illustrative rows as current portfolio truth.
3. **Research-vs-execution contract.** Keep plan submission/reviewer approval separate from broker execution. Document that an approved workspace plan is a recorded decision, not an order. Any future execution adapter needs a separate threat model, jurisdiction/product eligibility, permissions, explicit confirmation, idempotency, order-state reconciliation and kill-switch acceptance tests.
4. **VWAP and strategy semantics.** Correct the typical-price/VWAP naming mismatch. Define bar/session inputs, volume weighting, reset calendar/timezone, missing-bar handling, contract rolls and source provenance. Make the C++ strategy's simplified rule explicit as a prototype until validated.
5. **Risk lifecycle wiring.** Demonstrate that projected loss, daily loss, trade count, margin, fees, slippage, session reset and kill-switch state are wired end-to-end in the actual CLI/replay path. Guard against non-finite inputs and invalid limits; define behavior after restart and for partial fills. Distinguish margin requirement from notional exposure in reported metrics.
6. **Data ingestion provenance.** The data collector is a real code path, but its supported providers/series are narrower than the broad registry and strategy documents imply. Define provider-specific freshness, outage, fallback, historical/vintage availability and reconciliation. A completed task must mean records were validated and persisted, not merely that a task returned.
7. **AI task truthfulness.** The memo and signal Celery tasks are placeholders. Return an explicit `not_implemented`/disabled status or implement the provider/engine integration with evidence provenance, model/version, prompt/config, error handling and human review. Never label a placeholder as a completed AI analysis.

### P1 — improve reliability, reproducibility and consistency

8. **Workspace workflow invariants.** Expand tests for invitation expiry/reuse, role transitions, reviewer-not-submitter, evidence isolation, idempotency replay, concurrent decisions, audit completeness and SQLite/PostgreSQL transaction semantics if multiple DB backends are supported.
9. **Strategy research validity.** The moving-average baseline and illustrative cost model are not a walk-forward study. Build point-in-time datasets, realistic instrument-specific cost/financing/roll models, out-of-sample validation, regime splits and reproducible experiment records before drawing performance conclusions.
10. **Cost model units.** Verify whether each strategy passes price or notional to `compute_costs`; its cost components are percentage-of-notional amounts, and the optional quantity parameter is currently unused. Add currency/venue-aware fee fixtures and buy/sell reconciliation.
11. **Portfolio accounting.** Connect snapshots to durable transactions, orders, fills, fees, cash, positions and corporate actions. Explicitly label unverified/user-reported data and distinguish pending reservations from executed cash flows.
12. **Architecture documentation.** Reconcile `ARCHITECTURE.md` with the actual tree, database, task queue, API routes and deployed topology. Mark planned services/endpoints as planned rather than implemented. Add a canonical docs index and ownership/status metadata.
13. **Operational evidence.** Link every deployment claim to a specific environment, commit, migration state, health check, test run and rollback procedure. Keep the PythonAnywhere, Vercel, Google sign-in and SQLite incident reports dated and environment-specific.

### P2 — research roadmap

14. Complete the BSM/options work as a separately versioned module: calculator, volatility surface, delta-hedging replay and realized-versus-implied P&L, each with fixtures and numerical validation.
15. Implement GARCH/stochastic volatility, CVaR and stress scenarios only with data/version provenance and independently reproducible outputs.
16. Add PBO, deflated Sharpe, purged cross-validation and multiple-testing controls after a reliable experiment store and untouched out-of-sample process exist.
17. Link event records to affected instruments and measured reaction windows; formalize regime definitions and parameter stability.
18. Expand the instrument master to include venue, contract/expiry, multiplier, tick, currency, timezone, session, price type, provider and entitlement.

## 3. Issue inventory — open and closed

Only two issues were returned for `vitrixLab/trade` at review time.

| Issue | State | Existing intent | Review disposition |
|---|---|---|---|
| [#1 — BSM research review](https://github.com/vitrixLab/trade/issues/1) | Closed (completed) | Review the BSM research synthesis and its evidence classifications | Keep closed. It is a completed document-review task, not evidence that a BSM calculator, volatility surface or delta-hedging module exists. Track implementation in #2. |
| [#2 — 4-week sprint / 12-week research plan](https://github.com/vitrixLab/trade/issues/2) | Open | Deliver data, strategies, risk, options and governance work | Keep open and use as the umbrella. Update its checklist to distinguish implemented foundations, partial integrations, placeholders and unimplemented research. This report is linked from #2. |

Issue #1's closed state is appropriate: its subject is a review of `docs/QUANT_TRADING_FULL_SWING_RESEARCH.md`. The original issue's recommendation to add findings and build an options module remains a follow-up, not a reason to reopen the review issue.

Issue #2 should remain open. The current repository contains more than the original research skeleton, but the core acceptance criteria—point-in-time ingestion, validated baseline strategy results, portfolio-wide risk integration, options module and paper governance—are not established merely by the presence of scaffolding.

## 4. Updated work breakdown for issue #2

Use the following status interpretation when maintaining the sprint checklist:

| Area | Codebase status | Next verifiable deliverable |
|---|---|---|
| Workspace review and evidence | Implemented foundation | Complete negative/concurrency/isolation tests; document session/auth contract and audit guarantees |
| Transaction-plan submission | Implemented research-only endpoint | Test persistence, authorization and idempotency; explicitly distinguish approval from execution |
| Orders/positions | Illustrative/read-only in-memory path | Durable event-sourced records and reconciliation, or clearly mark as demo-only |
| Market data | Partial collector/snapshot implementation | Provider-by-provider persisted ingestion, freshness/vintage metadata and failure/replay tests |
| AI research/signal tasks | Placeholder | Implement and test or return explicit not-implemented status |
| Baseline strategies | Prototype | Correct VWAP semantics; version specs and datasets; run reproducible cost-aware walk-forward tests |
| C++ risk engine | Deterministic foundation | Prove full lifecycle wiring, margin/exposure semantics, restart/partial-fill behavior and test evidence |
| USGOLD paper simulator | Offline simulation implementation | Expand scenario coverage and verify all assumptions; do not imply broker connectivity |
| BSM/options | Research document only in this review | Implement calculator/surface/hedging module with numerical fixtures |
| Portfolio/risk integration | Partial schemas/templates and engine limits | Durable reconciled ledger and cross-strategy exposure/risk budget |
| CI | Configured | Attach actual passing run URL and tested commit SHA |

### Definition of done

A checklist item is complete only when all of the following exist:

- Implementation path and authoritative contract are identified.
- Tests cover normal, boundary, invalid, failure, retry and authorization cases appropriate to the feature.
- Data provenance, timestamps, instrument identity and configuration/version are recorded.
- A reproducible test run or reviewed artifact is linked to the exact commit.
- User-facing and documentation claims match actual behavior.
- No research task silently enables autonomous live execution.

## 5. Documentation corrections recommended

- Update `ARCHITECTURE.md` to show the actual FastAPI/SQLAlchemy/SQLite and Celery configuration and mark PostgreSQL/TimescaleDB/Redis, WebSockets and unimplemented AI endpoints as planned unless verified in code/deployment.
- Add a `docs/README.md` or root docs index listing each document, owner, status (implemented contract / research / runbook / proposal), last review and code/test links.
- Add an implementation-status matrix to `docs/PLAN.md` and `docs/ISSUE_REMEDIATION_PLAN.md`.
- Label the C++ strategy as a prototype and correct the VWAP terminology before using its output in research reports.
- Mark all seeded in-memory order/position data, synthetic examples and placeholder AI responses as illustrative/non-authoritative.
- Maintain a clear separation among the BSM research review (#1), BSM implementation work (#2), workspace approval records, and any future execution authorization.

## 6. Review limitations

This review used the default-branch Git tree and selected source/document files, plus all issues returned for the repository. It did not execute the test suite, inspect every line of all 191 files, inspect every issue comment or PR review thread, audit secrets/deployed infrastructure, or independently validate trading performance. The issue inventory is complete only for the two issues returned by the repository issue searches at this timestamp. Re-run the inventory before using it as a release gate.
