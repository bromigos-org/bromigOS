"""`bromigos ghosts tracker`, and the company's tracker on the Command Center, the calendar and
the crew, against the stand-in store (fake_command.py) with its tracker switched on.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_tracker.py
"""
import json
import unittest
import unittest.mock

import bromigos_ghostwords as W
import fake_command as F
from test_ghosts import Base, G, NOW  # noqa: F401


class Tracker(Base):
    def setUp(self):
        super().setUp()
        self.store.command.tracker = True

    def test_modules_cycles_and_tickets(self):
        code, out, err = self.run_cli("tracker")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Example Co: 2 tickets", out)
        self.assertIn("cycle  Cycle 4", out)
        self.assertIn("5 of 12 done (42%)", out)
        self.assertIn("module Settings", out)
        self.assertIn("by 2026-12-20", out)
        self.assertIn("EX-12", out)
        self.assertIn("pat, Builder · Max · cycle Cycle 4", out)
        self.assertIn("nobody", out)                          # a ticket nobody has says so
        self.assertIn("Other Co: 0 tickets", out)

    def test_an_old_list_says_how_old(self):
        _code, out, _err = self.run_cli("tracker")
        self.assertNotIn(" old:", out, "nothing said of a fresh list")
        project = dict(F.TRACKER["projects"][0], age_minutes=361, age="6 hours", stale=True)
        with unittest.mock.patch.dict(F.TRACKER, {"projects": [project]}):
            _code, out, _err = self.run_cli("tracker")
        self.assertRegex(out, r"Example Co: 2 tickets\n  EX as of [^,\n]*\d\d:\d\d, 6 hours old: what changed since isn't here\.")

    def test_mine_asks_the_store_for_mine(self):
        code, out, _ = self.run_cli("tracker", "--mine")
        self.assertEqual(code, 0)
        self.assertEqual(self.store.command.asked.get("assignee"), "me")
        self.assertEqual(self.store.command.asked.get("open"), "true")
        self.assertNotIn("EX-14", out)

    def test_ghost_and_all(self):
        self.run_cli("tracker", "--ghost", "@ci-doctor", "--all")
        self.assertEqual((self.store.command.asked.get("assignee"), self.store.command.asked.get("open")), ("ghost:ci_doctor", "false"))
        self.run_cli("tracker", "--ghost", "fandroid", "--all")       # an old lore id: the cast ghost it became
        self.assertEqual(self.store.command.asked.get("assignee"), "ghost:" + W.LEGACY["fandroid"])

    def test_refusals(self):
        self.assertEqual(self.run_cli("tracker", "--mine", "--ghost", "fandroid")[0], 2)
        self.assertEqual(self.run_cli("tracker", "--ghost", "Not An Id")[0], 2)

    def test_json(self):
        code, out, _ = self.run_cli("tracker", "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["kind"]), (0, "ghosts.tracker"))
        self.assertEqual(doc["modules"][0]["percent"], 25)

    def test_an_older_store_says_so(self):
        self.store.command.tracker = False
        code, _out, err = self.run_cli("tracker")
        self.assertNotEqual(code, 0)
        self.assertIn("no tracker yet", err)

    def test_the_command_center_shows_your_tickets_and_what_is_due(self):
        _, out, _ = self.run_cli()
        self.assertIn("Your tickets (1)", out)
        self.assertIn("EX-12", out)
        self.assertIn("your ticket is due", out)

    def test_the_calendar_shows_due_dates_and_cycle_ends(self):
        _, out, _ = self.run_cli("calendar")
        self.assertIn("all day [Example Co] EX-12 due: Ship the settings page", out)
        self.assertIn("Cycle 4 ends · 5 of 12 done (42%)", out)
        self.assertIn("all day [Example Co] 23 tickets due · EX-20, EX-21, EX-22, …", out)

    def test_the_crew_shows_each_plate(self):
        _, out, _ = self.run_cli("crew")
        self.assertIn("on its plate: 1 ticket, 1 started, 1 due soon (EX-12)", out)
        self.assertIn("Any ghost: 15 tickets, 2 started, 3 due soon (EX-30)", out)

    def test_words(self):
        self.assertEqual(W.need_view({"kind": "intake"})["word"], "a proposal in intake")
        self.assertEqual(W.calendar_view({"kind": "cycle_end", "done": 3, "total": 4})["progress"], "3 of 4 done (75%)")
        self.assertEqual(W.plate_words(W.plate_view({})), "")


if __name__ == "__main__":
    unittest.main()
