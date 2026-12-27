"""The MCP server's image is published only after its test (mcp-image.yml).

On our own git server a change of the server's code lands without the test in its image
(docs/ci-runners.md, "On our own git server"). So that test comes after the landing, before
anything is published, and a failure opens the main-broken issue. This holds the workflow to it.

Run: python3 -m unittest discover -s tools/release -v
"""
import json
import pathlib
import sys
import unittest

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_main_watch  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]


class TheMcpImage(unittest.TestCase):
    def setUp(self):
        self.text = (REPO / ".github/workflows/mcp-image.yml").read_text()
        self.data = yaml.safe_load(self.text)

    def test_it_is_published_only_after_its_test_passed(self):
        steps = self.data["jobs"]["publish"]["steps"]
        test = next(i for i, step in enumerate(steps) if "bromigos-mcp/test.sh bromigos-mcp:built" in str(step.get("run")))
        out = [i for i, step in enumerate(steps) if "docker push" in str(step.get("run")) or "cosign sign" in str(step.get("run"))]
        self.assertEqual(len(out), 2)
        for i in out:
            self.assertGreater(i, test)
            self.assertEqual(steps[i]["if"], steps[test]["if"], "one that runs where the test was left out, or although it failed")
        self.assertNotRegex(steps[test]["if"], r"always|failure|cancelled")
        self.assertFalse([step for step in [*steps, self.data["jobs"]["publish"]] if step.get("continue-on-error")])
        self.assertEqual([job for job, about in self.data["jobs"].items() if "docker push" in json.dumps(about)], ["publish"], "no other job publishes it")
        other = [path.name for path in (REPO / ".github/workflows").glob("*.y*ml") if "push" in path.read_text() and "bromigos-org/bromigos-mcp" in path.read_text()]
        self.assertEqual(other, ["mcp-image.yml"])

    def test_it_runs_after_the_packages_of_every_landing_were_built(self):
        self.assertEqual(self.data[True]["workflow_run"], {"workflows": ["packages"], "types": ["completed"], "branches": ["main"]})

    def test_its_failure_opens_the_main_broken_issue(self):
        watch = test_main_watch.MainWatch()
        run = test_main_watch.run
        body = watch.watch(run("workflow_run", "failure", 22), run("workflow_run", "success", 21), file=self.text)
        self.assertIn("https://example.invalid/workflow_run/22", body)
        self.assertEqual(watch.watch(run("workflow_run", "success", 23), run("workflow_run", "failure", 22), file=self.text), "")


if __name__ == "__main__":
    unittest.main()
