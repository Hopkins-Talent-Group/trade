# GitHub issue remediation plan

**Proposal based on the November 29, 2026 review.** Fix ingestion reporting and order costs first. A walk-forward result depends on knowing what data was available at each decision and what each simulated trade cost. The findings-log corrections and the organization audit can proceed independently.

## Issue ownership and closure

| Issues | Reviewed state | Proposed disposition |
| --- | --- | --- |
| Four-week research sprint · [upstream #2](https://github.com/Hopkins-Talent-Group/trade/issues/2) · [origin #2](https://github.com/vitrixLab/trade/issues/2) | Both open. Upstream names the target repository and has an assignee. | Use upstream #2 for the checklist. Correct the week 1 and 2 progress reports, link the origin copy to upstream, and attach the evidence below as each deliverable lands on upstream `main`. |
| Black–Scholes–Merton (BSM) research review · [upstream #1](https://github.com/Hopkins-Talent-Group/trade/issues/1) · [origin #1](https://github.com/vitrixLab/trade/issues/1) | Upstream open, origin closed. All eight findings are recorded on both default branches. | Keep origin #1 closed. Close upstream #1 with links to the eight findings and to upstream #2 for the options module. Track the fixture and API documentation corrections in #2. |
| Organization infrastructure audit · [upstream #4](https://github.com/Hopkins-Talent-Group/trade/issues/4) | Open. The issue records an initial repository inventory. | Keep open for the directive, inventory ownership, and execution-engine evidence described below. |

## Week 1 · Make data runs auditable

The registry, 11 provider entries, and four sample files exist. Both Celery tasks currently return `completed` without contacting a provider or saving an observation. [Ingestion tasks](../backend/app/tasks/data_tasks.py) · [Provider configuration](../config/data-providers.example.json) · [Source registry](DATA_SOURCE_REGISTRY.md)

1. Connect market-bar ingestion and macro refresh to their configured read-only sources. For each run, record the source and query, retrieval time, observation period, publication or vintage time where available, row count, and freshness. Preserve the source artifact or an immutable reference. Return success after the validated records and run log are stored. Distinguish disabled providers, empty results, provider failures, and storage failures.
2. Make historical queries accept an **as-of** time. Select the vintage available by that time and the instruments eligible on that date, including later delistings. Record gaps where historical membership or release timing cannot be established.
3. Attach one recorded retrieval for each task and a failure-case log. Replay a revision and a delisting across two cutoff dates. The earlier query must return the original value and include the then-listed instrument. The later query must expose the revision and show the instrument's delisted status. Retrying the same input must preserve its vintage without duplicating observations.

### Repair the sample records

- Change the relative-pricing sample ID to `FIND-20261120-006`. The log assigns `-001` to the no-arbitrage equation. To preserve the reviewer's classification of `-006`, add `ANALYSIS` to the research-finding schema and document its meaning in the findings-log template. [Sample](../examples/research-finding.sample.json) · [Schema](../schemas/research-finding.schema.json) · [Findings log](RESEARCH_FINDINGS_LOG.md)
- Remove the unsupported top-level `notes` property from the portfolio sample. Preserve its illustrative-data explanation in the portfolio template and retain the sample's `user_reported` status. [Sample](../examples/portfolio-snapshot.sample.json) · [Schema](../schemas/portfolio-snapshot.schema.json) · [Portfolio template](PORTFOLIO_SNAPSHOT_TEMPLATE.md)
- Validate all four samples against their Draft 2020-12 schemas, resolving shared references locally. Check that the research sample ID, title, and classification agree with the same log entry.

## Week 2 · Correct costs before measuring performance

Both baseline strategies propose 100 shares and pass one share's price to `compute_costs`, which expects the whole order's notional. Compute quantity once and use `price × quantity` in both the trend and mean-reversion paths. [Baseline strategies](../backend/app/strategies/baseline.py) · [Cost model](../backend/app/strategies/cost_model.py)

| Regression case using the repository's illustrative rates | Expected result |
| --- | --- |
| Buy 100 shares at ₱100 each | ₱25 commission + ₱1 exchange fee + ₱5 spread + ₱2 slippage = **₱33**. Both paths currently report ₱20.08. |
| Sell the same order | **₱93**, including ₱60 sell-side tax. |
| Buy one share at ₱100 | **₱20.08** with the minimum commission. |

Once the data and fee checks pass, run both strategies on chronological train/test windows. Document feature definitions, windows, data sources, signal timing, and simulated fill timing. Publish the command, code and data versions, split dates, trade counts, turnover, gross and net returns, costs, and drawdown. A reviewer should be able to reproduce the per-window results, reconcile gross P&L to net P&L, and verify each signal used only observations available at its decision time.

## Weeks 3 and 4 · Deliver the risk and options research

The reviewed C++ engine includes a fixed daily-loss cap. Its commit was on origin `main` and in an open upstream PR. Track the remaining research against the outputs below. [Engine PR #3](https://github.com/Hopkins-Talent-Group/trade/pull/3) · [Research plan, §17](QUANT_TRADING_FULL_SWING_RESEARCH.md#17-a-12-week-research-plan)

| Sprint deliverable | Proposed implementation and acceptance evidence |
| --- | --- |
| Volatility forecasts and tail limits | Fit a documented volatility model, starting with GARCH(1,1), on each training window. Record dated forecasts against subsequent realized volatility. Compute conditional value at risk (CVaR, or expected shortfall) for a stated horizon and confidence level. Show a hand-checkable loss sample and portfolio cases on both sides of the proposed research limit. |
| Historical stress tests | Replay the 1987, 1998, 2008, and 2020 shocks. For each, publish dates, source series, exposures, shock assumptions, and resulting portfolio loss. Identify any proxy used for an instrument without history in that period. |
| BSM calculator and implied-volatility surface | Implement European call and put prices plus delta, gamma, vega, theta, and rho. Verify put–call parity and compare Greeks with finite differences. Recover known volatility from synthetic option prices, then report quote filters and repricing errors for a dated surface across strikes and expiries. |
| Delta hedging and realized-versus-implied P&L | Run a paper hedge with an explicit rebalance schedule, financing, and costs. Publish a ledger that reconciles premium, hedge trades, cash flows, terminal payoff, and net P&L. Report entry implied volatility and realized volatility over the same holding period. |
| Human review of a transaction plan | Add a link in §17's options row to `POST /api/v1/transaction-plans`. Describe how a reviewer submits a research plan and how the response identifies it as `submitted`. Verify the example against the [API contract](../api/openapi.yaml) and [handler](../backend/app/api/v1/endpoints/transaction_plans.py). |

Close the sprint when upstream #2 links the implementation and reproducible outputs for each in-scope row. Carry the original plan's purged cross-validation, probability of backtest overfitting, deflated Sharpe ratio, multiple-testing adjustment, and paper-portfolio governance into the post-sprint follow-up.

## Organization audit · Establish the Phase 1 evidence

1. Ask the directive owner for a commit-pinned link to the Machine Base AI directive cited as `docs/DIRECTIVE PLAN 001.md`. That path was absent from upstream `main` at review time. Update #4 with the verified repository, revision, and path.
2. Reconcile the proposed deterministic Python execution engine with the reviewed implementation. The executable instantiates a C++ `StubGateway` that simulates a bracket order. Record the implementation language, entry point, and evidence for the supported mode. If a separate Python adapter exists, identify its repository, revision, and paper-mode verification. Treat broker integration as unverified until that evidence is available. [Engine entry point](https://github.com/vitrixLab/trade/blob/7651d726513e16e4f7841c4c8371e47684d21e0a/src/main.cpp) · [Gateway implementation](https://github.com/vitrixLab/trade/blob/7651d726513e16e4f7841c4c8371e47684d21e0a/src/trading/execution/IBKR.cpp) · [Operating protocol](OPERATING_PROTOCOL.md)
3. Have the infrastructure owner record the Mac CPU, GPU, and RAM, and the account owners confirm access status for GitHub, Vercel, Google Workspace, and Interactive Brokers. Keep sensitive details in a restricted inventory. In the public issue, record the responsible roles, verification dates, and outstanding inputs.

Close the audit when a reviewer can open the directive at the recorded revision, identify the demonstrated execution mode, and trace each required inventory item to its owner and verification status. Record any outstanding deployment decision separately.
