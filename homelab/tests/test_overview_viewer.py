"""The Command Center as one signed-in person sees it (bromigos_homelab.overview.for_viewer): the
service port gives each member's own due tickets apart with `for` (their subs); the board shows
the viewer's as theirs and folds anyone else's back into the day's line, and never shows `for`."""

import json
import unittest

from bromigos_homelab import overview as O

NICK, LOUIE = "f5745934-3ae8-46b1-a115-479a0ab1067e", "d15dadd7-4346-424c-9996-e84a0a1af255"


def line(ref, owners, date="2026-12-06", state="due"):
    return {"company": "bromigos", "kind": "due", "at": 1, "date": date, "title": f"{ref} title", "ref": ref, "state": state,
            "folded": False, "yours": False, "count": None, "refs": [ref], "for": owners}


def doc():
    fold = {"company": "bromigos", "kind": "due", "at": 1, "date": "2026-12-06", "title": "21 tickets due", "state": "due", "folded": True,
            "yours": False, "count": 21, "refs": ["BROMI-20", "BROMI-21"], "ref": None, "for": []}
    return {"calendar": [fold, line("BROMI-45", [NICK]), line("BROMI-16", [NICK]), line("BROMI-99", [LOUIE]),
                         line("BROMI-8", [LOUIE], date="2026-11-28", state="overdue"), line("BROMI-77", [LOUIE], date="2026-12-09")],
            "upcoming": [line("BROMI-45", [NICK])]}


class TicketLists(unittest.TestCase):
    def test_how_old_each_list_is_cleaned(self):
        row = {"company": "bromigos", "tracker": "plane", "project": "BROMI", "synced_at": "2026-12-16T21:23:41Z", "age_minutes": 361,
               "age": "6 hours", "stale": True}
        command = O.clean_command({"companies": [{"slug": "bromigos", "name": "Bromigos"}], "ticket_lists": [
            row, dict(row, company="other"), dict(row, project="<b>"), "no", dict(row, project="OPS", stale="yes", age=None)]})
        self.assertEqual(command["ticket_lists"], [
            {"company": "bromigos", "project": "BROMI", "synced_at": "2026-12-16T21:23:41Z", "age": "6 hours", "stale": True},
            {"company": "bromigos", "project": "OPS", "synced_at": "2026-12-16T21:23:41Z", "age": "", "stale": False}])
        self.assertEqual(O.merge([{"got": {"command": command}}])["ticket_lists"], command["ticket_lists"])
        self.assertEqual(O.clean_command({"companies": []})["ticket_lists"], [], "a store from before the ages")


class ForViewer(unittest.TestCase):
    def test_the_viewers_own_tickets_are_theirs(self):
        seen = O.for_viewer(doc(), NICK)
        mine = [i["ref"] for i in seen["calendar"] if i.get("yours")]
        self.assertEqual(mine, ["BROMI-45", "BROMI-16"])
        self.assertEqual([i.get("yours") for i in seen["upcoming"]], [True])

    def test_anyone_elses_fold_back_into_the_day(self):
        seen = O.for_viewer(doc(), NICK)
        fold = next(i for i in seen["calendar"] if i.get("folded") and i["date"] == "2026-12-06")
        self.assertEqual((fold["count"], fold["title"], fold["refs"]), (22, "22 tickets due", ["BROMI-20", "BROMI-21", "BROMI-99"]))
        alone = next(i for i in seen["calendar"] if i.get("folded") and i["date"] == "2026-12-09")
        self.assertEqual((alone["count"], alone["title"], alone["refs"], alone["ref"]), (1, "1 ticket due", ["BROMI-77"], None))
        self.assertIn("BROMI-8", [i.get("ref") for i in seen["calendar"] if not i.get("folded")], "overdue stays apart for everyone")
        self.assertNotIn("for", json.dumps(seen), "whose a ticket is never reaches the browser")

    def test_no_account_sees_no_one_as_theirs(self):
        seen = O.for_viewer(doc(), None)
        self.assertFalse([i for i in seen["calendar"] if i.get("yours")])
        fold = next(i for i in seen["calendar"] if i.get("folded") and i["date"] == "2026-12-06")
        self.assertEqual(fold["count"], 24)

    def test_cleaning_keeps_for_as_subs(self):
        item = O._cal_item(dict(line("BROMI-45", [NICK, "not a sub", 7]), at="2026-12-06T08:00:00Z"), {"bromigos"})
        self.assertEqual(item["for"], [NICK])


if __name__ == "__main__":
    unittest.main()
