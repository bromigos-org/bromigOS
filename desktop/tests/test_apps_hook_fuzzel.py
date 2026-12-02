"""The `apps` theme-set hook links fuzzel's rendered colours to ~/.config/fuzzel/bromigos.ini,
for fuzzel.ini to include: only where fuzzel is installed and nothing is at that path yet."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "hooks" / "theme-set.d" / "apps"


class AppsHookFuzzel(unittest.TestCase):
    """The hook in a throwaway home, with a PATH that has only what the hook runs."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.theme = self.tmp / "state" / "bromigos" / "theme" / "current"
        self.theme.mkdir(parents=True)
        (self.theme / "fuzzel.ini").write_text("[colors]\nbackground=001300ff\n")
        self.cfg = self.tmp / "config"
        self.target = self.cfg / "fuzzel" / "bromigos.ini"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in ("bash", "mkdir", "ln", "tr", "pgrep", "readlink"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.env = {"HOME": str(self.tmp), "XDG_CONFIG_HOME": str(self.cfg),
                    "BROMIGOS_THEME_DIR": str(self.theme), "PATH": str(self.bin)}

    def install_fuzzel(self):
        # the hook only looks fuzzel up; running it here would be a mistake, so it fails
        f = self.bin / "fuzzel"
        f.write_text("#!/bin/sh\necho 'the hook ran fuzzel' >&2\nexit 1\n")
        f.chmod(0o755)

    def hook(self):
        r = subprocess.run([str(HOOK), "mire"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("the hook ran fuzzel", r.stderr)
        return r

    def test_links_the_rendered_colours(self):
        self.install_fuzzel()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(os.readlink(self.target), str(self.theme / "fuzzel.ini"))
        self.assertEqual(self.target.read_text(), "[colors]\nbackground=001300ff\n")

    def test_a_second_switch_keeps_the_link(self):
        self.install_fuzzel()
        self.hook()
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.theme / "fuzzel.ini"))

    def test_a_file_of_the_users_own_stays(self):
        self.install_fuzzel()
        self.target.parent.mkdir(parents=True)
        self.target.write_text("[colors]\nbackground=ff0000ff\n")
        self.hook()
        self.assertFalse(self.target.is_symlink())
        self.assertEqual(self.target.read_text(), "[colors]\nbackground=ff0000ff\n")

    def test_a_link_of_the_users_own_stays_even_broken(self):
        self.install_fuzzel()
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.tmp / "elsewhere.ini")
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.tmp / "elsewhere.ini"))

    def test_nothing_without_fuzzel(self):
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertFalse((self.cfg / "fuzzel").exists())

    def test_nothing_from_a_theme_without_fuzzel_ini(self):
        self.install_fuzzel()
        (self.theme / "fuzzel.ini").unlink()
        self.hook()
        self.assertFalse(os.path.lexists(self.target))


if __name__ == "__main__":
    unittest.main()
