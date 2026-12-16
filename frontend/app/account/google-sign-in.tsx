"use client";

import Script from "next/script";
import { useEffect, useRef, useState } from "react";

type Challenge = { client_id: string; nonce: string };
type GoogleIdentity = {
  accounts: { id: {
    initialize(options: { client_id: string; nonce: string; auto_select: boolean;
      callback: (response: { credential: string }) => void }): void;
    renderButton(element: HTMLElement, options: { theme: string; size: string; text: string }): void;
  } };
};

export function GoogleSignIn({ onCredential }: { onCredential: (value: string) => Promise<void> }) {
  const button = useRef<HTMLDivElement>(null);
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [sdkReady, setSdkReady] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function prepare() {
      try {
        const response = await fetch("/api/v1/auth/google/challenge", {
          method: "POST", cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(typeof body.detail === "string" ? body.detail : "Sign-in is temporarily unavailable.");
        }
        const data: Challenge = await response.json();
        if (!controller.signal.aborted) setChallenge(data);
      } catch (error) {
        if (!controller.signal.aborted) setProblem(error instanceof Error ? error.message : "Please try signing in again.");
      }
    }
    void prepare();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const sdk = (window as Window & { google?: GoogleIdentity }).google?.accounts.id;
    const container = button.current;
    if (!sdkReady || !challenge || !container || !sdk) return;
    let active = true;
    sdk.initialize({ ...challenge, auto_select: false, callback: ({ credential }) => {
      if (active) void onCredential(credential);
    } });
    sdk.renderButton(container, { theme: "outline", size: "large", text: "continue_with" });
    return () => { active = false; container.replaceChildren(); };
  }, [sdkReady, challenge, onCredential]);

  return <>
    {challenge && <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive"
      onReady={() => setSdkReady(true)}
      onError={() => setProblem("The Google sign-in button could not load. Check your connection and try again.")} />}
    <div ref={button} />
    {problem ? <div className="account-feedback"><p role="alert">{problem}</p>
      <button type="button" className="quiet-link" onClick={() => window.location.reload()}>Retry sign-in</button>
    </div> : (!challenge || !sdkReady) && <p role="status">Loading Google sign-in…</p>}
  </>;
}
