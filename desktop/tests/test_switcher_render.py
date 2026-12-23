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
        self.stop = False
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self):
        while not self.stop:
            try:
                self.conns.append(self.sock.accept()[0])
            except socket.timeout:            # only the poll for stop; anything else is kept
                continue
            except OSError as e:
                self.error = e
                return

    def close(self):
        self.stop = True
        self.thread.join(2)
        for c in self.conns:
            c.close()
        self.sock.close()


class ShotWatchdogTest(unittest.TestCase):
    def setUp(self):
        # a short path: a Wayland socket's path must fit in 108 bytes
        self.rt = tempfile.mkdtemp(prefix="bts", dir="/tmp")
        os.chmod(self.rt, 0o700)
        self.comp = SilentCompositor(os.path.join(self.rt, "wl-silent"))

    def tearDown(self):
        self.comp.close()
        shutil.rmtree(self.rt, ignore_errors=True)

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


if __name__ == "__main__":
    unittest.main()
