"""rerun_stopped.py's choice, over recorded shapes (a run whose desktop job's
lab runner was stopped under it, 2026-11-30, 19:32 UTC).

    python3 -m unittest discover -s .github/scripts -p 'test_rerun_stopped.py'
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rerun_stopped as R  # noqa: E402

LAB = "homelab-amd64-ci-docker-8qh92-runner-xrgc9"
SHUTDOWN = ("2026-11-30T19:32:51.0886571Z ##[error]The runner has received a shutdown signal. This can happen when the runner "
            "service is stopped, or a manually started runner is canceled.\n2026-11-30T19:32:51.0957394Z ##[error]The operation was canceled.\n")
LOST = "2026-11-30T19:40:02.1Z ##[error]The self-hosted runner: x lost communication with the server. Verify the machine is running.\n"
TEST_FAILED = "test session::tests::rolls ... FAILED\n2026-11-30T19:41:00.1Z ##[error]Process completed with exit code 101.\n"


def job(id_, name, log, runner=LAB, conclusion="failure", attempt=1):
    return {"id": id_, "name": name, "runner_name": runner, "conclusion": conclusion, "run_attempt": attempt, "_log": log}


def choose(jobs, annotations=None):
    logs = {j["id"]: j["_log"] for j in jobs}
    picked = R.pick(jobs, lambda i: (annotations or {}).get(i, [{"message": "The operation was canceled."}]), lambda i: logs[i])
    return (picked[0]["name"], picked[1][:40]) if picked else None


class Unreadable(unittest.TestCase):
    """2026-11-30 20:21 and 20:29 UTC: the token had no `checks: read`, the
    annotations answered 403, and the helper's own run went red over it (on
    run 46494934162 it re-ran nothing though five jobs' runners were stopped)."""

    def forbidden(self, *_):
        raise R.urllib.error.HTTPError("https://api.github.com/x", 403, "Forbidden", {}, None)

    def test_a_refused_read_is_no_signal_never_a_failure(self):
        jobs = [job(1, "Flutter — tests 1/2", TEST_FAILED)]
        self.assertIsNone(R.pick(jobs, self.forbidden, lambda i: TEST_FAILED))
        self.assertIsNone(R.pick(jobs, self.forbidden, self.forbidden))

    def test_the_log_alone_finds_it_without_asking_for_annotations(self):
        asked = []
        picked = R.pick([job(2, "HQ site", SHUTDOWN)], lambda i: asked.append(i) or [], lambda i: SHUTDOWN)
        self.assertEqual((picked[0]["name"], asked), ("HQ site", []))


class Choice(unittest.TestCase):
    def test_a_shutdown_signal_is_re_run(self):
        self.assertEqual(choose([job(1, "CI ok", TEST_FAILED, runner="homelab-amd64-w1-vzdzm-runner-cxglb"), job(2, "Desktop", SHUTDOWN)]),
                         ("Desktop", "The runner has received a shutdown signa"))

    def test_lost_communication_is_re_run(self):
        self.assertEqual(choose([job(3, "Watch", LOST)]), ("Watch", "The self-hosted runner: x lost communica"))

    def test_the_annotation_alone_is_enough(self):
        self.assertEqual(choose([job(4, "HQ site", "")], {4: [{"message": "The runner has received a shutdown signal."}]})[0], "HQ site")

    def test_a_real_test_failure_is_never_re_run(self):
        self.assertIsNone(choose([job(5, "Engine — unit tests", TEST_FAILED)]))
        # the words in a test's own output are not the runner's error line
        self.assertIsNone(choose([job(6, "Engine — unit tests", "assert msg == 'The runner has received a shutdown signal'\n" + TEST_FAILED)]))

    def test_the_arm64_machines_runners_count_too(self):
        # homelab-arm64's ARC pods (CI_RUNNER_ARM64): the same pod name shape
        self.assertEqual(choose([job(11, "Flutter — tests 1/2", SHUTDOWN, runner="homelab-arm64-7xk2p-runner-q9z4m")])[0], "Flutter — tests 1/2")

    def test_only_once_only_lab_runners_only_red_jobs(self):
        self.assertIsNone(choose([job(7, "Desktop", SHUTDOWN, attempt=2)]), "a second stop is a person's question")
        self.assertIsNone(choose([job(8, "Desktop", SHUTDOWN, runner="GitHub Actions 12")]))
        self.assertIsNone(choose([job(9, "Desktop", SHUTDOWN, conclusion="success")]))
        self.assertEqual(choose([job(10, "Desktop", SHUTDOWN, conclusion="cancelled")])[0], "Desktop")


class NeverAcquired(unittest.TestCase):
    """2026-12-21 22:58 and 12-22 04:26 UTC: mcp standalone's macos-latest leg was
    cancelled after 15 minutes with no runner and GitHub's annotation that no hosted
    runner took it; main stayed red and no release candidate could be cut."""

    NOT_TAKEN = [{"message": "The job was not acquired by Runner of type hosted even after multiple attempts"},
                 {"message": "Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times."}]

    def test_a_job_no_hosted_runner_took_is_asked_for_again_a_few_hours(self):
        mac = job(20, "Install and use it (macos-latest)", "", runner="", conclusion="cancelled")
        self.assertEqual(choose([mac], {20: self.NOT_TAKEN}), ("Install and use it (macos-latest)", "The job was not acquired by Runner of ty"))
        # 2026-12-28: four attempts in a row found no Mac, and the helper had asked again only once
        for attempt in (2, 4, R.UNACQUIRED_ATTEMPTS - 1):
            self.assertIsNotNone(choose([{**mac, "run_attempt": attempt}], {20: self.NOT_TAKEN}), f"attempt {attempt}")
        for attempt in (R.UNACQUIRED_ATTEMPTS, R.UNACQUIRED_ATTEMPTS + 1):
            self.assertIsNone(choose([{**mac, "run_attempt": attempt}], {20: self.NOT_TAKEN}), "it ends: then it is a person's question")
        for unknown in (None, "1", 0, True):
            self.assertIsNone(choose([{**mac, "run_attempt": unknown}], {20: self.NOT_TAKEN}), f"attempt {unknown!r} isn't a known one")
        self.assertIsNone(choose([{k: v for k, v in mac.items() if k != "run_attempt"}], {20: self.NOT_TAKEN}))

    def test_mcp_standalone_is_watched(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "..", "workflows", "rerun-stopped.yml"), encoding="utf-8") as handle:
            head = handle.read().split("types: [completed]")[0]
        self.assertIn("\n      - mcp standalone\n", head, "its macOS legs run on GitHub's hosted pool, which runs full")

    def test_only_that_words_and_only_with_no_runner(self):
        self.assertIsNone(choose([job(21, "Install", "", runner="", conclusion="cancelled")], {21: [{"message": "The operation was canceled."}]}))
        self.assertIsNone(choose([job(21, "Install", "", runner="", conclusion="cancelled", attempt=2)], {21: [{"message": "The operation was canceled."}]}),
                          "a later attempt that a person cancelled stays cancelled")
        # a hosted runner that ran it and failed is the code's failure, whatever the annotations say
        self.assertIsNone(choose([job(22, "Install", TEST_FAILED, runner="GitHub Actions 1000030125")], {22: self.NOT_TAKEN}))


class Asks(unittest.TestCase):
    """main() on main's run whose Mac job no runner took."""

    def sent(self, newest=100, runner="", log="", attempt=3, others=()):
        sent = []
        mac = job(30, "Build it on a Mac", log, runner=runner, conclusion="cancelled", attempt=attempt)

        def call(method, path, body=None):
            sent.append((method, path))
            if "/jobs?" in path:
                return {"jobs": [mac, *others]}
            if "/annotations" in path:
                return [] if "/check-runs/39/" in path else NeverAcquired.NOT_TAKEN
            if "/workflows/7/runs?" in path:
                self.assertIn("branch=main&event=push", path)
                if newest is None:
                    raise OSError("no answer")
                return {"workflow_runs": [{"id": newest}]}
            return None

        event = {"workflow_run": {"id": 100, "name": "mcp standalone", "workflow_id": 7, "event": "push", "head_branch": "main",
                                  "head_repository": {"full_name": "o/r"}, "pull_requests": []}}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "event.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(event, handle)
            with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_PATH": path}), \
                 mock.patch.object(R, "call", call), mock.patch.object(R, "log_tail", lambda *_: log), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(R.main(), 0)
        return [path for method, path in sent if method == "POST"]

    def asked(self, *args, **more):
        return self.sent(*args, **more) == ["/repos/o/r/actions/jobs/30/rerun"]

    def test_jobs_no_runner_took_go_again_together(self):
        """2026-12-28: of two Mac jobs one was re-run; the other came along as cancelled, its annotation gone."""
        second = job(31, "Install and use it (macos-latest)", "", runner="", conclusion="cancelled", attempt=3)
        passed = job(32, "Linux", "", runner="GitHub Actions 5", conclusion="success", attempt=3)
        skipped = job(33, "Publish", "", runner="", conclusion="skipped", attempt=3)
        self.assertEqual(self.sent(others=[second, passed, skipped]), ["/repos/o/r/actions/runs/100/rerun-failed-jobs"])
        # beside a job that ran and failed, or that a person cancelled, only the one without a runner
        for red in (job(34, "Tests", TEST_FAILED, runner="GitHub Actions 6", attempt=3),
                    {**second, "id": 39}, {**job(35, "Tests", "", runner="GitHub Actions 6", attempt=3), "conclusion": "timed_out"}):
            self.assertEqual(self.sent(others=[red]), ["/repos/o/r/actions/jobs/30/rerun"], red["name"])
        self.assertEqual(self.sent(attempt=R.UNACQUIRED_ATTEMPTS, others=[{**second, "run_attempt": R.UNACQUIRED_ATTEMPTS}]), [])

    def test_it_asks_again_while_the_run_is_the_newest(self):
        self.assertTrue(self.asked(newest=100))
        self.assertTrue(self.asked(newest=None), "a list that can't be read does not stop it")

    def test_a_newer_run_counts_instead(self):
        self.assertFalse(self.asked(newest=101))

    def test_a_stopped_lab_job_is_re_run_whatever_came_after(self):
        self.assertTrue(self.asked(newest=101, runner=LAB, log=SHUTDOWN, attempt=1))


def _github_if(expression: str, context: dict) -> bool:
    """A GitHub expression of the shapes the re-run job's `if` uses (&&, ||, ==, parentheses,
    dotted context, 'strings'), evaluated against `context`: the condition as written, not a copy."""
    import re
    def look(match):
        value = context
        for part in match.group(0).split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return repr(value)
    text = re.sub(r"\bgithub(?:\.[A-Za-z_]+)+", look, expression)
    text = text.replace("&&", " and ").replace("||", " or ")
    bare = re.sub(r"'[^'\\]*'", "", text)  # the quoted values aside, only operators, names and parentheses
    assert re.fullmatch(r"[\s()=!]*", re.sub(r"\b(?:and|or|None|True|False)\b", "", bare)), text
    return bool(eval(text, {"__builtins__": {}}, {}))  # noqa: S307 (only the shapes asserted above)


class WhenItRuns(unittest.TestCase):
    """While public, only main's push runs (GitHub's macOS pool can leave main red); never a pull
    request's (the merge line cancels those: about 43 empty jobs on 22 Dec 2026). While private, any."""

    def condition(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "..", "workflows", "rerun-stopped.yml"), encoding="utf-8") as handle:
            text = handle.read()
        job = text.split("\n  rerun:\n", 1)[1]
        block = job.split("    if: >-\n", 1)[1]
        lines = []
        for line in block.split("\n"):
            if not line.startswith("      "):
                break
            lines.append(line.strip())
        return " ".join(lines)

    def runs(self, private, event, branch, conclusion="failure"):
        return _github_if(self.condition(), {"github": {"event_name": "workflow_run", "event": {
            "repository": {"private": private}, "workflow_run": {"event": event, "head_branch": branch, "conclusion": conclusion}}}})

    def test_public_main_runs_public_pull_request_does_not(self):
        self.assertTrue(self.runs(False, "push", "main"))
        self.assertFalse(self.runs(False, "pull_request", "fix-something"))
        self.assertFalse(self.runs(False, "push", "merge-queue/main/pr-742"), "the merge line's own branches are its runs")
        self.assertFalse(self.runs(False, "schedule", "main"))
        self.assertTrue(self.runs(False, "push", "main", conclusion="cancelled"))
        self.assertFalse(self.runs(False, "push", "main", conclusion="success"))

    def test_private_any_red_run(self):
        self.assertTrue(self.runs(True, "pull_request", "fix-something"))
        self.assertTrue(self.runs(True, "push", "main"))


class WatchList(unittest.TestCase):
    """Every workflow that runs on the lab's runners is watched: the helper
    once missed a cut-off package publish (2026-11-30) because that workflow
    was not in its list."""

    def test_every_lab_workflow_is_watched(self):
        import glob
        import re
        here = os.path.dirname(os.path.abspath(__file__))
        flows = os.path.join(here, "..", "workflows")
        with open(os.path.join(flows, "rerun-stopped.yml"), encoding="utf-8") as handle:
            text = handle.read()
        watched = set(re.findall(r"^      - (.+?)\s*$", text.split("types: [completed]")[0], re.M))
        missing = []
        for path in sorted(glob.glob(os.path.join(flows, "*.yml"))):
            with open(path, encoding="utf-8") as handle:
                body = handle.read()
            # a workflow without a name is called by its path, as GitHub names it
            found = re.search(r"^name:\s*(.+?)\s*$", body, re.M)
            name = found.group(1).strip("\"'") if found else os.path.relpath(path, os.path.join(here, "..", ".."))
            on = body.split("\non:", 1)[1].split("\n\n", 1)[0] if "\non:" in body else ""
            runs_on_lab = re.search(r"runs-on:.*(vars\.CI_RUNNER|homelab-)", body)
            # called by another workflow, or run only by hand: not a red end anyone waits on
            called_only = not re.search(r"^  (push|pull_request|schedule):", on, re.M)
            if (runs_on_lab and not called_only and name not in watched and os.path.basename(path) not in ("rerun-stopped.yml", "main-watch.yml", "main-bisect.yml")):
                missing.append(f"{os.path.basename(path)} ({name})")
        self.assertEqual(missing, [], "a workflow on the lab's runners that the re-run helper does not watch")


if __name__ == "__main__":
    unittest.main()
