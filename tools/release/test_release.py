"""Tests for the release tool (python3 -m unittest discover -s tools/release): versions, the
files a release writes, the GitHub Release text, the privacy rules and the checksums.
Everything runs on throwaway git repositories; nothing reaches a network."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import release  # noqa: E402


# Temp folders made outside a test (module helpers), removed when the module's tests end
# (tools/ci/tmpguard.py: a test run leaves nothing in the temp folder).
_TMPDIRS_KEPT: list = []


def _tmpdir_kept(*args, **kwargs):
    path = tempfile.mkdtemp(*args, **kwargs)
    _TMPDIRS_KEPT.append(path)
    return path


def tearDownModule():  # noqa: N802 (unittest's name)
    while _TMPDIRS_KEPT:
        shutil.rmtree(_TMPDIRS_KEPT.pop(), ignore_errors=True)

ENV = {"GIT_AUTHOR_NAME": "Jane Q. Hacker", "GIT_AUTHOR_EMAIL": "jane@example.org",
       "GIT_COMMITTER_NAME": "Jane Q. Hacker", "GIT_COMMITTER_EMAIL": "jane@example.org"}


def sh(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True,
                          env={**os.environ, **ENV}).stdout.strip()


def repo_with(tags_at):
    d = _tmpdir_kept()
    sh(d, "init", "-q", "-b", "main")
    for i, tag in enumerate(tags_at):
        sh(d, "commit", "-q", "--allow-empty", "-m", f"core: change {i}")
        if tag:
            sh(d, "tag", "-a", tag, "-m", tag)
    return d


PLAN = {"version": "0.1.2", "tag": "v0.1.2-rc1", "kind": "rc", "rc": 1, "since": "v0.1.1", "date": "2026-10-09",
        "bromigos": {"base": "a" * 40, "since": "v0.1.1"}, "vector": {"base": "b" * 40, "since": "v0.1.1"}}
NOTES = {"drafted_by": "test", "bromigos_commits": 3, "vector_commits": 1, "private_patterns": True,
         "bromigos": {"summary": "Better themes.", "before_you_update": [], "new": ["A new thing."],
                      "improved": [], "fixed": ["A fix."], "known_issues": []},
         "vector": {"summary": "VECTOR listens.", "before_you_update": ["Log out once."], "new": [],
                    "improved": ["VECTOR answers faster."], "fixed": [], "known_issues": []},
         "bromigos_changelog": "### Desktop\n\n- desktop: x ([abcdef1](u))",
         "vector_changelog": "### Added\n\n- Y ([abcdef2](u))"}


class Versions(unittest.TestCase):
    def test_bumps_and_rc_numbers(self):
        d = repo_with(["v0.1.0", "v0.1.1", None])
        with mock.patch.object(release, "ROOT", d):
            p = release.plan_release("patch", "stable", None)
            self.assertEqual((p["version"], p["tag"], p["since"]), ("0.1.2", "v0.1.2", "v0.1.1"))
            self.assertEqual(release.plan_release("minor", "stable", None)["tag"], "v0.2.0")
            self.assertEqual(release.plan_release("major", "rc", None)["tag"], "v1.0.0-rc1")
            sh(d, "tag", "v0.1.2-rc1")
            sh(d, "commit", "-q", "--allow-empty", "-m", "desktop: more")
            sh(d, "tag", "v0.1.2-rc2")
            # rcs don't move the base: the next patch is still 0.1.2, its third candidate
            self.assertEqual(release.plan_release("patch", "rc", None)["tag"], "v0.1.2-rc3")
            self.assertEqual(release.plan_release("patch", "stable", None)["since"], "v0.1.1")
            with self.assertRaises(SystemExit):
                release.plan_release("0.1.1", "stable", None)        # not newer
            sh(d, "tag", "v0.1.2")
            with self.assertRaises(SystemExit):
                release.plan_release("0.1.2", "rc", None)            # released already

    def test_vector_tags_count(self):
        b, v = repo_with(["v0.1.1"]), repo_with(["v0.1.1", None])
        sh(v, "tag", "v0.1.2-rc1")
        with mock.patch.object(release, "ROOT", b):
            p = release.plan_release("patch", "rc", v)
        self.assertEqual(p["tag"], "v0.1.2-rc2")
        self.assertEqual(p["vector"]["since"], "v0.1.1")


class Files(unittest.TestCase):
    def test_notes_section(self):
        s = release.notes_section(PLAN, NOTES)
        self.assertTrue(s.startswith("## 0.1.2\n<!-- release: 0.1.2-rc1 -->\n"))
        self.assertIn("Release candidate 0.1.2-rc1", s)
        self.assertIn("### Before you update\n\n- VECTOR: Log out once.", s)
        self.assertIn("### New\n\n- A new thing.", s)
        self.assertNotIn("\n### Improved", s)          # bromigOS has none; VECTOR's are its own
        self.assertIn("### VECTOR\n\nVECTOR listens.\n\n#### Improved\n\n- VECTOR answers faster.", s)
        self.assertIn("### Known issues\n\nNone known.", s)

    def test_a_known_issue_stays_until_somebody_takes_it_off_the_page(self):
        """v0.1.10-rc4: the model left out rc3's warning, and the page said "None known."."""
        d = self.enterContext(tempfile.TemporaryDirectory())
        os.makedirs(f"{d}/manual/src")
        notes = json.loads(json.dumps(NOTES))
        notes["bromigos"]["known_issues"] = ["In a sandbox, prompts are no\n  security boundary.", "Some tools refuse the ISO."]
        old = release.notes_section({**PLAN, "version": "0.1.1", "tag": "v0.1.1"}, {**notes, "bromigos": {**notes["bromigos"], "known_issues": ["Solved long ago."]}})
        page = release.upsert("# What's new\n\n" + release.MARKER + "\n", "0.1.1", old)
        page = release.upsert(page, "0.1.2", release.notes_section(PLAN, notes))

        def standing(text):
            with open(f"{d}/manual/src/whats-new.md", "w") as f:
                f.write(text)
            return release.standing_issues(d)
        stands = ["In a sandbox, prompts are no security boundary.", "Some tools refuse the ISO."]
        self.assertEqual(standing(page), stands, "the newest release's, not an older one's")
        self.assertEqual(standing(page.replace("- Some tools refuse the ISO.\n", "")), stands[:1])
        self.assertEqual(standing(release.upsert(page, "0.1.2", release.notes_section(PLAN, NOTES))), [])
        self.assertEqual(standing("# What's new\n"), [])

        # the whole step, with a model that leaves it out, and one that says it again
        standing(page)
        plan, out = f"{d}/plan.json", f"{d}/notes.json"
        with open(plan, "w") as f:
            json.dump(PLAN, f)
        for said, want in (([], stands), ([stands[0], "A new one."], [*stands, "A new one."])):
            model = {**NOTES["bromigos"], "known_issues": said}
            with mock.patch.multiple(release, ROOT=d, commits=lambda *a: [], known_issues=lambda *a: [], changelog=lambda *a: "", draft=lambda *a: json.loads(json.dumps(model))), \
                    mock.patch.object(release.guard, "rules", lambda *a: []), mock.patch.dict(os.environ, {"LITELLM_API_KEY": "x", "LITELLM_BASE_URL": "http://x.invalid"}):
                release.notes_cmd(SimpleNamespace(plan=plan, vector=None, fallback=False, out=out))
            with open(out) as f:
                self.assertEqual(json.load(f)["bromigos"]["known_issues"], want)

    def test_upsert_inserts_then_replaces(self):
        page = "# What's new\n\nIntro.\n\n" + release.MARKER + "\n"
        one = release.upsert(page, "0.1.2", "## 0.1.2\n<!-- release: 0.1.2-rc1 -->\n\nFIRSTBODY\n")
        two = release.upsert(one, "0.1.3", "## 0.1.3\n<!-- release: 0.1.3 -->\n\nnewer\n")
        self.assertLess(two.index("## 0.1.3"), two.index("## 0.1.2"))
        again = release.upsert(two, "0.1.2", "## 0.1.2\n<!-- release: 0.1.2-rc2 -->\n\nsecond\n")
        self.assertNotIn("FIRSTBODY", again)
        self.assertIn("second", again)
        self.assertEqual(again.count("## 0.1.2"), 1)
        self.assertTrue(again.index("## 0.1.3") < again.index("## 0.1.2"))
        # changelog headings: [version] - date
        cl = release.upsert("# Changelog\n\n" + release.MARKER + "\n\n## [0.1.1] - x\n\nold\n", "0.1.2",
                            release.changelog_section(PLAN, NOTES))
        self.assertLess(cl.index("## [0.1.2] - 2026-10-09"), cl.index("## [0.1.1]"))
        self.assertIn("#### Added", cl)

    def test_cargo_version(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        os.makedirs(f"{d}/core/crates/a")
        os.makedirs(f"{d}/core/crates/b")
        open(f"{d}/core/Cargo.toml", "w").write(
            '[workspace]\nmembers = []\n\n[workspace.package]\nversion = "0.1.0"\nedition = "2024"\n\n'
            '[workspace.dependencies]\nfoo = { version = "0.1.0" }\n')
        for n in "ab":
            open(f"{d}/core/crates/{n}/Cargo.toml", "w").write(
                f'[package]\nname = "crate-{n}"\nversion.workspace = true\n')
        open(f"{d}/core/Cargo.lock", "w").write(
            '# lock\nversion = 4\n\n[[package]]\nname = "crate-a"\nversion = "0.1.0"\n\n'
            '[[package]]\nname = "crate-b"\nversion = "0.1.0"\ndependencies = [\n "foo",\n]\n\n'
            '[[package]]\nname = "foo"\nversion = "0.1.0"\nsource = "registry+https://x"\n')
        release.bump_cargo(d, "0.1.2")
        toml, lock = open(f"{d}/core/Cargo.toml").read(), open(f"{d}/core/Cargo.lock").read()
        self.assertIn('[workspace.package]\nversion = "0.1.2"', toml)
        self.assertIn('foo = { version = "0.1.0" }', toml)
        self.assertEqual(lock.count('version = "0.1.2"'), 2)
        self.assertIn('name = "foo"\nversion = "0.1.0"', lock, "a dependency of the same version stays")

    def test_real_cargo_files_have_what_the_bump_needs(self):
        root = release.ROOT
        if not os.path.isfile(os.path.join(root, "core/Cargo.lock")):
            self.skipTest("no checkout")
        t = open(os.path.join(root, "core/Cargo.toml")).read()
        self.assertRegex(t, r'(?ms)^\[workspace\.package\]\n.*?^version = "\d+\.\d+\.\d+"')


class Bodies(unittest.TestCase):
    def setUp(self):
        self.d = repo_with([])
        os.makedirs(f"{self.d}/manual/src")
        page = "# What's new\n\n" + release.MARKER + "\n"
        page = release.upsert(page, "0.1.2", release.notes_section(PLAN, NOTES))
        open(f"{self.d}/manual/src/whats-new.md", "w").write(page)
        sh(self.d, "add", ".")
        sh(self.d, "commit", "-q", "-m", "release: v0.1.2-rc1")
        sh(self.d, "tag", "v0.1.2-rc1")

    def body(self, **kw):
        a = SimpleNamespace(tag="v0.1.2-rc1", ref=None, promoted_from=None, **{"for": "bromigos"})
        for k, v in kw.items():
            setattr(a, k, v)
        out = io.StringIO()
        with mock.patch.object(release, "ROOT", self.d), redirect_stdout(out):
            release.body_cmd(a)
        return out.getvalue()

    def test_release_body(self):
        b = self.body()
        self.assertTrue(b.startswith("*9 October 2026"))
        self.assertNotIn("<!--", b)
        self.assertIn("`bromigos update --channel rc`", b)
        self.assertIn("SHA256SUMS", b)
        self.assertIn("/blob/v0.1.2-rc1/manual/src/whats-new.md", b)

    def test_manual_links_are_absolute(self):
        sec = ("See [Fleet setup](fleet.md). [Choose a card](hardware.md#choose-what-each-card-is-for), "
               "[elsewhere](https://example.org/a.md) and [a file](docs/iso.md) stay.")
        self.assertEqual(release.absolute_links(sec),
                         f"See [Fleet setup]({release.MANUAL}/fleet.html). "
                         f"[Choose a card]({release.MANUAL}/hardware.html#choose-what-each-card-is-for), "
                         "[elsewhere](https://example.org/a.md) and [a file](docs/iso.md) stay.")
        # the body is built from the section with them made absolute
        with mock.patch.object(release, "absolute_links", wraps=release.absolute_links) as made:
            self.body()
        made.assert_called_once()

    def test_promoted_and_vector(self):
        b = self.body(tag="v0.1.2", ref="v0.1.2-rc1", promoted_from="v0.1.2-rc1")
        self.assertIn("v0.1.2 is v0.1.2-rc1, promoted to the stable channel unchanged", b)
        self.assertIn("on the stable channel.", b)
        v = self.body(**{"for": "vector"})
        self.assertTrue(v.startswith("VECTOR listens.\n\n### Improved"), v)
        self.assertIn("part of [bromigOS 0.1.2-rc1]", v)


class Privacy(unittest.TestCase):
    def test_rules(self):
        d = repo_with(["v0.1.1", None])
        rs = guard.rules([d])
        bad = lambda t: guard.scan("notes", t, rs)  # noqa: E731
        self.assertEqual(bad("The theme switcher shows previews."), [])
        # the shapes each rule stops (fixtures, not anyone's real names)
        for t in ["Runs on 192.168.1.20 now.",  # privacy: allow (a shape the rule must stop)
                  "Talks to nas.example.lan.",  # privacy: allow (a shape the rule must stop)
                  "Thanks to Jane for this.",
                  "Mail jane@example.org.", "Like Omarchy does.",
                  "From api.tools.svc:4000.",
                  "Token sk-abcdefghijklmnopqrstuvwxyz123456."]:  # privacy: allow (a shape the rule must stop)
            self.assertTrue(bad(t), t)
        self.assertEqual([x[2] for x in bad("Hacker news")], ["a commit author's name"])

    def test_a_products_own_name_is_no_person(self):
        """ghost's first public commit is by "Ghost Shift": its package's pull request has to say ghost."""
        d = tempfile.mkdtemp(prefix="release-authors-")
        self.addCleanup(shutil.rmtree, d)
        env = {**os.environ, "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}
        subprocess.run(["git", "init", "-q", d], check=True)
        for name in ("Ghost Shift", "Jane Hacker"):
            subprocess.run(["git", "-C", d, "commit", "-q", "--allow-empty", "-m", "x", f"--author={name} <a@users.noreply.github.com>"], check=True, env=env)
        rs = guard.rules([d])
        self.assertEqual(guard.scan("notes", "Moves bromigos-ghost to ghost 0.1.31, Ghost Shift's harness.", rs), [])
        self.assertEqual([x[2] for x in guard.scan("notes", "Thanks to Jane.", rs)], ["a commit author's name"])

    def test_documentation_ranges_pass(self):
        """Fixtures use RFC 5737 / RFC 3849 / RFC 7042 ranges; the rules let them through."""
        rs = guard.rules([])
        for t in ["Joins 192.0.2.41/24 via 198.51.100.1 and 203.0.113.2.", "Has 2001:db8::1/64.",
                  "Pairs 00:00:5E:00:53:10 and 00:00:5e:00:53:4f."]:
            self.assertEqual(guard.scan("notes", t, rs), [], t)
        for t in ["Pairs AC:80:0A:00:00:01.", "Pairs 00:00:5E:00:54:10."]:  # privacy: allow (MACs the rule must stop)
            self.assertTrue(guard.scan("notes", t, rs), t)

    def test_redact_keeps_the_commit_link(self):
        rs = guard.rules([])
        out = guard.redact("- docs: as omarchy does ([abc1234](https://x/commit/abc))\n- fine\n", rs)
        self.assertEqual(out, "- (withheld by the privacy check) ([abc1234](https://x/commit/abc))\n- fine\n")

    def test_draft_retries_past_a_leak(self):
        good = json.dumps({"summary": "S.", "before_you_update": [], "new": ["Fine."], "improved": [],
                           "fixed": [], "known_issues": []})
        leak = good.replace("Fine.", "Runs on 10.1.2.3.")  # privacy: allow (the leak the draft must retry past)
        answers = iter([leak, good])
        with mock.patch.object(release, "chat", lambda m: next(answers)):
            n = release.draft("bromigOS", PLAN, [], {}, [], guard.rules([]), "bromigOS")
        self.assertEqual(n["new"], ["Fine."])

    def test_model_input_is_redacted(self):
        with self.internal_project("Quillmoor"):
            self.assertEqual(release.private("on 10.0.0.7 via Quillmoor", guard.rules([])),  # privacy: allow (the address redaction must hide)
                             "on <private> via <private>")

    @staticmethod
    def internal_project(name):
        """A made-up internal project's name, known to the guard by its salted hash as the real
        ones are (tools/privacy/private_words.py)."""
        return mock.patch.dict(guard.private_words.HASHED,
                               {guard.private_words.digest(name.lower()): "an internal project's name"})

    def test_an_internal_project_is_stopped(self):
        with self.internal_project("Quillmoor"):
            rs = guard.rules([])
            self.assertTrue(guard.scan("notes", "Quillmoor's dashboards.", rs))
            self.assertTrue(guard.scan("notes", "the quillmoor-live service", rs))
        self.assertEqual(guard.scan("notes", "Quillmoor's dashboards.", guard.rules([])), [])


class Checksums(unittest.TestCase):
    def db(self, entries):
        d = self.enterContext(tempfile.TemporaryDirectory())
        p = f"{d}/bromigos.db.tar.gz"
        with tarfile.open(p, "w:gz") as t:
            for name, ver, sha in entries:
                desc = (f"%FILENAME%\n{name}-{ver}-1-any.pkg.tar.zst\n\n%NAME%\n{name}\n\n%VERSION%\n{ver}-1\n\n"
                        f"%SHA256SUM%\n{sha}\n\n").encode()
                info = tarfile.TarInfo(f"{name}-{ver}-1/desc")
                info.size = len(desc)
                t.addfile(info, io.BytesIO(desc))
        return p

    def run_cmd(self, db, **kw):
        a = SimpleNamespace(db=db, expect_version=kw.get("v"), expect=kw.get("e"))
        out = io.StringIO()
        with redirect_stdout(out):
            release.checksums_cmd(a)
        return out.getvalue()

    def test_sums_and_expectations(self):
        db = self.db([("bromigos-core", "0.1.2.r5.gabc", "a" * 64), ("herdr", "1.0", "b" * 64)])
        self.assertEqual(self.run_cmd(db), f"{'a' * 64}  bromigos-core-0.1.2.r5.gabc-1-any.pkg.tar.zst\n"
                                           f"{'b' * 64}  herdr-1.0-1-any.pkg.tar.zst\n")
        self.run_cmd(db, v="0.1.2", e=["bromigos-core"])
        with self.assertRaises(SystemExit):
            self.run_cmd(db, v="0.1.3", e=["bromigos-core"])        # not this release's yet
        with self.assertRaises(SystemExit):
            self.run_cmd(db, v="0.1.2", e=["bromigos-vector"])      # missing


class Cliff(unittest.TestCase):
    """git-cliff's grouping, when it's installed (CI installs it)."""

    def test_groups(self):
        if subprocess.run(["sh", "-c", "command -v git-cliff"], capture_output=True).returncode:
            self.skipTest("git-cliff isn't installed")
        d = repo_with(["v0.1.1"])
        for m in ["desktop: a menu", "live, homelab: decks", "desktop/tests: more", "Added: a voice",
                  "Fixed: the dial", "docs: words", "release: v0.1.2 (the notes)", "iso: grub"]:
            sh(d, "commit", "-q", "--allow-empty", "-m", m)
        out = release.cliff(d, "--tag", "v0.1.2", "v0.1.1..HEAD", url="https://x")
        groups = re.findall(r"(?m)^### (.+)$", out)
        self.assertEqual(groups, ["Added", "Fixed", "Desktop", "Live layer", "Boot and the ISO",
                                  "Tests and tools", "Docs"])
        self.assertIn("- desktop: a menu ([", out)
        self.assertIn("- A voice ([", out)
        self.assertNotIn("release:", out)



# The packages run that stopped v0.1.7-rc1 (2026-11-30), as `gh run view --log-failed` prints it.
FAILED_LOG = """Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:22:42.4001421Z ==> Making package: bromigos-widgets 0.1.7.r95.gf6649eb-1 (Mon)
Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:23:10.7192107Z FAIL: test_add_list_configure_status_remove (test_account.CommandLine.test_add_list_configure_status_remove)
Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:23:10.7193107Z Traceback (most recent call last):
Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:23:10.7194107Z AssertionError: {'signed_in': False, 'expired': False} != {'signed_in': False}
Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:23:10.7204963Z FAILED (failures=1)
Build, sign and publish\tBuild, sign and publish\t2026-11-30T19:23:10.7719711Z ==> ERROR: A failure occurred in check().
"""


class Refusals(unittest.TestCase):
    """A release the guard refuses says why without opening a log, and a wait says on what."""

    def test_the_failing_test_and_package_are_named(self):
        tests, assertion, error, package = release.failures_in(FAILED_LOG)
        self.assertEqual(tests, ["test_add_list_configure_status_remove (test_account.CommandLine.test_add_list_configure_status_remove)"])
        self.assertEqual(assertion, "AssertionError: {'signed_in': False, 'expired': False} != {'signed_in': False}")
        self.assertEqual((error, package), ("A failure occurred in check()", "bromigos-widgets"))

    def test_other_test_runners_and_a_bare_error(self):
        self.assertEqual(release.failures_in("test session::tests::rolls ... FAILED\n")[0], ["session::tests::rolls"])
        self.assertEqual(release.failures_in("FAILED tests/test_x.py::test_y - assert 1 == 2\n")[0], ["tests/test_x.py::test_y"])
        self.assertEqual(release.failures_in("2026-11-30T19:32:51Z ##[error]Process completed with exit code 2.\n")[2], "Process completed with exit code 2.")
        self.assertEqual(release.failures_in(""), ([], "", "", ""))

    def test_the_refusal_lands_in_the_summary(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "summary.md")
            with unittest.mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": path}):
                release.summarise("Not released: x's CI failed on abc1234", ["packages: job `Build`: `test_y`"])
            with open(path) as f:
                self.assertEqual(f.read(), "### Not released: x's CI failed on abc1234\n\n- packages: job `Build`: `test_y`\n\n")

    def test_a_wait_names_the_run_its_age_and_link(self):
        run = {"name": "packages", "status": "in_progress", "run_started_at": "2026-11-30T18:55:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}
        now = release.datetime.datetime(2026, 11, 30, 19, 22, tzinfo=release.datetime.timezone.utc).timestamp()
        self.assertEqual(release.waiting_line("c3552b3e", [run], now),
                         "release: waiting on c3552b3 for packages (in_progress, 27 min: https://github.com/o/r/actions/runs/1)")

RED_JOBS = [{"name": "No CI image from Docker Hub", "conclusion": "success"},
            {"name": "Every CI image pulls on GitHub's runners", "conclusion": "failure"}]
PASSED = [{"name": "No CI image from Docker Hub", "conclusion": "success"},
          {"name": "Every CI image pulls on GitHub's runners", "conclusion": "success"}]


class ClearingRun(unittest.TestCase):
    """A red push run on main is cleared only by a later scheduled run of a workflow that opted in,
    on that commit or one after it, in which every job that failed succeeded, one job to a name
    (2026-12-21: image pulls' rate-limited push run of 12-16, behind a day of green scheduled runs)."""

    RED = {"id": 1, "event": "push", "conclusion": "failure", "created_at": "2026-12-16T21:52:02Z", "head_sha": "a" * 40}

    @staticmethod
    def made(i, at, sha="b" * 40, conclusion="success", event="schedule"):
        return {"id": i, "event": event, "conclusion": conclusion, "created_at": at, "head_sha": sha,
                "html_url": f"https://github.com/o/r/actions/runs/{i}"}

    def clear(self, cands, jobs, after=lambda sha: True):
        table = {1: RED_JOBS, **jobs}
        return release.clearing_run(self.RED, cands, lambda r: table.get(r["id"], []), after)

    def test_a_later_scheduled_run_that_passed_the_failed_job_clears_it(self):
        cands = [self.made(2, "2026-12-20T21:33:26Z", conclusion="failure"), self.made(3, "2026-12-21T15:09:26Z")]
        self.assertEqual(self.clear(cands, {3: PASSED})["id"], 3)

    def test_a_run_by_hand_clears_nothing(self):
        self.assertIsNone(self.clear([self.made(3, "2026-12-21T15:09:26Z", event="workflow_dispatch")], {3: PASSED}))

    def test_a_later_run_that_skipped_the_failed_job_clears_nothing(self):
        skipped = [dict(PASSED[0]), {"name": "Every CI image pulls on GitHub's runners", "conclusion": "skipped"}]
        self.assertIsNone(self.clear([self.made(3, "2026-12-21T15:09:26Z")], {3: skipped}))

    def test_two_jobs_of_one_name_are_ambiguous(self):
        twice = PASSED + [{"name": "Every CI image pulls on GitHub's runners", "conclusion": "skipped"}]
        self.assertIsNone(self.clear([self.made(3, "2026-12-21T15:09:26Z")], {3: twice}))

    def test_jobs_that_could_not_all_be_read_clear_nothing(self):
        got = release.clearing_run(self.RED, [self.made(3, "2026-12-21T15:09:26Z")],
                                   lambda r: RED_JOBS if r["id"] == 1 else None, lambda sha: True)
        self.assertIsNone(got)

    def test_a_push_re_run_that_failed_after_the_scheduled_run_stands(self):
        red = self.RED | {"run_started_at": "2026-12-21T16:00:00Z"}
        got = release.clearing_run(red, [self.made(3, "2026-12-21T15:09:26Z")],
                                   lambda r: RED_JOBS if r["id"] == 1 else PASSED, lambda sha: True)
        self.assertIsNone(got)

    def test_two_failed_push_jobs_of_one_name_are_ambiguous(self):
        twice = RED_JOBS + [{"name": "Every CI image pulls on GitHub's runners", "conclusion": "failure"}]
        got = release.clearing_run(self.RED, [self.made(3, "2026-12-21T15:09:26Z")],
                                   lambda r: twice if r["id"] == 1 else PASSED, lambda sha: True)
        self.assertIsNone(got)

    def test_jobs_are_all_read_or_none(self):
        full = lambda p: {"total_count": 2, "jobs": [j | {"id": n} for n, j in enumerate(PASSED)]}
        self.assertEqual([j["name"] for j in release.all_jobs(full, "o/r", 3)], [j["name"] for j in PASSED])
        self.assertIsNone(release.all_jobs(lambda p: {"total_count": 3, "jobs": PASSED}, "o/r", 3))   # short page
        self.assertIsNone(release.all_jobs(lambda p: {"jobs": PASSED}, "o/r", 3))                     # no total

    def test_a_changing_count_or_a_repeated_page_is_no_answer(self):
        page = [{"id": i, "name": f"j{i}", "conclusion": "success"} for i in range(100)]
        repeated = lambda p: {"total_count": 200, "jobs": page}
        self.assertIsNone(release.all_jobs(repeated, "o/r", 3))
        more = [{"id": 100 + i, "name": f"k{i}", "conclusion": "success"} for i in range(20)]
        answers = iter([{"total_count": 150, "jobs": page}, {"total_count": 120, "jobs": more}])
        self.assertIsNone(release.all_jobs(lambda p: next(answers), "o/r", 3))

    def test_an_older_commit_clears_nothing(self):
        got = self.clear([self.made(3, "2026-12-21T15:09:26Z", sha="c" * 40)], {3: PASSED},
                         after=lambda sha: sha != "c" * 40)
        self.assertIsNone(got)

    def test_a_run_from_before_the_red_one_clears_nothing(self):
        self.assertIsNone(self.clear([self.made(3, "2026-12-15T10:00:00Z")], {3: PASSED}))

    def test_a_red_run_with_no_failed_job_named_stands(self):
        got = release.clearing_run(self.RED, [self.made(3, "2026-12-21T15:09:26Z")],
                                   lambda r: PASSED, lambda sha: True)
        self.assertIsNone(got)

    def test_only_workflows_that_opted_in(self):
        self.assertIsNone(release.later_clearing_run("o/r", 42, self.RED, "brodec-lab", api=lambda p: self.fail(p)))

    def test_more_jobs_than_the_pages_read_is_no_answer(self):
        def api(p):
            page = int(re.search(r"[?&]page=(\d+)", p).group(1))
            return {"total_count": 900, "jobs": [{"id": page * 1000 + i, "name": f"j{page}-{i}", "conclusion": "success"}
                                                 for i in range(100)]}
        self.assertIsNone(release.all_jobs(api, "o/r", 3, pages=2))


class CiGreen(unittest.TestCase):
    """ci_green_cmd end to end, GitHub's answers made up: the push baseline, then the clearing run."""

    def gate(self, schedule_runs, schedule_jobs, push_pages=None):
        red = ClearingRun.RED | {"html_url": "https://github.com/o/r/actions/runs/1", "name": "image pulls"}
        green = {"id": 9, "event": "push", "conclusion": "success", "created_at": "2026-12-20T14:23:00Z",
                 "head_sha": "d" * 40, "html_url": "https://github.com/o/r/actions/runs/9"}
        def api(path):
            if path.startswith("repos/o/r/actions/workflows?"):
                self.assertIn("page=1", path)
                return {"workflows": [{"id": 1, "name": "image pulls", "state": "active"},
                                      {"id": 2, "name": "docs", "state": "active"}]}
            if "/workflows/1/runs?" in path:
                self.assertTrue("event=push" in path or "event=schedule" in path, path)
                if "event=schedule" in path:
                    return {"workflow_runs": schedule_runs}
                if push_pages is not None:
                    page = int(re.search(r"[?&]page=(\d+)", path).group(1))
                    return {"workflow_runs": push_pages(page, red)}
                return {"workflow_runs": [red]}
            if "/workflows/2/runs?" in path:
                return {"workflow_runs": [green]}
            if "/compare/" in path:
                return {"status": "ahead"}
            if "/runs/1/jobs" in path:
                return {"total_count": 2, "jobs": [j | {"steps": [], "id": 11 + n} for n, j in enumerate(RED_JOBS)]}
            if "/jobs" in path:
                return {"total_count": len(schedule_jobs), "jobs": [j | {"id": 30 + n} for n, j in enumerate(schedule_jobs)]}
            raise AssertionError(path)
        err = io.StringIO()
        with mock.patch.object(release, "gh_api", api), mock.patch.object(release, "run", lambda *a, **k: ""), \
                mock.patch("sys.stderr", err):
            try:
                release.ci_green_cmd(SimpleNamespace(repo="o/r", wait_sha=None, timeout=1))
                return "green", err.getvalue()
            except SystemExit:
                return "red", err.getvalue()

    def test_cleared_by_a_later_scheduled_run(self):
        verdict, out = self.gate([ClearingRun.made(3, "2026-12-21T15:09:26Z")], PASSED)
        self.assertEqual(verdict, "green", out)
        self.assertIn("cleared by schedule run https://github.com/o/r/actions/runs/3", out)

    def test_a_red_push_run_behind_a_page_of_cancelled_ones_is_found(self):
        cancelled = [{"id": 1000 + i, "conclusion": "cancelled", "head_sha": "e" * 40} for i in range(100)]
        pages = []
        def push(page, red):
            pages.append(page)
            return cancelled if page == 1 else [red]
        verdict, out = self.gate([], PASSED, push_pages=push)
        self.assertEqual((verdict, pages), ("red", [1, 2]), out)

    def test_every_page_cancelled_is_no_release(self):
        cancelled = [{"id": 1000 + i, "conclusion": "cancelled", "head_sha": "e" * 40} for i in range(100)]
        pages = []
        verdict, out = self.gate([], PASSED, push_pages=lambda page, red: pages.append(page) or cancelled)
        self.assertEqual((verdict, pages), ("red", [1, 2, 3, 4, 5]), out)
        self.assertIn("no finished push run in its newest 500", out)

    def wait(self, runs, require):
        def api(path):
            if "actions/runs?head_sha=" in path:
                return {"workflow_runs": runs}
            if "/jobs?" in path:
                return {"jobs": []}
            if path.startswith("repos/o/r/actions/workflows?"):
                return {"workflows": []}
            raise AssertionError(path)
        with mock.patch.object(release, "gh_api", api), mock.patch.object(release, "run", lambda *a, **k: ""), \
                mock.patch("sys.stderr", io.StringIO()):
            try:
                release.ci_green_cmd(SimpleNamespace(repo="o/r", wait_sha="e" * 40, timeout=1, require_runs=require))
                return "green"
            except SystemExit:
                return "red"

    def test_a_squash_to_be_tagged_needs_its_own_runs(self):
        cancelled = [{"id": 5, "name": "ci", "status": "completed", "conclusion": "cancelled",
                      "html_url": "u", "run_started_at": "", "created_at": ""}]
        self.assertEqual(self.wait([], require=False), "green")        # as before, elsewhere
        self.assertEqual(self.wait([], require=True), "red")
        self.assertEqual(self.wait(cancelled, require=True), "red")

    def test_a_scheduled_run_on_the_commit_is_not_waited_for(self):
        """2026-12-28: the weekly ISO began on v0.1.10-rc2's merge commit, and the release waited for it."""
        def run(event, status="completed", conclusion="success"):
            return {"id": 6, "name": "iso", "event": event, "status": status, "conclusion": conclusion,
                    "html_url": "u", "run_started_at": "", "created_at": ""}
        with mock.patch.object(release.time, "sleep", side_effect=AssertionError("it waits")):
            self.assertEqual(self.wait([run("push"), run("schedule", "in_progress", None)], require=True), "green")
            self.assertEqual(self.wait([run("push"), run("schedule", conclusion="failure")], require=True), "green")
            with self.assertRaisesRegex(AssertionError, "it waits"):
                self.wait([run("push", "in_progress", None)], require=True)
        self.assertEqual(self.wait([run("push", conclusion="failure")], require=True), "red")
        self.assertEqual(self.wait([run("schedule")], require=True), "red", "a scheduled run alone is no check of the commit")

    def test_still_red_without_one(self):
        verdict, out = self.gate([], PASSED)
        self.assertEqual(verdict, "red", out)
        self.assertIn("main's CI is red", out)

class SquashedRelease(unittest.TestCase):
    """The release PR's merge commit stands for its head on main when both merge paths squash
    (2026-12-21: v0.1.10-rc1's head 4c9f0f8 isn't on main; its squash bed7c13 is, on top of two
    later changes)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.g("init", "-q", "-b", "main")
        self.g("config", "user.email", "t@example.org"); self.g("config", "user.name", "t")
        self.write({"tools/release/current.json": '{"tag": "v0.1.9"}', "CHANGELOG.md": "old\n",
                    "core/Cargo.toml": 'version = "0.1.9"\n', "README.md": "a\n"})
        self.g("add", "-A"); self.g("commit", "-qm", "base")
        self.base = self.g("rev-parse", "HEAD")
        # the release branch
        self.g("checkout", "-qb", "release/v0.1.10-rc1")
        self.release_files = {"tools/release/current.json": '{"tag": "v0.1.10-rc1"}', "CHANGELOG.md": "new\nold\n",
                              "core/Cargo.toml": 'version = "0.1.10"\n'}
        self.write(self.release_files); self.g("commit", "-qam", "release")
        self.head = self.g("rev-parse", "HEAD")
        # main moves on, then the PR is squashed onto it
        self.g("checkout", "-q", "main")
        self.write({"README.md": "b\n"}); self.g("commit", "-qam", "later change")
        self.write(self.release_files); self.g("commit", "-qam", "release: v0.1.10-rc1 (#720)")
        self.squash = self.g("rev-parse", "HEAD")
        self.g("update-ref", "refs/remotes/origin/main", "main")

    def g(self, *args):
        return subprocess.run(["git", "-C", self.dir, *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, files):
        for path, text in files.items():
            full = os.path.join(self.dir, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(text)

    def test_the_squash_stands_for_the_head(self):
        commit, why = release.squashed_release(self.dir, self.head, self.squash)
        self.assertEqual(commit, self.squash, why)

    def test_a_head_on_main_is_itself(self):
        self.g("update-ref", "refs/remotes/origin/main", self.head)
        self.assertEqual(release.squashed_release(self.dir, self.head, self.squash)[0], self.head)

    def test_a_squash_that_changed_a_release_file_does_not(self):
        self.g("checkout", "-q", "main")
        self.write({"CHANGELOG.md": "edited\n"}); self.g("commit", "-qam", "edit")
        self.g("update-ref", "refs/remotes/origin/main", "main")
        commit, why = release.squashed_release(self.dir, self.head, self.g("rev-parse", "HEAD"))
        self.assertIsNone(commit)
        self.assertIn("CHANGELOG.md", why)

    def test_a_merge_commit_off_main_does_not(self):
        self.g("update-ref", "refs/remotes/origin/main", self.base)
        commit, why = release.squashed_release(self.dir, self.head, self.squash)
        self.assertIsNone(commit)
        self.assertIn("nor is its merge commit", why)

    def test_no_merge_commit_named_does_not(self):
        self.assertIsNone(release.squashed_release(self.dir, self.head, "")[0])

    def test_a_commit_that_prepares_no_release_does_not(self):
        self.g("checkout", "-qb", "other", self.base)
        self.write({"README.md": "c\n"}); self.g("commit", "-qam", "not a release")
        other = self.g("rev-parse", "HEAD")
        commit, why = release.squashed_release(self.dir, other, self.squash)
        self.assertIsNone(commit)
        self.assertIn("not a release commit", why)

    def test_the_squash_names_what_landed_after_the_branch(self):
        commit, why = release.squashed_release(self.dir, self.head, self.squash)
        self.assertIn("landed after the release branch was cut", why)
        self.assertIn("later change", why)

    def test_a_changed_mode_does_not(self):
        self.g("checkout", "-q", "main")
        self.g("update-index", "--chmod=+x", "core/Cargo.toml"); self.g("commit", "-qm", "mode")
        self.g("update-ref", "refs/remotes/origin/main", "main")
        commit, why = release.squashed_release(self.dir, self.head, self.g("rev-parse", "HEAD"))
        self.assertIsNone(commit)
        self.assertIn("core/Cargo.toml", why)

    def test_an_odd_file_name_is_compared_too(self):
        odd = 'notes/"quoted" \u00e9t\u00e9.md'
        self.g("checkout", "-q", "release/v0.1.10-rc1")
        self.write({odd: "one\n"}); self.g("add", "-A"); self.g("commit", "-qm", "odd")
        head = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "main")
        self.write({odd: "two\n"}); self.g("add", "-A"); self.g("commit", "-qm", "odd squash")
        self.g("update-ref", "refs/remotes/origin/main", "main")
        commit, why = release.squashed_release(self.dir, head, self.g("rev-parse", "HEAD"))
        self.assertIsNone(commit)
        self.assertIn("quoted", why)

    def squash_exit(self, found, merged=""):
        out = io.StringIO()
        with mock.patch.object(release, "merge_commit_of", lambda slug, sha: found), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                release.squash_cmd(SimpleNamespace(repo=self.dir, repo_slug="o/r", release=self.head,
                                                   merged=merged, require="tools/release/current.json"))
                return 0, out.getvalue().strip()
            except SystemExit as e:
                return e.code, out.getvalue().strip()

    def test_squash_exits_with_the_merge_commit(self):
        self.assertEqual(self.squash_exit(self.squash), (0, self.squash))

    def test_squash_says_when_no_pull_request_was_merged(self):
        self.assertEqual(self.squash_exit(None)[0], release.NO_MERGED_PR)

    def test_a_named_merge_commit_must_be_the_pull_requests(self):
        self.assertEqual(self.squash_exit(self.squash, merged=self.base)[0], 1)

    def test_a_merged_pull_request_whose_squash_differs_is_refused(self):
        self.g("checkout", "-q", "main")
        self.write({"CHANGELOG.md": "edited\n"}); self.g("commit", "-qam", "edit")
        self.g("update-ref", "refs/remotes/origin/main", "main")
        self.assertEqual(self.squash_exit(self.g("rev-parse", "HEAD"))[0], 1)

    PULLS = [{"merged_at": None, "head": {"sha": "h"}, "merge_commit_sha": "x", "base": {"ref": "main"}},
             {"merged_at": "2026-12-21T21:00:00Z", "head": {"sha": "h"}, "merge_commit_sha": "bed7c13", "base": {"ref": "main"}},
             {"merged_at": "2026-12-20T21:00:00Z", "head": {"sha": "h"}, "merge_commit_sha": "z", "base": {"ref": "other"}},
             {"merged_at": "2026-12-20T21:00:00Z", "head": {"sha": "other"}, "merge_commit_sha": "y", "base": {"ref": "main"}}]

    def test_the_merge_commit_comes_from_the_merged_pull_request_into_main_of_that_head(self):
        self.assertEqual(release.merge_commit_of("o/r", "h", api=lambda p: self.PULLS), "bed7c13")
        self.assertIsNone(release.merge_commit_of("o/r", "h", api=lambda p: self.PULLS[:1]))

    def test_two_merged_pull_requests_of_one_head_are_ambiguous(self):
        twice = self.PULLS + [{"merged_at": "2026-12-21T22:00:00Z", "head": {"sha": "h"}, "merge_commit_sha": "w", "base": {"ref": "main"}}]
        with self.assertRaises(release.Ambiguous):
            release.merge_commit_of("o/r", "h", api=lambda p: twice)
        out = io.StringIO()
        with mock.patch.object(release, "merge_commit_of", mock.Mock(side_effect=release.Ambiguous("2"))), \
                mock.patch("sys.stderr", out), self.assertRaises(SystemExit) as e:
            release.squash_cmd(SimpleNamespace(repo=self.dir, repo_slug="o/r", release=self.head, merged="", require="x"))
        self.assertEqual(e.exception.code, 1)   # not 3: never landed again

    def test_the_pull_requests_are_read_on_every_page(self):
        pages = {1: [{"merged_at": None, "head": {"sha": "q"}, "base": {"ref": "main"}}] * 100,
                 2: self.PULLS[1:2]}
        api = lambda p: pages.get(int(re.search(r"[?&]page=(\d+)", p).group(1)), [])
        self.assertEqual(release.merge_commit_of("o/r", "h", api=api), "bed7c13")

    def merged_release(self, sha, heads):
        with mock.patch.object(release, "pr_head_of_merge", lambda slug, s: heads.get(s)), \
                mock.patch("sys.stderr", io.StringIO()):
            try:
                release.merged_release_cmd(SimpleNamespace(repo=self.dir, repo_slug="o/r", sha=sha,
                                                          require="tools/release/current.json"))
                return 0
            except SystemExit as e:
                return e.code

    def test_a_hand_chosen_squash_of_the_release_pr_is_accepted(self):
        self.assertEqual(self.merged_release(self.squash, {self.squash: self.head}), 0)

    def test_a_hand_chosen_squash_of_another_pr_is_refused(self):
        # main's tip, the squash of a pull request that prepares no release (REF=main)
        self.g("checkout", "-qb", "other", self.squash)
        self.write({"README.md": "c\n"}); self.g("commit", "-qam", "unrelated")
        other_head = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "main"); self.write({"README.md": "c\n"}); self.g("commit", "-qam", "unrelated (#721)")
        tip = self.g("rev-parse", "HEAD"); self.g("update-ref", "refs/remotes/origin/main", "main")
        self.assertEqual(self.merged_release(tip, {tip: other_head}), 1)

    def test_a_release_commit_no_pull_request_merged_as_is_accepted(self):
        self.assertEqual(self.merged_release(self.head, {}), 0)   # a dry-run branch's release commit

    def test_a_later_commit_that_only_inherits_the_release_is_refused(self):
        self.g("checkout", "-q", "main"); self.write({"README.md": "pushed\n"}); self.g("commit", "-qam", "direct push")
        self.assertEqual(self.merged_release(self.g("rev-parse", "HEAD"), {}), 1)

    def test_a_carriage_return_in_a_name_is_compared(self):
        odd = "notes/a\rb.md"
        self.g("checkout", "-q", "release/v0.1.10-rc1")
        self.write({odd: "one\n"}); self.g("add", "-A"); self.g("commit", "-qm", "cr")
        head = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "main")
        self.write({odd: "two\n"}); self.g("add", "-A"); self.g("commit", "-qm", "cr squash")
        self.g("update-ref", "refs/remotes/origin/main", "main")
        self.assertIsNone(release.squashed_release(self.dir, head, self.g("rev-parse", "HEAD"))[0])


if __name__ == "__main__":
    unittest.main()
