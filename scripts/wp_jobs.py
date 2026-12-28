"""wp_jobs — job-level CLI commands (find, note, time, complete, book, details, part,
procedure, vehicle-note, photo-add).

All of these replace raw `UPDATE ... WHERE id=` recipes that used to live in the skills.
"""
import json
import os
import shutil
from datetime import datetime

from wp_common import (LABOR_TYPES, append_note, conn, db, emit, fail, job_echo, job_row,
                       parse_minutes, record_deletion, resolve_job, restore_deletion,
                       soft_delete_part, split_flags, undone_part)


def photo_dir():
    return str(db()._paths["hermes_data_root"] / "vehicle_photos")


def _warn(warns):
    return {"warnings": warns} if warns else {}


# ---------------------------------------------------------------- job-find
def cmd_job_find(args):
    """job-find <#number | id:N | text>   — text matches description, model, make, VIN, notes"""
    if not args:
        fail("Usage: job-find <#job_number | id:N | text>")
    q = " ".join(args).strip()
    c = conn()
    if q.startswith("#") or q.lower().startswith("id:"):
        row, _ = resolve_job(c, q)
        emit({"matches": [job_echo(row)]})
        return
    like = f"%{q}%"
    rows = c.execute("""SELECT j.id, j.job_number, j.description, j.status, j.start_date,
                               v.year, v.make, v.model
                        FROM jobs j JOIN vehicles v ON v.id=j.vehicle_id
                        WHERE j.description LIKE ? OR v.model LIKE ? OR v.make LIKE ? OR v.vin LIKE ?
                              OR j.notes LIKE ?
                        ORDER BY j.id DESC LIMIT 25""", (like,) * 5).fetchall()
    emit({"query": q, "count": len(rows),
          "matches": [{"job_number": r["job_number"], "job_id": r["id"],
                       "vehicle": f"{r['year']} {r['make']} {r['model']}",
                       "description": r["description"], "status": r["status"],
                       "start_date": r["start_date"]} for r in rows]})


# ---------------------------------------------------------------- job-note
def cmd_job_note(args):
    """job-note <job> <text...>   — APPENDS a line to jobs.notes (never overwrites)"""
    if len(args) < 2:
        fail("Usage: job-note <job> <text...>")
    c = conn()
    row, warns = resolve_job(c, args[0])
    append_note(c, row["id"], " ".join(args[1:]))
    c.commit()
    notes = c.execute("SELECT notes FROM jobs WHERE id=?", (row["id"],)).fetchone()[0]
    n = len(_note_lines(notes))
    emit({**job_echo(row), "notes": notes, "note_n": n,
          "undo_hint": f'job-note-remove <job> {n} "<why>"' if n else None,
          **_warn(warns)})


def _note_lines(notes):
    """The job's notes as a list of lines.

    jobs.notes is appended text, so a line NUMBER is the only handle a note has — there
    is no note id to point at. That is why removal echoes the text it took and records
    it in `deletions`: the number only means anything against the list you just read.
    """
    if not notes:
        return []
    return notes.split("\n")


# ---------------------------------------------------------------- job-notes
def cmd_job_notes(args):
    """job-notes <job>   — list the job's notes, numbered for job-note-remove"""
    if len(args) != 1:
        fail("Usage: job-notes <job>")
    c = conn()
    row, warns = resolve_job(c, args[0])
    lines = _note_lines(row["notes"])
    emit({**job_echo(row),
          "notes": [{"n": i + 1, "text": t} for i, t in enumerate(lines)],
          "count": len(lines), **_warn(warns)})


def cmd_job_note_remove(args):
    """job-note-remove <job> <n> <reason...>   — take one note line off the job"""
    if len(args) < 3:
        fail("Usage: job-note-remove <job> <n> <reason...>   — the reason is required")
    c = conn()
    row, warns = resolve_job(c, args[0])
    try:
        n = int(args[1])
    except ValueError:
        fail(f"{args[1]!r} is not a note number. List them with `job-notes <job>`.")
    lines = _note_lines(row["notes"])
    if not 1 <= n <= len(lines):
        fail(f"job #{row['job_number']} has {len(lines)} note line(s); there is no note {n}. "
             f"List them with `job-notes <job>`.")
    removed = lines.pop(n - 1)
    reason = " ".join(args[2:])
    did = record_deletion(c, "job_notes", row["id"], row["id"],
                          json.dumps({"n": n, "text": removed}), reason)
    c.execute("UPDATE jobs SET notes=? WHERE id=?", ("\n".join(lines) or None, row["id"]))
    c.commit()
    emit({**job_echo(row), "removed": {"n": n, "text": removed}, "deletion_id": did,
          "reason": reason.strip(), "remaining": len(lines),
          "undo": f"job-note-undelete {did}", **_warn(warns)})


def cmd_job_note_undelete(args):
    """job-note-undelete <deletion_id>   — put a removed note back (appends it)"""
    if len(args) != 1:
        fail("Usage: job-note-undelete <deletion_id>   (the id job-note-remove returned)")
    try:
        did = int(args[0])
    except ValueError:
        fail(f"{args[0]!r} is not a deletion id.")
    c = conn()
    d = restore_deletion(c, did, "job_notes")
    text = json.loads(d["snapshot"])["text"]
    # Resolve the job BEFORE committing. This used to run after the commit and index
    # row["job_number"] unguarded, so a deletion whose job had since vanished marked
    # itself restored, committed, and then died with a TypeError — the write succeeded
    # and the reply was a traceback. Check first, while fail() can still roll it back.
    row = c.execute("SELECT * FROM jobs WHERE id=?", (d["row_id"],)).fetchone()
    if not row:
        fail(f"deletion {did} points at job id {d['row_id']}, which no longer exists. "
             f"Nothing was restored.")
    append_note(c, d["row_id"], text)
    c.commit()
    emit({"job_number": row["job_number"], "job_id": row["id"], "restored_note": text,
          "deletion_id": d["id"], "reason_was": d["reason"],
          "note": "appended back at the end — the original position is not preserved."})


# ---------------------------------------------------------------- job-time
def cmd_job_time(args):
    """job-time <job> <minutes|1.5h> [reason...]   — patch time on a COMPLETE job. Never touches end_date."""
    if len(args) < 2:
        fail("Usage: job-time <job> <minutes|1.5h> [reason...]")
    c = conn()
    row, warns = resolve_job(c, args[0])
    if row["status"] != "complete":
        fail(f"job {row['job_number']} is {row['status']}, not complete. A quote goes in `book <job> <hours>`; "
             "actual time is written by `complete`. job-time only corrects closed jobs.", **job_echo(row))
    mins = parse_minutes(args[1])
    if mins <= 0:
        fail("time must be positive. Use `complete --type ...` semantics for no-pay jobs.")
    if mins < 6:
        fail(f"{mins} minutes looks like hours. Write {mins}h for hours or give 6 or more minutes.")
    old = row["time_in_minutes"]
    reason = " ".join(args[2:]) or "correction"
    c.execute("UPDATE jobs SET time_in_minutes=? WHERE id=?", (mins, row["id"]))
    append_note(c, row["id"], f"[{datetime.now():%Y-%m-%d}: time {old} -> {mins} min ({reason})]")
    c.commit()
    emit({**job_echo(row), "time_in_minutes_before": old, "time_in_minutes_after": mins, **_warn(warns)})


# ---------------------------------------------------------------- book
def cmd_book(args):
    """book <job> <hours>   — set/correct the quoted (book) time. Never touches actual time."""
    if len(args) < 2:
        fail("Usage: book <job> <hours>")
    c = conn()
    row, warns = resolve_job(c, args[0])
    try:
        hrs = float(args[1])
    except ValueError:
        fail(f"hours must be a number, got {args[1]!r}")
    if hrs <= 0 or hrs > 100:
        fail(f"{hrs} hours is not a believable quote")
    mins = round(hrs * 60, 1)
    c.execute("UPDATE jobs SET booked_minutes=? WHERE id=?", (mins, row["id"]))
    c.commit()
    emit({**job_echo(row), "booked_minutes": mins, "booked_hours": round(mins / 60, 2), **_warn(warns)})


# ---------------------------------------------------------------- complete
def cmd_complete(args):
    """complete <job> [minutes|1.5h] [--book] [--free [reason]] [--type T] [--reason R] [--actual M] [--force]

    --free = shop policy shortcut for free evaluations (brake/suspension/coolant inspections):
             same as --type no_charge --reason "Free evaluation". Diagnostics are NOT free — give them time.

    Own labor needs time: minutes, --book (use the quoted time), or time already on the job.
    Anything that pays nothing must say why:  --type warranty|outside_shop|no_charge|included_in --reason "..."
    """
    pos, f = split_flags(args, valued=("--type", "--reason", "--actual"), boolean=("--book", "--force", "--free"))
    if not pos:
        fail("Usage: complete <job> [minutes|1.5h] [--book] [--free] "
             "[--type own|warranty|outside_shop|no_charge|included_in] [--reason R] [--actual M]")
    c = conn()
    row, warns = resolve_job(c, pos[0])
    jid = row["id"]
    ltype = "no_charge" if f.get("--free") else (f.get("--type") or row["labor_type"] or "own")
    if ltype not in LABOR_TYPES:
        fail(f"--type must be one of {', '.join(LABOR_TYPES)}")
    if row["status"] == "cancelled":
        fail("job is cancelled; it cannot be completed", **job_echo(row))
    minutes = parse_minutes(pos[1]) if len(pos) > 1 else None
    reason = f.get("--reason") or ("Free evaluation" if f.get("--free") else None)

    open_clock = c.execute("SELECT COUNT(*) FROM job_time_entries WHERE job_id=? AND end_time IS NULL "
                           "AND duration_minutes IS NULL", (jid,)).fetchone()[0]
    if open_clock and not f.get("--force"):
        fail("the clock is still running on this job. Run clock-pause first (or --force).", **job_echo(row))

    already = row["status"] == "complete"
    booked = row["booked_minutes"]
    if booked is None and row["time_in_minutes"] and not already:
        booked = row["time_in_minutes"]        # legacy: pre-booked value sitting in time_in_minutes

    if ltype == "own":
        if minutes is None and f.get("--book"):
            if not booked:
                fail("--book given but this job has no booked time. Use `book <job> <hours>` first.", **job_echo(row))
            minutes = booked
        # Re-completing an already-closed job may reuse its recorded time. An ACTIVE job's
        # time_in_minutes is never trusted: it can only be a stale running total or a quote.
        if minutes is None and already and row["time_in_minutes"] and row["time_in_minutes"] > 0:
            minutes = row["time_in_minutes"]
        if minutes is None:
            hint = db()._match_booked_minutes(row["description"])
            fail("no time to record. Own labor needs minutes, --book, or a non-own --type with --reason.",
                 booked_minutes=booked, rate_card_match={"minutes": hint[0], "service": hint[1]}, **job_echo(row))
        if minutes <= 0:
            fail("time must be positive for own labor", **job_echo(row))
        if minutes < 6 and not f.get("--force"):
            fail(f"{minutes} minutes looks like hours passed as minutes. Use {minutes}h for hours.", **job_echo(row))
        if minutes > 3000 and not f.get("--force"):
            fail(f"{minutes} minutes ({minutes / 60:.1f} hr) is not believable for one job; --force to override.",
                 **job_echo(row))
    else:
        if not reason:
            fail(f"--type {ltype} needs --reason so the record says why this paid nothing.", **job_echo(row))
        if minutes is not None:
            fail(f"--type {ltype} carries no billable time; do not pass minutes.", **job_echo(row))

    if already:
        # A closed job's billed time does not move on a second `complete` —
        # recorded hours feed pay and the weekly report, and a silent rewrite
        # is exactly how a closed repair order drifts. Re-completing is fine
        # when it reuses the recorded time (or a non-own type on a job that
        # never carried any); a DIFFERENT time is a correction and has to go
        # through the correction command — `job-time` records why, `reopen`
        # undoes a wrong completion outright.
        new_time = minutes if ltype == "own" else None
        if new_time != row["time_in_minutes"]:
            fail(f"job #{row['job_number']} is already complete, with "
                 f"{row['time_in_minutes']} minutes recorded. Billed time does not "
                 f"move on a second complete call. Correct it with "
                 f"`job-time <job> <minutes> <reason>`, or `reopen` if the "
                 f"completion itself was wrong.", **job_echo(row))

    sets, vals = ["status='complete'", "labor_type=?"], [ltype]
    if ltype == "own":
        sets.append("time_in_minutes=?")
        vals.append(minutes)
    else:
        sets.append("time_in_minutes=NULL")
    if booked is not None:
        sets.append("booked_minutes=?")
        vals.append(booked)
    if not already:
        if ltype == "outside_shop":
            sets += ["start_date=NULL", "end_date=NULL"]      # honest blank — see skill: Work From Another Shop
        else:
            sets.append("end_date=datetime('now','localtime')")
    c.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", vals + [jid])
    if ltype != "own":
        append_note(c, jid, f"[{ltype.upper().replace('_', ' ')}: {reason}. "
                            "No billable labor - not counted toward hours.]")
    if f.get("--actual"):
        act = parse_minutes(f["--actual"])
        append_note(c, jid, f"[Actual {act} min vs book {booked if booked is not None else 'n/a'} min - "
                            "hours report uses book time.]")
    c.commit()
    after = job_row(c, jid)
    import wp_tickets
    t = wp_tickets.summary_for_job(jid)
    emit({**job_echo(after), "labor_type": ltype, "time_in_minutes": after["time_in_minutes"],
          "booked_minutes": after["booked_minutes"], "end_date": after["end_date"],
          **({"already_complete": True} if already else {}),
          **({"ticket": {"ticket": t["ticket"], "status": t["status"],
                         "still_open": [f"#{j['job_number']} {j['description']}" for j in t["jobs"]
                                        if j["status"] in ("open", "active")]}} if t else {}),
          **_warn(warns)})


# ---------------------------------------------------------------- reopen
def cmd_reopen(args):
    """reopen <job> [reason...]   — put a completed job back to active (wrong completion / thread mix-up)

    Clears end_date and time_in_minutes but KEEPS booked_minutes (the customer quote).
    The revert is written as a note on the job so the correction is on the record.
    """
    if not args:
        fail("Usage: reopen <job> [reason...]")
    c = conn()
    row, warns = resolve_job(c, args[0])
    if row["status"] != "complete":
        fail(f"job #{row['job_number']} is {row['status']}, not complete — nothing to reopen.", **job_echo(row))
    reason = " ".join(args[1:]) or "wrong completion"
    was_time = row["time_in_minutes"]
    was_end = row["end_date"]
    c.execute("UPDATE jobs SET status='active', end_date=NULL, time_in_minutes=NULL WHERE id=?", (row["id"],))
    append_note(c, row["id"],
                f"[{datetime.now():%Y-%m-%d}: reopened from complete ({reason}). "
                f"Cleared time_in_minutes {was_time if was_time is not None else 'n/a'} and "
                f"end_date {was_end if was_end else 'n/a'}. booked_minutes (quote) kept.]")
    c.commit()
    after = job_row(c, row["id"])
    import wp_tickets
    t = wp_tickets.summary_for_job(row["id"])
    emit({**job_echo(after), "reopened": True,
          "cleared_time_in_minutes": was_time, "cleared_end_date": was_end,
          "booked_minutes_kept": after["booked_minutes"],
          "ticket": {"ticket": t["ticket"], "status": t["status"]},
          **_warn(warns)})


# ---------------------------------------------------------------- job-details
def cmd_job_details(args):
    """job-details <job>"""
    if not args:
        fail("Usage: job-details <job>")
    c = conn()
    row, warns = resolve_job(c, args[0])
    d = db().job_details(row["id"])
    out = {"job": dict(d["job"]), "vehicle": dict(d["vehicle"]),
           "parts": [dict(p) for p in d["parts"]],
           "procedures": [dict(p) for p in d["procedures"]],
           "time_entries": [dict(p) for p in d["time_entries"]],
           "ticket": __import__("wp_tickets").summary_for_job(row["id"]), **_warn(warns)}
    emit(out)


# ---------------------------------------------------------------- part
def cmd_part(args):
    """part <job> [--number PN] [--oem OEM] [--qty N] [--cost C] [--notes T] <name...>"""
    pos, f = split_flags(args, valued=("--number", "--qty", "--cost", "--notes", "--oem"))
    if len(pos) < 2:
        fail("Usage: part <job> [--number PN] [--oem OEM] [--qty N] [--cost C] [--notes T] <name...>")
    c = conn()
    row, warns = resolve_job(c, pos[0])
    name = " ".join(pos[1:])
    pid = db().add_job_part(row["id"], name, part_number=f.get("--number"), oem_number=f.get("--oem"),
                            quantity=int(f.get("--qty", 1)),
                            unit_cost=float(f["--cost"]) if "--cost" in f else None, notes=f.get("--notes"))
    r = c.execute("SELECT * FROM job_parts WHERE id=?", (pid,)).fetchone()
    emit({**job_echo(row), "part": dict(r), **_warn(warns)})


# ---------------------------------------------------------------- part-delete
def cmd_part_delete(args):
    """part-delete <part_id> <reason...>   — soft-delete a part. Reversible via part-undelete."""
    if len(args) < 2:
        fail("Usage: part-delete <part_id> <reason...>   — the reason is required; "
             "the audit trail is what explains the removal later.")
    try:
        part_id = int(args[0])
    except ValueError:
        fail(f"part-delete takes a part id (a number), not {args[0]!r}. "
             f"List a job's parts with `job-details <job>` — each part shows its id.")
    c = conn()
    part = c.execute("SELECT * FROM job_parts WHERE id=?", (part_id,)).fetchone()
    if not part:
        fail(f"no part with id {part_id}. List a job's parts with `job-details <job>`.")
    jrow = job_row(c, part["job_id"])
    reason = " ".join(args[1:])
    did = soft_delete_part(c, part_id, reason)
    c.commit()
    emit({**(job_echo(jrow) if jrow else {"job_id": part["job_id"]}),
          "deleted_part": dict(part), "deletion_id": did, "reason": reason,
          "undo": f"part-undelete {did}",
          "note": "soft delete — the row is still in job_parts with deleted_at set, "
                  "and job-details no longer lists it."})


def cmd_part_undelete(args):
    """part-undelete <deletion_id>   — restore a part deleted with part-delete."""
    if len(args) != 1:
        fail("Usage: part-undelete <deletion_id>   (the id part-delete returned)")
    try:
        did = int(args[0])
    except ValueError:
        fail(f"part-undelete takes a deletion id (a number), not {args[0]!r}. "
             f"List them with `part-deletions`.")
    c = conn()
    d, part = undone_part(c, did)
    c.commit()
    emit({"restored_part": dict(part), "deletion_id": d["id"],
          "was_deleted_at": d["created_at"], "reason_was": d["reason"],
          "note": "back on the job; `job-details` lists it again."})


def cmd_part_deletions(args):
    """part-deletions [limit]   — the part-deletion audit trail, newest first"""
    if len(args) > 1:
        fail("Usage: part-deletions [limit]")
    if args and not args[0].isdigit():
        fail(f"{args[0]!r} is not a number. Usage: part-deletions [limit]")
    limit = int(args[0]) if args else 20
    c = conn()
    rows = c.execute("""SELECT id, row_id AS part_id, entity, reason, actor, created_at, restored_at
                          FROM deletions WHERE entity='job_parts'
                         ORDER BY id DESC LIMIT ?""", (limit,)).fetchall()
    emit({"count": len(rows), "deletions": [dict(r) for r in rows]})


# ---------------------------------------------------------------- procedure
def cmd_procedure(args):
    """procedure <job> [--title T] [--step N] <description...>   (step auto-numbers)"""
    pos, f = split_flags(args, valued=("--title", "--step"))
    if len(pos) < 2:
        fail("Usage: procedure <job> [--title T] [--step N] <description...>")
    c = conn()
    row, warns = resolve_job(c, pos[0])
    if "--step" in f:
        step = int(f["--step"])
    else:
        step = c.execute("SELECT COALESCE(MAX(step_number),0)+1 FROM procedures WHERE job_id=?",
                         (row["id"],)).fetchone()[0]
    pid = db().add_procedure(row["id"], step_number=step, title=f.get("--title"), description=" ".join(pos[1:]))
    emit({**job_echo(row), "procedure_id": pid, "step_number": step, "title": f.get("--title"), **_warn(warns)})


# ---------------------------------------------------------------- vehicle-note
def cmd_vehicle_note(args):
    """vehicle-note <vehicle_id> <text...>   — APPENDS a dated paragraph to vehicles.notes"""
    if len(args) < 2 or not args[0].isdigit():
        fail("Usage: vehicle-note <vehicle_id> <text...>")
    c = conn()
    v = c.execute("SELECT id, year, make, model, notes FROM vehicles WHERE id=?", (int(args[0]),)).fetchone()
    if not v:
        fail(f"no vehicle with id {args[0]}")
    line = f"{datetime.now():%Y-%m-%d}: {' '.join(args[1:])}"
    new = line if not (v["notes"] or "").strip() else f"{v['notes']}\n\n{line}"
    c.execute("UPDATE vehicles SET notes=? WHERE id=?", (new, v["id"]))
    c.commit()
    emit({"vehicle_id": v["id"], "vehicle": f"{v['year']} {v['make']} {v['model']}", "appended": line})


def _vnote_lines(notes):
    """A vehicle's notes as dated paragraphs, split on blank lines (\\n\\n).

    cmd_vehicle_note appends one dated paragraph per call, each separated by a blank
    line. A paragraph NUMBER is the only handle one has, so removal mirrors
    job-note-remove: it echoes the text it took and records it in `deletions`.
    """
    if not notes:
        return []
    return [p for p in notes.split("\n\n") if p.strip()]


def cmd_vehicle_note_remove(args):
    """vehicle-note-remove <vehicle_id> <n> <reason...>   — take one dated note paragraph off a vehicle"""
    if len(args) < 3:
        fail("Usage: vehicle-note-remove <vehicle_id> <n> <reason...>   — the reason is required")
    if not args[0].isdigit():
        fail(f"vehicle-note-remove takes a vehicle id (a number), not {args[0]!r}.")
    c = conn()
    v = c.execute("SELECT id, year, make, model, notes FROM vehicles WHERE id=?", (int(args[0]),)).fetchone()
    if not v:
        fail(f"no vehicle with id {args[0]}")
    try:
        n = int(args[1])
    except ValueError:
        fail(f"{args[1]!r} is not a paragraph number.")
    lines = _vnote_lines(v["notes"])
    if not 1 <= n <= len(lines):
        fail(f"vehicle {v['id']} has {len(lines)} note paragraph(s); there is no paragraph {n}.")
    removed = lines.pop(n - 1)
    reason = " ".join(args[2:])
    did = record_deletion(c, "vehicle_notes", v["id"], v["id"],
                          json.dumps({"n": n, "text": removed}), reason)
    c.execute("UPDATE vehicles SET notes=? WHERE id=?", ("\n\n".join(lines) or None, v["id"]))
    c.commit()
    emit({"vehicle_id": v["id"], "vehicle": f"{v['year']} {v['make']} {v['model']}",
          "removed": {"n": n, "text": removed}, "deletion_id": did, "reason": reason,
          "remaining": len(lines), "undo": f"vehicle-note-undelete {did}"})


def cmd_vehicle_note_undelete(args):
    """vehicle-note-undelete <deletion_id>   — put a removed vehicle note back (appends it)"""
    if len(args) != 1:
        fail("Usage: vehicle-note-undelete <deletion_id>   (the id vehicle-note-remove returned)")
    try:
        did = int(args[0])
    except ValueError:
        fail(f"{args[0]!r} is not a deletion id.")
    c = conn()
    d = restore_deletion(c, did, "vehicle_notes")
    text = json.loads(d["snapshot"])["text"]
    v = c.execute("SELECT id, year, make, model, notes FROM vehicles WHERE id=?", (d["row_id"],)).fetchone()
    if not v:
        fail(f"deletion {did} points at vehicle id {d['row_id']}, which no longer exists. Nothing was restored.")
    cur = v["notes"] or ""
    new = text if not cur.strip() else f"{cur.rstrip()}\n\n{text}"
    c.execute("UPDATE vehicles SET notes=? WHERE id=?", (new, v["id"]))
    c.commit()
    emit({"vehicle_id": v["id"], "vehicle": f"{v['year']} {v['make']} {v['model']}",
          "restored_note": text, "deletion_id": d["id"], "reason_was": d["reason"],
          "note": "appended back at the end — the original position is not preserved."})


# ---------------------------------------------------------------- photo-add
def cmd_photo_add(args):
    """photo-add <job|vehicle|damage|parts|inventory> <ref> <source_file> <slug> [description...]

    Copies the file out of any cache into <data>/vehicle_photos/<YYYYMMDD_HHMMSS>_<slug>.<ext>
    and registers THAT path. For type `job` <ref> is a job ref (#number / id:N); otherwise a vehicle id.
    """
    if len(args) < 4:
        fail("Usage: photo-add <job|vehicle|damage|parts|inventory> <ref> <source_file> <slug> [description...]")
    ptype, ref, src, slug = args[:4]
    desc = " ".join(args[4:]) or None
    if ptype not in ("job", "vehicle", "damage", "parts", "inventory"):
        fail("type must be job|vehicle|damage|parts|inventory")
    src = os.path.expanduser(src)
    if not os.path.isfile(src) or os.path.getsize(src) == 0:
        fail(f"source file missing or empty: {src}")
    c = conn()
    if ptype == "job":
        row, warns = resolve_job(c, ref)
        ref_id, echo = row["id"], job_echo(row)
    else:
        if not ref.isdigit() or not c.execute("SELECT 1 FROM vehicles WHERE id=?", (int(ref),)).fetchone():
            fail(f"no vehicle with id {ref}")
        ref_id, echo, warns = int(ref), {"vehicle_id": int(ref)}, []
    ext = os.path.splitext(src)[1].lower() or ".jpeg"
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in slug)[:60]
    dest_dir = photo_dir()
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"{datetime.now():%Y%m%d_%H%M%S}_{safe}{ext}")
    shutil.copy2(src, dest)
    if not os.path.isfile(dest) or os.path.getsize(dest) != os.path.getsize(src):
        fail("copy failed verification")
    pid = db().add_photo(ptype, ref_id, dest, desc)
    emit({**echo, "photo_id": pid, "photo_type": ptype, "file_path": dest, "description": desc, **_warn(warns)})


COMMANDS = {
    "job-find": cmd_job_find, "job-note": cmd_job_note, "job-notes": cmd_job_notes,
    "job-note-remove": cmd_job_note_remove, "job-note-undelete": cmd_job_note_undelete,
    "job-time": cmd_job_time,
    "book": cmd_book, "complete": cmd_complete, "reopen": cmd_reopen, "job-details": cmd_job_details,
    "part": cmd_part, "part-delete": cmd_part_delete, "part-undelete": cmd_part_undelete,
    "part-deletions": cmd_part_deletions, "procedure": cmd_procedure, "vehicle-note": cmd_vehicle_note,
    "vehicle-note-remove": cmd_vehicle_note_remove, "vehicle-note-undelete": cmd_vehicle_note_undelete,
    "photo-add": cmd_photo_add,
}
