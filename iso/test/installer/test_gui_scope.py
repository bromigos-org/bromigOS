"""What issue #262's Ghost UI look leaves alone (look.py): the live welcome card keeps its square
sheet, bromigOS Server's page width isn't changed by a font DPI the installer sets, and the
desktop edition's row subtitles read at full strength. No GTK needed.

  python -m unittest test_gui_scope
"""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(ROOT / "desktop/lib"))

from bromigos_installer import look  # noqa: E402
from test_gui_style import prop, world  # noqa: E402

PKG = LIB / "bromigos_installer"


class WelcomeCardKeepsItsLook(unittest.TestCase):
    def test_card_sheet_is_the_square_one(self):
        c = world("rime")
        css = look.welcome_card_css(c, "SETTINGS")
        self.assertEqual(css, "SETTINGS" + look.square_css(c))
        self.assertNotIn("border-radius: 999", css)
        self.assertNotIn(look.G.FAMILY, css)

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
    def test_page_in_px_only_for_the_desktop_without_dpi(self):
        self.assertTrue(look.page_in_px(-1, server=False))
        self.assertFalse(look.page_in_px(-1, server=True))
        self.assertFalse(look.page_in_px(96 * 1024, server=False))
        self.assertFalse(look.page_in_px(96 * 1024, server=True))

    def test_installer_sets_font_dpi_only_for_larger_text(self):
        """The session's font DPI is shared by both editions: the only place gui.py sets it is
        the first step's Larger text, as before #262."""
        src = (PKG / "gui.py").read_text()
        self.assertEqual(src.count('set_property("gtk-xft-dpi"'), 1)
        larger = src[src.index('set_property("gtk-xft-dpi"') - 400:src.index('set_property("gtk-xft-dpi"')]
        self.assertIn("self._dpi", larger)


class HelperTextReads(unittest.TestCase):
    def test_row_subtitles_are_not_dimmed(self):
        """libadwaita dims row subtitles (opacity 0.55); the Ghost sheet shows them at ink2, undimmed."""
        for hc in (False, True):
            css = look.installer_css(world("rime"), hc)
            self.assertEqual(prop(css, "row .subtitle", "opacity"), "1")


if __name__ == "__main__":
    unittest.main()
