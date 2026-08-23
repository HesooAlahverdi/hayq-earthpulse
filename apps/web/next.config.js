// Milestone 6A-Free: `npm run build:demo` (scripts/build-demo.mjs) sets
// STATIC_EXPORT=1 before invoking `next build`, producing a fully static
// ./out directory with no server-side runtime requirement -- deployable to
// Cloudflare Pages free tier. Plain `npm run build`/`next build` (no env
// var) is untouched and keeps producing the standalone server build used
// by Docker Compose / apps/web/Dockerfile. See
// docs/deployment/free-cloudflare-pages.md.
const path = require("path");

const isStaticExport = process.env.STATIC_EXPORT === "1";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  ...(isStaticExport
    ? {
        output: "export",
        // No image optimizer server exists in a static export; every image
        // in this app is already a plain <img>, but this keeps `next/image`
        // safe to use in the future without breaking the static build.
        images: { unoptimized: true },
        // Emits `<route>/index.html` for every route so a direct refresh or
        // deep link resolves correctly on a static host with no
        // server-side rewrite rules.
        trailingSlash: true,
      }
    : { output: "standalone" }),
  webpack(config) {
    if (isStaticExport) {
      // Swap the full-stack API client out for a stub that is never
      // actually called (lib/api.ts only selects it when
      // NEXT_PUBLIC_DEMO_MODE !== "static") -- this keeps the real
      // module's "http://localhost:8000" default and fetch calls out of
      // the static bundle entirely, rather than relying on the minifier to
      // dead-code-eliminate an unconditionally-imported module. See
      // lib/providers/apiDataProvider.demo-stub.ts.
      config.resolve.alias[path.resolve(__dirname, "lib/providers/apiDataProvider.ts")] =
        path.resolve(__dirname, "lib/providers/apiDataProvider.demo-stub.ts");
    }
    return config;
  },
};

module.exports = nextConfig;
