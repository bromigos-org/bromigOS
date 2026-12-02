"""What issue #262's Ghost UI look leaves alone (look.py): the live welcome card keeps its square
sheet, bromigOS Server's layout isn't changed by a font DPI the installer sets, the welcome card
and the Server never import bromigos_ghostui (and the desktop edition falls back to the square
sheet without it), and the desktop edition's row subtitles read at full strength. No GTK needed.

  python -m unittest test_gui_scope
"""
import ast
import contextlib
import io
import json
import subprocess
import sys
import textwrap
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(ROOT / "desktop/lib"))

import bromigos_ghostui as G  # noqa: E402
from bromigos_installer import look  # noqa: E402
from test_gui_style import prop, world  # noqa: E402

PKG = LIB / "bromigos_installer"


class WelcomeCardKeepsItsLook(unittest.TestCase):
    def test_card_sheet_is_the_square_one(self):
        c = world("rime")
        css = look.welcome_card_css(c, "SETTINGS")
        self.assertEqual(css, "SETTINGS" + look.square_css(c))
        self.assertNotIn("border-radius: 999", css)
        self.assertNotIn(G.FAMILY, css)

    def test_card_never_loads_the_ghost_sheet(self):
        tree = ast.parse((PKG / "welcome.py").read_text())
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
        names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertNotIn("installer_css", names)
        self.assertNotIn("window_css", names)
        self.assertIn("welcome_card_css", names)

    def test_card_asks_for_the_square_fallback(self):
        src = (PKG / "welcome.py").read_text()
        self.assertIn("settings_css(c, server=True)", src)


class ServerLayoutUntouched(unittest.TestCase):
    def test_installer_sets_font_dpi_only_for_larger_text(self):
        """The session's font DPI is shared by both editions: the only place gui.py sets it is
        the first step's Larger text, as before #262."""
        src = (PKG / "gui.py").read_text()
        self.assertEqual(src.count('set_property("gtk-xft-dpi"'), 1)
        larger = src[src.index('set_property("gtk-xft-dpi"') - 400:src.index('set_property("gtk-xft-dpi"')]
        self.assertIn("self._dpi", larger)


class WithoutGhostUI(unittest.TestCase):
    """The live welcome card and bromigOS Server open without bromigos_ghostui; without it the
    desktop edition falls back to the square sheet and says so once."""

    def setUp(self):
        self.c = world("rime")
        saved = list(look._ghostui)
        look._ghostui.clear()                       # not imported yet, as when the installer starts
        self.addCleanup(lambda: (look._ghostui.clear(), look._ghostui.extend(saved)))

    def test_card_and_server_never_import_it(self):
        look.welcome_card_css(self.c, "S")
        look.square_fallback_css(self.c)
        look.window_css(self.c, False, "S", "G", server=True)
        look.window_css(self.c, True, "S", "G", server=True)
        self.assertEqual(look._ghostui, [], "the card or the Server asked for bromigos_ghostui")
        self.assertNotIn("import bromigos_ghostui", (PKG / "welcome.py").read_text())
        tree = ast.parse((PKG / "look.py").read_text())
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertNotIn("bromigos_ghostui", [a.name for n in top for a in n.names], "imported at module level")

    def test_square_paths_build_when_it_is_hidden(self):
        err = io.StringIO()
        with mock.patch.dict(sys.modules, {"bromigos_ghostui": None}), contextlib.redirect_stderr(err):
            card = look.welcome_card_css(self.c, "S")
            srv = look.window_css(self.c, False, "S", "G", server=True)
            desk = look.window_css(self.c, False, "S", "G")
            desk_hc = look.window_css(self.c, True, "S", "G")
            base = look.fallback_css(self.c)
            with self.assertRaises(ImportError):
                look.installer_css(self.c)
        self.assertEqual(card, "S" + look.square_css(self.c))
        self.assertEqual(srv, "S" + look.square_css(self.c, False) + "G")
        self.assertEqual(desk, srv, "the desktop edition falls back to the square sheet")
        self.assertEqual(desk_hc, "S" + look.square_css(self.c, True) + "G")
        self.assertEqual(base, look.square_fallback_css(self.c))
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("square look", lines[0])


class StartsWithoutGhostUI(unittest.TestCase):
    """The same in a fresh Python, where bromigos_ghostui is blocked before look is imported, as
    on a medium without it: importing look doesn't fail, the welcome card's and the Server's square
    sheets build, and the desktop edition falls back to the square sheet."""

    def test_import_and_square_paths_in_a_fresh_process(self):
        code = textwrap.dedent(f"""
            import json, sys
            sys.modules["bromigos_ghostui"] = None          # blocked before anything imports it
            sys.path.insert(0, {str(LIB)!r})
            assert "bromigos_ghostui" not in [m for m, v in sys.modules.items() if v is not None]
            from bromigos_installer import look
            c = json.loads({json.dumps(world("rime"))!r})
            out = dict(
                card=look.welcome_card_css(c, "S") == "S" + look.square_css(c),
                server=look.window_css(c, False, "S", "G", server=True) == "S" + look.square_css(c, False) + "G",
                server_hc=look.window_css(c, True, "S", "G", server=True) == "S" + look.square_css(c, True) + "G",
                server_base=look.square_fallback_css(c).startswith("* {{"),
                desktop=look.window_css(c, False, "S", "G") == "S" + look.square_css(c, False) + "G",
                base=look.fallback_css(c) == look.square_fallback_css(c),
                ghostui=look.ghostui())
            print(json.dumps(out))
        """)
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = json.loads(p.stdout)
        self.assertEqual(got, dict(card=True, server=True, server_hc=True, server_base=True, desktop=True,
                                   base=True, ghostui=None))
        lines = p.stderr.splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("square look", lines[0])


class HelperTextReads(unittest.TestCase):
    def test_row_subtitles_are_not_dimmed(self):
        """libadwaita dims row subtitles (opacity 0.55); the Ghost sheet shows them at ink2, undimmed."""
        for hc in (False, True):
            css = look.installer_css(world("rime"), hc)
            self.assertEqual(prop(css, "row .subtitle", "opacity"), "1")


if __name__ == "__main__":
    unittest.main()
