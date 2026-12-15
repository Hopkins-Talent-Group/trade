import { holdingsQuotes, nasdaqClose } from "@/lib/market-reference";
import { NextResponse } from "next/server";
import { allCryptoPairs, gold, goldAuctions, quoteSources, usStocks, type SpotQuote, type SpotSnapshot } from "@/lib/spot-prices";

async function fetchJson(url: URL | string) {
  const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(8_000) });
  if (!response.ok) throw new Error("Market data unavailable");
  return response.json();
}

function makeQuote(
  symbol: SpotQuote["symbol"],
  feed: keyof typeof quoteSources,
  value: unknown,
  timeMs: number,
): SpotQuote | undefined {
  if ((typeof value !== "number" && typeof value !== "string") ||
      !/^\d+(\.\d+)?$/.test(String(value)) || !Number.isFinite(Number(value)) || Number(value) <= 0 ||
      !Number.isSafeInteger(timeMs) || timeMs <= 0 || timeMs > Date.now() + 300_000) return;
  const observedAt = new Date(timeMs).toISOString();
  const { name: source, kind, unit } = quoteSources[feed];
  return { symbol, price: String(value), source, kind, unit, observedAt,
    ...(feed === "crypto" && { tradedAt: observedAt }) };
}

async function cryptoQuote(symbol: (typeof allCryptoPairs)[number]["symbol"]) {
  const url = new URL("https://api.binance.us/api/v3/trades");
  url.search = new URLSearchParams({ symbol, limit: "1" }).toString();
  const trades = await fetchJson(url);
  const trade = Array.isArray(trades) ? trades[0] : undefined;
  return makeQuote(symbol, "crypto", trade?.price, trade?.time);
}

async function goldQuote() {
  const data = await fetchJson("https://api.gold-api.com/price/XAU");
  if (data?.symbol !== "XAU" || data.currency !== "USD" || typeof data.updatedAt !== "string" ||
      !/(Z|[+-]\d\d:\d\d)$/.test(data.updatedAt)) return;
  return makeQuote(gold.symbol, "gold", data.price, Date.parse(data.updatedAt));
}

async function bullionQuotes(apiKey: string) {
  const url = new URL("https://api.metals.dev/v1/metal/authority");
  url.search = new URLSearchParams({ api_key: apiKey, authority: "lbma", currency: "USD", unit: "toz" }).toString();
  // Auction benchmarks change twice on a London business day. Cache them independently of spot polling.
  const response = await fetch(url, { next: { revalidate: 8 * 60 * 60 }, signal: AbortSignal.timeout(8_000) });
  if (!response.ok) throw new Error("Bullion benchmarks unavailable");
  const data = await response.json();
  if (data?.status !== "success" || data.authority !== "lbma" || data.currency !== "USD" ||
      !["toz", "default"].includes(data.unit) || typeof data.timestamp !== "string" ||
      !/(Z|[+-]\d\d:\d\d)$/.test(data.timestamp)) return [];

  // The timestamp describes the provider's snapshot, not either auction's fixing time.
  const snapshotTime = Date.parse(data.timestamp);
  return goldAuctions.map(({ symbol, rate }) => makeQuote(symbol, "lbma", data.rates?.[rate], snapshotTime));
}

async function stockQuotes() {
  const token = process.env.EODHD_API_TOKEN?.trim() || "demo";
  const supported = token === "demo" ? ["AAPL", "MSFT", "AMZN", "TSLA"] : usStocks.map(stock => stock.symbol);
  const [first, ...rest] = supported;
  const url = new URL(`https://eodhd.com/api/real-time/${first}.US`);
  url.search = new URLSearchParams({
    s: rest.map(symbol => symbol + ".US").join(","),
    api_token: token,
    fmt: "json",
  }).toString();

  const data = await fetchJson(url);
  const rows = Array.isArray(data) ? data : [data];
  return supported.map(symbol => {
    const row = rows.find(item => item?.code === symbol + ".US");
    if (typeof row?.timestamp !== "number") return;
    return makeQuote(symbol, "stocks", row.close, row.timestamp * 1000);
  });
}

export async function GET() {
  const bullionKey = process.env.METALS_DEV_API_KEY?.trim();
  const [results, nasdaq] = await Promise.all([
    Promise.allSettled([
      goldQuote(),
      ...(bullionKey ? [bullionQuotes(bullionKey)] : []),
      stockQuotes(),
      holdingsQuotes("semis"),
      holdingsQuotes("mega"),
      ...allCryptoPairs.map(({ symbol }) => cryptoQuote(symbol)),
    ]),
    nasdaqClose().catch(() => null),
  ]);
  const candidates = results.flatMap(result => result.status === "fulfilled" ? result.value ?? [] : [])
    .filter((quote): quote is SpotQuote => quote !== undefined);
  const semiconductorSymbols = candidates.filter(q => q.source === quoteSources.semis.name).map(q => q.symbol);
  const bySymbol = new Map<string, SpotQuote>();
  for (const quote of candidates) {
    const previous = bySymbol.get(quote.symbol);
    // A dated holdings price fills gaps. A timestamped quote wins on the same date.
    if (!previous || quote.observedAt > previous.observedAt) bySymbol.set(quote.symbol, quote);
  }
  const quotes = [...bySymbol.values()];
  const snapshot: SpotSnapshot = {
    source: [...new Set(quotes.map(quote => quote.source))].join(", "),
    currency: "USD",
    retrievedAt: new Date().toISOString(),
    lbmaConfigured: Boolean(bullionKey),
    semiconductorSymbols,
    nasdaq,
    quotes,
  };
  const expected = [gold, ...usStocks, ...allCryptoPairs, ...(bullionKey ? goldAuctions : [])];
  const complete = nasdaq && semiconductorSymbols.length && expected.every(item => bySymbol.has(item.symbol));

  return NextResponse.json(snapshot, {
    status: quotes.length || nasdaq ? 200 : 503,
    headers: { "Cache-Control": complete ? "public, max-age=0, s-maxage=30" : "no-store" },
  });
}
