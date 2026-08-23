#!/usr/bin/env node
// Pre-deployment security scanner (Milestone 6A-Free) -- fails the build if
// the static output directory (default ./out, from `npm run build:demo`)
// contains anything from the excluded-content list in
// docs/deployment/free-cloudflare-pages.md: credentials, signed URLs,
// infrastructure paths, local filesystem paths, restricted archives, or
// known secret token shapes.
//
//   node scripts/security-scan-static-output.mjs [outDir]
import { readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const targetDir = path.resolve(webRoot, process.argv[2] ?? "out");

// Extensions that must never exist in the public output at all, regardless
// of content -- a stray backup/dump/env/key file being *present* is itself
// the problem.
const FORBIDDEN_EXTENSIONS = new Set([".dump", ".sql", ".env", ".pem", ".key", ".bak"]);

// Only scan text-ish files for forbidden content; skip binary assets
// (PNG/ICO/etc.) where a byte sequence could coincidentally match text.
const SCANNABLE_EXTENSIONS = new Set([
  ".html",
  ".js",
  ".mjs",
  ".cjs",
  ".css",
  ".json",
  ".txt",
  ".xml",
  ".map",
]);

// [label, pattern] -- see task requirement 13 / docs/deployment/free-cloudflare-pages.md.
const FORBIDDEN_PATTERNS = [
  ["DATABASE_URL", /DATABASE_URL\s*[:=]/],
  ["POSTGRES_PASSWORD", /POSTGRES_PASSWORD/],
  ["localhost:8000 (API base URL)", /localhost:8000/],
  ["localhost:5432 (DB port)", /localhost:5432/],
  ["signed query parameter (SAS/AWS-style)", /[?&](sig|se|st|sv|sp|sr)=[^&"'\s]/],
  ["signed query parameter (AWS SigV4)", /X-Amz-(Signature|Credential|Security-Token)=/],
  ["raw provider blob storage host", /blob\.core\.windows\.net/],
  ["infrastructure backups path", /infrastructure[\\/]backups/],
  [
    "archived restricted source file (non-README)",
    /docs[\\/]research[\\/]archive[\\/](?!README\.md)/,
  ],
  ["Windows absolute path (C:\\Users)", /[A-Za-z]:\\{1,2}Users[\\/]/],
  ["Windows absolute path (repo checkout)", /[A-Za-z]:\\{1,2}Claude[\\/]/],
  ["AWS access key", /AKIA[0-9A-Z]{16}/],
  ["generic API secret token", /\bsk-[A-Za-z0-9]{20,}\b/],
  ["PEM private key", /-----BEGIN [A-Z ]*PRIVATE KEY-----/],
  ["bearer token", /Bearer [A-Za-z0-9\-_.]{20,}/],
];

async function walk(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walk(fullPath)));
    } else {
      files.push(fullPath);
    }
  }
  return files;
}

async function main() {
  const dirStat = await stat(targetDir).catch(() => null);
  if (!dirStat || !dirStat.isDirectory()) {
    console.error(`security-scan: target directory not found: ${targetDir}`);
    console.error(`Run "npm run build:demo" first (or pass a directory: node scripts/security-scan-static-output.mjs <dir>).`);
    process.exit(1);
  }

  const files = await walk(targetDir);
  const violations = [];

  for (const filePath of files) {
    const relPath = path.relative(webRoot, filePath);
    const ext = path.extname(filePath).toLowerCase();

    if (FORBIDDEN_EXTENSIONS.has(ext)) {
      violations.push(`${relPath}: forbidden file present (extension "${ext}")`);
      continue;
    }
    if (!SCANNABLE_EXTENSIONS.has(ext)) continue;

    const content = await readFile(filePath, "utf-8").catch(() => "");
    for (const [label, pattern] of FORBIDDEN_PATTERNS) {
      const match = content.match(pattern);
      if (match) {
        violations.push(`${relPath}: ${label} -- matched "${match[0]}"`);
      }
    }
  }

  console.log(`security-scan: checked ${files.length} file(s) under ${path.relative(webRoot, targetDir)}`);
  if (violations.length === 0) {
    console.log("security-scan: PASS -- no forbidden content found.");
    return;
  }

  console.error(`security-scan: FAIL -- ${violations.length} violation(s):`);
  for (const v of violations) console.error(`  - ${v}`);
  process.exit(1);
}

main().catch((err) => {
  console.error("security-scan crashed:", err);
  process.exit(1);
});
