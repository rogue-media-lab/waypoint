# Changing the system (schema, vehicle_db.py, scripts)

## Layout
`scripts/vehicle_db.py` (legacy monolith, spec/DTC/torque/plates/payments) + `wp_cli.py` registry → `wp_jobs.py`, `wp_clock.py`, `wp_doctor.py`; shared `wp_common.py`
(job refs, make normalization), `wp_paths.py` (the only path loader). Migrations in `scripts/migrations/`, tests in `scripts/tests/`, retired scripts in `scripts/archive/`.
New commands go in a `wp_*` module and register in `COMMANDS`; they win over legacy branches in `vehicle_db.main()`. Modules open the DB only through `vehicle_db.get_connection()`.
**One connection per write.** A module that holds an uncommitted write on its connection and then calls a helper that opens another connection will deadlock ("database is locked").

## Sequence for any change
1. Feature work is in git (`~/.hermes/profiles/waypoint`, whitelist `.gitignore`). Commit before and after.
2. `scripts/waypoint_backup.py` (online backup, verified) before touching the live DB.
3. Write a migration script `migrations/mNNN_<what>_<date>.py` with a dry-run default and `--commit`; assertions inside; run it on a **copy** first
   (`WAYPOINT_PATHS_CONFIG=<yaml pointing at the copy>`).
4. A new column goes in two places: `CREATE TABLE` in `init_db()` and an idempotent `ensure_*` (`PRAGMA table_info` check) called from every reader/writer — cron scripts import `vehicle_db` and never run `main()`.
5. Run `python3 -m unittest discover -s scripts/tests` (copies the live DB, ~2 min on this box under load), then the real consumers: `vehicle_db.py weekly`, `waypoint_job_check.py`, `doctor`.
6. Update the skill in the same pass.

## Pitfalls
- Fuzzy patches on repetitive SQL blocks can silently swap a column for a neighbour; re-read the block after any non-exact match.
- Before running any legacy or archived script (even a quick import test), grep it for `profiles/` paths — several spec-pipeline scripts hardcode cache/log paths into another profile (`profiles/sage/...`), and running them writes there. Repoint to `~/.hermes/profiles/waypoint/cache/` (not `cache/scratch/`, which is pruned) first.
- A "fix these problems" request is a system change: commit, `waypoint_backup.py`, then edit. Stop at a clean checkpoint when interrupted and say exactly what is applied vs. not yet wired in.
- Never write a Waypoint script under `~/.hermes/scripts/` — cron only resolves from the profile's `scripts/`, and symlinks back are rejected.
- `job_number` counter = `MAX(CAST(job_number AS INTEGER))+1`; non-numeric job numbers reset it. `doctor` flags them.
- `vehicle_db.py` runs as `__main__`; modules `import vehicle_db`, so `main()` registers the module under that name before dispatching (otherwise it loads twice).
- Sqlite `datetime('now')` is UTC. Use `'localtime'` for business dates; `created_at`/`updated_at` stay UTC (audit only).
- No direct DB writes for shop data (jobs, parts, vehicles, specs). Mason expects every write to go through a CLI command. When the CLI can't do something (editing a part line, a part's supplier, job mileage), say which command is missing and add it as a `wp_*` command with a test, then use it. Don't write a one-off SQL script, even a careful SELECT → UPDATE → SELECT one. Migrations are the only exception, for schema and backfills, run with dry-run first.
- Schema reference: `references/schema.md` (generated from the live DB 2026-11-10; trust `.schema` over it).
