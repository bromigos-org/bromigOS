"""`bromigos connect admin` and `bromigos connect token`: a company's own tools' client or token,
read hidden, handed to the lab's receiver, then the lab's own report waited for, against the
stand-in store (fake_command.py). No value is ever printed or put in an argument.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_tools.py
"""
import contextlib
import io
import itertools
import os
import time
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
        """2026-12-16: the owner's `connect token --name gemini_api` waited past its "about 20
        minutes". At the limit it ends, saying the value is stored and why it may not be in use."""
        self.store.command.tool_report = None
        clock = itertools.count(G.now(), 60)
        with mock.patch.object(G, "now", lambda: next(clock)), mock.patch.object(G, "sleep", lambda s: None):
            code, out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual((code, err), (0, ""))
        said = " ".join(out.split())
        self.assertIn("at most 17 minutes", said)
        self.assertIn("Stored: the lab holds the studio connection of example-co, not in use yet.", said)
        self.assertIn("hasn't reported it in use within 17 minutes", said)
        self.assertIn("bromigos lab doctor", said)

    def test_the_wait_ends_at_its_limit_whatever_is_in_flight(self):
        """A request the lab never answers (or a sign-in being renewed) cannot hold the wait open:
        the wall clock ends it at the limit."""
        class Stuck:
            def get(self, *_a, **_k):
                time.sleep(30)
        began = time.monotonic()
        state, row = G.wait_for_report(Stuck(), "example-co", "tool.studio", G.now(), settle=1, budget=0)
        self.assertEqual((state, row), ("timeout", None))
        self.assertLess(time.monotonic() - began, 5)

    def test_a_value_nothing_uses_yet_is_said_stored(self):
        """The lab reports a stored connection whose reader is off as `stored` (the engine's
        connection_feed.py): the wait ends at once, saying so and what will use it."""
        self.store.command.tool_report = "stored"
        self.store.command.tool_answer = {"uses": "the gateway's paid model routes, once their switch is on"}
        code, out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual((code, err), (0, ""))
        said = " ".join(out.split())
        self.assertIn("Stored: the lab holds the studio connection of example-co, not in use yet. What uses it: the gateway's paid model "
                      "routes, once their switch is on.", said)
        self.assertNotIn(TOKEN, out)

    def test_the_lab_says_there_is_nothing_to_wait_for(self):
        self.store.command.tool_report = None
        self.store.command.tool_answer = {"wait": False}
        with mock.patch.object(G, "wait_for_report", lambda *a, **k: self.fail("nothing to wait for")):
            code, out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("not in use yet. It is used once the part of the lab that reads it is switched on.", " ".join(out.split()))
        self.assertNotIn("Waiting", out)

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
        self.assertIn("What will and will not be sent to example-co's Slack or Discord:", out)
        self.assertIn("● Slack (notify_slack, the company's channel): connected, delivering", flat(out))
        self.assertIn("✕ Discord (notify_discord, the company's channel): not delivering: the last 3 messages failed (http_500)", flat(out))
        self.assertIn("● money (must-see, for every founder): every model account", flat(out))
        self.assertIn("○ stuck (must-see), turned off by Sam Rivera on 2026-11-27 17:30 UTC", flat(out))
        self.assertNotIn("prs_", out, "a person by name, never an id")
        self.assertIn("○ your own, all off: reserved, tags, lead_decided, digest. Turn them on with "
                      "`bromigos shift notify set example-co --outside", flat(out))
        self.assertFalse(self.store.command.tools, "a test stores nothing")

    def block(self, *argv):
        code, out, err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test", *argv)
        self.assertEqual((code, err), (0, ""), out)
        return out[out.index("What will and will not be sent"):]

    def test_each_line_of_the_block_is_said_once(self):
        """The lab's `says` repeats its fields in sentences: the block prints the fields once and
        not the sentences, so nothing is said twice."""
        self.store.prefs["tenants"]["example-co"]["outbound"] = {"what": ["reserved", "digest"], "cadence": "hourly"}
        block = self.block()
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        self.assertEqual(len(lines), len(set(lines)), block)
        for said in ("is connected and delivering", "notices are on", "notices are off", "Your own notices:", "  - "):
            self.assertNotIn(said, block)
        for once in ("notify_slack", "notify_discord", "money", "stuck", "alert", "reserved, digest", "Sam Rivera", "never, whatever is on:"):
            self.assertEqual(flat(block).count(once), 1, once)
        self.assertLess(block.index("Will be sent:"), block.index("Will not be sent:"))

    def test_what_will_not_be_sent_is_said(self):
        self.store.prefs["tenants"]["example-co"]["outbound"] = {"what": ["reserved", "lead_decided"], "cadence": "now"}
        block = flat(self.block())
        wont = block[block.index("Will not be sent:"):]
        for never in ("a call's words", "customer details", "secrets", "anyone's free text"):
            self.assertIn(never, wont)
        self.assertIn("○ stuck (must-see), turned off by Sam Rivera on 2026-11-27 17:30 UTC", wont)
        self.assertIn("○ your own, off: tags, digest", wont)
        self.assertIn("● your own: reserved, lead_decided (now)", block[:block.index("Will not be sent:")])

    def test_kinds_that_are_on_but_no_channel_delivers_will_not_be_sent(self):
        self.store.command.delivering["notify_slack"] = False
        self.store.prefs["tenants"]["example-co"]["outbound"] = {"what": ["tags"], "cadence": "now"}
        block = flat(self.block())
        self.assertIn("Will be sent: nothing.", block)
        self.assertIn("○ money (must-see), on, but nothing goes out: no channel delivers", block)
        self.assertIn("○ your own: tags (now): on, but nothing goes out: no channel delivers", block)

    def test_a_change_with_no_name_is_an_owners(self):
        """The store may send who changed a must-see kind as an id alone: never the id, never
        "someone", but "an owner" (only an owner switches one)."""
        self.store.command.must_see["example-co"]["stuck"] = (False, {"kind": "person", "id": "prs_5k7m9p1r3t5v7x9z1b3d5f7h9j"},
                                                              "2026-11-27T17:30:00Z")
        block = flat(self.block())
        self.assertIn("○ stuck (must-see), turned off by an owner on 2026-11-27 17:30 UTC", block)
        self.assertNotIn("prs_", block)
        self.assertNotIn("someone", block)

    def test_the_last_delivered_time_names_its_zone(self):
        with mock.patch.dict("os.environ", {"TZ": "PST8PDT,M3.2.0,M11.1.0"}):
            time.tzset()
            try:
                block = flat(self.block())
            finally:
                os.environ["TZ"] = "UTC"
                time.tzset()
        # 2026-11-28T11:00:00Z, on a Pacific clock
        self.assertIn("(last delivered 2026-11-28 03:00 PST)", block)
        self.assertIn("turned off by Sam Rivera on 2026-11-27 09:30 PST", block)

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
        self.assertLess(out.index("Connected: the lab reports"), out.index("What will and will not be sent to example-co's Slack or Discord:"))
        self.assertIn("● your own: reserved, lead_decided (hourly)", flat(out))
        self.assertIn("`bromigos connect token --company example-co --name notify_slack --test`", flat(out))

    def test_a_value_that_isnt_a_webhook_address_is_refused_before_the_lab(self):
        for name, value in (("notify_slack", "abcdef123456"),                                  # a twelve-character value
                            ("notify_slack", "http://hooks.slack.com/services/T0000/B0000/x"),  # not https
                            ("notify_slack", "https://hooks.slack.com.example.net/services/x"),
                            ("notify_slack", "https://discord.com/api/webhooks/1/abc"),          # Discord's, for Slack
                            ("notify_discord", WEBHOOK),                                         # Slack's, for Discord
                            ("notify_discord", "https://discord.com/channels/1/2")):
            code, out, err = self.run_connect("token", "--company", "example-co", "--name", name, stdin=Pipe(value + "\n"))
            self.assertEqual(code, G.BAD, (name, value))
            provider = "Discord" if name == "notify_discord" else "Slack"
            looks = "https://discord.com/api/webhooks/" if provider == "Discord" else "https://hooks.slack.com/services/"
            self.assertIn(f"that isn't a {provider} webhook address: one starts {looks}", flat(err))
            self.assertIn("Nothing was stored.", err)
            self.assertNotIn(value, out + err, "the value is never shown")
        self.assertFalse(self.store.command.tools, "nothing reached the lab")

    def test_webhook_addresses_by_their_shape(self):
        self.assertTrue(G.is_webhook("notify_slack", WEBHOOK))
        self.assertTrue(G.is_webhook("notify_slack_ops", WEBHOOK))
        self.assertTrue(G.is_webhook("notify_discord", "https://discord.com/api/webhooks/123/abc_DEF-9"))
        self.assertTrue(G.is_webhook("notify_discord", "https://discordapp.com/api/webhooks/123/abc"))
        self.assertFalse(G.is_webhook("notify_discord", "https://discord.com/api/webhookz/123/abc"))
        self.assertFalse(G.is_webhook("notify_slack", "https://hooks.slack.com/services/a b"))
        self.assertFalse(G.is_webhook("notify_slack", ""))

    def test_a_test_says_what_is_stored_is_not_a_webhook_address(self):
        # a lab that tells the two apart
        self.store.command.notify_test_outcome = ("failed", False, "not_a_webhook")
        code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test")
        self.assertEqual(code, G.DENIED)
        self.assertIn("what is stored is not a webhook address: a Slack one starts https://hooks.slack.com/services/", flat(out))
        # today's lab: its sender says `no_address` for no value and for one of the wrong shape alike
        self.store.command.notify_test_outcome = ("failed", False, "no_webhook_stored")
        code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--test")
        self.assertEqual(code, G.DENIED)
        self.assertIn("none is stored, or what is stored is not a webhook address", flat(out))
        self.assertIn("`bromigos connect token --company example-co --name notify_slack`", flat(out))

    def test_a_lab_that_cant_say_what_goes_there_is_one_line(self):
        self.store.command.no_notify_routes = True
        code, out, _err = self.run_connect("token", "--company", "example-co", "--name", "notify_slack", "--no-wait",
                                           stdin=Pipe(WEBHOOK + "\n"))
        self.assertEqual(code, 0)
        self.assertIn("What will and will not be sent to example-co's Slack or Discord: unknown (your lab can't say yet", flat(out))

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
