# Waypoint System Audit v1 — 2026-11-10

Scope: vehicle_db.py + 21 other scripts, 3 skills (+ 18 reference files), config.yaml, cron, vehicle_data.db, backups, logs.
Method: read-only. Nothing was changed. All numbers below came from live queries tonight.

## What is healthy (leave alone)
- DB integrity_check = ok, WAL on, no orphan rows, no duplicate VINs, no open time segments, no phantom time.
- Cron: 3 jobs, all `ok`, deliveries all `delivered` to #labs-lounge.
- Hours logic: `weekly` and the job-check report agree (3.1 hr billed, 22.0 banked).
- vehicle_db.py reads paths from waypoint_paths.yaml, fails loud on bad config; SQL uses bound parameters.
- find-or-create VIN-collision bug is fixed; booked-vs-actual split works.

## BROKEN (data or behavior is wrong today)
1. **No automated backup.** DB is the single source of truth. 18 hand-made `.backup-*` files in data/ (all from before a change, newest Nov 7). Nothing nightly, nothing off-box. No git on the profile/scripts either.
2. **3 of 6 photos are gone.** photos ids 2,3,4 point at `~/.hermes/image_cache/` (pruned). Rows survive, files do not. Only ids 1,5,6 are real.
3. **15 jobs have NULL job_number** (ids 3,7,12,14,17,20,21,23,24,25,26,37,53,54,55). 7 more have non-numeric ones (JOB-0521-001, LIN-2010-001, OIL-014, 0004-0007). Any lookup by job number misses them; the counter uses MAX(CAST) so non-numeric ones are silently treated as 0.
4. **Make casing is split.** 43 distinct `make` strings for 28 real makes (CHEVROLET/Chevrolet, TOYOTA/Toyota, NISSAN/Nissan, ...). Spec/labor/history lookups that compare make exactly miss half the fleet.
5. **Timestamps are mixed.** `created_at`, `updated_at`, triggers and table defaults are UTC (bare `datetime('now')`); `end_date` is local. 3 `start_date` values carry a time, the rest are date-only. The skill says the opposite (that end_date is the UTC one) — the skill is stale.
6. **Two wrong skill statements about the gateway:** the skill says `require_mention: true` is CRITICAL and free_response_channels must be empty; live config has `require_mention: false` and `free_response_channels: 1429492091620167807`. One of them is wrong. Also config.yaml system prompt points at `~/.hermes/scripts/vehicle_db.py`, which does not exist (real path is the profile's scripts/). Skills cover for it; the prompt itself is a trap.
7. **3 completed jobs are missing hours** with no explanation: job #14 A/C service (id 29), #44 brake inspection (id 63), #115 alternator (id 135). Another 5 no-time jobs are deliberate and explained in notes (#61 no-charge alignment, #132 no diagnostic, #147 and #159 time included in another job, #230 code read only) — those are correct, but the only thing marking them as deliberate is free text.
8. **Checkpoint rows violate the skill's own convention.** 8 rows in job_time_entries (ids 2,3,4,6,7,10,11,18) have `end_time NULL, duration 0`; the skill says marker rows must have `end_time=start_time`. They don't break sums today but they break the "closed" predicate.

## WEAK (works, but is fragile)
- **vehicle_db.py is a 3,691-line monolith** (165 KB, 81 functions, 50-branch if/elif dispatcher). `--help` doesn't exist, unknown command returns exit 0, no tests.
- **The CLI is missing the commands the skills keep needing**, so the agent falls back to raw `UPDATE ... WHERE id=` SQL by recipe: patch time on a closed job, job notes, outside-shop/warranty/no-charge completion, clock start/pause/resume/marker, photo archive, procedure title+step, vehicle-notes append, job lookup by job_number. Raw SQL by hand is exactly how the 2026-06-13 wrong-vehicle corruption happened.
- **job.id vs job_number are two counters that drift** (219 vs 239). The hourly report prints job_number; every CLI command takes id. Two skills carry warnings about it. A warning is not a fix.
- **The "meaning" of NULL time lives in free-text notes** (WARRANTY COMEBACK, outside shop, included in another job, no charge). Reports and audits LIKE-match notes. Should be a column.
- **Skill bloat:** waypoint-vehicle-data = 62.6 KB, waypoint-service-jobs = 56.8 KB, hours-query = 8 KB. ~127 KB (~30k+ tokens) when loaded, with the same material in two places (live clock, photo archive, labor tables, trim conflicts, label capture). Duplicate `labor-times.md` in both skills (5.2 KB vs 5.8 KB, already different). `references/json-schema.md` documents a JSON layer the system explicitly doesn't have. The skill's `scripts/waypoint_job_check.py` is a 509-byte stub that differs from the live 19.5 KB script — a drift trap the skill itself warns about.
- **14+ one-shot Oct 18–25 research/migration scripts** (amsoil_*, canonicalize_specs, filter_*, waypoint_engine_*, waypoint_backfill_*, waypoint_rerun_resolved, ...) sit beside the live ones with hardcoded `~/.hermes/data/vehicle_data.db`. NOTES.md's refactor checklist points at `~/.hermes/scripts/`, which no longer holds them. Either they are dead (archive) or they are live (fix) — nobody has said which.
- **waypoint_job_check.py** opens its own sqlite connections (7x), hardcodes the DB path and keeps its own copy of the work-week function; the skill says "single source of truth" and it isn't. Bare `except Exception` swallows weather failure silently (acceptable) but also anything else.
- **Two VIN caches:** `decode_cache` table (20 rows) vs `vin_decode_cache.json` (116 entries). Pick one.
- **Dead schema:** inventory (0 rows), inventory_transactions (0), plate_history (0), identity_audit (0) — the skill documents inventory commands that have never been used. total_labor_cost null on 232/237 completed jobs, total_parts_cost null on most; `paid_on` never set (0 rows); payment_status blank on 46 completed jobs.
- **Customers:** 11 customer rows for 149 vehicles; two are placeholders ("Customer", "Unknown"). Customer identity mostly lives in free-text notes. (Kept local by your design — this is about structure, not scrubbing.)
- **Spec confidence is thin:** 114 of 136 vehicle_specs are `single_source`, 1 verified on vehicle... Fine as research stock, but the answers it feeds look authoritative.
- **Search degraded:** Tavily hit its daily cap 21 times in logs; web lookups that feed the spec work fall back or fail. Tonight there were also DNS failures.
- **Memory bloat:** this profile's MEMORY.md carries Rails/Zuke/Sage/Maestro/Doña Rosa/Sentinel notes — injected into every shop-floor turn for no reason.
- **Notes drift:** NOTES.md says standalone gateway + systemd unit; host memory says it folded into the multiplex 2026-11-01 and the log still says "stays standalone (gateway.standalone: true)". Needs one source of truth.
- **Log noise:** 90x `env_passthrough refusing DISCORD_BOT_TOKEN` and 90x DISCORD_ALLOWED_USERS (config lines that can never work), 72x cron "origin has thread_id but delivery target lost it", 47x "can't keep up" (2-core box). Auxiliary approvals fall back to paid sonnet-5.5 (warning at 21:51).

## What should have been done differently
1. One job key, not two (id + job_number).
2. `labor_type` column (own / warranty / outside_shop / no_charge / included_in) instead of NULL-time-plus-notes convention.
3. Timestamps: one timezone policy at write time, ISO strings everywhere.
4. Normalize make/model on write (title-case map), one alias table.
5. CLI complete enough that raw SQL is never needed on the shop floor; CLI guards (refuses to complete with no time unless a reason flag is given).
6. Skills as short procedures + references; schema/CLI facts live in the CLI's own `help`, not in 120 KB of prose.
7. Smoke-test suite on a scratch DB copy before any script/schema change.

## PLAN (phased; each phase on a backup + scratch copy, nothing touches live DB first)
**Phase 0 — protect (30 min).** Nightly `sqlite3 .backup` to data/backups/ (14 dailies + 8 weeklies) via cron no_agent; copy to a second location; `git init` the profile scripts + skills. Archive the 18 loose backups into backups/.
**Phase 1 — fix known-bad data (1 hr, with your answers).** NULL/odd job_numbers, make casing normalization, 3 missing-time jobs, 3 dead photo rows, checkpoint-row convention, mixed timestamp formats.
**Phase 2 — CLI hardening.** Add: `help`, nonzero exit on error, `job-note`, `job-time`, `complete --no-time --reason <type>`, `clock start|pause|resume|mark|status`, `photo-add`, `procedure` with title/step, `vehicle-note`, `job-find <number|id>`. Add `labor_type` column (+ backfill from notes). Split vehicle_db.py into modules (db, jobs, specs, labor, clock) behind the same CLI.
**Phase 3 — job_check + scripts.** job_check imports vehicle_db helpers (one work-week function, one DB path). Sort one-shot scripts into live / archive. Refactor survivors off hardcoded paths.
**Phase 4 — skills diet.** Merge into one short operating skill (~10 KB) + reference files loaded on demand; fix stale claims; delete the stub script copy; drop json-schema.md. Update config system prompt path (you edit — config guard).
**Phase 5 — tests + monitoring.** ~30 smoke tests on scratch DB; weekly health command (`doctor`) that reports everything in "BROKEN" above and posts to #labs-lounge only if non-clean.
**Optional:** revenue/labor-cost columns using $158.84/hr, inventory (use it or drop it), customer structure.

---
## STATUS — 2026-11-10 (same night)
Done: Phase 0 (nightly backup cron 6de8dfa43aad, git, legacy backups moved), Phase 1 (m001), Phase 2 (wp_* CLI, labor_type m002, 18 tests passing),
Phase 3 (job_check on vehicle_db, wp_paths, 12 one-shots archived), Phase 4 (single skill waypoint-shop; old text in skills-archive/), Phase 5 (doctor + silent cron 43b01af433d6, tests).
Correction to this audit: job_time_entries id 15 is not missing (it belongs to job #234/id 254).
Left for Mason: job #44 hours; config.yaml system prompt path; env_passthrough lines; gateway standalone-vs-multiplex; paid auxiliary fallback; profile memory prune. See NOTES.md.
