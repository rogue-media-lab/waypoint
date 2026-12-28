"""wp_common — shared helpers for the Waypoint CLI extension modules.

The extension modules (wp_jobs, wp_clock, wp_doctor) sit beside vehicle_db.py and are
dispatched from vehicle_db.main(). They never open the DB on their own: everything goes
through vehicle_db.get_connection(), so WAYPOINT_PATHS_CONFIG redirects the whole CLI
(tests run against a scratch copy that way).

Job reference grammar — the fix for the id-vs-job_number trap:
    #219     job_number 219   (what is written on the ticket and printed in reports)
    id:239   database primary key
    239      bare number -> treated as the database id, but ONLY when no job_number
             collides with it. When the two readings disagree the call is refused and
             both jobs are named; nothing is written.
The two sequences overlap (job #256 is database id 258, job #258 is id 260), so a bare
number is genuinely ambiguous, and resolving it by guessing put a part and a note on
another car's closed repair order on 2026-11-11. The warning used to arrive with the
write, which is too late to be a guardrail.
Every write echoes the resolved job (number, id, vehicle, description, status) so a
wrong-record write is visible in the very reply that made it.
"""
import json
import re
import sys
from datetime import datetime
from typing import NoReturn

LABOR_TYPES = ("own", "warranty", "outside_shop", "no_charge", "included_in")

_MAKE_ALIASES = {
    "FORD TRUCK": "FORD", "CHEVY": "CHEVROLET", "VW": "VOLKSWAGEN",
    "MERCEDES": "MERCEDES-BENZ", "MERCEDES BENZ": "MERCEDES-BENZ", "BENZ": "MERCEDES-BENZ",
    "LAND-ROVER": "LAND ROVER",
}


def normalize_make(make):
    """Canonical make = UPPERCASE (what the NHTSA decode returns and what the spec tables use)."""
    if make is None:
        return None
    m = re.sub(r"\s+", " ", str(make).strip()).upper()
    return _MAKE_ALIASES.get(m, m)


def db():
    import vehicle_db
    return vehicle_db


def conn():
    c = db().get_connection()
    ensure_labor_type_column(c)
    ensure_soft_delete_schema(c)
    return c


def emit(obj):
    print(json.dumps(obj, indent=2, default=str))


def fail(msg, code=1, **extra) -> NoReturn:
    """Refuse and stop. Annotated NoReturn so callers can rely on it: nearly every
    guard in this CLI reads `if bad: fail(...)`, and without the annotation a type
    checker cannot see that the code after the guard is reached only when the
    condition held."""
    print(json.dumps({"error": msg, **extra}, indent=2, default=str))
    sys.exit(code)


def now_local():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_labor_type_column(c):
    cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)")}
    if "labor_type" not in cols:
        c.execute("ALTER TABLE jobs ADD COLUMN labor_type TEXT NOT NULL DEFAULT 'own' "
                  "CHECK(labor_type IN ('own','warranty','outside_shop','no_charge','included_in'))")
        c.commit()


def ensure_soft_delete_schema(c):
    """Idempotent: job_parts.deleted_at plus the `deletions` audit table.

    The column names here match the table that ALREADY EXISTS in the live database —
    entity / row_id / job_id / snapshot / reason / actor / restored_at / created_at.
    Do not "tidy" them: the live table holds the 2026-11-11 repair record, and
    `CREATE TABLE IF NOT EXISTS` against a name that is already taken silently does
    nothing, leaving code that reads the wrong columns.

    Soft delete only. There is no hard-delete path and no flag to enable one — a
    guardrail that can be switched off is not a guardrail. A delete requires a reason,
    and the row is snapshotted so `part-undelete` can restore it.
    """
    cols = {r[1] for r in c.execute("PRAGMA table_info(job_parts)")}
    if cols and "deleted_at" not in cols:
        c.execute("ALTER TABLE job_parts ADD COLUMN deleted_at TEXT")
    c.execute("""CREATE TABLE IF NOT EXISTS deletions (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    entity      TEXT NOT NULL,
                    row_id      INTEGER NOT NULL,
                    job_id      INTEGER,
                    snapshot    TEXT NOT NULL,
                    reason      TEXT,
                    actor       TEXT,
                    restored_at TEXT,
                    created_at  TEXT DEFAULT (datetime('now', 'localtime'))
                 )""")
    c.commit()


def actor_label():
    """Who asked. The CLI has no user table; the caller can pass WAYPOINT_ACTOR."""
    import os
    return os.environ.get("WAYPOINT_ACTOR") or "cli"


def record_deletion(c, entity, row_id, job_id, snapshot, reason):
    """Write one row into `deletions` and return its id. Caller commits.

    The single door for removals. `entity` names what was removed ('job_parts',
    'job_notes'), `snapshot` is the JSON that makes restore possible, and the reason is
    mandatory — an audit row without a why explains nothing later.
    """
    reason = (reason or "").strip()
    if not reason:
        fail("a reason is required — say why, so the audit trail explains it later.")
    c.execute("""INSERT INTO deletions (entity, row_id, job_id, snapshot, reason, actor)
                 VALUES (?, ?, ?, ?, ?, ?)""",
              (entity, row_id, job_id, snapshot, reason, actor_label()))
    return c.execute("SELECT last_insert_rowid()").fetchone()[0]


def restore_deletion(c, deletion_id, entity):
    """Mark a deletion restored and return its row. Caller commits.

    Refuses a second restore: the row is the only record of what was removed, so
    restoring it twice would silently double whatever it describes.
    """
    d = c.execute("SELECT * FROM deletions WHERE id=?", (deletion_id,)).fetchone()
    if not d:
        fail(f"no deletion with id {deletion_id}. List them with `part-deletions`.")
    if d["entity"] != entity:
        fail(f"deletion {deletion_id} is for {d['entity']!r}, not {entity!r}.")
    if d["restored_at"]:
        fail(f"deletion {deletion_id} was already restored at {d['restored_at']}.")
    c.execute("UPDATE deletions SET restored_at=? WHERE id=?", (now_local(), deletion_id))
    return d


def soft_delete_part(c, part_id, reason):
    """Soft-delete one job_parts row, recording it in `deletions`. Caller commits.

    No override, no purge: if a part was wrong, take it off the job and add the right
    one. The snapshot keeps the original for `part-undelete`.

    The reason is validated BEFORE anything is mutated. It used to be checked inside
    record_deletion(), i.e. after the UPDATE — harmless in the CLI only because fail()
    exits and the transaction rolls back, but one reused connection away from leaving a
    part marked deleted with no audit row.
    """
    reason = (reason or "").strip()
    if not reason:
        fail("a reason is required to delete a part — say why, so the audit trail "
             "explains the removal later.")
    row = c.execute("SELECT * FROM job_parts WHERE id=?", (part_id,)).fetchone()
    if not row:
        fail(f"no part with id {part_id}.")
    if "deleted_at" in row.keys() and row["deleted_at"]:
        fail(f"part {part_id} is already deleted (deleted_at {row['deleted_at']}). "
             f"Restore it with part-undelete and its deletion id.")
    c.execute("UPDATE job_parts SET deleted_at=? WHERE id=?", (now_local(), part_id))
    return record_deletion(c, "job_parts", part_id, row["job_id"],
                           json.dumps(dict(row), default=str), reason)


def undone_part(c, deletion_id):
    """Restore a soft-deleted part. Returns (deletion_row, part_row). Caller commits."""
    d = restore_deletion(c, deletion_id, "job_parts")
    c.execute("UPDATE job_parts SET deleted_at=NULL WHERE id=?", (d["row_id"],))
    return d, c.execute("SELECT * FROM job_parts WHERE id=?", (d["row_id"],)).fetchone()


def parse_minutes(text):
    """'90' -> 90.0 minutes; '1.5h' -> 90.0 minutes."""
    t = str(text).strip().lower()
    try:
        if t.endswith("h"):
            return round(float(t[:-1]) * 60, 1)
        return float(t)
    except ValueError:
        fail(f"cannot read time {text!r} — use minutes (90) or hours with an h (1.5h)")


def job_row(c, jid):
    return c.execute("""SELECT j.*, v.year AS v_year, v.make AS v_make, v.model AS v_model, v.vin AS v_vin
                        FROM jobs j JOIN vehicles v ON v.id=j.vehicle_id WHERE j.id=?""", (jid,)).fetchone()


def resolve_job(c, ref):
    """Return (row, warnings). Exits 1 with a clear error when nothing matches."""
    ref = str(ref).strip()
    warnings = []
    if ref.startswith("#"):
        num = ref[1:].strip()
        r = c.execute("SELECT id FROM jobs WHERE job_number=?", (num,)).fetchone()
        if not r:
            fail(f"no job with job_number {num} (ref {ref!r}). Use job-find to search.")
        row = job_row(c, r["id"])
    elif ref.lower().startswith("id:"):
        try:
            jid = int(ref[3:])
        except ValueError:
            fail(f"bad job ref {ref!r} — use #<job_number> or id:<database id>")
        row = job_row(c, jid)
        if not row:
            fail(f"no job with database id {jid}. Use job-find to search.")
    elif ref.isdigit():
        # A bare number is two references at once: job_number and database id.
        # Accept it ONLY when both readings land on the same job. When they disagree,
        # refuse and name both, because on 2026-11-11 a bare 258 resolved to id 258
        # (job #256, a closed 2019 RAM 2500) instead of job #258 (a 2019 Mazda CX-9),
        # and a part and a note were written onto the wrong car's repair order. The
        # resolved-job echo arrived with the write, which is too late to prevent it.
        by_id = job_row(c, int(ref))
        num = c.execute("SELECT id FROM jobs WHERE job_number=?", (ref,)).fetchone()
        by_num = job_row(c, num["id"]) if num else None

        if by_id is not None and by_num is not None and by_id["id"] != by_num["id"]:
            fail(
                f"ambiguous job reference {ref!r} — it is two different jobs. "
                f"As a job number it is #{ref}: {by_num['v_year']} {by_num['v_make']} {by_num['v_model']}, "
                f"{by_num['description']!r}, status {by_num['status']}, job id {by_num['id']}. "
                f"As a database id it is job #{by_id['job_number']}: {by_id['v_year']} {by_id['v_make']} "
                f"{by_id['v_model']}, {by_id['description']!r}, status {by_id['status']}. "
                f"Write #{ref} for the job number, or id:{ref} for the database id — nothing was written.",
                ambiguous=True, ref=ref,
                as_job_number=job_echo(by_num), as_database_id=job_echo(by_id),
            )

        if by_id is None and by_num is None:
            fail(f"no job matches {ref}, as a job number or as a database id. Use job-find to search.")

        if by_id is None:
            # Contract says a bare number means the database id. Do not silently
            # reinterpret it as a job number — name the job that does exist.
            fail(f"no job with database id {ref}. A job #{ref} does exist: "
                 f"{by_num['v_year']} {by_num['v_make']} {by_num['v_model']}, {by_num['description']!r}. "
                 f"Write it as #{ref} to select it.")

        row = by_id
        if by_num is None:
            # Unambiguous here (nothing claims this number as a job_number), but say
            # which spelling to use so the next call is explicit.
            warnings.append(f"bare number {ref} was treated as DATABASE ID (job #{row['job_number']}). "
                            f"Write id:{ref} to be explicit, or #{row['job_number']} for the ticket number.")
    else:
        fail(f"bad job ref {ref!r} — use #<job_number>, id:<database id>")
    return row, warnings


def job_echo(row):
    return {
        "job_number": row["job_number"], "job_id": row["id"],
        "vehicle": f"{row['v_year']} {row['v_make']} {row['v_model']}",
        "description": row["description"], "status": row["status"],
    }


def append_note(c, jid, text):
    c.execute("""UPDATE jobs SET notes = CASE WHEN COALESCE(notes,'')='' THEN ? ELSE notes || char(10) || ? END
                 WHERE id=?""", (text, text, jid))


def split_flags(args, valued=(), boolean=()):
    """Pull --flag value / --flag out of an arg list. Returns (positional, flags)."""
    flags, rest, i = {}, [], 0
    while i < len(args):
        a = args[i]
        if a in valued:
            if i + 1 >= len(args):
                fail(f"{a} needs a value")
            flags[a] = args[i + 1]
            i += 2
        elif a in boolean:
            flags[a] = True
            i += 1
        else:
            rest.append(a)
            i += 1
    return rest, flags
