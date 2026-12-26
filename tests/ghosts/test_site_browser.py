"""The browser's part of `bromigos connect site` (lib/bromigos_site_connect.py) against a real Chromium and a website on this
computer: with no window, and with one on a display of the test's own (Xvfb, else weston with no output), never the
person's. In a file of its own, which loads that one module: CI runs it in a job on a machine (tools/ci/forge_checks.py),
and only when one of these files changes. The command and a stand-in browser: test_connect_site.py.

BROMIGOS_NEED_BROWSER=1 (the CI job "Website sign-in in a real browser"): a missing browser or
display fails these tests rather than skipping them.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_site_browser.py
"""
import http.server
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import bromigos_site_connect as SC  # noqa: E402

VALUE = "s3cret-cookie-value"
COOKIE = {"name": "sid", "value": VALUE, "domain": ".example.net", "path": "/", "expires": -1}
HOSTS = ["forum.example.net", "cdn.example.net"]


class OwnFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="site-")
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = pathlib.Path(self.tmp.name) / "run"
        self.run_dir.mkdir(mode=0o700)
        self.note = pathlib.Path(self.tmp.name) / "note.json"
        patch = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.run_dir)})
        patch.start()
        self.addCleanup(patch.stop)


NEED = os.environ.get("BROMIGOS_NEED_BROWSER") == "1"


@unittest.skipUnless(SC.find_browser() or NEED, "no Chromium, or a browser built on it, on this computer")
class RealBrowser(OwnFolder):
    """A real browser, and a website of this test's on 127.0.0.1: every name the browser looks up leads there. It never
    sees the person's display: with no window, or with one on a display this test starts."""

    def setUp(self):
        self.assertTrue(SC.find_browser(), "BROMIGOS_NEED_BROWSER=1 and there is no browser here: install one")
        super().setUp()
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET")}
        # nor the person's settings: a home of its own, and no session bus
        home = pathlib.Path(self.tmp.name) / "home"
        home.mkdir()
        env = {k: v for k, v in env.items() if not k.startswith("XDG_") or k == "XDG_RUNTIME_DIR"}
        patch = mock.patch.dict(os.environ, dict(env, HOME=str(home), DBUS_SESSION_BUS_ADDRESS="disabled:"), clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        seen = self.seen = threading.Event()

        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                self.send_response(200)
                for cookie in (f"sid={VALUE}; Domain=example.net; Path=/; HttpOnly", "kept=yes; Max-Age=864000", "gone=x; Max-Age=0"):
                    self.send_header("Set-Cookie", cookie)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<title>Forum</title>signed in")
                if self.headers.get("Host") == "forum.example.net":      # not the browser's own errands, which end up here too
                    seen.set()

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        server.handle_error = lambda *a: None       # the browser's errands in https; a trace would land in the tests' own lines
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.more = (f"--host-resolver-rules=MAP * 127.0.0.1:{server.server_port}", "--disable-gpu",
                     # only here: the site of this test has no certificate (the command opens https alone)
                     "--disable-features=HttpsUpgrades,HttpsFirstBalancedMode,HttpsFirstBalancedModeAutoEnable")

    def person(self):
        # as long as the command lets a browser start (SC.START_S), and then some to open the page: a runner's first
        # start of the day can take most of a minute (2026-12-17, bromigOS#646's run)
        self.assertTrue(self.seen.wait(SC.START_S + 30), "the browser opened the site")
        time.sleep(1)

    def sign_in(self, *more, wait=None):
        return SC.signed_in(SC.find_browser(), "http://forum.example.net/", HOSTS, wait or self.person, more=(*self.more, *more))

    def assert_deleted(self):
        """The run's folders are gone. A browser with a window makes an (empty) settings marker, dconf/user, beside them."""
        self.assertLessEqual({p.name for p in self.run_dir.iterdir()}, {"dconf"}, "the profile is deleted")
        self.assertEqual([p for p in self.run_dir.rglob("*") if p.is_file() and p.read_bytes().strip(b"\0")], [], "and nothing is kept in what is left")
        self.assertEqual([n for n in os.listdir("/tmp") if n.startswith(f"{SC.PREFIX}{os.getpid()}-")], [], "nor in /tmp")

    def holds(self, kept):
        self.assertEqual(sorted((c["name"], c["value"], c["domain"]) for c in kept), [("kept", "yes", "forum.example.net"), ("sid", VALUE, ".example.net")])
        self.assertAlmostEqual(next(c["expires"] for c in kept if c["name"] == "kept"), time.time() + 864000, delta=60)
        self.assert_deleted()

    def deep(self):
        self.run_dir = self.run_dir / ("a-long-folder-name-" * 4)
        self.run_dir.mkdir(mode=0o700)
        os.environ["XDG_RUNTIME_DIR"] = str(self.run_dir)

    def test_a_real_sign_in_on_a_local_site(self):
        self.holds(self.sign_in("--headless=new")[0])

    def test_a_real_sign_in_from_a_folder_too_deep_for_its_socket(self):
        self.deep()
        self.holds(self.sign_in("--headless=new")[0])

    def test_a_real_browser_that_stops_by_itself_says_why(self):
        # What happened until 2026-12-17: the browser in a folder too deep, and the person told they closed it.
        self.deep()
        waited = []
        with mock.patch.object(SC, "SOCKET_ROOM", -10000), self.assertRaises(SC.Problem) as e:
            self.sign_in("--headless=new", wait=lambda: waited.append(1))
        self.assertIn("stopped by itself as it started", e.exception.words)
        self.assertIn("Socket path too long", e.exception.words)
        self.assertNotIn("leave its window open", e.exception.words)
        self.assertEqual((waited, list(self.run_dir.iterdir())), ([], []))

    def display(self):
        """A display of this test's own, with nobody looking: the flag that puts the browser on it."""
        own = tempfile.mkdtemp(prefix="site-display-", dir="/tmp")
        self.addCleanup(shutil.rmtree, own, True)
        if shutil.which("Xvfb"):
            # :90 up, never a number a desktop uses; Xvfb ends at once on one that is taken
            for wanted in range(90, 100):
                read, write = os.pipe()
                server = subprocess.Popen(["Xvfb", f":{wanted}", "-displayfd", str(write), "-screen", "0", "1280x900x24", "-nolisten", "tcp",
                                           "-extension", "GLX"], pass_fds=(write,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                os.close(write)
                with os.fdopen(read) as f:
                    number = f.readline().strip()
                if number:
                    break
                server.wait(10)
            self.assertEqual(number, str(wanted), "Xvfb started")
            os.environ["DISPLAY"], flag = f":{number}", "--ozone-platform=x11"
        elif shutil.which("weston"):
            server = subprocess.Popen(["weston", "--backend=headless", "--no-config", "--idle-time=0", "--socket=site"], env=dict(os.environ, XDG_RUNTIME_DIR=own),
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if os.path.exists(f"{own}/site"):
                    break
                time.sleep(0.1)
            self.assertTrue(os.path.exists(f"{own}/site"), "weston started")
            os.environ["WAYLAND_DISPLAY"], flag = f"{own}/site", "--ozone-platform=wayland"
        else:
            self.assertFalse(NEED, "BROMIGOS_NEED_BROWSER=1 and there is no Xvfb here: install it")
            self.skipTest("no Xvfb or weston here for a display of the test's own")
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.terminate)
        return flag

    def windowed(self, then):
        """Sign in with a window, and `then(browser)` when the site is open in it."""
        flag, made, started = self.display(), [], SC.Browser.started

        def keep(browser):
            made.append(browser)
            started(browser)

        def person():
            self.person()
            for _ in range(150):                    # the site answered; its page may not have its title yet
                page = next(t for t in made[0].call("Target.getTargets")["targetInfos"] if t["type"] == "page")
                if page["title"] == "Forum":         # while it loads, a page's title is its host
                    break
                time.sleep(0.1)
            self.assertEqual((page["title"], page["url"]), ("Forum", "http://forum.example.net/"))
            then(made[0], page)
        with mock.patch.object(SC.Browser, "started", keep):
            return self.sign_in(flag, wait=person)

    def test_a_real_sign_in_in_a_window(self):
        self.holds(self.windowed(lambda browser, page: None)[0])

    def test_a_window_the_person_closes_is_said_to_be_closed(self):
        with self.assertRaises(SC.Problem) as e:
            self.windowed(lambda browser, page: browser.call("Target.closeTarget", targetId=page["targetId"]) and time.sleep(2))
        self.assertIn("leave its window open", e.exception.words)
        self.assertNotIn("by itself", e.exception.words)
        self.assert_deleted()


if __name__ == "__main__":
    unittest.main()
