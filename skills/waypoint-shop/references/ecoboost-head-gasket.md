# Ford EcoBoost 2.0 / 2.3L Head Gasket

Covers the 2.0L GTDI in the 2013–2019 Escape / Fusion / Edge and the 2.3L in the Focus RS / Mustang — same fastener family and the same failure mode.

## Why these fail

Open-deck aluminum block with narrow lands between the cylinder liners. Coolant pools in the gap between bores, degrades the MLS gasket, and eventually enters the cylinder. Ford's remedy was a block redesign, not a gasket revision — **TSB 19-2208 and TSB 22-2229** cover the condition. A dealer quote for one of these is commonly a short block, so the value of a correct diagnosis on the customer's car is high.

Symptom set: coolant loss with no external leak, white smoke on cold start, rough idle / misfire on one or two cylinders, `P0300`–`P0304`, `P0316` (misfire on startup).

## Reading the failure pattern

- **Non-adjacent cylinders on the inline four (typically 1 and 4)** — the gasket is not bridging neighbours. This points at deck or head flatness, so straightedge both surfaces before reassembly and say so in one line. A fresh gasket on a warped deck comes back.
- **Adjacent pair** — the expected gasket-bridge failure.
- Log the *spread*, not just "blown head gasket". It is the finding that survives after the block test is forgotten.

## Witness evidence worth a procedures row each

- Exhaust soot on a coil boot (combustion gas escaping past the plug seal).
- Per-cylinder plug condition — brown/sooty vs wet with coolant. Two different mechanisms in one engine is normal on this failure.
- Combustion-gas / block test result at the coolant reservoir.

Each one is independent physical confirmation. Three corroborating rows are what defends the diagnosis if a prior shop or the customer pushes back.

## Head bolts

10 bolts. Torque-to-yield — **new only, never reused**. Ford P/N `BE8Z-6065-B`.

| Stage | Value | Metric |
|---|---|---|
| 1 | 62 lb-in | 7 Nm |
| 2 | 133 lb-in | 15 Nm |
| 3 | 41 lb-ft | 55 Nm |
| 4 | 90° | — |
| 5 | 90° | — |

Sequence is numbered **1–10, center out** — 1 and 2 are the middle pair, working outward. Stages 1–2 are **inch**-pounds; that unit switch is the standard way this spec gets over-torqued.

**Threads clean and dry.** No oil soak, no assembly lube on the threads, no solvent on the factory friction coating of a new bolt. Lube lowers the friction coefficient, so with two 90° passes the bolt over-stretches for a given angle — lost clamp load, or pulled threads in an aluminum block.

The WSM note that rides with the sequence: *make sure that no fluids are present in the cylinder head bolt threaded bores*. The bores are **blind**, and on a coolant-intrusion engine there is coolant pooled in the bottoms. Chase the threads and blow every bore dry with brake clean and air. Liquid in a blind hole hydrolocks the bolt — the wrench clicks through the 90° stages while the bolt is still tightening against a puddle, so the reading is false and there is no clamp.

Socket is **T55** — confirmed on the car, not printed on the WSM page. Verify the drive before going over the fender rather than quoting one from memory.

## When the angle pass goes wrong

The number to protect is **total rotation from the 55 Nm seat**, not the number of passes. Stages 4+5 add up to 180°.

- **One 180° sweep instead of two 90° passes** — acceptable, leave it. The bolts reach the same stretch; what is given up is even clamp build-up across the head during the pass, not final clamp load. Do not pull the head back apart for this.
- **Angle applied on top of both passes** (e.g. another 180° after the 90s = 360° total) — past spec, the bolts are scrap. New set, all five stages from scratch. Not a re-torque.
- **Backing a yielded bolt off and re-running the sequence is never the fix.** Loosening is safe to do; putting that bolt back in is not. Second time through the angles loses clamp load at best and snaps it in the block at worst. A fresh set is a ~$36 answer to a very expensive mistake.

Ask what actually happened before recommending a reset — how many bolts, how far past — and do not accept "pull them back to stage 3" as a plan until you know whether the angle was already delivered. He asks these out loud mid-assembly as a sanity check on his own reasoning; answer with a flat yes/no, then the reasoning, then the one question that settles it.

## Coolant

Motorcraft Orange prediluted, `VC3DILB`, spec `WSS-M97B44-D2`. The WSM calls for it on the coolant tube O-ring during reassembly, so it is the system fill as well.

## Timing drive and camshafts

A head job on these reaches all of this, because the cams come out and the chain comes off.

- **Camshaft bearing cap bolts** — 62 lb-in (7 Nm), then 142 lb-in (16 Nm). Walk every bolt to finger-tight one turn at a time first, then the two stages in sequence. The WSM warns that skipping the sequence damages the camshafts.
- **Camshaft phaser / sprocket bolts** (one per cam) — **30 lb-ft (40 Nm), then 60°**. Torque-plus-angle, so treat as one-time-use.
- **Timing chain guide bolts** — 89 lb-in (10 Nm).
- **Timing chain tensioner bolts** — 89 lb-in (10 Nm). Conflict: the tensioner-only WSM page says 97 lb-in (11 Nm). Two sources against one; never pull the tensioner locking pin until these are tight.
- **VCT oil control solenoid bolt** — 89 lb-in (10 Nm). Same 11 Nm conflict on the camshafts page.

**The phaser has NO dowel on the 2.0L** (tech-confirmed — dowels are a 3.5L thing). The phaser-to-cam joint is **friction only**, so the angle it is clamped at *is* the cam timing and the phaser's internal travel cannot correct it afterward. An under-torqued phaser slips, and a slipped phaser is the "cam jumped a tooth" / P0011 cam-correlation failure. That makes the order the mechanism, not a preference:

1. Phaser bolts backed off ~2 revolutions, left **loose**.
2. Crank on the TDC peg, cam **alignment plate** in.
3. Guides, chain, tensioner arm, tensioner (pinned).
4. Pull the locking pin.
5. **Then** torque the phaser bolts, holding the cam on the flats with an open-end wrench — never let the chain or the tensioner take that 60°.

Both ends locked plus the phasers loose is why this engine needs no coloured links to time.

**Crank sprocket and crank pulley are not keyed** — friction joint, and loosening the pulley bolt unfastens the sprocket too. The diamond friction faces are **integral to the sprocket** on this engine; there are no separate loose washers (tech-confirmed — don't send him hunting for two).

### Cam position at TDC — the 180° trap

The alignment plate slot is symmetric, so the plate drops in with a cam correct **or 180° out**. The lobes are the only tell, which is why the WSM says to note their position before removal.

- **Correct: the cyl 1 lobes on BOTH cams point UP, toward the front of the engine — not toward each other.** Lobes up = off the tappet = both cyl 1 valves closed at TDC on compression. Lobes down means the lobe is pressing the buckets and holding the valves open at TDC, which is the 180°-out position.
- Cyl 4 is the paired cylinder sitting at TDC on the **exhaust** stroke, so *its* intake valve is the one slightly open on overlap. If cyl 1 is the one open, that cam is 180° out.
- "Up and toward each other" is borrowed from other DOHC layouts and is wrong here — he expected that and the engine does not do it.
- WSM warning: *installing the camshafts 180 degrees out of position can cause severe damage to the valves and pistons.*
- **Moving a cam safely:** paint-mark the crank at 12 o'clock, pull the TDC peg, rotate the crank clockwise **270°** (mark to 9 o'clock) so every piston is below the deck, set the cams, then refit the peg and rotate the crank clockwise **90°** until it contacts the peg.

### VCT solenoids

**One part number serves both cams on the 2.0L — `CJ5Z-6M280-A`.** There is no intake/exhaust split (that is a 1.5L thing: `CN1Z-6M280-E` exhaust, `CN1Z-6M280-F` inlet). The four-digit stamps on the units (`1804`, `1805`) are date codes, not part IDs, so they will not identify a position — orientation is by side, exhaust being the exhaust-manifold side.

## Locking tools, crank pulley bolt, and the pump that will not seat

**Crank pulley bolt** — new bolt every time (the WSM has you discard the old one): **100 Nm (74 lb-ft), then 90°**, using crank damper holding tool `303-1416`. Older Ford engines (2009 Edge/MKX, 2003 Escape 3.0L) use a different four-stage spec — 120 Nm / loosen 360° / 50 Nm / 90° — and it will come up in searches. Do not quote it at this engine. The Escape assembly procedure and a first-hand 2018 Escape 2.0L teardown agree on 100 Nm + 90°.

**The two locking tools are not interchangeable.**

- `303-507` crank TDC peg threads into the block and is a **TDC reference only**. Never hold crank pulley bolt torque with it — it snaps the pin or cracks the block.
- The **flywheel holding tool** goes in through the **starter opening**, so the starter comes out. That one is the only thing allowed to resist the pulley bolt.
- `303-465` camshaft alignment plate is for alignment only, never for preventing engine rotation.

**Starter reassembly order on this car:** starter first with its two 13mm bolts, then the auxiliary water pump and its brackets, then the nuts and harness clips. Out of order the starter bolts are unreachable.

**The HP fuel pump appears not to fit — it is the spring-loaded roller piston.** The tappet inside the pump housing is spring loaded and pushes the pump back off the head. **Slack the housing bolts to relieve the preload and it drops straight on.** Never draw it in with the bolts; the follower and cam lobe do not survive it. (An earlier note blamed housing fitment order — that was wrong. The preload is the cause.)

**WSM editions disagree on the head bolts — name the edition when quoting.** The 2020–2026 Escape manual copy gives stage 3 as **45 Nm** and instructs *lubricate the bolts with clean engine oil* — the opposite of the VIN-keyed 2018 page (55 Nm, no fluids in the bores). The VIN page wins. When a spec on file came from a secondary copy, say which edition and ask for the page keyed to the VIN rather than leaving a web-sourced number standing.

## Cross-reference note

The 1.5L EcoBoost WSM uses the same five-stage TTY pattern with different values — 44 lb-in (5 Nm), 133 lb-in (15 Nm), 26 lb-ft (35 Nm), 90°, 90°. Useful for confirming you are looking at the right style of procedure, **not** as a substitute for the 2.0L numbers. Always key the spec to the engine in the bay, not to the model name on the ticket.
