# Exploratory spectral comparison (Milestones 5C-1 and 5C-2)

Compares a fixed, caller-specified before/after pair of already-catalogued
Sentinel-2 L2A scenes over a site's *search* AOI: reads only windowed COG
data for B02/B03/B04/B08/B11/B12/SCL, resamples every band onto one
identical analysis grid, applies reflectance scaling resolved from product
metadata, masks cloud/shadow/cirrus/snow-ice via SCL, computes NDVI/NDWI/
MNDWI/NDMI/NBR, and reports **descriptive statistics only**.

**This is not an environmental, pollution, stability, leakage, or safety
analysis.** No code path in this milestone computes or implies one. Every
before/after difference is reported only as `app.services.spectral.
statistics.DIFFERENCE_LABEL`: *"observed spectral differences within the
exploratory search AOI"* — never contamination, leakage, vegetation
damage, water expansion, tailings movement, anomaly, or risk.

Milestone 5C-1 shipped the schema and pipeline and ran exactly one live
dry-run over Artsvanik's fixed before/after pair. Nothing was persisted in
that milestone.

**Milestone 5C-2** persists and publishes exactly that one reviewed
comparison, in the local dashboard only, and adds nothing beyond it: no
second scene pair, no additional site. See "Persistence and publication"
below.

## Persistence and publication (Milestone 5C-2)

`app/services/spectral/publish.py#publish_reviewed_comparison` is a
two-step, human-review-gated publication, not an automated pipeline:

1. **Reproduce and validate, before persisting anything.** A dry run
   reproduces the comparison and is compared
   (`validate_against_expected`, full precision, `1e-6` tolerance) against
   `ExpectedComparisonValues` — the human-reviewed, approved figures from
   Milestone 5C-1's corrected dry run. Any drift stops here; nothing is
   written to the database or disk.
2. **Persist and publish.** Only if reproduction matched does a real run
   persist the `spectral_comparison_runs` row (get-or-create on its
   existing unique constraint) and copy its generated preview PNGs into
   `data/derived/<site_dir_name>/<comparison_run_id>/`, registering one
   `spectral_comparison_artifacts` row per file (also get-or-create, on
   `(comparison_run_id, artifact_type)`).

Both steps are idempotent by construction: running the whole publication
twice reuses the same run row (same UUID) and the same artifact rows
(same UUIDs, same checksums, same files overwritten with byte-identical
content) — never a duplicate run, artifact row, or file. Verified live:
running `python -m app.cli.publish_artsvanik_spectral_comparison` twice in
a row produced identical `comparison_run_id`, identical artifact IDs, and
identical SHA-256 checksums both times.

The dedicated, explicitly-authorized CLI —
`apps/api/app/cli/publish_artsvanik_spectral_comparison.py`, mirroring
Milestone 4B-2's `import_artsvanik.py` one-off-script convention — hardcodes
the approved scene pair and the approved figures; it accepts no
alternate scene pair.

### Durable artifact storage and path safety

Previews are copied out of the pipeline's temporary working directory into
a **durable** location: `Settings.derived_data_root` (env
`DERIVED_DATA_ROOT`, default `data/derived`), bind-mounted in
`docker-compose.yml` (`./data/derived:/app/data/derived`) so files survive
container recreation. Never stored there: raw full satellite bands, signed
provider URLs/tokens, or complete SAFE products -- only this pipeline's own
generated preview PNGs.

`app/services/spectral/artifact_paths.py#resolve_artifact_path` is the
single place a stored `relative_path` is ever turned into a real
filesystem path: it rejects an absolute path or any `..` component
outright, then re-checks that the resolved, symlink-collapsed path is
still under the configured root before any file is touched. The
`GET /v1/spectral-artifacts/{id}/content` endpoint is the only place this
runs at request time, and it only ever resolves a path that came from an
existing `spectral_comparison_artifacts` row — there is no way to request
a file by path, only by an artifact UUID that must already be registered.

### Schema addition: `spectral_comparison_artifacts`

One row per generated preview file for one comparison run:
`comparison_run_id` (FK), `artifact_type` (e.g. `"before_rgb"`,
`"index_ndvi_difference"`), `relative_path`, `media_type`, `sha256`,
`width`, `height`, `file_size_bytes`, `created_at`. Unique on
`(comparison_run_id, artifact_type)`.

Migration: `apps/api/alembic/versions/0006_spectral_artifacts.py`
(revision `0006_spectral_artifacts`, revises
`0005_spectral_comparison_runs`) — its revision id is deliberately ≤32
characters, since `alembic_version.version_num` is `varchar(32)` in this
project's schema.

### API

```
GET /v1/sites/{site_id}/spectral-comparisons
GET /v1/spectral-comparisons/{run_id}
GET /v1/spectral-comparisons/{run_id}/artifacts
GET /v1/spectral-artifacts/{artifact_id}/content
```

The first three return JSON (full `result_summary`, descriptive
statistics only). The content endpoint streams the actual PNG bytes with
the artifact's own `media_type` and a long-lived, immutable
`Cache-Control` (artifacts are content-addressed by checksum and never
mutated except by a full, byte-identical deterministic re-run).
`SpectralComparisonArtifactRead` never includes a raw `relative_path` —
clients only ever get bytes through the content endpoint, never a
filesystem path to reconstruct themselves.

### Frontend

`components/ExploratorySpectralComparison.tsx`, wired into `Dashboard.tsx`
below "Satellite observations": a view selector (RGB / false color /
NDVI / NDWI / MNDWI / NDMI / NBR), a before/after reveal slider (native
range input driving a CSS `clip-path`), a difference preview for the
selected index, a compact descriptive-statistics table, AOI/resolution/
byte/algorithm metadata, the scientific-limitations list, and the three
required disclaimer sentences verbatim
(`lib/spectralComparison.ts#OBSERVED_DIFFERENCE_WORDING` /
`AOI_NOT_BOUNDARY_WORDING` / `NO_CONCLUSION_WORDING`). Never a verdict
label ("anomaly detected", "pollution detected", "safe"/"unsafe",
"stable"/"unstable", "high risk"/"low risk") anywhere in the section.

## The fixed scene pair

| Role | Copernicus item ID | Relative orbit |
|---|---|---|
| Before | `S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207` | R135 |
| After | `S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644` | R135 |
| Optional control (same-day, cross-platform, **never primary**) | `S2B_MSIL2A_20260726T073619_N0512_R092_T38SPJ_20260726T095434` | R092 |

`run_spectral_comparison` (`app/services/spectral/comparison.py`) rejects,
before any network call:

- a before/after pair whose `satellite_scenes.relative_orbit` values
  differ (`SpectralComparisonError`, "same relative orbit" required), and
- a `--control-item-id` that resolves to the same scene as `--before-item-id`
  or `--after-item-id`.

The control scene above is a *different* relative orbit (R092 vs. R135),
so the orbit check alone would already catch it if ever passed as
before/after by mistake; the identity check catches it even if a future
control scene happened to share an orbit.

## Windowed COG reads — reused, not reinvented

`app/services/quality/tiff_reader.py` (Milestone 5B-1's minimal,
from-scratch, windowed GeoTIFF reader) is reused as-is for the header/IFD
parsing, tile-window computation, and tile decompression. Two real-world
findings from live verification against this milestone's data required
generalizing it (backward-compatible — every 5B-1/5B-2 test still passes
unmodified):

1. **16-bit samples.** Reflectance bands are wider than SCL's 8-bit
   classes, so `bits_per_sample` support was extended beyond 8.
2. **15-bit *bit-packed* samples.** Real Sentinel-2 L2A COGs on Microsoft
   Planetary Computer declare `BitsPerSample=15` (Sentinel-2's native
   radiometric resolution) for reflectance bands, with samples packed
   MSB-first and *not* byte-aligned — each tile row is independently
   padded to a byte boundary, per TIFF 6.0. `read_window` now decodes any
   `bits_per_sample` from 1–32 via generic bit unpacking
   (`np.unpackbits`), falling back to a faster byte-aligned path only for
   8/16-bit rasters. This was found and fixed during the live dry-run in
   this milestone — see `tests/test_tiff_reader.py`'s 15-bit tests.

Horizontal-differencing prediction (TIFF predictor 2) is generalized the
same way: differencing/undifferencing operates on decoded integer sample
values modulo `2**bits_per_sample`, independent of how those samples were
packed into bytes.

Each Copernicus scene is matched to its Planetary Computer counterpart via
the **exact same** unambiguous-match rule as Milestone 5B-1
(`app/services/quality/matching.py`, reused unmodified): acquisition
datetime, MGRS tile, platform, and spatial intersection must all agree,
with zero or multiple satisfying candidates rejected outright rather than
guessed.

## One identical analysis grid

`app/services/spectral/grid.py#build_analysis_grid` builds a single
north-up pixel grid, in the local UTM zone (meters), covering the
`buffer_km` search AOI's bounding box, snapped outward to whole
`resolution_m` steps. Every band from every date is resampled onto this
*one* grid instance before any index is computed — grid identity between
dates is structural (one object, reused), not a runtime check.

`resample_window_to_grid` reprojects/resamples generically: for every
output pixel, its grid-CRS center is transformed (via `pyproj`) into the
source band's own CRS, then inverted through that band's own affine
transform to fractional source-pixel coordinates. This handles Sentinel-2's
differing native resolutions (10 m for B02/B03/B04/B08, 20 m for B11/B12/
SCL) and would transparently handle a genuine cross-CRS case too, though
this milestone's fixed pair shares one UTM zone (EPSG:32638).

- **SCL: nearest-neighbor.** Categorical class values must never be
  blended.
- **Reflectance bands: bilinear.** A bilinear output pixel is valid only
  if *every contributing source pixel with nonzero weight* is in-bounds
  and not nodata — a corner with exactly zero weight (the common case at
  an exact grid/source alignment, e.g. a raster's own last row/column) is
  exempted, since it contributes nothing to the interpolated value. No
  nodata pixel ever silently blends into a seemingly-valid value.
- **Nodata**: the source's own `GDAL_NODATA` tag if present, else `0.0`
  (the documented Sentinel-2/Planetary Computer convention).

`processing_parameters` on every report/row records source CRS, target
CRS, grid extent, width/height, and the resampling method used per band.

## Circular AOI masking — the square grid is not the AOI

**This was a real validation bug in the first version of this milestone,
caught before persistence.** The 20 m analysis grid is a *square* bounding
box around the 5 km circular search AOI (501×501 = 251,001 pixels for the
Artsvanik live run) — snapped outward so the circle is fully contained.
The first implementation computed every statistic over that whole square,
which silently included the grid's four corners and everything else
outside the actual circle: a circle only covers `π/4 ≈ 78.5%` of its
bounding square's area, so the square-grid figure overstated the true
sample size and pulled RGB/false-color stretch ranges from irrelevant
surrounding terrain.

The fix, `app/services/spectral/grid.py#rasterize_aoi_mask`: rasterizes
the *actual* circular AOI polygon onto the square grid using
`AOI_PIXEL_INCLUSION_RULE = "pixel_center_within_aoi_polygon"` (the same
pixel-center-in-polygon test Milestone 5B-1 uses via `shapely.contains_xy`
— recorded verbatim in `processing_parameters.aoi_pixel_inclusion_rule` on
every report/row). This mask is computed **once** from the shared grid and
reused identically for both dates — never recomputed per date, so neither
date can drift onto a different AOI shape.

```
final_valid_mask = circular_AOI_mask AND valid_before_SCL AND valid_after_SCL AND valid_reflectance_data
```

is applied in `app/services/spectral/comparison.py#_read_scene` before
anything downstream ever sees a date's `valid_mask` — every statistic,
every index computation, the effect-size calculation, and every difference
image use this same AOI-restricted mask. A pixel outside the circle is
never included in a count, a percentile stretch, or a rendered "valid"
color; it is `nan` (excluded), never a fabricated valid zero.

**Reconciliation with Milestone 5B-1's 196,261-pixel AOI figure.** The
live re-run's `circular_aoi_pixel_count` is **196,261 pixels — an exact
match** to the SCL quality assessment's AOI pixel count for the same site,
buffer, and resolution. Both pipelines rasterize the identical AOI
geometry (`app.core.geometry_utils.build_circular_aoi`) at the same 20 m
resolution using the same pixel-center-in-polygon rule, so an exact match
is the expected, not a forced, outcome; a small discrepancy (a handful of
pixels) would not have been artificially corrected to match, and would
most likely have come from **grid origin/alignment** — this milestone's
grid is snapped to whole 20 m steps in UTM coordinates, independent of any
specific raster's own pixel grid, whereas the quality assessment rasterizes
directly against the matched Planetary Computer SCL asset's own native
pixel grid/origin. **CRS transformation**, **pixel-center-vs-all-touched**,
**resolution**, and **AOI construction** were all ruled out as candidate
explanations because this milestone deliberately keeps every one of them
identical to Milestone 5B-1's own choices.

`valid_pixel_stats` on every report distinguishes all three counts
explicitly, so a square-grid count can never again be mistaken for an
AOI-restricted one:

| Field | Meaning |
|---|---|
| `square_grid_pixel_count` | The full 501×501 bounding square — **not** a statistic anywhere. |
| `circular_aoi_pixel_count` | The actual 5 km circle rasterized onto that square. |
| `before_valid_count` / `after_valid_count` | `circular_aoi_pixel_count` further restricted by that date's own SCL/reflectance validity. |
| `intersection_valid_count` | Valid in *both* dates — the set used for every difference image. |

## Reflectance scaling — from metadata, never hard-coded

`app/services/spectral/reflectance.py#resolve_reflectance_scaling` always
prefers explicit product metadata over any assumption:

1. The matched asset's own STAC `raster:bands[0].scale`/`.offset`, if
   present.
2. The item's own `raster:bands[0].scale`/`.offset`, if the asset didn't
   carry one.
3. Only if neither is present: the documented ESA baseline rule, keyed off
   the product's own `s2:processing_baseline` (never assumed constant) —
   processing baseline ≥ 04.00 (introduced 2022-01-25) applies
   `BOA_ADD_OFFSET = -1000` on top of the long-standing ×10000
   quantification (`reflectance = (DN − 1000) / 10000`); older baselines
   use `reflectance = DN / 10000`.

The live dry-run's Planetary Computer items carried no `raster:bands`
metadata, so scaling was resolved via the baseline rule
(`s2:processing_baseline "05.12"` → `source: "baseline_derived_offset"`),
recorded per-band, per-date in `processing_parameters.reflectance_scaling`.

## Masking

`app/services/spectral/masking.py#build_scl_exclusion_mask` excludes SCL
classes 0 (no data), 1 (saturated/defective), 3 (cloud shadow), 8/9
(medium/high cloud), 10 (cirrus), and 11 (snow/ice) — the same class
definitions Milestone 5B-1 uses for its obstruction fractions. A pixel is
analysis-valid only if it is inside the circular AOI (see above), isn't
excluded by SCL, *and* every reflectance band resampled a valid
(non-nodata, in-bounds) value there.

## Indices — plain formulas, safe division

`app/services/spectral/indices.py`:

| Index | Formula |
|---|---|
| NDVI | `(B08 − B04) / (B08 + B04)` |
| NDWI | `(B03 − B08) / (B03 + B08)` |
| MNDWI | `(B03 − B11) / (B03 + B11)` |
| NDMI | `(B08 − B11) / (B08 + B11)` |
| NBR | `(B08 − B12) / (B08 + B12)` |

`safe_normalized_difference` returns `nan` (never a divide warning, never
a silent `inf`) wherever the denominator is exactly zero or the input
pixel isn't valid; the denominator-zero pixel count is reported separately
per index/date. `validate_index_range` confirms every valid pixel falls
within `[-1, 1]` (a formula/masking bug check, not a "fix" — out-of-range
pixels are counted and reported, never clipped).

## Statistics — descriptive only

`app/services/spectral/statistics.py` computes, per index, per date: valid
pixel count, median, mean, standard deviation, and the 5th/25th/75th/95th
percentiles. `compare_before_after` additionally reports the before/after
median difference and a **robust effect size** — a median-absolute-
deviation analogue of Cohen's d, `(median_after − median_before) /
(1.4826 × mean(MAD_before, MAD_after))` — `None` whenever either date's
pooled scale is zero (a degenerate, not-meaningful comparison). This is
exploratory only, not a statistical significance test, and every result is
labeled with `DIFFERENCE_LABEL`, never a stronger claim.

## Previews — temporary, captioned, identically stretched

`app/services/spectral/preview.py` is a from-scratch PNG writer (`struct`
+ `zlib` + `numpy`, no PIL/Pillow/matplotlib — consistent with this
project's minimal-dependency raster tooling) producing, per dry run:

- `before_rgb` / `after_rgb` — true color (B04/B03/B02), one shared
  percentile stretch computed from *both* dates combined.
- `before_false_color` / `after_false_color` — NIR-R-G (B08/B04/B03), same
  shared-stretch treatment.
- `index_<name>_before` / `_after` — a blue–white–red diverging colormap,
  symmetric range shared between the before/after pair of each index.
- `index_<name>_difference` — after minus before, over the pixels valid in
  *both* dates, its own symmetric range.
- `valid_pixel_mask` — binary, pixels valid in both dates (the set used
  for the difference panels).

Every panel gets a word-wrapped caption bar: title, acquisition date(s), a
scale bar (real pixel length derived from the panel's own resolution), a
north arrow (valid because every raster this pipeline reads uses a
north-up affine transform — rotated/sheared transforms are rejected
outright by `AffineTransform`), source attribution, the AOI disclaimer,
and "EXPLORATORY - NOT VALIDATED." — so an exported image never circulates
without that context.

**Every panel is RGBA, centrally, in one place**
(`app/services/spectral/comparison.py#_write_previews`'s `_save` helper
calls `app.services.spectral.preview.apply_aoi_overlay` on every image
before it is composed/written — a panel added later cannot skip this):
pixels outside the actual circular AOI are both dimmed (still visible as
surrounding context) and made fully transparent (`alpha=0` — never
rendered as if they were ordinary, valid, zero-valued data), and the AOI's
real boundary is drawn as an always-opaque yellow outline ring on top of
everything else, so the true AOI extent is legible even where internal
cloud/nodata masking also darkens pixels *inside* the circle. RGB/
false-color percentile stretches are computed only from AOI-and-cloud-
valid pixels (never the square grid's corners or any other excluded
pixel), so a stretch range can no longer be pulled toward irrelevant
surrounding terrain.

**Previews always go to a temporary, non-production directory** — the CLI
defaults to a fresh `tempfile.mkdtemp(prefix="hayq_spectral_")` unless
`--output-dir` is given — and are written regardless of `--dry-run` (they
never touch the database either way).

## Schema

`spectral_comparison_runs` — one row per `(monitoring_site_id,
before_scene_id, after_scene_id, aoi_label, algorithm_version)`. **Never
written for a `--dry-run` invocation.** `aoi_geometry`/`aoi_label` restate,
on every row, that this is the same kind of search-only AOI introduced in
Milestone 5A — not a facility boundary, impact zone, or risk zone.
`result_summary` holds descriptive statistics only, in the shape produced
by `app/services/spectral/statistics.py`.

Migration: `apps/api/alembic/versions/0005_spectral_comparison_runs.py`
(revision `0005_spectral_comparison_runs`, revises
`0004_scene_quality_assessments`). A timestamped `pg_dump` backup
(`infrastructure/backups/`) was taken immediately before applying it.

## Token redaction

Identical guarantee to Milestone 5B-1: Planetary Computer's SAS-signed URL
is used only in memory to make range requests;
`app/services/quality/url_redaction.py#strip_query` (reused unmodified)
strips the entire query string before anything is logged, returned, or
written to `processing_parameters.band_asset_urls` /
`scene_quality_assessments.scl_asset_url`-style fields.

## Independent validation

Two independent checks, run outside this project's own code, against the
same real Artsvanik data used by the live dry-run:

**15-bit decoder vs. rasterio/GDAL.** A throwaway `rasterio`+GDAL virtual
environment (never added to `requirements.txt`, discarded after use — the
same one-off pattern Milestone 4B-2's research used for `pyproj`) opened
the *same signed hrefs* at the *same pixel windows* this pipeline's own
`app/services/quality/tiff_reader.py` read for B02, B08, B11, and SCL of
the real "before" scene, and compared:

| Band | Shape | Max abs pixel diff | Mismatches | Nodata | Transform | CRS |
|---|---|---|---|---|---|---|
| B02 | 1006×1006 | 0 | 0 / 1,012,036 | match (`None`) | exact match | EPSG:32638 |
| B08 | 1006×1006 | 0 | 0 / 1,012,036 | match (`None`) | exact match | EPSG:32638 |
| B11 | 505×505 | 0 | 0 / 255,025 | match (`None`) | exact match | EPSG:32638 |
| SCL | 505×505 | 0 | 0 / 255,025 | match (`None`) | exact match | EPSG:32638 |

**Bit-exact equality across all 2,534,122 compared pixels, four bands,
zero mismatches.** Full raster dimensions (10,980×10,980 for 10 m bands,
5,490×5,490 for 20 m bands) and pixel size/origin also matched exactly.
`rasterio` itself reports 15-bit source samples as `uint16` (its own
standard promotion, not a discrepancy).

**Reflectance conversion on real sample pixels.** Fifteen real DN values
sampled from the fetched B02/B08/B11 windows were converted by hand using
the documented formula, `reflectance = (DN + BASELINE_OFFSET_DN) /
QUANTIFICATION_VALUE` with `BASELINE_OFFSET_DN = -1000`,
`QUANTIFICATION_VALUE = 10000` (the exact ESA baseline rule this
milestone's pipeline resolved for these assets — no `raster:bands`
metadata was present on the real Planetary Computer items, so
`app/services/spectral/reflectance.py` fell back to `s2:processing_baseline
"05.12"` ≥ `04.00`, `source: "baseline_derived_offset"`). Every sample
matched the pipeline's `ReflectanceScaling.apply()` output exactly (e.g.
DN=1519 → 0.0519; DN=3883 → 0.2883), and an explicit re-application check
(`pipeline_value + offset != pipeline_value`, confirming the offset is
additive and was not already baked in twice) confirmed the `−0.1` offset
is applied **exactly once**, never twice.

## CLI

```bash
cd apps/api
python -m app.cli.compare_scenes \
  --site-slug artsvanik-tailings-storage-facility \
  --before-item-id S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207 \
  --after-item-id S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644 \
  --buffer-km 5 \
  --resolution-m 20 \
  --dry-run
```

`--control-item-id` is optional (never required, never used as the primary
comparison). Drop `--dry-run` to persist a `spectral_comparison_runs` row
— not exercised in this milestone; the one live run stopped at the dry-run
report.

## What this milestone does not do

No API endpoint exposes `spectral_comparison_runs` yet (unlike quality
assessments' `GET /v1/scenes/{id}/quality-assessments`) — that is
out of scope here, tracked as follow-up work alongside an eventual
persisted (non-dry-run) ingestion. No frontend surface references this
milestone. Artsvanik's `data_quality` stays `provisional` throughout;
nothing in this pipeline reads or writes `monitoring_sites`.
