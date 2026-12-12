# Trade Project – Currency, Fees, and Cost Model Integration Plan

**Status:** Proposed integration plan  
**Date:** 12 December 2026  
**Canonical backlog specification:** [Issue #44](https://github.com/vitrixLab/trade/issues/44)  
**Sprint coordinator:** [Issue #2](https://github.com/vitrixLab/trade/issues/2)

## 1. Purpose and decision

Integrate workspace currency settings and fee/cost semantics into the existing Trade research, API/database, frontend, order-planning, portfolio, reporting, backtest and simulation work without creating competing specifications.

**DRY rule:** Issue #44 is the canonical product/finance specification. This document is the integration map only: it assigns dependencies, sequencing, ownership boundaries and acceptance evidence. Downstream issues, PRs, code comments and UI plans should link to #44 and this document rather than copy currency precision tables, fee formulas or FX rules.

Do not infer that #44 is implemented merely because it exists. Its design and acceptance criteria remain open until reviewed and implemented. No live broker execution, automatic charging, deployment or trading authorization is included.

## 2. Repository baseline and scope

The repository's 12 December sprint record identifies the following work:

| Resource | Existing scope | Integration relationship |
|---|---|---|
| [Issue #2](https://github.com/vitrixLab/trade/issues/2) | Four-week sprint and master coordination | Owns sequencing, checklist and status; link this plan and schedule the currency/cost integration gates. |
| [Issue #36](https://github.com/vitrixLab/trade/issues/36) / [PR #36](https://github.com/vitrixLab/trade/pull/36) | Full-order-notional cost correction for trend and mean reversion | Direct cost-engine consumer; reconcile existing fee components with #44. |
| [Issue #37](https://github.com/vitrixLab/trade/issues/37) / [PR #37](https://github.com/vitrixLab/trade/pull/37) | Experiment reproducibility manifest | Ensure experiment records can pin cost-model/settings version and currency/FX input provenance where used. |
| [Issue #38](https://github.com/vitrixLab/trade/issues/38) / [PR #38](https://github.com/vitrixLab/trade/pull/38) | Minimum-commission coverage, stacked on #36 | Preserve test-only scope; extend/align tests after #44 defines fee schedule semantics. |
| [Issue #39](https://github.com/vitrixLab/trade/issues/39) / [PR #39](https://github.com/vitrixLab/trade/pull/39) | Adversarial manifest validation, stacked on #37 | Validate model/version references and malformed currency/rate provenance when these become manifest fields; avoid embedding fee rules in the manifest schema. |
| [PR #40](https://github.com/vitrixLab/trade/pull/40) | Historical walk-forward input validation | Historical evaluation remains blocked until dataset admission and accepted cost assumptions; record the applicable cost-model version in experiment evidence. |
| [Issue #43](https://github.com/vitrixLab/trade/issues/43) | Replay/UI evidence handoff and performance qualification | Not a finance UI ticket. Do not overload it with workspace finance settings; reuse its evidence-linking conventions only where relevant. |
| [Issue #44](https://github.com/vitrixLab/trade/issues/44) | Workspace currency settings and fees/costing model | Canonical requirements, semantics and acceptance criteria. |

The current sprint record says #36–#39 are open, with #38 stacked on #36 and #39 stacked on #37. Preserve those branch dependencies. Passing tests on a recorded head do not resolve the remaining cost-model questions or authorize merge.

### Current unresolved cost semantics

The sprint/audit records explicitly leave these items open:

- **F3 — component rounding:** define component-level precision, rounding stage/mode and residual allocation so displayed components reconcile exactly to the booked total.
- **F4 — persisted cost-model versioning:** retain the exact model/settings version used for every estimate and experiment.
- **F6 — `total_rate` semantics:** define whether it is a derived aggregate, its included components and denominator, and whether it is display-only or an input to calculation.

Resolve these under #44's canonical contract. Do not independently patch conflicting definitions into #36, #38, backtests or UI code.

## 3. Canonical model boundaries (DRY)

Use a single authoritative contract/module and versioned settings record. The exact schema and ownership are to be designed in #44 and the architecture/API implementation task; this plan does not create a second schema.

The canonical contract must distinguish:

1. **Money:** amount + ISO 4217 currency code; never infer currency from a symbol or locale.
2. **Currency roles:** instrument/quote, transaction/trade, settlement, account/ledger base and user display currency. Define precedence and conversion boundaries.
3. **Rate:** numeric value + explicit unit (fraction, percent or basis points) + calculation basis/denominator + effective interval. A bare value such as `0.1` is invalid without unit and basis.
4. **Fee component:** stable name/type, amount or rate, basis, currency, provider/venue/jurisdiction scope, schedule version, effective dates, minimum/maximum and tier/per-unit rules where applicable.
5. **FX conversion:** source and target currencies, direction, rate, source/provider, timestamp/as-of time, spread/markup, fallback and original amount. Preserve original-currency money; never silently overwrite it.
6. **Calculation record:** input snapshot, settings/cost-model version, ordered components, rounding policy, estimated/actual status and reconciliation result.

### Fee types

Support percentage and basis-point rates where appropriate, but do not force all charges into a percentage model. The contract must represent percentage, fixed, per-unit/per-contract, tiered, minimum, maximum/capped and mixed schedules. Keep contractual fees/taxes separate from market assumptions such as spread, slippage and market impact.

### Arithmetic and rounding

Use decimal/fixed-point arithmetic or integer minor units with explicit scale; do not use binary floating-point for money. Currency minor-unit precision is not universally two decimals. Instrument/provider precision and settlement rules may impose additional constraints. Define when intermediate calculations retain precision and exactly where rounding occurs. Test that rounded components plus any documented residual allocation reconcile to the persisted total.

### Estimates and actuals

Keep pre-trade estimates distinct from actual broker/exchange-reported costs. Preserve component-level gross consideration, fee, tax, FX, spread/slippage assumptions, actual charges, variance and net P&L. An estimate is not a booked charge.

## 4. Integration map: backend, data, API and UI

The following are integration surfaces, not claims that corresponding features already exist or that new issue numbers have been created.

| Surface | Required integration | Source of truth / boundary |
|---|---|---|
| Workspace/account settings | Base/reporting currency, optional display currency, fee schedule selection, effective dates, permissions and audit history | Read/write the versioned #44 settings contract; no independent UI-owned defaults. |
| Database and migrations | Currency code on every monetary value; typed rate and fee components; FX provenance; model/settings version; safe legacy backfill | Canonical schema from #44; migration must quarantine ambiguous legacy currency rather than guess. |
| Backend cost service | One calculation pipeline for fee components, order side/lifecycle, floors/caps, partial fills, FX and rounding | Shared calculator and immutable inputs; consumers call it rather than reimplement formulas. |
| API/BFF | Typed money, rate, fee schedule, FX and calculation-version DTOs; validation and permission enforcement | Map the canonical contract; do not redefine domain semantics in endpoint-specific DTOs. |
| Order preview / trade plan | Show estimate by component, currency, rate unit and basis; disclose assumptions and model version | Same backend estimate used by the plan; label estimate vs actual. |
| Portfolio / positions / P&L | Preserve transaction and settlement currencies; report base-currency values with traceable conversion; reconcile gross, fees and net | Ledger/accounting model and recorded FX snapshots; no client-side authoritative conversion. |
| Backtest / walk-forward | Pin cost model, fee schedule, currency settings and FX data vintage to each run | Extend #37 manifest only with stable references/version IDs; do not duplicate full fee schedule. |
| Simulation / paper trading | Use same calculator and explicit simulated-vs-provider inputs; report assumptions and actual-like simulated fills distinctly | Reuse cost service; simulations cannot silently imply broker-reported actuals. |
| Reporting / exports | Include currency code, cost component, estimate/actual flag, model version and FX provenance | Common report DTO/serializer; avoid page-specific formatting/calculation. |
| Frontend formatting | Shared money/rate formatting based on canonical metadata and user preference | Formatting is presentation only; it must not change financial values. |

**UI provisions to plan:** workspace/account currency and fee settings; order preview/trade-plan cost breakdown; portfolio and position currency display; performance/reporting breakdown; backtest/simulation configuration and run provenance. These should be separate views or components over shared APIs and contracts—not separate implementations of fee logic.

If the repository has no existing workspace-finance UI issue, create one only after inspecting the UI backlog and architecture. Keep it a UI integration ticket that depends on #44 and the backend/API contract; do not duplicate #44's finance specification. This plan intentionally does not assign a speculative issue number.

## 5. Sprint sequencing and gates

Use Issue #2 as the only sprint status/checklist authority. Suggested order:

### Gate A — Specify and resolve semantics (first)

- Review and accept #44's currency roles, amount/rate types, fee schedule types, FX provenance, rounding, estimated-vs-actual lifecycle, permissions and migration policy.
- Resolve F3, F4 and F6 explicitly.
- Agree the canonical contract and versioning strategy before parallel UI/API implementations.
- Record decisions and examples in #44; this plan should link to the decisions, not repeat them.

**Exit evidence:** reviewed specification, versioned contract proposal, decision log for F3/F4/F6 and worked calculation examples.

### Gate B — Backend/domain and persistence

- Implement shared money/rate/fee/FX domain types and a single cost calculator.
- Add versioned settings/schedule persistence, audit metadata and safe migrations.
- Expose typed APIs with authorization and validation.
- Preserve original-currency amounts and calculation inputs.

**Exit evidence:** migrations/backfill report; schema/API contract tests; deterministic decimal and FX tests; permission/audit tests; reproducible estimate from a pinned settings version.

### Gate C — Reconcile existing cost work

- Review #36's full-order cost calculations against the canonical service.
- Keep #38 as the focused minimum-commission regression follow-up; add coverage for percentage/fixed/minimum/maximum/tier and BUY/SELL only as the canonical model requires.
- Extend #37/#39 manifest references to capture the selected model/settings version and data provenance without embedding the fee rules.
- Keep #40's historical input validation separate; historical walk-forward remains gated on admitted data and accepted costs.

**Exit evidence:** exact-head tests and CI; F3/F4/F6 resolved; no duplicate fee calculation paths; experiment manifests identify cost-model version; parent/stack relationships respected.

### Gate D — UI and reporting

- Workspace/account settings UI for base/display currency and permitted fee schedule selection.
- Order preview/trade plan with component-level estimates and clear assumptions.
- Portfolio/performance/reporting displays with explicit currency and estimate/actual distinctions.
- Backtest/simulation configuration and run evidence pinning.

**Exit evidence:** UI/API contract tests, permission tests, accessible validation/error states, multi-currency end-to-end fixtures, and reconciled totals across preview, plan, portfolio and export.

### Gate E — Reconciliation and research acceptance

- Compare estimates with controlled actual-like/provider-reported fixtures; do not label synthetic values as real broker charges.
- Test FX direction, stale/missing rate behavior, timestamp/source retention, fallback and spread/markup.
- Verify partial fills, cancellation, minimum/cap, tier boundary, BUY/SELL and rounding residuals.
- Re-run affected backtests with pinned cost-model and FX vintages; compare gross/net results and preserve reproducibility evidence.

**Exit evidence:** deterministic end-to-end reconciliation; independent review; accepted data/cost gates before historical strategy performance claims.

## 6. Test matrix

At minimum, cover:

- ISO currency code validation and currencies with differing minor-unit precision.
- Missing, ambiguous and unsupported currency; migration must fail safely.
- Decimal arithmetic and deterministic rounding at component and total levels.
- Fraction/percent/basis-point conversion and invalid/ambiguous rate inputs.
- Basis denominator correctness (e.g. notional vs quantity vs premium).
- Percentage, fixed, per-unit, tiered, minimum and maximum fee schedules.
- BUY/SELL, open/close, partial fills, cancellation and minimum-fee application.
- FX direction, timestamp, source, stale/missing rate, fallback and markup.
- Estimated vs actual charges, variance and gross-to-net reconciliation.
- Version changes: old estimates and experiments remain reproducible against their original version.
- Workspace isolation, permission checks, audit events and safe export.
- Consistency across order preview, trade plan, portfolio, reports, backtests and simulations.

Use synthetic fixtures for deterministic tests and label them as synthetic. Historical or broker-derived claims require separately sourced, entitled and reproducible evidence.

## 7. DRY implementation rules

1. **One canonical spec:** #44 owns finance semantics and acceptance criteria.
2. **One canonical contract:** shared domain/API schema owns field names, types, units and validation.
3. **One calculation engine:** one service calculates fees, FX and totals; all consumers call it.
4. **One formatting layer:** shared frontend formatters display values; they do not recalculate them.
5. **Version references, not copies:** plans, orders and experiment manifests store immutable model/settings version IDs and input snapshots/hashes as appropriate, not copied mutable fee schedules.
6. **Thin downstream tickets:** issues/PRs state their scope, dependency, tests and evidence, then link to #44 and this plan.
7. **No hidden defaults:** currency, fee basis, FX source, rounding or model version must never be guessed by a screen or endpoint.
8. **No premature abstractions:** only consolidate after the domain contract is agreed; avoid building a generic fee framework detached from actual instrument/provider requirements.

## 8. Governance and non-goals

- Human review remains the decision authority.
- Settings changes require appropriate workspace/account permissions and auditable actor/time/version metadata.
- No live order routing, broker execution, automatic fee charging, production rollout or trading authorization is included.
- Do not claim production readiness, historical strategy validity or actual broker fee accuracy from synthetic tests.
- Keep PR stacking intact: #38 follows #36; #39 follows #37. Recheck exact heads and CI before any acceptance or merge decision.

## 9. External standards and references

- [ISO 4217 currency codes (ISO)](https://www.iso.org/iso-4217-currency-codes.html) — currency identifiers and minor-unit relationships.
- [Understanding Brokerages: Types, Revenue, and How They Work (Investopedia)](https://www.investopedia.com/terms/b/brokerage-company.asp) — brokerage fee/revenue models, including asset-based fee structures.
- [Basis point definition](https://en.wikipedia.org/wiki/Basis_point) — 1 basis point is 0.01%; use explicit units in the domain model.

These references inform conventions; the product's actual provider, venue, instrument and jurisdiction schedules must be sourced and versioned independently.

## 10. Change log

- 2026-12-12: Initial integration plan derived from the deep-research report and the current repository sprint/cost-model records. Canonical finance requirements remain in Issue #44.
