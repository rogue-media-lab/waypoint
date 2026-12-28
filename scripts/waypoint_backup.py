#!/usr/bin/env python3
"""Waypoint nightly backup.

Uses SQLite's online backup API (safe while the gateway is writing, unlike cp on a
WAL database), verifies the copy, rotates 14 dailies + 8 weeklies (Sunday copies).

Paths come from wp_paths (waypoint_paths.yaml; WAYPOINT_PATHS_CONFIG overrides).
Exit 0 + one-line summary on success; exit 1 + message on any failure so a
no_agent cron run is recorded as failed instead of silently skipped.
"""
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from wp_paths import load_paths_config

KEEP_DAILY = 14
KEEP_WEEKLY = 8


def main():
    paths = load_paths_config()
    src = paths["vehicle_database"]
    root = paths["hermes_data_root"] / "backups"
    daily, weekly = root / "daily", root / "weekly"
    daily.mkdir(parents=True, exist_ok=True)
    weekly.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    stamp = now.strftime("%Y%m%d-%H%M%S")
    dest = daily / f"vehicle_data-{stamp}.db"
    tmp = dest.with_suffix(".tmp")

    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30)
    d = sqlite3.connect(tmp)
    with d:
        s.backup(d)
    s.close()
    ok = d.execute("PRAGMA integrity_check").fetchone()[0]
    n_jobs = d.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    n_veh = d.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0]
    d.close()
    if ok != "ok":
        tmp.unlink(missing_ok=True)
        print(f"BACKUP FAILED: integrity_check returned {ok!r}")
        return 1
    tmp.rename(dest)

    if now.weekday() == 6:  # Sunday
        shutil.copy2(dest, weekly / dest.name)

    for folder, keep in ((daily, KEEP_DAILY), (weekly, KEEP_WEEKLY)):
        files = sorted(folder.glob("vehicle_data-*.db"))
        for old in files[:-keep]:
            old.unlink()

    print(f"backup ok: {dest.name} ({dest.stat().st_size // 1024} KB, {n_veh} vehicles, {n_jobs} jobs)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 — cron must see any failure
        print(f"BACKUP FAILED: {type(e).__name__}: {e}")
        sys.exit(1)
