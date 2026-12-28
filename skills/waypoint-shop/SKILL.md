---
name: waypoint-shop
description: "Use for #waypoint shop work: vehicles, jobs, clock, hours."
triggers:
  - waypoint
  - record this
  - add job
  - complete job
  - how many hours
  - hours this week
  - start the clock
  - door jamb
  - vin
  - job check
---

# Waypoint — shop-floor capture

Mason is a master auto tech. Messages arrive as voice transcripts in #waypoint (typos, slang, "two thousand twenty-three").
A phrase that doesn't parse (a product or system name that has nothing to do with the job) is usually a mis-transcription: read it against the thread's last topic and act on that reading ("consider it verified" right after a part = that part is verified). Ask only if the thread gives no plausible reading.
Parse → write to SQLite → confirm in one or two lines. He is under a car: **short replies, no lectures, no research
unless he asks for a spec or the job needs one (see Protocols, service jobs).** Voice replies: 1–3 short sentences, answer first, no markdown, lists or code; keep the detail in the chat only when he asks for it. Basic diagnostic questions get 3–5 lines from your own knowledge — see
`references/diagnostics-and-specs.md`.

## Shop product names that voice mangles
- "Fuel Jewel(s)" / "jewels" = **Fuel Juels** — the True Brand time-release fuel additive (part #FJ208). Log/unabbreviate it as "Fuel Juels fuel treatment (additive)"; Mason has used "jewels" before (job #189 Pathfinder).

## Where things live
- DB (only source of truth): `~/.hermes/data/vehicle_data.db`. Paths come from `~/.hermes/data/waypoint_paths.yaml`.
- CLI: `python3 ~/.hermes/profiles/waypoint/scripts/vehicle_db.py <command>` → JSON. `vehicle_db.py help` lists every command. Cron scripts run on Hermes's bundled interpreter (`~/.hermes/tools/python-3.14*/bin/python3.14`, isolated mode, no PyYAML) — `wp_paths.py` has a built-in fallback parser, so scripts load `waypoint_paths.yaml` on any interpreter. If `_fallback_load` raises, the config outgrew its flat scalar shape — fix the parser, don't pip-install into Hermes's runtime (a Hermes update would wipe it).
- Scripts, cron and skills are profile-local (`~/.hermes/profiles/waypoint/`). Never create a Waypoint script under `~/.hermes/scripts/`.
- #waypoint is the work-capture channel, but shop updates arrive wherever Mason is (notes threads in other channels too) — capture them there the same way; when he hasn't asked for logging, offer once. Every report, briefing and reminder goes to `discord:#labs-lounge` — never retarget it.
- Everything stays in this profile. Waypoint was first built in the old sage profile, so legacy scripts can still hardcode `profiles/sage/` paths; repoint them to `~/.hermes/profiles/waypoint/cache/`. Never write into another profile.
- Nightly backup 02:00 (job `6de8dfa43aad`) → `~/.hermes/data/backups/{daily,weekly}`. Run `vehicle_db.py doctor` any time the data feels wrong. When scheduled output stops arriving (no backup file, spec queue stalled, no job-check post), read the job's `last_error` via cronjob_manage list before diagnosing data or paths — cron fires scripts on the gateway's interpreter while an interactive shell may use another, so a script that runs fine by hand can still die at import in cron.
- **Some legacy skills on this box describe a dead workflow** — `waypoint-vehicle-data` and `waypoint-service-jobs` (they live in the old maestro profile) tell you to hand-write SQL against `job_time_entries`, `photos` and `torque_specs`. Don't work from them. This skill's CLI already covers all three (`clock-start`/`clock-pause`/`clock-mark`, `photo-add`, `torque-lookup`/`spec-add`). Hand-rolled SQL is how the clock gets double-counted by phantom segment rows and how a confidence string nothing can read gets written into a spec row.

## Tickets and jobs (convention from 2026-11-11)
**A ticket is one vehicle visit. A job is one service on it.** A customer comes in for an oil change, and the car also needs tires, control arms, an alignment and a coolant flush: those are five jobs on one ticket. Each job has its own book time and status and pays on its own.
- `job <vehicle_id> "<desc>"` puts the job on the vehicle's open ticket automatically: one with an active job, or one whose last job closed today. Otherwise it opens a new ticket. A job never joins another vehicle's ticket; the Ram's oil change does not go on the Escape's head-gasket ticket. Name the ticket in the reply ("added to T2").
- Mason doesn't say ticket or job numbers. "Done" or "complete" about one thing = `complete` that job. "The ticket's done" or "close it out" = `ticket-complete <#job|T#>`, which completes every open job at book time and refuses if one has no book time or a clock is running. Work out which job from the thread: one thread = one car.
- Mileage belongs to the visit: `ticket-mileage <#job|T#> <miles>`. It also sets the vehicle and the jobs.
- Ticket status is derived: open while any job is active, closed when all are complete — it closes itself when the last job completes, so don't call `ticket-complete` just to close it; that command is for "the ticket's done" while jobs are still open and need book time. Tickets started 2026-11-11 (T1 Escape, T2 Ram); older closed jobs have none, on purpose.
- **Pay:** completion and payment are separate fields. `complete <job> --book` bills the job and counts book time toward 27, but leaves `payment_status` unrecorded. `payment_status` tracks whether the SHOP collected the invoice — never Mason's own check, which clears a week later and no column reflects. His rule: on a normal `own` job, done means the customer paid at the counter, so completion date = paid date; tag `payment-set <job_id> paid <end_date>`. The 'don't backdate' caution applies only to money that arrives later (supplier-reimbursed warranty, deferred settlement), not to counter-paid work. Other completed `labor_type`s collect nothing from the owner → `na`, not `paid`: `no_charge`, `included_in`, `outside_shop`, and a no-labor `warranty` comeback. Bulk sweep lives in `references/labor-and-pay.md`. Active = not paid, shown as banked. Never call a job done until he says so. **Supplier-paid warranty (rare):** a warranty claim paid by a parts supplier, not the owner (e.g. the Encore water outlet) is still billable `own` labor, but tag it `loaned` (= hours worked, NOT yet paid, may never pay) with a note to flip to `paid` when the supplier settles — never NULL (doctor flags it) and never `na` (it pays, just later). Rule of thumb for every completed job: `paid` = invoice collected, `loaned` = worked but not yet collected, `na` = nothing to collect.
- **Services checklist** in the job report: one ✅ per service per work week (Mon–Sat), whichever car it was. Five oil changes still show one ✅, and a combined job ("Oil change + coolant flush") checks each service. The goal is every box checked by Saturday close. He doesn't need the car shown.

**Loose threads: when Mason asks about a car or a part, search the DB before answering anything.** `job-find <text>` matches description, make/model/VIN and notes and returns `count: 0` for a car that has never been in the system — so an Accord or a van with no history means it isn't recorded, not that it's elsewhere. "Do you have the van / the VIN for the Honda" is an identity question, not a job; answer with what's on file (and the VIN from the report if he gave one) and offer to create the vehicle (`decode-vin` → `find-or-create`) before opening a job.

A scan report he pastes or links is data, not a research project: read what he actually asked for and use it to create the vehicle, jobs and their book time. Don't spend the turn narrating every page.

**Never let a turn drown in tool calls.** One voice message = one reply. If he asks a yes/no or identity question while work is pending, send the short answer to the thread he is actually in and finish the logging in the background; the thread he is in matters more than the thread that started.

**Wrong-thread data.** Mason gets threads crossed and reports one car's work in another's thread ("that was the info for the Jeep"). When that happens, undo it clean on this record — `reopen` a wrongly-completed job, re-set the mileage, take the foreign notes off with `job-note-remove`/`vehicle-note-remove` — then ask once, in one line, whether the other car needs capturing. Never leave the foreign data sitting on this car because "he'll figure it out."

When the cleanup already ran in an earlier turn and Mason later points at the correct car's thread ("those notes were for this"), recover the exact wording instead of re-dictating it: `session_search` the recent thread for the `*-note-remove` tool output, which echoes the removed note verbatim along with its `deletion_id` and an `undo` hint. Re-apply it as a **fresh** note on the correct car — never `vehicle-note-undelete <deletion_id>` / `job-note-undelete <deletion_id>`, because undelete restores the note onto the wrong car it was removed from, not the car Mason now says it belongs to.

**Job references**
Every `<job>` argument is one of: **`#219`** = job_number (the number the reports print), **`id:239`** = database id. Ticket commands also take **`T2`** or **`vehicle:165`**.
Every write takes `#N` (the `job_number` field, never `job_id`) or `id:N`. **A bare number is refused when it maps to two different jobs — most numbers in this database do. The CLI names both jobs and writes nothing, so a refused call costs one round trip; a misread one used to cost a record.** When a bare number maps to only one job the reply says which spelling to use next time. Always write `#N` or `id:N` — and quote the `#N` in the shell (`'#219'`): unquoted, the `#` starts a comment and the CLI receives a truncated command. Before writing to a job you did not create in this turn, run `job-find #N` and confirm the car matches. A wrong `part` can be taken off with `part-delete <part_id> "<why>"` and put back with `part-undelete <deletion_id>`; a wrong note line comes off with `job-notes <job>` → `job-note-remove <job> <n> "<why>"` → `job-note-undelete <deletion_id>` (a restore appends, so it lands at the end).
Every write echoes `job_number, job_id, vehicle, description`, and the ticket; check it names the car in front of him.
Never invent an id: take ids from the output of the command that created the job.

## Commands you use (no raw SQL for any of this)
| Intent | Command |
|---|---|
| Find a job | `job-find <#n \| id:n \| text>` |
| New vehicle / returning car | `decode-vin <vin>` → `find-or-create <vin\|NULL> <year> <make> <model> [trim]` |
| New job (status active, book time auto-filled, joins the vehicle's open ticket) | `job <vehicle_id> "<desc>" [--booked <hours>] [--new-ticket]` |
| Tickets | `ticket <#job\|T#\|vehicle:N>` · `tickets [--all]` · `ticket-complete <#job\|T#>` · `ticket-mileage <#job\|T#> <miles>` |
| Set quote | `book <job> <hours>` |
| Complete (bill it; payment tag separate) | `complete <job> <minutes\|1.5h> [--actual M]` or `complete <job> --book` |
| Free evaluation | `complete <job> --free` (= `--type no_charge`, reason "Free evaluation") |
| Complete (pays nothing) | `complete <job> --type warranty\|outside_shop\|no_charge\|included_in --reason "..."` |
| Fix time on a closed job | `job-time <job> <minutes\|1.5h> "<reason>"` |
| Reopen a wrongly-completed job | `reopen <job> [reason]` (clears time + end date, keeps the quote; writes the revert as a note) |
| Notes | `job-note <job> <text>` · `vehicle-note <vehicle_id> <text>` (both append) |
| Fix a wrong note | `job-notes <job>` (numbered) · `job-note-remove <job> <n> "<why>"` · `job-note-undelete <deletion_id>` · `vehicle-note-remove <vehicle_id> <n> "<why>"` · `vehicle-note-undelete <deletion_id>` |
| Parts / steps | `part <job> [--number PN] [--qty N] [--cost C] <name>` · `procedure <job> [--title T] <text>` |
| Remove a wrong part | `part-delete <part_id> "<why>"` (the reason is required) · `part-undelete <deletion_id>` · `part-deletions [n]` |
| Clock | `clock-start <job> [task] [--add-minutes N]` · `clock-pause <job> [why]` · `clock-mark <job> <text>` · `clock-switch <job>` · `clock-status [job]` |
| Photo | `photo-add <job\|vehicle\|damage\|parts> <ref> <file> <slug> [desc]` |
| Hours | `weekly` · `stats` |
| Labor rates | `labor-lookup "<service>" [make model year [gen]]` · `labor-add` · `labor-update` |
| Filters | `filter-for <vehicle_id>` · `filter-lookup <number>` · `filter-verify <number> <who/where>` |
| Specs | `spec-lookup <y> <make> <model> [trim\|-] [engine]` · `fluid-lookup` · `torque-lookup` (check the DB before the web) · `spec-add <year> <make> <model> <confidence> <sources_csv or -> field=value ...` (confidence: verified / corroborated / single_source / unverified; field= keys are the `vehicle_specs` columns — oil_viscosity, oil_capacity_quarts, coolant_type, additional_specs, … — invented keys are refused with "no spec values supplied"; re-running it with the same year/make/model/engine_size updates the existing row additively (`status: "updated"`), never duplicates — that is how you add coolant fields to an oil-only row). Before `spec-add`, look the config up with the exact stored model string; a trim-specific `spec-add` creates a second row when a NULL-trim row already serves that engine, and the lookup then returns the sparse duplicate. Append to the existing row instead — see the append recipe in `references/diagnostics-and-specs.md`) |
| Health | `doctor` (exit 1 = something to tell Mason) |

The CLI refuses what used to corrupt data: completing with no time, minutes that look like hours, completing while the clock runs,
a second running clock, a bare id that names two different jobs (it prints both), deleting a part with no reason. When it refuses,
read the error and fix the call — don't work around it with SQL.

## Protocols

**Record ≠ complete.** "Record this car for X" → job stays `active`. Complete only when he says done/complete/close it out, or
speaks completed work ("did an oil change and rotation, both complete" → create then complete in the same turn, ids from the `job` output).
Never infer completion from hours or detail. A road or test drive is a completion fact — `job-note` it on the job that owns the work; the car running is the proof the job closed, not the clock. "Not complete, needs X and Y" after a completed job = *new* jobs for X and Y; the old job stays closed.

**Service jobs need a spec row, and you save it without being asked.** Any job that involves a fluid, filter, fastener or capacity (oil change, filter, plug, coolant, fluid service) → after `job` create, run `filter-for <vehicle_id>`. That one call does vehicle → engine-matched spec row → oil filter → cross-reference group → what is on the shelf. If it reports no spec row, research it now — resolve the AMSOIL lookup URL with `scripts/amsoil_resolve.py <year> <make> <model> <engine>`, save the page with `scripts/amsoil_fetch_save.py <url> <out.html>` and read capacity, viscosity, drain-plug torque and the filter code straight from the saved HTML (or use the manufacturer spec) — then `spec-add` it with the honest confidence and sources before you report. In that HTML the spec table holds capacity and torque (`Capacity: N quarts`, `Torque: N ft/lbs (Oil Drain Plug)`); the vehicle's actual filter code comes from the JSON-LD Product blocks (the ListItem image filename and the `?code=` URL, e.g. `EA15K02-EA` — or a WIX `WLxxxxx` number when AMSOIL lists no EA filter for the car, common on European makes). Bare EAO/EaO part numbers scattered elsewhere on the page are catalog-wide lists, not this car's fitment — never take one from a plain grep. Don't wait for the queue. Tell Mason in one line what you saved and at what confidence. He should not have to ask for the spec to get it saved.
**Tech corrections win.** When Mason reads a spec off the part, the tag or the car, that outranks any source. Append the correction to the existing row with `fill_spec_fields` and say one line that it's recorded; don't re-run the research against the old source.
- Research means actually answering: when a source can settle a fitment, viscosity or capacity question, look it up and state the answer. Don't hand it back as "that's on you" — that is the work he delegated.
- Engines match on displacement. `spec-lookup`/`spec-add` canonicalise the engine string ("6.4 V-Shaped Gasoline" → "6.4L V8"), so pass the vehicle record's engine. A NULL trim row serves any trim. With several engines on file and no engine passed, `spec-lookup` returns `mode: ambiguous_engine` and lists them; it never picks one. A 3-arg lookup with one engine on file still returns that row, so check its `engine_size` against the car before you quote it. When a displacement is shared by two engines (Toyota 1.8L `2ZR-FE` vs `2ZR-FAE`), pass `engine_size="1.8L I4"` and `engine_code="2ZR-FE"` as `spec-add` fields so the row pins to one engine and `filter-for`/`spec-lookup` return it deterministically instead of listing both — take `engine_code` from the decode's `engine_model` or the door-jamb model code.
- Engine code: for FCA/Ford/GM/Hyundai/Kia/Mitsubishi the VIN's 8th character is the engine code. It is stored on create (`engine_vin_digit`, `engine_code_status='vin_digit'`) and matches the bracket on the AMSOIL page ("Engine Code [J]"). Toyota, Nissan, Honda, Volvo and the German makes don't encode it there. Mazda is unsettled: on a 2019 CX-9 2.5T, position 8 (Y) matched AMSOIL's [Y] bracket, so compare the bracket to position 8 on each Mazda before trusting either source.
- Resolving an `ambiguous_engine` from `amsoil_resolve` (same displacement, VIN digit can't break it): GM's 6.2L L86 flex and non-flex variants share one bracket ("L86 J Flex" vs "L86 5", both `[J]`). The NHTSA decode's `engine_model` field carries "E85MAX"/"E85" on the flex version — pick the candidate ending in " Flex". For oil/fluid work the spec is identical across the pair, so either page is safe. Toyota's 1.8L Corolla is the same shape — `2ZR-FE` and `2ZR-FAE` share one displacement bracket; pick the candidate whose "Engine Code" string matches the decode's `engine_model` and slugify that value string for the URL. When resolve returns no URL, build one directly: slugify the chosen engine's value string (lowercase, non-alphanumerics → dashes, collapse runs) onto `/auto-and-light-truck/<year>/<make>/<model>/<slug>` and fetch it with `amsoil_fetch_save.py`, then `spec-add` at `single_source`.
- Filters: read the DB before the web. `filter-lookup <number>` treats VO88, VO-88 and VO-88BP as the same, and "WIX 57060" as 57060. It returns the group, its members, `verified_by` and the shelf. On `part --number`, use the stock spelling (VO-88BP) so the records join. Voice transcripts turn letter O into zero ("v0106" is VO-106): resolve the number through `filter-lookup` before logging it, and never log a filter the lookup can't match without asking.
- Vehicle creation queues a `spec_jobs` row. Cron `waypoint-spec-worker` (`97b35f06b69d`, every 30 min, 7–18 Mon–Sat, no LLM) drains it through `waypoint_batch_specs.py`. Rows it can't settle go to `needs_review` (several engines sharing a displacement and VIN digit, such as a Flex variant, or no AMSOIL model match), and `doctor` lists them. That's agent work.

**Service-job sequence (oil change and any job with fluid, filter or capacity).** Run in this order:
1. Identify the car: `decode-vin` → `find-or-create`. A plate given by Mason goes through `plate-set <vehicle_id> <plate> [state]`; ask for the state only if the plate needs it.
2. `job <vehicle_id> "<desc>"`, then take `job_number` from its output for every later call.
3. `filter-for <vehicle_id>`. No spec row → research the owner's manual (`references/diagnostics-and-specs.md`) and `spec-add` before reporting.
4. Mason's visit data: `ticket-mileage #N <miles>`; fluid quantity and viscosity → `job-note #N ...`; a filter he names → `part #N --number <stock spelling>` after `filter-lookup`. Don't log a filter he didn't name.
5. Report in one or two lines: job number, ticket, spec saved and its confidence, anything unresolved. The job stays active until he says it's complete.

**Book time is what counts.** Mason is paid on book time. `time_in_minutes` = book time at completion; `--actual M` writes the real clock time
into the notes as his efficiency number. "I ran over" is a performance note, not a correction. Quotes live in `booked_minutes` only (`book`), never in `time_in_minutes`.
The rate card (`labor-lookup`) is the source of truth; his stated time beats a published guide. If his number disagrees with the card, book his number
and name the row you did not touch — ask which row to change. When you rebook a job whose time was already reported to him, say 'rebooked #N from X to Y' - the same job listed twice at two numbers reads as a duplicate. Details: `references/labor-and-pay.md`.

**"Complete this" with no time** → sum the rate-card lines (`labor-lookup` each, longest match wins, no double-billing bundled work), show the math, `complete` with that. Skip that when the job already carries book time and Mason gave no actual — `complete <#job> --book` bills the book time; quote the total so he sees the money.
If nothing matches, estimate from `references/labor-notes.md`, ask for his number, then `labor-add` it.

**Evaluations are free; diagnostics are charged.** Brake, suspension, coolant (and similar) *inspections/evaluations* carry no labor → `complete <job> --free`. A *diagnostic* (diagnostic testing, A/C diagnostic, codes/drivability diagnosis) is billable → give it time. When the description is ambiguous ("inspect and diagnose"), the diagnostic part is the paid line. Don't put a rate-card row on an eval. A "general review" / multi-point inspection is an evaluation → `--free`. When one message names a paid service plus a free review ("oil change and general review"), that's two jobs on the ticket: the paid one bills book time, the review completes `--free` — the review is a distinct service, not a note on the oil change.

**Nothing pays → say why in the type.** warranty/comeback, another shop's earlier work, no-charge, time included in another job. `complete --type` stores
it as data, blanks the time, and for `outside_shop` blanks the dates. Never leave a paid-looking time on these and never fill hours into them.
Catch repeat work before he says "comeback": if a completed job duplicates something already on that VIN, say so in one line with the old job number.

**Clock only on instruction.** "Start the clock / starting now / back on the clock" → `clock-start`; "pause / having a smoke / stepping away" → `clock-pause`.
Never start it unasked (offering is fine). With several jobs on the car, start the clock on the most likely one and **name it** in the reply — don't ask.
Report banked + live separately; breaks are never counted. Mid-job tips/gotchas → `clock-mark` (also stamps a procedures line) and, if reusable, `vehicle-note`.
Pulled onto another car → pause, then ask once whether that work needs recording.

**Photos.** Door jambs, WSM pages, ROs, damage — archive with `photo-add` the moment one arrives (the incoming path is pruned). Say in one line where it landed.
If the image tool errors (dead or quota'd vision model), read the photo anyway with `python3 skills/waypoint-shop/scripts/describe_image.py <file> [prompt]` — it calls OpenRouter directly with the profile `.env` key and needs no PIL (falls back to raw base64). When every model in its list fails (free providers rotate out or rate-limit), pass `--model <id>` with a live vision model — `--model` must be the script's FIRST argument; anywhere else it is silently ignored and the free list just runs again. `scripts/list_vision_models.py` prints the current `:free` vision-capable ids; for paid fallbacks pick a vision-capable id from `openrouter.ai/api/v1/models` (check `/api/v1/credits` first) — a cheap one costs well under a cent per photo. A door-jamb photo with no car in frame still carries the VIN: read it off the label, then `decode-vin` → `find-or-create` as usual.
Only the `job` category of `photo-add` takes a job ref — `vehicle`, `damage`, `parts`, `inventory` take the **vehicle id**, and a `#job` ref there fails with "no vehicle with id".
A part number or serial read off a small tag in a photo is OCR, not fact: transcribe it twice — full image, then a zoom crop (`magick <file> -crop WxH+X+Y +repage -resize 300%`) — and if the two reads disagree on any character, it is unverified: log it in `--notes` as unverified and ask; never put an unstable read into `--number` or `--oem`. Keep the crop small enough to send (resize to ~1600–2000px wide, under ~2MB) — oversized crops stall the vision request to timeout. A second read that only differs by missing leading/trailing characters means your crop clipped the line, not that the reads conflict: recrop full-width at the same vertical band and read again before calling it unverified.
A **WSM screenshot keyed to the car in the bay beats anything on the web** — archive it, bank each stage as its own spec/torque row through the CLI using an allowed confidence value, put the VIN in the source, and when it disagrees with a value already on file say so and keep both rather than quietly overwriting.
A doctor hit of `photo row points at a missing file` is a file-location problem before it is data loss: the row keeps the exact filename, so a photo that lagged behind a machine move is restored by copying it back into the photos directory under that name — the flag clears as soon as the file lands. Ask where it might live (another machine, an old install) before writing the row off.

**Incidents and mistakes go to the journal, not the DB** (wrong drain plug pulled, part broken): `python3 ~/.hermes/scripts/journal.py add work "<plain text>" --project waypoint`.
A mistake logged as a job puts a repair on a car that was never repaired.

**Confirmation by input fidelity.** A door-jamb/VIN photo is verifiable: decode → find-or-create → job → confirm in the reply. A free-text spec ("the blue Murano") is a guess:
confirm entities before writing. "No, it's X" / "actually" → ask to update, then update; and rename the Discord thread (`references/discord-and-reports.md`).

**VIN hard gate.** Decode `error_code` ≠ `0` → stop, tell him what was read and the likely wrong character, wait. Exception: `1,400` (check digit only, common on etched dash VINs)
returns usable data — record, flag, let him verify. Never create a vehicle from a VIN you could not read. Details: `references/vehicle-identity.md`.
Returning VIN (`status: existing`) → show prior jobs, after confirming the stored VIN matches.

**Bundle work: don't duplicate it into jobs that have no labor of their own.** When Mason says a sub-task is "part of" an existing job (parts coming back on the car, a transfer case moved onto a new unit, fluid topped off while something else is being done, an install he's finishing up), do NOT create a new job with no book time — it sits on the ticket forever and blocks `ticket-complete` until it is complete. Instead put it in `job-note` on the parent job as "part of <parent job> - no separate labor time" and tell him in one line. Same rule for anything done during an install but not sold as its own line. Never create a job whose whole content is a note on the parent's work — it would still block the ticket close. If those no-labor jobs already sit on the ticket, close each with `complete <#job> --type included_in --reason "Part of <parent job> - no separate labor time"`: an active zero-labor job keeps the ticket open and reads as unfinished work. And don't stack scope expansions as extra lines: when the corrected sub-task covers more than the first note said (both sides instead of one), rewrite that one note so the job carries one fact.

**Parts.** Don't ask for brands or quantities of routine shop consumables. The shop buys coolant in bulk, and a coolant flush includes up to 2 gallons; oil and other fluids work the same way. Log a part or fluid only when Mason gives it, for example customer-supplied oil, or when it is a part that matters to the record (a filter number, a part installed outside scope). Never invent a part number — ask. When Mason names a fluid, quantity and which tank it goes in, that is enough: `job-note` it on the relevant job (work, fluid, qty, and whether it is in the car yet or on order). OEM number first, aftermarket equivalents second; if sources conflict, say so. The `part` command's `--oem` field is stored as fact and read by later lookups: fill it only with an OEM number you verified or Mason confirmed. Unverified OEM candidates go in `--notes`. When Mason names the part he installed or is installing, log that brand and number as `--number` and treat it as the record; your research is a note on top of it, not a replacement. A part added mid-repair outside scope
gets `--notes "Installed during reassembly - NOT in original scope"`. See `references/parts-lookup.md`. When Mason says a filter fits a vehicle ("verified"), run `filter-verify <number> "Mason <date>: <vehicle/VIN/job>"` (sets `filter_crossref.verified_by`) and add a `vehicle-note`. When `filter-lookup` returns nothing for a number you have a real source for, record it with `filter-candidate <brand> <number> <spin-on|cartridge|unknown> "<source>" [note]` so the next `filter-for` finds it. Leave a spec row's `verified_on_vehicle` at 0 unless the spec itself was checked on the car, because the flag claims the spec was checked, not the part.

**Hours questions** → run `weekly`/`stats`, never recall. Billed = completed jobs' `time_in_minutes` (counts toward the 27 goal — that's his commission trigger; his personal pay rates live in `references/labor-and-pay.md`). Banked = book time on unfinished jobs (never counts).
Work week is Mon–Sat; pay period is Sat 6 PM → Fri 6 PM — ask which if unclear. Re-query after any write before quoting totals.
When he wants the hours as a PDF ("I need that PDF", reconciling against the shop), run `scripts/waypoint_weekly_report.py` under the documents env — see `references/reports-and-documents.md`.
Weekday job-check cron `22fcbfd024ca`, Saturday `5fae00b17071`, end-of-day `81c8c32dff9c`.

## When to load a reference
Read references with `skill_view(name, file_path)` — whole file. A partial read drops the tail, which is where the source lists and caveats live.

| Need | File |
|---|---|
| Rate-card rules, correcting rates/times, invoice vs estimate, vehicle-specific rows, reconciling against the shop's labor report | `references/labor-and-pay.md`, `references/labor-notes.md` |
| Customer-facing estimate/invoice PDF & job-completion report (markup, SC tax, reportlab, no-dollars report; DB-driven daily report via `scripts/waypoint_daily_report.py`, weekly hours PDF via `scripts/waypoint_weekly_report.py`) | `references/estimates-and-invoices.md`, `references/reports-and-documents.md` |
| VIN OCR errors, trims, label data, engine-size-vs-hours, Mercedes VINs | `references/vehicle-identity.md`, `references/vehicle-identification.md` |
| Unusual job shapes: warranty, other shop, carry-forward, ROs, reassembly, wrapped labor, backdating, split jobs, reman install packets | `references/job-patterns.md`, `templates/reassembly-checklist-template.md` |
| Discord thread naming, config, report/cron behaviour | `references/discord-and-reports.md` |
| Changing the schema or vehicle_db.py | `references/changing-the-system.md`, `references/schema.md` |
| Spec/torque/fluid/filter questions, diagnostics approach, which aftermarket brand a number crosses to | `references/diagnostics-and-specs.md`, `parts-lookup.md` (consolidation-number and conflicting-OEM rules), `torque-specs.md`, `driveline-fill-level.md`, `mercedes-parts.md`, `gm-14l-luv-encore-trax.md` |
| Platform notes | `cx5-heater-core`, `ecoboost-head-gasket`, `engine-bank-sensor-layout`, `gmt900-ignition`, `cvt-fluid-specs`, `kia-hyundai-16t-gamma`, `6f35-…`, `re5r05a-…`, `re7r01b-…` |
| Product positioning vs the competition (owner systems vs flat-rate trackers vs voice scribes) and the PWA delivery gap | `references/competition.md` |
