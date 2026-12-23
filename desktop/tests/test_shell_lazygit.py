"""bromigos.zsh (through lazygit.sh) points lazygit at the world's colours, in a temporary HOME.

lazygit has no include, so it reads the theme's bromigos.yml only through LG_CONFIG_FILE,
a comma-separated list of files where a later file wins key by key. Every file in that
list must exist: lazygit 0.66.3 loads them with ConfigFilePolicyErrorIfMissing and stops
when one is missing (pkg/config/app_config.go, `loadUserConfigWithDefaults` and
`loadUserConfig`). Without the variable it reads $CONFIG_DIR/config.yml, else the first
of jesseduffield/lazygit/config.yml and lazygit/config.yml under the XDG config dirs,
else ${XDG_CONFIG_HOME:-~/.config}/lazygit/config.yml (`findConfigFile`). The XDG config
dirs are XDG_CONFIG_HOME, then XDG_CONFIG_DIRS (/etc/xdg when unset; adrg/xdg v0.5.3,
paths_unix.go). The paths are read in lazygit v0.66.3's source.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
ZSH = ROOT / 'desktop/zsh/bromigos.zsh'
HELPER = ROOT / 'desktop/zsh/lazygit.sh'
PATH = '/usr/bin:/bin'


class LazygitTheme(unittest.TestCase):
    # the files sourced: this checkout's (SourcedFromBromigosZsh uses the installed ones)
    zsh_file = ZSH
    helper = HELPER

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        # no XDG_CONFIG_HOME: lazygit and the apps hook both use ~/.config then
        self.env = dict(HOME=str(self.home), ZDOTDIR=str(self.home),
                        TERM='dumb', BROMIGOS_BANNER='off',
                        BROMIGOS_SESSION_REFRESH='off', PATH=PATH)

    def bundle(self, config_home=None):
        """What bromigos-apps leaves: `bromigos apps setup`'s config.yml and the
        apps hook's bromigos.yml link to the current theme's lazygit.yml."""
        lg = Path(config_home or self.home / '.config') / 'lazygit'
        lg.mkdir(parents=True)
        (lg / 'config.yml').write_text('gui:\n  showIcons: false\n')
        theme = self.home / '.local/state/bromigos/theme/current'
        theme.mkdir(parents=True, exist_ok=True)
        (theme / 'lazygit.yml').write_text('gui:\n  theme:\n    activeBorderColor: ["#00ff9c"]\n')
        (lg / 'bromigos.yml').symlink_to(theme / 'lazygit.yml')
        return lg

    def shells(self):
        """Each shell that loads the lazygit lines here, and the file it sources.

        zsh sources bromigos.zsh, the file people source, which sources lazygit.sh
        beside it; CI's desktop job installs zsh, so CI runs this way. lazygit.sh is
        plain POSIX sh, so sh and bash source it directly, on any machine.
        """
        found = [(sh, self.helper) for sh in ('sh', 'bash') if shutil.which(sh, path=PATH)]
        if shutil.which('zsh', path=PATH):
            found.append(('zsh', self.zsh_file))
        self.assertTrue(found, 'no shell to test with')
        return found

    def run_shell(self, shell, path, code):
        argv = [shell, '-f', '-i'] if shell == 'zsh' else [shell]
        result = subprocess.run([*argv, '-c', code, shell, str(path)],
                                env=self.env, capture_output=True, text=True, cwd=self.home,
                                timeout=10)
        self.assertEqual(result.returncode, 0, f'{shell}: {result.stderr}')
        return result.stdout

    def each_shell(self, code, prefix):
        """The line starting with prefix that code prints, the same in every shell."""
        said = {}
        for shell, path in self.shells():
            out = self.run_shell(shell, path, code)
            line = [l for l in out.splitlines() if l.startswith(prefix)]
            self.assertEqual(len(line), 1, f'{shell}: {out}')
            said[shell] = line[0]
        self.assertEqual(len(set(said.values())), 1, said)
        return next(iter(said.values()))

    def lg_config_file(self, before=''):
        """LG_CONFIG_FILE as a child process of the shell that sourced the file sees it."""
        code = before + '''. "$1"
/bin/sh -c 'if [ "${LG_CONFIG_FILE+set}" = set ]; then printf "LG:%s\\n" "$LG_CONFIG_FILE"; else echo LG-UNSET; fi'
'''
        line = self.each_shell(code, ('LG:', 'LG-UNSET'))
        return None if line == 'LG-UNSET' else line[3:]

    def in_shell(self, before=''):
        """LG_CONFIG_FILE in the shell that sourced the file itself."""
        code = before + '. "$1"; printf "IN:%s\\n" "${LG_CONFIG_FILE-unset}"'
        return self.each_shell(code, 'IN:')[3:]

    def test_unset_lists_config_then_theme(self):
        self.bundle()
        self.assertEqual(self.lg_config_file(),
                         f'{self.home}/.config/lazygit/config.yml,'
                         f'{self.home}/.config/lazygit/bromigos.yml')

    def test_already_set_is_left_as_it_was(self):
        self.bundle()
        for value in ['/somewhere/mine.yml', f'{self.home}/a.yml,{self.home}/b.yml', '']:
            with self.subTest(value=value):
                self.env['LG_CONFIG_FILE'] = value
                self.assertEqual(self.lg_config_file(), value)
        # set in the startup file before the source line, and not exported: kept, and
        # still not exported
        self.env.pop('LG_CONFIG_FILE')
        before = 'LG_CONFIG_FILE=/mine.yml; '
        self.assertEqual(self.in_shell(before), '/mine.yml')
        self.assertIsNone(self.lg_config_file(before))

    def test_sourcing_again_keeps_one_value(self):
        self.bundle()
        once = self.lg_config_file()
        self.assertEqual(self.lg_config_file('. "$1"; '), once)

    def test_missing_file_leaves_it_unset_so_lazygit_still_starts(self):
        lg = self.bundle()
        (lg / 'bromigos.yml').unlink()
        self.assertIsNone(self.lg_config_file())
        # a link to a theme that isn't rendered (yet) is missing to lazygit too
        (lg / 'bromigos.yml').symlink_to(self.home / 'nowhere/lazygit.yml')
        self.assertIsNone(self.lg_config_file())
        (lg / 'bromigos.yml').unlink()
        (lg / 'bromigos.yml').symlink_to(self.home / '.local/state/bromigos/theme/current/lazygit.yml')
        (lg / 'config.yml').unlink()
        self.assertIsNone(self.lg_config_file())

    def test_follows_xdg_config_home_like_the_apps_hook(self):
        config_home = self.home / 'cfg'
        self.bundle(config_home)
        self.env['XDG_CONFIG_HOME'] = str(config_home)
        self.assertEqual(self.lg_config_file(),
                         f'{config_home}/lazygit/config.yml,{config_home}/lazygit/bromigos.yml')

    def test_another_config_lazygit_reads_first_is_not_replaced(self):
        # CONFIG_DIR, or the legacy jesseduffield/lazygit folder, is where lazygit reads
        # config.yml from; listing ~/.config/lazygit/config.yml would swap it out.
        self.bundle()
        self.env['CONFIG_DIR'] = str(self.home / 'mine')
        self.assertIsNone(self.lg_config_file())
        self.env.pop('CONFIG_DIR')
        legacy = self.home / '.config/jesseduffield/lazygit'
        legacy.mkdir(parents=True)
        (legacy / 'config.yml').write_text('gui:\n  showIcons: true\n')
        self.assertIsNone(self.lg_config_file())


    def test_a_path_with_a_comma_leaves_it_unset(self):
        # lazygit splits LG_CONFIG_FILE on every comma (strings.Split, app_config.go:94),
        # so a comma in the folder would list files that don't exist and lazygit won't start
        config_home = self.home / 'cfg,old'
        self.bundle(config_home)
        self.env['XDG_CONFIG_HOME'] = str(config_home)
        self.assertIsNone(self.lg_config_file())
        self.env.pop('XDG_CONFIG_HOME')
        home = self.home / 'me,too'
        self.bundle(home / '.config')
        self.env['HOME'] = str(home)
        self.assertIsNone(self.lg_config_file())

    def test_a_legacy_config_in_xdg_config_dirs_is_not_replaced(self):
        # findConfigFile looks for jesseduffield/lazygit/config.yml in XDG_CONFIG_HOME and
        # then XDG_CONFIG_DIRS (adrg/xdg: /etc/xdg when unset) before lazygit/config.yml
        self.bundle()
        system = self.home / 'sys'
        other = self.home / 'other'
        legacy = other / 'jesseduffield/lazygit'
        legacy.mkdir(parents=True)
        (legacy / 'config.yml').write_text('gui:\n  showIcons: true\n')
        self.env['XDG_CONFIG_DIRS'] = f'{system}:{other}'
        self.assertIsNone(self.lg_config_file())
        # a dir list without one keeps the colours
        self.env['XDG_CONFIG_DIRS'] = str(system)
        self.assertEqual(self.lg_config_file(),
                         f'{self.home}/.config/lazygit/config.yml,'
                         f'{self.home}/.config/lazygit/bromigos.yml')

    def test_a_config_home_with_a_colon_is_one_folder(self):
        # XDG_CONFIG_HOME is one path (adrg/xdg reads it whole); only XDG_CONFIG_DIRS is a
        # colon list. A colon in it is fine for LG_CONFIG_FILE, which splits at commas.
        config_home = self.home / 'cfg:old'
        self.bundle(config_home)
        self.env['XDG_CONFIG_HOME'] = str(config_home)
        self.env['XDG_CONFIG_DIRS'] = str(self.home / 'sys')
        self.assertEqual(self.lg_config_file(),
                         f'{config_home}/lazygit/config.yml,{config_home}/lazygit/bromigos.yml')
        # a legacy config in that one folder is where lazygit reads config.yml from
        legacy = config_home / 'jesseduffield/lazygit'
        legacy.mkdir(parents=True)
        (legacy / 'config.yml').write_text('gui:\n  showIcons: true\n')
        self.assertIsNone(self.lg_config_file())
        # and from HOME when XDG_CONFIG_HOME is unset
        self.env.pop('XDG_CONFIG_HOME')
        home = self.home / 'me:too'
        lg = self.bundle(home / '.config')
        self.env['HOME'] = str(home)
        self.assertEqual(self.lg_config_file(),
                         f'{lg}/config.yml,{lg}/bromigos.yml')
        legacy = home / '.config/jesseduffield/lazygit'
        legacy.mkdir(parents=True)
        (legacy / 'config.yml').write_text('gui:\n  showIcons: true\n')
        self.assertIsNone(self.lg_config_file())
        # the pieces of the path either side of the colon are not config folders: a
        # legacy config in `cfg` is not where lazygit reads from, so the colours stay
        config_home = self.home / 'cfg:new'
        lg = self.bundle(config_home)
        self.env['XDG_CONFIG_HOME'] = str(config_home)
        decoy = self.home / 'cfg/jesseduffield/lazygit'
        decoy.mkdir(parents=True)
        (decoy / 'config.yml').write_text('gui:\n  showIcons: true\n')
        self.assertEqual(self.lg_config_file(), f'{lg}/config.yml,{lg}/bromigos.yml')


class SourcedFromBromigosZsh(LazygitTheme):
    """Every test above again, on what bromigos-desktop's own package() installs: zsh
    sources the installed bromigos.zsh through a link from another folder (so it must find
    lazygit.sh beside its real file), sh and bash the installed lazygit.sh. These fail
    without zsh too when the package leaves lazygit.sh out."""

    def setUp(self):
        super().setUp()
        pkgdir = self.home / 'pkg'
        # Arch's python is `python`; this machine may only have python3
        shim = self.home / 'shim'
        shim.mkdir()
        (shim / 'python').symlink_to(shutil.which('python3') or shutil.which('python'))
        result = subprocess.run(
            ['bash', '-c', 'set -e; startdir="$1"; pkgdir="$2"; source "$startdir/PKGBUILD"; package',
             'bash', str(ROOT / 'packaging/bromigos-desktop'), str(pkgdir)],
            env=dict(PATH=f'{shim}:{PATH}'), capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = pkgdir / 'usr/share/bromigos/default/zsh'
        self.helper = installed / 'lazygit.sh'
        # sourced through a link elsewhere, so the folder is bromigos.zsh's real one
        self.zsh_file = self.home / 'dotfiles/bromigos.zsh'
        self.zsh_file.parent.mkdir()
        self.zsh_file.symlink_to(installed / 'bromigos.zsh')


if __name__ == '__main__':
    unittest.main()
