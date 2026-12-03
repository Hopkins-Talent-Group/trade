"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";

const collectionUrl = "/api/market/collection";

type Series = {
  symbol: string;
  unit: string;
  provider: string;
  kind: string;
  url: string;
  observation: { value: string; observedAt: string } | null;
  lastAttempt: { status: string; retrievedAt: string } | null;
};

function displayTime(value: string) {
  return value.replace("T", " ").replace(/\.\d{3}Z$/, " UTC");
}

export function MarketCollection() {
  const [series, setSeries] = useState<Series[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const response = await fetch(collectionUrl, { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("Unavailable");
        const snapshot = await response.json();
        if (!controller.signal.aborted) {
          setSeries(snapshot.series);
          setFailed(false);
        }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 60_000);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  return (
    <aside className="note-mat" aria-label="Saved market observations">
      <div className="source-note collection">
        <h2>Market data collection</h2>
        {failed && <p role="status">Collection storage is unavailable.</p>}
        {!failed && !series && <p>Loading observations…</p>}
        {series?.length === 0 && <p>No observations collected yet.</p>}
        {series?.map(row => {
          const quote = row.observation;
          const amount = quote && new Intl.NumberFormat("en-US", {
            style: "currency", currency: "USD", maximumFractionDigits: row.symbol === "EURUSD" ? 6 : 2,
          }).format(Number(quote.value));
          return (
            <div className="collection-series" key={row.symbol}>
              <div className="collection-value"><strong>{row.symbol.slice(0, -3)} / USD</strong>
                <span>{amount || "Unavailable"}{amount && row.symbol === "XAUUSD" && " / troy oz"}</span>
              </div>
              <small><a href={row.url}>{row.provider}</a> · {row.kind}</small>
              {quote && <small>{row.kind === "daily reference" ? "Rate date" : row.kind === "spot" ? "Provider update" : "Trade time"} · <time dateTime={quote.observedAt}>{displayTime(quote.observedAt)}</time></small>}
              {row.lastAttempt && ["empty", "error"].includes(row.lastAttempt.status) && (
                <small>Latest retrieval {row.lastAttempt.status === "empty" ? "was empty" : "failed"}. {quote && "Showing last saved value."}</small>
              )}
            </div>
          );
        })}
        <a className="source-link" href={collectionUrl}>Collection data <ArrowUpRight size={15} aria-hidden="true" /></a>
      </div>
    </aside>
  );
}
