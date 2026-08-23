# Verification workflow

How a site earns the right to be shown as `"data_quality": "verified"` in
the API, and how that differs from being merely *imported*.

## Why this exists

Importing a record and verifying it are different acts. A file full of
government-sourced points can be imported cleanly and still contain a
transcription error; a single crowdsourced tip can turn out to be exactly
right. HAYQ EarthPulse treats "verified" as a claim about **evidence**, not
about *how the row got into the database*.

## The six source categories, and how much they're trusted

Defined on `data_sources.source_type` (see
[data-source-policy.md](data-source-policy.md) for full definitions):

| Category | Counts toward "sufficient verification"? |
|---|---|
| `official_government` | yes |
| `international_organization` | yes |
| `peer_reviewed_research` | yes |
| `company_disclosure` | yes |
| `ngo_open_data` | yes |
| `unverified_community_report` | **no** |

Every category except `unverified_community_report` can back a "verified"
site. A community report can still support a site's page (as one of
possibly several `monitoring_site_sources` rows, visible in the Data
Provenance section) — it just can never, on its own, make the site display
as `verified`.

## The rule, precisely

A site is displayed as `"data_quality": "verified"` if and only if:

1. its stored `data_quality` is `verified`, **and**
2. it has at least one `monitoring_site_sources` row where:
   - `verified_at` is not null (a human reviewer signed off), **and**
   - the linked `data_sources.source_type` is not
     `unverified_community_report`.

This is enforced in `app/services/monitoring_site.py` (`_effective_data_quality`)
**at read time**, every time the API serializes a site — not trusted from
whatever value happens to be stored. If condition 2 isn't met, the API
reports `provisional` regardless of what's stored in the column. This means
a bad manual edit, a bug in some future import path, or a stale value can
never cause an unverified site to display as verified: the guarantee lives
in one place, on every read, not in every writer.

`supporting_source_count` and `last_verified_at` are always reported
alongside `data_quality` (see `GET /v1/sites`, `GET /v1/sites/{id}`, and
`GET /v1/sites/{id}/sources`) so the frontend's Data Provenance section can
show *why* a site is or isn't verified, not just the final label.

## What the importer does — and doesn't — do

`python -m app.cli.import_sites` creates a `monitoring_site_sources` row
for every accepted record, linking it to the batch's `data_source_id`. It
never sets `verified_at`. This is deliberate: importing is an automated,
bulk, syntactic process; verification is a manual, evidentiary judgment
that a specific reviewer makes about a specific site. A freshly-imported
record — even one with `data_quality: verified` in its source file — will
display as `provisional` until a human verifies it, per the rule above.

## The manual verification step (not yet automated)

This milestone ships the data model and the display rule, not a
verification UI or API. Until one exists, a reviewer marks a site verified
by updating its `monitoring_site_sources` row directly:

```sql
UPDATE monitoring_site_sources
SET verified_at = now(),
    verification_notes = 'Cross-checked against the ministry PDF, page 12.'
WHERE monitoring_site_id = '<site-uuid>'
  AND data_source_id = '<data-source-uuid>';
```

A future milestone should replace this with an authenticated review
endpoint/UI — tracked as follow-up work, not built here, since this
milestone's scope is the ingestion and provenance *infrastructure*, not an
admin surface.

## Evidence beyond the primary source

`monitoring_site_sources.evidence_url` and `.source_record_id` let a
reviewer attach corroborating material (a satellite image, a second
document, the original dataset's own row ID) without needing a second
`data_sources` row — useful when the "evidence" is a specific page or
record within an already-registered source, not a new source in its own
right.
