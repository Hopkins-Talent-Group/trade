/** @type {import('next').NextConfig} */
module.exports = {
  reactStrictMode: true,
  async rewrites() {
    const { backendOrigin } = await import("./lib/backend-origin.mjs");
    const { origin, configured } = backendOrigin();
    const beforeFiles = [
      { source: "/api/v1/:path*", destination: origin + "/api/v1/:path*" },
    ];
    if (configured) {
      beforeFiles.push({
        source: "/api/market/collection",
        destination: origin + "/api/v1/market/collection",
      });
    }
    return { beforeFiles, afterFiles: [], fallback: [] };
  },
};
