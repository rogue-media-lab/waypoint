"""wp_tickets — one ticket per vehicle visit; jobs are the services on it (2026-11-11).

Mason's convention: a customer comes in for an oil change; the car also needs tires,
control arms, an alignment and a coolant flush. Each service is a JOB (own book time,
own status, pays when Mason says it is complete). All of them sit on ONE TICKET for that
vehicle's visit.

Rules
- A new job joins the vehicle's current ticket: one with an active job, or one whose last
  job closed today (same visit). Otherwise a new ticket opens. Never across vehicles.
- Ticket status is DERIVED, never stored: open while any job is open/active; closed (on the
  last job's end date) when every job is complete or cancelled. Nothing to drift out of sync.
- Ticket numbers are Waypoint's own counter (T1, T2, ...). Mason does not say numbers: "done"
  = the job being talked about, "ticket's done" = ticket-complete.
- Mileage belongs to the ticket (one reading per visit) and is copied onto the vehicle.
- Started 2026-11-11 with today's work and every then-open job (migration m004). Older closed
  jobs have no ticket, on purpose.
"""
import json
import os
import subprocess
import sys

from wp_common import conn, emit, fail, resolve_job

CUTOVER = "2026-11-11"


def ensure_ticket_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_number INTEGER UNIQUE NOT NULL,
        vehicle_id INTEGER NOT NULL REFERENCES vehicles(id),
        opened_date TEXT DEFAULT (date('now','localtime')),
        mileage INTEGER,
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now')))""")
    cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)")}
    if "ticket_id" not in cols:
        c.execute("ALTER TABLE jobs ADD COLUMN ticket_id INTEGER REFERENCES tickets(id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_ticket ON jobs(ticket_id)")


def _next_number(c):
    r = c.execute("SELECT MAX(ticket_number) FROM tickets").fetchone()[0]
    return (r or 0) + 1


def current_ticket(c, vehicle_id):
    """The vehicle's ticket for new work, or None (caller opens one)."""
    ensure_ticket_schema(c)
    r = c.execute("""
        SELECT t.id FROM tickets t
        WHERE t.vehicle_id=?
          AND (EXISTS (SELECT 1 FROM jobs j WHERE j.ticket_id=t.id AND j.status IN ('open','active'))
               OR EXISTS (SELECT 1 FROM jobs j WHERE j.ticket_id=t.id
                          AND DATE(j.end_date)=DATE('now','localtime')))
        ORDER BY t.id DESC LIMIT 1""", (vehicle_id,)).fetchone()
    return r[0] if r else None


def open_ticket(c, vehicle_id, opened_date=None, mileage=None):
    ensure_ticket_schema(c)
    n = _next_number(c)
    cur = c.execute("INSERT INTO tickets (ticket_number, vehicle_id, opened_date, mileage) "
                    "VALUES (?, ?, COALESCE(?, date('now','localtime')), ?)", (n, vehicle_id, opened_date, mileage))
    return cur.lastrowid


def attach_job(job_id, new_ticket=False):
    """Put a freshly created job on its vehicle's ticket. Own connection (one per write)."""
    c = conn()
    ensure_ticket_schema(c)
    row = c.execute("SELECT vehicle_id, ticket_id FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row or row["ticket_id"]:
        c.close()
        return row["ticket_id"] if row else None
    tid = None if new_ticket else current_ticket(c, row["vehicle_id"])
    if not tid:
        tid = open_ticket(c, row["vehicle_id"])
    c.execute("UPDATE jobs SET ticket_id=? WHERE id=?", (tid, job_id))
    t = c.execute("SELECT mileage FROM tickets WHERE id=?", (tid,)).fetchone()
    if t and t["mileage"]:
        c.execute("UPDATE jobs SET mileage_at_service=COALESCE(mileage_at_service, ?) WHERE id=?",
                  (t["mileage"], job_id))
    c.commit()
    c.close()
    return tid


def summary(c, tid):
    t = c.execute("""SELECT t.*, v.year, v.make, v.model, v.vin FROM tickets t
                     JOIN vehicles v ON v.id=t.vehicle_id WHERE t.id=?""", (tid,)).fetchone()
    if not t:
        return None
    jobs = c.execute("""SELECT id, job_number, description, status, labor_type, booked_minutes,
                               time_in_minutes, end_date FROM jobs WHERE ticket_id=? ORDER BY id""",
                     (tid,)).fetchall()
    open_jobs = [j for j in jobs if j["status"] in ("open", "active")]
    closed_on = None
    if jobs and not open_jobs:
        closed_on = max((j["end_date"] or "") for j in jobs) or None
    return {
        "ticket": f"T{t['ticket_number']}", "ticket_id": t["id"],
        "vehicle": f"{t['year']} {t['make']} {t['model']}", "vehicle_id": t["vehicle_id"], "vin": t["vin"],
        "status": "open" if open_jobs or not jobs else "closed", "opened": t["opened_date"],
        "closed": closed_on, "mileage": t["mileage"],
        "jobs": [{"job_number": j["job_number"], "job_id": j["id"], "description": j["description"],
                  "status": j["status"], "labor_type": j["labor_type"],
                  "book_hr": round(j["booked_minutes"] / 60, 2) if j["booked_minutes"] else None,
                  "paid_hr": round(j["time_in_minutes"] / 60, 2)
                  if j["status"] == "complete" and j["labor_type"] == "own" and j["time_in_minutes"] else 0}
                 for j in jobs],
        "paid_hr": round(sum((j["time_in_minutes"] or 0) for j in jobs
                             if j["status"] == "complete" and j["labor_type"] == "own") / 60, 2),
        "open_book_hr": round(sum((j["booked_minutes"] or 0) for j in open_jobs) / 60, 2),
    }


def summary_for_job(job_id):
    c = conn()
    ensure_ticket_schema(c)
    r = c.execute("SELECT ticket_id FROM jobs WHERE id=?", (job_id,)).fetchone()
    out = summary(c, r["ticket_id"]) if r and r["ticket_id"] else None
    c.close()
    return out


def resolve_ticket(c, ref):
    """T12 / t12 = ticket number · #256 or id:258 = that job's ticket · vehicle:165 = its current ticket."""
    ensure_ticket_schema(c)
    ref = str(ref).strip()
    if ref[:1] in ("T", "t") and ref[1:].isdigit():
        r = c.execute("SELECT id FROM tickets WHERE ticket_number=?", (int(ref[1:]),)).fetchone()
        if not r:
            fail(f"no ticket {ref.upper()}")
        return r["id"]
    if ref.lower().startswith("vehicle:"):
        vid = ref.split(":", 1)[1]
        if not vid.isdigit():
            fail(f"bad vehicle ref {ref!r}")
        tid = current_ticket(c, int(vid))
        if not tid:
            r = c.execute("SELECT id FROM tickets WHERE vehicle_id=? ORDER BY id DESC LIMIT 1",
                          (int(vid),)).fetchone()
            tid = r["id"] if r else None
        if not tid:
            fail(f"vehicle {vid} has no ticket")
        return tid
    row, _ = resolve_job(c, ref)
    r = c.execute("SELECT ticket_id FROM jobs WHERE id=?", (row["id"],)).fetchone()
    if not r or not r["ticket_id"]:
        fail(f"job #{row['job_number']} is not on a ticket (closed before tickets started {CUTOVER})")
    return r["ticket_id"]


# ------------------------------------------------------------------ commands
def cmd_ticket(args):
    """ticket <T12 | #job | vehicle:N>   — the ticket and every job on it (status, book, paid)."""
    if not args:
        fail("Usage: ticket <T12 | #job | vehicle:N>")
    c = conn()
    emit(summary(c, resolve_ticket(c, args[0])))


def cmd_tickets(args):
    """tickets [--all]   — open tickets (with --all: also closed ones since tickets started)."""
    c = conn()
    ensure_ticket_schema(c)
    out = []
    for (tid,) in c.execute("SELECT id FROM tickets ORDER BY ticket_number").fetchall():
        s = summary(c, tid)
        if s and (s["status"] == "open" or "--all" in args):
            out.append(s)
    emit({"count": len(out), "tickets": out})


def cmd_ticket_mileage(args):
    """ticket-mileage <T12 | #job | vehicle:N> <miles>   — mileage for the visit (also set on the vehicle and the ticket's jobs)."""
    if len(args) < 2 or not args[1].replace(",", "").isdigit():
        fail("Usage: ticket-mileage <T12 | #job | vehicle:N> <miles>")
    miles = int(args[1].replace(",", ""))
    c = conn()
    tid = resolve_ticket(c, args[0])
    t = c.execute("SELECT vehicle_id FROM tickets WHERE id=?", (tid,)).fetchone()
    prev = c.execute("SELECT mileage_in FROM vehicles WHERE id=?", (t["vehicle_id"],)).fetchone()["mileage_in"]
    warn = None
    if prev and miles < prev:
        warn = f"{miles} is lower than the vehicle's recorded {prev} - check the reading"
    c.execute("UPDATE tickets SET mileage=?, updated_at=datetime('now') WHERE id=?", (miles, tid))
    c.execute("UPDATE jobs SET mileage_at_service=? WHERE ticket_id=?", (miles, tid))
    c.execute("UPDATE vehicles SET mileage_in=?, updated_at=datetime('now','localtime') WHERE id=?",
              (miles, t["vehicle_id"]))
    c.commit()
    out = summary(c, tid)
    if warn:
        out["warning"] = warn
    emit(out)


def cmd_ticket_complete(args):
    """ticket-complete <T12 | #job | vehicle:N>   — complete every open job on the ticket at its book time ("the ticket's done")."""
    if not args:
        fail("Usage: ticket-complete <T12 | #job | vehicle:N>")
    c = conn()
    tid = resolve_ticket(c, args[0])
    s = summary(c, tid)
    todo = [j for j in s["jobs"] if j["status"] in ("open", "active")]
    if not todo:
        emit({**s, "note": "nothing open on this ticket"})
        return
    no_book = [j for j in todo if not j["book_hr"]]
    clocks = [j for j in todo if c.execute(
        "SELECT COUNT(*) FROM job_time_entries WHERE job_id=? AND end_time IS NULL AND duration_minutes IS NULL",
        (j["job_id"],)).fetchone()[0]]
    if no_book or clocks:
        fail("ticket not completed - fix these jobs first (nothing was changed)",
             no_book_time=[f"#{j['job_number']} {j['description']}" for j in no_book],
             clock_running=[f"#{j['job_number']} {j['description']}" for j in clocks], ticket=s["ticket"])
    c.close()
    here = os.path.dirname(os.path.abspath(__file__))
    results = []
    for j in todo:
        r = subprocess.run([sys.executable, os.path.join(here, "vehicle_db.py"), "complete",
                            f"#{j['job_number']}", "--book"], capture_output=True, text=True)
        results.append({"job": f"#{j['job_number']} {j['description']}", "ok": r.returncode == 0,
                        **({} if r.returncode == 0 else {"error": (r.stdout or r.stderr)[-300:]})})
    c = conn()
    emit({**summary(c, tid), "completed_now": results})


COMMANDS = {"ticket": cmd_ticket, "tickets": cmd_tickets, "ticket-mileage": cmd_ticket_mileage,
            "ticket-complete": cmd_ticket_complete}
