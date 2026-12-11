"""The shift window's calendar (bromigos_shiftcc) on real GTK 4: the day, week and month views
built as the window builds them, each due item's button found in the real widget tree, clicked
with GTK's own "clicked" signal, and where it goes checked. A ticket's due date opens the ticket
in the browser; a day's folded due dates open their session; a month row with no address is no
button. The same clicks as test_shift_calendar_tickets.py, without its stand-in for GTK. From the
session store's calendar answer in homelab/tests/fixtures/shift/overview.json (placeholder data).

Needs GTK 4's Python bindings and a display; skipped without them. With no display:

    cd desktop && PYTHONPATH=lib xvfb-run -a python -m unittest tests/test_shift_calendar_gtk.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "overview.json")

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib, Gtk
    # GTK 4 builds no widget without a display (it crashes the process), so look first
    HAVE_GTK = Gtk.init_check() and Gdk.Display.get_default() is not None
except (ImportError, ValueError):
    HAVE_GTK = False

import bromigos_popup as P  # noqa: E402
import bromigos_shiftcc as CC  # noqa: E402

TICKET = "https://tracker.example.com/example-co/browse/EX-12/"


class _Win:
    """The parts of the shift window (bromigos_shiftwin.ShiftWindow) that the calendar's views
    use: real GTK, its clock, and its labels as the popup shell makes them."""

    def __init__(self, now):
        self.Gtk, self.GLib, self.now = Gtk, GLib, now

    def clock(self):
        return self.now

    def _label(self, text, cls="", tip=None, **kw):
        return P.Shell.label(self, text, cls, tip, **kw)


def _walk(w):
    yield w
    k = w.get_first_child()
    while k is not None:
        yield from _walk(k)
        k = k.get_next_sibling()


def _words(w):
    return " ".join(x.get_label() for x in _walk(w) if isinstance(x, Gtk.Label))


# CI (desktop-tests.yml) sets BROMIGOS_REQUIRE_GTK=1 and gives it a display: there a missing GTK
# or display fails the four tests instead of skipping them, so the real widgets are always run.
@unittest.skipUnless(HAVE_GTK or os.environ.get("BROMIGOS_REQUIRE_GTK") == "1", "needs GTK 4's Python bindings and a display")
class CalendarClicksOnGtk(unittest.TestCase):
    def setUp(self):
        self.assertTrue(HAVE_GTK, "BROMIGOS_REQUIRE_GTK=1, but GTK 4's Python bindings or a display are missing")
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
        self.start = CC.S.cal_days(self.items[0]["at"], 1)[0][1] - 86400   # the day before the first due date

    def _view(self, view, items=None):
        items = self.items if items is None else items
        return {"day": lambda: self.pages._day(items, self.start + 86400),
                "week": lambda: self.pages._week(items, self.start),
                "month": lambda: self.pages._month(items, self.start)}[view]()

    def _buttons(self, built, words):
        return [b for b in _walk(built) if isinstance(b, Gtk.Button) and words in _words(b)]

    def test_every_view_opens_the_ticket_in_the_browser(self):
        for view in ("day", "week", "month"):
            self.spawned.clear()
            built = self._view(view)
            self.assertIn("EX-12 due: Ship the settings page", _words(built), view)
            hits = self._buttons(built, "EX-12 due: Ship the settings page")
            self.assertEqual(len(hits), 1, f"{view}: one button reading the ticket's due line")
            hits[0].emit("clicked")
            self.assertEqual(self.spawned, [["open_url", TICKET]], view)
            self.assertIn("Click to open EX-12 in the company's tracker", hits[0].get_tooltip_text())
            self.assertEqual(self.opened, [], view)

    def test_a_fold_opens_its_session(self):
        fold = next(i for i in self.items if i["folded"])
        hits = self._buttons(self._view("week"), "23 tickets due")
        self.assertEqual(len(hits), 1)
        hits[0].emit("clicked")
        self.assertEqual((self.spawned, self.opened), ([], [fold["open"]]))

    def test_the_month_keeps_an_item_with_no_address_a_plain_row(self):
        items = [dict(i, url="") if i["ref"] == "EX-12" else i for i in self.items]
        month = self._view("month", items)
        self.assertIn("EX-12 due: Ship the settings page", _words(month))
        self.assertEqual(self._buttons(month, "EX-12"), [])

    def test_a_week_item_with_no_address_opens_its_session(self):
        items = [dict(i, url="") if i["ref"] == "EX-12" else i for i in self.items]
        due = next(i for i in items if i["ref"] == "EX-12")
        hits = self._buttons(self._view("week", items), "EX-12 due: Ship the settings page")
        self.assertEqual(len(hits), 1)
        hits[0].emit("clicked")
        self.assertEqual((self.spawned, self.opened), ([], [due["open"]]))


if __name__ == "__main__":
    unittest.main()
