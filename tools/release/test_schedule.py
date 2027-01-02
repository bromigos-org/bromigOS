"""Tests for the release schedule (tools/release/schedule.py; docs/release.md, "The schedule"):
when a candidate is due, when one is held for Friday, when stable is promoted and why not,
the status issue's text, the merges since a release, and the bromigos-ghost PKGBUILD move.
Nothing reaches a network: GitHub's answers are stand-ins.

Run: python3 -m unittest discover -s tools/release -v
"""
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schedule  # noqa: E402

UTC = datetime.timezone.utc


def at(text):
    return datetime.datetime.fromisoformat(text).replace(tzinfo=UTC)


# 2026-12-21 is a Monday; 12-24 Thursday, 12-25 Friday
MONDAY = at("2026-12-21T15:00:00")
THURSDAY = at("2026-12-24T15:00:00")
FRIDAY_STABLE = at("2026-12-25T18:30:00")
SOME = {"bromigOS": ("v0.1.10-rc1", ["hw: detect GPUs (#727)"]), "VECTOR": ("v0.1.10-rc1", [])}
NONE = {"bromigOS": ("v0.1.10-rc1", []), "VECTOR": ("v0.1.10-rc1", [])}


class Candidate(unittest.TestCase):
    def decide(self, **kw):
        args = {"now": MONDAY, "event": "schedule", "merges": SOME, "open_release_prs": [], "running": [], "red": [], "hold": None}
        args.update(kw)
        return schedule.rc_decision(**args)

    def test_due_when_merged_and_green(self):
        due, reason = self.decide()
        self.assertTrue(due)
        self.assertIn("1 in bromigOS", reason)

    def test_nothing_merged(self):
        due, reason = self.decide(merges=NONE)
        self.assertFalse(due)
        self.assertIn("nothing has merged since the last release (bromigOS v0.1.10-rc1, VECTOR v0.1.10-rc1)", reason)

    def test_red_main(self):
        due, reason = self.decide(red=["bromigos-org/bromigOS: main's CI is red: packages: failure"])
        self.assertFalse(due)
        self.assertIn("main isn't green", reason)
        self.assertIn("packages: failure", reason)

    def test_open_release_pr_waits(self):
        due, reason = self.decide(open_release_prs=[(730, "release/v0.1.10-rc2")])
        self.assertFalse(due)
        self.assertIn("#730", reason)

    def test_a_release_running(self):
        due, reason = self.decide(running=["release (https://example.invalid/run/1)"])
        self.assertFalse(due)
        self.assertIn("running", reason)

    def test_weekend_schedule_skips_but_by_hand_decides(self):
        saturday = at("2026-12-26T18:00:00")
        self.assertFalse(self.decide(now=saturday)[0])
        self.assertTrue(self.decide(now=saturday, event="workflow_dispatch")[0])

    def test_held_for_friday(self):
        rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": []}
        hold = schedule.promotable_by(rc, THURSDAY)
        self.assertIsNotNone(hold)
        due, reason = self.decide(now=THURSDAY, hold=hold)
        self.assertFalse(due)
        self.assertIn("holding v0.1.10-rc2 for Friday's stable run", reason)

    def test_no_hold_early_in_the_week(self):
        rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-21T16:30:00"), "withdrawn": False, "blockers": []}
        self.assertIsNone(schedule.promotable_by(rc, MONDAY))
        self.assertIsNone(schedule.promotable_by(rc, at("2026-12-22T15:00:00")))

    def test_wednesday_holds_too(self):
        # its own candidate would be published hours after the run: too young for Friday, in place of one that isn't
        wednesday = at("2026-12-23T15:00:00")
        rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T18:00:00"), "withdrawn": False, "blockers": []}
        self.assertEqual(schedule.promotable_by(rc, wednesday)["tag"], "v0.1.10-rc2")
        self.assertIsNotNone(schedule.hold_for(wednesday, lambda deep: rc))
        self.assertIsNone(schedule.promotable_by({**rc, "withdrawn": True}, wednesday), "with none for Friday, one is cut")

    def test_a_week_with_merges_every_day_still_has_its_stable(self):
        """Every weekday's run with something merged, each candidate published four hours after it."""
        rc, promoted, n = None, [], 0
        for day in range(14):
            morning = at("2026-12-28T15:00:00") + schedule.datetime.timedelta(days=day)
            if morning.weekday() > 4:
                continue
            runs = [(morning, "rc")] if morning.weekday() < 4 else [(morning.replace(hour=18, minute=30), "stable"), (morning.replace(hour=21), "rc")]
            for now, what in runs:
                if what == "stable":
                    if schedule.stable_decision(now, "schedule", rc)[0]:
                        rc["stable"] = True
                        promoted.append(now.date().isoformat())
                elif self.decide(now=now, hold=schedule.hold_for(now, lambda deep: rc))[0]:
                    n += 1
                    rc = {"tag": f"v0.1.10-rc{n}", "stable": False, "published": now + schedule.datetime.timedelta(hours=4), "withdrawn": False, "blockers": []}
        self.assertEqual(promoted, ["2027-01-01", "2027-01-08"])

    def test_no_hold_for_what_friday_could_not_promote(self):
        late = {"tag": "v0.1.10-rc3", "stable": False, "published": at("2026-12-23T20:00:00"), "withdrawn": False, "blockers": []}
        self.assertIsNone(schedule.promotable_by(late, THURSDAY))  # 46.5 hours by Friday's run
        for change in ({"stable": True}, {"withdrawn": True}, {"blockers": ["x#1 broken"]}, {"published": None}):
            rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": []}
            rc.update(change)
            self.assertIsNone(schedule.promotable_by(rc, THURSDAY), change)

    def test_friday_afternoon_candidate_is_not_held(self):
        rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": []}
        self.assertIsNone(schedule.promotable_by(rc, at("2026-12-25T21:00:00")))

    def test_next_stable_run(self):
        self.assertEqual(schedule.next_stable_run(MONDAY), FRIDAY_STABLE)
        self.assertEqual(schedule.next_stable_run(FRIDAY_STABLE), FRIDAY_STABLE)
        self.assertEqual(schedule.next_stable_run(at("2026-12-25T18:31:00")), at("2027-01-01T18:30:00"))

    def test_the_stable_run_is_at_half_past_ten_in_california_in_summer_too(self):
        # the clocks change on Sunday 14 March and Sunday 7 November 2027
        for now, run in (("2027-03-08T15:00:00", "2027-03-12T18:30:00"), ("2027-03-12T18:31:00", "2027-03-19T17:30:00"),
                         ("2027-03-19T17:30:00", "2027-03-19T17:30:00"), ("2027-03-19T17:31:00", "2027-03-26T17:30:00"),
                         ("2027-11-05T17:31:00", "2027-11-12T18:30:00"), ("2027-07-03T05:00:00", "2027-07-09T17:30:00")):
            self.assertEqual(schedule.next_stable_run(at(now)), at(run), now)

    def test_in_summer_no_candidate_is_held_that_friday_then_finds_too_young(self):
        # out at 11:00 on a Wednesday in March: 47 and a half hours at Friday's 10:30
        friday = at("2027-03-19T17:30:00")
        for published, held in ((at("2027-03-17T18:00:00"), False), (at("2027-03-17T17:20:00"), True)):
            rc = dict(tag="v0.2.0-rc1", stable=False, published=published)
            self.assertEqual(bool(schedule.promotable_by(rc, at("2027-03-17T20:00:00"))), held)
            self.assertEqual(schedule.stable_decision(friday, "workflow_dispatch", rc)[0], held)


class Stable(unittest.TestCase):
    def rc(self, **kw):
        out = {"tag": "v0.1.10-rc1", "stable": False, "published": at("2026-12-21T21:45:00"), "withdrawn": False,
               "rollback": "", "commit_red": [], "red": [], "blockers": []}
        out.update(kw)
        return out

    def test_promotes_after_48_hours(self):
        due, reason = schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc())
        self.assertTrue(due, reason)
        self.assertIn("v0.1.10-rc1 has been out 93 hours", reason)

    def test_too_young(self):
        due, reason = schedule.stable_decision(at("2026-12-23T18:30:00"), "workflow_dispatch", self.rc())
        self.assertFalse(due)
        self.assertIn("has been out 45 hours", reason)
        self.assertIn("needs 48", reason)

    def test_only_fridays_on_the_schedule(self):
        self.assertFalse(schedule.stable_decision(at("2026-12-24T18:30:00"), "schedule", self.rc())[0])
        self.assertTrue(schedule.stable_decision(at("2026-12-24T18:30:00"), "workflow_dispatch", self.rc())[0])

    def test_every_reason_not_to(self):
        cases = [({"stable": True}, "stable already"), ({"stable": True, "superseded": "v0.2.0"}, "v0.2.0 is newer than v0.1.10-rc1"), ({"published": None}, "no GitHub Release"),
                 ({"withdrawn": True}, "withdrawn"),
                 ({"withdrawn": True, "withdrawn_why": "VECTOR's v0.1.10-rc1 GitHub Release says so"}, "VECTOR's v0.1.10-rc1"), ({"rollback": "packages.yml ran on v0.1.9"}, "rolled back"),
                 ({"blockers": ["bromigos-org/bromigOS#800"]}, "bromigOS#800"),
                 ({"commit_red": ["packages failure"]}, "own commit has red CI"),
                 ({"red": ["vector: main's CI is red"]}, "main isn't green")]
        for change, words in cases:
            due, reason = schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc(**change))
            self.assertFalse(due, change)
            self.assertIn(words, reason)
        self.assertIn("no release candidate", schedule.stable_decision(FRIDAY_STABLE, "schedule", None)[1])
        due, reason = schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc(running=["release (https://example.invalid/r/1)"]))
        self.assertFalse(due)
        self.assertIn("a release is running now", reason, "a promotion would queue behind it, its checks stale by then")


    def test_vector_release(self):
        from unittest import mock
        late = {"name": "VECTOR 0.1.10-rc1", "published_at": "2026-12-24T20:00:00Z", "draft": False}
        with mock.patch.object(schedule, "gh_json", return_value=late):
            self.assertEqual(schedule.vector_release("v0.1.10-rc1", "t"), ("", at("2026-12-24T20:00:00")))
        with mock.patch.object(schedule, "gh_json", return_value={**late, "name": "VECTOR 0.1.10-rc1 (withdrawn)"}):
            self.assertIn("says so", schedule.vector_release("v0.1.10-rc1", "t")[0])
        with mock.patch.object(schedule, "gh_json", return_value={**late, "draft": True}):
            self.assertIn("no published GitHub Release", schedule.vector_release("v0.1.10-rc1", "t")[0])
        with mock.patch.object(schedule, "gh_json", side_effect=RuntimeError("HTTP 502")):
            self.assertIn("couldn't be read", schedule.vector_release("v0.1.10-rc1", "t")[0])

    def test_the_hold_runs_from_the_later_release(self):
        from unittest import mock
        bromigos = {"name": "bromigOS 0.1.10-rc1", "published_at": "2026-12-21T21:45:00Z", "draft": False}
        vector = {"name": "VECTOR 0.1.10-rc1", "published_at": "2026-12-24T20:00:00Z", "draft": False}

        def gh(path, token=None):
            return vector if "/vector/" in path else bromigos
        with mock.patch.object(schedule, "gh_json", side_effect=gh), mock.patch.object(schedule, "rc_tags", return_value=["v0.1.10-rc1"]), \
                mock.patch.object(schedule.release, "tags", return_value=["v0.1.9", "v0.1.10-rc1"]), \
                mock.patch.object(schedule, "blockers", return_value=[]):
            rc = schedule.candidate(FRIDAY_STABLE, None, "t", deep=False)
        self.assertEqual(rc["published"], at("2026-12-24T20:00:00"))
        self.assertEqual(rc["first_published"], at("2026-12-21T21:45:00"), "a rollback counts from the earlier of the two")
        seen = []
        with mock.patch.object(schedule, "gh_json", side_effect=gh), mock.patch.object(schedule, "rc_tags", return_value=["v0.1.10-rc1"]), \
                mock.patch.object(schedule.release, "tags", return_value=["v0.1.9", "v0.1.10-rc1"]), \
                mock.patch.object(schedule, "blockers", return_value=[]), mock.patch.object(schedule, "commit_red", return_value=[]), \
                mock.patch.object(schedule.release, "git", return_value="a" * 40), \
                mock.patch.object(schedule, "rollback", side_effect=lambda tag, since, token=None, **kw: seen.append(since) or ""):
            schedule.candidate(FRIDAY_STABLE, None, "t")
        self.assertEqual(seen, [at("2026-12-21T21:45:00")])
        due, reason = schedule.stable_decision(FRIDAY_STABLE, "schedule", {**rc, "rollback": "", "commit_red": [], "red": []})
        self.assertFalse(due)
        self.assertIn("has been out 22 hours", reason)

    def test_no_stable_without_a_working_iso(self):
        def iso(event, conclusion, at="2026-12-21T10:23:00Z", branch="main"):
            return {"id": at, "event": event, "conclusion": conclusion, "status": "completed", "created_at": at, "head_branch": branch,
                    "html_url": "https://example.invalid/iso"}
        def jobs(publish):
            step = {"name": "Sign and publish", "conclusion": publish}
            return [{"name": "ISO (profile)", "steps": [step]}, {"name": "ISO (fieldkit)", "steps": [dict(step)]}]
        published, by_hand_off = jobs("success"), jobs("skipped")
        failed = jobs("failure")
        kinds = {"2026-12-21T10:23:00Z": failed, "2026-12-22T00:00:00Z": published, "2026-12-22T11:00:00Z": published,
                 "2026-12-22T12:00:00Z": by_hand_off}

        def jobs_of(run):
            # as GitHub reports them: a step that ran has the time it started (that attempt's, here)
            jobs = kinds.get(run["created_at"], published)
            at = run.get("run_started_at") or run["created_at"]
            return [{**j, "steps": [{**st, "started_at": st.get("started_at") or (at if st.get("conclusion") not in ("skipped", None) else None)}
                                    for st in j.get("steps") or []]} for j in jobs]
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "failure"), iso("push", "success", "2026-12-22T00:00:00Z")], jobs_of),
                      "a push run publishes nothing: the weekly edge ISO's failure stands")
        self.assertEqual(schedule.iso_red([iso("schedule", "failure"), iso("workflow_dispatch", "success", "2026-12-22T11:00:00Z")], jobs_of), "",
                         "an edge ISO published by hand after the fix clears it")
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "failure"), iso("workflow_dispatch", "success", "2026-12-22T12:00:00Z")], jobs_of),
                      "a build by hand with publish off says nothing about publishing")
        self.assertIn("couldn't all be read", schedule.iso_red([iso("schedule", "failure")], lambda run: None))
        retrying = {**iso("schedule", None, "2026-12-21T10:23:00Z"), "status": "in_progress", "run_attempt": 2}
        self.assertIn("running now", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"), retrying], jobs_of),
                      "a failed ISO being re-run: an older green run doesn't clear it meanwhile")
        half = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "success"}]},
                {"name": "ISO (fieldkit)", "steps": [{"name": "Sign and publish", "conclusion": "skipped"}]}]
        self.assertIn("without its ISO", schedule.iso_red([iso("workflow_dispatch", "success", "2026-12-22T13:00:00Z")], lambda run: half),
                      "one medium published and one not is no published ISO")
        cancelled_half = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "success"}]},
                          {"name": "ISO (fieldkit)", "steps": [{"name": "Sign and publish", "conclusion": "cancelled"}]}]
        kinds["2026-12-22T14:00:00Z"] = cancelled_half
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("schedule", "cancelled", "2026-12-22T14:00:00Z")], jobs_of),
                      "cancelled after one medium published: a half-published ISO, whatever an older run did")
        kinds["2026-12-22T15:00:00Z"] = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "skipped"}]}]
        self.assertEqual(schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                           iso("schedule", "cancelled", "2026-12-22T15:00:00Z")], jobs_of), "",
                         "cancelled before any publish step started: the run before it stands")
        kinds["2026-12-22T16:00:00Z"] = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "cancelled"}]}]
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("schedule", "cancelled", "2026-12-22T16:00:00Z")], jobs_of),
                      "a publish step cancelled while it ran may have uploaded part of it")
        rerun = {**iso("schedule", "cancelled", "2026-12-20T10:00:00Z"), "run_started_at": "2026-12-22T17:00:00Z", "run_attempt": 2}
        kinds["2026-12-20T10:00:00Z"] = cancelled_half
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"), rerun], jobs_of),
                      "a re-run of an older run counts by when it ran, not when that run was made")
        kinds["2026-12-22T18:00:00Z"] = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": None, "started_at": "2026-12-22T18:05:00Z"}]}]
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("schedule", "cancelled", "2026-12-22T18:00:00Z")], jobs_of),
                      "a publish step that started and never concluded may have uploaded part of it")
        two_attempts = [{"name": "ISO (profile)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success"}]},
                        {"name": "ISO (fieldkit)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "failure"}]},
                        {"name": "ISO (profile)", "run_attempt": 2, "steps": [{"name": "Sign and publish", "conclusion": "skipped"}]},
                        {"name": "ISO (fieldkit)", "run_attempt": 2, "steps": []}]
        kinds["2026-12-22T19:00:00Z"] = two_attempts
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            {**iso("schedule", "cancelled", "2026-12-22T19:00:00Z"), "run_attempt": 2}], jobs_of),
                      "half published in attempt 1, attempt 2 cancelled early: still a half-published ISO")
        # an older run, both media published, then only one medium re-run (and published) after a newer run failed
        kinds["2026-12-22T20:00:00Z"] = [{"name": "ISO (profile)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success"}]},
                                         {"name": "ISO (fieldkit)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success"}]},
                                         {"name": "ISO (profile)", "run_attempt": 2, "steps": [{"name": "Sign and publish", "conclusion": "success"}]}]
        older_rerun = {**iso("schedule", "success", "2026-12-22T20:00:00Z"), "run_started_at": "2026-12-23T02:00:00Z", "run_attempt": 2}
        self.assertIn("without its ISO", schedule.iso_red([older_rerun, iso("schedule", "failure", "2026-12-22T21:00:00Z")], jobs_of),
                      "a newer run that failed stands, whatever an older run's re-run did since")
        self.assertEqual(schedule.iso_red([older_rerun], jobs_of), "", "a medium re-run counts with the other's earlier success")
        desktop_only = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "success"}]}]
        kinds["2026-12-23T00:00:00Z"] = desktop_only
        media = {"ISO (profile)", "ISO (fieldkit)"}
        self.assertIn("without its ISO", schedule.iso_red([iso("workflow_dispatch", "success", "2026-12-23T00:00:00Z")], jobs_of, media),
                      "a build that left out a medium main makes isn't a published ISO")
        self.assertEqual(schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z")], jobs_of, media), "")
        self.assertEqual(schedule.iso_media(schedule.ROOT), media, "the media are iso/'s profiles, as iso.yml names its jobs")
        cut_import = [{"name": "Move a Release's ISO parts to the bucket", "steps": [{"name": "Join, verify, publish, then remove the parts",
                                                                                     "conclusion": "cancelled"}]}]
        kinds["2026-12-23T01:00:00Z"] = cut_import
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("workflow_dispatch", "cancelled", "2026-12-23T01:00:00Z")], jobs_of, media),
                      "an import of a release's ISO cancelled while it uploaded counts")
        # the newest green run re-ran only its finish job after an older run's re-run half-published
        green = [{"name": "ISO (profile)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success", "started_at": "2026-12-23T03:00:00Z"}]},
                 {"name": "ISO (fieldkit)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success", "started_at": "2026-12-23T03:00:00Z"}]},
                 {"name": "finish", "run_attempt": 2, "steps": []}]
        half = [{"name": "ISO (profile)", "run_attempt": 2, "steps": [{"name": "Sign and publish", "conclusion": "failure", "started_at": "2026-12-23T05:00:00Z"}]},
                {"name": "ISO (fieldkit)", "run_attempt": 1, "steps": [{"name": "Sign and publish", "conclusion": "success", "started_at": "2026-12-22T01:00:00Z"}]}]
        kinds["2026-12-23T02:00:00Z"], kinds["2026-12-22T00:30:00Z"] = green, half
        runs = [{**iso("schedule", "success", "2026-12-23T02:00:00Z"), "run_started_at": "2026-12-23T06:00:00Z", "run_attempt": 2},
                {**iso("schedule", "failure", "2026-12-22T00:30:00Z"), "run_started_at": "2026-12-23T04:50:00Z", "run_attempt": 2}]
        self.assertIn("without its ISO", schedule.iso_red(runs, jobs_of, media),
                      "the run that last uploaded half an ISO stands, whatever a later finish-only re-run of a green one did")
        kinds["2026-12-23T07:00:00Z"] = by_hand_off
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("schedule", "success", "2026-12-23T07:00:00Z")], jobs_of, media),
                      "a scheduled run always publishes: one that skipped publishing is a broken path, not a skip")
        kinds["2026-12-23T08:00:00Z"] = []
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                                            iso("schedule", "skipped", "2026-12-23T08:00:00Z")], jobs_of, media),
                      "a scheduled run skipped whole published nothing either")
        self.assertEqual(schedule.iso_red([iso("schedule", "success", "2026-12-22T11:00:00Z"),
                                           iso("workflow_dispatch", "success", "2026-12-23T07:00:00Z")], jobs_of, media), "",
                         "a by-hand build with publish off is passed over")
        missing = [{"name": "ISO (profile)", "steps": [{"name": "Sign and publish", "conclusion": "success"}]}, {"name": "ISO (fieldkit)", "steps": []}]
        self.assertIn("without its ISO", schedule.iso_red([iso("schedule", "success", "2026-12-22T13:00:00Z")], lambda run: missing))
        self.assertIn("lately", schedule.iso_red([iso("push", "success")], jobs_of))
        due, reason = schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc(iso_red="the newest ISO build ... without its ISO"))
        self.assertFalse(due)
        self.assertIn("without its ISO", reason)

    def test_the_48_hour_line(self):
        published = at("2026-12-23T18:30:00")
        self.assertTrue(schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc(published=published))[0])
        self.assertFalse(schedule.stable_decision(FRIDAY_STABLE, "schedule", self.rc(published=published + datetime.timedelta(minutes=1)))[0])


def run(name, conclusion="success", status="completed", created="2026-12-21T22:00:00Z", attempt=1, wid=None, branch="main"):
    return {"name": name, "workflow_id": wid or hash(name), "status": status, "conclusion": conclusion, "created_at": created,
            "run_attempt": attempt, "html_url": f"https://example.invalid/{name}", "head_branch": branch}


class WhatGitHubSays(unittest.TestCase):
    def test_a_commit_is_green_only_when_every_newest_run_passed(self):
        sha = "a" * 40
        self.assertEqual(schedule.runs_red([], sha), ["no CI run on aaaaaaa"])
        self.assertEqual(schedule.runs_red([run("packages"), run("release", "failure")], sha), [], "the release workflows don't count")
        self.assertEqual(schedule.runs_red([run("packages", "failure"), run("packages", created="2026-12-21T23:00:00Z")], sha), [],
                         "a later run of the same workflow stands")
        self.assertEqual(len(schedule.runs_red([run("packages", None, "in_progress")], sha)), 1, "still running isn't green")
        self.assertEqual(len(schedule.runs_red([run("packages", "cancelled")], sha)), 1, "cancelled isn't green")
        by_hand = {**run("packages", created="2026-12-21T23:00:00Z"), "event": "workflow_dispatch"}
        self.assertEqual(len(schedule.runs_red([run("packages", "failure"), by_hand], sha)), 1, "a run by hand never stands for a push run")
        tag_run = {**run("packages", created="2026-12-21T23:00:00Z", branch="v0.1.10-rc1")}
        self.assertEqual(len(schedule.runs_red([run("packages", "failure"), tag_run], sha)), 1, "main's run and the tag's are each counted")

    def test_a_rollback_is_a_successful_publish_of_an_older_tag(self):
        tag = "v0.1.10-rc2"
        self.assertEqual(schedule.rolled_back(tag, [run("packages", branch="main"), run("packages", branch=tag),
                                                    run("packages", "skipped", branch="v0.1.9"), run("packages", branch="v0.1.11-rc1")]), "")
        self.assertIn("ran on v0.1.9 again", schedule.rolled_back(tag, [run("packages", "cancelled", branch="v0.1.9")]),
                      "a run cancelled after it published counts")
        self.assertIn("ran on v0.1.9 again", schedule.rolled_back(tag, [run("packages", branch="v0.1.9")]))
        self.assertIn("ran on v0.1.9 again", schedule.rolled_back(tag, [run("packages", "failure", branch="v0.1.9")]),
                      "a run that published, then failed a later job, counts")
        self.assertIn("v0.1.10-rc1", schedule.rolled_back(tag, [run("packages", branch="v0.1.10-rc1")]))

    def test_a_rollback_is_looked_for_on_each_older_release(self):
        from unittest import mock
        tags = ["v0.1.8", "v0.1.9-rc1", "v0.1.9", "v0.1.10-rc1", "v0.1.10-rc2", "v0.1.11-rc1"]
        self.assertEqual(schedule.older_tags("v0.1.10-rc2", tags), ["v0.1.10-rc1", "v0.1.9", "v0.1.9-rc1", "v0.1.8"])
        published = at("2026-12-22T00:00:00")
        rerun = {**run("packages", "failure", branch="v0.1.9", created="2026-12-15T00:00:00Z"), "event": "push", "updated_at": "2026-12-22T03:00:00Z"}
        old = {**run("packages", branch="v0.1.9", created="2026-12-15T00:00:00Z"), "updated_at": "2026-12-15T01:00:00Z"}
        asked = []

        def gh(path, token=None):
            asked.append(path)
            return {"total_count": 2, "workflow_runs": [rerun, old]} if "branch=v0.1.9&" in path else {"total_count": 0, "workflow_runs": []}
        with mock.patch.object(schedule, "gh_json", side_effect=gh):
            self.assertIn("ran on v0.1.9 again", schedule.rollback("v0.1.10-rc2", published, "t", tags), "a re-run made before the release counts")
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: {"total_count": 1, "workflow_runs": [old]}):
            self.assertEqual(schedule.rollback("v0.1.10-rc2", published, "t", tags), "")
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: {"total_count": 150, "workflow_runs": [old]}):
            self.assertIn("than one read takes", schedule.rollback("v0.1.10-rc2", published, "t", tags))

    def test_a_half_cut_newer_vector_candidate_holds(self):
        from unittest import mock
        bromigos = {"name": "bromigOS 0.1.10-rc1", "published_at": "2026-12-21T21:45:00Z", "draft": False}
        for vector_tags, held in ((["v0.1.10-rc1", "v0.2.0-rc1"], True), (["v0.1.10-rc1", "v0.1.10-rc2"], True), (["v0.1.10-rc1"], False),
                                  (["v0.1.10-rc1", "v0.2.0"], "superseded")):
            def tags_of(d, vt=vector_tags):
                return ["v0.1.9"] + (vt if d == "vec" else ["v0.1.10-rc1"])
            with mock.patch.object(schedule, "gh_json", return_value=bromigos), mock.patch.object(schedule.release, "tags", side_effect=tags_of), \
                    mock.patch.object(schedule, "blockers", return_value=[]):
                rc = schedule.candidate(FRIDAY_STABLE, "vec", None, deep=False)
            if held == "superseded":
                self.assertEqual(rc.get("superseded"), "v0.2.0", "a stable release in VECTOR alone supersedes it")
                continue
            self.assertEqual(rc["withdrawn"], held, vector_tags)
            if held:
                self.assertIn("cut stopped half way", rc["withdrawn_why"])

    def test_the_run_asking_is_not_a_release_running(self):
        from unittest import mock
        mine = {"id": 42, "name": "release-promote", "html_url": "u42"}
        other = {"id": 7, "name": "release", "html_url": "u7"}
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: {"workflow_runs": [mine, other] if "release-promote" in p and "in_progress" in p else []}), \
                mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "42"}):
            self.assertEqual(schedule.running_releases(), ["release (u7)"])

    def test_a_failed_read_holds_rather_than_replaces(self):
        self.assertTrue(schedule.unreadable({"rollback": "bromigos-org/bromigOS's packages runs on v0.1.9 couldn't be read (GitHub x: gh exit 1)"}))
        self.assertTrue(schedule.unreadable({"commit_red": ["bromigos-org/vector has more runs on abc1234 than one read takes (150)"]}))
        self.assertFalse(schedule.unreadable({"rollback": "in x: packages.yml ran on v0.1.9 again", "commit_red": ["x: packages failure"]}))
        self.assertFalse(schedule.unreadable(None))

    def test_thursday_holds_on_a_failed_read_in_the_real_decision(self):
        base = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": []}
        cases = [({**base, "blockers": ["bromigos-org/bromigOS's blockers couldn't be read (GitHub x: gh exit 1)"]}, None),
                 ({**base, "published": None, "read_error": "bromigOS's v0.1.10-rc2 GitHub Release couldn't be read"}, None),
                 (base, {**base, "rollback": "bromigos-org/vector's packages runs on v0.1.9 couldn't be read (gh exit 1)", "commit_red": []})]
        for shallow, deep in cases:
            hold = schedule.hold_for(THURSDAY, lambda d, s=shallow, dp=deep: dp if d else s)
            self.assertTrue(hold and hold.get("unread"), shallow)
            due, reason = schedule.rc_decision(THURSDAY, "schedule", SOME, [], [], [], hold)
            self.assertFalse(due)
            self.assertIn("couldn't be read today", reason)
        # a real no stays a no: a blocker means Friday won't promote it, so Thursday cuts
        self.assertIsNone(schedule.hold_for(THURSDAY, lambda d: {**base, "blockers": ["bromigos-org/bromigOS#800"]}))
        # and early in the week nothing is held, whatever was read
        self.assertIsNone(schedule.hold_for(MONDAY, lambda d: cases[0][0]))
        good = schedule.hold_for(THURSDAY, lambda d: {**base, "rollback": "", "commit_red": []})
        self.assertFalse(good.get("unread"))

    def test_the_last_reads_catch_a_late_withdrawal(self):
        from unittest import mock
        rc = {"tag": "v0.1.10-rc1", "stable": False, "published": at("2026-12-21T21:45:00"), "withdrawn": False, "blockers": []}

        def gh(path, token=None):
            if "/issues" in path:
                return []
            if "/actions/" in path:
                return {"total_count": 0, "workflow_runs": []}
            name = "VECTOR 0.1.10-rc1 (withdrawn)" if "/vector/" in path else "bromigOS 0.1.10-rc1"
            return {"name": name, "published_at": "2026-12-21T21:45:00Z", "draft": False}
        with mock.patch.object(schedule, "gh_json", side_effect=gh), mock.patch.object(schedule.release, "tags", return_value=["v0.1.9", "v0.1.10-rc1"]):
            out = schedule.refresh_last(dict(rc), "t", "vec")
        self.assertTrue(out["withdrawn"])
        self.assertIn("VECTOR's v0.1.10-rc1 GitHub Release says so", out["withdrawn_why"])
        self.assertFalse(schedule.stable_decision(FRIDAY_STABLE, "schedule", {**out, "rollback": "", "commit_red": [], "red": []})[0])

        # unpublished meanwhile; republished later (the 48 hours start again); a rollback meanwhile
        def gh2(path, token=None, draft=False, at_="2026-12-21T21:45:00Z"):
            if "/issues" in path:
                return []
            if "/actions/" in path:
                return {"total_count": 1, "workflow_runs": [{"name": "packages", "workflow_id": 1, "status": "completed", "conclusion": "success",
                                                             "created_at": "2026-12-25T10:00:00Z", "updated_at": "2026-12-25T10:00:00Z",
                                                             "html_url": "u", "head_branch": "v0.1.9"}]} if "branch=v0.1.9&" in path else {"total_count": 0, "workflow_runs": []}
            return {"name": "r", "published_at": at_, "draft": draft}
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: gh2(p, t, draft=True)), \
                mock.patch.object(schedule.release, "tags", return_value=["v0.1.9", "v0.1.10-rc1"]):
            self.assertIsNone(schedule.refresh_last(dict(rc), "t")["published"])
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: gh2(p, t, at_="2026-12-24T20:00:00Z")), \
                mock.patch.object(schedule.release, "tags", return_value=["v0.1.9", "v0.1.10-rc1"]):
            out = schedule.refresh_last(dict(rc), "t")
        self.assertEqual(out["published"], at("2026-12-24T20:00:00"))
        self.assertIn("ran on v0.1.9 again", out["rollback"])
        # a first read that failed is never brought back by the last one (its CI checks never ran)
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: gh2(p, t)):
            out = schedule.refresh_last({**rc, "published": None}, "t")
        self.assertIsNone(out["published"])
        self.assertFalse(schedule.stable_decision(FRIDAY_STABLE, "schedule", {**out, "rollback": "", "commit_red": [], "red": []})[0])

    def test_vector_tags_and_a_full_page_of_blockers(self):
        from unittest import mock
        published = at("2026-12-22T00:00:00")
        asked = []
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: asked.append(p) or {"total_count": 0, "workflow_runs": []}):
            schedule.rollback("v0.1.10-rc1", published, "t", tags=["v0.1.9"], vector_tags=["v0.1.9", "v0.1.9-rc9"])
        self.assertIn("repos/bromigos-org/vector/actions/workflows/packages.yml/runs?branch=v0.1.9-rc9&per_page=100", asked)
        self.assertNotIn("repos/bromigos-org/bromigOS/actions/workflows/packages.yml/runs?branch=v0.1.9-rc9&per_page=100", asked)
        full = [{"number": n, "pull_request": {}} for n in range(100)]
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: full if "/bromigOS/" in p else []):
            found = schedule.blockers("t")
        self.assertEqual(found, ["bromigos-org/bromigOS has more open items labelled release-blocker than one read takes (100 or more)"])
        base = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": found}
        self.assertTrue(schedule.hold_for(THURSDAY, lambda d: base).get("unread"), "a full page holds on Thursday")

    def test_no_hold_for_a_candidate_friday_will_refuse(self):
        rc = {"tag": "v0.1.10-rc2", "stable": False, "published": at("2026-12-22T16:30:00"), "withdrawn": False, "blockers": []}
        self.assertIsNotNone(schedule.promotable_by(rc, THURSDAY))
        self.assertIsNone(schedule.promotable_by({**rc, "rollback": "in x: packages.yml published v0.1.9 again"}, THURSDAY))
        self.assertIsNone(schedule.promotable_by({**rc, "commit_red": ["x: packages failure"]}, THURSDAY))


class BlockerEnds(unittest.TestCase):
    """A blocker that names its end ("Holds until: ..."), so nobody has to close it that day."""
    LINE = "Holds until: 2027-01-08 00:00 Pacific"
    END = at("2027-01-08T08:00:00")
    JAN_1, JAN_8 = at("2027-01-01T18:30:00"), at("2027-01-08T18:30:00")

    def issue(self, body, number=929, who="COLLABORATOR"):
        return {"number": number, "body": body, "author_association": who}

    def held(self, body, when, **kw):
        ended = []
        from unittest import mock
        with mock.patch.object(schedule, "gh_json", side_effect=lambda p, t=None: [self.issue(body, **kw)] if "/bromigOS/" in p else []):
            return schedule.blockers("t", when, ended), ended

    def test_it_holds_until_its_end_and_not_after(self):
        body = f"This holds January 1.\r\n\r\n{self.LINE}\r\n\r\nNothing is wrong."
        self.assertEqual(self.held(body, self.JAN_1), (["bromigos-org/bromigOS#929 (until Friday 8 January, 00:00 PST)"], []))
        self.assertEqual(len(self.held(body, self.END - schedule.datetime.timedelta(seconds=1))[0]), 1)
        self.assertEqual(self.held(body, self.END), ([], ["bromigos-org/bromigOS#929 held until Friday 8 January, 00:00 PST"]))
        self.assertEqual(self.held(body, self.JAN_8)[0], [])
        # summer time counts
        self.assertEqual(schedule.holds_until(self.issue("Holds until: 2027-07-02 00:00 Pacific"))[0], at("2027-07-02T07:00:00"))

    def test_without_the_line_it_holds_as_before(self):
        for body in (None, "", "Broken updates.", "It holds until: 2020-01-01 00:00 Pacific"):
            self.assertEqual(self.held(body, self.JAN_8), (["bromigos-org/bromigOS#929"], []), body)

    def test_a_line_that_cannot_be_read_holds(self):
        for line in ("Holds until: January 8", "Holds until: 2027-01-08", "Holds until: 2027-13-08 00:00 Pacific", "Holds until: 2020-01-01 00:00 UTC",
                     "holds until 2020-01-01 00:00 Pacific", "**Holds until: 2020-01-01 00:00 Pacific**", "- Holds until:",
                     "Holds until: 2020-01-01 00:00 Pacific\nHolds until: 2027-06-01 00:00 Pacific"):
            found, ended = self.held(line, self.JAN_8)
            self.assertEqual((len(found), ended), (1, []), line)
            self.assertIn('"Holds until" line', found[0])
            self.assertFalse(schedule.unreadable({"blockers": found}), "a blocker, not a failed read")
        from unittest import mock
        import zoneinfo
        with mock.patch.object(zoneinfo, "ZoneInfo", side_effect=zoneinfo.ZoneInfoNotFoundError("none")):
            self.assertEqual(schedule.holds_until(self.issue(self.LINE))[0], None, "no tz database: no end is guessed")

    def test_only_someone_who_works_here_ends_a_hold(self):
        for who in ("NONE", "CONTRIBUTOR", None):
            self.assertEqual(len(self.held(self.LINE, self.JAN_8, who=who)[0]), 1, who)
        for who in ("OWNER", "MEMBER"):
            self.assertEqual(self.held(self.LINE, self.JAN_8, who=who)[0], [], who)

    def test_the_week_before_counts_with_the_end(self):
        """Without it Wednesday would cut a candidate too young for Friday, though the hold ends in time."""
        from unittest import mock
        def gh(path, token=None):
            if "/issues" in path:
                return [self.issue(self.LINE)] if "/bromigOS/" in path else []
            return {"name": "bromigOS 0.1.10-rc5", "published_at": "2027-01-05T17:00:00Z", "draft": False}
        for now, held in ((at("2027-01-06T15:00:00"), True), (at("2027-01-07T15:00:00"), True), (at("2026-12-30T15:00:00"), False)):
            seen = []
            with mock.patch.object(schedule, "gh_json", side_effect=gh), \
                    mock.patch.object(schedule.release, "tags", side_effect=lambda d: ["v0.1.9", "v0.1.10-rc5"]), \
                    mock.patch.object(schedule, "unreleased", return_value=("v0.1.10-rc5", ["x (#1)"])), mock.patch.object(schedule, "ci_red", return_value=""), \
                    mock.patch.object(schedule, "open_release_prs", return_value=[]), mock.patch.object(schedule, "running_releases", return_value=[]), \
                    mock.patch.object(schedule, "rollback", return_value=""), mock.patch.object(schedule, "commit_red", return_value=[]), \
                    mock.patch.object(schedule, "iso_red", return_value=""), mock.patch.object(schedule.release, "git", return_value="a" * 40), \
                    mock.patch.object(schedule, "next_version", return_value="0.1.10"), mock.patch.object(schedule, "emit", side_effect=lambda **kv: seen.append(kv)):
                schedule.rc_cmd(schedule.argparse.Namespace(now=now.isoformat(), vector=None, event="schedule"))
            self.assertEqual(seen[0]["due"], "0" if held else "1", (now, seen))

    def test_the_stable_step_says_so_and_closes_it(self):
        from unittest import mock
        items = [self.issue(self.LINE), self.issue("Broken.", number=930), self.issue("Holds until: 2027-02-01 00:00 Pacific", number=931)]
        ran = []
        def run(cmd, **kw):
            ran.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        with mock.patch.object(schedule, "gh_json", return_value=items), mock.patch.object(schedule.subprocess, "run", side_effect=run):
            schedule.close_ended(self.JAN_8, dry=True)
            self.assertEqual(ran, [], "a dry run closes nothing")
            schedule.close_ended(self.JAN_1, dry=False)
            self.assertEqual(ran, [], "before the end nothing is closed")
            schedule.close_ended(self.JAN_8, dry=False)
        self.assertEqual([c[:6] for c in ran], [["gh", "issue", "close", "929", "-R", schedule.REPO]])
        self.assertIn("has passed (Friday 8 January, 00:00 PST)", ran[0][-1])
        with mock.patch.object(schedule, "gh_json", side_effect=RuntimeError("GitHub x: gh exit 1")):
            schedule.close_ended(self.JAN_8, dry=False)  # a warning, never a failed step

    def test_the_decision_names_what_ended(self):
        from unittest import mock
        rc = {"tag": "v0.1.10-rc5", "stable": False, "published": at("2027-01-05T17:00:00"), "withdrawn": False, "rollback": "", "commit_red": []}
        def gh(path, token=None):
            if "/issues" in path:
                return [self.issue(self.LINE)] if "/bromigOS/" in path else []
            return {"name": "x", "published_at": "2027-01-05T17:00:00Z", "draft": False}
        for now, due, word in ((self.JAN_8, "1", "no longer holding: bromigos-org/bromigOS#929 held until Friday 8 January, 00:00 PST"),
                               (at("2027-01-07T20:00:00"), "0", "open release blockers: bromigos-org/bromigOS#929 (until Friday 8 January, 00:00 PST)")):
            seen = []
            with mock.patch.object(schedule, "candidate", return_value=dict(rc)), mock.patch.object(schedule, "gh_json", side_effect=gh), \
                    mock.patch.object(schedule, "rollback", return_value=""), mock.patch.object(schedule, "ci_red", return_value=""), \
                    mock.patch.object(schedule, "running_releases", return_value=[]), mock.patch.object(schedule, "emit", side_effect=lambda **kv: seen.append(kv)):
                schedule.stable_cmd(schedule.argparse.Namespace(now=now.isoformat(), vector=None, event="workflow_dispatch"))
            self.assertEqual(seen[0]["due"], due, seen)
            self.assertIn(word, seen[0]["reason"])


class Status(unittest.TestCase):
    def test_sections_are_replaced_one_at_a_time(self):
        body = schedule.status_body("", "rc", "**No candidate**, Monday: nothing merged.")
        self.assertIn("## Next release candidate", body)
        self.assertIn("**No candidate**, Monday: nothing merged.", body)
        self.assertIn("<!-- stable -->\nNot run yet.\n<!-- /stable -->", body)
        body2 = schedule.status_body(body, "stable", "**Promoting**, Friday: v0.1.10-rc1.")
        self.assertIn("**No candidate**, Monday: nothing merged.", body2)
        self.assertIn("**Promoting**, Friday: v0.1.10-rc1.", body2)
        self.assertNotIn("Not run yet", body2)

    def test_line(self):
        line = schedule.status_line("rc", False, "nothing has merged since the last release", "https://example.invalid/r", MONDAY)
        self.assertTrue(line.startswith("**No candidate**, Monday 21 December, 07:00 PST: nothing has merged"), line)
        self.assertTrue(line.endswith("([the run](https://example.invalid/r))"))


PKGBUILD = """pkgname=bromigos-ghost
_commit=bab9f4ed215b3812b4cadb74a306491dcec9e737   # v0.1.23 (2026-12-21)
pkgver=0.1.23
pkgrel=2
source=("ghost-${_commit}.tar.gz::https://github.com/bromigos-org/ghost/archive/${_commit}.tar.gz")
sha256sums=('846db5a1370af780a854ea679fb76852afd1910afb5485582e7132596beea84f')
"""


class GhostPackage(unittest.TestCase):
    def test_bump(self):
        out = schedule.bump_pkgbuild(PKGBUILD, "0.1.24", "a" * 40, "b" * 64, "2026-12-22")
        self.assertIn(f"_commit={'a' * 40}   # v0.1.24 (2026-12-22)\n", out)
        self.assertIn("pkgver=0.1.24\npkgrel=1\n", out)
        self.assertIn(f"sha256sums=('{'b' * 64}')", out)
        self.assertIn('source=("ghost-${_commit}.tar.gz::', out)

    def test_the_real_pkgbuild_has_every_line_it_moves(self):
        path = os.path.join(schedule.ROOT, "packaging/bromigos-ghost/PKGBUILD")
        with open(path) as f:
            text = f.read()
        out = schedule.bump_pkgbuild(text, "9.9.9", "c" * 40, "d" * 64, "2027-01-01")
        for line in (f"_commit={'c' * 40}   # v9.9.9 (2027-01-01)", "pkgver=9.9.9", "pkgrel=1", f"sha256sums=('{'d' * 64}')"):
            self.assertIn(line + "\n", out)
        self.assertIn("_opencode=8.8.8\n", schedule.bump_pkgbuild(text, "9.9.9", "c" * 40, "d" * 64, "2027-01-01", "8.8.8"))

    def test_the_opencode_it_runs_moves_with_ghosts_pin(self):
        with open(os.path.join(schedule.ROOT, "packaging/bromigos-ghost-opencode/PKGBUILD")) as f:
            text = f.read()
        with open(os.path.join(schedule.ROOT, "packaging/bromigos-ghost/PKGBUILD")) as f:
            self.assertEqual(schedule.OPENCODE.search(f.read()).group(1), schedule.PKG_VER.search(text).group(1), "ghost's package asks for exactly this one")
        out = schedule.bump_opencode(text, "8.8.8", "e" * 64, "f" * 64)
        self.assertIn("pkgver=8.8.8\npkgrel=1\n", out)
        self.assertIn(f"sha256sums=('{'e' * 64}'\n            '{'f' * 64}')\n", out)


ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}


class CiWords(unittest.TestCase):
    def test_only_the_table_is_passed_on(self):
        stderr = ("release: o/r: main's CI, each workflow's newest finished run:\n"
                  "  board image      success    f592c84\n"
                  "  mcp standalone   failure    528c760\n"
                  "  X11 session      timed_out  1f44e0c\n"
                  "release: o/r: main's CI is red: mcp standalone: job `t`: AssertionError: secret words. Fix main first\n")
        self.assertEqual(schedule.red_rows(stderr), ["mcp standalone failure at 528c760", "X11 session timed_out at 1f44e0c"])
        self.assertNotIn("secret", " ".join(schedule.red_rows(stderr)))


class Unreleased(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.dir, *args], check=True, capture_output=True, text=True,
                              env=dict(os.environ, **ENV)).stdout.strip()

    def commit(self, subject):
        self.git("commit", "-q", "--allow-empty", "-m", subject)

    def test_merges_since_the_newest_tag(self):
        self.commit("first (#1)")
        self.git("tag", "-a", "v0.1.9", "-m", "v0.1.9")
        self.commit("release: v0.1.10-rc1 (#720)")
        self.git("tag", "-a", "v0.1.10-rc1", "-m", "rc1")
        self.assertEqual(schedule.unreleased(self.dir, "main"), ("v0.1.10-rc1", []))
        self.commit("hw: detect GPUs (#727)")
        self.commit("release: v0.1.10-rc2 (#731)")
        self.assertEqual(schedule.unreleased(self.dir, "main"), ("v0.1.10-rc1", ["hw: detect GPUs (#727)"]))

    def test_the_next_version(self):
        self.commit("first (#1)")
        self.assertEqual(schedule.next_version(self.dir), "patch")
        self.git("tag", "-a", "v0.1.9", "-m", "s")
        self.git("tag", "-a", "v0.1.10-rc1", "-m", "rc")
        self.assertEqual(schedule.next_version(self.dir), "0.1.10")
        self.git("tag", "-a", "v0.2.0-rc1", "-m", "a minor, started by hand")
        self.assertEqual(schedule.next_version(self.dir), "0.2.0")
        self.git("tag", "-a", "v0.2.0", "-m", "promoted")
        self.assertEqual(schedule.next_version(self.dir), "0.2.1")

    def test_vector_tags_count_too(self):
        self.commit("first (#1)")
        self.git("tag", "-a", "v0.1.9", "-m", "s")
        self.git("tag", "-a", "v0.1.10-rc1", "-m", "rc")
        vec = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, vec, True)
        run = lambda *a: subprocess.run(["git", "-C", vec, *a], check=True, capture_output=True, env=dict(os.environ, **ENV))  # noqa: E731
        run("init", "-q", "-b", "main")
        run("commit", "-q", "--allow-empty", "-m", "v")
        run("tag", "-a", "v0.2.0-rc1", "-m", "a cut that stopped after VECTOR")
        self.assertEqual(schedule.next_version(self.dir, vec), "0.2.0")
        run("tag", "-a", "v0.2.0", "-m", "straight to stable, stopped after VECTOR")
        self.assertIn("v0.2.0", schedule.all_tags(self.dir, vec))
        self.assertEqual(schedule.next_version(self.dir, vec), "0.2.1", "after VECTOR's v0.2.0, never a v0.1.10 candidate")

    def test_no_tag_yet(self):
        self.commit("first (#1)")
        self.assertEqual(schedule.unreleased(self.dir, "main"), (None, ["first (#1)"]))


if __name__ == "__main__":
    unittest.main()
