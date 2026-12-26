"""The mailbox page on the Lab board's Mail tab (docs/shift.md, "Mail"): the same answer an owner's
`bromigos mail triage` reads (GET /v1/t/{c}/mail, the stand-in store's mail_view in
fake_command.py), as the board's follower reads it for every company from the store's service
port (GET /v1/svc/mail) and puts it on its one page: the inbox, the action history and the
decision log, and each item's chain to the work its mail led to.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_mail_board.py
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import fake_command

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "homelab" / "lib"))

from bromigos_homelab import overview as O  # noqa: E402

COMPANIES = [{"slug": "example-co", "name": "Example Co", "role": None, "color": 0}]


def store_answer(chain=None):
    """GET /v1/svc/mail for example-co: the owner's mailbox view, company by company."""
    view = copy.deepcopy(fake_command.Command().mail_view["example-co"])
    if chain is not None:
        view["acts"][0]["chain"] = chain
    return {"schema": 1, "companies": COMPANIES, "mail": [dict(view, company="example-co")]}


def board_page(answer):
    """What the follower makes of a store that answers `answer` at /v1/svc/mail (and nothing at all when None)."""
    store = json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text())
    if answer is not None:
        store["mail"] = answer
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "store.json")
        Path(path).write_text(json.dumps(store))
        got = O.read(O.FixtureSource(path), ["example-co", "example-labs"])
    return O.merge([{"got": got}])


class MailOnTheBoard(unittest.TestCase):
    def test_the_owners_mailbox_view_reaches_the_board(self):
        page = board_page(store_answer())
        self.assertEqual(page["mail"]["state"], "ok")
        co = page["mail"]["companies"][0]
        self.assertEqual(co["company"], "example-co")
        # the inbox: the send that waits and the filter to decide
        self.assertEqual([a["draft"] for a in co["asks"] if a["can_send"]], ["r-512"])
        self.assertEqual([p["label"] for p in co["proposals"] if p["can_decide"]], ["Ghosts/Updates"])
        # the action history, in the store's order, with why and undo
        self.assertEqual([a["op"] for a in co["acts"]], ["archive", "filter_create", "label_create"])
        self.assertEqual(co["acts"][2]["undo"], "done")
        self.assertEqual(co["corrected_7d"], 2)

    def test_a_mails_chain_to_its_work(self):
        page = board_page(store_answer(chain=[
            {"kind": "ticket", "ref": "EX-31", "url": "https://tracker.example.com/example-co/browse/EX-31/"},
            {"kind": "session", "short_id": "GS-77"},
            {"kind": "pull", "repo": "example-co/app", "number": 412, "url": "https://github.com/example-co/app/pull/412"},
            {"kind": "result", "state": "merged"}]))
        chain = page["mail"]["companies"][0]["acts"][0]["chain"]
        self.assertEqual([(s["kind"], s.get("ref") or s.get("short_id") or s.get("number") or s.get("state")) for s in chain],
                         [("ticket", "EX-31"), ("session", "GS-77"), ("pull", 412), ("result", "merged")])

    def test_no_word_of_a_mail(self):
        answer = store_answer()
        answer["mail"][0]["acts"][0].update(subject="Your invoice", **{"from": "someone@example.com"})
        text = json.dumps(board_page(answer)["mail"])
        self.assertNotIn("Your invoice", text)
        self.assertNotIn("someone@example.com", text)

    def test_a_store_without_the_route(self):
        self.assertNotIn("mail", board_page(None))


if __name__ == "__main__":
    unittest.main()
