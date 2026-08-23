# Database backups

Timestamped `pg_dump` backups of the `hayq_earthpulse` database, taken
before any real (non-synthetic) data is written — starting with the
Artsvanik import in Milestone 4B-2.

## Storage location

Backups live in `infrastructure/backups/` — **not** under `apps/web/public/`
or any other path the Next.js app serves over HTTP, so a backup file is
never reachable as a public web asset. This directory is excluded from
version control (see `.gitignore`); backup files stay local only.

## Creating a backup

Run from the repository root, with the stack up (`docker compose up -d`):

```bash
TS=$(date -u +"%Y%m%dT%H%M%SZ")
docker compose exec -T db pg_dump -U hayq -d hayq_earthpulse -F c > "infrastructure/backups/hayq_earthpulse_${TS}.dump"
```

Notes on this command:

- `-F c` (custom format) — compressed, and restorable with `pg_restore`
  either as a full restore or selectively (single table, schema-only, etc).
- No password appears in the command, the resulting filename, or any
  logged output: `pg_dump` runs *inside* the `db` container via `docker
  compose exec`, authenticating over the container's local Unix socket,
  which the image's default `pg_hba.conf` trusts for local connections —
  no `-h`/`--host` flag, no `PGPASSWORD`, no credential ever passed on a
  command line that could land in shell history or a process list.
- The filename contains only a UTC timestamp — no username, password, or
  connection string.

## Verifying a backup

```bash
docker compose exec -T db pg_restore --list < infrastructure/backups/hayq_earthpulse_<timestamp>.dump
```

Lists the archive's table of contents without restoring anything —
confirms the file is a well-formed dump before you trust it.

## Restoring a backup

**This restores into the existing `db` container/volume — it does not
delete, reset, or recreate the Docker volume.** Restoring into a database
that already has the same tables will fail on conflicts unless you drop the
conflicting objects first; for a clean restore onto an empty schema:

```bash
# 1. (Only if the target tables already have data you want replaced --
#    otherwise skip straight to step 2) drop and recreate the public schema:
docker compose exec -T db psql -U hayq -d hayq_earthpulse -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

# 2. Restore
docker compose exec -T db pg_restore -U hayq -d hayq_earthpulse --no-owner < infrastructure/backups/hayq_earthpulse_<timestamp>.dump
```

Step 1 is destructive to whatever is currently in the database — only run
it deliberately, and never as a routine step. Restoring alongside existing
data (without step 1) is also possible for a partial/selective restore
using `pg_restore`'s `--table=`/`--schema-only` flags; see `pg_restore
--help`.

## Backups taken

| File | Taken | Context |
|---|---|---|
| `hayq_earthpulse_20260822T145602Z.dump` | 2026-08-22 14:56:02 UTC | Pre-import baseline — taken immediately before the Milestone 4B-2 Artsvanik import. Schema only (all tables empty) at this point. |
| `hayq_earthpulse_20260822T155556Z.dump` | 2026-08-22 15:55:56 UTC | Pre-ingestion baseline for Milestone 5A — taken after the `0003_satellite_scenes` migration but before any real (non-dry-run) `discover_scenes` ingestion. Contains the one Artsvanik `monitoring_sites` row (still `provisional`) and zero `satellite_scenes`/`site_scene_links`/`scene_discovery_runs` rows. |
| `hayq_earthpulse_20260822T180706Z.dump` | 2026-08-22 18:07:06 UTC | Pre-persistence baseline for Milestone 5B-1 — taken after the `0004_scene_quality_assessments` migration but before any real (non-dry-run) `assess_scene_quality` persistence. Contains the one Artsvanik `monitoring_sites` row (still `provisional`), 14 `satellite_scenes` rows, 3 `scene_discovery_runs` rows, and zero `scene_quality_assessments` rows. |
