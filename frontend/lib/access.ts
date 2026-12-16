export type AccessRole = "public" | "user";

export const siteLinks = [
  { path: "/", label: "Overview", access: "public" },
  { path: "/workspace", label: "Review demo", access: "public" },
  { path: "/research", label: "AI research", access: "public" },
  { path: "/approvals", label: "Transaction plans", access: "user" },
  { path: "/dashboard", label: "Portfolio", access: "user" },
  { path: "/account", label: "Account", access: "user" },
] as const;

export function canOpen(access: { role: AccessRole; needsSetup?: boolean }, path: string) {
  const link = siteLinks.find(item => item.path === path);
  if (!link) return false;
  if (link.access === "public") return true;
  return access.role === "user" && (!access.needsSetup || link.path === "/account");
}

// Only internal destinations in our user navigation can be resumed after sign-in.
export function returnPath(value: unknown) {
  return siteLinks.find(link => link.path === value && link.access === "user")?.path ?? "/account";
}

export function withDestination(path: "/login" | "/account", next: string) {
  return next === "/account" ? path : path + "?next=" + encodeURIComponent(returnPath(next));
}
