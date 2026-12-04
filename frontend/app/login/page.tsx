import { redirect } from "next/navigation";
import { returnPath, withDestination } from "@/lib/access";
import { readAccess } from "@/lib/server-access";
import { SiteHeader } from "../site-header";
import { AccountPanel } from "../account/account-panel";

export const metadata = { title: "Sign in — Trade Analysis" };

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const next = returnPath((await searchParams).next);
  const access = await readAccess();
  if (access.unavailable) throw new Error("Could not verify your session.");
  if (access.role === "user") redirect(access.needsSetup ? withDestination("/account", next) : next);
  return <><SiteHeader current="/login" access={access} /><main id="main" className="frame account-page">
    <AccountPanel page="login" next={next} />
  </main></>;
}
