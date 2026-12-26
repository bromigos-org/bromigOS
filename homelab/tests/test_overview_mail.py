"""The mailboxes on the Lab board (bromigos_homelab.overview.clean_mail and merge; docs/shift.md,
"Mail"): each company's mailbox page from the store's service port (GET /v1/svc/mail), cleaned to
a fixed list of fields, every company's put together on one page, and nothing at all from a store
without the route. The store stands in as homelab/tests/fixtures/shift/mail.json, whose fields are
those of an owner's GET /v1/t/{c}/mail (tests/ghosts/fake_command.py's mail_view)."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from bromigos_homelab import overview as O

FIX = Path(__file__).resolve().parent / "fixtures" / "shift"
MAIL = json.loads((FIX / "mail.json").read_text())


def keys(doc):
    if isinstance(doc, dict):
        for k, v in doc.items():
            yield k
            yield from keys(v)
    elif isinstance(doc, list):
        for v in doc:
            yield from keys(v)


class CleanMail(unittest.TestCase):
    def setUp(self):
        self.doc = O.clean_mail(MAIL)
        self.co = {c["company"]: c for c in self.doc["mail"]}

    def test_only_the_stores_companies(self):
        self.assertEqual(list(self.co), ["example-co", "example-labs"])

    def test_the_inbox_the_history_and_the_decisions(self):
        co = self.co["example-co"]
        self.assertEqual([a["ask_id"] for a in co["asks"] if a["can_send"]], ["k0123456789abcdef"])
        self.assertEqual([p["proposal_id"] for p in co["proposals"] if p["can_decide"]], ["p00000000000000b1"])
        self.assertEqual([a["op"] for a in co["acts"]], ["archive", "filter_create", "label_add", "label_create"])
        decided = [p for p in co["proposals"] if p["answer"]] + [a for a in co["asks"] if a["answer"]]
        self.assertEqual([(d["answer"]["choice"], d["answer"]["result"]) for d in decided], [("accept", "done"), ("send", "done")])
        self.assertEqual(co["corrected_7d"], 2)
        self.assertTrue(self.co["example-labs"]["mailboxes"][0]["dry_run"])

    def test_the_chain_from_mail_to_work(self):
        act = next(a for a in self.co["example-co"]["acts"] if a["act_id"] == "a00000000000000a4")
        self.assertEqual([s["kind"] for s in act["chain"]], ["ticket", "session", "pull", "result"])   # "invoice" is no step
        ticket, session, pull, result = act["chain"]
        self.assertEqual((ticket["ref"], ticket["url"]), ("EX-31", "https://tracker.example.com/example-co/browse/EX-31/"))
        self.assertEqual(session["short_id"], "GS-77")
        self.assertEqual(session["open"], "/c/example-co/s/ses_01hzx0000000000000000000a4")
        self.assertEqual((pull["repo"], pull["number"], pull["url"]), ("example-co/app", 412, "https://github.com/example-co/app/pull/412"))
        self.assertEqual(result["state"], "merged")

    def test_no_field_that_could_carry_a_mail(self):
        found = set(keys(self.doc))
        for never in ("subject", "from", "to", "body", "address", "snippet"):
            self.assertNotIn(never, found)
        self.assertNotIn("never shown", json.dumps(self.doc))

    def test_only_a_gmail_link(self):
        links = {a["ask_id"]: a["link"] for a in self.co["example-co"]["asks"]}
        self.assertEqual(links, {"k0123456789abcdef": "https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4e5", "k00000000000000aa": None})

    def test_bad_rows_are_left_out(self):
        doc = O.clean_mail({"companies": [{"slug": "example-co", "name": "Example Co"}], "mail": [{"company": "example-co",
            "acts": [{"act_id": "nope", "op": "archive"}, {"act_id": "a00000000000000a9", "op": "send_everything"}],
            "asks": [{"ask_id": "k1"}], "proposals": [{"proposal_id": "p00000000000000b9", "answer": {"choice": "maybe"}}],
            "mailboxes": [{"account": "Bad Name"}]}]})
        co = doc["mail"][0]
        self.assertEqual((co["acts"], co["asks"], co["mailboxes"]), ([], [], []))
        self.assertIsNone(co["proposals"][0]["answer"])
        with self.assertRaises(Exception):
            O.clean_mail(["not", "an", "object"])


class OnePage(unittest.TestCase):
    def read(self, with_mail):
        store = json.loads((FIX / "overview.json").read_text())
        if with_mail:
            store["mail"] = MAIL
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "store.json")
            Path(path).write_text(json.dumps(store))
            return O.read(O.FixtureSource(path), ["example-co", "example-labs"])

    def test_every_companys_mail_on_one_page(self):
        page = O.merge([{"got": self.read(True)}])
        self.assertEqual(page["mail"]["state"], "ok")
        self.assertEqual([c["company"] for c in page["mail"]["companies"]], ["example-co", "example-labs"])

    def test_a_store_without_the_route_has_no_mail(self):
        got = self.read(False)
        self.assertIsNone(got["mail"])
        self.assertNotIn("mail", O.merge([{"got": got}]))


if __name__ == "__main__":
    unittest.main()
