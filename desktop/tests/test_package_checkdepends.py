"""bromigos-desktop's check() runs these tests with only its makedepends and checkdepends
installed: the packages workflow reads them from `makepkg --printsrcinfo` and builds with
--nodeps (.github/workflows/packages.yml, "makepkg the changed packages"). A runtime
`depends` is not there. RenderLimitTest (test_switcher_render.py) starts render.sh's real
headless weston and does not skip without it, so weston must be a checkdepend (#771: without
it, check() failed with "render: weston didn't start: env: 'weston': No such file or
directory")."""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKGBUILD = os.path.join(REPO, "packaging", "bromigos-desktop", "PKGBUILD")


def array(text, name):
    """The quoted words of a bash array `name=(...)` in a PKGBUILD. Comments go first: one
    may hold a ")" (a quoted word never holds a "#" in this PKGBUILD's arrays)."""
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    m = re.search(rf"^{name}=\((.*?)\)", text, re.M | re.S)
    if not m:
        return []
    return [a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", m.group(1))]


class CheckDependsTest(unittest.TestCase):
    def setUp(self):
        with open(PKGBUILD) as f:
            self.text = f.read()

    def test_the_reader_reads_the_arrays(self):
        self.assertIn("python", array(self.text, "makedepends"))
        self.assertIn("dbus", array(self.text, "checkdepends"))

    def test_weston_is_there_for_the_switcher_render(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "test_switcher_render.py")) as f:
            render = f.read()
        self.assertIn("class RenderLimitTest", render)
        self.assertNotIn('which("weston")', render)          # it never skips without weston
        self.assertIn("weston", array(self.text, "checkdepends"))


if __name__ == "__main__":
    unittest.main()
