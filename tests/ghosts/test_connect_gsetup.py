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
NEW = GS.default_project("example-co", ACCOUNT)   # the id a new project gets: keyed to the company's main account


class FakeGcloud:
    """gcloud as the command runs it: one project that is there or not, its APIs, and every call kept."""

    def __init__(self, accounts=(ACCOUNT,), exists=False, on=(), owners=None, orgs=("123456789",), ids=None):
        self.accounts = list(accounts)
        self.orgs = list(orgs)            # the organisations the account sees; none: a personal account
        self.active = self.accounts[0] if self.accounts else ""   # gcloud's active account (`config get-value account`)
        self.exists = exists
        self.owners = owners              # the accounts that may open the project; None: every account
        self.ids = ids                    # the ids that are there (with `exists`); None: whichever is asked
        self.made = set()                 # the ids this run made: the account's own
        self.on = set(on)
        self.calls = []
        self.denied_once = False          # the first `services enable` is billed to another project and refused

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        line = " ".join(argv)
        account = next((a.removeprefix("--account=") for a in argv if a.startswith("--account=")), "")
        if argv[:3] == ["gcloud", "auth", "list"]:
            return 0, json.dumps([{"account": a, "status": "ACTIVE" if a == self.active else ""} for a in self.accounts]), ""
        if argv[:4] == ["gcloud", "config", "get-value", "account"]:
            return 0, self.active + "\n", "" if self.active else "(unset)"
        if argv[:4] == ["gcloud", "config", "set", "account"]:
            self.active = argv[4]
            return 0, "", "Updated property [core/account]."
        if argv[:4] == ["gcloud", "config", "unset", "account"]:
            self.active = ""
            return 0, "", "Unset property [core/account]."
        if argv[:3] == ["gcloud", "projects", "describe"]:
            there = self.exists and (self.ids is None or argv[3] in self.ids)
            if argv[3] in self.made or (there and (self.owners is None or account in self.owners)):
                return 0, json.dumps({"projectId": argv[3], "lifecycleState": "ACTIVE"}), ""
            if there:                # gcloud's own words, the same as for an id nobody has
                return 1, "", (f"ERROR: (gcloud.projects.describe) [{account}] does not have permission to access projects instance "
                               f"[{argv[3]}] (or it may not exist): The caller does not have permission. This command is authenticated "
                               f"as {account} which is the active account specified by the [core/account] property.")
            return 1, "", f"ERROR: (gcloud.projects.describe) The project [{argv[3]}] does not exist or you do not have permission."
        if argv[:3] == ["gcloud", "organizations", "list"]:
            return 0, json.dumps([{"name": f"organizations/{o}", "displayName": "example.com"} for o in self.orgs]), ""
        if argv[:3] == ["gcloud", "projects", "create"]:
            if argv[3] in self.made or (self.exists and (self.ids is None or argv[3] in self.ids)):
                return 1, "", ("ERROR: (gcloud.projects.create) Project creation failed. The project ID you specified is already "
                               "in use by another project. Please try an alternative ID.")
            self.exists = True
            self.made.add(argv[3])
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
        return [c for c in self.calls if c[:3] != ["gcloud", "auth", "list"] and c[:2] != ["gcloud", "config"]]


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
        p = mock.patch.object(CONNECT.G, "reachable", lambda host, port=443, timeout=None: CONNECT.G.resolves(host))
        p.start()
        self.addCleanup(p.stop)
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
            tools.active = account                  # as `gcloud auth login` does
            return 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin), \
                mock.patch.object(CONNECT.B, "launch", lambda url: False):
            code = CONNECT.google_setup(["--company", "example-co", *argv], run=tools, login=login, folder=str(self.downloads))
        return code, out.getvalue(), err.getvalue()

    def test_a_new_project_is_made_as_the_named_account_then_the_console_steps(self):
        tools = FakeGcloud()
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(f"Using {ACCOUNT}, project {NEW}.", out)
        for call in tools.gcloud_calls():                                  # never this computer's default account
            self.assertIn(f"--account={ACCOUNT}", call)
        create = next(c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"])
        self.assertIn("--name=Example Co agents", create)
        self.assertIn("--organization=123456789", create)
        self.assertEqual(tools.on, set(GS.APIS))
        self.assertIn("console.cloud.google.com/auth/branding?project=example-co-agents", out)
        self.assertIn("console.cloud.google.com/auth/clients?project=example-co-agents", out)
        # The web client's one redirect: the receiver's public address, never the address the store was reached at.
        self.assertIn("https://sessions.ts.bromigos.org/v1/connect/google/callback", out)
        self.assertNotIn(f"{self.url}/v1/connect/google/callback", out)
        self.assertIn("Then run this again", out)
        self.assertEqual(self.store.command.clients, [])

    def test_a_plain_id_someone_else_holds_gets_the_accounts_own_id(self):
        """2026-12-11: `personal-agents` was someone else's project, and the run stopped at "exists but
        … can't open it". With no --project, the plain id nobody here can open is passed over for
        the company's own id, checked before anything is made, and that one is made."""
        tools = FakeGcloud(exists=True, owners=set(), ids={"example-co-agents"})
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(f"Using {ACCOUNT}, project {NEW}.", out)
        self.assertIn("the plain example-co-agents may be someone else's", " ".join(out.split()))
        create = next(c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"])
        self.assertEqual(create[3], NEW)
        # Run again: the same id, there already now.
        tools.calls.clear()
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertIn(f"Using {ACCOUNT}, project {NEW}.", out)
        self.assertFalse([c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"]])

    def test_a_company_set_up_before_keeps_its_plain_project(self):
        tools = FakeGcloud(exists=True, ids={"example-co-agents"})
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertIn(f"Using {ACCOUNT}, project example-co-agents.", out)
        self.assertFalse([c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"]])

    def test_an_account_with_no_organisation_gets_an_external_app_in_production(self):
        tools = FakeGcloud(orgs=())
        code, out, err = self.setup_cli(tools, "--yes", "--no-browser", "--mail")
        self.assertEqual((code, err), (0, ""), out)
        create = next(c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"])
        self.assertFalse([a for a in create if a.startswith("--organization")], create)
        self.assertIn("with no organisation (a personal Google account has none)", out)
        self.assertIn("gmail.googleapis.com", tools.on)
        self.assertIn("Audience: External", out)
        self.assertNotIn("Audience: Internal", out)
        self.assertIn("console.cloud.google.com/auth/audience?project=example-co-agents", out)
        self.assertIn(f"Add users: {ACCOUNT}", out)
        self.assertIn("Publish app", out)
        self.assertIn("In production", out)
        self.assertIn("7 days", out)

    def test_a_workspace_account_keeps_the_internal_app(self):
        tools = FakeGcloud()
        code, out, _err = self.setup_cli(tools, "--yes", "--no-browser")
        self.assertEqual(code, 0, out)
        self.assertIn("Audience: Internal", out)
        self.assertNotIn("Publish app", out)
        self.assertNotIn("hasn't verified", out)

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
        self.assertEqual(tools.active, "founder@example.com")                # the person's own default, put back
        self.assertIn(["gcloud", "config", "set", "account", "founder@example.com"], tools.calls)

    def test_a_sign_in_with_no_active_account_before_leaves_none(self):
        tools = FakeGcloud(accounts=["founder@example.com"], exists=True, on=GS.APIS)
        tools.active = ""
        self.both()
        code, out, err = self.setup_cli(tools, "--account", ACCOUNT, "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(tools.active, "")
        self.assertIn(["gcloud", "config", "unset", "account"], tools.calls)

    def test_a_project_another_account_of_the_company_made_is_named_at_the_read(self):
        # The owner's run: the project was made by the company's main account, and gcloud here holds it.
        tools = FakeGcloud(accounts=[ACCOUNT, "nick@example.com"], exists=True, owners={ACCOUNT})
        code, out, err = self.setup_cli(tools, "--account", "nick@example.com", "--mail", "--yes", "--no-browser")
        self.assertEqual(code, 3, out)
        self.assertIn("The project example-co-agents exists but nick@example.com can't open it; agents@example.com can.", err)
        self.assertIn("(--account agents@example.com, the company's main Google connection)", err)
        self.assertIn("give nick@example.com Owner on the project, or choose another id with --project", err)
        self.assertNotIn("does not have permission", err)                     # gcloud's raw words aren't passed on
        self.assertFalse([c for c in tools.calls if c[:3] == ["gcloud", "projects", "create"]])
        for call in tools.gcloud_calls():
            self.assertTrue(any(a.startswith("--account=") for a in call), call)

    def test_a_taken_id_no_account_here_can_open_is_said_plainly(self):
        tools = FakeGcloud(accounts=["nick@example.com"], exists=True, owners=set())
        code, out, err = self.setup_cli(tools, "--account", "nick@example.com", "--project", "example-co-agents", "--yes", "--no-browser")
        self.assertEqual(code, 3, out)
        self.assertIn("nick@example.com can't open a project example-co-agents: either there is none yet", " ".join(out.split()))
        self.assertIn("The project example-co-agents exists but nick@example.com can't open it: another account made it, "
                      "one of the company's or someone else's.", err)
        self.assertIn("--account agents@example.com, the company's main Google connection, if that's the one", err)
        self.assertNotIn("already in use", err)
        self.assertFalse([c for c in tools.calls if c[:3] == ["gcloud", "services", "enable"]])

    def test_with_connection_it_signs_in_that_account_after_the_clients(self):
        tools = FakeGcloud(exists=True, on=set(GS.APIS) | set(GS.MAIL_APIS))
        self.both()
        code, out, err = self.setup_cli(tools, "--mail", "--connection", "sam", "--no-browser", answers="none\nnone\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Now the sign-in of the company's sam account", out)
        body = next(iter(self.store.command.flows.values()))["body"]
        self.assertEqual((body.get("connection"), body.get("mail")), ("sam", True))

    def test_setup_waits_while_the_lab_picks_up_the_clients_it_just_handed(self):
        tools = FakeGcloud(exists=True, on=GS.APIS)
        self.both()
        self.store.command.ready_after = 2                                  # the lab counts the files within a minute
        code, out, err = self.setup_cli(tools, "--no-browser", answers="none\n")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("The lab is picking up the clients", out)
        self.assertIn("Connected as agents@example.com", out)
        self.assertEqual(self.store.command.readies, 3)

    def test_setups_own_sign_in_asks_the_two_questions_once(self):
        # (d) the owner, 2026-12-08: retries asked both customer questions every time.
        tools = FakeGcloud(exists=True, on=set(GS.APIS) | set(GS.MAIL_APIS))
        self.both()
        self.store.command.connect_refusal = True
        code, out, _err = self.setup_cli(tools, "--mail", "--connection", "sam", "--no-browser", answers="none\nnone\n")
        self.assertEqual(code, G.DENIED, out)
        self.assertEqual((out.count("Which folders"), out.count("Whose mail")), (1, 1))    # each asked once
        self.store.command.connect_refusal = False
        self.both()
        code, out, err = self.setup_cli(tools, "--mail", "--connection", "sam", "--no-browser", answers="")   # nothing typed
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Customers' material: none (answered", out)
        body = list(self.store.command.flows.values())[-1]["body"]
        self.assertEqual((body["connection"], body["customer_data"]),
                         ("sam", {"none": True, "mail": {"domains": [], "addresses": [], "labels": []}}))

    def test_the_main_connection_being_another_accounts_stops_before_the_sign_in(self):
        tools = FakeGcloud(accounts=["nick@example.com"], exists=True, on=set(GS.APIS) | set(GS.MAIL_APIS))
        self.both()
        code, out, err = self.setup_cli(tools, "--account", "nick@example.com", "--mail", "--no-browser", answers="")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("main Google connection is agents@example.com already", out)
        self.assertIn("bromigos connect google --company example-co --connection nick --mail --no-browser", out)
        self.assertEqual(self.store.command.flows, {})
        self.assertEqual(len(self.store.command.clients), 1)                 # the clients were still handed over

    def test_a_bad_connection_name_is_refused(self):
        tools = FakeGcloud()
        self.assertEqual(self.setup_cli(tools, "--connection", "Not_A_Name")[0], G.BAD)
        self.assertEqual(tools.calls, [])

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

    def test_a_local_store_address_still_prints_the_public_redirect(self):
        # 2026-12-08: the LAN name went into the redirect and Google refused it ("must end with a public top-level domain").
        self.write_config('url = "https://sessions.local"\n')
        with mock.patch.object(CONNECT.G, "Store") as store, mock.patch.object(CONNECT.G, "connections",
                                                                               return_value=self._connections()):
            store.return_value.url = "https://sessions.local"
            code, out, err = self.setup_cli(FakeGcloud(exists=True, on=GS.APIS), "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("https://sessions.ts.bromigos.org/v1/connect/google/callback", out)
        self.assertNotIn(".local", out)

    def _connections(self):
        return {"companies": [{"slug": "example-co", "name": "Example Co"}],
                "connections": [{"company": "example-co", "entries": [{"id": "google", "state": "connected",
                                                                       "as_whom": ACCOUNT}]}]}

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
    def test_gclouds_own_permission_words_are_read_as_unreadable(self):
        owners = ("ERROR: (gcloud.projects.describe) [nick@example.com] does not have permission to access projects instance "
                  "[example-co-agents] (or it may not exist): The caller does not have permission")
        self.assertTrue(GS.unreadable(owners))
        self.assertTrue(GS.unreadable("PERMISSION_DENIED"))
        self.assertFalse(GS.unreadable("ERROR: (gcloud.projects.describe) There was a problem refreshing your current auth tokens"))

    def test_the_company_accounts_come_main_first_without_the_one_in_use(self):
        entries = [{"id": "google.sam", "as_whom": "sam@example.com"}, {"id": "google", "as_whom": "admin@example.com"},
                   {"id": "google.nick", "as_whom": "nick@example.com"}, {"id": "plane", "as_whom": "x@example.com"}]
        self.assertEqual(GS.company_accounts(entries, but="nick@example.com"),
                         [("admin@example.com", "the company's main Google connection"), ("sam@example.com", "its sam connection")])


    def test_googles_redirect_is_never_a_private_name(self):
        pub = "https://sessions.ts.bromigos.org"
        self.assertEqual(GS.PUBLIC_BASE, pub)
        for url in ("https://sessions.local", "http://sessions.ts.bromigos.org", "http://127.0.0.1:8095",
                    "https://192.0.2.5", "https://sessions.lan:8443", "https://localhost", "", "https://[::1]:443"):
            self.assertEqual(GS.public_base(url), pub, url)
        self.assertEqual(GS.public_base("https://sessions.ts.bromigos.org/"), pub)
        self.assertEqual(GS.public_base("https://lab.example.org"), "https://lab.example.org")
        steps = GS.console_steps("p-agents", "https://sessions.local", "P")
        self.assertIn(f"{pub}/v1/connect/google/callback", steps[1][2][0])

    def test_a_personal_accounts_steps(self):
        self.assertTrue(GS.consumer("someone@gmail.com"))
        self.assertTrue(GS.consumer("someone@GoogleMail.com"))
        self.assertFalse(GS.consumer("someone@example.org"))
        steps = GS.console_steps("personal-agents", "https://sessions.local", "Personal", personal=True, account="someone@gmail.com")
        self.assertEqual([h for h, _u, _l in steps], ["The consent screen", "Who may sign in, and for how long", "The two clients"])
        self.assertIn("Audience: External", " ".join(steps[0][2]))
        self.assertEqual(steps[1][1], "https://console.cloud.google.com/auth/audience?project=personal-agents")
        self.assertIn("Add users: someone@gmail.com", steps[1][2][0])
        self.assertIn("Publish app", steps[1][2][1])
        words = GS.unverified_words("Personal")
        self.assertIn("Google hasn't verified this app", words)
        self.assertIn("Advanced", words)
        self.assertIn('"Go to Personal agents (unsafe)"', words)

    def test_default_project_is_a_valid_id(self):
        self.assertEqual(GS.default_project("example-co"), "example-co-agents")
        long = GS.default_project("a-company-with-a-very-long-name")
        self.assertTrue(GS.PROJECT.fullmatch(long), long)
        # Keyed to an account: the same account (any case) always gets the same id, another another.
        own = GS.default_project("personal", "someone@gmail.com")
        self.assertRegex(own, r"\Apersonal-agents-[0-9a-f]{6}\Z")
        self.assertEqual(own, GS.default_project("personal", " Someone@Gmail.com "))
        self.assertNotEqual(own, GS.default_project("personal", "another@gmail.com"))
        for company in ("personal", "a-company-with-a-very-long-name", "abcdefghijklmnopqrstuvwxyz0123"):
            self.assertTrue(GS.PROJECT.fullmatch(GS.default_project(company, "someone@gmail.com")), company)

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
