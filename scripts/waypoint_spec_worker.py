#!/usr/bin/env python3
"""Cron wrapper: drain the spec research queue (spec_jobs) with waypoint_batch_specs.

Vehicle creation queues a spec job (find_or_create hook). Until 2026-11-11 nothing ran
the worker, so every queued job sat pending — that is why the 2019 Ram 2500 6.4 came
in for an oil change with no spec on file. This runs the deterministic AMSOIL batch
(no LLM) a few jobs at a time.

no_agent cron semantics: empty stdout = nothing sent. Speaks only when it wrote a spec
or parked a job for review, one short message to the configured delivery target.
"""
import json
import os
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from wp_paths import DB_PATH  # noqa: E402

LOG = os.path.join(os.path.dirname(HERE), "cache", "amsoil", "spec_worker_last.json")
LIMIT = 5


def main():
    c = sqlite3.connect(str(DB_PATH))
    pending = c.execute("SELECT COUNT(*) FROM spec_jobs WHERE status='pending'").fetchone()[0]
    c.close()
    if not pending:
        return
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "waypoint_batch_specs.py"),
                        "--limit", str(LIMIT), "--log", LOG],
                       capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        print(f"⚠️ **Waypoint spec worker** failed (rc {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
        return
    try:
        d = json.load(open(LOG))
    except Exception as e:
        print(f"⚠️ **Waypoint spec worker** ran but the log is unreadable: {e}")
        return
    lines = []
    for x in d.get("results", []):
        f = x.get("fields") or {}
        if x.get("spec_id"):
            lines.append(f"• {x['cfg']}: {f.get('oil_viscosity') or '?'}, "
                         f"{f.get('oil_capacity_quarts') or '?'} qt, filter {f.get('oil_filter_part') or '?'} "
                         f"(spec #{x['spec_id']}, single_source)")
        elif x.get("status") not in ("dry-ok",):
            lines.append(f"• {x['cfg']}: needs review ({x.get('status')}"
                         + (f": {', '.join(x['candidates'])}" if x.get("candidates") else "") + ")")
    if lines:
        print("🔧 **Waypoint spec worker**\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
