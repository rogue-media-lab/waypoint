# Customer-facing estimates and invoices

When Mason asks for a professional estimate or invoice (a document the customer sees), build a clean single-page PDF and flag every made-up number in the reply. This is a document task, not a DB write — do not create or complete jobs for it.

## Data sources (never invent)
- Job data: `job-details <#job>` — labor (book time), part number, part cost, vehicle/VIN.
- Labor lines: `labor-lookup "<service>"` for each service; customer-facing rate is $158.84/hr (never Mason's pay rate).
- Part cost: the `unit_cost` on the job's part row is what the shop paid — that is your cost basis, not the customer price. Look up the retail/list price (NAPA) and charge that.

## Conventions
- **Name the fork before picking a side.** When a value has more than one valid answer and what's on hand can't settle it — shared teardown between two job lines, a part sold in multiple styles, a labor time that depends on bundling — surface the question instead of taking the first plausible hit. The reflex is the lesson, not the specific car: a plausible answer is still an unconfirmed one, and an unconfirmed number never reaches the customer. (Vehicle-specific traps — e.g. GM V8 round vs square/DIS coils, `references/gmt900-ignition.md` — live in the platform notes; this rule is why you read them.)
- Part price: look up the actual retail/list price (NAPA online — search the part number) and charge that, not a markup on shop cost. A 50% markup on cost can land BELOW retail, which undercuts what the customer could buy the part for themselves; Mason's rule is the shop's value counts, so never price a part below its retail. Say the price and source in the reply.
- Never double-bill a consumable: if a service line's description or disclaimer says it includes a fluid or part (a coolant flush "includes up to 2 gallons"), that item is already paid for — do not add a separate line for it. One line, one charge.
- Coolant/fluids: only add a fluid line when it is genuinely separate from the service. When one is needed, look up the real retail price (NAPA Dex-Cool 50/50 ~$16.99/gal), don't invent a placeholder.
- "Make up a name" = invent a customer name and a 555 dummy phone. Keep the real vehicle/VIN.
- Tax (SC): repair labor is exempt when itemized separately from parts; parts are taxable. Rock Hill / York County = 7%. Show tax on parts only.
- Flag in the reply: which numbers are real (labor, rate, part cost) vs made up (name, part price source, tax assumption).

## Job completion report — no dollars
A "report of job completion / what was done" is a DIFFERENT document from an estimate or invoice: no prices, no payment line, no customer name unless Mason asks. Layout is the same single-page PDF, but the money machinery above does not apply.
- Service lines come straight from the job's `description` field — split on commas, each phrase is one line of work done. Do not expand it: if `description` says "Front brakes", do not write "pads and rotors" — the record doesn't say that, and guessing cost you detail you can't back.
- Labor = the job's book/actual time from `job-details`, shown as hours (e.g. "Total labor: 2.5 hours"), not a dollar amount.
- Vehicle block (year/make/model/trim, VIN, mileage, engine) all pulled verbatim from `job-details`. No invented fields.
- Technician line: print "Mason Roberts" with a blank signature line for a wet signature when he asks for his name on it.
- If the `description` carries an item Mason didn't mention in his ask (e.g. "intake boot" next to "brakes and flush"), keep it — it's on the record — but flag it in one line and offer to pull it if it wasn't part of the job.

## DB-driven, never handcoded
Reports must be generated from the database, not from values hardcoded into the generating script (Mason: "these reports should come from the database").
- Single-job completion report: pull everything from `job-details <#job>` and render it.
- Daily report ("everything I did today"): `~/.hermes/profiles/waypoint/scripts/waypoint_daily_report.py [YYYY-MM-DD] [--out PATH]` — reads completed jobs for that date from the DB, groups jobs under their vehicle (not one flat line per job; multiple jobs on one car sit inside that car's card), and totals labor. Run it under the documents env like any reportlab script.
- Flat-rate / parts-only work carries **0 labor**: a $10 flat wiper charge shows "0 hr" with the flat $ on the line, never a fractional book hour. The data-side rule is in `labor-and-pay.md` (No-pay work).

## PDF generation
- Table cells do not word-wrap a plain Python string: a long line-description printed as a bare str overflows horizontally into the Qty/Unit/Amount columns and the figures become unreadable. Wrap each free-text cell in `Paragraph(desc, style)` so it wraps within its column, and keep the line descriptions short — move the long-form detail into the Notes section at the foot, not the line item.
- Use reportlab platypus via the documents env: `PY="$(hermes pm environment documents --extra documents --extra documents-pdf)"` then `"$PY" script.py`.
- Do NOT convert HTML→PDF with LibreOffice (`soffice --headless --convert-to pdf`): it mangles flexbox — `justify-content: space-between` collapses so labels and amounts run together, and content splits across pages. reportlab gives a clean single page.
- Verify visually: `pdftoppm -png -r 110 out.pdf check` then read the PNG with vision before sending.