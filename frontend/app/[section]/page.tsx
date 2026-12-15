import { notFound } from "next/navigation";
import { reviewRecords } from "@/lib/review-records";
import { requirePage } from "@/lib/server-access";
import { ReviewDetail } from "../review-workspace";
import { SiteHeader } from "../site-header";

type SectionProps = { params: Promise<{ section: string }> };

async function loadSection({ params }: SectionProps) {
  const { section } = await params;
  const record = reviewRecords.find(item => item.path === "/" + section);
  if (!record) notFound();
  const access = await requirePage(record.path);
  return { record, access };
}

export async function generateMetadata(props: SectionProps) {
  const { record } = await loadSection(props);
  return { title: record.section + " — Trade Analysis" };
}

export default async function SectionPage(props: SectionProps) {
  const { record, access } = await loadSection(props);
  return <><SiteHeader current={record.path} access={access} /><ReviewDetail record={record} /></>;
}
