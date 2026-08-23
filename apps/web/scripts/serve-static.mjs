#!/usr/bin/env node
// Minimal static file server for local preview of the demo build (Milestone
// 6A-Free) -- no new dependency (no `serve`/`http-server` package), just
// Node's built-in http module. Approximates Cloudflare Pages' own static
// hosting behavior closely enough for local verification: serves
// <path>/index.html for a directory request (this app's next.config.js
// sets trailingSlash: true, which is what produces those files) and a
// plain 404 for anything else, so a direct refresh on "/" behaves the same
// way it will once deployed.
//
//   node scripts/serve-static.mjs [outDir] [port]
import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const targetDir = path.resolve(webRoot, process.argv[2] ?? "out");
const port = Number(process.argv[3] ?? 4173);

const CONTENT_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8",
  ".map": "application/json; charset=utf-8",
};

async function resolveFile(urlPath) {
  const decoded = decodeURIComponent(urlPath.split("?")[0]);
  const safePath = path.normalize(decoded).replace(/^([.][.][/\\])+/, "");
  let filePath = path.join(targetDir, safePath);

  let fileStat = await stat(filePath).catch(() => null);
  if (fileStat?.isDirectory()) {
    filePath = path.join(filePath, "index.html");
    fileStat = await stat(filePath).catch(() => null);
  }
  if (!fileStat) {
    // Static export produces `<route>/index.html` (trailingSlash: true) --
    // requesting "/foo" without the trailing slash still resolves.
    const withIndex = path.join(targetDir, safePath, "index.html");
    fileStat = await stat(withIndex).catch(() => null);
    if (fileStat) filePath = withIndex;
  }
  if (!fileStat || !fileStat.isFile()) return null;
  return filePath;
}

const server = createServer(async (req, res) => {
  const filePath = await resolveFile(req.url ?? "/");
  if (!filePath) {
    res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("404 Not Found");
    return;
  }
  const ext = path.extname(filePath).toLowerCase();
  res.writeHead(200, { "Content-Type": CONTENT_TYPES[ext] ?? "application/octet-stream" });
  res.end(await readFile(filePath));
});

server.listen(port, () => {
  console.log(`Serving ${path.relative(webRoot, targetDir)} at http://localhost:${port}`);
});
