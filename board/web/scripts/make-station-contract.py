#!/usr/bin/env python3
"""Writes tests/contract/station-overview.json and tests/contract/station-shift.json: GET
/api/overview and GET /api/shift as the service answers them, made by the service's own code
(bromigos_homelab.overview's read and merge, bromigos_homelab.shift.room) from sample data: a day
of two made-up companies, Example Co and Night Block, whose ghosts are at every kind of work at
once (every phase the store can send, a request, a stuck ticket, a failed run and something the
page doesn't know). The station's sample fixtures (make-fixtures.mjs: station, station-down,
station-never) and its tests are built from these; the page labels them sample data.

Every session's events run through the day, so the station's replay has a day to play, and its
state now is the last of them: the Command Center's answer is made from the same sessions, as the
store makes it (agents' sessions/overview.py _command_one).

  python3 board/web/scripts/make-station-contract.py [--check]
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT_OV = REPO / "board/web/tests/contract/station-overview.json"
OUT_SH = REPO / "board/web/tests/contract/station-shift.json"
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)          # 10:00 in the board tests' zone (Pacific)
for p in (REPO / "lib", REPO / "homelab" / "lib"):
    sys.path.insert(0, str(p))

IDV = "91a5f1aecd434b4f59f59415db0c94fe5296f009"
CO = {"example-co": ("Example Co", 0), "night-block": ("Night Block", 3)}


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def at(h, m=0):
    """A time today, in UTC (the day starts at 08:00 UTC in the tests' zone)."""
    return NOW.replace(hour=h, minute=m)


def ghost(gid):
    return {"id": gid, "roster": "public", "assigned_by": "role", "identity_version": IDV}


# The sessions: (company, number, ghost, title, kind, steps). Each step: (time, phrase or event, lane, next actor, mode).
# A step's phrase is the ledger's own word; "MERGED" ends the session with its pull request merged.
W, C, R, F, M, S, Q = "Writing", "Checks running", "Reviewing · gate", "Writing · fix round 1 of 2", "Merging", "Starting", "Queued · no free work slot"
SESSIONS = [
    ("example-co", 301, "koschei", "Calendar: drag a job to another day", "fleet_task",
     [(at(16, 40), S, "working", "ghost", "new"), (at(16, 52), W, "working", "ghost", "new")]),
    ("example-co", 298, "redline", "Checkout: the redirect after paying", "fleet_task",
     [(at(14, 5), S, "working", "ghost", "new"), (at(14, 15), W, "working", "ghost", "new"), (at(17, 20), C, "working", "ghost", "new")]),
    ("example-co", 296, "fandroid", "Shift window: the week calendar", "fleet_task",
     [(at(11, 0), S, "working", "ghost", "new"), (at(11, 10), W, "working", "ghost", "new"), (at(13, 30), C, "working", "ghost", "new"),
      (at(13, 50), R, "working", "reviewer", "new"), (at(14, 20), F, "working", "ghost", "fix"), (at(16, 30), C, "working", "ghost", "fix"),
      (at(17, 12), R, "working", "reviewer", "fix")]),
    ("example-co", 294, "professor_arc", "Board: sprites flicker on resize", "fleet_task",
     [(at(12, 0), S, "working", "ghost", "new"), (at(12, 10), W, "working", "ghost", "new"), (at(15, 0), C, "working", "ghost", "new"),
      (at(15, 20), R, "working", "reviewer", "new"), (at(15, 50), F, "working", "ghost", "fix")]),
    ("example-co", 290, "nightshade", "Docs: what each room on the station is for", "fleet_task",
     [(at(9, 0), S, "working", "ghost", "new"), (at(9, 10), W, "working", "ghost", "new"), (at(12, 40), C, "working", "ghost", "new"),
      (at(13, 0), R, "working", "reviewer", "new"), (at(17, 45), M, "working", "ghost", "new")]),
    ("example-co", 288, "fandroid", "Parser: empty input no longer crashes", "fleet_task",
     [(at(8, 20), S, "working", "ghost", "new"), (at(8, 30), W, "working", "ghost", "new"), (at(9, 40), C, "working", "ghost", "new"),
      (at(10, 0), R, "working", "reviewer", "new"), (at(10, 30), M, "working", "ghost", "new"), (at(10, 40), "MERGED", None, None, None)]),
    ("example-co", 286, "redline", "Settings: the theme picker remembers", "fleet_task",
     [(at(8, 40), S, "working", "ghost", "new"), (at(8, 50), W, "working", "ghost", "new"), (at(11, 30), C, "working", "ghost", "new"),
      (at(12, 0), R, "working", "reviewer", "new"), (at(13, 10), M, "working", "ghost", "new"), (at(13, 25), "MERGED", None, None, None)]),
    ("example-co", 292, "sable", "Search: index the archive", "fleet_task",
     [(at(9, 30), S, "working", "ghost", "new"), (at(9, 40), W, "working", "ghost", "new"), (at(11, 0), C, "working", "ghost", "new"),
      (at(11, 20), R, "working", "reviewer", "new"), (at(11, 50), F, "working", "ghost", "fix"),
      (at(15, 40), "Stuck · The reviewer has turned down 2 attempts at this issue since `agent-ready` went on", "needs_you", "owner", "fix")]),
    ("example-co", 299, "deepwire", "Upgrade the image library", "fleet_task",
     [(at(15, 10), "Calibrating · step 3 of 5", "working", "ghost", "new")]),
    ("example-co", 302, "sibyl", "Weekly numbers: add the churn line", "fleet_task",
     [(at(17, 30), Q, "waiting", "planner", None)]),
    ("night-block", 41, "koschei", "Menu: allergen tags on every dish", "fleet_task",
     [(at(13, 0), S, "working", "ghost", "new"), (at(13, 10), W, "working", "ghost", "new"), (at(16, 0), C, "working", "ghost", "new"),
      (at(16, 20), R, "working", "reviewer", "new"), (at(16, 50), F, "working", "ghost", "fix")]),
    ("night-block", 39, "redline", "Bookings: a table for eight", "fleet_task",
     [(at(10, 0), S, "working", "ghost", "new"), (at(10, 10), W, "working", "ghost", "new"), (at(14, 30), C, "working", "ghost", "new"),
      (at(14, 50), R, "working", "reviewer", "new"), (at(15, 30), M, "working", "ghost", "new"), (at(15, 40), "MERGED", None, None, None)]),
    ("night-block", 43, "nightshade", "Gift cards: the balance page", "fleet_task",
     [(at(16, 10), S, "working", "ghost", "new"), (at(16, 20), W, "working", "ghost", "new"), (at(17, 40), C, "working", "ghost", "new")]),
    ("night-block", 44, "tsarina", "Hours: the holiday opening times", "fleet_task",
     [(at(17, 50), S, "working", "ghost", "new")]),
]
# A ghost asks the owner (a request) and VECTOR drafted a job: both stand at the booth.
REQUESTS = [("example-co", 297, "tsarina", "Which words for the release note?", "Q-12", at(16, 5)),
            ("night-block", 42, "nixie", "Send the December menu to the printer?", "Q-3", at(15, 15))]
CREW = {"example-co": [("vector", "lead"), ("koschei", "coder"), ("redline", "coder"), ("fandroid", "coder"), ("professor_arc", "coder"),
                       ("nightshade", "coder"), ("revolver_lynx", "reviewer"), ("tsarina", "reviewer"), ("failsafe", "ci_doctor"),
                       ("sibyl", "analyst"), ("sable", "scout"), ("deepwire", "security")],
        "night-block": [("vector", "lead"), ("koschei", "coder"), ("redline", "coder"), ("nightshade", "coder"), ("tsarina", "reviewer"),
                        ("failsafe", "ci_doctor"), ("nixie", "scribe"), ("sibyl", "analyst")]}
# Scheduled jobs: (company, id, title, ghost, kind, runs today as (hour, minute, result)).
JOBS = [("example-co", "ci-doctor", "CI doctor", "failsafe", "doctor", [(9, 5, "filed"), (11, 5, "filed"), (13, 5, "filed"), (15, 5, "filed"), (17, 58, "running")]),
        ("example-co", "mission-control", "Mission Control", "sibyl", "digest", [(15, 0, "filed")]),
        ("example-co", "competitor-watch", "Competitor watch", "sable", "digest", [(16, 0, "failed")]),
        ("night-block", "nightly-backup-check", "Nightly backup check", "failsafe", "doctor", [(10, 0, "filed")]),
        ("night-block", "founders-brief", "Founders' brief", "sibyl", "digest", [(14, 0, "filed")])]


def sid(co, n):
    return "ses_" + ("e" if co == "example-co" else "n") + format(n, "x").rjust(25, "0")


def store():
    """The sample stores: the sessions with their events (shift.FixtureSource's shape), and the four service-port answers."""
    tenants, now_items, needs, done = {c: {"sessions": [], "events": {}} for c in CO}, [], [], []
    for co, n, g, title, kind, steps in SESSIONS:
        s, evs, seq, mode, started = sid(co, n), [], 1, None, None
        evs.append({"seq": 1, "type": "session.opened", "occurred_at": iso(steps[0][0] - timedelta(minutes=5)), "payload": {}})
        last = None
        for t, phrase, lane, nxt, m in steps:
            seq += 1
            if phrase == "MERGED":
                evs.append({"seq": seq, "type": "pr.merged", "occurred_at": iso(t), "payload": {"display": f"{co}/app#{n}", "title": title}})
                done.append({"company": co, "kind": "merged", "title": title, "at": iso(t), "session_id": s, "short_id": f"GS-{n}", "ghost": ghost(g),
                             "url": f"https://github.com/{co}/app/pull/{n}", "schedule_id": None, "open": f"/c/{co}/s/{s}"})
                last = ("done", None, None, None, t)
                continue
            if m and m != mode:
                mode, started = m, t
                evs.append({"seq": seq, "type": "attempt.started", "occurred_at": iso(t), "payload": {"mode": m}})
                seq += 1
            evs.append({"seq": seq, "type": "state.changed", "occurred_at": iso(t), "payload": {"lane": lane, "phrase": phrase, "next_actor": nxt}})
            last = (lane, phrase, nxt, mode, t)
        lane, phrase, nxt, mode, t = last
        snap = {"lane": lane, "phrase": phrase, "next_actor": nxt, "updated_at": iso(t)}
        tenants[co]["sessions"].append({"session_id": s, "short_id": f"GS-{n}", "address": f"{co}/{s}", "kind": kind, "title": title,
                                        "snapshot": snap, "ghost": ghost(g), "last_seq": seq, "updated_at": iso(t), "opened_at": steps[0][0].isoformat(),
                                        "closed_at": iso(t) if lane == "done" else None, "open_requests": 0,
                                        "work": {"title": title, "origin": "lead"}, "attempts": [], "provider_refs": []})
        tenants[co]["events"][s] = evs
        base = {"company": co, "session_id": s, "short_id": f"GS-{n}", "title": title, "ghost": ghost(g), "schedule_id": None, "open": f"/c/{co}/s/{s}"}
        if lane == "needs_you":
            needs.append({**base, "kind": "stuck", "urgency": 2, "why": phrase, "at": iso(t), "due_at": None, "request": None, "plain": "", "ask": None})
        elif lane != "done" and (lane == "working" or nxt in ("ghost", "reviewer", "planner")):
            now_items.append({**base, "kind": kind, "lane": lane, "phrase": phrase, "next_actor": nxt, "since": iso(started or t),
                              "attempt": {"number": 1, "mode": mode, "started_at": iso(started or t)} if mode else None})
    for co, n, g, q, short, t in REQUESTS:
        s = sid(co, n)
        needs.append({"company": co, "kind": "request", "urgency": 2, "title": q, "why": f"{short} needs you: a decision", "at": iso(t), "due_at": None,
                      "session_id": s, "short_id": f"GS-{n}", "ghost": ghost(g), "schedule": None, "schedule_id": None, "open": f"/c/{co}/s/{s}",
                      "request": {"request_id": "req_" + s[4:], "short_id": short, "session_id": s, "short_session": f"GS-{n}", "category": "direction",
                                  "reserved": False, "question": q, "scope": "", "why": "", "options": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "Not now"}]}})
    # VECTOR, the lead, plans the week in its own session (an assistant session that is going on)
    now_items.append({"company": "example-co", "session_id": sid("example-co", 1), "short_id": "GS-1", "kind": "assistant", "title": "Plan this week's work",
                      "ghost": ghost("vector"), "lane": "working", "phrase": "Planning", "next_actor": "ghost", "since": iso(at(17, 30)), "attempt": None,
                      "schedule_id": None, "open": f"/c/example-co/s/{sid('example-co', 1)}"})
    schedules, calendar = [], []
    for co, jid, title, g, kind, runs in JOBS:
        s = sid(co, 4000 + len(schedules))
        lastrun = runs[-1]
        schedules.append({"company": co, "id": jid, "title": title, "when": "every two hours" if jid == "ci-doctor" else "weekdays 07:00", "timezone": "America/Los_Angeles",
                          "kind": kind, "ghost_role": "ci_doctor" if g == "failsafe" else "analyst", "ghost": g, "tools": ["github-read"], "may_file": 2,
                          "auto_start": False, "model_tier": "subscription", "enabled": True, "next_run": iso(at(19, 5) if jid == "ci-doctor" else NOW + timedelta(hours=21)),
                          "last_run": {"at": iso(at(lastrun[0], lastrun[1])), "result": lastrun[2], "words": "", "url": None}, "session_id": s})
        for h, m, result in runs:
            if result == "running":
                now_items.append({"company": co, "session_id": s, "title": title, "ghost": ghost(g), "schedule_id": jid, "open": f"/c/{co}/s/{s}",
                                  "short_id": None, "kind": "schedule", "lane": "working", "phrase": "Running", "next_actor": "schedule",
                                  "since": iso(at(h, m)), "attempt": None})
                continue
            calendar.append({"company": co, "kind": "ran", "at": iso(at(h, m)), "title": title, "schedule_id": jid, "state": result, "ghost": g,
                             "ghost_role": "ci_doctor", "model_tier": "subscription", "tools": ["github-read"], "may_file": 2, "url": None, "open": f"/c/{co}/s/{s}"})
            if result == "failed":
                needs.append({"company": co, "kind": "failed_run", "urgency": 1, "title": f"{title} failed", "why": "Its last run failed", "at": iso(at(h, m)),
                              "due_at": None, "short_id": None, "ghost": ghost(g), "request": None, "schedule": None, "schedule_id": jid, "open": f"/c/{co}/s/{s}"})
            else:
                done.append({"company": co, "kind": "finding" if kind == "doctor" else "digest", "title": title, "at": iso(at(h, m)), "session_id": s,
                             "short_id": None, "ghost": ghost(g), "url": None, "schedule_id": jid, "open": f"/c/{co}/s/{s}"})
    companies = [{"slug": c, "name": name, "role": None, "color": color} for c, (name, color) in CO.items()]
    src = {c: [{"adapter": "feed", "last_ok_at": iso(NOW - timedelta(minutes=4)), "last_event_at": iso(NOW - timedelta(minutes=4)),
                "stale_after": iso(NOW + timedelta(minutes=26))}] for c in CO}
    done.sort(key=lambda d: d["at"], reverse=True)
    answers = {
        "command": {"schema": 1, "generated_at": iso(NOW), "companies": companies, "needs_you": needs, "now": now_items, "upcoming": [], "done": done,
                    "counts": {}, "sources": src},
        "calendar": {"schema": 1, "companies": companies, "from": iso(at(8)), "to": iso(at(8) + timedelta(days=1)), "items": calendar, "truncated": False},
        "schedules": {"schema": 1, "companies": companies, "schedules": schedules},
        "crew": {"schema": 1, "companies": companies, "since": iso(NOW - timedelta(days=7)), "any_ghost": [],
                 "crew": [{"company": c, "ghost": g, "roles": [role], "schedules": [], "week": {}, "success_rate": None, "success_basis": "",
                           "cost_tier": "subscription", "last_seen_at": iso(NOW), "now": 0, "plate": {}} for c, gs in CREW.items() for g, role in gs]},
    }
    return {"me": {"sub": "sample", "tenants": [{"slug": c, "role": "owner"} for c in CO]}, "tenants": tenants}, answers


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import bromigos_labjobs as L
    from bromigos_homelab import overview as O
    from bromigos_homelab import shift as S
    sessions, answers = store()
    ms = int(NOW.timestamp() * 1000)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "answers.json")
        with open(p, "w") as f:
            json.dump(answers, f)
        got = O.read(O.FixtureSource(p), list(CO), NOW)
        q = os.path.join(d, "store.json")
        with open(q, "w") as f:
            json.dump(sessions, f)
        src = S.FixtureSource(q, now=NOW)
        rooms = [L.shift_company(S, S.room(src, c, now=NOW), None, source=c, state="ok", words="", read_at=ms) for c in CO]
    health = [{"company": c, "state": "ok", "ever_read": True, "last_ok_at": ms, "checked_at": ms, "words": ""} for c in CO]
    merged = O.merge([{"got": got}])
    merged["projects"] = [dict(p, url="") for p in merged["projects"]]
    overview = dict(merged, schema=L.SCHEMA, configured=True, available=True, read_at=ms, errors={}, following=True, health=health)
    shift = {"schema": L.SCHEMA, "configured": True, "following": True, "companies": rooms, "errors": {}}
    return overview, shift


def main():
    ov, sh = build()
    texts = {OUT_OV: json.dumps(ov, indent=1, ensure_ascii=False) + "\n", OUT_SH: json.dumps(sh, indent=1, ensure_ascii=False) + "\n"}
    if "--check" in sys.argv:
        stale = [p for p, t in texts.items() if not p.exists() or p.read_text() != t]
        for p in stale:
            print(f"{p.relative_to(REPO)} is stale: run board/web/scripts/make-station-contract.py", file=sys.stderr)
        return 1 if stale else 0
    for p, t in texts.items():
        p.write_text(t)
        print(f"wrote {p.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
