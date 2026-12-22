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


# The engine's own check as the real one has it: `plan --check` loads schedules/, and fails
# without it ("[Errno 2] No such file or directory: '.../control/schedules'", 2026-12-15).
PLAN_CHECK_TAKE = FAKE_TAKE.replace(
    '"checks": [] if check else [{"check": "plan --check", "ok": True, "said": ""}]',
    '"checks": [] if check else [{"check": "plan --check", "ok": os.path.isdir(os.path.join(into, "schedules")), '
    '"said": "" if os.path.isdir(os.path.join(into, "schedules")) else "::error::[Errno 2] No such file or directory: "'
    ' + repr(os.path.join(into, "schedules"))}]')


def engine_tarball(take=None):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = (take or FAKE_TAKE).encode()
        info = tarfile.TarInfo("example-org-engine-bbbbbbb/scripts/engine.py")
        info.size = len(data)
        tar.addfile(info, _io.BytesIO(data))
    return buf.getvalue()


class FakeGh:
    """`gh` answers; everything else (git, python) runs for real."""

    def __init__(self, root, push=True, empty=False):
        self.root, self.push, self.calls, self.empty = root, push, [], empty
        self.variables, self.no_environments = {}, False
        self.has_tick, self.runs, self.dispatch_fails, self.mirror, self.polls, self.done_after = True, [1, 2], False, "success", 0, 2
        self.policies, self.base, self.take = {}, "main", None       # each environment's own branch policies
        self.rules = {}                                                # each environment's deployment rule
        self.other_environments = []                                   # names on the repository besides ours, in list order
        self.missing_pages = set()                                     # list pages that answer 404
        self.hidden_rules = 0                                          # branch rules GitHub counts and does not list
        self.detail_names = {}                                         # a detail answer naming another environment
        self.listed_rules = {}                                         # a listing's rule that differs from the detail's
        self.open_prs, self.close_fails = [], False
        self.log = "2026-12-15T07:30:00Z The status feed of 2026-12-15T07:29:58Z was left with the account broker, for screens inside the lab.\n"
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
            if argv[3:5] == ["--jq", ".default_branch"]:
                return ok(self.base + "\n")
            return ok(json.dumps({"default_branch": self.base, "permissions": {"push": self.push}}))
        if argv[1:3] == ["api", "repos/example-org/agents/branches"]:
            return ok("0\n" if self.empty else "1\n")
        if argv[1:3] == ["variable", "set"]:
            self.variables[argv[3]] = argv[5]
            return ok()
        if argv[1] == "api" and argv[2].startswith("repos/example-org/agents/environments?per_page=100&page="):
            page = int(argv[2].rsplit("=", 1)[1])
            if self.no_environments or page in self.missing_pages:
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 404: Not Found")
            names = self.other_environments + sorted(set(self.policies) | set(self.rules))
            rule = lambda n: self.listed_rules.get(n, self.rules.get(n, {"protected_branches": False, "custom_branch_policies": True}))  # noqa: E731
            return ok(json.dumps([len(names), [[n, rule(n)] for n in names[(page - 1) * 100: page * 100]]]))
        if argv[1] == "api" and "/environments/" in argv[2] and argv[3:5] == ["--jq", "[.name, .deployment_branch_policy]"]:
            name = argv[2].rsplit("/", 1)[1]
            return ok(json.dumps([self.detail_names.get(name, name),
                                  self.rules.get(name, {"protected_branches": False, "custom_branch_policies": True})]))
        if argv[1:4] == ["api", "-X", "PUT"] and not self.no_environments:
            self.rules[argv[4].rsplit("/", 1)[1]] = {"protected_branches": False, "custom_branch_policies": True}
        if argv[1:4] == ["api", "-X", "POST"] and not self.no_environments:
            self.policies.setdefault(argv[4].split("/environments/")[1].split("/")[0], []).append(argv[argv.index("-f") + 1].split("=", 1)[1])
        if argv[1:4] == ["api", "-X", "PUT"] or argv[1:4] == ["api", "-X", "POST"]:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 404: Not Found") if self.no_environments else ok("{}")
        if argv[1] == "api" and argv[2].startswith("repos/example-org/agents/commits?sha="):
            branch = argv[2].split("sha=")[1].split("&")[0]
            out = subprocess.run(["git", "--git-dir", self.origin, "log", "--format=%B%x00", branch], capture_output=True, text=True).stdout
            return ok(json.dumps([m.strip() for m in out.split("\x00") if m.strip()][:20]))
        if argv[1] == "api" and "/deployment-branch-policies" in argv[2] and "-X" not in argv:
            held = self.policies.get(argv[2].split("/environments/")[1].split("/")[0], [])
            rules = [p if isinstance(p, dict) else {"name": p, "type": "branch"} for p in held]
            return ok(json.dumps([len(rules) + self.hidden_rules, rules]))
        if argv[1] == "api" and argv[2].endswith("/logs"):
            return ok(self.log)
        if argv[1] == "api" and "/commits/" in argv[2]:
            return ok(SHA + "\n") if argv[2].endswith("/main") else subprocess.CompletedProcess(argv, 1, "", "No commit found for SHA: nope")
        if argv[1] == "api" and "/tarball/" in argv[2]:
            kw["stdout"].write(engine_tarball(self.take))
            return subprocess.CompletedProcess(argv, 0, None, b"")
        if argv[1:3] == ["repo", "clone"]:
            depth = ["--depth", "1"] if "--depth" in argv else []
            return subprocess.run(["git", "clone", "-q", *depth, "file://" + self.origin, argv[4]], capture_output=True, text=True)
        if argv[1] == "api" and "/contents/.github/workflows/tick.yml" in argv[2]:
            return ok("d" * 40 + "\n") if self.has_tick else subprocess.CompletedProcess(argv, 1, "", "HTTP 404: Not Found")
        if argv[1] == "api" and "/actions/workflows/tick.yml/runs" in argv[2]:
            return ok(json.dumps({"workflow_runs": [{"id": i} for i in self.runs]}))
        if argv[1:3] == ["workflow", "run"]:
            if self.dispatch_fails:
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 422: Workflow does not have 'workflow_dispatch' trigger")
            self.runs.insert(0, 900 + len(self.runs))
            return ok()
        if argv[1] == "api" and argv[2].endswith("/jobs?per_page=100"):
            return ok(json.dumps({"jobs": [{"id": 77, "steps": [{"name": "Plan", "conclusion": "success"},
                                                      {"name": E.MIRROR_STEP, "conclusion": self.mirror}]}]}))
        if argv[1] == "api" and "/actions/runs/" in argv[2]:
            self.polls += 1
            done = self.polls >= self.done_after
            return ok(json.dumps({"id": int(argv[2].rsplit("/", 1)[1]), "html_url": "https://github.com/example-org/agents/actions/runs/1",
                                  "status": "completed" if done else "in_progress", "conclusion": "success" if done else None}))
        if argv[1:3] == ["pr", "list"]:
            return ok(json.dumps([p for p in self.open_prs if p["state"] == "OPEN"]))
        if argv[1:3] == ["pr", "close"]:
            if self.close_fails:
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 403: Resource not accessible")
            pr = next(p for p in self.open_prs if str(p["number"]) == argv[3])
            pr["state"], pr["comment"], pr["deleted"] = "CLOSED", argv[argv.index("--comment") + 1], "--delete-branch" in argv
            return ok()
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
        for name in ("agents", "agents-write"):
            self.assertIn(["api", "-X", "POST", f"repos/example-org/agents/environments/{name}/deployment-branch-policies", "-f", "name=main",
                           "-f", "type=branch"], self.gh.calls)
        self.assertEqual(self.gh.policies, {"agents": ["main"], "agents-write": ["main"]})
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["pr", "create"]])

    def test_a_wider_or_other_rule_kept_from_before_is_refused_with_nothing_changed(self):
        for kept in (["main", "*"], ["release"], [{"name": "main", "type": "tag"}]):
            with self.subTest(kept=kept):
                self.tearDown()
                self.setUp()
                self.gh.policies = {"agents-write": list(kept)}
                out = self.take()
                self.assertTrue(out["first"]["environment"].startswith("not made:"), out["first"]["environment"])
                self.assertIn("agents-write environment allows more than the branch main", out["first"]["environment"])
                self.assertEqual(self.gh.policies, {"agents-write": kept}, "nothing changed")
                self.assertEqual(self.gh.variables, {}, "the variables neither")
                self.assertIsNone(out["first"]["pushed"], "nor a push")
                self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"]) and "/environments/" in c[3]])

    def test_environments_github_will_not_read_refuse_the_take(self):
        self.gh.policies = {"agents-write": ["main"]}
        real = self.gh.__call__

        def failing(argv, *a, **kw):
            if argv[1] == "api" and "agents-write/deployment-branch-policies" in argv[2] and "-X" not in argv:
                return subprocess.CompletedProcess(argv, 1, "", self.answer)
            return real(argv, *a, **kw)
        # A 404 on a policy read, after GitHub listed the environment, is no plan without environments: refused too.
        for self.answer in ("HTTP 500: Server Error", "HTTP 404: Not Found"):
            with self.subTest(answer=self.answer):
                out = E.take("example-org/agents", "example-org/engine", "main", run=failing, settings=self.SETTINGS, variables=self.VARIABLES)
                self.assertIn("could not be read", out["first"]["environment"])
                self.assertEqual(self.gh.variables, {})
                self.assertIsNone(out["first"]["pushed"])
                self.assertFalse(out["checks_ok"])

    def test_a_short_page_before_the_total_refuses(self):
        self.gh.other_environments = [f"env-{n}" for n in range(150)]
        real = self.gh.__class__.__call__
        gh = self.gh

        def short(argv, *a, **kw):
            answer = real(gh, argv, *a, **kw)
            if argv[1] == "api" and argv[2].endswith("&page=2"):
                total, names = json.loads(answer.stdout)
                return subprocess.CompletedProcess(argv, 0, json.dumps([total, names[:-3]]), "")
            return answer
        out = E.take("example-org/agents", "example-org/engine", "main", run=short, settings=self.SETTINGS, variables=self.VARIABLES)
        self.assertIn("could not be read", out["first"]["environment"])
        self.assertEqual((self.gh.variables, out["first"]["pushed"], out["checks_ok"]), ({}, None, False))
        self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"])])

    def test_a_rule_github_counts_and_does_not_list_refuses(self):
        self.gh.policies = {"agents-write": ["main"]}
        self.gh.hidden_rules = 1
        out = self.take()
        self.assertIn("could not be read", out["first"]["environment"])
        self.assertEqual((self.gh.variables, out["first"]["pushed"]), ({}, None))
        self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"])])

    def test_a_total_that_changes_between_pages_refuses(self):
        self.gh.other_environments = [f"env-{n}" for n in range(99)] + ["Agents-Write"]
        real = self.gh.__class__.__call__
        gh = self.gh

        def moving(argv, *a, **kw):
            if argv[1] == "api" and argv[2].endswith("environments?per_page=100&page=1"):
                return subprocess.CompletedProcess(argv, 0, json.dumps([101, [[f"env-{n}", None] for n in range(100)]]), "")
            if argv[1] == "api" and argv[2].endswith("environments?per_page=100&page=2"):
                return subprocess.CompletedProcess(argv, 0, json.dumps([100, []]), "")
            return real(gh, argv, *a, **kw)
        out = E.take("example-org/agents", "example-org/engine", "main", run=moving, settings=self.SETTINGS, variables=self.VARIABLES)
        self.assertIn("changed while it was read", out["first"]["environment"])
        self.assertEqual((self.gh.variables, out["first"]["pushed"]), ({}, None))
        self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"])])

    def test_a_list_with_no_total_refuses(self):
        real = self.gh.__class__.__call__
        gh = self.gh

        def countless(argv, *a, **kw):
            if argv[1] == "api" and argv[2].endswith("environments?per_page=100&page=1"):
                return subprocess.CompletedProcess(argv, 0, self.answer, "")
            return real(gh, argv, *a, **kw)
        for self.answer in ("[null, []]", "null", "[1]", '[true, []]'):
            with self.subTest(answer=self.answer):
                out = E.take("example-org/agents", "example-org/engine", "main", run=countless, settings=self.SETTINGS, variables=self.VARIABLES)
                self.assertFalse(out["checks_ok"])
                self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_a_branch_rule_answer_not_of_its_shape_refuses(self):
        self.gh.policies = {"agents-write": ["main"]}
        real = self.gh.__class__.__call__
        gh = self.gh

        def odd(argv, *a, **kw):
            if argv[1] == "api" and "agents-write/deployment-branch-policies" in argv[2] and "-X" not in argv:
                return subprocess.CompletedProcess(argv, 0, self.answer, "")
            return real(gh, argv, *a, **kw)
        for self.answer in ("[1, null]", "[true, []]", '{"a": 1}', "[0]"):
            with self.subTest(answer=self.answer):
                out = E.take("example-org/agents", "example-org/engine", "main", run=odd, settings=self.SETTINGS, variables=self.VARIABLES)
                self.assertFalse(out["checks_ok"])
                self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_a_rule_of_numbers_or_the_branch_twice_refuses(self):
        for rule, kept in (({"protected_branches": 0, "custom_branch_policies": 1}, ["main"]),
                           ({"protected_branches": False, "custom_branch_policies": True}, ["main", "main"])):
            with self.subTest(rule=rule, kept=kept):
                self.tearDown()
                self.setUp()
                self.gh.policies = {"agents-write": list(kept)}
                self.gh.rules = {"agents-write": rule}
                out = self.take()
                self.assertFalse(out["checks_ok"])
                self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_a_listing_and_a_detail_that_disagree_refuse(self):
        self.gh.policies = {"agents-write": ["main"]}
        self.gh.listed_rules = {"agents-write": None}
        out = self.take()
        self.assertIn("disagree", out["first"]["environment"])
        self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_an_answer_for_another_environment_refuses(self):
        self.gh.policies = {"agents-write": ["main"]}
        self.gh.detail_names = {"agents-write": "Agents-Write"}
        out = self.take()
        self.assertFalse(out["checks_ok"])
        self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_an_environment_with_no_name_refuses(self):
        self.gh.other_environments = [""]
        out = self.take()
        self.assertFalse(out["checks_ok"])
        self.assertEqual((out["first"]["pushed"], self.gh.variables), (None, {}))

    def test_a_name_listed_twice_refuses(self):
        self.gh.other_environments = [f"env-{n}" for n in range(100)] + ["env-7"] + [f"env-{n}" for n in range(100, 149)]
        out = self.take()
        self.assertIn("listed an environment twice", out["first"]["environment"])
        self.assertEqual((self.gh.variables, out["first"]["pushed"]), ({}, None))

    def test_check_says_a_refusal_before_the_take(self):
        self.gh.policies = {"agents-write": ["main", "*"]}
        out = self.take(check=True)
        self.assertFalse(out["checks_ok"])
        self.assertIn("agents-write environment allows more than the branch main", out["first"]["environment"])
        self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"]) or c[:2] == ["variable", "set"]])

    def test_a_later_page_that_is_not_there_refuses(self):
        self.gh.other_environments = [f"env-{n}" for n in range(150)]
        self.gh.missing_pages = {2}
        out = self.take()
        self.assertIn("could not be read", out["first"]["environment"])
        self.assertEqual((self.gh.variables, out["first"]["pushed"], out["checks_ok"]), ({}, None, False))

    def test_every_page_of_environments_is_read(self):
        self.gh.other_environments = [f"env-{n}" for n in range(130)] + ["Agents-Write"]
        out = self.take()
        self.assertIn("other letter case", out["first"]["environment"])
        self.assertEqual((self.gh.variables, self.gh.policies), ({}, {}))

    def test_check_says_it_is_empty_and_changes_nothing(self):
        out = self.take(check=True)
        self.assertTrue(out["first"]["empty"])
        self.assertIsNone(out["first"]["pushed"])
        self.assertEqual(self.gh.variables, {})
        self.assertEqual(subprocess.run(["git", "--git-dir", self.gh.origin, "rev-parse", "--verify", "-q", "main"]).returncode, 1)

    def test_no_environments_to_see_refuses_with_nothing_changed(self):
        # GitHub answers 404 for a plan without environments and for a login that cannot see them: the agents' App
        # secrets live in an environment, so either way the take stops (it went on before agents-write).
        for setup in ("no_environments", "missing_pages"):
            with self.subTest(setup=setup):
                self.tearDown()
                self.setUp()
                self.gh.policies = {"agents-write": ["main", "*"]}
                if setup == "no_environments":
                    self.gh.no_environments = True
                else:
                    self.gh.missing_pages = {1}
                out = self.take()
                self.assertIn("shows this repository no environments", out["first"]["environment"])
                self.assertFalse(out["checks_ok"])
                self.assertEqual((self.gh.variables, out["first"]["pushed"]), ({}, None))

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


class UnfinishedFirstTake(unittest.TestCase):
    """The personal space's first take of 2026-12-15: pushed to its default branch (master) with
    no schedules/, so the engine's plan --check failed and nothing was switched on. The same
    command again finishes it: schedules/ made, the commit on top of the first take's on master
    (never a pull request, never main), the variables set again, and the check passing."""

    SETTINGS = {"business.yml": "business: Own Space\n"}
    VARIABLES = {"AGENT_APP": "none", "AGENT_LANE": "own-space-agents", "CI_RUNNER": "own-space-agents"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-unfinished-")
        self.gh = FakeGh(self.tmp.name, empty=True)
        self.gh.take, self.gh.base = PLAN_CHECK_TAKE, "master"
        # What the old take left: one commit on master, the first take's, without schedules/.
        seed = os.path.join(self.tmp.name, "left")
        os.makedirs(os.path.join(seed, "scripts"))
        Path(seed, "business.yml").write_text("business: Own Space\n")
        Path(seed, "scripts", "new.py").write_text("new\n")
        Path(seed, ".engine.json").write_text(json.dumps({"commit": "a" * 40}))
        git = lambda *a: subprocess.run(["git", "-C", seed, *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q", "-b", "master")
        git("add", "-A")
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", f"Engine: the first take, {'a' * 12} from example-org/engine")
        git("push", "-q", self.gh.origin, "master")
        subprocess.run(["git", "--git-dir", self.gh.origin, "symbolic-ref", "HEAD", "refs/heads/master"], check=True)
        self.gh.empty = False
        self.gh.policies = {"agents": ["master"], "agents-write": ["master"]}

    def tearDown(self):
        self.tmp.cleanup()

    def take(self, **kw):
        return E.take("example-org/agents", "example-org/engine", "main", run=self.gh, settings=self.SETTINGS, variables=self.VARIABLES, **kw)

    def log(self, branch="master"):
        return subprocess.run(["git", "--git-dir", self.gh.origin, "log", "--format=%s", branch], capture_output=True, text=True).stdout.splitlines()

    def test_the_rerun_finishes_it_on_its_own_default_branch(self):
        out = self.take()
        self.assertTrue(out["checks_ok"], out["report"]["checks"])
        self.assertEqual(out["seeded"], ["schedules/"])
        self.assertIsNone(out["pull_request"])
        self.assertTrue(out["first"]["resumed"])
        subjects = self.log()
        self.assertEqual(len(subjects), 2)
        self.assertTrue(subjects[0].startswith("Engine: the first take, " + SHA[:12]) and subjects[0].endswith(", finished"))
        files = subprocess.run(["git", "--git-dir", self.gh.origin, "ls-tree", "-r", "--name-only", "master"], capture_output=True, text=True).stdout
        self.assertIn("schedules/.gitkeep", files.split())
        branches = subprocess.run(["git", "--git-dir", self.gh.origin, "branch", "--list", "--format=%(refname:short)"], capture_output=True, text=True).stdout.split()
        self.assertEqual(branches, ["master"], "--to names the engine's commit: no main, no engine/ branch")
        self.assertEqual(self.gh.variables, self.VARIABLES)
        self.assertEqual(self.gh.policies, {"agents": ["master"], "agents-write": ["master"]}, "each environment's branch is not added twice")
        self.assertEqual(out["first"]["environment"], "made")

    def test_a_third_run_has_nothing_to_push_and_sets_the_variables_again(self):
        self.take()
        self.gh.variables.clear()
        out = self.take()
        self.assertEqual(out["seeded"], [])
        self.assertIsNone(out["first"]["pushed"])
        self.assertTrue(out["checks_ok"])
        self.assertEqual(len(self.log()), 2)
        self.assertEqual(self.gh.variables, self.VARIABLES)

    def test_a_repository_with_anyone_elses_commit_gets_a_pull_request(self):
        work = os.path.join(self.tmp.name, "work")
        subprocess.run(["git", "clone", "-q", self.gh.origin, work], check=True)
        Path(work, "README.md").write_text("mine\n")
        g = lambda *a: subprocess.run(["git", "-C", work, *a], check=True, capture_output=True)  # noqa: E731
        g("add", "-A")
        g("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "My own words")
        g("push", "-q", "origin", "master")
        out = self.take()
        self.assertEqual(out["seeded"], [], "only a first take's clone is seeded")
        self.assertNotIn("first", out)
        self.assertEqual(self.log()[0], "My own words", "never pushed to directly")

    def with_old_pull_request(self):
        """What the old take's rerun left (2026-12-15, the owner's update at 00:46): its own pull
        request #1 on engine/<commit>, the default branch still only the first take; and someone
        else's pull request beside it."""
        work = os.path.join(self.tmp.name, "pr")
        subprocess.run(["git", "clone", "-q", self.gh.origin, work], check=True)
        g = lambda *a: subprocess.run(["git", "-C", work, *a], check=True, capture_output=True)  # noqa: E731
        g("switch", "-c", "engine/8daf1e855ffd")
        Path(work, "scripts", "new.py").write_text("newer\n")
        g("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qam", "Engine: take 8daf1e855ffd from example-org/engine")
        g("push", "-q", "origin", "engine/8daf1e855ffd")
        self.gh.open_prs[:] = [
            {"number": 1, "headRefName": "engine/8daf1e855ffd", "title": "Engine: take 8daf1e855ffd from example-org/engine",
             "url": "https://github.com/example-org/agents/pull/1", "state": "OPEN"},
            {"number": 2, "headRefName": "my-idea", "title": "My idea", "url": "https://github.com/example-org/agents/pull/2", "state": "OPEN"}]

    def test_its_own_open_pull_request_counts_for_nothing_and_is_closed(self):
        self.with_old_pull_request()
        out = self.take()
        self.assertTrue(out["first"]["resumed"], "only the default branch's commits count")
        self.assertIsNone(out["pull_request"])
        self.assertEqual(len(self.log()), 2)
        self.assertTrue(self.log()[0].endswith(", finished"))
        self.assertEqual(out["first"]["pull_requests"], {"closed": ["https://github.com/example-org/agents/pull/1"], "failed": []})
        mine, theirs = self.gh.open_prs
        self.assertEqual((mine["state"], mine["deleted"]), ("CLOSED", True))
        self.assertIn(f"the setup is finished on master (head {out['first']['pushed'][:12]})", mine["comment"])
        self.assertEqual(theirs["state"], "OPEN", "nobody else's pull request is touched")
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["pr", "create"]])

    def test_check_of_an_unfinished_take_promises_no_switch_it_cannot_judge(self):
        from types import SimpleNamespace
        self.take()
        self.SETTINGS = dict(self.SETTINGS, **{"business.yml": self.SETTINGS["business.yml"] + "new_setting: true\n"})
        out = self.take(check=True)
        self.assertTrue(out["changed"], "a settings addition the real take would push")
        self.assertFalse(out["changed_known"])
        switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
        self.assertIn("cannot tell", why)
        self.assertFalse(out["checks_ok"])

    def test_check_of_an_unfinished_take_promises_no_commit(self):
        self.take()
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take = E.take
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=self.gh, **kw)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--check"])
        finally:
            E.take = real_take
        self.assertNotIn("this take pushes its commit", out.getvalue())

    def test_a_run_with_nothing_left_to_push_still_closes_it(self):
        self.take()
        self.with_old_pull_request()
        out = self.take()
        self.assertIsNone(out["first"]["pushed"])
        self.assertEqual(out["first"]["pull_requests"]["closed"], ["https://github.com/example-org/agents/pull/1"])

    def test_a_refused_environment_leaves_its_pull_request_and_branch(self):
        self.take()
        self.with_old_pull_request()
        self.gh.policies["agents-write"] = ["master", "*"]
        out = self.take()
        self.assertFalse(out["checks_ok"])
        self.assertIn("not made:", out["first"]["environment"])
        self.assertNotIn("pull_requests", out["first"], "nothing closed, no branch deleted")
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["pr", "close"]])

    def test_a_close_github_refuses_is_said_and_the_setup_still_done(self):
        self.with_old_pull_request()
        self.gh.close_fails = True
        out = self.take()
        self.assertTrue(out["checks_ok"])
        self.assertTrue(out["first"]["pushed"])
        self.assertEqual(out["first"]["pull_requests"]["closed"], [])
        self.assertIn("#1: ", out["first"]["pull_requests"]["failed"][0])

    def test_check_changes_nothing(self):
        out = self.take(check=True)
        self.assertEqual(out["seeded"], ["schedules/"])
        self.assertIsNone(out["first"]["pushed"])
        self.assertEqual(len(self.log()), 1)
        self.assertEqual(self.gh.variables, {})

    def test_the_command_says_where_it_landed_and_switches_on(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take, real_switch, slept = E.take, E.switch_on, []
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=self.gh, **kw)
        E.switch_on = lambda control, base, wait=900: real_switch(control, base, run=self.gh, wait=wait, sleep=slept.append)
        try:
            self.with_old_pull_request()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--switch-on"])
            said = out.getvalue()
            self.assertEqual(code, 0, said + err.getvalue())
            self.assertIn("made, empty: schedules/", said)
            self.assertIn("setup had not finished: the next commit is on master, its default branch (--to main names the engine's commit)", said)
            self.assertIn("AGENTS_ENABLED is on in example-org/agents", said)
            self.assertIn("its status feed left with the lab's broker: success", said)
            self.assertIn("closed this command's own pull request, which the finished setup replaces: https://github.com/example-org/agents/pull/1", said)
            self.assertIn(["workflow", "run", "tick.yml", "--repo", "example-org/agents", "--ref", "master"], self.gh.calls)
        finally:
            E.take, E.switch_on = real_take, real_switch

    def test_an_environment_github_would_not_finish_never_switches_on_or_closes(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take, real_switch, gh = E.take, E.switch_on, self.gh

        def failing(argv, *a, **kw):
            if argv[1:4] == ["api", "-X", "POST"] and "agents-write/deployment-branch-policies" in argv[4]:
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 500: Server Error")
            return gh(argv, *a, **kw)
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=failing, **kw)
        E.switch_on = lambda control, base, wait=900: real_switch(control, base, run=failing, wait=wait, sleep=lambda s: None)
        try:
            self.with_old_pull_request()
            self.gh.policies = {"agents": ["master"]}       # agents-write still to be made: its branch rule is what fails
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--switch-on"])
            self.assertNotEqual(code, 0, out.getvalue())
            self.assertIn("protected environments: not made", out.getvalue())
            self.assertNotEqual(self.gh.variables.get("AGENTS_ENABLED"), "true")
            self.assertFalse([c for c in self.gh.calls if c[:2] in (["workflow", "run"], ["pr", "close"])])
        finally:
            E.take, E.switch_on = real_take, real_switch

    def test_check_says_the_refusal_and_never_that_it_would_switch_on(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take = E.take
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=self.gh, **kw)
        try:
            self.gh.policies["agents-write"] = ["master", "*"]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--check", "--switch-on"])
            self.assertNotEqual(code, 0, out.getvalue())
            self.assertIn("agents-write environment allows more than the branch", out.getvalue())
            self.assertNotIn("would then set AGENTS_ENABLED", out.getvalue())
        finally:
            E.take = real_take

    def test_a_wider_rule_after_the_writes_is_not_done(self):
        # GitHub keeps a wider rule than the take asked for (another writer's, between the read and the write).
        self.gh.policies = {"agents": ["master"]}
        real = self.gh.__class__.__call__
        gh = self.gh

        def widening(argv, *a, **kw):
            answer = real(gh, argv, *a, **kw)
            if argv[1:4] == ["api", "-X", "POST"] and "agents-write/deployment-branch-policies" in argv[4]:
                gh.policies["agents-write"].append("*")
            return answer
        self.with_old_pull_request()
        out = E.take("example-org/agents", "example-org/engine", "main", run=widening, settings=self.SETTINGS, variables=self.VARIABLES)
        self.assertFalse(out["checks_ok"])
        self.assertIn("not made", out["first"]["environment"])
        self.assertNotIn("pull_requests", out["first"])
        self.assertFalse([c for c in self.gh.calls if c[:2] in (["workflow", "run"], ["pr", "close"])])

    def test_a_refused_environment_never_switches_on(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take, real_switch = E.take, E.switch_on
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=self.gh, **kw)
        E.switch_on = lambda control, base, wait=900: real_switch(control, base, run=self.gh, wait=wait, sleep=lambda s: None)
        try:
            self.gh.policies["agents-write"] = ["master", "*"]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--switch-on"])
            self.assertNotEqual(code, 0, out.getvalue())
            self.assertIn("agents-write environment allows more than the branch", out.getvalue(), "the reason said")
            json_out = io.StringIO()
            with contextlib.redirect_stdout(json_out), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--switch-on", "--json"])
            self.assertNotEqual(code, 0)
            self.assertIs(json.loads(json_out.getvalue())["ok"], False, "the JSON says what the exit code says")
            for said in ("already carries this engine", "variables set:", "this take pushes", "is empty: the first take pushes"):
                self.assertNotIn(said, out.getvalue())
            self.assertNotIn("AGENTS_ENABLED", self.gh.variables)
            self.assertFalse([c for c in self.gh.calls if c[:2] == ["workflow", "run"]])
        finally:
            E.take, E.switch_on = real_take, real_switch


class SwitchOn(unittest.TestCase):
    """--switch-on: the kill switch on and one tick started, once the default branch carries the
    engine; its run waited for, and the step that leaves the feed with the broker said."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-switch-")
        self.gh = FakeGh(self.tmp.name, empty=True)
        self.gh.policies = {"agents": ["main"], "agents-write": ["main"]}      # both protected environments ready
        self.slept = []

    def tearDown(self):
        self.tmp.cleanup()

    def switch(self, **kw):
        return E.switch_on("example-org/agents", "main", run=self.gh, sleep=self.slept.append, **kw)

    def test_on_started_waited_for_and_the_mirror_said(self):
        out = self.switch()
        self.assertEqual(self.gh.variables, {"AGENTS_ENABLED": "true"})
        self.assertIn(["workflow", "run", "tick.yml", "--repo", "example-org/agents", "--ref", "main"], self.gh.calls)
        self.assertEqual((out["status"], out["conclusion"], out["mirror"]), ("completed", "success", "success"))
        self.assertIn("/actions/runs/902", " ".join(" ".join(c) for c in self.gh.calls), "the run it started, not an older one")
        self.assertEqual(self.slept, [15], "polled until the run finished")

    def test_an_environment_not_ready_switches_nothing_on(self):
        # An established repository with nothing to take still never runs with agents-write missing or wider.
        for policies in ({"agents": ["main"]}, {"agents": ["main"], "agents-write": ["main", "*"]}):
            with self.subTest(policies=policies):
                self.gh.policies, self.gh.calls = dict(policies), []
                with self.assertRaises(E.A.ReadError) as e:
                    self.switch()
                self.assertIn("not switched on", str(e.exception))
                self.assertEqual(self.gh.variables, {})
                self.assertFalse([c for c in self.gh.calls if c[:2] == ["workflow", "run"]])

    def test_a_branch_that_is_not_the_default_switches_nothing_on(self):
        self.gh.base = "master"                    # the default branch moved; the policies still name main
        with self.assertRaises(E.A.ReadError) as e:
            self.switch()
        self.assertIn("default branch is master", str(e.exception))
        self.assertEqual(self.gh.variables, {})
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["workflow", "run"]])

    def test_check_never_promises_a_switch_the_run_would_refuse(self):
        from types import SimpleNamespace
        cases = {"agents-write missing": lambda gh: setattr(gh, "policies", {"agents": ["main"]}),
                 "the default branch moved": lambda gh: setattr(gh, "base", "master"),
                 "no tick on the branch": lambda gh: setattr(gh, "has_tick", False)}
        real = E.switch_refusal
        for label, change in cases.items():
            with self.subTest(label):
                self.tearDown()
                self.setUp()
                change(self.gh)
                E.switch_refusal = lambda control, base, **kw: real(control, base, run=self.gh, **kw)
                try:
                    out = {"checks_ok": True, "base": "main", "pull_request": None}
                    switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
                finally:
                    E.switch_refusal = real
                self.assertIsNone(switched)
                self.assertTrue(why)
                self.assertFalse(out["checks_ok"], "so the command exits 1 and its JSON says ok false")
                self.assertEqual(self.gh.variables, {})

    def test_check_of_a_take_that_needs_a_pull_request_promises_no_switch(self):
        from types import SimpleNamespace
        out = {"checks_ok": True, "base": "main", "pull_request": None, "report": {"add": ["x"], "change": [], "remove": []}, "changed": True}
        switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
        self.assertIsNone(switched)
        self.assertIn("pull request", why)
        self.assertFalse(out["checks_ok"])

    def test_check_of_an_unfinished_take_with_nothing_to_push_asks_for_the_tick(self):
        from types import SimpleNamespace
        self.gh.has_tick = False
        real = E.switch_refusal
        E.switch_refusal = lambda control, base, **kw: real(control, base, run=self.gh, **kw)
        try:
            out = {"checks_ok": True, "base": "main", "pull_request": None, "first": {"resumed": True},
                   "report": {"add": [], "change": [], "remove": []}}
            switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
        finally:
            E.switch_refusal = real
        self.assertIn("tick.yml", why)
        self.assertFalse(out["checks_ok"])

    def test_check_takes_only_the_names_the_switch_takes(self):
        self.gh.base = "release+stable"
        self.gh.policies = {"agents": ["release+stable"], "agents-write": ["release+stable"]}
        why = E.switch_refusal("example-org/agents", "release+stable", run=self.gh)
        self.assertIn("plain name", why)
        with self.assertRaises(E.A.ReadError):
            E.switch_on("example-org/agents", "release+stable", run=self.gh, sleep=self.slept.append)

    def test_check_whose_reads_time_out_is_a_refusal(self):
        from types import SimpleNamespace
        real = E.switch_refusal

        def slow(*a, **kw):
            raise subprocess.TimeoutExpired("gh", 30)
        E.switch_refusal = slow
        try:
            out = {"checks_ok": True, "base": "main", "pull_request": None, "report": {"add": [], "change": [], "remove": []}}
            switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
        finally:
            E.switch_refusal = real
        self.assertIsNone(switched)
        self.assertIn("could not be checked", why)
        self.assertFalse(out["checks_ok"])

    def test_check_of_a_first_take_counts_what_it_would_make(self):
        from types import SimpleNamespace
        self.gh.policies = {}                      # an empty repository: no environment yet, the take would make both
        real = E.switch_refusal
        E.switch_refusal = lambda control, base, **kw: real(control, base, run=self.gh, **kw)
        try:
            out = {"checks_ok": True, "base": "main", "pull_request": None, "first": {"empty": True},
                   "report": {"add": ["business.yml"], "change": [], "remove": []}, "changed": True}
            switched, why = cli._switch(SimpleNamespace(switch_on=True, check=True, wait=0), "example-org/agents", out)
        finally:
            E.switch_refusal = real
        self.assertEqual((switched, why, out["checks_ok"]), (None, None, True))
        self.assertFalse([c for c in self.gh.calls if c[:3] in (["api", "-X", "PUT"], ["api", "-X", "POST"]) or c[:2] == ["variable", "set"]])

    def test_no_tick_on_the_branch_switches_nothing_on(self):
        self.gh.has_tick = False
        with self.assertRaises(E.A.ReadError) as e:
            self.switch()
        self.assertIn("no .github/workflows/tick.yml on main", str(e.exception))
        self.assertEqual(self.gh.variables, {})

    def test_a_refused_dispatch_leaves_it_on_for_the_schedule(self):
        self.gh.dispatch_fails = True
        out = self.switch()
        self.assertEqual(self.gh.variables, {"AGENTS_ENABLED": "true"})
        self.assertIn("its schedule starts it within ten minutes", out["status"])
        self.assertIsNone(out["run"])

    def test_the_mirror_is_read_from_its_words_not_its_conclusion(self):
        self.gh.log = "Run python3 scripts/feed_mirror.py\n##[warning]the status feed was not mirrored into the lab: 403 refused: bad_environment\n"
        self.assertEqual(self.switch()["mirror"], "failure: 403 refused: bad_environment")
        self.gh.mirror = "skipped"
        self.assertTrue(self.switch()["mirror"].startswith("not run"))

    def test_wait_zero_starts_it_and_returns(self):
        self.gh.done_after = 99
        out = self.switch(wait=0)
        self.assertEqual(out["status"], "in_progress")
        self.assertIsNone(out["mirror"])
        self.assertEqual(self.slept, [])

    def test_the_command_takes_then_switches_on_and_fails_when_the_mirror_failed(self):
        lab = Path(self.tmp.name, "lab")
        (lab / "business" / "manifests").mkdir(parents=True)
        text = (FIX / "own-account-co.yaml").read_text().replace("org: pat-example", "org: example-org").replace("name: own-ghosts", "name: agents")
        (lab / "business" / "manifests" / "own-space.yaml").write_text(text)
        real_take, real_switch = E.take, E.switch_on
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=self.gh, **kw)
        E.switch_on = lambda control, base, wait=900: real_switch(control, base, run=self.gh, wait=wait, sleep=self.slept.append)
        # The step succeeds whatever happens (continue-on-error, exit 0): only its words tell.
        self.gh.log = "##[warning]the status feed was not mirrored into the lab: the broker refused the feed (403 bad_environment)\n"
        try:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["engine", "take", "own-space", "--lab-repo", str(lab), "--to", "main", "--switch-on"])
            self.assertEqual(code, 1, "on, but the feed never reached the broker")
            self.assertIn("AGENTS_ENABLED is on in example-org/agents", out.getvalue())
            self.assertIn("its status feed left with the lab's broker: failure: the broker refused the feed (403 bad_environment)", out.getvalue())
            self.assertNotIn("is left off", out.getvalue())
            self.assertEqual(self.gh.variables["AGENTS_ENABLED"], "true")
            self.assertEqual(self.gh.variables["AGENT_APP"], "none")
        finally:
            E.take, E.switch_on = real_take, real_switch

    def test_a_pull_request_take_switches_nothing_on(self):
        os.makedirs(os.path.join(self.tmp.name, "full"))
        gh = FakeGh(os.path.join(self.tmp.name, "full"))
        manifest = Path(self.tmp.name, "example-co.yaml")
        manifest.write_text((FIX / "example-co.yaml").read_text())
        real_take = E.take
        E.take = lambda control, engine, ref, check=False, **kw: real_take(control, engine, ref, check=check, run=gh, **kw)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(["engine", "take", str(manifest), "--to", "main", "--engine", "example-org/engine",
                                 "--control-repo", "example-org/agents", "--switch-on"])
            self.assertEqual(code, 1)
            self.assertIn("not switched on: the default branch carries that engine only once its pull request is merged", out.getvalue())
            self.assertNotIn("AGENTS_ENABLED", gh.variables)
        finally:
            E.take = real_take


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
