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


REACHABLE = G.reachable


class Connect(Base):
    def setUp(self):
        super().setUp()
        # The fake lab's callback name resolves but serves no TLS: in these tests a name that
        # resolves is the lab's reachable one, unless a test puts the real check back (Unreachable).
        p = mock.patch.object(G, "reachable", lambda host, port=443, timeout=None: G.resolves(host))
        p.start()
        self.addCleanup(p.stop)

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


class Reachable(Base):
    """G.reachable: resolves, and takes a TLS handshake within the time."""

    def test_a_closed_port_and_a_silent_one_are_unreachable(self):
        import socket
        import time
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
        closed.close()
        self.assertFalse(REACHABLE("localhost", port, timeout=0.5))
        hang = socket.socket()
        hang.bind(("127.0.0.1", 0))
        hang.listen(8)
        self.addCleanup(hang.close)
        began = time.monotonic()
        self.assertFalse(REACHABLE("localhost", hang.getsockname()[1], timeout=0.5))
        self.assertLess(time.monotonic() - began, 3)
        self.assertFalse(REACHABLE("lab-callback.invalid", 443, timeout=0.5))

    def test_a_port_that_answers_tls_is_reachable(self):
        import shutil
        import socket
        import ssl
        import subprocess
        import threading
        if not shutil.which("openssl"):
            self.skipTest("no openssl to make a certificate")
        key, cert = self.root / "key.pem", self.root / "cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(cert),
                        "-days", "1", "-subj", "/CN=localhost"], check=True, capture_output=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(cert), str(key))
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)

        def serve():
            conn, _ = srv.accept()
            try:
                ctx.wrap_socket(conn, server_side=True).close()
            except OSError:
                conn.close()
        threading.Thread(target=serve, daemon=True).start()
        self.assertTrue(REACHABLE("localhost", srv.getsockname()[1], timeout=3))


class AskedOnce(ConnectGoogle):
    """The owner, 2026-12-08, typed `none`/`none` five times: every retry and every refused try asked both
    customer questions again, before the lab had even said it was ready. Now they are asked once."""

    def tty(self, *argv, answers=()):
        asked = []
        given = list(answers)

        def ask(prompt=""):
            asked.append(prompt)
            if not given:
                raise AssertionError("asked again")
            return given.pop(0)
        with mock.patch("sys.stdin") as stdin, mock.patch("builtins.input", ask):
            stdin.isatty.return_value = True
            code, out, err = self.run_connect("google", "--company", "example-co", "--no-browser", *argv)
        return code, out, err, asked

    def mark(self, state="marked"):
        import fake_command
        row = next(e for e in fake_command.CONNECTIONS["example-co"]["entries"] if e["id"] == "google")
        was = row["customer_data"]
        row["customer_data"] = state
        self.addCleanup(row.__setitem__, "customer_data", was)

    def test_a_lab_that_refuses_costs_no_typing(self):
        self.store.command.no_client = True
        code, _out, err, asked = self.tty("--mail")
        self.assertNotEqual(code, 0)
        self.assertEqual(asked, [])                                          # (a) refused before any question
        self.assertIn("bromigos connect google setup --company example-co", err)

    def test_answers_typed_for_a_try_that_stopped_are_kept_for_the_next(self):
        self.store.command.connect_refusal = True
        code, _out, _err, asked = self.tty("--mail", answers=["none", "none"])
        self.assertEqual((code, len(asked)), (G.DENIED, 2))
        path = G.answers_path()
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)               # (c) only this account reads it
        self.store.command.connect_refusal = False
        code, out, err, asked = self.tty("--mail")
        self.assertEqual((code, err, asked), (0, "", []), out)               # not asked twice in a row
        self.assertIn("Customers' material: none (answered", out)
        self.assertIn("kept from the try that stopped", out)
        self.assertIn("Customers' mail: none", out)
        flow = list(self.store.command.flows.values())[-1]
        self.assertEqual(flow["body"]["customer_data"], {"none": True, "mail": {"domains": [], "addresses": [], "labels": []}})

    def test_an_answer_the_lab_holds_is_shown_and_reused(self):
        code, _out, _err, asked = self.tty(answers=["folders=1Abc"])
        self.assertEqual((code, len(asked)), (0, 1))
        code, _out, _err, asked = self.tty(answers=["folders=1Abc"])         # the lab doesn't list it as marked: asked
        self.assertEqual((code, len(asked)), (0, 1))
        self.mark()
        code, out, err, asked = self.tty()                                   # (b) marked in the lab: shown, reused
        self.assertEqual((code, err, asked), (0, "", []), out)
        self.assertIn("Customers' material: folders=1Abc (answered ", out)
        self.assertNotIn("kept from the try", out)
        self.assertEqual(list(self.store.command.flows.values())[-1]["body"]["customer_data"], {"folders": ["1Abc"]})
        code, _out, _err, asked = self.tty("--ask-again", answers=["none"])  # asked only when asked for
        self.assertEqual((code, len(asked)), (0, 1))
        self.assertEqual(list(self.store.command.flows.values())[-1]["body"]["customer_data"], {"none": True})
        code, _out, _err, asked = self.tty("--customer-data", "drives=0Drv")
        self.assertEqual((code, asked), (0, []))
        self.assertEqual(list(self.store.command.flows.values())[-1]["body"]["customer_data"], {"drives": ["0Drv"]})

    def test_a_new_mail_question_is_the_only_one_asked(self):
        self.mark()
        self.tty(answers=["none"])
        code, out, _err, asked = self.tty("--mail", answers=["domains=customer.example"])
        self.assertEqual((code, len(asked)), (0, 1), out)
        self.assertEqual(list(self.store.command.flows.values())[-1]["body"]["customer_data"],
                         {"none": True, "mail": {"domains": ["customer.example"], "addresses": [], "labels": []}})

    def test_the_lab_says_its_clients_are_missing_before_anything_is_asked(self):
        # BROMI-1840: the receiver's Ready, asked first; the real receiver checks clients only after the answer.
        self.store.command.no_client = True
        code, _out, err, asked = self.tty("--mail")
        self.assertEqual((code, asked), (G.DENIED, []))
        self.assertIn("isn't set up in the lab yet", err)
        self.assertIn("bromigos connect google setup --company example-co", err)
        self.assertEqual(self.store.command.flows, {})
        self.assertFalse(any("/v1/connect/google/start" in p for p, _ in self.store.requests))

    def test_a_receiver_from_before_ready_goes_on_quietly(self):
        self.store.command.no_ready = True
        code, out, err, asked = self.tty(answers=["none"])
        self.assertEqual((code, err, len(asked)), (0, "", 1), out)
        self.assertIn("Connected as agents@example.com", out)

    def test_ready_is_asked_once_and_the_flow_goes_on(self):
        code, out, err, _asked = self.tty(answers=["none"])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.readies, 1)

    def test_kept_answers_are_per_account(self):
        self.store.command.connect_refusal = True
        self.tty(answers=["none"])
        self.store.command.connect_refusal = False
        code, _out, _err, asked = self.tty("--connection", "sam", answers=["folders=1Own"])
        self.assertEqual((code, len(asked)), (0, 1))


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

    def test_a_name_that_resolves_but_hangs_signs_in_through_this_computer(self):
        # The owner, 2026-12-08: sessions.ts.bromigos.org resolved through MagicDNS but 443 hung, so
        # Google's redirect after Allow span for ever. A port that takes TCP and never answers TLS.
        import socket
        hang = socket.socket()
        hang.bind(("127.0.0.1", 0))
        hang.listen(8)                                   # the kernel completes TCP; nobody ever speaks TLS
        self.addCleanup(hang.close)
        self.store.command.callback = f"https://localhost:{hang.getsockname()[1]}/v1/connect/google/callback"
        t = self.browser(self.store.command.loopback_code)
        with mock.patch.object(G, "reachable", REACHABLE), mock.patch.object(G, "REACH_TIMEOUT", 0.5):
            code, out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        t.join(5)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("This computer can't reach the lab's sign-in address, so Google will hand the sign-in back here instead.", out)
        loop = [f for f in self.store.command.flows.values() if f.get("port")]
        self.assertEqual((loop[0]["body"]["redirect"], loop[0]["used"]), ("loopback", True))

    def test_no_desktop_client_stops_before_the_loopback(self):
        self.store.command.callback = "https://lab-callback.invalid/v1/connect/google/callback"
        self.store.command.no_desktop = True
        code, out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        self.assertEqual(code, G.DENIED, out)
        self.assertIn("the lab has no desktop client", err)
        self.assertEqual([f for f in self.store.command.flows.values() if f.get("port")], [])

    def test_a_wrong_code_is_the_labs_refusal(self):
        self.store.command.callback = "https://lab-callback.invalid/v1/connect/google/callback"
        t = self.browser("4/0A-not-the-code")
        code, _out, err = self.run_connect("google", "--company", "example-co", "--customer-data", "none", "--no-browser")
        t.join(5)
        self.assertNotEqual(code, 0)
        self.assertIn("one-time code", err)
