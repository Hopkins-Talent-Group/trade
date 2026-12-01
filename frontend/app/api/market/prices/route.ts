import { NextResponse } from "next/server";
import { spotPairs, type SpotQuote, type SpotSnapshot, type SpotSymbol } from "@/lib/spot-prices";

export const dynamic = "force-dynamic";

async function lastTrade(symbol: SpotSymbol): Promise<SpotQuote> {
  const url = new URL("https://api.binance.us/api/v3/trades");
  url.search = new URLSearchParams({ symbol, limit: "1" }).toString();
  const response = await fetch(url, {
    cache: "no-store",
    signal: AbortSignal.timeout(8_000),
  });
  if (!response.ok) throw new Error("Market data unavailable");

  const trades = await response.json();
  const trade = Array.isArray(trades) ? trades[0] : null;
  if (
    typeof trade?.price !== "string" || !/^\d+(\.\d+)?$/.test(trade.price) ||
    !Number.isFinite(Number(trade.price)) || Number(trade.price) <= 0 ||
    !Number.isSafeInteger(trade.time) || trade.time <= 0
  ) throw new Error("Invalid trade");

  return { symbol, price: trade.price, tradedAt: new Date(trade.time).toISOString() };
}

export async function GET() {
  const results = await Promise.allSettled(spotPairs.map(({ symbol }) => lastTrade(symbol)));
  const quotes = results.flatMap(result => result.status === "fulfilled" ? [result.value] : []);
  const snapshot: SpotSnapshot = {
    source: "Binance.US",
    currency: "USD",
    retrievedAt: new Date().toISOString(),
    quotes,
  };
  return NextResponse.json(snapshot, {
    status: quotes.length ? 200 : 503,
    headers: {
      "Cache-Control": quotes.length === spotPairs.length ? "public, max-age=0, s-maxage=15" : "no-store",
    },
  });
}
