"""render-review.sh: the three screens a before-and-after review of the installer's look
compares (the desktop's Welcome, the desktop's Install step half way, bromigOS Server's
Welcome), drawn offscreen in a headless weston. docs/iso.md, "Installing from it".

Skipped where weston isn't installed, unless BROMIGOS_REQUIRE_GUI=1 (iso-check.yml), as
test_gui_cascade.py is. The run with --rev HEAD shows the script draws a revision taken out
of git the same as the checkout: same screens, same pixels.
"""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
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


class Plan(unittest.TestCase):
    def test_the_three_screens(self):
        text = (HERE / "render_review.py").read_text()
        for n in NAMES:
            self.assertIn(f'"{n}"', text)
        self.assertIn('gui.render_all = render_review', text)

    def test_needs_an_outdir(self):
        r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("OUTDIR", r.stderr)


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
        here = os.path.join(self.tmp, "checkout")
        self.render(here)
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD"], capture_output=True, text=True)
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "iso/profile", "lib", "desktop/lib",
                                "desktop/art", "themes/wick/emblem", "homelab/lib"], capture_output=True, text=True)
        if head.returncode or dirty.returncode or dirty.stdout.strip():
            self.skipTest("no clean git checkout to take a revision from")
        rev = os.path.join(self.tmp, "rev")
        self.render(rev, "--rev", head.stdout.strip())
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow to compare the pixels")
        for n in NAMES:
            self.assertEqual(pixels(os.path.join(here, f"{n}.png")), pixels(os.path.join(rev, f"{n}.png")), n)


if __name__ == "__main__":
    unittest.main()
