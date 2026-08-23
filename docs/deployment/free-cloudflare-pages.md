# Free static demo deployment (Cloudflare Pages) — Milestone 6A-Free

A fully static, read-only proof-of-concept snapshot of HAYQ EarthPulse's
Artsvanik pilot site, deployable on **Cloudflare Pages' free tier** with
**zero paid runtime services**: no FastAPI, no PostgreSQL/PostGIS, no
Docker, no R2, no Cloudflare Containers, no Workers Paid plan, and no
custom domain required.

This is a separate build mode, not a replacement. The existing full local
stack (Next.js + FastAPI + PostgreSQL/PostGIS via Docker Compose) is
unchanged and keeps working exactly as before — see the root
[README.md](../../README.md). Nothing in this document should be run
against it.

**This milestone builds and verifies the static output locally. It does
not deploy anything.** Running `wrangler deploy` or creating any
Cloudflare resource is a deliberate, separate, later step.

## The two modes

| | Full local mode | Static demo mode |
|---|---|---|
| Frontend | Next.js (`next start` / standalone server) | Next.js static export (`output: "export"`) |
| Backend | FastAPI, live | none |
| Database | PostgreSQL/PostGIS, live | none |
| Data source | live API (`@/lib/api` → `ApiDataProvider`) | frozen `snapshot.json` (`@/lib/api` → `StaticSnapshotDataProvider`) |
| Build command | `npm run build` | `npm run build:demo` |
| Output | `.next/standalone` (server) | `out/` (static files) |
| Env flag | *(none)* | `NEXT_PUBLIC_DEMO_MODE=static` |

Every component (`OverviewTab`, `SatelliteComparisonTab`, `EvidenceTab`,
`TechnicalDetailsTab`, `MapView`, `SidePanel`, ...) calls the same
functions from [`apps/web/lib/api.ts`](../../apps/web/lib/api.ts) in both
modes. That one file is the only place that decides which
`DataProvider` implementation is active
([`apps/web/lib/providers/`](../../apps/web/lib/providers/)); no component
branches on demo mode itself. The app shell
([`Dashboard.tsx`](../../apps/web/components/Dashboard.tsx)) has exactly
one additional check, to swap the live backend-status indicator for the
static-demo banner and skip health/ready polling.

## What's in the snapshot

The static build ships one frozen, sanitized copy of the currently-approved
Artsvanik presentation data:

- The Artsvanik site record (provisional status, both source citations)
- **2** source citations with public URLs (World Bank, ZCMC)
- **14** satellite scene metadata summaries (Sentinel-2 catalog entries —
  metadata only, never imagery)
- **3** scene quality-assessment summaries (SCL cloud/shadow/snow
  statistics)
- **1** completed exploratory spectral comparison run (NDVI/NDWI/MNDWI/
  NDMI/NBR, descriptive statistics, and all required disclaimers)
- **20** approved derived PNG preview artifacts (RGB/false-color
  before/after, 5 indices × before/after/difference, valid-pixel mask)

Everything else is deliberately excluded — see "Excluded content" below.

Files:

- [`apps/web/public/demo/data/snapshot.json`](../../apps/web/public/demo/data/snapshot.json) — the frozen data
- [`apps/web/public/demo/artifacts/*.png`](../../apps/web/public/demo/artifacts/) — the 20 registered PNGs, named `<artifact-id>.png`
- [`apps/web/scripts/snapshot.schema.json`](../../apps/web/scripts/snapshot.schema.json) — the documented shape of `snapshot.json`

## Excluded content

Never present anywhere in `snapshot.json`, the copied PNGs, or the built
`out/` directory:

- Database credentials, `.env` contents, `DATABASE_URL`, `POSTGRES_PASSWORD`
- PostgreSQL dumps or backups (`infrastructure/backups/`)
- Archived source PDFs/HTML with unclear redistribution rights
  (`docs/research/archive/` — only its `README.md` pointer is ever
  referenced, never the archived files themselves)
- Signed satellite URLs or SAS tokens
- Local filesystem paths (Windows or otherwise)
- Raw STAC JSON / provider-internal fields (`asset_names`,
  `scl_asset_url`, `band_asset_urls`, `matched_planetary_computer_items`)
- Full satellite raster data (only the 20 already-rendered preview PNGs)
- Temporary files, internal logs
- CLI/import functionality (`apps/api/app/cli/` is backend-only and is
  never part of the frontend build)

`scripts/build-demo-snapshot.mjs` sanitizes these fields at snapshot-build
time (not just hides them in the UI), `scripts/validate-demo-snapshot.mjs`
checks the snapshot never regains them, and
`scripts/security-scan-static-output.mjs` checks the final built `out/`
directory the same way. See requirement 13's list, reproduced in that
script.

## Building and verifying locally

All commands run from `apps/web/`.

```bash
# 1. Normal build (full local mode) -- unaffected by any of this
npm run build

# 2. Static demo build -- produces ./out
npm run build:demo

# 3. Validate the frozen snapshot + all 20 artifact checksums
npm run demo:snapshot:validate

# 4. Scan the built static output for forbidden content
npm run demo:scan

# 5. Serve ./out locally and open it in a browser
npm run demo:serve
# -> http://localhost:4173
```

`npm test` also runs the automated versions of steps 3–4 plus integration
tests that render the real tab components against the real `snapshot.json`
(no mocked `@/lib/api`), so a broken snapshot or a stray API call fails CI
without needing a browser.

## Deploying to Cloudflare Pages (free tier)

**Not performed as part of this milestone.** When you're ready:

- **Project name:** `hayq-earthpulse-demo`
- **Build command:** `npm run build:demo` (run from `apps/web/`)
- **Build output directory:** `apps/web/out`
- **Root directory** (if connecting the whole monorepo): `apps/web`
- **Environment variables:** none required — `NEXT_PUBLIC_DEMO_MODE` is
  set by `build:demo` itself (via `scripts/build-demo.mjs`), not read from
  Cloudflare's dashboard.
- **Resulting URL:** `https://hayq-earthpulse-demo.pages.dev` (Cloudflare
  Pages' free `*.pages.dev` subdomain — no custom domain needed or
  configured)

Cloudflare Pages reads `apps/web/public/_headers` and
`apps/web/public/robots.txt` automatically from the output directory (they
get copied into `out/` by `next build`) — no separate configuration step.

### Option A — manual upload (no Git required)

1. Run `npm run build:demo` locally (from `apps/web/`).
2. In the Cloudflare dashboard: **Workers & Pages → Create → Pages →
   Upload assets**.
3. Project name: `hayq-earthpulse-demo`.
4. Drag-and-drop (or select) the contents of `apps/web/out/`.
5. Deploy. Cloudflare assigns the `pages.dev` URL immediately.

### Option B — Git-based deployment (auto-deploy on push)

1. Push this repository to GitHub/GitLab (the frontend is a subdirectory
   of a larger monorepo — that's fine, see "Root directory" below).
2. In the Cloudflare dashboard: **Workers & Pages → Create → Pages →
   Connect to Git**, select the repository.
3. Framework preset: **None** (this is a custom static export, not a
   Cloudflare-managed Next.js runtime build).
4. Root directory: `apps/web`.
5. Build command: `npm run build:demo`.
6. Build output directory: `out`.
7. Save and deploy. Every push to the connected branch triggers a new
   build automatically.

### Rollback procedure

Cloudflare Pages keeps every previous deployment. In the dashboard:
**Workers & Pages → hayq-earthpulse-demo → Deployments**, find the last
known-good deployment, open its **⋯** menu, and choose **Rollback to this
deployment** — this repoints the production `pages.dev` URL to that
deployment's already-built assets immediately, with no rebuild. This works
for both the manual-upload and Git-based options above, since Cloudflare
Pages versions every deployment either way.

## Updating the frozen snapshot later

The snapshot is a deliberate point-in-time freeze, not something that
regenerates automatically. To publish a newer approved snapshot:

1. Ensure the local full-stack (Docker Compose) is running with the data
   you want to freeze — see the root [README.md](../../README.md).
2. From `apps/web/`, run:
   ```bash
   npm run demo:snapshot:build
   ```
   This re-fetches the current data for the Artsvanik site from the live
   local API (`http://localhost:8000` by default; override with
   `HAYQ_API_URL`), re-sanitizes it, verifies each derived PNG's checksum
   against what the API reports, and overwrites
   `apps/web/public/demo/data/snapshot.json` and
   `apps/web/public/demo/artifacts/*.png`.
3. Run `npm run demo:snapshot:validate` to confirm the new snapshot is
   well-formed and every artifact checksum matches.
4. Run `npm run build:demo && npm run demo:scan` to rebuild and re-scan
   the static output.
5. Commit the updated `apps/web/public/demo/` contents.
6. Redeploy via whichever of Option A/B above you're using. The new
   `snapshot.json` and PNGs simply replace the previous ones in the next
   deployment; the old deployment remains available for rollback as
   described above.

If a second site or a different milestone's data is ever approved for the
static demo, extend `scripts/build-demo-snapshot.mjs` and
`scripts/snapshot.schema.json` deliberately — don't hand-edit
`snapshot.json` directly, so the checksum/sanitization guarantees above
keep holding.

## Required wording preserved in both modes

Unchanged from the full local application (see
[`spectralComparison.ts`](../../apps/web/lib/spectralComparison.ts) and
[`OverviewTab.tsx`](../../apps/web/components/tabs/OverviewTab.tsx)):

- "Exploratory analysis — not an environmental or safety conclusion."
- "This AOI is not the facility boundary, impact zone, or risk zone."

Added for static demo mode specifically
([`DemoModeBanner.tsx`](../../apps/web/components/DemoModeBanner.tsx)):

- "Proof-of-concept snapshot · 1 pilot site · Public satellite data"
- "This is a static demonstration snapshot, not live national monitoring."
