"""The panels' tests measure text, so they need a font that draws it. bromigos-widgets' check()
runs with only its makedepends and checkdepends installed: the packages workflow builds with
makepkg --nodeps (.github/workflows/packages.yml, "makepkg the changed packages"), so gtk3 and
the font it brings are not there, and the panels' font, Geist Mono, is the AUR's. With no font
Pango draws a missing-glyph box for every letter, wider than the letter, and on bromigOS#1039
test_fit_content, test_storage_names and test_plugin_media failed with text "past the panel's
edge". This test fails first, and says why: Pango finds no glyph for the panels' words."""
import unittest

import cairo

import plugintest  # noqa: F401  (the import path)
import draw as D  # noqa: E402

# what those tests drew past the edges with no font, as the panels write it
WORDS = ["3.2 TB / 5.5 TB USED", "NVME0N1P2 · BTRFS · 702.0 GB OF 1.8 TB", "WAITING ON YOUR REVIEW · 20",
         "FINISHED · 11 · 7 OK · 2 FAILED", "GUIDE", "abcdefghijklmnopqrstuvwxyz 0123456789 %:()-"]


class AFontDrawsThePanelsWords(unittest.TestCase):
    def test_every_letter_has_a_glyph(self):
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8))
        for weight in ("regular", "medium", "bold"):
            for s in WORDS:
                lay = D.layout(cr, s, size=12, weight=weight)
                self.assertEqual(lay.get_unknown_glyphs_count(), 0,
                                 f"no font draws {s!r} ({weight}): Pango finds no glyph for it, so every "
                                 "panel's text is measured as missing-glyph boxes. In check(), a font from "
                                 "Arch's repositories must be in packaging/bromigos-widgets/PKGBUILD's "
                                 "checkdepends (adwaita-fonts, gtk3's own)")


if __name__ == "__main__":
    unittest.main()
