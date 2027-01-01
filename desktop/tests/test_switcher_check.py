"""Run the real switcher check on colour swatches, not a running desktop.

Cache names, JPEGs and composed preview metadata: desktop/lib/bromigos_previews.py:212,
1384 and 1478. The switcher output name comes from tools/theme-switcher/render.sh:131.
"""
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "tools/theme-switcher/check.py"


class SwitcherCheckTest(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.out / "previews").mkdir()
        Image.new("RGB", (1366, 768)).save(self.out / "switcher-1366x768.png")
        palettes = []
        for path in sorted((ROOT / "themes").glob("*/colors.toml")):
            palette = tomllib.loads(path.read_text())
            if palette not in palettes:
                palettes.append(palette)
            shade = 32 + 4 * palettes.index(palette)
            self.preview(path.parent.name, (shade, shade, shade))

    def preview(self, theme, colour):
        path = self.out / "previews" / f"{theme}-0123456789ab.jpg"
        Image.new("RGB", (1280, 720), colour).save(path, quality=90)
        path.with_suffix(".json").write_text(json.dumps({
            "desktop": "composed", "background": "painting", "seconds": 1,
            "pieces": ["background", "bar", "panel:system", "panel:network", "terminal"],
        }))

    def check(self):
        return subprocess.run([sys.executable, CHECK, self.out, "1366x768"],
                              check=False, capture_output=True, text=True, timeout=30)

    def test_shared_palettes_pass_for_shipped_themes(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for theme in ("mire", "wick-mire", "tidewell", "wick-tidewell"):
            self.assertIn(f"PASS  {theme}: every piece drawn", result.stdout)
        self.assertIn("all passed", result.stdout)

    def assert_too_close(self, other):
        self.preview("rime", "#101010")
        self.preview(other, "#111111")
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        self.assertIn(f"closest: rime and {other}, 1.0 >= 2.0", result.stdout)
        self.assertIn("1 failed", result.stdout)

    def test_close_worlds_still_fail(self):
        self.assert_too_close("sunder")

    def test_close_worlds_also_checked_against_den_variants(self):
        self.assert_too_close("wick-mire")
