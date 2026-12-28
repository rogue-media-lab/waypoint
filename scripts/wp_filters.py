"""wp_filters — read side of the filter tables (filter_crossref + filter_stock).

Before this module the only filter command WROTE (filter-candidate). The cross-reference
groups and the shelf inventory were in the DB and nothing read them, so "what Valvoline
filter fits this truck" got answered from the web while VO-88BP sat on shelf 1.

Matching is on a normalised key: uppercase alphanumerics, Valvoline/Prime Guard "BP"
(blister pack) suffix dropped. So VO88 == VO-88 == VO-88BP, and "WIX 57060" == 57060.
"""
import json
import re

from wp_common import conn, emit, fail


def norm(pn):
    s = re.sub(r"[^A-Z0-9]", "", str(pn or "").upper())
    if re.match(r"^(VO|POF)\d+BP$", s):
        s = s[:-2]
    return s


_BRANDS = ("WIX", "FRAM", "PUROLATOR", "ACDELCO", "AMSOIL", "VALVOLINE", "MOBIL", "NAPA",
           "PRIMEGUARD", "MOTORCRAFT", "MOPAR", "KN", "BOSCH", "STP", "MICROGARD")


def _keys(text):
    """Every comparable key in a field like 'PH10060 / PH3531' or 'WIX 57060'."""
    out = set()
    for piece in re.split(r"[/,;]", str(text or "")):
        k = norm(piece)
        if not k:
            continue
        out.add(k)
        for b in _BRANDS:                      # "WIX 57060" also answers to "57060"
            if k.startswith(b) and len(k) > len(b):
                out.add(k[len(b):])
    return out


def _row_keys(r):
    keys = _keys(r["part_number"]) | _keys(r["part_alias"])
    try:
        for v in (json.loads(r["crosses_to"] or "null") or {}).values():
            keys |= _keys(v)
    except Exception:
        pass
    return keys


def lookup(c, query):
    q = _keys(query) or {norm(query)}
    rows = c.execute("SELECT * FROM filter_crossref").fetchall()
    hits = [r for r in rows if q & _row_keys(r)]
    groups = {r["equivalence_group"] for r in hits if r["equivalence_group"]}
    members = [r for r in rows if r["equivalence_group"] in groups] if groups else []
    hit_ids = {r["id"] for r in hits}
    seen, entries = set(), []
    for r in hits + members:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        entries.append(r)
    stock = c.execute("SELECT * FROM filter_stock").fetchall()
    want = set()
    for r in entries:
        want |= _keys(r["part_number"]) | _keys(r["part_alias"])
    want |= q
    on_shelf = [dict(s) for s in stock if norm(s["part_number"]) in want]
    return {
        "query": query,
        "matches": [{
            "id": r["id"], "brand": r["brand"], "part_number": r["part_number"],
            "alias": r["part_alias"], "type": r["filter_type"], "group": r["equivalence_group"],
            "crosses_to": json.loads(r["crosses_to"]) if r["crosses_to"] and r["crosses_to"] != "null" else None,
            "confidence": r["confidence"], "verified_by": r["verified_by"],
            "direct_hit": r["id"] in hit_ids,
        } for r in entries],
        "in_stock": on_shelf,
        "note": ("a group is an interchange group, not fitment: confirm thread, gasket and "
                 "height against the old filter") if groups else None,
    }


def cmd_filter_lookup(args):
    """filter-lookup <part number>   — cross-reference group + what is on the shelf (VO88 == VO-88BP == WIX 57060 group)."""
    if not args:
        fail("Usage: filter-lookup <part number>   e.g. filter-lookup 57060 | VO88 | 'WIX 57060'")
    c = conn()
    out = lookup(c, " ".join(args))
    if not out["matches"] and not out["in_stock"]:
        out["hint"] = "not in filter_crossref - research it, then filter-candidate to record it"
    emit(out)


def cmd_filter_for(args):
    """filter-for <vehicle_id>   — vehicle → spec row (engine-matched) → oil filter → cross-reference → shelf."""
    if not args or not args[0].isdigit():
        fail("Usage: filter-for <vehicle_id>")
    import vehicle_db as V
    c = conn()
    v = c.execute("SELECT id, year, make, model, trim, engine_size, engine_code FROM vehicles WHERE id=?",
                  (int(args[0]),)).fetchone()
    if not v:
        fail(f"no vehicle {args[0]}")
    if not v["engine_size"]:
        fail("vehicle has no engine on record - a spec row cannot be matched safely",
             vehicle=dict(v))
    r = V.spec_candidates(v["year"], v["make"], v["model"], v["engine_size"], v["trim"])
    base = r.get("base")
    out = {"vehicle": dict(v),
           "spec": ({k: base.get(k) for k in ("id", "engine_size", "engine_code", "oil_viscosity",
                                               "oil_capacity_quarts", "oil_filter_part", "oil_filter_oem",
                                               "drain_plug_torque_ft_lb", "confidence",
                                               "verified_on_vehicle", "sources")} if base else None)}
    if not base:
        out["hint"] = "no spec row for this engine - research it and spec-add (see SKILL.md service jobs)"
        emit(out)
        return
    filt = base.get("oil_filter_part") or base.get("oil_filter_oem")
    if filt:
        out["filter"] = lookup(c, filt)
    else:
        out["hint"] = "spec row has no oil filter recorded"
    emit(out)


def cmd_filter_verify(args):
    """filter-verify <part number> <who/where...>   — record that a filter was confirmed on a car (sets filter_crossref.verified_by)."""
    if len(args) < 2:
        fail("Usage: filter-verify <part number> <who / which vehicle ...>")
    c = conn()
    k = norm(args[0])
    rows = [r for r in c.execute("SELECT * FROM filter_crossref").fetchall()
            if k in (_keys(r["part_number"]) | _keys(r["part_alias"]))]
    if len(rows) != 1:
        fail(f"{len(rows)} filter_crossref rows match {args[0]} - need exactly one",
             candidates=[(r["id"], r["brand"], r["part_number"]) for r in rows])
    text = " ".join(args[1:])
    c.execute("UPDATE filter_crossref SET verified_by=?, updated_at=datetime('now') WHERE id=?",
              (text, rows[0]["id"]))
    c.commit()
    r = c.execute("SELECT id, brand, part_number, equivalence_group, verified_by FROM filter_crossref WHERE id=?",
                  (rows[0]["id"],)).fetchone()
    emit({"updated": dict(r)})


COMMANDS = {"filter-lookup": cmd_filter_lookup, "filter-for": cmd_filter_for,
            "filter-verify": cmd_filter_verify}
