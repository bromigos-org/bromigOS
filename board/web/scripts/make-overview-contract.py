#!/usr/bin/env python3
"""Writes tests/contract/overview.json: GET /api/overview as the service answers it, made by the
service's own code (bromigos_homelab.overview's read and merge, as bromigos_labjobs.
overview_document puts them together) from the repository's placeholder data: the session
store's four service-port answers for two example companies (homelab/tests/fixtures/shift/
overview.json). make-fixtures.mjs builds the page's Command Center fixtures from it;
board/tests/test_overview.py checks it is what the code makes today.

  python3 board/web/scripts/make-overview-contract.py [--check]
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "board/web/tests/contract/overview.json"
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
for p in (REPO / "lib", REPO / "homelab" / "lib"):
    sys.path.insert(0, str(p))


# The store's card and purpose line (agents #280, docs/sessions.md "Cards" and "Purpose") on the
# Command Center's items, as its card_for_request and card_for_session build them: placeholder
# words, added here and not to the shared fixture, which other suites count.
CARDS = {
    "Q-41": {"what": "The trailer's music", "why_you": "The demo goes out Friday, and the trailer has no music yet.",
             "checked": "The in-house score fits the trailer's length.", "pick_why": "It's ready now and costs nothing."},
    "Q-7": {"what": "Add the job Stale Linear tickets?", "why_you": "A scheduled job changes only with your yes.",
            "checked": "It reads the tracker only and files nothing.", "pick_why": "Stale tickets pile up between plannings."},
}
STUCK_CARD = {"what": "Stopped after its fix rounds: two checks still fail.",
              "why_you": "Whether to spend more tries on it, hand it over or drop it is your call.",
              "checked": "Builder · Max tried 2 times; the checks failed 4 times.",
              "pick": {"choice": "handoff", "label": "Hand to the coordinator",
                       "why": "It used up its fix rounds; the coordinator can see why the checks fail."},
              "choices": [{"id": "retry_narrow", "label": "Try again, narrower", "does": "One more try with a narrower brief.", "kind": "retry_narrow"},
                          {"id": "handoff", "label": "Hand to the coordinator", "does": "The coordinator decides how to finish it.", "kind": "handoff"},
                          {"id": "drop", "label": "Drop it", "does": "Closes the ticket and its branch.", "kind": "drop"}]}
PURPOSE = {"GS-199": ("Sprites stay still on resize.", "Stopped: two checks fail.", 50, "model")}


# The statistics and the live checks (agents' /v1/svc/stats and /v1/svc/checks) for Flow
# (docs/shift.md "Flow"): placeholder numbers and titles, added here and not to the shared fixture.
FLOW_DAYS = ["2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
FLOW_STARTED = {"example-co": [6, 9, 4, 0, 2, 12, 7], "example-labs": [3, 1, 5, 6, 0, 0, 4]}
FLOW_MERGED = {"example-co": [2, 5, 3, 0, 1, 6, 2], "example-labs": [1, 0, 2, 4, 0, 0, 1]}
FLOW_LIVE = {"example-co": [1, 3, 2, 0, 1, 4, 1], "example-labs": [0, 0, 1, 3, 0, 0, 0]}


def _ses(c):
    return "ses_" + "f" * 25 + c


def flow_stats():
    series = [{"at": d, "company": co, "partial": d == FLOW_DAYS[-1], "worked_on": {"count": FLOW_STARTED[co][i]},
               "fully_done": {"count": FLOW_LIVE[co][i]}} for co in FLOW_STARTED for i, d in enumerate(FLOW_DAYS)]
    landed = [{"at": d, "company": co, "count": FLOW_MERGED[co][i]} for co in FLOW_MERGED for i, d in enumerate(FLOW_DAYS)]
    item = lambda co, c, n, title: {"kind": "session", "company": co, "session_id": _ses(c), "short_id": f"GS-{n}", "title": title,
                                    "open": f"/c/{co}/s/{_ses(c)}"}
    return {"schema": "bromigos.stats/1", "companies": [{"slug": "example-co"}, {"slug": "example-labs"}],
            "flow": {"state": "ok", "series": series,
                     "middle": {"review": {"items": []}, "merge": {"items": [item("example-co", "1", 301, "Tidy the settings page")]},
                                "pin": {"items": [item("example-labs", "2", 302, "Faster sprite atlas")]}, "roll": {"items": []},
                                "publish": {"items": []}, "check": {"items": []}},
                     "fully_done": {"count": 2, "items": [item("example-co", "3", 303, "Sign-up confirm link"),
                                                          item("example-labs", "4", 304, "Level select on phones")]}},
            "landed": {"series": landed},
            "fleet": {"state": "ok", "slots": {"in_use": 2, "capacity": 6}, "by_company": [{"company": "example-co", "as_of": "2026-11-30T17:59:00Z"}],
                      "runners": [{"set": "lane", "label": "example-agents", "running": 2, "queued": 1, "max": 3, "companies": ["example-co", "example-labs"]}]}}


def flow_checks():
    job = lambda name, status, conclusion, done, total: {"name": name, "status": status, "conclusion": conclusion, "steps_done": done, "steps_total": total,
                                                         "started_at": "2026-11-30T17:52:00Z", "completed_at": None}
    return {"schema": "bromigos.checks/1", "companies": [{"slug": "example-co"}, {"slug": "example-labs"}], "state": "ok",
            "by_company": [{"company": "example-co", "as_of": "2026-11-30T17:59:30Z"}],
            "runs": [{"company": "example-labs", "repo": "example-labs/game", "pr": 88, "pr_url": "https://github.com/example-labs/game/pull/88",
                      "branch": "ghost/sprites", "head_sha": "a1b2c3d", "session_id": "ses_aaaaaaaaaaaaaaaaaaaaaaaa3b", "short_id": None,
                      "title": None, "ghost": {"id": "builder"}, "open": "/c/example-labs/s/ses_aaaaaaaaaaaaaaaaaaaaaaaa3b",
                      "run_id": 9001, "name": "CI", "display_title": "Sprites stay still on resize", "status": "in_progress", "conclusion": None,
                      "attempt": 1, "started_at": "2026-11-30T17:52:00Z", "updated_at": "2026-11-30T17:58:00Z",
                      "url": "https://github.com/example-labs/game/actions/runs/9001",
                      "jobs": [job("lint", "completed", "success", 4, 4), job("unit", "completed", "success", 7, 7),
                               job("build", "in_progress", None, 3, 8), job("e2e", "queued", None, 0, 6)]},
                     {"company": "example-co", "repo": "example-co/site", "pr": None, "pr_url": None, "branch": "main", "head_sha": "d4e5f6a",
                      "session_id": None, "short_id": None, "title": None, "ghost": None, "open": None, "run_id": 9002, "name": "Deploy",
                      "display_title": "Deploy the site", "status": "queued", "conclusion": None, "attempt": 1,
                      "started_at": None, "updated_at": "2026-11-30T17:59:00Z", "url": "https://github.com/example-co/site/actions/runs/9002",
                      "jobs": []}]}


def merge_line():
    repo = "example-co/app"
    url = f"https://github.com/{repo}"
    return {"state": "ok", "company": "example-co", "as_of": "2026-11-30T18:00:00Z", "repos": [
        {"repo": repo, "name": "app", "branch": "main", "build": 3, "age_s": 30,
         "entries": [
             {"number": 51, "title": "Retry the upload when the bucket answers 503", "doing": "testing", "verdict": "pending",
              "testing_s": 1320, "waited_s": 1800, "pr_url": url + "/pull/51", "checks_url": url + "/pull/51/checks",
              "work": {"ghost": {"id": "builder"}, "open": "/c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaaba7"},
              "runs": [{"name": "Unit tests", "status": "completed", "conclusion": "success", "waited_s": 120, "ran_s": 960,
                        "url": url + "/actions/runs/51"},
                       {"name": "Upload", "status": "in_progress", "running": True, "waited_s": 60, "ran_s": 1260}]},
             {"number": 52, "title": "Cache the parser tables", "doing": "testing", "verdict": "green", "testing_s": 720,
              "work": {"ghost": {"id": "builder"}}, "runs": [{"name": "Lint", "status": "completed", "conclusion": "success",
                                                             "waited_s": 30, "ran_s": 90}]},
             {"number": 53, "title": "Name the reviewer in the receipt", "doing": "waiting", "front": True, "waited_s": 540,
              "work": {"ghost": {"id": "writer"}}, "pr_url": url + "/pull/53"},
             {"number": 54, "title": "Split the nightly job in two", "doing": "deferred", "waited_s": 420}],
         "events": [{"number": 50, "title": "Read the config once at start", "what": "merged", "at": "2026-11-30T17:49:00Z",
                     "work": {"ghost": {"id": "builder"}}, "pr_url": url + "/pull/50"},
                    {"number": 49, "title": "Move the export button", "what": "dequeued", "at": "2026-11-30T17:30:00Z",
                     "work": {"ghost": {"id": "designer"}}, "why": "Unit tests=FAILURE; failing: test_export_menu"}]},
        {"repo": "example-co/site", "name": "site", "branch": "main", "build": 2, "shadow": True, "age_s": 60}]}


def with_cards(store):
    """The shared fixture with the store's cards and purpose lines added."""
    cmd = store["command"]
    for n in cmd["needs_you"]:
        if n.get("short_id") in PURPOSE:
            goal, state, stage, by = PURPOSE[n["short_id"]]
            n["purpose"] = {"goal": goal, "state": state, "stage": stage, "by": by, "updated_at": "2026-11-30T17:00:00Z"}
        q = n.get("request") or {}
        if q.get("short_id") in CARDS:
            c = CARDS[q["short_id"]]
            chosen = next(o for o in q["options"] if o["id"] == q["recommendation"])
            n["card"] = q["card"] = {"what": c["what"], "why_you": c["why_you"], "checked": c["checked"],
                                     "pick": {"choice": chosen["id"], "label": chosen["label"], "why": c["pick_why"]},
                                     "choices": [{"id": o["id"], "label": o["label"], "does": o.get("effect"), "kind": o.get("kind")}
                                                 for o in q["options"]]}
        if n.get("kind") == "stuck":
            n["card"] = STUCK_CARD
    store["stats"], store["checks"] = flow_stats(), flow_checks()
    store["line"] = merge_line()
    return store


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import tempfile
    import bromigos_labjobs as L
    from bromigos_homelab import overview as O
    store = with_cards(json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text()))
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(store, tmp)
    tmp.close()
    got = O.read(O.FixtureSource(tmp.name), ["example-co", "example-labs"], NOW)
    os.unlink(tmp.name)
    ms = int(NOW.timestamp() * 1000)
    health = [{"company": c, "state": "ok", "ever_read": True, "last_ok_at": ms, "checked_at": ms, "words": ""} for c in ("example-co", "example-labs")]
    merged = O.merge([{"got": got}])
    # as overview_document adds them: example-co's [[shift]] names a projects view, example-labs' doesn't
    views = {"example-co": "https://tracker.example.com/example-co/projects/views/projects"}
    merged["projects"] = [dict(p, url=views.get(p["company"], "")) for p in merged["projects"]]
    return dict(merged, schema=L.SCHEMA, configured=True, available=True, read_at=ms, errors={}, following=True, health=health)


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(REPO)} is stale: run board/web/scripts/make-overview-contract.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
