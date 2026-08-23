# Data source policy

This document defines what a "data source" is in HAYQ EarthPulse, the
categories of source we recognize, and how the schema is normalized so
provenance is never duplicated or ambiguous.

No real monitoring-site data has been imported as of this milestone. This
document describes the infrastructure that must be in place *before* import
begins.

## The `data_sources` table

Every monitoring site must trace back to at least one row in `data_sources`.
A data source describes *where a dataset came from*, not an individual
record:

| Column | Meaning |
|---|---|
| `name` | Short human-readable name of the dataset/publication |
| `organization` | The organization that published or maintains it |
| `source_url` | Canonical URL for the dataset or publishing page |
| `license_name` / `license_url` | License under which the data is published, if any |
| `retrieved_at` | When *we* retrieved/downloaded this data |
| `publication_date` | When the source itself was published (may predate `retrieved_at` by a lot) |
| `source_type` | One of the six categories below |
| `geographic_scope` | Free-text description of coverage, e.g. "Armenia (national)", "Lori Marz", "Debed River basin" |
| `notes` | Free-text caveats, methodology notes, contact info |
| `checksum` | Optional SHA-256 of a reference document (e.g. a PDF report) describing the source itself |

## Source type taxonomy

`source_type` must be one of exactly six values. This taxonomy is the basis
for the verification policy in [verification-workflow.md](verification-workflow.md):

1. **`official_government`** — a ministry, state agency, municipal
   government, or other official state body (e.g. Armenia's Ministry of
   Environment, the Statistical Committee).
2. **`international_organization`** — UN agencies, the World Bank, EU
   bodies, and similar multilateral organizations.
3. **`peer_reviewed_research`** — findings published in a peer-reviewed
   journal or a formally reviewed academic/technical report.
4. **`company_disclosure`** — a company's own environmental disclosure,
   compliance filing, or sustainability report about its own operations
   (e.g. a mining company disclosing a tailings facility).
5. **`ngo_open_data`** — an NGO, open-data portal, or civil-society
   organization not covered by the categories above.
6. **`unverified_community_report`** — a crowdsourced or informal report
   with no institutional backing. Always treated as the least trustworthy
   category; see the verification rule below.

## Normalization notes

This schema introduces three new tables without duplicating fields that
already exist elsewhere:

- **`data_sources`** is the single place source-descriptive fields
  (name, organization, URL, license, type, scope) live.
- **`import_batches`** records *one row per attempted import run* of a
  file — filename, checksum, outcome, and a full validation report. It
  references `data_sources` by ID; it does not repeat source fields.
- **`monitoring_site_sources`** is a many-to-many join between
  `monitoring_sites` and `data_sources`. It deliberately holds only
  relationship-specific fields (`source_record_id`, `evidence_url`,
  `verification_notes`, `verified_at`) — never source-descriptive fields,
  which are always reached through the `data_source_id` foreign key.

**Legacy fields on `monitoring_sites`.** `monitoring_sites.source_name` and
`monitoring_sites.source_url` predate this milestone (added when a site had
at most one implicit source). They are kept, unchanged, for backward
compatibility with the existing API contract, and the importer now
auto-populates them from the batch's `data_sources` row when a feature
doesn't supply its own. They are a convenience denormalization of the
*first* linked source, not a second source of truth — `GET
/v1/sites/{id}/sources` is authoritative for the full, possibly
multi-source, provenance of a site. A future milestone may deprecate these
two columns once all frontend surfaces read from the provenance endpoint
directly.

## Licensing and attribution

Every `data_sources` row should record `license_name`/`license_url` when the
source publishes one. If a source has no explicit license, say so in
`notes` rather than leaving it silently blank — an absent license is a
legal fact worth recording, not an oversight to paper over.
