"""Whether a scheduled release run is due (tools/release/schedule.py, docs/release.md,
"Releases by themselves"): a real git repository with real tags. GitHub's answers go through
the same readers the command uses (schedule.release_prs_from, schedule.release_from), fed what
gh prints: `gh pr list --json number,headRefName` a JSON array of objects with exactly those
fields, `gh release view TAG --json name,isDraft,isPrerelease` one such object, and a missing
release exit 1 with "release not found" (gh's manual, cli.github.com/manual/gh_pr_list and
cli.github.com/manual/gh_release_view, "JSON Fields", read 2026-12-23; the message is in gh
2.45's binary). An answer of any other shape is refused, as gh refuses an unknown field
("Unknown JSON field"). Main's CI is a stand-in for release.py ci-green's exit code.

Run: python3 -m unittest discover -s tools/release -v
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schedule  # noqa: E402

NOW = 1_800_000_000  # a fixed "now"
GREEN = lambda: (True, "")  # noqa: E731
RED = lambda: (False, "packages: failure on abc1234")  # noqa: E731
PUBLISHED_RC = schedule.release_from(
    0, '{"isDraft":false,"isPrerelease":true,"name":"bromigOS 0.1.2-rc1"}', "", "v0.1.2-rc1")


class Repo:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = self.tmp.name
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@localhost")
        self.git("config", "tag.gpgSign", "false")
        self.git("config", "commit.gpgSign", "false")

    def git(self, *args, when=NOW):
        env = dict(os.environ, GIT_COMMITTER_DATE=f"@{when} +0000", GIT_AUTHOR_DATE=f"@{when} +0000")
        return subprocess.run(["git", "-C", self.path, *args], check=True, capture_output=True,
                              text=True, env=env).stdout.strip()

    def commit(self, msg="change", when=NOW):
        self.git("commit", "-q", "--allow-empty", "-m", msg, when=when)

    def tag(self, name, days_ago=0):
        self.git("tag", "-a", name, "-m", name, when=NOW - int(days_ago * schedule.DAY))


class Prepare(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.addCleanup(self.r.tmp.cleanup)
        self.r.commit("first")
        self.r.tag("v0.1.1")

    def due(self, prs=(), green=GREEN):
        return schedule.prepare_due(self.r.path, "main", list(prs), green)

    def test_merges_since_the_newest_release_on_a_green_main_are_due(self):
        self.r.commit("a")
        self.r.commit("b")
        due, why = self.due()
        self.assertTrue(due, why)
        self.assertIn("2 commit(s) on main since v0.1.1", why)

    def test_counts_from_the_newest_tag_rc_or_stable(self):
        self.r.commit("a")
        self.r.tag("v0.1.2-rc1")
        due, why = self.due()
        self.assertFalse(due)
        self.assertEqual(why, "nothing merged since v0.1.2-rc1")
        self.r.commit("b")
        due, why = self.due()
        self.assertTrue(due, why)
        self.assertIn("1 commit(s) on main since v0.1.2-rc1", why)

    def test_nothing_merged_is_not_due(self):
        due, why = self.due()
        self.assertFalse(due)
        self.assertEqual(why, "nothing merged since v0.1.1")

    def test_a_red_main_is_not_due(self):
        self.r.commit("a")
        due, why = self.due(green=RED)
        self.assertFalse(due)
        self.assertIn("main's CI isn't green: packages: failure", why)

    def test_an_open_release_pr_lands_first(self):
        self.r.commit("a")
        # what gh pr list prints: a dry run's branch and an ordinary PR don't hold it back
        prs = schedule.release_prs_from('[{"headRefName":"release-dryrun/v0.1.2-rc1","number":811},'
                                        '{"headRefName":"agent/issue-783","number":790},'
                                        '{"headRefName":"release/v0.1.2-rc1","number":812}]')
        self.assertEqual(prs, [(812, "release/v0.1.2-rc1")])
        due, why = self.due(prs=prs)
        self.assertFalse(due)
        self.assertIn("release PR #812", why)

    def test_a_tag_off_main_does_not_count(self):
        self.r.commit("a")
        self.r.git("checkout", "-q", "-b", "side")
        self.r.commit("on a side branch")
        self.r.tag("v0.1.2-rc1")
        self.r.git("checkout", "-q", "main")
        due, why = self.due()
        self.assertTrue(due, why)
        self.assertIn("since v0.1.1", why)

    def test_no_release_yet_is_left_to_a_person(self):
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.commit("first")
        due, why = schedule.prepare_due(r.path, "main", [], GREEN)
        self.assertFalse(due)
        self.assertIn("no release tag", why)

    def test_the_green_check_is_not_asked_when_nothing_is_due(self):
        asked = []
        due, _ = self.due(green=lambda: asked.append(1) or (True, ""))
        self.assertFalse(due)
        self.assertEqual(asked, [])


class Promote(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.addCleanup(self.r.tmp.cleanup)
        self.r.commit("first")
        self.r.tag("v0.1.1", days_ago=20)
        self.r.commit("a")

    def due(self, days=3, release=PUBLISHED_RC, green=GREEN):
        return schedule.promote_due(self.r.path, days, NOW, lambda tag: release, green)

    def test_an_rc_out_n_days_on_a_green_main_is_due(self):
        self.r.tag("v0.1.2-rc1", days_ago=3.5)
        due, why, rc = self.due()
        self.assertTrue(due, why)
        self.assertEqual(rc, "v0.1.2-rc1")
        self.assertIn("out 3.5 days", why)

    def test_a_younger_rc_waits(self):
        self.r.tag("v0.1.2-rc1", days_ago=2.9)
        due, why, _ = self.due()
        self.assertFalse(due)
        self.assertIn("2.9 days old; it is promoted after 3", why)

    def test_n_is_a_setting(self):
        self.r.tag("v0.1.2-rc1", days_ago=2.9)
        self.assertTrue(self.due(days=2)[0])
        self.assertFalse(self.due(days=7)[0])

    def test_only_the_newest_rc_counts(self):
        self.r.tag("v0.1.2-rc1", days_ago=6)
        self.r.commit("b")
        self.r.tag("v0.1.2-rc2", days_ago=1)
        due, why, rc = self.due()
        self.assertFalse(due)
        self.assertEqual(rc, "v0.1.2-rc2")
        self.assertIn("1.0 days old", why)

    def test_rc10_is_newer_than_rc9(self):
        self.r.tag("v0.1.2-rc9", days_ago=6)
        self.r.commit("b")
        self.r.tag("v0.1.2-rc10", days_ago=4)
        due, _, rc = self.due()
        self.assertTrue(due)
        self.assertEqual(rc, "v0.1.2-rc10")

    def test_a_promoted_rc_is_done(self):
        self.r.tag("v0.1.2-rc1", days_ago=5)
        self.r.tag("v0.1.2", days_ago=1)
        due, why, _ = self.due()
        self.assertFalse(due)
        self.assertIn("promoted already (v0.1.2)", why)

    def test_a_newer_stable_release_supersedes_the_rc(self):
        self.r.tag("v0.1.2-rc1", days_ago=5)
        self.r.commit("b")
        self.r.tag("v0.1.3", days_ago=1)
        due, why, _ = self.due()
        self.assertFalse(due)
        self.assertIn("v0.1.3 is newer than v0.1.2-rc1", why)

    def test_a_withdrawn_rc_is_not_promoted(self):
        self.r.tag("v0.1.2-rc1", days_ago=5)
        due, why, _ = self.due(release={"name": "bromigOS 0.1.2-rc1 (withdrawn)", "isDraft": False,
                                        "isPrerelease": True})
        self.assertFalse(due)
        self.assertIn("withdrawn", why)

    def test_an_rc_with_no_github_release_is_not_promoted(self):
        self.r.tag("v0.1.2-rc1", days_ago=5)
        self.assertFalse(self.due(release=None)[0])
        self.assertFalse(self.due(release={"name": "x", "isDraft": True, "isPrerelease": True})[0])

    def test_a_red_main_is_not_due(self):
        self.r.tag("v0.1.2-rc1", days_ago=5)
        due, why, _ = self.due(green=RED)
        self.assertFalse(due)
        self.assertIn("main's CI isn't green", why)

    def test_no_rc_at_all(self):
        due, why, rc = self.due()
        self.assertFalse(due)
        self.assertEqual((why, rc), ("no release candidate", ""))


class Output(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "output")
        self.summary = os.path.join(self.tmp.name, "summary")

    def read(self, path):
        with open(path) as f:
            return f.read()

    def test_not_due_says_why_in_the_output_and_the_summary(self):
        schedule.report("prepare", False, "nothing merged since v0.1.1", self.out, self.summary)
        self.assertEqual(self.read(self.out), "due=no\nreason=nothing merged since v0.1.1\n")
        self.assertIn("No release today (prepare, scheduled)", self.read(self.summary))
        self.assertIn("nothing merged since v0.1.1.", self.read(self.summary))

    def test_due_names_the_rc(self):
        schedule.report("promote", True, "v0.1.2-rc1 has been out 3.5 days", self.out, self.summary,
                        {"rc": "v0.1.2-rc1"})
        self.assertEqual(self.read(self.out), "due=yes\nreason=v0.1.2-rc1 has been out 3.5 days\nrc=v0.1.2-rc1\n")
        self.assertIn("A release is due", self.read(self.summary))

    def test_an_empty_days_setting_means_three(self):
        # the workflow passes an unset RELEASE_RC_DAYS as ""; a 2.5-day-old rc then waits for 3,
        # and --days 7 for 7: the setting reaches the decision (neither asks GitHub)
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.commit("first")
        r.git("tag", "-a", "v0.1.2-rc1", "-m", "rc", when=int(time.time() - 2.5 * schedule.DAY))
        for days, waits in (("", "promoted after 3"), ("7", "promoted after 7")):
            with self.subTest(days=days):
                if os.path.exists(self.out):
                    os.remove(self.out)
                code = schedule.main(["promote", "--repo", r.path, "--no-ci", "--days", days, "--output", self.out])
                self.assertEqual(code, 0)
                out = self.read(self.out)
                self.assertIn("due=no\n", out)
                self.assertIn("v0.1.2-rc1 is 2.5 days old; it is " + waits, out)

    def test_a_question_it_cannot_answer_fails_the_run(self):
        code = schedule.main(["promote", "--repo", os.path.join(self.tmp.name, "nowhere"), "--no-ci",
                              "--output", self.out])
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.out))

    def test_negative_days_are_refused(self):
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.commit("first")
        self.assertEqual(schedule.main(["promote", "--repo", r.path, "--no-ci", "--days", "-1"]), 1)


class GhAnswers(unittest.TestCase):
    """What gh prints, read as the command reads it; any other shape is refused."""

    def test_release_prs_keeps_only_release_branches(self):
        self.assertEqual(schedule.release_prs_from("[]"), [])
        self.assertEqual(schedule.release_prs_from('[{"number":5,"headRefName":"release/v0.2.0"}]'),
                         [(5, "release/v0.2.0")])

    def test_release_prs_refuses_another_shape(self):
        for text in ('{"number":5}', '[{"number":5}]', '[{"number":"5","headRefName":"release/x"}]',
                     '[{"number":5,"headRefName":"release/x","url":"u"}]', "not json"):
            with self.subTest(text=text), self.assertRaises(schedule.Unknown):
                schedule.release_prs_from(text)

    def test_a_missing_release_is_none_and_other_errors_are_unknown(self):
        self.assertIsNone(schedule.release_from(1, "", "release not found\n", "v0.1.2-rc1"))
        with self.assertRaises(schedule.Unknown):
            schedule.release_from(1, "", "HTTP 401: Bad credentials\n", "v0.1.2-rc1")

    def test_a_release_of_another_shape_is_refused(self):
        for text in ('{"name":"x"}', '{"name":"x","isDraft":"no","isPrerelease":true}', "[]",
                     '{"name":"x","isDraft":false,"isPrerelease":true,"tagName":"v1"}'):
            with self.subTest(text=text), self.assertRaises(schedule.Unknown):
                schedule.release_from(0, text, "", "v0.1.2-rc1")

    def test_withdrawn_is_read_from_the_release_name(self):
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.commit("first")
        r.tag("v0.1.2-rc1", days_ago=5)
        rel = schedule.release_from(0, '{"name":"bromigOS 0.1.2-rc1 (withdrawn)","isDraft":false,"isPrerelease":true}',
                                    "", "v0.1.2-rc1")
        due, why, _ = schedule.promote_due(r.path, 3, NOW, lambda tag: rel, GREEN)
        self.assertFalse(due)
        self.assertIn("withdrawn", why)


if __name__ == "__main__":
    unittest.main()
