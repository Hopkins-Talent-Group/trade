const repository = "https://github.com/Hopkins-Talent-Group/trade/blob/dc294ffe157ff68ebed069924a802a59ffefb2da";

export const reviewRecords = [
  {
    section: "AI research",
    path: "/research",
    edition: "research-market-collection-2026-12-01",
    date: "2026-12-01",
    title: "Review collected market data",
    summary: "Check the latest saved gold quote, daily exchange rate, and crypto trades against their source dates.",
    action: "Review observations",
    nextStep: "Gold is quoted per troy ounce. The ECB publishes a daily reference rate, while Binance reports individual trades. Open the collection data to check when each was retrieved.",
    evidenceTitle: "Saved observations",
    facts: [],
    source: { name: "Collection data", href: "/api/market/collection" },
  },
  {
    section: "Transaction plans",
    path: "/approvals",
    edition: "plan-costs-2026-11-29",
    date: "2026-11-29",
    title: "Check the cost of a 100-share order",
    summary: "The baseline strategies use a single share’s price to estimate fees for the whole order.",
    action: "Review cost estimate",
    evidenceTitle: "Illustrative buy order",
    facts: [
      ["Order size", "100 shares"],
      ["Value used for fees", "Price of 1 share"],
      ["Correct fee basis", "Price × 100 shares"],
    ],
    nextStep: "Reconcile fees against price times quantity before comparing the strategies’ net returns.",
    source: {
      name: "Issue remediation plan",
      href: repository + "/docs/ISSUE_REMEDIATION_PLAN.md#week-2--correct-costs-before-measuring-performance",
    },
  },
  {
    section: "Portfolio",
    path: "/dashboard",
    edition: "portfolio-snapshot-2026-11-19",
    date: "2026-11-19",
    title: "Verify the portfolio snapshot",
    summary: "The sample portfolio records a user-reported holding. Its market price and value are unknown.",
    action: "Review snapshot",
    evidenceTitle: "Sample portfolio",
    facts: [
      ["Reported holding", "1,000 MER shares"],
      ["Market value", "Unknown"],
      ["Source status", "User-reported"],
    ],
    nextStep: "Reconcile the quantity and cost against a dated broker statement before using the holding in portfolio analysis.",
    source: {
      name: "Sample portfolio snapshot",
      href: repository + "/examples/portfolio-snapshot.sample.json",
    },
  },
];

export type ReviewRecord = (typeof reviewRecords)[number];

export function formatRecordDate(date: string) {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(date + "T00:00:00Z"));
}
