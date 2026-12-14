"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, LockKeyhole } from "lucide-react";
import { AcceptInvite, AuthorActions } from "./author-actions";
import { GoogleSignIn } from "./google-sign-in";
import { withDestination } from "@/lib/access";
import { notifyAccessChange } from "../session-refresh";

type Workspace = { workspace_id: string; name: string; role: string };
type Account = { email: string; display_name: string | null; workspaces: Workspace[] };
type View = { kind: "loading" | "unavailable" } | { kind: "guest"; google: boolean; testAdmin: boolean }
  | { kind: "member"; account: Account };

export function AccountPanel({ page, next }: { page: "login" | "account"; next: string }) {
  const [view, setView] = useState<View>({ kind: "loading" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const submitting = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/v1/auth/session", { cache: "no-store", signal: controller.signal });
        if (controller.signal.aborted) return;
        if (response.status === 401) {
          if (page === "account") {
            window.location.replace(withDestination("/login", next));
            return;
          }
          const methods = await fetch("/api/v1/auth/methods", { cache: "no-store", signal: controller.signal });
          // Older API deployments offer only the Google flow.
          if (!methods.ok && methods.status !== 404) throw new Error();
          const options = methods.ok ? await methods.json() : { google: true };
          if (!controller.signal.aborted) setView({ kind: "guest", google: options.google === true,
            testAdmin: options.test_admin === true });
          return;
        }
        if (!response.ok) throw new Error();
        const account: Account = await response.json();
        if (controller.signal.aborted) return;
        if (page === "login") window.location.replace(account.display_name === null ? withDestination("/account", next) : next);
        else setView({ kind: "member", account });
      } catch {
        if (!controller.signal.aborted) setView({ kind: "unavailable" });
      }
    }
    void load();
    return () => controller.abort();
  }, [page, next]);

  const submit = useCallback(async (path: string, payload?: object) => {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/v1/auth/" + path, {
        method: "POST", cache: "no-store",
        headers: payload ? { "Content-Type": "application/json" } : {},
        body: payload ? JSON.stringify(payload) : undefined,
      });
      if (!response.ok) {
        if (response.status === 401 && page === "account") {
          window.location.replace(withDestination("/login", next));
          return;
        }
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : "We couldn’t save that change. Please try again.");
      }
      const account: Account | null = path === "logout" ? null : await response.json();
      notifyAccessChange();
      // Start a fresh document so the previous role's prefetched pages are discarded.
      window.location.replace(account === null ? "/login" :
        account.display_name === null ? withDestination("/account", next) : next);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Connection interrupted. Please try again.");
      if (path === "google") setAttempt(n => n + 1);
    } finally { submitting.current = false; setBusy(false); }
  }, [page, next]);
  const signIn = useCallback((credential: string) => submit("google", { credential }), [submit]);

  function signInTestAdmin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit("test-admin", { username: data.get("username"), password: data.get("password") });
  }

  function complete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit("onboarding", { display_name: String(data.get("display_name")).trim(),
      workspace_name: String(data.get("workspace_name")).trim() });
  }

  const account = view.kind === "member" ? view.account : null;
  return <>
    <div className="eyebrow"><span className="short-rule" /> Your account</div>
    <h1>{account ? account.display_name ? "Your workspace" : "Set up your workspace" : "Sign in to Trade Analysis"}</h1>
    {view.kind === "loading" && <p role="status">Checking your session…</p>}
    {view.kind === "unavailable" && <div className="account-feedback">
      <p role="alert">The account service is unavailable. Please try again.</p>
      <button className="quiet-link" onClick={() => window.location.reload()}>Retry</button>
    </div>}
    {view.kind === "guest" && <>
      {view.testAdmin && <form className="account-card account-form" onSubmit={signInTestAdmin} aria-label="Local test account">
        <h2>Local test account</h2>
        <label htmlFor="test-username">Username</label>
        <input id="test-username" name="username" autoComplete="username" required />
        <label htmlFor="test-password">Password</label>
        <input id="test-password" name="password" type="password" autoComplete="current-password" required />
        <button className="primary-action" disabled={busy}>Sign in to test workspace</button>
      </form>}
      {view.google && <><p className="intro">Use your Gmail or Google Workspace account to create a research workspace or return to one you own.</p>
      <section className="account-card" aria-label="Google sign-in">
        <h2>Continue with Google</h2>
        <p>Choose your Google account. On your first visit, you’ll name your workspace.</p>
        <GoogleSignIn key={attempt} onCredential={signIn} />
      </section></>}
      {!view.google && !view.testAdmin && <p className="intro">Sign-in is not configured for this site yet.</p>}
      {busy && <p role="status">Signing you in…</p>}
    </>}
    {account && <>
      <p className="intro">Signed in as <strong>{account.email}</strong></p>
      {account.display_name === null ? <form className="account-card account-form" onSubmit={complete}>
        <label htmlFor="display-name">Your name</label>
        <input id="display-name" name="display_name" autoComplete="name" maxLength={80} required pattern=".*\S.*" />
        <label htmlFor="workspace-name">Workspace name</label>
        <input id="workspace-name" name="workspace_name" placeholder="e.g. Magnolia Research" maxLength={80} required pattern=".*\S.*" />
        <button className="primary-action" disabled={busy}>Create workspace <ArrowRight size={16} aria-hidden="true" /></button>
      </form> : <div className="account-card">
        <h2>Welcome, {account.display_name}</h2>
        {account.workspaces.map(w => <div key={w.workspace_id}>
          <div className="account-membership">
          <LockKeyhole size={18} aria-hidden="true" /><strong>{w.name}</strong><span>{w.role}</span>
          <Link className="underline" href={`/workspace/overview?workspace=${encodeURIComponent(w.workspace_id)}`}>Private runs</Link>
          <Link className="underline" href={`/workspaces/${encodeURIComponent(w.workspace_id)}/reviews`}>Reviews</Link>
          </div>
          <AuthorActions workspace={w.workspace_id} role={w.role} />
        </div>)}
        <AcceptInvite />
        {account.workspaces.length === 0 && <p>You have no active workspace memberships.</p>}
      </div>}
      <button type="button" className="quiet-link" disabled={busy} onClick={() => void submit("logout")}>Sign out</button>
    </>}
    {error && <p className="account-feedback" role="alert">{error}</p>}
    <Link href="/workspace" className="account-demo-link">Explore the public review demo <ArrowRight size={15} aria-hidden="true" /></Link>
  </>;
}
