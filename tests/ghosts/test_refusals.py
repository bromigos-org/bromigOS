"""A refusal from VECTOR's tools always says why (docs/coordinator-mcp.md, "When the store says no"): every tool, for
every 4xx, with the store's reason and without one. Until 2026-12-17 a note over the store's own limit and an accept
with a reason both came back as only "bad request".

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_refusals.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "lib"))
sys.path.insert(0, str(HERE))

import bromigos_ghosts as G  # noqa: E402
import bromigos_mcp as T  # noqa: E402
import fake_seat as F  # noqa: E402

C = {"company": F.COMPANY}
MARK = "zebra"          # in every free text given: a refusal names fields and lengths, never the words
TEXT = f"{MARK} crossing"
BLD = "bld_" + "0" * 26
PR = "example-co/widgets#35"
# One whole call of every detailed tool. A tool added to TOOLS without a line here fails test_every_tool_is_covered,
# and with one it is held to every refusal below.
ARGS = {
    "seat": {}, "runs": C, "run": {**C, "ref": "GS-12"}, "change": {**C, "pr": PR}, "why_waiting": C, "related": {**C, "about": ["the preview"]}, "did_it_happen": {**C, "pr": PR}, "tickets": {}, "ticket": {**C, "ref": "EXA-7"}, "channel": C, "needs_you": {}, "request": {**C, "ref": "Q-7"},
    "recall": {**C, "words": TEXT}, "remember": {**C, "text": TEXT},
    "sessions": C, "session": {**C, "ref": "GS-12"}, "transcript": {**C, "ref": "GS-12"}, "notes": {**C, "ref": "GS-12"}, "pages": C,
    "page": {**C, "page_id": "pg_abcd1234"}, "usage": {}, "evaluation": {}, "doctor": C, "rounds": C, "builders": C, "task": {"task_id": "task_" + "0" * 26},
    "meetings": {**C, "since": "2026-12-01"}, "meeting": {**C, "record": "rec-1"}, "documents": {**C, "words": TEXT},
    "document": {**C, "file_id": "file_0123456789"}, "files_report": C, "archive_plan": C, "lab": {**C, "what": "apps"},
    "tell_lead": {**C, "text": TEXT}, "propose_ticket": {**C, "title": TEXT, "why": TEXT, "done_when": TEXT},
    "decide_proposal": {**C, "ref": "EXA-7", "choice": "accept", "reason": TEXT},
    "close_card": {**C, "ref": "EXA-8", "outcome": "done", "reason": TEXT}, "label_item": {**C, "ref": "EXA-8", "label": "docs", "reason": TEXT},
    "set_priority": {**C, "ref": "EXA-8", "priority": "high", "reason": TEXT},
    "link_issue": {**C, "ref": "EXA-8", "issue": "example-co/widgets#34", "reason": TEXT},
    "file_ticket": {**C, "title": TEXT, "why": TEXT, "done_when": TEXT},
    "answer_request": {**C, "ref": "Q-7", "choice": "main", "note": TEXT}, "note_session": {**C, "ref": "GS-12", "text": TEXT},
    "order_session": {**C, "ref": "GS-12", "order": "stop", "reason": TEXT},
    "ask_start": {**C, "ref": "EXA-7", "reason": "It holds the release"},
    "put_first": {**C, "ref": "EXA-7", "key": "0" * 32, "owner_proof": "e" * 20 + "." + "A" * 86},
    "save_page": {**C, "page": {"name": "plan", "title": TEXT}}, "comment_page": {**C, "page_id": "pg_abcd1234", "body": TEXT},
    "run_job": {**C, "job": "shift-doctor"}, "start_builder": {**C, "card": "EXA-7", "text": TEXT}, "steer_builder": {**C, "builder": BLD, "text": TEXT},
    "stop_builder": {**C, "builder": BLD, "why": TEXT}, "queue_pr": {**C, "pr": PR},
    "route_ask": {**C, "title": TEXT, "why": TEXT, "done_when": TEXT, "asked": TEXT, "repo": "widgets"},
}
STATUSES = (400, 401, 403, 404, 409, 410, 413, 422, 429)
# What a store that gives no reason sends: nothing at all, or only the status again in words.
BARE = (None, {}, {"error": {"code": "bad_request", "message": "bad request"}}, {"error": {"code": "forbidden", "message": "forbidden"}},
        {"error": {"code": "not_found", "message": "not found"}}, {"error": {"code": "too_large", "message": "body too large"}}, {"error": "conflict"})


def detailed(tools=None):
    return set(T.TOOLS if tools is None else tools) - set(T.ENTRY)


def asks(name):
    """Can this tool write, or ask the company's broker? (Those send the store a POST.)"""
    return name not in T.SHARED_MEMORY and (not T.TOOLS[name][3]["readOnlyHint"] or name in T.SEAT_READS)


class Refusals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.st = F.StoreState({"seat-token"})
        self.st.seat = True
        srv, self.url = F.serve(F.StoreHandler, state=self.st)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.enterContext(unittest.mock.patch.object(G, "sleep", lambda s: None))

    def call(self, name, args=None, person=False):
        def make():
            s = G.Store(self.url, token=lambda: "seat-token", refresh=lambda used=None: None, cache=G.Cache(self.root / "c", self.url))
            s.offline_ok = False
            return s, {"url": self.url}
        tools = T.Tools(make, environ={"XDG_STATE_HOME": str(self.root / "state")}, spawn=lambda work: None, sleep=lambda s: None, person=person)
        return tools.call(name, ARGS[name] if args is None else args)

    def every(self):
        """(tool, as a person's delegation) for each way a tool that writes or asks is served."""
        for name in sorted(ARGS):
            if asks(name):
                yield name, False
                if name in T.PERSON_TOOLS:
                    yield name, True

    def holds(self, name, status, failed, answer, least=60):
        """What is true of any refusal: failed, with words a person can act on, and none of theirs."""
        self.assertTrue(failed)
        said = answer["error"]
        self.assertEqual(answer["status"], status)
        self.assertNotIn(MARK, json.dumps(answer), "the words given are never said back")
        for bare in ("bad request", "error 4", "body too large", "found.", "forbidden"):
            self.assertNotIn(bare, said)
        self.assertGreater(len(said), least, said)
        self.assertIn(said, T.summary(name, failed, answer))
        return said

    def test_every_tool_is_covered(self):
        self.assertEqual(set(ARGS), detailed(), "a new tool gets its line in ARGS, and is then held to every refusal here")
        with unittest.mock.patch.dict(T.TOOLS, {"new_tool": ("New", "New.", T._obj(), T.WRITE)}):
            self.assertEqual(detailed() - set(ARGS), {"new_tool"}, "a tool added later is caught")

    def test_every_tool_that_asks_anything_of_the_store_is_held_to_this(self):
        for name in sorted(ARGS):
            self.st.requests.clear()
            self.call(name)
            posts = [p for m, p, *_ in self.st.requests if m != "GET"]
            self.assertEqual(bool(posts), asks(name) or name in T.BROKER_READS, f"{name}: {posts}")

    def test_a_bare_refusal_says_what_is_known_and_that_there_is_no_reason(self):
        for name, person in self.every():
            for status in STATUSES:
                for body in BARE:
                    with self.subTest(tool=name, person=person, status=status, body=body):
                        self.st.refuse = (("POST",), status, body)
                        said = self.holds(name, status, *self.call(name, person=person))
                        if status == 401:
                            self.assertIn("check", said)        # the sign-in's own words, with the command that says why
                            continue
                        self.assertIn("gave no reason", said)
                        self.assertIn(f"answered {status}", said)
                        self.assertIn(f"`{name}` was given", said)
                        for key, value in ARGS[name].items():
                            most = T.TOOLS[name][2]["properties"][key].get("maxLength")
                            self.assertIn(f"{key} ({len(value)} of at most {most} characters)" if most and isinstance(value, str) else key, said)
                        self.assertNotIn("founders'", said, "no cause is guessed")

    def test_the_stores_own_reason_is_said_first(self):
        say, message = "Only an owner can decide EXA-7: it is labelled needs-owner.", "this item waits for the founders: they decide it"
        for name, person in self.every():
            for status in STATUSES:
                for body, want in (({"error": {"code": "x_y", "message": message}}, message), ({"error": {"code": "x_y", "message": message}, "say": say}, say),
                                   ({"error": {"code": "bad_request", "message": "bad request"}, "say": say}, say)):
                    with self.subTest(tool=name, person=person, status=status, body=body):
                        self.st.refuse = (("POST",), status, body)
                        said = self.holds(name, status, *self.call(name, person=person))
                        self.assertIn(want, said)
                        self.assertNotIn("gave no reason", said)

    def test_the_field_the_limit_and_who_are_named(self):
        """The body agents' two routes give every refusal of a request or a card (their builder/refusals-say-why)."""
        say = "That note is too long: 508 characters, and a note takes 500. Shorten it and send it again."
        # The tool refuses such a note itself now, so the store's own answer (its `_note_too_long`) goes to what words it.
        answer = {"error": {"code": "note_too_long", "message": "a note is at most 500 characters; this one is 508"}, "say": say, "field": "note", "limit": 500}
        got = T.Tools(lambda: None, environ={}).refusal("answer_request", dict(ARGS["answer_request"], note="n" * 508), G.Problem("refused", status=400, body=answer))
        self.assertIn(f"{say} (field: note, 508 characters given; limit: 500)", got["error"])
        self.assertEqual((got["code"], got["field"], got["limit"], got["status"]), ("note_too_long", "note", 500, 400))
        self.assertNotIn("who", got)
        # a field with no length has no limit, and one the tool doesn't have (the store's own, or unknown) is still named
        for field in ("choice", "choices", "reason", "key", "answer_key", "device", "schema", "version", "ref", "colour"):
            for name in ("answer_request", "decide_proposal"):
                self.st.refuse = (("POST",), 400, {"error": {"code": "bad_request", "message": "bad request"}, "say": "That can't be read.", "field": field})
                said = self.holds(name, 400, *self.call(name), least=40)
                self.assertIn(f"field: {field}", said)
                self.assertNotIn("limit:", said)

    def test_a_founders_card_is_refused_with_its_label_and_who_can(self):
        for label in ("needs-owner", "needs-founder", "money-alert", "activation-gated"):
            say = f"EXA-7 is labelled {label}: an owner decides it, not VECTOR."
            self.st.refuse = (("POST",), 409, {"error": {"code": "choice_not_offered", "message": "not offered"}, "say": say, "who": "an owner"})
            _failed, got = self.call("decide_proposal")
            self.assertIn(f"{say} (who can: an owner)", got["error"])
            self.assertEqual(got["who"], "an owner")
        # not_eligible names nobody: its `say` explains it, and nothing is made up beside it
        say = "Only the people this question was put to can answer it."
        self.st.refuse = (("POST",), 403, {"error": {"code": "not_eligible", "message": "not eligible"}, "say": say})
        _failed, got = self.call("answer_request")
        self.assertTrue(got["error"].endswith(say), got["error"])

    def test_a_general_refusal_keeps_its_message(self):
        """One from before those routes (a token, not a member) has no `say`."""
        self.st.refuse = (("POST",), 403, {"error": {"code": "forbidden", "message": "a viewer reads only"}})
        _failed, got = self.call("answer_request")
        self.assertIn("a viewer reads only", got["error"])

    def test_the_tools_limits_are_the_stores(self):
        most = lambda tool, field: T.TOOLS[tool][2]["properties"][field]["maxLength"]  # noqa: E731
        self.assertEqual((most("answer_request", "note"), most("decide_proposal", "reason")), (500, 300))

    def test_the_two_codes_the_store_sends_for_the_cases_that_started_this(self):
        for name, status, code, message in (
                ("answer_request", 400, "note_too_long", "a note is at most 500 characters; this one is 508"),
                ("decide_proposal", 409, "choice_not_offered", "EXA-7 is labelled needs-owner: an owner decides it")):
            self.st.refuse = (("POST",), status, {"error": {"code": code, "message": message}})
            _failed, got = self.call(name)
            self.assertIn(message, got["error"])
            self.assertEqual((got["code"], got["status"]), (code, status))

    def test_an_older_store_refusing_a_note_over_300_is_readable(self):
        self.assertEqual(T.TOOLS["answer_request"][2]["properties"]["note"]["maxLength"], 500)
        self.st.refuse = (("POST",), 400, BARE[2])
        _failed, got = self.call("answer_request", dict(ARGS["answer_request"], note=MARK * 80))
        for words in ("gave no reason", "note (400 of at most 500 characters)", "the store's may be lower", "try again without note (or with less in it)"):
            self.assertIn(words, got["error"])
        self.assertNotIn(MARK, got["error"])
        _failed, got = self.call("decide_proposal")
        self.assertIn(f"reason ({len(TEXT)} of at most 300 characters)", got["error"])
        self.assertIn("try again without reason", got["error"])
        audit = (self.root / "state" / "bromigos" / "mcp-audit.jsonl").read_text()
        self.assertNotIn(MARK, audit)

    def test_a_note_over_the_tools_own_limit_is_said_to_be(self):
        self.st.refuse = (("POST",), 400, None)
        _failed, got = self.call("answer_request", dict(ARGS["answer_request"], note="n" * 612))
        self.assertIn("note (must be text of at most 500 characters, 612 given)", got["error"])
        self.assertEqual(got["wrong"], {"note": "text of at most 500 characters, 612 given"})
        self.assertNotIn("nnnn", got["error"], "never the words themselves")
        self.assertEqual([r for r in self.st.requests if r[0] == "POST"], [], "said here, before the store is asked")

    def test_a_429_is_a_no_and_says_when_to_come_back(self):
        self.st.refuse = (("POST",), 429, None, {"Retry-After": "30"})
        for name in ("answer_request", "note_session", "tell_lead"):
            _failed, got = self.call(name)
            self.assertIn("try again in 30 s", got["error"])
            self.assertNotIn("may have been taken", got["error"])
            self.assertEqual(got["failure"], "refused")

    def test_a_read_the_store_refuses_says_so_too(self):
        for name in sorted(n for n in ARGS if not asks(n) and n not in ("task", "route_ask", *T.SHARED_MEMORY)):
            for status in (400, 403, 409, 410, 422, 429):
                with self.subTest(tool=name, status=status):
                    self.st.refuse = (("GET",), status, BARE[2])
                    said = self.holds(name, status, *self.call(name))
                    self.assertIn("gave no reason", said)
        self.st.refuse = (("GET",), 400, BARE[2])
        failed, got = self.call("search", {"q": "importer", "companies": [F.COMPANY]})
        self.assertFalse(failed)
        self.assertTrue(got["unreadable"])
        for row in got["unreadable"]:
            self.assertIn("gave no reason", row["error"])

    def test_a_change_goes_on_without_the_broker_and_says_what_it_couldnt_ask(self):
        for status, words in ((400, "can't be asked that yet"), (403, "gave no reason"), (503, "")):
            with self.subTest(status=status):
                self.st.refuse = (("POST",), status, BARE[2])
                failed, got = self.call("change")
                self.assertFalse(failed, got)
                self.assertEqual(got["run"]["ref"], "GS-12")
                self.assertEqual(len(got["not_known"]), 1)
                self.assertIn(words, got["not_known"][0])

    def test_routing_an_ask_goes_on_when_its_flow_is_refused(self):
        """route_ask reads the flow only for the fleet's room: a refused read leaves the fleet as the route, with why."""
        for status in (400, 403, 429):
            with self.subTest(status=status):
                self.st.refuse = (("GET",), status, BARE[2])
                failed, got = self.call("route_ask")
                self.assertFalse(failed, got)
                self.assertEqual((got["route"], got["fleet"]["state"]), ("fleet", "unknown"))
                self.assertTrue(got["fleet"]["words"].startswith("the flow couldn't be read: "), got["fleet"])
                self.assertNotIn(MARK, json.dumps(got["fleet"]))


if __name__ == "__main__":
    unittest.main()
