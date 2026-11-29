"""Stand-ins for the tests of `bromigos ghosts`: the session store's read API on 127.0.0.1, written
to its documented contract (schema 1, docs/ghosts.md "The store's read API"), and a brodecd on a
Unix socket speaking protocol v1. Every name in them is made up: the company is example-co."""
import json
import os
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
    "last_seq": 12, "ghost": {"id": "wren", "roster": "default", "assigned_by": "planner", "identity_version": 1},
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

RESOLVE = {"GS-12": SES, "example-co/widgets#34": SES, "example-co/widgets#35": SES, "plane:WID-7": SES,
           "lead:4f9c2a7e1b3d5f6a8c0e2b4d6f8a1c3e": SES, "GS-13": SES2, "GS-11": SES3}


class Store:
    """The fake store's state. Tests change it directly."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []            # (path, headers) of every request
        self.down = False             # answer 503 to everything
        self.refuse = 0               # answer 401 to this many requests, then accept
        self.accept = {TOKEN}
        self.sessions = {SES: dict(LEGACY_DETAIL), SES2: {"schema": 1, "session": dict(LIVE), "attempts": [],
                                                           "provider_refs": [], "work": None}}
        self.events = {SES: LEGACY_EVENTS, SES2: LIVE_EVENTS}
        self.visible = {SES: 11, SES2: 12}
        self.streams = 0              # stream connections so far
        self.script = {}              # stream connection number -> callable(handler, store)
        self.page_limit = 4           # events per page, whatever the client asks: to make it page

    def log(self, path, headers):
        with self.lock:
            self.requests.append((path, {k.lower(): v for k, v in headers.items()}))


class Handler(BaseHTTPRequestHandler):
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
        if parts == ["v1", "me"]:
            return self.send_json(200, {"schema": 1, "sub": "user-1", "tenants": [{"slug": COMPANY, "role": "owner"}]})
        if len(parts) < 4 or parts[:2] != ["v1", "t"] or parts[2] != COMPANY:
            return self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
        rest = parts[3:]
        if rest == ["sessions"]:
            limit = int(qs.get("limit") or 50)
            start = int(qs.get("cursor") or 0)
            rows = ROWS[start:start + limit]
            nxt = str(start + limit) if start + limit < len(ROWS) else None
            return self.send_json(200, {"schema": 1, "sessions": rows, "next": nxt})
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

    def sse(self, e):
        self.wfile.write(f"id: {e['seq']}\nevent: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())
        self.wfile.flush()

    def heartbeat(self):
        self.wfile.write(b": heartbeat\n\n")
        self.wfile.flush()


def serve():
    """(the server, its Store, its base URL). Stop it with server.shutdown()."""
    st = Store()
    handler = type("H", (Handler,), {"store": st})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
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
