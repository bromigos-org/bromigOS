"""Tests for packaging/ci/versions-up.sh, the guard packaging/ci/publish.sh runs before
repo-add: no package goes into a channel under a version pacman reads as older than the
channel's entry, or as the same commit under a hash of another length (bromigOS#842).

The database is made of entries recorded from the real edge channel (fixtures/pkgdb-edge,
README there), packed the way repo-add lays one out; entries for the versions in the issue are
those, with the version changed.

Two classes. WithoutVercmp runs everywhere, with a PATH that has no vercmp: the same commit at
another hash length is refused without comparing, and a comparison with no vercmp is an error
(exit 2), never a pass. WithPacmansVercmp compares with pacman's own vercmp; it runs where
pacman is installed (the release-tools job's Arch container, which runs this folder with
--no-skips, so it is never skipped there) and is skipped on a machine without pacman.

    python3 -m unittest -v tools/release/test_versions_up.py
"""
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "packaging", "ci", "versions-up.sh")
RECORDED = os.path.join(HERE, "fixtures", "pkgdb-edge")
KEYRING = "bromigos-keyring-0.0.0.r4.g0ddc5f64-1"
FIELDKIT = "bromigos-fieldkit-tools-0.1.10.r35.g431d6e10-1"


def recorded(entry):
    with open(os.path.join(RECORDED, entry, "desc"), encoding="utf-8") as handle:
        return handle.read()


def desc_as(entry, version):
    """A recorded entry with its version (and the file name that carries it) changed."""
    text = recorded(entry)
    old = text.split("%VERSION%\n", 1)[1].split("\n", 1)[0]
    return text.replace(old, version)


class Guard:
    """The database and the run, shared by both classes."""
    path = None   # None: the caller's PATH

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.db = os.path.join(self.tmp, "bromigos.db.tar.gz")

    def make_db(self, entries):
        """entries: {name-version: desc text}, packed as repo-add does."""
        tree = os.path.join(self.tmp, "tree")
        shutil.rmtree(tree, ignore_errors=True)
        for folder, text in entries.items():
            os.makedirs(os.path.join(tree, folder))
            with open(os.path.join(tree, folder, "desc"), "w", encoding="utf-8") as handle:
                handle.write(text)
        with tarfile.open(self.db, "w:gz") as tar:
            for folder in sorted(entries):
                tar.add(os.path.join(tree, folder), arcname=folder)

    def recorded_db(self):
        self.make_db({KEYRING: recorded(KEYRING), FIELDKIT: recorded(FIELDKIT)})

    def run_guard(self, *pairs, db=None):
        env = dict(os.environ)
        if self.path is not None:
            env["PATH"] = self.path
        return subprocess.run([shutil.which("bash"), SCRIPT, db or self.db, *pairs], capture_output=True, text=True,
                              timeout=60, env=env)


def path_without_vercmp(folder):
    """A folder of links to just what versions-up.sh runs besides vercmp."""
    os.makedirs(folder)
    for tool in ("bash", "tar", "gzip", "awk"):
        os.symlink(shutil.which(tool), os.path.join(folder, tool))
    return folder


class WithoutVercmp(Guard, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = path_without_vercmp(os.path.join(self.tmp, "bin"))

    def test_the_issues_case_is_refused(self):
        # the channel holds the 7-character build; the 8-character one of the same commit
        self.make_db({"bromigos-fieldkit-tools-0.1.7.r33.g4d98cd9-1": desc_as(FIELDKIT, "0.1.7.r33.g4d98cd9-1"),
                      "bromigos-keyring-0.0.0.r3.g6f8c6e3-1": desc_as(KEYRING, "0.0.0.r3.g6f8c6e3-1")})
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.7.r33.g4d98cd9b-1",
                           "bromigos-keyring", "0.0.0.r3.g6f8c6e3c-1")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("bromigos-fieldkit-tools 0.1.7.r33.g4d98cd9b-1 is the same commit as the channel's 0.1.7.r33.g4d98cd9-1",
                      p.stderr)
        self.assertIn("bromigos-keyring 0.0.0.r3.g6f8c6e3c-1 is the same commit", p.stderr)

    def test_a_shorter_hash_of_the_published_commit_is_refused(self):
        # the other way round: the channel has the 8-character build (as published since the cut)
        self.make_db({"bromigos-keyring-0.0.0.r3.g6f8c6e3c-1": desc_as(KEYRING, "0.0.0.r3.g6f8c6e3c-1")})
        p = self.run_guard("bromigos-keyring", "0.0.0.r3.g6f8c6e3-1")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("same commit as the channel's 0.0.0.r3.g6f8c6e3c-1", p.stderr)

    def test_a_shorter_hash_ending_in_a_digit_is_refused_too(self):
        self.recorded_db()
        p = self.run_guard("bromigos-keyring", "0.0.0.r4.g0ddc5f6-1")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("same commit as the channel's 0.0.0.r4.g0ddc5f64-1", p.stderr)

    def test_a_package_the_channel_lacks_and_a_channels_first_publish_pass(self):
        self.recorded_db()
        p = self.run_guard("bromigos-new-thing", "0.1.10.r1.gfedcba98-1")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        p = self.run_guard("bromigos-keyring", "0.0.0.r4.g0ddc5f64-1", db=os.path.join(self.tmp, "none.db.tar.gz"))
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_comparison_without_vercmp_is_an_error_not_a_pass(self):
        self.recorded_db()
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.10.r34.gd325fcb5-1")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("no vercmp (pacman)", p.stderr)

    def test_wrong_arguments(self):
        self.recorded_db()
        self.assertEqual(self.run_guard().returncode, 2)
        self.assertEqual(self.run_guard("bromigos-keyring").returncode, 2)


@unittest.skipUnless(shutil.which("vercmp"), "needs pacman's vercmp; runs in the release-tools job's Arch container")
class WithPacmansVercmp(Guard, unittest.TestCase):
    def test_pacman_reads_the_shorter_hash_of_the_same_commit_as_newer(self):
        # why the guard exists: the issue's two pairs, by pacman's own vercmp
        for local, repo in (("0.1.7.r33.g4d98cd9-1", "0.1.7.r33.g4d98cd9b-1"),
                            ("0.0.0.r3.g6f8c6e3-1", "0.0.0.r3.g6f8c6e3c-1")):
            out = subprocess.run(["vercmp", local, repo], capture_output=True, text=True).stdout.strip()
            self.assertEqual(out, "1", (local, repo))

    def test_an_older_version_is_refused(self):
        self.recorded_db()
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.10.r34.gd325fcb5-1")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("bromigos-fieldkit-tools 0.1.10.r34.gd325fcb5-1 is older than the channel's 0.1.10.r35.g431d6e10-1",
                      p.stderr)
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.9.r40.gaaaaaaaa-1")
        self.assertEqual(p.returncode, 1, p.stderr)

    def test_newer_same_and_new_packages_pass(self):
        self.recorded_db()
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.10.r36.g0123abcd-1",   # one more commit
                           "bromigos-keyring", "0.0.0.r4.g0ddc5f64-1",            # republished as is
                           "bromigos-new-thing", "0.1.10.r1.gfedcba98-1")         # not in the channel yet
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.10.r35.g431d6e10-2")   # a new pkgrel
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.11.r1.g0123abcd-1")    # a new base, the count starts over
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_one_refusal_fails_the_run_and_names_only_that_package(self):
        self.recorded_db()
        p = self.run_guard("bromigos-keyring", "0.0.0.r5.g11112222-1",
                           "bromigos-fieldkit-tools", "0.1.10.r34.gd325fcb5-1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("bromigos-fieldkit-tools", p.stderr)
        self.assertNotIn("bromigos-keyring", p.stderr)

    def test_the_installed_copies_in_the_issue_update_to_what_main_publishes(self):
        # 2026-12-01's installed versions against what the edge channel holds now (fixtures)
        self.make_db({"bromigos-fieldkit-tools-0.1.7.r33.g4d98cd9-1": desc_as(FIELDKIT, "0.1.7.r33.g4d98cd9-1"),
                      "bromigos-keyring-0.0.0.r3.g6f8c6e3-1": desc_as(KEYRING, "0.0.0.r3.g6f8c6e3-1")})
        p = self.run_guard("bromigos-fieldkit-tools", "0.1.10.r35.g431d6e10-1", "bromigos-keyring", "0.0.0.r4.g0ddc5f64-1")
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
