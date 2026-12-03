"""Local GGUF selection through the lab CLI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "bin" / "bromigos-lab"


class LocalLlamaTests(unittest.TestCase):
    def run_models(self, *args):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "missing.gguf")
            return subprocess.run(
                [sys.executable, str(CLI), "models", args[0], path, *args[1:]],
                env={**os.environ, "BROMIGOS_HOMELAB_CONFIG": str(Path(temp) / "no-config"),
                     "XDG_RUNTIME_DIR": str(Path(temp) / "no-session")},
                capture_output=True, text=True, timeout=10,
            )

    def test_missing_local_gguf_is_refused_before_start(self):
        result = self.run_models("load")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("GGUF file not found", result.stderr)

    def test_local_unload_without_a_user_session_is_refused(self):
        result = self.run_models("unload")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("needs a systemd user session", result.stderr)

    def test_explicit_source_keeps_remote_lookup(self):
        for verb in ("load", "unload"):
            with self.subTest(verb=verb):
                result = self.run_models(verb, "--source", "remote")
                self.assertEqual(result.returncode, 3, result.stderr)
                self.assertIn("no model", result.stderr)
