"""Which running ghosts have gone quiet (bromigos_homelab.overview.ghost_status): a ghost of the
Lab board's crew with work going on (`now` above 0) whose last activity (`last_seen_at`) is older
than the stale threshold is "gone quiet"; inside it, "working"; with nothing going on, "idle".
The crew rows are the store's crew answer as clean_crew() keeps it (the store's fields,
homelab/tests/fixtures/shift/overview.json, the same fixture the board's tests read).

The stale threshold is 30 minutes. That number is the requirement, taken from this ticket's acceptance
contract (bromigOS#710, behaviour 1: "older than the 30-minute stale threshold is 'gone quiet'"). It is
written here as literal minutes and seconds and never read from overview.QUIET_AFTER, so these tests
fail if the code's threshold moves away from 30 minutes in either direction."""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "homelab/lib"))

from bromigos_homelab import overview as O  # noqa: E402

FIXTURE = json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text())
AT = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)      # the fixture's generated_at


def ghost(now, seen):
    return {"company": "example-co", "ghost": "builder", "now": now, "last_seen_at": seen}


def ago(minutes):
    return (AT - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


class GhostStatus(unittest.TestCase):
    def test_a_running_ghost_past_the_threshold_has_gone_quiet(self):
        self.assertEqual(O.ghost_status(ghost(1, ago(31)), AT), "gone quiet")
        self.assertEqual(O.ghost_status(ghost(2, ago(240)), AT), "gone quiet")

    def test_a_running_ghost_inside_the_threshold_is_working(self):
        self.assertEqual(O.ghost_status(ghost(1, ago(2)), AT), "working")
        self.assertEqual(O.ghost_status(ghost(1, ago(29)), AT), "working")

    def test_the_threshold_itself(self):
        self.assertEqual(O.ghost_status(ghost(1, ago(30)), AT), "working", "exactly at the threshold is not yet older")
        self.assertEqual(O.ghost_status(ghost(1, ago(30.5)), AT), "gone quiet", "half a minute past it is")
        self.assertEqual(O.ghost_status(ghost(1, ago(10)), AT, quiet_after=timedelta(minutes=5)), "gone quiet")

    def test_the_required_30_minutes_to_the_second(self):
        # the requirement, in literal seconds: one second inside 30 minutes is working, one past is gone quiet
        def secs(n):
            return (AT - timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(O.ghost_status(ghost(1, secs(30 * 60 - 1)), AT), "working")
        self.assertEqual(O.ghost_status(ghost(1, secs(30 * 60)), AT), "working")
        self.assertEqual(O.ghost_status(ghost(1, secs(30 * 60 + 1)), AT), "gone quiet")

    def test_a_ghost_with_nothing_running_is_idle_however_old(self):
        self.assertEqual(O.ghost_status(ghost(0, ago(600)), AT), "idle")
        self.assertEqual(O.ghost_status(ghost(0, None), AT), "idle")

    def test_no_last_activity_is_unknown_never_a_guess(self):
        self.assertEqual(O.ghost_status(ghost(1, None), AT), "unknown")
        self.assertEqual(O.ghost_status(ghost(1, "yesterday"), AT), "unknown")

    def test_activity_ahead_of_the_clock_is_working(self):
        # the store's clock a little ahead of the board's
        self.assertEqual(O.ghost_status(ghost(1, ago(-3)), AT), "working")

    def test_the_clock_defaults_to_now(self):
        fresh = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(O.ghost_status(ghost(1, fresh)), "working")
        self.assertEqual(O.ghost_status(ghost(1, "2020-01-01T00:00:00Z")), "gone quiet")


class FromTheCrew(unittest.TestCase):
    def test_each_ghost_of_the_cleaned_crew(self):
        crew = O.clean_crew(FIXTURE["crew"])
        got = {(g["company"], g["ghost"]): s for g, s in O.crew_status(crew, AT)}
        # the tester's running work last moved at 17:12, 48 minutes before: it has gone quiet
        self.assertEqual(got[("example-co", "tester")], "gone quiet")
        # ci_doctor (17:57) and example-labs' builder (17:38) are at work
        self.assertEqual(got[("example-co", "ci_doctor")], "working")
        self.assertEqual(got[("example-labs", "builder")], "working")
        # nothing running: idle, however long ago they were seen
        self.assertEqual(got[("example-co", "vector")], "idle")
        self.assertEqual(got[("example-labs", "scout")], "idle")
        self.assertEqual(len(got), len(crew["crew"]))

    def test_no_crew(self):
        self.assertEqual(O.crew_status(None, AT), [])
        self.assertEqual(O.crew_status({"crew": []}, AT), [])


if __name__ == "__main__":
    unittest.main()
