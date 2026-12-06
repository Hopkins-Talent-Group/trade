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


---

# Documentation-corpus synthesis addendum

**Added:** 2026-12-07  
**Purpose:** Incorporate the Deep Research synthesis of the repository's research, operating, portfolio, market-data, and execution documentation into the code-and-issue audit above.

## 1. Coverage and evidence discipline

The synthesis surfaced the following documentation paths under `docs/`:

- `docs/OPERATING_PROTOCOL.md`
- `docs/AI_QUANT_STRATEGY.md`
- `docs/DATA_SOURCE_REGISTRY.md`
- `docs/EVENT_LEDGER.md`
- `docs/MARKET_OBSERVATION_TEMPLATE.md`
- `docs/RESEARCH_FINDINGS_LOG.md`
- `docs/PORTFOLIO_SNAPSHOT_TEMPLATE.md`
- `docs/QUANT_TRADING_FULL_SWING_RESEARCH.md`
- `docs/DIRECTIVE-002.md`
- `docs/futures-simulation.md`
- `docs/TRANSACTION_LEDGER_TEMPLATE.md`
- `docs/ISSUE_REMEDIATION_PLAN.md`
- `docs/chatgpt/CODEBASE_AND_ISSUE_FINDINGS_2026-12-06.md`

**Important coverage qualification:** The Deep Research pass did not establish a reproducible, machine-generated listing of every Markdown file under `docs/`. The paths above are the documents surfaced in the research pass and prior repository inspection; they must not be represented as a verified exhaustive inventory. Nested or newly added Markdown files may be missing. Likewise, the repository issue review previously returned issues #1 and #2; the report's issue conclusions are scoped to those retrieved records, not a guarantee that no additional issue pages or comments exist. Before treating this report as a formal compliance attestation, rerun a recursive tree listing and paginate the complete issue and comment collections.

This addendum deliberately separates:
- **Observed implementation:** behavior supported by inspected source files.
- **Documented intent:** requirements or workflows stated in Markdown.
- **Inference/recommendation:** a proposed control or a risk implied by a mismatch.

Some paths and symbol names mentioned in the Deep Research narrative (for example legacy `backend/routes/*`, `src/ai/*`, `src/brokers/*`, `trading_engine/*`, and particular test modules) were not verified against the inspected repository tree. They are therefore not used here as evidence. The source-of-truth implementation references remain the concrete paths in the main audit: `backend/app/api/v1/router.py`, `backend/app/core/security.py`, `backend/app/db/session.py`, `backend/app/api/v1/endpoints/workspace_plans.py`, `backend/app/db/plans.py`, `backend/app/tasks/data_tasks.py`, `backend/app/tasks/ai_tasks.py`, `backend/app/api/v1/endpoints/market.py`, `frontend/lib/api.ts`, `frontend/lib/access.ts`, `frontend/app/workspaces/[workspace_id]/reviews/decision-form.tsx`, `src/trading/risk/Manager.cpp`, and `src/trading/strategy/Engine.cpp`.

## 2. Documentation inventory and role classification

| Document | Primary role | Evidence/status interpretation | Main overlap or dependency |
|---|---|---|---|
| `OPERATING_PROTOCOL.md` | Research operating procedure | Governance/process guidance; workflow steps are not automatically enforced merely because they are documented | AI strategy, event ledger, observations, portfolio snapshots |
| `AI_QUANT_STRATEGY.md` | AI-assisted research framework | Policy and intended decision architecture; distinguish proposed model behavior from the placeholder task implementation | Operating protocol, market observations, event ledger, human review |
| `DATA_SOURCE_REGISTRY.md` | Provider and source reference | Data-source inventory; not itself proof that each source is connected, licensed, refreshed, or quality-checked | Market API, data tasks, provenance and instrument identity |
| `EVENT_LEDGER.md` | Event capture template | Manual/research record unless a persisted event model and ingestion workflow are demonstrated | Operating protocol, macro data, market observations |
| `MARKET_OBSERVATION_TEMPLATE.md` | Market-context capture template | Research template; a template does not establish a deterministic regime classifier | AI strategy, event ledger, market-data endpoints |
| `RESEARCH_FINDINGS_LOG.md` | Research knowledge log | Mixed research evidence; literature claims and in-house empirical results need separate labels and reproducible references | Full swing research, backtests, strategy versioning |
| `PORTFOLIO_SNAPSHOT_TEMPLATE.md` | Portfolio-state reporting template | Reporting contract/intended fields; compare each field to persisted, authoritative portfolio and fill data | Transaction ledger, risk manager, orders and executions |
| `QUANT_TRADING_FULL_SWING_RESEARCH.md` | Quantitative research reference | Theory and methodology; not executable acceptance criteria without metrics, datasets, and tests | AI strategy, risk controls, validation methodology |
| `DIRECTIVE-002.md` | USGOLD system/design directive | Design intent for offline/paper research and controlled human workflow; not evidence of a live broker integration | Instrument registry, simulator, risk, approval, execution boundary |
| `futures-simulation.md` | Futures simulation design/procedure | Simulation specification; verify contract metadata, roll logic, fills, fees, and calendar coverage in code/tests | Futures engine, data provenance, risk and validation |
| `TRANSACTION_LEDGER_TEMPLATE.md` | Trade/transaction record template | Intended audit record; reconcile against order, execution/fill, fee and cash mutation persistence | Portfolio snapshot, orders, executions, reconciliation |
| `ISSUE_REMEDIATION_PLAN.md` | Remediation planning | Planning/status document; GitHub issue state and code/test evidence supersede stale checkboxes or prose | Issue #2, security, data, risk, CI |
| This report | Engineering audit | Secondary synthesis; should remain dated and evidence-qualified | All documentation and implementation areas |

### Required maintenance convention

Every normative document should identify an owner, status, last-reviewed date, authoritative implementation contract, and verification evidence. Use explicit labels such as **Implemented**, **Partially implemented**, **Proposed**, **Research reference**, and **Historical**. Avoid verbs such as “supports”, “enforces”, “integrates”, or “reconciles” unless a concrete code path and test demonstrate the behavior.

## 3. Cross-document synthesis

### 3.1 Operating protocol and research lifecycle

The operating protocol describes a recurring cycle of observation, event monitoring, research, evidence review, and portfolio decision-making. The AI strategy and market-observation documents provide analytical inputs; the event ledger captures catalysts; the findings log retains research outcomes.

The repository has a workspace-scoped plan/evidence/review workflow, including plan submission and reviewer decisions. This is meaningful workflow infrastructure, but it should not be conflated with a fully automated quant-research lifecycle. In particular, a documented step is not a code-enforced gate unless the backend validates it and a test proves rejection of invalid transitions.

**Recommendation:** Define a single lifecycle state machine and link every document's step to a persisted entity and transition. At minimum distinguish idea, data-ready, experiment-registered, backtest-complete, independently-reviewed, paper-approved, paper-running, suspended, and retired. Record actor, timestamp, rationale, input snapshot, code revision, and output artifact for every transition.

**Acceptance evidence:** API tests prove illegal transitions are rejected; audit records identify the actor and immutable source artifacts; the UI cannot bypass server-side transition rules.

### 3.2 Data-source registry, provenance, and instrument identity

The data-source registry is a catalogue, not an ingestion guarantee. The event and observation templates depend on market and macro inputs being correctly identified, timestamped, and attributable. The main code audit found that current ingestion is bounded and partial; macro refresh support is not a complete historical-data platform.

Instrument naming is a separate but coupled concern. Gold spot, a broker-specific gold product, and exchange-traded micro-gold futures are not interchangeable instruments. Likewise, futures root symbols and individual dated contracts require distinct identities. Aliases must never silently imply identical venue, currency, multiplier, session, settlement, or trading hours.

**Recommendation:** Introduce a canonical instrument contract with immutable instrument ID, asset class, venue, currency, contract multiplier, tick size/value, trading calendar, timezone, session, expiry/roll rules, broker aliases, and source-specific symbols. Store market-data timestamps in UTC while retaining source timezone/session metadata. Record provider, retrieval time, event time, adjustment policy, units, and quality status.

**Acceptance evidence:** Contract tests reject unknown aliases and incompatible units; fixtures demonstrate explicit mapping for each supported instrument; ingestion tests preserve event and retrieval timestamps; stale/missing data blocks downstream research or is visibly marked as degraded.

### 3.3 Event ledger and market observations

The event ledger and observation template have complementary roles but risk duplicating regime labels, directional views, and catalyst narratives. Keep raw event facts separate from analyst interpretation and measured market response. Do not let an AI-generated interpretation overwrite the source event.

**Recommendation:** Define one shared schema for event identity and observation linkage. Store expected/actual values only where sourced; store analyst interpretation as a separately attributed version. Any impact score should include its calculation window, benchmark, and source data, rather than an unqualified subjective number.

**Acceptance evidence:** A saved observation references the exact market-data snapshot and event IDs used; edits retain history; tests verify that an interpretation cannot mutate the raw event payload.

### 3.4 Research findings and strategy validation

The research findings log and full-swing research document mix theoretical background, external claims, and internal empirical findings. These must be separated because a literature result is not evidence that this repository's strategy has the same properties.

The code audit found a baseline strategy and an illustrative cost model, not a complete reproducible, cost-aware walk-forward research framework. The strategy implementation also has a VWAP naming/semantics issue: the helper in `src/trading/strategy/Engine.cpp` computes typical price `(high + low + close) / 3`, which is not volume-weighted average price. A strategy comparing price to that helper is comparing against a typical-price proxy, not true VWAP.

**Recommendation:** Every experiment should record hypothesis, trial count, parameter search space, data version, universe/instrument definition, train/validation/test periods, code commit, random seed, costs, slippage, and final metrics. Separate exploratory results from untouched out-of-sample results. Report uncertainty and multiple-testing/selection bias; do not adopt a universal Sharpe threshold without calibrating it to the strategy, sample, and risk mandate.

**Acceptance evidence:** A clean checkout can reproduce a run from a manifest; tests cover no-lookahead boundaries and cost application; VWAP tests use volume-weighted fixtures and fail if typical price is substituted; reports include trial count and out-of-sample segmentation.

### 3.5 Portfolio snapshot, transaction ledger, and risk accounting

The portfolio snapshot template and transaction-ledger template should be treated as two views of one accounting model. The snapshot is a point-in-time state; the ledger is the event history that explains how the state changed. An order is an instruction, not a fill; a fill is an execution event, not necessarily a fully reconciled cash/position mutation.

The repository contains order/execution-oriented structures, but the audit did not establish a complete broker-grade ledger with durable partial-fill, fee, correction, and reconciliation semantics. The illustrative in-memory order endpoint is not an authoritative portfolio book. Risk controls in `src/trading/risk/Manager.cpp` provide a foundation (daily loss, projected loss, trade count, kill switch and sizing), but their existence alone does not prove end-to-end enforcement across restart, partial fills, session boundaries, and aggregate portfolio exposure.

**Recommendation:** Make immutable fill/transaction events the accounting source of truth. Derive positions, cash, realized/unrealized P&L, fees, and snapshots from those events. Add reconciliation against broker/simulator statements. Keep order intent, order state, fill events, and accounting postings distinct. Add portfolio-level limits in addition to per-trade sizing.

**Acceptance evidence:** Deterministic tests cover multiple partial fills, duplicate/out-of-order events, cancel/replace, rejects, fees, corrections, restart/replay, session reset, and reconciliation mismatch. Snapshot totals reconcile exactly to the event ledger within explicit rounding rules.

### 3.6 Human approval and execution boundary

The directives emphasize human control and separation between research, paper simulation, and execution. The current workspace review UI and backend support review records, but a recorded review is not necessarily an execution authorization. The USGOLD workflow is offline paper simulation, not proof of live broker connectivity. Plan submission is research workflow, not order execution.

**Recommendation:** Enforce mode boundaries server-side and at adapter construction: offline research, paper simulation, and live execution must be explicit, mutually exclusive modes. Default to offline/paper. Live mode should fail closed unless separately configured, authenticated, authorized, and explicitly approved. Bind approval to a specific immutable proposal version, instrument, size, risk snapshot, expiry, and execution mode; invalidate it if any material field changes.

**Acceptance evidence:** Integration tests prove an unapproved, expired, modified, or wrong-mode proposal cannot reach an execution adapter; production configuration cannot silently enable live mode; audit logs capture approval and execution correlation IDs.

### 3.7 Authentication and security

The inspected bearer-token helper in `backend/app/core/security.py` is explicitly a placeholder, and the development configuration allows missing-token behavior for a development researcher path. Do not infer that all authentication is absent: the workspace flow also has session/cookie and membership checks. Conversely, do not infer that those checks protect every endpoint merely because they exist.

**Recommendation:** Build an endpoint-by-endpoint authorization matrix. Identify session-authenticated routes, bearer-authenticated routes, development-only exceptions, role requirements, and execution-sensitive operations. Fail closed outside local development. Validate issuer, audience, expiry, signature, key rotation, CSRF protections where cookie auth is used, and workspace membership on every scoped resource.

**Acceptance evidence:** Automated tests cover unauthenticated, wrong-role, cross-workspace, expired-token, invalid-signature, and development-bypass attempts for every sensitive route. Deployment checks reject unsafe debug settings.

### 3.8 Operations, deployment, testing, and CI

The operating and directive documents imply recurring operational controls, but documentation does not prove they are automated. The repository contains CI workflows for multiple components; the prior audit did not execute them, and no green build should be inferred from workflow presence. Nor does a configured workflow prove coverage of the critical cross-layer paths.

**Recommendation:** Publish a runbook for environment configuration, migrations, backup/restore, data-provider outages, task queue recovery, observability, incident response, and safe shutdown. Add an end-to-end paper simulation job to CI, plus security and dependency checks. Treat deployment configuration and operational secrets separately from checked-in examples.

**Acceptance evidence:** CI run URLs and commit SHAs are recorded; restore drills are timed and verified; simulated provider/task failures produce observable alerts; a paper-trading integration test exercises data-to-signal-to-review-to-simulation-to-ledger reconciliation.

## 4. Prioritized remediation roadmap

| Priority | Remediation | Why it matters | Definition of done |
|---|---|---|---|
| P0 | Close authentication and authorization gaps | Prevent unauthorized access and unsafe environment bypasses | Endpoint matrix; fail-closed production config; comprehensive 401/403 and cross-workspace tests |
| P0 | Enforce research/paper/live mode boundary and human approval | Prevent research artifacts from becoming executable orders without authorization | Immutable approval binding; explicit mode checks; negative integration tests at adapter boundary |
| P1 | Canonical instrument and market-data contracts | Prevent symbol, unit, venue, contract, and timestamp mismatches | Registry plus alias/metadata tests; UTC provenance; quality and staleness gates |
| P1 | Correct VWAP semantics | Avoid a strategy signal being mislabeled or computed incorrectly | True volume-weighted calculation or rename to typical price; fixtures and regression tests |
| P1 | Durable transaction/fill ledger and reconciliation | Establish trustworthy portfolio and P&L state | Immutable fill events, accounting postings, replay, broker/simulator reconciliation tests |
| P1 | End-to-end risk enforcement | Ensure limits survive fills, restarts, and aggregate exposure | Restart/partial-fill/session-reset and portfolio-level limit tests |
| P2 | Reproducible research manifests and validation | Reduce lookahead, selection bias, and irreproducible results | Versioned datasets/code/parameters/costs/trial counts and reproducible out-of-sample reports |
| P2 | Unify event and observation schemas | Reduce duplicate and inconsistent research state | Shared schema, version history, immutable source facts and linked interpretations |
| P2 | Operational runbooks and recovery evidence | Make failures diagnosable and recoverable | Documented restore drill, alerting tests, task recovery and safe shutdown |
| P3 | Documentation ownership and lifecycle labels | Prevent plans/templates from being mistaken for implemented controls | Every normative doc has owner, status, review date, code/test links |

## 5. GitHub issue reconciliation

The prior repository issue retrieval returned:

- **Issue #1 — BSM research review:** closed. Closure should be interpreted narrowly as completion of that research-review task. It is not evidence that a full production Black–Scholes calculator, volatility surface, or delta-hedging subsystem exists unless such implementation and tests are independently located.
- **Issue #2 — four-week research sprint:** open. It remains an umbrella for the research plan. The code/documentation gaps in this report should be translated into independently testable tasks rather than silently treated as complete because a document was written.

The previous audit appended a codebase implementation review to issue #2. This addendum does not change issue state. Issue completeness is limited to the issue records retrieved in the earlier review; a fresh paginated issues-and-comments audit is required before claiming repository-wide exhaustive issue coverage.

## 6. Corrections to unsafe or unsupported interpretations

The following interpretations should not be repeated as established facts without fresh source verification:

1. A path mentioned in a research narrative is not proof the path exists. In particular, legacy-looking paths and symbol names listed in the research narrative were not validated and are excluded as evidence here.
2. A template is not a persisted schema; a design directive is not an implemented integration; a workflow file is not proof of a successful CI run.
3. A human-review record is not equivalent to an enforced authorization gate.
4. A simulator is not a live broker adapter; an order intent is not a fill; an open order is not a position.
5. A typical-price calculation is not VWAP.
6. A closed research-review issue is not blanket acceptance of all related software implementation.
7. No test, security audit, trading-performance result, deployment drill, or complete repository-wide docs/issues enumeration is claimed by this addendum.

## 7. Recommended next audit pass

To convert this synthesis into a fully exhaustive governance baseline:

1. Enumerate the current `main` tree recursively and filter all case-insensitive `*.md` paths under `docs/`; compare that list to the inventory above.
2. Fetch every listed Markdown file in full and record its blob SHA and last commit metadata.
3. Retrieve open and closed issues with pagination; fetch every issue's comments and linked PRs/commits; reconcile status against code and test evidence.
4. For each implementation claim, locate the concrete function/model/route and at least one test. Mark missing evidence as **unverified**, not implemented.
5. Run the repository's documented CI/test commands and record exact commit SHA, command, environment, exit status, and workflow URL. Do not retrofit a green status from configuration alone.
6. Review security and deployment configuration separately; do not treat this documentation synthesis as a penetration test or production readiness approval.

**Overall assessment:** The repository has useful research governance documents and a substantial workspace review foundation, but the documentation corpus describes a broader operating and trading-control system than the implementation evidence currently establishes. The engineering priority is to turn the highest-risk promises—authentication, mode separation, instrument/data contracts, accounting, and risk enforcement—into explicit server-side contracts with negative tests and auditable evidence. Keep research guidance, proposals, and implemented controls visibly distinct.
