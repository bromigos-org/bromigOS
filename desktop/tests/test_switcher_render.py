"""tools/theme-switcher/render.sh on a bare machine (bromigOS#771): the switcher's offscreen
picture can't wait forever, and the render needs no installed /usr/share/bromigos.

    PYTHONPATH=lib python -m unittest discover -s tests -p test_switcher_render.py
"""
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
        self.conns = []
        self.stop = False
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self):
        self.sock.settimeout(0.2)
        while not self.stop:
            try:
                self.conns.append(self.sock.accept()[0])
            except OSError:
                pass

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

    def test_a_bad_limit_falls_back_to_the_default(self):
        os.environ["BROMIGOS_SWITCHER_SHOT_SECONDS"] = "soon"
        try:
            import importlib.machinery
            import importlib.util
            loader = importlib.machinery.SourceFileLoader("bromigos_theme_switcher_wd", SWITCHER)
            spec = importlib.util.spec_from_loader(loader.name, loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
            t = mod.shot_watchdog("/nonexistent.png")
            try:
                self.assertEqual(t.interval, mod.SHOT_SECONDS)
                self.assertTrue(t.daemon)
            finally:
                t.cancel()
        finally:
            del os.environ["BROMIGOS_SWITCHER_SHOT_SECONDS"]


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


if __name__ == "__main__":
    unittest.main()
