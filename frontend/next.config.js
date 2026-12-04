/** @type {import('next').NextConfig} */
module.exports = {
  reactStrictMode: true,
  async rewrites() {
    const hostedOnVercel = process.env.VERCEL === "1" && process.env.VERCEL_ENV !== "development";
    const backendOrigin = process.env.BACKEND_ORIGIN ||
      (hostedOnVercel ? "https://vitrixlab.pythonanywhere.com" : undefined);
    if (!backendOrigin && process.env.NODE_ENV === "production") {
      throw new Error("Set BACKEND_ORIGIN for a production build outside Vercel.");
    }
    const origin = new URL(backendOrigin || "http://127.0.0.1:8000");
    if (!["https:", "http:"].includes(origin.protocol) || origin.pathname !== "/" ||
        origin.username || origin.password || origin.search || origin.hash ||
        (hostedOnVercel && origin.protocol !== "https:")) {
      throw new Error("BACKEND_ORIGIN must be a bare HTTP(S) origin. Vercel requires HTTPS.");
    }
    const beforeFiles = [
      { source: "/api/v1/:path*", destination: origin.origin + "/api/v1/:path*" },
    ];
    if (backendOrigin) {
      beforeFiles.push({
        source: "/api/market/collection",
        destination: origin.origin + "/api/v1/market/collection",
      });
    }
    return { beforeFiles, afterFiles: [], fallback: [] };
  },
};
