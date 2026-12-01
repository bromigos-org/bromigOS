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

    def __init__(self, root, push=True):
        self.root, self.push, self.calls = root, push, []
        self.origin = os.path.join(root, "origin.git")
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
        if argv[1] == "api" and "/commits/" in argv[2]:
            return ok(SHA + "\n") if argv[2].endswith("/main") else subprocess.CompletedProcess(argv, 1, "", "No commit found for SHA: nope")
        if argv[1] == "api" and "/tarball/" in argv[2]:
            kw["stdout"].write(engine_tarball())
            return subprocess.CompletedProcess(argv, 0, None, b"")
        if argv[1:3] == ["repo", "clone"]:
            return subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + self.origin, argv[4]], capture_output=True, text=True)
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
        E.take = lambda control, engine, ref, check=False: real(control, engine, ref, check=check, run=self.gh)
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


if __name__ == "__main__":
    unittest.main()
