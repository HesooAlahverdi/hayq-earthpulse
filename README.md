# HAYQ EarthPulse

Satellite-based environmental monitoring platform for Armenia.

**Milestone 1** established the project foundation: a FastAPI backend with a
`/health` endpoint, a PostGIS-enabled PostgreSQL database, and a minimal
Next.js frontend that displays backend health status.

**Milestone 2** adds the spatial database schema and a read-only
monitoring-sites API: SQLAlchemy models, Alembic migrations, and
`GET /v1/sites` / `GET /v1/sites/{id}` returning GeoJSON. The database starts
empty — no monitoring-site records are seeded.

**Milestone 3** adds the first interactive dashboard: a full-page layout with
top navigation, a MapLibre GL JS map centered on Armenia, a monitoring-site
side panel, site-type filters, a marker-color legend, and a backend/database
status indicator. It renders whatever `GET /v1/sites` returns — nothing is
seeded or fabricated, so a fresh install shows an explicit empty state. There
is still no authentication, satellite data integration, machine learning, or
background processing (Celery, Redis). (The basemap was later switched from
a remote vector style to a self-contained raster style with an automatic
fallback and a visible error/retry panel — see "Dashboard and map" below.)

**Milestone 4A** adds trustworthy data-ingestion and provenance
infrastructure, ahead of any real data collection: `data_sources`,
`import_batches`, and `monitoring_site_sources` tables; a CLI importer
(`python -m app.cli.import_sites`) that validates GeoJSON, checksums files,
rejects duplicates, and writes in a single all-or-nothing transaction;
`GET /v1/sources`, `GET /v1/sources/{id}`, `GET /v1/sites/{id}/sources`; a
read-time rule that a site is never shown as `"verified"` without
sufficient backing evidence; and a Data Provenance section in the map popup
and side panel. See [docs/data-source-policy.md](docs/data-source-policy.md),
[docs/import-format.md](docs/import-format.md), and
[docs/verification-workflow.md](docs/verification-workflow.md). No real (or
synthetic) monitoring-site records have been imported — the database
remains empty.

**Milestone 4B-1** is a research-and-verification milestone for the first
real candidate site, the Artsvanik Tailings Storage Facility (ZCMC). It
extracts and cites every factual claim from four authoritative sources,
investigates an ambiguous "UTM Zone 38S" coordinate label (resolving it to
standard UTM zone 38N and rejecting a literal southern-hemisphere reading,
which lands in the Southern Ocean), and cross-checks the result against
independent open data and the source's own published map. See
[docs/research/artsvanik-source-review.md](docs/research/artsvanik-source-review.md).
**The candidate was validated via a dry run only — it has not been imported.**
The database remains empty.

**Milestone 4B-2** imports that one reviewed candidate for real — the first
non-empty data in the database. Along the way: dry-run reports were fixed
to never claim `batch_status: "imported"` (they now report `mode:
"dry_run"`, `status: "validated"`, `persisted: false`); a timestamped
`pg_dump` backup is taken before the import (`infrastructure/backups/`,
not committed — see its `README.md` for the restore command); the two
source PDFs/HTML pages are excluded from version control pending
licensing confirmation (`docs/research/archive/README.md` keeps their
citation metadata regardless); and the import itself
(`python -m app.cli.import_artsvanik`, backed by
`app/services/artsvanik_import.py`) is fully idempotent — re-running it
creates nothing new. The site is linked to both registered sources via
`monitoring_site_sources`, `data_quality` stays `provisional`, and neither
source link is ever marked verified. The map popup and side panel show the
Data Provenance for both sources, including an explicit statement that the
coordinate is an approximate dam-toe location, not a facility boundary.

**Milestone 5A** adds satellite scene discovery and a metadata catalog,
ahead of any change detection or risk analysis: `satellite_scenes`,
`site_scene_links`, and `scene_discovery_runs` tables; a provider-agnostic
STAC (SpatioTemporal Asset Catalog) client abstraction with a Copernicus
Data Space client (primary, `STAC_PROVIDER=copernicus`) and a Microsoft
Planetary Computer client (automatic fallback); a CLI
(`python -m app.cli.discover_scenes`) that builds a **search-only** 5 km
AOI around a site, queries the provider, validates the response with
Pydantic, and — in `--dry-run` mode — reports matching scenes without
writing anything; `GET /v1/sites/{id}/scenes`, `GET /v1/scenes/{id}`, and
`GET /v1/sites/{id}/scene-discovery-runs`; and a "Satellite observations"
dashboard section showing catalogued scene count, latest acquisition,
collection/platform, cloud cover, and provider attribution — metadata
only, never imagery, never an "anomaly" or "event" claim. See
[docs/satellite-catalog.md](docs/satellite-catalog.md).

**Milestone 5A-2** performs the first real (non-dry-run) scene-discovery
ingestion, for exactly one authorized query: Artsvanik, `sentinel-2-l2a`,
2026-07-23 to 2026-08-22, 5 km search AOI, cloud cover ≤ 30% — **14
scenes** from Copernicus (5× Sentinel-2A, 5× Sentinel-2B, 4× Sentinel-2C).
Ingestion is transactional and idempotent (verified by running the CLI
command repeatedly with zero duplicate scenes/links, one new
`scene_discovery_runs` audit row per invocation); every stored
`site_scene_links` row intersects the search AOI; `asset_metadata` holds
only URL-shaped fields (`href`/`type`/`title`/`roles`) — no raster bytes
were ever downloaded, and no provider-specific extras (e.g.
`file:local_path`, `proj:shape`) are kept there, though the complete raw
STAC item (with those extras) is preserved in `raw_stac_item`. The API and
dashboard label `cloud_cover` as **"Provider scene cloud cover"** (a
scene/tile-level figure from the provider, not a measurement over the
Artsvanik AOI) and always show **"Analysis suitability not assessed"** —
`site_scene_links.suitable_for_analysis` is never auto-populated.
Artsvanik remains the database's only monitoring site, still
`provisional`.

**Milestone 5B-1** assesses the usability of the 14 catalogued Copernicus
scenes over Artsvanik's search AOI — quality assessment only, never
environmental change, NDVI, pollution, tailings-movement, or risk
conclusions. Each Copernicus scene is matched (never assumed identical by
item ID) to its Microsoft Planetary Computer counterpart by acquisition
datetime, MGRS tile, platform, and spatial intersection — an ambiguous
match (more than one satisfying candidate) is rejected outright, never
guessed. For an unambiguous match, a from-scratch, minimal tiled-GeoTIFF
reader (`app/services/quality/tiff_reader.py`) reads only the HTTP byte
ranges covering the 5 km search AOI from the matched item's SCL (Scene
Classification Layer) COG asset — never a complete Sentinel product, SAFE
archive, or full-tile band — and reports the real, measured `bytes_read`.
AOI-specific pixel statistics (no-data, cloud-shadow, medium/high cloud,
cirrus, snow/ice, combined-obstructed, and clear-observation fractions,
plus raw class counts) are computed only over pixels inside the actual
circular AOI, not its bounding box. A conservative suitability screening
rule is implemented and tested but deliberately **not applied** by this
milestone — `site_scene_links.suitable_for_analysis` stays untouched. The
Planetary Computer SAS-signed URL used to fetch bytes is never logged,
returned, or persisted — only the stable, unsigned asset reference is
kept, in a new `scene_quality_assessments` table
(`apps/api/alembic/versions/0004_scene_quality_assessments.py`). See
[docs/scene-quality-assessment.md](docs/scene-quality-assessment.md). **A
live dry run was performed and reported; no assessment was persisted in
this milestone.**

**Milestone 5B-2** persists exactly those three reviewed scenes for real
(re-running the identical dry-run command without `--dry-run`), and wires
the suitability screening rule into the real-ingestion path: all three
matched their Planetary Computer counterparts unambiguously, read
identical AOI statistics to the dry run (196,261 pixels each, 0%
obstructed, 100% clear-observation), and passed the screening rule, so
their `site_scene_links.suitable_for_analysis` is now `true` — the
remaining 11 catalogued scenes stay `null` (never assessed). Running the
CLI a second time updated the same 3 rows in place (no duplicates, same
UUIDs). "Suitable" means only "technically suitable for optical analysis
under the current screening rules" — never environmentally safe, low
risk, verified, or normal, and the dashboard never shows a
safety/risk/anomaly verdict. Artsvanik remains `provisional`; all prior
`scene_discovery_runs` audit rows and database backups are untouched.

**Milestone 5C-1** adds a dry-run exploratory spectral comparison for
Artsvanik's fixed before/after Sentinel-2 pair (both R135, one same-day
R092 cross-platform control kept for reference but never used as the
primary comparison): reads only windowed COG data for B02/B03/B04/B08/
B11/B12/SCL, resamples every band onto one identical 20 m analysis grid,
applies reflectance scaling resolved from product metadata (never
hard-coded), masks no-data/saturated/cloud/cirrus/snow-ice via SCL, and
computes NDVI/NDWI/MNDWI/NDMI/NBR — **descriptive statistics only**, never
an environmental, pollution, stability, leakage, or safety conclusion. A
new `spectral_comparison_runs` table
(`apps/api/alembic/versions/0005_spectral_comparison_runs.py`) is added
for a future real run; this milestone's one live run was dry-run only, so
it has zero rows. Live verification against the real Planetary Computer
catalog found that Sentinel-2's reflectance bands are delivered as
bit-packed 15-bit samples (not byte-aligned), which generalized the
Milestone 5B-1 windowed TIFF reader
(`apps/api/app/services/quality/tiff_reader.py`) to support any bit depth
from 1–32 via bit unpacking, alongside its existing 8-bit SCL support. An
independent-validation pass then caught a real statistics bug in the first
live run: every figure had been computed over the 501×501 *square*
bounding grid (251,001 pixels) rather than the actual 5 km *circular* AOI
rasterized onto it, which the fix (`app/services/spectral/grid.py
#rasterize_aoi_mask`) corrects to exactly 196,261 pixels — an exact match
to Milestone 5B-1's own AOI pixel count for the same site/buffer/
resolution. The corrected pipeline was independently cross-checked against
`rasterio`/GDAL (bit-exact match on real B02/B08/B11/SCL windows, zero
mismatches across 2.5M+ pixels) and the reflectance formula was hand-
verified on real sample pixels — see
[docs/spectral-comparison.md](docs/spectral-comparison.md) for both. A
timestamped `pg_dump` backup was taken immediately before the schema
migration.

**Milestone 5C-2** persists and publishes exactly that one reviewed
comparison in the local dashboard — no additional scene pair, and still
never a pollution/leakage/stability/safety conclusion. A dry run first
reproduces the comparison and is compared, at full precision, against the
Milestone 5C-1 approved figures; only a match persists anything. A new
`spectral_comparison_artifacts` table
(`apps/api/alembic/versions/0006_spectral_artifacts.py`) tracks the 20
generated preview PNGs (checksummed, dimensioned), copied into a durable,
path-traversal-safe `data/derived/artsvanik/<run-id>/` directory (bind-
mounted into the API container, never raw bands/tokens/SAFE products).
Four new read-only endpoints
(`GET /v1/sites/{id}/spectral-comparisons`,
`GET /v1/spectral-comparisons/{id}`,
`GET /v1/spectral-comparisons/{id}/artifacts`,
`GET /v1/spectral-artifacts/{id}/content`) serve the result and its
previews; the dashboard's new "Exploratory satellite comparison" section
(`components/ExploratorySpectralComparison.tsx`) shows a before/after
slider, an RGB/false-color/index view selector, index difference
previews, a compact statistics table, and the three required disclaimer
sentences verbatim. Publication is idempotent — verified live by running
the publish CLI twice: identical run ID, identical artifact IDs and
checksums, no duplicates either time. See
[docs/spectral-comparison.md](docs/spectral-comparison.md).

## Project structure

```
apps/
  api/            FastAPI backend
    app/
      core/        settings, structured logging, Armenia bounds, AOI geometry helpers
      db/          SQLAlchemy engine/session configuration
      models/      SQLAlchemy ORM models (MonitoringSite, DataSource,
                   ImportBatch, MonitoringSiteSource, SatelliteScene,
                   SiteSceneLink, SceneDiscoveryRun, SceneQualityAssessment,
                   SpectralComparisonRun, enums)
      schemas/     Pydantic GeoJSON/provenance/STAC/quality-assessment response schemas
      repositories/ DB access (MonitoringSiteRepository, ProvenanceRepository,
                    SatelliteSceneRepository, QualityAssessmentRepository)
      services/    ORM <-> GeoJSON/API conversion, GeoJSON import/validation,
                   satellite scene discovery orchestration
      services/stac/ Provider-agnostic STAC client abstraction (Copernicus,
                    Planetary Computer fallback, retry/timeout handling)
      services/quality/ Scene quality assessment (Milestone 5B-1):
                    Copernicus<->Planetary Computer matching, a minimal
                    from-scratch windowed COG/TIFF reader (8-32 bits/sample,
                    incl. bit-packed), SCL pixel statistics, suitability
                    screening, SAS-token redaction -- reused by spectral/
      services/spectral/ Exploratory spectral comparison (Milestone 5C-1):
                    shared analysis grid + resampling, reflectance scaling
                    from product metadata, SCL masking, NDVI/NDWI/MNDWI/
                    NDMI/NBR formulas, descriptive statistics, from-scratch
                    captioned PNG previews -- never an environmental/risk conclusion
      cli/         `python -m app.cli.import_sites`,
                   `python -m app.cli.discover_scenes`,
                   `python -m app.cli.assess_scene_quality`,
                   `python -m app.cli.compare_scenes`
      api/         FastAPI dependency wiring
      routers/     HTTP endpoints (health, ready, sites, sources, scenes,
                   quality-assessments)
    alembic/       Alembic migration environment + versions
    tests/         pytest suite (incl. tests/fixtures/stac/ recorded STAC
                   fixtures, tests/helpers/synthetic_cog.py for local
                   synthetic raster fixtures)
  web/             Next.js frontend
    app/           Routes, layout, global styles
    components/    Dashboard, TopNav, MapView, SidePanel, SatelliteObservations,
                   filters, legend, status
    lib/           API client, GeoJSON/STAC types, filtering, site-type/color
                   config, map config, popup content builder, satellite scene
                   formatting -- all unit-testable, DOM-or-network-free logic
                   kept out of the map/React components
  worker/          Placeholder for future background processing
packages/
  geospatial/      Placeholder for future geospatial utilities
  risk_engine/     Placeholder for future risk-scoring logic
infrastructure/
  migrations/      Legacy bootstrap SQL (enables PostGIS on a brand-new,
                    never-initialized database volume only). Alembic, run via
                    the `migrate` service, is the source of truth for schema.
data/
  raw/             Placeholder for raw input data
  processed/        Placeholder for processed data
  samples/          monitoring_sites.sample.geojson -- synthetic schema
                    example only, never imported into the database
  candidates/        Researched real-site candidates awaiting human review
                    (e.g. artsvanik.candidate.geojson) -- validated by
                    dry-run only, never auto-imported
tests/             Reserved for future cross-service/integration tests
docs/              data-source-policy.md, import-format.md,
                   verification-workflow.md, satellite-catalog.md,
                   scene-quality-assessment.md, spectral-comparison.md,
                   research/ (per-candidate source review + archived
                   source documents)
```

## Prerequisites

- Docker and Docker Compose
- Python 3.12 (for local backend development)
- Node.js 20+ (for local frontend development)

## Setup

1. Copy the example environment file and adjust values if needed:

```bash
cp .env.example .env
```

2. Build and start all services:

```bash
docker compose up --build
```

This starts four services:

- `db` — PostgreSQL 16 with PostGIS. On a brand-new volume,
  `infrastructure/migrations/0001_enable_postgis.sql` also runs automatically
  (via Postgres's `docker-entrypoint-initdb.d`), but this only fires the
  first time a volume is initialized.
- `migrate` — a one-shot service that runs `alembic upgrade head` against
  `db` and then exits. `api` waits for it to exit successfully
  (`condition: service_completed_successfully`) before starting, so the
  schema is always current — including on an existing volume from a previous
  milestone, where `docker-entrypoint-initdb.d` will *not* rerun.
- `api` — FastAPI backend, available at http://localhost:8000.
  - http://localhost:8000/health — liveness
  - http://localhost:8000/ready — readiness (DB connectivity + PostGIS)
  - http://localhost:8000/v1/sites — monitoring sites as GeoJSON
- `web` — Next.js frontend, available at http://localhost:3000. Renders the
  dashboard: map, side panel, filters, legend, and status indicator.

## Local backend development (without Docker)

```bash
cd apps/api
python -m venv .venv
.venv\Scripts\activate   # on Windows
pip install -r requirements-dev.txt

# Lint
ruff check .

# Run tests (DB-dependent tests skip automatically if no database is reachable)
pytest

# Apply migrations against a running PostgreSQL/PostGIS instance
alembic upgrade head

# Run the API
uvicorn app.main:app --reload
```

## Local frontend development (without Docker)

```bash
cd apps/web
npm install
npm run dev

# Unit tests (Vitest + React Testing Library)
npm run test
```

Set `NEXT_PUBLIC_API_URL` in your shell (or an `apps/web/.env.local` file) if
the backend is not reachable at the default `http://localhost:8000`. This
must be set at **build time** (`next dev`/`next build`), not just at
container runtime — see below.

## Database migrations (Alembic)

Schema changes are managed exclusively through Alembic, rooted at
`apps/api/alembic/`. `apps/api/alembic/env.py` reads `DATABASE_URL` from the
same `Settings` object the API uses, so it always targets the database in
`.env`.

The initial migration (`apps/api/alembic/versions/0001_monitoring_sites.py`,
revision `0001_monitoring_sites`) enables the PostGIS extension and creates
the `monitoring_sites` table with
GiST indexes on `location`/`boundary` and btree indexes on `slug`,
`site_type`, and `marz`.

**How it runs automatically:** the `migrate` service in `docker-compose.yml`
runs `alembic upgrade head` every time you `docker compose up`, before `api`
starts. It's a no-op if the database is already at the latest revision.

**Running migrations manually** (e.g. against a local database, without
Docker):

```bash
cd apps/api
.venv\Scripts\activate
alembic upgrade head        # apply all pending migrations
alembic downgrade -1        # roll back the most recent migration
alembic current             # show the current revision
alembic history              # list all revisions
```

**Creating a new migration:**

```bash
cd apps/api
alembic revision --autogenerate -m "add something"
```

This compares `app.db.base.Base.metadata` (which imports every model in
`app/models/`) against the live database pointed to by `DATABASE_URL` and
generates a draft migration in `alembic/versions/`. Always review
autogenerated migrations before applying them — autogenerate does not
reliably detect every change (e.g. some index/constraint renames) and will
not know to guard PostGIS-specific DDL.

## Dashboard and map (Milestone 3)

The dashboard (`apps/web/components/Dashboard.tsx`) is a single client
component composing:

- **TopNav** — HAYQ EarthPulse branding.
- **MapView** — the MapLibre GL JS map. On first load it fits the whole
  territory of Armenia via `fitBounds` against `lib/mapConfig.ts#ARMENIA_BOUNDS`
  (a public national bounding box, padded by `ARMENIA_BOUNDS_PADDING` —
  Yerevan sits centrally enough in the country to always stay in view; see
  the `mapConfig.test.ts` checkpoint for that guarantee). This only runs
  once per mount — nothing re-fits the view after the user pans or zooms, so
  their interaction is preserved. Loaded via `next/dynamic({ ssr: false })`
  because `maplibre-gl` touches `window`/canvas at load time and cannot run
  during server rendering.
- **StatusIndicator** — polls `GET /health` and `GET /ready` every 30s.
- **SiteTypeFilters** — one checkbox per `site_type`; unchecking a type hides
  its markers and side-panel entries. All types are selected by default.
- **SidePanel** — lists the currently-filtered sites. Distinguishes two empty
  cases: **"No verified monitoring sites loaded yet."** when the database
  itself is empty, versus "No sites match the selected filters." when filters
  hide an otherwise non-empty result.
- **Legend** — a small fixed-position overlay on the map mapping each
  `site_type` to its marker color (`lib/siteTypes.ts`).

**Data flow:** `Dashboard` fetches `GET /v1/sites` once on mount
(`lib/api.ts`) and holds the raw `Feature[]` in state; `lib/filters.ts`
derives the filtered list; `MapView` renders one MapLibre `Marker` per point
feature, coloring it via `resolveSiteColor(site_type)`. Clicking a marker
opens a popup (`lib/popup.ts` builds real DOM nodes, not an HTML string, so
untrusted site fields never pass through `innerHTML`) showing name, site
type, operational status, marz, municipality, data quality, a source link
when `source_url` is present, and a **Data Provenance** section
(`lib/provenance.ts`) with the supporting-source count and last
verification date — mirrored in each side-panel row. The `data_quality` the
API returns already accounts for provenance (see "Provenance" below), so
the frontend never independently decides whether a site counts as
"verified". The app never inserts or fabricates site data — with zero
sites, the map renders empty and the side panel and map both say so.

## Provenance (Milestone 4A)

Every monitoring site's supporting evidence is tracked through
`data_sources` and `monitoring_site_sources`, and every import attempt
through `import_batches` — see
[docs/data-source-policy.md](docs/data-source-policy.md) for the schema and
[docs/verification-workflow.md](docs/verification-workflow.md) for the
verification rule. In short: a site is only ever shown as `"verified"` if
it has at least one human-verified link to a source that isn't an
unverified community report; this is enforced every time the API
serializes a site, not trusted from stored data. `GET /v1/sites` and `GET
/v1/sites/{id}` now also return `supporting_source_count` and
`last_verified_at` on every feature.

Real records aren't imported yet. To bring data in, see
[docs/import-format.md](docs/import-format.md) for the CLI importer
(`python -m app.cli.import_sites`), which validates structure, coordinates,
site type/status, and source information; computes a SHA-256 checksum to
refuse duplicate re-imports; detects duplicate slugs (within a batch and
against the database); and writes in one all-or-nothing transaction. A
synthetic, schema-only example lives at
[data/samples/monitoring_sites.sample.geojson](data/samples/monitoring_sites.sample.geojson)
— every record in it is clearly marked fictional and it is never inserted
into the database.

**Client-side fetching and CORS:** unlike milestones 1–2 (server-rendered),
the map/filters/status are interactive client state, so all API calls now
happen in the *browser*, not on the Next.js server. Two consequences:

- The API URL must be reachable from the user's browser, not just from
  inside the Docker network — and `NEXT_PUBLIC_*` env vars are inlined into
  the client bundle at **build time**. `apps/web/Dockerfile` accepts
  `NEXT_PUBLIC_API_URL` as a build `ARG` (default
  `http://localhost:8000`), and `docker-compose.yml` passes it via
  `build.args`.
- The backend now needs a CORS policy, since browser-to-API calls are
  cross-origin (`localhost:3000` → `localhost:8000`) — see
  `app/main.py`'s `CORSMiddleware`, configured from the comma-separated
  `CORS_ORIGINS` setting (default `http://localhost:3000`).

**Basemap:** a **raster** style, not a remote vector style. The primary
provider is [CARTO's free, no-API-key raster basemaps](https://carto.com/basemaps)
(`dark_all`, matching the app's dark theme; free for prototype/evaluation
use, subject to fair use — no sustained heavy traffic). The style is defined
inline in `lib/mapConfig.ts#PRIMARY_BASEMAP_STYLE` as a literal MapLibre
`StyleSpecification` object (one raster source, one raster layer) rather
than fetched from a remote `style.json`. This was a deliberate fix: CARTO's
*vector* style (used through milestone 3) depends on a remote style JSON
plus separate sprite/glyph/TileJSON requests across several
`tiles-*.basemaps.cartocdn.com` subdomains, and in real-world testing the
vector tile requests specifically sometimes never completed in the browser
— leaving only the vector style's near-black background layer visible (map
looked "black"). The raster style has a single hostname and no
sprite/glyph dependency at all, which removes that entire failure class.

If the primary provider fails to load or times out (`MapView.tsx`, 8s per
attempt — `lib/mapConfig.ts#MAP_LOAD_TIMEOUT_MS`), the map automatically
retries against `lib/mapConfig.ts#FALLBACK_BASEMAP_STYLE`
([OpenStreetMap's standard raster tiles](https://operations.osmfoundation.org/policies/tiles/),
attribution-only, no API key — intended for light/occasional fallback
traffic, not as a sustained primary source). If the fallback also fails, a
visible error panel with a **Retry** button is shown — map errors are never
silently swallowed. Both styles declare their own `attribution`, which
MapLibre's default `AttributionControl` renders automatically — do not
disable or remove it.

## API endpoint examples

```bash
# Liveness — unchanged since milestone 1
curl http://localhost:8000/health
# {"status": "ok", "service": "hayq-earthpulse-api"}

# Readiness — checks DB connectivity and PostGIS availability
curl http://localhost:8000/ready
# {"status": "ready", "database": "ok", "postgis": "ok"}

# All monitoring sites as a GeoJSON FeatureCollection (empty until seeded)
curl http://localhost:8000/v1/sites
# {"type": "FeatureCollection", "features": []}

# A single monitoring site as a GeoJSON Feature
curl http://localhost:8000/v1/sites/<site-uuid>
# {"type": "Feature", "id": "...", "geometry": {...}, "properties": {...}}
# -> 404 {"detail": "Monitoring site not found"} if the id doesn't exist

# All registered data sources
curl http://localhost:8000/v1/sources
# {"sources": [...]}

# A single data source
curl http://localhost:8000/v1/sources/<source-uuid>
# -> 404 {"detail": "Data source not found"} if the id doesn't exist

# The full provenance (all linked sources) for one monitoring site
curl http://localhost:8000/v1/sites/<site-uuid>/sources
# {"monitoring_site_id": "...", "sources": [{"data_source": {...}, "evidence_url": ..., "verified_at": ...}]}

# Catalogued satellite scenes for a site (empty until scenes are ingested)
curl http://localhost:8000/v1/sites/<site-uuid>/scenes
# {"monitoring_site_id": "...", "total": 0, "limit": 50, "offset": 0, "scenes": []}

# A single catalogued satellite scene
curl http://localhost:8000/v1/scenes/<scene-uuid>
# -> 404 {"detail": "Satellite scene not found"} if the id doesn't exist

# Scene discovery run history for a site
curl http://localhost:8000/v1/sites/<site-uuid>/scene-discovery-runs
# {"monitoring_site_id": "...", "total": 0, "limit": 50, "offset": 0, "runs": []}

# Quality assessments for a single scene (empty until assessed)
curl http://localhost:8000/v1/scenes/<scene-uuid>/quality-assessments
# {"satellite_scene_id": "...", "assessments": []}

# Ranked quality-assessment summary for a site
curl http://localhost:8000/v1/sites/<site-uuid>/scene-quality-summary
# {"monitoring_site_id": "...", "total_assessments": 0, "completed_count": 0,
#  "failed_count": 0, "best_scene_id": null, "best_clear_observation_fraction": null, "assessments": []}
```

### CLI importer

```bash
cd apps/api
python -m app.cli.import_sites --file ../../data/samples/monitoring_sites.sample.geojson --source-id <data-source-uuid> --dry-run
```

See [docs/import-format.md](docs/import-format.md) for the full report
shape and how to register a `--source-id` first.

### CLI satellite scene discovery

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

Drop `--dry-run` to persist discovered scene metadata. See
[docs/satellite-catalog.md](docs/satellite-catalog.md) for the report
shape, the search-AOI disclaimer, and provider fallback behavior.

### CLI scene quality assessment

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

Drop `--dry-run` to persist. See
[docs/scene-quality-assessment.md](docs/scene-quality-assessment.md) for
the matching rules, windowed-read behavior, AOI statistics definitions,
and token-redaction guarantee.

### CLI exploratory spectral comparison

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

Drop `--dry-run` to persist a `spectral_comparison_runs` row -- not
exercised in Milestone 5C-1. See
[docs/spectral-comparison.md](docs/spectral-comparison.md) for the grid/
resampling/reflectance-scaling/masking details, the descriptive-statistics
shape, and why the labeling never goes beyond "observed spectral
differences within the exploratory search AOI".

## Environment variables

See [.env.example](.env.example) for all variables used by the database,
API, and web services. Note `DATABASE_URL` uses the `postgresql+psycopg`
scheme (SQLAlchemy 2.x with the psycopg 3 driver), not plain `postgresql`.
`CORS_ORIGINS` (API) and `NEXT_PUBLIC_API_URL` (web, build-time) were added
in Milestone 3 for the browser-side dashboard — see "Dashboard and map"
above. `STAC_PROVIDER`, `STAC_COPERNICUS_URL`, `STAC_PLANETARY_COMPUTER_URL`,
`STAC_REQUEST_TIMEOUT_SECONDS`, and `STAC_MAX_RETRIES` were added in
Milestone 5A for satellite scene discovery — see
[docs/satellite-catalog.md](docs/satellite-catalog.md).
`PLANETARY_COMPUTER_SAS_SIGN_URL` was added in Milestone 5B-1 for scene
quality assessment — see
[docs/scene-quality-assessment.md](docs/scene-quality-assessment.md).

## Static demo deployment (Milestone 6A-Free)

Alongside the full local stack above, `apps/web` also supports a separate,
read-only static build (`npm run build:demo`, `NEXT_PUBLIC_DEMO_MODE=static`)
with no backend, database, or paid infrastructure — a frozen,
sanitized snapshot of the Artsvanik pilot site, deployable for free on
Cloudflare Pages. This does not change or replace anything above; it's an
additional build mode selected by an env var. See
[docs/deployment/free-cloudflare-pages.md](docs/deployment/free-cloudflare-pages.md)
for what's included/excluded, how to build and verify it locally, and the
(not-yet-performed) deployment steps.
