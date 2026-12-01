"""`bromigos ghosts status`: is everything on, per company, against the stand-in store
(fake_command.py), with a golden text in golden/.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_status.py
"""
import copy
import json
from unittest import mock

import fake_command
from test_ghosts import Base, G  # noqa: F401


def job(company, ident, title, tier, next_run, enabled=True):
    return {"company": company, "id": ident, "title": title, "when": "every weekday at 7:00", "timezone": "UTC", "kind": "digest",
            "model_tier": tier, "model": None, "enabled": enabled, "next_run": next_run, "last_run": None, "session_id": None,
            "removed_at": None, "tools": []}


JOBS = [job("example-co", "morning", "Morning brief", "subscription", "2026-11-29T07:00:00Z"),
        job("example-co", "keeper", "Docs keeper", "local", "2026-11-28T18:00:00Z"),
        job("example-co", "recap", "Weekly recap", "subscription", None, enabled=False),
        job("other-co", "watch", "Competitor watch", "local", "2026-11-29T09:00:00Z")]


class Status(Base):
    def run_cli(self, *argv):
        """As Base's, with the text's lines joined: a sentence a line wraps still reads whole."""
        code, out, err = super().run_cli(*argv)
        self.text = " ".join(out.split())
        return code, out, err

    def setUp(self):
        super().setUp()
        self.store.command.schedules = copy.deepcopy(JOBS)

    def test_every_company_with_what_needs_a_look(self):
        code, out, err = self.run_cli("status")
        self.assertEqual((code, err), (1, ""))
        self.golden("status.txt", out)
        # example-co: its jobs on the lab's models have no gateway key
        self.assertIn("Example Co (you own it): 1 thing needs a look", out)
        self.assertIn("1 job runs on the lab's own models", self.text)
        # other-co: Google needs signing in again, and the broker went quiet
        self.assertIn("Fix: bromigos connect google --company other-co", out)
        self.assertIn("hasn't reported", out)
        self.assertIn("Morning brief · Claude · next", out)
        self.assertIn("1 paused", out)
        self.assertIn("Not visible with your sign-in", out)

    def test_everything_on_exits_zero(self):
        self.store.command.schedules = [j for j in JOBS if j["model_tier"] == "subscription" and j["company"] == "example-co"]
        code, out, _ = self.run_cli("status", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn("Example Co (you own it): everything is on", out)
        self.assertIn("Not connected GitHub", out)

    def test_a_sign_in_the_lab_has_not_picked_up(self):
        conns = copy.deepcopy(fake_command.CONNECTIONS)
        conns["example-co"]["entries"][0].update(state="not_connected", pending=True,
                                                 changed={"at": "2026-11-28T11:40:00Z", "action": "connected", "connection": "google"})
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            out = self.run_cli("status", "--company", "example-co")[1]
        self.assertIn("Google Workspace was connected 20 min ago and the lab still hasn't picked it up: that takes about 7 minutes", self.text)
        conns["example-co"]["entries"][0]["changed"]["at"] = "2026-11-28T11:57:00Z"      # 3 minutes: still on its way
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            out = self.run_cli("status", "--company", "example-co")[1]
        self.assertNotIn("picked it up", self.text)
        self.assertNotIn("Google Workspace", out.split("Not connected", 1)[-1].split("\n")[0])

    def test_google_without_the_customer_marking(self):
        conns = copy.deepcopy(fake_command.CONNECTIONS)
        conns["example-co"]["entries"][0]["customer_data"] = "not_marked"
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            out = self.run_cli("status", "--company", "example-co")[1]
        self.assertIn("nobody has said which folders", self.text)

    def test_json_names_the_gaps_and_never_a_value(self):
        code, out, _ = self.run_cli("status", "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["kind"]), (1, "ghosts.status"))
        gaps = {(g["company"], g["id"]) for co in doc["companies"] for g in co["gaps"]}
        self.assertIn(("example-co", "gateway"), gaps)
        self.assertIn(("other-co", "signin.google"), gaps)
        self.assertIn(("other-co", "feed"), gaps)
        for co in doc["companies"]:
            for e in co["connections"]:
                self.assertFalse({"token", "refresh_token", "secret", "value"} & set(e))

    def test_bad_option(self):
        self.assertEqual(self.run_cli("status", "--frobnicate")[0], G.BAD)
        self.assertEqual(self.run_cli("status", "--company", "Not A Slug")[0], G.BAD)
