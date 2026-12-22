"""The homelab-tests workflow runs on a change to the lib/ modules the homelab tests load, and no other part of lib/
(22 Dec 2026: it ran its three jobs on every change under lib/). Its list is what the imports say, transitively."""
import pathlib
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "ci" / "homelab_lib_paths.py"


class LibPaths(unittest.TestCase):
    def test_the_workflow_runs_on_the_lib_modules_the_tests_load(self):
        got = subprocess.run([sys.executable, str(TOOL), "--check"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)

    def test_the_list_follows_imports_into_lib(self):
        sys.path.insert(0, str(TOOL.parent))
        try:
            import homelab_lib_paths as H
        finally:
            sys.path.remove(str(TOOL.parent))
        need = H.needed()
        self.assertIn("lib/bromigos_ghosts.py", need, "homelab's shift imports it")
        self.assertTrue(all(path.startswith("lib/") and path.endswith(".py") for path in need))
        self.assertLess(len(need), len(list((REPO / "lib").glob("*.py"))), "a part of lib/, not all of it")


if __name__ == "__main__":
    unittest.main()
