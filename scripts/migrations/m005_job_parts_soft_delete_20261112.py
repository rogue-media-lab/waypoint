#!/usr/bin/env python3
"""m005 — soft delete for job_parts (2026-11-12).

A part could be added but never removed: a wrong part sat on the job forever, and the
only cure was a raw DELETE, which destroys the record of what had been there.

The `deletions` table this migration creates ALREADY EXISTS in the live database — it
was created by hand during the 2026-11-11 repair and holds that record. The column
names below are copied from it deliberately (entity / row_id / job_id / snapshot /
reason / actor / restored_at). CREATE IF NOT EXISTS against an existing name does
nothing, so a mismatch here would be silent.

Idempotent: safe to re-run. Soft delete only, no hard-delete path.

Usage: m005_job_parts_soft_delete_20261112.py <db_path> [--commit]
Without --commit everything runs in a transaction and is rolled back (dry run).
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


# --- 1. the column -----------------------------------------------------------------
cols = {r[1] for r in c.execute("PRAGMA table_info(job_parts)")}
if not cols:
    raise SystemExit("job_parts does not exist — is this a Waypoint database?")
if "deleted_at" in cols:
    say("job_parts.deleted_at already present — nothing to add")
else:
    c.execute("ALTER TABLE job_parts ADD COLUMN deleted_at TEXT")
    say("added job_parts.deleted_at")

# --- 2. the audit table -------------------------------------------------------------
before = one("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='deletions'")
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
say("deletions table present" + (" (already existed — left untouched)" if before else " (created)"))

# --- 3. assert ----------------------------------------------------------------------
assert "deleted_at" in {r[1] for r in c.execute("PRAGMA table_info(job_parts)")}, \
    "deleted_at missing after ALTER"
have = {r[1] for r in c.execute("PRAGMA table_info(deletions)")}
need = {"entity", "row_id", "job_id", "snapshot", "reason", "actor", "restored_at"}
missing = need - have
assert not missing, (
    f"the deletions table is missing {sorted(missing)} — a table of this name already "
    f"existed with a different shape, and CREATE IF NOT EXISTS did nothing about it. "
    f"Columns present: {sorted(have)}"
)
say(f"columns ok: {sorted(have)}")
say(f"parts: {one('SELECT COUNT(*) FROM job_parts')}, "
    f"soft-deleted: {one('SELECT COUNT(*) FROM job_parts WHERE deleted_at IS NOT NULL')}, "
    f"deletion records: {one('SELECT COUNT(*) FROM deletions')}")

# --- 4. commit or roll back ---------------------------------------------------------
if commit:
    conn.commit()
    say("COMMITTED")
else:
    conn.rollback()
    say("DRY RUN — rolled back. Re-run with --commit to apply.")
