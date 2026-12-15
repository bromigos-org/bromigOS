"""`bromigos ghosts schedule add|change|pause|resume`: a job asked for at the terminal (or given
as options) is queued for the company's lead as one schedule action, JSON data in the `text` of
the documented direction write (docs/ghosts.md, "The Command Center": `POST /v1/t/{tenant}/direction`
takes `{schema, key, text, voice: false, device}`). The stand-in store is fake_command.py, whose
direction route refuses a member and an unknown company as the store does. Nothing here drafts,
merges or lists the job: that is the engine's, so no test adds the job to the store.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_schedule_edit.py
"""
import copy
import json
import os
from unittest import mock

from test_ghosts import CLI, Base, G  # noqa: F401
from test_schedule_acts import JOBS

WEEKLY = ("--title", "Weekly digest", "--does", "Sum up the week's merged work", "--when", "every Monday at 9:00")


class Edit(Base):
    def setUp(self):
        super().setUp()
        self.store.command.schedules = copy.deepcopy(JOBS)

    def sent(self):
        return self.store.command.directions

    def action(self, i=-1):
        return json.loads(self.sent()[i]["text"])

    def assert_no_job_added(self):
        self.assertEqual(self.store.command.schedules, JOBS)

    def at_terminal(self, answers):
        typed = iter(answers)
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return next(typed)
        return mock.patch.multiple(CLI, interactive=lambda: True, ask=ask), asked

    def test_add_queues_a_weekly_digest_action(self):
        code, out, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--yes")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Queued for VECTOR in example-co: schedule add.", out)
        self.assertEqual(len(self.sent()), 1)
        body = self.sent()[-1]
        self.assertEqual(set(body), {"schema", "key", "text", "voice", "device", "company"})   # the documented body, and the fake's company
        self.assertEqual((body["company"], body["voice"], body["device"]["surface"]), ("example-co", False, "cli"))
        self.assertRegex(body["key"], "^[0-9a-f]{32}$")
        self.assertEqual(self.action(), {"kind": "bromigos.schedule_action", "schema": 1, "action": "add", "company": "example-co",
                                         "job": None, "title": "Weekly digest", "does": "Sum up the week's merged work",
                                         "when": "every Monday at 9:00", "model_tier": "local"})
        # the text is that JSON object and nothing else: no words addressed to the model
        self.assertTrue(body["text"].startswith("{") and body["text"].endswith("}"))
        self.assertNotIn("pull request", out)
        self.assertNotIn("merge", out)
        self.assert_no_job_added()

    def test_add_at_a_terminal_shows_the_text_and_confirms(self):
        patch, asked = self.at_terminal(["Weekly digest", "Sum up the week", "every Monday at 9:00", "claude", "y"])
        with patch:
            code, out, _ = self.run_cli("schedule", "add", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertEqual(len(asked), 5)
        self.assertIn("When should it run", asked[2])
        self.assertIn("Send it? [y/N]", asked[4])
        self.assertIn(self.sent()[-1]["text"], out)                     # the exact text, shown before the yes
        self.assertEqual(self.action()["model_tier"], "subscription")
        self.assert_no_job_added()

    def test_confirm_at_a_terminal_blank_or_no_sends_nothing(self):
        for answer in ("", "n", "no"):
            patch, _ = self.at_terminal(["Weekly digest", "Sum up the week", "every Monday at 9:00", "", answer])
            with patch:
                code, out, _ = self.run_cli("schedule", "add", "--company", "example-co")
            self.assertEqual((code, self.sent()), (0, []))
            self.assertIn("Nothing was sent.", out)

    def test_confirm_needed_when_piped(self):
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY)
        self.assertEqual(code, G.BAD)
        self.assertIn("--yes", err)
        self.assertEqual(self.sent(), [])
        code, _, err = self.run_cli("schedule", "pause", "morning", "--company", "example-co")
        self.assertEqual((code, self.sent()), (G.BAD, []))

    def test_confirm_needed_with_json_even_at_a_terminal(self):
        patch, asked = self.at_terminal([])
        with patch:
            code, _, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--json")
        self.assertEqual((code, asked, self.sent()), (G.BAD, [], []))
        self.assertIn("--yes", err)

    def test_add_needs_answers_when_piped(self):
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", "--title", "Weekly digest", "--yes")
        self.assertEqual(code, G.BAD)
        self.assertIn("--does, --when", err)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.run_cli("schedule", "add", "--company", "example-co", "--title", "x", "--does", "y",
                                      "--when", "z", "--model", "gpt", "--yes")[0], G.BAD)
        self.assertEqual(self.sent(), [])

    def test_add_json(self):
        code, out, _ = self.run_cli("schedule", "add", "--company", "other-co", *WEEKLY, "--model", "gateway", "--json", "--yes")
        doc = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual((doc["kind"], doc["action"], doc["status"], doc["job"]), ("ghosts.schedule_action", "add", "queued", None))
        self.assertEqual(doc["sent"], self.action())
        self.assertEqual(doc["sent"]["model_tier"], "frontier")
        self.assertTrue(doc["direction_id"].startswith("dir_"))
        self.assert_no_job_added()

    def test_pause_and_resume(self):
        code, out, _ = self.run_cli("schedule", "pause", "morning", "--company", "example-co", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("Queued for VECTOR in example-co: schedule pause morning.", out)
        self.assertEqual(self.action(), {"kind": "bromigos.schedule_action", "schema": 1, "action": "pause",
                                         "company": "example-co", "job": "morning"})
        # recap is paused already: nothing is sent; resuming it is
        code, out, _ = self.run_cli("schedule", "pause", "recap", "--company", "example-co", "--yes")
        self.assertEqual((code, len(self.sent())), (0, 1))
        self.assertIn("already paused", out)
        self.assertEqual(self.run_cli("schedule", "resume", "recap", "--company", "example-co", "--yes")[0], 0)
        self.assertEqual(self.action()["action"], "resume")
        self.assertIn("already on", self.run_cli("schedule", "resume", "morning", "--company", "example-co", "--yes")[1])
        self.assertEqual(len(self.sent()), 2)
        self.assert_no_job_added()

    def test_change_and_unknown_job(self):
        code, _, _ = self.run_cli("schedule", "change", "morning", "--company", "example-co", "--when", "every weekday at 8:00", "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(self.action(), {"kind": "bromigos.schedule_action", "schema": 1, "action": "change",
                                         "company": "example-co", "job": "morning", "when": "every weekday at 8:00"})
        self.assertEqual(self.run_cli("schedule", "change", "morning", "--company", "example-co", "--yes")[0], G.BAD)
        code, _, err = self.run_cli("schedule", "pause", "watch", "--company", "example-co", "--yes")    # other-co's job
        self.assertEqual(code, G.DENIED)
        self.assertIn("no job watch in example-co", err)
        self.assertEqual(self.run_cli("schedule", "pause", "Not An Id", "--company", "example-co", "--yes")[0], G.BAD)
        self.assertEqual(len(self.sent()), 1)

    def test_change_at_a_terminal_keeps_what_is_blank(self):
        patch, _ = self.at_terminal(["", "", "every Friday at 17:00", "", "yes"])
        with patch:
            code, _, _ = self.run_cli("schedule", "change", "morning", "--company", "example-co")
        self.assertEqual(code, 0)
        doc = self.action()
        self.assertEqual(doc["when"], "every Friday at 17:00")
        self.assertNotIn("model_tier", doc)
        self.assertNotIn("title", doc)

    def test_only_an_owner(self):
        self.store.accept.add("member-token")
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--yes")
        self.assertEqual(code, G.DENIED)
        self.assertIn("only an owner", err)
        self.assertEqual(self.sent(), [])
