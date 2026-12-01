"""`bromigos business engine take` with the settings: what the manifest renders for the control
repository and its files lack is added to the same pull request, after the engine's own take,
and nothing the business already has is changed (docs/business.md, "Engine take").

The stand-ins here are stricter than test_business_engine.py's. `gh` refuses a pull request
for a branch that was never pushed, and reads the head back from the repository. The engine's
take inspects the checkout it is given: it refuses one with uncommitted changes or whose HEAD
is not the remote's, and reports only what it really wrote. That refusal is an assumption on
the safe side: the real `scripts/engine.py take` lives in the engine's repository, which this
repository's tests can't reach. `git` and the files are real, on throwaway repositories.

    PYTHONPATH=lib python -m unittest discover -s tests -p test_business_engine_settings.py
"""
import contextlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from bromigos_homelab.business import cli, engine as E, manifest as M, render_github, yamltext

FIX = Path(__file__).resolve().parent / "fixtures" / "business"
SHA = "d" * 40
STRICT_TAKE = r'''
import json, os, subprocess, sys
a = sys.argv[1:]
into, commit, check = a[a.index("--into") + 1], a[a.index("--commit") + 1], "--check" in a
git = lambda *g: subprocess.run(["git", "-C", into, *g], capture_output=True, text=True).stdout.strip()
if git("status", "--porcelain"):
    print(json.dumps({"error": "the checkout has changes of its own: " + git("status", "--porcelain")})); sys.exit(2)
if git("rev-parse", "HEAD") != git("rev-parse", "origin/HEAD"):
    print(json.dumps({"error": "the checkout is not the control repository's default branch"})); sys.exit(2)
mark = os.path.join(into, ".engine.json")
was = json.load(open(mark))["commit"] if os.path.exists(mark) else None
want = {"scripts/new.py": "new\n", ".engine.json": json.dumps({"commit": commit}) + "\n"}
add, change, same = [], [], 0
for rel, text in want.items():
    path = os.path.join(into, rel)
    old = open(path).read() if os.path.exists(path) else None
    if old == text:
        same += 1
        continue
    (add if old is None else change).append(rel)
    if not check:
        os.makedirs(os.path.dirname(path) or into, exist_ok=True)
        open(path, "w").write(text)
print(json.dumps({"schema": 1, "commit": commit, "was": was, "add": add, "change": change, "remove": [], "unchanged": same,
                  "kept": ["business.yml"], "checks": [{"check": "plan --check", "ok": True, "said": ""}], "check": check}))
'''


def tarball():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = STRICT_TAKE.encode()
        info = tarfile.TarInfo("example-org-engine-ddddddd/scripts/engine.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


class StrictGh:
    """`gh`, refusing what GitHub refuses here; git and python run for real."""

    def __init__(self, root, files):
        self.root, self.calls, self.engine_saw = root, [], []
        self.origin = os.path.join(root, "origin.git")
        seed = os.path.join(root, "seed")
        os.makedirs(seed)
        for name, text in files.items():
            Path(seed, name).parent.mkdir(parents=True, exist_ok=True)
            Path(seed, name).write_text(text)
        git("init", "-q", "-b", "main", cwd=seed)
        git("add", "-A", cwd=seed)
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "seed", cwd=seed)
        git("clone", "-q", "--bare", seed, self.origin, cwd=root)

    def branches(self):
        return git("--git-dir", self.origin, "branch", "--list", "--format=%(refname:short)").split()

    def show(self, rev, path):
        return git("--git-dir", self.origin, "show", f"{rev}:{path}")

    def __call__(self, argv, **kw):
        if argv[0] != "gh":
            if len(argv) > 2 and argv[2].endswith(os.path.join("scripts", "engine.py")):
                into = argv[argv.index("--into") + 1]
                self.engine_saw.append(subprocess.run(["git", "-C", into, "status", "--porcelain"],
                                                      capture_output=True, text=True).stdout)
            return subprocess.run(argv, **kw)
        self.calls.append(argv[1:])
        ok = lambda out="": subprocess.CompletedProcess(argv, 0, out, "")  # noqa: E731
        no = lambda said: subprocess.CompletedProcess(argv, 1, "", said)  # noqa: E731
        if argv[1:3] == ["api", "user"]:
            return ok("example-founder\n")
        if argv[1:3] == ["api", "repos/example-org/agents"]:
            return ok(json.dumps({"default_branch": "main", "permissions": {"push": True}}))
        if argv[1:3] == ["api", "repos/example-org/engine/commits/main"]:
            return ok(SHA + "\n")
        if argv[1:3] == ["api", f"repos/example-org/engine/tarball/{SHA}"]:
            kw["stdout"].write(tarball())
            return subprocess.CompletedProcess(argv, 0, None, b"")
        if argv[1:3] == ["repo", "clone"] and argv[3] == "example-org/agents":
            return subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + self.origin, argv[4]],
                                  capture_output=True, text=True)
        if argv[1:3] == ["pr", "create"]:
            head = argv[argv.index("--head") + 1]
            if head not in self.branches():
                return no(f"pull request create failed: Head ref {head} does not exist")
            return ok("https://github.com/example-org/agents/pull/9\n")
        if argv[1:3] == ["pr", "view"]:
            heads = [b for b in self.branches() if b.startswith("engine/")]
            if not heads:
                return no("no pull requests found")
            return ok(json.dumps({"state": "OPEN", "headRefOid": git("--git-dir", self.origin, "rev-parse", heads[0]).strip()}))
        return no(f"unknown command for this stand-in: gh {' '.join(argv[1:3])}")


def rendered():
    return render_github.render(M.load(str(FIX / "example-co.yaml")))["files"]


LIVE = (FIX / "github" / "business.yml").read_text()


class AddSettings(unittest.TestCase):
    """add_settings(): the file's own lines kept, what the render has and the file lacks added."""

    def test_a_file_that_has_everything_is_left_alone(self):
        full, _, _ = E.add_settings(LIVE, rendered()["business.yml"])
        new, added, differs = E.add_settings(full, rendered()["business.yml"])
        self.assertIsNone(new)
        self.assertEqual(added, [])
        self.assertEqual(differs, ["review.gateway_url"], "the live file's trailing slash is the business's, and kept")

    def test_missing_keys_are_added_even_when_they_equal_a_default(self):
        live = LIVE.replace("scope:\n  include_public: false\n\n", "").replace("  tick_minutes: 10\n", "")
        new, added, _ = E.add_settings(live, rendered()["business.yml"])
        self.assertIn("scope", added, "a missing scope is added, though the engine may assume include_public: false")
        self.assertIn("limits.tick_minutes", added)
        got, _ = yamltext.load(new)
        self.assertEqual(got["scope"], {"include_public": False})
        self.assertEqual(got["limits"]["tick_minutes"], 10)

    def test_the_business_keeps_its_values_and_comments(self):
        live = LIVE.replace("  open_at_once: 3\n    projects", "  projects")
        new, added, differs = E.add_settings(live, rendered()["business.yml"])
        self.assertIn("  max_parallel_work: 3         # agent runs at once\n", new)
        self.assertTrue(new.startswith("# Example Co's control repository settings, written by hand"))
        self.assertIn("tickets.plane.open_at_once", added)
        before, _ = yamltext.load(live)
        after, _ = yamltext.load(new)
        self.assertEqual(after["review"]["gateway_url"], "http://gateway.example.internal:4000/", "a differing value stays")
        self.assertEqual(after["merge_method"], "squash", "a key the manifest doesn't render stays")
        kept = iter(new.splitlines())
        self.assertTrue(all(line in kept for line in live.splitlines()), "every line of the file stays, in order")
        for key, value in before["tickets"]["linear"].items():
            self.assertEqual(after["tickets"]["linear"][key], value)

    def test_a_missing_file_is_written_whole(self):
        text = rendered()["business.yml"]
        for live in (None, "", "# nothing yet\n"):
            new, added, differs = E.add_settings(live, text)
            self.assertEqual(new, text)
            self.assertIn("timezone", added)
            self.assertEqual(differs, [])

    def test_what_cant_be_added_safely_is_refused(self):
        with self.assertRaises(E.A.ReadError) as e:
            E.add_settings("business: Example Co\nscope: {}\n", rendered()["business.yml"])
        self.assertIn("scope is written on one line", str(e.exception))
        for bad in ("- a list\n", "business: [unclosed\n"):
            with self.assertRaises(E.A.ReadError):
                E.add_settings(bad, rendered()["business.yml"])


class TakeWithSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-settings-")

    def tearDown(self):
        self.tmp.cleanup()

    def gh(self, files):
        self.fake = StrictGh(self.tmp.name, files)
        return self.fake

    def take(self, **kw):
        with E.with_settings(rendered()):
            return E.take("example-org/agents", "example-org/engine", "main", run=self.fake, **kw)

    def test_one_pull_request_with_the_engine_and_the_missing_settings(self):
        live = LIVE.replace("scope:\n  include_public: false\n\n", "")
        self.gh({"business.yml": live})
        out = self.take()
        self.assertEqual(self.fake.engine_saw, [""], "the engine's take saw a clean, fresh clone")
        self.assertEqual(out["report"]["add"], ["scripts/new.py", ".engine.json"])
        self.assertIn("scope", out["settings"]["business.yml"]["add"])
        self.assertEqual(out["pull_request"], "https://github.com/example-org/agents/pull/9")
        branch = f"engine/{SHA[:12]}"
        self.assertEqual(out["pr_head"], git("--git-dir", self.fake.origin, "rev-parse", branch).strip())
        got, _ = yamltext.load(self.fake.show(branch, "business.yml"))
        self.assertEqual(got["scope"], {"include_public": False})
        self.assertEqual(json.loads(self.fake.show(branch, ".engine.json"))["commit"], SHA)
        self.assertEqual(self.fake.show("main", "business.yml"), live, "the default branch is untouched")
        body = git("--git-dir", self.fake.origin, "log", "-1", "--format=%B", branch)
        self.assertIn("lacked, added: scope", body)
        self.assertIn("left as they are though the manifest says otherwise: review.gateway_url", body)
        self.assertEqual(git("--git-dir", self.fake.origin, "rev-list", "--count", f"main..{branch}").strip(), "1")

    def test_settings_alone_still_open_a_pull_request(self):
        full, _, _ = E.add_settings(LIVE, rendered()["business.yml"])
        self.gh({"business.yml": full.replace("  tick_minutes: 10\n", ""), "policy.yml": rendered()["policy.yml"], "scripts/new.py": "new\n", ".engine.json": json.dumps({"commit": SHA}) + "\n"})
        out = self.take()
        self.assertEqual(out["report"]["add"] + out["report"]["change"], [])
        self.assertEqual(out["settings"]["business.yml"]["add"], ["limits.tick_minutes"])
        self.assertIsNotNone(out["pull_request"])
        diff = git("--git-dir", self.fake.origin, "diff", "--stat", "main", f"engine/{SHA[:12]}")
        self.assertIn("business.yml", diff)
        self.assertNotIn(".engine.json", diff)

    def test_nothing_missing_and_nothing_to_take_opens_nothing(self):
        full, _, _ = E.add_settings(LIVE, rendered()["business.yml"])
        self.gh({"business.yml": full, "policy.yml": rendered()["policy.yml"], "scripts/new.py": "new\n", ".engine.json": json.dumps({"commit": SHA}) + "\n"})
        out = self.take()
        self.assertIsNone(out["pull_request"], out)
        self.assertEqual(out["settings"]["business.yml"]["add"], [])
        self.assertEqual(self.fake.branches(), ["main"])

    def test_a_control_repository_without_a_business_yml_gets_the_rendered_one(self):
        self.gh({"README.md": "agents\n"})
        out = self.take()
        self.assertTrue(out["settings"]["business.yml"]["created"])
        for name in ("business.yml", "policy.yml"):
            self.assertTrue(out["settings"][name]["created"])
            self.assertEqual(self.fake.show(f"engine/{SHA[:12]}", name), rendered()[name])

    def test_check_says_what_would_be_added_and_changes_nothing(self):
        live = LIVE.replace("scope:\n  include_public: false\n\n", "")
        self.gh({"business.yml": live})
        out = self.take(check=True)
        self.assertEqual(out["settings"]["business.yml"]["add"], ["scope", "tickets.plane.per_tick", "tickets.linear.ready_label",
                                                                  "tickets.linear.open_at_once", "tickets.linear.per_tick"])
        self.assertIsNone(out["pull_request"])
        self.assertEqual(self.fake.branches(), ["main"])
        self.assertFalse([c for c in self.fake.calls if c[0] == "pr"])

    def test_the_command_passes_the_manifests_settings(self):
        self.gh({"business.yml": LIVE.replace("scope:\n  include_public: false\n\n", "")})
        manifest = Path(self.tmp.name, "example-co.yaml")
        manifest.write_text((FIX / "example-co.yaml").read_text())
        real, fake = E.take, self.fake
        E.take = lambda control, engine, ref, check=False: real(control, engine, ref, check=check, run=fake)
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", str(manifest), "--to", "main", "--engine", "example-org/engine",
                                 "--control-repo", "example-org/agents", "--check"])
        finally:
            E.take = real
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("would add to business.yml: scope, tickets.plane.per_tick", out.getvalue())
        self.assertIn("kept in business.yml, though the manifest says otherwise: review.gateway_url", out.getvalue())
        self.assertEqual(self.fake.branches(), ["main"])
        self.assertIsNone(E._SETTINGS.get(), "the settings don't outlive the command")


if __name__ == "__main__":
    unittest.main()
