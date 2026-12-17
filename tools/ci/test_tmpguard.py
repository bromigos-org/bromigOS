"""The temp guards: tools/ci/tmpguard.py (unittest suites) and homelab/tests/tmpguard.py (pytest).

Run: python3 -m unittest -v tools/ci/test_tmpguard.py
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
GUARD = os.path.join(HERE, "tmpguard.py")

CLEAN = """
    import atexit, shutil, subprocess, tempfile, unittest
    KEPT = tempfile.mkdtemp()                       # made at import, removed when the run exits
    atexit.register(shutil.rmtree, KEPT, True)

    class Clean(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.shared = cls.enterClassContext(tempfile.TemporaryDirectory())

        def test_context(self):
            self.enterContext(tempfile.TemporaryDirectory())

        def test_pulseaudios_own(self):
            tempfile.mkdtemp(prefix="pulse-")           # its client library's, kept: not a test's

        def test_cleanup(self):
            made = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, made, True)

        def test_shell(self):
            subprocess.run(["sh", "-c", 'd=$(mktemp -d); trap "rm -rf $d" EXIT; touch $d/x'], check=True)
"""
LEAKS = """
    import os, subprocess, tempfile, unittest

    class Leaks(unittest.TestCase):
        def test_python(self):
            made = tempfile.mkdtemp(prefix="left-")
            os.mkdir(os.path.join(made, "ro"), 0o500)

        def test_shell(self):
            subprocess.run(["sh", "-c", "mktemp -d -t shell-XXXXXX"], check=True, capture_output=True)

        def test_fine(self):
            pass
"""
FAILS = """
    import unittest

    class Fails(unittest.TestCase):
        def test_no(self):
            self.fail("a plain failure")
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.outer = os.path.join(self.tmp, "outer")        # the temp folder the guard itself makes its own in
        self.suite = os.path.join(self.tmp, "suite")
        os.mkdir(self.outer)
        os.mkdir(self.suite)

    def write(self, name, text, folder=None):
        with open(os.path.join(folder or self.suite, name), "w", encoding="utf-8") as handle:
            handle.write(textwrap.dedent(text))

    def run_(self, *command):
        return subprocess.run([sys.executable, *command], cwd=self.tmp, capture_output=True, text=True,
                              env={**os.environ, "TMPDIR": self.outer})


class Unittest(Base):
    def guard(self, text):
        self.write("test_it.py", text)
        done = self.run_(GUARD, "discover", "-s", self.suite)
        self.assertEqual(os.listdir(self.outer), [], "the guard leaves nothing itself")
        return done

    def test_a_suite_that_cleans_up_passes(self):
        done = self.guard(CLEAN)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Ran 4 tests", done.stderr)
        self.assertNotIn("tmpguard:", done.stderr)

    def test_a_leak_fails_the_run_and_names_its_test(self):
        done = self.guard(LEAKS)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertRegex(done.stderr, r"tmpguard: 'left-\w+' was left in the temp folder by test_it\.Leaks\.test_python")
        self.assertRegex(done.stderr, r"tmpguard: 'shell-\w+' was left in the temp folder by test_it\.Leaks\.test_shell")
        self.assertIn("tmpguard: FAILED: 2 left behind", done.stderr)
        self.assertNotIn("test_fine", done.stderr)

    def test_a_failing_suite_still_fails(self):
        done = self.guard(FAILS)
        self.assertEqual(done.returncode, 1)
        self.assertIn("a plain failure", done.stderr)


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest is not installed")
class Pytest(Base):
    def test_a_leaking_module_fails_and_a_clean_one_passes(self):
        guard = os.path.join(REPO, "homelab", "tests")
        self.write("conftest.py", f"""
            import sys
            sys.path.insert(0, {guard!r})
            from tmpguard import no_temp_left_behind  # noqa: F401
        """)
        self.write("test_clean.py", CLEAN + "\n\n    def test_tmp_path(tmp_path):\n        (tmp_path / 'x').write_text('x')\n")
        clean = self.run_("-m", "pytest", "-q", "-p", "no:cacheprovider", os.path.join(self.suite, "test_clean.py"))
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.write("test_leaks.py", LEAKS)
        leaks = self.run_("-m", "pytest", "-q", "-p", "no:cacheprovider", self.suite)
        self.assertEqual(leaks.returncode, 1, leaks.stdout + leaks.stderr)
        self.assertIn("test_leaks left 2 temp entries behind", leaks.stdout)
        self.assertNotIn("test_clean left", leaks.stdout)


if __name__ == "__main__":
    unittest.main()
