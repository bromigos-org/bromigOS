"""A public repository never asks for a homelab runner (docs/public.md, "The GitHub
repositories"; packaging/README.md). The homelab's runner group takes no public
repository, so such a job waits in the queue until GitHub drops it: on 2026-12-11
CI_RUNNER still named homelab-amd64-ci-general after bromigOS went public (BROMI-325).

Every `runs-on` that reads a CI_RUNNER* variable is guarded: CI_RUNNER (the paid hosted
runner) only where the repository is private or the label is not a homelab one, every
other CI_RUNNER_* variable only in a private repository. The same holds for the job
settings that follow the runner (the /ci-cache volume).

Run: python3 -m unittest discover -s tools/release -v
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLAIN_GUARD = "(github.event.repository.private || !startsWith(vars.CI_RUNNER, 'homelab-')) && "
PRIVATE_GUARD = "github.event.repository.private && "


def expressions():
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
        with open(path) as f:
            for n, line in enumerate(f, 1):
                m = re.match(r"^\s*(runs-on|volumes): \$\{\{ (.*) \}\}\s*$", line)
                if m and "vars.CI_RUNNER" in m.group(2):
                    yield f"{os.path.basename(path)}:{n}", m.group(1), m.group(2)


class PublicNeverAsksTheLab(unittest.TestCase):
    def test_every_runner_variable_is_guarded(self):
        seen = 0
        for where, key, expr in expressions():
            seen += 1
            with self.subTest(where=where):
                self.assertTrue(expr.startswith(PRIVATE_GUARD) or expr.startswith(PLAIN_GUARD), expr)
                if expr.startswith(PLAIN_GUARD):
                    self.assertIsNone(re.search(r"vars\.CI_RUNNER_", expr), "CI_RUNNER_* counts only in a private repository")
        self.assertGreater(seen, 40)

    def test_the_guard_reads_as_meant(self):
        # GitHub's && binds tighter than ||: public with a homelab label -> the fallback.
        def run(private, label, pr_from_branch=True):
            ok = (private or not label.startswith("homelab-")) and pr_from_branch and label
            return ok or "ubuntu-latest"
        self.assertEqual(run(False, "homelab-amd64-ci-general"), "ubuntu-latest")
        self.assertEqual(run(False, "blacksmith-4vcpu-ubuntu-2404"), "blacksmith-4vcpu-ubuntu-2404")
        self.assertEqual(run(True, "homelab-amd64-ci-general"), "homelab-amd64-ci-general")
        self.assertEqual(run(False, "blacksmith-4vcpu-ubuntu-2404", pr_from_branch=False), "ubuntu-latest")


if __name__ == "__main__":
    unittest.main()
