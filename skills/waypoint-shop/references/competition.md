# Competitive landscape (researched Dec 2026)

Prices and roster drift — this is a snapshot, re-check before quoting a number to a customer or investor.

## The field splits into four buckets, nobody does all of it

**1. Shop-owner systems (the tech is just a seat in their license)**
- Tekmetric ($179/mo Start, unlimited users), Shopmonkey ($215/mo, 3 users + $20/mo each),
  Shop-Ware ($251/mo/location unlimited users), AutoLeap ($179/mo Essentials), RO Writer,
  Mitchell 1 Manager SE (quote-only), Karmak. All back-office/owner-first: estimates,
  scheduling, invoicing, payments, texting.

**2. Flat-rate pay trackers (tech's personal hours ledger, no specs/repair data)**
- FlagHawk (iOS/Android, scan-RO, "your log not the shop's", pay-what-you-want)
- Flat Rate Tracker (web/iOS/Android, freelance-style RO+earnings)
- LotHours (flagged vs clock hours + FLSA regular-rate/overtime/min-wage math — dealer compliance)

**3. Digital vehicle inspection (photos/video TO THE CUSTOMER, not the tech's record)**
- AutoVitals (integration-first, bolts onto Tekmetric/Mitchell 1/NAPA TRACS)
- Bolt On Technology / NextGear ($199/mo standalone), AutoFlow, AutoServe1

**4. Voice scribes (the real signal — closest to our capture angle, but one-slice)**
- FieldPal.ai — conversational capture, handles self-correction mid-speech (nearside/offside
  rewrites), offline recordings in the pit, headset/RealWear boom mic, citations + micro-indexing
  to the exact vehicle. Aims at fleet/EV warranty paperwork, UK-based, £13,800/tech/yr framing.
- LugnutAI — wake word or headset button, reads back a seven-word confirm card (glasses or
  in-ear, Meta Ray-Ban display + neural wristband in dev), tech confirms + advisor approves
  before any write, append-only audit log, SOC2, raw audio auto-deleted. Sits ON TOP of Tekmetric
  as a voice layer — never a system of record, never diagnoses by design.
- Wrench Voice — tap-to-record into Cause+Correction only (Concern comes from the advisor's
  write-up), ~98% auto-terminology accuracy, shop-floor noise cancellation, ~$315/mo, DMS
  integrations (CDK, Dealertrack, Tekion, PBS, DealerBuilt, Auto/Mate, myKaarma). Vision Pro on
  Ray-Ban glasses answers specs mid-repair.
- Flyntlok — tap-to-record voice tech notes → 3C story (built into their own DMS).
- Manic Mechanic Manager — "built for technicians," still in development.

## Why nobody owns the space yet
Every player owns ONE slice: owner systems have the front office, pay trackers have the hours,
DVI has the customer photos, scribes have note capture. None stitch vehicle identity + specs +
torque + clock + book time + pay reconciliation into one tech-owned record.

## Waypoint's edge (product thesis)
- **Tech-owned, not shop-owned** — FlagHawk's "your log, not the shop's" is the loyalty hook;
  ours already is that, plus specs/torque/clock. Shop sells it, but the tech keeps the record.
- **Pay reconciliation is the killing blow** — book time vs the 27-hr commission trigger vs the
  rate already computed. LotHours and FlagHawk both circle it; we actually have it.
- **Voice is a conversation, not dictation** — the LLM looks up a spec mid-sentence and writes to
  a real DB; the scribes are fire-and-forget into a form field.

## The delivery gap (what a PWA must close)
- Native app/PWA with a mic button (today voice lives only in the Discord voice channel)
- Wake word already works in-channel (openWakeWord "hey hermes", see wp-voice-wake-gate) —
  the missing piece is carrying it out of Discord into a standalone app
- Offline capture in the bay (FieldPal has it), read-back confirm card (LugnutAI has it),
  review/approve queue with audit trail, and DMS export that bolts on instead of replacing

## Decisions the owner made (Dec 2026)
- Specialist knowledge ships as per-make reference folders under this skill (extend
  ecoboost-head-gasket, gmt900-ignition, etc.) — NOT as separate per-brand agents. One
  agent, one database, one profile. A separate agent would duplicate config/memory/DB
  and strain the 2-core box.
- Folder build order runs on the shop records, not brand cachet (Dec 2026 data): Ford
  first (54 jobs, ~101 billed hours, thinnest folder at one entry), then Toyota (largest
  fleet, 22 cars, zero folder), then a combined Chrysler/Dodge/RAM folder (21 cars, zero).
- Product direction: evolve Waypoint off Discord into a standalone PWA (mic button,
  portable wake word, offline capture, read-back confirm card, DMS export). The
  carrier-channel wake gate (openWakeWord "hey hermes") already works in-channel — the
  PWA moves it out; it is not standalone today.
