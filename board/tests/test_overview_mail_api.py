"""The mailboxes on GET /api/overview (docs/board.md, "Mail"): the lab's owner gets each company's
mail as the follower read it; a member gets {"state": "owners"} and none of it (the mailbox is the
owners', the engine's docs/sessions.md "The mailbox"); a board whose stores have no mail route has
no `mail` at all. The follower's document stands in as overview_now's answer."""
import json
import subprocess
import sys
import unittest
from unittest import mock

from common import REPO

from test_api import Base  # noqa: E402

from bromigos_board import api  # noqa: E402
from bromigos_homelab import overview as O  # noqa: E402

MAIL = O.clean_mail(json.loads((REPO / "homelab/tests/fixtures/shift/mail.json").read_text()))


def doc(with_mail=True):
    d = {"schema": 1, "configured": True, "available": True, "companies": [], "needs_you": [], "calendar": [], "upcoming": []}
    if with_mail:
        d["mail"] = {"state": "ok", "companies": MAIL["mail"]}
    return d


class MailOnTheOverview(Base):
    def get(self, d, role=None):
        self.sign_in()
        real = api.session_of

        def as_role(request):
            rec = real(request)
            return dict(rec, role=role) if rec and role else rec
        with mock.patch.object(api, "overview_now", lambda: d), mock.patch.object(api, "session_of", as_role):
            r = self.c.get("/api/overview")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_the_owner_gets_every_companys_mail(self):
        got = self.get(doc())
        self.assertEqual(got["mail"]["state"], "ok")
        self.assertEqual([c["company"] for c in got["mail"]["companies"]], ["example-co", "example-labs"])

    def test_a_member_gets_none_of_it(self):
        got = self.get(doc(), role="member")
        self.assertEqual(got["mail"], {"state": "owners", "companies": []})
        for word in ("k0123456789abcdef", "a00000000000000a4", "EX-31", "mail.google.com"):
            self.assertNotIn(word, json.dumps(got))

    def test_no_route_no_mail(self):
        self.assertNotIn("mail", self.get(doc(False)))
        self.assertNotIn("mail", self.get(doc(False), role="member"))

    def test_mail_for_alone(self):
        self.assertEqual(api.mail_for(doc(), {"role": "member"})["mail"]["state"], "owners")
        self.assertEqual(api.mail_for(doc(), {"role": "owner"})["mail"]["state"], "ok")
        self.assertEqual(api.mail_for(doc(), {})["mail"]["state"], "ok")     # a sign-in from before roles: the owner's


class TheMailContract(unittest.TestCase):
    def test_the_pages_contract_is_what_the_code_makes(self):
        """board/web/tests/mail.spec.ts draws the Mail tab from it."""
        r = subprocess.run([sys.executable, str(REPO / "board/web/scripts/make-mail-contract.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
