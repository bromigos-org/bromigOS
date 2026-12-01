"""The shift window's calendar (bromigos_shiftcc): a ticket's due date names its ticket and opens
it in the company's tracker (Plane, Linear); a day's folded due dates and every other item keep
opening their session. From the session store's calendar answer in
homelab/tests/fixtures/shift/overview.json (placeholder data, with each ticket's `url`).
Nothing is drawn: the words and the link come from module functions.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_calendar_tickets.py'
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "overview.json")

import bromigos_shiftcc as CC  # noqa: E402


@unittest.skipIf(CC.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class CalendarTickets(unittest.TestCase):
    def setUp(self):
        with open(FIXTURE, encoding="utf-8") as f:
            items, _ = CC.S.cal_items(json.load(f)["calendar"])
        self.by = {(i["kind"], i["ref"] or i["title"]): i for i in items}

    def test_a_due_ticket_names_and_opens_its_ticket(self):
        due = self.by[("due", "EX-12")]
        self.assertEqual(CC.event_title(due), "EX-12 due: Ship the settings page")
        self.assertEqual(CC.ticket_link(due), "https://tracker.example.com/example-co/browse/EX-12/")
        mine = self.by[("due", "EX-13")]
        self.assertEqual(CC.event_title(mine), "Yours: EX-13 due: Sign the hosting contract")
        self.assertEqual(CC.ticket_link(mine), "https://tracker.example.com/example-co/browse/EX-13/")

    def test_a_folded_day_and_other_items_keep_their_session(self):
        fold = self.by[("due", "23 tickets due")]
        self.assertEqual((CC.event_title(fold), CC.ticket_link(fold)), ("23 tickets due", ""))
        for (kind, _), i in self.by.items():
            if kind != "due":
                self.assertEqual(CC.ticket_link(i), "")
                self.assertEqual(CC.event_title(i), i["title"])

    def test_only_an_https_address_opens(self):
        bad = CC.S.cal_items({"items": [{"company": "example-co", "kind": "due", "at": "2026-12-02T08:00:00Z", "ref": "EX-9",
                                         "title": "x", "url": "file:///etc/passwd"}], "companies": [{"slug": "example-co"}]})[0][0]
        self.assertEqual(CC.ticket_link(bad), "")


if __name__ == "__main__":
    unittest.main()
