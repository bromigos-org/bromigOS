"""The backup status card (lib/bromigos_backupstatus.py): the feature's name and its status are
props, and the card's words and drawing come from them alone. No service is read, so there is
no stand-in: the status is the input. Words runs without a display; Drawn builds the GTK card
(CI runs it under xvfb-run, as every desktop test)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../lib"))
import bromigos_backupstatus as B  # noqa: E402

NOW = 1_800_000_000
HOUR = 3600
NOT_HERE = re.compile(r"safehouse|overwatch", re.I)


class Words(unittest.TestCase):
    def card(self, kind, name="Wingman", **more):
        return B.card(name, dict(kind=kind, **more), now=NOW)

    def test_the_card_has_the_health_cards_shape(self):
        c = self.card("ok", last=NOW - 12 * 60)
        self.assertEqual(set(c), {"id", "title", "state", "word", "line", "command"})
        self.assertEqual((c["title"], c["state"], c["word"]), ("Wingman", "ok", "Fine"))
        self.assertEqual(c["line"], "The last copy was 12 minutes ago.")

    def test_the_name_is_the_prop(self):
        for name in ("Wingman", "Fallback", "Twin site"):
            c = self.card("full_copy", name=name)
            self.assertEqual(c["title"], name)
            self.assertTrue(c["line"].startswith(f"{name} needs a fresh full copy"), c["line"])

    def test_no_name_is_a_plain_word_never_blank(self):
        for name in (None, "", "   ", 7):
            self.assertEqual(self.card("ok", name=name)["title"], "Backups")

    def test_stale(self):
        c = self.card("stale", last=NOW - 30 * HOUR)
        self.assertEqual((c["state"], c["word"]), ("attention", "Look at this"))
        self.assertEqual(c["line"], "No copy for 1 day. The regular one hasn't run since.")
        self.assertEqual(self.card("stale", last=NOW - 50 * HOUR)["line"][:18], "No copy for 2 days")
        self.assertEqual(self.card("stale")["line"], "No copy for a while. The regular one hasn't run since.")

    def test_needs_a_fresh_full_copy(self):
        c = self.card("full_copy", last=NOW - 3 * HOUR)
        self.assertEqual((c["state"], c["word"]), ("problem", "Needs you"))
        self.assertEqual(c["line"], "Wingman needs a fresh full copy before it can carry on. The last copy was 3 hours ago.")

    def test_size_limit(self):
        c = self.card("size_limit", used=2_000_000_000_000, limit=2_000_000_000_000)
        self.assertEqual(c["state"], "problem")
        self.assertEqual(c["line"], "Wingman is at its size limit: 2.0 TB of its 2.0 TB limit. "
                                    "New files aren't copied until there's room.")
        self.assertEqual(self.card("size_limit")["line"],
                         "Wingman is at its size limit. New files aren't copied until there's room.")

    def test_offline(self):
        c = self.card("offline", last=NOW - 2 * HOUR)
        self.assertEqual((c["state"], c["word"]), ("attention", "Look at this"))
        self.assertEqual(c["line"], "Wingman is offline, so nothing is copied until it's back. The last copy was 2 hours ago.")

    def test_unknown_or_missing_is_never_fine(self):
        for status in (None, {}, {"kind": "ok!"}, {"kind": "unknown"}, "ok", {"kind": None}):
            c = B.card("Wingman", status, now=NOW)
            self.assertEqual((c["state"], c["word"]), ("unknown", "Can't tell"), status)
            self.assertEqual(c["line"], "Couldn't read the status of Wingman.")

    def test_bad_numbers_are_left_out_not_shown(self):
        c = self.card("offline", last="yesterday")
        self.assertEqual(c["line"], "Wingman is offline, so nothing is copied until it's back.")
        c = self.card("size_limit", used=-1, limit=True)
        self.assertNotIn("limit:", c["line"])

    def test_why_and_command_come_from_the_status(self):
        c = self.card("stale", last=NOW - 30 * HOUR, why="the computer was asleep", command="wingman status")
        self.assertEqual(c["line"], "No copy for 1 day. The regular one hasn't run since. The computer was asleep.")
        self.assertEqual(c["command"], "wingman status")
        self.assertEqual(self.card("ok")["command"], "")

    def test_the_only_feature_name_shown_is_the_one_given(self):
        """For every state, two cards that differ only in the name prop say the same words with
        that name swapped in: no state puts a name of its own in the title or the sentence."""
        full = {"last": NOW - 5 * HOUR, "used": 10 ** 12, "limit": 2 * 10 ** 12, "command": "status"}
        for kind in list(B.KINDS) + ["?"]:
            a = B.card("Wingman", dict(full, kind=kind), now=NOW)
            b = B.card("Sentry line", dict(full, kind=kind), now=NOW)
            self.assertEqual(a["title"], "Wingman", kind)
            self.assertEqual(b["title"], "Sentry line", kind)
            for key in ("line", "word", "state", "command"):
                self.assertEqual(a[key].replace("Wingman", "{name}"), b[key].replace("Sentry line", "{name}"),
                                 (kind, key))
            if kind in ("full_copy", "size_limit", "offline", "unknown", "?"):    # the states whose sentence names it
                self.assertIn("Wingman", a["line"], kind)
                self.assertIn("Sentry line", b["line"], kind)
            self.assertNotIn("Sentry line", a["line"], kind)
            self.assertNotIn("Wingman", b["line"], kind)

    def test_neither_old_name_is_shown_whatever_the_state(self):
        for name in (None, "", "Wingman"):
            for kind in list(B.KINDS) + ["?"]:
                c = B.card(name, {"kind": kind, "last": NOW - HOUR, "used": 1, "limit": 2}, now=NOW)
                self.assertIsNone(NOT_HERE.search(" ".join(map(str, c.values()))), (name, kind))

def labels(w):
    """Every Gtk.Label's text under w, in order."""
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    out = [w.get_label()] if isinstance(w, Gtk.Label) else []
    child = w.get_first_child()
    while child is not None:
        out += labels(child)
        child = child.get_next_sibling()
    return out


class Drawn(unittest.TestCase):
    def setUp(self):
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
        Gtk.init()
        self.Gtk = Gtk

    def test_the_card_draws_its_props(self):
        box = B.widget(self.Gtk, "Wingman", {"kind": "size_limit", "used": 10 ** 12, "limit": 10 ** 12,
                                             "command": "wingman status"}, now=NOW)
        self.assertEqual(labels(box), ["Wingman", "Needs you",
                                       "Wingman is at its size limit: 1.0 TB of its 1.0 TB limit. "
                                       "New files aren't copied until there's room.", "wingman status"])
        self.assertTrue(box.has_css_class("bw-health") and box.has_css_class("problem"))
        self.assertEqual(box.get_tooltip_text(), "Wingman: Needs you. " + box.card["line"])

    def test_another_name_draws_another_name(self):
        a = labels(B.widget(self.Gtk, "Fallback", {"kind": "offline"}, now=NOW))
        b = labels(B.widget(self.Gtk, "Twin site", {"kind": "offline"}, now=NOW))
        self.assertEqual(a[0], "Fallback")
        self.assertEqual(b[0], "Twin site")
        self.assertEqual(b[2], "Twin site is offline, so nothing is copied until it's back.")

    def test_without_a_command_there_is_no_command_line(self):
        box = B.widget(self.Gtk, "Wingman", {"kind": "ok", "last": NOW - 60}, now=NOW)
        self.assertEqual(labels(box), ["Wingman", "Fine", "The last copy was 1 minute ago."])
        self.assertTrue(box.has_css_class("ok"))

    def test_nothing_drawn_names_a_feature_it_was_not_given(self):
        for kind in list(B.KINDS):
            text = " ".join(labels(B.widget(self.Gtk, "", {"kind": kind}, now=NOW)))
            self.assertIsNone(NOT_HERE.search(text), kind)


if __name__ == "__main__":
    unittest.main()
