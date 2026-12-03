"""`bromigos connect google setup`: the company's Google project, APIs, consent screen and
sign-in clients made once, against a stand-in gcloud and the stand-in store.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_gsetup.py
"""
import contextlib
import io
import json
import os
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from test_connect import CONNECT
from test_ghosts import Base, G

import bromigos_gsetup as GS

ACCOUNT = "agents@example.com"


class FakeGcloud:
    """gcloud as the command runs it: one project that is there or not, its APIs, and every call kept."""

    def __init__(self, accounts=(ACCOUNT,), exists=False, on=()):
        self.accounts = list(accounts)
        self.exists = exists
        self.on = set(on)
        self.calls = []
        self.denied_once = False          # the first `services enable` is billed to another project and refused

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        line = " ".join(argv)
        if argv[:3] == ["gcloud", "auth", "list"]:
            return 0, json.dumps([{"account": a, "status": "ACTIVE" if i == 0 else ""} for i, a in enumerate(self.accounts)]), ""
        if argv[:3] == ["gcloud", "projects", "describe"]:
            if self.exists:
                return 0, json.dumps({"projectId": argv[3], "lifecycleState": "ACTIVE"}), ""
            return 1, "", f"ERROR: (gcloud.projects.describe) The project [{argv[3]}] does not exist or you do not have permission."
        if argv[:3] == ["gcloud", "organizations", "list"]:
            return 0, json.dumps([{"name": "organizations/123456789", "displayName": "example.com"}]), ""
        if argv[:3] == ["gcloud", "projects", "create"]:
            self.exists = True
            return 0, "", "Create in progress... done."
        if argv[:3] == ["gcloud", "services", "list"]:
            return 0, json.dumps([{"config": {"name": n}} for n in sorted(self.on)]), ""
        if argv[:3] == ["gcloud", "services", "enable"]:
            if self.denied_once and "--billing-project" not in line:
                self.denied_once = False
                return 1, "", "ERROR: (gcloud.services.enable) PERMISSION_DENIED: ... reason: USER_PROJECT_DENIED"
            self.on |= {a for a in argv[3:] if a.endswith(".googleapis.com")}
            return 0, "", ""
        return 1, "", f"ERROR: unexpected call {line}"

    def gcloud_calls(self):
        return [c for c in self.calls if c[:3] != ["gcloud", "auth", "list"]]


class Terminal(io.StringIO):
    """A terminal's input: the answers, one a line."""

    def isatty(self):
        return True


class GoogleSetup(Base):
    def run_connect(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        super().setUp()
        self.downloads = self.root / "downloads"
        self.downloads.mkdir()
        self.logins = []

    def client(self, name, kind, project, secret, age=0):
        key = "web" if kind == "web" else "installed"
        path = self.downloads / f"client_secret_{name}.apps.googleusercontent.com.json"
        path.write_text(json.dumps({key: {"client_id": f"{name}.apps.googleusercontent.com", "project_id": project,
                                          "client_secret": secret}}))
        t = time.time() - age
        os.utime(path, (t, t))
        return path

    def both(self, project="example-co-agents"):
        self.client("1-web", "web", project, "GOCSPX-web-000wxyz")
        self.client("1-desk", "desktop", project, "GOCSPX-desk-00abcd")

    def setup_cli(self, tools, *argv, answers=None):
        out, err = io.StringIO(), io.StringIO()
        stdin = Terminal(answers) if answers is not None else io.StringIO("")

        def login(account):
            self.logins.append(account)
            tools.accounts.append(account)
            return 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin), \
                mock.patch("webbrowser.open", lambda url: False):
            code = CONNECT.google_setup(["--company", "example-co", *argv], run=tools, login=login, folder=str(self.downloads))
        return code, out.getvalue(), err.getvalue()

    def test_a_new_project_is_made_as_the_named_account_then_the_console_steps(self):
        tools = FakeGcloud()
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(f"Using {ACCOUNT}, project example-co-agents.", out)
        for call in tools.gcloud_calls():                                  # never this computer's default account
            self.assertIn(f"--account={ACCOUNT}", call)
        create = next(c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"])
        self.assertIn("--name=Example Co agents", create)
        self.assertIn("--organization=123456789", create)
        self.assertEqual(tools.on, set(GS.APIS))
        self.assertIn("console.cloud.google.com/auth/branding?project=example-co-agents", out)
        self.assertIn("console.cloud.google.com/auth/clients?project=example-co-agents", out)
        self.assertIn(f"{self.url}/v1/connect/google/callback", out)        # the web client's one redirect: the lab's receiver
        self.assertIn("Then run this again", out)
        self.assertEqual(self.store.command.clients, [])

    def test_run_again_it_changes_nothing_and_hands_the_lab_the_projects_newest_files(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.client("old-web", "web", "example-co-agents", "GOCSPX-old-00oldd", age=3600)
        self.client("other-web", "web", "another-project", "GOCSPX-other-0othr")   # newest, but another project's
        self.both()
        code, out, err = self.setup_cli(tools)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("are there already", out)
        self.assertFalse([c for c in tools.calls if c[:3] in (["gcloud", "projects", "create"], ["gcloud", "services", "enable"])])
        sent = self.store.command.clients[-1]
        self.assertEqual(sent["web"]["client_secret"], "GOCSPX-web-000wxyz")
        self.assertEqual(sent["desktop"]["client_secret"], "GOCSPX-desk-00abcd")
        self.assertIn("Handed the lab the web client (secret ending ••••wxyz)", out)
        self.assertNotIn("GOCSPX", out)
        self.assertIn("Next, the sign-in: bromigos connect google --company example-co", out)

    def test_in_a_terminal_it_goes_on_into_the_sign_in(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        code, out, err = self.setup_cli(tools, "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Connected as agents@example.com", out)
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual(flow["body"]["customer_data"], {"none": True})

    def test_an_account_of_another_domain_is_refused_before_any_gcloud_call(self):
        tools = FakeGcloud(accounts=[ACCOUNT, "me@other.example"])
        code, _out, err = self.setup_cli(tools, "--account", "me@other.example", "--yes")
        self.assertEqual(code, 3)
        self.assertIn("isn't an account of the company's domain (example.com)", err)
        self.assertEqual(tools.gcloud_calls(), [])

    def test_several_accounts_and_none_named_asks_for_one(self):
        tools = FakeGcloud(accounts=["a@example.com", "b@example.com", "c@other.example"])
        code, _out, err = self.setup_cli(tools, "--yes")
        self.assertEqual(code, G.BAD)
        self.assertIn("a@example.com, b@example.com", err)
        self.assertNotIn("c@other.example", err)                             # another domain's isn't offered
        self.assertEqual(tools.gcloud_calls(), [])

    def test_an_account_gcloud_isnt_signed_in_as_signs_in_first_in_a_terminal(self):
        tools = FakeGcloud(accounts=["founder@example.com"], exists=True, on=GS.APIS)
        code, _out, err = self.setup_cli(tools, "--account", ACCOUNT)
        self.assertEqual(code, G.DENIED)                                     # not a terminal: says so, changes nothing
        self.assertIn(f"isn't signed in as {ACCOUNT}", err)
        self.assertEqual(self.logins, [])
        self.both()
        code, out, err = self.setup_cli(tools, "--account", ACCOUNT, "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.logins, [ACCOUNT])

    def test_the_project_bills_its_own_calls_when_the_default_quota_project_refuses(self):
        tools = FakeGcloud(exists=True, on={"drive.googleapis.com"})
        tools.denied_once = True
        code, out, err = self.setup_cli(tools, "--yes", "--mail", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        enables = [c for c in tools.calls if c[:3] == ["gcloud", "services", "enable"]]
        self.assertEqual(len(enables), 2)
        self.assertIn("--billing-project=example-co-agents", enables[1])
        self.assertEqual(tools.on, set(GS.APIS) | set(GS.MAIL_APIS))

    def test_nothing_changes_without_a_yes_and_check_changes_nothing(self):
        tools = FakeGcloud()
        code, _out, err = self.setup_cli(tools)
        self.assertEqual(code, G.DENIED)
        self.assertIn("--yes", err)
        code, out, err = self.setup_cli(tools, "--check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1. make the project example-co-agents", out)
        self.assertIn("Checked only", out)
        self.assertFalse(tools.exists)
        self.assertEqual(self.store.command.clients, [])

    def test_bad_options(self):
        tools = FakeGcloud()
        self.assertEqual(self.setup_cli(tools, "--project", "Bad_Project")[0], G.BAD)
        self.assertEqual(self.setup_cli(tools, "--frobnicate")[0], G.BAD)
        self.assertEqual(tools.calls, [])

    def test_a_company_not_yours_is_refused(self):
        tools = FakeGcloud()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", io.StringIO("")):
            code = CONNECT.google_setup(["--company", "nobody-co"], run=tools, login=lambda a: 1, folder=str(self.downloads))
        self.assertEqual(code, G.DENIED)
        self.assertIn("doesn't list nobody-co", err.getvalue())

    def test_the_sign_in_without_clients_names_this_command(self):
        self.store.command.no_client = True
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        self.assertNotEqual(code, 0)
        self.assertIn("bromigos connect google setup --company example-co", err)


class Helpers(unittest.TestCase):
    def test_default_project_is_a_valid_id(self):
        self.assertEqual(GS.default_project("example-co"), "example-co-agents")
        long = GS.default_project("a-company-with-a-very-long-name")
        self.assertTrue(GS.PROJECT.fullmatch(long), long)

    def test_every_call_names_the_account(self):
        self.assertEqual(GS.gcloud("a@example.com", "projects", "describe", "p-1234", billing="p-1234"),
                         ["gcloud", "projects", "describe", "p-1234", "--account=a@example.com", "--quiet", "--billing-project=p-1234"])

    def test_the_downloads_folder_is_xdgs(self):
        with tempfile.TemporaryDirectory() as d:
            self._downloads(pathlib.Path(d))

    def _downloads(self, root):
        home, cfg = root / "home", root / "config"
        cfg.mkdir()
        self.assertEqual(GS.downloads_dir({"HOME": str(home), "XDG_CONFIG_HOME": str(cfg)}), str(home / "Downloads"))
        (cfg / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Hämtningar"\n')
        self.assertEqual(GS.downloads_dir({"HOME": str(home), "XDG_CONFIG_HOME": str(cfg)}), str(home / "Hämtningar"))
