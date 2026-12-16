"""The theme switcher's all-pairs colour check (check.py) without a display.

Mire and Wick · Mire wear one palette on purpose (docs/theming.md, "The den in a world's
colours"), so their previews may match; any other pair of previews that matches is still a
failure. Run checks the rules on the differences flat previews measure, without Pillow;
Pictures draws those previews with Pillow, one flat colour per theme, standing in for
render.sh's, and runs check.py end to end. The themes are this checkout's own.

    python3 -m unittest discover -s tools/theme-switcher -v

The desktop tests run all of them too (desktop/tests/test_theme_switcher_check.py), with Pillow.
"""
import glob
import importlib.machinery
import importlib.util
import io
import itertools
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def load_check():
    loader = importlib.machinery.SourceFileLoader("theme_switcher_check", os.path.join(HERE, "check.py"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


CHECK = load_check()
THEMES = sorted(os.path.basename(d.rstrip("/")) for d in glob.glob(os.path.join(ROOT, "themes", "*/"))
                if os.path.exists(os.path.join(d, "colors.toml")))

try:
    from PIL import Image
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False


class Declared(unittest.TestCase):
    """Which pairs may match, without drawing anything."""

    def test_mire_and_wick_mire_are_declared(self):
        self.assertTrue(CHECK.declared("mire", "wick-mire"))
        self.assertTrue(CHECK.declared("wick-mire", "mire"))

    def test_other_pairs_are_not(self):
        for a, b in (("mire", "tidewell"), ("wick", "wick-mire"), ("tidewell", "wick-tidewell"),
                     ("nord", "dracula")):
            with self.subTest(pair=(a, b)):
                self.assertFalse(CHECK.declared(a, b))

    def write_theme(self, root, name, text):
        os.makedirs(os.path.join(root, "themes", name))
        with open(os.path.join(root, "themes", name, "colors.toml"), "w") as f:
            f.write(text)

    def test_palette_reads_colours_not_comments(self):
        root = tempfile.mkdtemp(prefix="theme-palette-")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.write_theme(root, "a", '# the world\nprimary = "#b8e05a"   # firefly\n[colors]\ncyan = "#58e0e8"\n')
        self.write_theme(root, "b", '# the den in the world\'s colours\nprimary = "#b8e05a"\n[colors]\ncyan = "#58e0e8"\n')
        self.write_theme(root, "c", 'primary = "#b8e05a"\n[colors]\ncyan = "#58e0e9"\n')
        self.assertEqual(CHECK.palette("a", root), {"primary": "#b8e05a", "colors": {"cyan": "#58e0e8"}})
        self.assertEqual(CHECK.palette("a", root), CHECK.palette("b", root))
        self.assertNotEqual(CHECK.palette("a", root), CHECK.palette("c", root))

    def test_every_declared_theme_ships(self):
        for pair in CHECK.SAME_PALETTE:
            for t in pair:
                with self.subTest(theme=t):
                    self.assertIn(t, THEMES)

    def test_closest_skips_the_declared_pair(self):
        diffs = {("mire", "wick-mire"): 0.0, ("nord", "rime"): 9.0, ("dracula", "nord"): 5.0}
        self.assertEqual(CHECK.closest(diffs), (5.0, "dracula", "nord"))

    def test_closest_keeps_an_undeclared_match(self):
        diffs = {("mire", "wick-mire"): 0.0, ("tidewell", "wick-tidewell"): 0.0, ("nord", "rime"): 9.0}
        self.assertEqual(CHECK.closest(diffs), (0.0, "tidewell", "wick-tidewell"))

    def test_closest_of_nothing_undeclared(self):
        self.assertIsNone(CHECK.closest({("mire", "wick-mire"): 0.0}))


def flat_colours(same=()):
    """One flat colour per shipped theme, each its own grey-blue, except that each pair in `same`
    gets one colour for both."""
    colour = {t: (40 + 9 * i, 60 + 5 * i, 200 - 7 * i) for i, t in enumerate(THEMES)}
    for a, b in same:
        colour[b] = colour[a]
    return colour


def flat_difference(ca, cb):
    """check.py's difference() for two previews of one flat colour each: in every region the
    mean difference per channel is the gap between the two colours. Pictures pins this to
    what Pillow measures on real JPEG previews."""
    return sum(abs(x - y) for x, y in zip(ca, cb)) / 3


def copy_themes(case):
    """A root holding a copy of every shipped theme's colors.toml, as check.py reads them."""
    root = tempfile.mkdtemp(prefix="theme-switcher-root-")
    case.addCleanup(shutil.rmtree, root, ignore_errors=True)
    for t in THEMES:
        os.makedirs(os.path.join(root, "themes", t))
        shutil.copy(os.path.join(ROOT, "themes", t, "colors.toml"), os.path.join(root, "themes", t))
    return root


class Cases:
    """The colour check's cases, run two ways: Run feeds check.py's colour_rules() the
    differences flat previews measure (no Pillow needed); Pictures draws the previews and runs
    check.py's main() on them (Pillow)."""

    def colour_lines(self, text):
        return [l for l in text.splitlines() if "differs from every other" in l or "one palette" in l]

    def test_mire_and_wick_mire_may_match(self):
        self.draw(same=[("mire", "wick-mire")])
        rc, text = self.run_check()
        self.assertEqual(rc, 0, text)
        lines = self.colour_lines(text)
        self.assertTrue(any(l.startswith("PASS") and "mire and wick-mire" in l for l in lines), text)
        self.assertTrue(all(l.startswith("PASS") for l in lines), text)

    def test_an_undeclared_match_still_fails(self):
        self.draw(same=[("mire", "wick-mire"), ("tidewell", "wick-tidewell")])
        rc, text = self.run_check()
        self.assertEqual(rc, 1, text)
        self.assertIn("FAIL  every preview differs from every other in the theme's colours "
                      "(closest: tidewell and wick-tidewell, 0.0", text)

    def test_two_unrelated_themes_that_match_still_fail(self):
        self.draw(same=[("nord", "rime")])
        rc, text = self.run_check()
        self.assertEqual(rc, 1, text)
        self.assertIn("closest: nord and rime, 0.0", text)

    def test_the_copied_themes_pass_as_shipped(self):
        root = copy_themes(self)
        self.draw(same=[("mire", "wick-mire")])
        rc, text = self.run_check(root)
        self.assertEqual(rc, 0, text)
        self.assertIn("PASS  mire and wick-mire may match: one palette on purpose (their colors.toml equal)", text)

    def test_a_declared_pair_whose_palettes_part_fails(self):
        root = copy_themes(self)
        path = os.path.join(root, "themes", "wick-mire", "colors.toml")
        with open(path) as f:
            text = f.read()
        self.assertIn('primary = "#b8e05a"', text)
        with open(path, "w") as f:
            f.write(text.replace('primary = "#b8e05a"', 'primary = "#b8e05b"', 1))
        self.draw(same=[("mire", "wick-mire")])
        rc, text = self.run_check(root)
        self.assertEqual(rc, 1, text)
        self.assertIn("FAIL  mire and wick-mire may match: one palette on purpose (their colors.toml differ)", text)


class Run(Cases, unittest.TestCase):
    """check.py's colour rules (colour_rules: the declared pair, its palettes, the closest other
    pair) on the differences of flat stand-in previews. Needs no Pillow."""

    def draw(self, same=()):
        colour = flat_colours(same)
        self.diffs = {(a, b): flat_difference(colour[a], colour[b])
                      for a, b in itertools.combinations(sorted(THEMES), 2)}

    def run_check(self, root=None):
        lines, fails = [], []

        def check(ok, what):
            lines.append(f"{'PASS' if ok else 'FAIL'}  {what}")
            if not ok:
                fails.append(what)

        CHECK.colour_rules(self.diffs, root or CHECK.ROOT, check)
        return (1 if fails else 0), "\n".join(lines)


class Pictures(Cases, unittest.TestCase):
    """check.py OUTDIR end to end on stand-in previews drawn with Pillow: one flat colour per
    theme. These need Pillow, as check.py does, and fail without it rather than skip, so a pass
    means they ran."""

    def setUp(self):
        if not HAVE_PIL:
            self.fail("Pillow is not installed: check.py and these tests need it (python3-pil, python-pillow)")
        self.out = tempfile.mkdtemp(prefix="theme-switcher-check-")
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)
        os.makedirs(os.path.join(self.out, "previews"))

    def draw(self, same=()):
        colour = flat_colours(same)
        for t in THEMES:
            stem = os.path.join(self.out, "previews", f"{t}-0123456789ab")
            Image.new("RGB", (1280, 720), colour[t]).save(stem + ".jpg", quality=95)
            with open(stem + ".json", "w") as f:
                json.dump({"desktop": "composed", "pieces": sorted(CHECK.PIECES), "background": "still",
                           "seconds": 1}, f)
        Image.new("RGB", (1366, 768)).save(os.path.join(self.out, "switcher-1366x768.png"))

    def run_check(self, root=None):
        import sys
        argv = sys.argv
        sys.argv = ["check.py", self.out, "1366x768"]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = CHECK.main(root or CHECK.ROOT)
        finally:
            sys.argv = argv
        return rc, buf.getvalue()

    def test_declared_match_still_requires_a_complete_preview(self):
        self.draw(same=[("mire", "wick-mire")])
        metadata = os.path.join(self.out, "previews", "wick-mire-0123456789ab.json")
        os.remove(metadata)

        rc, output = self.run_check()

        self.assertEqual(rc, 1, output)
        self.assertIn("FAIL  wick-mire: every piece drawn (missing ", output)
        self.assertIn("PASS  mire and wick-mire may match: one palette on purpose", output)

    def test_flat_difference_is_what_pillow_measures(self):
        # JPEG keeps a flat colour to within 1 per channel, so two previews' gap may move by up
        # to 2; the verdict against MIN_DIFF must agree, and one colour for both must measure 0.
        self.draw(same=[("mire", "wick-mire")])
        colour = flat_colours(same=[("mire", "wick-mire")])
        ims = {t: Image.open(os.path.join(self.out, "previews", f"{t}-0123456789ab.jpg")).convert("RGB")
               for t in THEMES}
        for a, b in itertools.combinations(sorted(THEMES), 2):
            measured, flat = CHECK.difference(ims[a], ims[b]), flat_difference(colour[a], colour[b])
            with self.subTest(pair=(a, b), measured=measured, flat=flat):
                self.assertAlmostEqual(measured, flat, delta=2.0)
                self.assertEqual(measured >= CHECK.MIN_DIFF, flat >= CHECK.MIN_DIFF)
        self.assertEqual(CHECK.difference(ims["mire"], ims["wick-mire"]), 0.0)

if __name__ == "__main__":
    unittest.main()
