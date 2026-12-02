"""`bromigos connect admin` and `bromigos connect token`: a company's own tools' client or token,
read hidden, handed to the lab's receiver, then the lab's own report waited for, against the
stand-in store (fake_command.py). No value is ever printed or put in an argument.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_tools.py
"""
import contextlib
import io
import itertools
from unittest import mock

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401

SECRET = "s3cr3t-value-0000wxyz"
TOKEN = "pat_example_token_000abcd"


class Pipe(io.StringIO):
    def isatty(self):
        return False


class Tty(io.StringIO):
    def isatty(self):
        return True


class ConnectTools(Base):
    def run_connect(self, *argv, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin or Pipe("")):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_admin_client_from_a_pipe_then_the_lab_reports_it(self):
        code, out, err = self.run_connect("admin", "--company", "example-co", stdin=Pipe(f"admin-client\n{SECRET}\n"))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.tools[("example-co", "admin")], {"client_id": "admin-client", "client_secret": SECRET})
        self.assertIn("client_secret ending ••••wxyz", out)
        self.assertIn("Connected: the lab reports the admin system of example-co connected", out)
        self.assertNotIn(SECRET, out + err)

    def test_a_token_asked_without_showing_it(self):
        asked = []

        def hidden(prompt):
            asked.append(prompt)
            return TOKEN + "\n"
        with mock.patch("getpass.getpass", hidden):
            code, out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", "--project", "drafts-1", stdin=Tty(""))
        self.assertEqual(code, 0, err)
        self.assertEqual(asked, ["Token (not shown): "])
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": TOKEN, "project_id": "drafts-1"})
        self.assertIn("the studio connection of example-co connected", out)
        self.assertNotIn(TOKEN, out + err)

    def test_a_wrapped_paste_is_one_value(self):
        code, _out, _err = self.run_connect("token", "--company", "example-co", "--name", "studio", "--no-wait",
                                            stdin=Pipe("pat_example_\n   token_000abcd\n"))
        self.assertEqual(code, 0)
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": "pat_example_"})
        # a pipe gives one line a value; the hidden prompt takes the whole paste
        with mock.patch("getpass.getpass", lambda p: "pat_example_\r\n   token_000abcd"):
            self.run_connect("token", "--company", "example-co", "--name", "studio", "--no-wait", stdin=Tty(""))
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": TOKEN})

    def test_the_lab_refuses_it(self):
        self.store.command.tool_report = "refused"
        code, _out, err = self.run_connect("admin", "--company", "example-co", "--name", "funnel", stdin=Pipe(f"funnel-client\n{SECRET}\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("refused: invalid_client", err)

    def test_the_lab_never_reports_it(self):
        self.store.command.tool_report = None
        clock = itertools.count(G.now(), 60)
        with mock.patch.object(G, "now", lambda: next(clock)):
            code, _out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual(code, 5)
        self.assertIn("bromigos lab doctor", err)

    def test_refusals(self):
        code, _out, err = self.run_connect("token", "--company", "example-co", "--name", "social", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("funnel, studio", err)
        self.assertEqual(self.run_connect("token", "--company", "example-co", stdin=Pipe(TOKEN))[0], G.BAD)          # a token needs a name
        self.assertEqual(self.run_connect("token", "--company", "example-co", "--name", "studio", "--token", TOKEN)[0], G.BAD)
        self.assertEqual(self.run_connect("admin", "--company", "example-co", "--project", "x")[0], G.BAD)
        self.assertEqual(self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe("short\n"))[0], G.BAD)
        self.assertEqual(self.run_connect("admin", "--company", "other-co", stdin=Pipe(f"x\n{SECRET}\n"))[0], G.DENIED)
        self.assertFalse(self.store.command.tools)


WEBHOOK = "https://hooks.slack.com/services/T0000/B0000/example0000wxyz"


def flat(text):
    """The words as printed, without the line breaks the terminal's width put in."""
    return " ".join(text.split())


class NoticeChannels(Base):
    """A company's notice webhook (notify_slack, notify_discord): after storing it, what will and
    won't be sent there; `--test`, one fixed test message, and whether Slack took it or why not."""

    run_connect = ConnectTools.run_connect

    def test_a_test_message_slack_took_then_what_goes_there(self):
        code, out, err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Slack took the test message for example-co (notify_slack)", flat(out))
        test = next(iter(self.store.command.notify_tests.values()))
        self.assertEqual(test["polls"], 1, "it followed the lab's poll until the message was sent")
        self.assertIn("● Slack (notify_slack, the company's channel): connected, delivering", flat(out))
        self.assertIn("✕ Discord (notify_discord, the company's channel): not delivering: the last 3 messages failed (http_500)", flat(out))
        self.assertIn("● money: on", flat(out))
        self.assertIn("○ stuck: off, turned off by Sam Rivera on 2026-11-27 17:30 UTC", flat(out))
        self.assertNotIn("prs_", out, "a person by name, never an id")
        self.assertIn("Your own notices: off. Turn them on with `bromigos shift notify set example-co --outside", flat(out))
        self.assertIn("decisions stay on the Lab board", flat(out))
        self.assertFalse(self.store.command.tools, "a test stores nothing")

    def test_why_not_in_plain_words(self):
        for why, words in (("not_yet_in_broker", "about seven minutes after storing"), ("http_404", "doesn't exist (404)"),
                           ("http_403", "turned off"), ("no_webhook_stored", "--name notify_slack`"),
                           ("broker_not_taking", "bromigos lab doctor"), ("http_500", "an error (500)"), ("odd_reason", "the lab says: odd_reason")):
            self.store.command.notify_test_outcome = ("failed", False, why)
            code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test")
            self.assertEqual(code, G.DENIED, why)
            self.assertIn("Slack did not take the test message", flat(out))
            self.assertIn(words, " ".join(out.split()), why)

    def test_a_message_still_on_its_way_is_said_so(self):
        self.store.command.notify_test_outcome = None
        clock = itertools.count(G.now(), 10)
        with mock.patch.object(G, "now", lambda: next(clock)):
            code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test")
        self.assertEqual(code, 5)
        self.assertIn("still on its way", flat(out))

    def test_refusals(self):
        run = lambda *a, **k: self.run_connect("token", "--company", "example-co", "--name", *a, **k)  # noqa: E731
        self.assertEqual(run("studio", "--test")[0], G.BAD)
        self.assertEqual(run("notify_slack", "--test", "--project", "x")[0], G.BAD)
        code, _out, err = run("notify_slack_ops", "--test")
        self.assertEqual(code, G.DENIED)
        self.assertIn("name no notice channel notify_slack_ops for example-co", flat(err))
        self.store.accept.add("member-token")
        with mock.patch.dict("os.environ", {"BROMIGOS_TOKEN": "member-token"}):
            code, _out, err = run("notify_slack", "--test")
        self.assertEqual(code, G.DENIED)
        self.assertIn("only an owner (a founder) of example-co can send a test message", flat(err))
        code, _out, err = self.run_connect("token", "--company", "nope-co", "--name", "notify_slack", "--test")
        self.assertIn("doesn't know nope-co", flat(err))
        self.store.command.notify_store_old = True
        code, _out, err = run("notify_slack", "--test")
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("older than this command", flat(err))
        self.store.command.no_notify_routes = True
        code, _out, err = run("notify_slack", "--test")
        self.assertIn("can't send a test message yet (it is older than this bromigos)", flat(err))

    def test_storing_a_notice_webhook_says_what_will_and_wont_be_sent(self):
        self.store.prefs["tenants"]["example-co"]["outbound"] = {"what": ["reserved", "lead_decided"], "cadence": "hourly"}
        code, out, err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", stdin=Pipe(WEBHOOK + "\n"))
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(WEBHOOK, out)
        self.assertEqual(self.store.command.tools[("example-co", "tool.notify_slack")], {"token": WEBHOOK})
        self.assertLess(out.index("Connected: the lab reports"), out.index("What goes to example-co's Slack or Discord:"))
        self.assertIn("● Your own notices: reserved, lead_decided (hourly)", flat(out))
        self.assertIn("`bromigos connect token --company example-co --name notify_slack --test`", flat(out))

    def test_a_lab_that_cant_say_what_goes_there_is_one_line(self):
        self.store.command.no_notify_routes = True
        code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--no-wait",
                                           stdin=Pipe(WEBHOOK + "\n"))
        self.assertEqual(code, 0)
        self.assertIn("What goes to example-co's Slack or Discord: unknown (your lab can't say yet", flat(out))

    def test_the_company_switch_is_an_owners(self):
        store = G.Store(self.url, cache=G.Cache(G.cache_dir(), self.url))
        done = G.set_must_see(store, "example-co", "stuck", True)
        self.assertEqual((done["status"], done["changed_by"]["name"]), ("switched", "Pat Example"))
        self.assertEqual(G.set_must_see(store, "example-co", "money", True)["status"], "unchanged")
        self.store.accept.add("member-token")
        member = G.Store(self.url, token=lambda: "member-token", refresh=lambda used=None: None, cache=G.Cache(G.cache_dir(), self.url))
        with self.assertRaises(G.Denied) as e:
            G.set_must_see(member, "example-co", "money", False)
        self.assertIn("only an owner", e.exception.words)
