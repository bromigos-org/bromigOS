"""An action of this repository is where the job checked it out: `uses: ./...` is a path
in the workspace. From 2026-12-17 the ISO build had its checkout in ci/ and asked for
./.github/..., so the weekly ISO of 2026-12-21 failed at that step, after its tests.

Run: python3 -m unittest discover -s tools/release -v
"""
import glob
import os
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class LocalActions(unittest.TestCase):
    def test_each_is_in_a_checkout_made_before_it(self):
        seen = 0
        for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
            with open(path) as f:
                jobs = yaml.safe_load(f)["jobs"]
            for name, job in jobs.items():
                places = []
                for step in job.get("steps") or []:
                    uses, given = str(step.get("uses", "")), step.get("with") or {}
                    if uses.startswith("actions/checkout@") and "repository" not in given:
                        places.append((given.get("path", "."), given.get("sparse-checkout")))
                    if not uses.startswith("./"):
                        continue
                    seen += 1
                    with self.subTest(workflow=os.path.basename(path), job=name, uses=uses):
                        inside = [os.path.relpath(uses, place) for place, sparse in places
                                  if sparse is None or any(os.path.relpath(uses, place).startswith(line.strip().strip("/")) for line in sparse.splitlines() if line.strip())]
                        self.assertTrue(any(os.path.isfile(os.path.join(ROOT, p, "action.yml")) for p in inside if not p.startswith("..")),
                                        f"not in a checkout of this job: {places}")
        self.assertGreater(seen, 8)


if __name__ == "__main__":
    unittest.main()
