"""The apps theme-set hook links starship's config to the rendered theme, in a sandbox home.

starship reads $STARSHIP_CONFIG, or else ~/.config/starship.toml under $HOME: it doesn't
follow XDG_CONFIG_HOME (starship 1.27.0, src/context/mod.rs:554-559, get_config_path_os).
So these runs set XDG_CONFIG_HOME somewhere else, and the link must still land in
~/.config.

The hook only asks whether `starship` is on PATH (`command -v`); it never runs it, so an
empty executable of that name stands in for it here. PATH holds only a folder of links to
the commands the hook runs on this path (bash, mkdir, ln, dirname), so a starship (or
another app the hook reaches) installed on the machine running the tests can't change
the result.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / 'desktop/hooks/theme-set.d/apps'


class StarshipLink(unittest.TestCase):
    def run_hook(self, home: Path, with_starship: bool = True, extra_env=None, cwd=None):
        bins = home / 'bin'
        bins.mkdir(exist_ok=True)
        for tool in ('bash', 'mkdir', 'ln', 'dirname'):
            link = bins / tool
            if not link.exists():
                found = shutil.which(tool)
                self.assertIsNotNone(found, f'{tool} not found')
                link.symlink_to(found)
        if with_starship:
            exe = bins / 'starship'
            exe.write_text('#!/bin/sh\nexit 0\n')
            exe.chmod(0o755)
        current = home / 'state/bromigos/theme/current'
        current.mkdir(parents=True, exist_ok=True)
        (current / 'starship.toml').write_text('palette = "bromigos"\n')
        env = {'HOME': str(home), 'XDG_CONFIG_HOME': str(home / 'xdg-config'),
               'XDG_STATE_HOME': str(home / 'state'), 'PATH': str(bins),
               'BROMIGOS_THEME_DIR': str(current)}
        env.update(extra_env or {})
        result = subprocess.run([str(HOOK), 'wick'], env=env, capture_output=True,
                                text=True, timeout=10, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return current / 'starship.toml'

    def test_links_starships_default_path_not_xdg_config_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            rendered = self.run_hook(home)
            target = home / '.config/starship.toml'
            self.assertTrue(target.is_symlink())
            self.assertEqual(Path(os.readlink(target)), rendered)
            self.assertFalse((home / 'xdg-config/starship.toml').exists())

    def test_links_starship_config_when_it_is_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / 'dots/prompt/starship.toml'
            rendered = self.run_hook(home, extra_env={'STARSHIP_CONFIG': str(target)})
            self.assertTrue(target.is_symlink())
            self.assertEqual(Path(os.readlink(target)), rendered)
            self.assertFalse((home / '.config/starship.toml').exists())

    def test_an_empty_starship_config_links_nothing(self):
        # Set but empty, starship reads the path "" (src/utils/env.rs:41-43 hands var_os
        # over unfiltered), fails, and draws its defaults: it never reads
        # ~/.config/starship.toml, so a link there would do nothing.
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.run_hook(home, extra_env={'STARSHIP_CONFIG': ''})
            target = home / '.config/starship.toml'
            self.assertFalse(target.exists() or target.is_symlink())

    def test_a_relative_starship_config_links_nothing(self):
        # starship reads a relative path from the shell's folder at each prompt
        # (src/config.rs:151-159), which isn't the hook's folder, so there's no one place
        # to link. "~" isn't expanded there either, so "~/..." is relative too.
        for value in ('prompt/starship.toml', '~/prompt/starship.toml'):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                self.run_hook(home, extra_env={'STARSHIP_CONFIG': value}, cwd=home)
                self.assertFalse((home / 'prompt').exists())
                self.assertFalse((home / '~').exists())
                target = home / '.config/starship.toml'
                self.assertFalse(target.exists() or target.is_symlink())

    def test_leaves_a_config_of_the_users_own_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '.config/starship.toml'
            target.parent.mkdir(parents=True)
            target.write_text('add_newline = false\n')
            self.run_hook(Path(tmp))
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_text(), 'add_newline = false\n')

    def test_leaves_a_link_of_the_users_own_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '.config/starship.toml'
            target.parent.mkdir(parents=True)
            target.symlink_to(Path(tmp) / 'dotfiles/starship.toml')  # dangling, still theirs
            self.run_hook(Path(tmp))
            self.assertEqual(Path(os.readlink(target)), Path(tmp) / 'dotfiles/starship.toml')

    def test_does_nothing_without_starship(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_hook(Path(tmp), with_starship=False)
            target = Path(tmp) / '.config/starship.toml'
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertFalse(target.parent.exists())


if __name__ == '__main__':
    unittest.main()
