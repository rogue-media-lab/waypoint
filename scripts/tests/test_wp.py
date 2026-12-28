"""Smoke tests for the Waypoint CLI. Every test runs against a scratch COPY of the live DB.

    python3 -m unittest discover -s ~/.hermes/profiles/waypoint/scripts/tests -v
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
LIVE_CFG = Path(os.path.expanduser("~/.hermes/data/waypoint_paths.yaml"))


class WP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import yaml
        cls.tmp = Path(tempfile.mkdtemp(prefix="wp_test_"))
        live = Path(yaml.safe_load(open(LIVE_CFG))["paths"]["vehicle_database"]).expanduser()
        src = sqlite3.connect(f"file:{live}?mode=ro", uri=True)
        cls.db = cls.tmp / "t.db"
        dst = sqlite3.connect(cls.db)
        src.backup(dst)
        src.close(); dst.close()
        cfg = yaml.safe_load(open(LIVE_CFG))
        cfg["paths"]["vehicle_database"] = str(cls.db)
        cfg["paths"]["hermes_data_root"] = str(cls.tmp / "data")
        (cls.tmp / "data" / "backups" / "daily").mkdir(parents=True)
        cls.cfg = cls.tmp / "paths.yaml"
        yaml.safe_dump(cfg, open(cls.cfg, "w"))
        # apply the migrations the live DB has had
        for m in sorted((SCRIPTS / "migrations").glob("m00[2345]_*.py")):
            subprocess.run([sys.executable, str(m), str(cls.db), "--commit"], capture_output=True, check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_cli(self, *args, expect=0):
        env = {**os.environ, "WAYPOINT_PATHS_CONFIG": str(self.cfg)}
        r = subprocess.run([sys.executable, str(SCRIPTS / "vehicle_db.py"), *map(str, args)],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, expect, f"{args}: rc={r.returncode}\n{r.stdout}\n{r.stderr}")
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            self.fail(f"non-JSON output for {args}: {r.stdout!r} {r.stderr!r}")

    def sql(self, q, *a):
        c = sqlite3.connect(self.db); c.row_factory = sqlite3.Row
        try:
            return c.execute(q, a).fetchall()
        finally:
            c.close()

    def fresh_vehicle(self):
        """Create a vehicle for this test, so no real work can disturb it.

        The earlier tests picked a vehicle by id and assumed it had no history. The live
        database is a working shop, so that assumption rots: vehicle 166 was a clean
        fixture when `test_ticket_complete_and_derived_close` was written, then it picked
        up an open job, and a test that expected two jobs on the ticket counted three and
        failed with paid_hr 1.6 instead of 1.2. Neither number was wrong — the fixture was.
        `find-or-create` with a NULL VIN never dedups, so this is always a new row.
        """
        before = self.sql("SELECT COALESCE(MAX(id), 0) AS m FROM vehicles")[0]["m"]
        self.run_cli("find-or-create", "NULL", "1999", "TESTMAKE", "FRESH", "VINLESS")
        after = self.sql("SELECT COALESCE(MAX(id), 0) AS m FROM vehicles")[0]["m"]
        self.assertGreater(after, before, "fresh_vehicle did not create a vehicle")
        return after

    def new_job(self, desc="Test service", booked=None):
        vid = self.sql("SELECT id FROM vehicles ORDER BY id LIMIT 1")[0]["id"]
        extra = ["--booked", booked] if booked else []
        out = self.run_cli("job", vid, desc, *extra)
        return out["job_id"], out["job_number"]


class TestBasics(WP):
    def test_help_and_unknown(self):
        self.assertIn("new_commands", self.run_cli("help"))
        # unknown commands exit 1 (used to exit 0/2 — an agent could not tell
        # a typo from a success)
        self.assertIn("error", self.run_cli("definitely-not-a-command", expect=1))

    def test_job_ref_grammar(self):
        jid, num = self.new_job()
        a = self.run_cli("job-details", f"#{num}")
        b = self.run_cli("job-details", f"id:{jid}")
        self.assertEqual(a["job"]["id"], b["job"]["id"])
        c = self.run_cli("job-details", jid)
        self.assertIn("warnings", c)                       # bare number warns
        self.assertIn("error", self.run_cli("job-details", "#999999", expect=1))
        self.assertIn("error", self.run_cli("job-details", "id:999999", expect=1))
        self.assertIn("error", self.run_cli("job-details", "banana", expect=1))

    def test_id_and_number_differ_somewhere(self):
        # the trap this grammar exists for: job_number 219 is NOT database id 219
        r = self.sql("SELECT id, job_number FROM jobs WHERE job_number='219'")[0]
        self.assertNotEqual(str(r["id"]), r["job_number"])
        got = self.run_cli("job-find", "#219")["matches"][0]
        self.assertEqual(got["job_id"], r["id"])

    def test_make_is_normalized(self):
        out = self.run_cli("find-or-create", "NULL", 2015, "Chevy", "TestModelZ")
        v = self.sql("SELECT make FROM vehicles WHERE id=?", out["vehicle_id"])[0]
        self.assertEqual(v["make"], "CHEVROLET")


class TestComplete(WP):
    def test_requires_time(self):
        jid, num = self.new_job("Zzzz unmatched widget job")
        r = self.run_cli("complete", f"#{num}", expect=1)
        self.assertIn("no time", r["error"])
        self.assertEqual(self.sql("SELECT status FROM jobs WHERE id=?", jid)[0]["status"], "active")

    def test_minutes_vs_hours_guard(self):
        _, num = self.new_job("Zzzz guard job")
        self.assertIn("hours", self.run_cli("complete", f"#{num}", "1.0", expect=1)["error"])
        out = self.run_cli("complete", f"#{num}", "1h")
        self.assertEqual(out["time_in_minutes"], 60)

    def test_own_complete_sets_dates_and_type(self):
        jid, num = self.new_job("Zzzz own job")
        out = self.run_cli("complete", f"#{num}", 90)
        row = self.sql("SELECT * FROM jobs WHERE id=?", jid)[0]
        self.assertEqual((row["status"], row["labor_type"], row["time_in_minutes"]), ("complete", "own", 90))
        self.assertTrue(row["end_date"])

    def test_book_flag(self):
        jid, num = self.new_job("Zzzz booked job", booked="2.5")
        out = self.run_cli("complete", f"#{num}", "--book", "--actual", 200)
        self.assertEqual(out["time_in_minutes"], 150)
        self.assertIn("Actual", self.sql("SELECT notes FROM jobs WHERE id=?", jid)[0]["notes"])

    def test_non_own_types(self):
        _, num = self.new_job("Zzzz warranty job")
        self.assertIn("reason", self.run_cli("complete", f"#{num}", "--type", "warranty", expect=1)["error"])
        self.assertIn("minutes", self.run_cli("complete", f"#{num}", 60, "--type", "warranty",
                                              "--reason", "x", expect=1)["error"])
        self.run_cli("complete", f"#{num}", "--type", "warranty", "--reason", "comeback on #1")
        r = self.sql("SELECT * FROM jobs WHERE job_number=?", num)[0]
        self.assertIsNone(r["time_in_minutes"]); self.assertEqual(r["labor_type"], "warranty")
        self.assertIn("WARRANTY", r["notes"])

    def test_free_evaluation(self):
        jid, num = self.new_job("Zzzz brake inspection free")
        out = self.run_cli("complete", f"#{num}", "--free")
        r = self.sql("SELECT * FROM jobs WHERE id=?", jid)[0]
        self.assertEqual((r["status"], r["labor_type"], r["time_in_minutes"]), ("complete", "no_charge", None))
        self.assertIn("Free evaluation", r["notes"])
        self.assertTrue(r["end_date"])                      # date kept: it happened here
        self.assertIn("minutes", self.run_cli("complete", "#" + num, 30, "--free", expect=1)["error"])
        # reclassify an already-closed paid-looking job. The billed guard
        # refuses a second complete that would change recorded time, so the
        # reclassify goes through the audited path: reopen, then --free.
        j2, n2 = self.new_job("Zzzz mislabeled eval")
        self.run_cli("complete", f"#{n2}", 12)
        err = self.run_cli("complete", f"#{n2}", "--free", expect=1)
        self.assertIn("job-time", err["error"])
        self.run_cli("reopen", f"#{n2}", "mislabeled eval - should have been no_charge")
        self.run_cli("complete", f"#{n2}", "--free")
        r2 = self.sql("SELECT * FROM jobs WHERE id=?", j2)[0]
        self.assertEqual((r2["labor_type"], r2["time_in_minutes"]), ("no_charge", None))

    def test_outside_shop_blanks_dates(self):
        _, num = self.new_job("Zzzz outside job")
        self.run_cli("complete", f"#{num}", "--type", "outside_shop", "--reason", "Greensboro did it")
        r = self.sql("SELECT * FROM jobs WHERE job_number=?", num)[0]
        self.assertEqual((r["start_date"], r["end_date"], r["time_in_minutes"]), (None, None, None))

    def test_recomplete_keeps_end_date(self):
        jid, num = self.new_job("Zzzz recomplete job")
        self.run_cli("complete", f"#{num}", 60)
        end = self.sql("SELECT end_date FROM jobs WHERE id=?", jid)[0][0]
        # same value: idempotent no-op
        out = self.run_cli("complete", f"#{num}", 60)
        self.assertTrue(out["already_complete"])
        # different value: refused — billed time does not move on a second
        # complete call; correct it with job-time or reopen
        err = self.run_cli("complete", f"#{num}", 75, expect=1)
        self.assertIn("job-time", err["error"])
        self.assertEqual(self.sql("SELECT end_date FROM jobs WHERE id=?", jid)[0][0], end)

    def test_job_time(self):
        jid, num = self.new_job("Zzzz jobtime job")
        self.assertIn("error", self.run_cli("job-time", f"#{num}", 60, expect=1))   # not complete yet
        self.run_cli("complete", f"#{num}", 60)
        end = self.sql("SELECT end_date FROM jobs WHERE id=?", jid)[0][0]
        self.run_cli("job-time", f"#{num}", "1.5h", "per RO")
        r = self.sql("SELECT * FROM jobs WHERE id=?", jid)[0]
        self.assertEqual((r["time_in_minutes"], r["end_date"]), (90, end))
        self.assertIn("per RO", r["notes"])


class TestReopen(WP):
    def test_reopen_clears_completion_keeps_quote(self):
        jid, num = self.new_job("Zzzz reopen job", booked="2.0")
        self.run_cli("complete", f"#{num}", "--book")
        self.assertEqual(self.sql("SELECT status FROM jobs WHERE id=?", jid)[0]["status"], "complete")
        out = self.run_cli("reopen", f"#{num}", "wrong car")
        self.assertEqual(out["status"], "active")
        self.assertEqual(out["cleared_time_in_minutes"], 120)
        r = self.sql("SELECT * FROM jobs WHERE id=?", jid)[0]
        self.assertEqual((r["status"], r["end_date"], r["time_in_minutes"]), ("active", None, None))
        self.assertEqual(r["booked_minutes"], 120)          # the customer quote survives
        self.assertIn("reopened", r["notes"])

    def test_reopen_refuses_non_complete(self):
        _, num = self.new_job("Zzzz reopen active job")
        self.assertIn("error", self.run_cli("reopen", f"#{num}", expect=1))


class TestVehicleNoteRemove(WP):
    def test_remove_and_undelete(self):
        vid = self.fresh_vehicle()
        self.run_cli("vehicle-note", vid, "first thing")
        self.run_cli("vehicle-note", vid, "second thing")
        out = self.run_cli("vehicle-note-remove", vid, 1, "was a wrong note")
        self.assertEqual(out["removed"]["text"].split(": ", 1)[1], "first thing")
        self.assertEqual(out["remaining"], 1)
        self.assertNotIn("first thing", self.sql("SELECT notes FROM vehicles WHERE id=?", vid)[0]["notes"])
        self.assertIn("second thing", self.sql("SELECT notes FROM vehicles WHERE id=?", vid)[0]["notes"])
        self.run_cli("vehicle-note-undelete", out["deletion_id"])
        self.assertIn("first thing", self.sql("SELECT notes FROM vehicles WHERE id=?", vid)[0]["notes"])


class TestClock(WP):
    def open_rows(self):
        return self.sql("SELECT id, job_id FROM job_time_entries WHERE end_time IS NULL AND duration_minutes IS NULL")

    def test_full_cycle(self):
        j1, n1 = self.new_job("Zzzz clock job one")
        j2, n2 = self.new_job("Zzzz clock job two")
        self.run_cli("clock-start", f"#{n1}", "teardown")
        self.assertEqual(len(self.open_rows()), 1)
        self.assertIn("already running", self.run_cli("clock-start", f"#{n2}", expect=1)["error"])
        self.assertIn("error", self.run_cli("complete", f"#{n1}", 60, expect=1))          # clock running
        m = self.run_cli("clock-mark", f"#{n1}", "intake off")
        self.assertEqual(len(self.open_rows()), 1)                                         # marker did not open a row
        mk = self.sql("SELECT * FROM job_time_entries WHERE task_description LIKE 'Checkpoint: intake off'")[0]
        self.assertEqual((mk["end_time"], mk["duration_minutes"]), (mk["start_time"], 0))
        self.assertIn("intake off", self.sql("SELECT description FROM procedures WHERE job_id=?", j1)[0][0])
        sw = self.run_cli("clock-switch", f"#{n2}")
        self.assertEqual(sw["closed"]["job_id"], j1)
        self.assertEqual([r["job_id"] for r in self.open_rows()], [j2])
        self.run_cli("clock-pause", f"#{n2}", "smoke")
        self.assertEqual(self.open_rows(), [])
        self.assertIn("error", self.run_cli("clock-pause", f"#{n2}", expect=1))            # nothing running

    def test_add_minutes_credit(self):
        j, n = self.new_job("Zzzz clock credit")
        out = self.run_cli("clock-start", f"#{n}", "--add-minutes", 30)
        self.assertEqual(out["banked_minutes"], 30)
        self.assertEqual(len(self.open_rows()), 1)
        self.run_cli("clock-pause", f"#{n}")

    def test_status_when_idle(self):
        self.assertEqual(self.run_cli("clock-status")["count"], len(self.open_rows()))


class TestRecords(WP):
    def test_part_procedure_notes(self):
        jid, num = self.new_job("Zzzz records job")
        p = self.run_cli("part", f"#{num}", "--number", "W613/4", "--qty", 2, "Mann", "oil", "filter")
        self.assertEqual((p["part"]["part_number"], p["part"]["quantity"], p["part"]["part_name"]),
                         ("W613/4", 2, "Mann oil filter"))
        a = self.run_cli("procedure", f"#{num}", "--title", "Install", "first step")
        b = self.run_cli("procedure", f"#{num}", "second step")
        self.assertEqual((a["step_number"], b["step_number"]), (1, 2))
        self.run_cli("job-note", f"#{num}", "line one")
        out = self.run_cli("job-note", f"#{num}", "line two")
        self.assertIn("line one", out["notes"]); self.assertIn("line two", out["notes"])
        vid = self.sql("SELECT vehicle_id FROM jobs WHERE id=?", jid)[0][0]
        self.run_cli("vehicle-note", vid, "TEARDOWN TIP: T20 on the solenoid")
        self.assertIn("T20", self.sql("SELECT notes FROM vehicles WHERE id=?", vid)[0][0])

    def test_photo_add(self):
        jid, num = self.new_job("Zzzz photo job")
        src = self.tmp / "in.jpeg"; src.write_bytes(b"\xff\xd8fakejpeg")
        out = self.run_cli("photo-add", "job", f"#{num}", src, "test slug!", "a test photo")
        self.assertTrue(os.path.isfile(out["file_path"]))
        self.assertNotIn("image_cache", out["file_path"])
        self.assertIn("test_slug_", out["file_path"])
        self.assertEqual(self.sql("SELECT reference_id FROM photos WHERE id=?", out["photo_id"])[0][0], jid)
        self.assertIn("error", self.run_cli("photo-add", "job", f"#{num}", self.tmp / "nope.jpg", "x", expect=1))


class TestDoctor(WP):
    def test_doctor_flags_and_clears(self):
        # Self-contained: the live DB no longer has a missing-hours job (#44 was closed
        # no_charge 2026-11-10), so plant one in the scratch copy.
        jid, num = self.new_job("Doctor probe")
        c = sqlite3.connect(self.db)
        c.execute("UPDATE jobs SET status='complete', labor_type='own', time_in_minutes=NULL, "
                  "end_date=date('now') WHERE id=?", (jid,))
        c.commit(); c.close()
        r = self.run_cli("doctor", expect=1)
        names = [f["check"] for f in r["failures"]]
        self.assertTrue(any("missing hours" in n for n in names))
        self.run_cli("job-time", f"#{num}", "12", "probe fix")
        r = self.run_cli("doctor", expect=1)                  # still fails: no nightly backup in the scratch root
        names = [f["check"] for f in r["failures"]]
        self.assertFalse(any("missing hours" in n for n in names))
        self.assertTrue(any("backup" in n for n in names))


class TestSpecs(WP):
    def test_canonical_engine(self):
        sys.path.insert(0, str(SCRIPTS))
        import vehicle_db as V
        self.assertEqual(V.canonical_engine("6.4 V-Shaped Gasoline", "8"), "6.4L V8")
        self.assertEqual(V.canonical_engine("2.0 In-Line Gasoline", "4"), "2.0L I4")
        self.assertEqual(V.canonical_engine("1.4 Gasoline", "4"), "1.4L 4-cyl")
        self.assertEqual(V.canonical_engine("6.4L V8"), "6.4L V8")
        self.assertEqual(V.vin_engine_digit("3C6UR4HJ9KG708670", "RAM"), "J")
        self.assertIsNone(V.vin_engine_digit("5N1AZ2MS0KN112736", "NISSAN"))

    def test_lookup_matches_nhtsa_engine_string(self):
        r = self.run_cli("spec-lookup", 2019, "RAM", "2500", "Tradesman", "6.4 V-Shaped Gasoline")
        self.assertTrue(r["found"]); self.assertEqual(r["base"]["id"], 152)

    def test_lookup_wrong_engine_misses(self):
        r = self.run_cli("spec-lookup", 2019, "RAM", "2500", "-", "6.7")
        self.assertFalse(r["found"])

    def test_lookup_refuses_to_guess_engine(self):
        r = self.run_cli("spec-lookup", 2015, "DODGE", "Charger")
        self.assertEqual(r["mode"], "ambiguous_engine")
        self.assertEqual(len(r["engines_on_file"]), 2)

    def test_spec_add_same_displacement_updates_not_duplicates(self):
        n0 = self.sql("SELECT COUNT(*) n FROM vehicle_specs")[0]["n"]
        r = self.run_cli("spec-add", 2019, "RAM", "2500", "single_source", "https://example.test/x",
                         "oil_capacity_quarts=7", "engine_size=6.4 V-Shaped Gasoline")
        self.assertEqual(r["spec_id"], 152)
        self.assertEqual(self.sql("SELECT COUNT(*) n FROM vehicle_specs")[0]["n"], n0)

    def test_filter_lookup_and_for(self):
        r = self.run_cli("filter-lookup", "VO88")
        self.assertEqual(r["matches"][0]["part_number"], "VO-88BP")
        self.assertTrue(r["matches"][0]["verified_by"])          # m003 recorded Mason's check
        self.assertTrue(any(s["part_number"] == "VO-88BP" for s in r["in_stock"]))
        r = self.run_cli("filter-lookup", "WIX 57060")
        self.assertIn("VO-88BP", [m["part_number"] for m in r["matches"]])
        r = self.run_cli("filter-for", 165)
        self.assertEqual(r["spec"]["id"], 152)
        self.assertIn("VO-88BP", [s["part_number"] for s in r["filter"]["in_stock"]])

    def test_no_aftermarket_in_oem_field(self):
        bad = self.sql("SELECT id, oil_filter_oem FROM vehicle_specs WHERE UPPER(oil_filter_oem) LIKE 'WIX%' "
                       "OR UPPER(oil_filter_oem) LIKE 'AMSOIL%'")
        self.assertEqual(bad, [])


class TestTickets(WP):
    def test_cutover_grouping(self):
        r = self.run_cli("ticket", "#256")
        self.assertEqual(r["vehicle_id"], 165)
        # the cutover put the Ram's same-day work on ONE ticket
        numbers = [j["job_number"] for j in r["jobs"]]
        self.assertIn("256", numbers)
        self.assertIn("257", numbers)
        # The invariant that actually matters: a ticket never mixes vehicles. The old
        # version asserted the exact job list and an "open" status, which pinned it to
        # live rows — both jobs were later completed, the ticket correctly read closed,
        # and the test failed while the code was right.
        vids = {row["vehicle_id"] for row in self.sql(
            "SELECT DISTINCT vehicle_id FROM jobs "
            "WHERE ticket_id=(SELECT ticket_id FROM jobs WHERE job_number='256')")}
        self.assertEqual(vids, {165}, "a ticket must not span vehicles")
        # Read the status from the DATABASE, not from r["jobs"]. Deriving the expected
        # value out of the same command's output made this tautological — it passed
        # whatever the CLI said, so it could not catch a wrong status.
        open_jobs = self.sql("""SELECT COUNT(*) AS n FROM jobs
                                 WHERE ticket_id=(SELECT ticket_id FROM jobs WHERE job_number='256')
                                   AND status != 'complete'""")[0]["n"]
        self.assertEqual(r["status"], "open" if open_jobs else "closed",
                         "ticket status must agree with the jobs in the database")
        # Same rule for mileage: compare against the ticket row rather than a number
        # captured from the live database, which is how the status assertion rotted.
        db_mileage = self.sql("SELECT mileage FROM tickets "
                              "WHERE id=(SELECT ticket_id FROM jobs WHERE job_number='256')")[0]["mileage"]
        self.assertEqual(r["mileage"], db_mileage)
        esc = self.run_cli("ticket", "#219")
        self.assertNotEqual(esc["ticket"], r["ticket"])          # Ram work never joins the Escape

    def test_new_job_joins_open_ticket_same_vehicle_only(self):
        # build our own open ticket instead of borrowing a live one — job
        # #219 has since been completed, so its ticket is closed and a new
        # job on 156 correctly opens a fresh ticket
        first = self.run_cli("job", 156, "Zzzz ticket join test")
        t = first["ticket"]["ticket"]
        out = self.run_cli("job", 156, "Tire - one")
        self.assertEqual(out["ticket"]["ticket"], t)
        other = self.fresh_vehicle()
        out2 = self.run_cli("job", other, "Oil change")
        self.assertNotEqual(out2["ticket"]["ticket"], t)
        self.assertEqual(len(out2["ticket"]["jobs"]), 1)

    def test_ticket_complete_and_derived_close(self):
        # A vehicle this test creates. The old version borrowed the highest-numbered
        # live vehicle and assumed no ticket history — see fresh_vehicle.
        other = self.fresh_vehicle()
        a = self.run_cli("job", other, "Oil change")
        b = self.run_cli("job", other, "Coolant flush")
        self.assertEqual(a["ticket"]["ticket"], b["ticket"]["ticket"])
        r = self.run_cli("complete", f"#{a['job_number']}", "--book")
        self.assertEqual(r["ticket"]["status"], "open")
        r = self.run_cli("ticket-complete", f"#{b['job_number']}")
        self.assertEqual(r["status"], "closed")
        self.assertTrue(all(j["status"] == "complete" for j in r["jobs"]))
        # paid hours equal the ticket's own book times — the live rate card
        # moves, so compute the expectation instead of hardcoding rates
        expected_paid = round(sum(j["book_hr"] or 0 for j in b["ticket"]["jobs"]), 2)
        self.assertAlmostEqual(r["paid_hr"], expected_paid, places=2)
        # same visit: more work later the same day joins the closed-today ticket
        c = self.run_cli("job", other, "Tire rotation")
        self.assertEqual(c["ticket"]["ticket"], a["ticket"]["ticket"])

    def test_ticket_complete_refuses_without_book_time(self):
        other = self.sql("SELECT id FROM vehicles WHERE id NOT IN (156,165) ORDER BY id LIMIT 1 OFFSET 3")[0]["id"]
        j = self.run_cli("job", other, "Mystery noise zzqx")
        c = sqlite3.connect(self.db); c.execute("UPDATE jobs SET booked_minutes=NULL WHERE id=?", (j["job_id"],)); c.commit(); c.close()
        r = self.run_cli("ticket-complete", f"#{j['job_number']}", expect=1)
        self.assertTrue(r["no_book_time"])

    def test_ticket_mileage(self):
        r = self.run_cli("ticket-mileage", "#219", "98765")
        self.assertEqual(r["mileage"], 98765)
        self.assertEqual(self.sql("SELECT mileage_at_service m FROM jobs WHERE job_number='219'")[0]["m"], 98765)


class TestGuardrails(WP):
    """The behaviours that exist to stop silent damage.

    Every test here builds its own vehicle, job, part or rate row — nothing is borrowed
    from the live database, because these are exactly the paths that fail *quietly*: the
    CLI keeps returning exit 0 while writing to the wrong row. That is how 2026-11-11
    happened, and a suite that only checks happy paths will not notice a repeat.
    """

    def wx(self, q, *a):
        """Write + commit against the sandbox. `sql()` closes without committing."""
        c = sqlite3.connect(self.db)
        try:
            c.execute(q, a)
            c.commit()
        finally:
            c.close()

    def a_job(self, desc="Guardrail job"):
        v = self.fresh_vehicle()
        return self.run_cli("job", v, desc)

    # ---- job references ------------------------------------------------------

    def test_ambiguous_bare_number_is_refused(self):
        """A number that names two different jobs must refuse, naming both."""
        hit = self.sql("""SELECT a.job_number AS num FROM jobs a JOIN jobs b
                            ON CAST(a.job_number AS INTEGER) = b.id
                          WHERE a.id != b.id LIMIT 1""")
        self.assertTrue(hit, "fixture needs a number that is both an id and a job_number")
        r = self.run_cli("job-details", hit[0]["num"], expect=1)
        self.assertTrue(r.get("ambiguous"), f"expected a refusal, got {r}")
        self.assertIn("as_job_number", r)
        self.assertIn("as_database_id", r)

    def test_both_explicit_forms_still_work(self):
        row = self.sql("SELECT job_number, id FROM jobs ORDER BY id LIMIT 1")[0]
        self.assertEqual(self.run_cli("job-details", f"#{row['job_number']}")["job"]["job_number"],
                         row["job_number"])
        self.assertEqual(self.run_cli("job-details", f"id:{row['id']}")["job"]["id"], row["id"])

    def test_unambiguous_bare_number_is_accepted(self):
        """Only refuse when the two readings disagree; otherwise don't break old habits."""
        free = self.sql("""SELECT id FROM jobs WHERE id NOT IN
                             (SELECT CAST(job_number AS INTEGER) FROM jobs
                               WHERE job_number IS NOT NULL AND job_number GLOB '[0-9]*')
                           ORDER BY id LIMIT 1""")
        self.assertTrue(free, "fixture needs an id that is nobody's job_number")
        r = self.run_cli("job-details", free[0]["id"])
        self.assertEqual(r["job"]["id"], free[0]["id"])

    # ---- parts ---------------------------------------------------------------

    def add_part(self, desc="Guardrail job"):
        job = self.a_job(desc)
        out = self.run_cli("part", f"#{job['job_number']}", "--number", "TST-1", "Guardrail part")
        return out["part"]["id"], job["job_id"]

    def deleted_at(self, pid):
        return self.sql("SELECT deleted_at FROM job_parts WHERE id=?", pid)[0]["deleted_at"]

    def test_part_delete_refuses_without_a_reason(self):
        pid, _ = self.add_part()
        self.run_cli("part-delete", pid, expect=1)
        self.assertIsNone(self.deleted_at(pid), "must not soft-delete without a reason")

    def test_part_delete_refuses_a_whitespace_only_reason(self):
        """The guard is `reason.strip()`, not "an argument was supplied". Spaces pass the
        argument count, so this is the path that actually exercises the check."""
        pid, _ = self.add_part()
        self.run_cli("part-delete", pid, "   ", expect=1)
        self.assertIsNone(self.deleted_at(pid), "whitespace is not a reason")

    def test_part_delete_hides_the_part_and_undelete_restores_it(self):
        pid, jid = self.add_part()
        out = self.run_cli("part-delete", pid, "wrong part number")
        self.assertIsNotNone(self.deleted_at(pid), "the row must survive, marked deleted")
        listed = [p["id"] for p in self.run_cli("job-details", f"id:{jid}")["parts"]]
        self.assertNotIn(pid, listed, "a soft-deleted part must not be listed")
        self.run_cli("part-undelete", out["deletion_id"])
        self.assertIsNone(self.deleted_at(pid))
        listed = [p["id"] for p in self.run_cli("job-details", f"id:{jid}")["parts"]]
        self.assertIn(pid, listed)

    def test_part_delete_and_undelete_twice_are_refused(self):
        pid, _ = self.add_part()
        out = self.run_cli("part-delete", pid, "wrong part number")
        self.assertIn("already deleted", self.run_cli("part-delete", pid, "again", expect=1)["error"])
        self.run_cli("part-undelete", out["deletion_id"])
        self.assertIn("already restored",
                      self.run_cli("part-undelete", out["deletion_id"], expect=1)["error"])

    def test_part_deletions_records_actor_and_reason(self):
        pid, _ = self.add_part()
        self.run_cli("part-delete", pid, "audit trail check")
        rec = self.sql("SELECT * FROM deletions WHERE entity='job_parts' AND row_id=?", pid)[0]
        self.assertEqual(rec["reason"], "audit trail check")
        self.assertEqual(rec["job_id"], self.sql("SELECT job_id FROM job_parts WHERE id=?", pid)[0]["job_id"])
        self.assertIn("part_number", json.loads(rec["snapshot"]))

    # ---- notes ---------------------------------------------------------------

    def test_note_remove_refuses_without_a_reason(self):
        job = self.a_job()
        self.run_cli("job-note", f"#{job['job_number']}", "guardrail note")
        self.run_cli("job-note-remove", f"#{job['job_number']}", 1, expect=1)
        self.assertEqual(self.run_cli("job-notes", f"#{job['job_number']}")["count"], 1)

    def test_note_remove_refuses_a_whitespace_only_reason(self):
        job = self.a_job()
        self.run_cli("job-note", f"#{job['job_number']}", "keep me")
        self.run_cli("job-note-remove", f"#{job['job_number']}", 1, "   ", expect=1)
        self.assertEqual(self.run_cli("job-notes", f"#{job['job_number']}")["count"], 1,
                         "a whitespace reason must not remove the note")

    def test_note_remove_and_undelete(self):
        job = self.a_job()
        for t in ("first note", "second note"):
            self.run_cli("job-note", f"#{job['job_number']}", t)
        self.assertEqual(self.run_cli("job-notes", f"#{job['job_number']}")["count"], 2)
        out = self.run_cli("job-note-remove", f"#{job['job_number']}", 1, "duplicate")
        self.assertEqual(out["removed"]["text"], "first note")
        notes = self.run_cli("job-notes", f"#{job['job_number']}")["notes"]
        self.assertEqual([n["text"] for n in notes], ["second note"])
        self.run_cli("job-note-undelete", out["deletion_id"])
        texts = [n["text"] for n in self.run_cli("job-notes", f"#{job['job_number']}")["notes"]]
        self.assertIn("first note", texts, "a restore appends, so it comes back at the end")

    def test_note_remove_refuses_a_bad_index(self):
        job = self.a_job()
        self.run_cli("job-note", f"#{job['job_number']}", "only note")
        self.assertIn("has 1 note line", self.run_cli("job-note-remove", f"#{job['job_number']}", 7, "x", expect=1)["error"])

    # ---- booked time ---------------------------------------------------------

    def test_rate_for_another_car_is_skipped_not_demoted(self):
        """Argus's finding, as a permanent test.

        A rate scoped to a different vehicle must be EXCLUDED, not dropped into the
        generic tier — otherwise a longer service string lets it win, and it books
        another car's hours. lookup_labor_time() excludes such rows; the two must agree.
        """
        self.wx("INSERT INTO labor_times (service, category, hours) VALUES ('Guardrail Svc', 'Test', 1.0)")
        self.wx("INSERT INTO labor_times (service, category, hours, make, model) "
                "VALUES ('Guardrail Svc Procedure', 'Test', 9.0, 'ZZMAKE', 'ZZMODEL')")
        job = self.a_job("Guardrail Svc Procedure")
        self.assertEqual(job["booked_minutes"], 60.0,
                         "the ZZMAKE-scoped 9.0 hr row must be skipped entirely")

    def test_rate_for_this_car_still_wins_over_generic(self):
        self.wx("INSERT INTO labor_times (service, category, hours) VALUES ('Guardrail Fit', 'Test', 1.0)")
        self.wx("INSERT INTO labor_times (service, category, hours, make, model, year_start, year_end) "
                "VALUES ('Guardrail Fit', 'Test', 3.0, 'TESTMAKE', 'FRESH', 1990, 2010)")
        job = self.a_job("Guardrail Fit")
        self.assertEqual(job["booked_minutes"], 180.0,
                         "the vehicle-scoped rate must win for the car it names")

    def test_rate_outside_the_year_range_falls_back_to_generic(self):
        self.wx("INSERT INTO labor_times (service, category, hours) VALUES ('Guardrail Year', 'Test', 1.0)")
        self.wx("INSERT INTO labor_times (service, category, hours, make, model, year_start, year_end) "
                "VALUES ('Guardrail Year', 'Test', 5.0, 'TESTMAKE', 'FRESH', 1900, 1905)")
        job = self.a_job("Guardrail Year")
        self.assertEqual(job["booked_minutes"], 60.0,
                         "1999 is outside 1900-1905, so the generic rate applies")

    def test_unmatched_service_books_nothing_rather_than_guessing(self):
        job = self.a_job("Zzxq nonexistent operation")
        self.assertIsNone(job["booked_minutes"])


if __name__ == "__main__":
    unittest.main()
