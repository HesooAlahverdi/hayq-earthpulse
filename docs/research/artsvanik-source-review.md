# Artsvanik Tailings Storage Facility — source review and coordinate verification

**Status: research and validation only. Nothing in this document has been imported into the production database.** This is the record required before Milestone 4B-2 (or later) attempts a real import of this single candidate site.

- Prepared: 2026-08-22
- Candidate site: Artsvanik Tailings Storage Facility (Artsvanik TSF), operated by Zangezur Copper Molybdenum Combine CJSC (ZCMC)
- Related files: [`data/candidates/artsvanik.candidate.geojson`](../../data/candidates/artsvanik.candidate.geojson), [`data/candidates/artsvanik.validation.json`](../../data/candidates/artsvanik.validation.json)
- Archived sources: [`docs/research/archive/`](archive/)

## 1. Sources

| # | Source | Retrieved | Archived as | SHA-256 | Licensing |
|---|---|---|---|---|---|
| 1 | *Armenia: Strategic Mineral Sector Sustainability Assessment*, The World Bank (Energy & Extractives), prepared by Swedish Geological AB with SLR Consultants Ltd., AVAG Solutions Ltd., AUA Center for Responsible Mining, AUA Turpanjian Center for Policy Analysis. April 2016. © The World Bank, 2016. ISBN 978-9939-831-95-4. Distributed via EITI Armenia. | 2026-08-22 | `archive/strategic-mineral-sustainability-assessment.pdf` | `1efacfea84fa28eb121fe5abde31ba9325a3bde8d1a101be913c67367cb6e680` | No explicit open-license statement found in the retrieved copy (see §7) |
| 2 | *Sustainability Report 2024*, Zangezur Copper Molybdenum Combine CJSC. | 2026-08-22 | `archive/zcmc-sustainability-report-2024.pdf` | `22fad3a5e411552b451aaf8a6d0304967004bf43616142619e60b200fa084d13` | No explicit license statement found |
| 3 | ZCMC tailings facility gallery page, `zcmc.am/en/gallery/tailings-facility` | 2026-08-22 | `archive/zcmc-tailings-facility-page.html` | `1094dd8769d080e5034f9ca3cde6ecb677667750ee5f66c89dd0230fa144e999` | Not stated |
| 4 | EITI Armenia "Helpful materials" index, `eiti.am/en/helpful-materials` | 2026-08-22 | `archive/eiti-helpful-materials-page.html` | `9f91b516ff396c8d49fe9f3e3f3470299df29246c3bc2e24b2d522b7061f143f` | Not stated; page only indexes source #1 and unrelated geological reference maps — it contains no Artsvanik-specific content |

All four are archived as retrieved, in full, under `docs/research/archive/`, plus one derived asset:
`archive/strategic-assessment-p115-artsvanik-location-image.png` — a rendering of source #1's own page 115, which embeds a labelled Google Earth image of the facility (see §5). Rendered locally from the archived PDF with PyMuPDF; not re-fetched from Google.

Page citations below use each document's own printed page numbers (the footer numbers visible when reading the PDF), not raw PDF page indices, except where noted.

## 2. Extracted factual claims

Every row cites the exact source and page. Nothing here has been paraphrased into a stronger claim than the source supports.

| Claim | Value | Source | Page |
|---|---|---|---|
| Names | "Artsvanik" (source #1 body text, source #3); "ARTSVANIK TSF" (source #1 profile heading, all-caps); "Artsvanik Tailings Storage Facility" (source #2, full form); "ARTSVANIK's" — a **separate, smaller, closed** facility described in the same table (see §2.1) | #1, #2 | #1 p.114 heading; p.87 Table 8.2 row 1; #2 p.13 |
| Operator | Zangezur Copper Molybdenum Combine (ZCMC) CJSC | #1, #2, #3 | #1 p.114–119; #2 throughout; #3 |
| Operational status | Active / operational — tailings are currently piped to the facility; distinct from the "Artsvanik's area" facility that closed in 2008 (see §2.1) | #1, #3 | #1 p.87 Table 8.2; #3 |
| Commissioning year | **1977** — "this facility has been in operation since 1977" | #2 | #2 pp.120–121 |
| Design method | Upstream raise method; overall dam height ≈110 m (lower slope sector) + ≈55 m (upper slope sector) | #1 | #1 p.117 |
| Rate of rise | ~6 m/year, potentially increasing to ~10 m/year | #1 | #1 p.117 |
| Reported capacity (2016, design) | 310 Mm³ "for the original design" | #1 | #1 p.117 (table: p.87) |
| Reported capacity (2024, ZCMC's own figures) | "initially designed to hold up to 377 million cubic meters of tailings, with an approved operational limit of 325 million cubic meters" | #2 | #2 pp.120–121 |
| Reported stored volume | 270.0 Mm³ actual, **as of 1 January 2014** (Table 8.2 caption) | #1 | #1 p.87 |
| Nearby river | The decant tunnel "discharges directly into the River Okhtar (also referred to as the River Artsvanik)" (#1); ZCMC's 2024 report separately names the "Artsvanik River" (the gorge the facility sits in) and the **Achanan River** as the receiving water for TSF pond wastewater discharge (#2) | #1, #2 | #1 p.117; #2 pp.120–121, pp.114–115, p.159 |
| Nearby communities | "lower (southern) slope sector lies directly above the village of Syunik" (#1); facility sits in the territory of Kapan community (#3); "located about 5 kilometers northeast of Kapan" (#2) | #1, #2, #3 | #1 p.117; #2 pp.120–121; #3 |
| Distance from Kajaran plant | "roughly 27 kilometers straight-line distance from the Artsvanik Tailings Storage Facility" (#2); "located about 32 km from the plant", reached by pipeline (#3) — these are two different measurements (straight-line vs. pipeline route), not a contradiction | #2, #3 | #2 pp.12–13; #3 |
| Coordinates (as published) | "Dam toe (approximate) 626094.00 m E, 4341351.00 m N, (UTM Zone 38S)" | #1 | #1 p.115 |
| Original CRS as stated | "UTM Zone 38S" — ambiguous, investigated in §3 | #1 | #1 p.115 |
| Seismic/structural monitoring | 49 manual piezometers, 10 online piezometers, 24 deformation indicators, plus vibration sensors, installed by 2024 | #2 | #2 pp.120–121 |
| Restoration | 20 hectares restored near the Artsvanik TSF (2024); closure-cover optimization study completed 2024 | #2 | #2 pp.124–125 |
| Regulatory history | Administrative penalties recorded for "continuous wastewater discharges from Artsvanik TSF to the Achanan River" | #2 | #2 pp.158–159 |
| Not found in any source | Precise present-day (2024/2025/2026) stored volume; a formal secondary name/ID register; the dam's exact footprint/boundary polygon | — | — |

### 2.1 A naming caution the sources themselves raise

Source #1's Table 8.2 (p.87–88) lists **two separate rows** under "Artsvanik":

1. **"Artsvanik", Syunik, Kajaran (Cu, Mo) ore, status active** — designed 310 Mm³, actual 270.0 Mm³ (as of 1 Jan 2014). This is ZCMC's main, currently-operating facility and the subject of this review.
2. **"Artsvanik's [area]", Syunik, Kapan (Cu) ore, status closed (2008)** — designed 1.1 Mm³, actual 1.0 Mm³, footnoted "In operation 2004–2008 in area of the Artsvanik tailings dam" (p.88).

These are **not the same facility**. Row 2 describes a small, closed, separate deposit that processed ore from the (different) Kapan mine, sited near but not identical to the main Artsvanik TSF. The candidate GeoJSON in this milestone describes facility **#1 only**. This distinction is recorded here specifically so a future importer or reviewer does not conflate the two under one name.

## 3. Coordinate investigation

### 3.1 The problem

Source #1, p.115, states: **"Dam toe (approximate) 626094.00 m E, 4341351.00 m N, (UTM Zone 38S)"**.

Armenia lies entirely within the *northern* hemisphere, in UTM zone 38 (42°E–48°E covers it). A literal "38S" reading — zone 38, **southern** hemisphere — would be geographically wrong for an Armenian site. But UTM zone labels are also commonly written with an **MGRS latitude-band letter** rather than a hemisphere indicator: in that scheme "S" denotes the band **32°N–40°N**, not the southern hemisphere. Armenia's latitude range (≈38.8°N–41.3°N) falls almost entirely inside that "S" band. This is a well-known, easy source-document ambiguity, and the task instructions explicitly warn against assuming "S" means southern hemisphere without checking. Per instruction, no CRS was chosen silently — every plausible reading was computed and checked against real geography before selecting one.

### 3.2 All interpretations computed

Using `pyproj` (temporarily installed for this research only — not added to the project's dependencies) against the literal easting/northing `626094.00, 4341351.00`:

| # | Interpretation | CRS | Result (lon, lat) | Geographic plausibility |
|---|---|---|---|---|
| A | UTM zone 38, **northern** hemisphere (standard reading if "S" is an MGRS band letter, not a hemisphere flag) | EPSG:32638 (WGS84 / UTM zone 38N) | **46.460532°E, 39.212288°N** | Inside Armenia; inside Syunik marz; ~5 km from Kapan; ~1 km from the village of Syunik — see §3.3 |
| B | UTM zone 38, **literal southern hemisphere** | EPSG:32738 (WGS84 / UTM zone 38S) | 46.799586°E, −51.065497°S | **Southern Ocean**, roughly south of the Kerguelen Islands. Nowhere near land. **Rejected.** |
| C | Northing double-counts the 10,000,000 m southern-hemisphere false northing (sanity check for a transcription-style error) | — | −136.798°E, 51.029°N | North Pacific / British Columbia coast. **Rejected.** |
| D | Adjacent zone 37N (in case the source's zone number itself was a typo) | EPSG:32637 | 40.4605°E, 39.2123°N | Eastern Turkey, ~400 km from Armenia's mining region. **Rejected.** |
| E | Adjacent zone 39N (same check, other direction) | EPSG:32639 | 52.4605°E, 39.2123°N | Turkmenistan/Iran border area. **Rejected.** |

No "Arm WGS" or Gauss-Kruger (Pulkovo 1942) interpretation was found to be supported by the source text: the source explicitly labels the value "UTM Zone 38S", and Gauss-Kruger 6°-zone eastings are conventionally written with the zone number prefixed to the easting (e.g. a zone-8 Gauss-Kruger easting would read like `8626094`, not `626094`). The literal value `626094` is a normal, unprefixed UTM easting, consistent only with interpretation A.

**Interpretation A is the only one that lands anywhere near Armenia, let alone near Kapan and Artsvanik.** Per the task's instruction, all geographically implausible readings (B, C, D, E) are rejected outright rather than silently discarded — they are kept in this table specifically so the rejection is auditable.

### 3.3 Cross-checking interpretation A against independent, openly-licensed data

To avoid "copying a coordinate from Google Maps" ungoverned, independent reference points were retrieved from **OpenStreetMap via the Nominatim search API** (`nominatim.openstreetmap.org`, ODbL 1.0 license, `Data © OpenStreetMap contributors`), each recorded here with its retrieval method:

- **Provider:** OpenStreetMap / Nominatim
- **Retrieved:** 2026-08-22
- **Method:** `GET https://nominatim.openstreetmap.org/search?q=<place>,Armenia&format=json`, one query per place name below, `curl` with a descriptive `User-Agent` per Nominatim's usage policy, one request per second
- **Terms:** ODbL 1.0 (attribution + share-alike for derived databases); used here only to retrieve reference point coordinates for a plausibility check, not to redistribute OSM data

| Place (OSM name) | OSM coordinates (lon, lat) | Distance from candidate A | Bearing from that place to candidate A | Cross-check against source text |
|---|---|---|---|---|
| Syunik village (Սյունիք) | 46.466508, 39.204908 | **0.97 km** | 328° (NNW) | Source #1 (p.117): the dam's lower slope "lies directly above the village of Syunik" — matches: candidate A sits <1 km north-northwest of the village |
| Kapan (Կապան) | 46.398970, 39.212705 | **5.32 km** | 90° (E) | Source #2: "located about 5 kilometers northeast of Kapan" — distance matches closely; bearing is E rather than NE in this calculation (see §6, open item) |
| Artsvanik village (Արծվանիկ) | 46.473542, 39.261699 | 5.60 km | 192° (SSW) | Facility is named after, but sits south of, the village — plausible (tailings facilities are commonly downstream/downslope of their namesake settlement) |
| Kajaran (Քաջարան) | 46.155400, 39.151013 | **27.23 km** | 75° | Source #2 (p.13): "roughly 27 kilometers straight-line distance from the Artsvanik Tailings Storage Facility" — **matches to within 0.3 km** |
| Achanan (Աճանան) river/peak | multiple OSM features in the same valley system (39.26–39.33°N, 46.29–46.43°E) | 8–20 km (nearest queried node) | — | Confirms an "Achanan"-named river/peak exists in the same watershed named in source #2 as the TSF's discharge receiver; exact river-channel proximity to the dam was not measured (a line feature, not a point) |

The 27.23 km match to Kajaran and the sub-kilometer match to Syunik village are the strongest independent confirmations: both are precise, source-stated numbers computed against a completely different reference dataset (OSM), and both land within a few hundred metres to a few hundred metres of the source's own claim.

### 3.4 Visual cross-check against the source's own published map

Source #1, p.115, embeds its own labelled satellite image ("Image source: Google Earth" — the source document's own citation, not a fresh Google Maps lookup performed for this review). It was rendered directly from the archived PDF (`docs/research/archive/strategic-assessment-p115-artsvanik-location-image.png`, via PyMuPDF, no external map service called) and visually inspected:

- The image shows a clear tailings pond, a labelled "TSF top surface (beach)", "TSF wall raise (tailings)", and "Pond decant discharge point" — consistent with the dam profile described in §2.
- A settlement labelled **"Achanan"** sits immediately next to the pond — matching the Achanan River named in source #2.
- **"Syunik"** is labelled at the lower/southeast edge of the image, directly below the dam structure — matching source #1's own text ("lies directly above the village of Syunik") and matching the 0.97 km/328° OSM cross-check in §3.3.
- **"Spitakashen"** is labelled further south.
- Road labels M17, M-2, H45, and European route E117 appear, consistent with the real regional road network in southern Syunik.

This image corroborates interpretation A independently of the OSM lookups (different provider, same document, no coordinate was pulled from it — it is only a visual sanity check).

### 3.5 Selected coordinate

**Interpretation A is adopted: 46.460532°E, 39.212288°N (from EPSG:32638 → EPSG:4326).** It is the only interpretation that lands in Armenia at all, and it is corroborated by four independent distance/bearing checks (§3.3) plus a direct visual match to the source's own published map (§3.4). It is recorded as a **`dam toe (approximate)`** location — the source's own qualifier — not as a facility footprint or centroid, and the candidate file marks it `provisional`, never `verified`.

## 4. What this candidate is, and is not

- This is a **candidate**, not an import. `data/candidates/` is outside the importer's normal input path convention (`data/samples/` for schema examples, real batches supplied ad hoc); nothing here is auto-imported by any process.
- `data_quality` is `provisional` in the candidate file and must stay that way until a human reviewer completes the verification workflow in [`docs/verification-workflow.md`](../verification-workflow.md) — i.e., until a `monitoring_site_sources` row exists with `verified_at` set against a trusted `source_type`. Per that policy, the API would downgrade a premature `"verified"` claim to `"provisional"` automatically even if one were set — but this file is not relying on that safety net; it simply never claims verified status.
- The GeoJSON contains **no capacity or stored-volume figures** in its importable properties, because the importer's schema (`MonitoringSite`) has no column for them yet, and inventing a single "current" figure by picking between the 2016 figure (270.0 Mm³, 2014 data) and the 2024 figures (design 377 Mm³ / approved limit 325 Mm³) would misrepresent sources that measured different things at different times. Both are preserved, correctly attributed and dated, in the candidate's citation metadata and in this document (§2) — nothing is silently dropped, but nothing is silently merged either.

## 5. Uncertainty and remaining verification requirements

Before this candidate could move from `provisional` toward `verified`:

1. **Coordinate precision.** The source itself calls the point "approximate" and identifies it only as the "dam toe" — not a facility centroid or a surveyed benchmark. A GPS survey point or an official facility boundary polygon from ZCMC or a licensed surveyor would be a materially better source than this desk-based reprojection.
2. **Kapan bearing discrepancy.** ZCMC's report describes the facility as "northeast" of Kapan; the computed bearing from the Kapan point used here is closer to due east (90°). The distance (5.3 km) matches well; the compass direction in the source prose does not match precisely. This likely reflects descriptive rounding in the source rather than a coordinate error (every other check aligns tightly), but it should be resolved by a reviewer with access to a authoritative Kapan reference point or the original site map, not asserted away here.
3. **No current (2025/2026) volume or capacity figure exists in either source.** The most recent available figures are dated 2014 (volume) and undated-but-published-2024 (capacity limits). A verified record should cite a dated, current figure if one is imported.
4. **No facility boundary/footprint geometry was found or is included** — only the single "dam toe" point. `MonitoringSite.boundary` is left absent in the candidate.
5. **Licensing of the two PDF sources is not confirmed** (§7). The archived copies here are treated as working/citation copies for internal research, not as redistributable assets.
6. **The importer's schema has no field for capacity, stored volume, or facility-level citations.** If this candidate is ever promoted to a real import, either those fields stay undocumented in the database (with full detail remaining only in this markdown file, referenced via `source_url`), or a future migration should add them — a decision for whoever runs that import, not this milestone.

## 6. Sources by page — quick index

- World Bank Strategic Assessment (source #1): pp. viii, xi, 87–89, 98, 103, 113–114, **114–119** (dedicated Artsvanik TSF profile, including the coordinate on p.115), 129 (appendix cover).
- ZCMC Sustainability Report 2024 (source #2): pp. 12–13, 16–17, 51 *(PDF page index; report's own two-up page footer not legible at this location)*, 100–101, 114–115, 120–121, 124–125, 158–159, 168–169.
- ZCMC tailings-facility page (source #3): full page (single-page HTML, no pagination).
- EITI Armenia helpful-materials page (source #4): full page; contains no Artsvanik-specific content, listed only because it is the index page that links to source #1.

## 7. Licensing note

Neither PDF displays an explicit open-content license (e.g. CC BY) on the pages reviewed. Source #1 is a World Bank-commissioned report distributed publicly via EITI Armenia; source #2 is a corporate sustainability report distributed publicly by ZCMC. Both were downloaded and archived here (§1) for internal research, citation, and checksum-based duplicate-detection purposes. Redistribution or publication of the full archived copies beyond this project's internal use has not been confirmed and should be checked against each publisher's actual terms before doing so.

As of Milestone 4B-2, the four archived files under `archive/` (both PDFs, both HTML pages, and the rendered PNG) are excluded from version control via `.gitignore` for exactly this reason — see [`archive/README.md`](archive/README.md), which is itself tracked and reproduces the URL/title/publisher/retrieval-date/checksum metadata so nothing needed for citation is lost. The `data_sources` rows registered from this review (Milestone 4B-2) likewise store `license_name`/`license_url` as `null` rather than inventing a license — see the `data-source-policy.md` note on that table.
