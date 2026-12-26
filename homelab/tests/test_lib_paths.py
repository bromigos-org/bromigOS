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
        self.assertIn("lib/bromigos_claude_connect.py", need, "providerclaude.py loads it by importlib.import_module")
        self.assertIn("bin/bromigos-connect", need, "test_lab_names_triage.py reads it as text")
        self.assertIn("docs/lab-names-triage.md", need, "joined onto the repository's top: os.path.join(REPO, ...)")
        self.assertNotIn("lib/**", need, "never the whole of lib/")
        self.assertLess(len([p for p in need if p.startswith("lib/")]), len(list((REPO / "lib").glob("*.py"))), "a part of lib/")

    def test_every_way_in_is_read(self):
        import ast
        import tempfile
        sys.path.insert(0, str(TOOL.parent))
        try:
            import homelab_lib_paths as H
        finally:
            sys.path.remove(str(TOOL.parent))
        source = """
import os, importlib, pathlib
import bromigos_a
from bromigos_b.x import y
def later():
    importlib.import_module("bromigos_c")
    __import__("bromigos_d.e")
    importlib.import_module(name)              # not a fixed name: nothing to follow
REPO = pathlib.Path(".")
open(os.path.join(REPO, "docs", "one.md"))
(REPO / "bin" / "tool").read_text()
open("lib/bromigos_ghosts.py")
open(os.path.join(HERE, "lib", "x.py"))        # not joined onto the top: not a path of the repository
(engine / ".github/workflows").mkdir()         # in a temp folder: not this repository's workflows
os.path.join(tmp, "docs/architecture.md")
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, "probe.py")
            path.write_text(source)
            self.assertEqual(H.imported(path), {"os", "importlib", "pathlib", "bromigos_a", "bromigos_b", "bromigos_c", "bromigos_d"})
            found = []
            for node in ast.walk(H.parse(path)):
                joined = H._joined(node)
                if joined:
                    found.append(joined)
            self.assertIn("bin/tool", found)
            self.assertIn("docs/one.md", found)
            self.assertNotIn("lib/x.py", found, "joined onto another folder: not taken for the repository's")
            self.assertEqual(H.read_paths(path), {"lib/bromigos_ghosts.py"}, "the one that is there, and nothing of what a test makes in its temp folder")


if __name__ == "__main__":
    unittest.main()
