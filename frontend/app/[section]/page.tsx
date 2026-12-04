import { notFound } from "next/navigation";
import { reviewRecords } from "@/lib/review-records";
import { ReviewDetail } from "../review-workspace";

export const dynamicParams = false;

export function generateStaticParams() {
  return reviewRecords.map(({ path }) => ({ section: path.slice(1) }));
}

type SectionProps = { params: Promise<{ section: string }> };

export async function generateMetadata({ params }: SectionProps) {
  const { section } = await params;
  const record = reviewRecords.find(({ path }) => path === "/" + section);
  return record ? { title: record.section + " — Trade Analysis" } : {};
}

export default async function SectionPage({ params }: SectionProps) {
  const { section } = await params;
  const record = reviewRecords.find(({ path }) => path === "/" + section);
  if (!record) notFound();
  return <ReviewDetail record={record} />;
}
