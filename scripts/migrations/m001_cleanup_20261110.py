#!/usr/bin/env python3
"""m001 — Phase 1 data cleanup (2026-11-10).

Usage: m001_cleanup_20261110.py <db_path> [--commit]
Without --commit everything runs in a transaction and is rolled back (dry run).
Each step asserts its own result; any assertion failure rolls the whole thing back.
"""
import sqlite3
import sys

db_path = sys.argv[1]
commit = "--commit" in sys.argv
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys=ON")
c = conn.cursor()
log = []


def say(msg):
    log.append(msg)
    print(msg)


def one(sql, *a):
    return c.execute(sql, a).fetchone()[0]


try:
    c.execute("BEGIN")

    # ---- 1. job numbers --------------------------------------------------
    # 1a. leading zeros: '0004'..'0007' are already 4..7 to the counter. Make it literal.
    zeros = c.execute("SELECT id, job_number FROM jobs WHERE job_number GLOB '0[0-9]*' AND job_number NOT GLOB '*[^0-9]*'").fetchall()
    for jid, jn in zeros:
        new = str(int(jn))
        assert one("SELECT COUNT(*) FROM jobs WHERE job_number=?", new) == 0, f"job_number {new} already used"
        c.execute("UPDATE jobs SET job_number=? WHERE id=?", (new, jid))
    say(f"1a leading-zero job_numbers normalized: {len(zeros)}")

    # 1b. NULL and non-numeric -> next numbers in id (chronological) order; keep the old value in notes
    odd = c.execute("""SELECT id, job_number FROM jobs
                       WHERE job_number IS NULL OR job_number='' OR job_number GLOB '*[^0-9]*'
                       ORDER BY id""").fetchall()
    nxt = one("SELECT COALESCE(MAX(CAST(job_number AS INTEGER)),0) FROM jobs WHERE job_number NOT GLOB '*[^0-9]*'") + 1
    for jid, jn in odd:
        legacy = f"Legacy job_number: {jn}. " if jn else "No job_number before 2026-11-10 cleanup. "
        c.execute("""UPDATE jobs SET job_number=?,
                     notes = TRIM(COALESCE(notes,'') || CASE WHEN COALESCE(notes,'')='' THEN '' ELSE char(10) END || ?)
                     WHERE id=?""", (str(nxt), f"[{legacy}Renumbered to {nxt} on 2026-11-10.]", jid))
        nxt += 1
    say(f"1b odd job_numbers renumbered: {len(odd)} (now {nxt - len(odd)}..{nxt - 1})")
    assert one("SELECT COUNT(*) FROM jobs WHERE job_number IS NULL OR job_number GLOB '*[^0-9]*'") == 0
    assert one("SELECT COUNT(*) - COUNT(DISTINCT job_number) FROM jobs") == 0

    # ---- 2. make normalization: canonical = UPPERCASE (what NHTSA decode returns) ----
    c.execute("UPDATE vehicles SET make='FORD' WHERE make='Ford Truck'")
    c.execute("UPDATE labor_times SET make='FORD' WHERE make='Ford Truck'")
    c.execute("UPDATE vehicle_specs SET make='FORD' WHERE make='FORD TRUCK'")
    c.execute("UPDATE transmission_specs SET make='FORD' WHERE make='FORD TRUCK'")
    c.execute("UPDATE spec_jobs SET make='FORD' WHERE make='FORD TRUCK'")
    c.execute("UPDATE differential_specs SET make='FORD' WHERE make='FORD TRUCK'")
    for t in ("vehicles", "labor_times", "vehicle_specs", "differential_specs"):
        n = c.execute(f"SELECT COUNT(*) FROM {t} WHERE make IS NOT NULL AND make != UPPER(make)").fetchone()[0]
        try:
            c.execute(f"UPDATE {t} SET make=UPPER(make) WHERE make IS NOT NULL AND make != UPPER(make)")
        except sqlite3.IntegrityError as e:
            say(f"2  {t}: collision on uppercase ({e}) — needs manual merge")
            raise
        say(f"2  {t}: {n} rows uppercased")
    say("2  distinct vehicles.make: %d" % one("SELECT COUNT(DISTINCT make) FROM vehicles"))
    assert one("SELECT COUNT(*) FROM vehicles WHERE make != UPPER(make)") == 0

    # ---- 3. date formats -------------------------------------------------
    c.execute("UPDATE jobs SET start_date=substr(start_date,1,10) WHERE length(start_date)>10")
    c.execute("UPDATE jobs SET end_date=substr(replace(end_date,'T',' '),1,19) WHERE length(end_date)>19")
    assert one("SELECT COUNT(*) FROM jobs WHERE length(start_date)>10 OR length(end_date)>19") == 0
    say("3  start_date/end_date formats normalized")

    # ---- 4. completed jobs missing hours (rate card) ----------------------
    stamp = "[Time backfilled 2026-11-10 from rate card: %s]"
    fixes = [
        (29, 30, "A/C Service 0.5 hr"),
        (135, 90, "Alternator Replacement, Dodge Avenger row, 1.5 hr"),
    ]
    for jid, mins, why in fixes:
        assert one("SELECT status FROM jobs WHERE id=?", jid) == "complete"
        assert one("SELECT COALESCE(time_in_minutes,0) FROM jobs WHERE id=?", jid) == 0
        c.execute("""UPDATE jobs SET time_in_minutes=?,
                     notes = TRIM(COALESCE(notes,'') || CASE WHEN COALESCE(notes,'')='' THEN '' ELSE char(10) END || ?)
                     WHERE id=?""", (mins, stamp % why, jid))
    say(f"4  time backfilled on {len(fixes)} jobs (id 63 left for Mason's call)")

    # ---- 5. photos whose files were pruned ---------------------------------
    lost = c.execute("SELECT id, file_path, description FROM photos WHERE file_path LIKE '%/image_cache/%'").fetchall()
    for pid, fp, desc in lost:
        c.execute("UPDATE photos SET file_path=NULL, description=? WHERE id=?",
                  (f"[FILE LOST - image_cache pruned. Old path: {fp}] {desc or ''}".strip(), pid))
    say(f"5  dead photo rows marked: {len(lost)}")

    # ---- 6. clock checkpoint markers: closed convention ----------------------
    n = c.execute("""UPDATE job_time_entries SET end_time=start_time,
                     notes=COALESCE(NULLIF(notes,''),'Marker only - not a timed segment.')
                     WHERE end_time IS NULL AND duration_minutes=0""").rowcount
    assert one("SELECT COUNT(*) FROM job_time_entries WHERE end_time IS NULL AND duration_minutes IS NULL") == 0
    say(f"6  checkpoint markers closed: {n}")

    # ---- global sanity -----------------------------------------------------
    assert one("PRAGMA integrity_check") == "ok"
    assert not c.execute("PRAGMA foreign_key_check").fetchall()
    if commit:
        conn.commit()
        say("COMMITTED")
    else:
        conn.rollback()
        say("DRY RUN — rolled back")
except Exception as e:
    conn.rollback()
    print(f"ROLLED BACK: {type(e).__name__}: {e}")
    sys.exit(1)
