"""The shift's notices on this desktop (`bromigos shift notices`, the user service
bromigos-shift-notices.service; docs/shift.md, "Notices").

The session store decides what's worth telling you: a ghost's request, a result you asked for,
a failure, the digest. Each comes with a collapse key (one per session or request), an action
(show, update or retract), how to deliver it (a banner, an in-app card, or held for quiet
hours) and a "because" line. This follower long-polls `GET /v1/me/notices` and puts them on
the desktop through the notification daemon:

- One banner per collapse key. notify-send's replace id is the key's: an update replaces the
  banner in place, and a retract withdraws it (CloseNotification).
- A `card` is for a surface you're using right now, so it makes no banner; the bar's count
  is told to read again.
- A `held` notice waits until its hold ends, and shows then unless it was retracted.
- While the screen is locked a banner says only "A shift needs you". The because line takes
  its place once you unlock.
- Your presence: while this session isn't idle and isn't locked (logind's IdleHint and
  LockedHint), it tells the store you're at the desktop every minute, so your phone holds
  back what you'll see here.

A banner wears the Ghost UI (docs/DRIFTGLASS.md, "Shape and type"; dunstrc's [bromigos_shift]
rules): the ghost's face as a round icon (a public ghost's, bromigos_ghostui.face_path), its
question as the title (the request's own words, read from the store), the because line under
it, and "Shift · company · ghost" above. A question that needs you is amber, not the critical
red. Clicking a banner (dunst's left click: its default action, then close) opens its route
in the shift window. Nothing here answers anything.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_shiftdesk as D  # noqa: E402

try:
    import bromigos_ghostui as G
except Exception:                     # the faces are a nicety: a banner without one still says it
    G = None

S = D.S
WAIT = 25                         # seconds the store holds a read open
PRESENCE_EVERY = 60               # the store's presence lasts 2 minutes
ALIVE = "bromigos-shift-notices.alive"
SUMMARY = {"request": "Your shift needs you", "asked_result": "What you asked for", "failure": "A shift failed",
           "digest": "The shift's digest"}
URGENCY = {"request": "critical", "failure": "normal", "asked_result": "normal", "digest": "low"}


def state_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "bromigos", "shift-notices.json")


def alive_path():
    run = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(run, ALIVE) if run else None


def running(max_age=120):
    """True when a follower wrote its heartbeat lately (the bar starts one when it hasn't)."""
    p = alive_path()
    try:
        return bool(p) and time.time() - os.stat(p).st_mtime < max_age
    except OSError:
        return False


def start_if_needed():
    """Start the user service when a store is set up and no follower is alive: the bar item
    calls this, so notices begin once Settings has an address, with no login needed."""
    if running() or S is None or not D.store_config().get("url") or not shutil.which("systemctl"):
        return False
    D.spawn(["systemctl", "--user", "start", "--no-block", "bromigos-shift-notices.service"])
    return True


def _iso(v):
    if not isinstance(v, str):
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class NotifySend:
    """The notification daemon through notify-send (show, replace) and its D-Bus
    CloseNotification (withdraw). A banner with a route waits for a click and opens it."""

    def __init__(self, opener=None):
        self.opener = opener or D.open_route
        self.procs = {}           # collapse key -> the notify-send waiting on that banner

    def show(self, key, summary, body, urgency, replace_id=None, route=None, app="Shift", icon=None):
        argv = ["notify-send", f"--app-name={app}", f"--icon={icon or 'bromigos-shift'}", f"--urgency={urgency}",
                "--print-id", f"--hint=string:x-bromigos-collapse:{key}", "--hint=string:category:im"]
        if replace_id:
            argv.append(f"--replace-id={int(replace_id)}")
        if route:
            argv += ["--action=default=Open", "--wait"]
        argv += ["--", summary, body]
        old = self.procs.pop(key, None)
        if old is not None and old.poll() is None:
            old.terminate()           # the banner it waited on is being replaced
        try:
            p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                 start_new_session=True)
        except OSError:
            return None
        line = p.stdout.readline().strip()
        nid = int(line) if line.isdigit() else None
        if route:
            self.procs[key] = p
            threading.Thread(target=self._wait, args=(p, route), daemon=True).start()
        else:
            p.wait(timeout=10)
        return nid

    def _wait(self, p, route):
        for line in p.stdout:
            if line.strip() == "default":
                self.opener(route=route)
        p.wait()

    def close(self, key, nid):
        old = self.procs.pop(key, None)
        if old is not None and old.poll() is None:
            old.terminate()
        if not nid:
            return
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                        "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.CloseNotification",
                        str(int(nid))], capture_output=True, timeout=10)


class Logind:
    """This session's idle and lock state, from logind (IdleHint, LockedHint)."""

    def __init__(self, session=None):
        self.session = session or os.environ.get("XDG_SESSION_ID") or "auto"

    def hints(self):
        try:
            out = subprocess.run(["loginctl", "show-session", self.session, "-p", "IdleHint", "-p", "LockedHint"],
                                 capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return {"idle": False, "locked": False}
        got = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        return {"idle": got.get("IdleHint") == "yes", "locked": got.get("LockedHint") == "yes"}


class Follower:
    """Notices in, banners out. `src` is a bromigos_homelab.shift Source; `notifier` shows and
    closes banners; `session` says idle and locked. State (the cursor, each key's banner id,
    what's held, what showed locked) is kept in `path`, so a restart neither repeats nor loses."""

    def __init__(self, src, notifier=None, session=None, path=None, clock=time.time, bar=None):
        self.src = src
        self.notifier = notifier or NotifySend()
        self.session = session or Logind()
        self.path = path or state_path()
        self.clock = clock
        self.bar = bar or (lambda: D.spawn(["pkill", "-RTMIN+11", "waybar"]))
        self.last_presence = 0.0
        self.state = {"after": None, "ids": {}, "held": {}, "locked": {}}
        try:
            with open(self.path, encoding="utf-8") as f:
                got = json.load(f)
            if isinstance(got, dict):
                self.state.update({k: got[k] for k in self.state if k in got})
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ------------------------------------------------------------------ one notice
    def handle(self, n, hints=None):
        key = S.clean(n.get("collapse_key"), 200)
        if not key:
            return
        action = n.get("action")
        if action == "retract":
            self.state["held"].pop(key, None)
            self.state["locked"].pop(key, None)
            nid = self.state["ids"].pop(key, None)
            self.notifier.close(key, nid)
            self.bar()
            return
        if n.get("deliver") == "card":            # you're on another surface now: no banner, the bar reads again
            self.state["held"].pop(key, None)
            self.bar()
            return
        if n.get("deliver") == "held":
            self.state["held"][key] = {"notice": n, "until": _iso(n.get("hold_until"))}
            return
        self.state["held"].pop(key, None)
        self._banner(key, n, hints or self.session.hints())

    def about(self, n, route):
        """What a banner can say beyond the store's because line: {"question", "title",
        "ghost", "tenant"}, from the request the route names (its question and who asked) and
        the bar's snapshot (the session's title and ghost). Never raises; a store that can't
        say leaves the fixed words."""
        out = {"question": "", "title": "", "ghost": None, "tenant": S.clean(n.get("tenant"), 63)}
        if not route:
            return out
        try:
            tenant, ref, _seq = S.parse_route(route)
        except Exception:
            return out
        out["tenant"] = out["tenant"] or tenant
        short = S.request_of_route(route)
        if short and hasattr(self.src, "request"):
            try:
                rec = self.src.request(tenant, short)
                out["question"] = S.clean(rec.get("question"), 120)
                who = rec.get("requester") or {}
                if who.get("kind") == "ghost":
                    out["ghost"] = who.get("id")
            except Exception:
                pass
        snap = D.read_cache() or {}
        row = next((r for r in snap.get("rows") or [] if r.get("id") == ref or r.get("short") == ref), None)
        if row:
            out["title"] = S.clean(row.get("title"), 120)
            out["ghost"] = out["ghost"] or row.get("ghost") or None
        return out

    def _banner(self, key, n, hints):
        prio = n.get("priority") if n.get("priority") in SUMMARY else "asked_result"
        route = n.get("open") if isinstance(n.get("open"), str) and n["open"].startswith("/c/") else None
        app, icon = "Shift", None
        if hints.get("locked"):                   # the lock screen says this and nothing else: no face, no title
            summary, body = S.clean(n.get("lock_text"), 60) or "A shift needs you", ""
            self.state["locked"][key] = n
        else:
            a = self.about(n, route)
            f = G.known(a["ghost"]) if G and a["ghost"] else {"known": False, "callsign": None}
            name = f["callsign"] or ""
            # a request with no question to show: the ghost by its name ("Builder · Max needs you"), never "a ghost"
            asks = f"{name} needs you" if prio == "request" and name else ""
            summary = a["question"] or (a["title"] if prio != "request" else "") or asks or SUMMARY[prio]
            body = S.clean(n.get("because"), 160)
            app = " · ".join(x for x in ("Shift", a["tenant"], name) if x)
            icon = G.face_path(a["ghost"], 96) if G and f.get("known") else None
            self.state["locked"].pop(key, None)
        nid = self.notifier.show(key, summary, body, URGENCY[prio], self.state["ids"].get(key), route, app=app,
                                 icon=icon)
        if nid:
            self.state["ids"][key] = nid
        self.bar()

    # ------------------------------------------------------------------ the clock
    def tick(self, hints=None):
        """What the time and the session's state change: held notices whose hold ended, the
        because line once the screen is unlocked, and presence while you're here."""
        hints = hints or self.session.hints()
        now = self.clock()
        for key, h in list(self.state["held"].items()):
            if h.get("until") is not None and h["until"] <= now:    # no end given: the store's update says
                del self.state["held"][key]
                self._banner(key, dict(h["notice"], deliver="banner"), hints)
        if not hints.get("locked"):
            for key, n in list(self.state["locked"].items()):
                self._banner(key, n, hints)
        if not hints.get("idle") and not hints.get("locked") and now - self.last_presence >= PRESENCE_EVERY:
            try:
                self.src.presence("desktop", True)
                self.last_presence = now
            except Exception:
                pass
        p = alive_path()
        if p:
            try:
                with open(p, "w") as f:
                    f.write(str(int(now)))
            except OSError:
                pass

    def once(self, wait=WAIT):
        """One read: every notice after the cursor, handled in order. The first read of a new
        follower starts at the newest notice (nothing from before it was running is shown)."""
        hints = self.session.hints()
        if self.state["after"] is None:
            after = 0
            while True:
                rows, nxt = self.src.notices(after)
                if not rows or nxt <= after:
                    break
                after = nxt
            self.state["after"] = after
            self.save()
            self.tick(hints)
            return 0
        rows, nxt = self.src.notices(self.state["after"], wait=wait)
        for n in rows:
            seq = n.get("notice_seq")
            if isinstance(seq, int) and seq <= self.state["after"]:
                continue
            self.handle(n, hints)
        self.state["after"] = max(self.state["after"], nxt)
        self.tick(hints)
        self.save()
        return len(rows)

    def run(self):
        failures = 0
        while True:
            try:
                self.once()
                failures = 0
            except Exception as e:                # the store away, a sign-in to renew: wait and try again
                failures += 1
                print(f"bromigos shift notices: {e}", file=sys.stderr, flush=True)
                self.tick()
                time.sleep(min(300, 5 * 2 ** min(failures, 6)))


def main(argv):
    if S is None:
        print("The shift's notices need bromigos-lab, the session store's reader.", file=sys.stderr)
        return 3
    try:
        src = S.source()
    except S.ShiftError as e:
        print(f"bromigos shift notices: {e}", file=sys.stderr)
        return 4
    f = Follower(src)
    if "--once" in argv:
        return 0 if f.once(wait=0) is not None else 4
    f.run()
    return 0
