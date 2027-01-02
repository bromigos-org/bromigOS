"""`bromigos shift doctor`: the shift doctor's newest reports, and a run of its checks now.

The published v1 API description in docs/coordinator-mcp.md:176 identifies
`shift-doctor` as the job ID. docs/ghosts.md:645 defines run-now as an
owner-only choice on an existing job. Both describe
`POST /v1/t/{company}/schedules/{id}/run` (read 2026-12-22).

The real store's refusals the stand-in mirrors are the documented ones:
docs/ghosts.md:64-66 (the store's error model: `403` and `404` exit 3, and
the store answers `404` alike for what does not exist and for a company the
account is not a member of) and docs/ghosts.md:645 (run now is an owner's
choice, so a member is refused). The shared stand-in,
tests/ghosts/fake_command.py:1035-1048, answers a job that is not there or
a company you are not in with 404, a member with 403, and an unknown
sign-in with 401 (RunRequest below checks it queues nothing for those).
The client's words for them are lib/bromigos_ghosts.py:2471-2478 and
bin/bromigos-ghosts:1637-1647. The tests check that `bromigos shift doctor --run` passes those
refusals on with the client's words and exit code. The command has no
handling of its own for any other refusal: it passes on whatever
`bromigos ghosts schedule run` prints and returns.

The shared fixture does not validate request bodies. RunRequest checks the
exact body sent by the CLI against the v1 payload in
lib/bromigos_ghosts.py:2472-2478. These tests run offline with fixtures.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_doctor.py'
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
BIN = os.path.join(DESKTOP, "bin", "bromigos-shift")
DOCTOR = os.path.join(HERE, "fixtures", "shift-doctor.json")
NO_DOCTOR = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "example-co.json")

import bromigos_shiftdesk as D  # noqa: E402


def run_bin(*args, env=None, prog=BIN):
    tmp = tempfile.mkdtemp()
    e = dict(os.environ, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp,
             HOME=tmp, BROMIGOS_GHOSTS_CONFIG=os.path.join(tmp, "none.toml"), TZ="UTC")
    for k in ("BROMIGOS_SHIFT_DEMO", "BROMIGOS_TOKEN"):
        e.pop(k, None)
    e.update(env or {})
    try:
        return subprocess.run([sys.executable, prog, *args], capture_output=True, text=True, env=e, timeout=120)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class Reports(unittest.TestCase):
    def test_the_newest_reports_newest_last(self):
        r = run_bin("doctor", "--events", "3", env={"BROMIGOS_SHIFT_DEMO": DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("The shift doctor in example-co: 3 newest reports, newest last", r.stdout)
        out = r.stdout
        self.assertLess(out.index("cleared: the lane's runner wait"), out.index("the tick heard 10 minutes ago"))
        self.assertLess(out.index("the tick heard 10 minutes ago"), out.index("no stuck cards older than a day"))
        self.assertNotIn("a lane waited 12 minutes", out)            # older than the three asked for
        self.assertNotIn("3 notes filed", out)                       # another scheduled job's session
        self.assertIn("`bromigos shift open example-co/GS-240` opens its session.", out)

    def test_ten_by_default(self):
        r = run_bin("doctor", env={"BROMIGOS_SHIFT_DEMO": DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("10 newest reports", r.stdout)
        self.assertNotIn("Opened", r.stdout)                         # the 12th from the end: the session's opening

    def test_json(self):
        r = run_bin("doctor", "--json", "--events", "2", env={"BROMIGOS_SHIFT_DEMO": DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertEqual((doc["kind"], doc["company"], doc["job"]), ("shift.doctor", "example-co", "shift-doctor"))
        self.assertEqual(doc["session"]["short_id"], "GS-240")
        self.assertEqual([x["seq"] for x in doc["reports"]], [11, 12])
        self.assertEqual(doc["reports"][-1]["text"], "no stuck cards older than a day")
        self.assertNotIn("run", doc)

    def test_json_tells_the_last_run_that_ended(self):
        """What `bromigos doctor` reads: a run that goes on is left out, and so is a link that is none."""
        def told(*runs):
            with open(DOCTOR) as f:
                demo = json.load(f)
            row = next(s for s in demo["tenants"]["example-co"]["sessions"] if s["short_id"] == "GS-240")
            evs = demo["tenants"]["example-co"]["events"][row["session_id"]]
            for run in runs:
                row["last_seq"] += 1
                evs.append(dict(evs[-1], seq=row["last_seq"], event_id=f"evt_doctor{row['last_seq']:04}", type="schedule.changed",
                                payload={"id": "shift-doctor", "last_run": run}))
            with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
                json.dump(demo, f)
                f.flush()
                r = run_bin("doctor", "--json", env={"BROMIGOS_SHIFT_DEMO": f.name})
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)["last_run"]
        self.assertIsNone(told())
        ended = {"at": "2026-10-30T09:20:00Z", "result": "filed", "words": "a new digest", "digest_url": "https://git.example/shift/7"}
        goes_on = {"at": "2026-10-30T10:20:00Z", "result": "running", "words": "running"}
        self.assertEqual(told(ended, goes_on), dict(ended, findings=None))
        self.assertEqual(told(dict(ended, findings=[{"id": "lanes:big"}, "x"]))["findings"], [{"id": "lanes:big"}])
        self.assertIsNone(told(dict(ended, digest_url="javascript:x"))["digest_url"])

    def test_a_job_with_a_longer_title_is_not_the_doctor(self):
        """The fixture's "Shift doctor archive" (GS-241) is newer and listed first: only the
        session titled exactly "Shift doctor" (GS-240) is the doctor's."""
        r = run_bin("doctor", "--events", "20", env={"BROMIGOS_SHIFT_DEMO": DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("archived 40 old doctor reports", r.stdout)
        self.assertNotIn("GS-241", r.stdout)
        self.assertIn("`bromigos shift open example-co/GS-240` opens its session.", r.stdout)
        doc = json.loads(run_bin("doctor", "--json", env={"BROMIGOS_SHIFT_DEMO": DOCTOR}).stdout)
        self.assertEqual(doc["session"]["short_id"], "GS-240")

    def test_only_the_exact_title_counts(self):
        """The fixture's "shift doctor" (GS-243) and " Shift doctor " (GS-244) are newer and listed
        first: neither the case nor padding is folded away, so only GS-240 is the doctor's."""
        r = run_bin("doctor", "--events", "20", env={"BROMIGOS_SHIFT_DEMO": DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        for words in ("lower-case twin report", "padded twin report", "GS-243", "GS-244"):
            self.assertNotIn(words, r.stdout)
        self.assertIn("`bromigos shift open example-co/GS-240` opens its session.", r.stdout)
        doc = json.loads(run_bin("doctor", "--json", env={"BROMIGOS_SHIFT_DEMO": DOCTOR}).stdout)
        self.assertEqual(doc["session"]["short_id"], "GS-240")

    def test_two_sessions_with_the_doctor_s_title_are_not_guessed(self):
        with open(DOCTOR) as f:
            data = json.load(f)
        t = data["tenants"]["example-co"]
        twin = dict(next(x for x in t["sessions"] if x["short_id"] == "GS-240"),
                    session_id="ses_jjjjjjjjjjjjjjjjjjjjjjjjjj", short_id="GS-242")
        t["sessions"].append(twin)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(data, f)
        self.addCleanup(os.unlink, f.name)
        r = run_bin("doctor", env={"BROMIGOS_SHIFT_DEMO": f.name})
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertIn("GS-240", r.stderr)
        self.assertIn("GS-242", r.stderr)

    def test_bad_input(self):
        for args in (["doctor", "--events", "0"], ["doctor", "--events", "x"], ["doctor", "--frobnicate"],
                     ["doctor", "--no-wait"]):
            self.assertEqual(run_bin(*args, env={"BROMIGOS_SHIFT_DEMO": DOCTOR}).returncode, 2, args)

    def test_help_lists_it(self):
        r = run_bin("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("bromigos shift doctor", r.stdout)


class NoSession(unittest.TestCase):
    def test_says_so_and_names_the_run(self):
        r = run_bin("doctor", env={"BROMIGOS_SHIFT_DEMO": NO_DOCTOR})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("The shift doctor has no session in example-co yet", r.stdout)
        self.assertIn("bromigos shift doctor --run --company example-co", r.stdout)
        doc = json.loads(run_bin("doctor", "--json", env={"BROMIGOS_SHIFT_DEMO": NO_DOCTOR}).stdout)
        self.assertEqual((doc["session"], doc["reports"]), (None, []))

    def test_no_store_set_up(self):
        r = run_bin("doctor")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")


class Run(unittest.TestCase):
    """--run against the stand-in store, through the real `bromigos ghosts schedule run`."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tests", "ghosts"))
        sys.path.insert(0, os.path.join(ROOT, "lib"))
        import fake
        self.fake = fake
        self.srv, self.store, self.url = fake.serve()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "bromigos"))
        self.config = os.path.join(self.tmp, "bromigos", "ghosts.toml")      # where both readers look
        with open(self.config, "w") as f:
            f.write(f'url = "{self.url}"\n')
        self.job = {"company": "example-co", "id": "shift-doctor", "title": "Shift doctor", "when": "every hour",
                    "timezone": "UTC", "kind": "doctor", "model_tier": "local", "model": None, "enabled": True,
                    "next_run": "2026-11-29T07:00:00Z", "last_run": None, "session_id": None, "removed_at": None,
                    "tools": []}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def doctor(self, *args, token=None):
        return run_bin("doctor", *args, env={"BROMIGOS_GHOSTS_CONFIG": self.config, "XDG_CONFIG_HOME": self.tmp,
                                             "BROMIGOS_TOKEN": token or self.fake.TOKEN})

    def test_asks_the_lab_to_run_the_shift_doctor(self):
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--company", "example-co")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c["job"] for c in self.store.command.choices.values()], ["shift-doctor"])
        self.assertIn("Asked example-co's next tick to run shift-doctor now", r.stdout)
        self.assertIn("The shift doctor has no session in example-co yet", r.stdout)     # the stand-in has none
        posts = [p for p in self.store.posts if "/schedules/" in p[1]]
        self.assertEqual([p[1] for p in posts], ["/v1/t/example-co/schedules/shift-doctor/run"])

    def client(self, *args, token=None):
        """`bromigos ghosts schedule run shift-doctor`, run by hand against the same store."""
        return run_bin("schedule", "run", "shift-doctor", "--company", "example-co", *args,
                       env={"BROMIGOS_GHOSTS_CONFIG": self.config, "XDG_CONFIG_HOME": self.tmp,
                            "BROMIGOS_TOKEN": token or self.fake.TOKEN},
                       prog=os.path.join(ROOT, "bin", "bromigos-ghosts"))

    def same_output(self, mine, theirs):
        """Byte for byte the client's, but for the choice id the store gives each run: this
        command's must be the one the store recorded first, the client's the one after."""
        ids = list(self.store.command.choices)
        mine_id, theirs_id = json.loads(mine.stdout)["choice_id"], json.loads(theirs.stdout)["choice_id"]
        self.assertEqual((mine_id, theirs_id), (ids[-2], ids[-1]))
        self.assertEqual((mine.returncode, mine.stdout), (theirs.returncode, theirs.stdout.replace(theirs_id, mine_id)))

    def test_json_is_the_client_s_own_output(self):
        """--run --json: exactly the client's stdout and exit code, nothing wrapped round it."""
        self.store.command.schedules = [self.job]
        mine = self.doctor("--run", "--no-wait", "--json", "--company", "example-co")
        self.assertEqual(mine.returncode, 0, mine.stderr)
        doc = json.loads(mine.stdout)
        self.assertEqual((doc["kind"], doc["job"], doc["state"]), ("ghosts.schedule_run", "shift-doctor", "queued"))
        theirs = self.client("--no-wait", "--json")
        self.same_output(mine, theirs)

    def test_refusals_pass_through(self):
        r = self.doctor("--run", "--no-wait", "--company", "example-co")       # no such job in this lab
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("no job shift-doctor in example-co that you can see", r.stderr)
        self.assertEqual(self.store.command.choices, {})
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--company", "example-co", token="member-token")
        self.assertEqual(r.returncode, 3)
        self.assertIn("only an owner", r.stderr)
        self.assertEqual(self.store.command.choices, {})

    def test_every_refusal_is_the_client_s_own(self):
        """No handling of its own: for each refusal, the same stderr and exit code as
        `bromigos ghosts schedule run shift-doctor` run by hand against the same store."""
        ghosts = os.path.join(ROOT, "bin", "bromigos-ghosts")
        env = {"BROMIGOS_GHOSTS_CONFIG": self.config, "XDG_CONFIG_HOME": self.tmp}
        cases = (([], self.fake.TOKEN),                  # no such job in this lab: 404
                 ([self.job], "member-token"))           # a member, not an owner: 403
        for jobs, token in cases:
            self.store.command.schedules = jobs
            e = dict(env, BROMIGOS_TOKEN=token)
            mine = run_bin("doctor", "--run", "--no-wait", "--company", "example-co", env=e)
            theirs = run_bin("schedule", "run", "shift-doctor", "--company", "example-co", "--no-wait",
                             env=e, prog=ghosts)
            self.assertNotEqual(theirs.returncode, 0, theirs.stderr)
            self.assertEqual((mine.returncode, mine.stderr), (theirs.returncode, theirs.stderr), token)
            self.assertEqual(mine.stdout, theirs.stdout)
            self.assertEqual(self.store.command.choices, {})

    def test_a_refusal_with_json_passes_through(self):
        r = self.doctor("--run", "--no-wait", "--json", "--company", "example-co")    # no such job in this lab
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("no job shift-doctor in example-co that you can see", r.stderr)
        self.assertNotIn("reports", r.stdout)                  # stops at the refusal, adds nothing of its own

    def test_a_json_refusal_is_the_client_s_own_output(self):
        """With --json, a refusal's stdout, stderr and exit code are exactly the client's."""
        ghosts = os.path.join(ROOT, "bin", "bromigos-ghosts")
        env = {"BROMIGOS_GHOSTS_CONFIG": self.config, "XDG_CONFIG_HOME": self.tmp}
        for jobs, token in (([], self.fake.TOKEN), ([self.job], "member-token")):
            self.store.command.schedules = jobs
            e = dict(env, BROMIGOS_TOKEN=token)
            mine = run_bin("doctor", "--run", "--no-wait", "--json", "--company", "example-co", env=e)
            theirs = run_bin("schedule", "run", "shift-doctor", "--company", "example-co", "--no-wait", "--json",
                             env=e, prog=ghosts)
            self.assertNotEqual(theirs.returncode, 0, theirs.stderr)
            self.assertEqual((mine.returncode, mine.stdout, mine.stderr),
                             (theirs.returncode, theirs.stdout, theirs.stderr), token)

    def fail_session_reads(self):
        """The store answers the session list 503 from now on, as it does while it is down
        (tests/ghosts/fake.py's `down`, docs/ghosts.md's error model); the run itself went through."""
        cls = self.srv.RequestHandlerClass
        real = cls.do_GET

        def do_get(handler):
            if handler.path.split("?")[0].endswith("/sessions"):
                handler.send_response(503)
                handler.send_header("Retry-After", "30")
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return None
            return real(handler)
        cls.do_GET = do_get

    def test_a_failed_report_read_keeps_the_run(self):
        """The run succeeded: its result and exit code stay, and the reports' failure is said apart."""
        self.store.command.schedules = [self.job]
        self.fail_session_reads()
        r = self.doctor("--run", "--no-wait", "--company", "example-co")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Asked example-co's next tick to run shift-doctor now", r.stdout)
        self.assertIn("couldn't read the shift doctor's reports", r.stderr)
        self.assertEqual([c["job"] for c in self.store.command.choices.values()], ["shift-doctor"])
        mine = self.doctor("--run", "--no-wait", "--json", "--company", "example-co")
        theirs = self.client("--no-wait", "--json")
        self.assertEqual(mine.returncode, 0, mine.stderr)
        self.same_output(mine, theirs)
        self.assertEqual(json.loads(mine.stdout)["state"], "queued")


class RunRequest(unittest.TestCase):
    """The run request and isolation at the CLI boundary."""

    setUp, tearDown, doctor = Run.setUp, Run.tearDown, Run.doctor

    def test_the_request_carries_what_the_store_needs(self):
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--company", "example-co")
        self.assertEqual(r.returncode, 0, r.stderr)
        posts = [p for p in self.store.posts if "/schedules/" in p[1]]
        self.assertEqual(len(posts), 1)
        method, path, body = posts[0]
        self.assertEqual((method, path), ("POST", "/v1/t/example-co/schedules/shift-doctor/run"))
        self.assertEqual(body["schema"], 1)
        self.assertRegex(body["key"], r"^[0-9a-f]{32}$")                    # the store's idempotency key
        self.assertEqual(body["device"]["surface"], "cli")
        self.assertTrue(body["device"]["id"])
        self.assertEqual(set(body), {"schema", "key", "device"})          # nothing the route doesn't take

    def test_an_unknown_sign_in_is_refused(self):
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--company", "example-co", token="not-a-known-token")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.store.command.choices, {})

    def test_a_company_you_dont_belong_to_is_refused(self):
        self.store.command.schedules = [dict(self.job, company="no-such-co")]
        r = self.doctor("--run", "--no-wait", "--company", "no-such-co")
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("no job shift-doctor in no-such-co that you can see", r.stderr)
        self.assertEqual(self.store.command.choices, {})
        self.assertEqual(
            [p[1] for p in self.store.posts if "/schedules/" in p[1]],
            ["/v1/t/no-such-co/schedules/shift-doctor/run"],
        )


if __name__ == "__main__":
    unittest.main()
