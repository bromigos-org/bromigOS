"""The Welcome step in both editions, drawn offscreen by render-gui.sh (issue #543): the desktop
edition's gui-welcome.png and bromigOS Server's gui-welcome-server.png, on the same recorded disks.

The pictures stand in for the medium, which has the Settings stylesheet at
/usr/lib/bromigos/settings (bromigos-desktop): render-gui.sh points the installer at the
repository's desktop/settings, so the page is drawn with the sheets the medium loads. Without it
bromigOS Server's square fallback sheet gives libadwaita's lists no colour, and its Time zone and
Network rows came out as white slabs on the dark page.

In a headless weston of its own: skipped only where weston isn't installed; the ISO check
(iso-check.yml) sets BROMIGOS_REQUIRE_GUI=1, and there a missing weston fails.

  python -m unittest test_render_welcome
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "iso/profile/airootfs/usr/local/lib/bromigos-iso"))
sys.path.insert(0, os.path.join(ROOT, "desktop/lib"))

import bromigos_ghostui as G  # noqa: E402
from bromigos_installer import look  # noqa: E402
from test_gui_style import prop, world  # noqa: E402


def contrast(a, b):
    """WCAG 2 contrast ratio of two #rrggbb colours."""
    def lum(h):
        h = h.lstrip("#")
        ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        ch = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class ServerHelperText(unittest.TestCase):
    """bromigOS Server's rows' helper text (the Welcome step's network note): libadwaita dims a
    row's subtitle to 0.55 opacity, which drew it at 2.5:1 on the row in the Wick. The square sheet
    shows it undimmed, in the world's text colour, at least 4.5:1 on the row's surface (the
    Settings sheet's card colour, the Ghost UI's s1), in every world and in high contrast."""

    def test_subtitles_read_in_every_world(self):
        themes = os.path.join(ROOT, "themes")
        names = sorted(n for n in os.listdir(themes) if os.path.exists(os.path.join(themes, n, "colors.toml")))
        self.assertIn("wick", names)
        for name in names:
            c = world(name)
            for hc in (False, True):
                with self.subTest(world=name, high_contrast=hc):
                    css = look.square_css(look.window_colors(c, hc), hc)
                    self.assertEqual(prop(css, "row .subtitle", "opacity"), "1")
                    color = prop(css, "row .subtitle", "color")
                    self.assertIsNotNone(color)
                    self.assertGreaterEqual(contrast(color, G.tokens(c)["s1"]), 4.5, color)


def light_share(path, box):
    """The share of the pixels in box (x0, y0, x1, y1) that are nearly white."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    pb = GdkPixbuf.Pixbuf.new_from_file(path)
    px, stride, n = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
    x0, y0, x1, y1 = box
    light = total = 0
    for y in range(y0, min(y1, pb.get_height())):
        row = y * stride
        for x in range(x0, min(x1, pb.get_width())):
            i = row + x * n
            total += 1
            light += (0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]) > 200
    return light / total, (pb.get_width(), pb.get_height())


def gtk_minor():
    """GTK 4's minor version (no display needed to ask)."""
    import gi
    try:
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
    except (ImportError, ValueError) as e:
        raise AssertionError(f"GTK 4 for Python is missing: {e}")
    return Gtk.get_minor_version()


@unittest.skipUnless(shutil.which("weston") or os.environ.get("BROMIGOS_REQUIRE_GUI") == "1", "needs weston")
class WelcomeInBothEditions(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not shutil.which("weston"):
            raise AssertionError("BROMIGOS_REQUIRE_GUI=1, but weston isn't installed")
        cls.out = tempfile.mkdtemp(prefix="brw.")
        cls.addClassCleanup(shutil.rmtree, cls.out, True)
        cfg = os.path.join(cls.out, "config")
        os.makedirs(os.path.join(cfg, "gtk-4.0"))
        with open(os.path.join(cfg, "gtk-4.0", "settings.ini"), "w") as f:     # 96 dpi (docs/iso.md)
            f.write("[Settings]\ngtk-xft-dpi=98304\n")
        env = dict(os.environ, BROMIGOS_INSTALLER_RENDER_ONLY="welcome", XDG_CONFIG_HOME=cfg)
        cls.pics = os.path.join(cls.out, "pics")
        r = subprocess.run([os.path.join(HERE, "render-gui.sh"), cls.pics], capture_output=True, text=True, env=env,
                           timeout=400)
        if r.returncode:
            raise AssertionError(f"render-gui.sh exited {r.returncode}:\n{r.stderr[-2000:]}")

    def test_both_editions_drawn(self):
        self.assertEqual(sorted(os.listdir(self.pics)), ["gui-welcome-server.png", "gui-welcome.png"])
        with open(os.path.join(self.pics, "gui-welcome.png"), "rb") as a, \
                open(os.path.join(self.pics, "gui-welcome-server.png"), "rb") as b:
            self.assertNotEqual(a.read(), b.read(), "the Server's Welcome is drawn in its own look")

    def test_no_light_slabs_on_the_dark_page(self):
        # the Settings sheet colours libadwaita through CSS variables (--window-bg-color), which GTK
        # reads from 4.16 on; an older GTK ignores them and draws the page white, unlike the medium
        if gtk_minor() < 16:
            self.skipTest("the Settings sheet needs GTK 4.16 or newer (the medium's and the ISO check's)")
        # the page right of the rail and above the bottom bar: only text is light there
        for name in ("gui-welcome.png", "gui-welcome-server.png"):
            with self.subTest(name):
                share, size = light_share(os.path.join(self.pics, name), (240, 260, 1280, 720))
                self.assertEqual(size, (1280, 800))
                self.assertLess(share, 0.03, f"{name}: {share:.1%} of the page is nearly white")


if __name__ == "__main__":
    unittest.main()
