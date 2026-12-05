import { quoteSources, usStocks, type NasdaqClose, type SpotQuote } from "./spot-prices";

async function referenceFile(url: URL | string) {
  const response = await fetch(url, { next: { revalidate: 3600 }, signal: AbortSignal.timeout(8_000) });
  if (!response.ok) throw new Error("Market reference file unavailable");
  return (await response.text()).replace(/^\uFEFF/, "").split(/\r?\n/);
}

// iShares quotes fields that contain commas and doubles embedded quotation marks.
function fields(line: string) {
  return Array.from(line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^",]*))(?=,|$)/g),
    match => match[1]?.replace(/""/g, '"') ?? match[2]);
}

function validDate(date: string) {
  const ms = Date.parse(date);
  return /^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(ms) &&
    new Date(ms).toISOString().slice(0, 10) === date && ms <= Date.now();
}

export async function holdingsQuotes(fund: "semis" | "mega"): Promise<SpotQuote[]> {
  const { name: source, href, kind, unit } = quoteSources[fund];
  const lines = await referenceFile(href + "/latest-holdings.csv");
  const asOf = fields(lines.find(line => line.startsWith("Fund Holdings as of,")) ?? "")[1];
  if (!asOf || !/^[A-Z][a-z]{2} \d{1,2}, \d{4}$/.test(asOf)) return [];
  const ms = Date.parse(asOf + " 00:00 UTC");
  if (!Number.isFinite(ms)) return [];
  const observedAt = new Date(ms).toISOString().slice(0, 10);
  if (!validDate(observedAt)) return [];

  const header = lines.findIndex(line => line.startsWith("Ticker,"));
  if (header < 0) return [];
  const columns = fields(lines[header]);
  const ticker = columns.indexOf("Ticker"), asset = columns.indexOf("Asset Class");
  const amount = columns.indexOf("Price"), currency = columns.indexOf("Market Currency");
  if ([ticker, asset, amount, currency].includes(-1)) return [];
  const quotes: SpotQuote[] = [];
  for (const line of lines.slice(header + 1)) {
    const row = fields(line);
    const symbol = row[ticker];
    if (row[asset] !== "Equity" || row[currency] !== "USD" || !/^[A-Z][A-Z0-9.-]*$/.test(symbol)) continue;
    if (fund === "mega" && !usStocks.some(stock => stock.symbol === symbol)) continue;
    const price = row[amount]?.replaceAll(",", "");
    if (!price || !/^\d+(\.\d+)?$/.test(price) || !Number.isFinite(Number(price)) || Number(price) <= 0) continue;
    quotes.push({ symbol, price, source, kind, unit, observedAt });
  }
  return quotes;
}

export async function nasdaqClose(): Promise<NasdaqClose | null> {
  const url = new URL("https://fred.stlouisfed.org/graph/fredgraph.csv");
  url.searchParams.set("id", "NASDAQCOM");
  url.searchParams.set("cosd", new Date(Date.now() - 21 * 86400_000).toISOString().slice(0, 10));
  const [header, ...rows] = await referenceFile(url);
  if (header !== "observation_date,NASDAQCOM") return null;
  for (const row of rows.reverse()) {
    const [date, value] = row.split(",");
    const level = Number(value);
    if (validDate(date) && Number.isFinite(level) && level > 0) {
      return { symbol: "NASDAQCOM", level, unit: "index points", date };
    }
  }
  return null;
}
