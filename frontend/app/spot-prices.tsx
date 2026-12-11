"use client";

import { useEffect, useId, useState } from "react";
import { Pause, Play, RefreshCw } from "lucide-react";
import { cryptoPairs, cryptoTickerPairs, gold, goldAuctions, nasdaqSource, quoteSources, usStocks, type SpotInstrument, type SpotQuote, type SpotSnapshot } from "@/lib/spot-prices";

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const tradeTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});

const dateOnly = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });
const points = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const tokenPrices = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 5 });
const tickerSecondsPerQuote = 15;

type PriceFeed = "gold" | "lbma" | "stocks" | "crypto";

function quotePrice(quote: SpotQuote) {
  const formatter = quote.kind === "last trade" ? tokenPrices : dollars;
  return formatter.format(Number(quote.price));
}

function quoteTime(quote: SpotQuote) {
  return quote.kind === "holdings price"
    ? dateOnly.format(new Date(quote.observedAt))
    : tradeTime.format(new Date(quote.observedAt)) + " UTC";
}

function PriceCell({ instrument, feed, quote, status }: {
  instrument: SpotInstrument;
  feed: PriceFeed;
  quote?: SpotQuote;
  status: string;
}) {
  const source = Object.values(quoteSources).find(source => source.name === quote?.source) ?? quoteSources[feed];
  return (
    <li className="spot-pair">
      <div className="spot-value">
        <span>{feed === "stocks" ? instrument.symbol + " · " + instrument.label : instrument.label}</span>
        <strong>{quote ? quotePrice(quote) : status}</strong>
      </div>
      <div className="spot-time">
        <a href={source.href}>{source.name}</a>
        {quote && <> · {feed === "lbma" ? "Feed updated " : quote.kind === "holdings price" ? "Holdings as of " : feed === "stocks" ? "Delayed " : ""}<time dateTime={quote.observedAt}>{quoteTime(quote)}</time></>}
      </div>
    </li>
  );
}

type TickerData = {
  items: readonly { symbol: string; label: string }[];
  quotes: ReadonlyMap<string, SpotQuote>;
};

function MarketTicker({ title, items, quotes, loading }: TickerData & { title: string; loading: boolean }) {
  const headingId = useId();
  const windowId = useId();
  const [frozen, setFrozen] = useState<TickerData | null>(null);
  const visible = frozen ?? { items, quotes };
  const hasPrices = items.some(item => quotes.has(item.symbol));
  const action = frozen ? "Resume" : "Pause";

  function pause() {
    if (!frozen && (hasPrices || !loading)) setFrozen({ items, quotes });
  }

  return (
    <div className="market-ticker" data-moving={!frozen && hasPrices}>
      <h4 id={headingId}>{title}</h4>
      <button type="button" className="ticker-control" disabled={!frozen && !hasPrices && loading}
        onClick={frozen ? () => setFrozen(null) : pause}
        aria-controls={windowId} aria-label={action + " " + title.toLowerCase()}>
        {frozen ? <Play size={14} aria-hidden="true" /> : <Pause size={14} aria-hidden="true" />}
        {action}
      </button>
      <div id={windowId} className="ticker-window" onFocus={pause}
        tabIndex={0} role="region" aria-labelledby={headingId} aria-live="off">
        <div className="ticker-track" style={{ animationDuration: visible.items.length * tickerSecondsPerQuote + "s" }}>
          {[false, true].map(copy => (
            <ul className="ticker-strip" key={String(copy)} role="list" aria-hidden={copy || undefined}>
              {visible.items.map(({ symbol, label }) => {
                const quote = visible.quotes.get(symbol);
                return (
                  <li key={symbol}>
                    <span>{label}</span>
                    <strong>{quote ? quotePrice(quote) : loading && !frozen ? "Loading…" : "Unavailable"}</strong>
                    {quote && <small>{quote.source} · <time dateTime={quote.observedAt}>{quoteTime(quote)}</time></small>}
                  </li>
                );
              })}
            </ul>
          ))}
        </div>
      </div>
    </div>
  );
}

export function SpotPrices() {
  const [snapshot, setSnapshot] = useState<SpotSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;

    async function refresh() {
      setLoading(true);
      try {
        const response = await fetch("/api/market/prices", { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("Prices unavailable");
        const data: SpotSnapshot = await response.json();
        if (!controller.signal.aborted) setSnapshot(data);
      } catch {
        if (!controller.signal.aborted) setSnapshot(null);
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          timer = setTimeout(refresh, 60_000);
        }
      }
    }

    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [refreshKey]);

  const quotes = new Map(snapshot?.quotes.map(quote => [quote.symbol, quote]));
  const equitySymbols = new Set([...usStocks.map(stock => stock.symbol), ...(snapshot?.semiconductorSymbols ?? [])]);
  const stockTickerItems = Array.from(equitySymbols, symbol => ({ symbol, label: symbol }));

  function priceCell(instrument: SpotInstrument, feed: PriceFeed) {
    let status = loading ? "Loading…" : "Unavailable";
    if (feed === "lbma" && snapshot?.lbmaConfigured === false) status = "Feed not connected";
    return <PriceCell key={instrument.symbol} instrument={instrument} feed={feed} status={status}
      quote={quotes.get(instrument.symbol)} />;
  }

  return (
    <section className="spot-prices" aria-labelledby="spot-heading">
      <header className="spot-heading">
        <h2 id="spot-heading">Market prices</h2>
        <button type="button" className="spot-refresh" disabled={loading}
          onClick={() => setRefreshKey(key => key + 1)} aria-label="Refresh USD prices">
          <RefreshCw size={15} aria-hidden="true" /> Refresh
        </button>
      </header>
      <section className="market-section" aria-labelledby="gold-heading">
        <h3 className="market-heading" id="gold-heading">Gold <span>USD per troy ounce</span></h3>
        <ul className="spot-grid gold-grid">
          {priceCell(gold, "gold")}
          {goldAuctions.map(instrument => priceCell(instrument, "lbma"))}
        </ul>
      </section>
      <section className="market-section" aria-labelledby="stocks-heading">
        <h3 className="market-heading" id="stocks-heading">US stocks <span>USD per share · index in points</span></h3>
        <ul className="spot-grid stocks-grid">
          <li className="spot-pair">
            <div className="spot-value"><span>Nasdaq Composite</span>
              <strong>{snapshot?.nasdaq ? points.format(snapshot.nasdaq.level) + " pts" : loading ? "Loading…" : "Unavailable"}</strong>
            </div>
            <div className="spot-time"><a href={nasdaqSource}>Nasdaq via FRED</a>
              {snapshot?.nasdaq && <> · Close <time dateTime={snapshot.nasdaq.date}>{dateOnly.format(new Date(snapshot.nasdaq.date))}</time></>}
            </div>
          </li>
          {usStocks.map(instrument => priceCell(instrument, "stocks"))}
        </ul>
        <MarketTicker title="Stock ticker" items={stockTickerItems} quotes={quotes} loading={loading} />
      </section>
      <section className="market-section" aria-labelledby="crypto-heading">
        <h3 className="market-heading" id="crypto-heading">Crypto <span>Last trades in USD</span></h3>
        <ul className="spot-grid">
          {cryptoPairs.map(instrument => priceCell(instrument, "crypto"))}
        </ul>
        <MarketTicker title="Crypto ticker" items={cryptoTickerPairs} quotes={quotes} loading={loading} />
      </section>
    </section>
  );
}
