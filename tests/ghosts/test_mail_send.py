"""`bromigos mail`: the founder's own send switch per mailbox (drafts, ask, auto), the sends
waiting for their Send, and that Send, against the stand-in receiver and store (fake_command.py),
to the engine's documented contract (docs/mail.md, "Sending").

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_mail_send.py
"""
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from unittest import mock

import fake_command
from test_ghosts import REPO, Base, G  # noqa: F401


def load_mail():
    loader = importlib.machinery.SourceFileLoader("mail_cli", str(REPO / "bin" / "bromigos-mail"))
    spec = importlib.util.spec_from_loader("mail_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


MAIL = load_mail()


class Mail(Base):
    def setUp(self):
        super().setUp()
        kept = copy.deepcopy(fake_command.CONNECTIONS)
        self.addCleanup(lambda: (fake_command.CONNECTIONS.clear(), fake_command.CONNECTIONS.update(kept)))

    def run_mail(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = MAIL.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_switch_ask_for_a_named_mailbox(self):
        code, out, err = self.run_mail("switch", "ask", "--company", "example-co", "--connection", "nick", "--no-wait")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.mail_switches[-1],
                         {"company": "example-co", "switch": "send", "mode": "ask", "surface": "cli", "connection": "nick"})
        self.assertIn("Set sending for the mailbox to ask", out)

    def test_switch_auto_takes_rules_and_a_budget_and_waits_for_the_lab(self):
        code, out, err = self.run_mail("switch", "auto", "--company", "example-co", "--rule", "follow_ups", "--rule", "known_contacts",
                                       "--per-day", "5")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.mail_switches[-1],
                         {"company": "example-co", "switch": "send", "mode": "auto", "surface": "cli", "auto": ["follow_ups", "known_contacts"],
                          "per_day": 5})
        self.assertIn("The lab reports: Email: connected, read, organise and draft; sending: by itself", out)

    def test_switch_refuses_before_it_asks(self):
        for argv in (("switch", "auto", "--company", "example-co"), ("switch", "auto", "--company", "example-co", "--rule", "everyone"),
                     ("switch", "ask", "--company", "example-co", "--rule", "follow_ups"), ("switch", "always", "--company", "example-co"),
                     ("switch", "ask"), ("switch", "auto", "--company", "example-co", "--rule", "follow_ups", "--per-day", "0"),
                     ("switch", "ask", "--company", "example-co", "--connection", "../x")):
            code, _out, err = self.run_mail(*argv)
            self.assertEqual(code, G.BAD, (argv, err))
        self.assertEqual(self.store.command.mail_switches, [], "nothing was sent")

    def test_only_an_owner_switches(self):
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            code, _out, err = self.run_mail("switch", "ask", "--company", "example-co", "--no-wait")
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("founder", err)

    def test_sends_lists_what_waits_with_no_address(self):
        code, out, err = self.run_mail("sends", "--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("example-co: 1 send waiting for you", out)
        self.assertRegex(out, r"r-512 +follow-up +1 recipient +default +waiting")
        self.assertIn("read it in Gmail: https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4e5", out)
        self.assertRegex(out, r"r-400 +reply +2 recipients +nick +sent")
        self.assertIn("bromigos mail send DRAFT --company example-co", out)
        self.assertNotIn("@", out)
        code, out, _err = self.run_mail("sends", "--company", "example-co", "--json")
        self.assertEqual([a["draft"] for a in json.loads(out)["asks"]], ["r-512", "r-400"])

    def test_send_by_draft_and_not_now(self):
        code, out, err = self.run_mail("send", "r-512", "--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.mail_sends[-1], {"draft": "r-512", "choice": "send"})
        self.assertIn("it sends the draft within a minute, if the mailbox's switch is still ask or auto", out)
        code, out, err = self.run_mail("send", "k0123456789abcdef", "--company", "example-co", "--not-now")
        self.assertEqual(self.store.command.mail_sends[-1], {"ask_id": "k0123456789abcdef", "choice": "not_now"})
        self.assertIn("Kept as a draft", out)
        code, _out, err = self.run_mail("send", "r-400", "--company", "example-co")
        self.assertEqual(code, G.Conflict.code, err)
        self.assertIn("sent already", err)
        code, _out, err = self.run_mail("send", "not a draft", "--company", "example-co")
        self.assertEqual(code, G.BAD, err)
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            code, _out, err = self.run_mail("send", "r-512", "--company", "example-co")
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("only an owner", err)

    def test_triage_lists_what_needs_you_first_then_what_was_done_for_you(self):
        code, out, err = self.run_mail("triage", "--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("@", out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "example-co: 2 things need you")
        order = [lines.index(h) for h in ("Needs you", "Done for you: labels and filters", "Done for you: the rest", "Mailboxes")]
        self.assertEqual(order, sorted(order), out)
        self.assertRegex(out, r"r-512 +default +a follow-up to send\n +send it: bromigos mail send r-512 --company example-co")
        self.assertRegex(out, r"p00000000000000b1 +default +make this a filter\?\n +label Ghosts/Updates, and archive \(3 cases\)")
        self.assertRegex(out, r"a00000000000000a2 +default +made a filter  \[can be undone\]")
        self.assertRegex(out, r"a00000000000000a3 +default +made a label  \[undone\]")
        self.assertRegex(out, r"a00000000000000a1 +default +archived  \[can be undone\]")
        self.assertLess(out.index("a00000000000000a2"), out.index("a00000000000000a1"), "labels and filters before the rest")
        self.assertRegex(out, r"default +last pass 2026-12-10T17:00:00Z\n +12 seen, 5 acted on, 0 would act on, 1 need you")
        self.assertIn("You corrected the keeper 2 times in Gmail this week", out)
        code, out, _err = self.run_mail("triage", "--company", "example-co", "--json")
        doc = json.loads(out)
        self.assertEqual(doc["kind"], "mail.triage")
        self.assertEqual([i["rank"] for i in doc["items"]], sorted(i["rank"] for i in doc["items"]))
        self.assertEqual([i["group"] for i in doc["items"]][:2], ["needs you", "needs you"])

    def test_triage_on_a_dry_run_says_so(self):
        view = self.store.command.mail_view["example-co"]
        view["mailboxes"][0]["dry_run"] = True
        for a in view["acts"]:
            a.update(dry_run=True, can_undo=False, undo=None)
        code, out, err = self.run_mail("triage", "--company", "example-co")
        self.assertEqual(code, 0, err)
        self.assertIn("(dry run: nothing changed in Gmail)", out)
        self.assertIn("would have: archived (dry run)", out)

    def test_triage_refusals(self):
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            code, _out, err = self.run_mail("triage", "--company", "example-co")
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("the owners'", err)
        self.store.command.mail_view_route = False
        code, _out, err = self.run_mail("triage", "--company", "example-co")
        self.assertEqual(code, G.NotFound.code, err)
        self.assertIn("older than this command", err)
        self.assertEqual(self.run_mail("triage")[0], G.BAD)

    def test_help(self):
        code, out, _err = self.run_mail("--help")
        self.assertEqual(code, 0)
        self.assertIn("bromigos mail switch MODE", out)
        self.assertIn("bromigos mail triage", out)
