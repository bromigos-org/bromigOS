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
- A child is a session whose `parent_session_id` names the parent: that is the only link the store
  keeps (migrations/001_init.sql:51), and the store reads children by it (sessions/attention.py:85,
  "WHERE tenant_id = %s AND parent_session_id = %s"). So the test store works `children` out of the
  sessions it holds, the same way, at the moment it answers: it can't name a child the real store
  wouldn't, and a child it names opens on the detail route because it is a session the store holds.
  The real detail of any session it holds always has `short_id` ("GS-n") and `title` (the work's
  title or `overview.untitled`, sessions.py:3192-3193), as `detail()` below gives.
- `children` itself isn't in that copy: the store added it after 2026-12-11, and the issue names only
  the field. It is sent here as rows of the list's shape (`Store._session_row`, sessions.py:3184-3204,
  the keys in ROW_KEYS) or, with `ids=True`, as bare session ids; both forms are tested.
  Unverified against the live store. Tests that hand the client something the store would not
  derive (an id it refuses, a session gone since) say so and set `children_sent` directly.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_linked_sessions.py
"""
import json
import re
import urllib.parse

from test_ghosts import Base, G, fake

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


def detail(row, parent=None):
    """A detail answer with the keys the real one has (Store.session and the route's additions).
    `children` is filled in when it is served, from the sessions that name this one as parent."""
    return {"schema": 1, "session": dict(row, parent_session_id=parent, capabilities={},
                                         anchor=None, endpoint=None),
            "work": {"work_id": None, "title": row["title"], "origin": "owner", "goal_quote": None,
                     "acceptance_ref": None, "origin_ref": None},
            "attempts": [], "provider_refs": [], "transcript": None, "pages": [],
            "edges": [], "open_requests": 0, "seen_seq": 0}


def children_of(store, sid, ids=False):
    """What the store answers in `children`: every session it holds whose parent is `sid`, oldest first."""
    kids = sorted((d["session"] for d in store.sessions.values()
                   if isinstance(d.get("session"), dict) and d["session"].get("parent_session_id") == sid
                   and d["session"].get("session_id") != sid),
                  key=lambda r: (r.get("opened_at") or "", r["session_id"]))
    return [k["session_id"] if ids else {key: k.get(key) for key in ROW_KEYS} for k in kids]


def strict(handler, opts):
    """The fake's handler with the real detail route's refusals in front of it, and `children`
    worked out from the parent links the way the store does."""
    class Strict(handler):
        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            parts = [urllib.parse.unquote(x) for x in u.path.split("/") if x]
            if len(parts) == 5 and parts[:2] == ["v1", "t"] and parts[3] == "sessions":
                if not STORE_ID.fullmatch(parts[4]) or u.query:
                    self.store.log(self.path, self.headers)
                    return self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "bad request"}})
                d = self.store.sessions.get(parts[4])
                if d is not None and isinstance(d.get("session"), dict):
                    sent = opts["children_sent"].get(parts[4])
                    d["session"]["children"] = list(sent) if sent is not None else children_of(self.store, parts[4], opts["ids"])
            return super().do_GET()
    return Strict


class Linked(Base):
    def setUp(self):
        super().setUp()
        self.opts = {"ids": False, "children_sent": {}}
        self.srv.RequestHandlerClass = strict(self.srv.RequestHandlerClass, self.opts)
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GHOST)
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

    def test_the_stand_in_names_children_by_parent_link(self):
        """The test store's `children` is the sessions whose parent is this one, as the store reads
        them (attention.py:85): a session with no child has none, and a new child appears by itself."""
        self.assertEqual(children_of(self.store, WHEEL), [])
        self.assertEqual([k["session_id"] for k in children_of(self.store, GHOST)], [WHEEL])
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.assertEqual([k["session_id"] for k in children_of(self.store, GHOST)], [WHEEL, LATER])
        self.assertEqual(set(children_of(self.store, GHOST)[0]), set(ROW_KEYS))

    def test_children_given_by_id_are_read_once_more(self):
        """When the store sends bare ids, each is a session it holds (it names children only by the
        parent link), so the detail route answers each; the client reads each one once."""
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.opts["ids"] = True
        part = self.section(self.show(GHOST))
        self.assertIn("From here   GS-21  At the wheel of GS-20", part)
        self.assertIn("            GS-22  Back at the wheel of GS-20", part)
        self.assertIn("At the wheel", part)
        reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith((f"/sessions/{WHEEL}", f"/sessions/{LATER}"))]
        self.assertEqual(len(reads), 2)

    def test_children_given_as_rows_are_not_read_again(self):
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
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
        """Not what the store derives: a child id sent, then gone before the read (the route's 404)."""
        self.opts["children_sent"][GHOST] = [GONE]
        part = self.section(self.show(GHOST))
        self.assertIn("From here   a session you can't open", part)
        self.assertNotIn("ses_", part)

    def test_no_links_no_section(self):
        del self.store.sessions[WHEEL]
        self.assertNotIn("Linked sessions", self.show(GHOST))

    def test_a_session_never_links_to_itself_or_twice(self):
        """Not what the store derives (it never names a session its own child): sent as-is."""
        self.store.sessions[GHOST] = detail(GHOST_ROW, parent=GHOST)
        self.opts["children_sent"][GHOST] = [GHOST, {k: WHEEL_ROW[k] for k in ROW_KEYS}, WHEEL]
        part = self.section(self.show(GHOST))
        self.assertNotIn("Came from", part)
        self.assertEqual(part.count("GS-21  At the wheel"), 1)

    def test_many_children_are_counted(self):
        for n in range(24):
            sid = "ses_" + f"{n:026d}"
            self.store.sessions[sid] = detail(dict(WHEEL_ROW, session_id=sid, short_id=f"GS-{100 + n}",
                                                   opened_at=f"2026-11-28T11:{n:02d}:00Z"), parent=GHOST)
        part = self.section(self.show(GHOST))
        self.assertEqual(part.count("bromigos ghosts show GS-"), G.LINKED_MOST)
        self.assertIn("and 5 more", part)

    def test_escapes_in_a_linked_title_are_cleaned(self):
        self.store.sessions[GHOST] = detail(dict(GHOST_ROW, title="Fix \x1b]52;c;aGk=\x07the \x1b[31mpage"))
        part = self.section(self.show(WHEEL))
        self.assertNotIn("\x1b", part)
        self.assertIn("Fix the page", part)

    def test_the_stand_in_refuses_what_the_store_refuses(self):
        for sid in (GHOST, WHEEL, LATER, GONE):
            self.assertTrue(STORE_ID.fullmatch(sid), sid)
        bad = "ses_" + "i" * 26                     # i is not in the store's alphabet
        self.store.sessions[bad] = detail(dict(GHOST_ROW, session_id=bad))
        self.assertEqual(self.run_cli("show", bad)[0], 2)               # 400
        self.assertEqual(self.run_cli("show", GONE)[0], 3)              # 404

    def test_a_child_the_store_refuses_is_said_in_words(self):
        """Not what the store derives: an id it would answer 400 for costs one line, not the page."""
        bad = "ses_" + "u" * 26
        self.opts["children_sent"][GHOST] = [bad, {k: WHEEL_ROW[k] for k in ROW_KEYS}]
        part = self.section(self.show(GHOST))
        self.assertIn("From here   a session you can't open", part)
        self.assertIn("GS-21  At the wheel of GS-20", part)
        self.assertNotIn("ses_", part)

    def test_links_are_read_without_a_query(self):
        """The real detail route refuses any query string: the client sends none on a linked read."""
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.opts["ids"] = True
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
