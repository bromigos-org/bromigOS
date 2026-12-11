"""The shift window's calendar (bromigos_shiftcc): a ticket's due date names its ticket and opens
it in the company's tracker (Plane, Linear); a day's folded due dates and every other item keep
opening their session. From the session store's calendar answer in
homelab/tests/fixtures/shift/overview.json (placeholder data, with each ticket's `url`).
The words and the link come from module functions; the clicks are pressed on the day, week and
month views as the module builds them, on a stand-in for GTK that refuses any call it doesn't know.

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


class _W:
    """A GTK widget stand-in: only the calls the calendar's views make; anything else fails."""
    def __init__(self, *a, **kw):
        self.kids, self.css, self.tip, self.on = [], set(), None, {}
    def append(self, w): self.kids.append(w)
    def attach(self, w, *_): self.kids.append(w)
    def set_child(self, w): self.kids = [w]
    def add_css_class(self, c): self.css.add(c)
    def set_tooltip_text(self, t): self.tip = t
    def set_has_frame(self, _): pass
    def set_hexpand(self, _): pass
    def set_valign(self, _): pass
    def set_size_request(self, *_): pass
    def set_policy(self, *_): pass
    def set_pixel_size(self, _): pass
    def connect(self, signal, fn):
        if not isinstance(self, _Gtk.Button) or signal != "clicked":
            raise AssertionError(f"{type(self).__name__} has no {signal!r} signal the calendar should use")
        self.on[signal] = fn


class _Gtk:
    class Box(_W): pass
    class Button(_W): pass
    class Grid(_W): pass
    class Label(_W): pass
    class ScrolledWindow(_W): pass
    class Image(_W):
        @staticmethod
        def new_from_icon_name(_): return _Gtk.Image()
    class Orientation: VERTICAL, HORIZONTAL = 1, 0
    class Align: CENTER = 3
    class PolicyType: NEVER, AUTOMATIC = 2, 1


class _Win:
    Gtk, GLib = _Gtk, None
    def __init__(self, now): self.now = now
    def clock(self): return self.now
    def _label(self, text, cls="", tip=None, **kw):
        lab = _Gtk.Label()
        lab.text = text
        return lab


def _walk(w):
    yield w
    for k in w.kids:
        yield from _walk(k)


def _words(w):
    return " ".join(x.text for x in _walk(w) if hasattr(x, "text"))


class CalendarClicks(unittest.TestCase):
    """Each view's due item, clicked: the ticket opens in the browser, a fold opens its session."""

    def setUp(self):
        with open(FIXTURE, encoding="utf-8") as f:
            cal = json.load(f)["calendar"]
        cal = dict(cal, items=[i for i in cal["items"] if i.get("kind") == "due"])   # the month shows 3 a day
        self.items, _ = CC.S.cal_items(cal)
        self.pages = CC.Pages(_Win(self.items[0]["at"]))
        self.spawned, self.opened = [], []
        self.pages.open = self.opened.append
        spawn, CC.D.spawn = CC.D.spawn, self.spawned.append
        self.addCleanup(setattr, CC.D, "spawn", spawn)
        open_url, CC.D.open_url = CC.D.open_url, lambda url: self.spawned.append(["open_url", url])
        self.addCleanup(setattr, CC.D, "open_url", open_url)

    def _click(self, view, words):
        start = CC.S.cal_days(self.items[0]["at"], 1)[0][1] - 86400   # the day before the first due date
        built = {"day": lambda: self.pages._day(self.items, start + 86400),
                 "week": lambda: self.pages._week(self.items, start),
                 "month": lambda: self.pages._month(self.items, start)}[view]()
        hits = [b for b in _walk(built) if isinstance(b, _Gtk.Button) and words in _words(b)]
        self.assertEqual(len(hits), 1, f"{view}: one button reading {words!r}")
        hits[0].on["clicked"](hits[0])
        return hits[0]

    def test_every_view_opens_the_ticket_in_the_browser(self):
        for view in ("day", "week", "month"):
            self.spawned.clear()
            b = self._click(view, "EX-12 due: Ship the settings page")
            self.assertEqual(self.spawned, [["open_url", "https://tracker.example.com/example-co/browse/EX-12/"]], view)
            self.assertIn("Click to open EX-12 in the company's tracker", b.tip)
            self.assertEqual(self.opened, [], view)

    def test_a_fold_opens_its_session(self):
        fold = next(i for i in self.items if i["folded"])
        self.assertTrue(fold["open"])
        for view in ("week",):              # the day view's start is the tickets' day, not the fold's
            self.opened.clear()
            self._click(view, "23 tickets due")
            self.assertEqual((self.spawned, self.opened), ([], [fold["open"]]), view)

    def test_an_item_with_no_address_opens_its_session(self):
        due = dict(next(i for i in self.items if i["ref"] == "EX-12"), url="")
        self.pages.open_item(due)
        self.assertEqual((self.spawned, self.opened), ([], [due["open"]]))

    def test_the_month_keeps_an_item_with_no_address_a_plain_row(self):
        # (the month counts a day's fold in its header and draws no row for it, as before)
        items = [dict(i, url="") if i["ref"] == "EX-12" else i for i in self.items]
        start = CC.S.cal_days(self.items[0]["at"], 1)[0][1] - 86400
        month = self.pages._month(items, start)
        self.assertIn("EX-12 due: Ship the settings page", _words(month))
        self.assertEqual([b for b in _walk(month) if isinstance(b, _Gtk.Button) and "EX-12" in _words(b)], [])

if __name__ == "__main__":
    unittest.main()
