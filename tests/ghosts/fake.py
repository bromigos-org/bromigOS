"""Stand-ins for the tests of `bromigos ghosts`: the session store's read API on 127.0.0.1, written
to its documented contract (schema 1, docs/ghosts.md "The store's read API"), and a brodecd on a
Unix socket speaking protocol v1. Every name in them is made up: the company is example-co."""
import json
import os
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fake_command import Command, CommandRoutes
from fake_mail import Mail, MailRoutes

TOKEN = "test-token"
COMPANY = "example-co"
SES = "ses_0k2m4n6p8q0r2s4t6v8w0x2y4z"          # GS-12: a task merged before the store existed
SES2 = "ses_1a3b5c7d9e1f3g5h7j9k1m3n5p"         # GS-13: one being worked on now
SES3 = "ses_2b4c6d8e0f2g4h6j8k0m2n4p6q"         # GS-11
REPO = "https://github.com/example-co/widgets"
RUNS = "https://github.com/example-co/agents/actions/runs"


def ev(seq, type_, at, payload=None, **kw):
    return dict({"seq": seq, "event_id": f"evt_{seq:026d}", "type": type_, "occurred_at": at,
                 "recorded_at": at, "actor": {"kind": "system", "id": "tick"}, "class": "index",
                 "payload": payload or {}}, **kw)


LEGACY_EVENTS = [
    ev(1, "session.opened", "2026-11-20T16:02:00Z", {"title": "Fix the theme switcher's preview on wide screens"}),
    ev(2, "ref.added", "2026-11-20T16:02:00Z", {"provider": "github", "native_kind": "issue",
                                                 "display": "example-co/widgets#34"}),
    ev(3, "attempt.started", "2026-11-20T16:05:00Z", {"mode": "new", "engine": "claude"}),
    ev(4, "attempt.finished", "2026-11-20T16:48:00Z", {"outcome": "failed: checks red"}),
    ev(5, "review.verdict", "2026-11-20T16:50:00Z", {"verdict": "changes requested", "reviewer": "review-ghost",
                                                      "coverage": {"checked": 9, "total": 12}}),
    ev(6, "attempt.started", "2026-11-20T17:10:00Z", {"mode": "fix", "engine": "claude"}),
    ev(7, "pr.opened", "2026-11-20T17:52:00Z", {"display": "example-co/widgets#35"}),
    ev(8, "attempt.finished", "2026-11-20T17:55:00Z", {"outcome": "succeeded"}),
    ev(9, "review.verdict", "2026-11-20T18:20:00Z", {"verdict": "approve", "reviewer": "review-ghost",
                                                      "coverage": {"checked": 12, "total": 12}}),
    ev(10, "pr.merged", "2026-11-20T18:40:00Z", {"display": "example-co/widgets#35"}),
    ev(11, "future.kind", "2026-11-20T18:41:00Z", {"words": "a type this client doesn't know"}),
]

LEGACY = {
    "session_id": SES, "short_id": "GS-12", "address": f"{COMPANY}/{SES}", "kind": "fleet_task",
    "title": "Fix the theme switcher's preview on wide screens",
    "snapshot": {"lane": "done", "phrase": "Merged", "next_actor": None, "updated_at": "2026-11-20T18:40:00Z"},
    "last_seq": 11, "ghost": None, "opened_at": "2026-11-20T16:02:00Z", "closed_at": "2026-11-20T18:40:00Z",
    "updated_at": "2026-11-20T18:40:00Z", "endpoint": None, "parent_session_id": None,
    "capabilities": {
        "events": {"state": "available", "say": "Read from the fleet's ledgers.", "open": None},
        "transcript": {"state": "unavailable", "say": "No transcript was captured; open the run log",
                       "open": f"{RUNS}/7000000002"},
        "diff": {"state": "elsewhere", "say": "In the pull request.", "open": f"{REPO}/pull/35"},
        "receipt": {"state": "unavailable", "say": "No receipt (before 2026-11-28).", "open": None},
        "terminal": {"state": "unavailable", "say": "No live terminal for fleet runs.", "open": None},
        "screen": {"state": "unavailable", "say": "Screen isn't recorded for fleet runs.", "open": None},
        "steer": {"state": "elsewhere", "say": "In GitHub: take the agent-ready label off to stop.",
                    "open": f"{REPO}/issues/34"},
        "message": {"state": "not_enabled", "say": "Messages aren't enabled yet.", "open": None},
    },
}
LEGACY_DETAIL = {
    "schema": 1, "session": LEGACY,
    "work": {"work_id": "wrk_0k2m4n6p8q0r2s4t6v8w0x2y4z", "title": LEGACY["title"], "origin": "owner",
             "goal_quote": "The previews squash on a wide monitor. Make them keep their shape."},
    "attempts": [
        {"attempt_id": "att_0000000000000000000000000a", "mode": "new", "engine": "claude",
         "started_at": "2026-11-20T16:05:00Z", "ended_at": "2026-11-20T16:48:00Z", "outcome": "failed",
         "native": "ghrun:7000000001"},
        {"attempt_id": "att_0000000000000000000000000b", "mode": "fix", "engine": "claude",
         "started_at": "2026-11-20T17:10:00Z", "ended_at": "2026-11-20T17:55:00Z", "outcome": "succeeded",
         "native": "ghrun:7000000002"},
    ],
    "provider_refs": [
        {"provider": "github", "native_kind": "issue", "native_id": "900001#34", "display": "example-co/widgets#34",
         "url": f"{REPO}/issues/34", "confidence": "exact"},
        {"provider": "github", "native_kind": "pr", "native_id": "900001#35", "display": "example-co/widgets#35",
         "url": f"{REPO}/pull/35", "confidence": "exact"},
        {"provider": "github", "native_kind": "run", "native_id": "7000000001", "display": "7000000001",
         "url": f"{RUNS}/7000000001", "confidence": "exact"},
        {"provider": "github", "native_kind": "run", "native_id": "7000000002", "display": "7000000002",
         "url": f"{RUNS}/7000000002", "confidence": "exact"},
        {"provider": "plane", "native_kind": "item", "native_id": "WID-7", "display": "WID-7",
         "url": None, "confidence": "exact"},
    ],
}

LIVE_EVENTS = [ev(n, "state.changed", f"2026-11-28T11:{n:02d}:00Z", {"lane": "working", "phrase": f"Step {n}"})
               for n in range(1, 19)]
LIVE = {
    "session_id": SES2, "short_id": "GS-13", "address": f"{COMPANY}/{SES2}", "kind": "fleet_task",
    "title": "Add a dark mode switch to the settings page",
    "snapshot": {"lane": "working", "phrase": "Writing the change", "updated_at": "2026-11-28T11:56:00Z"},
    "last_seq": 12, "ghost": {"id": "fandroid", "roster": "public", "assigned_by": "role", "identity_version": "public-2026-11-28"},
    "opened_at": "2026-11-28T11:00:00Z", "closed_at": None, "updated_at": "2026-11-28T11:56:00Z",
    "capabilities": {"events": {"state": "available", "say": "Live from the fleet.", "open": None}},
}

ROWS = [
    {k: LIVE[k] for k in ("session_id", "short_id", "address", "kind", "title", "snapshot", "ghost", "last_seq",
                          "updated_at")} | {"capabilities_summary": {"events": "available"}},
    {k: LEGACY[k] for k in ("session_id", "short_id", "address", "kind", "title", "snapshot", "ghost", "last_seq",
                            "updated_at")} | {"capabilities_summary": {"transcript": "unavailable"}},
    {"session_id": SES3, "short_id": "GS-11", "address": f"{COMPANY}/{SES3}", "kind": "review",
     "title": "Review \x1b]52;c;aGk=\x07the \x1b[31mbackup\x1b[0m page's wording, and every one of its forty-two "
              "help texts while you are there",
     "snapshot": {"lane": "waiting", "phrase": "Waiting for checks"}, "ghost": None, "last_seq": 3,
     "updated_at": "2026-11-26T09:00:00Z", "capabilities_summary": {}},
]

REQ1 = "req_3c5d7e9f1g3h5j7k9m1n3p5q7r"          # Q-41: a direction question on GS-13
REQ2 = "req_4d6e8f0g2h4j6k8m0n2p4q6r8s"          # Q-42: a reserved (money) one on GS-13
REQ3 = "req_5e7f9g1h3j5k7m9n1p3q5r7s9t"          # Q-40: answered on the phone


def request(rid, short, **kw):
    base = {"request_id": rid, "short_id": short, "session_id": SES2, "short_session": "GS-13",
            "attempt_id": "att_0000000000000000000000000c", "requester": {"kind": "ghost", "id": "deepwire"},
            "version": 1, "category": "direction", "question": "Which track goes under the demo video?",
            "detail": None, "scope": "Pick the music bed for the settings-page demo",
            "cost": None, "audience": {"count": 2, "who": "the founders"},
            "options": [{"id": "house", "label": "House track", "effect": "Uses the bundled loop", "kind": "choose"},
                        {"id": "none", "label": "No music", "effect": "Silent video", "kind": "alternative"}],
            "recommendation": "house", "why": "It matches the last two demos.",
            "eligible": {"roles": ["owner", "member"], "subs": []}, "eligible_me": True,
            "expires_at": "2026-11-28T17:00:00Z", "continue": True, "state": "open", "resolution": None,
            "sig": None}
    base.update(kw)
    return base


REQUESTS = {
    REQ1: request(REQ1, "Q-41"),
    REQ2: request(REQ2, "Q-42", category="money", question="Buy a licence for the \x1b[31mmusic\x1b[0m bed?",
                  scope="One-time purchase of a music licence, standard web use", requester={"kind": "ghost",
                                                                                           "id": "night_owl"},
                  cost={"amount_minor": 2400, "currency": "USD"}, eligible={"roles": ["owner"], "subs": []},
                  options=[{"id": "owner", "label": "I'll buy it myself", "effect": "You buy it; the ghost waits",
                            "kind": "owner_does_it"},
                           {"id": "free", "label": "Use a free track instead", "effect": "No purchase",
                            "kind": "alternative"},
                           {"id": "no", "label": "No music", "effect": "Silent video", "kind": "decline"}],
                  recommendation="free", why="A free track is good enough for an internal demo."),
    REQ3: request(REQ3, "Q-40", question="Ship the dark mode switch behind a flag?", state="answered",
                  options=[{"id": "flag", "label": "Behind a flag", "effect": "", "kind": "choose"},
                           {"id": "now", "label": "On for everyone", "effect": "", "kind": "alternative"}],
                  resolution={"v": 1, "tenant": COMPANY, "request_id": REQ3, "short_id": "Q-40", "version": 1,
                              "choice": "flag", "option_kind": "choose", "answered_by": "user-2", "role": "owner",
                              "via": "phone", "device": "dev_phone", "answered_at": "2026-11-28T08:14:00Z",
                              "event": {"session_id": SES2, "seq": 9}},
                  sig="ed25519:c2lnbmF0dXJl"),
}
LIST_KEYS = ("request_id", "short_id", "session_id", "short_session", "category", "question", "cost", "audience",
             "recommendation", "expires_at", "state", "version", "eligible_me")
NOTICES = [
    {"notice_seq": n, "tenant": COMPANY, "collapse_key": f"{COMPANY}/{SES2}/{REQ1}" if n % 2 else f"{COMPANY}/{SES}",
     "action": "show", "priority": "request" if n % 2 else "asked_result", "deliver": "banner",
     "because": f"Q-41 needs you: Which track goes under the demo video? · expires 17:00 ({n})" if n % 2
     else f"GS-12 finished: merged ({n})", "open": f"/c/{COMPANY}/s/{SES2}/request/{REQ1}" if n % 2
     else f"/c/{COMPANY}/s/{SES}", "lock_text": "A shift needs you"} for n in range(1, 15)]

RESOLVE = {"GS-12": SES, "example-co/widgets#34": SES, "example-co/widgets#35": SES, "plane:WID-7": SES,
           "lead:4f9c2a7e1b3d5f6a8c0e2b4d6f8a1c3e": SES, "GS-13": SES2, "GS-11": SES3}


PAGE_A, PAGE_B = "pg_" + "a" * 26, "pg_" + "b" * 26
PAGES = [{"page_id": PAGE_B, "title": "Weekly notes", "about": "What we said", "pinned": False, "updated_at": "2026-11-28T11:00:00Z", "topics": ["notes"]},
         {"page_id": PAGE_A, "title": "Money", "about": "Revenue, costs and margins", "pinned": True, "updated_at": "2026-11-27T09:00:00Z",
          "topics": ["money"]}]
PAGE_LIVE = {PAGE_A: {"schema": 1, "page": {"page_id": PAGE_A, "title": "Money", "about": "Revenue, costs and margins"}, "widgets": [
    {"id": "mrr", "kind": "number", "title": "MRR", "source": {"name": "admin.money_counts", "params": {}}, "options": {"format": "money", "cents": True},
     "reading": {"state": "ok", "age_s": 300, "data": {"value": 412300, "previous": 380000, "delta": 32300}}},
    {"id": "signups", "kind": "number", "title": "Signups", "source": {"name": "store.stats", "params": {}}, "options": {},
     "reading": {"state": "ok", "age_s": 60, "data": {"value": 412, "previous": 400, "delta": 12}}},
    {"id": "pnl", "kind": "table", "title": "Monthly P&L", "source": {"name": "admin.money_counts", "params": {}}, "options": {"format": "money", "cents": True},
     "reading": {"state": "ok", "age_s": 300, "data": {"columns": ["month", "revenue", "net"], "rows": [["2026-10", 318000, None], ["2026-11", 389000, 209100]]}}},
    {"id": "cac", "kind": "number", "title": "CAC", "source": {"name": "admin.money_counts", "params": {}}, "options": {"format": "money", "cents": True},
     "reading": {"state": "ok", "age_s": 300, "data": {"value": None, "previous": None, "delta": None},
                 "unavailable": [{"section": "unit_economics.cac", "reason": "No acquisition spend is counted yet."}]}},
    {"id": "gone", "kind": "bars", "title": "Old bars", "source": {"name": "admin.old", "params": {}}, "options": {},
     "reading": {"state": "broken", "why": "no field \"x\" in what the source answers", "data": None}},
    {"id": "how", "kind": "note", "title": "How to read this", "options": {"text": "Every number is in cents.\nMargins below zero lose money."},
     "reading": {"state": "ok", "data": None}},
    {"id": "todo", "kind": "checklist", "title": "To do", "options": {"items": [{"text": "Price the studio plan", "done": True}, {"text": "Ship", "done": False}]},
     "reading": {"state": "ok", "data": None}}]}}


class Store:
    """The fake store's state. Tests change it directly."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []            # (path, headers) of every request
        self.down = False             # answer 503 to everything
        self.refuse = 0               # answer 401 to this many requests, then accept
        self.accept = {TOKEN, "member-token", "faction-token"}
        self.sessions = {SES: dict(LEGACY_DETAIL), SES2: {"schema": 1, "session": dict(LIVE), "attempts": [],
                                                           "provider_refs": [], "work": None}}
        self.events = {SES: LEGACY_EVENTS, SES2: LIVE_EVENTS}
        self.visible = {SES: 11, SES2: 12}
        self.streams = 0              # stream connections so far
        self.script = {}              # stream connection number -> callable(handler, store)
        self.page_limit = 4           # events per page, whatever the client asks: to make it page
        self.reqs = json.loads(json.dumps(REQUESTS))
        self.answers = {}             # answer_key -> (request id, the resolution)
        self.posts = []               # (method, path, body) of every write
        self.saved_pages = []         # bodies of POST /v1/t/{t}/pages
        self.claude_imports = {}      # "<kind>:<key>" -> the item's SHA-256 (bromigos import claude-export)
        self.claude_mine = {TOKEN: ["jane@team.example.com"]}     # the addresses each sign-in connected for the company
        self.claude_domains = ["team.example.com"]                # the company's own domains
        self.claude_calls = [{"title": "Founders call", "start": "2026-11-29T18:00:00Z", "end": "2026-11-29T19:00:00Z"}]
        self.answer_script = []       # what the next answers do: "drop" (take it, then no reply), "503"
        self.seen = {}                # session id -> seen_seq
        self.notices = list(NOTICES)
        self.notice_batches = []      # what each long-poll read (wait=) hands out next
        self.prefs = {"tenants": {COMPANY: {"quiet": {"from": "22:00", "to": "07:00", "tz": "America/Los_Angeles"},
                                            "completions": "notify", "critical_through_quiet": False,
                                            "digest_at": "08:00"}}}
        self.presence = []
        self.events_written = 0       # request.answered events the store wrote
        self.mail = Mail()            # slice 2b: own sessions, mailboxes, messages, editions
        self.command = Command()      # the Command Center, calendar, crew, feedback and direction
        self.pages = [dict(p) for p in PAGES]   # the company's pages (bromigos ghosts pages)
        self.page_live = json.loads(json.dumps(PAGE_LIVE))

    def log(self, path, headers):
        with self.lock:
            self.requests.append((path, {k.lower(): v for k, v in headers.items()}))


class Handler(CommandRoutes, MailRoutes, BaseHTTPRequestHandler):
    store = None

    def log_message(self, *a):
        pass

    def send_json(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        st = self.store
        st.log(self.path, self.headers)
        if st.down:
            self.send_response(503)
            self.send_header("Retry-After", "30")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        auth = self.headers.get("Authorization", "")
        if st.refuse > 0 or auth.removeprefix("Bearer ") not in st.accept:
            st.refuse = max(0, st.refuse - 1)
            return self.send_json(401, {"schema": 1, "error": {"code": "unauthorized", "message": "token expired"}})
        u = urllib.parse.urlsplit(self.path)
        qs = dict(urllib.parse.parse_qsl(u.query))
        parts = [urllib.parse.unquote(p) for p in u.path.split("/") if p]
        if self.command_get(parts, qs):
            return
        if parts == ["v1", "me"]:
            return self.send_json(200, {"schema": 1, "sub": "user-1", "tenants": [{"slug": COMPANY, "role": "owner"}]})
        if parts == ["v1", "me", "notices"]:
            after = int(qs.get("after") or 0)
            if qs.get("wait") and st.notice_batches:
                st.notices += st.notice_batches.pop(0)
            rows = [n for n in st.notices if n["notice_seq"] > after][:5]
            nxt = rows[-1]["notice_seq"] if rows else after
            return self.send_json(200, {"schema": 1, "notices": rows, "next": nxt})
        if parts == ["v1", "me", "notify"]:
            return self.send_json(200, dict({"schema": 1}, **st.prefs))
        if parts == ["v1", "keys"]:
            return self.send_json(200, {"schema": 1, "resolution": ["ed25519:a2V5"]})
        if len(parts) < 4 or parts[:2] != ["v1", "t"] or parts[2] != COMPANY:
            return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
        rest = parts[3:]
        if rest == ["imports", "claude"]:
            if auth.removeprefix("Bearer ") != TOKEN:
                return self.send_json(403, {"error": "forbidden", "reason": "an owner hands the lab the company's Claude export"})
            return self.send_json(200, {"schema": 1, "addresses": st.claude_mine.get(TOKEN, []), "own_domains": st.claude_domains,
                                        "counts": {"queued": len(st.claude_imports)}})
        if self.mail_get(rest, qs):
            return
        if rest == ["pages"]:
            words = (qs.get("q") or "").lower().split()
            rows = [p for p in st.pages if all(w in (p["title"] + " " + p.get("about", "") + " " + " ".join(p.get("topics", []))).lower() for w in words)]
            return self.send_json(200, {"schema": 1, "company": COMPANY, "pages": rows})
        if len(rest) == 3 and rest[0] == "pages" and rest[2] == "live":
            doc = st.page_live.get(rest[1])
            return self.send_json(200, doc) if doc else self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
        if rest == ["sessions"]:
            limit = int(qs.get("limit") or 50)
            start = int(qs.get("cursor") or 0)
            rows = ROWS[start:start + limit]
            nxt = str(start + limit) if start + limit < len(ROWS) else None
            return self.send_json(200, {"schema": 1, "sessions": rows, "next": nxt})
        if rest == ["requests"]:
            state = qs.get("state") or "open"
            rows = [{k: r.get(k) for k in LIST_KEYS} for r in st.reqs.values() if state == "all" or r["state"] == state]
            rows.sort(key=lambda r: r["short_id"], reverse=True)
            return self.send_json(200, {"schema": 1, "requests": rows, "next": None})
        if len(rest) == 2 and rest[0] == "requests":
            rec = st.reqs.get(rest[1]) or next((r for r in st.reqs.values() if r["short_id"] == rest[1]), None)
            if not rec:
                return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            return self.send_json(200, dict({"schema": 1}, **rec))
        if rest == ["inbox"]:
            reqs = [{k: r.get(k) for k in LIST_KEYS} for r in st.reqs.values() if r["state"] == "open" and r["eligible_me"]]
            unread = [{"session_id": SES2, "short_id": "GS-13", "title": LIVE["title"], "ghost": LIVE["ghost"],
                       "last_seq": 12, "seen_seq": st.seen.get(SES2, 9), "because": "A review finished"}]
            unread = [u for u in unread if u["seen_seq"] < u["last_seq"]]
            return self.send_json(200, {"schema": 1, "requests": reqs, "unread": unread})
        if rest == ["resolve"]:
            sid = RESOLVE.get(qs.get("ref", ""))
            if not sid:
                return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            return self.send_json(200, {"schema": 1, "session_id": sid})
        if len(rest) >= 2 and rest[0] == "sessions" and rest[1] in st.sessions:
            sid = rest[1]
            if len(rest) == 2:
                d = json.loads(json.dumps(st.sessions[sid]))
                d["session"]["last_seq"] = st.visible[sid]
                return self.send_json(200, d)
            if rest[2:] == ["events"]:
                after = int(qs.get("after") or 0)
                limit = min(int(qs.get("limit") or 200), st.page_limit)
                evs = [e for e in st.events[sid] if after < e["seq"] <= st.visible[sid]][:limit]
                more = bool(evs) and evs[-1]["seq"] < st.visible[sid]
                return self.send_json(200, {"schema": 1, "events": evs, "next": evs[-1]["seq"] if more else None})
            if rest[2:] == ["stream"]:
                with st.lock:
                    st.streams += 1
                    n = st.streams
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                (st.script.get(n) or (lambda h, s: None))(self, st)
                self.close_connection = True
                return
        return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})

    def _write(self):
        st = self.store
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            body = None
        st.log(self.path, self.headers)
        with st.lock:
            st.posts.append((self.command, self.path, body))
        if st.down:
            self.send_response(503)
            self.send_header("Retry-After", "30")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.headers.get("Authorization", "").removeprefix("Bearer ") not in st.accept:
            return self.send_json(401, {"schema": 1, "error": {"code": "unauthorized", "message": "token expired"}})
        if not isinstance(body, dict):
            return self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "not JSON"}})
        parts = [urllib.parse.unquote(p) for p in urllib.parse.urlsplit(self.path).path.split("/") if p]
        if self.command_write(parts[1:], body):
            return
        if parts == ["v1", "me", "presence"] and self.command == "POST":
            st.presence.append(body)
            return self.send_json(200, {"schema": 1, "active_until": "2026-11-28T12:02:00Z"})
        if parts == ["v1", "me", "notify"] and self.command == "PUT":
            st.prefs = {"tenants": body.get("tenants") or {}}
            return self.send_json(200, dict({"schema": 1}, **st.prefs))
        if len(parts) < 4 or parts[:3] != ["v1", "t", COMPANY]:
            return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
        rest = parts[3:]
        if len(rest) == 3 and rest[0] == "sessions" and rest[2] == "seen" and self.command == "PUT":
            st.seen[rest[1]] = max(st.seen.get(rest[1], 0), int(body.get("seq") or 0))
            return self.send_json(200, {"schema": 1, "seen_seq": st.seen[rest[1]]})
        if len(rest) == 3 and rest[0] == "requests" and rest[2] == "answer" and self.command == "POST":
            return self._answer(rest[1], body)
        if rest == ["pages"] and self.command == "POST":
            # a page save (docs/pages.md): the same key again is the store's duplicate
            seen = any(p.get("key") == body.get("key") for p in st.saved_pages)
            st.saved_pages.append(body)
            return self.send_json(200, {"schema": 1, "status": "duplicate" if seen else "saved",
                                        "page_id": "pg_" + "0" * 25 + str(len(st.saved_pages) % 10), "version": 1})
        if rest == ["imports", "claude"] and self.command == "POST":
            return self._claude_import(body)
        if rest == ["imports", "claude", "check"] and self.command == "POST":
            return self._claude_check(body)
        if self.mail_write(rest, body):
            return
        return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})

    def _claude_import(self, body):
        """The store's POST /v1/t/{t}/imports/claude: owners only, once per key and version."""
        st = self.store
        if self.headers.get("Authorization", "").removeprefix("Bearer ") != TOKEN:
            return self.send_json(403, {"error": "forbidden", "reason": "an owner hands the lab the company's Claude export"})
        if body.get("kind") not in ("conversation", "artifacts") or not isinstance(body.get("item"), dict) or not body.get("key"):
            return self.send_json(400, {"error": "bad_request", "reason": "claude_import_item_not_valid"})
        if body.get("member") not in st.claude_mine.get(TOKEN, []):
            return self.send_json(403, {"error": "not_your_conversations", "reason": "a member brings in their own conversations alone"})
        import hashlib
        version = hashlib.sha256(json.dumps(body["item"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        key = f"{body['kind']}:{body['key'] if body['kind'] == 'conversation' else body['member']}"
        with st.lock:
            held = st.claude_imports.get(key)
            st.claude_imports[key] = version
        status = "queued" if held is None else "unchanged" if held == version else "replaced"
        return self.send_json(200, {"schema": 1, "status": status, "import_id": "cim_" + version[:24], "version": version,
                                    "counts": {"queued": len(st.claude_imports)}})

    def _claude_check(self, body):
        """The store's dry run: the calls each conversation would be matched to (by time here)."""
        if self.headers.get("Authorization", "").removeprefix("Bearer ") != TOKEN:
            return self.send_json(403, {"error": "forbidden"})
        out = {}
        for row in body.get("conversations") or []:
            if set(row) - {"key", "name", "first", "last"}:
                return self.send_json(400, {"error": "bad_request"})
            for call in self.store.claude_calls:
                if row.get("first") and row.get("last") and row["first"] <= call["end"] and row["last"] >= call["start"]:
                    out[row["key"]] = {"title": call["title"], "at": call["start"]}
        return self.send_json(200, {"schema": 1, "calls": out})

    do_POST = _write  # noqa: N815
    do_PUT = _write  # noqa: N815

    def _answer(self, ref, body):
        st = self.store
        with st.lock:
            rec = st.reqs.get(ref) or next((r for r in st.reqs.values() if r["short_id"] == ref), None)
            if not rec:
                return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
            key = body.get("answer_key")
            if key in st.answers:
                rid, res = st.answers[key]
                return self.send_json(200, {"schema": 1, "status": "duplicate", "resolution": res,
                                            "sig": "ed25519:ZHVw"})
            if rec["state"] == "answered":
                r = rec["resolution"]
                label = next((o["label"] for o in rec["options"] if o["id"] == r["choice"]), r["choice"])
                return self.send_json(409, {"schema": 1, "error": {"code": "already_answered", "message":
                                            "already answered"}, "resolution": {"choice": r["choice"], "label": label,
                                                                                "via": r["via"],
                                                                                "answered_at": r["answered_at"]}})
            if rec["state"] in ("expired", "withdrawn"):
                return self.send_json(409, {"schema": 1, "error": {"code": rec["state"], "message": rec["state"]}})
            if body.get("version") != rec["version"]:
                return self.send_json(409, {"schema": 1, "error": {"code": "stale_version", "message":
                                            "a newer version"}, "current_version": rec["version"]})
            if not rec["eligible_me"]:
                return self.send_json(403, {"schema": 1, "error": {"code": "not_eligible", "message": "not eligible"}})
            opt = next((o for o in rec["options"] if o["id"] == body.get("choice")), None)
            if not opt:
                return self.send_json(400, {"schema": 1, "error": {"code": "bad_request", "message": "no such option"}})
            res = {"v": 1, "tenant": COMPANY, "request_id": rec["request_id"], "short_id": rec["short_id"],
                   "version": rec["version"], "choice": opt["id"], "option_kind": opt["kind"], "answered_by": "user-1",
                   "role": "owner", "via": body["device"]["surface"], "device": body["device"]["id"],
                   "answered_at": "2026-11-28T12:00:00Z", "event": {"session_id": rec["session_id"], "seq": 13}}
            rec.update(state="answered", resolution=res)
            st.answers[key] = (rec["request_id"], res)
            st.events_written += 1
            drop = st.answer_script.pop(0) if st.answer_script else None
        if drop == "drop":                        # taken, but the answer never reaches the client
            self.close_connection = True
            self.connection.shutdown(2)
            return
        return self.send_json(200, {"schema": 1, "status": "applied", "resolution": res, "sig": "ed25519:c2ln"})

    def sse(self, e):
        self.wfile.write(f"id: {e['seq']}\nevent: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())
        self.wfile.flush()

    def heartbeat(self):
        self.wfile.write(b": heartbeat\n\n")
        self.wfile.flush()


class QuietServer(ThreadingHTTPServer):
    """The stand-in's server. A client that hangs up before its answer is written (the command
    stopped waiting once it had what it needed, as a real store sees too) is not an error: without
    this, socketserver printed a traceback to stderr, which the tests capture and compare."""

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def serve():
    """(the server, its Store, its base URL). Stop it with server.shutdown()."""
    st = Store()
    handler = type("H", (Handler,), {"store": st})
    srv = QuietServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return srv, st, f"http://127.0.0.1:{srv.server_address[1]}"


# ------------------------------------------------------------------ brodecd

JOB_RUNNING = "019a7c2e-5f10-7abc-8def-0123456789ab"
JOB_DONE = "019a7b11-0c20-7d00-9e00-abcdefabcdef"


def machines(now_ms):
    return [{
        "machine": {"machine_id": "a1b2c3d4e5f6", "bot": "@machine-a1b2:example.org", "name": "workbench",
                    "paired_at": now_ms - 86400000},
        "room_id": "!room:example.org", "hello_at": now_ms - 60000, "pairing": "verified",
        "jobs": [
            {"job_id": JOB_RUNNING, "machine_id": "a1b2c3d4e5f6", "room_id": "!room:example.org", "engine": "codex",
             "repo": "example-co/widgets", "task": "Make the backup page's wording plainer", "mode": "new",
             "requested_at": now_ms - 13 * 60000, "state": "running", "started_at": now_ms - 12 * 60000,
             "items": [{"kind": "message", "text": "private words the overlay must not print", "at": now_ms}],
             "branch": "brodec/job-019a7c2e5f10", "updated_at": now_ms - 30000, "seq": 41, "result_seq": 0},
            {"job_id": JOB_DONE, "machine_id": "a1b2c3d4e5f6", "room_id": "!room:example.org", "engine": "claude",
             "repo": "example-co/widgets", "task": "Fix the flaky clock test", "mode": "new",
             "requested_at": now_ms - 5 * 3600000, "state": "pushed", "started_at": now_ms - 5 * 3600000,
             "result": {"schema": 1, "job_id": JOB_DONE, "state": "done", "summary": "Fixed.",
                        "files": [{"path": "a"}, {"path": "b"}], "insertions": 14, "deletions": 3},
             "pushed": {"schema": 1, "job_id": JOB_DONE, "state": "pushed", "branch": "brodec/job-019a7b110c20",
                        "commit": "abc1234", "pr_url": f"{REPO}/pull/36"},
             "updated_at": now_ms - 4 * 3600000, "seq": 88, "result_seq": 80},
        ],
    }]


class Brodecd:
    """A brodecd on `path`: one JSON line in, one out (brodec_proto Request and Response)."""

    def __init__(self, path, answer):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        self.path, self.answer, self.seen = path, answer, []
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        self.sock.listen(4)
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                buf = b""
                while b"\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                req = json.loads(buf.split(b"\n")[0])
                self.seen.append(req)
                if req.get("v") != 1:
                    out = {"v": 1, "id": req.get("id"), "ok": False,
                           "error": {"code": "unsupported_version", "message": "this daemon speaks protocol v1"}}
                else:
                    out = dict({"v": 1, "id": req.get("id")}, **self.answer(req))
                conn.sendall(json.dumps(out).encode() + b"\n")

    def close(self):
        self.sock.close()
