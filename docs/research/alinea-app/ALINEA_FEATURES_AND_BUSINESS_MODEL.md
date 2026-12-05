# Alinea Invest: Features, Business Model, and Implications for `trade`

**Research date:** 6 December 2026  
**Subject:** Alinea Invest (Alinea Invest, Inc.) and its mobile investing platform  
**Purpose:** Synthesize Alinea's public product and regulatory disclosures with the existing `vitrixLab/trade` research and architecture review.

> **Executive assessment:** Alinea is best understood as a mobile-first, subscription-based investing and portfolio-management platform with AI-assisted research and several automated portfolio programs. It is not simply a chatbot or a fully autonomous day-trading bot. Its strongest product pattern is the combination of a consumer-friendly interface, managed investment workflows, scheduled portfolio maintenance, account connectivity, and an AI explainer. For `trade`, the most transferable lessons are product packaging, user-facing explanations, auditable strategy changes, and a clear separation between conversational AI, portfolio logic, risk controls, and transaction authorization.

## 1. Company and product identity

- **Product:** Alinea: Automated Investing
- **Company:** Alinea Invest, Inc.
- **Adviser:** Alinea Advisory Services LLC, a wholly owned subsidiary registered with the US Securities and Exchange Commission as an investment adviser.
- **Distribution:** Mobile app; the firm's regulatory brochure says account access, portfolios, Allie, and advisory services are delivered through the app.
- **Brokerage/custody:** Securities accounts are held through DriveWealth, LLC. Crypto infrastructure is provided through ZeroHash. These third parties are distinct from Alinea.
- **Positioning:** Make investing easier for individuals through curated or managed portfolios, automation, and plain-language AI support.

Official sources:
- https://www.alinea-invest.com/
- https://apps.apple.com/us/app/alinea-automated-investing/id1554623825
- https://www.alinea-invest.com/legal/form-adv-2

## 2. Feature map

### 2.1 Allie: conversational AI assistant

Allie is the in-app conversational interface. Alinea's Form ADV describes it as able to retrieve information about a client's holdings, balances, performance, general market data, and investing education. Its responses use data retrieved from Alinea systems and third-party market-data sources rather than relying only on the base model's general knowledge.

Allie can help a client begin a transaction, but the client must review and confirm it in the app. Alinea distinguishes Allie from the AI processes that set portfolio weights: Allie does not make those portfolio-allocation decisions and does not exercise investment discretion.

**Product lesson:** use AI as an explanation and workflow layer, not as the sole source of truth or an implicit trade-authorization mechanism.

### 2.2 Automated Investing

Alinea assigns a client to one of four risk tiers (low, moderate, high, or hyper) using onboarding information. Each tier maps to a model portfolio made from funds/ETFs at target weights.

- Model composition is reviewed quarterly.
- Client accounts are rebalanced monthly to their tier's target allocation.
- The portfolio is not individually tailored beyond the assigned risk tier.

This is a comparatively rules-based managed-portfolio product, not an AI stock-picking system.

### 2.3 Playlists Pro

Alinea-created portfolios are grouped into several types:

- **AI Playlists:** AI research determines initial target weights and subsequent changes using news, historical market data, and other sources. Changes are scheduled monthly and applied automatically under the client's advisory authorization. The filing says no employee reviews or approves each individual weight change before it takes effect.
- **Thematic Playlists:** portfolios built around a theme or scenario, with AI used to select securities, set initial weights, and potentially update them monthly.
- **Copy-Traded Playlists:** seek to track estimated holdings of a named company or person using third-party analysis of public regulatory filings. The weights are updated monthly from the latest available filing.

Clients cannot directly change the target weights of Alinea-created Playlist Pro portfolios. Alinea says it provides reports describing weight changes, rationale, sources, and a qualitative assessment.

### 2.4 Vibe Investing

Vibe Investing lets a client describe a theme, specify securities to include or exclude, and select a risk preference. An AI model selects approximately 8–15 securities and assigns initial weights with stated rationales.

- The selected securities are checked against Alinea's supported-instrument list.
- An AI research process may update weights monthly using financial data, news, and analyst commentary from defined sources.
- The client can edit the portfolio's securities, weights, name, description, and icon.
- Scheduled AI updates may overwrite client edits.
- Allie can start the creation flow, but does not itself choose the securities.

This is a particularly relevant pattern for `trade`: convert natural-language intent into a constrained, inspectable strategy proposal, validate instruments, and show the user what will change before capital is committed.

### 2.5 Crypto

Alinea supports individual crypto purchases and a diversified Crypto Automated basket. Crypto is operationally separate from the securities wrap program, uses ZeroHash infrastructure, and has transaction-based fees/spreads. Availability and settlement depend on provider and jurisdiction constraints.

### 2.6 IRAs and venture-capital access

The product range also includes individual retirement accounts and access to a venture-capital fund (USVC) through DriveWealth for eligible US clients. These offerings introduce different eligibility, liquidity, fee, custody, and risk characteristics. They should not be treated as interchangeable with ordinary ETF or stock portfolios.

### 2.7 Funding, recurring investing, education, and reporting

Alinea's public product materials describe recurring contributions, one-time deposits, portfolio tracking, daily personalized market/news briefings, learning content, and projections/tools that help users understand long-term investing. The app-store listing positions the product for users who want professionally managed portfolios and educational AI insights.

## 3. Business model

### 3.1 Core monetization: subscription / wrap fee

The November 2026 Form ADV states that the core program is offered for a single subscription fee, with advisory, trade execution, clearing, settlement, custody, and reporting for securities held through DriveWealth included in the wrap.

The disclosed payment choices are:
- **$120 per year** recurring subscription;
- in some cases, **$5–$12 per month**;
- **$300 one-time lifetime subscription** in lieu of recurring payments.

The applicable price is disclosed to each client before account activation. The fee is payable whether the client's investments gain or lose value. The filing also states that the subscription fee does not cover crypto transactions or USVC fund expenses.

### 3.2 Additional revenue and third-party economics

- **Crypto:** transaction-based fees embedded as a spread in the quoted price, disclosed before confirmation.
- **USVC fund:** the filing describes a revenue share paid to Alinea by AngelList equal to 0.40% of USVC fund assets annually. This creates a disclosed potential conflict of interest.
- **Cash sweep:** the filing says DriveWealth and its program administrator may earn fees on swept client cash; Alinea says it does not receive compensation from that program.
- **Other costs:** third-party transfer, regulatory, fund, and product-specific fees may apply depending on the service.

### 3.3 Business model summary

| Dimension | Alinea approach |
|---|---|
| Customer | Individual retail investors; beginner-friendly positioning |
| Primary value | Simplify investing and portfolio maintenance |
| Main revenue | Fixed recurring or one-time subscription |
| Additional revenue | Crypto transaction spread; disclosed USVC asset-based revenue share |
| Distribution | Mobile application |
| Asset custody / brokerage | Third-party broker/custodian (DriveWealth) |
| Crypto infrastructure | Third-party provider (ZeroHash) |
| Core retention loop | Recurring funding + managed portfolios + periodic rebalancing + ongoing app/AI engagement |
| Trust mechanism | Registered advisory entity, disclosures, portfolio-change reporting, client confirmation for Allie-initiated transactions |

## 4. What Alinea is — and is not

Alinea combines several product types that should be kept conceptually distinct:

1. **AI assistant:** explains account and market information and helps navigate workflows.
2. **Portfolio-construction process:** builds or updates allocations for selected products.
3. **Portfolio operations:** rebalances actual holdings toward target weights.
4. **Brokerage and custody:** handled by external regulated providers.
5. **User authorization:** differs by product; some portfolio changes occur under discretionary authority, while Allie-started transactions require client confirmation.

It is therefore misleading to describe the entire app as “an AI trading bot.” The AI assistant is not the same system as the AI portfolio-weighting process, and neither should be confused with the broker/custodian that holds assets and routes transactions.

## 5. Strategic comparison with the `trade` project

The earlier `trade` documentation review found a research-first trading workspace with market-data provenance, event and research ledgers, portfolio snapshots, futures simulation, USGOLD paper trading, and a proposed separation between AI analyst, gatekeeper, risk engine, execution simulator, and human approval.

| Capability | Alinea pattern | `trade` opportunity |
|---|---|---|
| Conversational AI | Allie explains holdings, performance, and market context | Add a grounded analyst copilot over repository data, market observations, event ledger, research findings, and portfolio state |
| Natural-language strategy setup | Vibe Investing converts a theme and constraints into a portfolio | Convert user intent into a versioned strategy proposal with explicit instruments, timeframe, rationale, and constraints |
| Portfolio templates | Risk-tier model portfolios and curated Playlists | Offer strategy templates for futures/gold/swing workflows, but keep instrument and jurisdiction eligibility explicit |
| Scheduled updates | Monthly portfolio/weight review and rebalancing | Add scheduled research refreshes and controlled strategy reviews; never silently change live risk or execution parameters |
| Change transparency | Portfolio update reports with rationale and sources | Produce immutable decision memos: input snapshot, source timestamps, model/version, proposed change, risk checks, reviewer, and outcome |
| Risk profiling | Onboarding questionnaire maps users to risk tiers | Build an explicit risk profile and account mandate before any sizing or execution workflow |
| Funding / account rails | Integrated funding and external brokerage/custody | Keep brokerage integrations modular; validate account permissions, jurisdiction, contract eligibility, and data entitlements |
| Monetization | Subscription-led consumer product | Consider subscription tiers for research/workspace functionality; avoid promising returns or charging on unvalidated strategy performance |
| User trust | Disclosures, reporting, confirmation gates | Make paper/live state unmistakable; show data freshness, confidence, risk vetoes, and exact execution authority |

### 5.1 Strong ideas to borrow

1. **One clear consumer promise.** Alinea packages complex investment machinery behind a simple promise. `trade` should explain its value in terms of a repeatable research-to-decision workflow, not a long list of indicators and models.
2. **A conversational interface grounded in live application data.** The assistant should cite the exact portfolio snapshot, market observation, event, or research record it used.
3. **Natural-language intent to structured proposal.** Translate a theme or trading idea into a schema-validated proposal, then show assumptions and exclusions.
4. **Portfolio and strategy update reports.** Every change should be explainable and reproducible.
5. **Recurring engagement.** Scheduled briefs, research refreshes, portfolio reviews, and user education create value even when no trade is warranted.
6. **Clear separation of systems.** Keep AI explanation, strategy generation, risk checks, portfolio operations, and broker execution as separate services and permissions.

### 5.2 What not to copy uncritically

- **Unreviewed AI weight changes:** Alinea discloses that some AI portfolio updates can take effect without employee review. For `trade`, this should not be copied into live leveraged or futures execution. Require hard risk vetoes, versioned approval, and explicit authorization.
- **Thematic concentration:** themed portfolios can be less diversified and more volatile. `trade` should quantify concentration, correlation, gap risk, and exposure overlap.
- **Confusing assistant with adviser:** the product should state what the assistant can and cannot do. Do not let a chat response imply a guaranteed edge or individualized regulated advice.
- **Opaque or stale data:** all market and account information should show provenance, timestamp, timezone, latency, and quality status.
- **Broker coupling:** keep provider-specific order rules, eligibility, custody, and settlement separate from the strategy engine.

## 6. Recommended product architecture for `trade`

The following is a synthesis of the existing `trade` documentation principles and the Alinea product patterns.

### Layer A — User mandate and workspace
- User goals, time horizon, experience, risk tolerance, account type, base currency, jurisdiction, and allowed instruments.
- Explicit separation of research-only, simulation, paper, and live modes.
- User-defined permissions and approval policy.

### Layer B — Data and portfolio context
- Canonical instrument identity and contract metadata.
- Market observations with source, timestamp, timezone, freshness, and confidence.
- Account, cash, positions, open orders, fees, and transaction reconciliation.
- Event ledger and macro context.

### Layer C — AI copilot
- Natural-language Q&A grounded in retrieved records.
- Daily/weekly briefings and event explanations.
- Strategy-idea intake and structured proposal generation.
- Citations to source records; uncertainty and missing-data disclosure.

### Layer D — Strategy research and portfolio construction
- Versioned strategies and templates.
- Backtesting, walk-forward evaluation, out-of-sample tests, transaction-cost and slippage models.
- Parameter stability, regime robustness, concentration, correlation, drawdown, and tail-risk analysis.
- Promotion criteria before a strategy can move from research to simulation, paper, or live.

### Layer E — Risk and authorization
- Independent hard risk vetoes.
- Position sizing and portfolio-level exposure limits.
- Account and jurisdiction eligibility checks.
- Human approval and explicit transaction confirmation where required.
- No AI-generated instruction can bypass risk controls.

### Layer F — Execution and operations
- Broker adapters and contract-specific order validation.
- Idempotency, partial-fill handling, uncertain acknowledgement recovery, and reconciliation.
- Protective-order verification and kill switch.
- Immutable audit trail and incident runbooks.

## 7. Business model options for `trade`

Alinea demonstrates a subscription-led approach rather than relying solely on transaction commissions. For `trade`, plausible models to test are:

### Option 1 — Research workspace subscription
Charge for data organization, AI-assisted research, event intelligence, strategy notebooks, portfolio analytics, and scheduled reports. Separate third-party data costs and premium data entitlements transparently.

### Option 2 — Tiered workflow subscription
- **Free / Starter:** manual journal, limited watchlists, basic observations, and educational tools.
- **Research:** AI copilot, event ledger, strategy research, backtest reports, and saved workflows.
- **Pro / Desk:** multi-account portfolio analytics, advanced risk, replay, alerts, and collaboration.
- **Institutional / API:** controlled integrations, audit exports, service-level commitments, and role-based permissions.

### Option 3 — Simulation and strategy evaluation
Offer paid replay, backtesting, paper-trading, and reporting infrastructure. Monetize workflow quality and reproducibility rather than selling signals as guaranteed profitable.

### Commercial guardrails
- Do not imply that subscriptions buy profitable signals or guaranteed returns.
- Clearly distinguish software fees from brokerage, exchange, market-data, custody, and regulatory charges.
- Avoid transaction-volume incentives that conflict with disciplined risk management.
- If the product ever provides regulated advice, discretionary management, or routes customer orders, obtain jurisdiction-specific legal and compliance review before launch.
- Publish a plain-language explanation of what AI does, what it cannot do, what data it uses, and which actions require human approval.

## 8. Risks and due-diligence questions

1. **AI model governance:** What models and data sources are used for portfolio construction? How are model changes tested, versioned, monitored, and rolled back?
2. **No-human-review processes:** What controls detect erroneous or extreme allocations before they are applied to client accounts?
3. **Performance evidence:** Are results live, hypothetical, backtested, or modelled? What fees, slippage, taxes, and survivorship effects are included?
4. **Conflicts:** How are referral payments, fund revenue shares, cash programs, and third-party compensation disclosed and managed?
5. **Custody and execution:** Which entity holds assets, executes orders, handles complaints, and bears responsibility for outages?
6. **Data privacy:** How are chat histories, holdings, bank-link data, and financial information stored, shared, retained, and deleted?
7. **Eligibility:** Which products are available by state/country, account type, and customer status?
8. **Operational resilience:** What happens when market data, AI providers, broker APIs, bank linking, or custody services are unavailable?
9. **Client control:** Can users pause automation, opt out of rebalancing, inspect pending changes, and understand the consequences?
10. **Fee economics:** How do subscription fees compare with account size, and how do fixed fees affect small accounts?

## 9. Conclusions

Alinea's competitive proposition is not “AI predicts the market.” It is the productization of investing: curated and managed portfolios, recurring contributions, periodic rebalancing, simple explanations, and a mobile-first customer journey.

For `trade`, the best adaptation is to build an **AI-assisted trading research and portfolio operations workspace** with Alinea-like usability but stricter controls suited to futures, gold, and active trading:

- Ground every AI answer in timestamped data and auditable records.
- Turn natural-language ideas into structured, versioned proposals.
- Separate portfolio/strategy updates from order execution.
- Make risk checks deterministic and independent of the language model.
- Keep live execution behind explicit authorization, eligibility checks, and reconciliation.
- Monetize reliable research and workflow value, not promises of trading profits.

**Bottom line:** borrow Alinea's onboarding, product packaging, conversational UX, recurring engagement, and transparent change reports. Do not copy discretionary AI portfolio changes without equivalent governance, nor mistake a retail investing app's model-portfolio workflow for a validated short-term trading edge.

## 10. Source notes

Primary sources reviewed:

1. Alinea Form ADV Part 2A, current page: https://www.alinea-invest.com/legal/form-adv-2  
   Used for product scope, entity structure, advisory model, product types, AI portfolio processes, rebalancing, custody/provider roles, and fee disclosures. The page currently displays a brochure effective 11 November 2026.
2. Alinea “What is Alinea Invest?”: https://www.alinea-invest.com/press/what-is-alinea-invest  
   Used for company positioning, expert portfolios, Playlists, Allie, automation, briefings, and customer-facing product explanation.
3. Alinea “A Beginner’s Guide to Alinea Investing Playlists”: https://www.alinea-invest.com/press/beginners-guide-to-alinea-investment-playlists  
   Used for Playlist Pro, copy-traded playlists, researcher playlists, and Vibe Investing overview.
4. Alinea AI Allie disclosures: https://www.alinea-invest.com/legal/ai-allie-disclosures-terms-of-use  
   Used for the stated limits on Allie's role and authority.
5. Apple App Store listing: https://apps.apple.com/us/app/alinea-automated-investing/id1554623825  
   Used for public product description and platform details.

### Research limitations

- This is a desk-research synthesis of public materials, not an audit of Alinea's source code, controls, actual customer experience, or investment performance.
- Product terms, availability, pricing, providers, and regulatory disclosures can change. Re-check the current app and legal disclosures before making commercial or implementation decisions.
- Alinea is a US-oriented product. Its eligibility, brokerage, custody, and regulatory arrangements should not be assumed to apply in the Philippines or other jurisdictions.
- This document does not constitute investment, legal, tax, or compliance advice.
