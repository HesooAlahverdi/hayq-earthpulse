# Scene quality assessment (Milestones 5B-1 and 5B-2)

Assesses whether a catalogued Sentinel-2 scene's Scene Classification Layer
(SCL) is usable over a site's *search* AOI -- cloud/shadow/snow obstruction
statistics only. **This is quality assessment, not analysis**: no
environmental change, NDVI anomaly, pollution, tailings-movement, or
risk/safety conclusion is ever computed or implied here.

**Milestone 5B-1** built the assessment pipeline and ran it dry-run only.
**Milestone 5B-2** persisted it for real, for exactly the three scenes
reviewed in that dry run (Artsvanik, 2026-07-23 to 2026-08-22, 5 km AOI,
top 3 by provider cloud cover) and applied the suitability screening rule
to those three scenes' `site_scene_links` rows -- see "Suitability
screening" below for what changed.

## Why Planetary Computer, when the scenes are catalogued from Copernicus

Milestone 5A catalogs scene *metadata* from Copernicus Data Space. This
milestone needs to read *pixels* (the SCL band) for a small AOI window,
which requires a COG (Cloud-Optimized GeoTIFF) asset reachable over HTTP
range requests. Microsoft Planetary Computer hosts the same Sentinel-2 L2A
products as analysis-ready COGs with rich `proj:*` STAC metadata
(`proj:epsg`, `proj:transform`, `proj:shape`) that make a windowed read
straightforward and verifiable. The two providers mint different item IDs
for the same acquisition, so every Copernicus scene must be **matched** to
its Planetary Computer counterpart -- see "Matching" below.

## SCL is not a perfect ground-truth cloud mask

The Scene Classification Layer is Sen2Cor's own algorithmic output, at
**20 m resolution**, as part of a specific Sentinel-2 L2A processing
baseline (recorded per assessment as `algorithm_version`, e.g. `"05.12"`).
It can misclassify bright surfaces (snow, bare rock, tailings pond
surfaces) as cloud, and can miss thin/broken cloud. Every
`scene_quality_assessments` row records `algorithm_name` ("Sen2Cor Scene
Classification (SCL)") and `algorithm_version` precisely so this
limitation and its provenance are auditable, not asserted as ground truth.

## The search AOI is still not a boundary

`scene_quality_assessments.aoi_geometry` is the same kind of search-only
AOI introduced in Milestone 5A (a 5 km buffer around the site's point) --
**not** a facility boundary, impact zone, or risk zone. `aoi_label`
restates this on every row.

## Matching Copernicus scenes to Planetary Computer items

Item IDs are **never** assumed identical between providers. A Copernicus
scene is matched to a Planetary Computer STAC item only when all of the
following agree (`app/services/quality/matching.py`):

1. **Acquisition datetime** (within a 5-minute tolerance -- both providers
   catalog the same underlying acquisition, so their timestamps should
   already agree closely)
2. **MGRS tile** (e.g. `38SPJ`, extracted from the Copernicus item ID and
   compared against the Planetary Computer item's `s2:mgrs_tile` property)
3. **Platform** (`sentinel-2a`/`b`/`c`, case/separator-normalized)
4. **Spatial intersection** with the search AOI

A scene with **zero** satisfying candidates is reported `match_confidence:
"none"`. A scene with **more than one** satisfying candidate is reported
`match_confidence: "ambiguous"` and is **rejected** -- no raster is ever
read for an ambiguous match, since guessing which candidate is correct
would silently corrupt the assessment. Only a single satisfying candidate
yields `match_confidence: "unambiguous"` and proceeds to a raster read.

## Windowed COG reads -- never a full download

`app/services/quality/tiff_reader.py` is a minimal, from-scratch, tiled
GeoTIFF reader built specifically so this milestone never needs to
download a complete Sentinel product, SAFE archive, or full-tile band:

- Fetches one small (~64 KB) header/IFD chunk via an HTTP range request --
  COG files deliberately cluster their metadata near the front of the file
  for exactly this pattern.
- Computes the exact pixel window covering the search AOI's bounding box
  (`compute_pixel_window`), then fetches **only the tiles overlapping that
  window** -- never the whole raster.
- Supports exactly the subset of TIFF that real Sentinel-2 L2A SCL COGs on
  Planetary Computer use: classic (non-Big) TIFF, tiled, single 8-bit
  band, uncompressed or Adobe Deflate compression, with or without
  horizontal-differencing prediction. Anything else (BigTIFF, stripped
  layout, other compression) raises `UnsupportedTiffError`, surfaced as a
  `status: "failed"` assessment with the reason in `error_message` --
  never a silent guess.
- `bytes_read` on every assessment is the real, measured sum of bytes
  returned by every range request made for that scene (header + tiles),
  reported directly -- not estimated.

The AOI itself is then rasterized against the *actual* circular AOI
polygon (not just its rectangular bounding window) using
`shapely.contains_xy` in the raster's own CRS, so `total_pixels` reflects
the true 5 km circle, not its enclosing box.

## AOI-specific pixel statistics

For each matched, successfully-read scene, `app/services/quality/scl_stats.py`
computes, over the pixels whose centers fall inside the search AOI:

| Field | Meaning |
|---|---|
| `total_pixels` | All AOI pixels, including no-data |
| `valid_pixels` | `total_pixels` minus SCL class 0 (no-data) |
| `class_counts` | Raw per-class pixel counts (SCL classes 0-11) |
| `no_data_fraction` | no-data pixels / `total_pixels` |
| `cloud_shadow_fraction` | class 3 / `valid_pixels` |
| `medium_cloud_fraction` | class 8 / `valid_pixels` |
| `high_cloud_fraction` | class 9 / `valid_pixels` |
| `cirrus_fraction` | class 10 / `valid_pixels` |
| `snow_ice_fraction` | class 11 / `valid_pixels` |
| `combined_obstructed_fraction` | sum of the five obstructed fractions above |
| `clear_observation_fraction` | `1 - combined_obstructed_fraction` |

All "cloud"-family fractions are computed over `valid_pixels`, not
`total_pixels`: a no-data pixel is neither clear nor obstructed, so
counting it in those denominators would understate both.

**Provider scene cloud cover vs. AOI cloud obstruction.** `satellite_scenes.cloud_cover`
(Milestone 5A) is the *provider's own, whole-scene/tile* `eo:cloud_cover`
figure. `combined_obstructed_fraction` here is this project's own
*AOI-specific* SCL-derived obstruction fraction. They measure different
things over different areas and are never conflated -- the API and
frontend label them "Provider scene cloud cover" and "AOI cloud
obstruction" respectively.

## Suitability screening

`app/services/quality/suitability.py#is_candidate_suitable` is a
conservative **technical screening rule** -- not an environmental
conclusion -- checking match unambiguity, CRS validity, and the three
thresholds below:

| Check | Default threshold |
|---|---|
| `combined_obstructed_fraction` | ≤ 10% |
| `no_data_fraction` | ≤ 5% |
| valid-pixel fraction | ≥ 50% |

"Suitable" means only **"technically suitable for optical analysis under
the current screening rules"** -- never environmentally safe, low risk,
verified, or normal. Milestone 5B-1 implemented and unit-tested this
function but never invoked it. **Milestone 5B-2 wires it into the real
(non-dry-run) persistence path only**
(`app/services/quality/assessment.py#_apply_suitability_screening`): for
every scene actually assessed in a real run, it sets that scene's
`site_scene_links.suitable_for_analysis` to `true` if the rule passes,
`false` if the scene was assessed but failed the rule, and leaves it at
its default `null` for every scene that was never assessed at all (a dry
run still never touches this field, for any scene). The frontend keeps
showing "Analysis suitability not assessed" for any scene whose link is
still `null`.

## Schema

`scene_quality_assessments` -- one row per `(satellite_scene_id,
monitoring_site_id, aoi_label, algorithm_version)`. Never written for a
`--dry-run` invocation. `scl_asset_url` stores the **stable, unsigned**
asset reference only (see "Token redaction" below).

Migration: `apps/api/alembic/versions/0004_scene_quality_assessments.py`
(revision `0004_scene_quality_assessments`, revises `0003_satellite_scenes`).

## Token redaction

Planetary Computer requires SAS-token signing to read most blob-hosted
assets (`GET {PLANETARY_COMPUTER_SAS_SIGN_URL}?href=<asset_href>` returns
a time-limited signed URL). The signed URL is used **only in memory** to
make the actual range requests; `app/services/quality/url_redaction.py#strip_query`
strips the entire query string before anything is logged, returned from
the API, or written to `scene_quality_assessments.scl_asset_url`.

## CLI

```bash
cd apps/api
python -m app.cli.assess_scene_quality \
  --site-slug artsvanik-tailings-storage-facility \
  --date-from 2026-07-23 \
  --date-to 2026-08-22 \
  --buffer-km 5 \
  --top-n 3 \
  --dry-run
```

Drop `--dry-run` to persist. `--top-n` (default 3) selects the N
catalogued scenes with the lowest *provider* cloud cover in the date
range as candidates. Dry run: queries Planetary Computer, matches, reads,
and reports -- persists nothing. Real run: one transaction per candidate,
idempotent (`get-or-create` on the unique constraint) -- re-running over
an overlapping range updates existing rows rather than duplicating them.

## API

```
GET /v1/scenes/{scene_id}/quality-assessments
GET /v1/sites/{site_id}/scene-quality-summary
```

The summary endpoint ranks completed assessments by
`clear_observation_fraction` (descending) and reports the best scene/
fraction alongside the full list, plus site-wide coverage counts
(`total_catalogued_scenes`, `assessed_scene_count`,
`technically_suitable_count`, `unassessed_scene_count`,
`latest_assessed_acquisition`) and the `aoi_label` restating that the AOI
is search-only.

## Frontend

The "Satellite observations" section shows "Provider scene cloud cover"
and, once a quality assessment exists for the currently-displayed scene,
"AOI cloud obstruction" as a clearly separate line -- never merged into
one figure. "Analysis suitability not assessed" continues to display for
any scene whose link is still `null`. Once at least one scene has been
assessed, the section also shows site-wide coverage ("N of M scenes
quality-assessed", "N technically suitable for optical analysis"), the
assessed scene's AOI clear-observation percentage, its assessment date,
its algorithm/version, and the fixed disclaimer "Technical screening only
— not an environmental conclusion". No imagery, anomaly, pollution,
deformation, safety/risk verdict, or stability language is ever shown.
