"""answers.optional_packages: an online install never asks the repositories for a package
built only onto the medium (bromigos-fieldkit), which made online Server installs fail with
"target not found: bromigos-fieldkit"."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "profile", "airootfs",
                                "usr", "local", "lib", "bromigos-iso"))
import answers  # noqa: E402


class OptionalPackages(unittest.TestCase):
    def test_online_without_the_medium_skips_medium_only(self):
        got = answers.optional_packages(True, have=lambda p: False)
        self.assertNotIn("bromigos-fieldkit", got)
        self.assertIn("bromigos-boot", got)
        self.assertIn("bromigos-secureboot", got)

    def test_online_with_it_on_the_medium_keeps_it(self):
        got = answers.optional_packages(True, have=lambda p: p == "bromigos-fieldkit")
        self.assertIn("bromigos-fieldkit", got)

    def test_offline_takes_only_what_the_medium_has(self):
        got = answers.optional_packages(False, have=lambda p: p == "bromigos-boot")
        self.assertEqual(got, ["bromigos-boot"])


if __name__ == "__main__":
    unittest.main()
