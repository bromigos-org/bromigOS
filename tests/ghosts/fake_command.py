"""The stand-in store's Command Center routes (fake.py mixes them in): GET /v1/command,
/v1/calendar, /v1/crew and /v1/schedules across every company the account belongs to, and
POST /v1/t/{company}/feedback and /direction, written to the store's documented contract
(docs/ghosts.md "The Command Center"). Every name is made up: two companies, example-co and
other-co; the accounts are fake.py's. The time is the tests' NOW, Saturday 2026-11-28 12:00 UTC."""
import copy
import json
import re
import urllib.parse

ROLES = {"test-token": {"example-co": "owner", "other-co": "owner"}, "member-token": {"example-co": "member"}}
COMPANIES = [{"slug": "example-co", "name": "Example Co", "color": 0}, {"slug": "other-co", "name": "Other Co", "color": 1}]
A = "ses_0k2m4n6p8q0r2s4t6v8w0x2y4z"
B = "ses_1a3b5c7d9e1f3g5h7j9k1m3n5p"
C = "ses_2b4c6d8e0f2g4h6j8k0m2n4p6q"
JOBS = "ses_7h9j1k3m5n7p9q1r3s5t7v9w1x"
REQ = "req_3c5d7e9f1g3h5j7k9m1n3p5q7r"
DRAFT = "req_6f8g0h2j4k6m8n0p2q4r6s8t0v"


def conn(id_, group, name, state, **more):
    row = {"id": id_, "group": group, "name": name, "provider": None, "state": state, "as_whom": None, "since": None, "may": [], "outward": False,
           "last_ok": None, "last_refused": None, "refused_reason": None, "expires_at": None, "detail": None, "needs": None, "connect": "lab",
           "host": None, "account": None, "borrowed_from": None, "customer_data": None, "budget": None, "switches": None, "acts": None,
           "queries": None, "usage": None}
    row.update(more)
    return row


# What each company has connected for its agents (GET /v1/connections; the engine's docs/connections.md).
CONNECTIONS = {
    "example-co": {"synced_at": "2026-11-28T11:50:00Z", "heard_at": "2026-11-28T11:58:00Z", "stale": False, "says": None, "entries": [
        conn("google", "workspace", "Google Workspace", "connected", connect="oauth", as_whom="agents@example.com", last_ok="2026-11-28T11:00:00Z",
             may=["read", "write", "act"]),
        conn("mail", "mail", "Email", "not_available", connect="later", needs="A decision first: what the lab may read from a company inbox."),
        conn("plane", "tracker", "Plane", "connected", connect="token", last_ok="2026-11-28T10:00:00Z"),
        conn("github", "code", "GitHub", "not_connected", connect="token", needs="Install the business's GitHub App on its organisation."),
        conn("claude_1", "models", "Claude account 1", "benched", account="1", as_whom="personal", since="2026-03-01T00:00:00Z",
             expires_at="2027-03-01T00:00:00Z",
             usage={"state": "resting", "used_pct": 100, "window": "seven_day", "resets_at": "2026-11-28T20:00:00Z", "until": "2026-11-28T20:00:00Z",
                    "as_of": "2026-11-28T11:40:00Z"}),
        conn("claude_2", "models", "Claude account 2", "connected", account="2", last_ok="2026-11-28T11:00:00Z", as_whom="company address",
             since="2026-11-20T00:00:00Z", expires_at="2027-11-20T00:00:00Z",
             usage={"state": "available", "used_pct": 18, "window": "seven_day", "resets_at": None, "until": None, "as_of": "2026-11-28T11:40:00Z"}),
        conn("switches", "budgets", "Making things", "on", connect="settings", switches={"acts": "on", "outward": "off", "stop": False}),
        conn("budget.studio", "budgets", "Budget: studio", "on", connect="settings",
             budget={"unit": "credits", "period": "week", "period_end": None, "budget": "500", "spent": "140", "reserved": "0", "left": "360",
                     "per_act": "60", "per_run": "120", "acts": 6, "unknown": 0, "refused_24h": 1, "held": 0}),
    ]},
    "other-co": {"synced_at": "2026-11-28T11:50:00Z", "heard_at": "2026-11-28T11:00:00Z", "stale": True, "says": None, "entries": [
        conn("google", "workspace", "Google Workspace", "needs_signin", connect="oauth", as_whom="founder@other.example",
             last_refused="2026-11-28T09:00:00Z", refused_reason="consent_needed"),
        conn("claude_1", "models", "Claude account 1", "connected", account="1", borrowed_from="example-co"),
        conn("tools", "tools", "The business's own tools", "not_connected", connect="token",
             needs="List the product's connection, its reads and its acts in the lab's settings, then store its token."),
    ]},
}


def ghost(gid):
    return {"id": gid, "roster": "public", "assigned_by": "role", "identity_version": "public-2026-11-28"}


def request_row(rid, short, question, category="direction", options=None, recommendation=None, expires="2026-11-29T09:00:00Z"):
    return {"request_id": rid, "short_id": short, "session_id": A, "short_session": "GS-13", "category": category,
            "reserved": category == "money", "question": question, "cost": None, "audience": None,
            "recommendation": recommendation, "expires_at": expires, "state": "open", "version": 1, "eligible_me": True,
            "options": options or []}


def yes_row(ident, what, says, uses=0, last=None, lasts="always", whom="schedule:blog-writer", words="the job Blog writer"):
    """One standing approval, as the session store's GET /v1/t/{company}/yeses has it."""
    return {"id": ident, "what": what, "says": says, "lasts": lasts, "stands": True, "task": None, "request": None, "given_by": "Alex",
            "given_at": "2026-11-20T12:00:00Z", "expires_at": None, "taken_back_by": None, "taken_back_at": None, "uses": uses, "last_used_at": last,
            "last_used_by": words if last else None, "for": whom, "for_words": words, "wide": whom == "everyone", "can_widen": whom != "everyone",
            "covers": ("Every job and every ghost in the company's lab may do this, until you take it back." if whom == "everyone"
                       else f"Every time {words} does this, until you take it back. No one else in the lab.")}


YESES = {"example-co": {
    "yeses": [yes_row("yes_" + "a" * 24, "act:publish", "Publish a finished article on the website", 14, "2026-11-28T10:00:00Z"),
              dict(yes_row("yes_" + "b" * 24, "act:old_one", "Something taken back"), stands=False)],
    "wanted": [{"what": "mail:send", "says": "Send a mail the keeper wrote, when it follows a rule you set, without asking you first", "for": "mail",
                "by_words": "the mail keeper", "times": 3, "refused": 1, "last_at": "2026-11-28T09:00:00Z", "asked_every_time": None, "can_give": True},
               {"what": "act:delete_post", "says": "Delete a post", "for": "ghost:builder", "by_words": "Builder · Max", "times": 1, "refused": 0,
                "last_at": "2026-11-27T09:00:00Z", "asked_every_time": "it deletes or cancels something", "can_give": False}]}}


NEEDS = [
    {"company": "example-co", "kind": "request", "urgency": 3, "title": "Which track goes under the demo video?",
     "why": "Q-41 needs you: a direction question", "at": "2026-11-28T10:40:00Z", "due_at": "2026-11-29T09:00:00Z",
     "session_id": A, "short_id": "GS-13", "ghost": ghost("deepwire"), "schedule_id": None,
     "request": request_row(REQ, "Q-41", "Which track goes under the demo video?", recommendation="house",
                            options=[{"id": "house", "label": "House track", "effect": "Uses the bundled loop", "kind": "choose"},
                                     {"id": "none", "label": "No music", "effect": "Silent video", "kind": "alternative"}]),
     "open": f"/c/example-co/s/{A}/request/{REQ}"},
    {"company": "other-co", "kind": "schedule_draft", "urgency": 2, "title": "Add the job Stale tickets?",
     "why": "VECTOR drafted a job", "at": "2026-11-28T11:48:00Z", "due_at": "2026-11-30T15:00:00Z", "session_id": B,
     "short_id": "GS-33", "ghost": ghost("vector"), "schedule_id": None,
     "request": request_row(DRAFT, "Q-7", "Add the job Stale tickets?", recommendation="add", expires="2026-11-30T15:00:00Z",
                            options=[{"id": "add", "label": "Add it", "effect": "Merge the job file", "kind": "choose"},
                                     {"id": "not_now", "label": "Not now", "effect": "Close the pull request", "kind": "decline"}]),
     "schedule": {"action": "add", "company": "other-co", "id": "stale-tickets", "title": "Stale tickets", "when": "mon 09:00",
                  "cron": "0 9 * * 1", "timezone": "America/Los_Angeles", "next_run": "2026-11-30T17:00:00Z",
                  "tools": ["tracker-read"], "may_file": 0, "auto_start": False, "model_tier": "subscription", "ghost_role": "scribe",
                  "pr": {"repo": "agents", "number": 12, "url": "https://github.com/other-co/agents/pull/12"}, "because": "asked"},
     "open": f"/c/other-co/s/{B}/request/{DRAFT}"},
    {"company": "example-co", "kind": "failed_run", "urgency": 2, "title": "Competitor watch failed",
     "why": "Its last run failed; it tries once more inside its window", "at": "2026-11-28T08:05:00Z", "due_at": None,
     "session_id": JOBS, "short_id": "GS-4", "ghost": ghost("sable"), "schedule_id": "competitor-watch", "request": None,
     "open": f"/c/example-co/s/{JOBS}"},
    {"company": "example-co", "kind": "stuck", "urgency": 1, "title": "Board: sprites flicker on resize",
     "why": "Stuck · fix rounds used up", "at": "2026-11-28T07:00:00Z", "due_at": None, "session_id": C, "short_id": "GS-11",
     "ghost": ghost("redline"), "schedule_id": None, "request": None, "open": f"/c/example-co/s/{C}"},
]
NOW_ITEMS = [
    {"company": "other-co", "session_id": B, "short_id": "GS-31", "kind": "fleet_task", "title": "Fix the checkout redirect",
     "ghost": ghost("redline"), "lane": "working", "phrase": "Checks running", "next_actor": "ghost",
     "since": "2026-11-28T11:38:00Z", "attempt": {"number": 1, "mode": "new", "started_at": "2026-11-28T11:38:00Z"},
     "schedule_id": None, "open": f"/c/other-co/s/{B}"},
    {"company": "example-co", "session_id": A, "short_id": "GS-13", "kind": "fleet_task",
     "title": "Add a dark mode switch to the settings page", "ghost": ghost("fandroid"), "lane": "working",
     "phrase": "Reviewing · gate", "next_actor": "reviewer", "since": "2026-11-28T11:12:00Z", "attempt": None,
     "schedule_id": None, "open": f"/c/example-co/s/{A}"},
]


def run(company, at, title, sid, state="planned", kind="run", ghost_id="sibyl", **kw):
    return dict({"company": company, "kind": kind, "at": at, "title": title, "schedule_id": sid, "state": state,
                 "ghost": ghost_id, "ghost_role": "analyst", "model_tier": "subscription", "tools": ["github-read"],
                 "may_file": 0, "url": None, "session_id": JOBS, "open": f"/c/{company}/s/{JOBS}"}, **kw)


CALENDAR = [
    run("example-co", "2026-11-28T08:02:00Z", "Competitor watch", "competitor-watch", "failed", "ran", "sable",
        url="https://github.com/example-co/agents/actions/runs/901"),
    run("example-co", "2026-11-28T00:20:00Z", "Shift doctor", "shift-doctor", ghost_id="failsafe", count=11, every="hourly :20"),
    run("example-co", "2026-11-28T12:20:00Z", "Shift doctor", "shift-doctor", ghost_id="failsafe", count=12, every="hourly :20"),
    run("other-co", "2026-11-28T16:00:00Z", "Weekly recap", "weekly-recap", ghost_id="nixie"),
    run("example-co", "2026-11-28T18:00:00Z", "Agent summary", "agent-summary"),
    run("example-co", "2026-11-29T18:00:00Z", "Agent summary", "agent-summary"),
    {"company": "example-co", "kind": "deadline", "at": "2026-11-29T09:00:00Z", "title": "Q-41 expires",
     "state": "due", "request_id": REQ, "short_id": "Q-41", "schedule_id": None, "session_id": A,
     "open": f"/c/example-co/s/{A}/request/{REQ}"},
    run("other-co", "2026-11-30T15:00:00Z", "Market research", "market-research", ghost_id="sable"),
    run("example-co", "2026-11-30T15:00:00Z", "Mission Control", "mission-control"),
    run("other-co", "2026-12-02T19:00:00Z", "Founders brief", "founders-brief", "paused"),
    run("example-co", "2026-12-04T00:00:00Z", "Weekly recap", "weekly-recap", ghost_id="nixie"),
]
DONE = [
    {"company": "example-co", "kind": "merged", "title": "Fix the theme switcher's preview on wide screens",
     "at": "2026-11-28T10:00:00Z", "session_id": A, "short_id": "GS-12", "seq": 11, "seen_seq": 9, "ghost": ghost("fandroid"),
     "url": "https://github.com/example-co/widgets/pull/35", "schedule_id": None, "feedback": None},
    {"company": "other-co", "kind": "digest", "title": "Founders brief", "at": "2026-11-28T08:58:00Z", "session_id": JOBS,
     "short_id": "GS-8", "seq": 40, "seen_seq": 36, "ghost": ghost("sibyl"), "url": "https://github.com/other-co/agents/issues/89",
     "schedule_id": "founders-brief", "feedback": {"rating": "up", "at": "2026-11-28T11:00:00Z"}},
    {"company": "example-co", "kind": "finding", "title": "Shift doctor: a lane waited 31 minutes for a runner",
     "at": "2026-11-28T10:20:00Z", "session_id": JOBS, "short_id": "GS-5", "seq": 120, "seen_seq": 117,
     "ghost": ghost("failsafe"), "url": None, "schedule_id": "shift-doctor", "feedback": None},
]
CREW = [
    {"company": "example-co", "ghost": "fandroid", "roles": ["coder"], "schedules": [],
     "week": {"sessions": 6, "attempts": 9, "merged": 4, "closed": 1, "reviews": 0, "runs": 0, "runs_failed": 0},
     "success_rate": 0.8, "success_basis": "4 of 5 pull requests merged, last 30 days", "cost_tier": "subscription",
     "last_seen_at": "2026-11-28T11:12:00Z", "now": 1},
    {"company": "example-co", "ghost": "failsafe", "roles": ["ci_doctor"], "schedules": ["ci-doctor", "shift-doctor"],
     "week": {"sessions": 0, "attempts": 0, "merged": 0, "closed": 0, "reviews": 0, "runs": 182, "runs_failed": 1},
     "success_rate": 0.99, "success_basis": "181 of 182 runs filed, last 30 days", "cost_tier": "subscription",
     "last_seen_at": "2026-11-28T11:20:00Z", "now": 0},
    {"company": "example-co", "ghost": "not_on_the_roster", "roles": ["reviewer"], "schedules": [],
     "week": {"sessions": 0, "attempts": 0, "merged": 0, "closed": 0, "reviews": 11, "runs": 0, "runs_failed": 0},
     "success_rate": None, "success_basis": None, "cost_tier": "frontier", "last_seen_at": None, "now": 0},
    {"company": "other-co", "ghost": "nixie", "roles": ["scribe"], "schedules": ["weekly-recap", "content-calendar"],
     "week": {"sessions": 0, "attempts": 0, "merged": 0, "closed": 0, "reviews": 0, "runs": 3, "runs_failed": 0},
     "success_rate": 1.0, "success_basis": "3 of 3 runs filed, last 30 days", "cost_tier": "subscription",
     "last_seen_at": "2026-11-28T09:00:00Z", "now": 0},
]
SOURCES = {"example-co": [{"adapter": "feed", "last_ok_at": "2026-11-28T11:56:00Z", "last_event_at": "2026-11-28T11:56:00Z",
                           "stale_after": "2026-11-28T12:26:00Z"}],
           "other-co": [{"adapter": "feed", "last_ok_at": "2026-11-28T09:00:00Z", "last_event_at": "2026-11-28T09:00:00Z",
                         "stale_after": "2026-11-28T09:30:00Z"}]}


TICKET = "aaaaaaaa-0000-4000-8000-000000000001"
TRACKER = {
    "items": [
        {"company": "example-co", "tracker": "plane", "project": "EX", "ref": "EX-12", "title": "Ship the settings page", "state": "In Progress",
         "group": "started", "priority": "high", "due": "2026-11-29", "start": None, "cycle": {"id": "c1", "name": "Cycle 4", "end": "2026-12-04"},
         "modules": [], "labels": [], "assignees": [{"kind": "person", "ghost": None, "name": "pat"}, {"kind": "ghost", "ghost": "fandroid", "name": None}],
         "intake": None, "link_only": False, "url": "https://tracker.example.org/example-co/browse/EX-12/", "session_id": JOBS,
         "open": f"/c/example-co/s/{JOBS}"},
        {"company": "example-co", "tracker": "plane", "project": "EX", "ref": "EX-14", "title": "Write the release notes", "state": "Todo",
         "group": "unstarted", "priority": "none", "due": None, "start": None, "cycle": None, "modules": [], "labels": [],
         "assignees": [], "intake": None, "link_only": False, "url": None, "session_id": JOBS, "open": f"/c/example-co/s/{JOBS}"},
    ],
    "cycles": [{"company": "example-co", "tracker": "plane", "project": "EX", "id": "c1", "name": "Cycle 4", "start": "2026-11-27",
                "end": "2026-12-04", "total": 12, "done": 5, "percent": 42}],
    "modules": [{"company": "example-co", "tracker": "plane", "project": "EX", "id": "m1", "name": "Settings", "status": "in-progress",
                 "start": None, "target": "2026-12-20", "total": 20, "done": 5, "percent": 25, "lead": None}],
    "projects": [{"company": "example-co", "tracker": "plane", "project": "EX", "synced_at": "2026-11-28T11:50:00Z", "timezone": "UTC",
                  "session_id": JOBS}],
}


class Command:
    """The Command Center's state. Tests change it directly."""

    def __init__(self):
        self.flows, self.clients, self.connect_refusal = {}, [], None
        self.no_client = False        # True: the company's Google clients aren't in the lab yet (start refuses no_client)
        self.no_desktop = False       # True: the web client is there, the desktop one isn't
        self.no_ready = False         # True: a receiver from before GET /v1/connect/google/ready (404)
        self.ready_after = 0          # Ready answers web: false this many times first (the lab picking the clients up)
        self.readies = 0
        self.removed, self.uses = [], []      # further Google accounts removed, and who-may-use changes
        # the lab's callback on its private network: a name that resolves in these tests, unless a test says otherwise
        self.callback, self.loopback_code = "https://localhost/v1/connect/google/callback", "4/0A-loopback-code"
        self.tracker = False          # True: a store with the tracker (yours, plates, due dates, /v1/tracker)
        self.enabled = True           # False: a store from before these routes (404)
        self.feedback = []            # bodies of every feedback taken
        self.directions = []          # bodies of every direction taken
        self.keys = {}
        self.lead_facts = {}          # {company: {other: [facts]}}: GET|PUT /v1/t/{c}/lead-questions; none: off
        self.lead_facts_puts, self.lead_facts_refuse = [], ""
        self.lead_facts_said = None             # an answer to the PUT that is not the list
        self.lead_facts_meanwhile = None        # what another owner makes of it between the read and the PUT: 409
        self.yeses = copy.deepcopy(YESES)  # GET /v1/t/{c}/yeses, per company
        self.schedules = []           # GET /v1/schedules' rows (the store's `schedules[]`)
        # `bromigos mail` (the engine's docs/mail.md, "Sending"): the switch bodies the receiver took, the
        # store's asks per company (GET /v1/t/{c}/mail/asks), and the Send / Not now bodies it took.
        self.mail_switches, self.mail_sends = [], []
        self.mail_asks = {"example-co": [
            {"ask_id": "k0123456789abcdef", "account": "default", "draft": "r-512", "thread": "18c2f0a1b2c3d4e5", "kind": "follow_up",
             "recipients": 1, "why": "the founder asked to be asked", "at": "2026-12-08T17:00:00Z",
             "link": "https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4e5", "answer": None, "sent": False, "can_send": True},
            {"ask_id": "k00000000000000aa", "account": "nick", "draft": "r-400", "thread": "18c2f0a1b2c3d4ff", "kind": "reply",
             "recipients": 2, "why": "no auto rule the founder listed holds", "at": "2026-12-07T17:00:00Z",
             "link": "https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4ff", "answer": {"choice": "send", "result": "done", "why": "sent"},
             "sent": True, "can_send": False}]}
        # The mailbox page's view (GET /v1/t/{c}/mail, the engine's mailstore.view): no address anywhere.
        self.mail_view = {"example-co": {
            "mailboxes": [{"account": "default", "at": "2026-12-10T17:00:00Z", "dry_run": False, "seen": 12, "acted": 5, "would": 0, "needs_you": 1}],
            "acts": [
                {"act_id": "a00000000000000a1", "account": "default", "op": "archive", "thread": "18c2f0a1b2c3d401", "why": "a newsletter, read later",
                 "by": "keeper", "dry_run": False, "at": "2026-12-10T17:00:05Z", "undo": None, "can_undo": True},
                {"act_id": "a00000000000000a2", "account": "default", "op": "filter_create", "thread": "18c2f0a1b2c3d402",
                 "why": "five receipts from one sender in a week", "by": "keeper", "dry_run": False, "at": "2026-12-10T17:00:04Z",
                 "undo": None, "can_undo": True},
                {"act_id": "a00000000000000a3", "account": "default", "op": "label_create", "thread": "18c2f0a1b2c3d402", "why": "receipts",
                 "by": "keeper", "dry_run": False, "at": "2026-12-10T17:00:03Z", "undo": "done", "can_undo": False}],
            "proposals": [{"proposal_id": "p00000000000000b1", "account": "default", "thread": "18c2f0a1b2c3d403", "category": "updates",
                           "label": "Ghosts/Updates", "archive": True, "cases": 3, "why": "the same sender's updates, read and archived",
                           "at": "2026-12-10T16:00:00Z", "answer": None, "can_decide": True}],
            "asks": [{"ask_id": "k0123456789abcdef", "account": "default", "draft": "r-512", "thread": "18c2f0a1b2c3d4e5", "kind": "follow_up",
                      "recipients": 1, "why": "the founder asked to be asked", "at": "2026-12-08T17:00:00Z",
                      "link": "https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4e5", "answer": None, "sent": False, "can_send": True}],
            "sent": [], "count": 3, "needs_you": 3, "corrected_7d": 2}}
        self.mail_view_route = True   # False: a store from before GET /v1/t/{c}/mail (404)
        self.choices = {}             # a job's run-now choices: id -> {"job", "polls", "refuse"}
        self.run_refusal = None       # the tick's line when it refuses a run
        self.stopped = {}             # company -> the stop switch the receiver took
        self.stop_reported = True     # False: the lab never reports the switch (a broker that stopped)
        self.no_stop_route = False    # True: a receiver older than the stop switch
        self.no_stop_check = False    # True: a receiver with the stop but not its check (refuses "check" as bad_request)
        self.tools = {}               # (company, row) -> the fields the receiver took (the test reads them)
        self.claude = []              # what POST /v1/connect/claude/store took, in order (the test reads it)
        self.no_claude_route = False  # a receiver older than the Claude pool
        self.sites, self.site_calls = {}, []   # what POST /v1/connect/site/store kept, and every call to it
        self.site_refuses, self.no_site_route = None, False
        self.tools_names = {"example-co": {"admin": True, "connections": {"funnel": "client", "studio": "token", "notify_slack": "token"}}}
        self.tool_report = "connected"  # what the lab reports for a stored row: connected, refused, stored, or None (never reports)
        self.tool_answer = {}           # more of the receiver's answer to a stored value (`wait`, `uses`)
        # `bromigos company setup`: what the lab's settings say it makes per company, each with what its write
        # comes to (made, already, or a failure's reason), and what it can't make; a company not here answers 409
        self.setup = {"example-co": {"secrets": [("signing_key", "made", None), ("webhook_secret", "already", None),
                                                 ("relay_key", "failed", "the receiver's policy does not let it make this one (403)")],
                                     "remains": ["the gateway key: made by the lab's own key play"]}}
        self.setups = []              # bodies of every setup asked
        self.readers = set()          # tokens that may read but not act (the receiver refuses them, 403)
        self.no_setup_route = False   # True: a receiver older than company setup (404)
        # `bromigos connect github`: the companies the lab is set up for (their GitHub organisation), the
        # flows started, what the App can read once the lab has it, and how a flow ends
        self.github = {"example-co": {"org": "example-org", "site": "https://example.com", "events_hook": "https://events.example.org/in/example-co/github"}}
        self.github_no_events = False  # True: a receiver from before the events App (refuses the field, 400)
        # What the lab's events start answers for an events App made before: None (Create), "update" (it lacks
        # actions: write and variables: read: its permissions page), "review" (its installation hasn't approved
        # them: the installation's page), "already" (nothing to do), or "foreign" (an update page elsewhere).
        self.github_events_mode = None
        self.github_account = None        # "user": the company's GitHub is a person's own account (the personal space)
        # The pin bot App (`--lab-pins`): its repository in the lab's settings, and what Start answers
        # (None: Create; "already": installed; "old": a receiver from before it, 400).
        self.github_lab_pins_repository = "lab"
        self.github_lab_pins_mode = None
        # The scheduled jobs' App (`--schedule`): the repositories the lab lists to tick, and what Start
        # answers (None: Create; "already": installed; "install": made before, not installed; "old": a
        # receiver from before it, 400).
        self.github_schedule_to_tick = ["app", "docs", "agents"]
        self.github_schedule_mode = None
        # The merge queue's App (`--merge-queue`): the same answers by the same modes.
        self.github_merge_queue_mode = None
        self.github_starts, self.github_flows = [], {}
        self.github_reads = {"listed": True, "repositories": ["app", "docs"], "missing": ["site"], "compared": True,
                             "permissions": {"contents": "read", "metadata": "read"}}
        self.github_waits = 1         # how many asks answer `no_app` before the lab has the App
        self.github_already = False   # True: the company's broker holds an App already
        self.github_refusal = None    # the words of a flow that ends refused (an App stored already, say)
        self.no_github_route = False  # True: a receiver older than the egress App (404)
        self.github_no_base = False   # True: a receiver from before `base` (refuses the field, 400)
        # What the lab's start answers for an App made before: None (Create), "resumed" (installed: kept),
        # "install" (not installed: its install page), "retired" (gone: retired, then Create),
        # "picking_up" (409) or "unchecked" (503: GitHub couldn't be asked).
        self.github_mode = None
        # A connect is the owner's, not the access token's: a renewed token is the same person.
        self.same_person = {}         # a renewed token -> the token it renewed
        # Notices to Slack or Discord: each company's notice channels the lab's settings name, how
        # they deliver, the company's must-see kinds (on, who changed it, when), and the test
        # messages asked for. A test takes `notify_test_polls` answers to come back with
        # `notify_test_outcome` (state, took, why), or never when that is None.
        self.notify_channels = {"example-co": ["notify_slack", "notify_discord"]}
        self.delivering = {"notify_slack": True, "notify_discord": False}
        self.must_see = {"example-co": {"money": (True, None, None),
                                        "stuck": (False, {"kind": "person", "person_id": "prs_5k7m9p1r3t5v7x9z1b3d5f7h9j",
                                                          "name": "Sam Rivera"}, "2026-11-27T17:30:00Z"),
                                        "alert": (True, None, None)}}
        self.notify_tests = {}
        self.notify_test_polls = 1
        self.notify_test_outcome = ("sent", True, None)
        self.no_notify_routes = False # True: a receiver and store older than these routes (404)
        self.notify_store_old = False # True: a receiver newer than its store (502 store_too_old)
        self.switches = []            # bodies of every must-see switch taken


class CommandRoutes:
    """Mixed into fake.Handler. Each returns True when it answered."""

    def _co_roles(self):
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        return ROLES.get(self.store.command.same_person.get(token, token), {})

    def _companies(self, qs):
        roles = self._co_roles()
        wanted = [s for s in (qs.get("companies") or "").split(",") if s] or None
        return [dict(c, role=roles[c["slug"]]) for c in COMPANIES if c["slug"] in roles and (wanted is None or c["slug"] in wanted)]

    def _lead_facts_doc(self, company):
        return {"schema": 1, "offers": ["engine", "fleet", "flow"], "companies": [{"company": c, "facts": f} for c, f in self.store.command.lead_facts[company].items()],
                                     "changes": [{"company": "other-co", "facts": ["engine"], "by": "Alex", "account": "u-1", "at": "2026-11-27T12:00:00Z"}],
                                     "sheet": None, "next": None,
                                     "questions": [{"id": "lqn_1", "side": "in", "company": "other-co", "facts": ["engine"], "state": "given", "given": {}, "read_at": None, "origin": None,
                                                    "at": "2026-11-28T10:00:00Z"},
                                                   {"id": "lqn_2", "side": "out", "company": "other-co", "facts": ["fleet", "flow"], "state": "not_open", "given": None, "read_at": None,
                                                    "origin": {"kind": "owner", "ref": "dir_1"}, "at": "2026-11-28T09:00:00Z"}]}

    def command_get(self, parts, qs):
        st = self.store.command
        if parts[:2] == ["v1", "t"] and len(parts) == 4 and parts[3] == "mail":
            role = self._co_roles().get(parts[2])
            if role is None or not st.mail_view_route:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "the mailbox is the owners'"}})
            else:
                self.send_json(200, {"schema": 1, **st.mail_view.get(parts[2], {"mailboxes": [], "acts": [], "proposals": [], "asks": [],
                                                                                  "sent": [], "count": 0, "needs_you": 0, "corrected_7d": 0})})
            return True
        if parts[:2] == ["v1", "t"] and len(parts) == 5 and parts[3:] == ["mail", "asks"]:
            role = self._co_roles().get(parts[2])
            if role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "the mailbox is the owners'"}})
            else:
                self.send_json(200, {"schema": 1, "asks": st.mail_asks.get(parts[2], [])})
            return True
        if parts[:4] == ["v1", "connect", "github", "flows"] and len(parts) == 5:
            flow = st.github_flows.get(parts[4])
            asker = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if flow is None or flow["by"] != st.same_person.get(asker, asker):
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "No such connect."}})
                return True
            flow["polls"] += 1
            app = {"name": "Example Co lab reader", "slug": "example-co-lab-reader"}
            if flow.get("schedule"):
                mq = bool(flow.get("merge_queue"))
                names = tuple(f"github-{'merge-queue' if mq else 'schedule'}-app-{p}" for p in ("id", "key", "installation"))
                app = ({"name": "Example Co merge queue", "slug": "example-co-merge-queue"} if mq else
                       {"name": "Example Co scheduled jobs", "slug": "example-co-scheduled-jobs"})
                body = ({"state": "pending", "app": None, "entries": [], "words": "Waiting for GitHub: press Create GitHub App."} if flow["polls"] == 1 else
                        {"state": "installing", "app": app, "entries": [{"name": n, "state": "made"} for n in names[:2]],
                         "words": "GitHub made Example Co scheduled jobs, and the lab stored it."} if flow["polls"] == 2 else
                        {"state": "done", "app": app, "kind": "merge-queue" if mq else "schedule", "entries": [{"name": n, "state": "made"} for n in names],
                         "words": (f"{app['name']} is installed. The lab picks it up within 10 minutes; the merge queue in the lab signs in "
                                   "with it from then on." if mq else
                                   "Example Co scheduled jobs is installed. The lab picks it up within 10 minutes; from then on the "
                                   "scheduled jobs spend their own GitHub allowance, not the fleet's.")})
                self.send_json(200, dict({"schema": 1, "flow": parts[4], "company": flow["company"]}, **body))
                return True
            if flow.get("lab_pins"):
                names = ("github-lab-pins-app-id", "github-lab-pins-app-key", "github-lab-pins-app-installation")
                app = {"name": "Example Co lab pins", "slug": "example-co-lab-pins"}
                body = ({"state": "pending", "app": None, "entries": [], "words": "Waiting for GitHub: press Create GitHub App."} if flow["polls"] == 1 else
                        {"state": "installing", "app": app, "entries": [{"name": n, "state": "made"} for n in names[:2]],
                         "words": "GitHub made Example Co lab pins, and the lab stored it."} if flow["polls"] == 2 else
                        {"state": "done", "app": app, "kind": "lab-pins", "entries": [{"name": n, "state": "made"} for n in names],
                         "words": "Example Co lab pins is installed. The lab picks it up within 10 minutes; the pin bot's next round then "
                                  "opens its pull request."})
                self.send_json(200, dict({"schema": 1, "flow": parts[4], "company": flow["company"]}, **body))
                return True
            if flow.get("events"):
                names = ("github-events-app-id", "github-events-app-key", "github-events-webhook-secret", "event-relay-key",
                         "github-events-app-installation")
                app = {"name": "Example Co lab events", "slug": "example-co-lab-events"}
                body = ({"state": "pending", "app": None, "entries": [], "words": "Waiting for GitHub: press Create GitHub App."} if flow["polls"] == 1 else
                        {"state": "installing", "app": app, "entries": [{"name": n, "state": "made"} for n in names[:4]],
                         "words": "GitHub made Example Co lab events, and the lab stored it."} if flow["polls"] == 2 else
                        {"state": "done", "app": app, "kind": "events", "entries": [{"name": n, "state": "made"} for n in names],
                         "words": "Example Co lab events is installed."})
                self.send_json(200, dict({"schema": 1, "flow": parts[4], "company": flow["company"]}, **body))
                return True
            if flow["polls"] == 1:
                body = {"state": "pending", "app": None, "entries": [], "words": "Waiting for GitHub: press Create GitHub App."}
            elif flow["polls"] == 2:
                body = {"state": "installing", "app": app, "entries": [{"name": "github-app-id", "state": "made"}, {"name": "github-app-key", "state": "made"}],
                        "words": "GitHub made Example Co lab reader, and the lab stored its id and key."}
            elif st.github_refusal:
                body = {"state": "refused", "error": "already", "app": app, "entries": [{"name": "github-app-id", "state": "already"}],
                        "words": st.github_refusal}
            else:
                body = {"state": "done", "app": app, "entries": [{"name": n, "state": "made"} for n in ("github-app-id", "github-app-key", "github-app-installation")],
                        "words": "Example Co lab reader is installed. The lab picks it up within 10 minutes; the terminal says what it can read."}
            self.send_json(200, dict({"schema": 1, "flow": parts[4], "company": flow["company"]}, **body))
            return True
        if parts == ["v1", "connect", "google", "ready"] and not st.no_ready:
            # The receiver's Ready (the engine's sessions/connect.py google_ready): a founder; two booleans.
            role = self._co_roles().get(qs.get("company"))
            if role != "owner":
                self.send_json(404 if role is None else 403, {"schema": 1, "error": {"code": "unknown_company" if role is None else "not_company_owner",
                                                                                     "message": "No such company." if role is None else "Only a founder."}})
                return True
            st.readies += 1
            web = not st.no_client and st.readies > st.ready_after
            desktop = web and not st.no_desktop
            self.send_json(200, {"schema": 1, "company": qs["company"], "web": web, "desktop": desktop,
                                 "words": "Both sign-in clients are in the lab." if web and desktop else
                                 "The business's Google sign-in (web client) isn't set up in the lab yet: hand it the client files first."})
            return True
        if parts[:3] == ["v1", "connect", "flows"] and len(parts) == 4:
            flow = st.flows.get(parts[3])
            if flow is None or flow["by"] != self.headers.get("Authorization", ""):
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "No such sign-in."}})
                return True
            flow["polls"] += 1
            done = flow["polls"] >= 2
            body = {"schema": 1, "flow": parts[3], "state": ("refused" if st.connect_refusal else "done") if done else "pending",
                    "words": (st.connect_refusal or "Connected as agents@example.com. Every screen shows it within about six minutes.") if done
                    else "Waiting for Google's sign-in.", "as_whom": "agents@example.com" if done and not st.connect_refusal else None}
            self.send_json(200, body)
            return True
        if parts[:2] == ["v1", "t"] and len(parts) == 5 and parts[3:] == ["notify", "outside"]:
            role = self._co_roles().get(parts[2])
            if st.no_notify_routes or role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role == "viewer":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "a viewer reads the shift only"}})
            else:
                self.send_json(200, self.outside(parts[2]))
            return True
        if parts[:2] == ["v1", "t"] and len(parts) == 5 and parts[3] == "choices":
            ch = st.choices.get(parts[4])
            if ch is None or parts[2] not in self._co_roles():
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
                return True
            ch["polls"] += 1
            state = "queued" if ch["polls"] < 2 else ("refused" if st.run_refusal else "done")
            line = None if state == "queued" else (st.run_refusal or f"Started: {ch['title']} runs now.")
            self.send_json(200, {"schema": 1, "choice_id": parts[4], "choice": "run_again", "state": state, "line": line,
                                 "session_id": JOBS})
            return True
        if parts[:2] == ["v1", "t"] and len(parts) == 4 and parts[3] == "yeses":
            role = self._co_roles().get(parts[2])
            if role != "owner":
                self.send_json(403 if role else 404, {"schema": 1, "error": {"code": "forbidden", "message": "an owner says what may go outside the company"}})
            else:
                self.send_json(200, {"schema": 1, **st.yeses.get(parts[2], {"yeses": [], "wanted": []})})
            return True
        if parts[:2] == ["v1", "t"] and len(parts) == 4 and parts[3] == "lead-questions":
            role = self._co_roles().get(parts[2])
            if not role or parts[2] not in st.lead_facts:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "an owner says what another company's lead may ask"}})
            else:
                self.send_json(200, self._lead_facts_doc(parts[2]))
            return True
        if parts[:1] != ["v1"] or len(parts) != 2 or parts[1] not in ("command", "calendar", "crew", "schedules", "tracker",
                                                                                  "connections"):
            return False
        if not st.enabled or (parts[1] == "tracker" and not st.tracker):
            self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            return True
        cos = self._companies(qs)
        mine = {c["slug"] for c in cos}
        pick = lambda rows: [r for r in rows if r["company"] in mine]  # noqa: E731
        if parts[1] == "command":
            needs = pick(NEEDS)
            body = {"schema": 1, "generated_at": "2026-11-28T12:00:00Z", "companies": cos, "needs_you": needs,
                    "now": pick(NOW_ITEMS), "upcoming": [i for i in pick(CALENDAR) if i["at"] >= "2026-11-28T12:00:00Z"],
                    "done": pick(DONE), "counts": {"needs_you": len(needs), "now": len(pick(NOW_ITEMS)), "upcoming_today": 4,
                                                   "done": len(pick(DONE))},
                    "sources": {s: SOURCES[s] for s in mine}}
            if st.tracker:
                due = {"company": "example-co", "kind": "tracker_due", "urgency": 1, "title": "Ship the settings page", "why": "EX-12 is due: 2026-11-29",
                       "at": None, "due_at": "2026-11-29T17:00:00Z", "short_id": "EX-12", "ref": "EX-12", "ghost": None, "request": None,
                       "schedule_id": None, "session_id": JOBS, "open": f"/c/example-co/s/{JOBS}"}
                body["needs_you"] = needs + [due] if "example-co" in mine else needs
                body["yours"] = [TRACKER["items"][0]] if "example-co" in mine else []
                body["counts"] = dict(body["counts"], needs_you=len(body["needs_you"]), yours=len(body["yours"]))
        elif parts[1] == "calendar":
            if not qs.get("from") or not qs.get("to"):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "from and to"}})
                return True
            extra = [{"company": "example-co", "kind": "due", "at": "2026-11-29T00:00:00Z", "all_day": True, "date": "2026-11-29",
                      "title": "Ship the settings page", "ref": "EX-12", "state": "due", "schedule_id": None, "short_id": "EX-12", "ghost": None},
                     {"company": "example-co", "kind": "due", "at": "2026-11-30T00:00:00Z", "all_day": True, "date": "2026-11-30", "title": "23 tickets due",
                      "state": "due", "folded": True, "count": 23, "refs": ["EX-20", "EX-21", "EX-22"], "schedule_id": None, "short_id": None, "ghost": None},
                     {"company": "example-co", "kind": "cycle_end", "at": "2026-12-04T00:00:00Z", "all_day": True, "date": "2026-12-04",
                      "title": "Cycle 4 ends", "state": "planned", "total": 12, "done": 5, "schedule_id": None, "short_id": None, "ghost": None}
                     ] if st.tracker else []
            items = [i for i in pick(CALENDAR + extra) if qs["from"] <= i["at"] < qs["to"]]
            body = {"schema": 1, "companies": cos, "from": qs["from"], "to": qs["to"], "items": items, "truncated": False}
        elif parts[1] == "crew":
            crew = pick(CREW)
            if st.tracker:
                crew = [dict(m, plate={"open": 1, "started": 1, "due_soon": 1, "items": [{"ref": "EX-12", "title": "Ship the settings page",
                                                                                            "due": "2026-11-29", "state": "In Progress", "url": None}]})
                        if m["ghost"] == "fandroid" else m for m in crew]
            body = {"schema": 1, "companies": cos, "since": "2026-11-21T12:00:00Z", "crew": crew}
            if st.tracker and "example-co" in mine:
                body["any_ghost"] = [{"company": "example-co", "open": 15, "started": 2, "due_soon": 3,
                                      "items": [{"ref": "EX-30", "title": "Wire the export button", "due": "2026-12-02", "state": "Todo", "url": None}]}]
        elif parts[1] == "tracker":
            self.store.command.asked = dict(qs)
            items = [i for i in TRACKER["items"] if i["company"] in mine]
            if qs.get("assignee") == "me":
                items = [i for i in items if any(a.get("name") == "pat" for a in i["assignees"])]
            body = {"schema": 1, "companies": cos, "items": items, **{k: pick(TRACKER[k]) for k in ("cycles", "modules", "projects")}}
        elif parts[1] == "connections":
            roles = self._co_roles()
            body = {"schema": 1, "companies": cos, "generated_at": "2026-11-28T12:00:00Z",
                    "connections": [dict(CONNECTIONS[c["slug"]], company=c["slug"], role=roles.get(c["slug"]), can_change=roles.get(c["slug"]) == "owner")
                                    for c in cos]}
            for block in body["connections"]:
                mine = {row: f for (co, row), f in st.tools.items() if co == block["company"]}
                if mine and st.tool_report:
                    block["synced_at"] = "2026-11-28T12:10:00Z"
                    block["entries"] = [e for e in block["entries"] if e["id"] not in mine] + [
                        conn(row, "tools", "Admin system" if row == "admin" else f"Product tool: {row[5:]}", st.tool_report, connect="token",
                             refused_reason="invalid_client" if st.tool_report == "refused" else None) for row in mine]
            if st.stop_reported:
                for block in body["connections"]:
                    if block["company"] in st.stopped:
                        block["entries"] = [dict(e, state="stopped" if st.stopped[block["company"]] else "on") if e["id"] == "switches" else e
                                            for e in block["entries"]]
        else:
            body = {"schema": 1, "companies": cos, "schedules": pick(st.schedules)}
        self.send_json(200, body)
        return True

    def outside(self, company):
        """GET /v1/t/{company}/notify/outside, as the store answers it for the caller."""
        st = self.store.command
        channels = [{"connection": c, "provider": "discord" if c.startswith("notify_discord") else "slack", "company": True,
                     "connected": True, "delivering": st.delivering.get(c), "failures": 0 if st.delivering.get(c) else 3,
                     "why": None if st.delivering.get(c) else "http_500", "last_ok": "2026-11-28T11:00:00Z" if st.delivering.get(c) else None,
                     "last_refused": None if st.delivering.get(c) else "2026-11-28T11:30:00Z", "seen_at": "2026-11-28T11:59:00Z"}
                    for c in st.notify_channels.get(company, [])]
        live = any(c["delivering"] for c in channels)
        kinds = [{"kind": k, "on": on, "changed_by": by, "changed_at": at, "will_send": on and live}
                 for k, (on, by, at) in st.must_see.get(company, {}).items()]
        out = ((self.store.prefs.get("tenants") or {}).get(company) or {}).get("outbound")
        what = (out or {}).get("what")
        mine = {"what": what, "cadence": (out or {}).get("cadence"),
                "kinds": [{"kind": k, "on": bool(what and k in what)} for k in ("reserved", "tags", "lead_decided", "digest")],
                "will_send": bool(what) and live}
        # `says`: the same again in the store's sentences (the engine's sessions.notify_outside),
        # which the command doesn't print, so nothing is said twice
        says = [f"{c['connection']} ({c['provider'].capitalize()}) is connected and delivering." if c["delivering"] else
                f"{c['connection']} ({c['provider'].capitalize()}) is connected but not delivering: its last {c['failures']} "
                f"messages failed ({c['why']})." for c in channels]
        says += [f"The company's {k['kind']} notices are {'on' if k['on'] else 'off'}" +
                 ("." if k["on"] or not k["changed_at"] else f", turned off at {k['changed_at']}.") for k in kinds]
        says.append(f"Your own notices: {', '.join(what)}, {mine['cadence']}." if what else "Your own notices are off.")
        return {"schema": 1, "company": company, "channels": channels, "channels_heard": True, "company_kinds": kinds,
                "mine": mine, "says": says}

    def notify_answer(self, tid):
        st = self.store.command
        t = st.notify_tests[tid]
        done = st.notify_test_outcome is not None and t["polls"] >= st.notify_test_polls
        state, took, why = st.notify_test_outcome if done else ("taken" if t["polls"] else "queued", None, None)
        body = {"schema": 1, "company": t["company"], "channel": t["channel"], "test_id": tid, "state": state, "took": took,
                "why": why, "channel_state": "delivering" if took else ("not_delivering" if done else "unknown"),
                "failures": 0 if took else 1, "words": "Slack took it." if took else ("Not sent." if done else "On its way.")}
        if not done:
            body["poll"] = {"path": "/v1/connect/notify/test/result", "body": {"company": t["company"], "test_id": tid}}
        return body

    def command_write(self, rest, body):
        st = self.store.command
        if rest == ["connect", "mail", "switch"]:
            role = self._co_roles().get(body.get("company"))
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if token in st.readers:
                self.send_json(403, {"schema": 1, "error": {"code": "scope_missing", "message": "This sign-in can read but not connect."}})
            elif role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner", "message": "Only a founder of this business can change it."}})
            elif body.get("mode") not in ("drafts", "ask", "auto") or (body["mode"] == "auto" and not body.get("auto")):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "mode is drafts, ask or auto."}})
            else:
                st.mail_switches.append(body)
                row_id = "mail" if not body.get("connection") else f"mail.{body['connection']}"
                block = CONNECTIONS.get(body["company"]) or {}
                for row in block.get("entries", []):
                    if row["id"] == row_id:
                        row["outward"] = body["mode"] != "drafts"
                        row["detail"] = {"drafts": "Email: connected, read, organise and draft; drafts only, never sends.",
                                         "ask": "Email: connected, read, organise and draft; sending: each send waits for a founder's Send.",
                                         "auto": "Email: connected, read, organise and draft; sending: by itself for follow ups (at most 10 a day), "
                                                 "else a founder's Send."}[body["mode"]]
                self.send_json(200, {"schema": 1, "status": body["mode"], "switch": "send", "row": row_id, "synced_within_s": 600,
                                     "words": f"Set sending for the mailbox to {body['mode']}: in effect once the lab has it, within about 10 minutes."})
            return True
        if rest[:1] == ["t"] and len(rest) == 4 and rest[2:] == ["mail", "send"]:
            role = self._co_roles().get(rest[1])
            if role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "an owner sends what the mail keeper drafted"}})
            else:
                found = next((a for a in st.mail_asks.get(rest[1], []) if a["ask_id"] == body.get("ask_id") or a["draft"] == body.get("draft")), None)
                if found is None:
                    self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "no ask for that draft"}})
                elif found["sent"]:
                    self.send_json(409, {"schema": 1, "error": {"code": "refused", "message": "sent already"}})
                else:
                    st.mail_sends.append(body)
                    self.send_json(200, {"schema": 1, "status": "queued", "send_id": "msa_" + "0" * 24, "ask_id": found["ask_id"]})
            return True
        if rest[:3] == ["connect", "notify", "test"] and len(rest) in (3, 4):
            # the receiver's checks, in its order: the route, the store, the body, the scope, the company, the owner
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            role = self._co_roles().get(body.get("company"))
            if st.no_notify_routes or (len(rest) == 4 and rest[3] != "result"):
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif st.notify_store_old:
                self.send_json(502, {"schema": 1, "error": {"code": "store_too_old", "message": "The session store is older than this route."}})
            elif set(body) - {"company", "channel", "surface", "test_id"}:
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {company, channel}."}})
            elif token in st.readers:
                self.send_json(403, {"schema": 1, "error": {"code": "scope_missing",
                                                            "message": "This sign-in can read but not connect: sign in again from the app or `bromigos login`."}})
            elif role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif len(rest) == 3 and not re.fullmatch(r"notify_(slack|discord)(_[a-z0-9_]{1,40})?", str(body.get("channel"))):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "channel is notify_slack or notify_discord."}})
            elif len(rest) == 3 and body["channel"] not in st.notify_channels.get(body["company"], []):
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_connection",
                                                            "message": f"The lab's settings name no channel {body['channel']!r} for this business."}})
            elif len(rest) == 3:
                tid = f"ntt_{len(st.notify_tests):026d}"
                st.notify_tests[tid] = {"company": body["company"], "channel": body["channel"], "polls": 0}
                self.send_json(200, self.notify_answer(tid))
            elif st.notify_tests.get(body.get("test_id"), {}).get("company") != body["company"]:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_test", "message": "No such test."}})
            else:
                st.notify_tests[body["test_id"]]["polls"] += 1
                self.send_json(200, self.notify_answer(body["test_id"]))
            return True
        if rest[:1] == ["t"] and len(rest) == 4 and rest[2:] == ["notify", "company"]:
            role = self._co_roles().get(rest[1])
            if st.no_notify_routes or role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "an owner's switch"}})
            elif body.get("kind") not in ("money", "stuck", "alert") or not isinstance(body.get("on"), bool):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "kind is money, stuck or alert; on is true or false."}})
            else:
                st.switches.append(body)
                kinds = st.must_see.setdefault(rest[1], {})
                was = kinds.get(body["kind"], (True, None, None))
                by = {"kind": "person", "person_id": "prs_2b4d6f8h0j2m4p6r8t0v2x4z6b", "name": "Pat Example"}
                if was[0] == body["on"]:
                    self.send_json(200, {"schema": 1, "status": "unchanged", "kind": body["kind"], "on": body["on"],
                                         "changed_by": was[1], "changed_at": was[2]})
                else:
                    kinds[body["kind"]] = (body["on"], by, "2026-11-28T12:00:00Z")
                    self.send_json(200, {"schema": 1, "status": "switched", "kind": body["kind"], "on": body["on"],
                                         "changed_by": by, "changed_at": "2026-11-28T12:00:00Z"})
            return True
        if rest[:3] == ["connect", "google", "finish"]:
            # the same founder who started it (the receiver binds the state to the token's account)
            flow = next((f for f in st.flows.values() if f.get("state") == body.get("state")), None)
            if flow is None or flow.get("used") or flow["by"] != self.headers.get("Authorization", ""):
                self.send_json(400, {"schema": 1, "error": {"code": "state_unknown", "message": "That sign-in isn't one the lab started: start again."}})
            elif body.get("code") != st.loopback_code:     # Google's own refusal of the code, as the receiver words it
                flow["used"] = True
                self.send_json(400, {"schema": 1, "error": {"code": "exchange_failed", "message": "Google didn't accept the sign-in's one-time code (it was used, expired, or made for another sign-in): connect again."}})
            else:
                flow["used"] = True
                self.send_json(200, {"schema": 1, "status": "connected", "account": "agents@example.com", "synced_within_s": 420,
                                 "words": "Connected as agents@example.com. Every screen shows it within about six minutes."})
        if rest[:2] == ["connect", "site"] and len(rest) == 3 and not st.no_site_route:
            # A website's sign-in (the engine's sessions/connect.py site_store, site_remove): the sites and the agents' accounts are the lab's settings.
            st.site_calls.append((rest[2], dict(body)))
            sites = {"forum": ["forum.example.net", "cdn.example.net"]} if body.get("company") == "example-co" else {}
            code = (404, "unknown_site", "The lab's settings name no such site for this business: forum.") if body.get("site") not in sites else (
                403, "not_an_agent_account", "That isn't one of this business's agents' accounts, so the lab won't keep its sign-in."
            ) if rest[2] == "store" and body.get("account") != "agent@example.com" else st.site_refuses
            if code:
                self.send_json(code[0], {"schema": 1, "error": {"code": code[1], "message": code[2]}})
            elif rest[2] == "remove":
                st.sites.pop(body["site"], None)
                self.send_json(200, {"schema": 1, "status": "removed", "words": "Removed the sign-in to forum."})
            else:
                if not body.get("check"):
                    st.sites[body["site"]] = {k: body[k] for k in ("account", "cookies")}
                self.send_json(200, {"schema": 1, "site": body["site"], "hosts": sites[body["site"]], "account": body["account"],
                                     "words": "The lab can keep the sign-in. Nothing was written." if body.get("check") else "Stored the sign-in of agent@example.com to forum."})
            return True
        if rest == ["connect", "claude", "store"]:
            # The Claude pool (the engine's sessions/connect.py store_claude): the pool's business is the lab's setting.
            role = self._co_roles().get("example-co")
            if st.no_claude_route:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif set(body) - {"number", "token", "rotate", "label", "issued", "surface"} or not isinstance(body.get("number"), int):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {number, token, rotate, label, issued, surface}."}})
            elif "token" in body and not re.fullmatch(r"sk-ant-oat[0-9]{2}-[A-Za-z0-9_-]{40,400}", str(body["token"])):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "That is not a token from `claude setup-token`."}})
            else:
                st.claude.append(dict(body))
                n = body["number"]
                self.send_json(200, {"schema": 1, "stored": [{"field": f"claude_{n}", "ends_in": "••••" + body["token"][-4:]}] if "token" in body else [],
                                     "row": f"claude_{n}", "number": n, "issued": "2026-11-28" if "token" in body else None, "label": body.get("label"),
                                     "companies": ["example-co", "other-co"], "synced_within_s": 600,
                                     "words": f"Added Claude account {n} of the Claude pool. Every company's broker (example-co, other-co) has it "
                                              "within about 10 minutes, and the planner counts it from then on."})
            return True
        if rest == ["connect", "tools", "store"]:
            role = self._co_roles().get(body.get("company"))
            names = st.tools_names.get(body.get("company"))
            name = body.get("connection") or ""
            kind = "client" if not name else (names or {}).get("connections", {}).get(name)
            if role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif names is None or kind is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_connection",
                                                            "message": f"The lab's settings name no connection {name!r} for this business: funnel, studio."}})
            elif (kind == "client") != ("client_secret" in body):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": f"This connection takes a {kind}."}})
            else:
                fields = {k: body[k] for k in ("client_id", "client_secret", "token", "project_id") if k in body}
                row = f"tool.{name}" if name else "admin"
                st.tools[(body["company"], row)] = fields
                self.send_json(200, {"schema": 1, "stored": [{"field": k, "ends_in": "••••" + v[-4:]} for k, v in fields.items()], "row": row,
                                     "synced_within_s": 420, "words": "Stored. The lab uses it within about 7 minutes.", **st.tool_answer})
            return True
        if rest[:2] == ["connect", "github"] and len(rest) == 3 and rest[2] in ("start", "reads"):
            # the receiver's checks, in its order: the sign-in's scope, the company, the owner, the settings
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            role = self._co_roles().get(body.get("company"))
            site = st.github.get(body.get("company"))
            if st.no_github_route:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif (st.github_no_base and "base" in body) or (st.github_no_events and "events" in body):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {company, check: true or false}."}})
            elif token in st.readers:
                self.send_json(403, {"schema": 1, "error": {"code": "scope_missing",
                                                            "message": "This sign-in can read but not connect: sign in again from the app or `bromigos login`."}})
            elif role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif site is None:
                self.send_json(409, {"schema": 1, "error": {"code": "unknown_company",
                                                            "message": "This company isn't set up for GitHub in the lab yet."}})
            elif rest[2] == "reads":
                if st.github_waits > 0:
                    st.github_waits -= 1
                    self.send_json(200, {"schema": 1, "company": body["company"], "listed": False, "why": "no_app",
                                         "words": "The lab doesn't have the App yet: its copy of the entries takes up to about 10 minutes."})
                else:
                    self.send_json(200, dict({"schema": 1, "company": body["company"]}, **st.github_reads))
            elif body.get("schedule") or body.get("merge_queue"):
                mq = bool(body.get("merge_queue"))
                kind, slug, noun = ("merge-queue", "merge-queue", "merge queue's App") if mq else ("schedule", "scheduled-jobs", "scheduled jobs' App")
                st.github_starts.append(body)
                names = tuple(f"github-{'merge-queue' if mq else 'schedule'}-app-{p}" for p in ("id", "key", "installation"))
                perms = {"actions": "write", "checks": "read", "contents": "write" if mq else "read", "issues": "write", "metadata": "read",
                         "pull_requests": "write", "statuses": "read"}
                app = {"name": "Example Co " + slug.replace("-", " "), "slug": "example-co-" + slug}
                if (st.github_merge_queue_mode if mq else st.github_schedule_mode) == "old":
                    self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {company, check, base, events or lab_pins}."}})
                elif body.get("check"):
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": True, "kind": kind, "org": site["org"],
                                         "permissions": perms, "entries": [{"name": n, "state": "would_make"} for n in names],
                                         "words": f"Checked: the lab would make 3 of the {noun}'s 3 entries if missing. Nothing was written."})
                elif (st.github_merge_queue_mode if mq else st.github_schedule_mode) == "already":
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "already", "kind": kind,
                                         "org": site["org"], "to_tick": st.github_schedule_to_tick, "app": app,
                                         "words": f"{body['company']}'s {noun} is there already and installed: nothing was started."})
                elif (st.github_merge_queue_mode if mq else st.github_schedule_mode) == "install":
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 2, "company": body["company"], "schedule": True, "merge_queue": mq}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "install", "kind": kind,
                                         "org": site["org"], "to_tick": st.github_schedule_to_tick, "app": app, "flow": flow,
                                         "install_url": "https://github.com/apps/example-co-" + slug + "/installations/new?state=" + "i" * 43,
                                         "words": app["name"] + " was made before; install it.", "expires_at": "2026-11-28T10:00:00Z"})
                else:
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 0, "company": body["company"], "schedule": True, "merge_queue": mq}
                    manifest = {"name": f"{body['company']} " + slug.replace("-", " "), "url": site["site"], "public": False, "default_permissions": perms,
                                "default_events": [], "hook_attributes": {"url": site["site"], "active": False},
                                "redirect_url": "https://lab.example/v1/connect/github/created",
                                "setup_url": "https://lab.example/v1/connect/github/installed"}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "started", "kind": kind,
                                         "flow": flow, "org": site["org"], "to_tick": st.github_schedule_to_tick, "permissions": perms,
                                         "manifest": manifest, "words": "GitHub opens next.",
                                         "post_url": f"https://github.com/organizations/{site['org']}/settings/apps/new?state=" + "s" * 43,
                                         "expires_at": "2026-11-28T10:00:00Z"})
            elif body.get("lab_pins"):
                st.github_starts.append(body)
                names = ("github-lab-pins-app-id", "github-lab-pins-app-key", "github-lab-pins-app-installation")
                perms = {"contents": "write", "metadata": "read", "pull_requests": "write"}
                repo = st.github_lab_pins_repository
                if st.github_lab_pins_mode == "old":
                    self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {company, check, base, events}."}})
                elif not repo:
                    self.send_json(409, {"schema": 1, "error": {"code": "no_lab_pins_repository", "message": "The lab's settings name no "
                                         "repository for this company's pin bot yet (github.lab_pins_repository), so nothing was started."}})
                elif body.get("check"):
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": True, "kind": "lab-pins", "org": site["org"],
                                         "repository": repo, "permissions": perms, "entries": [{"name": n, "state": "would_make"} for n in names],
                                         "words": "Checked: the lab would make 3 of the pin bot's App's 3 entries if missing. Nothing was written."})
                elif st.github_lab_pins_mode == "already":
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "already", "kind": "lab-pins",
                                         "org": site["org"], "repository": repo, "app": {"name": "Example Co lab pins", "slug": "example-co-lab-pins"},
                                         "words": f"{body['company']}'s pin bot App is there already and installed: nothing was started."})
                else:
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 0, "company": body["company"], "lab_pins": True}
                    manifest = {"name": f"{body['company']} lab pins", "url": site["site"], "public": False, "default_permissions": perms,
                                "default_events": [], "hook_attributes": {"url": site["site"], "active": False},
                                "redirect_url": "https://lab.example/v1/connect/github/created",
                                "setup_url": "https://lab.example/v1/connect/github/installed"}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "started", "kind": "lab-pins",
                                         "flow": flow, "org": site["org"], "repository": repo, "permissions": perms, "manifest": manifest,
                                         "words": "GitHub opens next.",
                                         "post_url": f"https://github.com/organizations/{site['org']}/settings/apps/new?state=" + "s" * 43,
                                         "expires_at": "2026-11-28T10:00:00Z"})
            elif body.get("events"):
                st.github_starts.append(body)
                names = ("github-events-app-id", "github-events-app-key", "github-events-webhook-secret", "github-events-app-installation", "event-relay-key")
                perms = {"actions": "write", "checks": "read", "contents": "read", "issues": "read", "metadata": "read", "pull_requests": "read",
                         "variables": "read"}
                app = {"name": "Example Co lab events", "slug": "example-co-lab-events"}
                mode = st.github_events_mode
                user = st.github_account == "user"
                acct = {"account": "user"} if user else {}

                def pages(of):
                    return "https://github.com/settings" if user else f"https://github.com/organizations/{of}/settings"
                if not site.get("events_hook"):
                    self.send_json(409, {"schema": 1, "error": {"code": "no_events_hook", "message": "The lab's settings have no relay address "
                                         "for this company's GitHub events yet (github.events_hook), so nothing was started."}})
                elif body.get("check"):
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": True, "kind": "events", "org": site["org"],
                                         "permissions": perms, "entries": [{"name": n, "state": "would_make"} for n in names],
                                         "words": "Checked: the lab would make 5 of the events App's 5 entries if missing. Nothing was written."})
                elif mode in ("update", "foreign", "drops", "update+drops"):
                    org = site["org"] if mode != "foreign" else "someone-else"
                    answer = {"schema": 1, "company": body["company"], "check": False, "status": "update", "kind": "events", **acct,
                              "org": site["org"], "app": app, "adds": {} if mode == "drops" else {"actions": "write", "variables": "read"},
                              "update_url": f"https://github.com/organizations/{org}/settings/apps/{app['slug']}/permissions" if mode == "foreign"
                              else f"{pages(org)}/apps/{app['slug']}/permissions",
                              "words": "The lab picks up the new permissions by itself once GitHub has them."}
                    if "drops" in mode:
                        answer["drops"] = ["check_run", "workflow_run"]
                        if mode == "drops":
                            answer["words"] = "The relay answers those two `ignored` until then."
                    self.send_json(200, answer)
                elif mode == "review":
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "review", "kind": "events", **acct,
                                         "org": site["org"], "app": app,
                                         "review_url": f"{pages(site['org'])}/installations/4242",
                                         "words": "The lab picks up the new permissions by itself once GitHub has them."})
                elif mode == "already":
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "already", "kind": "events",
                                         "org": site["org"], "app": app,
                                         "words": "This company's events App is there already, with every permission it needs: nothing was started."})
                else:
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 0, "company": body["company"], "events": True}
                    manifest = {"name": f"{body['company']} lab events", "url": site["site"], "public": False, "default_permissions": perms,
                                "default_events": ["check_suite", "issues", "pull_request", "release"],
                                "hook_attributes": {"url": site["events_hook"], "active": True},
                                "redirect_url": "https://lab.example/v1/connect/github/created",
                                "setup_url": "https://lab.example/v1/connect/github/installed"}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "started", "kind": "events", **acct,
                                         "flow": flow, "org": site["org"], "permissions": perms, "manifest": manifest, "words": "GitHub opens next.",
                                         "post_url": f"{pages(site['org'])}/apps/new?state=" + "s" * 43,
                                         "expires_at": "2026-11-28T10:00:00Z"})
            else:
                st.github_starts.append(body)
                names = ("github-app-id", "github-app-key", "github-app-installation")
                perms = {"contents": "read", "metadata": "read"}
                if body.get("check"):
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": True, "org": site["org"], "permissions": perms,
                                         "entries": [{"name": n, "state": "would_make"} for n in names],
                                         "words": "Checked: the lab would make 3 of the App's 3 entries if missing. Nothing was written."})
                elif st.github_mode == "picking_up":
                    self.send_json(409, {"schema": 1, "error": {"code": "picking_up", "message": "The lab stored a new GitHub App for "
                                         f"{body['company']} a few minutes ago and is still picking it up. Nothing was started: run "
                                         f"`bromigos connect github --company {body['company']}` again in about 7 minutes."}})
                elif st.github_mode == "unchecked":
                    self.send_json(503, {"schema": 1, "error": {"code": "github_unchecked", "message": "The lab couldn't check with GitHub "
                                         "whether it holds an App for this company already, so nothing was started. Try again in a minute: "
                                         f"`bromigos connect github --company {body['company']}`."}})
                elif st.github_mode == "unreadable":
                    self.send_json(503, {"schema": 1, "error": {"code": "app_unreadable", "message": "The lab's copy of this company's GitHub "
                                         "App (its id or key) can't be read, so nothing was checked with GitHub, retired or started. The lab's "
                                         "operator looks at the broker's copy of the App's entries; then run "
                                         f"`bromigos connect github --company {body['company']}` again."}})
                elif st.github_mode == "resumed":
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 0, "company": body["company"]}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "resumed", "flow": flow, "org": site["org"],
                                         "app": {"name": "Example Co lab reader", "slug": "example-co-lab-reader"}, "state": "done", "selection": "all",
                                         "entries": [{"name": "github-app-id", "state": "already"}, {"name": "github-app-key", "state": "already"},
                                                     {"name": "github-app-installation", "state": "made"}],
                                         "words": "Example Co lab reader was made before, and GitHub says it is installed on example-org: the lab "
                                                  "kept its installation. It picks it up within 10 minutes; the terminal says what it can read."})
                elif st.github_mode == "install":
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 1, "company": body["company"]}
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "install", "flow": flow, "org": site["org"],
                                         "app": {"name": "Example Co lab reader", "slug": "example-co-lab-reader"},
                                         "install_url": "https://github.com/apps/example-co-lab-reader/installations/new?state=" + "i" * 43,
                                         "entries": [{"name": "github-app-id", "state": "already"}, {"name": "github-app-key", "state": "already"}],
                                         "words": "Example Co lab reader was made before; install it on example-org: Only select repositories, "
                                                  "then the company's."})
                elif st.github_already:
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "already", "org": site["org"],
                                         "entries": [{"name": n, "state": "already"} for n in names], "reads": st.github_reads,
                                         "words": "This company's egress App is there already: nothing was started. Replacing it means deleting its three entries first."})
                else:
                    flow = f"gfl_{len(st.github_flows):022d}"
                    st.github_flows[flow] = {"by": token, "polls": 0, "company": body["company"]}
                    manifest = {"name": f"{body['company']} lab reader", "url": site["site"], "public": False, "default_permissions": perms,
                                "default_events": [], "hook_attributes": {"url": site["site"], "active": False},
                                "redirect_url": "https://lab.example/v1/connect/github/created",
                                "setup_url": "https://lab.example/v1/connect/github/installed"}
                    retired = {"retired": {"app_id": 3001, "why": "github_404"}} if st.github_mode == "retired" else {}
                    words = ("The App the lab held for example-co is gone from GitHub, so the lab retired it and makes a new one now. "
                             if retired else "") + "GitHub opens next."
                    self.send_json(200, {"schema": 1, "company": body["company"], "check": False, "status": "started", "flow": flow, **retired,
                                         "org": site["org"], "permissions": perms, "manifest": manifest, "words": words,
                                         "post_url": f"https://github.com/organizations/{site['org']}/settings/apps/new?state=" + "s" * 43,
                                         "expires_at": "2026-11-28T10:00:00Z"})
            return True
        if rest == ["connect", "company", "setup"]:
            # the receiver's checks, in its order: the sign-in's scope, the company, the owner, the settings
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            role = self._co_roles().get(body.get("company"))
            site = st.setup.get(body.get("company"))
            if st.no_setup_route:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif set(body) - {"company", "check", "surface", "who"} or not isinstance(body.get("check", False), bool):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "The body is {company, check: true or false}."}})
            elif token in st.readers:
                self.send_json(403, {"schema": 1, "error": {"code": "scope_missing",
                                                            "message": "This sign-in can read but not connect: sign in again from the app or `bromigos login`."}})
            elif role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif site is None:
                self.send_json(409, {"schema": 1, "error": {"code": "unknown_company",
                                                            "message": "The lab's settings name no secrets to make for this company yet (`generated`)."}})
            else:
                st.setups.append(body)
                check = bool(body.get("check"))
                rows = []
                for name, state, why in site["secrets"]:
                    row = {"name": name, "state": "would_make" if check and state != "failed" else state}
                    if row["state"] == "failed":
                        row["why"] = why
                    rows.append(row)
                n = {k: sum(1 for r in rows if r["state"] == k) for k in ("made", "already", "failed", "would_make")}
                words = (f"Checked: {n['would_make']} the lab would make if missing, {n['failed']} it could not. This receiver may not read "
                         "its secret store, so it cannot tell which are there already." if check
                         else f"Made {n['made']}, {n['already']} there already, {n['failed']} failed.")
                self.send_json(200, {"schema": 1, "company": body["company"], "check": check, "secrets": rows,
                                     "remains": list(site["remains"]), "words": words})
            return True
        if rest == ["connect", "acts", "stop"]:
            role = self._co_roles().get(body.get("company"))
            if st.no_stop_route:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif not isinstance(body.get("stopped"), bool) or ("check" in body and (st.no_stop_check or not isinstance(body["check"], bool))):
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "stopped is true or false."}})
            elif body.get("check"):
                self.send_json(200, {"schema": 1, "check": True, "status": "would_stop" if body["stopped"] else "would_lift",
                                     "row": "switches", "bell": True,
                                     "words": f"Pat may {'stop every act of' if body['stopped'] else 'lift the stop on acts of'} "
                                              f"{body['company']} from here. It would take effect in seconds. Nothing was changed."})
            else:
                st.stopped[body["company"]] = body["stopped"]
                self.send_json(200, {"schema": 1, "status": "stored", "stopped": body["stopped"], "synced_within_s": 120,
                                     "words": ("Stopped: every act of this business is refused within about two minutes."
                                               if body["stopped"] else "Stop lifted: acts go on within about two minutes, within the budgets.")})
            return True
        if rest[:1] == ["t"] and len(rest) == 3 and rest[2] == "lead-questions" and self.command == "PUT":
            st.lead_facts_puts.append((rest[1], body))
            if st.lead_facts_refuse:
                self.send_json(403, {"schema": 1, "error": {"code": st.lead_facts_refuse, "message": "a person says this, signed in as themselves"}})
                return True
            if st.lead_facts_meanwhile is not None:
                st.lead_facts[rest[1]][body["company"]], st.lead_facts_meanwhile = st.lead_facts_meanwhile, None
            if set(body) != {"schema", "company", "facts", "was"}:
                self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "`was` is what it is changed from"}})
            elif sorted(body["was"]) != sorted(st.lead_facts[rest[1]][body["company"]]):
                self.send_json(409, {"schema": 1, "error": {"code": "changed", "message": "changed meanwhile"}})
            else:
                st.lead_facts[rest[1]][body["company"]] = body["facts"]
                self.send_json(200, st.lead_facts_said if st.lead_facts_said is not None else self._lead_facts_doc(rest[1]))
            return True
        if rest[:1] == ["t"] and len(rest) in (3, 5) and rest[2] == "yeses":
            # sessions/yeses.py: one given is in force at once, one taken back at once no more.
            held = st.yeses.setdefault(rest[1], {"yeses": [], "wanted": []})
            if self._co_roles().get(rest[1]) != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "an owner says what may go outside the company"}})
            elif len(rest) == 3:
                if set(body) != {"what", "for"}:
                    self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "`for` is whom it covers"}})
                    return True
                held["wanted"] = [w for w in held["wanted"] if (w["what"], w["for"]) != (body["what"], body["for"])]
                held["yeses"].append(yes_row("yes_" + "c" * 24, body["what"], "x", whom=body["for"], words=body["for"]))
                self.send_json(200, {"schema": 1, "status": "standing", "id": "yes_" + "c" * 24})
            else:
                for y in held["yeses"]:
                    y["stands"] = y["stands"] and y["id"] != rest[3]
                self.send_json(200, {"schema": 1, "status": "taken_back", "id": rest[3]})
            return True
        if rest[:1] == ["t"] and len(rest) == 5 and rest[2] == "schedules" and rest[4] == "run":
            role = self._co_roles().get(rest[1])
            job = next((j for j in st.schedules if j["company"] == rest[1] and j["id"] == rest[3]), None)
            if role is None or job is None:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "a choice is the owners'"}})
            elif not job.get("enabled"):
                self.send_json(409, {"schema": 1, "error": {"code": "choice_not_offered", "message": "this card does not offer that choice now"}})
            else:
                cid = f"cho_{len(st.choices):026d}"
                st.choices[cid] = {"job": rest[3], "title": job["title"], "polls": 0}
                self.send_json(202, {"schema": 1, "status": "queued", "choice_id": cid, "session_id": JOBS, "at": "2026-11-28T12:00:00Z"})
            return True
        if rest[:2] == ["connect", "google"] and len(rest) == 3:
            # The lab's connections receiver, as strict as the real one on what it checks first.
            role = self._co_roles().get(body.get("company"))
            if role is None:
                self.send_json(404, {"schema": 1, "error": {"code": "unknown_company", "message": "No such company."}})
            elif role != "owner":
                self.send_json(403, {"schema": 1, "error": {"code": "not_company_owner",
                                                            "message": "Only a founder of this business can connect, change or disconnect its accounts."}})
            elif rest[2] == "clients":
                if "web" not in body:
                    self.send_json(400, {"schema": 1, "error": {"code": "web_client_needed", "message": "The web client is needed every time."}})
                else:
                    stored = [{"client": k, "ends_in": "••••" + body[k]["client_secret"][-4:]} for k in ("web", "desktop") if k in body]
                    st.clients.append(body)
                    self.send_json(200, {"schema": 1, "stored": stored, "words": "Stored. You may delete the downloaded files now."})
            elif rest[2] in ("remove", "use"):
                # A further Google account: removed, or who may use it changed (the receiver's words).
                name = body.get("connection") or ""
                if not name or (rest[2] == "use" and body.get("use") not in ("all", "meeting")):
                    self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "Name the account."}})
                elif rest[2] == "remove":
                    st.removed.append(body)
                    self.send_json(200, {"schema": 1, "status": "removed", "connection": f"google.{name}",
                                         "words": f"Removed \"{name}\". The agents stop using it within about 7 minutes."})
                else:
                    st.uses.append(body)
                    self.send_json(200, {"schema": 1, "status": "changed", "connection": f"google.{name}", "use": body["use"],
                                         "words": f"Now only the meeting agent may use \"{name}\"." if body["use"] == "meeting"
                                         else f"Now every agent of this company may use \"{name}\"."})
            elif rest[2] == "start" and st.no_client:
                self.send_json(409, {"schema": 1, "error": {"code": "no_client", "message": "The business's Google sign-in (web client) isn't set up in the lab yet: hand it the client file first (bromigos connect google --clients ...); it counts within a minute."}})
            elif rest[2] == "start" and body.get("redirect") == "loopback":
                if not body.get("customer_data"):
                    self.send_json(400, {"schema": 1, "error": {"code": "customer_data_needed", "message": "Which folders, drives or calendars hold customers' material? They will not be read."}})
                else:
                    import socket
                    with socket.socket() as sk:
                        sk.bind(("127.0.0.1", 0))
                        port = sk.getsockname()[1]
                    state = "L" * 43
                    flow = f"cfl_{len(st.flows):022d}"
                    st.flows[flow] = {"by": self.headers.get("Authorization", ""), "polls": 0, "body": body, "state": state, "port": port}
                    redirect = f"http://127.0.0.1:{port}/callback"
                    self.send_json(200, {"schema": 1, "flow": flow, "state": state, "redirect_port": port,
                                         "auth_url": "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(
                                             {"client_id": "desk", "redirect_uri": redirect, "state": state}),
                                         "expires_at": "2026-11-28T12:10:00Z"})
            elif rest[2] == "start":
                if not body.get("customer_data"):
                    self.send_json(400, {"schema": 1, "error": {"code": "customer_data_needed", "message": "Which folders, drives or calendars hold customers' material? They will not be read."}})
                else:
                    flow = f"cfl_{len(st.flows):022d}"
                    st.flows[flow] = {"by": self.headers.get("Authorization", ""), "polls": 0, "body": body}
                    self.send_json(200, {"schema": 1, "flow": flow, "state": "s" * 43, "redirect_port": None,
                                         "auth_url": "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(
                                             {"client_id": "web", "redirect_uri": st.callback, "state": "s" * 43}),
                                         "expires_at": "2026-11-28T12:10:00Z"})
            else:
                self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            return True
        if rest[2:] not in (["feedback"], ["direction"]) or rest[:1] != ["t"]:
            return False
        slug = rest[1]
        role = self._co_roles().get(slug)
        if not st.enabled or role is None:
            self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            return True
        if role != "owner":
            self.send_json(403, {"schema": 1, "error": {"code": "forbidden", "message": "owners only"}})
            return True
        which = rest[2]
        dup = body.get("key") in st.keys
        st.keys.setdefault(body.get("key"), which)
        (st.feedback if which == "feedback" else st.directions).append(dict(body, company=slug))
        if which == "feedback":
            self.send_json(200, {"schema": 1, "status": "duplicate" if dup else "recorded", "feedback_id": "fbk_" + "1" * 26,
                                 "at": "2026-11-28T12:00:00Z", "event": {"session_id": A, "seq": 14}})
        else:
            self.send_json(202, {"schema": 1, "status": "duplicate" if dup else "queued", "direction_id": "dir_" + "2" * 26,
                                 "at": "2026-11-28T12:00:00Z"})
        return True


def parts_of(path):
    return [urllib.parse.unquote(p) for p in urllib.parse.urlsplit(path).path.split("/") if p]


__all__ = ["Command", "CommandRoutes", "COMPANIES", "json"]
