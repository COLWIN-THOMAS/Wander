import type { NextConfig } from "next";

/* Content Security Policy for every page: the browser only loads code, images, video and connections
 * from places listed here, so injected content can't pull in a script or send data elsewhere.
 * - the API (photos, media, live chat) comes from NEXT_PUBLIC_API_URL (localhost:8000 when developing)
 * - map tiles from OpenStreetMap
 * - 'unsafe-inline' scripts: Next.js's own inline bootstrap; the login is in an httpOnly cookie, so even
 *   an injected script couldn't read it. Development adds 'unsafe-eval' and the live-reload socket. */
const dev = process.env.NODE_ENV !== "production";
const apiUrl = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
const apiOrigins = apiUrl ? [apiUrl] : ["http://localhost:8000", "http://127.0.0.1:8000"];
const wsOrigins = apiOrigins.map((o) => o.replace(/^http/, "ws"));
// uploaded photos/videos served from a cloud bucket (MEDIA_PUBLIC_BASE_URL on the API), when set
const mediaOrigin = (process.env.NEXT_PUBLIC_MEDIA_URL ?? "").replace(/\/$/, "");
const mediaSrc = [...apiOrigins, ...(mediaOrigin ? [mediaOrigin] : [])].join(" ");
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: blob: https://tile.openstreetmap.org ${mediaSrc}`,
  `media-src 'self' blob: ${mediaSrc}`,
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigins.join(" ")} ${wsOrigins.join(" ")}${dev ? " ws://localhost:3000 ws://127.0.0.1:3000" : ""}`,
  "worker-src 'self' blob:",
  "frame-src 'none'",
  "frame-ancestors 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  ...(dev ? [] : ["upgrade-insecure-requests"]),
].join("; ");

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          { key: 'Content-Security-Policy', value: csp },
          // Ava's dictation needs the microphone and "food near me" needs location - nothing else
          { key: 'Permissions-Policy', value: 'camera=(), microphone=(self), geolocation=(self), payment=(), usb=()' },
          ...(dev ? [] : [{ key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains; preload' }]),
        ],
      },
      {
        source: '/sw.js',
        headers: [
          { key: 'Content-Type', value: 'application/javascript; charset=utf-8' },
          { key: 'Cache-Control', value: 'no-cache, no-store, must-revalidate' },
          { key: 'Content-Security-Policy', value: "default-src 'self'; script-src 'self'" },
        ],
      },
    ];
  },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
