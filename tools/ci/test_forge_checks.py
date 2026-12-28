"""The checks on our own git server: which of them a change starts (.forgejo/which.py), that the file is what GitHub's
workflows say (tools/ci/forge_checks.py), and what a machine's job writes down (.forgejo/machine/loaded.py).

Run: python3 -m unittest discover -s tools/ci -p test_forge_checks.py
"""
import contextlib
import copy
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / ".forgejo"), str(REPO / ".forgejo/machine"), str(REPO / "tools/ci")]
import forge_checks  # noqa: E402
import loaded  # noqa: E402
import which  # noqa: E402

TEXT = (REPO / which.CHECKS).read_text()
FILE = yaml.safe_load(TEXT)
JOBS = FILE["jobs"]
NAMED = {"Which checks this needs", "Every test runs in CI", "Media list is whole"}
ALWAYS = {"every-test-runs", "media"}
READ_ALL = {"release-tools", "image-pulls-lint"}       # their tests read every workflow
MACHINES = {job for job, about in JOBS.items() if about["runs-on"].startswith("lab-candidate-")}


def runs(*files, before=TEXT, after=TEXT):
    answer, why = which.choose(list(files), before, after)
    return {job for job, yes in answer.items() if yes}, why


class TheFile(unittest.TestCase):
    def test_it_is_what_githubs_workflows_and_the_imports_say(self):
        with contextlib.redirect_stderr(io.StringIO()) as said, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(forge_checks.main([]), 0, said.getvalue())

    def test_a_job_with_no_answer_is_refused_by_name(self):
        real = forge_checks.workflows()
        for change, words in (
                (lambda new: new["pkgver"]["jobs"].update(more={"runs-on": "ubuntu-latest", "steps": [{"uses": "docker/build-push-action@v6"}]}), "pkgver.yml, job more: the action docker/build-push-action"),
                (lambda new: new["pkgver"]["jobs"]["width"]["steps"].append({"run": "x", "env": {"K": "${{ secrets.K }}"}}), "pkgver.yml, job width: ${{ secrets.K }}"),
                (lambda new: new["pkgver"]["jobs"]["width"].update({"if": "github.actor == 'x'"}), "pkgver.yml, job width: the condition"),
                (lambda new: new["pkgver"].update(on={"pull_request": None}), "pkgver.yml, job width: it runs on every change"),
                (lambda new: new["iso"]["jobs"].pop("build"), "aren't there any more")):
            new = copy.deepcopy(real)
            for data in new.values():
                if True in data:
                    data["on"] = data.pop(True)
            change(new)
            with mock.patch.object(forge_checks, "workflows", lambda new=new: new), self.assertRaises(forge_checks.Unknown) as caught:
                forge_checks.made()
            self.assertIn(words, str(caught.exception))

    def test_what_the_landing_waits_for_by_name_always_runs(self):
        always = {about["name"]: about for about in JOBS.values() if "needs" not in about}
        self.assertEqual(set(always), NAMED)
        for about in always.values():
            self.assertFalse({"if", "strategy", "needs"} & set(about))
        self.assertEqual({str(about.get("needs")) for about in JOBS.values() if about["name"] not in NAMED}, {"which"},
                         "a last job over the others would never start while one of them is left out")

    def test_it_has_no_secret_and_nothing_the_server_refuses(self):
        self.assertEqual(set(re.findall(r"\$\{\{[^}]*\b(?:secrets|vars)\.\w*|docker push|cosign", TEXT)), {"${{ vars.LAB_MACHINES"}, "GitHub's variables aren't there; that one is the server's own")
        self.assertEqual(re.findall(r"(?m)^ *(?:- |[A-Za-z-]+: )[&*][a-z]+$", TEXT), [], "the server refuses a file with YAML anchors")
        self.assertFalse([job for job, about in JOBS.items() if "if" in about])


class Machines(unittest.TestCase):
    """docs/ci-runners.md, "On our own git server": where there are machines, every check runs on one."""

    def test_every_job_asks_for_a_machine_where_there_are_any_and_for_an_ordinary_runner_elsewhere(self):
        for job, about in JOBS.items():
            if job in MACHINES:
                continue        # a machine or nothing: .forgejo/which.py leaves it out where there is none
            ordinary = "lab-ubuntu-amd64" if job != "which" and "container" not in about else "lab-amd64"
            self.assertEqual(about["runs-on"], f"${{{{ vars.LAB_MACHINES == 'true' && 'lab-candidate-amd64' || '{ordinary}' }}}}", job)

    def test_a_job_without_a_container_brings_what_an_empty_machine_has_not_before_it_uses_it(self):
        found = {}
        for job, about in JOBS.items():
            if job == "which" or "container" in about:
                continue
            names = [step["name"] for step in about["steps"]]
            at = names.index("What GitHub's machines bring")
            self.assertEqual(names[at - 1], "Check out", f"{job}: the script is in the checkout")
            self.assertFalse(any("sudo" in step["run"] for step in about["steps"][:at]), f"{job}: a machine has no sudo before that")
            found[job] = about["steps"][at]["run"]
        self.assertEqual(len(found), 13)
        self.assertEqual({job: run for job, run in found.items() if not run.startswith("bash .forgejo/machine/brings.sh")}, {})
        self.assertEqual(found["board-web-web"], "bash .forgejo/machine/brings.sh unzip\n")


class WithoutGitHub(unittest.TestCase):
    """docs/ci-runners.md: a check there needs nothing from GitHub."""

    def test_no_image_comes_from_githubs_registry(self):
        images = {about["container"]["image"] for about in JOBS.values() if "container" in about}
        self.assertFalse([one for one in images if not one.startswith(("docker.io/archlinux/", "python:"))], images)
        for job in ("board-image-test", "mcp-image-test"):          # their Containerfiles start from it by GitHub's name
            steps = [step["run"] for step in JOBS[job]["steps"]]
            tag = next(at for at, run in enumerate(steps) if "docker tag docker.io/archlinux/archlinux:base ghcr.io/archlinux/archlinux:base" in run)
            self.assertLess(tag, next(at for at, run in enumerate(steps) if run.startswith("docker build")), job)

    def test_a_file_from_githubs_releases_is_asked_of_the_store_first(self):
        scripts = {job: step["run"].replace("\\\n", " ") for job, about in JOBS.items() for step in about["steps"] if "github.com/" in step["run"] and "releases/download" in step["run"]}
        scripts |= {str(path.relative_to(REPO)): path.read_text().replace("\\\n", " ") for path in (REPO / ".forgejo/machine/brings.sh", REPO / ".github/scripts/shellcheck.sh")}
        self.assertGreater(len(scripts), 3)
        for where, script in scripts.items():
            for line in script.splitlines():
                if "releases/download" in line:
                    self.assertIn("tools/ci/fetch-pinned.sh", line, where)

    def fetch(self, folder, **env):
        return subprocess.run(["bash", str(REPO / "tools/ci/fetch-pinned.sh"), (folder / "theirs").as_uri(), self.SUM, str(folder / "out")],
                              env={"PATH": os.environ["PATH"], **env}, capture_output=True, text=True)

    SUM = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"        # of "foo"

    def test_the_pinned_fetch_takes_the_stores_file_and_says_when_it_did_not(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = pathlib.Path(temp)
            store = folder / "store/v2/engine/files/blobs"
            store.mkdir(parents=True)
            at = (folder / "store").as_uri()
            (store / f"sha256:{self.SUM}").write_text("foo")
            got = self.fetch(folder, LAB_STORE_URL=at)              # their server has nothing: it isn't asked
            self.assertEqual((got.returncode, (folder / "out").read_text()), (0, "foo"), got.stderr)
            self.assertIn("from the lab's store", got.stdout)
            (folder / "theirs").write_text("foo")
            for wrong in ("bar", None):                             # another file than the pin says, or none
                (store / f"sha256:{self.SUM}").write_text(wrong) if wrong else (store / f"sha256:{self.SUM}").unlink()
                got = self.fetch(folder, LAB_STORE_URL=at)
                self.assertEqual((got.returncode, (folder / "out").read_text()), (0, "foo"), got.stderr)
                self.assertIn("the lab's store hasn't got theirs: it comes from file://", got.stdout)
            self.assertNotIn("store", self.fetch(folder).stdout, "where there is no store, none is spoken of")


class Chosen(unittest.TestCase):
    def test_what_a_change_starts(self):
        self.assertEqual(runs("docs/lab.md")[0], ALWAYS | {"docs-docs", "docs-commands"})
        self.assertEqual(runs("docs/images/x.png")[0], ALWAYS)
        self.assertIn("package-checks-bromigos-server", runs("server/bromigos-server")[0])
        self.assertNotIn("package-checks-bromigos-widgets", runs("server/bromigos-server")[0])
        self.assertIn("ghosts-tests-builder-scopes", runs("lib/bromigos_area.py")[0])
        self.assertFalse(MACHINES & runs("lib/bromigos_mcp.py")[0], "the server's code is tested in its image after it has landed")
        self.assertIn("mcp-image-test", runs("packaging/containers/bromigos-mcp/test.sh")[0])

    def test_the_tests_that_read_every_workflow_run_when_one_changes(self):
        for file in ("mcp-image.yml", "release.yml", "main-watch.yml"):          # none of them has a job here
            self.assertLessEqual(READ_ALL, runs(f".github/workflows/{file}")[0], file)

    def test_everything_runs_when_it_cannot_tell(self):
        every = set(JOBS) - {which.FIRST}
        for got, words in ((runs("docs/lab.md", "a/new/folder.x"), "no check says it tests a/new/folder.x"), (runs(which.SELF), which.SELF),
                           (runs(which.CHECKS, before=TEXT.replace("builder/**", "builders/**")), "how the checks are chosen"),
                           (runs(which.CHECKS, before=TEXT.replace('"docs/images/**", ', "")), "how the checks are chosen"),
                           (runs(which.CHECKS, before=None), "how the checks are chosen"), (runs("docs/lab.md", before="jobs: none"), "has no jobs"),
                           (runs("docs/lab.md", after=TEXT.replace('["docs/**"', '["docs/[ab]*"', 1), before=TEXT) if '["docs/**"' in TEXT else (every, "all"), "all")):
            self.assertEqual(got[0], every, got[1])
            self.assertIn(words, got[1])
        answer, why = which.choose(None, None, TEXT)
        self.assertTrue(all(answer.values()), why)

    def test_a_job_runs_when_its_own_text_changed_and_no_other_does(self):
        before = TEXT.replace("tools/ci/check_koji_pins.py\n", "tools/ci/check_koji_pins.py --old\n")
        self.assertNotEqual(before, TEXT)
        self.assertEqual(runs(which.CHECKS, ".github/workflows/koji-pins.yml", before=before)[0], ALWAYS | {"koji-pins"} | READ_ALL)

    def test_the_patterns(self):
        for glob, path, hit in (("lib/**", "lib/a/b.py", True), ("lib/*.py", "lib/a/b.py", False), ("**/x.md", "x.md", True), ("**/x.md", "a/b/x.md", True), ("a.b", "axb", False), ("packaging/*/PKGBUILD", "packaging/a/PKGBUILD", True)):
            self.assertEqual(which.chosen([glob], path), hit, (glob, path))
        self.assertFalse(which.chosen(["lib/**", "!lib/x.py"], "lib/x.py"))
        for glob in ("a?", "[ab]", "a+"):
            with self.assertRaises(which.Unreadable):
                which.pattern(glob)


class ALostMachine(unittest.TestCase):
    """The queue that lands changes closes one whose checks failed twice. A machine that died under a check says nothing about the
    change, so each job says that it began and that it ended: failed, and never ended, is no result, and is tested again."""

    def say(self, step, ref="refs/heads/candidate/pr-1", answers=0):
        """What the step writes on the commit: (the context, the state), or None."""
        with tempfile.TemporaryDirectory() as tmp:
            curl = pathlib.Path(tmp, "curl")
            curl.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {tmp}/said\nexit {answers}\n')
            curl.chmod(0o755)
            env = {**step["env"], "TOKEN": "t", "SAY_MARK": FILE["env"]["SAY_MARK"], "PATH": f"{tmp}:{os.environ['PATH']}", "GITHUB_REF": ref,
                   "GITHUB_REPOSITORY": "a/b", "GITHUB_SHA": "c" * 40, "FORGE_INTERNAL_URL": "http://forge"}
            ran = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]], env=env, capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, "a job never fails for want of its mark")
            said = pathlib.Path(tmp, "said")
            if not said.exists():
                return None
            lines = said.read_text().splitlines()
            self.assertEqual(lines[-1], f"http://forge/api/v1/repos/a/b/statuses/{'c' * 40}")
            body = json.loads(lines[lines.index("-d") + 1])
            return body["context"], body["state"]

    def result(self, failed, *steps):
        """As the queue reads it: every failed job began and none of them reached its end."""
        marks = dict(self.say(step) for step in steps)
        return "tested again" if all(marks.get("reached-end / " + name.removesuffix(" (push)")) == "pending" for name in failed) else "a failure"

    def test_every_job_says_it_first_and_last_under_the_name_our_server_shows(self):
        for job, about in JOBS.items():
            first, last = about["steps"][0], about["steps"][-1]
            name = f"reached-end / Lab checks / {about['name']}" + (" (lab)" if "strategy" in about else "")
            self.assertEqual((self.say(first), self.say(last)), ((name, "pending"), (name, "success")), job)
            self.assertEqual((first.get("if"), last["if"], first["working-directory"], last["working-directory"]), (None, "always()", "/", "/"), job)

    def test_a_machine_that_dies_twice_is_no_failure_and_a_red_check_always_is(self):
        for job in ("which", "docs-docs", "homelab-tests-databases"):
            began, *_, ended = JOBS[job]["steps"]
            name = f"Lab checks / {JOBS[job]['name']}" + (" (lab)" if "strategy" in JOBS[job] else "") + " (push)"
            for _ in range(2):
                self.assertEqual(self.result([name], began), "tested again")
            self.assertEqual(self.result([name], began, ended), "a failure", "it ran to its end and failed")
            other = JOBS["media"]["steps"]
            self.assertEqual(self.result([name, "Lab checks / Media list is whole (push)"], began, other[0], other[-1]), "a failure", "one real failure is enough")
            self.assertEqual(self.result([name]), "a failure", "no mark at all")

    def test_only_a_commit_that_lands_is_marked_and_a_mark_that_fails_is_no_failure(self):
        began = JOBS["which"]["steps"][0]
        self.assertIsNone(self.say(began, "refs/heads/builder/x"))
        self.assertIsNotNone(self.say(began, answers=22))


class ComparedWith(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.mkdir(f"{folder.name}/repository")
        os.chdir(f"{folder.name}/repository")
        self.git("init", "-q", "-b", "main")
        self.main = self.commit("one")
        self.git("update-ref", "refs/lab/main", self.main)

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, name, text="new"):
        pathlib.Path(name).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(name).write_text(text)
        self.git("add", ".")
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def test_a_commit_that_lands_with_where_it_left_main(self):
        candidate = "refs/heads/candidate/pr-2"
        self.assertIsNone(which.base(candidate), "it is on main already")
        self.commit("two")
        self.assertEqual(which.base(candidate), self.main)
        self.git("update-ref", "-d", "refs/lab/main")
        self.assertIsNone(which.base(candidate), "main can't be seen")

    def test_changes_that_land_together_get_the_checks_of_all_of_them(self):
        """Three candidates that stand on each other. The last one alone is looked at, and all three land on its green."""
        self.commit(which.CHECKS, TEXT)
        self.git("update-ref", "refs/lab/main", self.git("rev-parse", "HEAD"))
        for number, file in enumerate(("docs/diagrams/a.mmd", "lib/bromigos_area.py", "manual/src/a.md"), 1):
            self.git("update-ref", f"refs/lab/candidate/pr-{number}", self.commit(file))
        run, _ = self.said("candidate/pr-3", "true")
        self.assertLessEqual({"diagrams", "ghosts-tests-builder-scopes", "manual"}, run)
        self.assertNotIn("jetson-build", run, "and no more than that: it isn't everything")

    def said(self, branch, machines=""):
        """(the jobs that run, everything the first job gives to its next step)."""
        with mock.patch.dict(os.environ, {"GITHUB_REF": f"refs/heads/{branch}", "GITHUB_OUTPUT": "../said", "LAB_MACHINES": machines}), contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(which.main([]), 0)
        out = pathlib.Path("../said")
        said = dict(line.split("=", 1) for line in out.read_text().splitlines())
        out.unlink()
        return {job for job, where in said.items() if where == '["lab"]'}, {**said, "log": log.getvalue()}

    def test_what_needs_a_machine_never_waits_for_one_that_is_not_there(self):
        """It is named on the commit as what GitHub tests after the landing, and isn't counted with what the change doesn't need."""
        self.assertEqual(len(MACHINES), 7)
        self.commit(which.CHECKS, TEXT)
        self.git("update-ref", "refs/lab/main", self.git("rev-parse", "HEAD"))
        self.commit("lib/bromigos_site_connect.py")
        name = "Website sign-in in a real browser"
        for branch, machines, where in (("candidate/pr-1", "", "at GitHub"), ("builder/x", "", "at GitHub"), ("builder/x", "true", "as it lands"), ("candidate/pr-1", "true", None)):
            with self.subTest(branch=branch, machines=machines):
                run, said = self.said(branch, machines)
                self.assertEqual(run & MACHINES, set() if where else {"ghosts-tests-site-browser"})
                self.assertIn("ghosts-tests-unit", run)
                self.assertEqual(said["later"], name if where else "")
                self.assertEqual(int(said["left"]), len(JOBS) - 1 - len(run) - bool(where), "and none is lost between the two")
                told = self.told(said)
                self.assertIn((f"left out / {said['left']} checks", "Nothing they test changed. The run says which."), told)
                self.assertEqual([one for one in told if name in one[0]], [(f"not tested here, {where} / {name}", "It needs a machine of its own. " + (
                    "GitHub tests it once this has landed." if where == "at GitHub" else "The commit that lands is tested with it."))] if where else [])

    def test_all_seven_are_named(self):
        self.commit(which.CHECKS, TEXT)
        self.git("update-ref", "refs/lab/main", self.git("rev-parse", "HEAD"))
        self.commit("a/new/folder.x")
        run, said = self.said("candidate/pr-1")
        self.assertEqual((run, said["left"]), (set(JOBS) - {which.FIRST} - MACHINES, "0"))
        self.assertEqual({context for context, _ in self.told(said)}, {f"not tested here, at GitHub / {JOBS[job]['name']}" for job in MACHINES})

    def told(self, said):
        """What the first job's last step writes on the commit: [(name, words)]."""
        step = next(step for step in JOBS[which.FIRST]["steps"] if step["name"] == "Say on the commit what doesn't run here")
        folder = pathlib.Path(tempfile.mkdtemp(dir="."))
        curl = folder / "curl"
        curl.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -d ] && printf "%s\\n" "$2" >> "$SAID"; shift; done\n')
        curl.chmod(0o755)
        env = {"PATH": f"{folder.resolve()}:{os.environ['PATH']}", "SAID": str(folder / "said"), "TOKEN": "x", "REPO": "o/r", "SHA": "0" * 40, "RUN": "r", "FORGE_INTERNAL_URL": "http://forge",
               "LEFT": said["left"], "LATER": said["later"], "WHERE": said["where"]}
        subprocess.run(["bash", "-euo", "pipefail", "-c", step["run"]], env=env, check=True)
        lines = [json.loads(line) for line in (folder / "said").read_text().splitlines()] if (folder / "said").exists() else []
        self.assertEqual({line["state"] for line in lines} - {"success"}, set())
        return [(line["context"], line["description"]) for line in lines]

    def test_a_branch_being_worked_on_with_where_it_left_main(self):
        self.commit("two")
        self.commit("three")
        self.assertEqual(which.base("refs/heads/builder/x"), self.main)
        self.git("update-ref", "-d", "refs/lab/main")
        self.assertIsNone(which.base("refs/heads/builder/x"))


class WhatAMachineLoaded(unittest.TestCase):
    def test_every_file_a_program_opens_is_written_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            work, out = pathlib.Path(tmp, "work"), pathlib.Path(tmp, "out")
            for name, text in (("lib/one.py", "import two\n"), ("lib/two.py", "open('data.toml').read()\n"), ("data.toml", "x"), ("lib/three.py", "")):
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            out.mkdir()
            start = f"import sys; sys.path[:0] = [{str(REPO / '.forgejo/machine')!r}, {str(work / 'lib')!r}]; import loaded; loaded.watch({str(out)!r}, ({str(work) + '/'!r},)); import one; open('written', 'w').close()"
            for again in range(2):         # the second time from its compiled files
                subprocess.run([sys.executable, "-c", start], cwd=work, check=True, env={k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"})
                paths = {line for one in out.iterdir() for line in one.read_text().splitlines()}
                blobs = {name: [name] for name in ("lib/one.py", "lib/two.py", "data.toml", "lib/three.py")}
                self.assertEqual({n for same in loaded.names(paths, blobs, str(work) + "/").values() for n in same}, {"lib/one.py", "lib/two.py", "data.toml"}, again)
                for one in out.iterdir():
                    one.unlink()

    def test_one_that_was_installed_elsewhere_is_known_by_its_content(self):
        with tempfile.NamedTemporaryFile() as there:
            there.write(b"text")
            there.flush()
            blob = subprocess.run(["git", "hash-object", there.name], capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(loaded.names([there.name, "/not/there"], {blob: ["lib/a.py"]}), {there.name: ["lib/a.py"]})

    def test_a_file_that_is_not_on_the_list_fails_the_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "1").write_text(loaded.WORK + "lib/bromigos_area.py\n" + loaded.WORK + "lib/bromigos_builders.py\n")
            with mock.patch.multiple(loaded, SEEN=tmp, SOURCE=str(REPO)), contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(loaded.check(["lib/bromigos_area.py", "lib/bromigos_builders.py"]), 0)
                self.assertEqual(loaded.check(["lib/bromigos_area.py"]), 1)
                self.assertIn("::error::this job opens lib/bromigos_builders.py", said.getvalue())
                pathlib.Path(tmp, "1").write_text("")
                self.assertEqual(loaded.check(["lib/bromigos_area.py"]), 1, "seeing nothing is no pass")

    def test_every_job_in_a_system_of_its_own_ends_with_that_check(self):
        for job in MACHINES - {"board-image-test", "mcp-image-test"}:
            last = JOBS[job]["steps"][-2]         # after it only the mark that the job reached its end
            self.assertIn("loaded.py check", last["run"], job)
            self.assertNotIn("if", last)
            self.assertEqual(json.loads(last["env"]["PATHS"]), which.listed(which.jobs(TEXT)[1][job], which.FOR), job)


if __name__ == "__main__":
    unittest.main()
