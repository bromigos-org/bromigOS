"""The desktop tour draws with no display and no desktop, the same picture every time (#655).

    python3 -m unittest discover -s tools/screenshots -p 'test_*.py' -v

Runs manual-pictures.py as a person does, with DISPLAY and WAYLAND_DISPLAY unset, twice into
two fresh folders, and reads back what it wrote. Needs Pillow (python-pillow).
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(HERE, "manual-pictures.py")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def tracked_state():
    """Every tracked file that differs from the commit, and every new file git doesn't ignore."""
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain"], capture_output=True, text=True,
                          check=True).stdout


class DesktopTourTest(unittest.TestCase):
    def draw(self, out):
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        r = subprocess.run([sys.executable, TOOL, out, "--only", "desktop-tour", "--no-check"], env=env,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return os.path.join(out, "masters", "desktop-tour.png")

    def test_same_png_twice_without_a_display(self):
        from PIL import Image
        before = tracked_state()
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            one, two = self.draw(a), self.draw(b)
            with open(one, "rb") as f:
                first = f.read()
            with open(two, "rb") as f:
                second = f.read()
            self.assertTrue(first.startswith(PNG_MAGIC), "not a PNG")
            self.assertGreater(len(first), 10000)
            with Image.open(one) as im:
                im.verify()
            with Image.open(one) as im:
                self.assertEqual(im.format, "PNG")
                self.assertEqual(im.width * 9, im.height * 16)       # the desktop's 16:9
                self.assertGreaterEqual(im.width, 1600)
                # callout 4 (the background) is drawn: its yellow disc, at its place scaled to the width
                s = im.width / 2560
                self.assertEqual(im.convert("RGB").getpixel((round(2050 * s) - round(20 * s), round(180 * s))),
                                 (245, 197, 24))
            self.assertEqual(first, second, "two runs drew different pictures")
            for d in (a, b):                     # the published sizes beside the master
                self.assertTrue(os.path.getsize(os.path.join(d, "desktop-tour-1600.webp")) > 0)
        self.assertEqual(tracked_state(), before, "drawing the tour changed the checkout")


if __name__ == "__main__":
    unittest.main()
