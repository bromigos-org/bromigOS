"""bromigos_mcp: the tools of `bromigos mcp`, the coordinator's MCP server (docs/coordinator-mcp.md).

A Claude Code session that coordinates the build (the coordinator) talks to the system through
these tools instead of through gh, kubectl and scripts. Each tool is one or two reads of the
session store's people's API (the same routes `bromigos ghosts` reads), made as a seat: a
service identity of its own (lib/bromigos_seat.py), a member of the companies it coordinates,
never the owner's sign-in. What a seat may see and do is the store's to say: an owners' page,
an owners' line, a reserved request and an owner's order are refused to it there, whatever this
file says.

    T = Tools(store_for)        store_for() -> (bromigos_ghosts.Store, config)
    T.call(name, arguments)     -> (failed, answer): answer is a JSON object

Tools that read, and what each reads:

    seat          GET /v1/me                                  who the seat is, its companies and roles
    flow          GET /v1/stats, GET /v1/command              started, merged and live per company and
                                                              day; the stuck middle; what holds the rest,
                                                              by who moves it; the runner queue; ghost merges
    runs          GET /v1/t/{c}/sessions (or resolve)         work sessions, by ticket, ghost, model, lane
    run           GET /v1/t/{c}/sessions/{id}                 one run: attempts, model, account, outcome, logs
    tickets       GET /v1/tracker                             Plane's and Linear's items, as the store indexes them
    channel       GET /v1/t/{c}/directions                    a channel: messages to the lead, its answers and outcomes
    needs_you     GET /v1/t/{c}/requests?state=open           open questions, each marked whether the system may answer
    request       GET /v1/t/{c}/requests/{ref}                one question in full
    sessions      GET /v1/t/{c}/sessions                      sessions of any kind (desk calls, ghost runs, jobs)
    session       GET /v1/t/{c}/sessions/{id}, …/events       one session and its newest events
    transcript    GET /v1/t/{c}/sessions/{id}/transcript      a session's live transcript
    notes         GET /v1/t/{c}/sessions/{id}/messages        the notes to and from a session
    pages         GET /v1/t/{c}/pages                         a company's pages and Dossiers
    page          GET /v1/t/{c}/pages/{id}[/live]             one page: its declaration, or its widgets now
    usage         GET /v1/stats                               each model account's plan state, and which model
                                                              wrote the jobs' runs
    doctor        GET /v1/t/{c}/sessions (kind schedule)      the shift doctor's latest reports

Every answer is the store's own words and numbers, cut to what a coordinator reads; a number the
store can't know is null with its reason, never a zero.
"""
from __future__ import annotations

import json
import os
import re
import time

import bromigos_ghosts as G

SLUG = {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{0,62}$", "description": "A company's short name, such as bromigos."}
COMPANIES = {"type": "array", "items": SLUG, "maxItems": 10,
             "description": "Companies to read (default: every one the seat is a member of)."}
REF = {"type": "string", "maxLength": 120,
       "description": "A session: GS-12, ses_…, org/repo#34 (its issue or pull request), plane:PROJ-5 or lead:<id>."}
DAYS = {"type": "integer", "minimum": 7, "maximum": 90, "description": "Days back, 7 to 90 (default 7)."}
LIMIT = {"type": "integer", "minimum": 1, "maximum": 200}
MIDDLE = ("review", "merge", "pin", "roll", "publish", "check")
RESERVED = ("money", "arming", "funds", "legal", "secret", "send_as_person")
MAX_ITEMS = 50
DOCTOR_TITLE = "Shift doctor"


def _obj(required=(), **props):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


READ = dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

# name -> (title, description, input schema, annotations)
TOOLS = {
    "seat": ("Who this server is", "Who the coordinator's seat is in the session store (its account id) and the companies it "
             "is a member of, with its role in each. Call it first when a read is refused.", _obj(), READ),
    "flow": ("Is work flowing", "Per company and per local day: work started (a ghost's first attempt), merged (pull "
             "requests) and live (its change runs where it ships and its Done-when passed). The stuck middle (waiting at "
             "review, merge, the lab pin, the roll-out, publish or the Done-when check), what holds the open cards grouped "
             "by who moves them next, what waits on a person, the runner pools' queue, and the ghosts' merges a day (what "
             "the shift doctor's work_flowing reads).", _obj(companies=COMPANIES, days=DAYS), READ),
    "runs": ("Runs", "Work sessions (one per ticket, with every attempt on it), newest change first: by ticket (any "
             "reference: GS-12, org/repo#34, plane:PROJ-5), ghost, model, lane or words of the title. Each with its "
             "lane, what it waits for, who moves it, the model and plan that wrote it and its reviewers.",
             _obj(["company"], company=SLUG, ticket=REF, ghost={"type": "string", "maxLength": 40},
                  model={"type": "string", "maxLength": 60, "description": "Words of the model's name, such as opus."},
                  lane={"type": "string", "maxLength": 20}, q={"type": "string", "maxLength": 80}, limit=LIMIT), READ),
    "run": ("One run", "One work session in full: the work and where it came from, every attempt (engine, model, account, "
            "outcome, times, the GitHub run), its references (issue, pull request, tracker item) and where its log, diff "
            "and transcript are. Token counts are given when the run reported them.", _obj(["company", "ref"], company=SLUG, ref=REF), READ),
    "tickets": ("Tickets", "The companies' tracker items (Bromigos's Plane, each tenant's Linear) as the store indexes "
                "them: ref, title, state, priority, labels, assignees, due date, cycle and modules, intake proposals, the "
                "work session. Words in q narrow by title, ref or label.",
                _obj(companies=COMPANIES, q={"type": "string", "maxLength": 80},
                     assignee={"type": "string", "maxLength": 60, "description": "ghost:<id> or a display name."},
                     open={"type": "boolean", "description": "Open items only (default true); false adds the closed and the proposals."},
                     limit=LIMIT), READ),
    "channel": ("A channel", "A company's channel, newest 50: the messages to its lead (VECTOR) and to ghosts, each with "
                "its state, the lead's answers and what came of it (a ticket, a page, a steer). General by default; or a "
                "line of work (its key) or a goal (O3).",
                _obj(["company"], company=SLUG, line={"type": "string", "maxLength": 120}, goal={"type": "string", "maxLength": 20},
                     before={"type": "string", "maxLength": 20, "description": "Older than this time (YYYY-MM-DDTHH:MM:SSZ)."}), READ),
    "needs_you": ("Needs you", "The open questions of each company, newest first: category, question, cost, recommendation, "
                  "when it expires. `system_may_answer` is true only for one the seat is eligible to answer that is not "
                  "reserved (money, arming, funds, legal, secrets, sending as a person): those stay the founders'.",
                  _obj(companies=COMPANIES), READ),
    "request": ("One question", "One open or answered question in full: its options, the asker's recommendation and why, "
                "what it would cost, and its answer once answered.",
                _obj(["company", "ref"], company=SLUG, ref={"type": "string", "pattern": "^(Q-[0-9]{1,9}|req_[0-9a-z]{26})$"}), READ),
    "sessions": ("Sessions", "A company's sessions of any kind, newest change first: ghost runs, desk calls, scheduled jobs, "
                 "reviews, people's own sessions. kind: fleet_task, schedule, review, call, machine_job, own…",
                 _obj(["company"], company=SLUG, kind={"type": "string", "maxLength": 30}, lane={"type": "string", "maxLength": 20},
                      q={"type": "string", "maxLength": 80}, limit=LIMIT), READ),
    "session": ("One session", "One session and its newest events (what happened, in order).",
                _obj(["company", "ref"], company=SLUG, ref=REF, events={"type": "integer", "minimum": 0, "maximum": 200}), READ),
    "transcript": ("A transcript", "A session's live transcript (what its model said and did), after a line number.",
                   _obj(["company", "ref"], company=SLUG, ref=REF, after={"type": "integer", "minimum": 0}, limit=LIMIT), READ),
    "notes": ("A session's notes", "The notes to and from a session (from people, other sessions and the coordinator), "
              "with their state.", _obj(["company", "ref"], company=SLUG, ref=REF, after={"type": "integer", "minimum": 0}), READ),
    "pages": ("Pages", "A company's pages and Dossiers, pinned first, then the newest change: id, title, home, audience, "
              "version. Words in q search titles, about lines and topics.",
              _obj(["company"], company=SLUG, q={"type": "string", "maxLength": 80}, pinned={"type": "boolean"}), READ),
    "page": ("One page", "One page: its declaration and versions (to change it as its next version), or with live: true its "
             "widgets as they read now.", _obj(["company", "page_id"], company=SLUG, page_id={"type": "string", "pattern": "^pg_[0-9a-z]{4,40}$"},
                                              live={"type": "boolean"}, version={"type": "integer", "minimum": 1}), READ),
    "usage": ("Usage", "Each model account's plan state (used this week and in its five-hour window, when it resets, benched "
              "until when, how much went to scheduled jobs and to coding), and which model wrote the scheduled jobs' runs "
              "(Claude, the gateway, the lab). Per-route and per-role token spend from the model gateway is said to be "
              "unavailable until the store or broker serves it.", _obj(companies=COMPANIES, days=DAYS), READ),
    "doctor": ("The shift doctor", "The shift doctor's session in a company: its latest reports (findings that are new, "
               "changed or cleared, and what it did), newest last.",
               _obj(["company"], company=SLUG, events={"type": "integer", "minimum": 1, "maximum": 200}), READ),
}


class Refused(Exception):
    """A call this server won't make, in words."""


def _slug(value):
    if not isinstance(value, str) or not G._SLUG.fullmatch(value):
        raise Refused(f"{G.clean(value, 40)!r} isn't a company's short name")
    return value


def _count(block):
    return block.get("count") if isinstance(block, dict) and isinstance(block.get("count"), int) else None


def _short(row):
    """A session row as the coordinator reads it."""
    snap = row.get("snapshot") if isinstance(row.get("snapshot"), dict) else {}
    return {k: v for k, v in {
        "short_id": row.get("short_id"), "session_id": row.get("session_id"), "kind": row.get("kind"), "title": row.get("title"),
        "lane": snap.get("lane"), "phrase": snap.get("phrase"), "ghost": row.get("ghost"), "waits_for": row.get("waits_for"),
        "mover": row.get("mover"), "writer": row.get("writer"), "reviewer": row.get("reviewer"),
        "updated_at": row.get("updated_at"), "closed_at": row.get("closed_at")}.items() if v is not None}


class Tools:
    """What the tools do, apart from MCP, so they can be tested without a transport."""

    def __init__(self, store_for, clock=time.time):
        self._store_for = store_for
        self._store = None
        self.clock = clock

    def store(self):
        if self._store is None:
            self._store, _cfg = self._store_for()
        return self._store

    def call(self, name, arguments):
        """(failed, answer) for one tool call; a refusal or an unreachable store is (True, {error})."""
        if name not in TOOLS:
            return True, {"error": f"no tool {G.clean(name, 40)}"}
        arguments = arguments if isinstance(arguments, dict) else {}
        try:
            return False, getattr(self, "t_" + name)(**arguments)
        except TypeError as e:
            return True, {"error": f"the arguments don't fit {name}: {G.clean(str(e), 160)}"}
        except Refused as e:
            return True, {"error": str(e)}
        except G.Problem as e:
            out = {"error": e.words}
            if getattr(e, "status", None):
                out["status"] = e.status
            return True, out

    # ------------------------------------------------------------------ helpers

    def _get(self, path, params=None):
        return self.store().get(path, params, cached=False)

    def _companies(self, given):
        if given:
            return [_slug(c) for c in given]
        me = self._get("/v1/me")
        slugs = [t.get("slug") for t in me.get("tenants") or [] if isinstance(t, dict) and isinstance(t.get("slug"), str)]
        if not slugs:
            raise Refused("the seat isn't a member of any company in this store yet")
        return slugs

    def _session(self, company, ref):
        return G.find_session(self.store(), [_slug(company)], G.parse_ref(ref))

    # ------------------------------------------------------------------ reads

    def t_seat(self):
        me = self._get("/v1/me")
        return {"sub": me.get("sub"), "companies": [{"company": t.get("slug"), "role": t.get("role")}
                                                    for t in me.get("tenants") or [] if isinstance(t, dict)]}

    def t_flow(self, companies=None, days=7):
        slugs = self._companies(companies)
        stats = self._get("/v1/stats", {"companies": ",".join(slugs), "days": days, "bucket": "day"})
        command = self._get("/v1/command", {"companies": ",".join(slugs), "days": 7})
        landed, flow = stats.get("landed") or {}, stats.get("flow") or {}
        per = {s: {} for s in slugs}

        def put(series, key, value_of):
            for row in series or []:
                if isinstance(row, dict) and row.get("company") in per:
                    day = per[row["company"]].setdefault(str(row.get("at"))[:10], {"date": str(row.get("at"))[:10],
                                                                                    "partial": bool(row.get("partial"))})
                    day[key] = value_of(row)

        put(flow.get("series"), "started", lambda r: _count(r.get("worked_on")))
        put(flow.get("series"), "live", lambda r: _count(r.get("fully_done")) if flow.get("state") == "ok" else None)
        put(landed.get("series"), "merged", _count)
        ghost_merged = {}
        for row in landed.get("by_ghost") or []:
            if isinstance(row, dict) and row.get("ghost") and row.get("company") in per:
                ghost_merged[row["company"]] = ghost_merged.get(row["company"], 0) + (_count(row) or 0)
        middle = {step: _count((flow.get("middle") or {}).get(step)) for step in MIDDLE}
        holds = {}
        for section in ("now", "others", "not_yet", "gone"):
            for card in command.get(section) or []:
                if not isinstance(card, dict):
                    continue
                key = (card.get("company"), section, card.get("mover") or "unknown", card.get("waits_for") or card.get("plain") or "")
                holds[key] = holds.get(key, 0) + 1
        needs = {}
        for card in command.get("needs_you") or []:
            if isinstance(card, dict):
                key = (card.get("company"), card.get("kind") or "other")
                needs[key] = needs.get(key, 0) + 1
        fleet = stats.get("fleet") or {}
        return {
            "window_days": days,
            "companies": {s: {"days": sorted(per[s].values(), key=lambda d: d["date"]),
                              "ghost_merged": ghost_merged.get(s, 0),
                              "ghost_merged_per_day": round(ghost_merged.get(s, 0) / days, 2)} for s in slugs},
            "live_state": flow.get("state"), "live_reason": flow.get("reason"),
            "stuck_middle": middle,
            "held": [{"company": c, "section": sec, "mover": m, "waits_for": w, "count": n}
                     for (c, sec, m, w), n in sorted(holds.items(), key=lambda kv: (-kv[1], str(kv[0])))],
            "needs_a_person": [{"company": c, "kind": k, "count": n} for (c, k), n in sorted(needs.items(), key=str)],
            "needs_you_count": (command.get("counts") or {}).get("needs_you"),
            "waiting_line": command.get("waiting_line"),
            "ci_queue": {"runners": fleet.get("runners"), "slots": fleet.get("slots"), "state": fleet.get("state"),
                         "missing": fleet.get("missing")},
            "basis": "started: a ghost's first non-review attempt in the day; merged: pr.merged; live: the latest state says "
                     "flow_step live. Days are each company's local days. ghost_merged: merges by a session a ghost wore, "
                     "over the window. held: the Command Center's open cards (now, others, not yet, gone) by who moves them "
                     "next and what they wait for.",
        }

    def t_runs(self, company, ticket=None, ghost=None, model=None, lane=None, q=None, limit=20):
        slug = _slug(company)
        if ticket:
            _c, sid = self._session(slug, ticket)
            rows = [G.detail(self.store(), slug, sid)]
        else:
            page = self._get(f"/v1/t/{G.q(slug)}/sessions", {"kind": "fleet_task", "lane": lane, "q": q, "limit": 200 if (ghost or model) else limit})
            rows = G.rows_of(page)
        out = []
        for row in rows:
            writer = row.get("writer") if isinstance(row.get("writer"), dict) else {}
            if ghost and (row.get("ghost") or "").lower() != ghost.lower():
                continue
            if model and model.lower() not in " ".join(str(writer.get(k) or "") for k in ("model", "family", "harness")).lower():
                continue
            out.append(_short(row))
        return {"company": slug, "runs": out[:limit], "more": len(out) > limit}

    def t_run(self, company, ref):
        slug, sid = self._session(company, ref)
        s = G.detail(self.store(), slug, sid)
        attempts = []
        for a in s.get("attempts") or []:
            if not isinstance(a, dict):
                continue
            native = str(a.get("native") or "")
            attempts.append({k: v for k, v in {
                "attempt_id": a.get("attempt_id"), "mode": a.get("mode"), "engine": a.get("engine"), "model": a.get("model"),
                "account": a.get("account") or a.get("plan"), "harness": a.get("harness"), "started_at": a.get("started_at"),
                "ended_at": a.get("ended_at"), "outcome": a.get("outcome"),
                "github_run": native[6:] if native.startswith("ghrun:") else None,
                "tokens": a.get("usage") or a.get("tokens")}.items() if v is not None})
        caps = s.get("capabilities") if isinstance(s.get("capabilities"), dict) else {}
        return {"company": slug, **_short(s), "work": s.get("work"), "attempts": attempts,
                "tokens_note": None if any("tokens" in a for a in attempts) else "this run's attempts reported no token counts to the store",
                "refs": [{k: r.get(k) for k in ("provider", "native_kind", "display", "url")} for r in s.get("provider_refs") or [] if isinstance(r, dict)],
                "where": {k: {"state": (c or {}).get("state"), "open": (c or {}).get("open")} for k, c in caps.items() if isinstance(c, dict)}}

    def t_tickets(self, companies=None, q=None, assignee=None, open=True, limit=50):
        slugs = self._companies(companies)
        doc = self._get("/v1/tracker", {"companies": ",".join(slugs), "assignee": assignee, "open": "true" if open else "false"})
        words = (q or "").lower().split()
        items = []
        for it in doc.get("items") or []:
            if not isinstance(it, dict):
                continue
            hay = " ".join([str(it.get("ref") or ""), str(it.get("title") or ""), " ".join(map(str, it.get("labels") or []))]).lower()
            if all(w in hay for w in words):
                items.append({k: it.get(k) for k in ("company", "tracker", "project", "ref", "title", "state", "group", "priority", "due",
                                                     "labels", "assignees", "intake", "url", "session", "route", "cycle", "modules") if it.get(k) is not None})
        return {"items": items[:limit], "count": len(items), "more": len(items) > limit,
                "synced": [{k: p.get(k) for k in ("company", "tracker", "project", "synced_at")} for p in doc.get("projects") or [] if isinstance(p, dict)]}

    def t_channel(self, company, line=None, goal=None, before=None):
        slug = _slug(company)
        if line and goal:
            raise Refused("a channel is a line or a goal, not both")
        params = {"line": line} if line else {"goal": goal} if goal else {"company": "general"}
        params["before"] = before
        doc = self._get(f"/v1/t/{G.q(slug)}/directions", params)
        return {"company": slug, "channel": line or goal or "general", "items": doc.get("items") or doc.get("messages") or []}

    def t_needs_you(self, companies=None):
        out = []
        for slug in self._companies(companies):
            rows, more = G.list_requests(self.store(), slug, "open", limit=100)
            for r in rows:
                reserved = bool(r.get("reserved")) or r.get("category") in RESERVED
                out.append({"company": slug, **{k: r.get(k) for k in ("short_id", "request_id", "short_session", "category", "question",
                                                                      "cost", "recommendation", "expires_at", "version")},
                            "reserved": reserved, "system_may_answer": bool(r.get("eligible_me")) and not reserved})
        return {"requests": out, "count": len(out)}

    def t_request(self, company, ref):
        slug = _slug(company)
        rec = G.get_request(self.store(), slug, ref, cached=False)
        reserved = bool(rec.get("reserved")) or rec.get("category") in RESERVED
        founders = bool(rec.get("multi") or rec.get("ticket"))
        return {"company": slug, "request": rec, "reserved": reserved, "founder_question": founders,
                "system_may_answer": bool(rec.get("eligible_me")) and not reserved and not founders and rec.get("state") == "open"}

    def t_sessions(self, company, kind=None, lane=None, q=None, limit=30):
        slug = _slug(company)
        page = self._get(f"/v1/t/{G.q(slug)}/sessions", {"kind": kind, "lane": lane, "q": q, "limit": limit})
        return {"company": slug, "sessions": [_short(r) for r in G.rows_of(page)], "more": bool(G.cursor_of(page))}

    def t_session(self, company, ref, events=20):
        slug, sid = self._session(company, ref)
        s = G.detail(self.store(), slug, sid)
        last = s.get("last_seq") if isinstance(s.get("last_seq"), int) else 0
        evs = G.events_after(self.store(), slug, sid, max(0, last - events), pages=2) if events else []
        return {"company": slug, **_short(s), "work": s.get("work"),
                "events": [{k: e.get(k) for k in ("seq", "type", "occurred_at", "actor", "payload")} for e in evs[-events:]] if events else []}

    def t_transcript(self, company, ref, after=0, limit=200):
        slug, sid = self._session(company, ref)
        doc = self._get(f"/v1/t/{G.q(slug)}/sessions/{G.q(sid)}/transcript", {"after": after, "limit": limit})
        return {"company": slug, "session_id": sid, **{k: v for k, v in doc.items() if k != "schema"}}

    def t_notes(self, company, ref, after=0):
        slug, sid = self._session(company, ref)
        doc = self._get(f"/v1/t/{G.q(slug)}/sessions/{G.q(sid)}/messages", {"after": after})
        return {"company": slug, "session_id": sid, "messages": doc.get("messages") or [], "next": doc.get("next")}

    def t_pages(self, company, q=None, pinned=None):
        slug = _slug(company)
        doc = self._get(f"/v1/t/{G.q(slug)}/pages", {"q": q, "pinned": None if pinned is None else ("true" if pinned else "false"), "limit": 100})
        return {"company": slug, "pages": doc.get("pages") or []}

    def t_page(self, company, page_id, live=False, version=None):
        slug = _slug(company)
        if live:
            path = f"/v1/t/{G.q(slug)}/pages/{G.q(page_id)}/live"
        else:
            path = f"/v1/t/{G.q(slug)}/pages/{G.q(page_id)}" + (f"/versions/{int(version)}" if version else "")
        doc = self._get(path)
        return {"company": slug, **{k: v for k, v in doc.items() if k != "schema"}}

    def t_usage(self, companies=None, days=7):
        slugs = self._companies(companies)
        stats = self._get("/v1/stats", {"companies": ",".join(slugs), "days": days, "bucket": "day"})
        accounts = stats.get("accounts") or {}
        totals = ((stats.get("schedules") or {}).get("totals") or {})
        return {"accounts": accounts, "jobs_wrote": totals.get("wrote"),
                "gateway": {"state": "unavailable",
                            "reason": "the store and the broker don't serve the model gateway's spend per route and per role yet",
                            "needs": "a read of the gateway's spend (tokens and requests per route and per role) on the store's people's port"}}

    def t_doctor(self, company, events=30):
        slug = _slug(company)
        page = self._get(f"/v1/t/{G.q(slug)}/sessions", {"kind": "schedule", "q": DOCTOR_TITLE, "limit": 5})
        rows = [r for r in G.rows_of(page) if DOCTOR_TITLE.lower() in str(r.get("title") or "").lower()]
        if not rows:
            return {"company": slug, "session": None, "reports": [],
                    "say": "the shift doctor has no session in this company yet (it opens on its first report)"}
        found = self.t_session(slug, rows[0]["session_id"], events=events)
        return {"company": slug, "session": {k: v for k, v in found.items() if k != "events"}, "reports": found["events"]}


def answer_text(failed, answer):
    return json.dumps(answer, ensure_ascii=False, separators=(",", ":"), default=str)
