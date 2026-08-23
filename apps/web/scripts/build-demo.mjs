#!/usr/bin/env node
// `npm run build:demo` (Milestone 6A-Free) -- cross-platform wrapper that
// sets the two build-time env vars a static export needs (STATIC_EXPORT for
// next.config.js, NEXT_PUBLIC_DEMO_MODE for lib/demoMode.ts) and then runs
// the ordinary `next build`. A plain shell `VAR=1 next build` doesn't work
// identically on Windows PowerShell/cmd, so this does it in Node instead of
// adding a cross-env dependency.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

const result = spawnSync("npx", ["next", "build"], {
  cwd: webRoot,
  stdio: "inherit",
  shell: process.platform === "win32",
  env: {
    ...process.env,
    STATIC_EXPORT: "1",
    NEXT_PUBLIC_DEMO_MODE: "static",
  },
});

process.exit(result.status ?? 1);
