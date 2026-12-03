"""Test the checker's pair rules without loading preview images."""

from pathlib import Path
import shutil
import tempfile
import unittest

from check import ROOT, palette_pair_checks


THEMES = Path(ROOT) / "themes"


class CheckTest(unittest.TestCase):
    def test_shared_palettes_pass(self):
        levels = {"mire": 16, "wick-mire": 16, "tidewell": 18, "wick-tidewell": 18}
        checks = list(palette_pair_checks(THEMES, levels, lambda a, b: abs(levels[a] - levels[b])))
        self.assertEqual(checks, [
            (True, "mire and wick-mire: shared palettes match in colors.toml"),
            (True, "tidewell and wick-tidewell: shared palettes match in colors.toml"),
            (True, "every undeclared pair differs in the theme's colours (closest: mire and tidewell, 2.0 >= 2.0)"),
        ])

    def test_changed_shared_palette_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            themes = Path(tmp)
            for name in ("mire", "tidewell", "wick-mire", "wick-tidewell"):
                (themes / name).mkdir()
                shutil.copyfile(THEMES / name / "colors.toml", themes / name / "colors.toml")
            palette = themes / "wick-mire" / "colors.toml"
            palette.write_text(palette.read_text().replace('#05090a', '#06090a'))
            checks = list(palette_pair_checks(themes, ("mire", "wick-mire"), lambda a, b: 0))
        self.assertEqual(checks, [
            (False, "mire and wick-mire: shared palettes match in colors.toml"),
            (True, "tidewell and wick-tidewell: shared palettes match in colors.toml"),
        ])

    def test_undeclared_collision_fails(self):
        for levels in ({"mire": 16, "wick-mire": 16, "wick": 16}, {"mire": 16, "wick": 17}):
            with self.subTest(levels=levels):
                checks = list(palette_pair_checks(THEMES, levels, lambda a, b: abs(levels[a] - levels[b])))
                self.assertEqual([ok for ok, _ in checks], [True, True, False])
                self.assertIn("closest: mire and wick", checks[-1][1])


if __name__ == "__main__":
    unittest.main()
