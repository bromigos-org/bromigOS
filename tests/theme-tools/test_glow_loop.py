"""theme/tools/glow-loop.py --fade: a loop whose glow runs off the raw frame (Cinder's smoke,
rising out of the top of its clip) fades to black at that edge, and only there, instead of
ending at a hard line.

The clips are made here with ffmpeg's own test sources, and run through the real ffmpeg.

Run: python3 -m unittest discover -s tests/theme-tools
"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

TOOL = Path(__file__).resolve().parents[2] / "theme" / "tools" / "glow-loop.py"
spec = importlib.util.spec_from_file_location("glow_loop", TOOL)
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

W, H = 320, 180


def clip(path, box):
    """3 s of black with a white box (x, y, w, h) on it: the glow."""
    x, y, w, h = box
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r=16:d=3",
                    "-vf", f"drawbox=x={x}:y={y}:w={w}:h={h}:color=white:t=fill", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-crf", "10", path], check=True)


def run(raw, out, *extra):
    return subprocess.run([sys.executable, str(TOOL), raw, out, *extra], capture_output=True, text=True, check=True).stdout


def frames(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout
    w, h = map(int, out.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


class Weights(unittest.TestCase):
    def test_an_edge_named_goes_to_black_and_the_rest_stays_whole(self):
        f = G.fade_weights(100, 80, ["top"], 0.25)
        self.assertEqual(f[0].max(), 0.0)                     # the top row is black
        self.assertTrue(np.all(f[20:] == 1.0))                # below the span, untouched
        self.assertTrue(np.all(np.diff(f[:21, 50]) >= 0))     # rising smoothly, never back down
        self.assertTrue(np.all(f[:, 0] == f[:, 50]))          # left and right not faded

    def test_no_edges_is_no_change(self):
        self.assertTrue(np.all(G.fade_weights(64, 36, [], 0.15) == 1.0))

    def test_every_edge(self):
        f = G.fade_weights(100, 80, ["top", "bottom", "left", "right"], 0.2)
        self.assertEqual(max(f[0].max(), f[-1].max(), f[:, 0].max(), f[:, -1].max()), 0.0)
        self.assertEqual(f[40, 50], 1.0)

    def test_only_the_edges_the_glow_reaches(self):
        ys, xs = np.array([0, 10]), np.array([20, 40])      # lit from the top row down, away from the sides
        self.assertEqual(G.touching(xs, ys, 4, 320, 180, 12, 7), ["top"])
        ys, xs = np.array([5, 44]), np.array([0, 79])       # to the bottom row and both sides, at scale 4
        self.assertEqual(G.touching(xs, ys, 4, 320, 180, 12, 7), ["bottom", "left", "right"])


class Loop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.raw = str(self.d / "raw.mp4")
        clip(self.raw, (100, 0, 120, 80))                   # lit up to the top row, black around the rest

    def tearDown(self):
        self.tmp.cleanup()

    def test_without_fade_the_loop_ends_at_a_hard_top_edge(self):
        out = str(self.d / "plain.mp4")
        run(self.raw, out)
        f = frames(out)
        self.assertGreater(f[:, 0].max(), 200)              # the bug the option is for

    def test_fade_darkens_the_top_and_leaves_the_rest(self):
        plain, soft = str(self.d / "plain.mp4"), str(self.d / "soft.mp4")
        run(self.raw, plain)
        said = run(self.raw, soft, "--fade", "0.3")
        self.assertIn("top faded", said)
        a, b = frames(plain), frames(soft)
        self.assertEqual(a.shape, b.shape)
        self.assertLess(b[:, 0].max(), 12)                  # black at the top row
        mid = a.shape[1] // 2
        self.assertLess(b[:, 3].mean(), a[:, 3].mean() / 4)  # still dim just under it
        bottom = a.shape[1] - 1
        self.assertLess(abs(b[:, bottom].mean() - a[:, bottom].mean()), 2)   # the bottom (it has a margin) as it was
        self.assertLess(abs(b[:, mid:, 0].mean() - a[:, mid:, 0].mean()), 2)  # so is the left edge
        self.assertGreater(b[:, mid].max(), 200)            # the glow itself still bright

    def test_fade_with_no_edge_reached_changes_nothing(self):
        raw = str(self.d / "inside.mp4")
        clip(raw, (100, 50, 120, 80))
        plain, soft = str(self.d / "plain.mp4"), str(self.d / "soft.mp4")
        run(raw, plain)
        said = run(raw, soft, "--fade")
        self.assertNotIn("faded", said)
        self.assertTrue(np.array_equal(frames(plain), frames(soft)))

    def test_stacked_fades_the_matte_too(self):
        out = str(self.d / "stacked.mp4")
        said = run(self.raw, out, "--stacked", "0.1", "0.5", "--fade", "0.3")
        self.assertIn("top faded", said)
        f = frames(out)
        h = f.shape[1] // 2
        colour, matte = f[:, :h], f[:, h:]
        self.assertLess(colour[:, 0].max(), 12)
        self.assertLess(matte[:, 0].max(), 12)              # nothing to cover at the top: the water shows
        self.assertGreater(matte[:, h // 2].max(), 200)     # the body still opaque


if __name__ == "__main__":
    unittest.main()
