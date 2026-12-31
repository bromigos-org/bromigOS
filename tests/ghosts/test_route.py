"""Where one of the owner's asks is worked (lib/bromigos_route.py; docs/coordinator-mcp.md, "Routing an owner's ask"):
the fleet by default, a builder on this computer for what needs it, the owner only for what the Lead says is theirs
(money, legal matters, secrets, arming) or an act only they may do; a word alone asks for a reading. The tool itself, against the stand-in store, is in test_coordinator_mcp.py (RouteAsk).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_route.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / "lib"))

import bromigos_route as R  # noqa: E402

OK = ("ok", "the fleet is taking work")


class Route(unittest.TestCase):
    def test_product_work_goes_to_the_fleet_by_default(self):
        r = R.route([], "Make the calendar show the whole week\nPeople miss Sunday's events", "brodec", OK)
        self.assertEqual(r.route, "fleet")
        self.assertEqual(r.reason, "it is work in brodec that a ghost can do")
        self.assertEqual(r.notes, [])

    def test_what_needs_this_computer_goes_to_a_builder_here(self):
        for need in ("this_computer", "screen", "owner_device", "workstation", "local_secret", "hardware"):
            r = R.route([need], "Tidy the status bar", "brodec", OK)
            self.assertEqual(r.route, "local", need)
            self.assertEqual(r.reason, R.LOCAL_NEEDS[need], need)

    def test_a_repository_is_never_a_reason_against_the_fleet(self):
        for repo in ("agents", "homelab", "ghost", "bromigOS", None):
            for state in (OK, ("full", "every work slot is in use (6 of 6)"), ("unknown", "")):
                self.assertEqual(R.route([], "Make the tick read faster", repo, state).route, "fleet", (repo, state))

    def test_the_old_needs_are_taken_and_decide_nothing(self):
        for old in (["engine"], ["lab"], ["engine", "lab"]):
            r = R.route(old, "Make the tick read faster", "agents", OK)
            self.assertEqual(r.route, "fleet", old)
            self.assertEqual(r.notes, [f"{' and '.join(old)}: no longer a need, and it decided nothing (ghosts change the engine's and the lab's files)"])
            self.assertFalse(set(old) & set(R.NEEDS), "no caller is offered them")
        r = R.route(["lab", "screen"], "Tidy the status bar", "homelab", OK)
        self.assertEqual((r.route, r.reason), ("local", R.LOCAL_NEEDS["screen"]))

    def test_a_file_no_ghost_can_change_goes_to_a_builder_only_when_the_lead_names_it(self):
        r = R.route(["guarded_file"], "Give the tests job more room", "agents", OK)
        self.assertEqual((r.route, r.reason), ("local", "it changes a workflow file or a file that instructs agents, which no ghost can change yet"))
        self.assertEqual(R.route([], "Change .github/workflows/ci.yml", "agents", OK).route, "fleet")

    def test_words_that_need_this_computer_are_read_when_no_need_was_named(self):
        for words in ("Take a screenshot of the bar", "Fix Hyprland's gaps", "Pair my phone with the desk", "Update the dotfiles"):
            self.assertEqual(R.route([], words, None, OK).route, "local", words)
        self.assertEqual(R.route([], "Write to the landlord\nsend it\nas me", None, OK).route, "owner")
        self.assertEqual(R.route([], "Make the phone app's chat list faster", "brodec", OK).route, "fleet")
        self.assertEqual(R.route([], "Show what each plan pays for on the pricing page", "brodec", OK).route, "fleet")

    def test_only_money_legal_secrets_and_arming_reach_the_owner(self):
        for need in R.OWNER_NEEDS:
            r = R.route([need, "screen"], "Anything", "brodec", OK)
            self.assertEqual(r.route, "owner", need)
            self.assertEqual(r.reason, R.OWNER_NEEDS[need])

    def test_a_word_alone_asks_for_a_reading_and_starts_nothing(self):
        """31 December 2026: "contract" in "contract test" sent work to the owner."""
        for words, hit in (("Pay the hosting bill", "pay"), ("Rotate the store's secret", "secret"), ("Cover the parser with a contract test", "contract"),
                           ("Arm the trader", "arm the"), ("Move the funds", "funds"), ("Read the legal terms", "legal"), ("Buy a second GPU", "buy")):
            with self.subTest(words):
                r = R.route([], words, "brodec", OK)
                self.assertEqual((r.route, r.words), ("fleet", hit))
                self.assertIn(f"its words say {hit}: if the work itself does what they name, ask again with the need (money, legal, secret, arming, owner_only)", r.notes[0])
                steps, line = R.plan(r, "example-co", words, "Why.", "It is done.", words, "2026-12-31", repo="brodec")
                self.assertEqual([s["tool"] for s in steps], ["file_ticket"])
                self.assertNotIn("accept", steps[0]["arguments"], "no yes goes with it: the fleet's lead reads it first")
                self.assertIn(f"Read before it starts: its words say {hit}. If the work itself does what that names, it is the owner's", line)
                self.assertIn(line, steps[0]["arguments"]["why"])
                self.assertNotIn("Who can start it: Not yet", line)
        # The Lead read it: the need it names decides.
        self.assertEqual(R.route(["money"], "Pay the hosting bill", "brodec", OK).route, "owner")

    def test_a_word_beside_work_for_this_computer_starts_no_builder(self):
        for needs, words, fleet in ((["screen"], "Render the contract list", OK), ([], "Take a screenshot of the contract list", OK),
                                    ([], "Show the contract list", ("stuck", "nothing started"))):
            r = R.route(needs, words, "desk", fleet)
            steps, _line = R.plan(r, "example-co", words, "Why.", "It shows.", words, "2026-12-31", repo="desk")
            self.assertEqual((r.route, [s["tool"] for s in steps]), ("local", ["file_ticket"]), words)
            self.assertIn("no builder is started for it yet", r.notes[-1])

    def test_secrets_kept_here_are_a_builders_with_a_warning_about_the_words(self):
        r = R.route(["local_secret"], "Read the gateway credentials from the keyring", None, OK)
        self.assertEqual(r.route, "local")
        self.assertEqual(r.notes, ["the builder host refuses a card whose words say credentials: word the ticket without them"])
        # the builder's ask carries the route's reason, which never says a reserved word itself
        r = R.route(["local_secret"], "Read the gateway key from the keyring", None, OK)
        steps, _ = R.plan(r, "example-co", "Read the gateway key from the keyring", "w", "It reads.", "a", "2026-12-21", repo="desk")
        start = steps[1]["arguments"]
        self.assertIsNone(R.RESERVED_WORDS.search(f"{start['text']} {start['why']}"), start)
        self.assertEqual(r.notes, [])
        # words the Lead chose that the host would refuse are said, before anything is sent
        steps, _ = R.plan(r, "example-co", "Load the passwords file", "w", "It loads.", "a", "2026-12-21", repo="desk")
        self.assertEqual(r.notes, ["the builder host refuses an ask whose words say passwords: word the title and done-when without it"])
        # another word beside it is still read first
        self.assertEqual(R.route(["local_secret"], "Pay with the card's secret", None, OK).words, "pay, secret")

    def test_a_stuck_fleet_sends_its_work_here_and_a_full_one_keeps_it(self):
        r = R.route([], "Make the calendar faster", "brodec", ("full", "every work slot is in use (6 of 6)"))
        self.assertEqual(r.route, "fleet")
        self.assertEqual(r.notes, ["every work slot is in use (6 of 6): the ticket waits in line, and a ghost takes it when one is free"])
        r = R.route([], "Make the calendar faster", "brodec", ("stuck", "no ghost started work in two days while 9 cards wait"))
        self.assertEqual(r.route, "local")
        self.assertIn("stuck", r.reason)
        r = R.route([], "Make the calendar faster", "brodec", ("unknown", "the flow couldn't be read: down"))
        self.assertEqual(r.route, "fleet")
        self.assertEqual(r.notes, ["the fleet's state is unknown (the flow couldn't be read: down): the fleet by default"])

    def test_unknown_needs_are_ignored(self):
        self.assertEqual(R.route(["teleport"], "Make the list faster", "brodec", OK).route, "fleet")


class FleetState(unittest.TestCase):
    def flow(self, used=3, room=6, started=(4, 2), held=2):
        return {"ci_queue": {"slots": {"in_use": used, "capacity": room}},
                "companies": {"example-co": {"days": [{"date": f"2026-12-0{i + 1}", "started": s} for i, s in enumerate(started)]}},
                "held": [{"company": "example-co", "mover": "queue", "count": held}, {"company": "example-co", "mover": "builder", "count": 9},
                         {"company": "other", "mover": "queue", "count": 50}]}

    def test_states(self):
        self.assertEqual(R.fleet_state(self.flow(), "example-co")[0], "ok")
        self.assertEqual(R.fleet_state(self.flow(used=6), "example-co"), ("full", "every work slot is in use (6 of 6)"))
        self.assertEqual(R.fleet_state(self.flow(started=(3, 0, 0)), "example-co"),
                         ("stuck", "no ghost started work in two days while 2 cards wait"))
        # taken slots don't hide a fleet that starts nothing
        self.assertEqual(R.fleet_state(self.flow(used=6, started=(0, 0)), "example-co")[0], "stuck")
        # nothing waits for a ghost (the builders' 9 cards are a builder's): idle, not stuck
        self.assertEqual(R.fleet_state(self.flow(started=(0, 0), held=0), "example-co")[0], "ok")
        self.assertEqual(R.fleet_state(self.flow(started=()), "example-co")[0], "unknown")
        self.assertEqual(R.fleet_state(None, "example-co")[0], "unknown")
        # a count the store couldn't give (None) is never read as a zero
        self.assertEqual(R.fleet_state(self.flow(used=None, started=(None, None)), "example-co")[0], "ok")


class Plan(unittest.TestCase):
    def test_a_fleet_ticket_is_filed_with_its_route_and_the_owners_words(self):
        r = R.route([], "Make the calendar show the whole week", "brodec", OK)
        steps, line = R.plan(r, "example-co", "Make the calendar  show the whole week", "People miss Sunday's events.",
                             "The week view shows seven days.", "also the  calendar should show the whole week",
                             "2026-12-21", repo="brodec", size="small", asked_by="owner")
        self.assertEqual([s["tool"] for s in steps], ["file_ticket"])
        args = steps[0]["arguments"]
        self.assertEqual(args["title"], "Make the calendar show the whole week")
        self.assertEqual(args["labels"], ["repo:brodec"])
        self.assertIs(args["accept"], True, "the Lead filed it as work: VECTOR's yes goes with it")
        self.assertEqual(args["size"], "small")
        self.assertEqual(line, "Route: the fleet (the lab's ghosts), because it is work in brodec that a ghost can do.")
        self.assertEqual(args["why"], "People miss Sunday's events.\n\nAsked by the owner on 2026-12-21, in the owner's words: "
                                      "\"also the calendar should show the whole week\"\n\n" + line + "\n\nRepository: brodec")
        # a file_ticket that takes no labels (a person's delegation) still says the repository, in the text
        plain, _ = R.plan(r, "example-co", "Make the calendar show the whole week", "w", "d", "a", "2026-12-21", repo="brodec", labels=False)
        self.assertNotIn("labels", plain[0]["arguments"])
        self.assertTrue(plain[0]["arguments"]["why"].endswith("Repository: brodec"))
        self.assertRegex(args["key"], r"^ask/2026-12-21/[0-9a-f]{12}$")
        # the same ask again is the same key: filed once
        again, _ = R.plan(r, "example-co", "make the calendar show the whole week", "x", "y", "z", "2026-12-21", repo="brodec")
        self.assertEqual(again[0]["arguments"]["key"], args["key"])

    def test_only_words_the_owner_typed_are_called_the_owners(self):
        def why(**who):
            r = R.route([], "Connect the widgets", "widgets", OK)
            steps, _ = R.plan(r, "example-co", "Connect the widgets", "w", "d", "go", "2026-12-21", **who)
            return steps[0]["arguments"]["why"]
        self.assertIn("Asked by the owner on 2026-12-21, in the owner's words: \"go\"", why(asked_by="The owner"))
        passed = why(asked_by="the Claude Code session\non desk")
        self.assertIn("Passed on by the Claude Code session on desk on 2026-12-21, not typed by the owner: \"go\"", passed)
        self.assertNotIn("Asked by the owner", passed)
        unsaid = why()
        self.assertIn("Asked on 2026-12-21 (the Lead didn't say who wrote this): \"go\"", unsaid)
        self.assertNotIn("the owner's words", unsaid)

    def test_the_owners_words_lose_what_looks_like_a_secret(self):
        r = R.route([], "Connect the widgets", "widgets", OK)
        steps, _ = R.plan(r, "example-co", "Connect the widgets", "w", "d", "use token=abc123def456ghi and go", "2026-12-21")
        why = steps[0]["arguments"]["why"]
        self.assertNotIn("abc123def456ghi", why)
        self.assertIn("token=***", why)

    def test_the_same_title_in_two_repositories_is_two_tickets(self):
        r = R.route([], "Fix the list", "a", OK)
        one = R.plan(r, "example-co", "Fix the list", "w", "d", "a", "2026-12-21", repo="a")[0][0]["arguments"]["key"]
        two = R.plan(r, "example-co", "Fix the list", "w", "d", "a", "2026-12-21", repo="b")[0][0]["arguments"]["key"]
        self.assertNotEqual(one, two)

    def test_a_builder_here_is_started_on_the_filed_ticket(self):
        r = R.route(["guarded_file"], "Open the port", "homelab", OK)
        steps, line = R.plan(r, "example-co", "Open the store's port", "The phone can't reach it.", "The phone reaches it.",
                             "open the port", "2026-12-21", repo="homelab")
        self.assertEqual([s["tool"] for s in steps], ["file_ticket", "start_builder"])
        start = steps[1]["arguments"]
        self.assertEqual((start["card"], start.get("kind")), ("{ref}", None), "the host picks the repository from the card")
        self.assertEqual(start["text"], "Open the store's port. Done when: The phone reaches it.")
        self.assertTrue(start["key"].startswith("build/2026-12-21/"))
        self.assertIn("It needs a builder, not a ghost.", line)          # grooming never hands it to a ghost
        self.assertIn(line, steps[0]["arguments"]["why"])
        self.assertNotIn("accept", steps[0]["arguments"], "a ghost would take it from the builder")

    def test_a_builder_names_its_repository_and_its_card(self):
        r = R.route(["screen"], "Render the bar", None, OK)
        R.plan(r, "example-co", "Render the bar", "w", "d", "a", "2026-12-21")
        self.assertIn("a builder works in one repository: give `repo` (without one the builder host takes the engine's)", r.notes)
        one = R.plan(r, "example-co", "Render the bar", "w", "d", "a", "2026-12-21", repo="desk", tracked="EXA-7")[0][0]
        two = R.plan(r, "example-co", "Render the bar", "w", "d", "a", "2026-12-21", repo="desk", tracked="EXA-8")[0][0]
        self.assertNotEqual(one["arguments"]["key"], two["arguments"]["key"])

    def test_a_repository_whose_label_would_start_work_is_said_in_the_text(self):
        r = R.route([], "Fix the list", "app-ready", OK)
        steps, _ = R.plan(r, "example-co", "Fix the list", "w", "d", "a", "2026-12-21", repo="app-ready")
        self.assertNotIn("labels", steps[0]["arguments"])
        self.assertTrue(steps[0]["arguments"]["why"].endswith("Repository: app-ready"))
        r = R.route(["screen"], "Fix the list", "app-ready", OK)
        R.plan(r, "example-co", "Fix the list", "w", "d", "a", "2026-12-21", repo="app-ready")
        self.assertIn("repo: label", " ".join(r.notes))

    def test_a_tracked_ask_files_nothing(self):
        r = R.route(["screen"], "Render the bar", None, OK)
        steps, _ = R.plan(r, "example-co", "Render the bar", "w", "d", "a", "2026-12-21", tracked="EXA-7")
        self.assertEqual([(s["tool"], s["arguments"]["card"]) for s in steps], [("start_builder", "EXA-7")])
        r = R.route([], "Render the list", "brodec", OK)
        self.assertEqual(R.plan(r, "example-co", "Render the list", "w", "d", "a", "2026-12-21", tracked="EXA-7")[0], [])

    def test_a_price_and_a_sign_in_as_a_person_are_the_owners(self):
        for words in ("Subscribe to the voice service's Pro plan, 75 dollars a month, with the company card", "Upgrade the plan for $20",
                      "Sign in at the voice service with the owner's Google account and make a key", "log in with my account and look",
                      "It costs €12.50: order it"):
            r = R.route([], words, "brodec", OK)
            self.assertEqual(r.route, "owner", words)
            steps, _ = R.plan(r, "example-co", words[:60], "Why.", "It is done.", words, "2026-12-28", repo="brodec", asked_by="the Claude Code session")
            self.assertEqual([s["tool"] for s in steps], ["file_ticket"], "nothing starts it")
            self.assertNotIn("accept", steps[0]["arguments"], "no yes goes with the filing")
            self.assertIn("Who can start it: Not yet", steps[0]["arguments"]["why"])
        # A price or a sign-in that is the work itself is a ghost's.
        for words in ("Hold Blacksmith at its cap of $250 a month", "Subscribe to the store's event stream", "Order the list by name",
                      "The sign-in page forgets the account's name", "Log in screen: show their name in bold", "A signed-in computer stays signed in"):
            self.assertEqual(R.route([], words, "brodec", OK).route, "fleet", words)

    def test_the_owners_ticket_waits_for_the_owner(self):
        r = R.route(["money"], "Buy a second GPU", None, OK)
        steps, line = R.plan(r, "example-co", "Buy a second GPU", "w", "d", "a", "2026-12-21")
        self.assertEqual([s["tool"] for s in steps], ["file_ticket"])
        self.assertIn("Who can start it: Not yet: it follows the owner's answer.", line)


if __name__ == "__main__":
    unittest.main()
