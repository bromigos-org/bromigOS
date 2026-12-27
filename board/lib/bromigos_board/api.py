"""The board's API (docs/board.md, "The API"): Starlette, served by uvicorn on the Unix socket
systemd hands bromigos-board.service, as the unprivileged user bromigos-board. Caddy is the only
client: it serves the page's files and passes /api here.

  GET    /api/door            anyone on the home network: the server's name and app tiles
  GET    /api/local           204 for an address the board answers (Caddy asks, for the lab's network)
  GET    /api/session         whether this browser is signed in, and the browsers that are
  POST   /api/session         sign in with a code from `sudo bromigos server board code` (in a
                              cluster: `kubectl exec deploy/board -- bromigos-board code`)
  POST   /api/session/account          start signing in with a Bromigos account: a user code to
                                       approve on any signed-in device (account.py)
  POST   /api/session/account/poll     {flow}: was it approved? Signs the browser in when it was,
                                       and the account is the lab's owner or a member
  DELETE /api/session/account          {flow}: stop waiting
  DELETE /api/session         sign this browser out
  DELETE /api/session/{id}    sign another browser out (the owner's; a member, only their own)
  GET    /api/board           everything the board shows (signed in)
  GET    /api/activity        the jobs, live, as server-sent events (signed in): this server's and
                              the lab's (ComfyUI generations, job feeds and a fleet's tasks: the lab
                              follower's files)
  GET    /api/lab             the lab follower's ComfyUIs: answering, live, relayed (signed in)
  GET    /api/fleet           a fleet of coding agents' tasks: per business the headline, the lanes
                              with their rows, the accounts, the schedules and whether the report
                              is stale (signed in; the lab follower's fleet.json, never the network)
  GET    /api/lab/media/NAME  a preview, thumbnail or output the lab follower keeps (signed in)
  POST   /api/actions         {verb, app[, delete_data, code]}: restart, add or remove an app, as a
                              job (signed in; deleting its data needs a fresh console code too)
  POST   /api/activity/{job}/answer   {question, choice}: answer what a job asks (signed in)
  POST   /api/activity/{job}/cancel   {}: stop a job that says stopping is safe (signed in)
  POST   /api/activity/{job}/retry    {}: start again a job that ended badly and may be (signed in)
  GET    /api/shift           each company's room (signed in), with whether this person can act
  GET    /api/overview        every company at once (signed in), the same
  POST   /api/shift/act       {company, session | request | need, choice, words}: a card's choice,
                              sent under the owner's own sign-in by the lab follower (acting.py)
  POST   /api/shift/connect   {company, connection: google, customer_data}: a founder's Connect,
                              started at the lab's connections receiver under their own sign-in;
                              its receipt carries Google's consent address
  GET    /api/shift/act/{id}  what became of it: queued, sent or failed, in words

Every answer is JSON with Cache-Control: no-store. An error is {"error": {"code", "words"}}.
A request from an address that isn't private gets 403 whatever it asks for; every request that
isn't a GET passes the CSRF check first, and its body is read up to 4096 bytes and no further.
"""
import asyncio
import contextlib
import json
import os
import re
import sys
import time

from starlette.applications import Starlette
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import SCHEMA, account, acting, actions, auth, board, door, net, paths

READ_METHODS = ("GET", "HEAD", "OPTIONS")
DIGITS = re.compile(r"[0-9]{1,12}\Z")      # a length in ASCII digits ("²".isdigit() is true, and int() refuses it)
BODY_MAX = 4096                 # bytes of a request's body; more is refused unread
CONNECTIONS_MAX = 64            # connections at once (uvicorn's limit_concurrency); more get 503
DOOR_EVERY_S = 120              # the door asks root's reader for a reading this often at most
SOURCE = "bromigos_board.source"    # where LocalOnly keeps the request's source address, in its scope
KEEP_ALIVE_S = 20               # a comment line this often keeps an activity stream open through proxies
TOUCH_EVERY_S = 15              # how often an open activity stream says a browser is connected
CSRF_HEADER = "x-bromigos-board"    # every request that changes something carries it: "1"
API_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
               "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}

NOT_LOCAL = ("not-local", "The Lab board answers only the home network and the lab's private network.")
CSRF = ("csrf", "This request didn't come from the board's own page, so it was refused.")
OWNER_ONLY = ("owner-only", "Only the lab's owner can do that. You're signed in as a member.")
NOT_SHARED = "This lab isn't shared with this account"


def _how():
    """The command that makes a sign-in code where this board runs, and where it's run: words
    for the answers below (paths.code_command). The server's own when the reader hasn't read."""
    settings = (read_snapshot() or {}).get("settings")
    return paths.code_command(settings), paths.code_where(settings)


def SIGNED_OUT_():
    cmd, where = _how()
    return ("signed-out", f"Sign in first: run {cmd} {where}, and type the code here.")


def BAD_CODE_():
    cmd, where = _how()
    return ("bad-code", f"That code isn't right, or it was used already. Run {cmd} {where} for a new one.")


def EXPIRED_():
    cmd, where = _how()
    return ("expired", f"That code is older than 10 minutes. Run {cmd} {where} for a new one.")


def error(status, what, headers=None):
    code, words = what
    return JSONResponse({"error": {"code": code, "words": words}}, status_code=status, headers=headers)


class LocalOnly:
    """ASGI middleware: refuse any source address that isn't private (net.is_private), and give
    every answer the API's headers. The address is worked out here, once, and kept in the
    request's scope (source_of): nothing later reads the headers for it again. Only HTTP is
    answered: a WebSocket is closed unanswered."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            with contextlib.suppress(Exception):
                await send({"type": "websocket.close", "code": 1008})
            return None

        async def with_headers(message):
            if message["type"] == "http.response.start":
                have = {k.lower() for k, _ in message.get("headers", [])}
                message["headers"] = list(message.get("headers", [])) + [
                    (k.lower().encode(), v.encode()) for k, v in API_HEADERS.items() if k.lower().encode() not in have]
            await send(message)

        peer = (scope.get("client") or (None,))[0]
        headers = scope.get("headers") or []
        scope[SOURCE] = src = net.source(headers, peer)
        if not net.is_private(src, net.arrived_at(headers)):
            return await error(403, NOT_LOCAL)(scope, receive, with_headers)
        return await self.app(scope, receive, with_headers)


def touch(path):
    """Mark one of the two files root's reader watches (bromigos-board-snapshot.path). It never
    makes the file: tmpfiles did, in a folder that is root's. True when it was marked."""
    try:
        fd = os.open(paths.at(path), os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        os.utime(fd)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def touch_wanted():
    """Say a signed-in browser is connected, so the reader reads every 15 seconds while it is."""
    return touch(paths.WANTED)


def ask_for_the_door(state):
    """The door asks for one reading: only when the last is older than DOOR_EVERY_S, and no more
    often than that. Signed out, a device can't keep root's reader running."""
    now = time.monotonic()
    if state.door_asked is not None and now - state.door_asked < DOOR_EVERY_S:
        return False
    with contextlib.suppress(OSError):
        if time.time() - os.stat(paths.at(paths.SNAPSHOT)).st_mtime < DOOR_EVERY_S:
            return False
    state.door_asked = now
    return touch(paths.DOOR)


def read_snapshot():
    doc = paths.read_json(paths.at(paths.SNAPSHOT))
    return doc if isinstance(doc, dict) else None


def session_of(request):
    """This browser's session, or None. One made with a Bromigos account holds only while root's
    [board] members still list the account: its role is the one they give it now, and an account
    taken off the list is signed out at its next request. (Before the reader's first reading
    there's no list to go by, and the session keeps the role it was made with.)"""
    rec = auth.session_for(request.cookies.get(auth.COOKIE))
    if not rec or rec.get("via") != "account":
        return rec
    snap = read_snapshot()
    if snap is None:
        return rec
    role = paths.role_of(snap.get("settings"), (rec.get("account") or {}).get("sub"))
    if role is None:
        auth.end_session(rec["id"])
        return None
    return dict(rec, role=role)


def is_owner(rec):
    return rec.get("role", "owner") == "owner"


def mine(rec, other):
    """Whether `other` (a session in the list) is one the person signed in as `rec` may see and
    end: the owner, every one; a member, their own account's."""
    if is_owner(rec):
        return True
    a, b = rec.get("account") or {}, other.get("account") or {}
    return bool(a.get("sub")) and a.get("sub") == b.get("sub")


def source_of(request):
    """The request's source address, as LocalOnly worked it out."""
    return request.scope.get(SOURCE) or ""


# said on the door, as it is: the code wasn't checked, so it is still good
BUSY = ("busy", "The server is busy: many codes are being tried at once. Your code wasn't used. Try it again in a moment.")


async def try_code(st, src, check, wrong):
    """One code checked, as every code is (auth.py, "wrong codes"): the try counts for src from
    now (429 when src has made five in a minute), it waits its turn at the gate, it is checked
    (`check`, awaited), and when it was wrong (`wrong(result)`) the next check waits 200 ms more.
    A right code, or one never checked, doesn't count. Returns (result, None), or (None, the
    error answer)."""
    why = st.tries.begin(src)
    if why:
        return None, error(429, ("too-many", why), headers={"Retry-After": "60"})
    try:
        await asyncio.wait_for(st.gate.acquire(), auth.GATE_WAIT_S)
    except asyncio.TimeoutError:
        st.tries.undo(src)
        return None, error(503, BUSY, headers={"Retry-After": "5"})
    try:
        result = await check()
        if wrong(result):
            await st.sleep(auth.WRONG_EVERY_S)          # the gate stays shut a while after a wrong code
        else:
            st.tries.undo(src)
        return result, None
    except BaseException:
        st.tries.undo(src)
        raise
    finally:
        st.gate.release()


def csrf_ok(request):
    """Every request that changes something comes from the board's own page: it carries
    X-Bromigos-Board: 1, which a page on another site can't send without a CORS answer this API
    never gives; it was sent to one of the board's own names (paths.names: <server>.local or
    home-<server>.local; and root's [board] address, when the board sits behind the lab's own
    reverse proxy, as the reader read it), whatever Host says otherwise; its Origin, when the
    browser sends one, is that same name; its Sec-Fetch-Site, when sent, is same-origin; and its body is JSON
    (json_body), which a plain form can't send. The session cookie is SameSite=Strict besides."""
    if request.method in READ_METHODS:
        return True
    if request.headers.get(CSRF_HEADER) != "1":
        return False
    host = request.headers.get("host", "").lower()
    if host not in paths.names() and host != paths.address_of((read_snapshot() or {}).get("settings")):
        return False
    origin = request.headers.get("origin")
    if origin is not None and origin.lower() != f"https://{host}":
        return False
    return request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")


async def json_body(request):
    """(dict, None) or (None, an error response)."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return None, error(415, ("not-json", "Send JSON (Content-Type: application/json)."))
    too_big = error(413, ("too-big", "That request is too big."), headers={"Connection": "close"})
    length = request.headers.get("content-length")
    if length is not None and (not DIGITS.match(length) or int(length) > BODY_MAX):
        return None, too_big                     # refused by what it says of itself, unread
    body = b""
    async for chunk in request.stream():         # and read no further than the limit, whatever it said
        body += chunk
        if len(body) > BODY_MAX:
            return None, too_big
    try:
        doc = json.loads(body or b"{}")
    except ValueError:
        return None, error(400, ("bad-json", "That isn't JSON."))
    if not isinstance(doc, dict):
        return None, error(400, ("bad-json", "Send a JSON object."))
    return doc, None


def set_session_cookie(response, value):
    response.set_cookie(auth.COOKIE, value, max_age=auth.SESSION_MS // 1000, path="/", secure=True, httponly=True,
                        samesite="strict")


SIGNED_OUT_DOC = {"schema": SCHEMA, "signed_in": False, "role": None, "via": None, "account": None, "browser": None,
                  "expires_at": None, "browsers": []}


def _person(acct):
    """An account as the page shows it: its callsign and name, never its id."""
    return {"callsign": acct.get("callsign") or "", "name": acct.get("name") or ""} if acct else None


def session_doc(rec):
    """This browser's session and the browsers signed in that it may see (People › Ways in): the
    owner sees every one, a member their own account's."""
    pub = auth.public(rec)
    role = rec.get("role") if rec.get("role") in paths.ROLES else "owner"
    return {"schema": SCHEMA, "signed_in": True, "role": role, "via": pub["via"] or "code", "account": _person(pub["account"]),
            "browser": {"id": rec["id"], "name": rec["browser"]}, "expires_at": rec["expires_at"],
            "browsers": [{"id": s["id"], "name": s["browser"], "signed_in_at": s["created_at"],
                          "last_seen_at": s["last_seen_at"], "expires_at": s["expires_at"], "current": s["id"] == rec["id"],
                          "via": s["via"] or "code", "role": s["role"], "account": _person(s["account"])}
                         for s in auth.sessions() if mine(dict(rec, account=pub["account"]), s)]}


# ---------------------------------------------------------------- endpoints
async def get_door(request):
    ask_for_the_door(request.app.state)
    return JSONResponse(door.door(read_snapshot()))


async def get_local(request):
    """Nothing but a yes: LocalOnly refused the request already if its address isn't one the
    board answers. Caddy asks this for addresses of the lab's private network (site.caddy)."""
    return Response(status_code=204)


async def get_session(request):
    rec = session_of(request)
    return JSONResponse(session_doc(rec) if rec else dict(SIGNED_OUT_DOC))


async def post_session(request):
    if not csrf_ok(request):
        return error(403, CSRF)
    doc, bad = await json_body(request)
    if bad:
        return bad
    src = source_of(request)
    result, refused = await try_code(request.app.state, src, lambda: run_in_threadpool(auth.use_code, doc.get("code")),
                                     lambda r: r is not True)
    if refused:
        return refused
    if result is not True:
        return error(401, EXPIRED_() if result == "expired" else BAD_CODE_())
    value, rec = await run_in_threadpool(auth.new_session, request.headers.get("user-agent", ""))
    r = JSONResponse(session_doc(rec))
    set_session_cookie(r, value)
    return r


async def delete_session(request):
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    auth.end_session(rec["id"])
    r = JSONResponse(dict(SIGNED_OUT_DOC))
    r.delete_cookie(auth.COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return r


async def delete_session_id(request):
    """Sign another browser out (or this one: then it's signed out, as DELETE /api/session)."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    sid = request.path_params["sid"]
    if sid == rec["id"]:
        return await delete_session(request)
    other = next((s for s in auth.sessions() if s["id"] == sid), None)
    if other is not None and not mine(rec, other):
        return error(403, OWNER_ONLY)
    if other is None or not auth.end_session(sid):
        return error(404, ("no-session", "No browser is signed in with that id."))
    return JSONResponse(session_doc(rec))


async def get_board(request):
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    touch_wanted()
    snap = read_snapshot()
    if snap is None:
        return error(503, ("gathering", "The board is reading this server. It's ready in a few seconds."),
                     headers={"Retry-After": "5"})
    return JSONResponse(board.shape(snap, paths.now_ms(), tasks=await run_in_threadpool(tasks_needing_you)))


def _activity():
    import bromigos_activity
    return bromigos_activity


_jobs_trouble = [None]


def _labjobs():
    import bromigos_labjobs
    return bromigos_labjobs


class _NoViewer:
    @staticmethod
    def for_viewer(doc, sub):
        return doc


def _overview():
    """bromigos_homelab.overview (bromigos-lab), for the signed-in person's view; where this
    server's bromigos-lab is older, the document as it is."""
    try:
        from bromigos_homelab import overview
        return overview if hasattr(overview, "for_viewer") else _NoViewer
    except Exception:
        return _NoViewer


def lab_where():
    """The machine's lab follower's folders (docs/activity.md, "Lab jobs"): its jobs.json, never
    a ComfyUI (the API has no network) and never a feed's own file (its paths are the server's)."""
    A = _activity()
    return _labjobs().Where(A.Env(), system=True)


def jobs_now(limit=50):
    try:
        A = _activity()
        return A.list_jobs(A.Env(), limit=limit, lab={"where": lab_where(), "live": False, "files": False})
    except Exception as e:     # no bromigos-core here, or an unreadable folder: no jobs, not a crash
        why = f"{type(e).__name__}: {e}"
        if why != _jobs_trouble[0]:           # said once in the service's log, not at every look
            _jobs_trouble[0] = why
            print(f"bromigos-board: the activity records can't be read ({why}): the stream has no jobs", file=sys.stderr, flush=True)
        return []


def tasks_needing_you():
    """A fleet's tasks that need a person (docs/board.md, "A fleet's tasks"), as the lab follower's
    jobs.json has them now: the same records the activity stream carries, so Home counts a task
    exactly while Activity shows it. [] with no follower, no fleet, or a bromigos-core older than
    this board."""
    try:
        L = _labjobs()
        if not hasattr(L, "TASK_KIND"):
            return []
        return [j for j in L.jobs(where=lab_where(), live=False, files=False, comfy=False, feeds=False)
                if j.get("kind") == L.TASK_KIND and j.get("state") == "needs-you"]
    except Exception:
        return []


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def activity_events(request, cookie, poll=1.0, limit_s=None):
    """`snapshot` with the list first; then `job` for each record that changed and `gone` for one
    that was pruned; `signed-out` (and the end) when the session ends. A comment line every 20
    seconds keeps the connection open through proxies."""
    jobs = await run_in_threadpool(jobs_now)
    seen = {j["id"]: j.get("updated_at") for j in jobs}
    yield sse("snapshot", {"schema": SCHEMA, "jobs": jobs})
    start = last_touch = last_alive = time.monotonic()
    touch_wanted()
    while limit_s is None or time.monotonic() - start < limit_s:
        await asyncio.sleep(poll)
        if await request.is_disconnected():
            return
        now = time.monotonic()
        if now - last_touch >= TOUCH_EVERY_S:
            last_touch = now
            if not auth.session_for(cookie):
                yield sse("signed-out", {"words": SIGNED_OUT_()[1]})
                return
            touch_wanted()
        if now - last_alive >= KEEP_ALIVE_S:
            last_alive = now
            yield ": keep-alive\n\n"
        jobs = await run_in_threadpool(jobs_now)
        ids = set()
        for j in jobs:
            ids.add(j["id"])
            if seen.get(j["id"], object()) != j.get("updated_at"):
                seen[j["id"]] = j.get("updated_at")
                yield sse("job", j)
        for gone in [i for i in seen if i not in ids]:
            del seen[gone]
            yield sse("gone", {"id": gone})


async def get_activity(request):
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    st = request.app.state
    gen = activity_events(request, request.cookies.get(auth.COOKIE), poll=st.poll, limit_s=st.stream_s)
    return StreamingResponse(gen, media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


# a media file's answer: its own type, kept by the browser (its name is its content), and nothing
# in it may run (an image or a video opened on its own is still under this policy)
MEDIA_HEADERS = {"Cache-Control": "private, max-age=604800, immutable", "X-Content-Type-Options": "nosniff",
                 "Content-Security-Policy": "default-src 'none'; img-src 'self'; media-src 'self'; sandbox",
                 "Cross-Origin-Resource-Policy": "same-origin"}


def lab_state():
    """The lab follower's jobs.json and media folder, as lab_where reads them: (doc, folder)."""
    try:
        return _labjobs().read_state(lab_where())
    except Exception:          # no bromigos-core's lab module here: no lab
        return None, None


async def get_lab(request):
    """The lab follower's word on each ComfyUI it follows: whether it answers, whether its live
    progress comes (the websocket), and whether the relay node sends everyone's. `following` is
    false while the follower hasn't written for 15 seconds (it starts with the reader)."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    touch_wanted()
    doc, _ = await run_in_threadpool(lab_state)
    insts = []
    for i in (doc or {}).get("instances") or []:
        if isinstance(i, dict) and isinstance(i.get("name"), str):
            insts.append({"name": i["name"], "state": "ok" if i.get("state") == "ok" else "down",
                          "words": str(i.get("words") or ""), "live": bool(i.get("live")), "relay": bool(i.get("relay"))})
    return JSONResponse({"schema": SCHEMA, "following": doc is not None, "at": (doc or {}).get("at"), "instances": insts})


def fleet_now():
    """The fleets' document from the lab follower's fleet.json (bromigos_labjobs.fleet_document):
    the same shape `bromigos lab tasks --json` prints. Where this server's bromigos-core or
    bromigos-lab is older than the board, an empty one that says so."""
    try:
        L = _labjobs()
        if hasattr(L, "fleet_document"):
            return L.fleet_document(lab_where())
        why = "This server's bromigos-core is older than its Lab board: update it to see a fleet's tasks."
    except Exception as e:
        why = f"The fleet's report couldn't be read ({type(e).__name__})."
    return {"schema": SCHEMA, "generatedAt": paths.now_ms() // 1000, "configured": False, "state": "empty", "fleets": [],
            "errors": {"board": why}, "sources": []}


async def get_fleet(request):
    """A fleet of coding agents' tasks, for the page: {"schema", "generatedAt", "configured",
    "state", "fleets": [view, …], "errors", "sources", "following"}. Each fleet is one business's
    picture: its headline, its lanes with their rows, its accounts and schedules, and whether its
    report is fresh, stale or switched off. Every text in it was cleaned where it was read
    (bromigos_homelab.fleet); it is text all the same, never markup. `following` is false while
    the follower hasn't written for 15 seconds: the report is then the last one it kept."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    touch_wanted()
    doc = await run_in_threadpool(fleet_now)
    state, _ = await run_in_threadpool(lab_state)
    return JSONResponse(dict(doc, following=state is not None))


def shift_now():
    """The companies' rooms from the lab follower's shift.json (bromigos_labjobs.shift_document).
    Where this server's bromigos-core is older than the board, an empty one that says so."""
    try:
        L = _labjobs()
        if hasattr(L, "shift_document"):
            return L.shift_document(lab_where())
        why = "This server's bromigos-core is older than its Lab board: update it to see a company's shift."
    except Exception as e:
        why = f"The shift couldn't be read ({type(e).__name__})."
    return {"schema": SCHEMA, "configured": False, "companies": [], "errors": {"board": why}}


async def get_shift(request):
    """The company room, for the page: {"schema", "configured", "companies": [room, …],
    "errors", "following"}. A room is one company's sessions by who moves next (each with its
    last event, top finding, proof and who answered it), its proof shelf, its answered
    decisions, its account windows and schedules from the fleet report. Read-only. Every text
    was cleaned where it was read (bromigos_homelab.shift); it is text all the same, never markup."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    touch_wanted()
    doc = await run_in_threadpool(shift_now)
    state, _ = await run_in_threadpool(lab_state)
    act = await run_in_threadpool(act_doc, rec, doc)
    return JSONResponse(dict(doc, following=state is not None, **act))


# ---------------------------------------------------------------- acting from the board
OWNER_ACTS = "Only the lab's owner acts from the board: tell VECTOR these words instead."
CODE_ACTS = "Sign in with your Bromigos account to act from here."
NO_ACT_URL = "The board isn't set up to send to the store yet: act_url in the company's [[shift]] table."


def act_doc(rec, shift_doc):
    """What the page needs to know to send a choice: {can_act, act_why, act_companies}. can_act:
    an owner signed in with their account, whose acting sign-in the board holds sealed, a key to
    open it, and a company whose store the follower may send to (act_url). act_why: why not, in
    words the page shows; act_companies: those companies."""
    companies = [c["tenant"] for c in shift_doc.get("companies") or [] if isinstance(c, dict) and c.get("acts")
                 and isinstance(c.get("tenant"), str)]
    if rec.get("via") != "account":
        why = CODE_ACTS
    elif not is_owner(rec):
        why = OWNER_ACTS
    else:
        why = acting.key_trouble() or ("" if rec.get("acts") and acting.opens(rec["id"]) else acting.SIGN_IN_AGAIN)
        if not why and not companies:
            why = NO_ACT_URL
    return {"can_act": not why, "act_why": why, "act_companies": companies if not why else []}


async def post_shift_act(request):
    """A card's choice, sent as the signed-in owner: checked against the card as the follower
    last read it, the owner's access token refreshed when it ends within five minutes, and the
    action handed to the follower (acting.queue). 202 {status: queued, id}; GET
    /api/shift/act/<id> says what became of it."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    if not is_owner(rec):
        return error(403, OWNER_ONLY)
    body, bad = await json_body(request)
    if bad:
        return bad
    touch_wanted()                          # the follower runs while someone looks
    shift_doc = await run_in_threadpool(shift_now)
    act = await run_in_threadpool(act_doc, rec, shift_doc)
    if not act["can_act"]:
        return error(409, ("cant-act", act["act_why"]))
    try:
        overview_doc = None if body.get("need") is None and body.get("request") is None else await run_in_threadpool(overview_now)
        what = acting.what(body, shift_doc, overview_doc)
    except acting.Refused as e:
        return error(e.status, (e.code, e.words))
    if what["company"] not in act["act_companies"]:
        return error(409, ("cant-act", NO_ACT_URL))
    try:
        token, device = await run_in_threadpool(acting.access_token, rec["id"], request.app.state.flows.ask)
        aid = await run_in_threadpool(acting.queue, what, rec["id"], token, device)
    except acting.Trouble as e:
        return error(502 if e.code == "unreachable" else 409, ("sign-in-again" if e.code == "signed-out" else e.code, e.words))
    except OSError:
        return error(503, ("no-acts", "The board can't hand it to the lab's follower: /run/bromigos-board-acts isn't there."))
    finally:
        token = None                        # (only the queued file holds it now, sealed)
    return JSONResponse({"schema": SCHEMA, "status": "queued", "id": aid,
                         "words": {"direction": "Sending to VECTOR…", "decide": "Sending your choice…"}.get(
                             what["kind"]) or f"Sending your answer to {what['request']}…"},
                        status_code=202)


async def post_shift_connect(request):
    """A founder's Connect (acting.connect_what), handed to the follower like a choice: 202
    {status: queued, id}; GET /api/shift/act/<id> answers Google's consent address once the
    lab's receiver started the sign-in."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    if not is_owner(rec):
        return error(403, OWNER_ONLY)
    body, bad = await json_body(request)
    if bad:
        return bad
    touch_wanted()
    shift_doc = await run_in_threadpool(shift_now)
    act = await run_in_threadpool(act_doc, rec, shift_doc)
    if not act["can_act"]:
        return error(409, ("cant-act", act["act_why"]))
    try:
        what = acting.connect_what(body)
    except acting.Refused as e:
        return error(e.status, (e.code, e.words))
    if what["company"] not in act["act_companies"]:
        return error(409, ("cant-act", NO_ACT_URL))
    try:
        token, device = await run_in_threadpool(acting.access_token, rec["id"], request.app.state.flows.ask)
        aid = await run_in_threadpool(acting.queue, what, rec["id"], token, device)
    except acting.Trouble as e:
        return error(502 if e.code == "unreachable" else 409, ("sign-in-again" if e.code == "signed-out" else e.code, e.words))
    except OSError:
        return error(503, ("no-acts", "The board can't hand it to the lab's follower: /run/bromigos-board-acts isn't there."))
    finally:
        token = None
    return JSONResponse({"schema": SCHEMA, "status": "queued", "id": aid, "words": "Asking the lab to start Google's sign-in…"},
                        status_code=202)


GOOGLE_CONSENT = re.compile(r"https://accounts\.google\.com/o/oauth2/v2/auth\?[!-~]{1,4000}\Z")


def act_receipt(aid, sid):
    """The follower's receipt for action `aid`, if this session asked for it; None while there is none."""
    try:
        L = _labjobs()
        doc = L.act_receipt(lab_where(), aid, media_owners()) if hasattr(L, "act_receipt") else None
    except Exception:
        doc = None
    return doc if isinstance(doc, dict) and doc.get("session") == sid else None


async def get_shift_act(request):
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not is_owner(rec):
        return error(403, OWNER_ONLY)
    aid = request.path_params["aid"]
    if not acting.ACT_ID.match(aid):
        return error(404, ("no-act", "There's no such action."))
    touch_wanted()
    got = await run_in_threadpool(act_receipt, aid, rec["id"])
    if got is None:
        return JSONResponse({"schema": SCHEMA, "id": aid, "status": "queued",
                             "waiting": await run_in_threadpool(acting.waiting, aid), "words": "Sending…"})
    status = got.get("status") if got.get("status") in ("sent", "failed") else "failed"
    doc = {"schema": SCHEMA, "id": aid, "status": status, "waiting": False,
           "words": acting.clean(got.get("words"), 300) or ("Sent." if status == "sent" else "It wasn't sent.")}
    if isinstance(got.get("auth_url"), str) and GOOGLE_CONSENT.match(got["auth_url"]):
        doc["auth_url"] = got["auth_url"]          # a Connect's: Google's page, and nothing else
    return JSONResponse(doc)


def overview_now():
    """Every company at once, from the lab follower's overview.json (bromigos_labjobs.
    overview_document). Where this server's bromigos-core is older than the board, an empty one
    that says so; the page then shows each company's room."""
    try:
        L = _labjobs()
        if hasattr(L, "overview_document"):
            return L.overview_document(lab_where())
        why = "This server's bromigos-core is older than its Lab board: update it to see every company at once."
    except Exception as e:
        why = f"The Command Center couldn't be read ({type(e).__name__})."
    return {"schema": SCHEMA, "configured": False, "available": False, "companies": [], "errors": {"board": why}}


def mail_for(doc, rec):
    """The mailboxes are the owners' (the engine's docs/sessions.md, "The mailbox"): the lab's owner
    gets each company's mail as the follower read it; a member gets {"state": "owners"} and none of
    it. A board whose stores have no mail route has no `mail` at all."""
    if not isinstance(doc, dict) or "mail" not in doc or is_owner(rec):
        return doc
    return dict(doc, mail={"state": "owners", "companies": []})


async def get_overview(request):
    """The Command Center for the big screen, every company at once: {"schema", "configured",
    "available", "companies", "needs_you", "now", "upcoming", "done", "calendar", "schedules",
    "crew", "sources", "generated_at", "read_at", "errors", "following", "can_act", "act_why",
    "act_companies"}. Read-only: a card's choice is sent through POST /api/shift/act. The signed-in account's own due tickets are
    `yours` (the store marks each member's with `for`; the rest fold back into the day's line). Every text was
    cleaned where it was read (bromigos_homelab.overview); it is text all the same, never markup."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    touch_wanted()
    doc = await run_in_threadpool(overview_now)
    # The person signed in (their Bromigos account, verified at the device sign-in): their own
    # tickets apart and red, everyone else's in the day's fold (bromigos_homelab.overview.for_viewer).
    doc = _overview().for_viewer(doc, (rec.get("account") or {}).get("sub") if rec.get("via") == "account" else None)
    doc = mail_for(doc, rec)
    state, _ = await run_in_threadpool(lab_state)
    act = await run_in_threadpool(act_doc, rec, await run_in_threadpool(shift_now))
    return JSONResponse(dict(doc, following=state is not None, **act))


def health_now():
    """Whether the follower reads each company's session store (bromigos_labjobs.store_health),
    without the reasons' words: what a health check or a scraper may know without a sign-in."""
    try:
        L = _labjobs()
        rows = L.store_health(lab_where()) if hasattr(L, "store_health") else []
    except Exception:
        rows = []
    return [{**{k: r.get(k) for k in ("company", "state", "ever_read", "last_ok_at", "checked_at", "down_since")}, "failing": bool(r.get("failing"))} for r in rows]


def acting_now():
    """Whether the board could act for a signed-in owner, for /api/health and /api/metrics: {"key":
    ok | missing | bad, "lib": python-cryptography is there, "companies": those whose store it may
    send to (act_url), "follower_key": the follower has its copy of the key (None: it hasn't said
    since it last ran), "ready"}. Words and flags only: never a byte of the key, a token or a seal."""
    try:
        companies = [c["tenant"] for c in shift_now().get("companies") or [] if isinstance(c, dict) and c.get("acts")
                     and isinstance(c.get("tenant"), str)]
    except Exception:
        companies = []
    follower = True if os.path.lexists(paths.at(acting.FOLLOWER_KEY_COPY)) else None
    if follower is None:
        try:
            L = _labjobs()
            follower = L.follower_act_key(lab_where(), media_owners()) if hasattr(L, "follower_act_key") else None
        except Exception:
            follower = None
    key, lib = acting.key_word(), acting.lib_ok()
    return {"key": key, "lib": lib, "companies": companies, "follower_key": follower,
            "ready": key == "ok" and lib and follower is True}


def act_counts():
    try:
        L = _labjobs()
        return L.act_counts(lab_where(), media_owners()) if hasattr(L, "act_counts") else {}
    except Exception:
        return {}


async def get_health(request):
    """GET /api/health, no sign-in (the board answers only the lab's private network): whether
    the board reads each company's session store, {"schema", "stores": [{"company", "state":
    ok | down | absent | never, "ever_read", "last_ok_at", "checked_at", "failing"}], "acting"}.
    Never a reason's words, an address or anything a store said. `acting` (acting_now): whether
    the board could act for a signed-in owner, checkable without signing in."""
    rows = await run_in_threadpool(health_now)
    return JSONResponse({"schema": SCHEMA, "stores": rows, "acting": await run_in_threadpool(acting_now)})


async def get_metrics(request):
    """GET /api/metrics, no sign-in: the same as Prometheus text, for the lab's scraper and the
    shift doctor's check "the board can't read the store":
        bromigos_board_store_read_ok{company}             1 when the last read worked
        bromigos_board_store_ever_read{company}           0 until the first read
        bromigos_board_store_last_read_seconds{company}   when it last read (Unix seconds)
        bromigos_board_store_down{company}                1 when its last try failed (down or absent)
        bromigos_board_last_look_seconds                  when a signed-in browser last asked for it (Unix seconds)
        bromigos_board_act_ready{company}                 1 when a signed-in owner's choice could be sent there
        bromigos_board_acts_total{result}                 the owners' choices the follower took: sent,
                                                          refused (the store said no), failed (never sent)
    The follower runs while a signed-in browser looks, and while a store doesn't answer: an old last
    read with nobody looking is an idle board, `down` is what says a try failed (also for a store it
    never could read), and an old last read while somebody looks is a follower that isn't reading."""
    rows = await run_in_threadpool(health_now)
    lines = ["# HELP bromigos_board_store_read_ok Whether the Lab board's last read of the company's session store worked.",
             "# TYPE bromigos_board_store_read_ok gauge",
             "# HELP bromigos_board_store_ever_read Whether the Lab board has ever read the company's session store.",
             "# TYPE bromigos_board_store_ever_read gauge",
             "# HELP bromigos_board_store_last_read_seconds When the Lab board last read the company's session store.",
             "# TYPE bromigos_board_store_last_read_seconds gauge",
             "# HELP bromigos_board_store_down Whether the Lab board's last try to read the company's session store failed.",
             "# TYPE bromigos_board_store_down gauge",
             "# HELP bromigos_board_last_look_seconds When a signed-in browser last asked the Lab board for its pages.",
             "# TYPE bromigos_board_last_look_seconds gauge",
             "# HELP bromigos_board_act_ready Whether the Lab board could send a signed-in owner's choice to the company's store.",
             "# TYPE bromigos_board_act_ready gauge",
             "# HELP bromigos_board_acts_total The owners' choices the lab follower took since the machine started, by result.",
             "# TYPE bromigos_board_acts_total counter"]
    for r in rows:
        name = str(r.get("company") or "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
            continue
        label = f'{{company="{name}"}}'
        lines.append(f"bromigos_board_store_read_ok{label} {1 if r.get('state') == 'ok' else 0}")
        lines.append(f"bromigos_board_store_ever_read{label} {1 if r.get('ever_read') else 0}")
        lines.append(f"bromigos_board_store_down{label} {1 if r.get('failing') else 0}")
        if isinstance(r.get("last_ok_at"), int):
            lines.append(f"bromigos_board_store_last_read_seconds{label} {r['last_ok_at'] // 1000}")
    with contextlib.suppress(OSError):
        lines.append(f"bromigos_board_last_look_seconds {int(os.stat(paths.at(paths.WANTED)).st_mtime)}")
    act = await run_in_threadpool(acting_now)
    for name in dict.fromkeys([r.get("company") for r in rows] + act["companies"]):
        if isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
            lines.append(f'bromigos_board_act_ready{{company="{name}"}} {1 if act["ready"] and name in act["companies"] else 0}')
    counts = await run_in_threadpool(act_counts)
    for result in ("sent", "refused", "failed"):
        lines.append(f'bromigos_board_acts_total{{result="{result}"}} {int(counts.get(result) or 0)}')
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


async def get_lab_media(request):
    """One file of the lab follower's media folder, by the name the follower gave it (pv-, th-,
    of-, fm- and 16 hex digits, and its type): any other name is 404, as is a link."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    name = request.path_params["name"]
    _, folder = await run_in_threadpool(lab_state)
    L = _labjobs()
    # the file is opened once, without following a link, and must be a regular file of the
    # follower's own user; what is sent is read from that descriptor, never opened again by name
    fd, st = L.open_media(folder or paths.at(L.SYSTEM_MEDIA), name, media_owners())
    if fd is None:
        return error(404, ("no-media", "The lab keeps no such picture: it may have made room for newer ones."))
    kind = L.MEDIA_TYPES[name.rsplit(".", 1)[1]]

    def chunks():
        try:
            left = st.st_size
            while left > 0:
                b = os.read(fd, min(left, 256 * 1024))
                if not b:
                    break
                left -= len(b)
                yield b
        finally:
            os.close(fd)
    return StreamingResponse(iterate_in_threadpool(chunks()), media_type=kind,
                             headers=dict(MEDIA_HEADERS, **{"Content-Length": str(st.st_size)}))


def media_owners():
    """Whose media files the API serves: the lab follower's user's (bromigos-labjobs). None in a
    stand-in root (the tests' own files)."""
    if paths.stand_in():
        return None
    uid = _labjobs().owner_uid()
    return {uid} if uid is not None else set()


async def post_actions(request):
    """A fixed verb on a catalogue app (actions.py). The API only writes the request down, in its
    own folder: root's helper finds it there, checks it again, starts the job and leaves its
    answer in root's folder, which the API reads back."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    if not is_owner(rec):
        return error(403, OWNER_ONLY)
    doc, bad = await json_body(request)
    if bad:
        return bad
    st = request.app.state
    src = source_of(request)
    deleting = bool(doc.get("delete_data"))

    async def ask_and_wait():
        rid = await run_in_threadpool(actions.ask, doc.get("verb"), doc.get("app"), rec, None,
                                      doc.get("delete_data", False), doc.get("code"))
        if st.after_ask:
            await run_in_threadpool(st.after_ask, rid)      # (the tests' stand-in for the helper's unit)
        return rid, await run_in_threadpool(actions.wait, rid, st.action_wait_s)
    try:
        if deleting:                            # its code is a try, as at sign-in
            got, refused = await try_code(st, src, ask_and_wait, lambda r: bool(r[1]) and r[1].get("code") == "needs-code")
            if refused:
                return refused
            rid, out = got
        else:
            rid, out = await ask_and_wait()
    except actions.Refused as e:
        return error(400, (e.code, e.words))
    except OSError:
        return error(503, ("no-actions", "Actions aren't set up on this server."))
    if out is None:
        return JSONResponse({"schema": SCHEMA, "ok": True, "job": None, "request": rid,
                             "words": "Asked. It shows in Activity when it starts."}, status_code=202)
    if not out.get("ok"):
        code = out.get("code") if out.get("code") in actions.REFUSALS else "bad-request"
        return error(403, (code, actions.REFUSALS[code]))
    return JSONResponse({"schema": SCHEMA, "ok": True, "job": out.get("job"), "request": rid, "words": out.get("words")},
                        status_code=202)


# a job's action that was refused: the job isn't there (404), or isn't in a state for it (409)
JOB_STATUS = {"no-job": 404, "unknown-verb": 404, "ended": 409, "not-asking": 409, "bad-choice": 409, "not-safe": 409,
              "cant-retry": 409, "not-taken": 409}


async def post_job_action(request):
    """A job's own action: answer its question, stop it, or start it again (actions.py). Like an
    app's, the API only writes the request down; root's helper looks the job up among root's own
    records, checks that its state allows the action, and passes it to `bromigos activity`."""
    rec = session_of(request)
    if not rec:
        return error(401, SIGNED_OUT_())
    if not csrf_ok(request):
        return error(403, CSRF)
    if not is_owner(rec):
        return error(403, OWNER_ONLY)
    doc, bad = await json_body(request)
    if bad:
        return bad
    st = request.app.state
    src = source_of(request)
    job, verb = request.path_params["job"], request.path_params["verb"]

    async def ask_and_wait():
        rid = await run_in_threadpool(actions.ask_job, verb, job, rec, None, doc.get("question"), doc.get("choice"),
                                      doc.get("code"))
        if st.after_ask:
            await run_in_threadpool(st.after_ask, rid)      # (the tests' stand-in for the helper's unit)
        return rid, await run_in_threadpool(actions.wait, rid, st.action_wait_s)
    try:
        if doc.get("code") is not None:         # its code is a try, as at sign-in
            got, refused = await try_code(st, src, ask_and_wait,
                                          lambda r: bool(r[1]) and r[1].get("code") == "danger-needs-code")
            if refused:
                return refused
            rid, out = got
        else:
            rid, out = await ask_and_wait()
    except actions.Refused as e:
        return error(JOB_STATUS.get(e.code, 400), (e.code, e.words))
    except OSError:
        return error(503, ("no-actions", "Actions aren't set up on this server."))
    if out is None:
        return JSONResponse({"schema": SCHEMA, "ok": True, "job": None if verb == "retry" else job, "request": rid,
                             "words": "Asked. The job's card shows what became of it."}, status_code=202)
    if not out.get("ok"):
        code = out.get("code") if out.get("code") in actions.REFUSALS else "bad-request"
        return error(JOB_STATUS.get(code, 403), (code, actions.REFUSALS[code]))
    return JSONResponse({"schema": SCHEMA, "ok": True, "job": out.get("job"), "request": rid, "words": out.get("words")},
                        status_code=202)


# ---------------------------------------------------------------- a Bromigos account
ACCOUNT_STATUS = {"account-off": 404, "too-many": 429, "busy": 503, "unreachable": 502, "refused": 502}


async def post_account(request):
    """Start signing in with a Bromigos account: the account system's user code, its page and
    the page with the code filled in (the door draws that as a QR code)."""
    if not csrf_ok(request):
        return error(403, CSRF)
    _, bad = await json_body(request)
    if bad:
        return bad
    settings = (read_snapshot() or {}).get("settings")
    try:
        got = await run_in_threadpool(request.app.state.flows.start, settings, auth.source_key(source_of(request)))
    except account.Trouble as e:
        return error(ACCOUNT_STATUS.get(e.code, 502), (e.code, e.words))
    return JSONResponse({"schema": SCHEMA, **got})


async def post_account_poll(request):
    """Whether the code was approved. When it was, and the account is one of root's [board]
    members, this browser is signed in as that account, with its role."""
    if not csrf_ok(request):
        return error(403, CSRF)
    doc, bad = await json_body(request)
    if bad:
        return bad
    got = await run_in_threadpool(request.app.state.flows.poll, doc.get("flow"))
    state = got[0]
    if state == "pending":
        return JSONResponse({"schema": SCHEMA, "state": "pending", "wait_s": got[1],
                             "words": ("The Bromigos account system isn't answering; the board keeps asking."
                                       if got[2] == "unreachable" else "Waiting for you to approve the code.")})
    if state == "denied":
        return error(403, ("denied", "The sign-in was declined on your account. Start again to try once more."))
    if state == "expired":
        return error(410, ("expired", "The code ran out before it was approved. Start again for a new one."))
    if state == "gone":
        return error(404, ("no-flow", "This board isn't waiting for that sign-in any more. Start again."))
    if state == "refused":
        return error(502, ("refused", "The Bromigos account system didn't say who approved. Start again, or use a one-time code."))
    who = got[1]
    snap = read_snapshot() or {}
    role = paths.role_of(snap.get("settings"), who["sub"])
    if role is None:
        name = who["callsign"] or who["name"]
        return error(403, ("not-shared", f"{NOT_SHARED}{f' ({name})' if name else ''}. Ask the lab's owner to add it, "
                                         "or sign in with a one-time code."))
    # an owner's tokens are kept, sealed, for acting from the board (acting.py); a member's are
    # dropped here: a member never acts
    tokens = got[2] if len(got) > 2 and isinstance(got[2], dict) else {}
    seal = acting.sealer(tokens, tokens.get("token_endpoint"), tokens.get("client_id"), paths.now_ms()) if role == "owner" else None
    tokens = None
    value, rec = await run_in_threadpool(lambda: auth.new_session(request.headers.get("user-agent", ""), via="account",
                                                                  role=role, account=who, act=seal))
    r = JSONResponse({**session_doc(rec), "state": "approved"})
    set_session_cookie(r, value)
    return r


async def delete_account(request):
    if not csrf_ok(request):
        return error(403, CSRF)
    doc, bad = await json_body(request)
    if bad:
        return bad
    request.app.state.flows.cancel(doc.get("flow"))
    return JSONResponse({"schema": SCHEMA, "state": "cancelled"})


ROUTES = [
    Route("/api/door", get_door, methods=["GET"]),
    Route("/api/local", get_local, methods=["GET"]),
    Route("/api/health", get_health, methods=["GET"]),
    Route("/api/metrics", get_metrics, methods=["GET"]),
    Route("/api/session", get_session, methods=["GET"]),
    Route("/api/session", post_session, methods=["POST"]),
    Route("/api/session", delete_session, methods=["DELETE"]),
    Route("/api/session/account", post_account, methods=["POST"]),
    Route("/api/session/account/poll", post_account_poll, methods=["POST"]),
    Route("/api/session/account", delete_account, methods=["DELETE"]),
    Route("/api/session/{sid}", delete_session_id, methods=["DELETE"]),
    Route("/api/board", get_board, methods=["GET"]),
    Route("/api/activity", get_activity, methods=["GET"]),
    Route("/api/lab", get_lab, methods=["GET"]),
    Route("/api/fleet", get_fleet, methods=["GET"]),
    Route("/api/shift", get_shift, methods=["GET"]),
    Route("/api/shift/act", post_shift_act, methods=["POST"]),
    Route("/api/shift/connect", post_shift_connect, methods=["POST"]),
    Route("/api/shift/act/{aid}", get_shift_act, methods=["GET"]),
    Route("/api/overview", get_overview, methods=["GET"]),
    Route("/api/lab/media/{name}", get_lab_media, methods=["GET"]),
    Route("/api/actions", post_actions, methods=["POST"]),
    Route("/api/activity/{job}/{verb}", post_job_action, methods=["POST"]),
]


def make_app(tries=None, poll=1.0, stream_s=None, sleep=asyncio.sleep, after_ask=None,
             action_wait_s=actions.RESULT_WAIT_S, flows=None):
    """The app. `stream_s` ends an activity stream after that many seconds (tests); None: never.
    `sleep` is how a wrong code's answer waits (tests: a stand-in). `after_ask` is called with a
    request's id once it's written (tests: a stand-in for root's helper; on a server systemd's
    path unit starts the helper, and the API calls nothing). `flows`: the Bromigos account sign-ins
    (account.Flows; tests: one with a stand-in account system)."""
    app = Starlette(routes=list(ROUTES))
    app.state.after_ask = after_ask
    app.state.action_wait_s = action_wait_s
    app.state.tries = tries or auth.Tries()
    app.state.gate = asyncio.Lock()             # one code checked at a time (try_code)
    app.state.sleep = sleep
    app.state.door_asked = None
    app.state.poll = poll
    app.state.stream_s = stream_s
    app.state.flows = flows or account.Flows()
    return LocalOnly(app)
