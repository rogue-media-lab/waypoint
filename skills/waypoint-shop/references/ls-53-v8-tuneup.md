# GM 5.3L LS V8 — ignition, tune-up, valve covers, oil

Covers the Gen III/IV LS small-block family (4.8/5.3/6.0/6.2), e.g. Tahoe/Silverado GMT900 (2007–2014) and the earlier Gen III trucks.

## Coil-on-plug — no plug wires
This engine is coil-on-plug: each cylinder has its own round coil bolted to the valve cover, feeding the plug through a spring boot. There is **no spark plug wire set**. When Mason says a 5.3 tune-up "with coils and wires", the work is 8 plugs + 8 coils — do not add a plug-wire line or price a wire set.

## Fitment facts
- **Spark plugs (qty 8):** ACDelco iridium, 41-110 (original) superceded by 41-162 (the current number for the 5.3 flex). M14×1.25 thread, 5/8 in (16 mm) hex, tapered seat, ~0.040 in gap. NAPA retail ≈ $15/ea (`AC 41162`).
- **Ignition coils (qty 8):** round-style coil-on-plug, GM OE 12573190 (also 12699382, 12674754). Crosses: Echlin IC534, Delphi GN10165, ACDelco D514A (D585/D510C family), NAPA Mileage Plus IC533SB. Every aftermarket number here points back to the 12573190 round coil, so quoting any of them on the plus side is safe.
- **Valve cover gaskets:** Fel-Pro VS50504R PermaDry set covers both banks (center-bolt covers); VS50504R-1 is the same content under a second SKU. ≈ $30 retail.
- **Oil:** 5W-30 (GM6094M / dexos1), 6 qt with filter (5.7 qt without). Filter ACDelco PF48 = WIX 57060 = Valvoline VO-88BP = FRAM PH10060. Drain plug 18 ft-lb (~25 Nm).

## AMSOIL viscosity pitfall
AMSOIL's lookup can return 0W-30 Signature Series for the 5.3L flex, which then lands in the DB as a `single_source` spec row. That is their premium alternative, **not the factory fill** — GM's spec is 5W-30 (GM6094M). When the on-file viscosity disagrees with the OEM spec, price the OEM grade and flag the row to Mason rather than letting a single-source AMSOIL pull silently win.

## Labor
- On the rate card (global): Spark Plugs 0.6 h, Oil Change 0.3 h.
- No card rows yet for a V8 coil-on-plug tune-up (~1.5 h) or valve-cover gaskets (~2.0 h both banks) — those are estimates. Book Mason's stated number and `labor-add` the row if it recurs.

## labor-lookup argument order
`labor-lookup "<service>" <make> <model> <year>` — service first, year last. Putting the year in the second slot throws `ValueError: invalid literal for int()`; that traceback is a wrong-order signal, not a data problem. (Not the same order as `labor-add`, whose positional order is service/hours/category/make/model/…)