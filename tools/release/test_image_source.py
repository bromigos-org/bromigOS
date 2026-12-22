"""The jobs that publish and sign the public images run main's code only. `workflow_run` with
`branches: [main]` also starts for a fork's pull request from a branch the fork calls main."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

FLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


class ImageSource(unittest.TestCase):
    def test_who_starts_a_publish(self):
        us, main = "bromigos-org/bromigOS", "refs/heads/main"
        after = {"event": "push", "conclusion": "success", "head_repository": {"full_name": us}}
        starts = {"a push to main": ({"event_name": "push"}, main, True), "by hand on main": ({"event_name": "workflow_dispatch"}, main, True),
                  "by hand on a branch": ({"event_name": "workflow_dispatch"}, "refs/heads/x", False), "on Main": ({"event_name": "workflow_dispatch"}, "refs/heads/Main", False),
                  "packages after a push": (after, main, True), "packages by hand": ({**after, "event": "workflow_dispatch"}, main, True),
                  "packages failed": ({**after, "conclusion": "failure"}, main, False), "a pull request here": ({**after, "event": "pull_request"}, main, False),
                  "a fork's pull request": ({**after, "event": "pull_request", "head_repository": {"full_name": "x/bromigOS"}}, main, False),
                  "a fork's push": ({**after, "head_repository": {"full_name": "x/bromigOS"}}, main, False), "a pull request": ({"event_name": "pull_request"}, "refs/pull/1/merge", False)}
        for name in ("mcp-image.yml", "board-image.yml"):
            job = yaml.safe_load((FLOWS / name).read_text())["jobs"]["publish"]
            # GitHub compares without capitals
            condition = re.sub(r"github(?:\.\w+)+", lambda m: f"at('{m.group(0)}')", " ".join(job["if"].split()).lower()).replace("&&", "and").replace("||", "or")
            for what, (given, ref, want) in starts.items():
                event = given if "event_name" in given else {"event_name": "workflow_run", "event": {"workflow_run": given}}
                github = {"repository": us, "ref": ref, **event}

                def at(path):
                    value = github
                    for part in path.split(".")[1:]:
                        value = value.get(part) if isinstance(value, dict) else None
                    return value.lower() if isinstance(value, str) else value
                ran = bool(eval(condition, {"at": at})) and subprocess.run(["bash", "-e", "-c", job["steps"][0]["run"]], env={**os.environ, "GITHUB_REF": ref}).returncode == 0
                self.assertEqual(ran, want, (name, what))

    def test_a_commit_that_is_not_on_main_ends_the_job_before_its_scripts_run(self):
        checks = []
        for name in ("mcp-image.yml", "board-image.yml"):
            steps = yaml.safe_load((FLOWS / name).read_text())["jobs"]["publish"]["steps"]
            where = next(i for i, s in enumerate(steps) if "checkout" in s.get("uses", ""))
            checks.append(steps[where + 1])
            self.assertEqual((checks[-1]["if"], steps[where]["with"]["fetch-depth"]), (steps[where]["if"], 0), name)
            self.assertFalse([s for s in steps[:where] if "packaging/" in s.get("run", "") or "board/" in s.get("run", "")], name)
        check = checks[0]
        self.assertEqual(checks[1]["run"], check["run"])
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=d, env=env, check=True, capture_output=True)

            def ends():
                return subprocess.run(["bash", "-e", "-c", check["run"]], cwd=d, env=env, capture_output=True).returncode
            git("init", "-q", "-b", "main")
            git("commit", "-q", "--allow-empty", "-m", "one")
            git("commit", "-q", "--allow-empty", "-m", "two")
            git("remote", "add", "origin", str(Path(d, ".git")))
            self.assertEqual(ends(), 0)
            git("checkout", "-q", "HEAD~1")
            self.assertEqual(ends(), 0, "main has moved on since")
            git("checkout", "-q", "-b", "fork/main")
            git("commit", "-q", "--allow-empty", "-m", "theirs")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.assertEqual(ends(), 1, "whatever the checkout calls origin/main")


if __name__ == "__main__":
    unittest.main()
