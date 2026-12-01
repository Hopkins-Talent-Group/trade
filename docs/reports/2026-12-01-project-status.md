# Project status · December 1, 2026

The multi-asset C++ engine merged upstream and runs locally as a simulation. It uses sample prices, a simulated AI filter, and a simulated Interactive Brokers gateway. [Merged engine PR #3](https://github.com/Hopkins-Talent-Group/trade/pull/3) · [Engine entry point](../../src/main.cpp)

## Verification

The working tree was clean at commit `2653424` on `directive-001/multi-asset-ai-engine` when these checks ran.

| Check | Result |
| --- | --- |
| C++ build | `cmake --build build --parallel 4` succeeded. |
| C++ test suite | `ctest --test-dir build --output-on-failure` passed all 54 tests. |
| Engine startup | `./build/mnq-robot --asset` started successfully with each of `MNQ` (Micro Nasdaq), `MGC` (Micro Gold), and `GC` (Gold). |
| API and frontend | End-to-end verification remains pending. |

## Backtest blockers

1. The market-bar and macro-data jobs return `completed` without fetching or saving observations. Backtests need a record of the data available at each decision. [Ingestion tasks](../../backend/app/tasks/data_tasks.py)
2. Both baseline strategies propose 100-share orders but calculate fees using one share’s price. This understates simulated trading costs. [Baseline strategies](../../backend/app/strategies/baseline.py) · [Cost model](../../backend/app/strategies/cost_model.py)

## Upstream work

The remediation plan was awaiting review in PR #5 as of December 1. It prioritizes ingestion and order-cost fixes before walk-forward performance testing. [Remediation plan](../ISSUE_REMEDIATION_PLAN.md) · [Plan PR #5](https://github.com/Hopkins-Talent-Group/trade/pull/5)

Three upstream issues remained open at the time of review. [Four-week research sprint #2](https://github.com/Hopkins-Talent-Group/trade/issues/2) · [Options research review #1](https://github.com/Hopkins-Talent-Group/trade/issues/1) · [Infrastructure audit #4](https://github.com/Hopkins-Talent-Group/trade/issues/4)
