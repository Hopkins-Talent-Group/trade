// Share the trusted API destination between Next.js rewrites and server-side session checks.
export function backendOrigin() {
  const hosted = process.env.VERCEL === "1" && process.env.VERCEL_ENV !== "development";
  const configured = process.env.BACKEND_ORIGIN || (hosted ? "https://vitrixlab.pythonanywhere.com" : undefined);
  if (!configured && process.env.NODE_ENV === "production") {
    throw new Error("Set BACKEND_ORIGIN for a production build outside Vercel.");
  }
  const url = new URL(configured || "http://127.0.0.1:8000");
  if (!["http:", "https:"].includes(url.protocol) || url.pathname !== "/" || url.username || url.password ||
      url.search || url.hash || (hosted && url.protocol !== "https:")) {
    throw new Error("BACKEND_ORIGIN must be a bare HTTP(S) origin. Vercel requires HTTPS.");
  }
  return { origin: url.origin, configured: Boolean(configured) };
}
