"""The line: every company's work in motion, one line a company (docs/shift.md, "Flow").

Each piece of work is a train at the station it has reached, in the order work meets them:

    Queued -> Picked up -> Coding -> Checks -> Review -> Merge -> Pin -> Live

and what stopped (stuck, or asking a person) waits on the siding under the line. A train is a
session: its ghost, its plain title, its route, how long it has been at its station, and the
GitHub Actions runs on its pull request's head with their jobs (the store's live checks).

    from bromigos_homelab import flowline
    line = flowline.line(doc)     # doc: overview.merge()'s answer (the board's /api/overview)

The station comes from the store's own words and nothing else:

- a session going on now, by its phase (shift.phase_of: the lane, the ledger's phrase, who moves
  next, the attempt's mode): waiting -> Queued, preparing -> Picked up, writing and fixing ->
  Coding, checks -> Checks, review -> Review, merging -> Merge;
- a session whose latest state waits at a step between merged and live (the statistics' `middle`):
  review, merge, or pin, roll, publish and check -> Pin;
- a session the statistics count as fully done this week (`fully_done`) -> Live;
- a card that needs a person: stuck -> the siding, red; a ghost's question -> the siding, amber.

A session is drawn once, the first of those that names it (the siding, then now, then the
middle, then live). Scheduled jobs, VECTOR's own session and work on someone's own computer are
not on the line. Nothing here guesses: a count the store didn't give is None.

Read-only, standard library only. The Lab board (`#room/flow`) and the desktop's Flow panel draw
this same answer, so they always agree.
"""

STATIONS = (
    ("queued", "Queued", "Waiting for a free ghost, an account's reset or its turn"),
    ("picked", "Picked up", "A ghost has picked it up and is reading the ticket"),
    ("coding", "Coding", "A ghost is writing the change, or fixing what the checks or the reviewer found"),
    ("checks", "Checks", "The change's checks run in GitHub Actions"),
    ("review", "Review", "The reviewer is reading the change"),
    ("merge", "Merge", "Approved, and merging"),
    ("pin", "Pin", "Merged: waiting for the lab's pin, the roll-out, the publish or its done-when check"),
    ("live", "Live", "Running where it ships, and its done-when passed (this week)"),
)
STATION_IDS = tuple(s[0] for s in STATIONS)
PHASE_STATION = {"waiting": "queued", "preparing": "picked", "writing": "coding", "fixing": "coding", "checks": "checks",
                 "review": "review", "merging": "merge"}
PHASE_WORD = {"waiting": "Queued", "preparing": "Picking up", "writing": "Writing", "fixing": "Fixing", "checks": "Checks running",
              "review": "In review", "merging": "Merging"}
STEP_STATION = {"review": "review", "merge": "merge", "pin": "pin", "roll": "pin", "publish": "pin", "check": "pin"}
STEP_WORD = {"review": "Waiting for review", "merge": "Waiting to merge", "pin": "Waiting for the lab's pin", "roll": "Rolling out",
             "publish": "Publishing", "check": "Checking its done-when"}
# Work kinds that are on the line (the store's WORK_KINDS less a person's own computer).
WORK_KINDS = ("fleet_task", "review")
RUNNING = ("queued", "in_progress", "waiting", "requested", "pending")
FAILED = ("failure", "timed_out", "startup_failure", "action_required", "cancelled")
MAX_TRAINS = 12                     # trains drawn at one station; the count says the rest


def read(src, now=None):
    """The line for a person's own surface (the desktop's Flow panel): the store's Command Center,
    statistics and live checks through `src` (shift.source(): the person's sign-in), put together
    the way the Lab board's follower does. A store without the statistics or the live checks
    still gives the line from the Command Center. Raises shift's errors for a store that can't be
    read at all."""
    from . import overview as O
    from . import shift as S
    got = {"command": O.clean_command(src.command(days=1))}
    for key, call in (("flow", lambda: O.clean_flow(src.stats(days=O.FLOW_DAYS))), ("checks", lambda: O.clean_checks(src.checks()))):
        try:
            got[key] = call()
        except S.NoCommandCenter:
            pass
    return O.merge([{"got": got}])["flow_line"]


def run_state(run):
    """A run (or a job) in one word: running, queued, passed, failed or skipped."""
    status, end = run.get("status"), run.get("conclusion")
    if status in ("queued", "waiting", "requested", "pending"):
        return "queued"
    if status in RUNNING:
        return "running"
    if end in ("success", "neutral"):
        return "passed"
    if end in FAILED:
        return "failed"
    return "skipped" if end in ("skipped", "stale") else "unknown"


def checks_of(runs):
    """A train's checks: its runs, newest attempt first, with jobs done of jobs and steps done of
    steps over every run, and one word for them all (running while any runs, failed when one
    failed, passed when all passed)."""
    if not runs:
        return None
    jobs = [j for r in runs for j in r.get("jobs") or []]
    words = [run_state(r) for r in runs]
    state = ("running" if "running" in words else "queued" if "queued" in words else "failed" if "failed" in words
             else "passed" if words and all(w in ("passed", "skipped") for w in words) else "unknown")
    steps_total = sum(j.get("steps_total") or 0 for j in jobs)
    return {"state": state, "runs": len(runs), "jobs_done": sum(1 for j in jobs if j.get("status") == "completed"), "jobs_total": len(jobs),
            "steps_done": sum(j.get("steps_done") or 0 for j in jobs), "steps_total": steps_total,
            "failed": [j.get("name") for j in jobs if j.get("conclusion") in FAILED][:6],
            "url": next((r.get("url") for r in runs if run_state(r) in ("running", "queued", "failed") and r.get("url")), None)
            or next((r.get("url") for r in runs if r.get("url")), None)}


def _train(item, station, word, ghost=None, since=None, phase=None, attempt=None, why=None):
    return {"short_id": item.get("short_id"), "title": item.get("title") or item.get("short_id") or "Untitled work",
            "ghost": ghost if ghost is not None else item.get("ghost"), "open": item.get("open"), "station": station, "word": word,
            "since": since, "phase": phase, "attempt": attempt, "why": why, "checks": None}


def line(doc):
    """Every company's line from the board's merged answer: {"stations": [{id, label, hint}],
    "companies": [{company, name, color, stations: [{id, count, trains}], siding, days, runs_running,
    runs_on_line}],
    "runners", "slots", "runs", "checks_state", "flow_state", "checks_as_of"}."""
    doc = doc or {}
    flow = doc.get("flow") or {}
    checks = doc.get("checks") or {}
    runs = sorted(checks.get("runs") or [], key=lambda r: (run_state(r) not in ("running", "queued"), _neg(r.get("updated_at"))))
    by_route = {}
    for r in runs:
        if r.get("open"):
            by_route.setdefault(r["open"], []).append(r)
    out = []
    for c in doc.get("companies") or []:
        slug = c.get("slug")
        seen, stations, siding = set(), {s: [] for s in STATION_IDS}, []

        def put(train, at):
            key = train.get("open") or train.get("short_id")
            if not key or key in seen:
                return
            seen.add(key)
            at.append(train)

        for n in doc.get("needs_you") or []:
            if n.get("company") != slug or n.get("kind") not in ("stuck", "request") or not n.get("open"):
                continue
            put(_train(n, "siding", "Stuck" if n["kind"] == "stuck" else "Asks you", since=n.get("at"), phase="stuck" if n["kind"] == "stuck" else "asks",
                       why=n.get("why") or n.get("plain")), siding)
        for n in doc.get("now") or []:
            st = PHASE_STATION.get(n.get("phase"))
            if n.get("company") != slug or st is None or n.get("kind") not in WORK_KINDS:
                continue
            put(_train(n, st, PHASE_WORD[n["phase"]], since=n.get("since"), phase=n["phase"], attempt=(n.get("attempt") or {}).get("number")),
                stations[st])
        for step, items in (flow.get("middle") or {}).items():
            st = STEP_STATION.get(step)
            for item in items or []:
                if item.get("company") == slug and st:
                    put(_train(item, st, STEP_WORD[step], phase=step), stations[st])
        for item in flow.get("fully_done") or []:
            if item.get("company") == slug:
                put(_train(item, "live", "Live"), stations["live"])
        for train in [t for at in stations.values() for t in at] + siding:
            train["checks"] = checks_of(by_route.get(train.get("open")) or [])
        days = [{k: d.get(k) for k in ("day", "started", "merged", "live", "partial")} for d in flow.get("days") or [] if d.get("company") == slug]
        mine = [r for r in runs if r.get("company") == slug]
        on_line = {t.get("open") for at in stations.values() for t in at} | {t.get("open") for t in siding}
        out.append({"company": slug, "name": c.get("name") or slug, "color": c.get("color"),
                    "stations": [{"id": s, "count": len(stations[s]), "trains": stations[s][:MAX_TRAINS]} for s in STATION_IDS],
                    "siding": siding[:MAX_TRAINS], "siding_count": len(siding), "days": days,
                    "runs_running": sum(1 for r in mine if run_state(r) in ("running", "queued")),
                    # of those, the runs for work on this line (the rest are pull requests no ghost on it opened)
                    "runs_on_line": sum(1 for r in mine if run_state(r) in ("running", "queued") and r.get("open") in on_line - {None})})
    return {"stations": [{"id": i, "label": label, "hint": hint} for i, label, hint in STATIONS], "companies": out,
            "runners": flow.get("runners") or [], "slots": flow.get("slots") or {"in_use": None, "capacity": None},
            "runs": [dict(r, state=run_state(r), jobs=[dict(j, state=run_state(j)) for j in r.get("jobs") or []]) for r in runs],
            "flow_state": flow.get("state") or "absent", "checks_state": checks.get("state") or "absent",
            "checks_as_of": checks.get("as_of") or [], "flow_as_of": flow.get("as_of") or []}


def _neg(iso):
    """Newest first in an ascending sort: an ISO time's characters turned around."""
    return "".join(chr(0x10FFFF - ord(ch)) for ch in (iso or ""))
