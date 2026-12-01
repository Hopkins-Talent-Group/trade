export const spotPairs = [
  { symbol: "BTCUSD", label: "BTC / USD" },
  { symbol: "ETHUSD", label: "ETH / USD" },
] as const;

export type SpotSymbol = (typeof spotPairs)[number]["symbol"];
export type SpotQuote = {
  symbol: SpotSymbol;
  price: string;
  tradedAt: string;
};

export type SpotSnapshot = {
  source: "Binance.US";
  currency: "USD";
  retrievedAt: string;
  quotes: SpotQuote[];
};
