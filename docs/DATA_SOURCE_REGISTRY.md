# Global and Regional Data Source Registry

**Purpose:** Maintain a source-of-truth directory for macroeconomic, market, issuer and event evidence.  
**Rule:** A URL in this registry is a discovery starting point, not proof that a particular dataset was retrieved or validated.

## Source record requirements

For each retrieval record: source name, exact URL/API endpoint, publisher, dataset/series identifier, publication timestamp, observation period, retrieval timestamp (UTC and local), units, currency, frequency, revision/vintage, license/terms, transformation, and local artifact or immutable reference.

## Regional — primary sources (Philippines; adapt to your market)

| Domain | Source | Starting URL | Use |
|---|---|---|---|
| Monetary policy / rates / FX | Bangko Sentral ng Pilipinas (BSP) | https://www.bsp.gov.ph/ | Policy rate, monetary statistics, FX, banking and financial stability |
| Statistics | Philippine Statistics Authority (PSA) | https://psa.gov.ph/ | CPI, GDP, labor, trade and national accounts |
| Public debt / yields | Bureau of the Treasury (BTr) | https://www.treasury.gov.ph/ | Government securities, auction results, debt and fiscal data |
| Listed market / disclosures | Philippine Stock Exchange (PSE) | https://www.pse.com.ph/ | Market data, listed issuers, disclosures, trading calendar |
| Fiscal policy | Department of Finance (DOF) | https://www.dof.gov.ph/ | Fiscal policy, revenue, debt and policy announcements |
| Corporate regulation | Securities and Exchange Commission (SEC PH) | https://www.sec.gov.ph/ | Issuer filings, corporate actions and regulatory notices |

## Global — primary / institutional sources

| Domain | Source | Starting URL | Use |
|---|---|---|---|
| Global macro / forecasts | IMF | https://www.imf.org/ | WEO, financial stability, country reports |
| Development / macro | World Bank | https://www.worldbank.org/ | Global indicators and country context |
| US policy | Federal Reserve | https://www.federalreserve.gov/ | FOMC decisions, minutes, balance sheet and rates |
| US macro series | FRED | https://fred.stlouisfed.org/ | Time series; retain series IDs and vintage where relevant |
| Euro area policy | European Central Bank | https://www.ecb.europa.eu/ | Policy rates, statements and euro-area data |
| Global energy | International Energy Agency | https://www.iea.org/ | Energy market reports and outlooks |
| Global commodities | World Bank Commodity Markets | https://www.worldbank.org/en/research/commodity-markets | Commodity price series and outlook |
| US issuer filings | SEC EDGAR | https://www.sec.gov/edgar | Public-company filings and structured company data |

## Market data vendors

Vendor feeds (exchange data, broker feeds, commercial APIs, financial portals) must be separately documented with entitlement, latency, adjustment policy, coverage, usage rights and known limitations. Do not scrape or redistribute data contrary to provider terms. Prefer exchange and issuer primary disclosures for material facts.

## USD market collection

| Series | Value and observation time | Public source |
| --- | --- | --- |
| XAU/USD | Spot USD per troy ounce. The timestamp is the provider’s last price update. | [Gold API](https://gold-api.com/faqs) |
| EUR/USD | USD per euro. The ECB reference rate has a business date and may stay the same across weekends. | [Frankfurter ECB data](https://api.frankfurter.dev/v2/providers/ecb/rate/EUR/USD) |
| BTC/USD and ETH/USD | USD per coin. The timestamp identifies the most recent exchange trade. The same exchange supplies closed historical OHLCV candles. | [Binance.US market data](https://github.com/binance-us/binance-us-api-docs/blob/master/rest-api.md#market-data-endpoints) |

Run these commands from the repository root with Python 3.11 or later. All three providers offer these endpoints without an API key.

```sh
python3 -m backend.app.market_data collect
python3 -m backend.app.market_data history XAUUSD --limit 10
python3 -m backend.app.market_data bars BTCUSD 1h 2026-11-30 2026-12-01
```

The default collection runs once. Use `collect --every 60 XAUUSD BTCUSD ETHUSD` to sample intraday prices every minute while the process is running. A configured Celery worker can also run `data.collect_market_observations` independently of the browser. Allow at least 30 seconds between gold price requests. A one-time CLI collection returns a nonzero exit status for a partial or failed retrieval.

The collector stores raw quote responses, retrieval outcomes, timestamps, and distinct observations in `data/market/observations.sqlite`. Each successful candle backfill reports the number retrieved and the number newly inserted. Candle queries use a half-open UTC time range and skip unfinished candles. Gold history starts with the first locally collected spot quote.

The frontend reads the atomic `latest.json` snapshot from the same directory at `GET /api/market/collection`. It checks for newly saved data once a minute while the panel is open. A failed retrieval leaves the last saved value visible with its original date and a failure label. For separate worker and frontend processes, point `MARKET_DATA_DIR` at the same persistent directory using an absolute path.

## Source quality hierarchy

1. Official regulator, central bank, exchange, statistics agency, treasury or issuer filing.
2. Recognized multilateral institution or established data provider with documented methodology.
3. Reputable financial news organization for event discovery and context.
4. Analyst commentary, social posts and forums as leads only; corroborate before use.

## Cross-check policy

- Record conflicting values rather than silently choosing one.
- Preserve revisions and publication vintages; macro series are often revised.
- Distinguish announcement date from effective date and observation period.
- Check market timezone, holidays, stale quotes and currency/unit conversions.
- Every derived metric must identify source inputs and calculation method.
