const samples = "https://github.com/vitrixLab/trade/blob/ab6fc141d3601d1a24ccf1fce9ae1098d32da0f5/examples/";

export type Decision = { outcome: "approved" | "rejected"; reason: string; at: string };
export type Progress = { submittedAt?: string; decision?: Decision };
export type PlanStatus = "draft" | "pending" | Decision["outcome"];
export type QueueFilter = "all" | "pending" | "draft" | "decided";

export type DemoPlan = {
  id: string;
  title: string;
  thesis: string;
  evidence: {
    symbol: string; name: string; observedAt: string; source: string; href: string;
    measures: [string, string][];
  };
  initial: Progress;
};

export const analyst = "Mara Santos";
export const reviewer = "Leo Reyes";

export const demoPlans: DemoPlan[] = [
  {
    id: "spot-gold", title: "Spot gold quote review",
    thesis: "Check the captured bid and ask before using this snapshot in a paper replay.",
    evidence: {
      symbol: "USGOLD", name: "US spot gold", observedAt: "2026-12-04T01:01:59Z",
      source: "Gold paper scenario", href: samples + "usgold-paper.sample.json",
      measures: [["Bid · USD / oz", "$3,500.990"], ["Ask · USD / oz", "$3,501.010"]],
    },
    initial: { submittedAt: "2026-12-04T01:02:00Z" },
  },
  {
    id: "nasdaq-replay", title: "Nasdaq futures replay",
    thesis: "Verify the closing level and volume of the Nasdaq futures bar before adding it to a replay.",
    evidence: {
      symbol: "MNQ", name: "Micro E-mini Nasdaq-100", observedAt: "2025-12-02T15:03:00Z",
      source: "Futures replay bars", href: samples + "futures-research.sample.jsonl#L3",
      measures: [["Close · points", "5,001"], ["Volume · contracts", "100"]],
    },
    initial: {},
  },
  {
    id: "micro-gold", title: "Micro Gold bar check",
    thesis: "Confirm the closing price against the dated bar used in the Micro Gold replay.",
    evidence: {
      symbol: "MGC", name: "Micro Gold futures", observedAt: "2025-12-02T15:01:00Z",
      source: "Futures replay bars", href: samples + "futures-research.sample.jsonl#L1",
      measures: [["Close · USD / oz", "$2,001"], ["Volume · contracts", "100"]],
    },
    initial: {
      submittedAt: "2025-12-02T15:05:00Z",
      decision: { outcome: "approved", reason: "The closing price and contract match the dated source bar.", at: "2025-12-02T15:12:00Z" },
    },
  },
];

export const statusLabels: Record<PlanStatus, string> = {
  draft: "Draft", pending: "Awaiting review", approved: "Approved", rejected: "Rejected",
};

export function planStatus(progress: Progress): PlanStatus {
  return progress.decision?.outcome ?? (progress.submittedAt ? "pending" : "draft");
}

export function inQueue(filter: QueueFilter, status: PlanStatus) {
  if (filter === "decided") return status === "approved" || status === "rejected";
  return filter === "all" || status === filter;
}

const utc = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  second: "2-digit", timeZone: "UTC",
});
export function formatDemoTime(iso: string) {
  return utc.format(new Date(iso)) + " UTC";
}
