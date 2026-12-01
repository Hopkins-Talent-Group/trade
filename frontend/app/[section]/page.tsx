import { notFound } from "next/navigation";
import { reviewRecords } from "@/lib/review-records";
import { ReviewDetail } from "../review-workspace";

export const dynamicParams = false;

export function generateStaticParams() {
  return reviewRecords.map(({ path }) => ({ section: path.slice(1) }));
}

export function generateMetadata({ params }: { params: { section: string } }) {
  const record = reviewRecords.find(({ path }) => path === "/" + params.section);
  return record ? { title: record.section + " — Trade Analysis" } : {};
}

export default function SectionPage({ params }: { params: { section: string } }) {
  const record = reviewRecords.find(({ path }) => path === "/" + params.section);
  if (!record) notFound();
  return <ReviewDetail record={record} />;
}
