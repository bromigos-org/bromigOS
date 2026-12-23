"""`bromigos ghosts show`: a session's parent and the sessions that came from it, such as the
stretch an owner spent at a ghost's terminal (taking the wheel opens a child of the ghost's
session).

The store gives the parent as `parent_session_id` in the session detail and the children as
`children`. The detail's other fields are the agents repository's sessions/sessions.py
`Store.session`; `children` is read here as rows of the list's shape (`_session_row`: session_id,
short_id, kind, title, snapshot, ghost, opened_at, closed_at) or as bare session ids. A session
the account can't open answers 404, as the fake store's detail route does for an unknown id.

    PYTHONPATH=lib python3 -m unittest tests.ghosts.test_linked_sessions
"""
import json
import re

from test_ghosts import Base, G, fake

GHOST = "ses_whee1parent000000000000000"     # GS-20: a ghost's fleet task
WHEEL = "ses_whee1chi1db000000000000000"     # GS-21: the owner at its wheel
LATER = "ses_whee1chi1dc000000000000000"     # GS-22: a second stretch at the wheel
GONE = "ses_whee1gone0d000000000000000"      # a session this account can't open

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


def detail(row, parent=None, children=()):
    return {"schema": 1, "session": dict(row, parent_session_id=parent, children=list(children),
                                         capabilities={}),
            "work": {"title": row["title"]}, "attempts": [], "provider_refs": []}


class Linked(Base):
    def setUp(self):
        super().setUp()
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[WHEEL_ROW])
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GHOST)
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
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

    def test_children_given_by_id_are_read_once_more(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[WHEEL, {"session_id": LATER}])
        part = self.section(self.show(GHOST))
        self.assertIn("From here   GS-21  At the wheel of GS-20", part)
        self.assertIn("            GS-22  Back at the wheel of GS-20", part)
        self.assertIn("At the wheel", part)
        reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith((f"/sessions/{WHEEL}", f"/sessions/{LATER}"))]
        self.assertEqual(len(reads), 2)

    def test_a_parent_you_cant_open_is_said_in_words(self):
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GONE)
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   a session you can't open", part)
        self.assertNotIn(GONE, part)
        self.assertNotIn("ses_", part)

    def test_a_child_you_cant_open_is_said_in_words(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[GONE])
        part = self.section(self.show(GHOST))
        self.assertIn("From here   a session you can't open", part)
        self.assertNotIn("ses_", part)

    def test_no_links_no_section(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.assertNotIn("Linked sessions", self.show(GHOST))

    def test_a_session_never_links_to_itself_or_twice(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, parent=GHOST, children=[GHOST, WHEEL_ROW, WHEEL])
        part = self.section(self.show(GHOST))
        self.assertNotIn("Came from", part)
        self.assertEqual(part.count("GS-21  At the wheel"), 1)

    def test_many_children_are_counted(self):
        kids = [dict(WHEEL_ROW, session_id="ses_" + f"{n:026d}", short_id=f"GS-{100 + n}") for n in range(25)]
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=kids)
        part = self.section(self.show(GHOST))
        self.assertEqual(part.count("bromigos ghosts show GS-1"), G.LINKED_MOST)
        self.assertIn("and 5 more", part)

    def test_escapes_in_a_linked_title_are_cleaned(self):
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GHOST)
        self.store.sessions[GHOST] = detail(dict(GHOST_ROW, title="Fix \x1b]52;c;aGk=\x07the \x1b[31mpage"),
                                            children=[WHEEL_ROW])
        part = self.section(self.show(WHEEL))
        self.assertNotIn("\x1b", part)
        self.assertIn("Fix the page", part)

    def test_json_carries_the_links(self):
        code, out, _ = self.run_cli("show", WHEEL, "--json")
        self.assertEqual(code, 0)
        d = json.loads(out)
        self.assertEqual(d["session"]["parent_session_id"], GHOST)
        self.assertEqual(d["linked"]["parent"]["short_id"], "GS-20")
        self.assertEqual(d["linked"]["children"], [])


if __name__ == "__main__":
    import unittest
    unittest.main()
