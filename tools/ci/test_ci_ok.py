"""CI ok (tools/ci/ci_ok.py): which workflows a change must start, and what counts as them passing."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ci_ok  # noqa: E402

ROOT = pathlib.Path(__file__).parents[2]
A, B = ".github/workflows/a.yml", ".github/workflows/b.yml"
Q = "merge-queue/main/pr-9"


def run(path, status="completed", conclusion="success", number=1):
    return {"path": path, "status": status, "conclusion": conclusion, "run_number": number, "id": number}


class Starts(unittest.TestCase):
    def starts(self, on, files=("lib/x.py",), event="push", branch=Q):
        return ci_ok.starts(f"on:\n  {event}:{on}\njobs: {{}}\n", event, branch, files)

    def test_no_filter_always_starts(self):
        self.assertTrue(self.starts(""))

    def test_branches_and_paths(self):
        on = '\n    branches: [main, "merge-queue/**"]\n    paths: ["lib/**"]'
        self.assertTrue(self.starts(on))
        self.assertFalse(self.starts(on, files=["docs/x.md"]))
        self.assertFalse(self.starts(on, branch="feature"))

    def test_a_star_stops_at_a_slash_and_two_do_not(self):
        self.assertFalse(self.starts('\n    paths: ["lib/*"]', files=["lib/a/b.py"]))
        self.assertTrue(self.starts('\n    paths: ["lib/**"]', files=["lib/a/b.py"]))
        self.assertTrue(self.starts('\n    paths: ["**/b.py"]', files=["b.py"]))
        self.assertTrue(self.starts('\n    paths: ["tools/ci/*tmpguard.py"]', files=["tools/ci/test_tmpguard.py"]))

    def test_the_last_match_decides(self):
        on = '\n    paths: ["lib/**", "!lib/docs/**"]'
        self.assertFalse(self.starts(on, files=["lib/docs/a"]))
        self.assertTrue(self.starts(on, files=["lib/docs/a", "lib/b"]))

    def test_paths_ignore_tags_types_and_lists(self):
        self.assertFalse(self.starts('\n    paths-ignore: ["docs/**"]', files=["docs/a"]))
        self.assertTrue(self.starts('\n    paths-ignore: ["docs/**"]', files=["docs/a", "b"]))
        self.assertFalse(self.starts('\n    tags: ["v*"]'))
        self.assertFalse(self.starts("\n    types: [labeled]", event="pull_request", branch="main"))
        self.assertTrue(ci_ok.starts("on: [push, pull_request]\njobs: {}", "push", Q, []))
        self.assertFalse(ci_ok.starts("on: workflow_dispatch\njobs: {}", "push", Q, []))

    def test_what_it_cannot_read_is_refused(self):
        for text in ("on: [", "jobs: {}", 'on:\n  push:\n    paths: ["lib/[!a]"]\n', "on:\n  push:\n    paths: 3\n"):
            with self.assertRaises(ci_ok.Unreadable):
                ci_ok.expected({A: text}, "push", Q, ["lib/x"])


class Judge(unittest.TestCase):
    def judge(self, runs, off=(), waited=0, want=(A, B)):
        return ci_ok.judge(set(want), runs, set(off), waited)

    def test_every_one_passed(self):
        self.assertEqual(self.judge([run(A), run(B + "@refs/heads/main")]), ([], []))

    def test_only_success_passes(self):
        for end in ("failure", "cancelled", "skipped", "neutral", "timed_out", "action_required", "stale", "startup_failure", None):
            self.assertEqual(len(self.judge([run(A), run(B, conclusion=end)])[1]), 1, end)

    def test_queued_waits(self):
        for status in ("queued", "in_progress", "waiting", "pending", "requested", None):
            waits, bad = self.judge([run(A), run(B, status=status, conclusion=None)])
            self.assertEqual((len(waits), bad), (1, []), status)

    def test_one_that_never_started_waits_then_fails_by_name(self):
        self.assertEqual(self.judge([run(A)]), (["b.yml hasn't started"], []))
        self.assertEqual(self.judge([run(A)], waited=ci_ok.START_MINUTES), ([], ["b.yml never started"]))

    def test_one_switched_off_fails_at_once(self):
        self.assertEqual(self.judge([run(A)], off=[B])[1], ["b.yml is switched off in GitHub"])

    def test_the_newest_run_decides(self):
        self.assertEqual(self.judge([run(A), run(B, conclusion="cancelled", number=1), run(B, number=2)])[1], [])
        self.assertEqual(len(self.judge([run(A), run(B, conclusion="failure", number=2), run(B, number=1)])[1]), 1)


class ThisRepository(unittest.TestCase):
    def test_every_workflow_here_can_be_read(self):
        for event, branch in (("push", Q), ("pull_request", "main"), ("merge_group", "main")):
            found = ci_ok.expected(ci_ok.here(ROOT), event, branch, ["lib/bromigos_mcp.py", "docs/media.md"])
            self.assertIn(".github/workflows/assets.yml", found)
            self.assertIn(".github/workflows/media.yml", found)
            self.assertNotIn(ci_ok.SELF, found)

    def test_this_one_runs_every_time(self):
        for event, branch in (("push", Q), ("pull_request", "main"), ("merge_group", "main")):
            self.assertTrue(ci_ok.starts((ROOT / ci_ok.SELF).read_text(), event, branch, ["any"]))


if __name__ == "__main__":
    unittest.main()
