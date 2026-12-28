# Driveline Fill & Level-Check Lookups

"How do I fill this transmission?" / "where's the fill plug" / "how much fluid" /
"what fluid goes in this" — the tech is under the car with a funnel and needs plug
locations, a fluid spec, a quantity and the condition the level is set in. Answer all
four or he comes back in ten minutes.

## What a complete answer contains

1. Fill point, level point, drain point — described relative to the case, not "driver
   side of the vehicle" alone (a transaxle sits where the tech's left is the car's right).
2. Fluid spec: GM/Dexron style name plus the OE part number and one aftermarket equivalent.
3. `Fluid change / drain plug` quantity **and** `total fill` quantity — they differ by 4×
   on a drain-and-fill unit and quoting only the total guarantees an overfill.
4. The condition the level is set in: engine running or off, gear, temperature window,
   hoist level or not.
5. Torque for every plug he has to put back.

## Where the OEM text actually lives

- **Model-specific OEM manual mirrors.** Sites like `bencore2.com` (Buick Encore) and
  `cequinox.com` (Equinox) republish the GM service-manual text verbatim, including the
  drain-and-fill procedure, plug torques and capacity tables. Find them with
  `site:<mirror> "transmission fluid drain and fill"` plus a `site:` search for
  `"fluid capacity specifications"`. The leaf procedure pages extract cleanly.
- **charm.li covers a subset of GM by make/year** — a 404 under one make and model year
  means that year is not mirrored, not that the page is gone. Do not conclude the manual
  does not exist; switch to a mirror site.
- **Trade bulletins as PDFs.** ATRA hosts the GM fluid-level bulletins and they extract
  cleanly through `web_extract` (e.g. GM/ATRA #1725 → 6T35/6T40/6T50 fluid level and
  condition check). These carry the temperature window and the exact drip criteria, which
  the DIY write-ups and video chapters omit.
- **DIY guides are good for plug LOCATIONS only** ("fill cap on top, black plastic screw
  cap below the shift linkage; level plug driver-side case behind the axle"). Never take a
  capacity or a torque from them.

**Pull every number from the first extraction.** A long OEM page comes back as a head+tail
window, and a second fetch of the same URL can return a different, shorter window that no
longer contains the section — so capture plugs, torques, capacities and temperatures in the
same read instead of re-fetching to hunt for one value.

## Worked table: 6T40 (Gen 2) — 2018 Buick Encore 1.4L LUV, FWD

Same unit family across Cruze / Sonic / Trax / Encore / Malibu / Equinox 2016+.

| Item | Value |
|---|---|
| Fluid | Dexron VI only (OE ACDelco 10-9244 / 88865602; Valvoline or Castrol Dexron VI aftermarket) |
| Fill point | Black plastic screw cap on TOP of the case, under hood, below the shift linkage / brake master area |
| Level point | Plug on the driver-side case cover, behind the front axle at the wheel well |
| Drain plug | 11mm hex, bottom of case near the driver-side subframe rail; torque **12 N·m (106 lb-in)** |
| Drain-and-fill quantity | **4.0–6.0 L (4.2–6.3 qt)** |
| Total fill | **8.0 L (8.5 qt)** |
| Level-set temperature | **TFT 85–95 °C (185–203 °F)** |
| Level-set condition | Engine idling 500–800 rpm, shift lever in **Park**, vehicle level on hoist |

**Level procedure:** shift through each range (3 sec each) back to Park, idle 3 min, then
with the engine running pull the level plug — steady stream means let it drip, nothing
means add until it drips. **Below 85 °C overfills, above 95 °C underfills**, because the
level rises with temperature; that window is not a suggestion.

**No dipstick.** Never answer these with "check the dipstick" — the 6T40 in this
application has a fill cap and a level plug, nothing else. Pre-fill matters: with the
engine off at 20–25 °C there must at least be enough fluid to weep from the level hole
before the first start, or the pump runs dry.

**Fluid condition read while you are in there:** red or dark brown is normal wear; very
dark or black with a burnt odor means inspect for friction material and metal — large
debris means cooler flush plus overhaul, not a fluid change.

## Persist the answer like a torque spec

A fill procedure looked up once should not be looked up again on the same VIN:

```bash
python3 ~/.hermes/profiles/waypoint/scripts/vehicle_db.py procedure <job_id> "TRANS FILL (<unit>, <engine>): fill <where>; level plug <where>; drain <size>, <torque>. <fluid>. Drain/fill <qty> of <total>. Level set at <temp>, engine idling in <gear>, vehicle level."
sqlite3 ~/.hermes/data/vehicle_data.db "UPDATE vehicles SET notes = COALESCE(notes,'') || char(10) || char(10) || 'TRANS FILL SPEC (<unit>, <engine>, from OEM manual + <bulletin>): ...' WHERE id=<vehicle_id>;"
```

Put the capacity and the temperature window in the persisted text, not just the plug
locations — those are the two numbers that get a transmission overfilled.
