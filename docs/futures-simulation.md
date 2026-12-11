# Futures alerts, historical replay and paper trading

The `mnq-robot` executable evaluates completed one-minute bars for Micro Gold (MGC) and Micro E-mini Nasdaq-100 (MNQ). Replay reads historical bars. Paper mode consumes the same format as new bars arrive and flushes its events and portfolio report after each minute. Both modes use the same strategy and simulated fills.

## Run a replay

Build with CMake and a C++20 standard library that provides chrono time-zone support. The session filter uses the system's America/New_York time-zone data.

```sh
cmake -S . -B build
cmake --build build --parallel 4
./build/mnq-robot replay --input examples/futures-research.sample.jsonl
```

The fixture is synthetic. With the default cost assumptions its two closed trades produce −$47.50 net, including $5.00 in commissions. Its purpose is to verify accounting. Use dated futures-contract data and the applicable costs for a performance study. Gold spot and the Nasdaq Composite use different instruments and price bases. [Example input](../examples/futures-research.sample.jsonl)

Use `--from-date` and `--through-date` for an inclusive range of UTC bar-close dates. Each replay starts flat at the first selected bar. The optional Celery task `ai.run_backtest` runs the same executable for strategy `futures-vwap`. On the worker, enable `CPP_ENGINE_ENABLED`, set `CPP_ENGINE_PATH` to the executable, and place the enriched archive at `MARKET_DATA_DIR/futures-bars.jsonl`. Missing data and invalid ranges fail the task.

## Supply historical or incoming bars

Supply one JSON object per line in increasing time order. Each object holds a `closed_at` UTC minute boundary in `YYYY-MM-DDTHH:MM:SSZ` format and a `bars` array. Group both assets for the same minute in one object. Each bar needs a root `symbol`, a dated `contract` such as `MNQZ25`, a `source`, numeric OHLC prices on the contract's tick grid, and traded `volume`. Use the values available at that minute. Start at the session open for a full-session VWAP. Archive the exact input and options to reproduce a run.

The engine uses the regular New York equity session for MNQ and the gold futures session for MGC. Supply the actual exchange calendar in the feed and set `session_end: true` on the final bar of an early close. A change of contract resets that symbol's VWAP. While holding a simulated position, the engine requires a contiguous series of traded bars for that contract through its exit. It reports a data error if prices needed to resolve a stop or target are missing. [CME Micro Gold specifications](https://www.cmegroup.com/markets/metals/precious/e-micro-gold.contractSpecs.html)

An optional `assessment` contains the model ID, UTC `available_at` and `valid_until`, a regime (trending, ranging, volatile), a bias (long, short, neutral), and a risk level (low, high). A missing, late, expired, or high-risk assessment suppresses new entries. A bias opposing the price signal also vetoes the entry. Existing paper positions still follow their exit rules.

## Paper trading and the AI filter

With an authorized source of futures bars, pipe the records into `./build/mnq-robot paper`. The existing USD dashboard feeds do not supply these contracts. If your source already includes timestamped model assessments, the simulator can consume them directly.

The optional Python adapter sends up to 20 recent completed bars per contract to DeepSeek. Set `AI_API_KEY` in the environment and select an enabled model. The command below reads incoming JSON lines on standard input. Use a fresh archive path for a new session. Each model response carries its actual availability time and becomes eligible for a subsequent bar. A model outage leaves the position exit rules active. [DeepSeek JSON response format](https://api-docs.deepseek.com/guides/json_mode/)

```sh
python3 -m backend.app.futures_regime --model "$DEEPSEEK_MODEL" |
  tee session-bars.jsonl |
  ./build/mnq-robot paper
```

After a restart, `./build/mnq-robot paper --resume session-bars.jsonl` rebuilds VWAP, risk counters, pending entries, positions and results from the archived enriched bars before reading additional minutes on stdin. Use the same cost and sizing options, then supply only later bars. A replay of the complete archive regenerates the event ledger. Alert IDs identify the decision minute, symbol and dated contract.

## Decision and fill rules

- An alert explains whether the close was above or below session volume-weighted average price (VWAP), calculated from each bar's typical price and volume. It includes the reference entry, stop, target, contract count, source and model assessment. The two instruments use their own tick values and stop distances.
- A simulated market entry uses the next consecutive bar's open with adverse slippage. The engine checks the stop distance, fees, remaining daily risk and margin again at that price. A skipped minute, contract roll or opening price outside the bracket expires the proposal.
- The portfolio holds one position at a time across both contracts. If both qualify at the same close, MGC has priority. The combined realized daily loss threshold is $150 and the entry limit is five trades per session. The common trading day begins at 18:00 New York time. An opening gap can produce a loss larger than the planned stop.
- Stops fill with adverse slippage, including through opening gaps. Targets fill at the limit price. When the open is inside the bracket and both exits trade in the same bar, the simulator chooses the stop. It closes positions at the end of the instrument's session. At end of input it reports any open exposure separately.
- The defaults are one contract maximum, $100,000 simulated starting equity, $1.25 commission per contract per side and one tick of adverse slippage. Use `--max-contracts`, `--equity`, `--risk-per-trade`, `--fee-per-side` and `--slippage-ticks` to model a specific account and fee schedule. The fill model assumes the stated quantity is executable and does not model order-book depth.

## Review a result or a trade idea

The final JSON report includes realized P&L after costs, commissions, winning and closed trade counts, maximum drawdown across closed trades, and the longest sequence of losing trades. The event ledger identifies the fills behind those numbers. Open positions show their latest mark and unrealized P&L before fees.

Each alert includes a draft for the existing authenticated `POST /api/v1/transaction-plans` review queue, with `human_approval` initially false. A researcher can review the dated contract, entry, size, stop, target and evidence before attesting to the plan. Submission records the plan for review. The research executable has no live order mode. [Transaction plan handler](../backend/app/api/v1/endpoints/transaction_plans.py)
