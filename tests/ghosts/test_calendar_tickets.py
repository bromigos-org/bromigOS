"""`bromigos ghosts calendar`: a ticket's due date is followed by the ticket's address in its
tracker (Plane, Linear), whole, so it can be opened. From the session store's calendar answer in
homelab/tests/fixtures/shift/overview.json (placeholder data in the store's shape, with each
ticket's `url`); a day's folded line names many tickets and gets no address.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_calendar_tickets.py
"""
import json
import os
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

import bromigos_ghosts as G

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "overview.json")
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc).timestamp()


class CalendarTickets(unittest.TestCase):
    def setUp(self):
        self.tz = mock.patch.dict(os.environ, {"TZ": "UTC"})
        self.tz.start()
        time.tzset()
        with open(FIXTURE, encoding="utf-8") as f:
            self.doc = json.load(f)["calendar"]

    def tearDown(self):
        self.tz.stop()
        time.tzset()

    def test_a_due_ticket_is_followed_by_its_address(self):
        lines = G.render_calendar(self.doc, "week", NOW).splitlines()
        at = next(n for n, l in enumerate(lines) if "EX-12 due: Ship the settings page" in l)
        self.assertEqual(lines[at + 1].strip(), "https://tracker.example.com/example-co/browse/EX-12/")
        mine = next(n for n, l in enumerate(lines) if "EX-13 due: Sign the hosting contract" in l)
        self.assertEqual(lines[mine + 1].strip(), "https://tracker.example.com/example-co/browse/EX-13/")

    def test_a_folded_day_and_a_ticket_without_an_address_get_none(self):
        lines = G.render_calendar(self.doc, "week", NOW).splitlines()
        fold = next(n for n, l in enumerate(lines) if "23 tickets due" in l)
        self.assertNotIn("https://", lines[fold + 1])
        for i in self.doc["items"]:
            if i.get("ref") == "EX-12":
                i["url"] = "javascript:alert(1)"          # never an address the tracker didn't give as https
        lines = G.render_calendar(self.doc, "week", NOW).splitlines()
        at = next(n for n, l in enumerate(lines) if "EX-12 due:" in l)
        self.assertNotIn("javascript", "\n".join(lines))
        self.assertFalse(lines[at + 1].strip().startswith("http"))


if __name__ == "__main__":
    unittest.main()
