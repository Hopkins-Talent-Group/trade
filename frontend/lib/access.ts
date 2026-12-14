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
const reviewStatuses = new Set(["pending", "decided", "all"]);
const workspaceReview = /^\/workspaces\/([A-Za-z0-9_-]{1,64})\/reviews(?:\?(.*))?$/;

export function returnPath(value: unknown) {
  if (typeof value !== "string") return "/account";
  const known = siteLinks.find(link => link.path === value && link.access === "user");
  if (known) return known.path;
  const match = value.match(workspaceReview);
  if (!match) return "/account";
  const params = new URLSearchParams(match[2] ?? "");
  const query = new URLSearchParams();
  const status = params.get("status");
  if (status && reviewStatuses.has(status)) query.set("status", status);
  const cursor = params.get("cursor");
  if (cursor && /^[A-Za-z0-9_-]{1,128}$/.test(cursor)) query.set("cursor", cursor);
  const plan = params.get("plan");
  if (plan && /^[A-Za-z0-9_-]{1,64}$/.test(plan)) query.set("plan", plan);
  const search = query.toString();
  return `/workspaces/${match[1]}/reviews${search ? `?${search}` : ""}`;
}

export function withDestination(path: "/login" | "/account", next: string) {
  return next === "/account" ? path : path + "?next=" + encodeURIComponent(returnPath(next));
}
