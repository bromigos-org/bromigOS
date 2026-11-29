"""The Ghost UI's token layer (bromigos_ghostui; docs/DRIFTGLASS.md, "Shape and type"): every
world makes readable tokens from its own roles, the names are GHOST_UI.md's, the stylesheet
parses, and the face set is exactly the public roster's. With GTK 4 the stylesheet is parsed
too; without it those checks skip.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_ghostui.py'
"""
import os
import re
import sys
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tools", "privacy"))

import bromigos_ghostui as G  # noqa: E402
import bromigos_ghostwords as W  # noqa: E402

THEMES = os.path.join(ROOT, "themes")
FACES = os.path.join(DESKTOP, "art", "ghosts", "faces")
# GHOST_UI.md's names (lib/src/design/ghost_tokens.dart GhostPalette, GhostRadius, GhostType)
SPEC_COLOURS = {"canvas", "side", "s1", "s2", "s3", "ink", "ink2", "ink3", "accent", "accentText", "onAccent",
                "accentTint", "done", "amber", "amberText", "onAmber", "amberTint", "red", "redText", "redTint",
                "info", "ring", "lineSoft", "tipBg", "tipFg", "scrim", "stage"}
SPEC_RADII = {"xs", "sm", "md", "row", "card", "cardLarge", "composer", "sheet", "pill"}
SPEC_TYPE = {"display", "title", "cardTitle", "rowTitle", "body", "secondary", "small", "label", "section",
             "caption", "callsign", "micro", "data"}


def world(name):
    """A theme's colours with every name resolved (as palette.json has them)."""
    with open(os.path.join(THEMES, name, "colors.toml"), "rb") as f:
        c = tomllib.load(f)
    flat = {k: v for k, v in c.items() if isinstance(v, str)}
    flat.update({k: v for k, v in (c.get("colors") or {}).items() if isinstance(v, str)})

    def res(v, seen=()):
        return v if v.startswith("#") else res(flat[v], seen + (v,))
    return {k: res(v) for k, v in flat.items()}


def worlds():
    return sorted(d for d in os.listdir(THEMES) if os.path.isfile(os.path.join(THEMES, d, "colors.toml")))


class TokensTest(unittest.TestCase):
    def test_the_spec_names(self):
        self.assertEqual(set(G.tokens()), SPEC_COLOURS)
        self.assertEqual(set(G.RADIUS), SPEC_RADII)
        self.assertEqual(set(G.TYPE), SPEC_TYPE)
        self.assertEqual([r for r, v in G.TYPE.items() if v[4]], ["data"], "mono is for data only")

    def test_every_world_reads(self):
        self.assertEqual(len(worlds()), 11)
        for name in worlds():
            t = G.tokens(world(name))
            for fg, bg, ratio in G.FLOORS:
                self.assertGreaterEqual(G.contrast(t[fg], t[bg]), ratio - 0.01, f"{name}: {fg} on {bg}")
            # the surfaces step up from the floor, each a little lighter
            lum = [G.luminance(t[k]) for k in ("canvas", "s1", "s2", "s3")]
            self.assertEqual(lum, sorted(lum), name)

    def test_worlds_make_their_own(self):
        """No world wears the Wick's surfaces: they follow the theme's panel and white."""
        wick = G.tokens(world("wick"))
        for name in ("cinder", "deepvein", "rime", "tidewell"):
            t = G.tokens(world(name))
            self.assertNotEqual(t["s1"], wick["s1"], name)
            self.assertEqual(t["accent"], world(name)["primary"])
            self.assertEqual(t["ink"], world(name)["white"])

    def test_the_wick_is_near_the_design(self):
        """The Wick lands near the approved design's own palette (v1.css: --app #060b07,
        --ink3 #74876f), so the design reads the same on the default theme."""
        t = G.tokens(world("wick"))
        self.assertEqual(t["canvas"], "#060b06")
        self.assertEqual(t["ink3"], world("wick")["muted"])
        self.assertEqual(t["amber"], "#d4af37")

    def test_the_stylesheet_names_every_token(self):
        text = G.css(world("mire"))
        for name in SPEC_COLOURS:
            self.assertIn(f"@define-color ghost_{name} ", text)
        self.assertIn("border-radius: 999px", text)
        self.assertNotIn("@keyframes", G.css(world("mire"), still=True), "reduced motion: no loops")
        self.assertIn("2px solid @ghost_ink3", G.css(world("mire"), hc=True))
        for used in set(re.findall(r"@ghost_([A-Za-z0-9]+)", text)):
            self.assertIn(used, SPEC_COLOURS, f"@ghost_{used} isn't a token")

    def test_the_stylesheet_parses(self):
        try:
            import gi
            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("no GTK 4 here")
        import bromigos_popup as P
        for text in (G.css(world("wick")), G.css(world("lowtown"), hc=True, still=True),
                     P.ghost_css(world("sunder"))):
            errors = []
            prov = Gtk.CssProvider()
            prov.connect("parsing-error", lambda _p, sec, err: errors.append(err.message))
            prov.load_from_string(text)
            self.assertEqual(errors, [])


class BoardTokensTest(unittest.TestCase):
    def test_the_boards_tokens_are_current(self):
        """board/web/styles/tokens.css carries the same tokens (tools/board/ghost-tokens.py)."""
        import subprocess
        tool = os.path.join(ROOT, "tools", "board", "ghost-tokens.py")
        r = subprocess.run([sys.executable, tool, "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class FacesTest(unittest.TestCase):
    def test_exactly_the_public_roster(self):
        want = {f"{gid}-{s}.webp" for gid in W.ROSTER for s in (64, 128)}
        self.assertEqual(set(os.listdir(FACES)), want)

    def test_no_private_name(self):
        import private_words as P
        words = P.Finder()
        for f in os.listdir(FACES):
            self.assertIsNone(words.search(f.replace("_", " ").replace("-", " ")), f)

    def test_face_paths(self):
        self.assertTrue(G.face_path("redline", 40).endswith("redline-64.webp"))
        self.assertTrue(G.face_path({"id": "redline", "roster": "public"}, 224).endswith("redline-128.webp"))
        self.assertIsNone(G.face_path("not_a_public_ghost"))
        self.assertIsNone(G.face_path({"id": "redline", "roster": "private"}), "only the public roster's")
        self.assertEqual(set(G.roster_faces()), set(W.ROSTER))

    def test_roles_are_the_public_rosters(self):
        import json
        import private_words as P
        with open(os.path.join(os.path.dirname(FACES), "roster.json"), encoding="utf-8") as f:
            text = f.read()
        doc = json.loads(text)
        self.assertEqual({g["id"] for g in doc["ghosts"]}, set(W.ROSTER))
        for g in doc["ghosts"]:
            self.assertEqual(set(g) - {"id", "callsign", "role", "specialties"}, set(), g["id"])
        self.assertIsNone(P.Finder().search(text))
        self.assertEqual(G.role("redline"), "coder")
        self.assertEqual(G.role("REDLINE"), "coder", "a row's callsign finds it too")
        self.assertEqual(G.role("vector"), "lead")
        self.assertEqual(G.role("not_a_public_ghost"), "")

    def test_sizes(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow")
        for f in os.listdir(FACES):
            size = int(f.rsplit("-", 1)[1].split(".")[0])
            with Image.open(os.path.join(FACES, f)) as im:
                self.assertEqual(im.size, (size, size), f)


if __name__ == "__main__":
    unittest.main()
