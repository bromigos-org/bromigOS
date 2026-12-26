"""tools/theme-switcher/render.sh on a bare machine (bromigOS#771): the switcher's offscreen
picture can't wait forever, and the render needs no installed /usr/share/bromigos.

    PYTHONPATH=lib python -m unittest discover -s tests -p test_switcher_render.py
"""
import fcntl
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
SWITCHER = os.path.join(DESKTOP, "bin", "bromigos-theme-switcher")
RENDER = os.path.join(REPO, "tools", "theme-switcher", "render.sh")


class SilentCompositor:
    """A Wayland socket that takes connections and never answers: a compositor that hangs.
    libwayland's first round trip (wl_display_roundtrip, in gdk_display_open) waits for a
    reply on it with no timeout, which is how the switcher blocked before its main loop."""

    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        self.sock.listen(8)
        self.sock.settimeout(0.2)
        self.conns = []
        self.error = None
        self.polls = 0                        # polling timeouts met, none of them an error
        self.stop = False
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self):
        while not self.stop:
            try:
                self.conns.append(self.sock.accept()[0])
            except socket.timeout:            # only the poll for stop; anything else is kept
                self.polls += 1
                continue
            except Exception as e:            # kept for check(): it fails the test that met it
                self.error = e
                return

    def close(self):
        self.stop = True
        self.thread.join(2)
        for c in self.conns:
            c.close()
        self.sock.close()

    def check(self):
        """Raise what the accept loop met, other than its polling timeout. Call after close()."""
        if self.thread.is_alive():
            raise AssertionError("the silent compositor's accept loop didn't stop")
        if self.error is not None:
            raise AssertionError(f"the silent compositor's accept loop failed: {self.error!r}")


class ShotWatchdogTest(unittest.TestCase):
    compositor = SilentCompositor

    def setUp(self):
        # a short path: a Wayland socket's path must fit in 108 bytes
        self.rt = tempfile.mkdtemp(prefix="bts", dir="/tmp")
        os.chmod(self.rt, 0o700)
        self.comp = self.compositor(os.path.join(self.rt, "wl-silent"))

    def tearDown(self):
        self.comp.close()
        shutil.rmtree(self.rt, ignore_errors=True)
        self.comp.check()                       # every test, not only the one that asserts it

    def test_a_compositor_that_never_answers_ends_the_screenshot_with_a_message(self):
        out = os.path.join(self.rt, "switcher.png")
        env = {"PATH": "/usr/bin:/bin", "HOME": self.rt, "XDG_RUNTIME_DIR": self.rt, "LANG": "C.UTF-8",
               "WAYLAND_DISPLAY": "wl-silent", "GDK_BACKEND": "wayland", "NO_AT_BRIDGE": "1",
               "BROMIGOS_PREVIEWS_HOLD": "1", "BROMIGOS_SWITCHER_SHOT_SECONDS": "2"}
        start = time.monotonic()
        try:
            r = subprocess.run(["python3", SWITCHER, "--screenshot", out, "--size", "1366x768"], env=env,
                               capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            self.fail("the switcher's --screenshot still waited a minute on a compositor that never answers")
        self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"FAILED {out}: nothing drawn in 2 s", r.stdout)
        self.assertFalse(os.path.exists(out))
        self.assertIsNone(self.comp.error)
        self.assertTrue(self.comp.conns, "the switcher never connected to the silent compositor")

    def test_the_watchdog_ends_the_process_when_stdout_is_closed(self):
        # stdout a closed pipe: printing the message fails, and the process must still end
        env = {"PATH": "/usr/bin:/bin", "HOME": self.rt, "XDG_RUNTIME_DIR": self.rt, "LANG": "C.UTF-8",
               "WAYLAND_DISPLAY": "wl-silent", "GDK_BACKEND": "wayland", "NO_AT_BRIDGE": "1",
               "BROMIGOS_PREVIEWS_HOLD": "1", "BROMIGOS_SWITCHER_SHOT_SECONDS": "2"}
        r_fd, w_fd = os.pipe()
        os.close(r_fd)
        try:
            p = subprocess.Popen(["python3", SWITCHER, "--screenshot", os.path.join(self.rt, "s.png"),
                                  "--size", "1366x768"], env=env, stdout=w_fd, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL)
        finally:
            os.close(w_fd)
        try:
            rc = p.wait(60)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            self.fail("the watchdog didn't end the switcher once printing its message failed")
        self.assertEqual(rc, 1)
        self.assertTrue(self.comp.conns, "the switcher never connected to the silent compositor")

    def test_the_watchdog_ends_the_process_when_stdout_is_full(self):
        # stdout a pipe already full, its reader open and never reading: a blocking write of
        # the message would wait forever, and the process must still end
        env = {"PATH": "/usr/bin:/bin", "HOME": self.rt, "XDG_RUNTIME_DIR": self.rt, "LANG": "C.UTF-8",
               "WAYLAND_DISPLAY": "wl-silent", "GDK_BACKEND": "wayland", "NO_AT_BRIDGE": "1",
               "BROMIGOS_PREVIEWS_HOLD": "1", "BROMIGOS_SWITCHER_SHOT_SECONDS": "2"}
        r_fd, w_fd = os.pipe()
        try:
            flags = fcntl.fcntl(w_fd, fcntl.F_GETFL)
            fcntl.fcntl(w_fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            filled = 0
            try:
                while True:
                    filled += os.write(w_fd, b"x" * 4096)
            except BlockingIOError:
                pass
            fcntl.fcntl(w_fd, fcntl.F_SETFL, flags)                 # blocking again for the switcher
            self.assertGreater(filled, 0)
            try:
                p = subprocess.Popen(["python3", SWITCHER, "--screenshot", os.path.join(self.rt, "s.png"),
                                      "--size", "1366x768"], env=env, stdout=w_fd, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL)
            finally:
                os.close(w_fd)
            try:
                rc = p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                self.fail("the watchdog didn't end the switcher while its stdout was full")
            self.assertEqual(rc, 1)
            self.assertTrue(self.comp.conns, "the switcher never connected to the silent compositor")
        finally:
            os.close(r_fd)                                          # the reader stayed open until here


class AcceptLoopTest(unittest.TestCase):
    """The silent compositor's accept loop ignores only its own polling timeout: any other
    error it meets fails the watchdog test it happened in, whichever test that is. The
    broken listener is a real one: a closed socket's accept refuses with OSError EBADF
    ("Bad file descriptor"), as the kernel does for any accept on a closed descriptor."""

    def run_one(self, body, compositor=SilentCompositor):
        class One(ShotWatchdogTest):
            def test_one(self):
                body(self)
        One.compositor = compositor
        result = unittest.TestResult()
        One("test_one").run(result)
        return result

    def test_an_accept_error_fails_the_test_that_met_it(self):
        def body(t):
            t.comp.sock.close()                  # the listener breaks under the loop
            t.comp.thread.join(2)
            self.assertFalse(t.comp.thread.is_alive())
        result = self.run_one(body)
        problems = result.failures + result.errors
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("Bad file descriptor", problems[0][1])

    def quiet_body(self, seen):
        def body(t):
            time.sleep(0.7)                      # several 0.2 s polls go by with no connection
            seen.append(t.comp)
        return body

    def test_the_polling_timeout_alone_fails_nothing(self):
        seen = []
        result = self.run_one(self.quiet_body(seen))
        self.assertEqual(result.failures + result.errors, [])
        self.assertEqual(result.testsRun, 1)
        self.assertGreaterEqual(seen[0].polls, 2, "the accept loop met no polling timeout to ignore")
        self.assertIsNone(seen[0].error)

    def test_a_loop_that_keeps_its_timeout_as_an_error_fails_the_same_test(self):
        # the same quiet test with a loop that has no timeout branch (every accept error
        # kept, the polling timeout too) fails in tearDown: the test above can fail
        class KeepsEveryError(SilentCompositor):
            def _accept(self):
                while not self.stop:
                    try:
                        self.conns.append(self.sock.accept()[0])
                    except Exception as e:
                        self.error = e
                        return
        seen = []
        result = self.run_one(self.quiet_body(seen), KeepsEveryError)
        problems = result.failures + result.errors
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("the silent compositor's accept loop failed", problems[0][1])
        self.assertIn("timed out", problems[0][1])
        self.assertEqual(seen[0].polls, 0)


class ShotLimitTest(unittest.TestCase):
    """BROMIGOS_SWITCHER_SHOT_SECONDS is used only when it is above 0 and up to an hour."""

    def setUp(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("bromigos_theme_switcher_wd", SWITCHER)
        spec = importlib.util.spec_from_loader(loader.name, loader)
        self.mod = importlib.util.module_from_spec(spec)
        loader.exec_module(self.mod)
        self.saved = os.environ.get("BROMIGOS_SWITCHER_SHOT_SECONDS")

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("BROMIGOS_SWITCHER_SHOT_SECONDS", None)
        else:
            os.environ["BROMIGOS_SWITCHER_SHOT_SECONDS"] = self.saved

    def limit(self, value):
        os.environ["BROMIGOS_SWITCHER_SHOT_SECONDS"] = value
        return self.mod.shot_limit()

    def test_a_bad_limit_falls_back_to_the_default(self):
        for bad in ("soon", "inf", "-inf", "nan", "0", "-5", "3601", "1e9"):
            with self.subTest(bad):
                self.assertEqual(self.limit(bad), self.mod.SHOT_SECONDS)

    def test_a_good_limit_is_kept(self):
        self.assertEqual(self.limit("2"), 2)
        self.assertEqual(self.limit("0.5"), 0.5)
        self.assertEqual(self.limit("3600"), 3600)

    def test_the_watchdog_takes_the_limit(self):
        os.environ["BROMIGOS_SWITCHER_SHOT_SECONDS"] = "inf"
        t = self.mod.shot_watchdog("/nonexistent.png")
        try:
            self.assertEqual(t.interval, self.mod.SHOT_SECONDS)
            self.assertTrue(t.daemon)
        finally:
            t.cancel()


class ShareFolderTest(unittest.TestCase):
    """render.sh hands `bromigos` a share folder laid out from this checkout. The stand-in
    `bromigos` writes down what it was given and then refuses (exit 3), as a real one without
    themes does ("bromigos theme: unknown theme: wick (themes: )"), so render.sh stops there.
    What the real one reads from the share folder: themes/<name>/ and theme/templates/
    (core/crates/bromigos-core/src/theme.rs:106-111, under BROMIGOS_SHARE_DIR, else
    /usr/share/bromigos)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.seen = os.path.join(self.tmp, "seen")
        self.fake = os.path.join(self.tmp, "bromigos")
        with open(self.fake, "w") as f:
            f.write('#!/bin/sh\n'
                    f'{{ echo "args=$*"; echo "share=$BROMIGOS_SHARE_DIR"\n'
                    '  [ -n "$BROMIGOS_SHARE_DIR" ] && [ -f "$BROMIGOS_SHARE_DIR/themes/wick/theme.toml" ] && echo wick\n'
                    '  [ -n "$BROMIGOS_SHARE_DIR" ] && [ -d "$BROMIGOS_SHARE_DIR/theme/templates" ] && echo templates\n'
                    f'}} >>"{self.seen}"\n'
                    'exit 3\n')
        os.chmod(self.fake, 0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_themes_and_their_templates_come_from_the_checkout(self):
        self.assertTrue(os.path.isfile(os.path.join(REPO, "themes", "wick", "theme.toml")))
        env = dict(os.environ, BROMIGOS=self.fake, TMPDIR=self.tmp)
        env.pop("BROMIGOS_SHARE_DIR", None)
        r = subprocess.run(["bash", RENDER, os.path.join(self.tmp, "out"), "--size", "640x480"], env=env,
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)     # stopped at the refused `theme set`
        with open(self.seen) as f:
            seen = f.read().splitlines()
        self.assertEqual(seen[0], "args=theme set wick --no-reload")
        self.assertTrue(seen[1].startswith("share=") and seen[1] != "share=", seen)
        self.assertNotEqual(seen[1], "share=/usr/share/bromigos")
        self.assertIn("wick", seen)
        self.assertIn("templates", seen)



class RenderLimitTest(unittest.TestCase):
    """render.sh reads BROMIGOS_SWITCHER_SHOT_SECONDS itself (for its own timeout round the
    switcher): an unreadable value is the default, never a shell error before the switcher.

    The stand-in `bromigos` takes `theme set wick --no-reload` only when the share folder
    holds wick, as the real one does (core/crates/bromigos-core/src/theme.rs:106-111; without
    it: "bromigos theme: unknown theme: wick (themes: )", exit 1), and refuses everything
    else (exit 2), writing down what the switcher handed it. So the switcher, in render.sh's
    real headless weston, finds no themes and gives up at once: this checks only that it
    started, and with which limit. It needs weston (the desktop tests' CI installs it)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.seen = os.path.join(self.tmp, "seen")
        self.fake = os.path.join(self.tmp, "bromigos")
        with open(self.fake, "w") as f:
            f.write('#!/bin/sh\n'
                    'if [ "$*" = "theme set wick --no-reload" ]; then\n'
                    '  [ -f "$BROMIGOS_SHARE_DIR/themes/wick/theme.toml" ] && exit 0\n'
                    '  echo "bromigos theme: unknown theme: wick (themes: )" >&2; exit 1\n'
                    'fi\n'
                    f'echo "$* limit=$BROMIGOS_SWITCHER_SHOT_SECONDS" >>"{self.seen}"\n'
                    'exit 2\n')
        os.chmod(self.fake, 0o755)
        self.previews = os.path.join(self.tmp, "previews")
        os.mkdir(self.previews)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def render(self, limit):
        env = dict(os.environ, BROMIGOS=self.fake, TMPDIR=self.tmp, BROMIGOS_SWITCHER_SHOT_SECONDS=limit)
        env.pop("BROMIGOS_SHARE_DIR", None)
        return subprocess.run(["bash", RENDER, os.path.join(self.tmp, "out"), "--size", "640x480",
                               "--previews", self.previews], env=env, capture_output=True, text=True,
                              timeout=120, stdin=subprocess.DEVNULL)

    def test_an_unreadable_limit_is_the_default_and_the_switcher_still_runs(self):
        for bad in ("soon", "1e3", "0", "99999"):
            with self.subTest(bad):
                if os.path.exists(self.seen):
                    os.remove(self.seen)
                r = self.render(bad)
                out = r.stdout + r.stderr
                self.assertNotIn("unbound variable", out)
                self.assertNotIn("syntax error", out)
                self.assertIn(f"BROMIGOS_SWITCHER_SHOT_SECONDS={bad} isn't 1 to 3600 seconds; 120 instead", out)
                self.assertIn("FAILED 640x480", out)        # the switcher ran, and found no themes
                with open(self.seen) as f:
                    self.assertIn("theme list --json limit=120", f.read())

    def test_a_good_limit_reaches_the_switcher(self):
        r = self.render("45")
        self.assertNotIn("isn't 1 to 3600 seconds", r.stdout + r.stderr)
        with open(self.seen) as f:
            self.assertIn("theme list --json limit=45", f.read())


class PreviewPiecesTest(unittest.TestCase):
    """A preview drawn without its bar, panels or terminal says why (#771: on a bare Ubuntu,
    every preview came out without a bar, with only "bar: the bar failed" in its notes).

    The bar is waybar's widget tree in GTK 3, which needs PyGObject's cairo support. Ubuntu
    ships that apart (python3-gi-cairo); without it the bar's child printed "TypeError:
    Couldn't find foreign struct converter for 'cairo.Context'", waited 15 seconds and said
    "the bar never laid out", every theme. The stand-in for a machine without it is a `cairo`
    module that fails to import: the real `gi.require_foreign("cairo")` then refuses, as it
    does when pycairo is missing ('PyCapsule_Import could not import module "cairo"')."""

    def setUp(self):
        import sys
        if os.path.join(DESKTOP, "lib") not in sys.path:
            sys.path.insert(0, os.path.join(DESKTOP, "lib"))
        import bromigos_previews
        self.PV = bromigos_previews
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "render.log")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_bar_says_which_package_it_misses_and_does_not_wait(self):
        # the bar's child as bar() runs it: a theme's folder (its waybar.css) and a real
        # headless weston (the desktop tests' CI installs it), PyGObject without cairo
        stub = os.path.join(self.tmp, "stub", "cairo")
        os.makedirs(stub)
        with open(os.path.join(stub, "__init__.py"), "w") as f:
            f.write('raise ImportError("no pycairo here")\n')
        cur = os.path.join(self.tmp, "current")
        os.makedirs(cur)
        with open(os.path.join(cur, "waybar.css"), "w") as f:
            f.write("window#waybar { background-color: #101418; }\n")
        rt = tempfile.mkdtemp(prefix="bts", dir="/tmp")             # a Wayland socket's path: 108 bytes
        os.chmod(rt, 0o700)
        weston = subprocess.Popen(["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk",
                                   "--width=1920", "--height=200", "--socket=wl-bar", "--no-config",
                                   "--idle-time=0"], env={"PATH": "/usr/bin:/bin", "HOME": rt, "XDG_RUNTIME_DIR": rt},
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if os.path.exists(os.path.join(rt, "wl-bar")):
                    break
                time.sleep(0.05)
            self.assertTrue(os.path.exists(os.path.join(rt, "wl-bar")), "weston didn't start")
            env = {"PATH": "/usr/bin:/bin", "HOME": self.tmp, "LANG": "C.UTF-8", "NO_AT_BRIDGE": "1",
                   "PYTHONPATH": os.path.dirname(stub), "XDG_RUNTIME_DIR": rt,
                   "WAYLAND_DISPLAY": "wl-bar", "GDK_BACKEND": "wayland",
                   "PV_WAYBAR": os.path.join(DESKTOP, "waybar")}
            start = time.monotonic()
            r = subprocess.run(["python3", os.path.join(DESKTOP, "lib", "bromigos_previews.py"), "--child", "bar",
                                cur, os.path.join(self.tmp, "bar.png"), "1920"],
                               env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        finally:
            weston.terminate()
            weston.wait(10)
            shutil.rmtree(rt, ignore_errors=True)
        self.assertLess(time.monotonic() - start, 10, "the bar's child waited instead of saying what it misses")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        last = r.stderr.strip().splitlines()[-1]
        # GTK 3 itself where it's missing (the desktop tests' CI), else its cairo support
        self.assertIn(last, ("the bar needs GTK 3 for Python (Arch: gtk3; Debian, Ubuntu: gir1.2-gtk-3.0)",
                             "the bar needs PyGObject's cairo support (Arch: python-cairo; Debian, Ubuntu: "
                             "python3-gi-cairo)"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "bar.png")))

    def test_a_failed_piece_carries_its_childs_last_line(self):
        box = self.PV.Box(os.path.join(self.tmp, "box"), "wick")
        r = box.run(["python3", "-c", "import sys; print('working'); sys.exit(\"No module named 'psutil'\")"],
                    30, self.log)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.why, "No module named 'psutil'")
        self.assertEqual(str(self.PV.failed("the panels failed", r)), "the panels failed: No module named 'psutil'")
        quiet = box.run(["true"], 30, self.log)
        self.assertEqual(quiet.why, "")                    # nothing written: only what it was
        self.assertEqual(str(self.PV.failed("the bar failed", quiet)), "the bar failed")

    def test_the_bar_piece_note_names_the_bar_childs_error(self):
        # the real bar() and its real child, in a compositor that isn't there: whatever it
        # stops on (no GTK 3, no display), the note says it, not only "the bar failed"
        class NoCompositor:
            socket = os.path.join(self.tmp, "wl-none")
        box = self.PV.Box(os.path.join(self.tmp, "box"), "wick")
        with self.assertRaises(RuntimeError) as cm:
            self.PV.bar(box, NoCompositor(), self.log, None)
        msg = str(cm.exception)
        self.assertTrue(msg.startswith("the bar failed: "), msg)
        why = msg[len("the bar failed: "):]
        with open(self.log) as f:
            self.assertIn(why, f.read())


if __name__ == "__main__":
    unittest.main()
