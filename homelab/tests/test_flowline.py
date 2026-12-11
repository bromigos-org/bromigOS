"""The line (bromigos_homelab.flowline, docs/shift.md "Flow"): the store's statistics and live checks
cleaned by overview.clean_flow and clean_checks, put together by overview.merge, and each piece of
work put at one station by the store's own words."""

import unittest

from bromigos_homelab import flowline as F
from bromigos_homelab import overview as O

CO = [{"slug": "acme", "name": "Acme", "role": "owner", "color": 2}]
S1, S2, S3, S4, S5 = ("ses_" + c * 26 for c in "abcde")


def now_item(sid, phrase, lane="working", kind="fleet_task", mode="new"):
    return {"company": "acme", "session_id": sid, "short_id": "GS-1", "title": f"Work {sid[-1]}", "kind": kind, "lane": lane, "phrase": phrase,
            "next_actor": "ghost", "since": "2026-12-10T10:00:00Z", "attempt": {"number": 2, "mode": mode}, "ghost": {"id": "builder"},
            "open": f"/c/acme/s/{sid}"}


def item(sid, n=9):
    return {"kind": "session", "company": "acme", "session_id": sid, "short_id": f"GS-{n}", "title": f"Item {sid[-1]}", "open": f"/c/acme/s/{sid}"}


def stats():
    return {"companies": CO,
            "flow": {"state": "ok", "series": [{"at": "2026-12-09", "company": "acme", "partial": False, "worked_on": {"count": 5}, "fully_done": {"count": 1}},
                                               {"at": "2026-12-09", "company": "other", "worked_on": {"count": 99}}],
                     "middle": {"review": {"items": []}, "merge": {"items": []}, "pin": {"items": [item(S3)]}, "roll": {"items": []},
                                "publish": {"items": []}, "check": {"items": []}},
                     "fully_done": {"count": 1, "items": [item(S4)]}},
            "landed": {"series": [{"at": "2026-12-09", "company": "acme", "count": 3}]},
            "fleet": {"state": "ok", "slots": {"in_use": 1, "capacity": 4},
                      "runners": [{"set": "lane", "label": "acme-agents", "running": 1, "queued": 2, "max": 3, "companies": ["acme"]}],
                      "by_company": [{"company": "acme", "as_of": "2026-12-10T10:00:00Z"}]}}


def run(sid=None, status="in_progress", jobs=None, pr=12):
    return {"company": "acme", "repo": "acme/app", "pr": pr, "pr_url": "https://github.com/acme/app/pull/12", "branch": "fix",
            "head_sha": "0123456789abcdef0123456789abcdef01234567", "session_id": sid, "short_id": "GS-1" if sid else None,
            "title": "Work a" if sid else None, "ghost": {"id": "builder"} if sid else None, "open": f"/c/acme/s/{sid}" if sid else None,
            "run_id": 7, "name": "CI", "display_title": "Fix the thing", "status": status, "conclusion": None, "attempt": 1,
            "started_at": "2026-12-10T10:01:00Z", "updated_at": "2026-12-10T10:02:00Z", "url": "https://github.com/acme/app/actions/runs/7",
            "jobs": jobs if jobs is not None else [{"name": "test", "status": "completed", "conclusion": "success", "steps_done": 5, "steps_total": 5},
                                                   {"name": "lint", "status": "in_progress", "steps_done": 2, "steps_total": 6}]}


def merged(now, needs=(), runs=()):
    cmd = {"companies": CO, "now": list(now), "needs_you": list(needs), "done": []}
    got = {"command": O.clean_command(cmd), "flow": O.clean_flow(stats()),
           "checks": O.clean_checks({"companies": CO, "state": "ok", "runs": list(runs), "by_company": [{"company": "acme", "as_of": "2026-12-10T10:02:00Z"}]})}
    return O.merge([{"got": got}])


def station_of(line, sid):
    for s in line["companies"][0]["stations"]:
        if any(t["open"] == f"/c/acme/s/{sid}" for t in s["trains"]):
            return s["id"]
    return None


class Stations(unittest.TestCase):
    def test_each_phase_has_its_station(self):
        doc = merged([now_item(S1, "Writing the change"), now_item(S2, "Queued · waits for a slot", lane="waiting")])
        line = doc["flow_line"]
        self.assertEqual([s["id"] for s in line["stations"]], list(F.STATION_IDS))
        self.assertEqual(station_of(line, S1), "coding")
        self.assertEqual(station_of(line, S2), "queued")
        self.assertEqual(station_of(line, S3), "pin")       # the statistics' middle: waiting for the lab's pin
        self.assertEqual(station_of(line, S4), "live")      # fully done this week

    def test_a_fix_round_is_coding_and_checks_running_is_checks(self):
        line = merged([now_item(S1, "Fixing what the reviewer found", mode="fix"), now_item(S2, "Checks running")])["flow_line"]
        self.assertEqual(station_of(line, S1), "coding")
        self.assertEqual(station_of(line, S2), "checks")

    def test_scheduled_jobs_are_not_on_the_line(self):
        line = merged([now_item(S1, "Running", kind="schedule")])["flow_line"]
        self.assertIsNone(station_of(line, S1))

    def test_a_session_is_drawn_once_and_stuck_goes_to_the_siding(self):
        need = {"company": "acme", "kind": "stuck", "title": "Work c", "short_id": "GS-3", "open": f"/c/acme/s/{S3}", "at": "2026-12-10T09:00:00Z",
                "why": "out of tries"}
        line = merged([now_item(S1, "Writing")], needs=[need])["flow_line"]
        c = line["companies"][0]
        self.assertIsNone(station_of(line, S3))             # not also at Pin
        self.assertEqual([t["open"] for t in c["siding"]], [f"/c/acme/s/{S3}"])
        self.assertEqual(c["siding"][0]["word"], "Stuck")


class Checks(unittest.TestCase):
    def test_a_trains_checks_count_jobs_and_steps(self):
        line = merged([now_item(S1, "Checks running")], runs=[run(S1)])["flow_line"]
        train = line["companies"][0]["stations"][3]["trains"][0]
        self.assertEqual(train["checks"]["state"], "running")
        self.assertEqual((train["checks"]["jobs_done"], train["checks"]["jobs_total"]), (1, 2))
        self.assertEqual((train["checks"]["steps_done"], train["checks"]["steps_total"]), (7, 11))
        self.assertEqual(line["companies"][0]["runs_running"], 1)
        self.assertEqual(line["companies"][0]["runs_on_line"], 1)

    def test_runs_of_work_off_the_line_are_counted_apart(self):
        line = merged([now_item(S1, "Writing")], runs=[run(S2)])["flow_line"]
        c = line["companies"][0]
        self.assertEqual((c["runs_running"], c["runs_on_line"]), (1, 0))

    def test_runs_of_no_session_are_served_without_one(self):
        line = merged([], runs=[run(None, status="queued", jobs=[], pr=None)])["flow_line"]
        r = line["runs"][0]
        self.assertEqual((r["state"], r["open"], r["display_title"]), ("queued", None, "Fix the thing"))

    def test_links_only_to_github(self):
        bad = dict(run(S1), url="https://evil.example/x", pr_url="javascript:alert(1)")
        r = O.clean_checks({"companies": CO, "runs": [bad]})["runs"][0]
        self.assertEqual((r["url"], r["pr_url"]), ("", ""))

    def test_run_states(self):
        self.assertEqual(F.run_state({"status": "completed", "conclusion": "failure"}), "failed")
        self.assertEqual(F.run_state({"status": "completed", "conclusion": "success"}), "passed")
        self.assertEqual(F.run_state({"status": "waiting"}), "queued")


class Week(unittest.TestCase):
    def test_days_and_runners_come_from_the_statistics(self):
        doc = merged([])
        c = doc["flow_line"]["companies"][0]
        self.assertEqual(c["days"], [{"day": "2026-12-09", "started": 5, "merged": 3, "live": 1, "partial": False}])
        self.assertEqual(doc["flow_line"]["runners"][0]["queued"], 2)
        self.assertEqual(doc["flow_line"]["slots"], {"in_use": 1, "capacity": 4})

    def test_a_store_without_the_routes_leaves_the_line_empty(self):
        doc = O.merge([{"got": {"command": O.clean_command({"companies": CO, "now": [now_item(S1, "Writing")]})}}])
        self.assertEqual(doc["flow_line"]["flow_state"], "absent")
        self.assertEqual(doc["flow_line"]["checks_state"], "absent")
        self.assertEqual(station_of(doc["flow_line"], S1), "coding")


if __name__ == "__main__":
    unittest.main()
