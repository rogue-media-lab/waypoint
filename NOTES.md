# Waypoint profile — operational notes (rewritten 2026-11-10)

Old notes (path-refactor checklist pointing at `~/.hermes/scripts/`, standalone-gateway cutover table) are in
`skills-archive/2026-11-10/NOTES.md.pre-overhaul`. That checklist is done: `wp_paths.py` is the only path loader.

## Layout
- DB: `~/.hermes/data/vehicle_data.db` (WAL). Paths: `~/.hermes/data/waypoint_paths.yaml` → read via `scripts/wp_paths.py`.
- `scripts/`  vehicle_db.py (legacy monolith) · wp_cli/wp_jobs/wp_clock/wp_doctor/wp_common/wp_paths · waypoint_job_check.py · waypoint_backup.py · waypoint_export_cloud.py
  · spec pipeline: waypoint_intake, waypoint_batch_specs, amsoil_resolve (fitment-API URL resolver, restored 2026-11-11), canonicalize_specs, diff_extract, filter_extract, amsoil_fetch_save, waypoint_coverage, filter_report
  · waypoint_spec_worker.py = cron wrapper that drains `spec_jobs` (cron `97b35f06b69d`, */30 7-18 Mon-Sat → #labs-lounge, silent when idle)
  · wp_filters.py: filter-lookup / filter-for / filter-verify (read side of filter_crossref + filter_stock)
  · AMSOIL cache + batch logs: `cache/amsoil/` (NOT cache/scratch — pruned; NOT the old sage profile)
  · `migrations/` (m001 cleanup, m002 labor_type, m003 engine identity + filter fields 2026-11-11) · `tests/test_wp.py` · `archive/2026-10-research/` (retired one-shots)
- Skill: `skills/waypoint-shop` (replaces waypoint-vehicle-data / -service-jobs / -hours-query; old text in `skills-archive/2026-11-10/`).
- Git: this directory is a repo with a whitelist `.gitignore` (scripts, waypoint skills, notes, audits). `.env`, config and state are never tracked.
- Backups: nightly 02:00 cron `6de8dfa43aad` → `~/.hermes/data/backups/{daily(14),weekly(8)}`; older hand backups in `backups/legacy/`. Local only (Mason's call, 2026-11-10).
- Health: `python3 scripts/vehicle_db.py doctor`.

## Conventions
- Business dates/times are local. `created_at`/`updated_at` are UTC audit columns — never use them for "today".
- `vehicles.make` is UPPERCASE (normalized on write).
- Job refs: `#<job_number>` or `id:<id>`. Ticket refs: `T<n>`, `#<job>`, `vehicle:<id>`.
- TICKETS (from 2026-11-11, Mason): one ticket per vehicle visit, jobs = the services on it. New work on a car joins its open ticket (never another car's). Status derived from its jobs. Complete+labor = paid; active = not paid. Cutover (m004) ticketed today's work + all open jobs: T1 Escape #219, T2 Ram #256/#257. Older closed jobs have no ticket by design. Code: `scripts/wp_tickets.py`.
- Engine strings are canonical "6.4L V8" (vehicles + spec tables); spec matching is on displacement. VIN digit 8 = engine code for FCA/Ford/GM/Hyundai/Kia/Mitsubishi only.
- Waypoint was first built inside the sage profile. It is its own agent now: nothing here may read/write `profiles/sage/` (Mason, 2026-11-11).
- Cron script jobs run `no_agent`; scripts must live in this profile's `scripts/`.

## Open items for Mason
- Config system prompt (`config.yaml` → `agent.system_prompt`) still names `~/.hermes/scripts/vehicle_db.py`. Real path: `~/.hermes/profiles/waypoint/scripts/vehicle_db.py`. Config is Mason-only.
- `terminal.env_passthrough` lists DISCORD_BOT_TOKEN / DISCORD_ALLOWED_USERS; the gateway refuses them (90 log warnings/day). Remove from the list.
- `gateway_state.json` here is stale (Nov 2) and still says standalone; the running gateway (pid in `gateway.lock`) started Nov 5. Memory says "folded into the multiplex".
  Decide which is true and clear the other (unit files in `~/.hermes/systemd-disabled-2026-11-01/`).
- Auxiliary approvals fall back to paid `anthropic/claude-sonnet-5.5` (log warning). Set `auxiliary.free_only: true` or a `:free` model if that spend isn't wanted.
- Tavily search daily cap reached repeatedly (keyless free tier; no TAVILY_API_KEY in this profile's `.env`). Fix = add a key, or set another web search backend in config. Fallback providers keep searches working meanwhile.
- `config.yaml` model.default is still `anthropic/claude-haiku-5.5`; Opus 5.5 was set per-session with `/model` on 2026-11-11. New sessions revert unless the default is changed.
- Spec queue `needs_review` (2026-11-11): #385 2015 Equinox 2.4 and #389 2018 Tahoe 5.3 (Flex vs non-Flex share the VIN digit), #387 1997 GMT-400 (no AMSOIL model match).
- Past evals recorded WITH time (counted in hours, never reclassified): jobs #17 (diagnostic testing — billable, fine), #32, #70, #138 (brake inspections), #121 (vehicle inspection). Awaiting Mason: reclassify to no_charge or leave.
- Config: `config.yaml` has a stray `'` on line 143 (leftover from removing #brooke-maisy) — YAML does not parse. `config.yaml.proposed-v2` = same file minus that line, plus `auxiliary.free_only: true`. The brooke-maisy-image-capture skill is now orphaned.
- Other profiles still carry Waypoint skill copies: maestro (5), sage (2), sentinel (2). Default profile copies archived to `skills-archive/default-copies-2026-11-10/`.
- **Photos left behind on the Thinkpad: RESOLVED 2026-12-16.** Rows 1, 5, 6, 7 pulled back via scp (`md5sum` verified both ends) — `pop-os` (the Thinkpad) is reachable at 172.17.99.51 by key auth when it's awake; its wifi power-save made it invisible to ARP until it sent a packet. sshd lives there; SSH works from here without a password.
- The Thinkpad's `~/.hermes/data/vehicle_data.db` is STALE (Dec 14). Never point the Thinkpad back at it without re-syncing from here first.

## Fedora laptop migration (2026-12-14)
- This profile was imported from the Thinkpad to the Fedora laptop via `hermes profile export`/`import`.
- **Discord now lives HERE, not on the Thinkpad** (moved 2026-12-14 evening): this laptop runs `hermes-gateway-waypoint.service` (systemd user unit, linger enabled — starts at login) as a standalone gateway (config `gateway.standalone: true`, the supported shim until `hermes gateway migrate --multiplex` works for profiles under profiles/). Connected as Waypoint#7895. Cron jobs tick here (job-check weekday/Sat, EOD, nightly DB backup, health check, spec queue).
- **Thinkpad side**: waypoint gateway parked, `platforms.discord.enabled=false`, DISCORD_BOT_TOKEN removed from its `.env` (backup: `.env.pre-laptop-migration`, DISCORD_PLATFORM_ENABLED=false). Its `.env` there retains no Discord credentials; only one gateway may hold the token at a time.
- **To move waypoint back to the Thinkpad later**: on laptop `hermes -p waypoint gateway stop && hermes -p waypoint gateway uninstall` (or disable the user unit); on Thinkpad restore `.env` from `.env.pre-laptop-migration`, `hermes -p waypoint config set platforms.discord.enabled true`, then `hermes -p waypoint gateway start`. Then re-sync the DB (below).
- Model here: `z-ai/glm-5.3` via the **Nous** provider (shared OAuth at `~/.hermes/shared/nous_auth.json`, rehydrated). OpenRouter key not needed. `model.default` above still says haiku — that is Thinkpad-only context.
- Live DB + `waypoint_paths.yaml` pulled from the Thinkpad to this laptop's `~/.hermes/data/` on 2026-12-14 (151 vehicles / 257 jobs). **With Discord moved here, this laptop's DB is now the live one; the Thinkpad's copy is stale.** Re-sync before ever pointing the Thinkpad back at it.
- Quirk (mostly moot since 2026-12-16): the shell `python3` on PATH can be the Hermes venv/tools interpreter (no PyYAML); cron always runs on Hermes's bundled `tools/python-3.14` in isolated mode. `wp_paths.py` now carries a built-in fallback parser for `waypoint_paths.yaml`, so `vehicle_db.py` and friends run on any interpreter. If `_fallback_load` raises on a future config edit, fix the parser — don't pip-install into the Hermes runtime (updates wipe it).
