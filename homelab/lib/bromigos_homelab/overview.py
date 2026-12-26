"""Every company at once, for the Lab board's big screen: the session store's Command Center,
calendar, job catalog and crew, read on the store's service readers' port (docs/shift.md,
"The Command Center on the Lab board").

    src = source(url, token)                 # the store, with the reader token the board was given
    got = read(src, ["example-co"], now)     # {"command", "calendar", "schedules", "crew"}, cleaned

The four routes (GET, JSON with "schema": 1; the store's API note has every field):

    GET /v1/svc/command?companies=a,b&days=7
    GET /v1/svc/calendar?companies=a,b&from=<UTC>&to=<UTC>
    GET /v1/svc/schedules?companies=a,b
    GET /v1/svc/crew?companies=a,b&days=7
    GET /v1/svc/connections?companies=a,b   each company's connections for its agents, and how
                                            each stands (the engine's docs/connections.md)
    GET /v1/svc/mail?companies=a,b          each company's mailbox page, as an owner's
                                            GET /v1/t/{c}/mail answers it, with each item's chain
                                            to the work it led to (clean_mail, below)

The service port has no person: no read place, no `eligible_me`, no feedback, never a comment
or a request's detail. What comes back is still other people's words, so everything is
rebuilt here from a fixed list of fields: text through shift.clean(), addresses through
shift.link(), ids and routes against their shapes. A field this module doesn't know never
reaches a screen. Read-only: nothing here writes to the store.

A store older than these routes answers 404: read() raises Absent, and the board keeps showing
each company's room instead.
"""
import json
import re
from datetime import datetime, timedelta, timezone

from . import shift as S

KINDS = ("command", "calendar", "schedules", "crew", "connections", "flow", "checks", "line", "mail")
DAYS_AHEAD = 7
CALENDAR_BEFORE = timedelta(days=7)     # a week view of any week around now: a week back, eight on
CALENDAR_AFTER = timedelta(days=8)
FLOW_DAYS = 7                           # the statistics' smallest window: the week's flow
MAX_ITEMS = {"needs_you": 50, "now": 30, "upcoming": 50, "done": 100, "items": 600, "schedules": 200, "crew": 200}

_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_GHOST = re.compile(r"[a-z][a-z0-9_]{0,40}")
_JOB = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_SES = re.compile(r"ses_[0-9a-z]{26}")
_REQ = re.compile(r"req_[0-9a-z]{26}")
_SHORT = re.compile(r"GS-[1-9][0-9]{0,15}")
_Q = re.compile(r"Q-[1-9][0-9]{0,15}")
_OPEN = re.compile(r"/c/[a-z0-9][a-z0-9-]{0,62}/s/ses_[0-9a-z]{26}(?:/event/[0-9]{1,12}|/request/(?:req_[0-9a-z]{26}|Q-[0-9]{1,9}))?")
_WORD = re.compile(r"[a-z][a-z0-9_-]{0,30}")
_REF = re.compile(r"[A-Z0-9]{1,12}-[0-9]{1,9}")        # a tracker item's reference (BROMI-12)
_KEY = re.compile(r"[A-Z0-9]{1,12}")                   # a tracker project's key (BROMI)
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_SUB = re.compile(r"[A-Za-z0-9._:|@-]{1,128}")         # an account's subject (the store's member `sub`)

# The company's tracker adds `tracker_due` (a ticket of the person's due soon or overdue) and
# `intake` (a proposal waiting in the tracker's intake); the board has no person, so on its
# service port only `intake` comes.
NEED_KINDS = ("request", "schedule_draft", "stuck", "proposal", "failed_run", "feedback_change", "tracker_due", "intake")
DONE_KINDS = ("merged", "closed", "digest", "finding", "failed")
# The tracker's all-day items: an open ticket's due date and a cycle's start and end.
CAL_KINDS = ("run", "ran", "deadline", "due", "cycle_start", "cycle_end")
CAL_STATES = ("planned", "paused", "running", "filed", "failed", "missed", "due", "overdue")
RESULTS = ("running", "filed", "failed", "missed")
TIERS = ("local", "frontier", "subscription")
TOOLS = ("github-read", "web", "lab-read", "tracker-read")
NEXT = ("owner", "ghost", "reviewer", "planner", "schedule", "quota", "nobody")
WAITING_ON = ("free_slot", "reviewer", "account_reset", "owner", "ghost", "schedule", "other")
CATEGORIES = ("direction", "clarify", "priority", "design", "money", "arming", "funds", "legal", "secret", "send_as_person")
# The project keeper's health per project, on its job's record (the store's `projects`): numbers
# and states only (the engine's docs/schedules.md, "The project keeper").
HEALTH = ("healthy", "attention", "unknown")
HEALTH_CI = ("green", "red", "none", "running")
HEALTH_CHECKS = ("ci_green", "bugs_triaged", "deps_current", "docs_match", "release_cadence")
HEALTH_STATES = ("ok", "attention", "unknown")
PROJECT_STATUSES = ("active", "maintained")
_PROJECT = re.compile(r"[A-Za-z0-9._-]{1,100}")
MAX_PROJECTS = 40


class Absent(Exception):
    """The store has no such route (404): it is older than the Command Center."""


def source(url, token):
    """The store's service port, read with the board's reader token (shift.StoreSource, whose
    command(), calendar() and crew() take the /v1/svc/ routes for a service reader)."""
    return S.StoreSource(url, token=token)


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read(src, companies, now=None):
    """The four answers for `companies` (the [[shift]] tables' companies of this store), each
    cleaned. Raises Absent for a store without the routes, shift.ShiftError for one that
    doesn't answer."""
    now = now or datetime.now(timezone.utc)
    names = [c for c in companies if _SLUG.fullmatch(c or "")]
    try:
        command = clean_command(src.command(names, days=DAYS_AHEAD))
    except S.NoCommandCenter:
        raise Absent("/v1/svc/command") from None
    out = dict.fromkeys(KINDS)
    out["command"] = command
    for key, call in (("calendar", lambda: clean_calendar(src.calendar(now - CALENDAR_BEFORE, now + CALENDAR_AFTER, names))),
                      ("schedules", lambda: clean_schedules(src._across("/v1/svc/schedules", names))),
                      ("crew", lambda: clean_crew(src.crew(names, days=DAYS_AHEAD))),
                      ("connections", lambda: clean_connections(src._across("/v1/svc/connections", names))),
                      # the work in motion (bromigos_homelab.flowline): the week's flow and the
                      # runner queue from the statistics, and the pull requests' live checks
                      ("flow", lambda: clean_flow(src.stats(names, days=FLOW_DAYS))),
                      ("checks", lambda: clean_checks(src.checks(names))),
                      ("line", lambda: clean_line(src.line(names))),
                      # the mailboxes: what needs the owner, what the keeper did, what was decided
                      ("mail", lambda: clean_mail(src._across("/v1/svc/mail", names)))):
        try:
            out[key] = call()
        except S.NoCommandCenter:
            pass               # a store with the Command Center but not this route yet: what it has
    return out


# ------------------------------------------------------------------ the fields, one by one
def _text(v, limit):
    return S.clean(v, limit)


def _time(v):
    t = S.moment(v)
    return _iso(t) if t else None


def _int(v, low=0, high=10 ** 9):
    return v if isinstance(v, int) and not isinstance(v, bool) and low <= v <= high else None


def _rate(v):
    return round(float(v), 3) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 else None


def _one(v, allowed):
    return v if isinstance(v, str) and v in allowed else None


def _re(v, pattern):
    return v if isinstance(v, str) and pattern.fullmatch(v) else None


def _list(v, limit):
    return [x for x in v if isinstance(x, dict)][:limit] if isinstance(v, list) else []


def _ghost(v):
    """A ghost by its cast id ({"id", …} or the id itself); an old lore callsign becomes the new
    ghost of its old role (bromigos_ghostwords.LEGACY). The board draws only ids of its own
    bundled cast."""
    if isinstance(v, dict):
        v = v.get("id")
    if isinstance(v, str) and S.W._cast_id(v):        # a cast id, or an old id or callsign ("FANDROID"): the new ghost
        return S.W._cast_id(v)
    return _re(v, _GHOST)


def _tools(v):
    return [t for t in dict.fromkeys(v) if t in TOOLS] if isinstance(v, list) else []


def _company(o):
    return _re(o.get("company"), _SLUG)


def clean_companies(v):
    out, seen = [], set()
    for c in _list(v, 32):
        slug = _re(c.get("slug"), _SLUG)
        if not slug or slug in seen:
            continue
        seen.add(slug)
        out.append({"slug": slug, "name": _text(c.get("name"), 40) or slug, "role": _one(c.get("role"), ("owner", "member", "viewer")),
                    "color": _int(c.get("color"), 0, 7)})
    return out


def _request(r):
    """An open request as the board shows it: what is asked, never its detail, and never a way
    to answer (the board has no person)."""
    if not isinstance(r, dict):
        return None
    opts = [_text(o.get("label"), 60) for o in _list(r.get("options"), 5)]
    return {"short_id": _re(r.get("short_id"), _Q), "category": _one(r.get("category"), CATEGORIES),
            "reserved": r.get("reserved") is True or r.get("category") in CATEGORIES[4:],
            "question": _text(r.get("question"), 200), "expires_at": _time(r.get("expires_at")),
            # what waits on the answer: the exact operation, why it was asked, and the session it holds
            "scope": _text(r.get("scope"), 200), "why": _text(r.get("why"), 300),
            "short_session": _text(r.get("short_session"), 16),
            "options": [o for o in opts if o]}


def _option_ids(r):
    """A request's option ids, in the order its card's buttons have them (_request's options)."""
    return [o.get("id") for o in _list(r.get("options"), 5) if _text(o.get("label"), 60)] if isinstance(r, dict) else []


def _draft(d):
    """The preview of a job VECTOR drafted: when, what it reads, what it may write, its tier."""
    if not isinstance(d, dict):
        return None
    pr = d.get("pr") if isinstance(d.get("pr"), dict) else {}
    return {"action": _one(d.get("action"), ("add", "change", "pause", "resume", "run")), "id": _re(d.get("id"), _JOB),
            "title": _text(d.get("title"), 80), "when": _text(d.get("when"), 40), "timezone": _text(d.get("timezone"), 64),
            "next_run": _time(d.get("next_run")), "tools": _tools(d.get("tools")), "may_file": _int(d.get("may_file"), 0, 50),
            "auto_start": d.get("auto_start") is True, "model_tier": _one(d.get("model_tier"), TIERS),
            "pr_url": S.link(pr.get("url")), "because": _one(d.get("because"), ("asked", "feedback"))}


def clean_command(doc):
    if not isinstance(doc, dict):
        raise S.ShiftError("The session store's Command Center wasn't an object.", 4)
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}

    def mine(o):
        return _company(o) in known

    needs = []
    for n in _list(doc.get("needs_you"), MAX_ITEMS["needs_you"]):
        kind = _one(n.get("kind"), NEED_KINDS)
        if not mine(n) or not kind:
            continue
        needs.append({"company": n["company"], "kind": kind, "urgency": _int(n.get("urgency"), 0, 3) or 0,
                      "title": _text(n.get("title"), 160),
                      # the ledger's words for a stuck ticket, as a person says them (shift.plain_why)
                      "why": S.plain_why(n.get("why")) if kind in ("stuck", "failed_run") else _text(n.get("why"), 200), "at": _time(n.get("at")),
                      "due_at": _time(n.get("due_at")), "short_id": _re(n.get("short_id"), _SHORT), "ref": _re(n.get("ref"), _REF),
                      "url": S.link(n.get("url")), "ghost": _ghost(n.get("ghost")),
                      "request": _request(n.get("request")), "schedule": _draft(n.get("schedule")),
                      "schedule_id": _re(n.get("schedule_id"), _JOB), "open": _re(n.get("open"), _OPEN),
                      # the tick's own words and choices for the card, when the store carries them (agents #228)
                      "plain": _text(n.get("plain"), 200), "ask": S.own_ask(n.get("ask"), n.get("ref") or n.get("short_id") or ""),
                      # the store's one card shape and the work's purpose line (agents #280), cleaned the
                      # same way: text only, and a request's options as the board's answers by their place
                      "card": S.card_of(n.get("card"), request=_option_ids(n.get("request")) if isinstance(n.get("request"), dict) else None),
                      "purpose": S.purpose_of(n.get("purpose"))})
    now = []
    for n in _list(doc.get("now"), MAX_ITEMS["now"]):
        if not mine(n):
            continue
        att = n.get("attempt") if isinstance(n.get("attempt"), dict) else None
        mode = _re(att.get("mode"), _WORD) if att else None
        now.append({"company": n["company"], "short_id": _re(n.get("short_id"), _SHORT), "kind": _text(n.get("kind"), 20),
                    # where its work is (shift.PHASES), from the store's raw words before they are made plain
                    "phase": S.phase_of(n.get("lane"), n.get("phrase"), n.get("next_actor"), n.get("kind"), mode),
                    "waiting_on": _one(n.get("waiting_on"), WAITING_ON),
                    "title": _text(n.get("title"), 160), "ghost": _ghost(n.get("ghost")), "lane": _re(n.get("lane"), _WORD),
                    "phrase": S.plain_phrase(n.get("phrase")) if _text(n.get("phrase"), 120) else "", "next_actor": _one(n.get("next_actor"), NEXT), "since": _time(n.get("since")),
                    "attempt": {"number": _int(att.get("number"), 1, 999), "mode": _re(att.get("mode"), _WORD)} if att else None,
                    "schedule_id": _re(n.get("schedule_id"), _JOB), "open": _re(n.get("open"), _OPEN)})
    done = []
    for n in _list(doc.get("done"), MAX_ITEMS["done"]):
        kind = _one(n.get("kind"), DONE_KINDS)
        if not mine(n) or not kind:
            continue
        done.append({"company": n["company"], "kind": kind, "title": _text(n.get("title"), 160), "at": _time(n.get("at")),
                     "short_id": _re(n.get("short_id"), _SHORT), "ghost": _ghost(n.get("ghost")), "url": S.link(n.get("url")),
                     "schedule_id": _re(n.get("schedule_id"), _JOB),
                     "open": _re(n.get("open"), _OPEN) or (S.route(n["company"], n["session_id"])
                                                          if _re(n.get("session_id"), _SES) else None)})
    sources = {}
    raw = doc.get("sources") if isinstance(doc.get("sources"), dict) else {}
    for slug in (c["slug"] for c in companies):
        sources[slug] = [{"adapter": _re(s.get("adapter"), _WORD), "last_ok_at": _time(s.get("last_ok_at")),
                          "stale_after": _time(s.get("stale_after"))} for s in _list(raw.get(slug), 20)]
    # How old each project's ticket list is, as the store says it (agents docs/sessions.md, "The tracker").
    lists = [{"company": t["company"], "project": _re(t.get("project"), _KEY), "synced_at": _time(t.get("synced_at")), "age": _text(t.get("age"), 20),
              "stale": t.get("stale") is True} for t in _list(doc.get("ticket_lists"), 50) if mine(t) and _re(t.get("project"), _KEY)]
    return {"ticket_lists": lists, "generated_at": _time(doc.get("generated_at")), "companies": companies, "needs_you": needs, "now": now,
            "upcoming": [i for i in (_cal_item(x, known) for x in _list(doc.get("upcoming"), MAX_ITEMS["upcoming"])) if i],
            "done": done, "sources": sources}


def _cal_item(o, known):
    kind = _one(o.get("kind"), CAL_KINDS)
    at = _time(o.get("at"))
    if _company(o) not in known or not kind or not at:
        return None
    return {"company": o["company"], "kind": kind, "at": at, "title": _text(o.get("title"), 120),
            "schedule_id": _re(o.get("schedule_id"), _JOB), "state": _one(o.get("state"), CAL_STATES),
            "count": _int(o.get("count"), 1, 1000), "every": _text(o.get("every"), 30), "ghost": _ghost(o.get("ghost")),
            "ghost_role": _re(o.get("ghost_role"), _WORD), "model_tier": _one(o.get("model_tier"), TIERS), "tools": _tools(o.get("tools")),
            "may_file": _int(o.get("may_file"), 0, 50), "short_id": _re(o.get("short_id"), _Q), "url": S.link(o.get("url")),
            "open": _re(o.get("open"), _OPEN), "all_day": o.get("all_day") is True, "date": _re(o.get("date"), _DATE),
            "ref": _re(o.get("ref"), _REF), "done": _int(o.get("done"), 0, 100000), "total": _int(o.get("total"), 0, 100000),
            "folded": o.get("folded") is True, "yours": o.get("yours") is True,
            "refs": [r for r in (_re(x, _REF) for x in (o.get("refs") if isinstance(o.get("refs"), list) else [])[:5]) if r],
            # the service port's members' own tickets: whose they are, by sub (for_viewer picks the one looking)
            "for": [x for x in (_re(v, _SUB) for v in (o.get("for") if isinstance(o.get("for"), list) else [])[:10]) if x]}


def for_viewer(doc, sub):
    """The overview as one signed-in person sees it. The service port has no person: it gives each
    member's own due tickets apart, with `for` (their subs). A line for this `sub` becomes theirs
    (`yours`, apart and red when due, as in `bromigos ghosts`); anyone else's goes back into its
    company's folded line for that day (its count and first references), so nobody sees whose a
    ticket is beyond what the fold says. `for` itself never reaches the browser."""
    if not isinstance(doc, dict):
        return doc
    out = dict(doc)
    for key in ("calendar", "upcoming"):
        items = doc.get(key)
        if not isinstance(items, list):
            continue
        kept, folds = [], {}
        for i in items:
            if isinstance(i, dict) and i.get("kind") == "due" and i.get("folded"):
                i = dict(i, refs=list(i.get("refs") or []))
                folds[(i.get("company"), i.get("date"))] = i
            kept.append(i)
        mine = []
        for i in kept:
            if not isinstance(i, dict) or not i.get("for"):
                mine.append(i)                                              # a fold here is the one counted into below
                continue
            if sub and sub in i["for"]:
                mine.append(dict(i, yours=True))
            elif i.get("state") == "overdue":
                mine.append(i)                                              # overdue stays apart for everyone
            else:
                fold = folds.get((i.get("company"), i.get("date")))
                if fold is None:
                    fold = {k: v for k, v in i.items() if k != "for"}
                    fold.update(folded=True, count=0, refs=[], ref=None, url=None, yours=False, short_id=None)
                    folds[(i.get("company"), i.get("date"))] = fold
                    mine.append(fold)
                fold["count"] = (fold.get("count") or 0) + 1
                fold["title"] = f"{fold['count']} ticket{'' if fold['count'] == 1 else 's'} due"
                if i.get("ref") and len(fold["refs"]) < 5:
                    fold["refs"] = sorted(fold["refs"] + [i["ref"]])
        out[key] = [{k: v for k, v in i.items() if k != "for"} if isinstance(i, dict) else i for i in mine]
    return out


def clean_calendar(doc):
    if not isinstance(doc, dict):
        return None
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    items = [i for i in (_cal_item(x, known) for x in _list(doc.get("items"), MAX_ITEMS["items"])) if i]
    return {"companies": companies, "from": _time(doc.get("from")), "to": _time(doc.get("to")), "items": items,
            "truncated": doc.get("truncated") is True or (isinstance(doc.get("items"), list) and len(doc["items"]) > MAX_ITEMS["items"])}


def clean_schedules(doc):
    if not isinstance(doc, dict):
        return None
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    out = []
    for s in _list(doc.get("schedules"), MAX_ITEMS["schedules"]):
        sid = _re(s.get("id"), _JOB)
        if _company(s) not in known or not sid or s.get("removed_at"):
            continue
        last = s.get("last_run") if isinstance(s.get("last_run"), dict) else {}
        out.append({"company": s["company"], "id": sid, "title": _text(s.get("title"), 80) or sid, "when": _text(s.get("when"), 40),
                    "timezone": _text(s.get("timezone"), 64), "ghost": _ghost(s.get("ghost")), "ghost_role": _re(s.get("ghost_role"), _WORD),
                    "tools": _tools(s.get("tools")), "may_file": _int(s.get("may_file"), 0, 50), "auto_start": s.get("auto_start") is True,
                    "model_tier": _one(s.get("model_tier"), TIERS), "enabled": s.get("enabled") is not False,
                    "next_run": _time(s.get("next_run")),
                    "last": {"at": _time(last.get("at")), "result": _one(last.get("result"), RESULTS), "words": _text(last.get("words"), 80),
                             "url": S.link(last.get("url"))},
                    "projects": [p for p in (_project(x) for x in _list(s.get("projects"), MAX_PROJECTS)) if p]})
    return {"companies": companies, "schedules": out}


def _project(p):
    """One project's health from the project keeper's record, or None."""
    name, at = _re(p.get("project"), _PROJECT), _time(p.get("checked_at"))
    if not name or not at or p.get("status") not in PROJECT_STATUSES:
        return None
    checks = p.get("checks") if isinstance(p.get("checks"), dict) else {}
    return {"project": name, "status": p["status"], "overall": _one(p.get("overall"), HEALTH) or "unknown", "ci": _one(p.get("ci"), HEALTH_CI),
            "open_bugs": _int(p.get("open_bugs")), "untriaged_bugs": _int(p.get("untriaged_bugs")),
            "days_since_release": _int(p.get("days_since_release")), "unreleased_commits": _int(p.get("unreleased_commits")),
            "docs_gaps": _int(p.get("docs_gaps")) or 0, "checked_at": at,
            "checks": {k: checks[k] for k in HEALTH_CHECKS if checks.get(k) in HEALTH_STATES}}


def _plate(p):
    """A ghost's plate in the company's tracker: its open tickets, how many are started and due
    soon, and the first few (reference, title, due date)."""
    p = p if isinstance(p, dict) else {}
    items = [{"ref": _re(i.get("ref"), _REF), "title": _text(i.get("title"), 120), "due": _re(i.get("due"), _DATE)}
             for i in _list(p.get("items"), 5)]
    return {"open": _int(p.get("open"), 0, 10000) or 0, "started": _int(p.get("started"), 0, 10000) or 0,
            "due_soon": _int(p.get("due_soon"), 0, 10000) or 0, "items": items}


def clean_crew(doc):
    if not isinstance(doc, dict):
        return None
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    out = []
    for g in _list(doc.get("crew"), MAX_ITEMS["crew"]):
        ghost = _ghost(g.get("ghost"))
        if _company(g) not in known or not ghost:
            continue
        week = g.get("week") if isinstance(g.get("week"), dict) else {}
        out.append({"company": g["company"], "ghost": ghost,
                    "roles": [r for r in (_re(x, _WORD) for x in (g.get("roles") if isinstance(g.get("roles"), list) else [])[:6]) if r],
                    "schedules": [j for j in (_re(x, _JOB) for x in (g.get("schedules") if isinstance(g.get("schedules"), list) else [])[:20]) if j],
                    "week": {k: _int(week.get(k)) or 0 for k in ("sessions", "attempts", "merged", "closed", "reviews", "runs", "runs_failed")},
                    "success_rate": _rate(g.get("success_rate")), "success_basis": _text(g.get("success_basis"), 80),
                    "cost_tier": _one(g.get("cost_tier"), TIERS), "last_seen_at": _time(g.get("last_seen_at")), "now": _int(g.get("now"), 0, 99) or 0,
                    "plate": _plate(g.get("plate"))})
    shared = [dict(_plate(p), company=p["company"]) for p in _list(doc.get("any_ghost"), 20) if _company(p) in known]
    return {"companies": companies, "since": _time(doc.get("since")), "crew": out, "any_ghost": shared}


# A ghost at work that has said nothing for longer than this has gone quiet: its session looks
# the same as one still moving, so the board names it. Longer than a usual checks run.
QUIET_AFTER = timedelta(minutes=30)
GHOST_STATES = ("working", "gone quiet", "idle", "unknown")


def ghost_status(g, at=None, quiet_after=QUIET_AFTER):
    """One word for a ghost of the cleaned crew (clean_crew): "idle" with nothing going on (`now`
    0); with work going on, "gone quiet" when its last activity (`last_seen_at`) is older than
    `quiet_after` at `at` (default: now), else "working". Running with no readable last activity
    is "unknown", never a guess. Activity ahead of `at` (the store's clock ahead) is "working"."""
    if not (isinstance(g.get("now"), int) and g["now"] > 0):
        return "idle"
    seen = S.moment(g.get("last_seen_at"))
    if seen is None:
        return "unknown"
    return "gone quiet" if (at or datetime.now(timezone.utc)) - seen > quiet_after else "working"


def crew_status(crew, at=None, quiet_after=QUIET_AFTER):
    """[(ghost, status)] for each ghost of clean_crew()'s answer, in its order; [] without one."""
    rows = crew.get("crew") if isinstance(crew, dict) and isinstance(crew.get("crew"), list) else []
    at = at or datetime.now(timezone.utc)
    return [(g, ghost_status(g, at, quiet_after)) for g in rows]


# ------------------------------------------------------------------ connections
# What each company has connected for its agents (the engine's docs/connections.md): one row per
# thing the agents can use, connected or not, with how it stands. Never a value: the store has no
# field for one, and every text here is cleaned again.
CONN_GROUPS = ("workspace", "mail", "tracker", "code", "models", "tools", "budgets", "social")
CONN_STATES = ("connected", "not_connected", "needs_signin", "refused", "expiring", "not_available", "on", "off", "stopped", "benched")
CONN_HOW = ("oauth", "token", "settings", "lab", "later")
CONN_MAY = ("read", "write", "act")
_CONN_ID = re.compile(r"[a-z][a-z0-9_.-]{0,59}")
_HOST = re.compile(r"[A-Za-z0-9.-]{1,120}")
_AMOUNT = re.compile(r"-?[0-9]{1,12}(?:\.[0-9]{1,2})?")
_ACCOUNT = re.compile(r"[0-9a-z][0-9a-z_-]{0,19}")


def _conn_entry(e):
    cid = _re(e.get("id"), _CONN_ID)
    group, state = _one(e.get("group"), CONN_GROUPS), _one(e.get("state"), CONN_STATES)
    if not cid or not group or not state:
        return None
    b = e.get("budget") if isinstance(e.get("budget"), dict) else None
    sw = e.get("switches") if isinstance(e.get("switches"), dict) else None
    u = e.get("usage") if isinstance(e.get("usage"), dict) else None
    return {"id": cid, "group": group, "state": state, "name": _text(e.get("name"), 80) or cid, "provider": _re(e.get("provider"), _WORD),
            "as_whom": _text(e.get("as_whom"), 120), "since": _time(e.get("since")),
            "may": [m for m in CONN_MAY if m in (e.get("may") if isinstance(e.get("may"), list) else [])], "outward": e.get("outward") is True,
            "last_ok": _time(e.get("last_ok")), "last_refused": _time(e.get("last_refused")), "refused_reason": _re(e.get("refused_reason"), _WORD),
            "expires_at": _time(e.get("expires_at")), "about": _text(e.get("detail"), 300), "needs": _text(e.get("needs"), 300),
            "connect": _one(e.get("connect"), CONN_HOW) or "lab", "host": _re(e.get("host"), _HOST), "account": _re(e.get("account"), _ACCOUNT),
            "borrowed_from": _re(e.get("borrowed_from"), _SLUG), "customer_data": _one(e.get("customer_data"), ("marked", "not_marked")),
            "acts": _int(e.get("acts"), 0, 1000), "queries": _int(e.get("queries"), 0, 1000),
            "budget": None if b is None else {
                "unit": _re(b.get("unit"), _WORD), "period": _one(b.get("period"), ("day", "week", "month")), "period_end": _time(b.get("period_end")),
                **{k: _re(b.get(k), _AMOUNT) for k in ("budget", "spent", "reserved", "left", "per_act", "per_run")},
                **{k: _int(b.get(k), 0, 10 ** 6) for k in ("acts", "unknown", "refused_24h", "held")}},
            "switches": None if sw is None else {"acts": _one(sw.get("acts"), ("on", "off")) or "off",
                                                 "outward": _one(sw.get("outward"), ("on", "off")) or "off", "stop": sw.get("stop") is True},
            "usage": None if u is None else {"state": _one(u.get("state"), ("available", "resting")), "used_pct": _int(u.get("used_pct"), 0, 1000),
                                              "window": _re(u.get("window"), _WORD), "resets_at": _time(u.get("resets_at")),
                                              "until": _time(u.get("until")), "as_of": _time(u.get("as_of"))}}


def clean_connections(doc):
    if not isinstance(doc, dict):
        return None
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    out = []
    for c in _list(doc.get("connections"), 32):
        if _company(c) not in known:
            continue
        rows = [r for r in (_conn_entry(e) for e in _list(c.get("entries"), 60)) if r]
        out.append({"company": c["company"], "synced_at": _time(c.get("synced_at")), "heard_at": _time(c.get("heard_at")),
                    "stale": c.get("stale") is True, "says": _text(c.get("says"), 200), "entries": rows})
    return {"companies": companies, "connections": out}


# ------------------------------------------------------------------ the mailboxes
# Each company's mailbox page (GET /v1/svc/mail?companies=a,b): per company the same fields an
# owner's GET /v1/t/{c}/mail answers (the engine's docs/sessions.md "The mailbox"; bromigos mail
# triage reads it, lib/bromigos_mail.py): the mailboxes' last passes, the keeper's acts, its filter
# proposals and the sends that wait. Ids, codes, counts and Gmail links only: the store never holds
# an address, a subject or a body, and nothing here keeps a field that could carry one. Each act,
# proposal and ask may carry `chain`: the work that mail led to, in order (a ticket, the session
# on it, its pull request, how it ended). A store from before the route answers 404 and the board
# has no Mail to show. The board gives it to the lab's owner only (the mailbox is the owners').
MAIL_OPS = ("label_create", "filter_create", "label_add", "label_remove", "label_delete", "filter_delete", "archive", "unarchive",
            "mark_read", "mark_unread", "star", "unstar", "draft_create", "draft_delete", "trash", "untrash")
MAIL_ASK_KINDS = ("reply", "follow_up")
MAIL_CHOICES = ("send", "not_now", "accept", "decline")
CHAIN_KINDS = ("ticket", "session", "pull", "result")
CHAIN_ENDS = ("open", "started", "merged", "live", "closed", "dropped", "failed")
MAX_MAIL = {"mailboxes": 20, "acts": 200, "proposals": 50, "asks": 50, "chain": 8}
_ACT_ID = re.compile(r"a[0-9a-f]{16}")
_PROPOSAL_ID = re.compile(r"p[0-9a-f]{16}")
_ASK_ID = re.compile(r"k[0-9a-f]{16}")
_DRAFT = re.compile(r"r-?[0-9]{1,25}|[0-9a-f]{8,32}")
_THREAD = re.compile(r"[0-9a-f]{8,32}")
_MAILBOX = re.compile(r"default|[a-z][a-z0-9-]{0,30}")      # a Google account's connection name
_GMAIL = re.compile(r"https://mail\.google\.com/mail/u/[0-9]{1,2}/#[a-z]{1,20}/[0-9a-f]{8,32}")


def _bool(v):
    return v is True


def _mail_answer(a):
    if not isinstance(a, dict):
        return None
    choice = _one(a.get("choice"), MAIL_CHOICES)
    if not choice:
        return None
    return {"choice": choice, "result": _re(a.get("result"), _WORD), "why": _text(a.get("why"), 160) or None, "at": _time(a.get("at"))}


def _chain_step(st, company):
    kind = _one(st.get("kind"), CHAIN_KINDS)
    if kind == "ticket":
        ref = _re(st.get("ref"), _REF)
        url = S.link(st.get("url"))
        return {"kind": kind, "ref": ref, "title": _text(st.get("title"), 160), "url": url if url.startswith("https://") else None,
                "at": _time(st.get("at"))} if ref else None
    if kind == "session":
        sid = _re(st.get("session_id"), _SES)
        short = _re(st.get("short_id"), _SHORT)
        if not sid and not short:
            return None
        return {"kind": kind, "short_id": short, "title": _text(st.get("title"), 160),
                "open": (_re(st.get("open"), _OPEN) if str(st.get("open") or "").startswith(f"/c/{company}/") else None)
                or (S.route(company, sid) if sid else None), "at": _time(st.get("at"))}
    if kind == "pull":
        repo, number = _re(st.get("repo"), _REPO), _int(st.get("number"), 1)
        return {"kind": kind, "repo": repo, "number": number, "title": _text(st.get("title"), 160), "url": _github(st.get("url")),
                "at": _time(st.get("at"))} if repo and number else None
    if kind == "result":
        state = _one(st.get("state"), CHAIN_ENDS)
        return {"kind": kind, "state": state, "at": _time(st.get("at"))} if state else None
    return None


def _chain(v, company):
    """The work a mail led to, in the store's order; a step this module doesn't know is left out."""
    return [s for s in (_chain_step(x, company) for x in _list(v, MAX_MAIL["chain"])) if s]


def _mail_company(c):
    company = c["company"]
    boxes = [{"account": _re(b.get("account"), _MAILBOX), "at": _time(b.get("at")), "dry_run": _bool(b.get("dry_run")),
              **{k: _int(b.get(k)) for k in ("seen", "acted", "would", "needs_you")}}
             for b in _list(c.get("mailboxes"), MAX_MAIL["mailboxes"]) if _re(b.get("account"), _MAILBOX)]
    acts = []
    for a in _list(c.get("acts"), MAX_MAIL["acts"]):
        aid, op = _re(a.get("act_id"), _ACT_ID), _one(a.get("op"), MAIL_OPS)
        if not aid or not op:
            continue
        undo = a.get("undo")
        acts.append({"act_id": aid, "account": _re(a.get("account"), _MAILBOX), "op": op, "thread": _re(a.get("thread"), _THREAD),
                     "why": _text(a.get("why"), 160), "by": _re(a.get("by"), _WORD), "dry_run": _bool(a.get("dry_run")),
                     "at": _time(a.get("at")), "undo": _re(undo, _WORD) if undo is not None else None,
                     "can_undo": _bool(a.get("can_undo")), "chain": _chain(a.get("chain"), company)})
    proposals = []
    for p in _list(c.get("proposals"), MAX_MAIL["proposals"]):
        pid = _re(p.get("proposal_id"), _PROPOSAL_ID)
        if not pid:
            continue
        proposals.append({"proposal_id": pid, "account": _re(p.get("account"), _MAILBOX), "thread": _re(p.get("thread"), _THREAD),
                          "category": _re(p.get("category"), _WORD), "label": _text(p.get("label"), 60), "archive": _bool(p.get("archive")),
                          "cases": _int(p.get("cases")), "why": _text(p.get("why"), 160), "at": _time(p.get("at")),
                          "answer": _mail_answer(p.get("answer")), "can_decide": _bool(p.get("can_decide")),
                          "chain": _chain(p.get("chain"), company)})
    asks = []
    for k in _list(c.get("asks"), MAX_MAIL["asks"]):
        kid = _re(k.get("ask_id"), _ASK_ID)
        if not kid:
            continue
        asks.append({"ask_id": kid, "account": _re(k.get("account"), _MAILBOX), "draft": _re(k.get("draft"), _DRAFT),
                     "thread": _re(k.get("thread"), _THREAD), "kind": _one(k.get("kind"), MAIL_ASK_KINDS) or "reply",
                     "recipients": _int(k.get("recipients"), 0, 1000), "why": _text(k.get("why"), 160), "at": _time(k.get("at")),
                     "link": _re(k.get("link"), _GMAIL), "answer": _mail_answer(k.get("answer")), "sent": _bool(k.get("sent")),
                     "can_send": _bool(k.get("can_send")), "chain": _chain(k.get("chain"), company)})
    return {"company": company, "mailboxes": boxes, "acts": acts, "proposals": proposals, "asks": asks,
            "corrected_7d": _int(c.get("corrected_7d"))}


def clean_mail(doc):
    """{"companies", "mail": [one company's mailbox page]}, from GET /v1/svc/mail."""
    if not isinstance(doc, dict):
        raise S.ShiftError("The session store's mail wasn't an object.", 4)
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    return {"companies": companies, "mail": [_mail_company(c) for c in _list(doc.get("mail"), 32) if _company(c) in known]}


# ------------------------------------------------------------------ several stores, one page
# ------------------------------------------------------------------ the work in motion
# The store's statistics (GET /v1/svc/stats?days=7, the engine's docs/sessions.md "Statistics"):
# only the flow, what landed and the fleet, as numbers and the sessions behind them. And the pull
# requests' live checks (GET /v1/svc/checks, "Live checks"): the GitHub Actions runs on each open
# pull request's head, with their jobs, as the account broker last read them. Both are drawn by
# bromigos_homelab.flowline; a store from before either answers 404, and the line goes without.
FLOW_STEPS = ("review", "merge", "pin", "roll", "publish", "check")
RUN_STATES = ("queued", "in_progress", "waiting", "requested", "pending", "completed")
RUN_ENDS = ("success", "failure", "cancelled", "skipped", "timed_out", "action_required", "neutral", "stale", "startup_failure")
RUNNER_SETS = ("lane", "amd64", "ci", "public", "other")
MAX_FLOW_ITEMS = 50
MAX_RUNS = 60
MAX_JOBS = 60
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
_SHA = re.compile(r"[0-9a-f]{7,40}")
_LABEL = re.compile(r"[A-Za-z0-9._-]{1,80}")


def _session_item(o, known):
    """One session a number stands for: its company, short id, plain title and route."""
    if not isinstance(o, dict) or _company(o) not in known:
        return None
    sid = _re(o.get("session_id"), _SES)
    return {"company": o["company"], "session_id": sid, "short_id": _re(o.get("short_id"), _SHORT),
            "title": _text(o.get("title"), 160), "open": _re(o.get("open"), _OPEN) or (S.route(o["company"], sid) if sid else None)}


def _count(block):
    return _int((block or {}).get("count")) if isinstance(block, dict) else None


def clean_flow(doc):
    """The week's flow, what landed and the fleet, from the store's statistics: per company and
    day `started` (work a ghost started), `live` (of those, live now) and `merged`; the sessions
    waiting at each step between merged and live (`middle`); the ones fully done; and the runner
    sets with their running and queued runs, and the work slots. A number the store did not have
    is None, never a zero."""
    if not isinstance(doc, dict):
        raise S.ShiftError("The session store's statistics weren't an object.", 4)
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    flow = doc.get("flow") if isinstance(doc.get("flow"), dict) else {}
    landed = doc.get("landed") if isinstance(doc.get("landed"), dict) else {}
    days = {}
    for row in _list(flow.get("series"), 400):
        day = _re(str(row.get("at") or "")[:10], _DAY)
        if _company(row) not in known or not day:
            continue
        d = days.setdefault((row["company"], day), {"company": row["company"], "day": day, "started": None, "live": None, "merged": None,
                                                    "partial": row.get("partial") is True})
        d["started"], d["live"] = _count(row.get("worked_on")), _count(row.get("fully_done"))
    for row in _list(landed.get("series"), 400):
        day = _re(str(row.get("at") or "")[:10], _DAY)
        if _company(row) not in known or not day:
            continue
        d = days.setdefault((row["company"], day), {"company": row["company"], "day": day, "started": None, "live": None, "merged": None,
                                                    "partial": row.get("partial") is True})
        d["merged"] = _int(row.get("count"))
    middle = {}
    raw = flow.get("middle") if isinstance(flow.get("middle"), dict) else {}
    for step in FLOW_STEPS:
        block = raw.get(step) if isinstance(raw.get(step), dict) else {}
        middle[step] = [i for i in (_session_item(x, known) for x in _list(block.get("items"), MAX_FLOW_ITEMS)) if i]
    done = flow.get("fully_done") if isinstance(flow.get("fully_done"), dict) else {}
    fleet = doc.get("fleet") if isinstance(doc.get("fleet"), dict) else {}
    runners = []
    for r in _list(fleet.get("runners"), 20):
        label = _re(r.get("label"), _LABEL)
        if not label:
            continue
        runners.append({"label": label, "set": _one(r.get("set"), RUNNER_SETS) or "other", "running": _int(r.get("running")),
                        "queued": _int(r.get("queued")), "max": _int(r.get("max"), 0, 10_000),
                        "companies": [c for c in r.get("companies") or [] if c in known] if isinstance(r.get("companies"), list) else []})
    slots = fleet.get("slots") if isinstance(fleet.get("slots"), dict) else {}
    ages = [{"company": b["company"], "as_of": _time(b.get("as_of"))} for b in _list(fleet.get("by_company"), 32) if _company(b) in known]
    return {"companies": companies, "state": "ok" if flow.get("state") == "ok" else "unavailable",
            "days": sorted(days.values(), key=lambda d: (d["company"], d["day"])), "middle": middle,
            "fully_done": [i for i in (_session_item(x, known) for x in _list(done.get("items"), MAX_FLOW_ITEMS)) if i],
            "fully_done_count": _int(done.get("count")),
            "fleet": {"state": "ok" if fleet.get("state") == "ok" else "unavailable", "runners": runners,
                      "slots": {"in_use": _int(slots.get("in_use")), "capacity": _int(slots.get("capacity"))}, "as_of": ages}}


def _job(j):
    return {"name": _text(j.get("name"), 120) or "job", "status": _one(j.get("status"), RUN_STATES), "conclusion": _one(j.get("conclusion"), RUN_ENDS),
            "started_at": _time(j.get("started_at")), "completed_at": _time(j.get("completed_at")),
            "steps_done": _int(j.get("steps_done"), 0, 500), "steps_total": _int(j.get("steps_total"), 0, 500)}


def clean_checks(doc):
    """The pull requests' live checks: each GitHub Actions run on an open pull request's head,
    with its jobs (name, state, steps done of steps), and the session it belongs to. Links only
    to github.com. Each company's reading has its age; a stale one says so."""
    if not isinstance(doc, dict):
        raise S.ShiftError("The session store's live checks weren't an object.", 4)
    companies = clean_companies(doc.get("companies"))
    known = {c["slug"] for c in companies}
    runs = []
    for r in _list(doc.get("runs"), MAX_RUNS):
        if _company(r) not in known or not _re(r.get("repo"), _REPO):
            continue
        url = S.link(r.get("url"))
        pr_url = S.link(r.get("pr_url"))
        session = _session_item(r, known) if _re(r.get("session_id"), _SES) else None
        runs.append({"company": r["company"], "session_id": None, "short_id": None, "title": None, "open": None, **(session or {}),
                     "ghost": _ghost(r.get("ghost")) if session else None, "repo": r["repo"], "pr": _int(r.get("pr"), 1, 10 ** 7),
                     "branch": _text(r.get("branch"), 120) or None,
                     "pr_url": pr_url if pr_url.startswith("https://github.com/") else "",
                     "head_sha": (_re(r.get("head_sha"), _SHA) or "")[:7] or None, "name": _text(r.get("name"), 120) or "checks",
                     "display_title": _text(r.get("display_title"), 200) or None,
                     "status": _one(r.get("status"), RUN_STATES), "conclusion": _one(r.get("conclusion"), RUN_ENDS),
                     "attempt": _int(r.get("attempt"), 1, 100), "started_at": _time(r.get("started_at")) or _time(r.get("created_at")),
                     "updated_at": _time(r.get("updated_at")), "url": url if url.startswith("https://github.com/") else "",
                     "jobs": [_job(j) for j in _list(r.get("jobs"), MAX_JOBS)]})
    ages = [{"company": b["company"], "as_of": _time(b.get("as_of")), "stale": b.get("stale") is True}
            for b in _list(doc.get("by_company"), 32) if _company(b) in known]
    return {"companies": companies, "state": "ok" if doc.get("state") == "ok" else "unavailable", "runs": runs, "as_of": ages}


def _line_words(value, limit=200):
    text = _text(value, limit)
    return re.sub(r"(?<!\S)\S*(?:ses_|GS-\d|[0-9a-fA-F]{32})\S*", "…", text)


def _line_reason(value):
    text = _text(value, 4096).split(" — https://", 1)[0]
    words = []
    for word in text.split():
        token = re.sub(r"^[^a-zA-Z0-9#]+|[^a-zA-Z0-9#]+$", "", word)
        if (re.fullmatch(r"[a-fA-F0-9]{7,}", token) and re.search(r"[0-9]", token)
                or re.fullmatch(r"#\d*", token) or "https://" in word or "http://" in word):
            continue
        words.append(word)
    text = " ".join(words).replace(" ()", "").replace("( ", "(").replace(" ;", ";")
    for status, phrase in (("FAILURE", "failed"), ("TIMED_OUT", "timed out"), ("CANCELLED", "was cancelled"),
                           ("NOT_SUCCESSFUL", "did not succeed"), ("NEVER_STARTED", "never started")):
        text = text.replace("=" + status, " " + phrase)
    return _line_words(text, 4096)


def _github(value):
    url = S.link(value)
    return url if url.startswith("https://github.com/") and "\\" not in url and len(url) <= 2048 else None


def _line_pull(row, company):
    work = row.get("work") if isinstance(row.get("work"), dict) else {}
    route = work.get("open")
    prefix = f"/c/{company}/s/"
    valid = isinstance(route, str) and route.startswith(prefix) and _re(route[len(prefix):], _SES)
    return {"number": row["number"], "title": _line_words(row.get("title")) or "Untitled work",
            "pr_url": _github(row.get("pr_url")), "ghost": _ghost(work.get("ghost")), "open": route if valid else None}


def _line_run(run):
    return {"name": _line_words(run.get("name"), 120) or "Checks", "status": _one(run.get("status"), RUN_STATES),
            "conclusion": _one(run.get("conclusion"), RUN_ENDS), "running": run.get("running") is True,
            "waited_s": _int(run.get("waited_s")), "ran_s": _int(run.get("ran_s")), "url": _github(run.get("url"))}


def clean_line(doc):
    """One company's merge queue. Keep the queue's order, not its commit ids or author logins."""
    if not isinstance(doc, dict) or doc.get("state") != "ok" or not _company(doc) or not isinstance(doc.get("repos"), list):
        return empty_line()
    company = doc["company"]
    repos = []
    for r in _list(doc["repos"], 256):
        if not _re(r.get("repo"), _REPO):
            continue
        entries, events = [], []
        for i, e in enumerate(_list(r.get("entries"), 256), 1):
            if not _int(e.get("number"), 1) or e.get("doing") not in ("testing", "waiting", "deferred"):
                continue
            failing = e.get("failing") if isinstance(e.get("failing"), list) else []
            entries.append({**_line_pull(e, company), "position": _int(e.get("position"), 1) or i, "front": e.get("front") is True,
                            "doing": e["doing"], "verdict": _one(e.get("verdict"), ("pending", "green", "red", "held", "nochecks")),
                            "failing": [_line_words(f, 120) for f in failing[:128] if isinstance(f, str)],
                            "waited_s": _int(e.get("waited_s")), "testing_s": _int(e.get("testing_s")),
                            "checks_url": _github(e.get("checks_url")), "runs": [_line_run(x) for x in _list(e.get("runs"), 256)]})
        for e in _list(r.get("events"), 40):
            if _int(e.get("number"), 1) and e.get("what") in ("merged", "dequeued", "lost"):
                events.append({**_line_pull(e, company), "what": e["what"], "at": _time(e.get("at")),
                               "why": _line_reason(e.get("why")), "shadow": e.get("shadow") is True})
        repos.append({"company": company, "as_of": _time(doc.get("as_of")), "repo": r["repo"], "name": _line_words(r.get("name"), 100) or r["repo"],
                      "branch": _line_words(r.get("branch"), 120), "shadow": r.get("shadow") is True,
                      "stale": r.get("stale") is True or bool(doc.get("stale_reason")), "age_s": _int(r.get("age_s")),
                      "build": _int(r.get("build")), "entries": entries, "events": events})
    return {"state": "ok", "repos": repos}


def merge(stores):
    """The board's one page from each store's last answers ([{"state", "words", "got", …}]):
    each company once (the first store that names it), the lists put together in their own
    order. A company read from no store isn't listed."""
    companies, owner = [], {}
    for i, st in enumerate(stores):
        got = st.get("got") or {}
        for c in ((got.get("command") or {}).get("companies") or []):
            if c["slug"] not in owner:
                owner[c["slug"]] = i
                companies.append(dict(c, color=c["color"] if c["color"] is not None else len(companies) % 8))
    out = {"companies": companies, "needs_you": [], "now": [], "upcoming": [], "done": [], "calendar": [], "schedules": [],
           "crew": [], "any_ghost": [], "projects": [], "connections": [], "sources": {}, "ticket_lists": [], "generated_at": None, "calendar_from": None, "calendar_to": None,
           "truncated": False,
           "flow": empty_flow(), "checks": empty_checks(), "merge_line": empty_line()}
    for i, st in enumerate(stores):
        got = st.get("got") or {}
        cmd = got.get("command") or {}

        def keep(rows):
            return [r for r in rows or [] if owner.get(r.get("company")) == i]
        for key in ("needs_you", "now", "upcoming", "done", "ticket_lists"):
            out[key] += keep(cmd.get(key))
        out["sources"].update({k: v for k, v in (cmd.get("sources") or {}).items() if owner.get(k) == i})
        if cmd.get("generated_at") and (out["generated_at"] is None or cmd["generated_at"] > out["generated_at"]):
            out["generated_at"] = cmd["generated_at"]
        cal = got.get("calendar") or {}
        out["calendar"] += keep(cal.get("items"))
        out["truncated"] = out["truncated"] or bool(cal.get("truncated"))
        for key, name in (("calendar_from", "from"), ("calendar_to", "to")):
            if cal.get(name) and (out[key] is None or (cal[name] > out[key] if key == "calendar_from" else cal[name] < out[key])):
                out[key] = cal[name]
        out["schedules"] += keep((got.get("schedules") or {}).get("schedules"))
        out["crew"] += keep((got.get("crew") or {}).get("crew"))
        out["any_ghost"] += keep((got.get("crew") or {}).get("any_ghost"))
        out["connections"] += keep((got.get("connections") or {}).get("connections"))
        flow = got.get("flow") or {}
        out["flow"]["state"] = "ok" if flow.get("state") == "ok" or out["flow"]["state"] == "ok" else out["flow"]["state"]
        out["flow"]["days"] += keep(flow.get("days"))
        for step in FLOW_STEPS:
            out["flow"]["middle"][step] += keep((flow.get("middle") or {}).get(step))
        out["flow"]["fully_done"] += keep(flow.get("fully_done"))
        fleet = flow.get("fleet") or {}
        out["flow"]["runners"] += [r for r in fleet.get("runners") or [] if any(owner.get(c) == i for c in r.get("companies") or [])]
        out["flow"]["as_of"] += keep(fleet.get("as_of"))
        for k in ("in_use", "capacity"):
            v = (fleet.get("slots") or {}).get(k)
            if isinstance(v, int):
                out["flow"]["slots"][k] = (out["flow"]["slots"][k] or 0) + v
        checks = got.get("checks") or {}
        out["checks"]["state"] = "ok" if checks.get("state") == "ok" or out["checks"]["state"] == "ok" else out["checks"]["state"]
        out["checks"]["runs"] += keep(checks.get("runs"))
        out["checks"]["as_of"] += keep(checks.get("as_of"))
        mail = got.get("mail")
        if isinstance(mail, dict):
            # only when a store has the route: a board without one keeps its page as it was
            out.setdefault("mail", {"state": "ok", "companies": []})["companies"] += keep(mail.get("mail"))
        line = got.get("line") or {}
        repos = keep(line.get("repos"))
        if line.get("state") == "ok" and repos:
            out["merge_line"]["state"] = "ok"
            out["merge_line"]["repos"] += repos
    # urgency first, then the soonest due (none last), then the newest: stable sorts, last key first
    out["needs_you"].sort(key=lambda n: n["at"] or "", reverse=True)
    out["needs_you"].sort(key=lambda n: n["due_at"] or "9999")
    out["needs_you"].sort(key=lambda n: -n["urgency"])
    out["now"].sort(key=lambda n: n["since"] or "", reverse=True)
    out["upcoming"].sort(key=lambda n: n["at"])
    out["done"].sort(key=lambda n: n["at"] or "", reverse=True)
    out["calendar"].sort(key=lambda n: n["at"])
    # each company's projects once, from its jobs' health (the newest check wins), by name
    best = {}
    for s in out["schedules"]:
        for p in s.get("projects") or []:
            key = (s["company"], p["project"].lower())
            if key not in best or p["checked_at"] > best[key]["checked_at"]:
                best[key] = dict(p, company=s["company"], url="")
    out["projects"] = sorted(best.values(), key=lambda p: (p["company"], p["project"].lower()))
    # the work in motion, every company on one line each (bromigos_homelab.flowline)
    from . import flowline
    out["flow_line"] = flowline.line(out)
    return out


def empty_flow():
    """The flow of no store: nothing known, every number None."""
    return {"state": "absent", "days": [], "middle": {s: [] for s in FLOW_STEPS}, "fully_done": [], "runners": [],
            "slots": {"in_use": None, "capacity": None}, "as_of": []}


def empty_checks():
    return {"state": "absent", "runs": [], "as_of": []}


def empty_line():
    return {"state": "absent", "repos": []}


class FixtureSource:
    """A session store's service port from a JSON file {"command", "calendar", "schedules",
    "crew"}, for tests and the contract, with shift.StoreSource's Command Center methods (a
    route missing from the file is a store from before it)."""

    def __init__(self, path):
        self.path = path

    def _across(self, path, companies, **query):
        with open(self.path, encoding="utf-8") as f:
            doc = json.load(f)
        kind = path.rsplit("/", 1)[-1]
        if kind not in doc:
            raise S.NoCommandCenter()
        return doc[kind]

    def command(self, companies=None, days=7):
        return self._across("/v1/svc/command", companies)

    def calendar(self, start, end, companies=None):
        return self._across("/v1/svc/calendar", companies)

    def crew(self, companies=None, days=7):
        return self._across("/v1/svc/crew", companies)

    def connections(self, companies=None):
        return self._across("/v1/svc/connections", companies)

    def stats(self, companies=None, days=7):
        return self._across("/v1/svc/stats", companies)

    def checks(self, companies=None):
        return self._across("/v1/svc/checks", companies)

    def line(self, companies=None):
        return self._across("/v1/svc/line", companies)

    def mail(self, companies=None):
        return self._across("/v1/svc/mail", companies)
