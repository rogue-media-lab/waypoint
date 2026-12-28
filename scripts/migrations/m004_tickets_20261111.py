#!/usr/bin/env python3
"""m004 — tickets: one per vehicle visit, jobs are the services on it (2026-11-11).

Usage: m004_tickets_20261111.py <db_path> [--commit]      (dry run by default)

Mason, 2026-11-11: "start fresh today, to include what was done today." So tickets are
created for (a) every job started or closed today and (b) every job still open/active (so
new work on a car already in the shop, e.g. a tire on the Escape head-gasket job, joins its
ticket). One ticket per vehicle. Older closed jobs get no ticket, on purpose.
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODAY = "2026-11-11"

db_path, commit = sys.argv[1], "--commit" in sys.argv
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys=ON")
c = conn.cursor()
try:
    c.execute("BEGIN")
    c.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_number INTEGER UNIQUE NOT NULL,
        vehicle_id INTEGER NOT NULL REFERENCES vehicles(id),
        opened_date TEXT DEFAULT (date('now','localtime')),
        mileage INTEGER,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now')))""")
    if "ticket_id" not in {r[1] for r in c.execute("PRAGMA table_info(jobs)")}:
        c.execute("ALTER TABLE jobs ADD COLUMN ticket_id INTEGER REFERENCES tickets(id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_ticket ON jobs(ticket_id)")

    rows = c.execute("""
        SELECT j.id, j.job_number, j.vehicle_id, j.description, j.status, j.start_date, j.end_date,
               j.mileage_at_service, v.year, v.make, v.model
        FROM jobs j JOIN vehicles v ON v.id=j.vehicle_id
        WHERE j.ticket_id IS NULL
          AND (j.status IN ('open','active') OR DATE(j.start_date)=? OR DATE(j.end_date)=?)
        ORDER BY j.id""", (TODAY, TODAY)).fetchall()
    by_vehicle = {}
    for r in rows:
        by_vehicle.setdefault(r["vehicle_id"], []).append(r)

    n = (c.execute("SELECT MAX(ticket_number) FROM tickets").fetchone()[0] or 0)
    for vid, jobs in sorted(by_vehicle.items(), key=lambda kv: kv[1][0]["id"]):
        n += 1
        opened = min((j["start_date"] or TODAY)[:10] for j in jobs)
        miles = max((j["mileage_at_service"] or 0) for j in jobs) or None
        c.execute("INSERT INTO tickets (ticket_number, vehicle_id, opened_date, mileage, notes) VALUES (?,?,?,?,?)",
                  (n, vid, opened, miles, "created by m004 at ticket cutover 2026-11-11"))
        tid = c.lastrowid
        c.executemany("UPDATE jobs SET ticket_id=? WHERE id=?", [(tid, j["id"]) for j in jobs])
        v = jobs[0]
        print(f"T{n}: {v['year']} {v['make']} {v['model']} (vehicle {vid}) opened {opened} mileage {miles} <- "
              + "; ".join(f"#{j['job_number']} {j['description']} [{j['status']}]" for j in jobs))

    bad = c.execute("SELECT j.id FROM jobs j JOIN tickets t ON t.id=j.ticket_id WHERE j.vehicle_id!=t.vehicle_id").fetchall()
    assert not bad, bad
    left = c.execute("SELECT COUNT(*) FROM jobs WHERE ticket_id IS NULL AND status IN ('open','active')").fetchone()[0]
    assert left == 0, left
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print(f"tickets: {c.execute('SELECT COUNT(*) FROM tickets').fetchone()[0]}  "
          f"jobs on tickets: {c.execute('SELECT COUNT(*) FROM jobs WHERE ticket_id IS NOT NULL').fetchone()[0]}")
    if commit:
        conn.commit(); print("COMMITTED")
    else:
        conn.rollback(); print("DRY RUN")
except Exception as e:
    conn.rollback(); print("ROLLED BACK:", repr(e)); sys.exit(1)
