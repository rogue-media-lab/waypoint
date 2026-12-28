# AGENTS.md — Waypoint

Read this first if you're an AI agent. Humans get the [README](./README.md).

## What this is

SQLite-backed CLI for shop-floor vehicle service tracking. VIN decoding,
job recording, labor times, parts, procedures, inventory, hours reports,
and a cron watchdog that posts to Discord. Designed for hands-free, instant
(zero-LLM) use on the shop floor.

You talk to it by invoking `python3 scripts/vehicle_db.py <command>` and
parse JSON. There is no REST API, no RPC layer, no SDK — the CLI is the API.

## THE RULE THAT HAS ALREADY COST US A RECORD

**Never pass a bare integer as a job reference.**

`jobs.id` and `jobs.job_number` are two DIFFERENT sequences that overlap:
database **id 258** is **job_number 256**. Both are integers. The reports
(`weekly`, `recent-jobs`, `job-details`) print `job_number` as the `job` field,
while the write commands take an id — so a bare number read off a report is
ambiguous by construction.

On 2026-11-11 a bare `258` was silently resolved as an id, and a part row plus a
repair note landed on **another car's closed repair order**.

| Say this | Means |
|---|---|
| `#258` | **job_number** 258 — what `weekly` / `recent-jobs` print as `job` |
| `id:258` | **database id** 258 — the primary key |
| `258` | accepted **only** when both readings are the same row; otherwise refused |

The CLI enforces this. A bare integer that could be two different jobs returns
an error naming *both* jobs. **If you see that error, do not work around it** —
pick the form you actually meant. Never fall back to raw SQL to dodge it.

## Five things to know

1. **The CLI is positional, not flag-based.** `vehicle_db.py recent-jobs` works.
   `vehicle_db.py help` prints the full usage screen (JSON, exit 0);
   `--help` is NOT a command — it exits 1 as an unknown command.
   See [CLI Reference](#cli-reference) below.

2. **The DB path comes from a path config, and `WAYPOINT_DB` overrides it.**
   The config is `~/.hermes/data/waypoint_paths.yaml` → `paths.vehicle_database`
   (start from `config/waypoint_paths.example.yaml`). Setting `WAYPOINT_DB`
   overrides that key **and works with no config file at all** — useful for
   testing, demos, or running multiple agents in parallel.
   `WAYPOINT_DB=/tmp/test.db python3 scripts/vehicle_db.py recent-jobs`.
   `WAYPOINT_PATHS_CONFIG=<path>` points at a different config file.
   With neither a config nor `WAYPOINT_DB`, the loader fails loudly on purpose —
   a silent hardcoded fallback was the bug this replaced.

3. **`complete` takes minutes, not hours.** `complete 12 60` means job 12,
   60 minutes. Passing `1.0` for one hour records one minute — silent bug
   class.

4. **Business dates are local, audit columns are UTC.** `start_date`,
   `end_date` and anything the reports read are local time. `created_at` /
   `updated_at` are UTC audit columns — never use them for "today". UTC
   business reads look 4-5 hours off.

5. **`--` arguments go after the command.** `vehicle_db.py labor-lookup "control arm" Ford Escape 2018`
   is positional, not flag-based. Quote multi-word services.

## File layout

```
waypoint/
├── scripts/
│   ├── vehicle_db.py           ← main CLI — every operation goes here
│   ├── wp_*.py                 ← CLI modules (jobs, clock, tickets, doctor,
│   │                              common helpers, path loading, filter lookups)
│   ├── waypoint_job_check.py   ← cron watchdog (zero-LLM, posts to Discord)
│   ├── waypoint_*_report.py    ← daily / weekly / job report generators
│   ├── waypoint_backup.py      ← nightly database backup
│   ├── waypoint_export_cloud.py← PII-free export gate (built the seed)
│   ├── migrations/             ← m001–m005 numbered schema migrations
│   ├── tests/                  ← CLI unit tests
│   └── archive/2026-10-research/ ← retired one-shot runners
├── database/
│   ├── seed_vehicle_data.db    ← sanitised export (174 vehicles, 312 jobs, no PII)
│   └── schema.sql              ← DDL for fresh installs
├── skills/
│   ├── waypoint-shop/SKILL.md  ← the one shop skill (vehicles, jobs, clock, hours)
│   └── waypoint/wp-voice-wake-gate/SKILL.md ← voice wake-word gate maintenance
├── SOUL.md                     ← the agent persona / system prompt
├── NOTES.md                    ← operational notes & conventions
├── config/discord-config.yaml  ← sample Discord channel config
├── references/                 ← CarUs YAMLs + Waypoint vs CarUs gap analysis
└── README.md
```

## Installation (portable)

Two ways to point the scripts at a database. Pick one.

**Option A — the example config (recommended for a real install):**

```bash
mkdir -p ~/.hermes/data
cp config/waypoint_paths.example.yaml ~/.hermes/data/waypoint_paths.yaml
$EDITOR ~/.hermes/data/waypoint_paths.yaml     # set paths.vehicle_database

python3 scripts/vehicle_db.py init             # creates the schema
python3 scripts/vehicle_db.py recent-jobs      # verify
```

**Option B — one environment variable (no config file needed):**

```bash
export WAYPOINT_DB=/path/to/your/vehicle_data.db
mkdir -p "$(dirname "$WAYPOINT_DB")"
python3 scripts/vehicle_db.py init
python3 scripts/vehicle_db.py recent-jobs
```

`WAYPOINT_DB` overrides the config's `vehicle_database` when both are present, so
Option B also works as a sandbox against an existing install.

**For a demo, skip `init` and copy the seed instead** — the seed already has the
schema:

```bash
cp database/seed_vehicle_data.db "$WAYPOINT_DB"     # Option B
# or point paths.vehicle_database at database/seed_vehicle_data.db for Option A
```

The seed has 0 customer PII: real shop data with the `customers`,
`decode_cache` and `spec_jobs` tables dropped entirely (they never export),
VINs replaced by `DEMO…` placeholders, license plates stripped (the column
ships NULL; plate values redacted from free text), and
names/phones/addresses redacted from free text. `scripts/waypoint_export_cloud.py`
built it and re-verifies its own output on every run.

**Precedence, and the loud failure.** `WAYPOINT_DB` beats
`paths.vehicle_database`, which beats nothing — if you set neither, the script
exits with a message telling you exactly that, rather than silently creating a
database somewhere you did not expect. That is deliberate: an earlier version
fell back to a hardcoded path and quietly wrote to the wrong file.

## CLI Reference (condensed)

| Command | Args | Returns |
|---|---|---|
| `help` | — | full usage screen (JSON) |
| `decode-vin` | `<VIN>` | NHTSA decode JSON |
| `find-or-create` | `<VIN\|NULL> <year> <make> <model> [trim]` | `{vehicle_id, status}` |
| `vehicle-note` / `vehicle-note-remove` | `<vehicle_id> <text...>` / `<vehicle_id> <n> <reason...>` | append dated note / remove one (audited) |
| `job` | `<vehicle_id> "<description>" [--booked <hours>] [--new-ticket]` | creates an ACTIVE job on the vehicle's open ticket |
| `book` | `<job_ref> <hours>` | quoted/book time — never touches actual time |
| `complete` | `<job_ref> <minutes\|1.5h> [--book] [--free [reason]] [--type T] [--reason R]` | closes job; billed time immutable once closed; labor types: own/warranty/outside_shop/no_charge/included_in |
| `clock-start` / `clock-pause` / `clock-status` / `clock-mark` / `clock-switch` | `<job_ref> [task...]` | live clock segments |
| `job-details` / `job-find` | `<job_ref>` / `<#number\|id:N\|text>` | full JSON / text search |
| `job-note` / `job-notes` / `job-note-remove` / `job-note-undelete` | `<job_ref> <text...>` etc. | append-only job notes, audited |
| `tickets` / `ticket` / `ticket-complete` / `ticket-mileage` | `[--all]` / `<T12\|#job\|vehicle:N>` etc. | ticket lifecycle (one ticket per visit) |
| `job-time` | `<job_ref> <minutes\|1.5h> [reason...]` | patch time on a COMPLETE job; never touches `end_date` |
| `reopen` | `<job_ref> [reason...]` | completed → active |
| `active-jobs` / `recent-jobs` | — | open/active jobs / last 10 jobs |
| `labor-lookup` / `labor-add` / `labor-update` / `labor-list` | `"<service>" [make] [model] [year]` etc. | book-time reference |
| `spec-lookup` / `fluid-lookup` / `torque-lookup` / `dtc-lookup` / `dtc-log` | `<year> <make> <model> [engine]` etc. | specs library (engine matches on displacement; ambiguity is an error) |
| `filter-for` / `filter-lookup` / `filter-verify` | `<vehicle_id>` / `<part number>` etc. | filter cross-reference + shelf |
| `stats` / `weekly` | — | daily stats / Mon–Sat work-week summary with goal tracking |
| `payment-set` / `payment-report` | `<job_id> <paid\|loaned\|na> [date]` | payment tracking |
| `part` / `part-delete` / `part-undelete` / `part-deletions` | `<job_ref> ... <name>` etc. | parts on a job; soft delete with audit trail |
| `photo-add` | `<job\|vehicle\|damage\|parts\|inventory> <ref> <file> <slug> [desc]` | files a photo |
| `procedure` | `<job_ref> [--title T] [--step N] "<description>"` | adds procedure step (auto-numbered) |
| `inventory` / `low-stock` | `"<part_name>" [opts]` | stock with reorder thresholds |
| `doctor` | — | health checks (integrity, clock segments, hours logic) |
| `init` | — | creates schema (idempotent) |

`<job_ref>` is `#258` (job number) or `id:258` (database id) — see the rule above.
A bare integer is accepted only when both readings are the same row.
Run `vehicle_db.py help` for the authoritative, complete list — this table is
condensed.

### Deleting, and why it is guarded

`part-delete` **soft** deletes only: the row is timestamped (`job_parts.deleted_at`)
and its full snapshot is written to the `deletions` table first, so `part-undelete`
reverses it. There is deliberately **no physical-delete flag** — a guardrail you
can switch off is not a guardrail. Job-note removal and vehicle-note removal
follow the same pattern (audited, reversible).

- **A reason is required.** It is what forces the caller to state intent before
  writing, and what makes the audit trail readable a month later.
- **`--dry-run`** shows exactly what would go and changes nothing.
- **Deleting a job is refused outright.** The schema cascades `ON DELETE` from
  `jobs` to `job_parts` and `procedures`, so one job delete silently destroys
  every part and step recorded against it.
- **Reads must filter `deleted_at IS NULL`.** A soft delete that nothing filters
  is a flag nobody reads. `job_details` does; check any new query you write.

Every command returns JSON on stdout. Errors return `{"error": "..."}`.

## Loading the skills

The `skills/` folder contains the Hermes skill manifests:

- `skills/waypoint-shop/SKILL.md` — the one shop skill: record/complete job
  workflow, Discord capture, hours/payroll queries, spec lookups. Its
  `references/` directory carries the shop reference library (schema,
  labor-and-pay, job patterns, diagnostics, Discord/report how-tos).
- `skills/waypoint/wp-voice-wake-gate/SKILL.md` — maintaining the
  openWakeWord voice-channel gate if Hermes updates break it.

If your runtime supports skill loading (Hermes, OpenClaw, Claude Code
with skills enabled), point it at the repo root and these will be
discovered automatically. Each SKILL.md is self-contained — frontmatter
declares triggers, body has the protocol. `SOUL.md` at the repo root is
the persona; wire it into the system prompt if you want Waypoint's voice.

## Cron watchdog (optional)

`scripts/waypoint_job_check.py` is a zero-LLM Python script that reads the
DB and posts briefings to Discord. If your runtime supports scheduled
jobs, register it on these schedules:

```cron
0 8-17 * * 1-5   # Hourly Mon-Fri 8AM-5PM (morning + hourly briefings)
0 8-17 * * 6     # Hourly Saturday 8AM-5PM
0 18 * * 1-5     # End-of-day Mon-Fri 6PM
```

The script respects `WAYPOINT_DB`. Weather data uses Open-Meteo (free, no
key) for Rock Hill SC (34.99, -81.03). All three are configurable via
constants at the top of the file.

## Discord wiring (optional)

This system has a [Discord integration](./config/discord-config.yaml) but
the integration is Hermes-specific (it expects a Discord gateway adapter).
If your runtime has its own messaging layer, mimic the same pattern:
the cron watchdog posts briefings, and `@Waypoint` mentions route to the
CLI via your agent's mention-handler.

The voice-friendly UX (headset on, hands greasy) assumes:
- Bot only responds to mentions in a thread (`require_mention: true`)
- Commands are natural language parsed by the agent → CLI

## Pitfalls (agent-specific)

These aren't in the README because humans don't hit them:

- **A bare integer is not a job reference.** `id` and `job_number` overlap
  (id 258 = job_number 256), and the reports print `job_number`. On 2026-11-11
  that combination wrote a part and a note onto the wrong car's closed repair
  order. The CLI now refuses an ambiguous bare integer — read the error, pick
  `#258` or `id:258`, and **never reach for raw SQL to get around it.** If the
  guard fires, it is doing exactly the job it exists for.
- **A soft delete is only real if reads filter it.** `job_parts.deleted_at` is
  meaningless unless every query carries `AND deleted_at IS NULL`. Adding the
  column without the filter produces a "deleted" row that still shows everywhere.
- **`part-delete` requires a reason and has no physical-delete flag.** That is
  the design, not an omission. Recovering from a mistake matters more than
  removing a row permanently.

- **`init` is non-destructive.** Safe to call multiple times. Uses
  `CREATE TABLE IF NOT EXISTS` everywhere.

- **`complete` on a closed job does not move billed time.** Billed values
  (`time_in_minutes`, both cost totals) are immutable once a job is closed —
  they feed pay and the weekly report, and a second call used to overwrite them
  through COALESCE. A refused call returns an error naming the recorded value.
  **A deliberate correction needs `--correct --reason "why"`** and is written to
  the `deletions` audit table as `job_billed_correction`. Re-running `complete`
  with the *same* value is a no-op, not an error — idempotence still holds.

- **`find-or-create` with NULL VIN does NOT dedup on year/make/model.** A
  NULL-VIN call creates a new vehicle row every time — deliberate anti-fusion
  behavior (two identical 2019 Sierras may be different cars). Prefer VIN
  lookup when you have one; expect a new row when you don't.

- **Vehicle record from `find-or-create` doesn't include `customer_name`
  / `customer_phone`** by design. Use direct SQLite if you need to set
  customer fields (the CLI doesn't expose them — they're PII-sensitive).

- **`stats.total_minutes` is 0 unless `time_in_minutes` is set.** Jobs
  with no labor time are invisible to the hours report. Always call
  `complete` with a real minutes value.

- **`active-jobs` returns both `open` and `active` statuses.** The
  lifecycle is `open` → `active` → `complete` (or `cancelled`). New jobs
  from the `job` command are `active`, not `open`.

- **Photo paths are absolute.** `photos.file_path` records the agent's
  local filesystem path (e.g., `/home/user/.hermes/data/...`).
  Don't move photos across machines without rewriting the paths.

## Schema quick reference

30 tables live; the shipped seed carries 27 (`customers`, `decode_cache` and
`spec_jobs` never export). See [database/schema.sql](./database/schema.sql)
for the full DDL.

| Table | Purpose |
|---|---|
| `vehicles` | Year/make/model/VIN/trim/engine identity |
| `tickets` | One per vehicle visit — jobs are its services; status derives from jobs |
| `jobs` | Service jobs with status, labor time, dates |
| `job_parts` | Parts used on a job (cost, supplier; soft-delete aware) |
| `procedures` | Step-by-step documentation per job |
| `vehicle_specs` | Oil capacity, fluid types, torque specs |
| `labor_times` | Standard book times (global + vehicle-specific) |
| `inventory` | Parts on hand with reorder thresholds |
| `inventory_transactions` | Stock in/out/adjustment log |
| `job_time_entries` | Granular time tracking per technician |
| `photos` | Photo references (job/inventory/vehicle/damage) |

Foreign keys are ON. Cascade delete on `vehicle_id` and `job_id`.

## Verification commands

```bash
# CLI works
WAYPOINT_DB=$WAYPOINT_DB python3 scripts/vehicle_db.py recent-jobs

# Seed DB has data
WAYPOINT_DB=./database/seed_vehicle_data.db python3 scripts/vehicle_db.py stats

# Schema is valid
sqlite3 "$WAYPOINT_DB" "SELECT name FROM sqlite_master WHERE type='table';" | wc -l
# Expect: 28 for the seed (27 tables + sqlite_sequence; live DBs have 31)
```

## Where to go next

- For the full CLI command semantics (especially the recording protocol):
  read `skills/waypoint-shop/SKILL.md`
- For VIN-decoding gotchas (NHTSA error codes, OCR confusion pairs):
  read `skills/waypoint-shop/references/vehicle-identification.md`
- For hours/payroll rules: `skills/waypoint-shop/references/labor-and-pay.md`
- For everything else: [README.md](./README.md)
