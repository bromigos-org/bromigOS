"""`bromigos connect chatgpt|copilot --company NAME`: a company's ChatGPT or Copilot plan, signed
in to this computer's own fleet by the fleet setup's provider sign-in (`bromigos fleet provider
login`, homelab/lib/bromigos_homelab/fleetsetup/providers.py). The fleet program is the stand-in:
it records the command and answers with an exit status, as the real one does (0 signed in, 1
blocked: homelab/lib/bromigos_homelab/fleetsetup/cli.py `main`). homelab/tests/test_fleet_connect.py
runs the same commands through the real fleet program, in-process and as its own process; its
packages (PyYAML, jsonschema) are only in the homelab-tests CI job, so that is where it runs.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_providers.py
"""
import contextlib
import io
import os
from unittest import mock

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401


class ConnectPlans(Base):
    def setUp(self):
        super().setUp()
        self.setup = os.path.join(self.root, "fleet.json")
        with open(self.setup, "w") as f:
            f.write("{}\n")
        self.ran = []

    def fleet(self, status=0):
        def run(command):
            self.ran.append(command)
            return status
        return run

    def connect(self, family, *argv, status=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.plan(family, list(argv), run=self.fleet(status))
        return code, out.getvalue(), err.getvalue()

    def test_each_plan_runs_the_fleets_sign_in_for_that_company(self):
        for family, name in (("chatgpt", "ChatGPT"), ("copilot", "GitHub Copilot")):
            self.ran.clear()
            with mock.patch.object(CONNECT.os, "geteuid", return_value=1000):
                code, out, err = self.connect(family, "--company", "example-co", "--file", self.setup)
            self.assertEqual((code, err), (G.OK, ""), out)
            [command] = self.ran
            self.assertEqual(command[0], "sudo")
            self.assertTrue(command[1].endswith("bromigos-fleet"), command)
            # Which command line the real fleet program takes is checked against that program itself,
            # in its own process: homelab/tests/test_fleet_connect.py
            # test_bromigos_connects_command_is_one_the_real_fleet_program_takes.
            self.assertEqual(command[2:4], ["provider", "login"])
            self.assertIn(f"Done: example-co's {name} plan is signed in to this computer's fleet.", out)

    def test_root_needs_no_sudo(self):
        with mock.patch.object(CONNECT.os, "geteuid", return_value=0):
            code, out, err = self.connect("copilot", "--company", "example-co", "--file", self.setup)
        self.assertEqual(code, G.OK, err)
        self.assertNotEqual(self.ran[0][0], "sudo")

    def test_main_routes_both_commands(self):
        for family in ("chatgpt", "copilot"):
            with mock.patch.object(CONNECT.subprocess, "call", self.fleet()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(CONNECT.main([family, "--company", "example-co", "--file", self.setup]), G.OK)
        self.assertEqual([c[c.index("login") + 1] for c in self.ran], ["chatgpt", "copilot"])

    def test_a_sign_in_that_did_not_finish_is_refused(self):
        code, out, err = self.connect("chatgpt", "--company", "example-co", "--file", self.setup, status=1)
        self.assertEqual(code, G.DENIED)
        self.assertIn("ChatGPT isn't signed in", err)
        self.assertNotIn("Done", out)

    def test_bad_options_run_nothing(self):
        for argv in ([], ["--company"], ["--company", "Not A Slug"], ["--company", "example-co", "--token", "x"]):
            code, out, err = self.connect("copilot", *argv)
            self.assertEqual(code, G.BAD, argv)
        self.assertEqual(self.ran, [])

    def test_no_fleet_setup_runs_nothing(self):
        code, out, err = self.connect("copilot", "--company", "example-co", "--file", os.path.join(self.root, "missing.json"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("bromigos fleet setup", err)
        self.assertEqual(self.ran, [])

    def test_no_fleet_program_runs_nothing(self):
        with mock.patch.object(CONNECT, "fleet_program", return_value=None):
            code, out, err = self.connect("chatgpt", "--company", "example-co", "--file", self.setup)
        self.assertEqual(code, G.DENIED)
        self.assertIn("bromigos-homelab", err)
        self.assertEqual(self.ran, [])

    def test_help_lists_both(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(CONNECT.main(["--help"]), G.OK)
        self.assertIn("bromigos connect chatgpt --company NAME", out.getvalue())
        self.assertIn("bromigos connect copilot --company NAME", out.getvalue())

    def test_the_companys_installed_fleet_setup_is_the_default(self):
        fleets = os.path.join(self.root, "fleets")
        os.mkdir(fleets)
        installed = os.path.join(fleets, "example-co.json")
        with open(installed, "w") as f:
            f.write("{}\n")
        with mock.patch.object(CONNECT, "FLEETS", fleets), mock.patch.object(CONNECT, "FLEET_SETUP", self.setup):
            self.assertEqual(self.connect("copilot", "--company", "example-co")[0], G.OK)
            self.assertEqual(self.connect("copilot", "--company", "other-co")[0], G.OK)
        self.assertEqual([c[c.index("login") + 2] for c in self.ran], [installed, self.setup])
