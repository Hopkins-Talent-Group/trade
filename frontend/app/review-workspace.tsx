"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { ArrowLeft, ArrowRight, ArrowUpRight, BookOpen, Check, FileText } from "lucide-react";
import { formatRecordDate, reviewRecords, type ReviewRecord } from "@/lib/review-records";
import { SpotPrices } from "./spot-prices";
import { MarketCollection } from "./market-collection";

// Each dated edition has its own key, so new evidence reopens a review.
const storagePrefix = "trade-analysis:reviewed:";
const tabReviews = new Map<string, boolean>();
const reviewEvent = "trade-analysis-review";

function subscribe(listener: () => void) {
  window.addEventListener("storage", listener);
  window.addEventListener(reviewEvent, listener);
  return () => {
    window.removeEventListener("storage", listener);
    window.removeEventListener(reviewEvent, listener);
  };
}

function readReviews() {
  return reviewRecords.filter(({ edition }) => {
    if (tabReviews.has(edition)) return tabReviews.get(edition);
    try {
      return localStorage.getItem(storagePrefix + edition) === "1";
    } catch {
      return false;
    }
  }).map(({ edition }) => edition).join("|");
}

function setReviewed(edition: string, reviewed: boolean) {
  try {
    if (reviewed) localStorage.setItem(storagePrefix + edition, "1");
    else localStorage.removeItem(storagePrefix + edition);
    tabReviews.delete(edition);
  } catch {
    tabReviews.set(edition, reviewed);
  }
  window.dispatchEvent(new Event(reviewEvent));
}

function useReviews() {
  const snapshot = useSyncExternalStore(subscribe, readReviews, () => null);
  return snapshot?.split("|") ?? [];
}

const sections = [
  { path: "/", section: "Overview" },
  ...reviewRecords,
];

function Masthead({ current }: { current: string }) {
  return (
    <header className="masthead">
      <div className="masthead-inner frame">
        <Link href="/" className="wordmark" aria-label="Trade Analysis home">
          <span aria-hidden="true" className="brand-mark"><i /><i /><i /></span>
          Trade Analysis
        </Link>
        <nav aria-label="Workspace">
          {sections.map(({ path, section }) => (
            <Link key={path} href={path} aria-current={current === path ? "page" : undefined}>
              {section}
            </Link>
          ))}
          <Link href="/login" className="nav-signin">Sign in</Link>
        </nav>
      </div>
    </header>
  );
}

function EvidenceNote({ record }: { record: ReviewRecord }) {
  if (record.path === "/research") return <MarketCollection />;
  return (
    <aside className="note-mat" aria-label="Supporting evidence">
      <div className="source-note">
        <div className="note-caption">
          <FileText size={15} aria-hidden="true" /> Source note
          <RecordDate record={record} />
        </div>
        <h2>{record.evidenceTitle}</h2>
        <dl className="facts">
          {record.facts.map(([label, value]) => (
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
          ))}
        </dl>
        <a className="source-link" href={record.source.href}>
          {record.source.name} <ArrowUpRight size={15} aria-hidden="true" />
        </a>
      </div>
    </aside>
  );
}

function RecordDate({ record }: { record: ReviewRecord }) {
  return <time dateTime={record.date}>{formatRecordDate(record.date)}</time>;
}

export function ReviewHome() {
  const reviewed = useReviews();
  const remaining = reviewRecords.filter(record => !reviewed.includes(record.edition));
  const next = remaining[0];

  return (
    <>
      <Masthead current="/" />
      <main className="frame" id="main">
        <SpotPrices />
        <section className="brief" aria-labelledby="brief-title">
          <div className="brief-copy">
            <div className="eyebrow"><span className="short-rule" /> Research brief</div>
            <h1 id="brief-title">Since your<br /><em>last review</em></h1>
            <p className="intro">{next ? next.summary : "You’ve reviewed every record in this brief. You can revisit the sources below."}</p>
            {next && (
              <Link href={next.path} className="primary-action">
                {next.action} <ArrowRight size={17} aria-hidden="true" />
              </Link>
            )}
          </div>
          {next ? <EvidenceNote record={next} /> : (
            <div className="complete-note">
              <BookOpen size={28} strokeWidth={1.3} aria-hidden="true" />
              <h2>Review complete</h2>
              <p>{reviewRecords.length} of {reviewRecords.length} records reviewed</p>
            </div>
          )}
        </section>
        <section className="record-list" aria-labelledby="list-title">
          <div className="list-heading">
            <h2 id="list-title">Review list</h2>
            <span>{remaining.length} to review</span>
          </div>
          <ul>
            {reviewRecords.map(record => (
              <li key={record.path}>
                <Link href={record.path} className="record-row">
                  <span className="row-section">{record.section}</span>
                  <span className="row-title">{record.title}</span>
                  <span className="row-meta">
                    {reviewed.includes(record.edition) && (
                      <span className="reviewed-label"><Check size={13} aria-hidden="true" /> Reviewed</span>
                    )}
                    <RecordDate record={record} />
                  </span>
                  <ArrowRight className="row-arrow" size={18} aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </main>
    </>
  );
}

export function ReviewDetail({ record }: { record: ReviewRecord }) {
  const reviewed = useReviews().includes(record.edition);
  return (
    <>
      <Masthead current={record.path} />
      <main className="frame detail-page" id="main">
        <Link className="back-link" href="/"><ArrowLeft size={15} aria-hidden="true" /> Back to overview</Link>
        <article className="brief detail" aria-labelledby="detail-title">
          <div className="brief-copy">
            <div className="eyebrow">{record.section}<span aria-hidden="true">/</span><RecordDate record={record} /></div>
            <h1 id="detail-title">{record.title}</h1>
            <p className="intro">{record.summary}</p>
            <p className="next-step">{record.nextStep}</p>
            <button type="button" className="primary-action" aria-pressed={reviewed}
              onClick={() => setReviewed(record.edition, !reviewed)}>
              <Check size={16} aria-hidden="true" /> {reviewed ? "Reviewed" : "Mark as reviewed"}
            </button>
            <p className="storage-note">Review status is personal to this browser.</p>
          </div>
          <EvidenceNote record={record} />
        </article>
      </main>
    </>
  );
}
