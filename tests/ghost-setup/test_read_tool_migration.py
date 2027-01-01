"""migrations/20261227170000-ghost-read-tool.sh: the list of read-only tools an older `bromigos ghost setup coordinator`
wrote gets `read`; one the person changed, and all else in ghost.json, stays.

    python -m unittest discover -s tests/ghost-setup -p test_read_tool_migration.py
"""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

MIGRATION = pathlib.Path(__file__).resolve().parents[2] / "migrations" / "20261227170000-ghost-read-tool.sh"


def config(tools):
    return {"models": {"local": "ü"}, "mcp": {"servers": {"docs": {"readOnlyTools": ["flow", "search"]},
                                                         "bromigos": {"command": ["bromigos-mcp"], "readOnlyTools": tools}}}, "company": "example-co"}


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.folder = self.home / "config" / "ghost-shift"
        self.folder.mkdir(parents=True)
        self.file = self.folder / "ghost.json"

    def run_it(self):
        r = subprocess.run(["bash", str(MIGRATION)], env={**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config")},
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.startswith(".")], [], "nothing half-written stays")
        return r.stdout

    def test_the_list_an_older_setup_wrote_gets_read_and_nothing_else_changes(self):
        self.file.write_text(json.dumps(config(["flow", "search"]), indent=2) + "\n")
        self.file.chmod(0o600)
        self.assertIn("may use", self.run_it())
        self.assertEqual(json.loads(self.file.read_text()), config(["flow", "read", "search"]))
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        after = self.file.read_text()
        self.run_it()
        self.assertEqual(self.file.read_text(), after, "run again, it changes nothing")

    def test_a_list_of_your_own_or_a_file_it_cant_use_stays_byte_for_byte(self):
        for text in (*(json.dumps(config(tools)) for tools in ([], ["flow"], ["search", "flow", "runs"], None)), "{}", '{"mcp": []}', "[1]", "not json"):
            self.file.write_text(text)
            self.run_it()
            self.assertEqual(self.file.read_text(), text)

    def test_a_link_stays_a_link(self):
        real = self.home / "dotfiles.json"
        real.write_text(json.dumps(config(["flow", "search"])))
        self.file.symlink_to(real)
        self.run_it()
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(json.loads(real.read_text()), config(["flow", "read", "search"]))

    def test_without_ghost_there_is_nothing_to_do(self):
        self.assertIn("nothing to do", self.run_it())
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
