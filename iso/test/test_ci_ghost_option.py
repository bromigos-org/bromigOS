"""Ghost on the desktop medium (bromigOS#1040), checked on the medium's own files: the live system
and its offline repository carry bromigos-ghost (packages.x86_64), the install template asks for
it (archinstall.json), and answers.py, given the installer's answers, keeps it when Ghost is on and
leaves it out when it is off, online and offline. The `bromigos` package no longer pulls it in, so
skipping it is possible at all.

Runs in iso-check's medium test group (`discover -s iso/test -p 'test_ci_*.py'`). The installer's
screens have their own tests in installer/test_ghost_option.py and installer/test_gui_ghost.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "iso/profile"
LIB = PROFILE / "airootfs/usr/local/lib/bromigos-iso"
SHARE = PROFILE / "airootfs/usr/local/share/bromigos-iso"
GHOST = "bromigos-ghost"


def medium_packages():
    return [line.split("#")[0].strip() for line in (PROFILE / "packages.x86_64").read_text().splitlines()
            if line.split("#")[0].strip()]


class GhostOnTheMedium(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ghost-medium-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        # the offline repository as the installer finds it on the medium (names only), with the
        # packages the medium carries: answers.py adds an optional package offline only when it's there
        store = Path(cls.tmp, "store/bromigos/x86_64")
        store.mkdir(parents=True)
        for name in medium_packages():
            (store / f"{name}-1-1-x86_64.pkg.tar.zst").touch()
        cls.env = dict(os.environ, BROMIGOS_ISO_REPO_DIR=str(Path(cls.tmp, "store")), BROMIGOS_NO_USB="1",
                       BROMIGOS_INSTALLER_FAKE="1", BROMIGOS_EDITION_DIRS=str(SHARE / "editions"),
                       PYTHONPATH=f"{LIB}:{ROOT / 'lib'}")

    def backend_answers(self, install_ghost):
        """The installer's answers for a desktop erase install, as common.backend_answers makes them."""
        code = ("import json, sys\nfrom bromigos_installer import common\n"
                "a = common.defaults()\n"
                "a.update(edition='desktop', disk='/dev/sda', user='alex', mode='erase', install_ghost=sys.argv[1] == '1')\n"
                "a['password'] = 'local test input'\n"
                "print(json.dumps(common.backend_answers(a, None)))\n")
        p = subprocess.run([sys.executable, "-c", code, "1" if install_ghost else "0"], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def planned(self, doc, online):
        out = Path(tempfile.mkdtemp(dir=self.tmp))
        path = out / "answers.json"
        path.write_text(json.dumps(dict(doc, online=online)))
        p = subprocess.run([sys.executable, str(LIB / "answers.py"), "--answers", str(path),
                            "--template", str(SHARE / "archinstall.json"), "--firmware", "bios",
                            "--disk-bytes", str(40 * 1024**3), "--out", str(out)],
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads((out / "config.json").read_text())["packages"]

    def test_the_medium_carries_ghost(self):
        self.assertIn(GHOST, medium_packages(), "an offline install can only add what the medium carries")

    def test_the_install_template_asks_for_ghost(self):
        self.assertIn(GHOST, json.loads((SHARE / "archinstall.json").read_text())["packages"])

    def test_the_bromigos_package_does_not_pull_ghost_in(self):
        deps = subprocess.check_output(
            ["bash", "-c", 'source "$1"; printf "%s\\n" "${depends[@]}"', "pkgbuild", str(ROOT / "packaging/bromigos/PKGBUILD")],
            text=True)
        self.assertNotIn(GHOST, [re.split(r"[<>=]", d, maxsplit=1)[0] for d in deps.splitlines()])

    def test_the_answers_decide_the_package_plan(self):
        on, off = self.backend_answers(True), self.backend_answers(False)
        self.assertIs(on["install_ghost"], True)
        self.assertIs(off["install_ghost"], False)
        for online in (True, False):
            with self.subTest(online=online):
                with_ghost, without = self.planned(on, online), self.planned(off, online)
                self.assertIn("bromigos", with_ghost)
                self.assertIn(GHOST, with_ghost)
                self.assertIn("bromigos", without)
                self.assertNotIn(GHOST, without)


if __name__ == "__main__":
    unittest.main()
