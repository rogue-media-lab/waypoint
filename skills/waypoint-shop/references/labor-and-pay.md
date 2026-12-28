# Labor and pay

## Mason's pay (from him, 2026-12-16)
- **Base:** $900/wk guaranteed = 40 clock hours × $22.50/hr. Floor, whatever he books.
- **Booked ≤ 27 hrs/wk:** no extra — the guarantee absorbs them.
- **Booked > 27:** every booked hour past 27 pays a commission **on top of** the $900. Derived rate: **$22.50 per booked hour over 27** — *derived, unverified, from his check alone*: $900 + $244.10 commission; 244.10 ÷ 22.50 = 10.85 hrs over 27 → 37.85 booked that week. So the 27-hr goal in every report = his commission trigger; past it, each booked hour is +$22.50. Confirm off a pay stub when one's handy.
- **DB coverage:** through Dec 2026 he wasn't using the DB fully — weekly totals for PAST weeks are floors, never "you're short of 27". From 2026-12-16 he is moving to fuller capture (Mason: "I am going to be using it more now"), so current-week totals are the real position vs the 27 trigger.
- Shop labor rate $158.84/hr (what the customer pays) is a different number — never mixed with his pay.
- **Job-check report projects the check** (since 2026-12-16): `💵 Check (est.):` line = $900 base + $22.50 × booked hrs over 27 as it stands, plus the ceiling if all banked work closes this week. Constants live at the top of `waypoint_job_check.py` (`BASE_WEEKLY_PAY`/`COMMISSION_THRESHOLD`/`COMMISSION_RATE`) — when a pay stub corrects the rate, fix the constant there and the report follows; math is tested in `scripts/tests/test_paycheck.py` (anchored to his Nov check).

## Three numbers, never mixed
| Number | Column | Counts toward the 27 hr goal |
|---|---|---|
| Billed / done | `jobs.time_in_minutes` on `complete` jobs (= book time) | yes |
| Banked | `jobs.booked_minutes` on open/active jobs | never |
| Performed on open work | `SUM(job_time_entries.duration_minutes)` | no |

Banked is money quoted, not money earned. `weekly` returns billed, banked (+ `performed_hours` per job) and `position_hours` (informational).
`Hours: X/27` = sum of `time_in_minutes`; `Money: … of X hr` is the paid / loaned / untagged split of those *same* hours, not a second count.
If a job's hours are missing from a report, check `status` first — unfinished work is Banked, never Hours.

## Booking
- `job` auto-fills `booked_minutes` from the longest `labor_times.service` string found in the description. `booked_hours: null` = nothing matched → `labor-lookup`, then `book`.
- A read-out list of services with times ("drain and fill at .3, rear brakes 1.2, brake fluid .6") = a quote list: create every job, `labor-lookup` each service,
  then `book` every one at **his** number, then SELECT the batch back with one query over `vehicle_id`. Auto-fill doesn't know what he just said.
- A quote with no matching rate row → `labor-add` it so next time isn't from memory.

## His number vs the card
- **"The labor on X is .5" (he is fixing the standard):** (1) `labor-update <id> "<service>" <hours>` — or `labor-add` first if lookup returned `[]`;
  (2) patch jobs already recorded under the old rate with `job-time <job> <min> "rate correction"`; (3) report new rates and the revised total together.
- **A shop invoice/RO quotes different time:** one job only — `job-time`, never the rate card. The RO's printed labor hours are what to log. Per-axle brake evaluation is 0.2 hr each.
- **He corrects a vehicle's recorded labor times** ("the transmission was 6.2, the MAF was .3"): `job-time <job> <hours>h "Mason correction: ..."` on each completed job. `job-time` patches `time_in_minutes` only — the column that counts toward 27 — and leaves `booked_minutes` alone, which is correct because a complete job's `booked_minutes` never counts. A job he names that isn't in the record ("there was a hour diagnostic") is a MISSING billable job, not a note: `job <vehicle_id> "<desc>"` then `complete <#job> <hours>h` — diagnostics are charged. Re-run `weekly` after and quote the new total.
- **He states a rate that contradicts the card:** `book` the job at his number; reply names the card row you didn't touch and asks which to change.
  Don't pick when a sibling row already carries his number under another name (Brake Fluid *Exchange* 0.3 vs *Flush* 0.6), or when the row carries an explicit prior ruling from him.
  Run `labor-lookup` for every service in the message first so all disagreements land in one reply.
- A spoken figure can be one line or the whole RO ("labor shows 12.7 on this"): compare it against the job's book AND the ticket's open-book total before booking — a ticket total booked onto one line inflates his pay by every other line on the ticket. Context usually says which; when it doesn't, ask once.
- Never "correct" him back toward a published guide.

## Scope of rate rows
- Global rows only for work whose time doesn't vary by vehicle (oil change, flushes, alignment, filters, diagnosis).
- Suspension, steering, driveline, brake hardware, engine internals → vehicle-specific rows, scoped by **generation** (`GMT400`, `MK1`, `T32`) with the build reason in `notes`
  (GMT400 uppers are riveted → cut out → long). `labor-lookup "ball joint" CHEVROLET "C/K 1500" 1997 GMT400` — matching generation sorts first, other generations are excluded.
- `labor-add` positional order is fixed: `<service> <hours> [category] [make] [model] [year_start] [year_end] [generation]`. Omit category and every column shifts right. Re-check the row after adding.
- Vehicle-specific rows beat global rows (Dodge Avenger alternator 1.5 vs global 1.2).
- **European oil change books 0.5 hr, not the global 0.3.** Mason's standing rate: euro makes (Mercedes, Audi, BMW, etc.) pay 0.5 for an oil change. Captured as a separate `Oil Change (European)` labor row so the global `Oil Change` 0.3 stays for domestic. When he flags a euro car after the fact, patch the record with `job-time <job> 0.5h "euro rate"` and re-render the weekly PDF.
- **A second same-name row at a different value is usually a deliberate vehicle-scoped exception, not a duplicate to collapse** — alternator (global 1.2 + Avenger 1.5), water pump, serpentine belt (access varies by motor-mount layout). Collapse only when Mason says the values should be one. The labor table has **no delete and no unscope**: to collapse, `labor-update` the straggler rows to the canonical value (keep the row so the change is visible); to promote a vehicle-scoped row to a global default, `labor-add` a fresh global row — `labor-update` only takes id/service/hours and cannot clear make/model/year.
- **Bundled rows don't follow their components.** When Mason changes a component rate (oil 0.4→0.3, rotation 0.5→0.2), re-derive every bundled row that names those services in the same pass — "Oil Change + Tire Rotation" is its own stored number and keeps the old sum (0.9) until you re-point it.

## No-pay work
**Shop policy (Mason, 2026-11-10): evaluations are free, diagnostics are charged.** Brake/suspension/coolant evals → `complete --free`. Diagnostics → billable time. Job #44 (brake inspection) is the model case.

Stored as `jobs.labor_type`: `own` (paid), `warranty`, `outside_shop`, `no_charge`, `included_in`. Non-own types carry NULL time on purpose; `doctor` only flags `own` jobs with no time.
- warranty/comeback: name the prior job in the reason ("Comeback on #79, 2026-07-12 water pump"); if the car isn't actually fixed (water pump on a blown head gasket) `vehicle-note` it.
- outside_shop: the dates are blanked on purpose — never stamp today's date on another shop's work.
- fuel additive / free top-off: complete as `no_charge` (job stays on the vehicle's history); never cancel it.
- `cancelled` is for work that was never done.

- **Flat-rate / parts-only work (customer pays a flat $, no hourly book time — e.g. $10 wipers):** the job carries **0 book time**. Don't assign it a fractional `booked_minutes`. Record it as a non-own type (`complete --type included_in --reason "flat $10 ..."`) and note the flat amount; the flat $ is revenue, not hours, and never counts toward the 27 trigger.
- **Clearing a stale `booked_minutes` to zero has no CLI path.** `book` refuses hours ≤ 0 (`"not a believable quote"`) and `job-time` refuses minutes ≤ 0 (`"time must be positive"`), and `complete --type` on an already-complete job nulls `time_in_minutes` but leaves `booked_minutes` as it was. A leftover positive `booked_minutes` on a no-time job can only be cleared with a single-row SQL NULL (`UPDATE jobs SET booked_minutes=NULL WHERE id=<id>`) — one precise row, not the free-hand SQL the skill warns against.

## Payment status reconciliation
`payment_status` is a per-job field separate from `labor_type`; a job can be `complete` with no payment tag until you sweep it (doctor flags `own` complete jobs with none). Mason's rule: an `own` job done = the customer paid at the counter, so mark `paid` with `paid_on` = completion date. The flag means the shop collected the invoice, never Mason's check (pays out a week later; no column tracks it).
- Bulk sweep: `set_job_payment(job_id, 'paid', paid_on=<end_date>)` for every completed `own` job with a null tag; `set_vehicle_payment` / `payment-vehicle <vehicle_id> <status>` for a whole ticket at once. (Call these from a small script that imports `vehicle_db.py` — they are the CLI-backed payment writes, not free-hand SQL.)
- Completed jobs of the other types are `na`, not `paid`: `no_charge`, `included_in`, `outside_shop` (and a no-billable-labor `warranty` comeback) collected nothing from the owner.
- The one real hold: work reimbursed by a part supplier rather than the owner (or a big ticket that pays later — the Mustang engine swap). Tag it `loaned` (= hours worked, not yet collected, may never pay) with a note to flip to `paid` when it settles — never `na` (it does pay, just later) and never leave it null. `loaned` is the status Mason already uses for long-pay work; the payment report buckets it as outstanding money until you flip it.
- Mason's memory of which job is supplier-paid can name the wrong car. Before tagging an exception from his description, pull the actual non-`own` rows and read them back ("the only warranty job is a Hyundai Sonata water-pump comeback, not the Dodge") and let him confirm.
- The job-check briefing's Money line shows paid vs loaned for the CURRENT week only; a separate `⚠️ Unpaid (older weeks)` line in `waypoint_job_check.py` catches loaned hours from any PRIOR week, so an old uncollected job can't fall off the radar. Flip such a job to `paid` and that line drops it. The `💵 Check (est.)` commission runs on PAID hours only — `loaned` hours don't count toward the 27-hr trigger until they clear (Mason, 2026-12-28); the line appends `(N hr uncollected — not counted)` when loaned work sits in the week. Math is tested in `scripts/tests/test_paycheck.py` (`test_loaned_hours_not_counted`: 31.5 booked, 1.7 loaned → $963.00).

## Reconciling against the shop's labor detail report
Mason prints the shop's Labor Detail Report (one page per technician) and wants OUR numbers aligned to it. Compare first, then act — he commits changes only after the numbers are understood.
- **Read the report with `vision_analyze`** for exact line text and billed hours, then confirm you have the whole picture: one tech's page usually carries their entire week, so the printed technician-summary total must equal the sum of that page's RO subtotals. Check that sum before reconciling — "Page N of M" often means the other pages are other techs, not missing work.
- Our side is `weekly`. Reconcile vehicle-by-vehicle into buckets: matches, **on-the-sheet-but-missing-from-the-DB**, **in-the-DB-but-not-on-the-sheet**, and **rate mismatch** (oil booked 0.4 vs sheet 0.30). Drive the arithmetic to the tenth — ours ± every bucket delta must land on the sheet total exactly before you call it settled.
- **Compare HOURS, never dollars.** The shop's charge column is menu-priced per line (oil labor $13.05 ≈ $43/hr, knock sensor $650 = $125/hr), so money follows no flat rate. Align on billed time.
- **Supplier-paid warranty is own-but-not-on-the-sheet.** Work claimed through a part supplier (e.g. a water outlet) is `own` labor in the DB but sits off the shop's customer-labor report — the difference between `weekly` and the sheet is real and expected, not an error. Subtract it to compare customer work apples-to-apples.
- **A vehicle only on the sheet:** `find-or-create NULL <year> <make> <model>` (no VIN printed), then one job per shop line at the shop's hours — `job <vehicle_id> "<desc>" --booked H` → `complete <#job> --book` — and backdate via `references/job-patterns.md`. A sub-0.1h bundled line (0.05h air-filter add-on) trips `complete --book` with the "looks like hours" refusal: add `--force`.

## Dates and times
- Business dates and times (`start_date`, `end_date`, `job_time_entries.*`) are **local**.
- `created_at` / `updated_at` / table defaults are **UTC audit columns** — never use them for "today" or "this week".
- `weekly` reads `DATE(COALESCE(end_date, start_date))`; NULL/zero-time jobs drop out by design.
