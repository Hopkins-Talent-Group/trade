import { canOpen } from "@/lib/access";
import { reviewRecords } from "@/lib/review-records";
import { readAccess } from "@/lib/server-access";
import { ReviewHome } from "./review-workspace";
import { SiteHeader } from "./site-header";

export default async function Home() {
  const access = await readAccess();
  return <>
    <SiteHeader current="/" access={access} />
    <ReviewHome records={reviewRecords.filter(record => canOpen(access, record.path))} />
  </>;
}
