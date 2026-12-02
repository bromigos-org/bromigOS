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
        self.golden("connect-github.txt", printed)
        self.assertEqual(self.store.command.github_starts[-1], {"company": "example-co", "check": False, "surface": "cli"})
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

    def test_a_company_the_lab_isnt_set_up_for_and_an_older_receiver(self):
        code, _out, err = self.run_connect("github", "--company", "other-co", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("isn't set up to make a GitHub App for other-co yet", err)
        self.store.command.no_github_route = True
        code, _out, err = self.run_connect("github", "--company", "example-co", fetch_page=False)
        self.assertEqual(code, G.DENIED)
        self.assertIn("older than this bromigos", err)

    def test_bad_options(self):
        for argv in (("github",), ("github", "--company"), ("github", "--company", "Not A Slug"), ("github", "--company", "example-co", "--frob")):
            self.assertEqual(self.run_connect(*argv, fetch_page=False)[0], G.BAD, argv)
        self.assertEqual(self.store.command.github_starts, [])


if __name__ == "__main__":
    import unittest
    unittest.main()
