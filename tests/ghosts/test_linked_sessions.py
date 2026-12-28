"""`bromigos ghosts show`: the session a session came from, such as the ghost's session an owner
took the wheel of (taking the wheel opens a child of the ghost's session).

What the real store does, read in bromigos-org/ghost-shift at d8328f0 (2026-12-11), the public
copy of the session store, on 2026-12-24:

- The detail read, `GET /v1/t/{tenant}/sessions/{id}` (sessions/sessions.py:11651-11664), answers
  400 for an id that isn't `ses_` and 26 of `[0-9a-hjkmnp-tv-z]` (sessions.py:11656, the same
  alphabet as `_SES_RE`, sessions.py:260) and for any query string (sessions.py:11658-11659), and
  404 when `Store.session` finds no such session in the tenant (also another company's). The real
  store's own test shows the first refusal (sessions/tests/test_sessions.py:777,
  `test_list_detail_events`: `/sessions/not-an-id` answers 400). The fake store's own detail route
  answers 404 for an unknown id but takes any id and any query, so `Strict` below puts the real
  refusals in front of it, and `StandIn` checks it refuses each of them.
- `Store.session` (sessions/sessions.py:3302-3330) answers one flat object: the session row
  (`_session_row`, sessions.py:3184-3204) with `schema`, `anchor`, `endpoint`,
  `parent_session_id` (sessions.py:3322, the `s.parent_session_id` column read at
  sessions.py:2468), `capabilities`, `work`, `attempts`, `provider_refs`, `transcript` and
  `pages`; the route adds `edges`, `open_requests` and `seen_seq`. `detail()` below has exactly
  those keys (DETAIL_KEYS), and `Strict` answers 500 for any other shape.
- `children` is not in that copy. Its one source is this ticket's own text (see TICKET_ADDS);
  the shape of an entry is unverified, and the live store was not called.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_linked_sessions.py
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from test_ghosts import Base, G, fake

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHIFT_BIN = os.path.join(ROOT, "desktop", "bin", "bromigos-shift")

# BRODEC desktop as bromigOS calls it: `--help-all` lists `--route` (brodec#1158, read by
# bromigos_shiftdesk.brodec_takes_routes), and it is started as `--open`, `--open --route ROUTE` or
# `--open --ref REF` (bromigos_shiftdesk.brodec_argv). A route is one `bromigos shift open` documents:
# command, calendar[/day|/month], crew, or /c/COMPANY/s/SESSION[/event/N|/request/Q-n], bare or as a
# bromigos-shift: link. Anything else is refused with 2. The real BRODEC isn't run here.
BRODEC_STAND_IN = r'''#!/usr/bin/env python3
import json, os, re, sys
a = sys.argv[1:]
if a == ["--help-all"]:
    print("  --open   Open the window\n  --route  With --open: the screen to show\n  --ref    With --open: a native id")
    sys.exit(0)
route = re.compile(r"(bromigos-shift:)?(command|calendar(/day|/month)?|crew|/c/[a-z0-9][a-z0-9-]{0,62}/s/"
                   r"(GS-[0-9]{1,12}|ses_[0-9a-hjkmnp-tv-z]{26})(/event/[0-9]+|/request/Q-[0-9]+)?)")
ok = a == ["--open"] or (len(a) == 3 and a[:2] == ["--open", "--route"] and route.fullmatch(a[2])) or \
    (len(a) == 3 and a[:2] == ["--open", "--ref"] and a[2])
if not ok:
    print("brodec-desktop: unknown arguments", file=sys.stderr)
    sys.exit(2)
with open(os.environ["BRODEC_CALLS"], "a") as f:
    f.write(json.dumps(a) + "\n")
'''


def brodec_stand_in(tmp):
    exe = os.path.join(tmp, "brodec-desktop")
    with open(exe, "w") as f:
        f.write(BRODEC_STAND_IN)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    return exe


def open_in_brodec(tmp, link):
    """`bromigos shift open LINK` with the stand-in BRODEC first on PATH; the argv BRODEC got."""
    brodec_stand_in(tmp)
    calls = os.path.join(tmp, "calls")
    env = dict(os.environ, PATH=tmp + os.pathsep + os.environ.get("PATH", ""), BRODEC_CALLS=calls,
               XDG_CONFIG_HOME=tmp, XDG_STATE_HOME=tmp, XDG_RUNTIME_DIR=tmp)
    r = subprocess.run([sys.executable, SHIFT_BIN, "open", link], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    deadline = time.monotonic() + 10                # BRODEC is started detached
    while not os.path.exists(calls) and time.monotonic() < deadline:
        time.sleep(0.05)
    with open(calls) as f:
        return json.loads(f.readline())


STORE_ID = re.compile(r"ses_[0-9a-hjkmnp-tv-z]{26}")     # ids.ID_RE with the ses_ prefix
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


# The keys of the real detail answer, one flat object (bromigos-org/ghost-shift d8328f0,
# sessions/sessions.py): `Store._session_row` (sessions.py:3184-3204; `held` only on a card
# that waits), what `Store.session` adds (sessions.py:3321-3330), and what the route adds
# (sessions.py:11660-11663).
ROW_KEYS = {"session_id", "short_id", "address", "kind", "title", "snapshot", "ghost", "last_seq", "updated_at",
            "opened_at", "closed_at", "capabilities_summary", "purpose", "card", "on_board", "waits_for", "mover"}
SESSION_ADDS = {"schema", "anchor", "endpoint", "parent_session_id", "capabilities", "work", "attempts",
                "provider_refs", "transcript", "pages"}
ROUTE_ADDS = {"edges", "open_requests", "seen_seq"}
DETAIL_KEYS = ROW_KEYS | SESSION_ADDS | ROUTE_ADDS
# `children` is not in that copy (no "children" anywhere in sessions/sessions.py at d8328f0).
# Its one source is the ticket, bromigOS#793: "The session store now gives each session's parent
# (parent_session_id) and its children (children) in the session detail". The newer store is in
# a private repository this test can't read, so the shape of an entry is unverified: the client
# takes a session id or an object with `session_id`, and the tests use both.
TICKET_ADDS = {"children"}


def detail(row, parent=None, children=None):
    """A detail answer as the real route sends it: one flat object with exactly DETAIL_KEYS,
    and `children` (TICKET_ADDS) only when the test names them."""
    d = dict(row, schema=1, anchor=None, endpoint=None, parent_session_id=parent, capabilities={},
             capabilities_summary={}, purpose=None, card=None, on_board=row["kind"] == "fleet_task",
             waits_for=None, mover=None,
             work={"work_id": None, "title": row["title"], "origin": "owner", "goal_quote": None,
                   "acceptance_ref": None, "origin_ref": None},
             attempts=[], provider_refs=[], transcript=None, pages=[], edges=[], open_requests=0, seen_seq=0)
    if children is not None:
        d["children"] = children
    assert set(d) - TICKET_ADDS == DETAIL_KEYS, sorted(set(d) ^ DETAIL_KEYS)
    return d


class OneAnswer:
    """A store that answers only the one read `detail()` makes of `sid`: the session's own path
    in this company, no query (the real route answers 400 for any query, sessions.py:11658-11659,
    and 404 under another company, sessions.py:3305-3306). Anything else is refused."""
    def __init__(self, sid, answer):
        self.sid, self.answer = sid, answer

    def get(self, path, params=None):
        if path != f"/v1/t/{fake.COMPANY}/sessions/{self.sid}" or params:
            raise G.Bad(f"not the detail read: {path} {params}")
        return self.answer


BAD_REQUEST = {"error": {"code": "bad_request", "message": "bad request"}}     # sessions.py:8634-8639, word for word


def strict(handler, store):
    """The fake's handler with the real detail route in front of it: 400 for an id that isn't the
    store's, or any query; 404 for a session it doesn't hold (the fake's own answer); and the
    session it holds as the real one sends it, flat, with only the real keys (500 otherwise, so a
    test whose answer the real store would never send fails). As in the real store, a store that
    is down (503) or a token it doesn't take (401) is answered first (sessions.py:12177-12193,
    before the route runs), so those go to the fake's own answers."""
    store.quiet = set()                             # session ids the store answers 503 for

    class Strict(handler):
        def do_GET(self):  # noqa: N802
            st = self.store
            signed_in = self.headers.get("Authorization", "").removeprefix("Bearer ") in st.accept
            if st.down or st.refuse > 0 or not signed_in:
                return super().do_GET()
            u = urllib.parse.urlsplit(self.path)
            parts = [urllib.parse.unquote(x) for x in u.path.split("/") if x]
            if len(parts) == 5 and parts[:2] == ["v1", "t"] and parts[3] == "sessions":
                if parts[2] != fake.COMPANY:            # another company's: the fake's own 404, as
                    return super().do_GET()             # Store.session finds no row in this tenant
                if parts[4] in st.quiet:                # the store going quiet for this one read: the
                    st.log(self.path, self.headers)     # fake's own 503 (fake.py, `st.down`)
                    self.send_response(503)
                    self.send_header("Retry-After", "30")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if not STORE_ID.fullmatch(parts[4]) or u.query:
                    st.log(self.path, self.headers)
                    return self.send_json(400, BAD_REQUEST)
                d = st.sessions.get(parts[4])
                if d is not None:
                    st.log(self.path, self.headers)
                    if set(d) - TICKET_ADDS != DETAIL_KEYS:
                        return self.send_json(500, {"error": "not the real route's keys"})
                    return self.send_json(200, dict(d, last_seq=st.visible[parts[4]]))
            return super().do_GET()
    return Strict


class Linked(Base):
    def setUp(self):
        super().setUp()
        self.srv.RequestHandlerClass = strict(self.srv.RequestHandlerClass, self.store)
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[WHEEL])
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GHOST)
        for sid in (GHOST, WHEEL, LATER):
            self.store.events[sid] = []
            self.store.visible[sid] = 0

    def show(self, sid, *more):
        code, out, err = self.run_cli("show", sid, *more)
        self.assertEqual(code, 0, err)
        return out

    def section(self, out):
        self.assertIn("\nLinked sessions\n", out)
        return out.split("\nLinked sessions\n", 1)[1].split("\n\n", 1)[0]

    def test_the_wheels_session_links_to_the_ghosts(self):
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   GS-20  Make the backup page say when the last backup ran", part)
        self.assertIn("fleet task", part)
        self.assertIn("Writing the change", part)
        self.assertIn("bromigos ghosts show GS-20", part)

    def test_the_ghosts_session_links_to_the_wheels(self):
        """The narrowed Done when: the ghost's session (whose detail names the wheel's in
        `children`) links to the owner's wheel session, and that one links back to its parent."""
        part = self.section(self.show(GHOST))
        self.assertIn("Went to     GS-21  At the wheel of GS-20", part)
        self.assertIn("interactive session · closed", part)
        self.assertIn("bromigos ghosts show GS-21", part)
        self.assertIn(f"bromigos-shift:/c/{fake.COMPANY}/s/GS-21", part)
        self.assertNotIn("Came from", part)
        back = self.section(self.show(WHEEL))
        self.assertIn("Came from   GS-20", back)
        self.assertIn(f"bromigos-shift:/c/{fake.COMPANY}/s/GS-20", back)
        self.assertNotIn("Went to", back)

    def test_every_child_is_listed_in_the_stores_order(self):
        self.store.sessions[LATER] = detail(LATER_ROW, parent=GHOST)
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[{"session_id": WHEEL}, {"session_id": LATER}])
        part = self.section(self.show(GHOST))
        self.assertLess(part.index("Went to     GS-21"), part.index("GS-22  Back at the wheel of GS-20"))
        self.assertIn(" " * 14 + "GS-22  Back at the wheel", part)
        d = json.loads(self.show(GHOST, "--json"))
        self.assertEqual([c["short_id"] for c in d["linked"]["children"]], ["GS-21", "GS-22"])
        self.assertEqual(d["linked"]["more"], 0)

    def test_the_public_stores_answer_has_no_children_and_no_went_to(self):
        """A detail exactly as the store at d8328f0 sends it (no `children` key) lists no child,
        and the child's own `parent_session_id` still links back."""
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.assertNotIn("children", self.store.sessions[GHOST])
        self.assertNotIn("Linked sessions", self.show(GHOST))
        self.assertIn("Came from   GS-20", self.section(self.show(WHEEL)))

    def test_children_in_a_nested_answer_are_read_too(self):
        """`detail()` reads `children` like `work`: from the flat answer the real route sends, or
        beside a nested `session` object."""
        flat = detail(GHOST_ROW, children=[WHEEL])
        nested = {"session": {k: v for k, v in flat.items() if k != "children"}, "children": [WHEEL]}
        for answer in (flat, nested):
            self.assertEqual(G.detail(OneAnswer(GHOST, answer), fake.COMPANY, GHOST)["children"], [WHEEL])

    def test_a_child_the_store_didnt_send_is_said_in_words(self):
        """The store goes quiet (503) on a child's read after the ghost's own page came: the page
        still shows, the child is "a session the store didn't send", and no id is printed."""
        self.store.quiet.add(WHEEL)
        out = self.show(GHOST)
        self.assertTrue(out.startswith("GS-20  Make the backup page"))
        part = self.section(out)
        self.assertIn("Went to     a session the store didn't send", part)
        self.assertNotIn(WHEEL, part)
        d = json.loads(self.show(GHOST, "--json"))
        self.assertEqual(d["session"]["short_id"], "GS-20")
        self.assertEqual(d["linked"]["children"], [{"unread": True}])
        self.assertNotIn(WHEEL, json.dumps(d["linked"]))

    def test_a_parent_the_store_didnt_send_is_said_in_words(self):
        self.store.quiet.add(GHOST)
        out = self.show(WHEEL)
        self.assertTrue(out.startswith("GS-21  At the wheel of GS-20"))
        self.assertIn("Came from   a session the store didn't send", self.section(out))
        d = json.loads(self.show(WHEEL, "--json"))
        self.assertEqual(d["linked"]["parent"], {"unread": True})
        self.assertNotIn(GHOST, json.dumps(d["linked"]))

    def test_the_one_answer_stub_refuses_any_other_read(self):
        stub = OneAnswer(GHOST, detail(GHOST_ROW))
        for path, params in ((f"/v1/t/{fake.COMPANY}/sessions/{WHEEL}", None),
                             (f"/v1/t/{fake.COMPANY}/sessions/{GHOST}", {"limit": 1}),
                             (f"/v1/t/other-co/sessions/{GHOST}", None)):
            with self.assertRaises(G.Bad):
                stub.get(path, params)
        self.assertEqual(stub.get(f"/v1/t/{fake.COMPANY}/sessions/{GHOST}")["session_id"], GHOST)

    def test_a_child_you_cant_open_is_said_in_words(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[GONE, WHEEL])
        part = self.section(self.show(GHOST))
        self.assertIn("Went to     a session you can't open", part)
        self.assertIn(" " * 14 + "GS-21  At the wheel", part)
        self.assertNotIn(GONE, part)

    def test_odd_children_are_left_out(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=[GHOST, "not-an-id", 7, None, {"x": 1}, WHEEL, WHEEL])
        d = json.loads(self.show(GHOST, "--json"))
        self.assertEqual([c["short_id"] for c in d["linked"]["children"]], ["GS-21"])

    def test_at_most_ten_children_are_read(self):
        kids = [f"ses_0kyd{i:02d}" + "0" * 20 for i in range(12)]
        for i, k in enumerate(kids):
            self.store.sessions[k] = detail(dict(WHEEL_ROW, session_id=k, short_id=f"GS-{100 + i}"), parent=GHOST)
            self.store.events[k] = []
            self.store.visible[k] = 0
        self.store.sessions[GHOST] = detail(GHOST_ROW, children=kids)
        self.store.requests.clear()
        out = self.show(GHOST)
        self.assertIn(" " * 14 + "and 2 more", self.section(out))
        self.assertNotIn("GS-110", out)
        self.assertEqual(sum(1 for p, _ in self.store.requests if any(p.split("?")[0].endswith(k) for k in kids)), 10)

    def test_the_link_opens_the_parents_page(self):
        cmd = re.search(r"bromigos ghosts show (GS-\d+)", self.section(self.show(WHEEL))).group(1)
        self.assertEqual(cmd, "GS-20")
        # the resolve route (Store.resolve, sessions.py:3355-3359) answers a short name with its session id
        self.enterContext(mock.patch.dict(fake.RESOLVE, {"GS-20": GHOST}))
        self.assertTrue(self.show(cmd).startswith("GS-20  Make the backup page"))

    def test_the_page_carries_a_link_that_opens_the_parent_with_a_click(self):
        """The narrowed Done when: a clickable link to the parent. A `bromigos-shift:` address is the
        scheme BRODEC registers (docs/shift.md): a click on it opens the parent's page."""
        part = self.section(self.show(WHEEL))
        link = f"bromigos-shift:/c/{fake.COMPANY}/s/GS-20"
        self.assertIn("\n" + " " * 14 + link, "\n" + part)
        # the shift's own reader opens that address at the parent
        lab = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "homelab", "lib")
        sys.path.insert(0, lab)
        self.addCleanup(sys.path.remove, lab)
        from bromigos_homelab import shift
        self.assertEqual(shift.parse_route(link), (fake.COMPANY, "GS-20", None))

    def test_the_link_opens_the_parent_in_brodec(self):
        # The desktop's session page is BRODEC's (docs/shift.md, "One route for every entry point"):
        # `bromigos shift open` with the printed link, as a click on it does through the scheme BRODEC
        # registers, starts BRODEC at the parent's route. BRODEC is a stand-in that takes only the calls
        # bromigOS makes of it (bromigos_shiftdesk.brodec_argv) and the routes `bromigos shift open`
        # documents, and refuses anything else.
        link = re.search(r"bromigos-shift:\S+", self.section(self.show(WHEEL))).group(0)
        argv = open_in_brodec(self.enterContext(tempfile.TemporaryDirectory()), link)
        self.assertEqual(argv, ["--open", "--route", f"bromigos-shift:/c/{fake.COMPANY}/s/GS-20"])

    def test_the_brodec_stand_in_refuses_what_bromigos_never_asks(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        exe = brodec_stand_in(tmp)
        env = dict(os.environ, BRODEC_CALLS=os.path.join(tmp, "calls"))
        for args in (["--route", "command"], ["--open", "--route", "/c/x/s/not-an-id"], ["--open", "--frobnicate"]):
            self.assertEqual(subprocess.run([exe, *args], capture_output=True, env=env).returncode, 2, args)
        self.assertEqual(subprocess.run([exe, "--open", "--route", "bromigos-shift:/c/x/s/GS-3"],
                                        env=env).returncode, 0)

    def test_a_closed_parent_says_closed(self):
        self.store.sessions[LATER] = detail(LATER_ROW, parent=WHEEL)
        part = self.section(self.show(LATER))
        self.assertIn("Came from   GS-21  At the wheel of GS-20", part)
        self.assertIn("interactive session · closed", part)

    def test_no_parent_no_children_no_section(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.assertNotIn("Linked sessions", self.show(GHOST))
        d = json.loads(self.show(GHOST, "--json"))
        self.assertEqual(d["linked"], {"parent": None, "children": [], "more": 0})

    def test_a_parent_you_cant_open_is_said_in_words(self):
        """A parent link to a session the detail route answers 404 for (gone, or another company's)."""
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GONE)
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   a session you can't open", part)
        self.assertNotIn("ses_", part)

    def test_a_parent_id_the_store_refuses_is_said_in_words(self):
        """A parent id the detail route answers 400 for (not the store's alphabet) costs one line."""
        bad = "ses_" + "u" * 26
        self.assertIsNone(STORE_ID.fullmatch(bad))
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=bad)
        part = self.section(self.show(WHEEL))
        self.assertIn("Came from   a session you can't open", part)
        self.assertNotIn("ses_", part)

    def test_a_session_never_links_to_itself(self):
        self.store.sessions[GHOST] = detail(GHOST_ROW, parent=GHOST, children=[GHOST])
        self.assertNotIn("Linked sessions", self.show(GHOST))

    def test_escapes_in_the_parents_title_are_cleaned(self):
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

    def test_the_parent_is_read_once_without_a_query(self):
        """The real detail route refuses any query string: the client sends none on the parent's read."""
        self.store.requests.clear()
        self.show(WHEEL)
        reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith(f"/sessions/{GHOST}")]
        self.assertEqual(len(reads), 1)
        self.assertNotIn("?", reads[0])

    def test_json_parent_is_read_from_the_store(self):
        """The child's detail holds only the parent's id; the parent's name in --json comes from one
        more read of the parent, so it follows the store: rename the parent there and it changes here."""
        self.assertNotIn(GHOST_ROW["title"], json.dumps(self.store.sessions[WHEEL]))
        names = []
        for title in ("Make the backup page say when the last backup ran", "Say when the last backup ran"):
            self.store.sessions[GHOST]["title"] = title
            self.store.requests.clear()
            d = json.loads(self.show(WHEEL, "--json"))
            self.assertEqual(d["session"]["parent_session_id"], GHOST)
            parent_reads = [p for p, _ in self.store.requests if p.split("?")[0].endswith(f"/sessions/{GHOST}")]
            self.assertEqual(len(parent_reads), 1)      # the title came from reading the parent
            parent = d["linked"]["parent"]
            self.assertEqual(set(parent), {"session_id", "short_id", "title", "kind", "ghost", "phrase", "closed_at",
                                           "link"})
            self.assertEqual(parent["link"], f"bromigos-shift:/c/{fake.COMPANY}/s/GS-20")
            names.append(parent["title"])
        self.assertEqual(names, ["Make the backup page say when the last backup ran", "Say when the last backup ran"])
        # and with the parent's read answered 404, nothing of it is left: the child's detail never had it
        del self.store.sessions[GHOST]
        out = self.show(WHEEL, "--json")
        self.assertEqual(json.loads(out)["linked"]["parent"], {"hidden": True})
        self.assertNotIn("backup", out)

    def test_json_hides_a_parent_you_cant_open(self):
        self.store.sessions[WHEEL] = detail(WHEEL_ROW, parent=GONE)
        d = json.loads(self.show(WHEEL, "--json"))
        self.assertEqual(d["linked"]["parent"], {"hidden": True})
        self.assertNotIn(GONE, json.dumps(d["linked"]))


class StandIn(Base):
    """The test store refuses what the real detail route refuses (sources in the module's text)."""
    def setUp(self):
        super().setUp()
        self.srv.RequestHandlerClass = strict(self.srv.RequestHandlerClass, self.store)
        self.store.sessions[GHOST] = detail(GHOST_ROW)
        self.store.events[GHOST] = []
        self.store.visible[GHOST] = 0

    def get(self, rest, token=fake.TOKEN):
        req = urllib.request.Request(f"{self.url}/v1/t/{fake.COMPANY}/sessions/{rest}",
                                     headers={"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_it_answers_a_session_it_holds_with_the_real_keys(self):
        code, body = self.get(GHOST)
        self.assertEqual(code, 200)
        self.assertEqual(set(body), DETAIL_KEYS)
        self.assertIsNone(body["parent_session_id"])

    def test_it_refuses_to_send_an_answer_the_real_route_never_sends(self):
        """A test's answer with a key the real route doesn't send, or nested in `session`, is a 500,
        so no test passes on a shape the real store would never answer."""
        self.store.sessions[GHOST] = dict(detail(GHOST_ROW), made_up=1)
        self.assertEqual(self.get(GHOST)[0], 500)
        flat = detail(GHOST_ROW)
        self.store.sessions[GHOST] = {"session": flat, "schema": 1}
        self.assertEqual(self.get(GHOST)[0], 500)
        with self.assertRaises(AssertionError):
            detail(dict(GHOST_ROW, made_up=1))

    def test_it_refuses_an_id_that_isnt_the_stores(self):
        self.assertEqual(self.get("not-an-id"), (400, BAD_REQUEST))     # as test_sessions.py:777
        self.assertEqual(self.get("ses_" + "u" * 26)[0], 400)           # u is not in the alphabet

    def test_a_token_it_doesnt_take_is_401_before_the_id_is_read(self):
        """The real store checks the token before any route (sessions.py:12177-12193)."""
        self.assertEqual(self.get("not-an-id", token="not-the-token")[0], 401)
        self.assertEqual(self.get(f"{GHOST}?limit=1", token="not-the-token")[0], 401)

    def test_it_refuses_any_query(self):
        self.assertEqual(self.get(f"{GHOST}?limit=1")[0], 400)

    def test_another_companys_session_is_404(self):
        """Store.session reads by tenant and id (sessions.py:3305-3306), so a session it holds
        is not found under another company's address."""
        req = urllib.request.Request(f"{self.url}/v1/t/other-co/sessions/{GHOST}",
                                     headers={"Authorization": "Bearer " + fake.TOKEN})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 404)
        self.assertEqual(self.get(GHOST)[0], 200)

    def test_it_doesnt_find_what_it_doesnt_hold(self):
        self.assertEqual(self.get(GONE)[0], 404)


if __name__ == "__main__":
    import unittest
    unittest.main()
