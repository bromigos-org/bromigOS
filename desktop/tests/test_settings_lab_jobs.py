"""Settings › Lab › Recent jobs (settings/pages/lab.py, job_view): each job's row says where its
data may go, "Lab only" or "Cloud allowed" (#828). The rows are read from what the real queue
lists (homelab/lib/bromigos_homelab/jobqueue.py, list_jobs, which `bromigos lab jobs list --json`
prints), on a state folder of its own. No window, no real `bromigos`."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib"), os.path.join(REPO, "homelab", "lib")]

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


def page_module():
    spec = importlib.util.spec_from_file_location("lab_page_jobs", os.path.join(DESKTOP, "settings", "pages", "lab.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def job(jid, created, cloud=None, state="queued", **kw):
    """A job file as jobqueue.submit() writes it; an old one may have no cloud key."""
    j = {"id": jid, "kind": "image", "preset": None, "state": state, "prompt": "a lighthouse at dusk", "text": None,
         "inputs": [], "options": {}, "by": "you", "created": created, "started": None, "finished": None, "why": "",
         "progress": 0.0, "progress_text": "", "outputs": [], "note": {}, "cancel": False, "attempt": 1}
    if cloud is not None:
        j["cloud"] = cloud
    j.update(kw)
    return j


@unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita's Python bindings aren't installed")
class RecentJobs(unittest.TestCase):
    def setUp(self):
        self.m = page_module()
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        p = mock.patch.dict(os.environ, {"BROMIGOS_LAB_STATE": self.dir})
        p.start()
        self.addCleanup(p.stop)
        from bromigos_homelab import jobqueue
        self.Q = jobqueue
        jobqueue._write(job("1009-150000-image-0001", 100.0, cloud=False))
        jobqueue._write(job("1009-150100-image-0002", 200.0, cloud=True, state="running", progress=0.5))
        jobqueue._write(job("1009-150200-image-0003", 300.0))

    def listed(self):
        """`bromigos lab jobs list --json`'s document, through JSON as the page gets it."""
        return json.loads(json.dumps({"jobs": self.Q.list_jobs(limit=20), "service": "running"}))["jobs"]

    def test_each_row_title_says_where_its_data_may_go(self):
        rows = {j["id"]: self.m.job_view(j) for j in self.listed()}
        self.assertEqual(rows["1009-150000-image-0001"][0], "image · queued · Lab only")
        self.assertEqual(rows["1009-150100-image-0002"][0], "image · running · Cloud allowed")
        self.assertEqual(rows["1009-150200-image-0003"][0], "image · queued · Lab only")
        self.assertIn("paid cloud provider", rows["1009-150100-image-0002"][2])
        self.assertEqual(rows["1009-150100-image-0002"][1], "50% ")

    def test_an_older_lab_without_the_field_still_gets_a_label(self):
        old = job("1009-1-image-0004", 1.0, cloud=True)            # no "trust": a lab from before #828
        self.assertEqual(self.m.job_view(old)[0], "image · queued · Cloud allowed")
        self.assertEqual(self.m.job_trust({"trust": {"level": "nonsense"}, "cloud": False})[0], "Lab only")


if __name__ == "__main__":
    unittest.main()
