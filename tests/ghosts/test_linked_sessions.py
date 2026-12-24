"""`bromigos ghosts show`: a session's parent and the sessions that came from it, such as the
stretch an owner spent at a ghost's terminal (taking the wheel opens a child of the ghost's
session).

What the real store does, read in bromigos-org/ghost-shift at d8328f0c (2026-12-11), the public
copy of the session store, on 2026-12-23:

- The detail read, `GET /v1/t/{tenant}/sessions/{id}` (sessions/sessions.py:11651-11664), answers
  400 for an id that isn't `ses_` and 26 of `[0-9a-hjkmnp-tv-z]` (ids.ID_RE, sessions.py:260) and
  for any query string, and 404 when `Store.session` finds no such session in the tenant (also
  another company's). The fake store's own detail route answers 404 for an unknown id but takes any
  id and any query, so `Strict` below puts the real refusals in front of it.
- `Store.session` (sessions/sessions.py:3302-3330) answers the session row with `schema`, `anchor`,
  `endpoint`, `parent_session_id`, `capabilities`, `work`, `attempts`, `provider_refs`,
  `transcript` and `pages`; the route adds `edges`, `open_requests` and `seen_seq`. `detail()`
  below carries the same keys.
- The real detail answer of any session always has `short_id` ("GS-n") and `title` (the work's
  title or `overview.untitled`, sessions.py:3192-3193), as `detail()` below gives.
- `children` is not in that copy: neither `Store.session` nor the route sends it, and nothing in
  the copy works it out. So the test store never sends it: `Strict` below strips it from every
  detail answer, and its answers have exactly the copy's keys. The only source for `children` is
  issue #793's own text ("The session store now gives each session's parent (parent_session_id)
  and its children (children) in the session detail"); the private engine where it was added
  can't be read from here, and no live response was recorded. A test that needs it hands the
  issue's field to the client itself, on top of what the test store answered (`self.children`,
  added by `with_children` after `G.detail` reads the store), so no stand-in claims to send it.
  `test_a_detail_without_children` holds the client to the copy's answer, which has none. The
  rows' keys are the list's (`Store._session_row`, sessions.py:3184-3204, ROW_KEYS below); bare
  ids are tested too. Unverified against the live store.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_linked_sessions.py
"""
import json
import re
import urllib.parse
from unittest import mock

from test_ghosts import Base, G, fake

REAL_DETAIL = G.detail       # the client's own read, before a test adds the issue's field
STORE_ID = re.compile(r"ses_[0-9a-hjkmnp-tv-z]{26}")     # ids.ID_RE with the ses_ prefix
# The list row's keys the store sends for each child (Store._session_row, sessions.py:3191-3193).
ROW_KEYS = ("session_id", "short_id", "address", "kind", "title", "snapshot", "ghost", "last_seq",
            "updated_at", "opened_at", "closed_at")

GHOST = "ses_0gh0st0parent0000000000000"     # GS-20: a ghost's fleet task
WHEEL = "ses_0whee10chdb000000000000000"     # GS-21: the owner at its wheel
LATER = "ses_0whee10chdc000000000000000"     # GS-22: a second stretch at the wheel
GONE = "ses_0g0ne0d0000000000000000000"      # a session this account can't open (404)

GHOST_ROW = {"session_id": GHOST, "short_id": "GS-20", "address": f"{fake.COMPANY}/{GHOST}", "kind": "fleet_task",
             "title": "Make the backup page say when the last backup ran",
             "snapshot": {"lane": "working", "phrase": "Writing the change"},
             "ghost": {"id": "fandroid", "roster": "public"}, "last_seq": 0,
             "opened_at": "2026-11-28T09:00:00Z", "closed_at": None, "updated_at": "2026-11-28T11:00:00Z"}
WHEEL_ROW = {"session_id": WHEEL, "short_id": "GS-21", "address": f"{fake.COMPANY}/{WHEEL}", "kind": "interactive",
             "title": "At the wheel of GS-20", "snapshot": {"lane": "done", "phrase": "Handed back"},
             "ghost": None, "last_seq": 0, "opened_at": "2026-11-28T10:00:00Z", "closed_at": "2026-11-28T10:20:00Z",
             "updated_at": "2026-11-28T10:20:00Z"}
LATER_ROW = dict(WHEEL_ROW, session_id=LATER, short_id="GS-22", address=f"{fake.COMPANY}/{LATER}",
                 title="Back at the wheel of GS-20", snapshot={"lane": "working", "phrase": "At the wheel"},
                 closed_at=None)


def row(r):
    """A child as a row of the list's shape (ROW_KEYS)."""
    return {k: r[k] for k in ROW_KEYS}


def detail(row, parent=None):
    """A detail answer with the keys the real one has (Store.session and the route's additions).
    `children` is filled in when it is served, from the sessions that name this one as parent."""
    return {"schema": 1, "session": dict(row, parent_session_id=parent, capabilities={},
                                         anchor=None, endpoint=None),
            "work": {"work_id": None, "title": row["title"], "origin": "owner", "goal_quote": None,
                     "acceptance_ref": None, "origin_ref": None},
            "attempts": [], "provider_refs": [], "transcript": None, "pages": [],
            "edges": [], "open_requests": 0, "seen_seq": 0}


def strict(handler):
    """The fake's handler with the real detail route's refusals in front of it (400 for an id that
    isn't the store's, or any query), and no `children` in any answer, as the copy sends none."""
    class Strict(handler):
        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            parts = [urllib.parse.unquote(x) for x in u.path.split("/") if x]
            if len(parts) == 5 and parts[:2] == ["v1", "t"] and parts[3] == "sessions":
                if not STORE_ID.fullmatch(parts[4]) or u.query:
                    self.store.log(self.path, self.headers)
                    return self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "bad request"}})
                d = self.store.sessions.get(parts[4])
                if d is not None:
                    d.pop("children", None)
                    if isinstance(d.get("session"), dict):
                        d["session"].pop("children", None)
            return super().do_GET()
    return Strict


def with_children(read, children):
    """`G.detail` with the issue's `children` field added to what the store answered, for the
    sessions a test names. The store's own answer (and every refusal) is untouched."""
    def detail(store, slug, sid):
        s = read(store, slug, sid)
        if sid in children:
            s["children"] = list(children[sid])
        return s
    return detail


class Linked(Base):
    def setUp(self):
        super().setUp()
        self.children = {}
        self.srv.RequestHandlerClass = strict(self.srv.RequestHandlerClass)
        patch = mock.patch.object(G, "detail", with_children(G.detail, self.children))
        patch.start()
        self.addCleanup(patch.stop)
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GHOST)
        self.children[GHOST] = [row(WHEEL_ROW)]       # the field the issue describes
        for sid in (GHOST, WHEEL, LATER):
            self.store.events[sid] = []
            self.store.visible[sid] = 0

    def show(self, sid):
        code, out, err = self.run_cli("show", sid)
        self.assertEqual(code, 0, err)
        return out

    def section(self, out):
        self.assertIn("\nLinked sessions\n", out)
        return out.split("\nLinked sessions\n", 1)[1].split("\n\n", 1)[0]

    def test_the_ghosts_session_links_to_the_wheel(self):
        part = self.section(self.show(GHOST))
        self.assertIn("From here   GS-21  At the wheel of GS-20", part)
        self.assertIn("interactive session · closed", part)
        self.assertIn("bromigos ghosts show GS-21", part)
        self.assertNotIn("Came from", part)

    def test_the_wheels_session_links_back(self):
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   GS-20  Make the backup page say when the last backup ran", part)
        self.assertIn("fleet task", part)
        self.assertIn("Writing the change", part)
        self.assertIn("bromigos ghosts show GS-20", part)
        self.assertNotIn("From here", part)

    def test_the_link_opens_the_other_page(self):
        """Following each printed command lands on the other session, and back."""
        cmd = re.search(r"bromigos ghosts show (GS-\d+)", self.section(self.show(GHOST))).group(1)
        self.assertEqual(cmd, "GS-21")
        out = self.show(WHEEL)          # GS-21's page
        self.assertTrue(out.startswith("GS-21  At the wheel of GS-20"))
        self.assertIn("bromigos ghosts show GS-20", self.section(out))

    def test_a_detail_without_children(self):
        """The detail as the public copy of the store answers it: `parent_session_id` and no
        `children`. The way back still shows; the ghost's page has no links and doesn't fail."""
        del self.children[GHOST]
        self.assertNotIn("Linked sessions", self.show(GHOST))
        self.assertIn("Came from   GS-20  Make the backup page", self.section(self.show(WHEEL)))
        d = json.loads(self.run_cli("show", GHOST, "--json")[1])
        self.assertNotIn("children", d["session"])
        self.assertEqual(d["linked"], {"parent": None, "children": [], "more_children": 0})

    def test_children_beside_the_session_are_read(self):
        """The issue says only "in the session detail": `children` inside `session` or beside it,
        as `work` and `attempts` may be, both reach the page."""
        class Answer:
            def __init__(self, d):
                self.d = d

            def get(self, path):
                return self.d
        for d in ({"schema": 1, "session": dict(WHEEL_ROW, children=[WHEEL])},
                  {"schema": 1, "session": dict(WHEEL_ROW), "children": [WHEEL]}):
            self.assertEqual(REAL_DETAIL(Answer(d), fake.COMPANY, GHOST)["children"], [WHEEL])

    def test_children_are_named_in_the_order_sent(self):
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.children[GHOST] = [row(LATER_ROW), row(WHEEL_ROW)]
        part = self.section(self.show(GHOST))
        self.assertLess(part.index("GS-22"), part.index("GS-21"))

    def test_children_given_by_id_are_read_once_more(self):
        """When the store sends bare ids, each is a session it holds (it names children only by the
        parent link), so the detail route answers each; the client reads each one once."""
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.children[GHOST] = [WHEEL, LATER]
        part = self.section(self.show(GHOST))
        self.assertIn("From here   GS-21  At the wheel of GS-20", part)
        self.assertIn("            GS-22  Back at the wheel of GS-20", part)
        self.assertIn("At the wheel", part)
        reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith((f"/sessions/{WHEEL}", f"/sessions/{LATER}"))]
        self.assertEqual(len(reads), 2)

    def test_children_given_as_rows_are_not_read_again(self):
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.children[GHOST] = [row(WHEEL_ROW), row(LATER_ROW)]
        self.show(GHOST)
        reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith((f"/sessions/{WHEEL}", f"/sessions/{LATER}"))]
        self.assertEqual(reads, [])

    def test_a_parent_you_cant_open_is_said_in_words(self):
        """A parent link to a session the detail route answers 404 for (gone, or another company's)."""
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GONE)
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   a session you can't open", part)
        self.assertNotIn(GONE, part)
        self.assertNotIn("ses_", part)

    def test_a_child_gone_since_is_said_in_words(self):
        """A child id sent, then gone before the read (the route's 404)."""
        self.children[GHOST] = [GONE]
        part = self.section(self.show(GHOST))
        self.assertIn("From here   a session you can't open", part)
        self.assertNotIn("ses_", part)

    def test_no_links_no_section(self):
        self.children[GHOST] = []
        self.assertNotIn("Linked sessions", self.show(GHOST))

    def test_a_session_never_links_to_itself_or_twice(self):
        """Not what a store should send (a session as its own parent or child): the client drops it."""
        self.store.sessions[GHOST] = detail(GHOST_ROW, parent=GHOST)
        self.children[GHOST] = [GHOST, row(WHEEL_ROW), WHEEL]
        part = self.section(self.show(GHOST))
        self.assertNotIn("Came from", part)
        self.assertEqual(part.count("GS-21  At the wheel"), 1)

    def test_many_children_are_counted(self):
        for n in range(24):
            sid = "ses_" + f"{n:026d}"
            self.store.sessions[sid] = detail(dict(WHEEL_ROW, session_id=sid, short_id=f"GS-{100 + n}",
                                                   opened_at=f"2026-11-28T11:{n:02d}:00Z"), parent=GHOST)
        self.children[GHOST] = [row(WHEEL_ROW)] + [row(self.store.sessions["ses_" + f"{n:026d}"]["session"]) for n in range(24)]
        part = self.section(self.show(GHOST))
        self.assertEqual(part.count("bromigos ghosts show GS-"), G.LINKED_MOST)
        self.assertIn("and 5 more", part)

    def test_escapes_in_a_linked_title_are_cleaned(self):
        self.store.sessions[GHOST] = detail(dict(GHOST_ROW, title="Fix \x1b]52;c;aGk=\x07the \x1b[31mpage"))
        part = self.section(self.show(WHEEL))
        self.assertNotIn("\x1b", part)
        self.assertIn("Fix the page", part)

    def test_an_id_the_store_refuses_or_cant_find(self):
        """The client's exit codes for the detail route's 400 (2) and 404 (3)."""
        for sid in (GHOST, WHEEL, LATER, GONE):
            self.assertTrue(STORE_ID.fullmatch(sid), sid)
        bad = "ses_" + "i" * 26                     # i is not in the store's alphabet
        self.store.sessions[bad] = detail(dict(GHOST_ROW, session_id=bad))
        self.assertEqual(self.run_cli("show", bad)[0], 2)               # 400
        self.assertEqual(self.run_cli("show", GONE)[0], 3)              # 404

    def test_a_child_the_store_refuses_is_said_in_words(self):
        """An id the detail route answers 400 for costs one line, not the page."""
        bad = "ses_" + "u" * 26
        self.children[GHOST] = [bad, row(WHEEL_ROW)]
        part = self.section(self.show(GHOST))
        self.assertIn("From here   a session you can't open", part)
        self.assertIn("GS-21  At the wheel of GS-20", part)
        self.assertNotIn("ses_", part)

    def test_links_are_read_without_a_query(self):
        """The real detail route refuses any query string: the client sends none on a linked read."""
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.children[GHOST] = [WHEEL, LATER]
        self.show(GHOST)
        reads = [p for p, _ in self.store.requests if "/sessions/" in p and p.split("?")[0].rsplit("/", 1)[1] == LATER]
        self.assertEqual(reads and [p for p in reads if "?" in p], [])
        self.assertEqual(len(reads), 1)

    def test_json_parent_is_read_from_the_store(self):
        """The child's detail holds only the parent's id; the parent's name in --json comes from one
        more read of the parent, so it follows the store: rename the parent there and it changes here."""
        self.assertNotIn(GHOST_ROW["title"], json.dumps(self.store.sessions[WHEEL]))
        names = []
        for title in ("Make the backup page say when the last backup ran", "Say when the last backup ran"):
            self.store.sessions[GHOST]["session"]["title"] = title
            self.store.requests.clear()
            code, out, _ = self.run_cli("show", WHEEL, "--json")
            self.assertEqual(code, 0)
            d = json.loads(out)
            self.assertEqual(d["session"]["parent_session_id"], GHOST)
            parent = d["linked"]["parent"]
            self.assertEqual(set(parent), {"session_id", "short_id", "title", "kind", "ghost", "phrase", "closed_at"})
            names.append(parent["title"])
            self.assertEqual(len([p for p, _ in self.store.requests if p.endswith(f"/sessions/{GHOST}")]), 1)
        self.assertEqual(names, ["Make the backup page say when the last backup ran", "Say when the last backup ran"])

    def test_json_children_follow_the_store(self):
        """The ghost's --json lists the wheel's session, then a second stretch once the store has one."""
        d = json.loads(self.run_cli("show", GHOST, "--json")[1])
        self.assertEqual([(k["short_id"], k["kind"]) for k in d["linked"]["children"]], [("GS-21", "interactive")])
        self.assertIsNone(d["linked"]["parent"])
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.children[GHOST] = [row(WHEEL_ROW), row(LATER_ROW)]
        d = json.loads(self.run_cli("show", GHOST, "--json")[1])
        self.assertEqual([k["short_id"] for k in d["linked"]["children"]], ["GS-21", "GS-22"])
        self.assertEqual(d["linked"]["more_children"], 0)

    def test_json_hides_a_parent_you_cant_open(self):
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GONE)
        d = json.loads(self.run_cli("show", WHEEL, "--json")[1])
        self.assertEqual(d["linked"]["parent"], {"hidden": True})
        self.assertNotIn(GONE, json.dumps(d["linked"]))


if __name__ == "__main__":
    import unittest
    unittest.main()
