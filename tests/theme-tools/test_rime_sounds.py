"""Rime's ambient sounds (themes/rime/live/world.toml, [sounds] ambient): the configuration
loads without errors, and a sound still made in code says why it is kept (bromigOS#858).

The live layer reads each entry's `file`, `every` and `gain` (live/live/world.py, `_sounds`)
and plays the file only when it exists (`_play`), so a missing or broken file would fail
silently on the desktop. These tests read every file as the player would get it.

A sound remade with the sound-effects workflow (a recipe that is not `kind = "command"`)
needs no note; one still synthesised by theme/tools/synth.py must carry a `note` in
themes/rime/art.toml that says why it is kept.

Nothing is played. Standard library only.

Run: PYTHONPATH=lib python3 -m unittest discover -s tests/theme-tools -p 'test_rime_sounds.py'
"""
import array
import tomllib
import unittest
import wave
from pathlib import Path

RIME = Path(__file__).resolve().parents[2] / "themes" / "rime"
RATE = 22050                 # theme/tools/synth.py RATE: mono, as the other worlds' sounds


def ambient():
    with open(RIME / "live" / "world.toml", "rb") as f:
        return tomllib.load(f).get("sounds", {}).get("ambient", [])


def recipes():
    with open(RIME / "art.toml", "rb") as f:
        assets = tomllib.load(f).get("assets", [])
    made = {}
    for a in assets:
        for out in a.get("outs", []) + ([a["out"]] if "out" in a else []):
            made[out] = a
    return made


class Loads(unittest.TestCase):
    def test_there_are_sounds(self):
        self.assertGreaterEqual(len(ambient()), 1)

    def test_each_entry_is_well_formed(self):
        for a in ambient():
            with self.subTest(a.get("file")):
                self.assertIsInstance(a.get("file"), str)
                lo, hi = a["every"]
                self.assertTrue(0 < lo <= hi, a["every"])
                self.assertTrue(0 < float(a["gain"]) <= 1, a["gain"])

    def test_each_file_is_a_wav_the_player_can_read(self):
        for a in ambient():
            with self.subTest(a["file"]):
                path = RIME / a["file"]
                self.assertTrue(path.is_file(), f"{path} is missing")
                with wave.open(str(path), "rb") as w:
                    self.assertEqual(w.getnchannels(), 1)
                    self.assertEqual(w.getsampwidth(), 2)
                    self.assertEqual(w.getframerate(), RATE)
                    self.assertGreater(w.getnframes(), RATE // 2)      # at least half a second
                    x = array.array("h", w.readframes(w.getnframes()))
                peak = max(abs(v) for v in x)
                self.assertGreater(peak, 0.1 * 32767, "silent")
                self.assertLess(peak, 32767, "clipped")


class Kept(unittest.TestCase):
    def test_every_sound_has_a_recipe(self):
        made = recipes()
        for a in ambient():
            with self.subTest(a["file"]):
                self.assertIn(a["file"], made)

    def test_code_based_sounds_say_why_they_are_kept(self):
        made = recipes()
        for a in ambient():
            r = made[a["file"]]
            if r.get("kind") != "command":
                continue                                  # remade by the workflow: no note needed
            with self.subTest(a["file"]):
                self.assertIn("theme/tools/synth.py", " ".join(r.get("run", [])))
                note = r.get("note", "")
                self.assertIn("bromigOS#858", note)
                self.assertIn("sound-effects workflow", note)


if __name__ == "__main__":
    unittest.main()
