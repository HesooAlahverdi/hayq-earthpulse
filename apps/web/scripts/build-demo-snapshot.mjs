#!/usr/bin/env node
// Builds/refreshes apps/web/public/demo/data/snapshot.json and
// apps/web/public/demo/artifacts/*.png (Milestone 6A-Free) from the
// currently-approved Artsvanik data in the live local full-stack API --
// never from a database dump, .env, or the filesystem directly, so nothing
// unapproved or unsanitized can leak into the frozen snapshot.
//
// Usage (from apps/web, with the local Docker Compose stack running):
//   node scripts/build-demo-snapshot.mjs
//   HAYQ_API_URL=http://localhost:8000 node scripts/build-demo-snapshot.mjs
//
// See docs/deployment/free-cloudflare-pages.md ("Updating the frozen
// snapshot") and scripts/validate-demo-snapshot.mjs, which checks the
// output this script produces.
import { createHash } from "node:crypto";
import { readFile, mkdir, writeFile, readdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const API_URL = process.env.HAYQ_API_URL ?? "http://localhost:8000";
const ARTSVANIK_SLUG = "artsvanik-tailings-storage-facility";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(webRoot, "..", "..");
const derivedRoot = path.join(repoRoot, "data", "derived", "artsvanik");
const outDataDir = path.join(webRoot, "public", "demo", "data");
const outArtifactsDir = path.join(webRoot, "public", "demo", "artifacts");

async function fetchJson(urlPath) {
  const res = await fetch(`${API_URL}${urlPath}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`GET ${urlPath} -> HTTP ${res.status}`);
  }
  return res.json();
}

// Only the fields the frontend (apps/web/components/**) actually reads.
// Everything else -- signed/unsigned raw-asset URLs, provider-internal
// band lists, SCL COG locations -- is intentionally dropped here, not
// merely hidden in the UI. See docs/deployment/free-cloudflare-pages.md.
function sanitizeScene(scene) {
  return { ...scene, asset_names: [] };
}

function sanitizeAssessment(assessment) {
  return { ...assessment, scl_asset_url: null };
}

function sanitizeProcessingParameters(processingParameters) {
  const { target_crs, aoi_pixel_inclusion_rule, source_crs, grid, reflectance_scaling } =
    processingParameters ?? {};
  return { target_crs, aoi_pixel_inclusion_rule, source_crs, grid, reflectance_scaling };
}

function sanitizeRun(run) {
  return { ...run, processing_parameters: sanitizeProcessingParameters(run.processing_parameters) };
}

async function sha256File(filePath) {
  const buffer = await readFile(filePath);
  return createHash("sha256").update(buffer).digest("hex");
}

async function main() {
  console.log(`Fetching approved Artsvanik data from ${API_URL} ...`);

  const sites = await fetchJson("/v1/sites");
  const site = sites.features.find((f) => f.properties.slug === ARTSVANIK_SLUG);
  if (!site) {
    throw new Error(`No site with slug "${ARTSVANIK_SLUG}" found at ${API_URL}/v1/sites`);
  }
  const siteId = site.id;

  const sourcesResponse = await fetchJson(`/v1/sites/${siteId}/sources`);
  const scenesResponse = await fetchJson(`/v1/sites/${siteId}/scenes?limit=100`);
  const qualitySummary = await fetchJson(`/v1/sites/${siteId}/scene-quality-summary`);
  const runsResponse = await fetchJson(`/v1/sites/${siteId}/spectral-comparisons`);
  const completedRun = runsResponse.runs.find((r) => r.status === "completed");
  if (!completedRun) {
    throw new Error(`No completed spectral comparison run found for site ${siteId}`);
  }
  const artifactsResponse = await fetchJson(`/v1/spectral-comparisons/${completedRun.id}/artifacts`);

  console.log(
    `Found: 1 site, ${sourcesResponse.sources.length} sources, ${scenesResponse.scenes.length} scenes, ` +
      `${qualitySummary.assessments.length} quality assessments, 1 spectral comparison run, ` +
      `${artifactsResponse.artifacts.length} artifacts.`
  );

  await mkdir(outArtifactsDir, { recursive: true });
  await mkdir(outDataDir, { recursive: true });

  const derivedDir = path.join(derivedRoot, completedRun.id);
  const derivedFiles = await readdir(derivedDir);
  const derivedFileByType = new Map(derivedFiles.map((f) => [f.replace(/\.png$/, ""), f]));

  const sanitizedArtifacts = [];
  for (const artifact of artifactsResponse.artifacts) {
    const sourceFileName = derivedFileByType.get(artifact.artifact_type);
    if (!sourceFileName) {
      throw new Error(`No derived PNG found for artifact_type "${artifact.artifact_type}" in ${derivedDir}`);
    }
    const sourcePath = path.join(derivedDir, sourceFileName);
    const actualSha256 = await sha256File(sourcePath);
    if (actualSha256 !== artifact.sha256) {
      throw new Error(
        `Checksum mismatch for ${sourceFileName}: API says ${artifact.sha256}, file is ${actualSha256}`
      );
    }

    const destPath = path.join(outArtifactsDir, `${artifact.id}.png`);
    await writeFile(destPath, await readFile(sourcePath));
    sanitizedArtifacts.push(artifact);
    console.log(`  copied ${sourceFileName} -> demo/artifacts/${artifact.id}.png (sha256 verified)`);
  }

  const snapshot = {
    schemaVersion: "1.0.0",
    generatedAt: new Date().toISOString(),
    site,
    sources: sourcesResponse.sources,
    scenes: scenesResponse.scenes.map(sanitizeScene),
    sceneQualitySummary: {
      ...qualitySummary,
      assessments: qualitySummary.assessments.map(sanitizeAssessment),
    },
    spectralComparisonRun: sanitizeRun(completedRun),
    spectralComparisonArtifacts: sanitizedArtifacts,
  };

  const snapshotPath = path.join(outDataDir, "snapshot.json");
  await writeFile(snapshotPath, JSON.stringify(snapshot, null, 2) + "\n");
  console.log(`Wrote ${path.relative(repoRoot, snapshotPath)}`);
  console.log("Done. Run scripts/validate-demo-snapshot.mjs next.");
}

main().catch((err) => {
  console.error("build-demo-snapshot failed:", err.message);
  process.exit(1);
});
