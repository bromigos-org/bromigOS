"""`bromigos ghosts schedule add`: a job asked for at the terminal (or given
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
import sys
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

    def at_terminal(self, answers, before_confirmation=None):
        typed = iter(answers)
        asked = []

        def ask(prompt):
            asked.append(prompt)
            if prompt == "Send it? [y/N] " and before_confirmation is not None:
                before_confirmation()
            return next(typed)
        return mock.patch.multiple(CLI, interactive=lambda: True, ask=ask), asked

    def test_add_queues_a_weekly_digest_action(self):
        # What the client itself writes, before the stand-in store sees it: fake_command.py records
        # every body with an extra `company` of its own, so the body is checked here, as sent.
        writes = []
        real_send = G.Store.send

        def send(store, method, path, body, *a, **kw):
            writes.append((method, path, copy.deepcopy(body)))
            return real_send(store, method, path, body, *a, **kw)
        with mock.patch.object(G.Store, "send", send):
            code, out, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--yes")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Queued for VECTOR in example-co: schedule add.", out)
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual([(m, p) for m, p, _ in writes], [("POST", "/v1/t/example-co/direction")])
        body = writes[0][2]
        # exactly the store's documented direction body, no field of ours (docs/ghosts.md, the
        # Command Center's routes: `{schema, key, text, voice: false, device}`)
        self.assertEqual(set(body), {"schema", "key", "text", "voice", "device"})
        self.assertEqual((body["schema"], body["voice"], body["device"]["surface"]), (1, False, "cli"))
        self.assertRegex(body["key"], "^[0-9a-f]{32}$")
        expected = {"kind": "bromigos.schedule_action", "schema": 1, "action": "add", "company": "example-co",
                    "job": None, "title": "Weekly digest", "does": "Sum up the week's merged work",
                    "when": "every Monday at 9:00", "model_tier": "local"}
        # the text is exactly that JSON object, byte for byte: no words before or after it, and no
        # field beyond the action and the owner's own answers (so nothing addressed to the model)
        self.assertEqual(body["text"], json.dumps(expected, ensure_ascii=False))
        self.assertEqual(self.sent()[-1]["text"], body["text"])
        # the text is shown as it is sent (--yes skips only the question); the command's own words,
        # around it, promise no pull request and no merge
        self.assertIn("exactly as shown:\n" + body["text"] + "\n", out)
        own = out.replace(body["text"], "")
        self.assertNotIn("pull request", own)
        self.assertNotIn("merge", own)
        self.assert_no_job_added()

    def test_add_at_a_terminal_shows_the_text_and_confirms(self):
        previews = []

        def before_confirmation():
            self.assertEqual(self.sent(), [])
            previews.append(sys.stdout.getvalue())

        patch, asked = self.at_terminal(
            ["Weekly digest", "Sum up the week", "every Monday at 9:00", "claude", "y"],
            before_confirmation=before_confirmation,
        )
        with patch:
            code, _, _ = self.run_cli("schedule", "add", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertEqual(len(asked), 5)
        self.assertIn("When should it run", asked[2])
        self.assertIn("Send it? [y/N]", asked[4])
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual(previews, ["This goes to VECTOR for example-co, exactly as shown:\n"
                                    + self.sent()[0]["text"] + "\n"])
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

    def test_confirm_with_yes_skips_the_question_not_the_text(self):
        patch, asked = self.at_terminal([])
        with patch:
            code, out, _ = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--model", "local", "--yes")
        self.assertEqual((code, asked, len(self.sent())), (0, [], 1))
        self.assertIn("exactly as shown:\n" + self.sent()[-1]["text"] + "\n", out)
        code, out, _ = self.run_cli("schedule", "add", "--company", "other-co", *WEEKLY, "--yes")    # piped, the same
        self.assertEqual((code, len(self.sent())), (0, 2))
        self.assertIn("exactly as shown:\n" + self.sent()[-1]["text"] + "\n", out)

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

    def test_add_is_the_only_edit(self):
        # the narrowed ticket queues an add; changing, pausing or resuming a job is not offered here
        for verb in ("change", "pause", "resume"):
            code, _, err = self.run_cli("schedule", verb, "morning", "--company", "example-co", "--yes")
            self.assertEqual(code, G.BAD)
            self.assertIn("schedule takes status, run or add", err)
        self.assertEqual(self.sent(), [])
        self.assert_no_job_added()

    def test_only_an_owner(self):
        self.store.accept.add("member-token")
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", *WEEKLY, "--yes")
        self.assertEqual(code, G.DENIED)
        self.assertIn("only an owner", err)
        self.assertEqual(self.sent(), [])
