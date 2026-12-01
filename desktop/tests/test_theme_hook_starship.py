"""The `apps` theme-set hook and starship, in a throwaway home: it links
~/.config/starship.toml to the rendered theme when starship is installed and nothing is
there yet, and never touches a file or link of the user's own. The rendered config is
checked by core/crates/bromigos-core/tests/theme_starship.rs."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "theme-set.d" / "apps"


class Starship(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.theme = self.tmp / "current"
        self.theme.mkdir()
        (self.theme / "starship.toml").write_text('palette = "bromigos"\n')
        self.cfg = self.tmp / "config"
        self.target = self.cfg / "starship.toml"
        # a PATH with only what the hook runs: whether starship is installed is up to each test
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in ("bash", "mkdir", "ln", "tr", "pgrep"):
            found = shutil.which(tool)
            if found:
                (self.bin / tool).symlink_to(found)

    def install_starship(self):
        fake = self.bin / "starship"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)

    def hook(self):
        env = {"HOME": str(self.tmp), "XDG_CONFIG_HOME": str(self.cfg), "PATH": str(self.bin),
               "BROMIGOS_THEME_DIR": str(self.theme)}
        r = subprocess.run([str(self.bin / "bash"), str(HOOK), "wick"], env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_links_the_rendered_config_when_nothing_is_there(self):
        self.install_starship()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(os.readlink(self.target), str(self.theme / "starship.toml"))
        # a second switch leaves the link as it is: it already points at current/
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.theme / "starship.toml"))

    def test_the_users_own_config_is_kept(self):
        self.install_starship()
        self.cfg.mkdir()
        self.target.write_text('format = "$all"\n')
        self.hook()
        self.assertFalse(self.target.is_symlink())
        self.assertEqual(self.target.read_text(), 'format = "$all"\n')

    def test_the_users_own_link_is_kept(self):
        self.install_starship()
        self.cfg.mkdir()
        mine = self.tmp / "dotfiles-starship.toml"
        self.target.symlink_to(mine)  # dangling on purpose: still the user's
        self.hook()
        self.assertEqual(os.readlink(self.target), str(mine))

    def test_nothing_happens_without_starship(self):
        self.hook()
        self.assertFalse(self.target.exists() or self.target.is_symlink())


if __name__ == "__main__":
    unittest.main()
