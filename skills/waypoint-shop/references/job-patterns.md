# Job patterns

## Returning customer
`find-or-create` is the only entry point (never `vehicle`, it hard-fails on a duplicate VIN). When `status: existing`, verify the stored VIN equals the one in hand, then
pull history: `SELECT job_number, description, status, start_date FROM jobs WHERE vehicle_id=? ORDER BY id DESC` and show it compactly with the new job.
If the prior visit's notes carry a "return work / do on next visit" list, the new job **is** that list: build the description from it, `job-note` the findings and every "do not"
(no flush machine, wrong fluid, TSB that doesn't apply), leave the old job closed, and check `booked_hours` came back non-null from a long description.

## Another shop's work ("came from Greensboro, they did a tune-up and coolant flush")
One job per service: `job` → `complete <job> --type outside_shop --reason "Greensboro, before the vehicle arrived"`. Dates are blanked deliberately; ask once for the date if he knows it.
Capture the diagnosis in the same breath as a `procedure` ("Arrival diag: combustion gas test positive...") and `vehicle-note` it.
A user-added item not on a printed RO is recorded as "(per Mason, not on RO)".

## Warranty / comeback
`complete <job> --type warranty --reason "Comeback on #<prior> (<date> <service>). Root cause: ..."`. Pull the VIN's history first and mention the earlier job in the reply
(one line, no lecture) — it's the only moment to flag a parts claim before the old unit is scrapped. If the car still isn't fixed, `vehicle-note` it.

## Inspection follow-up ("Not complete…")
New jobs for each discovered item; the inspection job stays complete.

## Labor wrapped into another line
One job absorbs all the labor; the folded job completes at zero. Order matters:
1. Rebook the absorbing job to the invoice hours - an invoice labor total divided by the labor rate = hours, and a result clean to the penny confirms the rate; book his rounded number when he chooses to round.
2. `job-note` both jobs (what was wrapped, which line it landed on).
3. Complete the FOLDED job first: `complete <folded> --type included_in --reason "Labor wrapped into #<absorber> per invoice"` - then `ticket-complete`, which refuses any job with no book time, so a folded job left active blocks the whole ticket close.

## Job split with another tech ("split a brake job with DJ, 1.7 total")
`job` at the full flag time (`--booked 1.7`), then `complete` at **his share** — half unless he states the divide — because `time_in_minutes` is what pays him; the other tech's half never counts toward his 27. `job-note` the total, the share and the split assumption so a wrong divide is one `job-time` fix. Work he names as not his ("that one's the shop's") gets no job at all.

## Correcting something already recorded
SELECT before any change; use `job-find`/`job-details` to confirm the job belongs to the car in the conversation. Time → `job-time`. Description/status changes have no CLI yet:
use SQL with `WHERE id=<id>` from a fresh SELECT, then SELECT again. (An UPDATE that assumed a block of ids belonged to one vehicle hit a different vehicle — always confirm the car before writing.)
Completion DATE has no CLI (`complete` stamps now, `job-time` never touches `end_date`), and every report buckets by `DATE(COALESCE(end_date, start_date))` - so catch-up recording ("this was done yesterday") must be fixed in the same session or the hours sit on the wrong day for good. That recipe is for a same-day catch-up (started and finished the same day): `sqlite3 <db> "UPDATE jobs SET start_date='<D>', end_date=REPLACE(end_date,'<today>','<D>') WHERE id IN (<job ids from the ticket>); UPDATE tickets SET opened_date='<D>' WHERE id=<T>;"` - ticket closure is derived from job end_dates, there is no closed column. For a job that ran over multiple days, leave `start_date` alone and set only `end_date` to the real finish; the start is intake and can precede the last work entry by days, and backdating it erases the job's shape. Anchor a relative phrase ("a week later", "same day") to the last real time entry or the date he names, never the start date. Date columns only; never touch `job_time_entries`, clock segments or spec rows. Verify with `ticket` and `doctor` afterwards; `ticket` must show the new close date, and the "complete jobs with no payment_status" warning is normal for jobs he hasn't said are paid.

## RO photo
- Midas RO = Mason's own live work: job `active`, don't complete. Any other shop's RO = prior-shop history/customer context.
- One concise job description; one `part` per SKU with qty in the `--qty` column; one `procedure` per labor line (the RO hours go in `time_estimate_minutes` — reference, not logged time);
  RO number/shop/tech/date in `job-note`.
- Read the RO's labor lines with `vision_analyze` for the exact text and hours — the phone auto-caption condenses and can drop the distinction between a "system test", a "diagnostic" and a "vehicle check", and that distinction decides how each line is billed.
- Each labor line is its own job. When Mason points at the RO as "labor times", book each at the RO's hours (`book <job> <hours>` — overriding the auto-booked rate-card match where they differ) and complete with `--book`. A 0.00-hour line (Midas Closer Look / vehicle check) is a free inspection → `complete --free`, no book time.
- The "…system test" line (Charging/Starting System Test and the like) IS how the diagnosis for that complaint is billed — never stack a separate generic "Diagnostic" job on top of it. When he says "add a diagnostic" while a test line already sits on the ticket, that test line is the diagnostic; confirm rather than double-billing.
- Batch many lines via `execute_code` importing `vehicle_db` (`add_job_part`, `add_procedure`) instead of 40 CLI calls.
- RO hours divided by the hourly rate = billed hours; compare to the rate card; `labor-add` any new book time found. justanswer.com blocks extraction — use search snippets.

## Install notes / tips from Mason mid-job
`procedure <job> --title "Install notes: <topic>" "<detail>", one note per row, attached to the job in progress. Fastener/access tips also `vehicle-note "TEARDOWN TIP (...)"`.
First pull the vehicle's open jobs (`SELECT job_number, id, description, status FROM jobs WHERE vehicle_id=?`) — mid-job teardown/install narration usually belongs to an existing active job, so attach notes there instead of creating a duplicate.
Never invent a torque or step he didn't state. You may add the common failure mode for that repair, clearly marked as a check, not something he said.

## Major reassembly
Save the checklist to `~/.hermes/data/<vehicle>_reassembly_checklist.md` (template in `templates/`). After a session reset, rebuild from that file plus the Discord thread
(`fetch_messages`) — don't ask him to re-explain. He calls off many items per message: mark silently, reply with a tally and the next likely items.

## Reman unit install packet (engine/trans/assembly that ships with vendor paperwork)
- Archive every page the moment the batch arrives (`photo-add parts <vehicle_id>`, one page per call) — the incoming paths prune — then transcribe each page before replying.
- The packet is the warranty: record its conditions as `procedure` rows (required kit installs, cooler hot-flush, OTA cooler replacement, seals, "no impact" warnings) and tell him in one line which items hang the warranty.
- Bank printed torques as `torque-add` rows with the VIN and the photo id in `source`; the packet's fluid level-check temps go in the fill procedure row.
- Programming/serial values (TUN/PUN-style codes) sit on the case tag, and packets warn the label becomes unreadable once installed — read them off the unit BEFORE it goes in and bank them in a `job-note`, flagged unverified when the OCR reads disagree (see the tag rule in SKILL.md Photos).
- The packet usually does NOT name the fluid: research it from the manufacturer's spec sheet / capacities chart and `spec-add` it with the honest confidence and sources, noting the type came from charts, not the packet.
- Write the full install/programming checklist to `~/.hermes/data/<vehicle>_<job>_install_checklist.md` (pre-install, torques, fill/level, programming, relearn/adaptives, open items), point a `job-note` and the procedure rows at it, and keep the open-items section for whatever he must confirm off the tag by hand.

## Head gasket / combustion-gas pattern reading
Affected-cylinder spread is diagnostic: non-adjacent cylinders on an inline engine (1 and 4) point at deck/head flatness, not a neighbour gasket bridge → straightedge both surfaces. Log soot on a coil boot, plug condition,
and the affected list as separate procedure rows. EcoBoost head bolts: new, dry threads, dry holes — see `ecoboost-head-gasket.md`.

## Service history report ("what did I do to this car?")
Vehicle(s) by make/model/year → all jobs → parts, procedures, time entries per job → labor rows → specs. The DB is often sparse; also `session_search` the year/make/model or VIN for the RO detail.
Format: vehicle header table, one section per job (original scope vs actual, parts, labor, notes), summary line. Tables, not prose.
