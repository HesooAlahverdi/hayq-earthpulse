# Import format

How to prepare a GeoJSON file for `python -m app.cli.import_sites`, and
what the importer checks before anything reaches the database.

## 1. Register the data source first

Every import batch is attributed to exactly one `data_sources` row, given
by `--source-id`. There is no API/CLI to create one yet in this milestone —
insert it directly, e.g.:

```sql
INSERT INTO data_sources (
  id, name, organization, source_url, license_name, license_url,
  retrieved_at, publication_date, source_type, geographic_scope, notes
) VALUES (
  gen_random_uuid(),
  'Example Ministry Facility Register',
  'Ministry of Environment of the Republic of Armenia',
  'https://example.gov.am/facilities',
  'CC-BY-4.0', 'https://creativecommons.org/licenses/by/4.0/',
  now(), '2026-01-15',
  'official_government', 'Armenia (national)',
  'Downloaded as CSV, converted to GeoJSON locally.'
) RETURNING id;
```

Use the returned `id` as `--source-id`.

## 2. File shape

A single GeoJSON `FeatureCollection`:

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": { "type": "Point", "coordinates": [44.62, 40.55] },
      "properties": {
        "name": "Example River Monitoring Point",
        "slug": "example-river-monitoring-point",
        "site_type": "river_segment",
        "operational_status": "active",
        "marz": "Lori",
        "municipality": "Alaverdi",
        "data_quality": "provisional",
        "source_name": "Optional per-record override",
        "source_url": "https://example.gov.am/facilities/123",
        "is_demo": false
      }
    }
  ]
}
```

### Geometry

- Must be a GeoJSON `Point`. Other geometry types are rejected.
- Coordinates must be `[longitude, latitude]` in WGS84, and must satisfy
  `-180 <= longitude <= 180` and `-90 <= latitude <= 90`. Anything outside
  that range is **rejected**.
- Coordinates that pass the check above but fall outside Armenia's
  approximate national bounding box produce a **warning**, not a rejection
  — the record is still imported. This catches typos (swapped
  lon/lat, wrong sign) without blocking legitimate edge-of-country or
  cross-border sites.

### Properties

| Property | Required | Notes |
|---|---|---|
| `name` | yes | non-empty string |
| `slug` | yes | non-empty string; must be unique both within the batch and against existing `monitoring_sites` |
| `site_type` | yes | one of: `tailings_facility`, `mine`, `river_segment`, `lake`, `landfill`, `forest_zone`, `other` |
| `marz` | yes | non-empty string |
| `operational_status` | no | one of: `active`, `inactive`, `closed`, `unknown` (default `unknown`) |
| `data_quality` | no | one of: `verified`, `provisional`, `synthetic` (default `provisional`) — see the verification workflow doc for when `verified` is actually honored |
| `municipality` | no | string |
| `source_name` / `source_url` | no | per-record override; if omitted, filled in from the batch's `data_sources` row |
| `is_demo` | no | boolean, default `false` |

A record missing any required property, or with an invalid enum value, is
**rejected** with a specific reason — it does not abort the rest of the
batch.

## 3. Run it

```bash
cd apps/api
python -m app.cli.import_sites --file path/to/sites.geojson --source-id <data-source-uuid> --dry-run
```

Drop `--dry-run` to actually write. Dry-run performs every validation
check (including duplicate-slug and duplicate-checksum lookups against the
live database) but makes zero writes.

## 4. Read the report

The importer always prints a JSON report to stdout:

```json
{
  "file": "sites.geojson",
  "checksum": "…sha256…",
  "source_id": "…",
  "dry_run": true,
  "mode": "dry_run",
  "persisted": false,
  "batch_status": "validated",
  "batch_errors": [],
  "total_records": 2,
  "accepted_records": 1,
  "rejected_records": 1,
  "import_batch_id": null,
  "records": [
    { "index": 0, "slug": "example-river-monitoring-point", "status": "accepted", "errors": [], "warnings": [] },
    { "index": 1, "slug": null, "status": "rejected", "errors": ["missing required property: name"], "warnings": [] }
  ]
}
```

- `mode` is `"dry_run"` or `"real_run"`; `persisted` is `true` only if the
  run actually committed rows. **A dry run always reports `persisted:
  false` and never reports `batch_status: "imported"`** — `"imported"` is
  reserved for a real run that actually wrote rows. A successful dry run
  (at least one record would be importable) reports `batch_status:
  "validated"` instead.
- `batch_errors` — problems with the *file as a whole* (bad JSON, unknown
  `--source-id`, this exact file already imported). Any batch error means
  nothing was validated or written.
- `records[].errors` / `records[].warnings` — per-record outcome. A record
  can have warnings and still be `accepted`.
- Exit code is `0` unless `batch_status` is `"rejected"`, so the command is
  safe to use in a script or CI check.

## 5. Real-run semantics

Without `--dry-run`, the write phase is a single database transaction: all
accepted records, their `monitoring_site_sources` links, and the
`import_batches` summary row are committed together, or none of it is (see
[verification-workflow.md](verification-workflow.md) for why per-record
accept/reject and whole-transaction rollback are different things). A
duplicate-checksum re-import of the exact same file is refused outright,
whether or not `--dry-run` is set.
