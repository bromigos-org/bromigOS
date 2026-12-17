"""The SHIFT panel (plugins/shift.py): the shift from the bar's snapshot, on the example-co
fixture; rows open the shift window at their route; no store set up says so; no account
window shows a percentage."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import plugintest as T

import shift as P  # noqa: E402  (plugins/ is on the path through plugintest)

FIXTURE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "homelab", "tests",
                                        "fixtures", "shift", "example-co.json"))


@unittest.skipIf(P.SD is None or P.SD.S is None, "the shift's reader (bromigos-lab's) isn't on the path")
class ShiftPanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.tmp, "XDG_RUNTIME_DIR": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def panel_with(self, snap):
        p = T.make(P.ShiftPanel)
        p.poll.data = snap
        return p

    def test_demo_draws_every_class_with_hints(self):
        p = T.make(P.ShiftPanel, demo=True)
        self.assertIsNotNone(p.demo)
        self.assertEqual(p.demo["tenant"], "example-co")
        T.every_class(self, p)
        hints = T.draw(p, 420, 300)
        self.assertTrue(any(h.startswith("Security · Kai: Tests fail on main") for h in hints))
        self.assertFalse(any("GS-231" in h for h in hints), "ids stay in the shift window's Details")
        self.assertFalse(any("%" in h for h in hints if h.startswith("account")))

    def test_a_row_opens_its_route(self):
        snap = P.SD.fetch(demo=FIXTURE)
        p = self.panel_with(snap)
        T.draw(p, 420, 300)
        opened = []
        with mock.patch.object(P.SD, "open_route", lambda route=None, ref=None: opened.append(route)):
            row = next(r for r in p.regions if r[4].startswith("Builder · Max: Fix the signup confirm link"))
            row[5]()
        self.assertEqual(opened, ["/c/example-co/s/ses_" + "b" * 26])

    def test_no_store_says_so(self):
        p = self.panel_with({"setup": True, "error": "No session store is set up.", "rows": []})
        hints = T.draw(p, 420, 300)
        self.assertTrue(any("Settings › Lab › Shift" in h for h in hints))


if __name__ == "__main__":
    unittest.main()
