import path from "node:path";
import type { NextConfig } from "next";

/** Origem da API FastAPI (MVP.md §3). Lida no build — `/api/*` é reescrito para cá (cookies same-origin). */
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
const MOCK = process.env.NEXT_PUBLIC_MOCK === "1";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  {
    key: "Permissions-Policy",
    value:
      "camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), " +
      "publickey-credentials-get=(self), publickey-credentials-create=(self)",
  },
];

const nextConfig: NextConfig = {
  // Permite executar a UI em uma imagem pequena, sem carregar o ambiente de build.
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname),
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  reactStrictMode: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async rewrites() {
    // No modo demo offline (NEXT_PUBLIC_MOCK=1) o cliente usa um backend simulado em memória.
    if (MOCK) return [];
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/:path*` }];
  },
};

export default nextConfig;
