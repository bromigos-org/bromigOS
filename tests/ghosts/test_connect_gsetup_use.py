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

    def test_without_use_it_stays_every_agent(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        code, out, err = self.setup_cli(tools, "--connection", "sam", "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        body = next(iter(self.store.command.flows.values()))["body"]
        self.assertEqual(body.get("use"), "all")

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
