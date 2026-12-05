export const cryptoPairs = [
  { symbol: "BTCUSD", label: "BTC / USD" },
  { symbol: "ETHUSD", label: "ETH / USD" },
  { symbol: "SOLUSD", label: "SOL / USD" },
  { symbol: "XRPUSD", label: "XRP / USD" },
  { symbol: "DOGEUSD", label: "DOGE / USD" },
  { symbol: "ADAUSD", label: "ADA / USD" },
] as const;

export const cryptoTickerPairs = [
  { symbol: "BNBUSD", label: "BNB / USD" },
  { symbol: "BCHUSD", label: "BCH / USD" },
  { symbol: "LTCUSD", label: "LTC / USD" },
  { symbol: "LINKUSD", label: "LINK / USD" },
  { symbol: "AVAXUSD", label: "AVAX / USD" },
  { symbol: "DOTUSD", label: "DOT / USD" },
  { symbol: "XLMUSD", label: "XLM / USD" },
  { symbol: "HBARUSD", label: "HBAR / USD" },
] as const;

export const allCryptoPairs = [...cryptoPairs, ...cryptoTickerPairs] as const;

export const gold = { symbol: "XAUUSD", label: "XAU / USD spot" } as const;

export const goldAuctions = [
  { symbol: "LBMA_GOLD_AM", label: "LBMA Gold Price AM", rate: "lbma_gold_am" },
  { symbol: "LBMA_GOLD_PM", label: "LBMA Gold Price PM", rate: "lbma_gold_pm" },
] as const;

export const usStocks = [
  { symbol: "NVDA", label: "NVIDIA" },
  { symbol: "AAPL", label: "Apple" },
  { symbol: "MSFT", label: "Microsoft" },
  { symbol: "AMZN", label: "Amazon" },
  { symbol: "GOOGL", label: "Alphabet" },
  { symbol: "META", label: "Meta" },
  { symbol: "TSLA", label: "Tesla" },
] as const;

export const quoteSources = {
  crypto: { name: "Binance.US", href: "https://www.binance.us/price?category=SPOT", kind: "last trade", unit: "USD per coin" },
  gold: { name: "Gold API", href: "https://gold-api.com/", kind: "spot", unit: "USD per troy ounce" },
  lbma: { name: "Metals.Dev", href: "https://metals.dev/docs", kind: "LBMA auction benchmark", unit: "USD per troy ounce" },
  semis: { name: "iShares SOXX", href: "https://www.ishares.com/us/products/239705/ishares-semiconductor-etf", kind: "holdings price", unit: "USD per share" },
  mega: { name: "iShares TOPT", href: "https://www.ishares.com/us/products/339779/ishares-top-20-u-s-stocks-etf", kind: "holdings price", unit: "USD per share" },
  stocks: { name: "EODHD", href: "https://eodhd.com/financial-apis/live-ohlcv-stocks-api", kind: "delayed quote", unit: "USD per share" },
} as const;

export type SpotInstrument = (typeof cryptoPairs)[number] | typeof gold | (typeof goldAuctions)[number] | (typeof usStocks)[number];
type Source = (typeof quoteSources)[keyof typeof quoteSources];
export type SpotQuote = {
  symbol: string;
  price: string;
  source: Source["name"];
  kind: Source["kind"];
  unit: Source["unit"];
  observedAt: string;
  tradedAt?: string;
};

export type SpotSnapshot = {
  source: string;
  currency: "USD";
  retrievedAt: string;
  lbmaConfigured: boolean;
  semiconductorSymbols: string[];
  nasdaq: NasdaqClose | null;
  quotes: SpotQuote[];
};


export const nasdaqSource = "https://fred.stlouisfed.org/series/NASDAQCOM";
export type NasdaqClose = { symbol: "NASDAQCOM"; level: number; unit: "index points"; date: string };
