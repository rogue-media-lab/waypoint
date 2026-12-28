# Vehicle identity — VINs, labels, trims

## Door-jamb / VIN photo workflow
1. Vision-read the VIN (17 chars; count them). 2. `decode-vin <VIN>`. 3. Gate on `error_code` (below). 4. `find-or-create`. 5. Confirm new vs returning.
6. **Persist what the label gave you** — MFD date, GVWR, GAWR front/rear, tire size, rim, cold PSI (often on a separate placard — say if absent), spare, paint/interior codes:
   `vehicle-note <id> "LABEL: ..."` and into `vehicle_specs.additional_specs` with `confidence='label_verified', verified_on_vehicle=1`
   (find the specs row by id; its trim is often `''` while `vehicles.trim` holds a value).
7. Archive the photo with `photo-add vehicle <id> <file> <slug>`.
8. Retitle the Discord thread `<year> <make> <model> — <VIN>`.

## Error codes
- `0` clean. Anything else → stop before `find-or-create`; report what was read, the implicated position, the likely fix; ask for a cleaner photo/RO/verbal confirmation.
- `11` (model year) → position 10 suspect; map the label build date (Dec 2011 build = 2012 = `C`). `400` → non-alphanumeric char.
- **`1,400` together** (check digit + "invalid char") is common on etched/windshield dash VINs and is usually just the check digit failing: make/model/year are usable. Compute the right check digit, record, flag, let him verify.
- OCR confusion pairs: `0↔O↔C`, `5↔S`, `1↔I`, `8↔B`, **`4↔9`** (dot-matrix/etched). When the computed check digit is 9 and OCR read 4 (or reverse), suspect that.
- VIN prefix ≠ make (Mercedes US-built = `4JG`/`4J`, vans `W1V`, `WDD` = Germany). Always run `decode-vin`. Position 10 = year (N=2011 … Y=2019, 1–9 = 2001–2009).
- If the decode is clean and the tech's spoken model disagrees ("focus" vs jamb says Escape), **the decode wins** — record it, note the spoken name in vehicle notes, rename the thread.
- Door jamb label vs dash-VIN decode disagree on body/model → trust the dash decode (door swap / collision); flag in job notes. Jasper reman sticker with no unit circled → log order number, call Jasper (1-800-827-7455) or find the metal ID tag.

## Trims
- NHTSA often returns `trim: null`; the label's `TRIM:` field is interior color/material, not marketing trim. Don't promise a trim the decode didn't return.
- `find-or-create` never overwrites an existing trim. When the decode, the fleet model code and the wheel/tire package disagree: keep the physically verified value,
  `vehicle-note` a `TRIM CONFLICT` line naming every source, ask Mason the one specific question, change only after he answers.
- Cross-check VIN position 7 against decoded trim on Fords; prefer the VIN.

## Engine and drivetrain data
- NHTSA `drive_type` is a decode field, not a check on the car. Confirm AWD vs 2WD/FWD on the vehicle (ask Mason or check the car) before quoting driveline, transfer-case or rear-diff fluids that depend on it, then `vehicle-note` the answer.
- "record a QX50 with 5.6" — the number is displacement, not labor hours; a mismatched model name is the clue (5.6 = QX56). Ask when ambiguous.
- VIN position 8 = engine code for FCA (Chrysler/Dodge/Jeep/RAM), Ford/Lincoln/Mercury, GM (Chevrolet/GMC/Buick/Cadillac), Hyundai, Kia, Mitsubishi — matched every such vehicle in the DB. NOT for Toyota, Nissan, Honda, Volvo or German makes; never infer there. Mazda: see the engine-code note in SKILL.md Protocols before assuming either way.
  Write it to `vehicles.engine_vin_digit` (+ `engine_code`, `engine_code_status`, `engine_identity`). New vehicles arrive with these NULL, which disables the "AMSOIL page engine code matches the car" check — fill them at intake (RAM 6.4 Hemi = `J`, AMSOIL "[J] ESA J").
- `vehicle_specs`: timestamp columns are `researched_at/researched_by`; no `body_class`/`drive_type` columns (those live on `vehicles`); `engine_size` must use the canonical form
  (`1.5L I4`, not NHTSA's `1.5 In-Line Gasoline`) or the UNIQUE index misses. New vehicles still store the NHTSA text, so convert it yourself (displacement + `L` + layout letter + cylinders from the decode) before `spec-add` or `spec-lookup`. Save researched specs there, keyed by year/make/model/trim/engine, not only in one VIN's notes.

## Finding a vehicle
"Do I have a <car>?" → search `model LIKE '%…%'` + year, join jobs, list every hit with id/VIN and say which carries the services he described. Make is stored UPPERCASE now; models vary.
Two vehicles with the same year/make/model are different cars if VINs differ — never present one's history as the other's.
Year shorthand: "18 Durango" = 2018.
- Voice shorthand "last are <chars>" = the last 8 of the VIN: read-only `SELECT id, year, make, model, vin FROM vehicles WHERE vin LIKE '%<fragment>%'` before creating anything — a fragment match beats a new record, and confirm the engine he states against the stored `engine_size` before trusting the match.
