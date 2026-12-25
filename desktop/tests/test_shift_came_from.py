"""The shift window's "Came from": the session a session came from, such as the ghost's session an
owner took the wheel of (taking the wheel opens a child of the ghost's session), as a button that
opens it in the same window.

The store names the parent in the session detail's `parent_session_id`. What the real store does
with the parent's own detail read, `GET /v1/t/{tenant}/sessions/{id}`, as read in
bromigos-org/ghost-shift at d8328f0 (the public copy of the session store; the same reading as
tests/ghosts/test_linked_sessions.py): 400 for an id that isn't `ses_` and 26 of
`[0-9a-hjkmnp-tv-z]` or for any query (sessions/sessions.py:11656-11659), 404 for a session the
tenant doesn't hold (sessions.py:11651-11664), and 401 for a token it doesn't take, before the
route runs (sessions.py:12177-12193). `Store` below answers the shift's real StoreSource
(homelab/lib/bromigos_homelab/shift.py) at that HTTP level, refusing each of those, and
`StoreRefuses` checks it does. The demo's FixtureSource is the other real source the window reads.

The button is checked on real GTK 4 (skipped without a display; CI's desktop tests run under
xvfb-run):

    cd desktop && PYTHONPATH=lib xvfb-run -a python3 -m unittest tests/test_shift_came_from.py
"""
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gtk
    HAVE_GTK = Gtk.init_check() and Gdk.Display.get_default() is not None
except (ImportError, ValueError):
    HAVE_GTK = False

import bromigos_popup as P  # noqa: E402
import bromigos_shiftdesk as D  # noqa: E402
import bromigos_shiftwin as SW  # noqa: E402

S = D.S
TENANT = "example-co"
GHOST = "ses_0gh0st0parent0000000000000"     # GS-20: a ghost's fleet task
WHEEL = "ses_0whee10chdb000000000000000"     # GS-21: the owner at its wheel
GONE = "ses_0g0ne0d0000000000000000000"      # a session this account can't open
STORE_ID = re.compile(r"ses_[0-9a-hjkmnp-tv-z]{26}")     # the store's ids (sessions.py:260)
TOKEN = "reader-placeholder"

GHOST_ROW = {"session_id": GHOST, "short_id": "GS-20", "kind": "fleet_task",
             "title": "Make the backup page say when the last backup ran",
             "snapshot": {"lane": "working", "phrase": "Writing the change"}, "ghost": {"id": "fandroid"},
             "parent_session_id": None, "updated_at": "2026-11-28T11:00:00Z"}
WHEEL_ROW = {"session_id": WHEEL, "short_id": "GS-21", "kind": "interactive", "title": "At the wheel of GS-20",
             "snapshot": {"lane": "done", "phrase": "Handed back"}, "ghost": None,
             "parent_session_id": GHOST, "updated_at": "2026-11-28T10:20:00Z"}


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Store:
    """The store's detail route at the HTTP level, for StoreSource's `opener`: what it holds, and
    the real route's refusals (module docstring)."""

    def __init__(self, *rows):
        self.rows = {r["session_id"]: r for r in rows}
        self.reads = []

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        self.reads.append(url.path + ("?" + url.query if url.query else ""))

        def refuse(code):
            raise urllib.error.HTTPError(req.full_url, code, "refused", {}, io.BytesIO(b"{}"))
        if req.get_header("Authorization") != "Bearer " + TOKEN:
            refuse(401)
        m = re.fullmatch(r"/v1/t/([a-z0-9-]+)/sessions/([^/]+)", url.path)
        if not m:
            refuse(404)
        sid = urllib.parse.unquote(m[2])
        if url.query or not STORE_ID.fullmatch(sid):
            refuse(400)
        if m[1] != TENANT or sid not in self.rows:
            refuse(404)
        row = dict(self.rows[sid])
        return _Answer(json.dumps({"schema": 1, "session": row, "work": {"title": row["title"]}, "attempts": [],
                                   "provider_refs": []}).encode())


def _source(store, token=TOKEN):
    return S.StoreSource("http://store.invalid", token=token, opener=store)


@unittest.skipUnless(S is not None, "needs the shift's reader (homelab/lib)")
class StoreRefuses(unittest.TestCase):
    """The stand-in is no kinder than the real detail route."""

    def test_it_answers_what_it_holds(self):
        self.assertEqual(_source(Store(GHOST_ROW)).session(TENANT, GHOST)["short_id"], "GS-20")

    def test_an_id_that_isnt_the_stores_is_400(self):
        with self.assertRaises(S.ShiftError) as e:
            _source(Store(GHOST_ROW)).session(TENANT, "not-an-id")
        self.assertEqual(e.exception.code, 2)

    def test_what_it_doesnt_hold_or_another_company_is_404(self):
        for tenant, sid in ((TENANT, GONE), ("other-co", GHOST)):
            with self.assertRaises(S.ShiftError) as e:
                _source(Store(GHOST_ROW)).session(tenant, sid)
            self.assertEqual(e.exception.code, 3)

    def test_a_token_it_doesnt_take_is_401_first(self):
        with self.assertRaises(S.ShiftError) as e:
            _source(Store(GHOST_ROW), token="another").session(TENANT, "not-an-id")
        self.assertEqual(e.exception.code, 3)


@unittest.skipUnless(S is not None, "needs the shift's reader (homelab/lib)")
class CameFrom(unittest.TestCase):
    def test_the_wheels_session_names_the_ghosts(self):
        store = Store(GHOST_ROW, WHEEL_ROW)
        src = _source(store)
        got = SW.came_from(src, TENANT, src.session(TENANT, WHEEL))
        self.assertEqual(got, {"id": GHOST, "short": "GS-20", "title": GHOST_ROW["title"]})
        self.assertEqual(store.reads, [f"/v1/t/{TENANT}/sessions/{WHEEL}", f"/v1/t/{TENANT}/sessions/{GHOST}"])

    def test_the_parents_title_follows_the_store(self):
        store = Store(GHOST_ROW, WHEEL_ROW)
        store.rows[GHOST] = dict(GHOST_ROW, title="Say when the last backup ran")
        self.assertEqual(SW.came_from(_source(store), TENANT, WHEEL_ROW)["title"], "Say when the last backup ran")

    def test_no_parent_or_itself_is_nothing_and_reads_nothing(self):
        store = Store(GHOST_ROW, WHEEL_ROW)
        for s in (GHOST_ROW, dict(GHOST_ROW, parent_session_id=GHOST), dict(GHOST_ROW, parent_session_id=7)):
            self.assertIsNone(SW.came_from(_source(store), TENANT, s))
        self.assertEqual(store.reads, [])

    def test_a_parent_you_cant_open_is_hidden_never_its_id(self):
        for pid in (GONE, "not-an-id"):
            got = SW.came_from(_source(Store(WHEEL_ROW)), TENANT, dict(WHEEL_ROW, parent_session_id=pid))
            self.assertEqual(got, {"hidden": True})

    def test_a_store_that_doesnt_answer_is_unread(self):
        def down(req, timeout=None):
            raise urllib.error.URLError("refused")
        self.assertEqual(SW.came_from(_source(down), TENANT, WHEEL_ROW), {"unread": True})

    def test_the_demos_fixture_source_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"tenants": {TENANT: {"sessions": [GHOST_ROW, WHEEL_ROW], "events": {}}}}, f)
            src = S.FixtureSource(path)
            self.assertEqual(SW.came_from(src, TENANT, WHEEL_ROW)["short"], "GS-20")
            self.assertEqual(SW.came_from(src, TENANT, dict(WHEEL_ROW, parent_session_id=GONE)), {"hidden": True})

    def test_the_session_read_hands_the_parent_to_the_page(self):
        """The window's own read (Window._read_session) reads the parent with the session."""
        shown = []

        class Win:
            src, tenant = _source(Store(GHOST_ROW, WHEEL_ROW)), TENANT

            class GLib:
                @staticmethod
                def idle_add(fn, *a):
                    shown.append(a)

            @staticmethod
            def _extras(src, tenant, sid, evs):
                return None, []

            def _show_session(self, *a):
                pass
        Win.src.events = lambda tenant, sid, after=0: {"events": [], "next": None}
        start, threading.Thread.start = threading.Thread.start, threading.Thread.run
        try:
            SW.Window._read_session(Win(), WHEEL)
        finally:
            threading.Thread.start = start
        self.assertEqual(len(shown), 1)
        self.assertEqual(shown[0][0], WHEEL)
        self.assertEqual(shown[0][-1], {"id": GHOST, "short": "GS-20", "title": GHOST_ROW["title"]})


def _walk(w):
    yield w
    k = w.get_first_child()
    while k is not None:
        yield from _walk(k)
        k = k.get_next_sibling()


def _words(w):
    return " ".join(x.get_label() for x in _walk(w) if isinstance(x, Gtk.Label))


@unittest.skipUnless(S is not None and (HAVE_GTK or os.environ.get("BROMIGOS_REQUIRE_GTK") == "1"),
                     "needs GTK 4's Python bindings and a display")
class CameFromOnGtk(unittest.TestCase):
    """The row as the window builds it, on real GTK 4, clicked with GTK's own signal."""

    def setUp(self):
        self.assertTrue(HAVE_GTK, "BROMIGOS_REQUIRE_GTK=1, but GTK 4's Python bindings or a display are missing")
        opened = self.opened = []

        class Win:
            Gtk = Gtk

            def _label(self, text, cls="", tip=None, **kw):
                return P.Shell.label(self, text, cls, tip, **kw)

            def _select(self, sid, seq=None):
                opened.append(sid)
        Win._pill = SW.Window._pill
        self.win = Win()

    def test_a_click_opens_the_parent(self):
        row = SW.Window._came_from(self.win, {"id": GHOST, "short": "GS-20", "title": GHOST_ROW["title"]})
        self.assertIn("Came from", _words(row))
        buttons = [b for b in _walk(row) if isinstance(b, Gtk.Button)]
        self.assertEqual(len(buttons), 1)
        self.assertIn("GS-20 · Make the backup page say when the last backup ran", _words(buttons[0]))
        self.assertIn("bromigos ghosts show GS-20", buttons[0].get_tooltip_text())
        buttons[0].emit("clicked")
        self.assertEqual(self.opened, [GHOST])

    def test_one_you_cant_open_is_words_and_no_button(self):
        for parent, words in (({"hidden": True}, "a session you can't open"),
                              ({"unread": True}, "a session the store didn't send")):
            row = SW.Window._came_from(self.win, parent)
            self.assertIn(words, _words(row))
            self.assertEqual([b for b in _walk(row) if isinstance(b, Gtk.Button)], [])
            self.assertNotIn("ses_", _words(row))


if __name__ == "__main__":
    unittest.main()
