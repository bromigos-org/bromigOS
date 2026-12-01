"""The installer's sheets in the window's real order, drawn (issue #262): the Settings sheet or its
fallback, then DRIFTGLASS's glass.css, then the installer's Ghost UI sheet (look.window_css). A
card, a choice card (square in glass.css), the big button and the progress bar come out with
rounded corners of bromigos_ghostui.RADIUS, read from the pixels GTK drew, and an off switch's
track stands out from its card. Both cases say which Settings sheet they loaded.

In a headless weston of its own (gui_cascade_probe.py): skipped only where weston or GTK 4 isn't
installed; when weston is installed and doesn't start, the test fails with its log.

  python -m unittest test_gui_cascade
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIB = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"
SETTINGS = ROOT / "desktop/settings"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(ROOT / "desktop/lib"))

import bromigos_ghostui as G  # noqa: E402
from bromigos_installer import look  # noqa: E402
from test_gui_style import prop, world  # noqa: E402

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


def corner_misses(px, r):
    """Pixels of the top-left corner that don't fit a rounded corner of radius r (clamped to half
    the widget's short side, as GTK does): clearly outside the arc must be clear, clearly inside
    it drawn. [] when it fits; also says so when the corner is too small to tell."""
    w, h, rows = px["w"], px["h"], px["rows"]
    re = min(r, w / 2, h / 2)
    misses, outside = [], 0
    for y in range(min(h, math.ceil(re))):
        for x in range(min(w, math.ceil(re))):
            d = math.hypot(re - (x + .5), re - (y + .5))
            a = rows[y][x][3]
            if d > re + .8:
                outside += 1
                if a > 80:
                    misses.append((x, y, a, "should be clear"))
            elif d < re - .8 and a < 175:
                misses.append((x, y, a, "should be drawn"))
    if outside == 0:
        misses.append(("corner too small to tell", re))
    return misses


class OffSwitchSheet(unittest.TestCase):
    """The off switch's track is outlined in ink3, which stands out from the card it sits on."""

    def test_off_track_has_a_visible_edge(self):
        for name in ("rime", "wick") if (ROOT / "themes/wick/colors.toml").exists() else ("rime",):
            c = world(name)
            t = G.tokens(c)
            css = look.installer_css(c)
            self.assertEqual(prop(css, "switch", "box-shadow"), f"inset 0 0 0 1px {t['ink3']}", name)
            self.assertEqual(prop(css, "switch", "border-radius"), f"{G.RADIUS['pill']}px", name)
            self.assertGreaterEqual(G.contrast(t["ink3"], t["s1"]), 3.0, f"{name}: the edge against the card")
            self.assertEqual(prop(css, "switch:checked", "background-color"), t["accent"], name)


@unittest.skipUnless(shutil.which("weston") and HAVE_GTK, "needs weston and GTK 4")
class Cascade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = tempfile.mkdtemp(prefix="bgc.")
        os.chmod(cls.rt, 0o700)
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env.update(XDG_RUNTIME_DIR=cls.rt, HOME=cls.rt, XDG_CONFIG_HOME=cls.rt, GDK_BACKEND="wayland",
                   GSK_RENDERER="cairo", GDK_DEBUG="no-portals", GTK_USE_PORTAL="0", GIO_USE_VFS="local",
                   NO_AT_BRIDGE="1", GTK_A11Y="none", PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=f"{LIB}:{ROOT / 'lib'}:{ROOT / 'desktop/lib'}")
        cls.log = log = open(os.path.join(cls.rt, "weston.log"), "w+")
        cls.weston = subprocess.Popen(
            ["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk", "--width=1280", "--height=800",
             "--socket=wl-cascade", "--no-config", "--idle-time=0"], env=env, stdout=log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if os.path.exists(os.path.join(cls.rt, "wl-cascade")) or cls.weston.poll() is not None:
                break
            time.sleep(0.1)
        if not os.path.exists(os.path.join(cls.rt, "wl-cascade")):
            log.seek(0)
            why = log.read()[-3000:]
            cls.tearDownClass()
            raise AssertionError("weston is installed but didn't start:\n" + why)
        env["WAYLAND_DISPLAY"] = "wl-cascade"
        cls.c = world("rime")
        colors = os.path.join(cls.rt, "colors.json")
        Path(colors).write_text(json.dumps(cls.c))
        empty = tempfile.mkdtemp(dir=cls.rt)
        cls.runs = {}
        for mode, sdir in (("settings", SETTINGS), ("fallback", empty)):
            out = os.path.join(cls.rt, f"{mode}.json")
            p = subprocess.run([sys.executable, str(HERE / "gui_cascade_probe.py"), mode, colors, str(sdir), out],
                               env=env, capture_output=True, text=True, timeout=120)
            if p.returncode != 0 or not os.path.exists(out):
                cls.tearDownClass()
                raise AssertionError(f"the {mode} probe failed ({p.returncode}):\n{p.stderr[-3000:]}")
            cls.runs[mode] = json.loads(Path(out).read_text())

    @classmethod
    def tearDownClass(cls):
        cls.log.close()
        if cls.weston.poll() is None:
            cls.weston.terminate()
            try:
                cls.weston.wait(5)
            except subprocess.TimeoutExpired:
                cls.weston.kill()
        shutil.rmtree(cls.rt, True)

    def test_which_settings_sheet(self):
        s = self.runs["settings"]
        print(f"\n  settings case: bromigos_settings from {s['settings_from']}", file=sys.stderr)
        self.assertFalse(s["settings_is_fallback"], "the Settings case silently used the fallback sheet")
        self.assertEqual(Path(s["settings_from"]).resolve(), (SETTINGS / "bromigos_settings/style.py").resolve())
        f = self.runs["fallback"]
        print(f"  fallback case: bromigos_settings from {f['settings_from']} (none: the fallback sheet)", file=sys.stderr)
        self.assertIsNone(f["settings_from"], "the fallback case picked up an installed Settings sheet")
        self.assertTrue(f["settings_is_fallback"])
        for run in self.runs.values():
            self.assertTrue(run["ghostui_from"], "the desktop edition didn't get the Ghost UI")

    def test_rounded_from_radius(self):
        R = G.RADIUS
        want = {"card": R["cardLarge"], "choice": R["cardLarge"], "button": R["pill"],
                "trough": R["pill"], "progress": R["pill"]}
        for mode, run in self.runs.items():
            for part, r in want.items():
                with self.subTest(mode=mode, part=part):
                    self.assertEqual(corner_misses(run["parts"][part], r), [])

    def test_off_switch_track_stands_out(self):
        t = G.tokens(self.c)
        for mode, run in self.runs.items():
            with self.subTest(mode=mode):
                px = run["parts"]["switch"]
                self.assertEqual(corner_misses(px, R := G.RADIUS["pill"]), [], R)
                edge = px["rows"][0][px["w"] // 2]
                self.assertEqual(edge[3], 255, "the track's top edge is drawn")
                hexed = "#" + "".join(f"{v:02x}" for v in edge[:3])
                self.assertGreaterEqual(G.contrast(hexed, t["s1"]), 3.0,
                                        f"the off track's edge {hexed} against the card {t['s1']}")


if __name__ == "__main__":
    unittest.main()
