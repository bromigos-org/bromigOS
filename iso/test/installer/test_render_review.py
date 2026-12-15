"""render-review.sh: the three screens a before-and-after review of the installer's look
compares (the desktop's Welcome, the desktop's Install step half way, bromigOS Server's
Welcome), drawn offscreen in a headless weston. docs/iso.md, "Installing from it".

Skipped where weston isn't installed, unless BROMIGOS_REQUIRE_GUI=1 (iso-check.yml), as
test_gui_cascade.py is. The run with --rev HEAD shows the script draws a revision taken out
of git the same as the checkout: same screens, same pixels.
"""
import ast
import importlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPT = HERE / "render-review.sh"
NAMES = ("desktop-welcome", "desktop-progress", "server-welcome")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path} isn't a PNG"
    return struct.unpack(">II", head[16:24])


def pixels(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.convert("RGBA").tobytes()


LIB = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"
FIXTURE = HERE / "fixtures/probe-windows-uefi.json"


def real_methods():
    """The method names of the installer's real window: gui.py's Window and the ServerPages it
    takes in (server_gui.py), read without GTK."""
    names = set()
    for f, cls in (("gui.py", "Window"), ("server_gui.py", "ServerPages")):
        tree = ast.parse((LIB / "bromigos_installer" / f).read_text())
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == cls:
                names |= {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
    assert "show_step" in names and "build_welcome" in names, names
    return names


def install_sets_status():
    """Whether gui.py's build_install makes self.status, the label render_review's sample chip
    goes above (its parent box takes the chip)."""
    tree = ast.parse((LIB / "bromigos_installer" / "gui.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "build_install":
            return any(isinstance(t, ast.Attribute) and t.attr == "status"
                       for n in ast.walk(node) if isinstance(n, ast.Assign) for t in n.targets)
    return False


class FakeLabel:
    """A stand-in for Gtk.Label: only the calls render_review makes, and only the keywords
    Gtk.Label takes there."""

    def __init__(self, label="", halign=None):
        self.text, self.classes = label, []

    def add_css_class(self, name):
        self.classes.append(name)


class FakeBox:
    def __init__(self):
        self.children = []

    def prepend(self, child):
        self.children.insert(0, child)


class FakeStatus:
    """The Install step's status label; its parent is the box beside the ring."""

    def __init__(self):
        self.box = FakeBox()
        self.box.children.append(self)

    def get_parent(self):
        return self.box


class FakeWindow:
    """A stand-in for gui.Window (GTK isn't needed): it keeps the answers in common.defaults()
    as the real one does (gui.py, Window.__init__), and refuses what the real one can't do: a
    method the real window hasn't, a step without its build_STEP (gui.py, show_step calls it), a
    progress outside 0 to 100 (gui.py, _stage: Gtk.ProgressBar.set_fraction(pct / 100))."""

    def __init__(self, common):
        self.a = common.defaults()
        self.step = None
        self.pct = None
        self.lines = []
        self.quit = False
        self.real = real_methods()
        self.status = None

    def __getattribute__(self, name):
        if name in ("_probed", "show_step", "_stage", "_line", "get_application"):
            if name != "get_application" and name not in object.__getattribute__(self, "real"):
                raise AttributeError(f"the real window has no {name}")
        return object.__getattribute__(self, name)

    def _probed(self, doc):
        assert doc.get("disks"), doc
        self.probe = doc

    def show_step(self, sid, speak=True):
        if f"build_{sid}" not in self.real:
            raise AttributeError(f"the real window has no build_{sid}")
        self.step = sid
        self.pct, self.lines = None, []
        self.status = FakeStatus() if sid == "install" and install_sets_status() else None

    def _stage(self, pct, text):
        if not isinstance(pct, int) or not 0 <= pct <= 100:
            raise ValueError(pct)
        self.pct = pct

    def _line(self, text):
        self.lines.append(text)

    def get_application(self):
        win = self

        class App:
            def quit(self):
                win.quit = True
        return App()


def badges(win):
    """The texts of the chips above the status, when the step has one."""
    if win.status is None:
        return []
    return [c.text for c in win.status.get_parent().children if isinstance(c, FakeLabel)]


class Plan(unittest.TestCase):
    """What render_review does with the installer, without drawing: the real common.py and
    backend.py (the fake back end on the recorded disks, as render-review.sh runs it) and a
    stand-in for gui.py, which needs GTK."""

    def setUp(self):
        sys.path.insert(0, str(LIB))
        self.addCleanup(sys.path.remove, str(LIB))
        from bromigos_installer import backend, common
        self.common, self.backend = common, backend
        self.addCleanup(setattr, common, "online", common.online)
        self.addCleanup(setattr, backend, "FAKE", backend.FAKE)
        backend.FAKE = True
        self.enterContext(mock.patch.dict(os.environ, {"BROMIGOS_INSTALLER_PROBE": str(FIXTURE)}))
        self.timers, self.shots, self.calls = [], [], []
        gui = types.ModuleType("bromigos_installer.gui")
        gui.backend = backend
        gui.ART = "/usr/share/plymouth/themes/bromigos"
        gui.render_all = original = object()
        gui.GLib = types.SimpleNamespace(timeout_add=lambda ms, fn: self.timers.append(fn))
        # GTK's own version calls (gtk_get_major_version, gtk_get_minor_version), as on the medium
        self.gtk_version = (4, 24)
        gui.Gtk = types.SimpleNamespace(Label=FakeLabel, Align=types.SimpleNamespace(START="start"),
                                        get_major_version=lambda: self.gtk_version[0],
                                        get_minor_version=lambda: self.gtk_version[1])
        gui.snapshot = lambda win, path: self.shots.append((os.path.basename(path), win.a["edition"], win.step,
                                                           win.pct, len(win.lines), badges(win)))
        gui.main = lambda argv: self.calls.append((list(argv), gui.render_all, common.online())) or 0
        self.gui, self.original = gui, original
        mods = {"bromigos_installer.gui": gui}
        patch = mock.patch.dict(sys.modules, mods)
        patch.start()
        self.addCleanup(patch.stop)
        import bromigos_installer
        self.addCleanup(setattr, bromigos_installer, "gui", getattr(bromigos_installer, "gui", None))
        bromigos_installer.gui = gui
        sys.modules.pop("render_review", None)
        sys.path.insert(0, str(HERE))
        self.addCleanup(sys.path.remove, str(HERE))
        self.rr = importlib.import_module("render_review")
        self.addCleanup(sys.modules.pop, "render_review", None)

    def run_timers(self):
        while self.timers:
            fn = self.timers.pop(0)
            if fn():
                self.timers.append(fn)

    def test_the_three_screens_in_their_states(self):
        out = tempfile.mkdtemp(prefix="brr-plan.")
        self.addCleanup(shutil.rmtree, out, True)
        win = FakeWindow(self.common)
        self.rr.render_review(win, out)
        self.run_timers()
        self.assertTrue(win.quit)
        self.assertEqual([s[0] for s in self.shots], [f"{n}.png" for n in NAMES])
        welcome, progress, server = self.shots
        self.assertEqual(welcome[1:3], ("desktop", "welcome"))
        self.assertEqual(progress[1:3], ("desktop", "install"))
        self.assertTrue(25 <= progress[3] <= 75, progress)      # half way
        self.assertGreater(progress[4], 0)                    # its log has lines
        self.assertEqual(progress[5], [self.rr.SAMPLE])       # and says its numbers are sample data
        self.assertIn("Sample data", self.rr.SAMPLE)
        self.assertEqual((welcome[5], server[5]), ([], []))
        self.assertEqual(server[1:3], ("server", "welcome"))
        self.assertEqual(win.a["disk"], json.loads(FIXTURE.read_text())["disks"][0]["path"])

    def test_main_draws_the_plan_offline(self):
        out = "/tmp/brr-out"
        with mock.patch.dict(os.environ, {"BROMIGOS_REVIEW_SRC": str(ROOT)}):
            self.assertEqual(self.rr.main([out, "--size", "1280x800"]), 0)
        (argv, render_all, online), = self.calls
        self.assertEqual(argv, ["--render", out, "--size", "1280x800"])
        self.assertIs(render_all, self.rr.render_review)
        self.assertIsNot(render_all, self.original)
        self.assertIs(online, False)
        for f in ("ring.png", "flame.png"):
            self.assertTrue(os.path.isfile(os.path.join(self.gui.ART, f)), self.gui.ART)

    def test_main_needs_an_outdir(self):
        self.assertEqual(self.rr.main([]), 2)
        self.assertEqual(self.calls, [])

    def test_welcome_only_draws_both_editions_on_the_recorded_disks(self):
        with tempfile.TemporaryDirectory(prefix="brr-welcome-plan.") as out:
            with mock.patch.dict(os.environ, {"BROMIGOS_REVIEW_SRC": str(ROOT)}):
                self.assertEqual(self.rr.main([out, "--welcome-only"]), 0)
            (argv, render_all, online), = self.calls
            self.assertEqual(argv, ["--render", out])
            self.assertIs(online, False)
            self.assertEqual(self.gui.SETTINGS, str(ROOT / "desktop/settings"))
            win = FakeWindow(self.common)
            render_all(win, out)
            self.run_timers()
        self.assertTrue(win.quit)
        self.assertEqual(
            [shot[:3] for shot in self.shots],
            [("desktop-welcome.png", "desktop", "welcome"),
             ("server-welcome.png", "server", "welcome")],
        )
        self.assertEqual(win.a["disk"], json.loads(FIXTURE.read_text())["disks"][0]["path"])

    def test_welcome_only_refuses_a_gtk_older_than_4_16(self):
        """The Settings sheet's CSS variables need GTK 4.16: an older GTK doesn't draw the step
        as the medium does, so --welcome-only draws nothing there rather than a wrong picture."""
        self.gtk_version = (4, 14)
        with mock.patch("sys.stderr") as err:
            self.assertEqual(self.rr.main(["/tmp/brr-out", "--welcome-only"]), 1)
        self.assertEqual(self.calls, [])
        self.assertIn("4.16", "".join(c.args[0] for c in err.write.call_args_list))

    def test_needs_an_outdir(self):
        r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("OUTDIR", r.stderr)

    def test_old_pictures_in_outdir_dont_pass_for_new_ones(self):
        """A run that draws nothing fails, even when OUTDIR still holds an earlier run's three
        pictures, and leaves them as they were. weston is a stand-in that only opens its socket;
        timeout stands in for the drawing and draws nothing."""
        tmp = tempfile.mkdtemp(prefix="brr-stale.")
        self.addCleanup(shutil.rmtree, tmp, True)
        bin_, out = os.path.join(tmp, "bin"), os.path.join(tmp, "out")
        os.makedirs(bin_)
        os.makedirs(out)
        stubs = {"weston": f"#!{sys.executable}\nimport os, socket, time\n"
                           "s = socket.socket(socket.AF_UNIX)\n"
                           "s.bind(os.path.join(os.environ['XDG_RUNTIME_DIR'], 'wl-render'))\ntime.sleep(60)\n",
                 "timeout": "#!/bin/sh\nexit 0\n"}
        for name, text in stubs.items():
            with open(os.path.join(bin_, name), "w") as f:
                f.write(text)
            os.chmod(os.path.join(bin_, name), 0o755)
        for n in NAMES:
            with open(os.path.join(out, f"{n}.png"), "wb") as f:
                f.write(b"an earlier run's picture")
        r = subprocess.run(["bash", str(SCRIPT), out], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, PATH=bin_ + os.pathsep + os.environ.get("PATH", "")))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("desktop-welcome.png wasn't drawn", r.stderr)
        for n in NAMES:
            with open(os.path.join(out, f"{n}.png"), "rb") as f:
                self.assertEqual(f.read(), b"an earlier run's picture", n)


@unittest.skipUnless(shutil.which("weston") or os.environ.get("BROMIGOS_REQUIRE_GUI") == "1", "needs weston")
class Drawn(unittest.TestCase):
    def setUp(self):
        if not shutil.which("weston"):
            raise AssertionError("BROMIGOS_REQUIRE_GUI=1, but weston isn't installed")
        self.tmp = tempfile.mkdtemp(prefix="brr-test.")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def render(self, out, *args):
        r = subprocess.run(["bash", str(SCRIPT), out, "--size", "1280x800", *args],
                           capture_output=True, text=True, timeout=400, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-4000:])
        for n in NAMES:
            p = os.path.join(out, f"{n}.png")
            self.assertTrue(os.path.getsize(p) > 0, p)
            self.assertEqual(png_size(p), (1280, 800), p)

    def test_checkout_and_its_own_revision_draw_the_same(self):
        required = os.environ.get("BROMIGOS_REQUIRE_GUI") == "1"
        try:
            import PIL  # noqa: F401
        except ImportError:
            if required:
                self.fail("BROMIGOS_REQUIRE_GUI=1, but Pillow isn't installed to compare the pixels")
            self.skipTest("needs Pillow to compare the pixels")
        if not shutil.which("git"):
            if required:
                self.fail("BROMIGOS_REQUIRE_GUI=1, but git isn't installed to take a revision from")
            self.skipTest("needs git to take a revision from")
        here = os.path.join(self.tmp, "checkout")
        self.render(here)
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD"], capture_output=True, text=True)
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "iso/profile", "lib", "desktop/lib",
                                "desktop/art", "themes/wick/emblem", "homelab/lib"], capture_output=True, text=True)
        if head.returncode or dirty.returncode or dirty.stdout.strip():
            why = head.stderr + dirty.stderr + dirty.stdout
            if required:
                self.fail(f"BROMIGOS_REQUIRE_GUI=1, but there's no clean git checkout to take a revision from: {why}")
            self.skipTest("no clean git checkout to take a revision from")
        rev = os.path.join(self.tmp, "rev")
        self.render(rev, "--rev", head.stdout.strip())
        for n in NAMES:
            self.assertEqual(pixels(os.path.join(here, f"{n}.png")), pixels(os.path.join(rev, f"{n}.png")), n)


if __name__ == "__main__":
    unittest.main()
