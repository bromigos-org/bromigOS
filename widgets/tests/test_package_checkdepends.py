"""bromigos-widgets' check() runs these tests with only its makedepends and checkdepends
installed: the packages workflow reads them from `makepkg --printsrcinfo` and builds with
--nodeps (.github/workflows/packages.yml, "makepkg the changed packages"), so gtk3 and the
font it brings (adwaita-fonts) are not there. The panels' font, Geist Mono, is the AUR's.
With no font at all Pango draws missing-glyph boxes, wider than any letter, and
test_fit_content, test_storage_names and test_plugin_media failed on bromigOS#1039 with text
"past the panel's edge". So a font from Arch's repositories must be a checkdepend."""
import os
import re
import unittest

WIDGETS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKGBUILD = os.path.join(os.path.dirname(WIDGETS), "packaging", "bromigos-widgets", "PKGBUILD")


def array(text, name):
    """The quoted words of a bash array `name=(...)` in a PKGBUILD, comments left out."""
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    m = re.search(rf"^{name}=\((.*?)\)", text, re.M | re.S)
    if not m:
        return []
    return [a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", m.group(1))]


class CheckDepends(unittest.TestCase):
    def setUp(self):
        with open(PKGBUILD) as f:
            self.text = f.read()

    def test_the_reader_reads_the_arrays(self):
        self.assertIn("python", array(self.text, "makedepends"))
        self.assertIn("pango", array(self.text, "checkdepends"))

    def test_a_font_is_there_for_the_tests_to_measure(self):
        self.assertIn("adwaita-fonts", array(self.text, "checkdepends"))
        # it is gtk3's own font, so check() measures what an install without Geist Mono shows
        self.assertIn("gtk3", array(self.text, "depends"))


if __name__ == "__main__":
    unittest.main()
