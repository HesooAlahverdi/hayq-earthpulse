import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

// Verifies apps/web/public/demo/{data/snapshot.json,artifacts/*.png} the
// same way scripts/validate-demo-snapshot.mjs does, as an ordinary test so
// it runs with `npm test` / CI rather than only a manual script invocation
// (Milestone 6A-Free requirement: "all 20 images exist and checksums
// match" + "no secret/private path in output").
const demoRoot = path.resolve(import.meta.dirname, "../../public/demo");
const snapshotPath = path.join(demoRoot, "data", "snapshot.json");
const artifactsDir = path.join(demoRoot, "artifacts");
const snapshotRaw = readFileSync(snapshotPath, "utf-8");
const snapshot = JSON.parse(snapshotRaw);

describe("demo snapshot artifacts", () => {
  it("has exactly 20 registered artifact records", () => {
    expect(snapshot.spectralComparisonArtifacts).toHaveLength(20);
  });

  it("has exactly 20 PNG files on disk", () => {
    const files = readdirSync(artifactsDir).filter((f) => f.endsWith(".png"));
    expect(files).toHaveLength(20);
  });

  it("every artifact's PNG exists with a matching sha256 and file size", () => {
    for (const artifact of snapshot.spectralComparisonArtifacts) {
      const filePath = path.join(artifactsDir, `${artifact.id}.png`);
      const fileStat = statSync(filePath);
      expect(fileStat.size).toBe(artifact.file_size_bytes);

      const actualSha256 = createHash("sha256").update(readFileSync(filePath)).digest("hex");
      expect(actualSha256).toBe(artifact.sha256);
    }
  });

  it("contains no database credentials, signed URLs, or local filesystem paths", () => {
    expect(snapshotRaw).not.toMatch(/DATABASE_URL/);
    expect(snapshotRaw).not.toMatch(/POSTGRES_PASSWORD/);
    expect(snapshotRaw).not.toMatch(/localhost:8000/);
    expect(snapshotRaw).not.toMatch(/blob\.core\.windows\.net/);
    expect(snapshotRaw).not.toMatch(/[A-Za-z]:\\{1,2}(Users|Claude)/);
    expect(snapshotRaw).not.toMatch(/\.dump\b/);
    expect(snapshotRaw).not.toMatch(/infrastructure[\\/]backups/);
  });

  it("never embeds a raw provider asset URL (band_asset_urls / scl_asset_url)", () => {
    expect(snapshot.spectralComparisonRun.processing_parameters).not.toHaveProperty("band_asset_urls");
    expect(snapshot.spectralComparisonRun.processing_parameters).not.toHaveProperty(
      "matched_planetary_computer_items"
    );
    for (const assessment of snapshot.sceneQualitySummary.assessments) {
      expect(assessment.scl_asset_url).toBeNull();
    }
  });
});
