"""theme/tools/synth.py: Cinder's four sounds (furnace, hammer, chain, crow) render, pass the
tool's own level check, and each fits in a binary file this repository accepts.

Nothing is played: the WAVs are written to a temporary folder and read back.

Run: python3 -m unittest discover -s tests/theme-tools
"""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

TOOL = Path(__file__).resolve().parents[2] / "theme" / "tools" / "synth.py"
spec = importlib.util.spec_from_file_location("synth", TOOL)
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

CINDER = ("furnace", "hammer", "chain", "crow")
# the publishing check refuses a binary file over 256 KiB (bromigOS#640: a 12 s furnace was 491 KiB)
CAP = 256 * 1024


class Cinder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, name):
        out = os.path.join(self.tmp.name, f"{name}.wav")
        subprocess.run([sys.executable, str(TOOL), name, out], check=True)
        return out

    def test_each_is_offered(self):
        for name in CINDER:
            self.assertIn(name, S.SOUNDS)

    def test_each_passes_the_level_check_and_fits(self):
        for name in CINDER:
            with self.subTest(name):
                out = self.render(name)
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertEqual(S.check([out]), 0, said.getvalue())
                self.assertLessEqual(os.path.getsize(out), CAP)
                x, rate = S.read(out)
                self.assertEqual(rate, S.RATE)
                self.assertTrue(np.all(np.isfinite(x)))
                self.assertGreater(np.abs(x).max(), 0.1)          # not silence

    def test_the_furnace_loops_without_a_click(self):
        x, _ = S.read(self.render("furnace"))
        self.assertLess(abs(x[0] - x[-1]), 0.05)                    # the seam synth.py check reports

    def test_a_seed_gives_the_same_sound(self):
        for name in CINDER:
            fn, seconds = S.SOUNDS[name]
            a = fn(seconds, np.random.default_rng(7))
            b = fn(seconds, np.random.default_rng(7))
            self.assertTrue(np.array_equal(a, b), name)


if __name__ == "__main__":
    unittest.main()
