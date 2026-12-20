"""The six-picture job must reject blocked outputs even on a machine without Weston."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class InstallerRenders(unittest.TestCase):
    def test_blocked_last_picture_rejects_review_before_rendering(self):
        out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stale = out / "gui-guide.png"
        original = (ROOT / "brand/logos/bromigos-favicon-16.png").read_bytes()
        stale.write_bytes(original)
        blocked = out / "gui-server-done.png"
        blocked.mkdir()

        result = subprocess.run([ROOT / "tools/screenshots/install-pictures.sh", out, "--review"],
                                capture_output=True, text=True, timeout=60)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(blocked.name, result.stderr)
        self.assertNotIn("rendered ", result.stdout)
        self.assertEqual(stale.read_bytes(), original)
        self.assertCountEqual(out.iterdir(), [stale, blocked])
