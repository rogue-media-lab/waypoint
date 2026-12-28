# Waypoint

[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](#license)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![SQLite](https://img.shields.io/badge/sqlite-3-blue.svg)](https://www.sqlite.org/)
[![Discord-ready](https://img.shields.io/badge/discord-ready-5865F2.svg)](https://discord.com/)
[![No LLM required](https://img.shields.io/badge/AI-none-success.svg)](#architecture)
[![Hand-built at Midas](https://img.shields.io/badge/built%20at-Midas%2C%20Rock%20Hill%20SC-orange.svg)](#about)

> **Hands-free, sub-second shop-floor service tracking for independent auto techs.**
> SQLite-backed CLI. Voice-friendly via Discord. No cloud, no LLM, no API keys, no subscriptions.

[What it does](#what-it-does) · [Quick start](#quick-start) · [CLI reference](#cli-reference) · [Schema](#database-schema) · [Cron watchdog](#automated-job-check-cron) · [Pitfalls](#critical-pitfalls) · [License](#license) · **[For AI agents: AGENTS.md](./AGENTS.md)**

## See it in action

```
$ @Waypoint record 2019 Subaru Outback, oil change
✓ 2019 Subaru Outback — new vehicle created (id 16)
✓ Job DEMO-0021 opened: Oil change

$ @Waypoint complete job DEMO-0021 0.4
✓ Logged 24 minutes. Job complete. Miles: 86,000.

$ @Waypoint What is the labor to replace the control arms on a Ford Escape 2018
✓ Control Arm R&R (Suspension) — 3.0 hrs (Ford Escape 2013–2019)
```

![A Waypoint thread in Discord](pictures/screenshots/discord-thread.png)

A job from a plain message: the bot opens a thread per vehicle, books the labor
before I start, takes the oil spec when I read it off the hood, and closes the job
when I say it is done. No forms.

## Jobs Report

Two views of the same data: the list you pull when you want to check something,
and the nudge that shows up on its own.

```bash
$ python3 scripts/vehicle_db.py recent-jobs
[
  {
    "id": 293,
    "job_number": "291",
    "description": "Transmission diagnostic",
    "status": "complete",
    "year": 2022,
    "make": "CHEVROLET",
    "model": "Silverado LTD"
  },
  {
    "id": 299,
    "job_number": "297",
    "description": "Oil pressure diagnostic",
    "status": "complete",
    "year": 2009,
    "make": "CHEVROLET",
    "model": "Tahoe"
  },
  {
    "id": 300,
    "job_number": "298",
    "description": "Oil change",
    "status": "complete",
    "year": 2018,
    "make": "MERCEDES-BENZ",
    "model": "CLA-Class"
  },
  ... 7 more
]
```

The job check is the one that keeps the day moving. `waypoint_job_check.py`
runs on cron, builds the text below from the database, and posts it to Discord —
no LLM, no tokens, no API call except the weather. This is its real closing-time
output against the shipped seed:

```bash
$ python3 scripts/waypoint_job_check.py
🔒 **WAYPOINT — Closing time. Monday December 28.**
46°F Clear, wind 4mph | H 55° / L 34°
----------
✅ **All jobs closed. Good close.**
----------
⏱ **Hours:** 0.0/27 billed — 27.0 to go (4.5/day needed over 6 days)
💵 **Check (est.):** $900.00 as it stands — no banked work to lift it
⚠️ **Unpaid (older weeks):** 1.7 hr outstanding · 2018 BUICK Encore — 1.7 hr (1 job, since 2026-12-23)
----------
**Services this week:**
  ⬜ Oil Change
  ⬜ Tire Rotation
  ⬜ Coolant Flush
  ⬜ Brake Flush
  ⬜ Power Steering Flush
  ⬜ Transmission Flush
  ⬜ Alignment
  ⬜ Battery Service
```

It changes shape by time of day: start of day adds weather and the held-over jobs
from previous days, hourly stays compact, and the closing run flags anything
still open as a carry-over and estimates the paycheck ($900 base + book-hour
rate over the 27-hour goal). `vehicle_db.py weekly` returns the same hours as
JSON when you want to compute with them instead of read them.

![The hourly report in Discord](pictures/screenshots/discord-hourly-report.png)

All output blocks above are the real output of the shipped
`database/seed_vehicle_data.db`. The seed is a historical snapshot, so the
current week reads 0.0 billed until you log work yourself.

Sub-second. Hands-free. No context switching.

## Why Waypoint?

I am an automotive technician working at a common chain. We do general maintenance on all major vehicle makes and models in the US. Anything from oil changes to heavy engine work or transmission swaps.

We have [AllData](https://www.alldata.com/us/en) and [Identifix](https://www.identifix.com/). The shop POS also has ready vehicle specs that we rely on. This is not intended to replace those services, but it will grow with the tech the more it is used.

It was created to help me better perform in the shop environment by being a personal assistant to me. I wanted two things initially. One, I wanted help with the vehicle I was working on. What are the torque specs for the water pump or the oil filter number. Often I was knee deep when I wanted this info. I wanted something I could talk with for this information. From diagnostics to general specs. Two, I wanted to keep track of hours and services I did in the shop. The shop runs on services like alignments and flushes. All important to the vehicle health as well as important metrics for the shop. I wanted to be reminded once an hour of the work I have done and what I had to look forward to. This was a nice way to drive my day.

This repo is the concept as it is built. This is an AI assistant for the tech using [Hermes](https://hermes-agent.nousresearch.com/). I have [Hermes](https://hermes-agent.nousresearch.com/docs) on my laptop — Waypoint is its own agent profile, so it rides to work with me. I use the Hermes [gateway](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/) to connect Waypoint to a [Discord](https://discord.com/) server that I created specifically for this. At work I can take a picture of the vin plate of the vehicle in Discord. Waypoint will decode the vehicle and give me back that information. Using a local SQL database, it will keep track of the information I ask for or give it, while working on the vehicle. It lets me know if I have seen it before and what I noticed or did the last time I had it. It uses OpenRouter with an API key for the brain (LLM). Typically run on DeepSeek V4.1 Flash with thinking on high or medium. GLM 5.2 or GLM 5.3 are also good, inexpensive models for this. Typically I put around $10.00 in the account and always have room left in the tank.

Waypoint uses many custom python scripts (tools) to work better for you and save on tokens. When called it uses the brain to use these tools to give you the information you request. The more you use it, the more information you give it, the more helpful it can be to you. With Discord I can speak directly with Waypoint, either through a chat channel or in the text box, making this hands free.

This configures Waypoint to answer to an @mention. Following these instructions,
you address it as @waypoint in Discord. That default suits a server that already
has traffic: invite it into a working or established server and it stays quiet
until it is called. On an empty or private server you can set
`require_mention: false` in the profile's `config.yaml` and talk to Waypoint
without mentioning the bot.

## What It Does

- **VIN decoding** via free NHTSA API (no API key)
- **Vehicle CRUD** — find-or-create with VIN deduplication
- **Job lifecycle** — open → active → complete (with labor time in minutes)
- **Labor time reference** — lookup, add, update standard book times
- **Parts tracking** — add parts to jobs with cost/supplier
- **Procedures** — document step-by-step work with difficulty ratings
- **Inventory** — stock levels with reorder thresholds
- **Tickets** — one ticket per vehicle visit; jobs are the services on it (status derives from its jobs)
- **Hours reporting** — weekly summary (Mon-Sat) with goal tracking, plus daily/weekly report generators and a paycheck projection line
- **Automated job check** — cron watchdog that posts morning/hourly/EOD briefings to Discord
- **Specs library that compounds** — fluid capacities, torque values, filter cross-reference, battery and DTC data, built up through a batch spec-ingestion pipeline (AMSOIL fitment lookups, VIN enrichment)
- **Doctor & backups** — `doctor` health checks on cron, nightly automatic backups of the database
- **Voice channel gate** — an openWakeWord wake-word gate for hands-free Discord voice

## Quick start

Three commands to a working demo:

```bash
git clone git@github.com:rogue-media-lab/waypoint.git
cd waypoint
WAYPOINT_DB=./database/seed_vehicle_data.db python3 scripts/vehicle_db.py recent-jobs
```

You should see real shop jobs print out as JSON — service history from a
working bay, with VINs replaced and every customer identifier stripped. To use your own data,
copy `database/seed_vehicle_data.db` to `~/.hermes/data/vehicle_data.db`
or run `python3 scripts/vehicle_db.py init` against an empty file. See
[Installation](#installation) for the full setup.

## Architecture

```
                 Discord #waypoint (thread + @mention, voice via wake gate)
                             |
                             v
             Hermes gateway - Waypoint's own profile,
             own bot token, own system prompt (SOUL.md persona)
                             |
        +--------------------+---------------------+
        |                    |                     |
   vehicle_db.py +      waypoint_job_check.py   reports & maintenance
   wp_* CLI modules    (cron, hourly report)    (daily/weekly/paycheck,
   (CLI, all ops,        |                      doctor, backup, spec
    tickets, clock)      |                       pipeline workers)
        |                    |                 filter crossref,
        +----------+---------+                 VIN enrichment)
                   |
          vehicle_data.db (SQLite, 30 tables live; the shipped seed
                          carries 27 — the PII tables never export)
                   |
        +----------+------------+
        |                       |
   book times              specs library
   (labor_times,           (transmission, fluid, torque,
    tickets)                filter, battery, DTC)
```

### Data Flow

1. Technician opens a thread in Discord #waypoint, @mentions Waypoint
2. Hermes parses natural language -> calls `vehicle_db.py` CLI commands
3. All writes go directly to SQLite — no staging, no JSON layer
4. Cron watchdog reads the same DB for hourly briefings

## Prerequisites

- Python 3.10+
- SQLite3 (`sqlite3` CLI)
- Hermes Agent (for Discord bot integration) — or any agent framework that can shell out

## File Layout

```
waypoint/
├── README.md                          ← you are here
├── SOUL.md                            ← the agent's persona / system prompt
├── NOTES.md                           ← operational notes & conventions (live profile copy)
├── WAYPOINT_AUDIT_v1.md               ← the 2026-11-10 system audit that drove the overhaul
├── scripts/
│   ├── vehicle_db.py                  ← main CLI (all database operations)
│   ├── wp_cli.py / wp_jobs.py / wp_clock.py / wp_tickets.py
│   │                                  ← CLI modules: job refs, complete guards, clock, tickets
│   ├── wp_common.py / wp_paths.py / wp_doctor.py / wp_filters.py
│   │                                  ← shared helpers, path loading, health checks, filter lookups
│   ├── waypoint_job_check.py          ← cron watchdog (hourly report + paycheck projection)
│   ├── waypoint_daily_report.py / waypoint_weekly_report.py / waypoint_job_report.py
│   ├── waypoint_backup.py             ← nightly database backup
│   ├── waypoint_doctor_cron.py        ← cron wrapper for health checks
│   ├── waypoint_export_cloud.py       ← PII-free export gate (produces the seed)
│   ├── waypoint_intake.py             ← VIN plate / invoice ingestion
│   ├── waypoint_batch_specs.py / waypoint_spec_worker.py
│   │                                  ← bulk spec backfill + cron worker that drains spec_jobs
│   ├── waypoint_coverage.py           ← spec coverage audit
│   ├── canonicalize_specs.py / amsoil_resolve.py / amsoil_fetch_save.py
│   ├── diff_extract.py / filter_extract.py / filter_report.py
│   ├── wp_voice_wake_gate.py           ← openWakeWord voice-channel gate (+ test_*_gate.py tests)
│   ├── migrations/                    ← m001–m005 numbered schema migrations
│   ├── tests/                         ← CLI unit tests (test_wp.py, test_paycheck.py)
│   └── archive/2026-10-research/      ← retired one-shot research/migration runners
├── database/
│   ├── seed_vehicle_data.db          ← committed demo DB (sanitised shop data, no PII)
│   └── schema.sql                     ← schema-only dump (for fresh installs)
├── skills/
│   ├── waypoint-shop/                 ← the one Hermes skill (vehicles, jobs, clock, hours)
│   │   ├── SKILL.md
│   │   ├── references/                ← shop reference library (diagnostics, specs, pay, reports…)
│   │   ├── templates/                 ← reassembly checklist template
│   │   └── scripts/                   ← image describe / vision-model helpers
│   └── waypoint/
│       └── wp-voice-wake-gate/        ← skill for maintaining the voice wake-word gate
├── config/
│   ├── discord-config.yaml            ← Discord channel config snippet
│   └── waypoint_paths.example.yaml    ← path config template
└── references/
    ├── waypoint-vs-carus-tech-workflow.md   ← gap analysis (Waypoint vs CarUs web app)
    └── carus-specs/                          ← CarUs vehicle spec YAML files
        ├── buick/encore/2019.yml
        └── general/
            ├── oil_reset.yml
            └── services.yml
```

The three separate skills this repo used to ship (`waypoint-service-jobs`,
`waypoint-vehicle-data`, `waypoint-hours-query`) were consolidated into the
single `waypoint-shop` skill — same coverage, half the token weight, no
duplicated reference files.

## Installation

### 1. Clone

```bash
git clone git@github.com:rogue-media-lab/waypoint.git
cd waypoint
```

### 2. Create the Waypoint profile

Waypoint does not install into your default Hermes agent. It runs as its own
profile: its own bot, its own system prompt, its own skills, sessions and memory.

```bash
hermes profile create waypoint
```

That creates `~/.hermes/profiles/waypoint/` with a `config.yaml`, `.env`,
`skills/`, `sessions/` and `memories/` of its own. Every step below installs
into that directory. Nothing touches your default profile.

The reason it is a profile and not just another channel on the default agent:
shop work needs its own Discord identity and its own standing instructions. Two
roles sharing one profile means shared skills, shared memory and one bot token
answering for both, which is where the conflicts come from. A profile makes
Waypoint disposable and isolated — you can delete it without touching anything
else you run.

### 3. Set Up Database

First, tell the scripts where the database lives — **they will not guess**. Either
create the path config:

```bash
mkdir -p ~/.hermes/data
cp config/waypoint_paths.example.yaml ~/.hermes/data/waypoint_paths.yaml
# edit paths.vehicle_database in it if you want the DB somewhere else
```

…or skip the config entirely and pass `WAYPOINT_DB=<path>` on every invocation.
`WAYPOINT_DB` beats the config when both are present. With neither, the scripts
exit with a message naming both options rather than falling back to a hardcoded
path — that fallback was a bug, and it is gone on purpose.

**Then pick a database:**

**Option A — Use the shipped demo database (sanitised shop data, safe to inspect):**
```bash
mkdir -p ~/.hermes/data
cp database/seed_vehicle_data.db ~/.hermes/data/vehicle_data.db
```

**Option B — Fresh install (schema only, no data):**
```bash
mkdir -p ~/.hermes/data
sqlite3 ~/.hermes/data/vehicle_data.db < database/schema.sql
```

Both of those assume the config from above points at
`~/.hermes/data/vehicle_data.db`, which the example does by default. If you set
`WAYPOINT_DB` instead, write the file to whatever path that variable names.

> **Privacy note:** The committed `database/seed_vehicle_data.db` is real
> shop data with identity removed: the `customers` table never exports at
> all (same for `decode_cache` and `spec_jobs`, which are keyed by real
> VINs), `customer_id` is nulled, VINs are replaced with `DEMO…` placeholders,
> license plates are scrubbed (the `vehicles.plate` column ships NULL and
> plate values are redacted out of free text — a plate is a lookup key to
> the registered owner, same as a VIN), and names, phone numbers and street
> addresses are redacted out of every free-text column by
> `scripts/waypoint_export_cloud.py`. That script re-scans its own output and
> refuses to write a database that still trips a detector. The
> `database/vehicle_data.db` filename is gitignored so your own live database
> never accidentally commits. To point the CLI at a non-default
> location (e.g. for testing), set the `WAYPOINT_DB` environment variable:
> `WAYPOINT_DB=/tmp/test.db python3 scripts/vehicle_db.py recent-jobs`.

### 4. Install the scripts into the profile

```bash
PROFILE=~/.hermes/profiles/waypoint
mkdir -p "$PROFILE/scripts"
cp scripts/*.py "$PROFILE/scripts/"
chmod +x "$PROFILE/scripts/vehicle_db.py" "$PROFILE/scripts/waypoint_job_check.py"
```

### 5. Install the skill and persona into the profile

```bash
cp -r skills/waypoint-shop "$PROFILE/skills/"
cp -r skills/waypoint "$PROFILE/skills/"
cp SOUL.md "$PROFILE/"    # the persona / system prompt
```

`SOUL.md` is optional — without it you get the same CLI and skill, just with
your agent's default voice instead of Waypoint's.

### 6. Verify

```bash
python3 "$PROFILE/scripts/vehicle_db.py" recent-jobs
python3 "$PROFILE/scripts/vehicle_db.py" weekly
hermes --profile waypoint skills list | grep waypoint
```

## Discord Configuration

Waypoint runs through a Hermes Agent gateway connected to Discord, using its
own bot token so it appears as its own bot and answers only to its own allowlist.
Put the credentials in the **profile's** `.env`:

```bash
cat >> ~/.hermes/profiles/waypoint/.env <<'EOF'
DISCORD_BOT_TOKEN=your_bot_token
DISCORD_ALLOWED_USERS=your_discord_user_id
DISCORD_HOME_CHANNEL_ID=your_channel_id
EOF
```

The key name matters: it is `DISCORD_ALLOWED_USERS`, not `DISCORD_ALLOWED_USER_IDS`.
With the wrong name the gateway starts with no allowlist, then denies every
message including yours — the bot creates a thread, shows a typing indicator, and
returns nothing. Enable **Message Content Intent** in the Discord developer portal
too, or the bot never sees the message text.

Then add this to the profile's `config.yaml` (`hermes --profile waypoint config edit`):

```yaml
discord:
  require_mention: true        # false = talk in-channel; true = must @mention (see note above)
  free_response_channels: ''   # Leave empty
  allowed_channels: ''         # Leave empty (allows all)
  auto_thread: true           # Creates threads for each conversation
  channel_prompts:
    '#waypoint': 'Vehicle data collection mode active. Parse natural language input for vehicle/jobs/parts/procedures/inventory/time tracking. Use vehicle_db.py for database operations. Confirm every action in chat. Keep responses concise.'
```

The setup above assumes `require_mention: true`: open a thread in #waypoint,
then @mention the bot. That is the pattern this was built and tested against, and
it keeps each conversation in its own thread. With `require_mention: false` you
can talk in the channel directly instead of opening a thread.

After config changes, restart that profile's gateway:
```bash
hermes --profile waypoint gateway restart
```

If you run several profiles on one machine, one gateway process can serve all of
them; the command above only reloads the Waypoint entry.

## CLI Reference

All commands: `python3 ~/.hermes/profiles/waypoint/scripts/vehicle_db.py <command> [args...]`
(or `vehicle_db.py` directly once that directory is on your `PATH`). Everything
returns JSON; exit 0 is ok, 1 is refused or unknown. `vehicle_db.py help` prints
the full usage screen — this table is the condensed tour.

Anywhere a `<job>` is taken, `#219` means job_number, `id:239` means database
id, and a bare number is refused when it could name two different jobs.

### Vehicles

| Command | Example | Purpose |
|---------|---------|---------|
| `decode-vin` | `decode-vin 1N4BL3DZ4PN123456` | NHTSA VIN decode (free, no key) |
| `find-or-create` | `find-or-create 1N4BL3DZ4PN123456 2023 Nissan Murano` | Dedup by VIN, then year/make/model |
| `vehicle-note` | `vehicle-note 16 "coolant was pink-ish"` | Append a dated note to a vehicle |
| `photo-add` | `photo-add job #219 /tmp/vin.jpg vin-plate` | File a photo against a job/vehicle |

### Jobs & Clock

| Command | Example | Purpose |
|---------|---------|---------|
| `job` | `job 5 "Oil change and rotation"` | Create active job on the vehicle's open ticket |
| `book` | `book #219 3.0` | Set the quoted (book) time — never touches actual time |
| `complete` | `complete #219 1.5h [--type warranty --reason "comeback"]` | Close with time (minutes or `1.5h`) |
| `clock-start` / `clock-pause` / `clock-status` | `clock-start #219 "draining fluid"` | Live clock segments; `clock-mark` for checkpoints |
| `job-details` / `job-find` | `job-find "Escape head gasket"` | Full JSON / text search |
| `job-note` / `job-notes` | `job-note #219 "customer will return Friday"` | Append-only notes with removal + undelete |

### Tickets

| Command | Example | Purpose |
|---------|---------|---------|
| `tickets` | `tickets [--all]` | Open tickets (one per vehicle visit) |
| `ticket` | `ticket T12` | The ticket and every job on it |
| `ticket-complete` | `ticket-complete T12` | Complete every open job on the ticket at book time |
| `ticket-mileage` | `ticket-mileage T12 91250` | Mileage for the visit |

### Corrections (all guarded, all audited)

| Command | Example | Purpose |
|---------|---------|---------|
| `job-time` | `job-time #219 90 "re-measured"` | Patch time on a COMPLETE job — never touches `end_date` |
| `reopen` | `reopen #219 "closed by mistake"` | Put a completed job back to active |
| `part-delete` / `part-undelete` | `part-delete 88 "wrong part"` | Soft delete + restore via the audit trail |
| `deletions` | `deletions` | The soft-delete audit trail |

Billed values are immutable once a job is closed — a second `complete` that
would change them is refused, and a deliberate correction requires a reason and
lands in the audit trail.

### Labor Times

| Command | Example | Purpose |
|---------|---------|---------|
| `labor-lookup` | `labor-lookup "control arm" Ford Escape 2018` | Vehicle-specific filter |
| `labor-add` | `labor-add "Control Arms" 3.0 Suspension Ford Escape 2013 2019` | Add vehicle-specific book time |
| `labor-update` | `labor-update 17 "Alignment" 1.2` | Update existing entry |
| `labor-list` | `labor-list Ford Escape 2018` | Filtered by vehicle |

### Specs, Fluids & Filters

| Command | Example | Purpose |
|---------|---------|---------|
| `spec-lookup` | `spec-lookup 2018 Ford Escape - 1.5L` | Engine-matched spec row (ambiguity is an error, never a guess) |
| `fluid-lookup` | `fluid-lookup 2018 Ford Escape` | Fluid capacities/types |
| `torque-lookup` | `torque-lookup wp` | Torque values by component code |
| `filter-for` | `filter-for 16` | Vehicle → spec → oil filter → cross-ref → shelf |
| `filter-lookup` | `filter-lookup VO88` | Cross-reference group (VO88 = WIX 57060) |
| `dtc-lookup` | `dtc-lookup P0301` | DTC library + what was seen on it |

### Stats & Reporting

| Command | Example | Purpose |
|---------|---------|---------|
| `stats` | `stats` | Daily stats (active jobs, time entries) |
| `weekly` | `weekly` | Work-week summary (Mon-Sat) with goal tracking |
| `payment-set` / `payment-report` | `payment-set 239 paid` | Paid/loaned/no-charge tracking |

### Shop Ops

| Command | Example | Purpose |
|---------|---------|---------|
| `part` | `part #219 --number XF-100 "Motorcraft oil filter"` | Add part to job |
| `procedure` | `procedure #219 --title "Reassembly" "Torque cover bolts"` | Steps auto-number |
| `inventory` / `low-stock` | `inventory "Oil filter" --qty 12` | Stock with reorder levels |
| `doctor` | `doctor` | Health checks (integrity, clock segments, hours logic) |
| `init` | `init` | Initialize fresh database (idempotent) |

## Database Schema

SQLite database at `~/.hermes/data/vehicle_data.db`. See `database/schema.sql`
for the full DDL. Key tables:

30 tables live (27 in the shipped seed — the three identity/PII tables never
export), grouped by job:

| Group | Tables |
|-------|--------|
| Service record | `vehicles`, `jobs`, `tickets`, `job_parts`, `procedures`, `job_time_entries`, `photos` |
| Shop ops | `labor_times`, `inventory`, `inventory_transactions`, `plate_history`, `identity_audit`, `deletions` |
| Specs library | `vehicle_specs`, `spec_jobs`, `transmission_specs`, `fluid_specs`, `fluid_applications`, `torque_specs`, `differential_specs`, `battery_specs`, `battery_groups`, `config_ranges`, `filter_crossref`, `filter_stock`, `transmission_aliases` |
| Diagnostics | `dtc_library`, `dtc_events` |
| Never exported | `customers` (the PII table), `decode_cache` and `spec_jobs` (keyed by real VINs) |

A **ticket** is one vehicle visit; its jobs are the services performed on that
visit. New work on a car joins its open ticket. A ticket's status derives from
its jobs — complete with labor means paid, active means not. The cutover
(migration `m004`) ticketed current work and all open jobs; older closed jobs
have no ticket by design.

The specs library is the part that compounds: every vehicle you work on adds
fluid capacities, torque values, filter numbers and DTC history that the next
job on that platform can use. `spec_jobs` links a spec set to the VIN that
verified it — in the live database; it never exports.

### Current Data

Shipped seed, 2,940 rows total:

- 174 vehicles (VINs replaced with `DEMO…` placeholders, plates stripped)
- 312 jobs, 28 tickets
- 84 labor time references
- 96 job parts, 157 procedures, 29 time entries, 30 photos
- 165 vehicle spec rows plus ~1,900 transmission/fluid/filter/config rows
- 0 customer rows — the table is not shipped at all

## Automated Job Check (Cron)

The `waypoint_job_check.py` script runs as a no-agent cron job (pure Python,
no LLM, zero token cost). It posts briefings to Discord.

**Three cron schedules:**

| Schedule | Purpose |
|----------|---------|
| `0 8-17 * * 1-5` | Hourly Mon-Fri 8AM-5PM |
| `0 8-17 * * 6` | Hourly Saturday 8AM-5PM |
| `0 18 * * 1-5` | End-of-day Mon-Fri 6PM |

**Three report modes (auto-detected by hour):**

- **8 AM — Start of Day:** Greeting + date, weather, held-over jobs (with age),
  hours pace (X/27 goal), service checklist
- **9 AM-5 PM — Hourly:** Compact — weather, hours, services, open jobs
- **6 PM — End of Day:** Closing header, carry-over flags, day's totals

**Weather:** Open-Meteo API (free, no key). Rock Hill SC (34.99, -81.03).

**Setup with Hermes cron:**
```bash
hermes --profile waypoint cron create \
  --name "waypoint-job-check-weekday" \
  --schedule "0 8-17 * * 1-5" \
  --script ~/.hermes/profiles/waypoint/scripts/waypoint_job_check.py \
  --no-agent \
  --deliver "discord:#labs-lounge"
```

The live system runs two more no-agent cron jobs beside the job check:

- **Doctor** — `waypoint_doctor_cron.py` wraps `vehicle_db.py doctor` for
  health checks (DB integrity, clock segments, hours logic).
- **Nightly backup** — `waypoint_backup.py` at 02:00, rotating daily/weekly
  copies under `~/.hermes/data/backups/`. The database is the single source
  of truth; the backup is the only copy of it that survives a bad write.
- **Spec worker** — `waypoint_spec_worker.py` every 30 minutes during shop
  hours, draining the `spec_jobs` queue (silent when idle).

## Key Concepts

### Work Week vs Pay Period

- **Work week:** Monday through Saturday (when work is performed)
- **Pay period:** Saturday 6 PM to Friday 6 PM (compensation boundary)
- "Hours this week" = work week (Mon-Sat)

### Hours Goal

- Target: 27 hours/week
- `weekly` command reports `hours_remaining` and `goal_met`

### Job Lifecycle

```
open -> active -> complete
                 -> cancelled
```

- Open/active jobs are the scratch pad — modify freely
- Completed jobs are immutable (end_date is write-once)
- To adjust time on a completed job, use direct SQL UPDATE on `time_in_minutes`
  (do NOT re-call `complete` — it resets `end_date`)

### Time Units

- CLI `complete` takes **minutes** (not hours)
- 1.0 hr = 60, 0.5 hr = 30, 0.2 hr = 12
- `labor-lookup` and `labor-add` use **hours**

## Critical Pitfalls

1. **`complete` takes minutes, not hours.** Passing `1.0` records 1 minute.
2. **Mind `require_mention`.** With `true`, an unmentioned message is silently dropped —
   open a thread and @mention the bot. With `false`, the bot answers in-channel.
3. **COALESCE(end_date, start_date)** — many completed jobs have NULL `end_date`.
   Always use COALESCE in hours queries or totals will be wrong.
4. **Never guess VINs from unreadable photos.** If NHTSA decode returns
   `error_code != "0"`, STOP. Wait for a cleaner photo or verbal confirmation.
5. **Timezone: business dates are local, audit columns are UTC.** `start_date`,
   `end_date` and anything a report reads are local time; `created_at` /
   `updated_at` are UTC audit columns — never use them for "today". If
   timestamps look off, check which of the two you are reading.
6. **`job_number` is TEXT UNIQUE.** Non-integer job numbers break the
   auto-increment counter (CAST returns NULL, counter resets to "1").
7. **SELECT before UPDATE.** Never run `UPDATE jobs SET ... WHERE id=N`
   without first confirming the job_id maps to the correct vehicle.

## CarUs Integration

CarUs is a personal vehicle maintenance AI assistant. It will integrate with
Waypoint and Shop Rewards systems and data to automate vehicle maintenance on a
client's (customer's) personal vehicle. This is still in development and very
much a concept at the moment.

The idea is that a customer can talk with their car on a personal or social
level. If there are concerns or issues, then an appointment can be easily made,
returning to a technician and shop they trust. The shop and tech will know the
vehicle and incoming work.

Waypoint's SQLite data maps to CarUs (Rogue Media Lab's vehicle relationship
web app) models:

| Waypoint Table | CarUs Model |
|----------------|-------------|
| vehicles | Vehicle |
| jobs | Service |
| job_parts | Parts |
| procedures | Service documentation |
| vehicle_specs | Reference data |
| inventory | Shop inventory |

CarUs vehicle spec YAML files are in `references/carus-specs/`.
See `references/waypoint-vs-carus-tech-workflow.md` for the full gap analysis
between Waypoint (command-driven, instant) and CarUs (conversation-driven, AI-mediated).

## License

MIT — see [LICENSE](./LICENSE) for the full text. Copyright (c) 2026 Mason Roberts.

## About

Waypoint is the system I (Mason) built and use daily at the Midas in Rock
Hill, SC. It's hand-rolled, single-author, and shaped entirely by real
shop-floor constraints: headset on, hands greasy, customer waiting. Every
command in the CLI reference above was added because I needed it on a
specific car, on a specific day.

This repo is the public-facing, PII-stripped version. The committed seed is
an export of the live shop database — 174 vehicles and 312 jobs — with the
customer table dropped, VINs and plates replaced, and free text scrubbed
(names, phone numbers, street addresses). The structure, the schema, the
cron, the pitfalls — all of that came from real use. If something here is
rough around the edges, that's because it had to ship to the bay first and
get polished later.

If you're an independent tech who's tired of fighting Tekmetric to log
a brake job, this might be useful. PRs welcome — keep it SQLite, keep
it instant, keep it voice-friendly.

— Mason, Rogue Media Lab

## For AI agents

If you're an AI agent setting this up (Hermes, OpenClaw, Claude Code,
or anything that can shell out), read [AGENTS.md](./AGENTS.md) first —
it covers installation paths, the CLI-as-API contract, schema quick-ref,
and pitfalls that humans never hit but agents will.
