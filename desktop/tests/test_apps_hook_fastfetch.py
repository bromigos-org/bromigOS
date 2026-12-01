"""The apps theme-set hook links fastfetch's config to the rendered theme, in a sandbox home.

The hook only asks whether `fastfetch` is on PATH (`command -v`); it never runs it, so an
empty executable of that name stands in for it here. PATH holds only a folder of links to
the commands the hook runs on this path (bash, mkdir, ln), so a fastfetch (or ghostty,
alacritty, tmux) installed on the machine running the tests can't change the result.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / 'desktop/hooks/theme-set.d/apps'


class FastfetchLink(unittest.TestCase):
    def run_hook(self, home: Path, with_fastfetch: bool = True):
        bins = home / 'bin'
        bins.mkdir(exist_ok=True)
        for tool in ('bash', 'mkdir', 'ln'):
            link = bins / tool
            if not link.exists():
                found = shutil.which(tool)
                self.assertIsNotNone(found, f'{tool} not found')
                link.symlink_to(found)
        if with_fastfetch:
            ff = bins / 'fastfetch'
            ff.write_text('#!/bin/sh\nexit 0\n')
            ff.chmod(0o755)
        current = home / 'state/bromigos/theme/current'
        current.mkdir(parents=True, exist_ok=True)
        (current / 'fastfetch.jsonc').write_text('{"display": {}}\n')
        env = {'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
               'XDG_STATE_HOME': str(home / 'state'), 'PATH': str(bins),
               'BROMIGOS_THEME_DIR': str(current)}
        result = subprocess.run([str(HOOK), 'wick'], env=env, capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return current / 'fastfetch.jsonc', home / '.config/fastfetch/config.jsonc'

    def test_links_the_config_where_there_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            rendered, target = self.run_hook(Path(tmp))
            self.assertTrue(target.is_symlink())
            self.assertEqual(Path(os.readlink(target)), rendered)

    def test_leaves_a_config_of_the_users_own_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '.config/fastfetch/config.jsonc'
            target.parent.mkdir(parents=True)
            target.write_text('{"modules": ["os"]}\n')
            self.run_hook(Path(tmp))
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_text(), '{"modules": ["os"]}\n')

    def test_does_nothing_without_fastfetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, target = self.run_hook(Path(tmp), with_fastfetch=False)
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertFalse(target.parent.exists())


if __name__ == '__main__':
    unittest.main()
