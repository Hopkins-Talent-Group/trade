"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { spotPairs, type SpotSnapshot } from "@/lib/spot-prices";

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const tradeTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});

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

  return (
    <section className="spot-prices" aria-labelledby="spot-heading">
      <div className="spot-source">
        <h2 id="spot-heading">USD spot prices</h2>
        <a href="https://www.binance.us/price?category=SPOT">Binance.US</a>
      </div>
      {spotPairs.map(({ symbol, label }) => {
        const quote = snapshot?.quotes.find(item => item.symbol === symbol);
        return (
          <div key={symbol} className="spot-pair">
            <div className="spot-value">
              <span>{label}</span>
              <strong>{quote ? dollars.format(Number(quote.price)) : loading ? "Loading…" : "Unavailable"}</strong>
            </div>
            {quote && <div className="spot-time">Last trade <time dateTime={quote.tradedAt}>{tradeTime.format(new Date(quote.tradedAt))} UTC</time></div>}
          </div>
        );
      })}
      <button type="button" className="spot-refresh" disabled={loading}
        onClick={() => setRefreshKey(key => key + 1)} aria-label="Refresh USD prices">
        <RefreshCw size={15} aria-hidden="true" /> Refresh
      </button>
    </section>
  );
}
