"""The installer's sheets in the window's real order, drawn (issue #262): the Settings sheet or its
fallback, then DRIFTGLASS's glass.css, then the installer's Ghost UI sheet (look.window_css). A
card, a choice card (square in glass.css), the big button and the progress bar come out with
rounded corners of bromigos_ghostui.RADIUS, read from the pixels GTK drew (the progress bar's fill
also drawn on its own, so a square fill can't hide behind its rounded trough), and an off switch's
track stands out from its card. Both cases say which Settings sheet they loaded.

Each in normal and in high contrast, with the palette and sheets the window uses
(look.window_colors, look.window_css): the card's edge and the text colours GTK computed show high
contrast isn't lost in the cascade.

In a headless weston of its own (gui_cascade_probe.py): skipped only where weston isn't installed.
When weston is installed and doesn't start, the test fails with its log; when GTK 4 or libadwaita
for Python is missing, it fails saying which.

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
    GTK_MISSING = ""
except (ImportError, ValueError) as e:
    GTK_MISSING = str(e) or type(e).__name__


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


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


def hexed(px):
    return "#" + "".join(f"{v:02x}" for v in px[:3])


# The ISO check (iso-check.yml) sets BROMIGOS_REQUIRE_GUI=1 and installs weston, GTK 4 and
# libadwaita: there a missing one fails the cascade instead of skipping it (BROMI-396).
@unittest.skipUnless(shutil.which("weston") or os.environ.get("BROMIGOS_REQUIRE_GUI") == "1", "needs weston")
class Cascade(unittest.TestCase):
    """Four probes: the Settings sheet and its fallback, each in normal and in high contrast."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("weston"):
            raise AssertionError("BROMIGOS_REQUIRE_GUI=1, but weston isn't installed")
        cls.rt = tempfile.mkdtemp(prefix="bgc.")
        cls.addClassCleanup(shutil.rmtree, cls.rt, True)
        os.chmod(cls.rt, 0o700)
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env.update(XDG_RUNTIME_DIR=cls.rt, HOME=cls.rt, XDG_CONFIG_HOME=cls.rt, GDK_BACKEND="wayland",
                   GSK_RENDERER="cairo", GDK_DEBUG="no-portals", GTK_USE_PORTAL="0", GIO_USE_VFS="local",
                   NO_AT_BRIDGE="1", GTK_A11Y="none", PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=f"{LIB}:{ROOT / 'lib'}:{ROOT / 'desktop/lib'}")
        log = open(os.path.join(cls.rt, "weston.log"), "w+")
        cls.addClassCleanup(log.close)
        weston = subprocess.Popen(
            ["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk", "--width=1280", "--height=800",
             "--socket=wl-cascade", "--no-config", "--idle-time=0"], env=env, stdout=log, stderr=subprocess.STDOUT)
        cls.addClassCleanup(stop, weston)
        for _ in range(100):
            if os.path.exists(os.path.join(cls.rt, "wl-cascade")) or weston.poll() is not None:
                break
            time.sleep(0.1)
        if not os.path.exists(os.path.join(cls.rt, "wl-cascade")):
            log.seek(0)
            raise AssertionError("weston is installed but didn't start:\n" + log.read()[-3000:])
        if GTK_MISSING:
            raise AssertionError(f"weston is installed, but GTK 4 or libadwaita for Python isn't: {GTK_MISSING}")
        env["WAYLAND_DISPLAY"] = "wl-cascade"
        cls.c = world("rime")
        colors = os.path.join(cls.rt, "colors.json")
        Path(colors).write_text(json.dumps(cls.c))
        empty = tempfile.mkdtemp(dir=cls.rt)
        cls.runs = {}
        for mode, sdir in (("settings", SETTINGS), ("fallback", empty)):
            for hc in ("", "hc"):
                key = f"{mode}+hc" if hc else mode
                out = os.path.join(cls.rt, f"{key}.json")
                p = subprocess.run([sys.executable, str(HERE / "gui_cascade_probe.py"), mode, colors, str(sdir), out]
                                   + ([hc] if hc else []), env=env, capture_output=True, text=True, timeout=120)
                if p.returncode != 0 or not os.path.exists(out):
                    raise AssertionError(f"the {key} probe failed ({p.returncode}):\n{p.stderr[-3000:]}")
                cls.runs[key] = json.loads(Path(out).read_text())

    def test_which_settings_sheet(self):
        for hc in ("", "+hc"):
            s = self.runs["settings" + hc]
            print(f"\n  settings{hc} case: bromigos_settings from {s['settings_from']}", file=sys.stderr)
            self.assertFalse(s["settings_is_fallback"], "the Settings case silently used the fallback sheet")
            self.assertEqual(Path(s["settings_from"]).resolve(), (SETTINGS / "bromigos_settings/style.py").resolve())
            f = self.runs["fallback" + hc]
            print(f"  fallback{hc} case: bromigos_settings from {f['settings_from']} (none: the fallback sheet)",
                  file=sys.stderr)
            self.assertIsNone(f["settings_from"], "the fallback case picked up an installed Settings sheet")
            self.assertTrue(f["settings_is_fallback"])
        for run in self.runs.values():
            self.assertTrue(run["ghostui_from"], "the desktop edition didn't get the Ghost UI")

    def test_rounded_from_radius(self):
        R = G.RADIUS
        want = {"card": R["cardLarge"], "choice": R["cardLarge"], "button": R["pill"],
                "trough": R["pill"], "progress": R["pill"], "fill": R["pill"]}
        for mode, run in self.runs.items():
            for part, r in want.items():
                with self.subTest(mode=mode, part=part):
                    self.assertEqual(corner_misses(run["parts"][part], r), [])

    def test_off_switch_track_stands_out(self):
        for mode, run in self.runs.items():
            t = G.tokens(run["colors"])
            with self.subTest(mode=mode):
                px = run["parts"]["switch"]
                self.assertEqual(corner_misses(px, R := G.RADIUS["pill"]), [], R)
                edge = px["rows"][0][px["w"] // 2]
                self.assertEqual(edge[3], 255, "the track's top edge is drawn")
                self.assertGreaterEqual(G.contrast(hexed(edge), t["s1"]), 3.0,
                                        f"the off track's edge {hexed(edge)} against the card {t['s1']}")

    def test_high_contrast_survives_the_cascade(self):
        """High contrast as the window does it (look.window_colors, the same sheets with hc): the
        card's 2px edge is drawn in ink3, at least 7:1 on the window and the card; helper text, muted text
        and row subtitles are computed at full ink, at least 7:1 on the card, and never weaker
        than without high contrast. The same text is also measured as drawn: its glyphs' pixels
        against the pixels under it, so a dimming opacity or a colour's alpha can't hide behind
        the computed colour."""
        for mode in ("settings", "fallback"):
            run, plain = self.runs[mode + "+hc"], self.runs[mode]
            self.assertTrue(run["hc"])
            t = G.tokens(run["colors"])
            with self.subTest(mode=mode, part="card edge"):
                px = run["parts"]["card"]
                for y in (0, 1):
                    edge = hexed(px["rows"][y][px["w"] // 2])
                    self.assertEqual(edge, t["ink3"], f"row {y} of the card's border")
                    for bg in ("canvas", "s1"):
                        self.assertGreaterEqual(G.contrast(edge, t[bg]), 7.0, f"the card's edge against {bg} {t[bg]}")
            for name in ("muted", "subtitle"):
                with self.subTest(mode=mode, text=name):
                    self.assertEqual(run["text"][name], t["ink"])
            for name, d in run["drawn"].items():
                with self.subTest(mode=mode, drawn=name):
                    ratio = G.contrast(d["fg"], d["bg"])
                    print(f"  {mode}+hc {name}: drawn {d['fg']} on {d['bg']}, {ratio:.2f}:1", file=sys.stderr)
                    self.assertGreaterEqual(ratio, 7.0, f"{name} as drawn, {d['fg']} on {d['bg']} under it")
                    p = plain["drawn"][name]
                    self.assertGreaterEqual(ratio, G.contrast(p["fg"], p["bg"]), f"{name} is drawn weaker in high contrast")
            for name, col in run["text"].items():
                with self.subTest(mode=mode, text=name):
                    self.assertGreaterEqual(G.contrast(col, t["s1"]), 7.0, f"{name} {col} on the card {t['s1']}")
                    self.assertGreaterEqual(G.contrast(col, t["s1"]),
                                            G.contrast(plain["text"][name], G.tokens(plain["colors"])["s1"]),
                                            f"{name} is weaker in high contrast")


if __name__ == "__main__":
    unittest.main()
