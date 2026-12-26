"""`bromigos connect google setup --connection NAME --use meeting`: a dedicated account set up
and signed in for the meeting agent alone, never first for every agent (bromigOS#780).

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_gsetup_use.py
"""
import unittest
from unittest import mock

import test_connect_gsetup as S
from test_connect import CONNECT
from test_ghosts import Base, G

import bromigos_gsetup as GS

FakeGcloud = S.FakeGcloud


class SetupForMeetings(Base):
    # GoogleSetup's helpers, borrowed rather than inherited so its own tests don't run twice here.
    client, both, setup_cli = S.GoogleSetup.client, S.GoogleSetup.both, S.GoogleSetup.setup_cli

    def setUp(self):
        super().setUp()
        p = mock.patch.object(CONNECT.G, "reachable", lambda host, port=443, timeout=None: CONNECT.G.resolves(host))
        p.start()
        self.addCleanup(p.stop)
        self.downloads = self.root / "downloads"
        self.downloads.mkdir()
        self.logins = []

    def test_use_meeting_signs_the_account_in_for_the_meeting_agent_alone(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        code, out, err = self.setup_cli(tools, "--connection", "sam", "--use", "meeting", "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Now the sign-in of the company's sam account", out)
        body = next(iter(self.store.command.flows.values()))["body"]
        self.assertEqual((body.get("connection"), body.get("use")), ("sam", "meeting"))

    def sent_starts(self, *argv):
        """Run setup and keep every start body the CLI itself sent the lab, read at the CLI's own
        send (before the stand-in store sees it), so a default the store filled in can't pass."""
        sent, real = [], CONNECT.G.Store.send

        def send(store, method, path, body=None, *a, **kw):
            if path == "/v1/connect/google/start":
                sent.append(dict(body or {}))
            return real(store, method, path, body, *a, **kw)
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        with mock.patch.object(CONNECT.G.Store, "send", send):
            code, out, err = self.setup_cli(tools, *argv, answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(sent, out)
        return sent

    def test_without_use_the_cli_itself_asks_for_every_agent(self):
        # Without --use the CLI sends `use: all` explicitly (bin/bromigos-connect, `more = {... "use":
        # got.get("--use", "all") ...}`): the key is in every start it sends, not left to the lab.
        for body in self.sent_starts("--connection", "sam", "--no-browser"):
            self.assertIn("use", body)
            self.assertEqual((body["connection"], body["use"]), ("sam", "all"))

    def test_with_use_meeting_every_start_the_cli_sends_says_meeting(self):
        for body in self.sent_starts("--connection", "sam", "--use", "meeting", "--no-browser"):
            self.assertEqual((body["connection"], body["use"]), ("sam", "meeting"))

    def test_the_next_command_keeps_use_when_no_one_is_at_a_terminal(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        code, out, err = self.setup_cli(tools, "--connection", "sam", "--use", "meeting", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Next, the sign-in: bromigos connect google --company example-co --connection sam --use meeting", out)
        self.assertEqual(self.store.command.flows, {})

    def test_use_needs_another_account_and_a_known_value(self):
        for argv in (("--use", "meeting"), ("--connection", "default", "--use", "meeting"),
                     ("--connection", "sam", "--use", "everyone"), ("--connection", "sam", "--use")):
            tools = FakeGcloud()
            code, _out, err = self.setup_cli(tools, *argv)
            self.assertEqual(code, G.BAD, argv)
            self.assertTrue(err, argv)
            self.assertEqual(tools.calls, [], argv)


if __name__ == "__main__":
    unittest.main()
