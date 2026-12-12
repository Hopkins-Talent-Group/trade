import Link from "next/link";
import { canOpen, siteLinks } from "@/lib/access";
import type { SiteAccess } from "@/lib/server-access";
import { SessionRefresh } from "./session-refresh";

export function SiteHeader({ current, access }: { current: string; access: SiteAccess }) {
  const links = siteLinks.filter(link => canOpen(access, link.path));
  return <header className="masthead">
    <SessionRefresh validFor={access.validFor} />
    <div className="masthead-inner frame">
      <Link href="/" className="wordmark" aria-label="Trade Analysis home">
        <span aria-hidden="true" className="brand-mark"><i /><i /><i /></span>Trade Analysis
      </Link>
      <nav aria-label="Workspace">
        <Link href="/workspace/overview">Research desk</Link>
        {links.map(link => <Link key={link.path} href={link.path} aria-current={current === link.path ? "page" : undefined}>
          {link.label}
        </Link>)}
        {access.role === "public" && <Link href="/login" aria-current={current === "/login" ? "page" : undefined}>Sign in</Link>}
      </nav>
    </div>
  </header>;
}
