"""migrations/20261221120000-haskell-free-tools.sh with a stand-in pacman (fake_pacman.py)
and sudo: Arch's shellcheck and pandoc-cli are swapped for the static builds, the Haskell
packages nothing needs any more are removed, and nothing else is. Nothing here touches the
real pacman or sudo. packaging/shellcheck-bin and packaging/pandoc-bin are read for what the
migration relies on (pandoc-bin provides pandoc-cli, so Zettlr stays satisfied)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / 'migrations' / '20261221120000-haskell-free-tools.sh'
FAKE = Path(__file__).resolve().parent / 'fake_pacman.py'


def pkg(depends=(), explicit=False, provides=(), conflicts=()):
    return {'depends': list(depends), 'provides': list(provides), 'conflicts': list(conflicts),
            'explicit': explicit}


SYNC = {
    'shellcheck-bin': pkg(provides=['shellcheck=0.12.0'], conflicts=['shellcheck']),
    'pandoc-bin': pkg(provides=['pandoc=3.15', 'pandoc-cli=3.15'], conflicts=['pandoc-cli']),
}


def workstation():
    """Like the machine that asked: shellcheck explicit, pandoc-cli through Zettlr, and the
    Haskell libraries under them (a few stand in for the 239), plus non-Haskell packages."""
    libs = [f'haskell-lib{i}' for i in range(8)]
    local = {
        'glibc': pkg(explicit=True),
        'gmp': pkg(),                                     # ghc-libs needs it; not Haskell: stays
        'ghc-libs': pkg(['gmp']),
        'shellcheck': pkg(['ghc-libs', 'haskell-aeson', 'haskell-lib0'], explicit=True),
        'haskell-aeson': pkg(['ghc-libs', 'haskell-lib1']),
        'pandoc-cli': pkg(['ghc-libs', 'haskell-pandoc', 'hslua-cli'], provides=['pandoc']),
        'hslua-cli': pkg(['ghc-libs', 'haskell-lib2']),
        'haskell-pandoc': pkg(['ghc-libs', 'haskell-aeson'] + libs[3:]),
        'zettlr': pkg(['pandoc-cli', 'electron44'], explicit=True),
        'electron44': pkg(),
        'ripgrep-all': pkg(explicit=True),
        'an-old-orphan': pkg(),                           # an orphan, not Haskell: stays
    }
    for lib in libs:
        local.setdefault(lib, pkg(['ghc-libs']))
    return local


class Migration(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix='bromigos-haskell-home-')
        self.addCleanup(self.home.cleanup)

    def run_it(self, local, sync=SYNC, sudo_ok=True, busy=False, no_marks=False, fail=()):
        with tempfile.TemporaryDirectory(prefix='bromigos-haskell-test-') as d:
            state, log = os.path.join(d, 'state.json'), os.path.join(d, 'pacman.log')
            with open(state, 'w') as f:
                json.dump({'local': local, 'sync': sync, 'busy': busy, 'no_marks': no_marks,
                           'fail': list(fail)}, f)
            bodies = {
                'pacman': f'exec {sys.executable} {FAKE} "$@"',
                'sudo': ('[ "$1" = -v ] && exit 0; FAKE_ROOT=1 exec "$@"' if sudo_ok
                         else 'echo "sudo: a terminal is required to read the password" >&2; exit 1'),
            }
            for name, body in bodies.items():
                p = os.path.join(d, name)
                with open(p, 'w') as f:
                    f.write(f'#!/bin/sh\n{body}\n')
                os.chmod(p, 0o755)
            env = {'PATH': d + ':/usr/bin:/bin', 'HOME': self.home.name,
                   'FAKE_PACMAN_STATE': state, 'FAKE_PACMAN_LOG': log}
            r = subprocess.run(['bash', str(MIGRATION)], capture_output=True, text=True, env=env,
                               stdin=subprocess.DEVNULL)
            after = json.loads(Path(state).read_text())['local']
            ran = Path(log).read_text().splitlines() if os.path.exists(log) else []
        return r.returncode, r.stdout + r.stderr, after, ran

    def assertNoHaskell(self, after):
        left = [n for n, p in after.items() if n == 'ghc-libs' or 'ghc-libs' in p['depends']]
        self.assertEqual(left, [])

    def test_the_workstation_ends_with_no_haskell(self):
        code, out, after, ran = self.run_it(workstation())
        self.assertEqual(code, 0, out)
        self.assertNoHaskell(after)
        # one transaction swaps both; pandoc-bin keeps pandoc-cli's "dependency" mark
        self.assertEqual(ran[0], '-S shellcheck-bin pandoc-bin')
        self.assertEqual(ran[1], '-D --asdeps pandoc-bin')
        self.assertTrue(after['shellcheck-bin']['explicit'])
        self.assertFalse(after['pandoc-bin']['explicit'])
        # Zettlr stays, its pandoc-cli now pandoc-bin; nothing that isn't Haskell is removed
        for keep in ('zettlr', 'electron44', 'gmp', 'glibc', 'ripgrep-all', 'an-old-orphan'):
            self.assertIn(keep, after)
        self.assertEqual(len(ran), 3)
        self.assertTrue(ran[2].startswith('-R '))
        self.assertIn('swapped for the static builds: shellcheck -> shellcheck-bin pandoc-cli -> pandoc-bin', out)
        self.assertIn('removed 12 Haskell packages nothing needs any more', out)

    def test_run_again_does_nothing(self):
        _, _, after, _ = self.run_it(workstation())
        code, out, again, ran = self.run_it(after)
        self.assertEqual(code, 0, out)
        self.assertEqual(ran, [])
        self.assertEqual(again, after)
        self.assertIn('no Haskell packages here', out)

    def test_no_haskell_no_questions(self):
        code, out, _, ran = self.run_it({'glibc': pkg(explicit=True)})
        self.assertEqual((code, ran), (0, []))

    def test_packages_not_published_yet_waits(self):
        code, out, after, ran = self.run_it(workstation(), sync={})
        self.assertEqual((code, ran), (75, []))
        self.assertIn('shellcheck', after)
        self.assertIn('next bromigos update', out)

    def test_without_sudo_it_waits_and_changes_nothing(self):
        code, out, after, ran = self.run_it(workstation(), sudo_ok=False)
        self.assertEqual((code, ran), (75, []))
        self.assertEqual(after, workstation())

    def test_pacman_busy_waits(self):
        code, _, after, ran = self.run_it(workstation(), busy=True)
        self.assertEqual((code, ran), (75, []))
        self.assertEqual(after, workstation())

    def test_haskell_something_still_needs_stays(self):
        local = workstation()
        local['ghc'] = pkg(['ghc-libs', 'haskell-lib5'], explicit=True)   # you write Haskell
        local['xmonad'] = pkg(['ghc-libs', 'haskell-lib6'], explicit=True)
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        for keep in ('ghc', 'xmonad', 'ghc-libs', 'haskell-lib5', 'haskell-lib6', 'zettlr'):
            self.assertIn(keep, after)
        self.assertNotIn('shellcheck', after)
        self.assertNotIn('hslua-cli', after)
        self.assertIn('kept 3 Haskell packages', out)

    def test_an_explicit_haskell_library_stays(self):
        local = workstation()
        local['haskell-lib7']['explicit'] = True
        code, _, after, _ = self.run_it(local)
        self.assertEqual(code, 0)
        self.assertIn('haskell-lib7', after)
        self.assertIn('ghc-libs', after)

    def test_only_pandoc(self):
        local = workstation()
        del local['shellcheck']
        local['haskell-aeson']['explicit'] = False
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertEqual(ran[0], '-S pandoc-bin')
        self.assertNoHaskell(after)

    def test_an_explicit_shellcheck_dependency_mark_is_kept(self):
        local = workstation()
        local['shellcheck']['explicit'] = False
        local['actionlint'] = pkg(['shellcheck'], explicit=True)
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertEqual(ran[1], '-D --asdeps shellcheck-bin pandoc-bin')
        self.assertIn('actionlint', after)

    def test_a_package_outside_needing_a_haskell_library_keeps_it(self):
        local = workstation()
        local['odd-tool'] = pkg(['haskell-lib3'], explicit=True)   # not Haskell, needs one
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        for keep in ('odd-tool', 'haskell-lib3', 'ghc-libs'):
            self.assertIn(keep, after)
        self.assertNotIn('haskell-pandoc', after)
        self.assertIn('kept 2 Haskell packages', out)

    def test_a_non_haskell_package_between_them_leaves_them_all(self):
        local = workstation()
        # only haskell-pandoc needs odd-dep, and odd-dep needs haskell-lib3: removing the
        # Haskell ones alone would break odd-dep, which isn't Haskell, so nothing is removed
        local['odd-dep'] = pkg(['haskell-lib3'])
        local['haskell-pandoc']['depends'].append('odd-dep')
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertEqual([r.split()[0] for r in ran], ['-S', '-D'])   # swapped, nothing removed
        self.assertIn('haskell-lib3', after)
        self.assertIn('odd-dep', after)
        self.assertIn('left the orphaned Haskell packages as they are', out)

    def test_another_package_in_conflict_leaves_that_swap_out(self):
        local = workstation()
        local['pandoc-wrapper'] = pkg(conflicts=['pandoc'], explicit=True)   # would go with --ask=4
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertEqual(ran[0], '-S shellcheck-bin')
        for keep in ('pandoc-wrapper', 'pandoc-cli', 'hslua-cli', 'haskell-pandoc', 'zettlr'):
            self.assertIn(keep, after)
        self.assertNotIn('shellcheck', after)
        self.assertIn('left pandoc-cli as it is: pandoc-bin would also remove pandoc-wrapper', out)

    def test_a_dependency_mark_that_failed_is_put_back_next_time(self):
        code, out, after, ran = self.run_it(workstation(), no_marks=True)
        self.assertEqual(code, 75, out)
        self.assertTrue(after['pandoc-bin']['explicit'])        # swapped, not marked yet
        code, out, again, ran = self.run_it(after)
        self.assertEqual(code, 0, out)
        self.assertEqual(ran[0], '-D --asdeps pandoc-bin')
        self.assertFalse(again['pandoc-bin']['explicit'])
        self.assertNoHaskell(again)
        self.assertEqual(os.listdir(os.path.join(self.home.name, '.local/state/bromigos')), [])

    def test_a_haskell_program_orphan_is_not_a_library(self):
        local = workstation()
        local['git-annex'] = pkg(['ghc-libs', 'haskell-lib4'])   # an orphan program built with GHC
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        for keep in ('git-annex', 'ghc-libs', 'haskell-lib4'):
            self.assertIn(keep, after)
        self.assertNotIn('haskell-pandoc', after)


    def test_another_provider_of_shellcheck_is_never_removed(self):
        local = workstation()
        local['other-tool'] = pkg(provides=['shellcheck'], explicit=True)   # a second satisfier
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertIn('other-tool', after)
        self.assertIn('shellcheck', after)
        self.assertEqual(ran[0], '-S pandoc-bin')
        self.assertIn('left shellcheck as it is: shellcheck-bin would also remove other-tool', out)

    def test_a_versioned_dependency_on_shellcheck_stays_satisfied(self):
        local = workstation()
        local['shellcheck']['version'] = '0.12.0'
        local['linter-suite'] = pkg(['shellcheck>=0.10'], explicit=True)
        code, out, after, ran = self.run_it(local)
        self.assertEqual(code, 0, out)
        self.assertIn('shellcheck-bin', after)
        self.assertNoHaskell(after)

    def test_a_failed_query_defers_and_changes_nothing(self):
        for fail in (['-Qi'], ['-Qi shellcheck'], ['-Qq']):
            code, out, after, ran = self.run_it(workstation(), fail=fail)
            self.assertEqual((code, ran), (75, []), (fail, out))
            self.assertEqual(after, workstation())

    def test_a_failed_orphan_query_defers_after_the_swap(self):
        code, out, after, ran = self.run_it(workstation(), fail=['-Qdtq'])
        self.assertEqual(code, 75, out)
        self.assertIn('shellcheck-bin', after)
        self.assertIn('ghc-libs', after)
        code, out, after, ran = self.run_it(after)
        self.assertEqual(code, 0, out)
        self.assertNoHaskell(after)

    def test_a_marks_file_names_only_our_packages(self):
        d = os.path.join(self.home.name, '.local/state/bromigos')
        os.makedirs(d)
        with open(os.path.join(d, 'haskell-free-asdeps'), 'w') as f:
            f.write('--dbpath=/tmp/x\nglibc\npandoc-bin\n')   # pandoc-bin isn't installed yet
        code, out, after, ran = self.run_it(workstation())
        self.assertEqual(code, 0, out)
        self.assertTrue(after['glibc']['explicit'])
        self.assertNotIn('-D --asdeps --dbpath=/tmp/x', ' '.join(ran))
        self.assertEqual(ran[:2], ['-S shellcheck-bin pandoc-bin', '-D --asdeps pandoc-bin'])


class Recipes(unittest.TestCase):
    def field(self, name, key):
        text = (ROOT / 'packaging' / name / 'PKGBUILD').read_text()
        m = re.search(rf'^{key}=\((.*?)\)', text, re.M | re.S)
        return re.findall(r"""['"]([^'"]+)['"]""", m.group(1)) if m else []

    def test_pandoc_bin_satisfies_zettlr(self):
        self.assertIn('pandoc-cli=$pkgver', self.field('pandoc-bin', 'provides'))
        self.assertEqual(self.field('pandoc-bin', 'conflicts'), ['pandoc-cli'])

    def test_shellcheck_bin_replaces_shellcheck(self):
        self.assertEqual(self.field('shellcheck-bin', 'provides'), ['shellcheck=$pkgver'])
        self.assertIn('shellcheck', self.field('shellcheck-bin', 'conflicts'))

    def test_neither_depends_on_anything(self):
        for name in ('shellcheck-bin', 'pandoc-bin'):
            self.assertEqual(self.field(name, 'depends'), [], name)

    def test_licences(self):
        self.assertEqual(self.field('shellcheck-bin', 'license'), ['GPL-3.0-only'])
        self.assertEqual(self.field('pandoc-bin', 'license'), ['GPL-2.0-or-later'])


if __name__ == '__main__':
    unittest.main()
