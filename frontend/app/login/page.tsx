"use client";

import Link from "next/link";
import Script from "next/script";
import { useCallback, useState } from "react";
import { ArrowLeft, ShieldCheck } from "lucide-react";

declare global {
  interface Window {
    google?: {
      accounts: {
        oauth2: {
          initCodeClient: (config: {
            client_id: string;
            scope: string;
            ux_mode: "popup";
            callback: (response: { code?: string; error?: string; error_description?: string }) => void;
          }) => { requestCode: () => void };
        };
      };
    };
  }
}

const clientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;
const apiBase = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export default function LoginPage() {
  const [scriptReady, setScriptReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleGoogleSignIn = useCallback(() => {
    if (!clientId) {
      setError("Google sign-in is not configured yet. Add NEXT_PUBLIC_GOOGLE_CLIENT_ID to frontend/.env.local.");
      return;
    }
    if (!window.google?.accounts.oauth2) {
      setError("Google sign-in is still loading. Please try again in a moment.");
      return;
    }

    setError("");
    const client = window.google.accounts.oauth2.initCodeClient({
      client_id: clientId,
      scope: "openid email profile",
      ux_mode: "popup",
      callback: async (response) => {
        if (response.error || !response.code) {
          setBusy(false);
          setError(response.error_description || "Google sign-in was cancelled or could not be completed.");
          return;
        }

        try {
          const result = await fetch(`${apiBase}/api/v1/auth/google`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify({ code: response.code, redirect_uri: "postmessage" }),
          });
          if (!result.ok) {
            const detail = await result.json().catch(() => null);
            throw new Error(detail?.detail || "The sign-in service could not verify this Google account.");
          }
          window.location.assign("/");
        } catch (cause) {
          setBusy(false);
          setError(cause instanceof Error ? cause.message : "Unable to reach the sign-in service.");
        }
      },
    });
    setBusy(true);
    client.requestCode();
  }, []);

  return (
    <>
      <Script
        src="https://accounts.google.com/gsi/client"
        strategy="afterInteractive"
        onLoad={() => setScriptReady(true)}
        onError={() => setError("Google sign-in could not load. Check your connection and content security policy.")}
      />
      <main className="auth-shell" id="main">
        <section className="auth-card" aria-labelledby="login-title">
          <Link href="/" className="auth-back"><ArrowLeft size={15} aria-hidden="true" /> Back to Trade Analysis</Link>
          <div className="auth-brand">
            <span aria-hidden="true" className="brand-mark"><i /><i /><i /></span>
            <span>Trade Analysis</span>
          </div>
          <div className="auth-eyebrow">Your research workspace</div>
          <h1 id="login-title">Welcome<br /><em>back.</em></h1>
          <p className="auth-copy">Sign in with your Google account to continue to your trading research workspace.</p>
          <button
            className="google-signin"
            type="button"
            onClick={handleGoogleSignIn}
            disabled={busy || !scriptReady}
          >
            <GoogleMark />
            {busy ? "Connecting…" : "Continue with Google"}
          </button>
          {!clientId && <p className="auth-config-note">Add your Google OAuth client ID to enable sign-in.</p>}
          {error && <p className="auth-error" role="alert">{error}</p>}
          <div className="auth-security"><ShieldCheck size={16} aria-hidden="true" /> Google secures your sign-in. Your password is never shared with this app.</div>
          <p className="auth-terms">By continuing, you agree to use this workspace in accordance with your organization’s access policies.</p>
        </section>
        <aside className="auth-aside" aria-label="Workspace principles">
          <div className="auth-aside-kicker"><span className="short-rule" /> Research before execution</div>
          <p>Clear evidence.<br /><em>Deliberate decisions.</em></p>
          <span className="auth-aside-foot">Market research · Risk review · Human approval</span>
        </aside>
      </main>
    </>
  );
}

function GoogleMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 18 18" width="18" height="18">
      <path fill="#4285F4" d="M17.64 9.2c0-.63-.06-1.24-.16-1.82H9v3.44h4.84a4.14 4.14 0 0 1-1.8 2.72v2.23h2.91c1.7-1.57 2.69-3.88 2.69-6.57Z"/>
      <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.23l-2.91-2.23c-.8.54-1.82.86-3.05.86-2.35 0-4.34-1.59-5.05-3.73H.94v2.3A9 9 0 0 0 9 18Z"/>
      <path fill="#FBBC05" d="M3.95 10.67A5.4 5.4 0 0 1 3.67 9c0-.58.1-1.14.28-1.67v-2.3H.94A9 9 0 0 0 0 9c0 1.45.35 2.82.94 4.03l3.01-2.36Z"/>
      <path fill="#EA4335" d="M9 3.6c1.32 0 2.5.45 3.43 1.35l2.58-2.58A8.62 8.62 0 0 0 9 0 9 9 0 0 0 .94 5.03l3.01 2.3C4.66 5.19 6.65 3.6 9 3.6Z"/>
    </svg>
  );
}
