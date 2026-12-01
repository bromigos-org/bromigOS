"""The station on the board (#room/station): the phase every session is drawn by, as the service
computes it (bromigos_homelab.shift.phase_of, put on GET /api/overview's `now` items), and each
room row's phases through the day for the replay (shift.phase_steps). The page's own table
(board/web/lib/station/phases.ts) maps each phase to a place; its tests hold it to this list."""
import re
import subprocess
import sys
import unittest

from common import REPO

from bromigos_homelab import overview as O  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

# Every phrase the fleet's feed writes (agents' scripts/agentlib/feed.py: working_words, WAIT_RULES,
# say(), the stuck and blocked lines, the merge), with the phase each one is.
PHRASES = [
    ("working", "Starting", "ghost", "new", "preparing"),
    ("working", "Writing", "ghost", "new", "writing"),
    ("working", "Working", "ghost", "new", "writing"),
    ("working", "Opening the pull request", "ghost", "new", "writing"),
    ("working", "Writing · fix round 1 of 2", "ghost", "fix", "fixing"),
    ("working", "Writing", "ghost", "fix", "fixing"),
    ("working", "Fixing · round 2", "ghost", "fix", "fixing"),
    ("working", "Fixing", "ghost", "fix", "fixing"),
    ("working", "Checking the change", "ghost", "new", "checks"),
    ("working", "Checking the change · fix round 2 of 2", "ghost", "fix", "checks"),
    ("working", "Checks running", "ghost", "new", "checks"),
    ("working", "Waiting for checks", "ghost", "new", "checks"),
    ("working", "Reviewing", "reviewer", "new", "review"),
    ("working", "Reviewing · gate", "reviewer", "fix", "review"),
    ("working", "Second review", "reviewer", "new", "review"),
    ("working", "Merging", "ghost", "new", "merging"),
    ("waiting", "Queued · no free work slot", "planner", None, "waiting"),
    ("waiting", "Queued · no Claude account is free", "quota", None, "waiting"),
    ("waiting", "Queued · this tick started its share", "planner", None, "waiting"),
    ("waiting", "Queued", "planner", None, "waiting"),
    ("waiting", "Waiting for the reviewer", "reviewer", None, "waiting"),
    ("waiting", "Waiting on its pull request", "reviewer", None, "waiting"),
    ("waiting", "Waiting · something else", "planner", None, "waiting"),
    ("waiting", "Size check · too big", "planner", None, "waiting"),
    ("waiting", "Split · into three", "planner", None, "waiting"),
    ("needs_you", "Stuck · The reviewer has turned down 2 attempts at this issue since `agent-ready` went on", "owner", "fix", "stuck"),
    ("needs_you", "Blocked · it asked a question on the ticket", "owner", None, "stuck"),
    ("needs_you", "Not started · re-apply agent-ready yourself", "owner", None, "asks"),
    ("needs_you", "Ready to merge · mark the draft ready for review", "owner", None, "asks"),
    ("proposed", "Proposed by the lead", "owner", None, "asks"),
    ("done", "Merged", "nobody", None, "done"),
    ("done", "Not merged · closed", "nobody", None, "done"),
]


class PhaseOf(unittest.TestCase):
    def test_every_phrase_the_feed_writes(self):
        for lane, phrase, nxt, mode, want in PHRASES:
            with self.subTest(phrase=phrase, mode=mode):
                self.assertEqual(S.phase_of(lane, phrase, nxt, "fleet_task", mode), want)

    def test_kinds_before_words(self):
        self.assertEqual(S.phase_of("working", "Running", "schedule", "schedule"), "scheduled")
        self.assertEqual(S.phase_of("working", "Planning", "ghost", "assistant"), "lead")
        self.assertEqual(S.phase_of("working", "Editing", "ghost", "interactive"), "elsewhere")
        self.assertEqual(S.phase_of("working", "Printing", None, "machine_job"), "elsewhere")
        self.assertEqual(S.phase_of("working", "Anything", "reviewer", "review"), "review")
        self.assertEqual(S.phase_of("working", "Anything", "reviewer", "fleet_task", "review"), "review")

    def test_anything_else_is_unknown_never_a_guess(self):
        for lane, phrase in (("working", "Calibrating · step 3 of 5"), ("working", ""), (None, None), ("working", "<b>Writing</b>"),
                             ("teleporting", "Writing?"), ("working", "\x1b[31mMerging")):
            with self.subTest(phrase=phrase):
                got = S.phase_of(lane, phrase, "ghost", "fleet_task")
                self.assertIn(got, S.PHASES)
        self.assertEqual(S.phase_of("working", "Calibrating · step 3 of 5", "ghost", "fleet_task"), "unknown")
        self.assertEqual(S.phase_of("working", "", "ghost", "fleet_task"), "unknown")

    def test_every_phase_is_a_known_word(self):
        self.assertEqual(len(set(S.PHASES)), len(S.PHASES))
        for *_, want in PHRASES:
            self.assertIn(want, S.PHASES)

    def test_the_page_has_the_same_list(self):
        """board/web/lib/api/types.ts SHIFT_PHASES is this list, in this order."""
        text = (REPO / "board/web/lib/api/types.ts").read_text()
        page = re.search(r"SHIFT_PHASES = \[([^\]]*)\]", text).group(1)
        self.assertEqual(tuple(re.findall(r'"([a-z]+)"', page)), S.PHASES)


class Overview(unittest.TestCase):
    def test_now_items_carry_their_phase(self):
        doc = O.clean_command({"companies": [{"slug": "example-co", "name": "Example Co"}], "now": [
            {"company": "example-co", "title": "A", "lane": "working", "phrase": "Writing · fix round 1 of 2", "next_actor": "ghost", "kind": "fleet_task",
             "attempt": {"number": 2, "mode": "fix"}, "waiting_on": "reviewer"},
            {"company": "example-co", "title": "B", "lane": "working", "phrase": "Running", "next_actor": "schedule", "kind": "schedule"},
            {"company": "example-co", "title": "C", "lane": "working", "phrase": "Doing <b>it</b>", "kind": "fleet_task", "waiting_on": "the moon"}]})
        self.assertEqual([n["phase"] for n in doc["now"]], ["fixing", "scheduled", "unknown"])
        self.assertEqual([n["waiting_on"] for n in doc["now"]], ["reviewer", None, None])


class Steps(unittest.TestCase):
    def test_the_days_phases_one_per_change(self):
        ev = lambda t, typ, **p: {"type": typ, "occurred_at": f"2026-11-30T{t}:00Z", "payload": p}
        evs = [ev("09:00", "session.opened"), ev("09:01", "attempt.started", mode="new"),
               ev("09:02", "state.changed", lane="working", phrase="Starting"),
               ev("09:10", "state.changed", lane="working", phrase="Writing"),
               ev("09:20", "state.changed", lane="working", phrase="Writing"),            # the same phase again: one step
               ev("10:00", "state.changed", lane="working", phrase="Checks running"),
               ev("10:20", "review.verdict", verdict="request_changes"),
               ev("10:21", "attempt.started", mode="fix"),
               ev("10:22", "state.changed", lane="working", phrase="Writing"),            # in a fix attempt: fixing
               ev("11:00", "state.changed", lane="working", phrase="Merging"),
               ev("11:05", "pr.merged"), {"type": "state.changed", "occurred_at": "not a time", "payload": {}}]
        self.assertEqual([(s["at"][11:16], s["phase"]) for s in S.phase_steps("fleet_task", evs)],
                         [("09:02", "preparing"), ("09:10", "writing"), ("10:00", "checks"), ("10:22", "fixing"), ("11:00", "merging"), ("11:05", "done")])

    def test_the_station_sample_is_current(self):
        """board/web/tests/contract/station-*.json, the station's sample fixtures' source, are what this code makes."""
        r = subprocess.run([sys.executable, str(REPO / "board/web/scripts/make-station-contract.py"), "--check"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
