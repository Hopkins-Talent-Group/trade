# C++ futures engine readiness · December 3, 2026

Keep the Micro Gold and Micro Nasdaq-100 simulator in development. Three defects affect whether the engine opens a position, closes it at the intended price, or applies the operator’s risk limits. The C++ build succeeded and all 55 CTest checks passed at the reviewed revision. Targeted checks with synthetic inputs reproduced the findings below. [Reviewed commit](https://github.com/vitrixLab/trade/commit/d298a17c4b6365c33feec4bb49651e7b3efdef30)

## Replay and paper trading blockers

1. **P1 — Gold price comparisons can miss an exact stop or target.** A long position stayed open when the bar low touched 1950.20 because the engine stored the stop as 1950.1999999999998. An exact target touch at 2020.60 also failed to close a position. A flat bar at 1950.10 generated a buy alert because the calculated VWAP was 1950.0999999999997. Use integer ticks for executable prices and define the precision for VWAP comparisons. Regression tests should cover exact touches on both sides and a flat bar. [Fill logic](../../src/ResearchRun.cpp#L220) · [Signal comparison](../../src/trading/strategy/Engine.cpp#L64)

2. **P1 — An invalid model assessment can interrupt an open position’s exit.** Changing only the final fixture bar’s assessment bias to `unknown` made paper mode exit with status 2 at `map::at`. The same price bar normally closes the Nasdaq position at its target. Treat an invalid assessment as unavailable for new entries and continue evaluating exits against valid OHLC data. Test that both versions of the bar produce the same exit. [Assessment parser](../../src/ResearchRun.cpp#L74) · [Synthetic fixture](../../examples/futures-research.sample.jsonl)

3. **P1 — Configured portfolio limits do not reach the simulator.** With a $1 daily loss limit and a one-trade session limit in `config/config.yaml`, replay still reported $150 and five trades and closed two fixture trades. Load and validate the configured limits at startup. A regression test should verify both the reported limits and the resulting entry decisions. [Risk configuration](../../config/config.yaml) · [Simulator defaults](../../src/ResearchRun.cpp#L42) · [Configuration loader](../../src/trading/config/Config.cpp#L8)

## Other findings

4. **P2 — Paper-session recovery can change previously recorded trades.** The first four fixture bars produced zero trades with `--risk-per-trade 25`. Resuming those same bars with default options reconstructed one closed trade and an open position. Record the original settings and strategy version with the session and verify them before resuming. [Resume path](../../src/ResearchRun.cpp#L442)

5. **P2 — The shared reward-to-risk helper overstates returns on shorts.** With entry 100, stop 110, target 80, and cost 1, the helper returned a net ratio of 2.33. The correct ratio is 19/11, approximately 1.73. Use positive reward and risk distances for each direction before applying costs, and test mirrored long and short cases. This defect affects callers of the helper. The replay engine calculates trade P&L separately. [Reward-to-risk calculation](../../src/trading/Math.cpp#L19) · [Replay accounting](../../src/ResearchRun.cpp#L243)

Resolve the three P1 findings before using replay results to evaluate a strategy. Verify consistent recovery before running unattended paper sessions. The Interactive Brokers gateway currently simulates order submission and stop attachment. [Gateway implementation](../../src/trading/execution/IBKR.cpp#L25)
