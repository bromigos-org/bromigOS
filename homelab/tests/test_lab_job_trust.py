"""An AI job's trust label: whether its data stays in the lab or may go to a paid cloud provider
(#828). The queue (bromigos_homelab/jobqueue.py, trust) gives every job it lists or reads a
`trust` field from the job's own `cloud` flag (`bromigos lab run --cloud`; jobs.py: "no kind
reaches a paid provider unless the job says cloud"), and never stores it. The lab console's Jobs
tab, `bromigos lab jobs list` and the LAB JOBS widget show it in words.

    PYTHONPATH=lib:../lib:tests python -m pytest -q tests/test_lab_job_trust.py
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import isolated_home  # noqa: F401  (a home of its own, before bromigos_homelab reads one)

from bromigos_homelab import jobqueue as Q

HERE = os.path.dirname(os.path.abspath(__file__))
HOMELAB = os.path.dirname(HERE)
REPO = os.path.dirname(HOMELAB)


def job(jid, cloud=None, state="queued", **kw):
    j = {"id": jid, "kind": "image", "preset": None, "state": state, "prompt": "a lighthouse at dusk",
         "text": None, "inputs": [], "options": {}, "by": "you", "created": 1791561600.0, "started": None,
         "finished": None, "why": "", "progress": 0.0, "progress_text": "", "outputs": [], "note": {},
         "cancel": False, "attempt": 1}
    if cloud is not None:                       # submit() always writes it; an old job file may not have it
        j["cloud"] = cloud
    j.update(kw)
    return j


class Queue(unittest.TestCase):
    """The real queue on a state folder of its own; jobs written the way submit() writes them."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        p = mock.patch.dict(os.environ, {"BROMIGOS_LAB_STATE": self.dir})
        p.start()
        self.addCleanup(p.stop)
        Q._write(job("1009-150000-image-0001", cloud=False))
        Q._write(job("1009-150100-image-0002", cloud=True, created=1791561700.0))
        Q._write(job("1009-150200-image-0003", created=1791561800.0))       # no cloud key at all

    def stored(self, jid):
        with open(os.path.join(self.dir, "jobs", jid + ".json")) as f:
            return json.load(f)

    def test_each_listed_job_says_where_its_data_may_go(self):
        by = {j["id"]: j["trust"] for j in Q.list_jobs()}
        self.assertEqual(by["1009-150000-image-0001"]["level"], "lab")
        self.assertEqual(by["1009-150000-image-0001"]["label"], "Lab only")
        self.assertEqual(by["1009-150100-image-0002"]["level"], "cloud")
        self.assertEqual(by["1009-150100-image-0002"]["label"], "Cloud allowed")
        self.assertEqual(by["1009-150200-image-0003"]["label"], "Lab only")      # not said: the lab, as jobs.py runs it
        for t in by.values():
            self.assertTrue(t["hint"])

    def test_a_job_read_by_its_id_has_it_too(self):
        self.assertEqual(Q.get("1009-150100-image-0002")["trust"]["label"], "Cloud allowed")
        self.assertEqual(Q.find("1009-150000")["trust"]["label"], "Lab only")

    def test_it_is_never_written_into_the_job_file(self):
        Q.update("1009-150100-image-0002", state="running")
        self.assertNotIn("trust", self.stored("1009-150100-image-0002"))
        self.assertEqual(self.stored("1009-150100-image-0002")["state"], "running")

    def test_submit_and_retry_keep_the_flag_the_label_reads(self):
        with mock.patch.object(Q.jobs, "kinds", lambda: None), \
                mock.patch.dict(Q.jobs.KINDS, {"image": mock.Mock(status=lambda: (True, ""))}):
            a = Q.submit("image", prompt="a lighthouse", cloud=True)
            self.assertEqual(Q.get(a["id"])["trust"]["level"], "cloud")
            b = Q.submit("image", prompt="a lighthouse")
            self.assertEqual(Q.get(b["id"])["trust"]["level"], "lab")
            Q.update(a["id"], state="succeeded")
            r = Q.retry(a["id"])
            self.assertEqual(r["trust"]["label"], "Cloud allowed")
        self.assertNotIn("trust", self.stored(a["id"]))

    def test_the_hover_line_names_it(self):
        self.assertIn("Cloud allowed", Q.describe(Q.get("1009-150100-image-0002")))
        self.assertIn("Lab only", Q.describe(job("x", cloud=False)))

    def test_the_command_line_shows_it(self):
        env = dict(os.environ, BROMIGOS_LAB_STATE=self.dir, PYTHONPATH=os.pathsep.join(
            [os.path.join(HOMELAB, "lib"), os.path.join(REPO, "lib")]), NO_COLOR="1")
        lab = os.path.join(HOMELAB, "bin", "bromigos-lab")
        out = subprocess.run([sys.executable, lab, "jobs", "list"], env=env, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = {ln.split()[1]: ln for ln in out.stdout.splitlines() if "1009-" in ln}
        self.assertIn("Cloud allowed", lines["1009-150100-image-0002"])
        self.assertIn("Lab only", lines["1009-150000-image-0001"])
        js = subprocess.run([sys.executable, lab, "jobs", "list", "--json"], env=env, capture_output=True, text=True,
                            timeout=60)
        self.assertEqual(js.returncode, 0, js.stderr)
        doc = json.loads(js.stdout)
        self.assertEqual({j["id"]: j["trust"]["level"] for j in doc["jobs"]},
                         {"1009-150000-image-0001": "lab", "1009-150100-image-0002": "cloud",
                          "1009-150200-image-0003": "lab"})


try:
    import textual  # noqa: F401
    from bromigos_homelab import tui
    import test_lab_tui as LT
except ImportError:                                  # no python-textual: the dashboard isn't built
    tui = None


@unittest.skipIf(tui is None, "python-textual isn't installed")
class ConsoleJobsTab(unittest.TestCase):
    """`bromigos lab`'s Jobs tab on the recorded lab (test_lab_tui.Fixture). Its jobs go through the
    real queue first (written by _write, read back by list_jobs), so each row's label is what
    jobqueue.trust() made of the job's cloud flag, not a value the test wrote. One listed job loses
    its `trust`, as a job from an older lab: the tab works it out from the flag. A "data" column says
    it in words for every row, and the row's hint explains it."""

    def test_the_jobs_tab_has_a_data_column(self):
        fx = LT.Fixture()
        fx._jobs[0]["cloud"] = True                    # the hologram may use the cloud
        fx._jobs[1]["cloud"] = False
        fx._jobs[2]["cloud"] = True                    # the voice line too: its trust is dropped below
        state = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, state, ignore_errors=True)
        with mock.patch.dict(os.environ, {"BROMIGOS_LAB_STATE": state}):
            for j in fx._jobs:
                Q._write(j)
            listed = {j["id"]: j for j in Q.list_jobs()}
        fx._jobs = [listed[j["id"]] for j in fx._jobs]
        self.assertEqual(fx._jobs[0]["trust"]["label"], "Cloud allowed")       # the queue's own words
        del fx._jobs[2]["trust"]                       # an older lab sends no trust
        seen = {}
        app = tui.LabApp(source=fx, clock=lambda: LT.T0, interval=3600)
        timers = LT.keep_timers(app)

        async def go():
            async with app.run_test(size=(150, 46)) as pilot:
                await LT.settle(app, pilot, lambda: app.query(tui.CardButton))
                await pilot.press("3")
                await LT.settle(app, pilot)
                t = app.query_one("#jobtable")
                seen["columns"] = [str(c.label) for c in t.columns.values()]
                seen["rows"] = [[str(x) for x in t.get_row_at(i)] for i in range(t.row_count)]
                seen["hints"] = list(t.hints)
                await LT.close(app, pilot, timers)
        asyncio.run(go())
        self.assertIn("data", seen["columns"])
        col = seen["columns"].index("data")
        by = {r[1]: r[col] for r in seen["rows"]}
        self.assertEqual(by["1009-150210-hologr-a1b2"], "Cloud allowed")
        self.assertEqual(by["1009-150305-image-c3d4"], "Lab only")
        self.assertEqual(by["1009-144800-voice-e5f6"], "Cloud allowed")       # from its flag: no trust sent
        self.assertEqual(by["1009-140000-cutout-0a0b"], "Lab only")            # an old job: no cloud key
        self.assertIn("paid cloud provider", seen["hints"][0])


import test_home_widgets as W  # noqa: E402  (its stand-ins load the widget without a desktop)


class WidgetRows(unittest.TestCase):
    """LAB JOBS (widgets/labjobs_panels.py): each job's row carries its label, and its hover says it."""

    def test_the_row_tag_and_the_hover(self):
        L = W.L
        self.assertEqual(L.trust(job("a", cloud=True)), ("CLOUD ALLOWED", "amber"))
        self.assertEqual(L.trust(job("b", cloud=False)), ("LAB ONLY", "static"))
        self.assertEqual(L.trust(job("c"))[0], "LAB ONLY")
        tip = L.LabJobsPanel._tip(object(), job("a", cloud=True))
        self.assertIn("Cloud allowed", tip)
        self.assertIn("Lab only", L.LabJobsPanel._tip(object(), job("b")))

    @unittest.skipUnless(W.REAL, "cairo and PyGObject's Pango aren't installed")
    def test_each_drawn_row_writes_it(self):
        import plugintest   # makes a throwaway config home when it is imported
        self.addCleanup(shutil.rmtree, plugintest._HOME, True)
        L = W.L
        p = plugintest.make(L.LabJobsPanel, demo=True)
        p.q = {"jobs": [job("1009-1-image-0001", cloud=True, state="running", progress=0.4),
                        job("1009-2-image-0002", cloud=False, state="waiting", why="waiting for VRAM")],
               "service": None, "state": "running"}
        said = []
        real = L.D.label

        def label(cr, x, y, text, *a, **k):
            said.append(text)
            return real(cr, x, y, text, *a, **k)
        with mock.patch.object(L.D, "label", label), mock.patch.object(L.K, "demo", lambda: True):
            hints = plugintest.draw(p, 460, 300)
        self.assertIn("CLOUD ALLOWED", said)
        self.assertIn("LAB ONLY", said)
        self.assertTrue(any("Cloud allowed" in h for h in hints))


def tearDownModule():  # noqa: N802 (unittest's name)
    W.tearDownModule()

if __name__ == "__main__":
    unittest.main()
