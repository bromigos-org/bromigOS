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


# What every shipped world's colors.toml defines (docs/theming.md, "colors.toml"): the templates use
# every role, the four [colors] names and the [terminal] and [qt] tables, and rendering stops at the
# first name a theme doesn't define.
ROLES = ("background", "void", "panel", "selection", "primary", "soft", "dim", "text", "muted", "faint", "warn",
         "danger", "warn_surface", "danger_surface", "danger_text")
NAMED = ("cyan", "gold", "white", "rust")
TERMINAL = ("foreground", "background", *(f"color{i}" for i in range(16)))
DEFAULT = "wick"   # the default world (docs/theming.md); every surface falls back to it


class TokensTest(unittest.TestCase):
    def test_the_spec_names(self):
        self.assertEqual(set(G.tokens()), SPEC_COLOURS)
        self.assertEqual(set(G.RADIUS), SPEC_RADII)
        self.assertEqual(set(G.TYPE), SPEC_TYPE)
        self.assertEqual([r for r, v in G.TYPE.items() if v[4]], ["data"], "mono is for data only")

    def test_every_shipped_world_is_whole(self):
        """Every folder in themes/ is a world, and a whole one: its colours resolve to #rrggbb with
        every role, name and table the templates use, its theme.toml (when it has one) says a name
        and dark or light, and no two worlds share a name. How many there are is whatever is
        shipped: a new world is checked by the same rules, never counted against a number."""
        folders = sorted(d for d in os.listdir(THEMES) if os.path.isdir(os.path.join(THEMES, d)))
        self.assertEqual(worlds(), folders, "a folder in themes/ without colors.toml is no world")
        self.assertIn(DEFAULT, worlds())
        names = {}
        for name in worlds():
            with self.subTest(world=name):
                self.assertRegex(name, r"^[a-z][a-z0-9-]*$", "a world's id is its folder name")
                with open(os.path.join(THEMES, name, "colors.toml"), "rb") as f:
                    c = tomllib.load(f)
                resolved = world(name)
                for role in ROLES + NAMED:
                    self.assertRegex(resolved.get(role, ""), r"^#[0-9a-fA-F]{6}$", role)
                self.assertEqual(set(ROLES) & set(c.get("colors") or {}), set(), "a name is a role or a [colors] name, not both")
                self.assertLessEqual(set(TERMINAL), set(c.get("terminal") or {}), "[terminal]")
                self.assertTrue(c.get("qt"), "[qt]")
                meta = {}
                if os.path.isfile(os.path.join(THEMES, name, "theme.toml")):
                    with open(os.path.join(THEMES, name, "theme.toml"), "rb") as f:
                        meta = tomllib.load(f)
                self.assertIn(meta.get("mode", "dark"), ("dark", "light"))
                shown = meta.get("name", name)
                self.assertTrue(isinstance(shown, str) and shown.strip())
                self.assertNotIn(shown.casefold(), names, f"{name} shares its name with {names.get(shown.casefold())}")
                names[shown.casefold()] = name

    def test_the_worlds_this_file_names_are_shipped(self):
        for name in ("wick", "mire", "cinder", "deepvein", "rime", "tidewell", "lowtown", "sunder"):
            self.assertIn(name, worlds())

    def test_every_world_reads(self):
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
    def test_only_the_casts_portraits(self):
        # a portrait per cast id as it is made (tools/ghost-faces/make.py); a ghost with none shows its job's mark
        for f in os.listdir(FACES):
            gid, size = f.rsplit("-", 1)
            self.assertIn(gid, W.CAST, f)
            self.assertIn(size, ("64.webp", "128.webp"), f)

    def test_no_private_name(self):
        import private_words as P
        words = P.Finder()
        for f in os.listdir(FACES):
            self.assertIsNone(words.search(f.replace("_", " ").replace("-", " ")), f)

    def test_face_paths(self):
        self.assertTrue(G.face_path("vector", 40).endswith("vector-64.webp"))
        self.assertTrue(G.face_path({"id": "vector", "roster": "cast"}, 224).endswith("vector-128.webp"))
        self.assertIsNone(G.face_path("not_a_ghost"))
        self.assertIsNone(G.face_path({"id": "vector", "roster": "private"}), "only the cast's")
        # an old lore callsign is the new ghost of its old role, and wears that ghost's portrait, not its own
        self.assertEqual(G.face_path("redline"), G.face_path("builder"))
        self.assertEqual(set(G.roster_faces()), {f.rsplit("-", 1)[0] for f in os.listdir(FACES)})

    def test_jobs_and_marks(self):
        self.assertEqual(G.role("builder"), "Builder")
        self.assertEqual(G.role("Builder · Max"), "Builder", "a row's name finds it too")
        self.assertEqual(G.role("REDLINE"), "Builder", "an old lore callsign is its old role's new ghost")
        self.assertEqual(G.role("vector"), "Lead")
        self.assertEqual(G.role("not_a_ghost"), "")
        self.assertEqual(G.monogram(G.known("builder")), "B")
        self.assertEqual(G.monogram(G.known("ci_doctor")), "CD")
        for gid in W.CAST:
            f = G.known(gid)
            self.assertTrue(f["known"] and f["icon"] and G.monogram(f), gid)
        self.assertEqual(G.who(None), "Builder · Max")
        # an old post's author and callsigns: the new ghost, its job's icon, never the old name
        for old, new in (("fandroid", "Builder · Max"), ("FANDROID", "Builder · Max"), ("Governor Voss", "Release · Leo")):
            f = G.known(old)
            self.assertEqual((f["callsign"], f["icon"]), (new, W.CAST[W._cast_id(old)][3]), old)
            self.assertEqual(G.who(old), new)
        self.assertEqual(W.clean("@FANDROID I narrowed agents#1286 to…"), "@Builder · Max I narrowed agents#1286 to…")
        self.assertEqual(G.who(None, "review", "reviewer"), "Reviewer · Ruth")
        self.assertEqual(G.known(None, "schedule", "scout")["callsign"], "Scout · Skye")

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
