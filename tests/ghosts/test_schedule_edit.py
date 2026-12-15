"""`bromigos ghosts schedule add|change|pause|resume`: a job asked for at the terminal (or given
as options) goes to the company's lead as one direction, against the stand-in store
(fake_command.py, whose direction route refuses a member and an unknown company as the store
does); VECTOR drafts the job's file as a pull request from it.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_schedule_edit.py
"""
import copy
import json
import os
from unittest import mock

import fake
import fake_command
from test_ghosts import CLI, Base, G  # noqa: F401
from test_schedule_acts import JOBS, job

DRAFT_REQ = "req_9w8v7t6s5r4q3p2n1m0k9j8h7g"


def drafted_from(direction):
    """What VECTOR puts in Needs you for an owner's direction: a `schedule_draft` card whose
    request is the owner's yes. Its shape is the store's own (fake_command.NEEDS's other-co draft,
    read the same way by homelab/lib/bromigos_homelab/overview.py `_draft` and board's overview):
    action, the job's id, title and when, its pull request, `because: "asked"`, and the options Add
    it (merge the job file) and Not now (close the pull request). Built from the direction's own
    lines, so a direction that wasn't sent, or lost an answer, drafts nothing that matches."""
    said = dict(line.split(": ", 1) for line in direction["text"].splitlines()[1:])
    title, when = said["Title"], said["When"]
    ident = "-".join(title.lower().split())
    req = fake.request(DRAFT_REQ, "Q-9", category="direction", question=f"Add the job {title}?",
                       requester={"kind": "ghost", "id": "vector"}, recommendation="add",
                       eligible={"roles": ["owner"], "subs": []},
                       options=[{"id": "add", "label": "Add it", "effect": "Merge the job file", "kind": "choose"},
                                {"id": "not_now", "label": "Not now", "effect": "Close the pull request", "kind": "decline"}])
    card = {"company": direction["company"], "kind": "schedule_draft", "urgency": 2, "title": f"Add the job {title}?",
            "why": "VECTOR drafted a job", "at": "2026-11-28T11:48:00Z", "due_at": "2026-11-28T17:00:00Z",
            "session_id": fake.SES2, "short_id": "GS-13", "ghost": fake_command.ghost("vector"), "schedule_id": None,
            "request": fake_command.request_row(DRAFT_REQ, "Q-9", f"Add the job {title}?", recommendation="add",
                                                options=req["options"]),
            "schedule": {"action": said["Action"], "company": direction["company"], "id": ident, "title": title, "when": when,
                         "cron": "0 9 * * 1", "timezone": "UTC", "next_run": "2026-11-30T09:00:00Z", "tools": ["tracker-read"],
                         "may_file": 0, "auto_start": False, "model_tier": "local", "ghost_role": "scribe",
                         "pr": {"repo": "agents", "number": 31, "url": "https://github.com/example-co/agents/pull/31"},
                         "because": "asked"},
            "open": f"/c/{direction['company']}/s/{fake.SES2}/request/{DRAFT_REQ}"}
    return req, card


class Edit(Base):
    def setUp(self):
        super().setUp()
        self.store.command.schedules = copy.deepcopy(JOBS)

    def sent(self):
        return self.store.command.directions

    def at_terminal(self, answers):
        typed = iter(answers)
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return next(typed)
        return mock.patch.multiple(CLI, interactive=lambda: True, ask=ask), asked

    def test_add_a_weekly_digest(self):
        code, out, err = self.run_cli("schedule", "add", "--company", "example-co", "--title", "Weekly digest",
                                      "--does", "Sum up the week's merged work", "--when", "every Monday at 9:00")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Sent to VECTOR for example-co: add the job 'Weekly digest'.", out)
        self.assertIn("pull request", out)
        self.assertIn("bromigos ghosts schedule --company example-co", out)
        body = self.sent()[-1]
        self.assertEqual((body["company"], body["voice"], body["device"]["surface"]), ("example-co", False, "cli"))
        self.assertRegex(body["key"], "^[0-9a-f]{32}$")
        for line in ("Action: add", "Title: Weekly digest", "What it does: Sum up the week's merged work",
                     "When: every Monday at 9:00", "Model: local (the lab's model)", "Only my yes merges it."):
            self.assertIn(line, body["text"])
        self.assertIn("pull request in the control repository", body["text"])

    def test_add_asks_at_a_terminal(self):
        patch, asked = self.at_terminal(["Weekly digest", "Sum up the week", "every Monday at 9:00", "claude", "y"])
        with patch:
            code, out, _ = self.run_cli("schedule", "add", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertEqual(len(asked), 5)
        self.assertIn("When should it run", asked[2])
        self.assertIn("Send this to VECTOR?", asked[4])
        self.assertIn("Title: Weekly digest", out)                         # the answers, shown before the yes
        self.assertIn("Model: claude (Claude)", self.sent()[-1]["text"])

    def test_add_at_a_terminal_can_be_called_off(self):
        patch, _ = self.at_terminal(["Weekly digest", "Sum up the week", "every Monday at 9:00", "", "n"])
        with patch:
            code, out, _ = self.run_cli("schedule", "add", "--company", "example-co")
        self.assertEqual((code, self.sent()), (0, []))
        self.assertIn("Nothing was sent.", out)

    def test_add_needs_answers_when_piped(self):
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", "--title", "Weekly digest")
        self.assertEqual(code, G.BAD)
        self.assertIn("--does, --when", err)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.run_cli("schedule", "add", "--company", "example-co", "--title", "x", "--does", "y",
                                      "--when", "z", "--model", "gpt")[0], G.BAD)
        self.assertEqual(self.sent(), [])

    def test_add_json(self):
        code, out, _ = self.run_cli("schedule", "add", "--company", "other-co", "--title", "Weekly digest", "--does", "Sum up",
                                    "--when", "every Monday at 9:00", "--model", "gateway", "--json")
        doc = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual((doc["kind"], doc["action"], doc["status"], doc["job"]), ("ghosts.schedule_change", "add", "queued", None))
        self.assertEqual(doc["changes"], {"title": "Weekly digest", "does": "Sum up", "when": "every Monday at 9:00", "model": "gateway"})
        self.assertTrue(doc["direction_id"].startswith("dir_"))

    def test_pause_and_resume(self):
        code, out, _ = self.run_cli("schedule", "pause", "morning", "--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn("Sent to VECTOR for example-co: pause morning.", out)
        text = self.sent()[-1]["text"]
        self.assertIn("Action: pause", text)
        self.assertIn("Job: morning (Morning brief)", text)
        # recap is paused already: nothing is sent; resuming it is
        code, out, _ = self.run_cli("schedule", "pause", "recap", "--company", "example-co")
        self.assertEqual((code, len(self.sent())), (0, 1))
        self.assertIn("already paused", out)
        self.assertEqual(self.run_cli("schedule", "resume", "recap", "--company", "example-co")[0], 0)
        self.assertIn("Action: resume", self.sent()[-1]["text"])
        self.assertIn("already on", self.run_cli("schedule", "resume", "morning", "--company", "example-co")[1])
        self.assertEqual(len(self.sent()), 2)

    def test_change_and_unknown_job(self):
        code, _, _ = self.run_cli("schedule", "change", "morning", "--company", "example-co", "--when", "every weekday at 8:00")
        self.assertEqual(code, 0)
        text = self.sent()[-1]["text"]
        self.assertIn("Action: change", text)
        self.assertIn("When: every weekday at 8:00", text)
        self.assertNotIn("Title:", text)                                    # only what changes
        self.assertEqual(self.run_cli("schedule", "change", "morning", "--company", "example-co")[0], G.BAD)
        code, _, err = self.run_cli("schedule", "pause", "watch", "--company", "example-co")    # other-co's job
        self.assertEqual(code, G.DENIED)
        self.assertIn("no job watch in example-co", err)
        self.assertEqual(self.run_cli("schedule", "pause", "Not An Id", "--company", "example-co")[0], G.BAD)
        self.assertEqual(len(self.sent()), 1)

    def test_change_at_a_terminal_keeps_what_is_blank(self):
        patch, _ = self.at_terminal(["", "", "every Friday at 17:00", "", "yes"])
        with patch:
            code, _, _ = self.run_cli("schedule", "change", "morning", "--company", "example-co")
        self.assertEqual(code, 0)
        text = self.sent()[-1]["text"]
        self.assertIn("When: every Friday at 17:00", text)
        self.assertNotIn("Model:", text)

    def test_only_an_owner(self):
        self.store.accept.add("member-token")
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, _, err = self.run_cli("schedule", "add", "--company", "example-co", "--title", "x", "--does", "y", "--when", "z")
        self.assertEqual(code, G.DENIED)
        self.assertIn("only an owner", err)
        self.assertEqual(self.sent(), [])

    def test_listed_with_its_next_run_once_merged(self):
        # the founder's answers, as `schedule add` sends them
        code, _, _ = self.run_cli("schedule", "add", "--company", "example-co", "--title", "Weekly digest", "--does", "Sum up",
                                  "--when", "every Monday at 9:00")
        self.assertEqual((code, len(self.sent())), (0, 1))
        # VECTOR drafts the job from that direction: its pull request waits in Needs you for the owner's yes
        req, card = drafted_from(self.sent()[0])
        self.assertEqual((card["schedule"]["id"], card["schedule"]["when"]), ("weekly-digest", "every Monday at 9:00"))
        self.store.reqs[DRAFT_REQ] = req
        listed = lambda: json.loads(self.run_cli("schedule", "--company", "example-co", "--json")[1])["schedules"]  # noqa: E731
        with mock.patch.object(fake_command, "NEEDS", fake_command.NEEDS + [card]):
            code, out, _ = self.run_cli("--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn("Add the job Weekly digest?", out)
        self.assertNotIn("weekly-digest", [j["id"] for j in listed()])         # nothing runs before the yes
        # the owner's yes, on the draft's own request
        code, out, _ = self.run_cli("answer", "Q-9", "--choice", "add", "--company", "example-co")
        self.assertEqual(code, 0, out)
        self.assertEqual((req["state"], req["resolution"]["choice"], req["resolution"]["role"]), ("answered", "add", "owner"))
        # the yes merges the drafted file: the store lists the job from the control repository
        self.store.command.schedules.append(job("example-co", card["schedule"]["id"], card["schedule"]["title"], "local",
                                                card["schedule"]["next_run"]))
        mine = next(j for j in listed() if j["id"] == "weekly-digest")
        self.assertEqual((mine["title"], mine["enabled"], mine["next_run"]), ("Weekly digest", True, "2026-11-30T09:00:00Z"))

    def test_a_blank_answer_at_the_last_question_sends_nothing(self):
        patch, asked = self.at_terminal(["Weekly digest", "Sum up the week", "every Monday at 9:00", "", ""])
        with patch:
            code, out, _ = self.run_cli("schedule", "add", "--company", "example-co")
        self.assertEqual((code, self.sent()), (0, []))
        self.assertIn("[y/N]", asked[-1])
        self.assertIn("Nothing was sent.", out)

    def test_only_an_owner_hears_a_job_is_already_so(self):
        self.store.accept.add("member-token")
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        for verb, ident in (("pause", "recap"), ("resume", "morning")):    # already paused, already on
            with self.subTest(verb=verb):
                code, out, err = self.run_cli("schedule", verb, ident, "--company", "example-co")
                self.assertEqual(code, G.DENIED)
                self.assertIn("only an owner", err)
                self.assertNotIn("already", out)
        self.assertEqual(self.sent(), [])
