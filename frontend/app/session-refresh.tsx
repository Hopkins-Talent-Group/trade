"use client";

import { useEffect } from "react";

let accountChannel: BroadcastChannel | null = null;

export function notifyAccessChange() {
  accountChannel?.postMessage("updated");
}

export function SessionRefresh({ validFor }: { validFor?: number }) {
  useEffect(() => {
    const refresh = () => window.location.reload();
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("trade-account");
    accountChannel = channel;
    if (channel) channel.onmessage = refresh;
    const restore = (event: PageTransitionEvent) => { if (event.persisted) refresh(); };
    window.addEventListener("pageshow", restore);
    const timer = validFor === undefined ? undefined : window.setTimeout(refresh, validFor);
    return () => { channel?.close(); accountChannel = null; clearTimeout(timer); window.removeEventListener("pageshow", restore); };
  }, [validFor]);
  return null;
}
