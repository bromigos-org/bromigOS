"""Cinder's widget layout (bromigOS#803): Cinder is a colour theme with no layout file of its
own, so it reads the Wick's den (themes/wick/widgets/layout.toml, through
layouts.scene_info). In TOML, keys written after a [[clear]] header belong to that clear
area, so the layout's title, description and archetype must come before the first one.
Read the file as TOML here, as layouts.py does, and check both scopes."""
import os
import sys
import tomllib
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import layouts as L  # noqa: E402

WICK = os.path.join(REPO, "themes", "wick", "widgets", "layout.toml")
LAYOUT_KEYS = ("title", "description", "archetype")
# the den's clear areas as the file has given them since it was written: name, rect, soft
CLEAR = [{"name": "the den's screens and TVs", "rect": [0.385, 0.375, 0.31, 0.51], "soft": False},
         {"name": "the window and the station", "rect": [0.44, 0.0, 0.515, 0.63], "soft": False},
         {"name": "the desk", "rect": [0.385, 0.85, 0.44, 0.15], "soft": True}]


# this checkout's themes, never those of an installed bromigOS or the person's own
@mock.patch.dict(os.environ, {k: os.path.join(HERE, "no-such-folder") for k in ("BROMIGOS_SHARE_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME")})
class CinderLayout(unittest.TestCase):
    def test_cinder_reads_the_wicks_file(self):
        self.assertEqual(os.path.realpath(L.scene_info("cinder")["file"]), os.path.realpath(WICK))

    def test_title_description_and_archetype_are_the_layouts(self):
        with open(WICK, "rb") as f:
            doc = tomllib.load(f)
        self.assertEqual({k: doc.get(k) for k in LAYOUT_KEYS},
                         {"title": "Made for the Wick",
                          "description": "The den as it was meant: the panels on the dark wall, "
                                         "the screens and the window clear",
                          "archetype": "theme"})
        for c in doc["clear"]:
            self.assertEqual([k for k in LAYOUT_KEYS if k in c], [], c["name"])

    def test_the_clear_areas_are_kept(self):
        with open(WICK, "rb") as f:
            doc = tomllib.load(f)
        self.assertEqual([{"name": c["name"], "rect": c["rect"], "soft": bool(c.get("soft"))} for c in doc["clear"]],
                         CLEAR)
        self.assertEqual([sorted(c) for c in doc["clear"]],
                         [["name", "rect"], ["name", "rect"], ["name", "rect", "soft"]])
        self.assertEqual(L.scene_info("cinder")["clear"], CLEAR)

    def test_the_recommended_layout_says_its_description(self):
        r = L.scene_info("cinder")["recommended"]
        self.assertEqual((r["title"], r["archetype"], r["made_for"]), ("Made for the Wick", "theme", "the Wick"))
        self.assertEqual(r["description"],
                         "The den as it was meant: the panels on the dark wall, the screens and the window clear")
        self.assertEqual([w["names"][0] for w in r["widgets"]],
                         ["system", "network", "storage", "workbench", "notes", "nowplaying"])


if __name__ == "__main__":
    unittest.main()
