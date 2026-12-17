"""`bromigos ghosts schedule` and `bromigos ghosts acts`: the jobs, a run now that the tick
carries out, the budgets, and the stop switch through the lab's receiver, against the
stand-in store (fake_command.py).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_schedule_acts.py
"""
import copy
import itertools
import json
from unittest import mock

from test_ghosts import Base, G  # noqa: F401


def job(company, ident, title, tier, next_run, enabled=True):
    return {"company": company, "id": ident, "title": title, "when": "every weekday at 7:00", "timezone": "UTC", "kind": "digest",
            "model_tier": tier, "model": None, "enabled": enabled, "next_run": next_run, "last_run": None, "session_id": None,
            "removed_at": None, "tools": []}


JOBS = [job("example-co", "morning", "Morning brief", "subscription", "2026-11-29T07:00:00Z"),
        job("example-co", "keeper", "Docs keeper", "local", "2026-11-28T18:00:00Z"),
        job("example-co", "recap", "Weekly recap", "subscription", None, enabled=False),
        job("other-co", "watch", "Competitor watch", "local", "2026-11-29T09:00:00Z")]


class Schedule(Base):
    def setUp(self):
        super().setUp()
        self.store.command.schedules = copy.deepcopy(JOBS)

    def test_the_jobs(self):
        code, out, err = self.run_cli("schedule")
        self.assertEqual((code, err), (0, ""))
        self.golden("schedule.txt", out)
        self.assertIn("Example Co: 2 on, 1 paused", out)
        self.assertLess(out.index("keeper"), out.index("morning"))          # the next run first
        self.assertLess(out.index("morning"), out.index("recap"))           # paused last
        self.assertEqual(self.run_cli("schedule", "status", "--company", "other-co")[0], 0)

    def test_run_now_waits_for_the_tick(self):
        code, out, err = self.run_cli("schedule", "run", "morning", "--company", "example-co")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("on a Claude account with room", out)
        self.assertIn("Started: Morning brief runs now.", out)
        self.assertEqual([c["job"] for c in self.store.command.choices.values()], ["morning"])

    def test_run_refused_by_the_tick(self):
        self.store.command.run_refusal = "Not started: no account has room until 15:00."
        code, out, _ = self.run_cli("schedule", "run", "morning", "--company", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("no account has room", out)

    def test_run_no_wait_and_json(self):
        code, out, _ = self.run_cli("schedule", "run", "morning", "--company", "example-co", "--no-wait", "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["state"], doc["job"]), (0, "queued", "morning"))

    def test_run_refusals(self):
        self.assertEqual(self.run_cli("schedule", "run", "nope", "--company", "example-co")[0], G.DENIED)
        code, _out, err = self.run_cli("schedule", "run", "recap", "--company", "example-co")
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("does not offer", err)
        self.assertEqual(self.run_cli("schedule", "run", "Not An Id", "--company", "example-co")[0], G.BAD)
        self.assertEqual(self.run_cli("schedule", "frobnicate")[0], G.BAD)


class Yes(Base):
    """What an owner let the lab do outside the company until taken back."""

    def test_the_list(self):
        code, out, err = self.run_cli("yes")
        self.assertEqual((code, err), (0, ""))
        self.golden("yes.txt", out)
        self.assertIn("used 14 times", out)
        self.assertNotIn("Something taken back", out)
        self.assertIn("Asked every time: it deletes or cancels something.", out)
        doc = json.loads(self.run_cli("yes", "--company", "example-co", "--json")[1])
        self.assertEqual([y["what"] for y in doc["companies"][0]["yeses"] if y["stands"]], ["act:publish"])

    def given(self):
        return [(y["what"], y["for"]) for y in self.store.command.yeses["example-co"]["yeses"] if y["stands"]]

    def test_given_and_taken_back_in_one_step_each(self):
        code, _out, err = self.run_cli("yes", "give", "mail:send", "--company", "example-co")
        self.assertEqual(code, G.BAD)
        self.assertIn("--yes", err)
        code, out, _ = self.run_cli("yes", "give", "mail:send", "--company", "example-co", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("The mail keeper may do this for example-co without asking you, until you take it back. No one else in the lab.", " ".join(out.split()))
        self.assertIn(("mail:send", "mail"), self.given(), "the one that needs it")
        code, out, _ = self.run_cli("yes", "back", "act:publish", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn("no longer covers the job Blog writer", " ".join(out.split()))
        self.assertNotIn(("act:publish", "schedule:blog-writer"), self.given())

    def test_the_whole_lab_only_when_said(self):
        code, out, _ = self.run_cli("yes", "give", "act:publish", "--for", "everyone", "--company", "example-co", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("EVERY job and EVERY ghost in the lab may do this", " ".join(out.split()))
        self.assertIn(("act:publish", "everyone"), self.given())
        code, _out, err = self.run_cli("yes", "back", "act:publish", "--company", "example-co")
        self.assertEqual(code, G.BAD)
        self.assertIn("2 have it", err)
        self.assertEqual(self.run_cli("yes", "back", "act:publish", "--for", "everyone", "--company", "example-co")[0], 0)
        self.assertEqual(self.given(), [("act:publish", "schedule:blog-writer")], "the job keeps its own")

    def test_it_never_guesses_whom(self):
        wanted = self.store.command.yeses["example-co"]["wanted"]
        wanted.append(dict(wanted[0], **{"for": "schedule:launch-notes", "by_words": "the job Launch notes"}))
        code, _out, err = self.run_cli("yes", "give", "mail:send", "--company", "example-co", "--yes")
        self.assertEqual(code, G.BAD)
        self.assertIn("--for: mail, schedule:launch-notes", err)

    def test_what_it_refuses(self):
        self.assertEqual(self.run_cli("yes", "give", "act:delete_post", "--company", "example-co", "--yes")[0], G.DENIED)
        self.assertEqual(self.run_cli("yes", "give", "act:unheard_of", "--company", "example-co", "--yes")[0], G.BAD)
        self.assertEqual(self.run_cli("yes", "give", "act:publish", "--for", "all", "--company", "example-co", "--yes")[0], G.BAD)
        self.assertEqual(self.run_cli("yes", "back", "mail:send", "--company", "example-co")[0], G.BAD)
        self.assertEqual(self.run_cli("yes", "give", "publish", "--company", "example-co")[0], G.BAD)
        self.assertEqual(self.run_cli("yes", "frobnicate")[0], G.BAD)


class Acts(Base):
    def test_the_budgets(self):
        code, out, err = self.run_cli("acts")
        self.assertEqual((code, err), (0, ""))
        self.golden("acts.txt", out)
        self.assertIn("Example Co: making things is on", out)
        self.assertIn("140 of 500 credits this week · 360 left", out)
        self.assertIn("1 refused today", out)
        self.assertIn("Other Co: making things is not reported", out)

    def test_json(self):
        doc = json.loads(self.run_cli("acts", "--json")[1])
        ex = next(c for c in doc["companies"] if c["company"] == "example-co")
        self.assertEqual((ex["state"], ex["budgets"][0]["connection"], ex["budgets"][0]["left"]), ("on", "studio", "360"))

    def test_stop_then_start_waits_for_the_lab(self):
        code, out, err = self.run_cli("acts", "stop", "--company", "example-co")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("every act of this business is refused", out)
        self.assertIn("The lab reports making things stopped", out)
        self.assertIs(self.store.command.stopped["example-co"], True)
        code, out, _ = self.run_cli("acts", "start", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn("The lab reports making things on again", out)
        self.assertIn("making things is on", self.run_cli("acts", "--company", "example-co")[1])

    def test_a_stop_the_lab_never_reports_is_exit_five(self):
        self.store.command.stop_reported = False
        clock = itertools.count(self_now := G.now(), 60)
        with mock.patch.object(G, "now", lambda: next(clock)):
            code, out, _ = self.run_cli("acts", "stop", "--company", "example-co")
        self.assertEqual(code, 5)
        self.assertIn("hasn't reported it yet", out)
        self.assertIn("bromigos lab doctor", out)
        self.assertTrue(self_now)

    def test_check_says_what_a_stop_would_do_and_sends_nothing(self):
        code, out, err = self.run_cli("acts", "stop", "--company", "example-co", "--check")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Making things is on", out)
        self.assertIn("may stop every act of example-co from here", out)
        self.assertIn("Checked only: nothing was sent.", out)
        self.assertNotIn("example-co", self.store.command.stopped)
        doc = json.loads(self.run_cli("acts", "start", "--company", "example-co", "--check", "--json")[1])
        self.assertEqual((doc["would"], doc["already"], doc["changed"]), ("would_lift", True, False))

    def test_check_meets_the_same_refusals(self):
        self.assertEqual(self.run_cli("acts", "stop", "--company", "nobody-co", "--check")[0], G.DENIED)
        self.store.command.no_stop_check = True
        code, out, _err = self.run_cli("acts", "stop", "--company", "example-co", "--check")
        self.assertEqual(code, 1)
        self.assertIn("can't check a stop without making it", out)
        self.assertNotIn("example-co", self.store.command.stopped)

    def test_stop_refusals(self):
        self.assertEqual(self.run_cli("acts", "stop")[0], G.BAD)                  # one company, named
        self.assertEqual(self.run_cli("acts", "stop", "--company", "nobody-co")[0], G.DENIED)
        self.store.command.no_stop_route = True
        code, _out, err = self.run_cli("acts", "stop", "--company", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("doesn't take the stop switch yet", err)
