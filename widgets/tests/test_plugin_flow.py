"""The FLOW panel (plugins/flow.py): each company's line from bromigos_homelab.flowline, a station
opens its first piece of work in the shift window, the Checks station's hint counts the Actions
running, and no store set up says so."""
import os
import tempfile
import unittest
from unittest import mock

import plugintest as T

import flow as P  # noqa: E402  (plugins/ is on the path through plugintest)

CO = [{"slug": "acme", "name": "Acme", "role": "owner", "color": 1}]
SES = "ses_" + "a" * 26


def line():
    from bromigos_homelab import overview as O
    now = [{"company": "acme", "session_id": SES, "short_id": "GS-4", "title": "Fix the signup link", "kind": "fleet_task", "lane": "working",
            "phrase": "Checks running", "next_actor": "ghost", "since": "2026-12-10T10:00:00Z", "ghost": {"id": "builder"}, "open": f"/c/acme/s/{SES}"}]
    run = {"company": "acme", "repo": "acme/app", "pr": 3, "session_id": SES, "open": f"/c/acme/s/{SES}", "title": "Fix the signup link",
           "name": "CI", "status": "in_progress", "jobs": [{"name": "test", "status": "completed", "conclusion": "success"}, {"name": "lint", "status": "in_progress"}]}
    got = {"command": O.clean_command({"companies": CO, "now": now}), "checks": O.clean_checks({"companies": CO, "state": "ok", "runs": [run]})}
    return O.merge([{"got": got}])["flow_line"]


@unittest.skipIf(P.FL is None or P.SP.SD is None or P.SP.SD.S is None, "the line's reader (bromigos-lab's) isn't on the path")
class FlowPanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.tmp, "XDG_RUNTIME_DIR": self.tmp, "XDG_CONFIG_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def panel_with(self, snap):
        p = T.make(P.FlowPanel)
        p.demo = snap
        return p

    def test_every_class_has_hints(self):
        T.every_class(self, self.panel_with({"line": line(), "error": None}))

    def test_a_station_opens_its_work_and_says_the_checks(self):
        p = self.panel_with({"line": line(), "error": None})
        T.draw(p, 480, 250)
        checks = next(r for r in p.regions if r[4].startswith("Acme · Checks: 1"))
        self.assertIn("1 Actions runs going for work on this line", checks[4])
        self.assertIn("1 of 2 jobs done", checks[4])
        self.assertNotIn("GS-4", checks[4], "ids stay in the shift window")
        opened = []
        with mock.patch.object(P.SP.SD, "open_route", lambda route=None, ref=None: opened.append(route)):
            checks[5]()
        self.assertEqual(opened, [f"/c/acme/s/{SES}"])

    def test_no_store_says_so(self):
        hints = T.draw(self.panel_with({"line": None, "setup": True, "error": None}), 480, 250)
        self.assertTrue(any("Settings › Lab › Shift" in h for h in hints))


if __name__ == "__main__":
    unittest.main()
