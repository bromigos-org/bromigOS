"""The `apps` theme-set hook links foot's rendered colours to ~/.config/foot/bromigos.ini,
for foot.ini to include: only where foot is installed and nothing is at that path yet.
The hook only looks foot up; it never runs it."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "hooks" / "theme-set.d" / "apps"


class AppsHookFoot(unittest.TestCase):
    """The hook in a throwaway home, with a PATH that has only what the hook runs."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.theme = self.tmp / "state" / "bromigos" / "theme" / "current"
        self.theme.mkdir(parents=True)
        (self.theme / "foot.ini").write_text("[colors]\nbackground=000500\n")
        self.cfg = self.tmp / "config"
        self.target = self.cfg / "foot" / "bromigos.ini"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in ("bash", "mkdir", "ln", "tr", "pgrep", "readlink"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.ran = self.tmp / "foot-ran"
        self.env = {"HOME": str(self.tmp), "XDG_CONFIG_HOME": str(self.cfg),
                    "BROMIGOS_THEME_DIR": str(self.theme), "PATH": str(self.bin)}

    def install_foot(self):
        # A sentinel, not a stand-in: any run of it is the hook's mistake. It writes down
        # its arguments and fails, and every test checks it never ran.
        f = self.bin / "foot"
        f.write_text(f"#!/bin/sh\necho \"$@\" >> '{self.ran}'\nexit 1\n")
        f.chmod(0o755)

    def hook(self):
        r = subprocess.run([str(HOOK), "mire"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.ran.exists(), "the hook ran foot")
        return r

    def test_the_sentinel_records_a_run(self):
        # the check in hook() would catch a run: the sentinel leaves its mark and fails
        self.install_foot()
        r = subprocess.run([str(self.bin / "foot"), "--version"], env=self.env)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.ran.read_text(), "--version\n")

    def test_links_the_rendered_colours(self):
        self.install_foot()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(os.readlink(self.target), str(self.theme / "foot.ini"))
        self.assertEqual(self.target.read_text(), "[colors]\nbackground=000500\n")

    def test_a_second_switch_keeps_the_link(self):
        self.install_foot()
        self.hook()
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.theme / "foot.ini"))

    def test_a_file_of_the_users_own_stays(self):
        self.install_foot()
        self.target.parent.mkdir(parents=True)
        self.target.write_text("[colors]\nbackground=ff0000\n")
        self.hook()
        self.assertFalse(self.target.is_symlink())
        self.assertEqual(self.target.read_text(), "[colors]\nbackground=ff0000\n")

    def test_a_link_of_the_users_own_stays_even_broken(self):
        self.install_foot()
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.tmp / "elsewhere.ini")
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.tmp / "elsewhere.ini"))

    def test_nothing_without_foot(self):
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertFalse((self.cfg / "foot").exists())

    def test_nothing_from_a_theme_without_foot_ini(self):
        self.install_foot()
        (self.theme / "foot.ini").unlink()
        self.hook()
        self.assertFalse(os.path.lexists(self.target))


if __name__ == "__main__":
    unittest.main()
