"""A company's shift on the board (docs/shift.md, "On the Lab board"): GET /api/shift, the room
the real follower (bromigos_labjobs.Follower) writes from a [[shift]] source. The session store
is the example-co fixture (homelab/tests/fixtures/shift/example-co.json) standing in for the
store's HTTP reader; the fleet report is the recorded mirror answer, so the room's account
windows and schedules are the fleet's. The API never reads the store itself: no network."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from unittest import mock

from common import REPO, mock_env

sys.path.insert(0, str(REPO / "tests" / "activity"))

from test_api import Base  # noqa: E402

import bromigos_activity as A  # noqa: E402
import bromigos_labjobs as L  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

MIRROR = json.loads((REPO / "homelab/tests/fixtures/fleet-mirror.json").read_text())
STORE = json.loads((REPO / "homelab/tests/fixtures/shift/example-co.json").read_text())
NOW = int(datetime(2026, 11, 28, 11, 52, tzinfo=timezone.utc).timestamp() * 1000)


class Shift(Base):
    def setUp(self):
        super().setUp()
        clock = mock_env({"BROMIGOS_ACTIVITY_NOW_MS": str(NOW), "BROMIGOS_BOARD_NOW_MS": str(NOW)})
        clock.start()
        self.addCleanup(clock.stop)
        folder = self.root / "srv/fleet"
        folder.mkdir(parents=True)
        (folder / "feed.json").write_text(json.dumps(MIRROR))
        # the fixture's company, named as the fleet report's business, so the two meet
        store = json.loads(json.dumps(STORE).replace('"example-co"', '"example"').replace("example-co/", "example/"))
        self.store = folder / "store.json"
        self.store.write_text(json.dumps(store))
        self.token = folder / "token"
        self.token.write_text("a-token\n")
        self.config = self.root / "etc/bromigos/labjobs.toml"
        self.config.write_text(f'[[fleet]]\nname = "tasks"\nfile = "{folder / "feed.json"}"\n\n'
                               f'[[shift]]\nurl = "https://store.example.com"\ncompany = "example"\n'
                               f'token_file = "{self.token}"\n')
        self.tokens = []

        def store_source(url, token=None, opener=None):
            self.tokens.append((url, token))
            return S.FixtureSource(str(self.store))
        patch = mock.patch.object(S, "StoreSource", store_source)
        patch.start()
        self.addCleanup(patch.stop)

    def follow(self):
        L.Follower(L.Where(A.Env(), system=True), websocket=False, log=lambda w: None).pass_once()

    def shift(self):
        r = self.c.get("/api/shift")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_signed_out_no_shift(self):
        self.follow()
        r = self.c.get("/api/shift")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (401, "signed-out"))

    def test_the_room(self):
        self.follow()
        self.sign_in()
        doc = self.shift()
        # (the follower reads the same store for the Command Center too: test_overview.py)
        self.assertEqual(set(self.tokens), {("https://store.example.com", "a-token")})
        self.assertEqual(set(doc), {"schema", "configured", "companies", "errors", "following", "can_act", "act_why",
                                    "act_companies"})
        # a code's session never acts: only an owner signed in with their account (test_acting.py)
        self.assertEqual((doc["can_act"], doc["act_companies"]), (False, []))
        self.assertEqual(doc["errors"], {})
        (room,) = doc["companies"]
        self.assertEqual((room["tenant"], room["state"], room["read_at"]), ("example", "ok", NOW))
        self.assertTrue(room["headline"].startswith("1 needs you · 3 working"))
        self.assertEqual([lane["id"] for lane in room["lanes"]], ["needs_you", "working", "waiting", "finished"])
        work = {r["short"]: r for lane in room["lanes"] for r in lane["rows"]}
        self.assertEqual(work["GS-226"]["finding"]["verb"], "Blocking finding · risk high")
        self.assertEqual(room["stopped"], ["gh-ledger stopped reporting 50m ago"])     # the fixture's stale writer
        self.assertEqual(work["GS-226"]["route"], "/c/example/s/ses_" + "b" * 26)
        # the proof shelf: finished work with evidence the store recorded, and who answered
        (shelf,) = room["shelf"]
        self.assertEqual(shelf["short"], "GS-214")
        self.assertIn("merged #205", [p["label"] for p in shelf["proof"]])
        self.assertEqual(room["answered"][0]["who"], "cofounder")
        self.assertEqual(room["answered"][0]["what"], "Use the house track")
        # account windows and schedules: the fleet report's, never a percentage
        self.assertEqual([a["words"] for a in room["accounts"]], ["available", room["accounts"][1]["words"]])
        self.assertTrue(room["accounts"][1]["words"].startswith("resting · resets "))
        self.assertFalse(any("%" in a["words"] for a in room["accounts"]))
        self.assertEqual(room["schedules"][0]["outcome"], "filed a digest and 1 ticket")
        # open requests, read-only: who asked, the exact operation, the cost, and where to answer
        reqs = {q["short"]: q for q in room["requests"]}
        self.assertEqual(set(reqs), {"Q-41", "Q-42"})
        self.assertEqual((reqs["Q-42"]["word"], reqs["Q-42"]["reserved"], reqs["Q-42"]["cost"]), ("Money", True, "$24"))
        self.assertEqual(reqs["Q-42"]["asked_by"], "Security · Kai on GS-231")
        self.assertEqual({q["answer"] for q in room["requests"]}, {"Answer on phone or CLI"})
        self.assertTrue(all("detail" not in q for q in room["requests"]))      # the board's reader never sees it
        # ghost cards: callsigns from the public roster only
        self.assertEqual([g["callsign"] for g in room["ghosts"]][:1], ["Security · Kai"])
        self.assertTrue(all(g["known"] for g in room["ghosts"]))

    def test_a_store_that_doesnt_answer_keeps_the_last_room(self):
        self.follow()
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + L.SHIFT_POLL_MS + 1)
        with mock.patch.object(L, "shift_read", lambda src, now=None: ("down", "Can't reach the session store (refused).")):
            self.follow()
        self.sign_in()
        doc = self.shift()
        self.assertEqual(doc["companies"][0]["state"], "down")
        self.assertIn("refused", doc["errors"]["example"])
        self.assertIn("last it gave", doc["errors"]["example"])

    def test_no_shift_in_the_settings(self):
        self.config.write_text('[[comfyui]]\nname = "studio"\nurl = "http://127.0.0.1:8188"\n')
        self.follow()
        self.sign_in()
        doc = self.shift()
        self.assertEqual((doc["configured"], doc["companies"], doc["errors"]), (False, [], {}))

    def test_the_pages_contract_is_current(self):
        """board/web/tests/contract/shift.json, the page's fixtures' source, is what this code makes."""
        import subprocess
        r = subprocess.run([sys.executable, str(REPO / "board/web/scripts/make-shift-contract.py"), "--check"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_bad_tables_are_passed_over(self):
        self.config.write_text('[[shift]]\nurl = "file:///etc/passwd"\ncompany = "example"\n\n'
                               '[[shift]]\nurl = "https://store.example.com"\ncompany = "Not A Slug"\n')
        self.assertEqual(L.shifts(L.Where(A.Env(), system=True)), [])


class ReaderToken(unittest.TestCase):
    """The [[shift]] token_file holds the reader token the store gives the Lab board: an opaque
    string, not a person's sign-in. It goes through the real StoreSource and bromigos_ghosts.Store
    as it is (urlopen stands in for the network: these tests open no socket), is read again on
    every read, and a refusal never reaches for anyone's account."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token = os.path.join(self.tmp.name, "shift-token")
        self.src = {"name": "example-co", "url": "https://store.example.com", "company": "example-co",
                    "token_file": self.token}
        self.seen, self.refuse = [], False
        import bromigos_ghosts as G
        self.G = G

        def urlopen(req, timeout=None):
            self.seen.append((req.get_method(), req.full_url, req.get_header("Authorization")))
            if self.refuse:
                raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                             io.BytesIO(b'{"schema":1,"error":{"code":"unauthorized","message":"no"}}'))
            path = req.full_url.split("example.com", 1)[1].split("?")[0]
            body = {"/v1/t/example-co/sessions": {"schema": 1, "sessions": [], "next": None, "sources": []},
                    "/v1/t/example-co/requests": {"schema": 1, "requests": [], "next": None}}.get(path)
            if body is None:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"{}"))
            return io.BytesIO(json.dumps(body).encode())

        def no_refresh():
            raise AssertionError("a reader token must never be swapped for a person's sign-in")
        for p in (mock.patch.object(G.urllib.request, "urlopen", urlopen),
                  mock.patch.object(G, "_default_refresh", no_refresh),
                  mock.patch.object(G, "_default_token", lambda: "a-person-token")):
            p.start()
            self.addCleanup(p.stop)

    def write(self, text):
        with open(self.token, "w") as f:
            f.write(text)

    def test_an_opaque_token_is_sent_as_it_is_and_read_again_each_time(self):
        self.write("rdr_board.0f3a-not-a-jwt\n")
        what, room = L.shift_read(self.src)
        self.assertEqual(what, "ok", room)
        self.assertEqual(room["requests"], [])
        self.assertEqual({a for _, _, a in self.seen}, {"Bearer rdr_board.0f3a-not-a-jwt"})
        self.assertEqual({m for m, _, _ in self.seen}, {"GET"})               # a reader never writes
        self.seen.clear()
        self.write("rdr_board.rotated")                                         # a new token counts at once
        self.assertEqual(L.shift_read(self.src)[0], "ok")
        self.assertEqual({a for _, _, a in self.seen}, {"Bearer rdr_board.rotated"})

    def test_a_refused_token_names_the_token_file_and_never_refreshes(self):
        self.write("rdr_board.old")
        self.refuse = True
        what, words = L.shift_read(self.src)
        self.assertEqual(what, "down")
        self.assertIn("token_file", words)
        self.assertNotIn("bromigos login", words)
        self.assertEqual(len(self.seen), 1)                                    # no second try with anything else

    def test_no_token_file_says_so(self):
        what, words = L.shift_read(dict(self.src, token_file=""))
        self.assertEqual(what, "down")
        self.assertIn("no token_file", words)
        self.assertNotIn("bromigos login", words)
        self.assertEqual(self.seen, [])                                         # nothing sent without one

    def test_an_empty_or_missing_token_file(self):
        self.write("  \n")
        what, words = L.shift_read(self.src)
        self.assertEqual((what, self.seen), ("down", []))
        self.assertIn("token file is empty", words)
        os.unlink(self.token)
        what, words = L.shift_read(self.src)
        self.assertEqual((what, self.seen), ("down", []))
        self.assertIn("can't be read", words)
        os.symlink("/etc/hostname", self.token)                                 # a link is no token file
        self.assertEqual(L.shift_read(self.src)[0], "down")
        self.assertEqual(self.seen, [])


class NeverAnswers(unittest.TestCase):
    """The board reads a company's shift with its reader token, which never writes. The one way it
    writes to the store is an owner's choice, under the owner's own sign-in (test_acting.py)."""

    def test_no_write_path_to_the_store(self):
        import re
        api = (REPO / "board/lib/bromigos_board/api.py").read_text()
        shift_routes = [ln for ln in api.splitlines() if "Route(" in ln and "shift" in ln]
        self.assertEqual(shift_routes, ['    Route("/api/shift", get_shift, methods=["GET"]),',
                                        '    Route("/api/shift/act", post_shift_act, methods=["POST"]),',
                                        # a founder's Connect: to the lab's connections receiver, under the owner's own token
                                        '    Route("/api/shift/connect", post_shift_connect, methods=["POST"]),',
                                        '    Route("/api/shift/act/{aid}", get_shift_act, methods=["GET"]),'])
        self.assertNotRegex(api, r"(?i)requests/[^\n]*answer|/seen\b|/v1/me/(presence|notify)")
        labjobs = (REPO / "lib/bromigos_labjobs.py").read_text()
        follower = labjobs[labjobs.index("def shift_read("):labjobs.index("def read_shift(")]
        for word in (".answer(", ".send(", ".seen(", ".presence(", "set_notify_prefs"):
            self.assertNotIn(word, follower)
        self.assertIsNone(re.search(r"method=[\"'](POST|PUT)", follower))
        # the follower's only writer is a person's token, never its reader's
        sender = labjobs[labjobs.index("def send_act("):labjobs.index("def act_receipt(")]
        self.assertIn('S.StoreSource(src["act_url"], token=token, person=True)', sender)
        self.assertNotIn("token_file", sender[sender.index("person.direct("):sender.index("# an answer")])

    def test_the_shelf_carries_sealed_editions_metadata_only(self):
        """The proof shelf's editions on the board: sealed ones, what they are, never an item, an
        audience, a link or a draft."""
        doc = json.loads((REPO / "board/web/tests/contract/shift.json").read_text())
        shelf = doc["companies"][0]["shelf"]
        eds = [e for r in shelf for e in r.get("editions") or []]
        self.assertEqual([(e["number"], e["items"], e["published"]) for e in eds], [(1, 3, True)])
        for e in eds:
            self.assertEqual(set(e), {"number", "items", "note", "sealed_at", "expires_at", "published"})
        text = json.dumps(doc)
        for never in ("edn_", "art_", "user-9", "captions-before-after", "/editions/", "\"subs\""):
            self.assertNotIn(never, text)

    def test_the_contract_never_carries_a_requests_detail(self):
        doc = json.loads((REPO / "board/web/tests/contract/shift.json").read_text())
        for room in doc["companies"]:
            self.assertTrue(room["requests"])
            for q in room["requests"]:
                self.assertNotIn("detail", q)
                self.assertEqual(q["answer"], "Answer on phone or CLI")


if __name__ == "__main__":
    unittest.main()
