# Directive 002 · Gold (XAU/USD) trading module

## Executive summary

The first milestone is a paper-trading system for long entries in Interactive Brokers (IBKR) US Spot Gold. The AI Analyst can propose a pending entry, stop loss and take profit, or abstain. A deterministic Python engine checks the proposal against the broker quote, account limits and existing exposure. Evaluate the strategy on after-cost profit factor, reward/risk and drawdown. An 80/100 model score is a selection threshold. Its relationship to outcomes must be measured out of sample.

The existing FastAPI service queues plans for human review. The C++ gateway simulates bracket acceptance, and the replay engine models futures contracts. A paper adapter for spot gold is a new component. Any broker-write integration requires a separately reviewed authorization design. [Operating protocol](OPERATING_PROTOCOL.md#data-and-security-controls) · [Transaction plan endpoint](../backend/app/api/v1/endpoints/transaction_plans.py) · [C++ gateway](../src/trading/execution/IBKR.cpp) · [Futures simulation](futures-simulation.md)

## Scope and instrument

- **Contract.** The research signal names XAU/USD. The paper adapter may route it only to the qualified IBKR USGOLD contract, denominated in USD per troy ounce. IBKR lists a one-ounce minimum and a USD 0.001 minimum price increment. Record the broker contract ID, quantity increment, tick, supported order types and trading hours before enabling the adapter. [IBKR contract specifications](https://www.interactivebrokers.com/support/faq/content/physical-delivery-us-spot-gold-1169365214)
- **Eligibility and direction.** USGOLD is restricted to eligible US residents and prohibits short positions. Verify the actual account's eligibility, metals permissions, paper account ID and data subscription. A signal can open a long. A sell can reduce only the strategy's confirmed holding. A bearish assessment while flat produces no entry. If USGOLD is unavailable or the paper venue cannot support the required protective orders, continue in offline simulation. A different product needs its own contract, permissions, cost model and tests. [IBKR eligibility](https://www.interactivebrokers.com/support/faq/content/eligibility-requirements-obtaining-us-spot-154832301) · [IBKR short-position restrictions](https://www.interactivebrokers.com/support/faq/content/commissions-charge-trade-spot-metals-61922755)
- **Account.** The initial sizing rules cover USD accounts. Reject other base currencies until timestamped FX conversion and its costs have been specified and tested.
- **Authorization.** The account owner and a designated risk reviewer must approve the paper account, limits and broker-write design before connecting the paper adapter. Bind it to that account and paper credentials. Any future live proposal requires a separate review, named approvers, an explicit account and limits, and recorded human authorization. Completing the paper trial conveys no live authority.

## System architecture

1. **Data ingestion** records the source, contract, executable bid and ask, source time and receipt time in UTC. Build indicators such as RSI and moving averages using only observations available at decision time. Configure the maximum permitted quote age for the selected feed before starting a run. A missing threshold, stale or crossed quote, clock anomaly or unavailable feed suspends new entries. A fallback must have verified entitlements, freshness and contract mapping.
2. **AI Analyst** emits the signal below only for a qualifying setup. Archive the model and strategy versions, input snapshot, score and short rationale. The Analyst has no broker credentials.
3. **Gatekeeper** authenticates the sender, validates the schema and enforces the time, quote, direction, confidence and reward/risk rules below. It persists the acceptance or rejection with the signal ID and reason.
4. **Paper execution engine** reads broker equity, buying power, positions and working orders. It independently verifies eligibility, recalculates size and reserves risk before submitting a bracket. Reconciliation and emergency controls remain available independently of the Analyst.

## Run the offline paper example

From the repository root, install the research tool dependencies in a Python 3.11+ virtual environment and run the fixture.

```sh
python -m pip install -r backend/requirements-gold.txt
python -m backend.app.gold_paper examples/usgold-entry.sample.json examples/usgold-paper.sample.json
```

The command validates the signal, applies the recorded decision time and checks the executable ask. It sizes one bracket using whole ounces, the remaining account risk, round-trip costs, buying power and the order-size limit. In the fixture, buying power caps the entry at 28 oz. Only 10 oz fill. A halt cancels the 18 oz remainder, and the target sells the held 10 oz. The simulated net result is USD 191.00 after USD 5.00 in costs.

Each run starts flat and evaluates one signal against one account snapshot. Supply the remaining aggregate risk after existing reservations. Omitting the scenario's `events` array produces a pre-trade evaluation with zero fills. Quote events carry source and receipt times and available bid/ask sizes. Buy stops use the ask trigger and protective stops use the bid trigger. A triggered stop can fill across multiple quotes. The `halt` and `flatten` events cancel working entry quantities. Flattening also sells the simulated holding as subsequent bids become available. Open quantities at the end of input remain open. The output reports net P&L only after a filled bracket closes.

Offline replay uses supplied quotes and simulated protection. The institutional data feed, account-wide durable reservations, authenticated operator commands, broker acknowledgments, and restart reconciliation remain requirements for a connected paper adapter. [Offline implementation](../backend/app/gold_paper.py)

## Data contract

Validate incoming entry signals against JSON Schema Draft 7 with UUID and date-time format checking enabled. Prices are USD per troy ounce. Cross-field, market-state and account checks run after schema validation and again immediately before submission.

[USGOLD entry schema](../schemas/usgold-entry.schema.json)

A synthetic example for replay uses a decision time of 01:02 UTC on 4 December 2026 and a fresh broker bid/ask of 3500.990/3501.010. The buy limit rests below the ask. The proposed reward of 19.60 USD/oz divided by 4.90 USD/oz at risk gives 4.00 before costs.

[Synthetic entry signal](../examples/usgold-entry.sample.json) · [Paper account, quotes and events](../examples/usgold-paper.sample.json)

**Gatekeeper rules**

- Require `timestamp <= now < expires_at`. The initial paper policy limits validity to four hours from generation. Expiry cancels only the unfilled entry remainder. Protection continues for every filled ounce.
- Require `stop_loss < entry_price < take_profit` and check all prices against the qualified contract's tick using decimal arithmetic. Recompute `(take_profit - entry_price) / (entry_price - stop_loss)`. Require at least 3.0 before rounding and require the submitted ratio to match the computed ratio rounded to two decimals (half up).
- For a pending `BUY_LIMIT`, require the limit to be strictly below the executable ask. For a `BUY_STOP`, require the trigger to be strictly above the ask and still untriggered under the broker's configured trigger method. Reject a signal that has already crossed its entry condition. A protective sell stop belongs below the entry and a target sell limit above it. Confirm that the chosen contract supports the bracket and its trigger semantics in the paper account. [IBKR stop and stop-limit orders](https://www.interactivebrokers.com/support/faq/content/difference-between-stop-order-stop-37137174)

## Position sizing and risk

The 2% maximum applies to **estimated pre-trade loss**. A gap or adverse fill can produce a larger realized loss. Record realized P&L, execution costs and excess loss separately. [IBKR stop execution risks](https://www.interactivebrokers.com/support/faq/content/information-regarding-use-stop-orders-1000188511)

1. Set the USD budget to current equity multiplied by the smallest of 2%, the configured account limit and the signal's requested percentage. The model can tighten the limit. Reserve budget across working entries and open positions under an account-wide exposure ceiling.
2. Use whole troy ounces throughout. For quantity `q`, estimate loss as `q × (entry_price − stop_loss) + estimated_costs_usd(q)`. Model adverse entry and exit fills, spread and round-trip broker fees including applicable minimums. Count each component once. Use a conservative fill estimate for stop entries.
3. Select the largest whole-ounce quantity that fits the loss budget, remaining aggregate risk, available buying power and broker limits. Recheck against current account and quote data before sending. Reject if even one ounce breaches a limit.
4. **Sizing fixture.** With USD 100,000 equity, a 2% limit and USD 4.90/oz stop distance, the budget is USD 2,000. Before costs and buying power, 408 oz risks USD 1,999.20 and 409 oz risks USD 2,004.10. With illustrative costs of USD 2 per round trip plus USD 0.30/oz, the risk-only ceiling falls to 384 oz (USD 1,998.80). Buying power may reduce the quantity further.

## Execution lifecycle and emergency controls

1. **Persist before sending.** In a single durable transaction, reserve the signal ID for the account and strategy, store its payload hash, reserve the risk budget, and record intended parent and child references. Concurrent deliveries of the same signal return its recorded state. A reused ID with different content is rejected and audited.
2. **Submit and confirm protection.** Submit the entry with linked, broker-hosted stop and target orders that cancel or reduce one another as fills occur. Persist broker identifiers, timestamps and acknowledgments for each leg. A local submission acknowledgment alone is insufficient evidence of protection.
3. **Handle partial fills.** Track cumulative fills, remaining entry quantity and strategy-owned open ounces. Confirm that protective orders cover exactly the remaining holding after every fill, partial exit, cancellation or rejection. On missing protection, halt new entries, cancel the unfilled entry remainder, alert the operator and reconcile. Paper acceptance requires demonstrating the broker's child-order behavior on a partial parent fill.
4. **Resolve uncertain submits.** A timeout after transmission leaves the submission unresolved. On timeout or restart, pause new submissions for the affected account and match durable references against broker open and completed orders, executions and positions. An empty open-order list alone cannot establish rejection. Retry only after establishing that the previous submission was never accepted. Escalate ambiguous cases to the operator. Deduplicate execution events by broker execution ID.
5. **Halt entries.** An authenticated operator can persist a halt, stop new signals and cancel only outstanding strategy entry remainders. Keep broker-side exits active for filled ounces and confirm the resulting state after reconnect.
6. **Flatten strategy holdings.** A separate authenticated command halts entries, reconciles fills and reduces only the strategy-owned position. Coordinate exits with the broker so protective coverage is retained during flattening and competing sells cannot create a short. Confirm the position is flat before clearing residual protective orders. Ambiguous ownership or order state requires operator reconciliation. Record the actor, reason and broker result for both controls.

## Testing and acceptance

| Stage | Evidence required |
| --- | --- |
| Contract and data qualification | Record account permissions, qualified contract, supported order and trigger types, linked exits, minimum quantity and tick. Identify the licensed real-time feed. For five or more years of spot history, evaluate **Dukascopy Historical Price Data, XAUUSD bid/ask ticks**. Record license and permitted uses, exact UTC coverage, gaps, and price/spread differences against IBKR USGOLD before using it as a research proxy. The existing collector saves spot observations. Its historical bar importer covers BTC and ETH. [Dukascopy data format](https://wiki.dukascopy.com/en/development/data-export) · [Current collector](../backend/app/market_data.py) |
| Schema and policy | Accept the example at its fixture time and quote. Reject unknown fields, missing fields, malformed UUIDs or times, zero prices, a 100% risk request, a short entry, confidence below 80, expired or future signals, inverted stops, fabricated reward/risk and already-marketable entries. Verify the sizing boundaries above and rejection when buying power or a concurrent risk reservation consumes the budget. |
| Historical replay | Use only quotes, indicators and model outputs available at the decision time. Archive input version and configuration. Model bid/ask fills, fees, slippage and gaps. Run walk-forward trials (for example, two years for tuning and six months for held-out evaluation). Report after-cost P&L, profit factor, win rate, maximum drawdown, Sharpe ratio, and sensitivity to fill assumptions. |
| Failure recovery | Inject duplicate deliveries, a crash after broker acceptance and before local acknowledgment, partial fills followed by disconnect, rejection of a child, stale data, clock changes, and halt/flatten races. Require one entry per accepted intent, reconciled fills and protective coverage for the open quantity. Verify other strategies' positions and exits are preserved. |
| Broker paper trial | After paper authorization, run the same decision logic for 30–60 days and retain signals, fills, costs and incident records. Require passing unit and integration tests, documented restarts, and resolution of unexplained positions, duplicate submissions and protection gaps. Evaluate score calibration on held-out signals. Report gap losses separately from violations of the pre-trade sizing rule. Simulated fills and complex orders can differ from live behavior. [IBKR paper account limitations](https://www.interactivebrokers.com/en/software/paperTrader2.php) |

## Open decisions and engineering backlog

1. Identify the account owner and risk reviewer. Record product eligibility, paper access, data rights, maximum quote age, aggregate exposure limit, and cost assumptions. Keep broker integration blocked until its prerequisites are recorded.
2. Extend the in-repository offline module with the qualified data adapter and Analyst prompt. Version the schema, gatekeeper rules and replay fixtures together. Run the rejection and sizing boundary tests before connecting a broker.
3. Implement the durable order ledger, broker reconciliation and separate halt/flatten controls. Exercise them against a simulated broker, then against the authorized paper account.
4. Publish the backtest and paper trial results with the exact revisions, datasets, broker capabilities and incidents. A live-account review is a separate decision under the operating protocol.
