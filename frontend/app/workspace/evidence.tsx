import { ArrowUpRight, Layers } from "lucide-react";
import { formatDemoTime, type DemoPlan } from "@/lib/demo-plans";

export function EvidenceCard({ evidence }: { evidence: DemoPlan["evidence"] }) {
  return (
    <section className="evidence-card" aria-label="Synthetic evidence">
      <header><span><Layers size={15} aria-hidden="true" /> Synthetic evidence</span><span>{evidence.symbol}</span></header>
      <h2>{evidence.name}</h2>
      <dl>{evidence.measures.map(([label, value]) => (
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
      ))}</dl>
      <footer>
        <time dateTime={evidence.observedAt}>{formatDemoTime(evidence.observedAt)}</time>
        <a href={evidence.href}>{evidence.source} <ArrowUpRight size={14} aria-hidden="true" /></a>
      </footer>
    </section>
  );
}
