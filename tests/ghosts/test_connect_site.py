"""`bromigos connect site`: the agents' account's sign-in to one website, from a fresh browser
profile to the lab's receiver. The command against the stand-in lab (fake_command.py); the browser's
part (lib/bromigos_site_connect.py) against a stand-in browser on the same pipe, and, where a
Chromium is installed, against a real one and a website on this computer: with no window, and with
one on a display of the test's own (Xvfb, else weston with no output), never the person's.

BROMIGOS_NEED_BROWSER=1 (the CI job "Website sign-in in a real browser"): a missing browser or
display fails these tests rather than skipping them.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_site.py
"""
import contextlib
import http.server
import io
import json
import os
import pathlib
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest import mock

from test_connect import CONNECT
from test_connect_tools import Pipe, Tty
from test_ghosts import Base, G, REPO
import bromigos_site_connect as SC

VALUE = "s3cret-cookie-value"
COOKIE = {"name": "sid", "value": VALUE, "domain": ".example.net", "path": "/", "expires": -1}
HOSTS = ["forum.example.net", "cdn.example.net"]
ASK = ("site", "--company", "example-co", "--site", "forum", "--account", "agent@example.com")


class Command(Base):
    def run_site(self, *argv, stdin=None, answers=("", "y"), read=None):
        out, err, self.asked, left = io.StringIO(), io.StringIO(), [], list(answers)

        def answer(prompt=""):
            self.asked.append(prompt)
            return left.pop(0)

        def stand_in(program, url, hosts, wait):
            self.opened = (program, url, hosts)
            wait()
            return [dict(COOKIE)], 3, 0
        self.opened = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin or Tty("")), \
                mock.patch("builtins.input", answer):
            code = CONNECT.site(list(argv)[1:], read=read or stand_in, browser="/usr/bin/a-browser")
        return code, " ".join(out.getvalue().split()), " ".join(err.getvalue().split())

    def test_signs_in_shows_what_it_took_and_stores_it(self):
        code, out, err = self.run_site(*ASK)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.opened, ("/usr/bin/a-browser", "https://forum.example.net/", HOSTS))
        self.assertEqual(self.store.command.sites["forum"], {"account": "agent@example.com", "cookies": [COOKIE]})
        self.assertIn("Site: forum (forum.example.net, cdn.example.net) Account: agent@example.com Cookies: 1 of the site's (3 of other sites left behind)", out)
        self.assertIn("not as yourself", out)
        self.assertIn("Was that agent@example.com, and not you?", self.asked[1])
        self.assertNotIn(VALUE, out + err + "".join(self.asked))
        self.assertEqual([("check" in b, "cookies" in b) for _a, b in self.store.command.site_calls], [(True, False), (False, True)])
        self.assertFalse(any("owner" in b for _a, b in self.store.command.site_calls))

    def test_a_no_stores_nothing(self):
        for answers in (("", ""), ("", "n")):
            code, _out, err = self.run_site(*ASK, answers=answers)
            self.assertEqual((code, self.store.command.sites), (G.DENIED, {}))
            self.assertIn("nothing was stored", err)

    def test_another_address_is_refused_before_a_browser_opens(self):
        code, _out, err = self.run_site(*ASK[:-1], "nick@example.com")
        self.assertEqual((code, self.opened, self.store.command.sites), (G.DENIED, None, {}))
        self.assertIn("isn't one of this business's agents' accounts", err)
        code, _out, err = self.run_site(*ASK, "--owner", "agent")
        self.assertEqual((code, self.opened), (G.BAD, None))

    def test_what_the_lab_refuses_comes_before_a_browser(self):
        self.store.command.site_refuses = (409, "vault_policy", "The lab's receiver may not write it in Vault yet.")
        code, _out, err = self.run_site(*ASK)
        self.assertEqual((code, self.opened), (G.Conflict("").code, None))
        self.assertIn("may not write it in Vault yet", err)
        self.store.command.no_site_route = True
        code, _out, err = self.run_site(*ASK)
        self.assertEqual((code, self.opened), (G.DENIED, None))
        self.assertIn("doesn't take websites' sign-ins yet", err)

    def test_check_opens_and_stores_nothing(self):
        code, out, err = self.run_site(*ASK, "--check", stdin=Pipe(""))
        self.assertEqual((code, err, self.opened, self.store.command.sites), (0, "", None, {}))
        self.assertIn("Site: forum (forum.example.net, cdn.example.net) Account: agent@example.com", out)
        self.assertIn("Nothing was written", out)

    def test_remove(self):
        self.store.command.sites["forum"] = {}
        code, out, _err = self.run_site("site", "--company", "example-co", "--site", "forum", "--remove", stdin=Pipe(""))
        self.assertEqual((code, self.store.command.sites, self.opened), (0, {}, None))
        self.assertIn("Removed the sign-in to forum", out)
        self.assertEqual(self.run_site(*ASK, "--remove")[0], G.BAD)

    def test_bad_options_and_no_terminal(self):
        for argv in (ASK[:-2], ASK[:3], (*ASK[:4], "Forum", *ASK[5:]), (*ASK[:-1], "agent"), (*ASK, "--cookies", "x")):
            self.assertEqual(self.run_site(*argv)[0], G.BAD, argv)
        code, _out, err = self.run_site(*ASK, stdin=Pipe("y\ny\n"))
        self.assertEqual((code, self.opened), (G.BAD, None))
        self.assertIn("needs you at a terminal", err)

    def test_a_site_left_signed_out(self):
        code, _out, err = self.run_site(*ASK, read=lambda *a: ([], 2, 0))
        self.assertEqual((code, self.store.command.sites), (G.DENIED, {}))
        self.assertIn("it isn't signed in", err)


class Cookies(unittest.TestCase):
    def test_only_the_sites_own(self):
        now = 1_800_000_000
        found = [dict(COOKIE, size=9, httpOnly=True, secure=True, session=True), dict(COOKIE, name="own", domain="cdn.example.net", expires=now + 5.5),
                 dict(COOKIE, domain=".other.example"), dict(COOKIE, domain="example.net"), dict(COOKIE, domain="www.example.net"),
                 dict(COOKIE, domain=".xample.net"), dict(COOKIE, name="old", expires=now - 1), dict(COOKIE, name="odd", value='a"b'),
                 dict(COOKIE, name="framed", partitionKey={"topLevelSite": "https://shop.example", "hasCrossSiteAncestor": True}),
                 dict(COOKIE, name="top", partitionKey={"topLevelSite": "https://example.net", "hasCrossSiteAncestor": False})]
        kept, others, unfit = SC.own_cookies(found, HOSTS, now)
        self.assertEqual([c["name"] for c in kept], ["sid", "own", "top"])
        self.assertEqual((others, unfit), (5, 1))
        self.assertEqual([set(c) for c in kept], [{"name", "value", "domain", "path", "expires"}] * 3)

    def test_how_long_it_lasts(self):
        day = 86400
        at = time.mktime((2027, 1, 3, 12, 0, 0, 0, 0, -1))
        self.assertIn("the cookies don't say", SC.lasts([COOKIE]))
        self.assertIn("its cookies end on 3 January 2027. The site can end", SC.lasts([dict(COOKIE, expires=int(at))]))
        self.assertIn("the first of its cookies ends on 3 January 2027, the last on 5 January 2027, and 1 has no date",
                      SC.lasts([COOKIE, dict(COOKIE, expires=int(at)), dict(COOKIE, expires=int(at + 2 * day))]))


# A browser's half of the pipe: commands on 3, answers on 4, NUL after each. It notes how it was started.
STAND_IN = '''#!{python}
import json, os, sys
note = {note!r}
profile = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--user-data-dir="))
open(os.path.join(profile, "Cookies"), "w").write("kept on disk by the browser")
json.dump({{"argv": sys.argv, "pid": os.getpid(), "profile": profile, "mode": os.stat(os.path.dirname(profile)).st_mode & 0o777,
           "tmp": os.environ["TMPDIR"], "tmp_mode": os.stat(os.environ["TMPDIR"]).st_mode & 0o777}}, open(note + ".part", "w"))
os.rename(note + ".part", note)
def dies():
    sys.stderr.write("[1:1:1216/203001.208402:ERROR:a/b.cc:1] not this\\n[1:1:1216/203001.208402:FATAL:a/b.cc:315] It \\x1b[31mbroke.\\n")
    sys.stderr.flush()
    import resource, signal
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.kill(os.getpid(), signal.SIGABRT)
if {mode!r} == "dies":
    dies()
if {mode!r} == "ends at once":
    sys.exit(0)
if {mode!r} == "silent":
    import time
    time.sleep(30)
held = b""
while True:
    data = os.read(3, 65536)
    if not data:
        break
    held += data
    while b"\\0" in held:
        raw, held = held.split(b"\\0", 1)
        asked = json.loads(raw)
        if asked["method"] == "Browser.close" and {mode!r} == "stays":
            continue
        cookies = [{cookie!r}, dict({cookie!r}, name="else", domain=".tracker.example")]
        os.write(4, json.dumps({{"method": "Target.created", "params": {{}}}}).encode() + b"\\0")
        os.write(4, json.dumps({{"id": asked["id"], "result": {{"cookies": cookies}}}}).encode() + b"\\0")
        if {mode!r} == "dies later":
            dies()
        if asked["method"] == "Browser.close" or {mode!r} == "closes":
            sys.exit(0)
while {mode!r} == "stays":
    import time
    time.sleep(1)
'''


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


class Profile(OwnFolder):
    def browser(self, mode="closes when asked"):
        path = pathlib.Path(self.tmp.name) / "a-browser"
        path.write_text(STAND_IN.format(python=sys.executable, note=str(self.note), mode=mode, cookie=COOKIE))
        path.chmod(0o755)
        return str(path)

    def started(self):
        for _ in range(200):
            if self.note.exists():
                return json.loads(self.note.read_text())
            time.sleep(0.05)
        self.fail("the stand-in browser never started")

    def gone(self, pid):
        for _ in range(100):
            try:
                state = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
            except (FileNotFoundError, ProcessLookupError):
                return True
            if state == "Z":
                return True
            time.sleep(0.05)
        return False

    def short_ones(self):
        return [n for n in os.listdir("/tmp") if n.startswith(f"{SC.PREFIX}{os.getpid()}-")]

    def assert_left_nothing(self, how):
        self.assertEqual(list(self.run_dir.iterdir()), [], "the profile is deleted")
        self.assertEqual(self.short_ones(), [], "and the short folder, where there was one")
        self.assertTrue(self.gone(how["pid"]), "and the browser is closed")

    def test_a_fresh_profile_read_over_the_pipe_then_deleted(self):
        kept, others, _unfit = SC.signed_in(self.browser(), "https://forum.example.net/", HOSTS, self.started)
        self.assertEqual((kept, others), ([COOKIE], 1))
        how = self.started()
        self.assertTrue(how["profile"].startswith(f"{self.run_dir}/bromigos-site-"), "in memory, never the person's own profile")
        self.assertEqual(how["mode"], stat.S_IRWXU)
        self.assertIn("--remote-debugging-pipe", how["argv"])
        self.assertFalse([a for a in how["argv"] if a.startswith("--remote-debugging-port")], "no port another program could ask on")
        self.assertNotIn(VALUE, " ".join(how["argv"]))
        self.assert_left_nothing(how)

    def test_an_error_and_a_browser_that_wont_close(self):
        def fails():
            self.started()
            raise RuntimeError("something else broke")
        with mock.patch.object(SC, "CLOSE_S", 0.3), self.assertRaises(RuntimeError):
            SC.signed_in(self.browser("stays"), "https://forum.example.net/", HOSTS, fails)
        self.assert_left_nothing(self.started())

    def test_a_window_closed_too_early(self):
        def closed():
            self.assertTrue(self.gone(self.started()["pid"]))
        with self.assertRaises(SC.Problem) as e:
            SC.signed_in(self.browser("closes"), "https://forum.example.net/", HOSTS, closed)
        self.assertIn("leave its window open", e.exception.words)
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def told(self, mode, wait=None):
        waited = []
        with self.assertRaises(SC.Problem) as e:
            SC.signed_in(self.browser(mode), "https://forum.example.net/", HOSTS, wait or (lambda: waited.append(1)))
        self.assert_left_nothing(self.started())
        return e.exception.words, waited

    def test_a_browser_that_stops_by_itself_is_never_the_persons_doing(self):
        words, waited = self.told("dies")
        self.assertEqual(words, "the browser stopped by itself as it started (SIGABRT). It said: It [31mbroke. You closed nothing.")
        self.assertEqual(waited, [], "nobody is asked to sign in to a browser that isn't there")
        self.note.unlink()
        words, waited = self.told("ends at once")
        self.assertEqual(words, "the browser stopped by itself as it started (exit status 0). It gave no reason. You closed nothing.")
        self.assertEqual(waited, [])
        self.note.unlink()
        words, _ = self.told("dies later", lambda: self.assertTrue(self.gone(self.started()["pid"])))
        self.assertIn("stopped by itself before its sign-in could be read (SIGABRT). It said: It", words)
        self.assertNotIn("leave its window open", words)

    def test_a_browser_that_never_answers_is_said_to_and_closed(self):
        waited = []
        with mock.patch.object(SC, "START_S", 1), mock.patch.object(SC, "CLOSE_S", 0.3), self.assertRaises(SC.Problem) as e:
            SC.signed_in(self.browser("silent"), "https://forum.example.net/", HOSTS, lambda: waited.append(1))
        self.assertEqual(e.exception.words, "the browser didn't answer in 1 s")
        self.assertEqual(waited, [])
        self.assert_left_nothing(self.started())

    def deep(self):
        """A run folder too deep for a browser's socket, as under a long TMPDIR."""
        self.run_dir = self.run_dir / ("a-long-folder-name-" * 4)
        self.run_dir.mkdir(mode=0o700)
        os.environ["XDG_RUNTIME_DIR"] = str(self.run_dir)

    def fits(self, temporary):
        return len(f"{temporary}/org.chromium.Chromium.XXXXXX/SingletonSocket") <= 107

    def test_the_browsers_temporary_folder_is_its_own_short_one_where_the_runs_is_too_deep(self):
        self.deep()
        SC.signed_in(self.browser(), "https://forum.example.net/", HOSTS, self.started)
        how = self.started()
        self.assertFalse(self.fits(pathlib.Path(how["profile"]).parent / "t"), "the folder was too deep")
        self.assertTrue(self.fits(how["tmp"]), how["tmp"])
        self.assertTrue(how["tmp"].startswith(f"/tmp/{SC.PREFIX}"))
        self.assertEqual(how["tmp_mode"], stat.S_IRWXU)
        self.assertTrue(how["profile"].startswith(f"{self.run_dir}/"), "the profile, which holds the sign-in, stays where it was")
        self.assert_left_nothing(how)

    def test_it_stays_inside_the_runs_folder_where_it_fits(self):
        for base in ("/run/user/1000", "/run/user/4294967294", "/tmp"):
            self.assertLessEqual(len(f"{base}/{SC.PREFIX}4194304-abcdefgh/t") + SC.SOCKET_ROOM, SC.SOCKET_PATH, base)
        short = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        short.chmod(0o700)
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(short)}):
            SC.signed_in(self.browser(), "https://forum.example.net/", HOSTS, self.started)
        how = self.started()
        self.assertEqual(pathlib.Path(how["tmp"]).parent, pathlib.Path(how["profile"]).parent)
        self.assertEqual(list(short.iterdir()), [])

    def test_a_short_folder_others_could_change_is_refused_before_a_browser_starts(self):
        self.deep()
        loose = pathlib.Path(self.tmp.name) / "loose"
        loose.mkdir()
        loose.chmod(0o777)
        with mock.patch.object(SC, "SHORT", str(loose)), self.assertRaises(SC.Problem) as e:
            SC.signed_in(self.browser(), "https://forum.example.net/", HOSTS, self.started)
        self.assertIn(f"{loose.resolve()} can be written by others", e.exception.words)
        self.assertFalse(self.note.exists(), "no browser was started")
        self.assertEqual((list(loose.iterdir()), list(self.run_dir.iterdir())), ([], []))

    def test_a_browser_that_wont_start(self):
        with self.assertRaises(SC.Problem):
            SC.signed_in("/nonexistent/browser", "https://forum.example.net/", HOSTS, lambda: None)
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_ctrl_c_and_a_closed_terminal_delete_it_too(self):
        program = textwrap.dedent(f'''
            import sys, time
            sys.path.insert(0, {str(REPO / "lib")!r})
            import bromigos_site_connect as SC
            SC.signed_in({self.browser()!r}, "https://forum.example.net/", {HOSTS!r}, lambda: time.sleep(60))
        ''')
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number.name):
                self.note.unlink(missing_ok=True)
                child = subprocess.Popen([sys.executable, "-c", program], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                how = self.started()
                self.assertEqual(len(list(self.run_dir.iterdir())), 1)
                child.send_signal(number)
                self.assertNotEqual(child.wait(20), 0)
                self.assert_left_nothing(how)

    def test_a_killed_runs_profile_is_swept_by_the_next(self):
        dead = subprocess.Popen([sys.executable, "-c", ""])
        dead.wait()
        (self.run_dir / f"bromigos-site-{dead.pid}-abc" / "profile").mkdir(parents=True)
        (self.run_dir / f"bromigos-site-{os.getpid()}-abc").mkdir()
        (self.run_dir / "something-else").mkdir()
        short = pathlib.Path(self.tmp.name) / "short"
        (short / f"bromigos-site-{dead.pid}-def").mkdir(parents=True)
        with mock.patch.object(SC, "SHORT", str(short)):
            SC.sweep()
        self.assertEqual(sorted(p.name for p in self.run_dir.iterdir()), [f"bromigos-site-{os.getpid()}-abc", "something-else"])
        self.assertEqual(list(short.iterdir()), [], "and its short folder")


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
