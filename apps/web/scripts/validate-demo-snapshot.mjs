#!/usr/bin/env node
// Validates apps/web/public/demo/data/snapshot.json and its registered PNGs
// (Milestone 6A-Free) against the shape documented in scripts/snapshot.schema.json.
// Run after scripts/build-demo-snapshot.mjs and before every demo deploy.
//
//   node scripts/validate-demo-snapshot.mjs
import { createHash } from "node:crypto";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const snapshotPath = path.join(webRoot, "public", "demo", "data", "snapshot.json");
const artifactsDir = path.join(webRoot, "public", "demo", "artifacts");

// Registered artifact types (Milestone 5C-2's `_write_previews`): the only
// filenames StaticSnapshotDataProvider / SatelliteComparisonTab ever
// resolve. See apps/web/lib/spectralComparison.ts.
const REGISTERED_ARTIFACT_TYPES = new Set([
  "before_rgb",
  "after_rgb",
  "before_false_color",
  "after_false_color",
  "valid_pixel_mask",
  ...["ndvi", "ndwi", "mndwi", "ndmi", "nbr"].flatMap((index) => [
    `index_${index}_before`,
    `index_${index}_after`,
    `index_${index}_difference`,
  ]),
]);

// Patterns that must never appear anywhere in the snapshot JSON, mirroring
// scripts/security-scan-static-output.mjs's forbidden list (Milestone
// 6A-Free requirement 3: excluded content).
const FORBIDDEN_SUBSTRING_PATTERNS = [
  /DATABASE_URL/,
  /POSTGRES_PASSWORD/,
  /localhost:8000/,
  /localhost:5432/,
  /blob\.core\.windows\.net/, // raw provider asset host -- must never be embedded
  /[A-Za-z]:\\\\?(Users|Claude)/, // Windows absolute local paths
  /\.dump\b/,
  /infrastructure[\\/]backups/,
  // Archived source files, not the allowed README.md pointer (see
  // docs/research/archive/README.md and the repo .gitignore).
  /docs[\\/]research[\\/]archive[\\/](?!README\.md)/,
];

const errors = [];
function fail(message) {
  errors.push(message);
}

async function main() {
  const raw = await readFile(snapshotPath, "utf-8").catch(() => null);
  if (raw === null) {
    fail(`snapshot.json not found at ${snapshotPath}`);
    report();
    return;
  }

  for (const pattern of FORBIDDEN_SUBSTRING_PATTERNS) {
    if (pattern.test(raw)) {
      fail(`Forbidden pattern ${pattern} found in snapshot.json`);
    }
  }

  let snapshot;
  try {
    snapshot = JSON.parse(raw);
  } catch (err) {
    fail(`snapshot.json is not valid JSON: ${err.message}`);
    report();
    return;
  }

  for (const key of [
    "schemaVersion",
    "generatedAt",
    "site",
    "sources",
    "scenes",
    "sceneQualitySummary",
    "spectralComparisonRun",
    "spectralComparisonArtifacts",
  ]) {
    if (!(key in snapshot)) fail(`Missing top-level key "${key}"`);
  }
  if (errors.length > 0) {
    report();
    return;
  }

  // --- site -----------------------------------------------------------
  if (snapshot.site?.type !== "Feature") fail("site.type must be \"Feature\"");
  if (!snapshot.site?.properties?.slug) fail("site.properties.slug is required");
  if (snapshot.site?.properties?.data_quality !== "provisional") {
    fail(`site.properties.data_quality must be "provisional", got ${snapshot.site?.properties?.data_quality}`);
  }

  // --- sources: exactly 2, with public URLs ----------------------------
  if (!Array.isArray(snapshot.sources) || snapshot.sources.length !== 2) {
    fail(`sources must have exactly 2 entries, got ${snapshot.sources?.length}`);
  } else {
    for (const source of snapshot.sources) {
      const url = source?.data_source?.source_url;
      if (!url || !/^https?:\/\//.test(url)) {
        fail(`source ${source?.data_source?.id} has a missing/non-public source_url: ${url}`);
      }
    }
  }

  // --- scenes: exactly 14, no provider-internal asset lists ------------
  if (!Array.isArray(snapshot.scenes) || snapshot.scenes.length !== 14) {
    fail(`scenes must have exactly 14 entries, got ${snapshot.scenes?.length}`);
  } else {
    for (const scene of snapshot.scenes) {
      if (Array.isArray(scene.asset_names) && scene.asset_names.length > 0) {
        fail(`scene ${scene.id} still has a non-empty asset_names (should be stripped)`);
      }
    }
  }

  // --- quality assessments: exactly 3, no raw asset URLs ---------------
  const assessments = snapshot.sceneQualitySummary?.assessments;
  if (!Array.isArray(assessments) || assessments.length !== 3) {
    fail(`sceneQualitySummary.assessments must have exactly 3 entries, got ${assessments?.length}`);
  } else {
    for (const assessment of assessments) {
      if (assessment.scl_asset_url) {
        fail(`assessment ${assessment.id} still has a non-null scl_asset_url (should be stripped)`);
      }
    }
  }

  // --- spectral comparison run: exactly 1, completed, sanitized params -
  const run = snapshot.spectralComparisonRun;
  if (!run || run.status !== "completed") {
    fail(`spectralComparisonRun must be a single completed run, got status=${run?.status}`);
  } else {
    const forbiddenKeys = ["band_asset_urls", "matched_planetary_computer_items"];
    for (const key of forbiddenKeys) {
      if (run.processing_parameters && key in run.processing_parameters) {
        fail(`spectralComparisonRun.processing_parameters still has forbidden key "${key}"`);
      }
    }
  }

  // --- artifacts: exactly 20, registered types, verified PNGs ----------
  const artifacts = snapshot.spectralComparisonArtifacts;
  if (!Array.isArray(artifacts) || artifacts.length !== 20) {
    fail(`spectralComparisonArtifacts must have exactly 20 entries, got ${artifacts?.length}`);
  } else {
    const seenTypes = new Set();
    for (const artifact of artifacts) {
      if (!REGISTERED_ARTIFACT_TYPES.has(artifact.artifact_type)) {
        fail(`artifact ${artifact.id} has an unregistered artifact_type "${artifact.artifact_type}"`);
      }
      if (seenTypes.has(artifact.artifact_type)) {
        fail(`duplicate artifact_type "${artifact.artifact_type}"`);
      }
      seenTypes.add(artifact.artifact_type);

      if (artifact.media_type !== "image/png") {
        fail(`artifact ${artifact.id} has media_type "${artifact.media_type}", expected "image/png"`);
      }
      if (!/^[0-9a-f]{64}$/.test(artifact.sha256 ?? "")) {
        fail(`artifact ${artifact.id} has a malformed sha256`);
      }

      const filePath = path.join(artifactsDir, `${artifact.id}.png`);
      const fileStat = await stat(filePath).catch(() => null);
      if (!fileStat) {
        fail(`missing PNG for artifact ${artifact.id} at ${path.relative(webRoot, filePath)}`);
        continue;
      }
      if (fileStat.size !== artifact.file_size_bytes) {
        fail(
          `artifact ${artifact.id}: file_size_bytes=${artifact.file_size_bytes} but actual file is ${fileStat.size} bytes`
        );
      }
      const actualSha256 = createHash("sha256").update(await readFile(filePath)).digest("hex");
      if (actualSha256 !== artifact.sha256) {
        fail(`artifact ${artifact.id}: sha256 mismatch (expected ${artifact.sha256}, got ${actualSha256})`);
      }
    }
    if (REGISTERED_ARTIFACT_TYPES.size !== seenTypes.size) {
      fail(
        `expected all ${REGISTERED_ARTIFACT_TYPES.size} registered artifact types to be present, found ${seenTypes.size}`
      );
    }
  }

  report();
}

function report() {
  if (errors.length === 0) {
    console.log("validate-demo-snapshot: PASS -- snapshot.json and all 20 artifacts verified.");
    return;
  }
  console.error(`validate-demo-snapshot: FAIL -- ${errors.length} problem(s):`);
  for (const message of errors) console.error(`  - ${message}`);
  process.exit(1);
}

main().catch((err) => {
  console.error("validate-demo-snapshot crashed:", err);
  process.exit(1);
});
