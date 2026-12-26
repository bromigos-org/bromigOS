"""The Lab board's Mail tab (docs/shift.md, "Mail"), read the way the board's follower reads a
session store: bromigos_homelab.overview.read() through its real StoreSource and bromigos_ghosts'
Store, over HTTP, with a reader token, to a stand-in store on a local port.

What the stand-in answers, and where each part comes from:
- GET /v1/svc/mail?companies=…: for each company the reader asks for and may read, the owner's
  mailbox page exactly as the ghosts' stand-in store serves it at GET /v1/t/{c}/mail
  (fake_command.py, Command.mail_view and CommandRoutes.command_get; read by `bromigos mail
  triage`, lib/bromigos_mail.py view()). The test checks the two are the same answer. That the
  real store serves it on its service port is NOT shown here: the store's code is not in this
  repository, and docs/shift.md ("Mail") is the contract it must meet (a proposed store ticket).
- GET /v1/svc/command: the Command Center the board reads first (homelab/tests/fixtures/shift/
  overview.json), so read() goes on to the rest.
- What the stand-in refuses, as the store's service port does for every route the board reads
  (shift.StoreSource._get, homelab/lib/bromigos_homelab/shift.py:543-573): no or another reader
  token is 401; a route it doesn't serve is 404 (a store from before the route); any verb but
  GET is 405; a company the reader didn't ask for, or may not read, is left out.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_mail_board.py
"""
import copy
import json
import sys
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fake
import fake_command

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "homelab" / "lib"))

from bromigos_homelab import overview as O  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

READER = "reader-for-the-board"         # the board's reader token, as the store gave it (opaque)
STORE = json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text())
READABLE = ("example-co",)               # the companies this reader may read
OWNER = "test-token"                     # an owner of example-co in the ghosts' stand-in store (fake_command.ROLES)


class Store(BaseHTTPRequestHandler):
    mail = True                 # False: a store from before GET /v1/svc/mail
    views = {}                  # company -> its mailbox page
    asked = []

    def log_message(self, *a):
        pass

    def answer(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(url.query)
        type(self).asked.append(url.path)
        if self.headers.get("Authorization") != f"Bearer {READER}":
            return self.answer(401, {"schema": 1, "error": {"code": "unauthorized", "message": "no reader token"}})
        wanted = [c for c in (qs.get("companies") or [""])[0].split(",") if c]
        names = [c for c in wanted if c in READABLE]
        if url.path == "/v1/svc/command":
            return self.answer(200, STORE["command"])
        if url.path == "/v1/svc/mail" and self.mail:
            companies = [c for c in STORE["command"]["companies"] if c["slug"] in names]
            return self.answer(200, {"schema": 1, "companies": companies,
                                     "mail": [dict(self.views[c], company=c) for c in names if c in self.views]})
        return self.answer(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})

    def refuse(self):
        self.answer(405, {"schema": 1, "error": {"code": "method_not_allowed", "message": "GET only"}})

    do_POST = do_PUT = do_DELETE = do_PATCH = refuse


class ReadAsTheBoard(unittest.TestCase):
    def setUp(self):
        Store.views = {"example-co": copy.deepcopy(fake_command.Command().mail_view["example-co"])}
        Store.mail, Store.asked = True, []
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Store)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def page(self, token=READER):
        got = O.read(O.source(self.url, token), ["example-co", "example-labs"])
        return O.merge([{"got": got}])

    def test_the_stand_in_answers_what_the_owners_route_answers(self):
        """Its per-company answer is the ghosts' stand-in store's GET /v1/t/{c}/mail, as `bromigos mail triage` reads it."""
        import bromigos_ghosts as G
        import bromigos_mail as M
        srv, _st, url = fake.serve()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        owner = G.Store(url, token=lambda: OWNER, refresh=lambda: None, cache=S._NoCache())
        doc = M.view(owner, "example-co")
        self.assertEqual({k: v for k, v in doc.items() if k != "schema"}, Store.views["example-co"])
        # and that route is the owners': a member is refused there, so the board never reads it
        with self.assertRaises(G.Denied):
            M.view(G.Store(url, token=lambda: "member-token", refresh=lambda: None, cache=S._NoCache()), "example-co")

    def test_inbox_history_decisions_and_chain_reach_the_board(self):
        Store.views["example-co"]["acts"][0]["chain"] = [
            {"kind": "ticket", "ref": "EX-31", "url": "https://tracker.example.com/example-co/browse/EX-31/"},
            {"kind": "session", "short_id": "GS-77"},
            {"kind": "pull", "repo": "example-co/app", "number": 412, "url": "https://github.com/example-co/app/pull/412"},
            {"kind": "result", "state": "merged"}]
        page = self.page()
        self.assertIn("/v1/svc/mail", Store.asked)
        self.assertEqual(page["mail"]["state"], "ok")
        co = page["mail"]["companies"][0]
        self.assertEqual(co["company"], "example-co")
        self.assertEqual([a["draft"] for a in co["asks"] if a["can_send"]], ["r-512"])
        self.assertEqual([p["label"] for p in co["proposals"] if p["can_decide"]], ["Ghosts/Updates"])
        self.assertEqual([a["op"] for a in co["acts"]], ["archive", "filter_create", "label_create"])
        self.assertEqual(co["acts"][2]["undo"], "done")
        self.assertEqual([s["kind"] for s in co["acts"][0]["chain"]], ["ticket", "session", "pull", "result"])

    def test_a_company_the_reader_may_not_read_is_not_on_the_page(self):
        Store.views["example-labs"] = copy.deepcopy(Store.views["example-co"])
        self.assertEqual([c["company"] for c in self.page()["mail"]["companies"]], ["example-co"])

    def test_no_word_of_a_mail(self):
        Store.views["example-co"]["acts"][0].update(subject="Your invoice", **{"from": "someone@example.com"})
        text = json.dumps(self.page()["mail"])
        self.assertNotIn("Your invoice", text)
        self.assertNotIn("someone@example.com", text)

    def test_a_store_from_before_the_route_answers_404_and_the_page_has_no_mail(self):
        Store.mail = False
        page = self.page()
        self.assertIn("/v1/svc/mail", Store.asked)
        self.assertNotIn("mail", page)
        self.assertTrue(page["companies"])           # the rest of the Command Center is read as before

    def test_another_token_is_refused_and_said(self):
        with self.assertRaises(S.ShiftError):
            self.page(token="not-the-reader")


if __name__ == "__main__":
    unittest.main()
