#!/usr/bin/env python3
"""m002 — add jobs.labor_type and backfill it from the free-text notes convention.

Usage: m002_labor_type_20261110.py <db_path> [--commit]
"""
import sqlite3
import sys

db_path, commit = sys.argv[1], "--commit" in sys.argv
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys=ON")
c = conn.cursor()
try:
    c.execute("BEGIN")
    cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)")}
    if "labor_type" not in cols:
        c.execute("ALTER TABLE jobs ADD COLUMN labor_type TEXT NOT NULL DEFAULT 'own' "
                  "CHECK(labor_type IN ('own','warranty','outside_shop','no_charge','included_in'))")
    rules = [
        ("warranty", "status='complete' AND notes LIKE '%WARRANT%'"),
        ("outside_shop", "status='complete' AND labor_type='own' AND (notes LIKE '%before the vehicle%' "
                         "OR notes LIKE '%Performed by %' OR notes LIKE '%outside labor%' OR notes LIKE '%another shop%')"),
        ("included_in", "status='complete' AND labor_type='own' AND COALESCE(time_in_minutes,0)=0 "
                        "AND notes LIKE '%INCLUDED in%'"),
        ("no_charge", "status='complete' AND labor_type='own' AND COALESCE(time_in_minutes,0)=0 AND "
                      "(notes LIKE '%no charge%' OR notes LIKE '%not charged%' OR notes LIKE '%No diagnostic%' "
                      "OR notes LIKE '%no billable%')"),
    ]
    for lt, where in rules:
        n = c.execute(f"UPDATE jobs SET labor_type=? WHERE {where}", (lt,)).rowcount
        print(f"{lt}: {n}")
    # An active job's time_in_minutes is a stale running total (clock segments hold actual time);
    # on completion it would be mistaken for paid hours. Clear it.
    n = c.execute("UPDATE jobs SET time_in_minutes=NULL WHERE status IN ('open','active') "
                  "AND time_in_minutes IS NOT NULL").rowcount
    print("active jobs with stale running total cleared:", n)
    print("by type:", c.execute("SELECT labor_type, COUNT(*) FROM jobs GROUP BY 1").fetchall())
    # guard: non-own rows must not carry paid time
    bad = c.execute("SELECT id, labor_type, time_in_minutes FROM jobs WHERE labor_type!='own' AND time_in_minutes>0").fetchall()
    print("non-own with time (review):", bad)
    print("complete+own+no time (real gaps):",
          c.execute("SELECT id, job_number, description FROM jobs WHERE status='complete' AND labor_type='own' "
                    "AND COALESCE(time_in_minutes,0)<=0").fetchall())
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if commit:
        conn.commit(); print("COMMITTED")
    else:
        conn.rollback(); print("DRY RUN")
except Exception as e:
    conn.rollback(); print("ROLLED BACK:", e); sys.exit(1)
