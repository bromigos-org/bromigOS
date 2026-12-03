"""`bromigos connect`: each company's connections for its agents, against the stand-in store
(fake_command.py), with a golden text in golden/.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from unittest import mock

from test_ghosts import REPO, Base, G  # noqa: F401


def load_connect():
    loader = importlib.machinery.SourceFileLoader("connect_cli", str(REPO / "bin" / "bromigos-connect"))
    spec = importlib.util.spec_from_loader("connect_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


CONNECT = load_connect()


class Connect(Base):
    def run_connect(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_every_company_with_its_gaps(self):
        code, out, err = self.run_connect()
        self.assertEqual((code, err), (0, ""))
        self.golden("connect.txt", out)
        self.assertIn("Example Co: 1 needs you", out)                       # GitHub isn't connected
        self.assertIn("as agents@example.com", out)
        self.assertIn("The Claude pool: every company's (Example Co, Other Co)", out)        # once, not per company
        self.assertIn("company address · issued 2026-11-20 · expires 2027-11-20", out)
        self.assertIn("needs signing in again", out)
        self.assertIn("140 of 500 credits this week", out)
        self.assertIn("may be old", out)                                  # other-co's broker went quiet

    def test_company_narrows(self):
        code, out, _ = self.run_connect("--company", "other-co")
        self.assertEqual(code, 0)
        self.assertNotIn("Example Co", out)
        self.assertTrue(any("companies=other-co" in p for p, _ in self.store.requests))

    def test_json_never_holds_a_value(self):
        doc = json.loads(self.run_connect("--json")[1])
        self.assertEqual(doc["kind"], "connections")
        self.assertEqual([c["company"] for c in doc["connections"]], ["example-co", "other-co"])
        for c in doc["connections"]:
            for e in c["entries"]:
                self.assertFalse({"token", "refresh_token", "secret", "value"} & set(e))

    def test_bad_options(self):
        self.assertEqual(self.run_connect("--company", "Not A Slug")[0], G.BAD)
        self.assertEqual(self.run_connect("--frobnicate")[0], G.BAD)

    def test_an_older_store_says_so(self):
        self.store.command.enabled = False
        code, _out, err = self.run_connect()
        self.assertNotEqual(code, 0)
        self.assertIn("no connections yet", err)


class ConnectGoogle(Connect):
    def setUp(self):
        super().setUp()
        self.files = []
        for name, key, secret in (("web.json", "web", "GOCSPX-web-0000wxyz"), ("desktop.json", "installed", "GOCSPX-desk-0000abcd")):
            path = self.root / name
            path.write_text(json.dumps({key: {"client_id": f"1-{key}.apps.googleusercontent.com", "client_secret": secret}}))
            self.files.append(str(path))

    def test_connect_as_a_founder(self):
        code, out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("https://accounts.google.com/o/oauth2/v2/auth", out)
        self.assertIn("Connected as agents@example.com", out)
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual((flow["body"]["customer_data"], flow["body"]["redirect"], flow["body"]["surface"]), ({"none": True}, "web", "cli"))

    def test_the_customer_data_question_is_never_skipped(self):
        code, _out, err = self.run_connect("google", "--company", "example-co", "--no-browser")
        self.assertEqual(code, G.BAD)
        self.assertIn("customers' material", err)
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "folders=../x", "--no-browser")
        self.assertEqual(code, G.BAD)
        self.assertEqual(self.store.command.flows, {})
        code, _out, _err = self.run_connect("google", "--company", "example-co", "--customer-data", "folders=1Abc,1Def calendars=c_1@group.calendar.google.com",
                                            "--no-browser")
        self.assertEqual(code, 0)
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual(flow["body"]["customer_data"], {"folders": ["1Abc", "1Def"], "calendars": ["c_1@group.calendar.google.com"]})

    def test_mail_is_an_opt_in_with_its_own_customer_answer(self):
        code, out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--mail",
                                          "--customer-mail", "domains=Customer.Example addresses=jane@customer.example labels=Customers/Acme",
                                          "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        flow = next(iter(self.store.command.flows.values()))
        self.assertIs(flow["body"]["mail"], True)
        self.assertEqual(flow["body"]["customer_data"], {"none": True, "mail": {"domains": ["customer.example"], "addresses": ["jane@customer.example"],
                                                                                 "labels": ["Customers/Acme"]}})

    def test_mail_none_is_empty_lists(self):
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--mail", "--customer-mail", "none",
                                           "--no-browser")
        self.assertEqual((code, err), (0, ""))
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual(flow["body"]["customer_data"]["mail"], {"domains": [], "addresses": [], "labels": []})

    def test_without_mail_the_request_is_as_before(self):
        self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        flow = next(iter(self.store.command.flows.values()))
        self.assertNotIn("mail", flow["body"], "a lab from before mail takes it as it always did")
        self.assertNotIn("mail", flow["body"]["customer_data"])

    def test_the_mail_question_is_never_skipped_and_never_alone(self):
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--mail", "--no-browser")
        self.assertEqual(code, G.BAD)
        self.assertIn("Whose mail is customers'", err)
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--customer-mail", "none", "--no-browser")
        self.assertEqual(code, G.BAD)
        self.assertIn("goes with --mail", err)
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--mail",
                                           "--customer-mail", "senders=x.example", "--no-browser")
        self.assertEqual(code, G.BAD)
        self.assertEqual(self.store.command.flows, {}, "nothing started on a refused answer")

    def test_googles_refusal_in_the_labs_words(self):
        self.store.command.connect_refusal = "Not every permission was allowed (drive): connect again and tick every box."
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        self.assertEqual(code, G.DENIED)
        self.assertIn("tick every box", err)

    def test_a_member_is_told_who_may(self):
        self.store.accept.add("member-token")
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        self.assertNotEqual(code, 0)
        self.assertIn("Only a founder", err)

    def test_the_clients_from_googles_files_and_only_their_ends(self):
        code, out, err = self.run_connect("google", "--clients", *self.files, "--company", "example-co")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Stored the web client (secret ending ••••wxyz)", out)
        self.assertNotIn("GOCSPX-web-0000wxyz", out)
        sent = self.store.command.clients[-1]
        self.assertEqual(sorted(k for k in sent if k in ("web", "desktop")), ["desktop", "web"])


class AnotherGoogleAccount(Connect):
    """A further Google account of the company beside its default one (a founder's own): its own
    customer-material answer, who may use it, asked before replacing, removed, its use changed."""

    def test_connect_another_account(self):
        code, out, err = self.run_connect("google", "--company", "example-co", "--connection", "sam", "--use", "meeting",
                                          "--customer-data", "folders=1Own", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("personal account", out, "a company's own account is not called personal")
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual((flow["body"]["connection"], flow["body"]["use"], flow["body"]["replace"], flow["body"]["customer_data"]),
                         ("sam", "meeting", False, {"folders": ["1Own"]}))

    def test_customer_mail_none_asks_nothing_more(self):
        """The owner, 2026-12-02: `--connection vector --mail --customer-mail none` for the company's new
        agent account asked the folders question anyway, calling it a personal account. With
        --customer-mail none nothing more is asked, and the account is the company's."""
        with mock.patch("sys.stdin") as stdin:
            stdin.isatty.return_value = True
            with mock.patch("builtins.input", side_effect=AssertionError("asked")):
                code, out, err = self.run_connect("google", "--company", "example-co", "--connection", "vector", "--mail", "--customer-mail", "none",
                                                  "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("personal", out)
        self.assertNotIn("Which folders", out)
        self.assertIn("--customer-mail none answers for its Drive", out)
        flow = next(iter(self.store.command.flows.values()))
        self.assertEqual(flow["body"]["customer_data"], {"none": True, "mail": {"domains": [], "addresses": [], "labels": []}})

    def test_the_question_names_the_companys_account(self):
        with mock.patch("sys.stdin") as stdin:
            stdin.isatty.return_value = True
            with mock.patch("builtins.input", return_value="none"):
                code, out, _err = self.run_connect("google", "--company", "example-co", "--connection", "vector", "--no-browser")
        self.assertEqual(code, 0, out)
        self.assertIn("This is the company's vector account: name what in it holds customers' material", out)

    def test_the_default_account_sends_no_new_keys(self):
        self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        flow = next(iter(self.store.command.flows.values()))
        self.assertFalse({"connection", "use", "replace"} & set(flow["body"]), "a receiver from before several accounts takes it as it is")

    def test_a_connected_name_asks_before_replacing(self):
        import fake_command
        entries = fake_command.CONNECTIONS["example-co"]["entries"]
        row = fake_command.conn("google.sam", "workspace", "Google Workspace (sam)", "connected", connect="oauth", as_whom="sam@example.com")
        entries.append(row)
        self.addCleanup(entries.remove, row)
        code, _out, err = self.run_connect("google", "--company", "example-co", "--connection", "sam", "--customer-data", "none", "--no-browser")
        self.assertEqual(code, G.DENIED)
        self.assertIn("kept sam as it is", err)
        self.assertEqual(self.store.command.flows, {}, "nothing started without a yes")
        code, out, err = self.run_connect("google", "--company", "example-co", "--connection", "sam", "--yes", "--customer-data", "none", "--no-browser")
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(next(iter(self.store.command.flows.values()))["body"]["replace"])

    def test_remove_and_who_may_use_it(self):
        code, out, err = self.run_connect("google", "--company", "example-co", "--connection", "sam", "--remove")
        self.assertEqual((code, err), (0, ""))
        self.assertIn('Removed "sam"', out)
        self.assertEqual(self.store.command.removed[-1]["connection"], "sam")
        code, out, err = self.run_connect("google", "--company", "example-co", "--connection", "sam", "--change-use", "meeting")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("only the meeting agent", out)
        self.assertEqual(self.store.command.uses[-1]["use"], "meeting")

    def test_bad_names_and_flags_without_a_name(self):
        for argv in (("--connection", "Sam!"), ("--connection", "x" * 32), ("--remove",), ("--use", "meeting"), ("--change-use", "all"),
                     ("--connection", "sam", "--use", "everyone"), ("--connection", "sam", "--change-use", "some")):
            code, _out, _err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser", *argv)
            self.assertEqual(code, G.BAD, argv)
        self.assertEqual(self.store.command.flows, {})


class Loopback(ConnectGoogle):
    """The lab's private-network name doesn't resolve on this computer: Google hands the sign-in back
    to this computer's loopback instead, and the code goes to the lab, which redeems it."""

    def browser(self, code):
        import threading
        import time
        import urllib.request

        def go():
            for _ in range(100):
                flows = [f for f in self.store.command.flows.values() if f.get("port")]
                if flows:
                    f = flows[-1]
                    try:
                        urllib.request.urlopen(f"http://127.0.0.1:{f['port']}/callback?state={f['state']}&code={code}", timeout=5).read()
                        return
                    except OSError:
                        pass
                time.sleep(0.05)
        t = threading.Thread(target=go, daemon=True)
        t.start()
        return t

    def test_it_falls_back_to_this_computer_and_says_so(self):
        self.store.command.callback = "https://lab-callback.invalid/v1/connect/google/callback"
        t = self.browser(self.store.command.loopback_code)
        code, out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        t.join(5)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("This computer can't reach the lab's sign-in address, so Google will hand the sign-in back here instead.", out)
        self.assertIn("Connected as agents@example.com", out)
        loop = [f for f in self.store.command.flows.values() if f.get("port")]
        self.assertEqual((loop[0]["body"]["redirect"], loop[0]["used"]), ("loopback", True))

    def test_a_wrong_code_is_the_labs_refusal(self):
        self.store.command.callback = "https://lab-callback.invalid/v1/connect/google/callback"
        t = self.browser("4/0A-not-the-code")
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        t.join(5)
        self.assertNotEqual(code, 0)
        self.assertIn("one-time code", err)
