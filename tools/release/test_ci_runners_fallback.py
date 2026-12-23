"""A routing expression's fallback is called GitHub's runner only when GitHub hosts that label
(tools/release/ci_runners.py, docs/ci-runners.md "How to read the table").

The page says a runner followed by a variable in brackets is GitHub's runner. A fallback such as
a paid provider's label or a self-hosted one must not be shown that way.

Run: python3 -m unittest discover -s tools/release -p 'test_ci_runners_fallback.py' -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ci_runners  # noqa: E402


def private(fallback, variable="CI_RUNNER_SMOKE"):
    return "${{ " + ci_runners.PRIVATE_GUARD + f"!inputs.hosted && vars.{variable} || '{fallback}' }}}}"


class Fallback(unittest.TestCase):
    def test_a_custom_fallback_is_not_described_as_github_hosted(self):
        for label in ("blacksmith-4vcpu-ubuntu-2404", "self-hosted", "homelab-build"):
            with self.subTest(label=label):
                runner, lab = ci_runners.classify(private(label), None, [])
                self.assertNotEqual(runner, f"`{label}` (`CI_RUNNER_SMOKE` only when private)")
                self.assertIn("GitHub doesn't host", runner)
                self.assertIn(f"`{label}`", runner)
                self.assertEqual(lab, "when private")

    def test_a_github_hosted_fallback_keeps_its_wording(self):
        for label in ("ubuntu-latest", "ubuntu-24.04", "ubuntu-24.04-arm", "macos-15", "windows-latest"):
            with self.subTest(label=label):
                self.assertEqual(
                    ci_runners.classify(private(label), None, []),
                    (f"`{label}` (`CI_RUNNER_SMOKE` only when private)", "when private"),
                )

    def test_the_page_explains_a_fallback_github_does_not_host(self):
        with open(os.path.join(ci_runners.ROOT, "docs", "ci-runners.md"), encoding="utf-8") as handle:
            self.assertIn("GitHub doesn't host", handle.read().split(ci_runners.START)[0])


if __name__ == "__main__":
    unittest.main()
