"""`bromigos business engine take` with the settings: what the manifest renders for the control
repository and its files lack is added to the same pull request, after the engine's own take,
and nothing the business already has is changed (docs/business.md, "Engine take").

The stand-ins here are stricter than test_business_engine.py's. `gh` refuses a pull request
for a branch that was never pushed, and reads the head back from the repository. The engine's
take inspects the checkout it is given: it refuses one with uncommitted changes or whose HEAD
is not the remote's, and reports only what it really wrote. Its check reads business.yml as
docs/business.md ("What gets rendered") says the real reader does: strict about unknown keys,
a subset of YAML, two spaces per level; a check it fails is reported as failed. Those are
assumptions on the safe side: the real `scripts/engine.py take` and its reader live in the
engine's repository, which this machine can't reach. `git` and the files are real, on
throwaway repositories.

    PYTHONPATH=lib python -m unittest discover -s tests -p test_business_engine_settings.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from bromigos_homelab.business import cli, engine as E, manifest as M, render_github, yamltext

FIX = Path(__file__).resolve().parent / "fixtures" / "business"
SHA = "d" * 40
STRICT_TAKE = r'''
import json, os, re, subprocess, sys
KNOWN = set(json.loads(sys.argv[1]))
a = sys.argv[2:]


def settings_check(into):
    """The control repository's business.yml, read as docs/business.md says its reader reads it:
    strict (an unknown key is an error), a subset of YAML, two spaces per level, nothing on one line."""
    path = os.path.join(into, "business.yml")
    if not os.path.exists(path):
        return {"check": "business.yml", "ok": True, "said": "no business.yml"}
    for n, line in enumerate(open(path).read().splitlines(), 1):
        bare = line.split(" #")[0].rstrip()
        if not bare or bare.lstrip().startswith("#"):
            continue
        indent = len(bare) - len(bare.lstrip())
        if indent % 2 or re.search(r":\s*\{", bare):
            return {"check": "business.yml", "ok": False, "said": f"line {n}: outside the subset: {bare.strip()}"}
        key = re.match(r"([A-Za-z0-9_][A-Za-z0-9_.-]*):(\s|$)", bare)
        if indent == 0 and (not key or key.group(1) not in KNOWN):
            return {"check": "business.yml", "ok": False, "said": f"line {n}: unknown key {bare.split(':')[0]}"}
    return {"check": "business.yml", "ok": True, "said": ""}


if a[0] == "check":
    print(json.dumps(settings_check(a[a.index("--into") + 1]))); sys.exit(0)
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
                  "kept": ["business.yml"], "checks": [settings_check(into)], "check": check}))
'''


def known_keys():
    """The top-level keys the stand-in engine's reader knows: what render writes and what a
    live file in the fixtures holds (the real reader's list lives in the engine's repository)."""
    keys = set(yamltext.load(rendered()["business.yml"])[0]) | set(yamltext.load(LIVE)[0])
    return sorted(keys | set(render_github.normalize_business({})))


def tarball():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = STRICT_TAKE.replace("json.loads(sys.argv[1])", json.dumps(json.dumps(known_keys())).join(["json.loads(", ")"])) \
            .replace("a = sys.argv[2:]", "a = sys.argv[1:]").encode()
        info = tarfile.TarInfo("example-org-engine-ddddddd/scripts/engine.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


class StrictGh:
    """`gh`, refusing what GitHub refuses here; git and python run for real. A pull request
    needs a pushed head, an existing base and a commit between them, and a second one for the
    same head and base is refused with gh's own words (gh 2.45.0, Ubuntu's package: the
    message is in its binary). Pull requests are kept, and `pr view` reads one back by URL."""

    def __init__(self, root, files):
        self.root, self.calls, self.engine_saw, self.prs = root, [], [], []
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
        if argv[1:3] == ["api", "repos/example-org/agents/branches"]:
            return ok(f"{len(self.branches())}\n")
        if argv[1] == "api" and argv[2].startswith("repos/example-org/agents/commits?sha="):
            out = git("--git-dir", self.origin, "log", "--format=%B%x00", argv[2].split("sha=")[1].split("&")[0])
            return ok(json.dumps([m.strip() for m in out.split("\x00") if m.strip()][:20]))
        if argv[1:3] == ["api", "repos/example-org/engine/commits/main"]:
            return ok(SHA + "\n")
        if argv[1:3] == ["api", f"repos/example-org/engine/tarball/{SHA}"]:
            kw["stdout"].write(tarball())
            return subprocess.CompletedProcess(argv, 0, None, b"")
        if argv[1:3] == ["repo", "clone"] and argv[3] == "example-org/agents":
            return subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + self.origin, argv[4]],
                                  capture_output=True, text=True)
        if argv[1:3] == ["pr", "create"]:
            head, base = argv[argv.index("--head") + 1], argv[argv.index("--base") + 1]
            if head not in self.branches():
                return no(f"pull request create failed: Head ref {head} does not exist")
            if base not in self.branches():
                return no(f"pull request create failed: Base ref {base} does not exist")
            for pr in self.prs:
                if pr["head"] == head and pr["base"] == base:
                    # gh 2.45.0's own refusal, word for word (the text is in its binary).
                    return no(f'a pull request for branch "{head}" into branch "{base}" already exists:\n{pr["url"]}')
            if not git("--git-dir", self.origin, "rev-list", f"{base}..{head}").strip():
                return no(f"pull request create failed: No commits between {base} and {head}")
            url = f"https://github.com/example-org/agents/pull/{9 + len(self.prs)}"
            self.prs.append({"head": head, "base": base, "url": url})
            return ok(url + "\n")
        if argv[1:3] == ["pr", "view"]:
            pr = next((p for p in self.prs if p["url"] == argv[3]), None)
            if pr is None:
                return no(f"no pull requests found for branch {argv[3]!r}")
            return ok(json.dumps({"state": "OPEN", "headRefOid": git("--git-dir", self.origin, "rev-parse", pr["head"]).strip()}))
        return no(f"unknown command for this stand-in: gh {' '.join(argv[1:3])}")


def rendered():
    return render_github.render(M.load(str(FIX / "example-co.yaml")))["files"]


LIVE = (FIX / "github" / "business.yml").read_text()


RECORDED = json.loads((FIX / "gh-recorded.json").read_text())


class RecordedGh(unittest.TestCase):
    """The stand-in's create-and-read-back held to a recorded exchange with the real gh and
    GitHub (fixtures/business/gh-recorded.json: gh 2.106.0, 2 Dec 2026): what `gh pr create`
    prints and what `gh pr view --json state,headRefOid` answers, so the code that reads them
    is tested on the real answers and the stand-in can't drift from their shape."""

    def test_the_code_reads_the_real_answers(self):
        url = RECORDED["pr_create"]["stdout"].strip().splitlines()[-1]   # as engine.take reads it
        self.assertRegex(url, r"^https://github\.com/[^/]+/[^/]+/pull/[0-9]+$")
        for view in RECORDED["pr_view"]:
            state = json.loads(view["stdout"])
            self.assertEqual(set(state), {"state", "headRefOid"})
            self.assertIn(state["state"], ("OPEN", "MERGED", "CLOSED"))
            self.assertRegex(state["headRefOid"], r"^[0-9a-f]{40}$")

    def test_the_stand_in_answers_in_the_recorded_shape(self):
        with tempfile.TemporaryDirectory() as root:
            gh = StrictGh(root, {"README.md": "x\n"})
            seed = os.path.join(root, "seed")
            git("checkout", "-q", "-b", "agent/take", cwd=seed)
            Path(seed, "a.txt").write_text("a\n")
            git("add", "-A", cwd=seed)
            git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "a", cwd=seed)
            git("push", "-q", gh.origin, "agent/take", cwd=seed)
            made = gh(["gh", "pr", "create", "--repo", "example-org/agents", "--base", "main", "--head", "agent/take", "--title", "t", "--body", "b"])
            self.assertEqual(made.returncode, 0)
            self.assertRegex(made.stdout, r"^https://github\.com/[^/]+/[^/]+/pull/[0-9]+\n$")
            self.assertRegex(RECORDED["pr_create"]["stdout"], r"^https://github\.com/[^/]+/[^/]+/pull/[0-9]+\n$")
            url = made.stdout.strip()
            seen = json.loads(gh(["gh", "pr", "view", url, "--repo", "example-org/agents", "--json", "state,headRefOid"]).stdout)
            real = json.loads(RECORDED["pr_view"][-1]["stdout"])
            self.assertEqual(set(seen), set(real))
            self.assertEqual({k: type(v) for k, v in seen.items()}, {k: type(v) for k, v in real.items()})
            self.assertEqual(seen["headRefOid"], git("--git-dir", gh.origin, "rev-parse", "agent/take").strip(),
                             "read back: the head GitHub has, not what was meant to be pushed")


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
        for live in (None, ""):
            new, added, differs = E.add_settings(live, text)
            self.assertEqual(new, text)
            self.assertIn("timezone", added)
            self.assertEqual(differs, [])

    def test_a_file_of_comments_only_keeps_its_comments(self):
        text = rendered()["business.yml"]
        live = "# Settings for Example Co: ask the founder before changing tick_minutes.\n# nothing yet\n"
        new, added, differs = E.add_settings(live, text)
        self.assertTrue(new.startswith(live), "the file's own comments stay, first")
        self.assertIn("timezone", added)
        self.assertEqual(yamltext.load(new)[0], yamltext.load(text)[0])
        self.assertEqual(differs, [])

    def test_an_explicit_null_is_not_a_file_of_comments(self):
        # A file that loads as null but says so (`null`, `~`) is not comments only: appending a
        # mapping to it would not be the file the business wrote. It is refused, nothing changed.
        for text in ("null\n", "~\n", "# the business's own note\n---\nnull\n"):
            with self.assertRaises(E.A.ReadError, msg=repr(text)):
                E.add_settings(text, rendered()["business.yml"])
        new, added, _ = E.add_settings("# only a note\n\n# and another\n", rendered()["business.yml"])
        self.assertTrue(new.startswith("# only a note\n"))
        self.assertTrue(added)

    def test_a_one_line_mapping_is_compared_not_skipped(self):
        full, _, _ = E.add_settings(LIVE, rendered()["business.yml"])
        one_line = full.replace("scope:\n  include_public: false\n", "scope: {include_public: true}\n")
        self.assertIn("scope: {include_public: true}", one_line)
        new, added, differs = E.add_settings(one_line, rendered()["business.yml"])
        self.assertIsNone(new)
        self.assertIn("scope.include_public", differs, "a differing value on one line is listed, like any other")
        want, _ = yamltext.load(rendered()["business.yml"])
        lim = "{" + ", ".join(f"{k}: {v}" for k, v in want["limits"].items() if k != "tick_minutes") + "}"
        block = full[full.index("limits:\n"):]
        block = block[:block.index("\n\n") + 1] if "\n\n" in block else block
        short = full.replace(block, f"limits: {lim}\n")
        with self.assertRaises(E.A.ReadError) as e:
            E.add_settings(short, rendered()["business.yml"])
        self.assertIn("limits.tick_minutes", str(e.exception), "the refusal names the missing key, at its depth")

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

    def engine_check(self, rev):
        """The stand-in engine's own check of business.yml, run on the files at `rev`."""
        work = Path(self.tmp.name, "look-" + rev.replace("/", "-"))
        git("clone", "-q", "--branch", rev, "file://" + self.fake.origin, str(work))
        eng = Path(self.tmp.name, "engine-look")
        eng.mkdir(exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(tarball())) as tar:
            data = tar.extractfile(tar.getmembers()[0]).read()
        (eng / "engine.py").write_bytes(data)
        p = subprocess.run([sys.executable, "-I", str(eng / "engine.py"), "check", "--into", str(work)],
                           capture_output=True, text=True, check=True)
        return json.loads(p.stdout)

    def test_the_engines_check_reads_the_added_settings(self):
        self.gh({"business.yml": LIVE.replace("scope:\n  include_public: false\n\n", "")})
        out = self.take()
        self.assertEqual(out["report"]["checks"], [{"check": "business.yml", "ok": True, "said": ""}])
        self.assertEqual(self.engine_check(f"engine/{SHA[:12]}"), {"check": "business.yml", "ok": True, "said": ""},
                         "the engine's reader reads the file with the settings added")

    def test_a_failing_engine_check_is_reported_and_fails_the_command(self):
        self.gh({"business.yml": LIVE + "not_a_setting: 1\n"})
        out = self.take()
        self.assertFalse(out["checks_ok"])
        self.assertEqual(out["report"]["checks"][0]["said"].split(": ")[-1], "unknown key not_a_setting")
        body = git("--git-dir", self.fake.origin, "log", "-1", "--format=%B", f"engine/{SHA[:12]}")
        self.assertIn("business.yml: FAILED", body)

    def test_the_stand_in_engine_refuses_what_its_reader_refuses(self):
        self.gh({"business.yml": "business: Example Co\nscope: {}\n"})
        self.assertFalse(self.engine_check("main")["ok"], "a mapping on one line is outside the subset")
        self.gh_again({"business.yml": "business: Example Co\nwhatever: 1\n"})
        self.assertIn("unknown key whatever", self.engine_check("main")["said"])

    def gh_again(self, files):
        self.tmp.cleanup()
        self.tmp = tempfile.TemporaryDirectory(prefix="engine-settings-")
        return self.gh(files)

    def test_a_second_take_of_the_same_commit_opens_no_second_pull_request(self):
        self.gh({"business.yml": LIVE.replace("scope:\n  include_public: false\n\n", "")})
        same = {"GIT_AUTHOR_DATE": "2026-12-01T12:00:00Z", "GIT_COMMITTER_DATE": "2026-12-01T12:00:00Z"}
        old = {k: os.environ.get(k) for k in same}
        os.environ.update(same)
        try:
            first = self.take()
            with self.assertRaises(E.A.ReadError) as e:
                self.take()
        finally:
            for k, v in old.items():
                os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        self.assertIn("already exists", str(e.exception))
        self.assertEqual([p["url"] for p in self.fake.prs], [first["pull_request"]])

    def test_a_settings_file_that_is_a_link_is_refused(self):
        outside = Path(self.tmp.name, "outside.yml")
        outside.write_text("business: someone else\n")
        self.gh({"README.md": "agents\n"})
        seed = Path(self.tmp.name, "seed")
        os.symlink(str(outside), seed / "business.yml")
        git("add", "-A", cwd=seed)
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "link", cwd=seed)
        git("push", "-q", self.fake.origin, "main", cwd=seed)
        with self.assertRaises(E.A.ReadError) as e:
            self.take()
        self.assertIn("business.yml is a link", str(e.exception))
        self.assertEqual(outside.read_text(), "business: someone else\n", "nothing outside the clone is written")
        self.assertEqual(self.fake.branches(), ["main"])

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
        E.take = lambda control, engine, ref, check=False, **kw: real(control, engine, ref, check=check, run=fake)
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
