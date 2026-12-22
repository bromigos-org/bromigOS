"""`bromigos shift doctor`: the shift doctor's newest reports, and a run of its checks now.

The shift doctor is the lab's `shift-doctor` scheduled job (docs/coordinator-mcp.md, `run_job`).
Its reports are read from a fixture (desktop/tests/fixtures/shift-doctor.json, shaped like the
store's session and event answers, as homelab/tests/fixtures/shift/example-co.json is). A run
now goes through `bromigos ghosts schedule run`, against the repository's stand-in store
(tests/ghosts/fake.py and fake_command.py): it refuses an unknown job (404), a member who isn't
an owner (403) and a paused job (409), as tests/ghosts/test_schedule_acts.py checks.

Where the real store's behaviour for this call is defined. The route is the session store's, in
the private bromigos-org/agents repository (its docs/sessions.md, "Choices"), which this
repository's tests can't read or call. What this repository records of it, and what the stand-in
and RunRequest below are held to:
  - docs/ghosts.md:645: `POST /v1/t/{company}/schedules/{id}/run` is "an owner's choice on the job";
    the tick's refusal ends the command with exit 3.
  - docs/coordinator-mcp.md:176: the same route; "an owners' choice"; the shift doctor's id is
    `shift-doctor`.
  - lib/bromigos_ghosts.py:2472-2478 (`schedule_run`): the body the real client sends, `schema` 1,
    a 32-hex idempotency `key` and `device` {id, surface}; a 404 is "no job ... that you can see".
  - bin/bromigos-ghosts:1637-1647: the real client's reading of the store's refusals: 403 (not an
    owner; `scope_missing` a sign-in without the scope), 409 (`connect_error`).
  - homelab/lib/bromigos_homelab/shift.py:862 (DECIDE_REFUSED) and board/tests/test_acting.py:650:
    the store's choice refusals, `409 choice_not_offered` among them, and `403 forbidden`.
The stand-in's run route (tests/ghosts/fake_command.py:1035-1048) answers 404 for a job or
company the account can't see, 403 for a member, 409 `choice_not_offered` for a paused job and 202
`queued` with a `choice_id`; fake.py:363 answers 401 to a token it doesn't know. It doesn't check
the body, so RunRequest checks the body this command makes the real client send.
Unverified: no response was recorded from a live store for this route; agents' own store tests,
or one recorded `POST .../schedules/shift-doctor/run` from a lab, would check it.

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


def run_bin(*args, env=None):
    tmp = tempfile.mkdtemp()
    e = dict(os.environ, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp,
             HOME=tmp, BROMIGOS_GHOSTS_CONFIG=os.path.join(tmp, "none.toml"), TZ="UTC")
    for k in ("BROMIGOS_SHIFT_DEMO", "BROMIGOS_TOKEN"):
        e.pop(k, None)
    e.update(env or {})
    try:
        return subprocess.run([sys.executable, BIN, *args], capture_output=True, text=True, env=e, timeout=120)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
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

    def test_bad_input(self):
        for args in (["doctor", "--events", "0"], ["doctor", "--events", "x"], ["doctor", "--frobnicate"],
                     ["doctor", "--no-wait"]):
            self.assertEqual(run_bin(*args, env={"BROMIGOS_SHIFT_DEMO": DOCTOR}).returncode, 2, args)

    def test_help_lists_it(self):
        r = run_bin("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("bromigos shift doctor", r.stdout)


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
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


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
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

    def test_json_carries_the_run(self):
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--json", "--company", "example-co")
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertEqual((doc["run"]["job"], doc["run"]["state"]), ("shift-doctor", "queued"))

    def test_refusals_pass_through(self):
        r = self.doctor("--run", "--no-wait", "--company", "example-co")       # no such job in this lab
        self.assertEqual(r.returncode, 3, r.stderr)
        self.store.command.schedules = [self.job]
        r = self.doctor("--run", "--no-wait", "--company", "example-co", token="member-token")
        self.assertEqual(r.returncode, 3)
        self.assertIn("only an owner", r.stderr)
        self.store.command.schedules = [dict(self.job, enabled=False)]
        r = self.doctor("--run", "--no-wait", "--company", "example-co")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.store.command.choices, {})


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class RunRequest(unittest.TestCase):
    """What --run sends, and what the stand-in refuses beyond the owner and the job: the same refusals
    the real store makes (sources in the module's docstring)."""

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
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.store.command.choices, {})
        self.assertEqual([p for p in self.store.posts if "/schedules/" in p[1] and "example-co" in p[1]], [])


if __name__ == "__main__":
    unittest.main()
