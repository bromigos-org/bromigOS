"""Run the offline Ghost package-plan regression in the ISO CI test group."""
from pathlib import Path
import subprocess
import sys
import unittest


class GhostPackagePlan(unittest.TestCase):
    def test_desktop_package_plans_follow_ghost_choice(self):
        installer_tests = Path(__file__).resolve().parent / "installer"
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(installer_tests),
             "-p", "test_ghost_option.py", "-k", "test_desktop_package_plans", "-v"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)
        self.assertIn("test_desktop_package_plans_follow_ghost_choice", result.stderr)
