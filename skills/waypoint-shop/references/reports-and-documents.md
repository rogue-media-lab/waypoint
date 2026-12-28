# Reports and documents (PDF)

Four document types Mason asks for on the floor. All pull from the DB — never hand-type a spec,
name or number into a PDF. Three are backed by committed scripts; the estimate shares the same reportlab
path but is assembled per-request.

The report scripts live in the **profile root** `~/.hermes/profiles/waypoint/scripts/` — NOT the skill's
`scripts/` dir (that one holds only `describe_image.py`/`list_vision_models.py`). `scripts/waypoint_daily_report.py`
below means the profile-root path; trying the skill dir first is a wasted round trip.

## Run any report under the documents env
reportlab lives only in the documents environment, never the shell python or Hermes's cron interpreter.
```
PY="$(hermes pm environment documents --extra documents --extra documents-pdf)"
"$PY" <script> <args...>
```
Do NOT convert HTML→PDF with LibreOffice (`soffice --headless --convert-to pdf`): it mangles the layout
(justify-content collapses, text splits across pages). reportlab platypus gives a clean single page.
Verify visually before sending: `pdftoppm -png -r 110 out.pdf check` then read `check-1.png` with vision.

## 1. Single-job completion report
`scripts/waypoint_job_report.py <#number|id:N> [--out PATH]`
One job → one page: date completed, job #, vehicle block (year/make/model, VIN, mileage, engine),
work-performed bullets, labor, and a blank technician/signature line. Reads the job + its vehicle from
the DB; work lines come from the description (split on commas) plus any non-audit note lines. Labor shows
`time_in_minutes` for own jobs, otherwise booked time or a dash. Skip-lists `[bracketed]` audit notes.

## 2. Daily completion report
`scripts/waypoint_daily_report.py [YYYY-MM-DD] [--out PATH]`  (defaults to today)
All completed jobs on a date, grouped by vehicle (one card per vehicle, its jobs listed under it).
Labor hours come straight from the DB: own jobs count `time_in_minutes`, non-own (`warranty`/`included_in`/
`no_charge`/`outside_shop`) render 0 hr. Non-audit note lines print as sub-bullets under each job.
Total labor = sum of own-job minutes. A job with no billed time contributes 0, so a flat-pay or included
line (wipers $10) shows on the card but adds nothing to the total.

## 3. Weekly hours report
`scripts/waypoint_weekly_report.py [--out PATH] [--week YYYY-MM-DD]`
All completed jobs in the current work week (Mon–Sat, same window as `vehicle_db.py weekly` — it
re-uses the `work_week_window()` logic so the PDF can never drift from the `weekly` command), grouped
by day with a per-day subtotal and a grand total + 27-hr goal line at the bottom. This is the
reconciliation PDF Mason asks for when his hours and the shop's don't line up. Own jobs count
`time_in_minutes`; non-own render 0 hr. A 13-job week legitimately spans two pages — wrap each day's
card in `KeepTogether` so a day header never orphans at the bottom of a page while its jobs land on
the next.
- **Re-render a prior week with `--week <date-in-that-week>`.** The default window is the *current*
  Mon–Sat week; once Monday rolls around the old week falls out and the report (like `weekly`) comes
  up empty. Any date inside the target week anchors it correctly — e.g. `--week 2026-12-26` for the
  week that ended on that Saturday.

## 4. Estimate / invoice (customer-facing)
See `references/estimates-and-invoices.md` for pricing rules (SC tax, retail part lookup, $158.84/hr
customer rate) and the reportlab recipe. It is a document task, not a DB write — never create/complete
a job to produce one.

## Layout conventions (shared)
- Navy accent `#1a3c5e`, light card fill `#f2f5f8`, grey borders `#d8dfe6`. Helvetica. One page.
- Header: title + thin accent rule. Vehicle cards grouped with the VIN (and mileage when on file).
- Technician name: Mason Roberts. Signature line stays blank for a wet signature.
- Report numbers come from the DB at render time. If Mason corrects a number, fix it in the DB first
  (`job-time`, `book`, `complete --type ...`), then re-render — the PDF must agree with the record.

## Gotchas
- `job-time` and `book` both refuse 0. To mark a job as no billable time use
  `complete <job> --type included_in --reason "..."` (blanks `time_in_minutes`). If a stale
  `booked_minutes` lingers after that, null it directly — the CLI has no zero path.
- job_number is not ordered by creation; group by vehicle, don't sort a daily report by # alone.
- The weekly report groups by DAY (not vehicle) — that is the shape a reconciliation needs, so a
  day's jobs stay together and the per-day subtotal is checkable against the shop's daily sheet.
- The LSP will flag `import reportlab` as unresolved when editing these scripts — ignore it; they
  run correctly under the documents env.
- **Never round hours to one decimal in a reconciliation doc.** The shop carries 0.25 (battery) and 0.05 (air filter) line values, and `:.1f` renders them 0.2/0.1 — a wrong-looking line Mason will catch against the sheet. All three report scripts carry a `fmt_hours()` helper that formats the decimal and strips trailing zeros (0.25 stays 0.25, 1.0 becomes 1); use it for any new hour field rather than `:.1f`.