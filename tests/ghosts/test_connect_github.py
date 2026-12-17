"""`bromigos connect github`: a company's GitHub App for the lab's reads, made with GitHub's
App-manifest flow, against the stand-in receiver (fake_command.py), with golden texts in golden/.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_github.py
"""
import contextlib
import html
import io
import json
import os
import re
import urllib.request
from unittest import mock

from test_connect import CONNECT
import fake
from test_ghosts import Base, G


class ConnectGitHub(Base):
    def setUp(self):
        super().setUp()
        self.pages = []
        self.opened = []

    def run_connect(self, *argv, fetch_page=True):
        """Run it; at its first wait, fetch the page this computer serves (as the browser would)."""
        out, err = io.StringIO(), io.StringIO()
        test = self

        def first_wait(_s):
            if fetch_page and not test.pages:
                address = re.search(r"http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]+", out.getvalue())
                test.assertIsNotNone(address, out.getvalue())
                with urllib.request.urlopen(address.group(0), timeout=5) as answer:
                    test.pages.append((address.group(0), answer.read().decode("utf-8")))

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(G, "sleep", first_wait):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def assert_nothing_secret(self, *texts):
        for text in texts:
            for word in ("test-token", "member-token", "Bearer", "Authorization", "PRIVATE KEY", "pem"):
                self.assertNotIn(word, text)

    def test_two_clicks_then_what_the_app_can_read(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        printed = re.sub(r"http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]+", "http://127.0.0.1:PORT/PAGE", out)
        printed = printed.replace(self.url.split("//")[1], "store.test")
        self.golden("connect-github.txt", printed)
        # GitHub sends the browser back to the address this computer reaches the lab on: the store's own.
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli",
                                                                "base": self.url.lower()})
        self.assertIn("change the address's host to " + self.url.split("//")[1] + " and load it again; the code in it is good for an hour",
                      " ".join(out.split()))
        # The page posts the lab's description to GitHub's address for the organisation, by itself.
        (_address, page), = self.pages
        form = re.search(r'<form id=manifest method=post action="([^"]+)"><input type=hidden name=manifest value="([^"]+)">', page)
        self.assertEqual(html.unescape(form.group(1)), "https://github.com/organizations/example-org/settings/apps/new?state=" + "s" * 43)
        manifest = json.loads(html.unescape(form.group(2)))
        self.assertEqual(manifest["default_permissions"], {"contents": "read", "metadata": "read"})
        self.assertEqual((manifest["public"], manifest["default_events"], manifest["hook_attributes"]["active"]), (False, [], False))
        self.assertIn("document.getElementById('manifest').submit()", page)
        self.assertIn("<button type=submit>Continue to GitHub</button>", page, "a browser that runs no script still gets there")
        # The last lines: what it reads, a warning by name, read-only, and what works now.
        self.assertIn("Example Co lab reader can read 2 repositories of example-org: app, docs.", " ".join(out.split()))
        self.assertIn("⚠ example-co's ghosts work on site, and the App can't read it.", " ".join(out.split()))
        self.assertIn("None of them can write.", out)
        self.assertIn("the lead reads the company's files when it answers a ghost's question", " ".join(out.split()))
        self.assert_nothing_secret(out, err, page)

    def test_the_page_is_served_only_at_its_own_path_and_stops(self):
        self.run_connect("github", "--company", "example-co", "--no-browser")
        (address, _page), = self.pages
        with self.assertRaises(OSError):
            urllib.request.urlopen(address, timeout=2)

    def test_check_writes_nothing_and_starts_nothing(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--check", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        self.golden("connect-github-check.txt", out)
        self.assertEqual(self.store.command.github_starts[-1]["check"], True)
        self.assertEqual(self.store.command.github_flows, {})
        self.assertEqual(self.pages, [])
        self.assertIn("The App would ask for: contents: read, metadata: read. None of them can write.", " ".join(out.split()))

    def test_a_second_run_says_already_and_what_it_reads(self):
        self.store.command.github_already = True
        code, out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(out.count("already there"), 3)
        self.assertIn("nothing was started", out)
        self.assertIn("can read 2 repositories of example-org: app, docs.", " ".join(out.split()))
        self.assertEqual(self.store.command.github_flows, {})

    def test_an_app_that_wasnt_kept_says_so_in_the_labs_words(self):
        self.store.command.github_refusal = "This company has an egress App stored already, so the new one wasn't kept."
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser")
        self.assertEqual(code, G.DENIED)
        self.assertIn("so the new one wasn't kept", err)
        self.assertIn("already there", out)

    def test_a_write_permission_is_never_called_read_only(self):
        self.store.command.github_reads = dict(self.store.command.github_reads, permissions={"contents": "write", "metadata": "read"})
        _code, out, _err = self.run_connect("github", "--company", "example-co", "--no-browser")
        self.assertIn("Not every one is read-only", " ".join(out.split()))
        self.assertNotIn("None of them can write", out)

    def test_who_may(self):
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual((code, out), (G.DENIED, ""))
        self.assertIn("you're not an owner of example-co", err)
        code, _out, err = self.run_connect("github", "--company", "other-co", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("your lab doesn't know other-co", err)

    def test_events_two_clicks_then_what_works(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli", "events": True,
                                                                "base": self.url.lower()})
        (_address, page), = self.pages
        form = re.search(r'<input type=hidden name=manifest value="([^"]+)">', page)
        manifest = json.loads(html.unescape(form.group(1)))
        self.assertEqual(manifest["hook_attributes"], {"url": "https://events.example.org/in/example-co/github", "active": True})
        writes = {k: v for k, v in manifest["default_permissions"].items() if v != "read"}
        self.assertEqual(writes, {"actions": "write"}, "the heartbeat's start is its one write")
        self.assertEqual(manifest["default_permissions"]["variables"], "read")
        flat = " ".join(out.split())
        self.assertIn("Making example-co's events App in example-org. It sends GitHub's events to the lab's relay", flat)
        self.assertIn("start the planner's heartbeat again when it has stopped (actions: write)", flat)
        self.assertIn("whether the company's agents are switched on (variables: read)", flat)
        self.assertNotIn("every permission read-only", flat)
        # The install step names the control repository, by what it is (the lab knows which it is).
        self.assertIn("and also the company's control repository (the one the lab's planner runs in)", flat)
        self.assertIn("the company's relay key", flat)
        self.assertIn("its planner wakes on them within seconds", flat)
        self.assertIn("If the planner's heartbeat ever stops, the lab starts it again by itself.", flat)
        self.assertNotIn("can read 2 repositories", flat, "the events App reads nothing for the lab to list")
        self.assert_nothing_secret(out, err, page)

    def test_lab_pins_two_clicks_on_one_repository_then_what_works(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli", "lab_pins": True,
                                                                "base": self.url.lower()})
        (_address, page), = self.pages
        manifest = json.loads(html.unescape(re.search(r'<input type=hidden name=manifest value="([^"]+)">', page).group(1)))
        self.assertEqual(manifest["default_permissions"], {"contents": "write", "metadata": "read", "pull_requests": "write"})
        self.assertEqual((manifest["default_events"], manifest["hook_attributes"]["active"]), ([], False))
        flat = " ".join(out.split())
        self.assertIn("Making the lab's pin bot App for example-co in example-org.", flat)
        self.assertIn("on lab alone, and never merges", flat)
        self.assertIn("Now install it: choose Only select repositories, tick lab alone, and press Install.", flat)
        self.assertIn("the pin bot App's installation", flat)
        self.assertIn("one \"Lab follows main\" pull request", flat)
        self.assertNotIn("can read 2 repositories", flat, "the pin bot App reads nothing for the lab to list")
        self.assert_nothing_secret(out, err, page)

    def test_schedule_two_clicks_on_the_listed_repositories_then_what_works(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli", "schedule": True,
                                                                "base": self.url.lower()})
        (_address, page), = self.pages
        manifest = json.loads(html.unescape(re.search(r'<input type=hidden name=manifest value="([^"]+)">', page).group(1)))
        self.assertEqual(manifest["default_permissions"], G.GITHUB_SCHEDULE_PERMISSIONS)
        self.assertEqual((manifest["default_events"], manifest["hook_attributes"]["active"]), ([], False))
        flat = " ".join(out.split())
        self.assertIn("Making example-co's scheduled jobs' App in example-org.", flat)
        self.assertIn("a GitHub allowance of their own", flat)
        self.assertIn("Now install it: choose Only select repositories, then app, docs and agents, and press Install.", flat)
        self.assertIn("the scheduled jobs' App's installation", flat)
        self.assertIn("no longer starve the planner's tick", flat)
        self.assertNotIn("can read 2 repositories", flat, "the scheduled jobs' App reads nothing for the lab to list")
        self.assert_nothing_secret(out, err, page)

    def test_merge_queue_two_clicks_by_the_same_flow_then_what_works(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--merge-queue", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli", "merge_queue": True,
                                                                "base": self.url.lower()})
        (_address, page), = self.pages
        manifest = json.loads(html.unescape(re.search(r'<input type=hidden name=manifest value="([^"]+)">', page).group(1)))
        self.assertEqual(manifest["default_permissions"], G.GITHUB_MERGE_QUEUE_PERMISSIONS)
        self.assertEqual((manifest["default_events"], manifest["hook_attributes"]["active"]), ([], False))
        flat = " ".join(out.split())
        self.assertIn("Making example-co's merge queue's App in example-org.", flat)
        self.assertIn("Now install it: choose Only select repositories, then app, docs and agents, and press Install.", flat)
        self.assertIn("the merge queue's App's installation", flat)
        self.assertIn("never as a person", flat)
        self.assert_nothing_secret(out, err, page)

    def test_merge_queue_check_already_and_one_kind_at_a_time(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--merge-queue", "--check", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("The App would ask for: actions: write, checks: read, contents: write, issues: write, metadata: read, "
                      "pull requests: write, statuses: read.", flat)
        self.assertIn("the merge queue's App's private key", flat)
        self.store.command.github_merge_queue_mode = "already"
        code, out, err = self.run_connect("github", "--company", "example-co", "--merge-queue", fetch_page=False)
        self.assertEqual(code, G.OK)
        self.assertIn("merge queue's App is there already", out)
        self.store.command.github_merge_queue_mode = "old"
        code, out, err = self.run_connect("github", "--company", "example-co", "--merge-queue", fetch_page=False)
        self.assertIn("doesn't make the merge queue's App yet", " ".join((out + err).split()))
        self.assertIn("the merge queue goes on running on the workstation", " ".join((out + err).split()))
        code, out, err = self.run_connect("github", "--company", "example-co", "--merge-queue", "--schedule", fetch_page=False)
        self.assertEqual(code, G.BAD)
        self.assertIn("name one", out + err)

    def test_schedule_with_no_list_says_which_repositories_in_words(self):
        self.store.command.github_schedule_to_tick = []
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertIn("the same repositories as the fleet's App: the control repository and every work repository", " ".join(out.split()))

    def test_schedule_check_already_install_and_an_older_receiver(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", "--check", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("The App would ask for: actions: write, checks: read, contents: read, issues: write, metadata: read, "
                      "pull requests: write, statuses: read.", flat)
        self.assertIn("the scheduled jobs' App's private key", flat)
        self.store.command.github_schedule_mode = "already"
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", fetch_page=False)
        self.assertEqual(code, G.OK)
        self.assertIn("scheduled jobs' App is there already", out)
        self.store.command.github_schedule_mode = "install"
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("https://github.com/apps/example-co-scheduled-jobs/installations/new?state=", flat)
        self.assertIn("then app, docs and agents", flat)
        self.store.command.github_schedule_mode = "old"
        code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("doesn't make the scheduled jobs' App yet", err)
        for other in ("--events", "--lab-pins"):
            code, out, err = self.run_connect("github", "--company", "example-co", "--schedule", other, fetch_page=False)
            self.assertEqual(code, G.BAD, other)

    def test_lab_pins_check_already_and_the_labs_refusals(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", "--check", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("The App would ask for: contents: write, metadata: read, pull requests: write.", flat)
        self.assertIn("never merges", flat)
        self.store.command.github_lab_pins_mode = "already"
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", fetch_page=False)
        self.assertEqual(code, G.OK)
        self.assertIn("pin bot App is there already", out)
        self.store.command.github_lab_pins_mode = "old"
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("doesn't make the pin bot's App yet", err)
        self.store.command.github_lab_pins_mode = None
        self.store.command.github_lab_pins_repository = ""
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("name no repository for example-co's pin bot yet", err)
        code, out, err = self.run_connect("github", "--company", "example-co", "--lab-pins", "--events", fetch_page=False)
        self.assertEqual(code, G.BAD)

    def test_events_check_and_the_labs_refusals_in_plain_words(self):
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--check", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1]["events"], True)
        self.assertIn("its webhook secret", out)
        flat = " ".join(out.split())
        self.assertIn("The App would ask for: actions: write, checks: read, contents: read, issues: read, metadata: read, "
                      "pull requests: read, variables: read.", flat)
        self.assertIn("Actions: read and write lets the lab start the planner's heartbeat workflow again", flat)
        self.assertNotIn("Not every one is read-only", flat)
        self.store.command.github["example-co"] = {"org": "example-org", "site": "https://example.com"}
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("no relay address for example-co's GitHub events yet", err)
        self.store.command.github_no_events = True
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("doesn't make the events App yet", err)

    def test_an_events_app_made_before_without_the_new_permissions_opens_its_permissions_page(self):
        self.store.command.github_events_mode = "update"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("https://github.com/organizations/example-org/settings/apps/example-co-lab-events/permissions", out)
        self.assertIn("Example Co lab events was made before, and is missing: Actions (Read and write), Variables (Read-only). "
                      "Nothing else is missing.", flat)
        self.assertIn("1. On that page, set Actions to Read and write and Variables to Read-only.", flat)
        self.assertIn("press Save changes", flat)
        self.assertIn("2. GitHub then asks once to approve the new permissions for the App's installation on example-org: "
                      "press Review request, then Accept new permissions.", flat)
        self.assertIn("its webhook, its events and its other permissions stay as they are", flat)
        self.assertIn("The lab picks up the new permissions by itself", flat)
        self.assertEqual((self.pages, self.store.command.github_flows), ([], {}), "nothing is created")

    def test_only_what_is_missing_right_now_is_named(self):
        """2026-12-16: an events App that lacked Commit statuses alone was sent to its page with
        "set Actions to Read and write, and Variables to Read-only"."""
        self.store.command.github_events_mode = "update"
        self.store.command.github_events_adds = {"statuses": "read"}
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        flat = " ".join(out.split())
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertIn("is missing: Commit statuses (Read-only). Nothing else is missing.", flat)
        self.assertIn("1. On that page, set Commit statuses to Read-only. Leave everything else as it is", flat)
        self.assertNotIn("Actions", flat)
        self.assertNotIn("Variables", flat)
        # A lab that doesn't say, or names one this command doesn't know: no page, never a guess.
        for adds in (None, {}, {"statuses": "read", "something_new": "write"}):
            self.store.command.github_events_adds = adds
            code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
            self.assertEqual((code, out), (G.UNREACHABLE, ""), adds)
            self.assertIn("so nothing was opened", err)

    SETTINGS = "https://github.com/organizations/example-org/settings"

    def lacking(self, kind, adds, number, status="update", **more):
        slug = f"example-co-{kind}"
        row = {"kind": kind, "app": {"name": f"Example Co {kind}", "slug": slug}, "status": status, "accepts": adds,
               "review_url": f"{self.SETTINGS}/installations/{number}", **more}
        if status == "update":
            row.update(adds=adds, update_url=f"{self.SETTINGS}/apps/{slug}/permissions")
        return row

    def walk(self, *argv, tty=True):
        pressed, opened = [], []
        with mock.patch.object(CONNECT, "ask", lambda prompt="": pressed.append(prompt) or ""), \
                mock.patch.object(CONNECT.B, "launch", lambda url: opened.append(url) or True), \
                mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: tty, create=True):
            code, out, err = self.run_connect("github", "--company", "example-co", "--missing", *argv, fetch_page=False)
        return code, " ".join(out.split()), err, pressed, opened

    def test_missing_walks_both_apps_in_turn(self):
        done = {"kind": "events", "app": {"name": "Example Co events", "slug": "example-co-events"}, "status": "already"}
        events, agents = self.lacking("events", {"statuses": "read"}, 77), self.lacking("agents", {"actions_variables": "write"}, 88, read_at="2026-12-17T02:30:00Z")
        self.store.command.github_missing = [[events, agents], [done, agents]]
        code, flat, err, pressed, opened = self.walk()
        self.assertEqual((code, err), (G.OK, ""), flat)
        self.assertEqual(opened, [f"{self.SETTINGS}/apps/example-co-events/permissions", f"{self.SETTINGS}/installations/77",
                                  f"{self.SETTINGS}/apps/example-co-agents/permissions", f"{self.SETTINGS}/installations/88"], "one page at a time, in order")
        self.assertEqual(len(pressed), 4)
        first, second = flat.split("2 of 2: Example Co agents")
        self.assertIn("1 of 2: Example Co events This is example-co's events App. Missing: Commit statuses (Read-only). Nothing else.", first)
        self.assertIn("1. On the page, set Commit statuses to Read-only. Leave everything else as it is, and press Save changes.", first)
        self.assertNotIn("Variables", first)
        self.assertIn("Missing (read 2026-12-17T02:30:00Z): Variables (Read and write). Nothing else.", second)
        self.assertIn("set Variables to Read and write", second)
        self.assertIn("2. Accept it on the installation: press Review request, then Accept new permissions.", second)
        self.assertIn("✓ The events App has everything now.", second)
        self.assertEqual(self.store.command.github_starts[0], {"company": "example-co", "missing": True, "surface": "cli"})
        self.assertEqual(self.store.command.github_flows, {}, "no App is made")

    def test_missing_nothing_opens_nothing(self):
        self.store.command.github_missing = [[{"kind": k, "app": {"name": f"Example Co {k}", "slug": f"example-co-{k}"}, "status": "already"} for k in ("events", "agents")]]
        code, flat, err, pressed, opened = self.walk()
        self.assertEqual((code, err, pressed, opened), (G.OK, "", [], []), flat)
        self.assertIn("Every permission is there. Nothing was opened.", flat)
        self.assertNotIn("https://", flat)

    def test_missing_only_accepts_what_is_saved_already_and_says_what_is_left(self):
        row = self.lacking("events", {"statuses": "read"}, 77, status="review")
        self.store.command.github_missing = [[row]]
        code, flat, _err, _pressed, opened = self.walk()
        self.assertEqual((code, opened), (1, [f"{self.SETTINGS}/installations/77"]), flat)
        self.assertIn("It is set on the App and waits for your approval.", flat)
        self.assertNotIn("Save changes", flat)
        self.assertIn("still missing Commit statuses (Read-only)", flat)

    def test_missing_never_guesses_and_never_calls_an_unread_app_complete(self):
        good = {"kind": "events", "app": {"name": "Example Co events", "slug": "example-co-events"}, "status": "already"}
        foreign = dict(self.lacking("agents", {"actions_variables": "write"}, 88), update_url="https://github.com/organizations/someone-else/settings/apps/example-co-agents/permissions")
        for row, words in (({"kind": "agents", "status": "unknown", "why": "not_read"}, "your lab hasn't read it yet"),
                           ({"kind": "agents", "status": "unknown", "why": "unknown"}, "couldn't ask GitHub just now"),
                           (self.lacking("agents", {"something_new": "write"}, 88), "isn't one this bromigos knows"), (foreign, "isn't one this bromigos knows")):
            self.store.command.github_missing = [[good, row]]
            code, flat, _err, _pressed, opened = self.walk()
            self.assertEqual((code, opened), (G.UNREACHABLE, []), flat)
            self.assertIn(words, flat)
            self.assertNotIn("Every permission is there", flat)

    def test_missing_without_a_terminal_prints_every_step_and_opens_nothing(self):
        self.store.command.github_missing = [[self.lacking("events", {"statuses": "read"}, 77), self.lacking("agents", {"actions_variables": "write"}, 88)]]
        code, flat, err, pressed, opened = self.walk(tty=False)
        self.assertEqual((code, err, pressed, opened), (G.OK, "", [], []), flat)
        self.assertEqual(flat.count("https://github.com/"), 4)
        self.assertIn("run this again: it says what is still missing", flat)

    def test_missing_is_alone_and_an_older_lab_says_so(self):
        for other in ("--events", "--schedule", "--check"):
            self.assertEqual(self.run_connect("github", "--company", "example-co", "--missing", other, fetch_page=False)[0], G.BAD, other)
        code, out, err = self.run_connect("github", "--company", "example-co", "--missing", fetch_page=False)
        self.assertEqual((code, out), (G.DENIED, ""))
        self.assertIn("it is older than this bromigos", err)

    def test_an_events_app_that_still_sends_every_ci_job_is_asked_to_untick_them(self):
        """agents #1378: an events App made with check_run and workflow_run is asked to drop them
        (one delivery per CI job and step, more than the relay's free plan answers). Its permissions
        page; untick, save; no approval follows."""
        self.store.command.github_events_mode = "drops"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("https://github.com/organizations/example-org/settings/apps/example-co-lab-events/permissions", out)
        self.assertIn("still sends GitHub's events for every CI job and step", flat)
        self.assertIn("1. On that page, under Subscribe to events, untick Check run and Workflow run. Leave everything else as it is, "
                      "and press Save changes.", flat)
        self.assertIn("GitHub asks no approval for this", flat)
        self.assertNotIn("Actions to Read and write", flat)
        self.assertNotIn("Review request", flat)
        self.assertIn("The relay answers those two `ignored` until then.", flat)
        self.assertEqual((self.pages, self.store.command.github_flows), ([], {}), "nothing is created")
        # Permissions to add as well: one page, both steps.
        self.store.command.github_events_mode = "update+drops"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        flat = " ".join(out.split())
        self.assertIn("set Actions to Read and write and Variables to Read-only. Under Subscribe to events, untick Check run and "
                      "Workflow run. Leave everything else as it is, and press Save changes.", flat)
        self.assertIn("press Review request, then Accept new permissions", flat)
        self.assertIn("its other events and its other permissions stay as they are", flat)

    def test_an_events_app_whose_installation_hasnt_approved_opens_the_installation(self):
        self.store.command.github_events_mode = "review"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        flat = " ".join(out.split())
        self.assertIn("https://github.com/organizations/example-org/settings/installations/4242", out)
        self.assertIn("its installation on example-org hasn't approved them yet", flat)
        self.assertIn("1. Press Review request, then Accept new permissions.", flat)
        self.assertNotIn("Save changes", flat)

    def test_an_events_app_with_everything_is_already_there(self):
        self.store.command.github_events_mode = "already"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertIn("with every permission it needs: nothing was started", " ".join(out.split()))
        self.assertNotIn("https://github.com", out)

    def test_an_events_app_on_a_persons_own_account(self):
        """The personal space: its GitHub is its owner's own account (`"account": "user"`), so
        GitHub's App pages are the account's settings, not an organisation's."""
        self.store.command.github_account = "user"
        code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        (_address, page), = self.pages
        form = re.search(r'<form id=manifest method=post action="([^"]+)">', page)
        self.assertTrue(html.unescape(form.group(1)).startswith("https://github.com/settings/apps/new?state="), page)
        for mode, url in (("update", "https://github.com/settings/apps/example-co-lab-events/permissions"),
                          ("review", "https://github.com/settings/installations/4242")):
            self.store.command.github_events_mode = mode
            code, out, err = self.run_connect("github", "--company", "example-co", "--events", "--no-browser", fetch_page=False)
            self.assertEqual((code, err), (G.OK, ""), out)
            self.assertIn(url, out)

    def test_an_events_page_of_another_organisation_is_never_opened(self):
        self.store.command.github_events_mode = "foreign"
        with mock.patch.object(CONNECT.B, "launch") as opened:
            code, out, err = self.run_connect("github", "--company", "example-co", "--events", fetch_page=False)
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("without the events App's page on GitHub", err)
        self.assertNotIn("someone-else", out)
        opened.assert_not_called()

    def test_an_events_app_with_another_write_is_said(self):
        line = G.events_permissions_line({"actions": "write", "contents": "write", "variables": "read"})
        self.assertIn("More than it should hold: contents.", line)
        self.assertIn("every other one read", line)

    def test_a_company_the_lab_isnt_set_up_for_and_an_older_receiver(self):
        code, _out, err = self.run_connect("github", "--company", "other-co", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("isn't set up to make a GitHub App for other-co yet", err)
        self.store.command.no_github_route = True
        code, _out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("older than this bromigos", err)

    def test_the_return_address_is_the_stores_own_host(self):
        self.assertEqual(G.return_base("https://Sessions.Example.org/"), "https://sessions.example.org")
        self.assertEqual(G.return_base("https://sessions.example.org:8443/store"), "https://sessions.example.org:8443")
        self.assertEqual(G.return_base(""), "")

    def test_a_receiver_from_before_the_return_address_is_asked_again_without_it(self):
        self.store.command.github_no_base = True
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli"})
        self.assertIn("change the address's host to", " ".join(out.split()), "the way round its address is still said")

    def test_a_wait_past_the_access_tokens_life_goes_on(self):
        """The rule: a connect that takes a person ten minutes doesn't end at four. Access tokens
        last minutes; the one the command started with ends while the person is on GitHub's pages.
        The sign-in is read again before every ask (renewed ahead of its end); a renewal that
        fails for a while, and a lab that misses an answer, are said once and asked again."""
        keyring = {"token": fake.TOKEN}
        renewals = {"failing": 0}
        os.environ.pop("BROMIGOS_TOKEN", None)
        self.store.command.same_person["fresh-token"] = fake.TOKEN
        test = self

        def renew(used=None):
            if renewals["failing"] > 0:
                renewals["failing"] -= 1
                return None                     # the account site didn't answer
            keyring["token"] = "fresh-token"
            return "fresh-token"

        waits = []

        def wait(seconds):
            waits.append(seconds)
            if len(waits) > 200:
                raise AssertionError("the wait didn't end")
            if len(waits) == 1:
                address = re.search(r"http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]+", out.getvalue())
                with urllib.request.urlopen(address.group(0), timeout=5) as answer:
                    test.pages.append((address.group(0), answer.read().decode("utf-8")))
            if len(waits) == 2:
                # GitHub's pages take the person past the token's life: the old token is refused
                # from now on, and the first two renewals fail.
                test.store.accept.discard(fake.TOKEN)
                test.store.accept.add("fresh-token")
                renewals["failing"] = 2
            if len(waits) == 6:
                test.store.down = True          # and the lab misses an answer
            if len(waits) == 7:
                test.store.down = False

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(G, "sleep", wait), \
                mock.patch.object(G, "_default_token", lambda: keyring["token"]), mock.patch.object(G, "_default_refresh", renew):
            code = CONNECT.main(["github", "--company", "example-co", "--no-browser"])
        self.assertEqual(code, G.OK, out.getvalue() + err.getvalue())
        self.assertIn("Example Co lab reader can read 2 repositories", " ".join(out.getvalue().split()))
        said = " ".join(err.getvalue().split())
        self.assertEqual(said.count("didn't renew just now"), 1, said)
        self.assertEqual(said.count("The lab didn't answer just now"), 1, said)
        self.assertEqual(keyring["token"], "fresh-token")
        self.assert_nothing_secret(out.getvalue(), err.getvalue())

    def test_a_wait_ends_only_at_its_hour(self):
        """A sign-in that never renews is said, and the wait still ends only at its deadline."""
        self.store.command.same_person["fresh-token"] = fake.TOKEN
        clock = [1_000_000.0]
        asks = []

        def ask(_store):
            asks.append(clock[0])
            raise G.Denied("the store refused your sign-in. Run `bromigos login` again.", 401, {})

        def wait(seconds):
            clock[0] += seconds

        told = []
        with mock.patch.object(G, "now", lambda: clock[0]), mock.patch.object(G, "sleep", wait):
            with self.assertRaises(G.Denied):
                G.keep_asking(G.Store(self.url), ask, clock[0] + 3600, told.append)
        self.assertGreaterEqual(clock[0] - asks[0], 3590, "it kept asking for the whole hour")
        self.assertEqual(len(told), 1)
        with self.assertRaises(G.NotFound):
            G.keep_asking(G.Store(self.url), lambda s: (_ for _ in ()).throw(G.NotFound("No such connect.", 404, {})),
                          clock[0] + 3600, told.append)

    def test_an_app_made_before_and_installed_is_resumed_never_created(self):
        self.store.command.github_mode = "resumed"
        self.store.command.github_reads = dict(self.store.command.github_reads, selection="all", to_tick=["app", "site", "agents"],
                                               control="agents", control_work=True, control_readable=True)
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        said = " ".join(out.split())
        self.assertIn("was made before, and GitHub says it is installed on example-org: the lab kept its installation", said)
        self.assertNotIn("Create GitHub App", said)
        self.assertEqual(self.pages, [], "no Create page")
        # All repositories: loud, with the exact list to tick and the fix on GitHub.
        self.assertIn("⚠ The App is installed on ALL repositories of example-org", out)
        self.assertIn("Configure, then Only select repositories, and tick exactly: app, site, agents.", said)
        self.assertNotIn("control repository, which isn't one", said, "a control repository its ghosts work in is no warning")

    def test_a_control_repository_that_isnt_a_work_repository_is_warned(self):
        self.store.command.github_reads = dict(self.store.command.github_reads, selection="selected", to_tick=["app", "site"],
                                               control="control", control_work=False, control_readable=True)
        code, out, _err = self.run_connect("github", "--company", "example-co", "--no-browser")
        said = " ".join(out.split())
        self.assertIn("The App can read control, the company's control repository, which isn't one its ghosts work in.", said)
        self.assertIn("untick control.", said)
        self.assertNotIn("ALL repositories", said)

    def test_an_app_made_before_and_not_installed_opens_its_install_page(self):
        self.store.command.github_mode = "install"
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser", fetch_page=False)
        self.assertEqual((code, err), (G.OK, ""), out)
        said = " ".join(out.split())
        self.assertIn("https://github.com/apps/example-co-lab-reader/installations/new?state=", out)
        self.assertIn("2. Now install it: choose Only select repositories", said)
        self.assertIn("change the address's host to", said)
        self.assertIn("Example Co lab reader can read 2 repositories", said)

    def test_a_gone_app_is_replaced_in_the_same_run(self):
        self.store.command.github_mode = "retired"
        code, out, err = self.run_connect("github", "--company", "example-co", "--no-browser")
        self.assertEqual((code, err), (G.OK, ""), out)
        self.assertIn("is gone from GitHub, so the lab retired it and makes a new one now", " ".join(out.split()))
        self.assertIn("1. On GitHub, press Create GitHub App.", out)

    def test_the_labs_own_words_when_it_is_picking_up_or_cannot_ask_github(self):
        self.store.command.github_mode = "picking_up"
        code, out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual((code, out), (G.UNREACHABLE, ""))
        self.assertIn("still picking it up. Nothing was started: run `bromigos connect github --company example-co` again", " ".join(err.split()))
        self.store.command.github_mode = "unchecked"
        code, out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("couldn't check with GitHub", err)
        self.assertNotIn("didn't answer", err)
        # The lab's copy of the App can't be read: its words, and nothing to retry by itself.
        self.store.command.github_mode = "unreadable"
        code, out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual((code, out), (G.DENIED, ""))
        said = " ".join(err.split())
        self.assertIn("can't be read, so nothing was checked with GitHub, retired or started. The lab's operator looks", said)
        self.assertNotIn("didn't answer", said)

    def test_bad_options(self):
        for argv in (("github",), ("github", "--company"), ("github", "--company", "Not A Slug"), ("github", "--company", "example-co", "--frob")):
            self.assertEqual(self.run_connect(*argv, fetch_page=False)[0], G.BAD, argv)
        self.assertEqual(self.store.command.github_starts, [])


if __name__ == "__main__":
    import unittest
    unittest.main()
