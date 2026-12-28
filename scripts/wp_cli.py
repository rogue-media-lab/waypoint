"""wp_cli — command registry and help for the Waypoint CLI extension modules.

vehicle_db.main() asks `handles(command)` first; anything registered here wins over the
legacy if/elif chain. Registered commands always: print JSON, exit 0 on success, exit 1 on
a refused/invalid request. Unknown commands (including the -h/--help flags — this is a
positional-only CLI, `help` is the usage screen) exit 1 from main()'s else branch.
"""
import sys

import wp_clock
import wp_doctor
import wp_filters
import wp_jobs
import wp_tickets
from wp_common import emit

REGISTRY = {}
for mod in (wp_jobs, wp_clock, wp_doctor, wp_filters, wp_tickets):
    REGISTRY.update(mod.COMMANDS)

# `help` is the usage screen. --help and -h are deliberately NOT handled: the
# CLI is positional-only and the skills that shell out never pass flags they
# did not read about here — an unrecognized token is an unknown command and
# must fail with exit 1, not turn into a usage dump the caller cannot parse.
HELP_TOPICS = ("help",)

LEGACY = {
    "vehicles": ["find-or-create <vin|NULL> <year> <make> <model> [trim] [engine] [trans] [plate] [state]",
                 "decode-vin <vin>", "vehicle-set <vehicle_id> key=value ...", "plate-set <vehicle_id> <plate> [state]",
                 "vehicle-report ..."],
    "jobs": ["job <vehicle_id> <description> [--booked <hours>] [--new-ticket]   (creates an ACTIVE job on the "
             "vehicle's open ticket - one ticket per visit; see `ticket`, `tickets`, `ticket-complete`)",
             "active-jobs", "recent-jobs", "stats", "weekly"],
    "labor": ["labor-lookup <service> [make model year [generation]]",
              "labor-add <service> <hours> [category] [make] [model] [year_start] [year_end] [generation]",
              "labor-update <id> <service> <hours>", "labor-list [make model year]"],
    "payment": ["payment-set <job_id> <paid|loaned|na> [YYYY-MM-DD]", "payment-vehicle ...", "payment-report [from] [to]"],
    "specs": ["spec-lookup <year> <make> <model> [trim|-] [engine]   (engine matches on displacement; "
              "several engines on file + no engine given = ambiguous_engine, never a guess)", "fluid-lookup <year> <make> <model> [trans]",
              "torque-lookup <component_code> [type]", "torque-add ...", "spec-add ...", "dtc-def/dtc-log/dtc-lookup ..."],
}


def handles(command):
    return command in REGISTRY or command in HELP_TOPICS


def run(command, args):
    if command in HELP_TOPICS:
        emit(help_text())
        return
    REGISTRY[command](args)


def help_text():
    docs = {}
    for name, fn in sorted(REGISTRY.items()):
        docs[name] = (fn.__doc__ or "").strip().splitlines()[0] if fn.__doc__ else ""
    return {
        "usage": "vehicle_db.py <command> [args...]   (all output is JSON; exit 0 ok, 1 refused or unknown command)",
        "job_reference": "Anywhere a <job> is taken: #219 = job_number (ticket number), id:239 = database id. "
                         "A bare number is refused when it names two different jobs — most numbers here do — "
                         "and the refusal prints both. A bare number that names only one job is accepted and "
                         "the reply says which spelling to use next time. Nothing is written on a refusal.",
        "new_commands": docs,
        "legacy_commands": LEGACY,
        "labor_types": "own | warranty | outside_shop | no_charge | included_in  "
                       "(complete --type X --reason '...' for anything that pays nothing)",
    }
