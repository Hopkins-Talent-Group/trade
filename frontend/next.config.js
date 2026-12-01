/** @type {import('next').NextConfig} */
module.exports = {
  reactStrictMode: true,
  async rewrites() {
    const configured = process.env.BACKEND_ORIGIN;
    if (!configured && (process.env.NODE_ENV === "production" || process.env.VERCEL)) {
      throw new Error("Set BACKEND_ORIGIN before building the hosted frontend.");
    }
    const origin = new URL(configured || "http://127.0.0.1:8000");
    if (!["https:", "http:"].includes(origin.protocol) || origin.pathname !== "/" ||
        origin.username || origin.password || origin.search || origin.hash ||
        (process.env.VERCEL && origin.protocol !== "https:")) {
      throw new Error("BACKEND_ORIGIN must be a bare HTTP(S) origin. Vercel requires HTTPS.");
    }
    const beforeFiles = [
      { source: "/api/v1/:path*", destination: origin.origin + "/api/v1/:path*" },
    ];
    if (configured) {
      beforeFiles.push({
        source: "/api/market/collection",
        destination: origin.origin + "/api/v1/market/collection",
      });
    }
    return { beforeFiles, afterFiles: [], fallback: [] };
  },
};
