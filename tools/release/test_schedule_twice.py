"""A second start of release-schedule right after the first does nothing twice (bromigOS#1052).

GitHub's clock no longer starts release-schedule: the lab's timer does, as a workflow_dispatch run
with dry run off. A timer can fire twice, or a person can start a run beside it. The workflow's
concurrency group (`release-schedule`, cancel-in-progress false) makes the second wait for the
first, so the second decides only after the first has started release-prepare or release-promote.
These tests run tools/release/schedule.py's own commands twice against a stand-in GitHub that
changes the way the first run's start changes the real one, and show the second skips, with a
reason the workflow posts on the release schedule issue.

The stand-in serves only the routes these commands read, in GitHub's REST shapes
(https://docs.github.com/en/rest, API version 2022-11-28, read 2026-12-31):
- GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs?status=... (the release workflows) or
  ?branch=main&event=... (iso.yml, none held here): {"total_count", "workflow_runs": [{"id", "name", "html_url", "status"}]}
- GET /repos/{owner}/{repo}/pulls?state=open: [{"number", "draft", "head": {"ref"}}]
- GET /repos/{owner}/{repo}/issues?state=open&labels=...: [{"number", "body", "author_association"}]
- GET /repos/{owner}/{repo}/releases/tags/{tag}: {"name", "published_at", "draft"}, 404 when there is none
Each answers what GitHub holds, unfiltered: the filtering is schedule.py's own (open_release_prs keeps
non-draft PRs whose head is release/v..., schedule.py:230-233; running_releases leaves out the run
asking, schedule.py:236-243). Any other route, state or repository fails the way schedule.gh_json
fails on a gh error (RuntimeError, schedule.py:110-116), so a read these tests don't expect is never
answered by accident. The tags and merges are a real git repository's (a temporary one), read by
schedule.py's own unreleased, next_version and candidate; only ci_red (it runs release.py ci-green,
tested in test_release.py) is a stand-in, answering green.

Run: python3 -m unittest discover -s tools/release -v
"""
import argparse, contextlib, datetime, importlib.util, os, pathlib, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock


def _load_schedule():
    """This folder's schedule.py, by its path: the name alone could find another module called schedule.
    The one test_schedule.py loaded is reused, so both patch the same module."""
    path = pathlib.Path(__file__).resolve().with_name("schedule.py")
    loaded = sys.modules.get("schedule")
    if loaded is not None and pathlib.Path(getattr(loaded, "__file__", "") or "").resolve() == path:
        return loaded
    spec = importlib.util.spec_from_file_location("schedule", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["schedule"] = module
    spec.loader.exec_module(module)  # it puts its own folder on the path for release.py
    return module


schedule = _load_schedule()

UTC = datetime.timezone.utc
MONDAY = "2026-12-21T15:00:00+00:00"
FRIDAY = "2026-12-25T18:30:00+00:00"
WORKFLOWS = ("release.yml", "release-prepare.yml", "release-promote.yml")


class Repo:
    """A real git repository standing for bromigOS's checkout: main as origin/main, release tags."""

    def __init__(self, test):
        self.dir = tempfile.mkdtemp()
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.git("init", "-q", "-b", "main")
        self.commit("release: v0.1.10-rc1")
        self.git("tag", "v0.1.10-rc1")

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.run(["git", "-C", self.dir, *args], check=True, capture_output=True, text=True, env=env).stdout

    def commit(self, subject):
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")


class GitHub:
    """What GitHub holds that the schedule reads, and the stand-in for gh_json over it."""

    def __init__(self):
        self.runs = []          # [{"workflow", "id", "name", "html_url", "status"}]
        self.pulls = []         # [{"number", "draft", "head": {"ref"}}]
        self.releases = {}      # {tag: {"name", "published_at", "draft"}}
        self.asked = []

    def start(self, workflow):
        """What `gh workflow run` does: a queued run of that workflow."""
        n = len(self.runs) + 1
        name = workflow.removesuffix(".yml")
        self.runs.append({"workflow": workflow, "id": 9000 + n, "name": name,
                          "html_url": f"https://example.invalid/runs/{9000 + n}", "status": "queued"})

    def gh_json(self, path, token=None):
        self.asked.append(path)
        route, _, query = path.partition("?")
        args = dict(kv.split("=", 1) for kv in query.split("&") if kv)
        m = re.fullmatch(r"repos/([^/]+/[^/]+)/actions/workflows/([^/]+)/runs", route)
        if m and m[1] == schedule.REPO and m[2] in WORKFLOWS and args.get("status") in ("queued", "in_progress"):
            runs = [{k: v for k, v in r.items() if k != "workflow"} for r in self.runs
                    if r["workflow"] == m[2] and r["status"] == args["status"]]
            return {"total_count": len(runs), "workflow_runs": runs[:int(args.get("per_page", 30))]}
        if m and m[1] == schedule.REPO and m[2] == "iso.yml" and args.get("branch") == "main" \
                and args.get("event") in schedule.ISO_PUBLISHING_EVENTS:
            runs = [{k: v for k, v in r.items() if k != "workflow"} for r in self.runs
                    if r["workflow"] == "iso.yml" and r.get("event") == args["event"]]
            return {"total_count": len(runs), "workflow_runs": runs[:int(args.get("per_page", 30))]}
        if route == f"repos/{schedule.REPO}/pulls" and args.get("state") == "open":
            return list(self.pulls)
        m = re.fullmatch(r"repos/([^/]+/[^/]+)/issues", route)
        if m and m[1] in (schedule.REPO, schedule.VECTOR) and args.get("state") == "open":
            return []
        m = re.fullmatch(r"repos/([^/]+/[^/]+)/releases/tags/([^/]+)", route)
        if m and m[1] == schedule.REPO and m[2] in self.releases:
            return dict(self.releases[m[2]])
        raise RuntimeError(f"GitHub {route}: gh exit 1")  # what gh_json raises on a 404 or an unserved route


def decide(command, gh, repo, now, **patches):
    """One run of `schedule.py rc|stable --event workflow_dispatch`, as the lab's timer starts it: what it emits."""
    seen = []
    with mock.patch.object(schedule, "gh_json", side_effect=gh.gh_json), mock.patch.object(schedule, "ROOT", repo.dir), \
            mock.patch.object(schedule, "ci_red", return_value=""), \
            mock.patch.object(schedule, "emit", side_effect=lambda **kv: seen.append(kv)), \
            mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "1"}):
        with mock.patch.multiple(schedule, **patches) if patches else contextlib.nullcontext():
            getattr(schedule, f"{command}_cmd")(argparse.Namespace(now=now, vector=None, event="workflow_dispatch"))
    return seen[0]


class CandidateTwice(unittest.TestCase):
    def setUp(self):
        self.gh = GitHub()
        self.gh.releases["v0.1.10-rc1"] = {"name": "bromigOS 0.1.10-rc1", "published_at": "2026-12-18T17:00:00Z", "draft": False}
        self.repo = Repo(self)
        self.repo.commit("hw: detect GPUs (#727)")  # merged since the last release

    def rc(self):
        return decide("rc", self.gh, self.repo, MONDAY)

    def test_the_second_start_finds_release_prepare_running(self):
        first = self.rc()
        self.assertEqual((first["due"], first["version"]), ("1", "0.1.10"), first)
        self.gh.start("release-prepare.yml")  # the workflow's "Start release-prepare" step
        second = self.rc()
        self.assertEqual(second["due"], "0", "a second release-prepare would open a second release PR")
        self.assertIn("a release is running now: release-prepare (https://example.invalid/runs/9001)", second["reason"])
        self.gh.runs[0]["status"] = "in_progress"
        self.assertEqual(self.rc()["due"], "0")

    def test_once_its_pr_is_open_the_next_start_waits_for_it(self):
        self.gh.start("release-prepare.yml")
        self.gh.runs[0]["status"] = "completed"
        self.assertEqual(self.rc()["due"], "1", "a finished release-prepare that opened no PR holds nothing")
        self.gh.pulls.append({"number": 731, "draft": False, "head": {"ref": "release/v0.1.10-rc2"}})
        again = self.rc()
        self.assertEqual(again["due"], "0")
        self.assertIn("the release PR #731 (release/v0.1.10-rc2) is still open", again["reason"])

    def test_only_an_open_release_pr_holds_it(self):
        """schedule.py's own filter, not the stand-in's: a draft or another branch's PR doesn't hold the candidate."""
        self.gh.pulls += [{"number": 732, "draft": True, "head": {"ref": "release/v0.1.10-rc2"}},
                          {"number": 733, "draft": False, "head": {"ref": "hw-gpus"}}]
        self.assertEqual(self.rc()["due"], "1")

    def test_once_released_the_next_start_finds_nothing_new(self):
        """After the release PR lands and release.yml tags it, the merge is in that release."""
        self.repo.commit("release: v0.1.10-rc2 (#731)")
        self.repo.git("tag", "v0.1.10-rc2")
        again = self.rc()
        self.assertEqual(again["due"], "0")
        self.assertIn("nothing has merged since the last release (bromigOS v0.1.10-rc2)", again["reason"])

    def test_a_skip_says_why(self):
        """The workflow posts on the release schedule issue whenever the decision has a reason."""
        self.gh.start("release.yml")
        skipped = self.rc()
        self.assertEqual(skipped["due"], "0")
        self.assertIn("a release is running now: release", skipped["reason"])


class StableTwice(unittest.TestCase):
    def setUp(self):
        self.gh = GitHub()
        self.gh.releases["v0.1.10-rc1"] = {"name": "bromigOS 0.1.10-rc1", "published_at": "2026-12-22T17:00:00Z", "draft": False}
        self.repo = Repo(self)

    def stable(self):
        # the deep checks' verdicts (the ISO build, the candidate's commit's CI, rollbacks) have their own
        # tests in test_schedule.py; here they answer "nothing holds it". candidate() still reads GitHub
        return decide("stable", self.gh, self.repo, FRIDAY, iso_red=mock.Mock(return_value=""),
                      commit_red=mock.Mock(return_value=[]), rollback=mock.Mock(return_value=""))

    def test_the_second_start_finds_release_promote_running(self):
        first = self.stable()
        self.assertEqual((first["due"], first["rc"]), ("1", "v0.1.10-rc1"), first)
        self.gh.start("release-promote.yml")  # the workflow's "Start release-promote" step
        second = self.stable()
        self.assertEqual(second["due"], "0", "a second release-promote would tag the same release again")
        self.assertIn("a release is running now: release-promote", second["reason"])

    def test_once_promoted_the_next_start_finds_it_stable(self):
        """release-promote tags v0.1.10 on the candidate's commit; schedule.py reads that tag, nothing tells it."""
        self.gh.start("release-promote.yml")
        self.gh.runs[0]["status"] = "completed"
        self.assertEqual(self.stable()["due"], "1", "a finished promotion that tagged nothing holds nothing")
        self.repo.git("tag", "v0.1.10", "v0.1.10-rc1")
        again = self.stable()
        self.assertEqual(again["due"], "0")
        self.assertIn("v0.1.10-rc1 is stable already", again["reason"])


class StandIn(unittest.TestCase):
    def test_it_refuses_what_it_does_not_serve(self):
        gh = GitHub()
        for path in (f"repos/{schedule.REPO}/actions/workflows/iso.yml/runs?status=queued",
                     f"repos/{schedule.REPO}/releases/tags/v9.9.9",
                     f"repos/{schedule.REPO}/pulls?state=closed",
                     "repos/someone/else/pulls?state=open"):
            with self.assertRaises(RuntimeError, msg=path):
                gh.gh_json(path)


if __name__ == "__main__":
    unittest.main()
