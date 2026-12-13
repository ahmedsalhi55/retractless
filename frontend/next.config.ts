import type { NextConfig } from "next";

// The browser talks only to this Next.js server; /api/* is proxied to the FastAPI backend,
// so drafts never go to any third party from the browser.
const apiUrl = process.env.RETRACTLESS_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  experimental: {
    // A check with the AI second check can take minutes; the proxy default is 30 seconds.
    proxyTimeout: 15 * 60 * 1000,
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
