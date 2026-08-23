# Satellite scene discovery and metadata catalog (Milestone 5A)

How HAYQ EarthPulse catalogs which satellite scenes exist over a
monitoring site, without downloading raster imagery, performing change
detection, or drawing any risk/safety conclusion. Those are explicitly out
of scope for this milestone.

## What this is, and is not

- **Is:** a metadata catalog. For a given site and date range, the project
  asks a STAC (SpatioTemporal Asset Catalog) provider which scenes cover a
  small search area around the site, validates the response, and stores
  *metadata about those scenes* -- provider, collection, acquisition date,
  cloud cover, asset names/hrefs, and the full raw STAC item for
  reproducibility.
- **Is not:** raster storage, imagery display, change detection, or a risk
  engine. No pixel data is ever downloaded. No scene is ever called an
  "anomaly" or "event". No output from this milestone should be read as an
  environmental or safety conclusion.

## The search AOI is not a boundary

Every discovery run builds a **circular search AOI** -- by default a 5 km
buffer around a site's registered point -- purely to ask the STAC provider
"what scenes cover roughly this area". This buffer is:

- **not** the tailings facility's (or any site's) legal or physical
  boundary,
- **not** an impact zone,
- **not** a risk zone.

It exists only to bound a spatial search query. `scene_discovery_runs.search_geometry`
stores this AOI verbatim (as GeoJSON) specifically so the fact that it was
"just a search box" is auditable later, not implied. The CLI and API both
surface an explicit `aoi_note` saying so on every discovery report.

The AOI is computed in a local UTM projection (`app/core/geometry_utils.py`),
not naively in degrees, so a "5 km" buffer is a real 5 km radius regardless
of latitude.

## Providers

| Setting | Default | Meaning |
|---|---|---|
| `STAC_PROVIDER` | `copernicus` | Primary provider: `copernicus` or `planetary_computer` |
| `STAC_COPERNICUS_URL` | `https://stac.dataspace.copernicus.eu/v1/` | Current official Copernicus Data Space STAC endpoint. **Not** the deprecated `catalogue.dataspace.copernicus.eu/stac` host. |
| `STAC_PLANETARY_COMPUTER_URL` | `https://planetarycomputer.microsoft.com/api/stac/v1` | Microsoft Planetary Computer STAC endpoint |
| `STAC_REQUEST_TIMEOUT_SECONDS` | `30` | Per-request timeout |
| `STAC_MAX_RETRIES` | `3` | Retries (timeout/5xx) before giving up on a provider |

The project is not tightly coupled to either provider:
`app/services/stac/base.py` defines a provider-agnostic `StacClient`
interface; `app/services/stac/copernicus.py` and
`app/services/stac/planetary_computer.py` are thin named subclasses of a
shared STAC-API-`/search` implementation
(`app/services/stac/generic_client.py`). `app/services/stac/factory.py`
builds the configured primary client plus the *other* provider as an
automatic fallback -- if the primary fails (after its own internal
retries), the fallback is tried once before the whole discovery attempt is
reported as failed.

## Schema

- **`satellite_scenes`** -- one row per unique `(provider, collection,
  external_item_id)` scene. Stores the scene's own footprint/bbox, cloud
  cover, orbit/processing metadata, asset names/hrefs (`asset_metadata`),
  and the complete original STAC item (`raw_stac_item`) for
  reproducibility. No raster bytes. `cloud_cover` is the provider's own
  scene/tile-level `eo:cloud_cover` figure, stored unmodified -- it is
  never recomputed or reframed as a measurement over a site's search AOI;
  both the API and the dashboard label it "Provider scene cloud cover" for
  exactly this reason. `asset_metadata` is deliberately narrower than the
  raw STAC asset object: only `href`/`type`/`title`/`roles` per asset --
  never provider-specific extras like `file:local_path` or `proj:shape`
  (those still live in `raw_stac_item` for reproducibility, just not
  duplicated into the summary column).
- **`site_scene_links`** -- many-to-many join between a monitoring site and
  a scene, recording whether the scene's footprint intersects the search
  AOI and its distance to the site's point. `suitable_for_analysis` /
  `suitability_notes` are deliberately nullable and never auto-populated by
  discovery -- that judgment belongs to a future milestone, not this one.
  `GET /v1/sites/{id}/scenes` surfaces this site-specific
  `suitable_for_analysis` value on each scene (always `null` today); the
  dashboard renders this as "Analysis suitability not assessed" rather
  than silently omitting it. No scene may be called suitable until its
  assets, spatial coverage, AOI-level cloud mask, resolution, and
  processing metadata are inspected by a future milestone.
- **`scene_discovery_runs`** -- one row per attempted (non-dry-run)
  discovery invocation, mirroring the `import_batches` audit-trail pattern:
  kept even for a failed run, with `error_message` set, so every discovery
  attempt is auditable. Never written for a `--dry-run` invocation.

Migration: `apps/api/alembic/versions/0003_satellite_scenes.py`
(revision `0003_satellite_scenes`, revises `0002_provenance_tables`).

## Dry run vs. real ingestion

- **Dry run** (`--dry-run`): queries the configured provider (with
  fallback), validates the response, and reports what it found --
  provider, item IDs, acquisition dates, cloud cover, asset names. Persists
  **nothing**: no `scene_discovery_runs` row, no `satellite_scenes` rows,
  no `site_scene_links` rows. Report `status` is `"validated"`.
- **Real ingestion** (no `--dry-run`): a single transaction commits the
  `scene_discovery_runs` row and every new scene/link together, or (on
  failure) none of it. Idempotent and duplicate-safe: a scene already
  present for `(provider, collection, external_item_id)` is reused, never
  duplicated, so re-running discovery over an overlapping date range is
  safe. Report `status` is `"completed"`, or `"failed"` with
  `error_message` set if both providers failed.

## CLI

```bash
cd apps/api
python -m app.cli.discover_scenes \
  --site-slug artsvanik-tailings-storage-facility \
  --collection sentinel-2-l2a \
  --date-from 2026-08-01 \
  --date-to 2026-08-20 \
  --buffer-km 5 \
  --cloud-cover-max 30 \
  --dry-run
```

Drop `--dry-run` to persist. Exit code is `0` unless the discovery run's
status is `"failed"`.

## API

```
GET /v1/sites/{site_id}/scenes?collection=&date_from=&date_to=&cloud_cover_max=&limit=&offset=
GET /v1/scenes/{scene_id}
GET /v1/sites/{site_id}/scene-discovery-runs?limit=&offset=
```

All three 404 if the referenced site/scene doesn't exist. Scene and run
lists are paginated (`total`/`limit`/`offset`) and sorted newest-first.

## Frontend

The dashboard's "Satellite observations" section
(`apps/web/components/SatelliteObservations.tsx`) shows, for the currently
selected site: catalogued scene count, latest acquisition date,
collection/platform, cloud cover (when reported), and provider
attribution. It never renders imagery and never uses "anomaly"/"event"
language -- this milestone catalogs metadata only.
