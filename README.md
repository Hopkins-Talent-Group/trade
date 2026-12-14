# Trading Analysis Engine & Research Workspace

A research-first workspace for recording portfolio state, market data, major events, hypotheses, quantitative findings, and evidence-backed investment plans. Replace the `<PLACEHOLDER>` values below with your instrument, region, currency, and venue details.

The research API is hosted on PythonAnywhere. [API health](https://vitrixlab.pythonanywhere.com/api/v1/health) · [Deployed API schema](https://vitrixlab.pythonanywhere.com/api/v1/openapi.json)

See the [system architecture](ARCHITECTURE.md) for request routing, authentication, persistence, and the planned tenant boundary.

## Operating principles
- Research and analysis are separate from trade authorization and execution.
- Every observation must carry a source, timestamp, timezone, retrieval time, and confidence.
- Distinguish facts, estimates, hypotheses, model outputs, and decisions.
- Never treat stale, missing, or unverified data as current.
- Include fees, taxes, slippage, liquidity, and position sizing in all trade analysis.
- Backtests must account for survivorship bias, look-ahead bias, corporate actions, and transaction costs.
- AI-generated findings require human review; no autonomous order placement is authorized by this repository.

## Directory layout
- `docs/` — operating protocol, strategy framework, data-source registry, event ledger, market observation template, research findings log, portfolio and transaction ledger templates.
- `schemas/` — JSON Schema contracts for events, market bars, macro observations, portfolio snapshots, and research findings.
- `examples/` — illustrative sample fixtures (unverified; do not treat as market data).
- `config/` — data-provider registry example (no secrets).
- `api/` — OpenAPI contract for the read-only intelligence API.
- `include/manifest/` and `src/` — C++20 manifest/foundation engine (file hashing, repository scanning, git provenance).
- `tests/` — GoogleTest suite for the foundation engine.

## Futures research

The `mnq-robot replay` and `mnq-robot paper` commands share an explainable strategy, portfolio risk checks and a simulated fill ledger for Micro Gold and Micro Nasdaq-100 futures. Run the synthetic example or supply your own dated bars to measure results after costs. [Replay and paper trading guide](docs/futures-simulation.md)

## Spot gold research

Directive 002 has an offline USGOLD paper simulator. It validates a long-entry signal against a dated bid/ask quote, sizes it in whole troy ounces, and replays partial fills and protective exits. The bundled example runs locally with synthetic inputs. [Run the example](docs/DIRECTIVE-002.md#run-the-offline-paper-example) · [Entry signal schema](schemas/usgold-entry.schema.json)

## Continuous integration

GitHub Actions runs the integration suites on pushes and pull requests. The C++ job builds with GCC 14, runs GoogleTest via CTest, and runs the Python research suite against the newly built replay binary. The backend job exercises FastAPI, SQLite and the offline USGOLD simulator. The frontend job lints and builds the Next.js TypeScript app, then opens it in Chromium against a local FastAPI worker with a synthetic collector snapshot. [Workflow](.github/workflows/integration.yml)

To reproduce the browser suite, activate a Python 3.11 environment with the PythonAnywhere backend requirements installed. From `frontend/`, run the following with Node 24. The tests start and stop both local servers.

```sh
npm ci
npx --no-install playwright install chromium
BACKEND_ORIGIN=http://127.0.0.1:18000 npm run build
npm run test:integration
```
