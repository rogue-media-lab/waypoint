# Diagnostics and spec questions

## Diagnostic "where do I start?"
He wants the **basic ladder from your own knowledge — no web search, 3–5 lines**, then he tells you what he's already checked. Answer only the symptom he gave; don't build
a plan around codes he didn't center.
Electrical: bulbs/filament → sockets (corrosion, melted contacts) → fuses → switch (stalk detent) → wiring (flex points, continuity) → modules/CAN last.
(2026-08-13: two web searches and a CAN-bus essay on a blinker complaint — he wanted the checklist.) Web search only for specs, TSBs, or labor times he asks for.

## Spec / part / fluid / torque questions
Step zero is the database, not the web:
`spec-lookup <year> <make> <model>` · `fluid-lookup <year> <make> <model> [trans]` · `torque-lookup <component_code> [type]` · `filter-candidate <brand> <part> <type> <source> [note]`.
Search the web only when the row is missing or `confidence` is weak — and when it was missing, the search ends by **writing the row** (`spec-add`, `vehicle_specs`), not by answering from chat alone.

**The owner's manual decides conflicts.** Third-party oil and spec sites disagree with each other, and some list the wrong viscosity for a model. When sources conflict on capacity, viscosity or fill, the manufacturer's owner's manual wins; a parts catalog or a second manufacturer page settles torque or filter numbers. Name the source that decided in `additional_specs`. Mazda manuals are static pages: `https://www.mazdausa.com/static/manuals/<year>/<model-slug>/contents/`, where `07030402.html` is owner maintenance (oil grade, regional alternates) and `10020104.html` is capacities. Fetch with `web_extract`; if a page comes back empty, search the manual title for the page number.
Subaru: official WSMs, TSBs and exploded parts views are on STIS (Subaru Technical Information System) at `https://techinfo.subaru.com` — subscription, terms from 72 hours (Mason uses it; it's how he identified the FB25 PCV port 11821AA660 on a 2013 Outback). A WSM/TSB page from STIS counts as a verified source for spec rows and torques.
Check the platform reference files first (`gm-14l-luv-encore-trax.md`, `torque-specs.md`, `mercedes-parts.md`, `driveline-fill-level.md`).

Answer format: OEM number first, aftermarket equivalents he can buy over a counter, then the specs that go with it (thread, viscosity, capacity, torque). OEM-only → say so in one line, don't pad with a brand you aren't sure exists;
give new-part price and the used-OE route. A number used at several positions → give the position map tied to symptoms. When sources disagree, name the conflict.
Link one verified URL per source, copied exactly from the tool output; give the number first, the link second; don't narrate the search.

Torque is an **engine-code** question: confirm the engine from the vehicle record (`decode-vin` + `engine_code`) before quoting any fastener value; persist the list to `vehicles.notes` (`vehicle-note`).
Fill/level questions get the same treatment (plug locations, fluid spec, capacity range, TFT window, torques → persist). Operation CHARM (charm.li) carries factory text; see `torque-specs.md`.
**Factory manuals for newer vehicles:** CHARM stops well short of current model years — for those, the same factory pages are mirrored on **LEMON Manuals** (`lemon-manuals.la`) with the same URL shape: `lemon-manuals.la/<Make>/<Year>/<vehicle config string>/Repair and Diagnosis/<system>/…`. The vehicle config string is long and exact (e.g. `Silverado 1500 Custom, 4D Pickup Crew Cab, 2.7L Eng VIN K, RWD`); find it via a web search for the procedure name, then keep that base path and walk to the procedure you need. A GM installation procedure says only "install and tighten — Fastener Specifications" with no number: the torque lives on the system's separate **Fastener Specifications** page (…/<system> - Specifications/Specifications/Fastener Specifications/) — save it and grep the component name. For GM connector/pinout questions, the free body-builder manuals at `gmupfitter.com` carry full connector end views (pin, wire color, circuit, function) for engine-specific sensors.
Never guess a CVT fluid spec (`cvt-fluid-specs.md`); wrong fluid is catastrophic. AMSOIL's engine data is solid but its transmission identity is not — a lookup page can name the wrong trans unit for the car. Verify the transmission model against the owner's manual/WSM before writing any trans-spec row; anything unconfirmed goes in `additional_specs` flagged as unverified, not into a spec field.

Save researched specs to `vehicle_specs` (`spec-add <y> <make> <model> <conf> <src> engine_size="6.4L V8" ...`). The engine is canonicalised and matched on displacement, so a second write for the same engine updates the row instead of duplicating it; see SKILL.md Protocols. Fields: `oil_capacity_quarts, oil_viscosity, oil_filter_part, oil_filter_oem, drain_plug_torque_ft_lb, filters_json, additional_specs, sources (one URL per line), confidence`.
`oil_filter_part` takes ONE clean part number, never a merged `"EAO17-EA (AMSOIL) / WL10255 (WIX)"` string: `filter-for` passes that field verbatim to `filter-lookup`, so a merged string never cross-references and the shelf check returns nothing as if no filter were written. Put the single AMSOIL `?code=` value (e.g. `EAO17-EA`) or the bare WIX number in the field, and record each cross-referenced brand as its own `filter-candidate` row instead.

### Appending to an existing spec row (trim duplicates)
`spec-add` is positional differently from `spec-lookup`: the third arg is the exact stored model string (`Silverado LTD`, not `Silverado` plus a trim), and trim/engine are `trim=`/`engine_size=` fields. Passing `LTD` in the model slot makes it the confidence and the call is refused.

When a NULL-trim row already serves the engine, a trim-specific `spec-add` writes a second row. `spec-lookup` with that trim then returns the sparse duplicate and drops the oil data from the NULL-trim row. Append instead — `fill_spec_fields` touches only NULL/empty fields and appends `additional_specs`/`sources`:

```python
import importlib.util, json, sys
sys.path.insert(0, "scripts")
spec = importlib.util.spec_from_file_location("vd", "scripts/vehicle_db.py")
vd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vd)
print(json.dumps(vd.fill_spec_fields(
    2022, "Chevrolet", "Silverado LTD", "2.7L I4",
    append_notes="Transfer case: MP-3015 and MP-3025 are the same per Mason. Fluid DEXRON-VI. Capacity 1.6 qt. Plugs 15 ft/lb.",
    sources=["AMSOIL 2022 Silverado 1500 LTD 2.7L L3B", "GM parts catalog 2022 Silverado 1500 4WD", "Mason 2026-12-22"]
), indent=2))
```

Check the returned `id`: the function picks the first engine match and does not take a trim, so it may not be the row you meant. If it isn't the row you meant, stop and target it explicitly. If you created a duplicate by mistake, delete only that new row by its id after confirming the original carries the note; the CLI has no spec-delete.

A transfer case, diff or other driveline unit with no dedicated table goes in the base row's `additional_specs`; don't force it into `transmission_specs`, which is for transmissions only.
Supplier split / ambiguous part → say so in `additional_specs`, `verified_on_vehicle=0`; only a cap color or label seen on the car earns 1.
Component codes for staged specs must be unique per stage (head-bolt `STAGE1`…`STAGE5`, with units per stage — stages 1–2 are inch-pounds), or later stages `INSERT OR REPLACE` earlier ones.

## Spec pipeline (how a new vehicle is supposed to get its spec)
1. `find-or-create` on a new vehicle queues a `spec_jobs` row (reason `new_vehicle`). Cron `waypoint-spec-worker` (`97b35f06b69d`) drains it every 30 min in shop hours via `scripts/waypoint_spec_worker.py`. `doctor` fails on a job pending more than 3 h and warns on `needs_review`.
2. `scripts/waypoint_batch_specs.py` does the work: canonical engine → `amsoil_resolve.resolve(..., vin_digit=)` URL → `parse()` → a page engine-code check against the VIN digit → `add_spec` + `add_trans_spec`. It is deterministic (no LLM). The log and the fitment cache live in `~/.hermes/profiles/waypoint/cache/amsoil/`.
3. The URL must carry AMSOIL's own model and engine slugs (`2500` is `2500-pickup`, `3` is `mazda3`). The resolver gets them from the fitment API, which costs no lookup-page requests. Slugifying the DB model directly is only a fallback.
4. When several engines share a displacement, it picks the one whose bracketed AMSOIL code equals the VIN engine digit. With no digit, or with Flex variants that share the digit, the job goes to needs_review instead of a guess.
5. `parse()` writes the AMSOIL-listed filter (WIX/AMSOIL numbers) to `oil_filter_part`. Migration m003 moved 121 old rows that held it in `oil_filter_oem`. `oil_filter_oem` is for real OEM numbers only.
6. Manual fill for `needs_review` rows: resolve the URL with `scripts/amsoil_resolve.py` and save the page with `scripts/amsoil_fetch_save.py <url> <out.html>` (web_extract works too), then `spec-add` with `single_source`, the URL and `engine_size=` the canonical engine. Capacity (`Capacity:` rows, often split by transmission), viscosity (`0W-20 (All TEMPS)`), drain-plug torque (`Torque:` rows) and the WIX/AMSOIL filter product codes are all in the saved HTML — grep it, don't re-search. Agent-time gotchas on the manual fill: (a) `amsoil_resolve.py`'s CLI takes NO VIN digit — to pin one same-displacement candidate call `resolve(year, make, model, engine, vin_digit=...)` programmatically, or hand-slug the preferred `engine_candidates` value; (b) `waypoint_batch_specs.grab()` returns the FIRST `Capacity:` cell, which can be the "w/of" (without-filter) figure while the with-filter cell ("4.4 quarts (with filter)") sits separately in the same section — confirm the with-filter number before writing `oil_capacity_quarts`; (c) `add_spec` does NOT clear the queue — call `update_spec_job(job_id, 'done', result_spec_id=sid)` after writing or the row stays in `needs_review` and doctor keeps flagging it; (d) the resolver's model fuzzy-match can land on the wrong sibling (`K1500` → `K1500 SUBURBAN` when the car is a pickup) — call `amsoil_resolve.models(year, make_id)` and re-resolve against the exact value (`K1500 4WD PICKUP`); Mercedes make is `Mercedes Benz` (space) and model `CLA-Class` is listed as `CLA250`; (e) a `needs_review` row with no VIN/engine that Mason can't identify cannot be researched — never guess an engine; after checking its job history for a filter/fluid clue, mark the `spec_job` `failed` (`update_spec_job(job_id, 'failed', error='awaiting VIN/engine')`) so doctor stops flagging it. A weak grep returning a bare label is not a miss: in the saved HTML the spec value sits on the line AFTER its `<small>Viscosity:</small>` / `<small>Torque:</small>` label inside the same `<td>` (viscosity especially, since it carries a long cold-climate note). If `grep -oE 'Viscosity:[^<]*'` prints only `Viscosity:`, read_file the block around the `capacityViscosityTorque` div that holds the label instead of widening the regex — the value is two lines down. A torque cell that reads a range (`25-33 ft/lbs (Oil Drain Plug)`) is a range, not one number: store it verbatim in `drain_plug_torque_ft_lb` (the CLI keeps a non-numeric string as-is — `float()` fails and the raw string survives), and put the gasket/OE-plug warnings from that same cell into `additional_specs` — never average the range into one made-up midpoint.
When `amsoil_resolve.py` instead returns `status: ambiguous` with Flex variants that share the VIN digit (e.g. two `6.2L L86` entries, both `Engine Code [J]`), those candidates are the SAME engine and either spec page is identical — don't stall in `needs_review` while Mason is under the car. Build the URL yourself from the printed `engine_candidates` value by slugifying it exactly like the resolver does: lowercase, `&`→`and` and `/`→space, collapse every run of non-`a-z0-9` chars to a single `-`, strip leading/trailing `-` (`"6.2L 8 -cyl Engine Code [J] L86 8 Flex"` → `6-2l-8-cyl-engine-code-j-l86-8-flex`). Fetch that URL with `web_extract` and read capacity/viscosity/torque/filter straight off, then `spec-add` as usual.

If web search reports a provider daily cap, the result came from a fallback provider — still usable; mention once that the fix is a provider API key in the profile `.env` (Mason's change).
