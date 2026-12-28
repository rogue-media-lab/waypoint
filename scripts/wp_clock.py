"""wp_clock — live job clock on job_time_entries.

Segment model (one row per worked span):
    open segment   end_time NULL, duration_minutes NULL     (at most ONE open row, system-wide)
    closed segment end_time set,  duration_minutes = minutes worked
    marker         end_time = start_time, duration_minutes = 0   (checkpoint, never "running")

Rules enforced here instead of in prose:
  * never start a second open segment (the error names the job that has the clock);
  * pause/stop closes ONE row by its id — never by predicate;
  * resume opens a NEW row, never reopens an old one;
  * switching jobs = close the open row, open a new one — never a job_id UPDATE;
  * banked time = SUM(duration_minutes) of closed segments; live time counts from the
    current segment's start only, so breaks are never counted.
Start/resume only happen on an explicit command — nothing here starts a clock on its own.
"""
from datetime import datetime, timedelta

from wp_common import conn, db, emit, fail, job_echo, now_local, resolve_job, split_flags

FMT = "%Y-%m-%d %H:%M:%S"


def _open_rows(c, job_id=None):
    sql = "SELECT * FROM job_time_entries WHERE end_time IS NULL AND duration_minutes IS NULL"
    args = ()
    if job_id is not None:
        sql += " AND job_id=?"
        args = (job_id,)
    return c.execute(sql + " ORDER BY id", args).fetchall()


def _banked(c, job_id):
    return round(c.execute("SELECT COALESCE(SUM(duration_minutes),0) FROM job_time_entries "
                           "WHERE job_id=? AND duration_minutes>0", (job_id,)).fetchone()[0], 1)


def _live(row):
    return round((datetime.now() - datetime.strptime(row["start_time"], FMT)).total_seconds() / 60, 1)


def _require_workable(row):
    if row["status"] not in ("open", "active"):
        fail(f"job {row['job_number']} is {row['status']}; the clock only runs on open/active jobs.", **job_echo(row))


def _status(c, row):
    opens = _open_rows(c, row["id"])
    return {**job_echo(row), "banked_minutes": _banked(c, row["id"]),
            "live_minutes": _live(opens[0]) if opens else 0,
            "clock_running": bool(opens), "open_rows": len(opens),
            "booked_minutes": row["booked_minutes"],
            "note": "banked = closed segments; live = current segment only; breaks excluded."}


def _close(c, row_entry, note):
    now = now_local()
    mins = round((datetime.strptime(now, FMT) - datetime.strptime(row_entry["start_time"], FMT)).total_seconds() / 60, 1)
    c.execute("UPDATE job_time_entries SET end_time=?, duration_minutes=?, notes=? WHERE id=?",
              (now, mins, note, row_entry["id"]))
    return mins


def _open(c, row, task):
    n = c.execute("SELECT COUNT(*) FROM job_time_entries WHERE job_id=? AND duration_minutes>0",
                  (row["id"],)).fetchone()[0] + 1
    label = f"Segment {n}: {task}" if task else f"Segment {n}"
    c.execute("INSERT INTO job_time_entries (job_id, technician, task_description, start_time, notes) "
              "VALUES (?,?,?,?,?)", (row["id"], "Mason", label, now_local(), "Clock started from Discord."))
    return label


def cmd_clock_start(args):
    """clock-start <job> [task...] [--add-minutes N]   (also used to resume)"""
    pos, f = split_flags(args, valued=("--add-minutes",))
    if not pos:
        fail("Usage: clock-start <job> [task...] [--add-minutes N]")
    c = conn()
    row, warns = resolve_job(c, pos[0])
    _require_workable(row)
    running = _open_rows(c)
    if running:
        other = c.execute("SELECT job_number FROM jobs WHERE id=?", (running[0]["job_id"],)).fetchone()[0]
        fail(f"a clock is already running (job #{other}, entry {running[0]['id']}). "
             "clock-pause it first, or use clock-switch.", running_job_number=other)
    credited = None
    if "--add-minutes" in f:
        add = float(f["--add-minutes"])
        if add <= 0 or add > 600:
            fail("--add-minutes must be between 0 and 600")
        end = datetime.now()
        start = end - timedelta(minutes=add)
        c.execute("INSERT INTO job_time_entries (job_id, technician, task_description, start_time, end_time, "
                  "duration_minutes, notes) VALUES (?,?,?,?,?,?,?)",
                  (row["id"], "Mason", f"Credited off-clock work ({add:g} min)", start.strftime(FMT),
                   end.strftime(FMT), add, "Backfilled at tech request."))
        credited = add
    label = _open(c, row, " ".join(pos[1:]))
    c.commit()
    emit({**_status(c, row), "segment": label, **({"credited_minutes": credited} if credited else {})})


def cmd_clock_pause(args):
    """clock-pause <job> [reason...]   (closes the one open segment by id)"""
    if not args:
        fail("Usage: clock-pause <job> [reason...]")
    c = conn()
    row, warns = resolve_job(c, args[0])
    opens = _open_rows(c, row["id"])
    if not opens:
        fail("no running segment on this job.", **job_echo(row))
    if len(opens) > 1:
        fail("more than one open row on this job — refusing to guess. Run `doctor` and close each by id.",
             open_entry_ids=[r["id"] for r in opens], **job_echo(row))
    reason = " ".join(args[1:]) or "pause"
    mins = _close(c, opens[0], f"PAUSED - {reason}")
    c.commit()
    emit({**_status(c, row), "closed_entry": opens[0]["id"], "segment_minutes": mins})


def cmd_clock_switch(args):
    """clock-switch <to_job> [task...]   (closes whatever is running, opens the new job)"""
    if not args:
        fail("Usage: clock-switch <to_job> [task...]")
    c = conn()
    row, warns = resolve_job(c, args[0])
    _require_workable(row)
    running = _open_rows(c)
    if len(running) > 1:
        fail("more than one open row system-wide — run `doctor`.", open_entry_ids=[r["id"] for r in running])
    closed = None
    if running:
        closed = {"entry": running[0]["id"], "job_id": running[0]["job_id"],
                  "minutes": _close(c, running[0], "PAUSED - switched jobs")}
    label = _open(c, row, " ".join(args[1:]))
    c.commit()
    emit({**_status(c, row), "segment": label, "closed": closed})


def cmd_clock_mark(args):
    """clock-mark <job> <text...>   (zero-duration checkpoint + a stamped procedures line)"""
    if len(args) < 2:
        fail("Usage: clock-mark <job> <text...>")
    c = conn()
    row, warns = resolve_job(c, args[0])
    _require_workable(row)
    text = " ".join(args[1:])
    now = now_local()
    c.execute("INSERT INTO job_time_entries (job_id, technician, task_description, start_time, end_time, "
              "duration_minutes, notes) VALUES (?,?,?,?,?,0,?)",
              (row["id"], "Mason", f"Checkpoint: {text}", now, now, "Marker only - not a timed segment."))
    step = c.execute("SELECT COALESCE(MAX(step_number),0)+1 FROM procedures WHERE job_id=?", (row["id"],)).fetchone()[0]
    c.execute("INSERT INTO procedures (job_id, step_number, description) VALUES (?,?,?)",
              (row["id"], step, f"{text}. {now[11:16]}"))   # same connection: one transaction, no lock fight
    c.commit()
    emit({**_status(c, row), "marked": text, "stamp": now[11:16]})


def cmd_clock_status(args):
    """clock-status [job]   (no job = whatever is running right now)"""
    c = conn()
    if args:
        row, warns = resolve_job(c, args[0])
        emit(_status(c, row))
        return
    running = _open_rows(c)
    out = []
    for r in running:
        row, _ = resolve_job(c, f"id:{r['job_id']}")
        out.append(_status(c, row))
    emit({"running": out, "count": len(out)})


COMMANDS = {
    "clock-start": cmd_clock_start, "clock-resume": cmd_clock_start,
    "clock-pause": cmd_clock_pause, "clock-stop": cmd_clock_pause,
    "clock-switch": cmd_clock_switch, "clock-mark": cmd_clock_mark, "clock-status": cmd_clock_status,
}
