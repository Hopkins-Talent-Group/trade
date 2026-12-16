import type { Metadata } from "next";
import { returnPath } from "@/lib/access";
import { requirePage } from "@/lib/server-access";
import { SiteHeader } from "../site-header";
import { AccountPanel } from "./account-panel";

export const metadata: Metadata = { title: "Your account — Trade Analysis" };

export default async function AccountPage({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const access = await requirePage("/account");
  return <><SiteHeader current="/account" access={access} /><main id="main" className="frame account-page">
    <AccountPanel page="account" next={returnPath((await searchParams).next)} />
  </main></>;
}
