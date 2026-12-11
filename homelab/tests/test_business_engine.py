"""`bromigos business engine take`: the engine fetched at one commit, the control repository
cloned fresh, the engine's own take run there, a pull request opened; --check changes nothing;
refusals before anything is written. `gh` is stood in for (no network, no one's login); `git`
is real, on throwaway repositories.

    PYTHONPATH=lib python -m unittest discover -s tests -p test_business_engine.py
"""
import contextlib
import io
import io as _io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from bromigos_homelab.business import cli, engine as E

FIX = Path(__file__).resolve().parent / "fixtures" / "business"
SHA = "b" * 40
FAKE_TAKE = r'''
import json, os, sys
a = sys.argv[1:]
into, commit, check = a[a.index("--into") + 1], a[a.index("--commit") + 1], "--check" in a
if not check:
    os.makedirs(os.path.join(into, "scripts"), exist_ok=True)
    open(os.path.join(into, "scripts", "new.py"), "w").write("new\n")
    open(os.path.join(into, ".engine.json"), "w").write(json.dumps({"commit": commit}))
print(json.dumps({"schema": 1, "commit": commit, "was": None, "add": ["scripts/new.py"], "change": [], "remove": [], "unchanged": 3,
                  "kept": ["business.yml"], "checks": [] if check else [{"check": "plan --check", "ok": True, "said": ""}], "check": check}))
'''


def engine_tarball():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = FAKE_TAKE.encode()
        info = tarfile.TarInfo("example-org-engine-bbbbbbb/scripts/engine.py")
        info.size = len(data)
        tar.addfile(info, _io.BytesIO(data))
    return buf.getvalue()


class FakeGh:
    """`gh` answers; everything else (git, python) runs for real."""

    def __init__(self, root, push=True, empty=False):
        self.root, self.push, self.calls, self.empty = root, push, [], empty
        self.variables, self.no_environments = {}, False
        self.origin = os.path.join(root, "origin.git")
        if empty:
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True, capture_output=True)
            return
        seed = os.path.join(root, "seed")
        git = lambda *a, cwd=seed: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)  # noqa: E731
        os.makedirs(seed)
        Path(seed, "business.yml").write_text("business: example\n")
        git("init", "-q", "-b", "main")
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "add", "-A")
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "seed")
        git("clone", "-q", "--bare", seed, self.origin, cwd=root)

    def __call__(self, argv, **kw):
        if argv[0] != "gh":
            return subprocess.run(argv, **kw)
        self.calls.append(argv[1:])
        ok = lambda out="": subprocess.CompletedProcess(argv, 0, out, "")  # noqa: E731
        if argv[1:3] == ["api", "user"]:
            return ok("example-founder\n")
        if argv[1:3] == ["api", "repos/example-org/agents"]:
            return ok(json.dumps({"default_branch": "main", "permissions": {"push": self.push}}))
        if argv[1:3] == ["api", "repos/example-org/agents/branches"]:
            return ok("0\n" if self.empty else "1\n")
        if argv[1:3] == ["variable", "set"]:
            self.variables[argv[3]] = argv[5]
            return ok()
        if argv[1:4] == ["api", "-X", "PUT"] or argv[1:4] == ["api", "-X", "POST"]:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 404: Not Found") if self.no_environments else ok("{}")
        if argv[1] == "api" and "/commits/" in argv[2]:
            return ok(SHA + "\n") if argv[2].endswith("/main") else subprocess.CompletedProcess(argv, 1, "", "No commit found for SHA: nope")
        if argv[1] == "api" and "/tarball/" in argv[2]:
            kw["stdout"].write(engine_tarball())
            return subprocess.CompletedProcess(argv, 0, None, b"")
        if argv[1:3] == ["repo", "clone"]:
            depth = ["--depth", "1"] if "--depth" in argv else []
            return subprocess.run(["git", "clone", "-q", *depth, "file://" + self.origin, argv[4]], capture_output=True, text=True)
        if argv[1:3] == ["pr", "create"]:
            return ok("https://github.com/example-org/agents/pull/7\n")
        if argv[1:3] == ["pr", "view"]:
            return ok(json.dumps({"state": "OPEN", "headRefOid": "c" * 40}))
        return subprocess.CompletedProcess(argv, 1, "", f"unexpected gh {argv[1:3]}")


class EngineTake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-take-")
        self.gh = FakeGh(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def take(self, **kw):
        return E.take("example-org/agents", "example-org/engine", kw.pop("ref", "main"), run=self.gh, **kw)

    def test_a_pull_request_with_the_engines_files(self):
        out = self.take()
        self.assertEqual((out["commit"], out["as"], out["pull_request"], out["pr_state"]),
                         (SHA, "example-founder", "https://github.com/example-org/agents/pull/7", "OPEN"))
        self.assertEqual(out["report"]["add"], ["scripts/new.py"])
        branches = subprocess.run(["git", "--git-dir", self.gh.origin, "branch", "--list"], capture_output=True, text=True).stdout
        self.assertIn(f"engine/{SHA[:12]}", branches)
        shown = subprocess.run(["git", "--git-dir", self.gh.origin, "show", f"engine/{SHA[:12]}:.engine.json"], capture_output=True, text=True).stdout
        self.assertEqual(json.loads(shown)["commit"], SHA)
        self.assertIn(["api", f"repos/example-org/engine/tarball/{SHA}"], self.gh.calls, "the commit, never the branch name")

    def test_check_pushes_nothing(self):
        out = self.take(check=True)
        self.assertIsNone(out["pull_request"])
        self.assertTrue(out["report"]["check"])
        branches = subprocess.run(["git", "--git-dir", self.gh.origin, "branch", "--list"], capture_output=True, text=True).stdout
        self.assertNotIn("engine/", branches)
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["pr", "create"]])

    def test_refusals_before_anything_is_written(self):
        self.gh.push = False
        with self.assertRaises(E.A.ReadError) as e:
            self.take()
        self.assertIn("example-founder may not push to example-org/agents", str(e.exception))
        self.gh.push = True
        with self.assertRaises(E.A.ReadError):
            self.take(ref="nope")
        for bad in ("main..x", "-rf", ""):
            with self.assertRaises(E.A.ReadError):
                self.take(ref=bad)
        with self.assertRaises(E.A.ReadError):
            E.take("not a repo", "example-org/engine", "main", run=self.gh)

    def test_the_command(self):
        manifest = Path(self.tmp.name, "example-co.yaml")
        manifest.write_text((FIX / "example-co.yaml").read_text())
        out, err = io.StringIO(), io.StringIO()
        real = E.take
        E.take = lambda control, engine, ref, check=False, **kw: real(control, engine, ref, check=check, run=self.gh, **kw)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", str(manifest), "--to", "main", "--engine", "example-org/engine",
                                 "--control-repo", "example-org/agents", "--check"])
            self.assertEqual(code, 0, err.getvalue())
            self.assertIn("would take 1 file: 1 new", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["engine", "take", str(manifest), "--to", "main"]), 2, "no engine named")
        finally:
            E.take = real


class FirstTake(unittest.TestCase):
    """An empty control repository (the personal space's, just made): the manifest's settings,
    then the engine, one commit pushed to the default branch, its variables and environment."""

    SETTINGS = {"business.yml": "business: Own Space\n"}
    VARIABLES = {"AGENT_APP": "none", "AGENT_LANE": "own-space-agents", "CI_RUNNER": "own-space-agents"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-first-")
        self.gh = FakeGh(self.tmp.name, empty=True)

    def tearDown(self):
        self.tmp.cleanup()

    def take(self, **kw):
        return E.take("example-org/agents", "example-org/engine", "main", run=self.gh, settings=self.SETTINGS, variables=self.VARIABLES, **kw)

    def test_the_first_commit_goes_to_the_default_branch_with_its_settings(self):
        out = self.take()
        self.assertIsNone(out["pull_request"], "nothing to open a pull request against")
        head = subprocess.run(["git", "--git-dir", self.gh.origin, "rev-parse", "main"], capture_output=True, text=True).stdout.strip()
        self.assertEqual(out["first"]["pushed"], head)
        show = lambda path: subprocess.run(["git", "--git-dir", self.gh.origin, "show", f"main:{path}"], capture_output=True, text=True).stdout  # noqa: E731
        self.assertEqual(show("business.yml"), "business: Own Space\n")
        self.assertEqual(json.loads(show(".engine.json"))["commit"], SHA)
        self.assertEqual(self.gh.variables, self.VARIABLES)
        self.assertEqual(out["first"]["environment"], "made")
        self.assertIn(["api", "-X", "POST", "repos/example-org/agents/environments/agents/deployment-branch-policies", "-f", "name=main"], self.gh.calls)
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["pr", "create"]])

    def test_check_says_it_is_empty_and_changes_nothing(self):
        out = self.take(check=True)
        self.assertTrue(out["first"]["empty"])
        self.assertIsNone(out["first"]["pushed"])
        self.assertEqual(self.gh.variables, {})
        self.assertEqual(subprocess.run(["git", "--git-dir", self.gh.origin, "rev-parse", "--verify", "-q", "main"]).returncode, 1)

    def test_a_plan_without_environments_is_said_and_the_rest_done(self):
        self.gh.no_environments = True
        out = self.take()
        self.assertTrue(out["first"]["environment"].startswith("not made"))
        self.assertEqual(self.gh.variables, self.VARIABLES)

    def test_no_business_yml_to_start_with_is_refused(self):
        with self.assertRaises(E.A.ReadError):
            E.take("example-org/agents", "example-org/engine", "main", run=self.gh, settings={}, variables={})

    def test_the_command_finds_the_manifest_in_the_lab_repository(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("example-org/engine", "example-org/engine").replace(
            "org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        out, err = io.StringIO(), io.StringIO()
        real, seen = E.take, {}

        def fake(control, engine, ref, check=False, **kw):
            seen.update(kw)
            return real(control, engine, ref, check=check, run=self.gh, **kw)
        E.take = fake
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main"])
            self.assertEqual(code, 0, err.getvalue() + out.getvalue())
            self.assertIn("was empty: the first commit is on main", out.getvalue())
            self.assertEqual(seen["variables"]["CI_RUNNER"], "own-space-agents")
            self.assertEqual(self.gh.variables["AGENT_APP"], "none")
            self.assertEqual(self.gh.variables["AGENT_BROKER_URL"], "http://agent-broker.agent-broker-own-space.svc.cluster.local:8080")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["engine", "take", "nobody", "--lab-repo", str(lab), "--to", "main"]), 2)
        finally:
            E.take = real


if __name__ == "__main__":
    unittest.main()


class NoApp(unittest.TestCase):
    """A manifest without github.agent_app: no App, the workflow's own token (AGENT_APP=none)."""

    def test_it_validates_and_renders_the_actions_bot_and_its_own_broker(self):
        from bromigos_homelab.business import manifest as M, render_github as R
        doc = M.load(FIX / "own-account-co.yaml")
        rendered = R.render(doc)
        self.assertIn('bot_login: "github-actions[bot]"', rendered["files"]["business.yml"])
        self.assertEqual(rendered["variables"]["AGENT_APP"], "none")
        self.assertNotIn("AGENT_BOT_USER_ID", rendered["variables"])
        self.assertEqual(rendered["variables"]["AGENT_BROKER_URL"], "http://agent-broker.agent-broker-own-space.svc.cluster.local:8080")
        with_app = M.load(FIX / "example-co.yaml")
        self.assertNotIn("AGENT_APP", R.render(with_app)["variables"])
