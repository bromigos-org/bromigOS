"""The graphical installer's look (look.py, issue #262): the rounded Ghost UI, from the same tokens
as the welcome tour. installer_css(), rendered for a world's colours, rounds the cards, buttons
and progress bar with bromigos_ghostui.RADIUS, sets the Ghost UI's sans family, takes its
colours from that world (never the Wick's when the world has its own), and in high contrast has
solid edges and no glow. No GTK needed: the stylesheet is plain text.

  python -m unittest test_gui_style
"""
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"))
sys.path.insert(0, str(ROOT / "desktop/lib"))

import bromigos_ghostui as G  # noqa: E402
from bromigos_installer import look  # noqa: E402

GUI = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso/bromigos_installer/gui.py"


def world(name):
    """A theme's colour roles as the installer gets them (colors.toml: the top level and [colors])."""
    doc = tomllib.loads((ROOT / "themes" / name / "colors.toml").read_text())
    c = {k: v for k, v in doc.items() if isinstance(v, str)}
    c.update(doc.get("colors", {}))
    return c


def rules(css):
    """[(selector, {property: value})] for every rule, in order."""
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        props = {}
        for decl in body.split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props[k.strip()] = v.strip()
        out.append((" ".join(sel.split()), props))
    return out


def prop(css, selector, name):
    """The last value `name` has in a rule whose selector list holds `selector`, or None."""
    val = None
    for sel, props in rules(css):
        if selector in [s.strip() for s in sel.split(",")] and name in props:
            val = props[name]
    return val


class GhostShapes(unittest.TestCase):
    def setUp(self):
        self.c = world("rime")
        self.css = look.installer_css(self.c)
        self.t = G.tokens(self.c)

    def test_cards_buttons_and_progress_are_rounded(self):
        r = G.RADIUS
        want = {
            ".bi-card": r["cardLarge"], ".dg-card": r["cardLarge"], ".dg-panel": r["cardLarge"],
            ".dg-guide": r["cardLarge"], ".dg-check-card": r["card"], ".dg-railrow": r["md"],
            ".bi-big": r["pill"], ".dg-chip": r["pill"], "button.dg-edit": r["pill"],
            "progressbar > trough": r["pill"], "progressbar > trough > progress": r["pill"],
        }
        for sel, px in want.items():
            self.assertEqual(prop(self.css, sel, "border-radius"), f"{px}px", sel)
        self.assertNotRegex(self.css, r"border-radius:\s*0[;\s]", "nothing square is left")

    def test_type_is_the_ghost_ui_family_without_wide_spacing(self):
        self.assertIn(G.FAMILY, prop(self.css, "window label", "font-family"))
        self.assertIn(G.FAMILY, prop(self.css, ".bi-heading", "font-family"))
        self.assertEqual(prop(self.css, ".bi-heading", "font-weight"), str(G.TYPE["display"][1]))
        self.assertEqual(prop(self.css, ".bi-heading", "letter-spacing"), f"{G.TYPE['display'][3]}em")
        for sel, props in rules(self.css):
            ls = props.get("letter-spacing")
            if ls:
                self.assertLessEqual(float(ls.rstrip("em")), 0.07, f"{sel}: letter-spacing {ls}")
        self.assertIn(G.MONO, prop(self.css, "textview", "font-family"), "the log is data: mono")

    def test_colours_are_the_worlds_tokens(self):
        t = self.t
        self.assertEqual(prop(self.css, "window", "background-color"), t["canvas"])
        self.assertEqual(prop(self.css, ".bi-card", "background-color"), t["s1"])
        self.assertEqual(prop(self.css, "button.suggested-action", "background-color"), t["accent"])
        self.assertEqual(prop(self.css, "progressbar > trough > progress", "background-color"), t["accent"])
        self.assertEqual(t["accent"], self.c["primary"])
        self.assertNotIn(G.WICK["primary"], self.css, "the Wick's green in another world's installer")

    def test_high_contrast_has_solid_edges_and_no_glow(self):
        hc = look.installer_css(self.c, True)
        edge = f"2px solid {self.t['ink3']}"
        for sel in (".bi-card", ".dg-card", ".dg-panel", "button.bi-big", ".dg-chip", "progressbar > trough"):
            self.assertEqual(prop(hc, sel, "border"), edge, sel)
        self.assertEqual(prop(hc, "progressbar > trough > progress", "box-shadow"), "none")
        self.assertEqual(prop(hc, ".bi-card", "box-shadow"), "none")
        self.assertEqual(prop(hc, ".bi-card", "border-radius"), f"{G.RADIUS['cardLarge']}px", "still rounded")
        self.assertEqual(prop(self.css, ".bi-card", "border"), "none", "borderless without high contrast")

    def test_every_world_renders(self):
        for d in sorted((ROOT / "themes").iterdir()):
            if (d / "colors.toml").exists():
                css = look.installer_css(world(d.name))
                self.assertEqual(css.count("{"), css.count("}"), d.name)

    def test_fallback_is_rounded_too(self):
        css = look.fallback_css(self.c)
        self.assertIn(G.FAMILY, prop(css, "*", "font-family"))
        self.assertEqual(prop(css, "button", "border-radius"), f"{G.RADIUS['pill']}px")
        self.assertEqual(prop(css, "entry", "border-radius"), f"{G.RADIUS['md']}px")
        self.assertNotRegex(css, r"border-radius:\s*0[;\s]")

    def test_the_window_loads_it_over_driftglass(self):
        """glass.css styles some of the same parts square: the installer's sheet comes after it."""
        css = look.window_css(self.c, False, "/*settings*/", "/*glass*/")
        self.assertEqual(css, "/*settings*/" + "/*glass*/" + look.installer_css(self.c, False))
        src = GUI.read_text()
        self.assertIn("look.window_css(c, hc, settings_css(c, self.server_look), glass.css(c, hc)", src)
        self.assertIn("from .look import installer_css", src)
        self.assertIn("look.square_fallback_css(c) if server else look.fallback_css(c)", src)

    def test_heading_size_is_the_display_token(self):
        px = G.TYPE["display"][0]
        self.assertEqual(prop(self.css, ".bi-heading", "font-size"), f"{px / G.TYPE['body'][0]:.3g}em")
        self.assertNotIn("1.9em", [v for s, p in rules(self.css) if s == ".bi-heading" for v in p.values()])

    def test_rows_and_fields_are_readable(self):
        """Lists, their titles and a drop-down's value and arrow in the world's ink, with an
        edge in high contrast (they were near black on the dark floor without Settings' sheet)."""
        t = self.t
        self.assertEqual(prop(self.css, "row .title", "color"), t["ink"])
        self.assertEqual(prop(self.css, "row.combo label", "color"), t["ink"])
        self.assertEqual(prop(self.css, "row.combo image", "color"), t["ink2"])
        hc = look.installer_css(self.c, True)
        self.assertEqual(prop(hc, "row.combo label", "color"), t["ink"])
        self.assertEqual(prop(hc, "row.combo image", "color"), t["ink"])
        self.assertEqual(prop(hc, "row .subtitle", "color"), t["ink"])
        self.assertEqual(prop(hc, ".boxed-list", "border"), f"2px solid {t['ink3']}")


class ServerKeepsItsLook(unittest.TestCase):
    """bromigOS Server shares the window, and keeps the square look it had before #262."""

    def setUp(self):
        self.c = world("rime")

    def test_server_sheet_is_the_square_one_before_driftglass(self):
        css = look.window_css(self.c, False, "/*settings*/", "/*glass*/", server=True)
        self.assertEqual(css, "/*settings*/" + look.square_css(self.c, False) + "/*glass*/")
        self.assertNotIn(G.FAMILY, css)
        sq = look.square_css(self.c, False)
        self.assertEqual(prop(sq, "progressbar > trough", "border-radius"), "0")
        self.assertEqual(prop(sq, ".bi-heading", "font-size"), "1.9em")
        self.assertEqual(prop(sq, ".bi-heading", "letter-spacing"), "0.14em")
        self.assertIsNone(prop(sq, ".bi-card", "border-radius"))
        self.assertEqual(prop(look.square_css(self.c, True), ".bi-card", "border"), f"1px solid rgba("
                         + ",".join(str(int(self.c["dim"].lstrip("#")[i:i + 2], 16)) for i in (0, 2, 4)) + ",1)")

    def test_server_fallback_is_the_old_square_one(self):
        css = look.square_fallback_css(self.c)
        self.assertIn('"Geist Mono", monospace', prop(css, "*", "font-family"))
        self.assertEqual(prop(css, "button", "border-radius"), "0")

    def test_the_window_picks_by_edition(self):
        """The look follows the edition: chosen on restyle, again when the edition changes, and
        the Server's headings stay in capitals."""
        src = GUI.read_text()
        self.assertIn("self.server_look = server.is_server(self.a)", src)
        self.assertIn("if server.is_server(self.a) != self.server_look:", src)
        self.assertIn('head.upper() if self.server_look else head', src)


if __name__ == "__main__":
    unittest.main()
