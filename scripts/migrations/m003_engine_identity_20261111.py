#!/usr/bin/env python3
"""m003 — engine identity + filter-field cleanup (2026-11-11 Ram 2500 6.4 review).

Usage: m003_engine_identity_20261111.py <db_path> [--commit]      (dry run by default)

1. vehicles.engine_size: NHTSA strings ("6.4 V-Shaped Gasoline") -> canonical ("6.4L V8").
2. vehicles.engine_vin_digit / engine_code from VIN position 8, only for makes where
   that position is the engine (vehicle_db.VIN8_ENGINE_MAKES); never overwrites.
3. vehicle_specs / transmission_specs / spec_jobs engine_size -> canonical.
   Spec row 152 (2019 RAM 2500, written by hand as "6.4") gets the vehicle's full form.
4. vehicle_specs.oil_filter_oem holding an AFTERMARKET number (WIX/AMSOIL/... from the
   AMSOIL pages) -> moved to oil_filter_part when that is empty, then cleared.
5. filter_crossref VO-88BP: Mason verified it on the 2019 Ram 2500 6.4 Hemi.
6. job_parts 77 (job #256 VO88): replace the stale "OEM candidates unverified" note.
"""
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vehicle_db as V  # noqa: E402  (pure helpers only: canonical_engine, vin_engine_digit)

AFTERMARKET = ("WIX", "AMSOIL", "FRAM", "PUROLATOR", "K&N", "MOBIL", "BOSCH", "VALVOLINE",
               "ACDELCO", "AC DELCO", "MOTORCRAFT", "NAPA", "STP", "CHAMP", "ECOGARD",
               "MICROGARD", "DENSO", "HASTINGS", "BALDWIN", "ROYAL PURPLE", "MANN")

db_path, commit = sys.argv[1], "--commit" in sys.argv
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
c = conn.cursor()
CANON = re.compile(r"^\d+(?:\.\d+)?L\b", re.I)
try:
    c.execute("BEGIN")

    # 1 + 2 vehicles
    n_eng = n_dig = n_code = 0
    for r in c.execute("SELECT id, vin, make, engine_size, engine_cylinders, engine_code, "
                       "engine_vin_digit, engine_code_status FROM vehicles").fetchall():
        sets = {}
        if r["engine_size"] and not CANON.match(r["engine_size"]):
            ce = V.canonical_engine(r["engine_size"], r["engine_cylinders"])
            if ce != r["engine_size"]:
                sets["engine_size"] = ce
                n_eng += 1
        digit = V.vin_engine_digit(r["vin"], r["make"])
        if digit and not r["engine_vin_digit"]:
            sets["engine_vin_digit"] = digit
            n_dig += 1
            if not r["engine_code"]:
                sets["engine_code"] = digit
                sets["engine_code_status"] = "vin_digit"
                n_code += 1
        if r["engine_code"] and ":" in r["engine_code"]:      # NHTSA "LUV: MFI, ..." -> "LUV"
            sets["engine_code"] = r["engine_code"].split(":")[0].strip()[:12]
        if sets:
            code = sets.get("engine_code", r["engine_code"])
            eng = sets.get("engine_size", r["engine_size"])
            sets["engine_identity"] = " ".join(p for p in (code, eng) if p) or None
            c.execute(f"UPDATE vehicles SET {', '.join(k + '=?' for k in sets)} WHERE id=?",
                      list(sets.values()) + [r["id"]])
    print(f"vehicles: engine_size canonicalised {n_eng}, vin digit set {n_dig}, engine_code set {n_code}")

    # 3 spec tables + queue
    # open queue rows take the vehicle's canonical engine (it has the cylinder count)
    nq = 0
    for r in c.execute("SELECT j.id, v.engine_size FROM spec_jobs j JOIN vehicles v ON v.id=j.vehicle_id "
                       "WHERE j.status IN ('pending','needs_review') AND v.engine_size IS NOT NULL").fetchall():
        ve = V.canonical_engine(r["engine_size"])
        if ve:
            nq += c.execute("UPDATE spec_jobs SET engine_size=? WHERE id=? AND COALESCE(engine_size,'')!=?",
                            (ve, r["id"], ve)).rowcount
    print(f"spec_jobs (open) engine from vehicle record: {nq}")
    for t in ("vehicle_specs", "transmission_specs", "spec_jobs"):
        n = 0
        for r in c.execute(f"SELECT id, engine_size FROM {t} WHERE engine_size IS NOT NULL").fetchall():
            if not CANON.match(r["engine_size"]):
                ce = V.canonical_engine(r["engine_size"])
                if ce != r["engine_size"]:
                    c.execute(f"UPDATE {t} SET engine_size=? WHERE id=?", (ce, r["id"]))
                    n += 1
        print(f"{t}: engine_size canonicalised {n}")
    r152 = c.execute("SELECT year, make, model, engine_size FROM vehicle_specs WHERE id=152").fetchone()
    assert r152 and (r152["year"], r152["make"], r152["model"]) == (2019, "RAM", "2500"), dict(r152 or {})
    c.execute("UPDATE vehicle_specs SET engine_size='6.4L V8', engine_vin_digit='J', "
              "engine_code=COALESCE(engine_code,'ESA J (J)') WHERE id=152")
    print("vehicle_specs 152 -> 6.4L V8 / J")

    # 4 aftermarket numbers out of the OEM field
    moved = cleared = 0
    for r in c.execute("SELECT id, oil_filter_oem, oil_filter_part FROM vehicle_specs "
                       "WHERE oil_filter_oem IS NOT NULL AND oil_filter_oem!=''").fetchall():
        if r["oil_filter_oem"].strip().upper().startswith(AFTERMARKET):
            if not (r["oil_filter_part"] or "").strip():
                c.execute("UPDATE vehicle_specs SET oil_filter_part=oil_filter_oem, oil_filter_oem=NULL "
                          "WHERE id=?", (r["id"],))
                moved += 1
            else:
                c.execute("UPDATE vehicle_specs SET oil_filter_oem=NULL WHERE id=?", (r["id"],))
                cleared += 1
    left = c.execute("SELECT id, oil_filter_oem FROM vehicle_specs WHERE oil_filter_oem IS NOT NULL "
                     "AND oil_filter_oem!=''").fetchall()
    print(f"oil_filter_oem: moved to part {moved}, cleared (part already set) {cleared}, "
          f"left as OEM {len(left)}: {[tuple(x) for x in left[:8]]}")

    # 5 crossref verification
    x = c.execute("SELECT id, part_number, verified_by FROM filter_crossref WHERE id=8").fetchone()
    assert x and x["part_number"] == "VO-88BP", dict(x or {})
    c.execute("UPDATE filter_crossref SET verified_by=?, updated_at=datetime('now') WHERE id=8",
              ("Mason 2026-11-11: installed on 2019 Ram 2500 6.4 Hemi (VIN 3C6UR4HJ9KG708670, job #256)",))
    print("filter_crossref 8 (VO-88BP) verified_by set")

    # 6 stale part note
    p = c.execute("SELECT id, job_id, part_number FROM job_parts WHERE id=77").fetchone()
    assert p and p["job_id"] == 258 and p["part_number"] == "VO88", dict(p or {})
    c.execute("UPDATE job_parts SET notes=? WHERE id=77",
              ("Valvoline VO88 (stock: VO-88BP), Mason's pick, verified by Mason for the 6.4 Hemi. "
               "AMSOIL lists WIX 57060 for this engine (same group as VO-88BP).",))
    print("job_parts 77 note updated")

    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if commit:
        conn.commit(); print("COMMITTED")
    else:
        conn.rollback(); print("DRY RUN")
except Exception as e:
    conn.rollback(); print("ROLLED BACK:", repr(e)); sys.exit(1)
