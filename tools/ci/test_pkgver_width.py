"""Every bromigOS package's pkgver() ends in a git hash of exactly 8 characters.

`git log --format=%h` abbreviates to whatever length git picks on that machine (7 on one, 8 on
another), and pacman sorts 0.0.0.r3.g6f8c6e3 ABOVE 0.0.0.r3.g6f8c6e3c: the same build, built
on two machines, then reads as "local is newer than bromigos" on every update. So each
pkgver() cuts the full hash to 8 (packaging/README.md, Versions). This runs every pkgver()
for real against this checkout.

    python3 -m unittest -v tools/ci/test_pkgver_width.py
"""
import glob
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HASH = re.compile(r"\.g([0-9a-f]+|0)$")


def pkgbuilds_with_pkgver():
    for path in sorted(glob.glob(os.path.join(ROOT, "packaging", "*", "PKGBUILD"))):
        with open(path, encoding="utf-8") as handle:
            if re.search(r"^pkgver\(\)", handle.read(), re.M):
                yield path


class Width(unittest.TestCase):
    def test_every_pkgver_cuts_the_hash_to_8(self):
        found = list(pkgbuilds_with_pkgver())
        self.assertGreater(len(found), 10)
        for path in found:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            body = text[text.index("pkgver()"):]
            body = body[:body.index("\n}")]
            self.assertNotIn("%h", body, f"{path}: %h is git's own abbreviation, of varying length")
            self.assertIn("cut -c1-8", body, path)

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")) or os.path.isfile(os.path.join(ROOT, ".git")),
                         "needs this repository's git history")
    def test_every_pkgver_prints_an_8_character_hash(self):
        for path in pkgbuilds_with_pkgver():
            folder = os.path.dirname(path)
            p = subprocess.run(["bash", "-c", 'set +u; startdir="$1"; cd "$1"; source ./PKGBUILD >/dev/null; pkgver', "_", folder],
                               capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, f"{path}: {p.stderr[-300:]}")
            version = p.stdout.strip()
            m = HASH.search(version)
            self.assertTrue(m, f"{path}: {version!r} has no .g<hash>")
            self.assertTrue(m.group(1) == "0" or len(m.group(1)) == 8, f"{path}: {version!r}")


if __name__ == "__main__":
    unittest.main()
