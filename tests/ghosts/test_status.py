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

    def fleet(self, company, state, enabled, **extra):
        f = {"enabled": enabled, "heard_at": "2026-11-28T11:57:00Z", "driver": "heartbeat", "timer": True, "egress": "enforce",
             "engine": "1a2b3c4d" * 5}
        f.update(extra)
        return {"id": "fleet", "group": "code", "name": "The fleet", "kind": "github", "state": state, "connect": "settings",
                "may": ["act"], "fleet": f,
                "detail": "Switched off: the tick runs nothing (AGENTS_ENABLED)." if not enabled else "Ticking: started by its own clock."}

    def test_the_fleet_row_shows_the_switch_the_timer_the_egress_and_the_engine(self):
        """The broker's fleet row (on or off, the last tick, what starts it, the timer pool, the
        shells' egress, the engine commit) is a line of its own, and what it shows is no longer
        among what the sign-in can't see (BROMI-315)."""
        conns = copy.deepcopy(fake_command.CONNECTIONS)
        for slug in conns:
            conns[slug]["entries"].append(self.fleet(slug, "on", True))
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            out = self.run_cli("status")[1]
        self.assertIn("Fleet on · last tick 3 min ago · started by its own clock · timer pool on · "
                      "shells' traffic held to the allowed sites · engine 1a2b3c4", self.text)
        self.assertNotIn("Not visible with your sign-in", out)
        self.assertNotIn("The fleet", out, "a line of its own, not a name in On")
        # switched off: said, with the broker's words
        conns["example-co"]["entries"][-1] = self.fleet("example-co", "off", False, timer=False)
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            self.run_cli("status", "--company", "example-co")
        self.assertIn("Fleet switched off · last tick 3 min ago · started by its own clock · timer pool off", self.text)
        self.assertIn("Switched off: the tick runs nothing (AGENTS_ENABLED).", self.text)
        # and in the JSON
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            doc = json.loads(self.run_cli("status", "--json", "--company", "example-co")[1])
        [co] = doc["companies"]
        self.assertEqual((co["fleet"]["enabled"], co["fleet"]["timer"], co["fleet"]["egress"], co["not_seen"]), (False, False, "enforce", []))

    def test_reviews_waiting_for_their_plan_reset_show_the_reset(self):
        """The engine's BROMI-1541: a review whose reviewers' plan is out waits for its reset; the
        fleet row says which and when, in the text and in --json, soonest first; a bad one is left out."""
        conns = copy.deepcopy(fake_command.CONNECTIONS)
        waits = [{"repo": "app", "issue": 9, "until": "2026-11-29T00:13:00Z"}, {"repo": "app", "issue": 7, "until": "2026-11-28T17:00:00Z"},
                 {"repo": "../etc", "issue": 1, "until": "2026-11-28T17:00:00Z"}, {"repo": "app", "issue": 8, "until": "soon"}]
        conns["example-co"]["entries"].append(self.fleet("example-co", "on", True, review_waits=waits))
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            doc = json.loads(self.run_cli("status", "--json", "--company", "example-co")[1])
            self.run_cli("status", "--company", "example-co")
        [co] = doc["companies"]
        self.assertEqual(co["fleet"]["review_waits"], [{"repo": "app", "issue": 7, "until": "2026-11-28T17:00:00Z"},
                                                       {"repo": "app", "issue": 9, "until": "2026-11-29T00:13:00Z"}])
        self.assertIn("Reviews 2 wait for their reviewers' plan reset · app#7 at 2026-11-28 17:00, app#9 at 2026-11-29 00:13", self.text)
        conns["example-co"]["entries"][-1] = self.fleet("example-co", "on", True)
        with mock.patch.dict(fake_command.CONNECTIONS, conns):
            doc = json.loads(self.run_cli("status", "--json", "--company", "example-co")[1])
            self.run_cli("status", "--company", "example-co")
        self.assertEqual(doc["companies"][0]["fleet"]["review_waits"], [])
        self.assertNotIn("Reviews ", self.text)

    def test_without_a_fleet_row_what_the_sign_in_cannot_see_is_said(self):
        out = self.run_cli("status", "--company", "example-co")[1]
        self.assertIn("Not visible with your sign-in", out)
        self.assertNotIn("Fleet ", out)

    def test_bad_option(self):
        self.assertEqual(self.run_cli("status", "--frobnicate")[0], G.BAD)
        self.assertEqual(self.run_cli("status", "--company", "Not A Slug")[0], G.BAD)
