"""wp_doctor — one command that reports everything the 2026-11-10 audit found by hand.

`doctor` exits 0 when clean, 1 when any check FAILS. Warnings never fail the run.
Read-only: it fixes nothing.
"""
import glob
import os
import time

from wp_common import conn, db, emit


def _has_spec(r):
    import vehicle_db as V
    try:
        return V.get_spec(r[2], r[3], r[4], None, r[5]) is not None
    except Exception:
        return True          # a lookup error is not a data finding


def run_checks():
    c = conn()
    fails, warns, info = [], [], {}

    def q(sql, *a):
        return c.execute(sql, a).fetchall()

    def check(name, rows, level="fail", fmt=None):
        if rows:
            item = {"check": name, "count": len(rows),
                    "examples": [fmt(r) if fmt else tuple(r) for r in rows[:6]]}
            (fails if level == "fail" else warns).append(item)

    ic = q("PRAGMA integrity_check")[0][0]
    if ic != "ok":
        fails.append({"check": "integrity_check", "count": 1, "examples": [ic]})
    check("foreign_key_check", q("PRAGMA foreign_key_check"))

    check("job_number missing or non-numeric",
          q("SELECT id, job_number FROM jobs WHERE job_number IS NULL OR job_number='' OR job_number GLOB '*[^0-9]*'"))
    check("job_number leading zero",
          q("SELECT id, job_number FROM jobs WHERE job_number GLOB '0[0-9]*'"))
    check("make not canonical (UPPERCASE)",
          q("SELECT id, make FROM vehicles WHERE make IS NULL OR make != UPPER(make) OR make='FORD TRUCK'"))
    check("complete + own labor + no time (missing hours)",
          q("SELECT id, job_number, description FROM jobs WHERE status='complete' AND labor_type='own' "
            "AND (time_in_minutes IS NULL OR time_in_minutes<=0)"),
          fmt=lambda r: f"#{r[1]} (id {r[0]}) {r[2]}")
    check("non-own labor but time recorded",
          q("SELECT id, job_number, labor_type, time_in_minutes FROM jobs WHERE labor_type!='own' "
            "AND time_in_minutes IS NOT NULL AND time_in_minutes>0"))
    check("complete without end_date (own/warranty/no_charge)",
          q("SELECT id, job_number FROM jobs WHERE status='complete' AND end_date IS NULL "
            "AND labor_type NOT IN ('outside_shop','included_in')"))
    check("active job with time_in_minutes set (quote in the wrong column?)",
          q("SELECT id, job_number, time_in_minutes FROM jobs WHERE status IN ('open','active') "
            "AND time_in_minutes IS NOT NULL AND time_in_minutes>0"))
    check("active job with no booked time",
          q("SELECT id, job_number, description FROM jobs WHERE status IN ('open','active') "
            "AND (booked_minutes IS NULL OR booked_minutes<=0)"), level="warn")

    opens = q("SELECT id, job_id FROM job_time_entries WHERE end_time IS NULL AND duration_minutes IS NULL")
    if len(opens) > 1:
        fails.append({"check": "more than one open clock row", "count": len(opens),
                      "examples": [tuple(r) for r in opens]})
    check("time entry with end but no duration (or reverse)",
          q("SELECT id, job_id FROM job_time_entries WHERE (end_time IS NULL) != (duration_minutes IS NULL)"))
    check("time entry duration > 12 h",
          q("SELECT id, job_id, duration_minutes FROM job_time_entries WHERE duration_minutes>720"))
    check("clock open > 14 h (forgotten?)",
          q("SELECT id, job_id, start_time FROM job_time_entries WHERE end_time IS NULL AND duration_minutes IS NULL "
            "AND (julianday('now','localtime')-julianday(start_time))*24>14"), level="warn")

    missing = [(r["id"], r["file_path"]) for r in q("SELECT id, file_path FROM photos WHERE file_path IS NOT NULL")
               if not os.path.isfile(r["file_path"])]
    check("photo row points at a missing file", missing)
    check("photo registered in a cache directory (will be pruned)",
          q("SELECT id, file_path FROM photos WHERE file_path LIKE '%/image_cache/%' OR file_path LIKE '%/cache/%'"))

    check("vehicle has vin of wrong length",
          q("SELECT id, vin FROM vehicles WHERE vin IS NOT NULL AND vin!='' AND length(vin)!=17"))
    check("complete jobs with no payment_status", q("SELECT id, job_number FROM jobs WHERE status='complete' "
          "AND labor_type='own' AND time_in_minutes>0 AND (payment_status IS NULL OR payment_status='')"), level="warn")

    # tickets (one per vehicle visit, started 2026-11-11)
    import wp_tickets
    wp_tickets.ensure_ticket_schema(c)
    check("job with no ticket (open, or created since tickets started 2026-11-11)",
          q("SELECT id, job_number, description FROM jobs WHERE ticket_id IS NULL "
            "AND (status IN ('open','active') OR DATE(start_date) >= ?)", wp_tickets.CUTOVER),
          fmt=lambda r: f"#{r[1]} (id {r[0]}) {r[2]}")
    check("job on a ticket for a different vehicle",
          q("SELECT j.id, j.job_number, j.vehicle_id, t.vehicle_id FROM jobs j JOIN tickets t ON t.id=j.ticket_id "
            "WHERE j.vehicle_id != t.vehicle_id"))
    check("vehicle with more than one open ticket",
          q("SELECT t.vehicle_id, COUNT(DISTINCT t.id) FROM tickets t JOIN jobs j ON j.ticket_id=t.id "
            "WHERE j.status IN ('open','active') GROUP BY t.vehicle_id HAVING COUNT(DISTINCT t.id) > 1"),
          level="warn")

    # spec research queue: vehicle creation queues it; the spec worker cron drains it
    check("spec research job pending > 3 h (spec worker not running?)",
          q("SELECT id, year, make, model, engine_size, created_at FROM spec_jobs WHERE status='pending' "
            "AND (julianday('now','localtime')-julianday(created_at))*24>3"),
          fmt=lambda r: f"#{r[0]} {r[1]} {r[2]} {r[3]} {r[4] or ''} (queued {r[5]})")
    check("spec research needs review (agent must research by hand)",
          q("SELECT id, year, make, model, engine_size, last_error FROM spec_jobs WHERE status='needs_review'"),
          level="warn", fmt=lambda r: f"#{r[0]} {r[1]} {r[2]} {r[3]} {r[4] or ''}: {(r[5] or '')[:80]}")
    check("active service job on a vehicle with no spec row for its engine",
          [r for r in q("SELECT j.job_number, v.id, v.year, v.make, v.model, v.engine_size, j.description "
                        "FROM jobs j JOIN vehicles v ON v.id=j.vehicle_id WHERE j.status IN ('open','active') "
                        "AND (LOWER(j.description) LIKE '%oil%' OR LOWER(j.description) LIKE '%fluid%' "
                        "OR LOWER(j.description) LIKE '%filter%' OR LOWER(j.description) LIKE '%coolant%')")
           if not _has_spec(r)],
          level="warn", fmt=lambda r: f"#{r[0]} vehicle {r[1]} {r[2]} {r[3]} {r[4]} {r[5] or ''}")

    # backups
    data_root = db()._paths["hermes_data_root"]
    newest = max(glob.glob(str(data_root / "backups" / "daily" / "vehicle_data-*.db")), default=None, key=os.path.getmtime)
    if not newest:
        fails.append({"check": "no nightly backup found", "count": 1, "examples": []})
    else:
        age_h = (time.time() - os.path.getmtime(newest)) / 3600
        info["newest_backup"] = {"file": os.path.basename(newest), "age_hours": round(age_h, 1)}
        if age_h > 36:
            fails.append({"check": "newest backup older than 36 h", "count": 1, "examples": [round(age_h, 1)]})

    info["counts"] = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("vehicles", "jobs", "job_time_entries", "photos")}
    return fails, warns, info


def cmd_doctor(args):
    fails, warns, info = run_checks()
    emit({"status": "FAIL" if fails else "OK", "failures": fails, "warnings": warns, "info": info})
    raise SystemExit(1 if fails else 0)


COMMANDS = {"doctor": cmd_doctor}
