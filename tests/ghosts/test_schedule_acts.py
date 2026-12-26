"""`bromigos ghosts schedule` and `bromigos ghosts acts`: the jobs, a run now that the tick
carries out, the budgets, and the stop switch through the lab's receiver, against the
stand-in store (fake_command.py).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_schedule_acts.py
"""
import copy
import itertools
import json
from unittest import mock

from test_ghosts import CLI, Base, G  # noqa: F401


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


class Facts(Base):
    """What another company's lead may ask this one's (the engine's docs/lead-questions.md)."""

    def setUp(self):
        super().setUp()
        self.store.command.lead_facts = {"example-co": {"other-co": ["engine"], "third-co": []}}

    def test_the_list(self):
        code, out, err = self.run_cli("facts")
        self.assertEqual((code, err), (0, ""))
        self.golden("facts.txt", out)
        self.assertIn("other-co may ask for engine.", out)
        self.assertIn("third-co may ask for nothing.", out)
        doc = json.loads(self.run_cli("facts", "list", "--company", "example-co", "--json")[1])
        self.assertEqual((doc["kind"], doc["companies"][0]["companies"][0]), ("ghosts.facts", {"company": "other-co", "facts": ["engine"]}))

    def test_allowed_and_taken_back(self):
        code, _out, err = self.run_cli("facts", "allow", "other-co", "fleet", "--company", "example-co")
        self.assertEqual((code, self.store.command.lead_facts_puts), (G.BAD, []))
        self.assertIn("--yes", err)
        code, out, _ = self.run_cli("facts", "allow", "other-co", "fleet", "--company", "example-co", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("whether your ghosts are on, and when they last looked for work (new)", " ".join(out.split()))
        self.assertIn("facts back other-co fleet --company example-co", out, "what was added, not what it could ask before")
        self.assertEqual(self.run_cli("facts", "allow", "other-co", "flow", "--yes")[0], G.BAD, "which company answers is said")
        self.assertEqual(self.store.command.lead_facts_puts, [("example-co", {"schema": 1, "company": "other-co", "facts": ["engine", "fleet"], "was": ["engine"]})], "added to what it had")
        self.assertEqual(self.run_cli("facts", "back", "other-co", "engine", "--company", "example-co")[0], 0)
        self.assertEqual(self.store.command.lead_facts["example-co"]["other-co"], ["fleet"])
        code, out, _ = self.run_cli("facts", "back", "other-co", "--company", "example-co")
        self.assertEqual((code, self.store.command.lead_facts["example-co"]["other-co"]), (0, []))
        self.assertIn("for nothing", out)
        puts = len(self.store.command.lead_facts_puts)
        self.assertIn("Nothing changed", self.run_cli("facts", "back", "other-co", "--company", "example-co")[1])
        self.assertEqual(len(self.store.command.lead_facts_puts), puts)

    def test_what_it_refuses(self):
        for args in (("allow", "other-co"), ("allow", "other-co", "money"), ("allow",), ("back",), ("allow", "Other Co", "engine"), ("allow", "nobody-co", "engine"), ("frobnicate",), ("list", "x")):
            self.assertEqual(self.run_cli("facts", *args, "--company", "example-co")[0], G.BAD, args)
        self.store.command.lead_facts_refuse = "needs_person"
        code, _out, err = self.run_cli("facts", "allow", "third-co", "engine", "--company", "example-co", "--yes")
        self.assertEqual(code, G.DENIED)
        self.assertIn("signed in as themselves", err)
        self.store.command.lead_facts = {}
        code, _out, err = self.run_cli("facts")
        self.assertEqual((code, "not on for example-co: the lab has them off" in err), (G.DENIED, True), err)
        for whose in ("third-co", "example-co,third-co"):
            code, _out, err = self.run_cli("facts", "--company", whose)
            self.assertEqual((code, "no owner of third-co" in err), (G.DENIED, True), "and that is another matter")

    def test_the_company_named_is_the_one_that_answers(self):
        self.store.command.lead_facts["other-co"] = {"example-co": ["flow"]}
        self.assertEqual(self.run_cli("facts", "allow", "example-co", "engine", "--company", "other-co", "--yes")[0], 0)
        self.assertEqual(self.run_cli("facts", "back", "example-co", "flow", "--company", "other-co")[0], 0)
        self.assertEqual([(c, b["company"], b["facts"]) for c, b in self.store.command.lead_facts_puts],
                         [("other-co", "example-co", ["flow", "engine"]), ("other-co", "example-co", ["engine"])])
        self.assertEqual(self.store.command.lead_facts, {"other-co": {"example-co": ["engine"]}, "example-co": {"other-co": ["engine"], "third-co": []}})

    def test_who_set_it_is_the_newest_change_in_whatever_order(self):
        changes = [{"company": "other-co", "facts": ["engine"], "by": by, "at": at} for by, at in
                   (("Alex", "2026-12-01T07:00:00Z"), ("Sam", "2026-12-03T07:00:00Z"), ("Kim", "2026-12-02T07:00:00Z"), ("Lou", None))]
        for order in itertools.permutations(changes):
            said = G.render_lead_facts([("example-co", "example-co", {"companies": [{"company": "other-co", "facts": ["engine"]}], "changes": list(order), "questions": []})], G.now())
            self.assertIn("Set by Sam", said)

    def test_the_questions_shown_are_the_newest(self):
        asked = [{"company": f"co-{n:02}", "facts": ["engine"], "side": "in", "state": "given", "at": f"2026-12-{n:02}T07:00:00Z"} for n in range(1, 12)]
        for order in (asked, asked[::-1], asked[5:] + asked[:5]):
            said = G.render_lead_facts([("example-co", "example-co", {"companies": [], "changes": [], "questions": order})], G.now())
            self.assertEqual([line.split()[1] for line in said.splitlines() if line.startswith("  - ")], [f"co-{n:02}" for n in range(11, 1, -1)])

    def test_another_owners_change_is_never_undone(self):
        for words in (("allow", "other-co", "fleet", "--yes"), ("back", "other-co", "engine")):
            self.store.command.lead_facts["example-co"]["other-co"] = ["engine", "flow"]
            self.store.command.lead_facts_meanwhile = []
            code, _out, err = self.run_cli("facts", *words, "--company", "example-co")
            self.assertEqual((code, self.store.command.lead_facts["example-co"]["other-co"]), (G.UNREACHABLE, []), words)
            self.assertIn("nothing was changed", err)

    def test_an_empty_company_or_an_odd_list_changes_nothing(self):
        for words in (("allow", "other-co", "fleet", "--yes"), ("back", "other-co"), ("list",)):
            for none in ("", " , ", "\t", "\n,\t"):
                self.assertEqual(self.run_cli("facts", *words, "--company", none)[0], G.BAD, words)
        for odd in ("not-engine", None, [7], ["en\x1b[2Jgine"], {"engine": True}):
            self.store.command.lead_facts["example-co"]["other-co"] = odd
            for words in (("allow", "other-co", "fleet", "--yes"), ("back", "other-co"), ("list",)):
                code, out, err = self.run_cli("facts", *words, "--company", "example-co")
                self.assertEqual((code, "\x1b" in out + err), (G.UNREACHABLE, False), (odd, words))
        self.assertEqual(self.store.command.lead_facts_puts, [])
        doc = {"companies": [], "changes": [{"company": "other-co", "facts": [], "by": {}, "at": []}],
               "questions": [{"company": "other-co", "facts": ["engine"], "side": side, "state": side, "at": side} for side in ([], {}, None, 10 ** 400)]}
        self.assertEqual(G.render_lead_facts([({}, "example-co", doc)], G.now()).count("a question with other-co for engine"), 4)
        twice = {"schema": 1, "companies": [{"company": "other-co", "facts": f} for f in ([], ["engine"])], "changes": [], "questions": []}
        with mock.patch.object(G.Store, "get", return_value=twice):
            self.assertEqual(self.run_cli("facts", "back", "other-co", "--company", "example-co")[0], G.UNREACHABLE, "which of the two stands?")
        with mock.patch.object(G.Store, "get", return_value={"tenants": 42}):
            self.assertEqual(self.run_cli("facts")[0], G.DENIED)
        self.store.command.lead_facts["example-co"]["other-co"] = ["fleet"]
        self.assertNotIn("Set by Alex", self.run_cli("facts")[1], "his was another list")
        slug = "a" * 62
        said = G.render_lead_facts([(slug + n, slug + n, {"companies": [{"company": "other-co", "facts": ["engine"]}], "questions": [],
                                                          "changes": [{"company": "other-co", "facts": ["engine"], "by": "@FANDROID\x1b[2J", "at": None}]}) for n in "bc"], G.now())
        self.assertIn(f"{slug}b:", said)
        self.assertIn(f"{slug}c:", said)
        self.assertEqual((said.count("Set by @FANDROID some time ago."), "\x1b" in said), (2, False), "a person's name as it is")
        said = " ".join(G.render_lead_facts([("example-co", "example-co", {"companies": [{"company": "other-co", "facts": ["nothing"]}], "changes": [],
                                             "questions": [{"company": "other-co", "facts": ["engine"], "side": "in", "state": "gi\u200bven", "at": None}]})], G.now()).split())
        self.assertNotIn("may ask for nothing.", said)
        self.assertNotIn(": given.", said)
        # A fact of a newer store is kept, and taken back with all of them.
        self.store.command.lead_facts["example-co"]["other-co"] = ["engine", "disk"]
        self.assertEqual(self.run_cli("facts", "allow", "other-co", "fleet", "--company", "example-co", "--yes")[0], 0)
        self.assertEqual(self.store.command.lead_facts["example-co"]["other-co"], ["engine", "disk", "fleet"])
        self.store.command.lead_facts["example-co"]["other-co"] = ["engine", "nothing"]
        self.assertNotIn("for: nothing.", self.run_cli("facts", "back", "other-co", "engine", "--company", "example-co")[1], "a fact of that name is still open")
        self.assertEqual(self.run_cli("facts", "back", "other-co", "--company", "example-co")[0], 0)
        self.assertEqual(self.store.command.lead_facts["example-co"]["other-co"], [])

    def test_done_is_said_when_the_store_says_so(self):
        for said in ({}, {"schema": 1, "companies": [{"company": "third-co", "facts": []}], "changes": [], "questions": []}, {"schema": 1, "companies": [], "changes": [], "questions": []}):
            self.store.command.lead_facts["example-co"]["third-co"], self.store.command.lead_facts_said = [], said
            code, out, err = self.run_cli("facts", "allow", "third-co", "engine", "--company", "example-co", "--yes")
            self.assertEqual((code, "may ask example-co's for: engine" in out), (G.UNREACHABLE, False), (said, err))
        self.assertEqual(self.run_cli("facts", "allow", "other-co", "fleet", "--company", "example-co", "--company", "other-co", "--yes")[0], G.BAD, "two companies: neither")

    def test_a_no_at_the_terminal_changes_nothing(self):
        for said, puts in (("n", 0), ("", 0), ("y", 1)):
            with mock.patch.object(CLI, "interactive", return_value=True), mock.patch.object(CLI, "ask", return_value=said):
                self.assertEqual(self.run_cli("facts", "allow", "third-co", "engine", "--company", "example-co")[0], 0)
            self.assertEqual(len(self.store.command.lead_facts_puts), puts, said)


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
