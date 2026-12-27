"""A package or signing key goes to main's scripts only (docs/release.md, "Guard rails").

`gh workflow run X --ref BRANCH` runs BRANCH's copy of the scripts a workflow calls. An
account that may push branches but not workflow files could so read a key through a
changed script. So every job with a key runs on main, on a release tag found to be on
main before any script runs, or checks out main itself before anything of the repository
runs. iso.yml's keys need `publish`, which its plan refuses outside main; and a run of it
on main builds main's source only, since its identity token alone opens the package bucket.
iso.yml and manual.yml also build branches in a job that may ask for an identity token.
That token names the branch, and the bucket's service refuses it (tools/pkgs-oidc).

Run: python3 -m unittest discover -s tools/release -v
"""
import copy
import glob
import os
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYS = re.compile(r"secrets\.(PKGS_\w+|ISO_SECUREBOOT_\w+|AUR_\w+|BRODEC_DEPLOY_KEY|RELEASE_TOKEN)\b")
OPENS = re.compile(KEYS.pattern + r"|secrets: inherit|id-token: write|write-all|/pkgs-credentials\b")     # in a job as YAML: what may hold a key or get one
IF_MAIN = "github.ref == 'refs/heads/main'"
IS_MAIN = '[ "$GITHUB_REF" = refs/heads/main ]'     # `==` in an `if:` ignores capitals; a branch may be called Main
IS_MAIN_OR_TAG = 'case "$GITHUB_REF" in refs/heads/main|refs/tags/v*) ;; *) exit 1 ;; esac'
NO_TAG = 'case "$GITHUB_REF" in refs/tags/*) echo "::error::the manual is built from a branch, not from a tag"; exit 1 ;; esac'
PUBLISH = "needs.plan.outputs.publish == 'true'"

# How each job that has a key is held. A new one is added here on purpose.
HOW = {
    "brodec-desktop.yml check": "main", "brodec-desktop.yml publish": "main",
    "brodec-machine.yml check": "main", "brodec-machine.yml publish": "main",
    "brodec-faces.yml publish": "main",
    "brodec-lab.yml check": "main", "brodec-lab.yml image": "main", "brodec-lab.yml package": "main",
    "brodec-lab.yml chart": "after brodec-lab.yml check",
    "board-image.yml publish": "main", "mcp-image.yml publish": "main, the commit packages built",
    "manual.yml manual": "steps",
    "packages.yml publish": "main or tag", "packages.yml aur-bootstrap": "after packages.yml publish",
    "release-lab.yml publish": "tag", "release.yml aur-lab": "calls release-lab.yml",
    "release.yml release": "checks out main", "release-prepare.yml prepare": "checks out main", "release-promote.yml promote": "checks out main",
    "release-schedule.yml rc": "checks out main", "release-schedule.yml stable": "checks out main", "ghost-package.yml bump": "checks out main",
    "iso.yml build": "iso build", "iso.yml import": "iso publish", "iso.yml finish": "iso publish",
}


def workflows(root=ROOT):
    for path in sorted(glob.glob(os.path.join(root, ".github", "workflows", "*.y*ml"))):
        with open(path) as f:
            yield os.path.basename(path), yaml.safe_load(f)


def is_checkout(step):
    return str(step.get("uses", "")).startswith("actions/checkout@")


def runs_the_repository(step):
    """Whether a step may run a file of the checkout."""
    return "./" in str(step.get("uses", "")) or bool(re.search(r"\b(packaging|tools|manual|iso|src|ci)/", step.get("run", "")))


def always_runs_to_its_end(step):
    return not {"continue-on-error", "shell", "env"} & set(step)


def guard(steps, command):
    """The place of the step that is exactly `command`, or None."""
    return next((i for i, s in enumerate(steps) if s.get("run") == command and always_runs_to_its_end(s)), None)


def only_and(condition, first):
    text = " ".join(str(condition or "").split())
    while re.search(r"\([^()]*\)", text):      # what is in brackets can't widen it
        text = re.sub(r"\([^()]*\)", "", text)
    return text == first or (text.startswith(first + " && ") and "||" not in text)


def held(name, job, flow):
    """'' when the job is held as HOW says, else what is wrong."""
    spec, how = flow["jobs"][job], HOW.get(f"{name} {job}")
    steps, condition = spec.get("steps") or [], spec.get("if")
    outs = [s for s in steps if is_checkout(s)]
    refs = [(s.get("with") or {}).get("ref") for s in outs]
    if how is None:
        return "not listed in HOW"
    if how != "checks out main" and any("repository" in (s.get("with") or {}) for s in outs):
        return "checks out another repository"
    if "continue-on-error" in spec or KEYS.search(str({k: v for k, v in spec.items() if k not in ("steps", "secrets", "env")})):
        return "a key outside its steps, or a job that goes on after an error"
    if KEYS.search(str(spec.get("env"))) and not re.fullmatch(r"\$\{\{ secrets\.\w+ != '' && '1' \|\| '' \}\}", str(spec["env"].get("HAVE_RELEASE_TOKEN"))):
        return "a key in the job's env"
    if how.startswith("main,"):
        # the commit `packages` built, found on main before any of its scripts runs: the workflow's
        # own filter goes by the branch's name, which a fork may choose
        at = next((i for i, s in enumerate(steps) if "git fetch -q origin refs/heads/main " in s.get("run", "") and "merge-base --is-ancestor HEAD FETCH_HEAD" in s["run"] and "exit 1" in s["run"] and always_runs_to_its_end(s)), None)
        if refs != ["${{ github.event.workflow_run.head_sha || github.sha }}"] or at is None or steps[at].get("if") != outs[0].get("if") or steps.index(outs[0]) > at:
            return "doesn't check that its commit is on main"
        if any(runs_the_repository(s) or KEYS.search(str(s)) for s in steps[:at]):
            return "something runs before the commit is found on main"
        refs = [None]
    if how.startswith("main") and how != "main or tag":
        if not only_and(condition, IF_MAIN) or guard(steps, IS_MAIN) != 0 or "if" in steps[0]:
            return "needs the condition and, first, the exact check"
        return "" if refs and set(refs) == {None} else "checks out something else than the run's commit"
    if how == "steps":
        if guard(steps, NO_TAG) != 0 or "if" in steps[0]:
            return "a tag's scripts could ask for the bucket"
        at = guard(steps, IS_MAIN)
        with_key = [i for i, s in enumerate(steps) if KEYS.search(str(s)) or "./" in str(s.get("uses", ""))]
        # first of all: a script of `Main` that ran before it could change what it runs in
        if at != 1 or steps[at].get("if") != IF_MAIN or not with_key or any(steps[i].get("if") != IF_MAIN for i in with_key):
            return "a step with a key before the check, or not on main alone"
        return "" if set(refs) == {None} else "checks out something else"
    if how == "main or tag":
        tag = next((i for i, s in enumerate(steps) if "merge-base --is-ancestor \"$GITHUB_SHA\" FETCH_HEAD" in s.get("run", "") and "exit 1" in s["run"] and always_runs_to_its_end(s)), None)
        if condition != IF_MAIN + " || startsWith(github.ref, 'refs/tags/v')" or guard(steps, IS_MAIN_OR_TAG) != 0 or "if" in steps[0] or tag is None:
            return "needs the condition, the exact check first, and the tag's check"
        if steps[tag].get("if") != "startsWith(github.ref, 'refs/tags/')" or any(runs_the_repository(s) or KEYS.search(str(s)) for s in steps[:tag]):
            return "something of the repository runs before the tag's check"
        return "" if set(refs) == {None} else "checks out something else"
    if how == "after packages.yml publish":
        return "" if spec.get("needs") == "publish" and condition is None and set(refs) == {None} else "can run without publish"
    if how == "after brodec-lab.yml check":
        text = re.sub(r"\([^()]*\)", "", " ".join(str(condition).split()).replace("always()", "always"))      # what isn't inside brackets
        return "" if "||" not in text and "check" in spec["needs"] and text.startswith("always && needs.check.result == 'success' && ") and set(refs) == {None} else "can run without check"
    if how == "tag":
        at = next((i for i, s in enumerate(steps) if "merge-base --is-ancestor HEAD FETCH_HEAD" in s.get("run", "")), None)
        if at is None or "if" in steps[at] or "continue-on-error" in steps[at] or any(runs_the_repository(s) or KEYS.search(str(s)) for s in steps[:at]):
            return "something runs before the tag's check"
        run = steps[at]["run"]
        if not run.startswith('test "$(git rev-parse "refs/tags/$SOURCE_TAG^{commit}")" = "$(git rev-parse HEAD)"\n'):
            return "what is checked out may not be the tag's commit"
        return "" if run.index("exit 1") < run.index("packaging/") and len(outs) == 1 else "a script runs before the check, or another checkout"
    if how == "calls release-lab.yml":
        return "" if spec.get("uses") == "./.github/workflows/release-lab.yml" and not steps else "calls something else"
    if how == "checks out main":
        first = steps.index(outs[0]) if outs else 0
        if set(refs) != {"main"} or "path" in outs[0]["with"] or "repository" in outs[0]["with"] or any("repository" not in s["with"] or "path" not in s["with"] for s in outs[1:]):
            return "checks out something else than main"
        return "" if not any(runs_the_repository(s) or KEYS.search(str(s)) for s in steps[:first]) else "something runs before the checkout"
    if how == "iso publish":
        outside = re.sub(r"\([^()]*\)", "", " ".join(str(condition).split()))      # what isn't inside brackets
        hangs = condition == "needs.plan.outputs.import == 'true'" or (outside.removeprefix("always && ").startswith(PUBLISH + " && ") and "||" not in outside)
        return "" if "plan" in str(spec["needs"]) and hangs and set(refs) == {None} else "doesn't hang on the plan"
    if how == "iso build":
        at = next((i for i, s in enumerate(steps) if "merge-base --is-ancestor HEAD FETCH_HEAD" in s.get("run", "")), None)
        if at is None or {"if", "continue-on-error"} & set(steps[at]) or any(runs_the_repository(s) for i, s in enumerate(steps) if i < at) or spec.get("needs") != "plan":
            return "the source's check is missing or late"
        if refs != [None, "${{ needs.plan.outputs.ref }}"] or any(steps.index(s) > at for s in outs) or [(s.get("with") or {}).get("path") for s in outs] != ["ci", "src"]:
            return "a source the check doesn't see"
        for step in steps:
            if KEYS.search(str(step)) and step.get("if") != PUBLISH:
                values = [str(v) for v in (step.get("env") or {}).values() if KEYS.search(str(v))]
                if not values or KEYS.search(str({k: v for k, v in step.items() if k != "env"})) or not all(v.startswith("${{ " + PUBLISH + " && ") for v in values):
                    return "a step has a key without publishing"
        return ""
    return f"HOW says {how!r}, which means nothing"


class KeysStayOnMain(unittest.TestCase):
    def test_every_job_with_a_key(self):
        seen = set()
        for name, flow in workflows():
            self.assertNotRegex(str(flow.get("env")), KEYS)
            self.assertNotRegex(yaml.safe_dump({"permissions": flow.get("permissions")}), "id-token: write|write-all", name)
            for job, spec in flow["jobs"].items():
                if OPENS.search(yaml.safe_dump(spec, width=10**6)):
                    seen.add(f"{name} {job}")
                    with self.subTest(job=f"{name} {job}"):
                        self.assertEqual(held(name, job, flow), "")
        self.assertEqual(seen, set(HOW), "HOW lists a job that is gone")

    def test_it_sees_what_would_open_a_job(self):
        flows = dict(workflows())

        def broken(where, change):
            name, job = where.split()
            flow = copy.deepcopy(flows[name])
            change(flow["jobs"][job])
            return held(name, job, flow)

        def step(place, **what):
            return lambda job: job["steps"][place].update(what)

        def checkout(ref):
            return lambda job: next(s for s in job["steps"] if is_checkout(s)).setdefault("with", {}).update(ref=ref)
        for where, change in (
                ("brodec-lab.yml package", lambda job: job.pop("if")),
                ("brodec-lab.yml package", lambda job: job["steps"].pop(0)),
                ("brodec-lab.yml package", lambda job: job.update({"if": job["if"] + " || true"})),
                ("brodec-lab.yml package", step(0, **{"continue-on-error": True})),
                ("brodec-lab.yml package", checkout("${{ inputs.ref }}")),
                ("brodec-faces.yml publish", lambda job: job.update(env={"K": "${{ secrets.PKGS_PUBLIC_BUCKET }}"})),
                ("mcp-image.yml publish", lambda job: job["steps"].pop(0)), ("mcp-image.yml publish", checkout("${{ inputs.ref }}")),
                ("mcp-image.yml publish", lambda job: job["steps"].pop(next(i for i, s in enumerate(job["steps"]) if "--is-ancestor" in s.get("run", "")))),
                ("mcp-image.yml publish", lambda job: job["steps"].insert(1, {"run": "packaging/x.sh"})),
                ("board-image.yml publish", lambda job: job.update({"if": job["if"] + " || true"})),
                ("brodec-lab.yml chart", lambda job: job.update({"if": "always()"})), ("brodec-lab.yml chart", lambda job: job.update({"if": job["if"] + " || true"})),
                ("manual.yml manual", lambda job: job["steps"][-1].pop("if")), ("manual.yml manual", lambda job: job["steps"].pop(0)),
                ("packages.yml publish", lambda job: job["steps"].pop(0)),
                ("packages.yml publish", step(0, **{"if": "false"})),
                ("packages.yml publish", lambda job: job["steps"].insert(1, {"run": "packaging/ci/x.sh"})),
                ("packages.yml aur-bootstrap", lambda job: job.update({"if": "!cancelled()"})),
                ("release-promote.yml promote", checkout("${{ github.ref }}")),
                ("release-schedule.yml rc", checkout("${{ github.ref }}")), ("ghost-package.yml bump", checkout("${{ github.ref }}")),
                ("release-lab.yml publish", lambda job: job["steps"].insert(0, {"run": "packaging/ci/x.sh"})),
                ("release-lab.yml publish", lambda job: next(s for s in job["steps"] if "--is-ancestor" in s.get("run", "")).update(run="git fetch -q origin refs/heads/main\nif ! git merge-base --is-ancestor HEAD FETCH_HEAD; then exit 1; fi\npackaging/x")),
                ("packages.yml publish", lambda job: next(s for s in job["steps"] if is_checkout(s)).setdefault("with", {}).update(repository="x/bromigOS")),
                ("iso.yml build", lambda job: job["steps"].append({"uses": "x/y@v1", "with": {"key": "${{ secrets.ISO_SECUREBOOT_KEY }}"}})),
                ("iso.yml build", lambda job: job["steps"].append({"run": "x", "env": {"K": "${{ secrets.PKGS_PUBLIC_BUCKET }}"}})),
                ("iso.yml build", lambda job: job["steps"].append({"uses": "actions/checkout@v5", "with": {"path": "src", "ref": "x"}})), ("iso.yml build", checkout("x")),
                ("iso.yml finish", lambda job: job.update({"if": "always()"})), ("iso.yml finish", lambda job: job.update({"if": job["if"] + " || true"})),
                ("manual.yml manual", lambda job: job["steps"].insert(0, {"run": "manual/publish.sh --build-only x"}))):
            with self.subTest(where=where):
                self.assertNotEqual(broken(where, change), "")

    def test_the_exact_check_knows_capitals(self):
        for ref, main, tag in (("refs/heads/main", True, True), ("refs/heads/Main", False, False), ("refs/heads/main2", False, False), ("refs/heads/x", False, False),
                               ("refs/tags/v1.2.3", False, True), ("refs/tags/main", False, False), ("", False, False)):
            for command, wanted in ((IS_MAIN, main), (IS_MAIN_OR_TAG, tag), (NO_TAG, not ref.startswith("refs/tags/"))):
                done = subprocess.run(["sh", "-e", "-c", command], env=dict(os.environ, GITHUB_REF=ref))
                self.assertEqual(done.returncode == 0, wanted, (ref, command))

    def test_iso_publishes_on_main_only(self):
        flow = dict(workflows())["iso.yml"]
        plan = next(s for s in flow["jobs"]["plan"]["steps"] if s.get("id") == "plan")["run"]
        for name, value in flow["jobs"]["plan"]["outputs"].items():      # what the other jobs read is what this step says
            self.assertEqual(value, "${{ steps.%s.outputs.%s }}" % ("profiles" if name == "profiles" else "plan", name))
        fake = tempfile.TemporaryDirectory()
        self.addCleanup(fake.cleanup)
        with open(os.path.join(fake.name, "gh"), "w") as f:
            f.write('#!/bin/sh\n[ "$1 $2" = "api repos/x/y/commits/v1.2.3" ] && echo ' + "a" * 40 + "\n")
        os.chmod(f.name, 0o755)
        for ref, publish, import_, ok in (
                ("refs/heads/main", "true", "false", True), ("refs/heads/main", "false", "true", True),
                ("refs/heads/x", "false", "false", True), ("refs/heads/Main", "true", "false", False), ("refs/heads/x", "true", "false", False),
                ("refs/heads/x", "false", "true", False), ("refs/tags/v1.2.3", "true", "false", False)):
            with self.subTest(ref=ref, publish=publish, import_=import_), tempfile.NamedTemporaryFile("r") as out:
                env = dict(os.environ, EVENT="workflow_dispatch", IN_CHANNEL="stable", IN_TAG="v1.2.3", IN_REF="", IN_PUBLISH=publish,
                           IN_TESTS="true", IN_IMPORT=import_, GITHUB_REF=ref, GITHUB_OUTPUT=out.name, GITHUB_REPOSITORY="x/y", GITHUB_SHA="0" * 40,
                           PATH=fake.name + os.pathsep + os.environ["PATH"])
                done = subprocess.run(["bash", "-c", plan], env=env, capture_output=True, text=True)
                self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
                said = out.read()
                self.assertEqual(f"publish={publish}" in said, ok)
                if ok:      # a commit, so that every checkout of the run is the same one
                    self.assertIn("ref=" + ("v1.2.3" if import_ == "true" else "a" * 40) + "\n", said)

    def test_main_is_fetched_by_its_whole_name(self):
        """`git fetch origin main` takes a tag called main when there is one, so each check that a commit is on main names the branch in full."""
        checks = [(name, job, s["run"]) for name, flow in workflows() for job, spec in flow["jobs"].items() for s in spec.get("steps") or []
                  if "--is-ancestor" in s.get("run", "") and "FETCH_HEAD" in s["run"]]
        self.assertGreaterEqual(len(checks), 5)
        for name, job, run in checks:
            with self.subTest(where=f"{name} {job}"):
                self.assertEqual(set(re.findall(r"\bfetch\b[^\n;&|#]*?\borigin +(\S+)", run)), {"refs/heads/main"})

    def test_a_source_that_is_not_on_main_is_refused(self):
        """Each workflow's own check, run in a repository with such a commit."""
        flows = dict(workflows())
        lab, iso, mcp, packages = (next(s["run"] for s in flows[name]["jobs"][job]["steps"] if "--is-ancestor" in s.get("run", ""))
                               for name, job in (("release-lab.yml", "publish"), ("iso.yml", "build"), ("mcp-image.yml", "publish"), ("packages.yml", "publish")))
        with tempfile.TemporaryDirectory() as d:
            def git(*args, cwd=d):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True)
            home, work = os.path.join(d, "home"), os.path.join(d, "work")
            git("init", "-q", "-b", "main", home)
            git("commit", "-q", "--allow-empty", "-m", "one", cwd=home)
            git("tag", "v1.0.0", cwd=home)
            git("checkout", "-q", "-b", "side", cwd=home)
            git("commit", "-q", "--allow-empty", "-m", "two", cwd=home)
            for tag in ("v2.0.0", "main", "origin/main"):      # a tag may be called what a branch is
                git("tag", tag, cwd=home)
            git("symbolic-ref", "HEAD", "refs/heads/main", cwd=home)      # `checkout main` would be the tag
            git("clone", "-q", home, work)
            os.symlink(work, os.path.join(work, "src"))
            os.symlink(work, os.path.join(work, "ci"))
            fake = os.path.join(d, "bin")
            os.mkdir(fake)
            with open(os.path.join(fake, "python"), "w") as f:
                f.write("#!/bin/sh\necho it-was-run\n")
            os.chmod(os.path.join(fake, "python"), 0o755)
            for tag, ok in (("v1.0.0", True), ("v2.0.0", False)):
                git("checkout", "-q", tag, cwd=work)
                env = dict(os.environ, SOURCE_TAG=tag, GITHUB_REF="refs/heads/main", HOME=d, GIT_CONFIG_GLOBAL=os.path.join(d, "gitconfig"), GITHUB_WORKSPACE=work,
                           PATH=fake + os.pathsep + os.environ["PATH"])
                env["GITHUB_SHA"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True, check=True).stdout.strip()
                for name, script in (("release-lab", lab), ("iso", iso), ("mcp-image", mcp), ("packages", packages)):
                    with self.subTest(tag=tag, workflow=name):
                        done = subprocess.run(["bash", "-e", "-c", script], cwd=work, env=env, capture_output=True, text=True)
                        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
                        self.assertEqual("it-was-run" in done.stdout, ok and name == "release-lab")
            # a branch's own run builds the branch; a run on a release tag, like one on main, can ask for the bucket
            for ref, ok in (("refs/heads/side", True), ("refs/heads/Main", True), ("refs/heads/main", False), ("refs/tags/v2.0.0", False)):
                self.assertEqual(subprocess.run(["bash", "-e", "-c", iso], cwd=work, env=dict(env, GITHUB_REF=ref), capture_output=True).returncode == 0, ok, ref)
            # each of the two checkouts counts, on its own
            for d_ in ("ci", "src"):
                os.unlink(os.path.join(work, d_))
                git("clone", "-q", home, os.path.join(work, d_))
            for ci, src, ok in (("v1.0.0", "v1.0.0", True), ("v2.0.0", "v1.0.0", False), ("v1.0.0", "v2.0.0", False)):
                git("checkout", "-q", ci, cwd=os.path.join(work, "ci"))
                git("checkout", "-q", src, cwd=os.path.join(work, "src"))
                done = subprocess.run(["bash", "-e", "-c", iso], cwd=work, env=dict(env, GITHUB_REF="refs/heads/main"), capture_output=True)
                self.assertEqual(done.returncode == 0, ok, (ci, src))

    def test_the_bucket_opens_for_main_and_release_tags_alone(self):
        """What the two jobs that build branches with an identity token rest on."""
        with open(os.path.join(ROOT, "tools", "pkgs-oidc", "wrangler.toml")) as f:
            self.assertRegex(f.read(), r'(?m)^REFS = "refs/heads/main refs/tags/v\*"$')

    def test_every_way_to_a_key_is_seen(self):
        for spec in ({"steps": [{"run": "x", "env": {"K": "${{ secrets.PKGS_PUBLIC_BUCKET }}"}}]}, {"uses": "./x.yml", "secrets": "inherit"},
                     {"permissions": {"id-token": "write"}}, {"permissions": "write-all"}, {"steps": [{"uses": "./.github/actions/pkgs-credentials"}]}):
            self.assertRegex(yaml.safe_dump(spec, width=10**6), OPENS)
        self.assertNotRegex(yaml.safe_dump({"permissions": {"contents": "read"}, "steps": [{"run": "x"}]}), OPENS)


if __name__ == "__main__":
    unittest.main()
