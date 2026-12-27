"""The shift: what a company's ghosts are doing, read from the session store (docs/shift.md).

A *ghost* is one worker on one piece of work; a *session* is the lasting record of that work
across runs and devices; the *shift* is a company's ghosts and their sessions. Every bromigOS
surface that shows the shift (the console's SHIFT tab, the bar, the desktop window, the Shift
panel, the Swarm and Lab decks, the Lab board) reads it through this module, so they all say the
same thing. It ships with bromigos-lab, so a plain Arch Linux lab console can follow a shift
without the desktop.

Almost read-only. The only writes are a person's own: an answer to a ghost's request (Q-n),
their read place in a session, their presence and their notification settings, each with
their own sign-in (`ghosts:answer`); and since slice 2b a note to a session, the mailbox of a
session registered on this computer (`ghosts:send`), and their own proof editions' preview,
seal and revoke (`ghosts:share`). Every action a session offers points at the place that
owns it (GitHub, BRODEC, a Herdr pane), as the store's `capabilities` say.

    src = source()                       # the store from ~/.config/bromigos/ghosts.toml, or a fixture
    me = src.me()                        # {"sub", "tenants": [{"slug", "role"}]}
    rows = src.sessions("example-co")    # newest change first
    full = src.session("example-co", rows[0]["session_id"])
    page = src.events("example-co", full["session_id"], after=0)
    view = shift_view(rows, seen=Seen().all("example-co"))
    route("example-co", "ses_…", seq=12) # "/c/example-co/s/ses_…/event/12", the one address

The store's read API (port 8092, JSON with "schema": 1):

    GET /v1/me
    GET /v1/t/{tenant}/sessions?lane=&kind=&q=&updated_after=&limit=50&cursor=
    GET /v1/t/{tenant}/sessions/{id}
    GET /v1/t/{tenant}/resolve?ref=GS-n|org/repo#n|plane:PROJ-n|lead:<id>|brodec:<job>
    GET /v1/t/{tenant}/sessions/{id}/events?after=<seq>&limit=200
    GET /v1/t/{tenant}/requests?state=open, GET /v1/t/{tenant}/requests/{Q-n|req_…}
    POST /v1/t/{tenant}/requests/{id}/answer          (ghosts:answer)
    GET /v1/t/{tenant}/inbox, PUT /v1/t/{tenant}/sessions/{id}/seen
    GET /v1/me/notices?after=&wait=, POST /v1/me/presence, GET|PUT /v1/me/notify

Its address comes from your own config (`url = ` in ~/.config/bromigos/ghosts.toml, the file
`bromigos ghosts` reads); bromigOS ships no default. Sign in with `bromigos login`.

Fixtures are for tests and the demo flag only (`BROMIGOS_SHIFT_DEMO=<file>`, or `--demo`):
a surface shows real data or says why it has none, and never makes a number up.

Text in the store (titles, phrases, `say` sentences) is other people's words. clean() puts it on
one line without control characters or escape sequences, and no surface reads it as markup.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

try:                                  # the lab console's own copy (packaging/install-lab.sh)
    from . import ghostwords as W
except ImportError:                   # a source checkout, or bromigos-core's
    _lib = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "lib"))
    if os.path.exists(os.path.join(_lib, "bromigos_ghostwords.py")):     # a source checkout reads its own cast first
        if _lib in sys.path:
            sys.path.remove(_lib)
        sys.path.insert(0, _lib)
    elif os.path.exists("/usr/lib/bromigos/lib/bromigos_ghostwords.py") and "/usr/lib/bromigos/lib" not in sys.path:
        sys.path.append("/usr/lib/bromigos/lib")
    import bromigos_ghostwords as W

SCHEMA = 1
CONFIG = "~/.config/bromigos/ghosts.toml"
DEMO_ENV = "BROMIGOS_SHIFT_DEMO"
TIMEOUT = 8
MAX_BYTES = 4 * 1024 * 1024

# the lanes, in the order a screen shows them: who moves next first
LANES = (("needs_you", "Needs you"), ("working", "Working"), ("waiting", "Waiting"), ("finished", "Finished"))
LANE_TITLE = dict(LANES)
# the store keeps the feed's own lane words in snapshot.lane; these map them onto the four lanes.
# `lead` ("With VECTOR") stopped for a person but isn't yours to decide: it waits on VECTOR.
_LANE_OF = {"needs_you": "needs_you", "needs you": "needs_you", "proposed": "needs_you", "working": "working",
            "waiting": "waiting", "queued": "waiting", "lead": "waiting", "done": "finished", "finished": "finished",
            "merged": "finished", "closed": "finished"}
# The words for what a person does with a message to a session, on every surface (the manual's
# steering.md, "The words"): one word per action, and no other word for these. Interject is not one:
# ghosts have no background waits to speak into. The store takes note, ask and steer today
# (an ask is a note that asks for a reply), so no surface offers Interrupt yet.
MESSAGE_WORDS = (
    ("note", "Note", "information for the session, read between its turns, never an instruction"),
    ("steer", "Steer", "a note with standing: the ghost says what it changes, or why it can't"),
    ("queue", "Queue", "it waits for the end of the session's turn, then reaches it"),
    ("interrupt", "Interrupt", "it cuts the session's turn short and reaches it now"),
    ("stop", "Stop", "the session's run ends now"))
MESSAGE_WORD = {k: w for k, w, _ in MESSAGE_WORDS}
# capabilities, in the order a session pane lists them, with a short label and an icon name
CAPS = (("events", "Events", "list"), ("transcript", "Transcript", "comms"), ("diff", "Diff", "diff"),
        ("receipt", "Receipt", "check"), ("terminal", "Terminal", "term"), ("screen", "Screen", "screen"),
        ("control", "Queue, steer, stop", "steer"), ("message", MESSAGE_WORD["note"], "note"))
# an older writer's name for a capability, read when the store's own name is absent
CAP_FALLBACK = {"control": "steer"}
# who moves next (the store's closed set, snapshot.next_actor), as a screen says it
NEXT_WORDS = {"owner": "you", "ghost": "the ghost", "reviewer": "a reviewer", "planner": "the planner",
              "schedule": "the schedule", "quota": "an account's reset", "nobody": ""}
CAP_STATES = ("available", "elsewhere", "unavailable", "not_enabled")
# one glyph per capability state, readable without colour
CAP_GLYPH = {"available": "●", "elsewhere": "↗", "unavailable": "○", "not_enabled": "·"}
LANE_GLYPH = {"needs_you": "●", "working": "◌", "waiting": "○", "finished": "✓"}
# places a session can be attached to, by the `open` address of a capability
PLACES = (("herdr", "Herdr pane", "term"), ("brodec", "BRODEC", "comms"), ("github", "GitHub", "branch"),
          ("plane", "Plane", "list"), ("web", "Browser", "globe"))

# event types the store writes in slice 1: words a screen prints, and an icon name
EVENT_WORDS = {
    "session.opened": ("Opened", "plus"), "ref.added": ("Linked", "link"), "intake.received": ("Asked", "mic"),
    "intake.outcome": ("Intake", "note"), "ticket.filed": ("Ticket filed", "list"),
    "attempt.started": ("Started", "play"), "attempt.cancelled": ("Cancelled", "stop"),
    "attempt.finished": ("Finished", "check"), "state.changed": ("Now", "eye"),
    "review.verdict": ("Review", "shield"), "contract.recorded": ("Checks set", "shield"),
    "decision.recorded": ("Decided", "note"), "receipt.published": ("Receipt", "check"),
    "pr.opened": ("PR opened", "branch"), "pr.merged": ("Merged", "branch"), "pr.closed": ("PR closed", "branch"),
    "correction": ("Corrected", "note"),
}

_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
_BREAK = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
_URL = re.compile(r"https?://[^\s<>\"'`\x00-\x1f\x7f]{1,2000}")
_TENANT = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_SESSION = re.compile(r"ses_[0-9a-z]{26}")
_ROUTE = re.compile(r"/?c/(?P<t>[a-z0-9][a-z0-9-]{0,62})/s/(?P<s>[A-Za-z0-9_.:#/-]{1,120}?)"
                    r"(?:/event/(?P<e>[0-9]{1,12})|/request/(?P<q>req_[0-9a-z]{26}|[Qq]-[0-9]{1,9}))?/?")
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)")


class ShiftError(Exception):
    """A read that didn't work, in words for a person, with the exit code a command uses:
    2 bad input, 3 not allowed, 4 the store can't be reached (or isn't set up)."""

    def __init__(self, words, code=4):
        super().__init__(words)
        self.code = code


class SignInNeeded(ShiftError):
    """The person's own sign-in is missing or expired: a screen says "Sign in again", and
    `bromigos login` is what mends it."""

    signin = True

    def __init__(self, words):
        super().__init__(words, 3)


class NoCommandCenter(ShiftError):
    """The store has no Command Center routes yet (it's older than this bromigOS): a screen
    shows the one-company shift instead."""

    def __init__(self, words="The session store has no Command Center yet, so here is the shift."):
        super().__init__(words, 3)


class NotSetUp(ShiftError):
    """No store address in the config: the shift has no source yet."""

    def __init__(self):
        super().__init__(f"No session store is set up. Add `url = \"https://…\"` to {CONFIG}, then sign in "
                         "with `bromigos login`.", 4)


# ------------------------------------------------------------------ text
def clean(text, limit=200):
    """Text someone else wrote, safe to print: one line, no control character or escape sequence,
    nothing invisible, at most `limit` characters ("…" marks a cut). Never markup."""
    if text is None or isinstance(text, (dict, list, bool)):
        return ""
    text = str(text)[:8 * max(1, int(limit)) + 64]
    text = W.unlegacy(" ".join(_INVISIBLE.sub("", _BREAK.sub(" ", _ESCAPE.sub("", text))).split()))   # old callsigns: the new ghost
    return text if len(text) <= limit else text[:max(1, limit - 1)].rstrip() + "…"


def who_of(v, limit=24):
    """Who did it, to print: a ghost's cast name ("Builder · Max"), also for an old id or callsign a
    record still carries ("fandroid", "LYNX"), else the text as it is (a person's name)."""
    gid = W._cast_id(v) if isinstance(v, str) else None
    return W.ROSTER[gid] if gid else clean(v, limit)


def link(v):
    """A plain http(s) address, or "" for anything else."""
    return v if isinstance(v, str) and _URL.fullmatch(v) else ""


def moment(v):
    """An aware datetime from an ISO 8601 time with a zone, or None."""
    if not isinstance(v, str) or not _TIME.fullmatch(v):
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def ago(then, now=None):
    """'now', '4m', '2h', '3d': how long ago, short, for a row's right edge."""
    if then is None:
        return ""
    now = now or datetime.now(timezone.utc)
    s = max(0, int((now - then).total_seconds()))
    if s < 60:
        return "now"
    if s < 3600:
        return f"{s // 60}m"
    if s < 86400:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


# ------------------------------------------------------------------ routes
def route(tenant, session_id, seq=None, request=None):
    """The one address of a session (or one of its events, or one of its requests), the same
    on every surface."""
    r = f"/c/{tenant}/s/{session_id}"
    if request:
        return r + f"/request/{request}"
    return r + (f"/event/{int(seq)}" if seq else "")


def request_of_route(text):
    """The request a route names (`…/request/Q-41` or `…/request/req_…`), or None."""
    t = (text or "").strip()
    for prefix in ("bromigos-shift://", "bromigos-shift:"):
        if t.startswith(prefix):
            t = t[len(prefix):]
    m = _ROUTE.fullmatch(urllib.parse.unquote(t))
    return (m["q"].upper() if m["q"].lower().startswith("q-") else m["q"]) if m and m["q"] else None


def parse_route(text):
    """(tenant, session ref, seq or None) from a route, a `bromigos-shift:` link, or
    `tenant/session`. Raises ShiftError (code 2) for anything else."""
    t = (text or "").strip()
    for prefix in ("bromigos-shift://", "bromigos-shift:"):
        if t.startswith(prefix):
            t = t[len(prefix):]
    t = urllib.parse.unquote(t)
    m = _ROUTE.fullmatch(t)
    if m:
        return m["t"], m["s"], int(m["e"]) if m["e"] else None
    if "/" in t and not t.startswith("/"):
        tenant, ref = t.split("/", 1)
        if _TENANT.fullmatch(tenant) and ref:
            return tenant, ref, None
    raise ShiftError(f"Not a shift address: {clean(text, 80)!r}. One looks like /c/<company>/s/<session>.", 2)


def link_for(tenant, session_id, seq=None):
    """The desktop link that opens a route: bromigos-shift:/c/…"""
    return "bromigos-shift:" + route(tenant, session_id, seq)


# ------------------------------------------------------------------ config and local state
def _state_dir():
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "bromigos")


def config(path=None):
    """{"url", "company"} from ~/.config/bromigos/ghosts.toml (both may be "")."""
    p = os.path.expanduser(path or os.environ.get("BROMIGOS_GHOSTS_CONFIG") or CONFIG)
    out = {"url": "", "company": ""}
    try:
        import tomllib
        with open(p, "rb") as f:
            data = tomllib.load(f)
    except (OSError, ValueError, ImportError):
        return out
    out["url"] = link(str(data.get("url") or "").rstrip("/"))
    company = str(data.get("company") or "")
    out["company"] = company if _TENANT.fullmatch(company) else ""
    return out


class Seen:
    """What this person has read here: the last event seq seen per session, the last shift
    they opened and whether they've seen the tour. Local to this computer
    ($XDG_STATE_HOME/bromigos/shift.json); it never changes a job's state."""

    def __init__(self, path=None):
        self.path = path or os.path.join(_state_dir(), "shift.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        self.data = d if isinstance(d, dict) else {}

    def all(self, tenant):
        s = self.data.get("seen", {}).get(tenant, {})
        return {k: v for k, v in s.items() if _int(v) is not None} if isinstance(s, dict) else {}

    def mark(self, tenant, session_id, seq):
        if _int(seq) is None:
            return
        seen = self.data.setdefault("seen", {}).setdefault(tenant, {})
        seen[session_id] = max(seq, seen.get(session_id, 0) if _int(seen.get(session_id)) is not None else 0)
        self.save()

    def last(self):
        """(tenant, session_id or None) of the shift this person last opened, or (None, None)."""
        last = self.data.get("last") or {}
        t, s = last.get("tenant"), last.get("session")
        return (t if isinstance(t, str) and _TENANT.fullmatch(t) else None, s if isinstance(s, str) else None)

    def remember(self, tenant, session_id=None):
        self.data["last"] = {"tenant": tenant, "session": session_id}
        self.save()

    @property
    def toured(self):
        return bool(self.data.get("toured"))

    def tour_done(self):
        self.data["toured"] = True
        self.save()

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass


# ------------------------------------------------------------------ sources
class Source:
    """The one small interface every surface reads. A source answers the store's read routes,
    as Python values. `label` says where the answer came from, for a screen's freshness line."""

    label = ""

    def me(self):
        raise NotImplementedError

    def sessions(self, tenant, lane=None, kind=None, q=None, limit=50):
        raise NotImplementedError

    def session(self, tenant, session_id):
        raise NotImplementedError

    def events(self, tenant, session_id, after=0, limit=200):
        raise NotImplementedError

    def resolve(self, tenant, ref):
        raise NotImplementedError

    last_sources = None

    def sources(self, tenant):
        """The writers' freshness from the last session list read ([] when unknown)."""
        return list(self.last_sources or [])

    def usage(self, tenant):
        """The company's account windows and schedules from its fleet feed, as
        fleet.view() makes them ({"accounts", "schedules", "age", "age_s", "state"}), or None
        when this source has none."""
        return None

    # requests, read places and notices (slice 2a). A source that can't do one says so in
    # a ShiftError; a screen then hides the control and names where it can be done.
    def requests(self, tenant, state="open"):
        """The company's requests (the store's list rows), newest first."""
        return []

    def request(self, tenant, ref):
        """One request in full, by Q-n or req_…."""
        raise ShiftError("Not found, or not a company you belong to.", 3)

    def inbox(self, tenant):
        """{"requests": open ones you may answer, "unread": [...]}."""
        return {"requests": [r for r in self.requests(tenant) if r.get("eligible_me") is not False], "unread": []}

    def answer(self, tenant, rec, choice, note=None, surface="desktop", key=None, device=None):
        """Answer a request: {"outcome": applied|duplicate|already_answered|stale_version|expired|
        withdrawn, "words", "resolution", "current_version"}. Raises ShiftError for a refusal."""
        raise ShiftError("Answering needs bromigos-core (`bromigos ghosts answer`), or answer on your phone.", 4)

    def seen(self, tenant, session_id, seq):
        """Move this person's read place forward in a session, on every device: the seen_seq
        the store keeps, or None when this source keeps none."""
        return None

    def notices(self, after=0, wait=None):
        """(notices, next) after notice_seq `after`."""
        return [], after

    def presence(self, surface, active=True):
        return None

    # your own sessions, notes and proof editions (slice 2b). Information, never approval:
    # a note never answers a request, and an edition never grants control of anything.
    def local_sessions(self, tenant):
        """The sessions registered on this computer (`bromigos ghosts register`) in this company:
        [{"session_id", "short_id", "engine"}]."""
        return []

    def mailbox(self, tenant, session_id):
        """A session registered here: {"accept": off|preview|on, "from": [...], "waiting": n},
        or {"stale": True} when its pane moved on to another session."""
        raise ShiftError("Mailboxes need bromigos-core: bromigos ghosts mailbox.", 4)

    def set_mailbox(self, tenant, session_id, accept, senders=None):
        """Turn a session's mailbox off, preview or on: the words a screen says after."""
        raise ShiftError("Mailboxes need bromigos-core: bromigos ghosts mailbox accept.", 4)

    def send_note(self, tenant, session_id, text, kind="note"):
        """Leave a session a note (or an ask) from you: {"words", "state"}."""
        raise ShiftError("Notes need bromigos-core: bromigos ghosts send.", 4)

    def editions(self, tenant, session_id):
        """A session's proof editions this reader may see (the store's list rows): number,
        state, items (a count), note, expiry, sealed_at, published. [] when there are none."""
        return []

    def edition(self, tenant, edition_id):
        raise ShiftError("Not found, or not an edition you can see.", 3)

    def preview_edition(self, tenant, edition_id, as_):
        """{"as", "visible", "edition", "says"}: exactly what that recipient would see."""
        raise ShiftError("Previewing an edition needs bromigos-core: bromigos ghosts edition preview.", 4)

    def seal_edition(self, tenant, edition_id):
        raise ShiftError("Sealing an edition needs bromigos-core: bromigos ghosts edition seal.", 4)

    def revoke_edition(self, tenant, edition_id):
        raise ShiftError("Revoking an edition needs bromigos-core: bromigos ghosts edition revoke.", 4)

    def notify_prefs(self):
        return {"tenants": {}}

    def set_notify_prefs(self, tenants):
        raise ShiftError("Notification settings need bromigos-core and a signed-in store.", 4)

    def set_must_see(self, tenant, kind, on):
        """An owner turns one of the company's must-see notices (money, stuck, alert) on or off."""
        raise ShiftError("Notification settings need bromigos-core and a signed-in store.", 4)

    # the Command Center (every company at once): GET /v1/command, /v1/calendar, /v1/crew, and
    # the owner's feedback and direction. A source without them raises NoCommandCenter, and a
    # screen falls back to the one-company shift.
    def command(self, companies=None, days=7):
        raise NoCommandCenter()

    def calendar(self, start, end, companies=None):
        raise NoCommandCenter()

    def crew(self, companies=None, days=7):
        raise NoCommandCenter()

    def stats(self, companies=None, days=7):
        """The store's statistics (its flow, what landed, the fleet): bromigos_homelab.flowline."""
        raise NoCommandCenter()

    def checks(self, companies=None):
        """The pull requests' live checks (GitHub Actions runs and jobs): bromigos_homelab.flowline."""
        raise NoCommandCenter()

    def line(self, companies=None):
        raise NoCommandCenter()

    def feedback(self, tenant, kind, ref, rating, comment=None, surface="desktop"):
        raise ShiftError("Feedback needs bromigos-core and a signed-in store: bromigos ghosts feedback.", 4)

    def direct(self, tenant, text, surface="desktop", voice=False, key=None, device=None):
        raise ShiftError("Telling VECTOR needs bromigos-core and a signed-in store: bromigos ghosts direct.", 4)

    def decide(self, tenant, session_id, choice, brief=None, surface="board", key=None, device=None):
        """An owner's choice on a card (POST /v1/t/{t}/sessions/{id}/decide): {"status": queued |
        duplicate, "choice_id"}. Raises ShiftError with plain words when the store refuses it."""
        raise ShiftError("Choosing on a card needs bromigos-core and a signed-in store.", 4)


def _ghosts():
    """lib/bromigos_ghosts.py (bromigos-core's `bromigos ghosts`): the store's one client, or
    None on a lab console without bromigos-core (then StoreSource speaks HTTP itself)."""
    try:
        import bromigos_ghosts as G
    except ImportError:
        here = os.path.dirname(os.path.realpath(__file__))
        for p in ("/usr/lib/bromigos/lib", os.path.normpath(os.path.join(here, "..", "..", "..", "lib"))):
            if os.path.exists(os.path.join(p, "bromigos_ghosts.py")) and p not in sys.path:
                sys.path.append(p)
        try:
            import bromigos_ghosts as G
        except ImportError:
            return None
    return G if hasattr(G, "Store") and hasattr(G, "Problem") else None


class _NoCache:
    """bromigos_ghosts.Store's cache, switched off: each surface keeps its own last answer and
    says how old it is, so a stale answer never passes for a fresh one here."""

    def get(self, path):
        return None

    def put(self, path, body, at):
        pass


class StoreSource(Source):
    """The session store over HTTP, through bromigos_ghosts.Store (the `bromigos ghosts`
    client: its token, its refresh on 401, its error words) when bromigos-core is installed;
    with its own small HTTP reader otherwise (a lab console on plain Arch Linux). `token`
    replaces the account's (the Lab board's follower reads one from a file). With `person`,
    `token` is a person's own access token instead (the Lab board's acting sign-in, handed to its
    follower for one answer or one direction, docs/board.md "Acting from the board"): it may
    write, is never refreshed here and is never logged."""

    def __init__(self, url, token=None, opener=None, person=False):
        self.url = url.rstrip("/")
        self.label = urllib.parse.urlparse(self.url).hostname or "store"
        self._token = token
        self._open = opener or urllib.request.urlopen
        # a token given here is a service reader's (the Lab board's, from its token_file): an
        # opaque string sent as it is, never parsed, and never swapped for a person's sign-in
        self.person = bool(person) and token is not None
        self.service = token is not None and not self.person
        if token is not None and not str(token).strip():
            raise ShiftError("The store's token file is empty: put the reader token the store gave you in it."
                             if self.service else "There is no sign-in to send this with.", 3)
        G = None if opener else _ghosts()
        self._g = G
        self._store = None
        if G is not None:
            # (a token given here is never refreshed: a reader's doesn't expire, and the board
            # refreshes a person's itself before it hands it over)
            self._store = G.Store(self.url, token=(lambda: token) if token is not None else None,
                                  refresh=(lambda: None) if token is not None else None, cache=_NoCache(), timeout=TIMEOUT)
            self._store.offline_ok = False

    def _tok(self):
        if self._token is not None:
            return self._token
        try:
            import bromigos_login                 # bromigos-core's sign-in; BROMIGOS_TOKEN without it
            return bromigos_login.token()
        except Exception:
            return os.environ.get("BROMIGOS_TOKEN") or None

    def _get(self, path, **query):
        if self._store is not None:
            return self._get_ghosts(path, query)
        q = {k: v for k, v in query.items() if v not in (None, "")}
        url = self.url + path + ("?" + urllib.parse.urlencode(q) if q else "")
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "bromigos-shift"})
        tok = self._tok()
        if tok:
            req.add_header("Authorization", "Bearer " + tok)
        try:
            with self._open(req, timeout=TIMEOUT) as r:
                body = r.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ShiftError(self._refused_words(), 3) from None
            if e.code == 404:
                raise ShiftError("Not found, or not a company you belong to.", 3) from None
            if e.code == 400:
                raise ShiftError("The store didn't accept that request.", 2) from None
            raise ShiftError(f"The session store answered {e.code}. Try again shortly.", 4) from None
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise ShiftError(f"Can't reach the session store ({clean(getattr(e, 'reason', e), 80)}).", 4) from None
        if len(body) > MAX_BYTES:
            raise ShiftError("The session store's answer was too large.", 4)
        try:
            data = json.loads(body)
        except ValueError:
            raise ShiftError("The session store's answer wasn't JSON.", 4) from None
        if not isinstance(data, dict) or data.get("schema") != SCHEMA:
            raise ShiftError("The session store speaks a schema this bromigOS doesn't know.", 4)
        return data

    def _refused_words(self):
        if self.person:
            return "The store refused your sign-in. Sign in to the board again to act."
        if self.service:
            return "The store refused this reader's token: check token_file holds the current one."
        return "Not signed in, or the sign-in expired. Run `bromigos login`."

    def _get_ghosts(self, path, query):
        G = self._g
        try:
            data = self._store.get(path, {k: v for k, v in query.items() if v not in (None, "")}, cached=False)
        except G.NotFound:
            raise ShiftError("Not found, or not a company you belong to.", 3) from None
        except G.Denied as e:
            signed_out = isinstance(e, getattr(G, "SignedOut", ())) and not self.service
            if signed_out or (e.status == 401 and not self.service):
                words = clean(e.words, 200) if signed_out else self._refused_words()
                raise SignInNeeded(words[:1].upper() + words[1:]) from None
            if e.status == 401:
                raise ShiftError(self._refused_words(), 3) from None
            raise ShiftError(clean(e.words, 200)[:1].upper() + clean(e.words, 200)[1:], 3) from None
        except G.Problem as e:
            words = clean(e.words, 200)
            raise ShiftError(words[:1].upper() + words[1:] if words else "The session store didn't answer.",
                             e.code if e.code in (2, 3, 4) else 4) from None
        if data.get("schema") not in (None, SCHEMA):
            raise ShiftError("The session store speaks a schema this bromigOS doesn't know.", 4)
        return data

    def me(self):
        return self._get("/v1/me")

    def sessions(self, tenant, lane=None, kind=None, q=None, limit=50):
        page = self._get(f"/v1/t/{_t(tenant)}/sessions", lane=lane, kind=kind, q=q, limit=limit)
        self.last_sources = page.get("sources") if isinstance(page.get("sources"), list) else []
        rows = page.get("sessions") if isinstance(page.get("sessions"), list) else page.get("rows")
        return [r for r in rows or [] if isinstance(r, dict)]

    def session(self, tenant, session_id):
        d = self._get(f"/v1/t/{_t(tenant)}/sessions/{urllib.parse.quote(session_id, safe='')}")
        s = dict(d.get("session") if isinstance(d.get("session"), dict) else d)     # the store sends it flat
        for key in ("work", "attempts", "provider_refs", "capabilities"):
            if s.get(key) is None and d.get(key) is not None:
                s[key] = d[key]
        return s

    def events(self, tenant, session_id, after=0, limit=200):
        return self._get(f"/v1/t/{_t(tenant)}/sessions/{urllib.parse.quote(session_id, safe='')}/events",
                         after=after, limit=limit)

    def resolve(self, tenant, ref):
        return self._get(f"/v1/t/{_t(tenant)}/resolve", ref=ref).get("session_id")

    def requests(self, tenant, state="open"):
        page = self._get(f"/v1/t/{_t(tenant)}/requests", state=state)
        return [r for r in page.get("requests") or [] if isinstance(r, dict)]

    def request(self, tenant, ref):
        d = self._get(f"/v1/t/{_t(tenant)}/requests/{urllib.parse.quote(str(ref), safe='')}")
        return dict(d.get("request")) if isinstance(d.get("request"), dict) else d

    def inbox(self, tenant):
        d = self._get(f"/v1/t/{_t(tenant)}/inbox")
        return {"requests": [r for r in d.get("requests") or [] if isinstance(r, dict)],
                "unread": [u for u in d.get("unread") or [] if isinstance(u, dict)]}

    def _writer(self):
        """bromigos_ghosts.Store for a person's writes; never with a service reader's token."""
        if self._store is None:
            raise ShiftError("Answering needs bromigos-core (`bromigos ghosts answer`), or answer on your phone.", 4)
        if self.service:
            raise ShiftError("A reader's token never writes: answer on your phone or with `bromigos ghosts answer`.", 3)
        return self._store

    def _problem(self, e):
        G = self._g
        if isinstance(e, G.Denied):
            if e.reason == "not_eligible":
                return ShiftError("This one isn't yours to answer: only the owner answers a reserved request.", 3)
            if e.reason == "scope_missing":
                return ShiftError("Your sign-in can read but not answer. Run `bromigos login` again.", 3)
            return ShiftError(self._refused_words() if e.status == 401 else "The store refused it.", 3)
        words = clean(e.words, 200)
        return ShiftError(words[:1].upper() + words[1:] if words else "The session store didn't answer.",
                          e.code if e.code in (2, 3, 4) else 4)

    def answer(self, tenant, rec, choice, note=None, surface="desktop", key=None, device=None):
        G, store = self._g, self._writer()
        try:
            res = G.answer(store, _t(tenant), rec, choice, note, key=key, device=device, surface=surface)
        except G.Conflict as e:
            c = G.conflict_view(e)
            reason = "already_answered" if c["resolution"] else (c["reason"] or "conflict")
            return {"outcome": reason, "resolution": c["resolution"], "current_version": c["current_version"],
                    "words": answer_words(reason, rec, c["resolution"], c["current_version"])}
        except G.Problem as e:
            raise self._problem(e) from None
        return {"outcome": res["status"], "resolution": res["resolution"], "sig": res["sig"], "current_version": None,
                "words": answer_words(res["status"], rec, res["resolution"], None, choice)}

    def seen(self, tenant, session_id, seq):
        G = self._g
        if self._store is None or self.service:
            return None
        try:
            return G.mark_seen(self._store, _t(tenant), session_id, seq)
        except G.Problem:
            return None                            # a read place that didn't move is only a dot left on

    def notices(self, after=0, wait=None):
        G = self._g
        if self._store is None or self.service:
            return [], after
        try:
            return G.notices(self._store, after, wait)
        except G.Problem as e:
            raise self._problem(e) from None

    def presence(self, surface, active=True):
        G = self._g
        if self._store is None or self.service:
            return None
        try:
            return G.presence(self._store, surface, active)
        except G.Problem:
            return None

    def notify_prefs(self):
        G = self._g
        if self._store is None or self.service:
            return {"tenants": {}}
        try:
            return G.notify_prefs(self._store)
        except G.Problem as e:
            raise self._problem(e) from None

    def set_notify_prefs(self, tenants):
        G, store = self._g, self._writer()
        try:
            return G.set_notify_prefs(store, tenants)
        except G.Problem as e:
            raise self._problem(e) from None

    def set_must_see(self, tenant, kind, on):
        G, store = self._g, self._writer()
        try:
            return G.set_must_see(store, tenant, kind, on)
        except G.Problem as e:
            if e.status == 401:
                raise self._problem(e) from None
            words = clean(e.words, 300)     # the plain words set_must_see gives each refusal
            raise ShiftError(words[:1].upper() + words[1:], e.code if e.code in (2, 3, 4) else 4) from None

    # slice 2b, through bromigos_ghostmail (bromigos-core) with your own sign-in
    def _mail(self):
        if self._store is None or self.service:
            return None
        try:
            import bromigos_ghostmail as M
        except ImportError:
            return None
        return M

    def _registered(self, tenant):
        M = self._mail()
        if M is None:
            return {}
        return {r["session_id"]: dict(r, engine_session=u) for u, r in M.Registrations().load().items()
                if r.get("company") == tenant and isinstance(r.get("session_id"), str)}

    def local_sessions(self, tenant):
        return [{"session_id": sid, "short_id": r.get("short_id"), "engine": r.get("engine")}
                for sid, r in self._registered(tenant).items()]

    def mailbox(self, tenant, session_id):
        M, rec = self._mail(), self._registered(tenant).get(session_id)
        if M is None or rec is None:
            raise ShiftError("This session isn't registered on this computer.", 3)
        try:
            page = M.mailbox(self._store, _t(tenant), rec)
        except self._g.Problem as e:
            if M.moved_on(e):
                return {"stale": True}
            raise self._problem(e) from None
        return {"accept": page.get("accept"), "from": [f for f in page.get("from") or [] if f in MAIL_SENDERS],
                "waiting": len(M.notes_of(page))}

    def set_mailbox(self, tenant, session_id, accept, senders=None):
        M = self._mail()
        if M is None:
            return super().set_mailbox(tenant, session_id, accept, senders)
        try:
            got = M.set_mailbox(self._writer(), _t(tenant), session_id, accept, senders)
        except self._g.Problem as e:
            raise self._problem(e) from None
        return mailbox_words(got.get("accept"), got.get("from"))

    def send_note(self, tenant, session_id, text, kind="note"):
        M = self._mail()
        if M is None:
            return super().send_note(tenant, session_id, text, kind)
        try:
            got = M.send(self._writer(), _t(tenant), session_id, kind, text)
        except self._g.Problem as e:
            raise self._problem(e) from None
        said = M.sent_words("the session", got, True).split("\n")
        # each line is a sentence; "the session" may start one ("the session's mailbox doesn't…")
        return {"words": " ".join(ln[:1].upper() + ln[1:] for ln in said[:2]), "state": got.get("state")}

    def editions(self, tenant, session_id):
        try:
            page = self._get(f"/v1/t/{_t(tenant)}/sessions/{urllib.parse.quote(session_id, safe='')}/editions")
        except ShiftError:
            return []                              # an older store, or none it lets this reader see
        return [e for e in page.get("editions") or [] if isinstance(e, dict)]

    def edition(self, tenant, edition_id):
        return self._get(f"/v1/t/{_t(tenant)}/editions/{urllib.parse.quote(edition_id, safe='')}")

    def preview_edition(self, tenant, edition_id, as_):
        return self._get(f"/v1/t/{_t(tenant)}/editions/{urllib.parse.quote(edition_id, safe='')}/preview", **{"as": as_})

    def seal_edition(self, tenant, edition_id):
        return self._edition_write(tenant, edition_id, "seal")

    def revoke_edition(self, tenant, edition_id):
        return self._edition_write(tenant, edition_id, "revoke")

    # the Command Center
    def _across(self, path, companies, **query):
        if companies:
            query["companies"] = ",".join(_t(c) for c in companies)
        try:
            return self._get(path, **query)
        except ShiftError as e:
            if e.code == 3 and str(e).startswith("Not found"):     # a store from before these routes
                raise NoCommandCenter() from None
            raise

    def command(self, companies=None, days=7):
        return self._across("/v1/svc/command" if self.service else "/v1/command", companies, days=days)

    def calendar(self, start, end, companies=None):
        return self._across("/v1/svc/calendar" if self.service else "/v1/calendar", companies, **{"from": iso_z(start), "to": iso_z(end)})

    def crew(self, companies=None, days=7):
        return self._across("/v1/svc/crew" if self.service else "/v1/crew", companies, days=days)

    def stats(self, companies=None, days=7):
        return self._across("/v1/svc/stats" if self.service else "/v1/stats", companies, days=days)

    def checks(self, companies=None):
        return self._across("/v1/svc/checks" if self.service else "/v1/checks", companies)

    def line(self, companies=None):
        return self._across("/v1/svc/line" if self.service else "/v1/line", companies)

    def _post(self, path, body):
        store = self._writer()
        G = self._g
        try:
            return store.send("POST", path, body)
        except G.NotFound:
            raise NoCommandCenter("Not there, or the store takes none of these yet.") from None
        except G.Denied as e:
            if e.status == 403 and e.reason != "scope_missing":
                raise ShiftError("Only an owner of the company can do that.", 3) from None
            raise self._problem(e) from None
        except G.Problem as e:
            raise self._problem(e) from None

    def feedback(self, tenant, kind, ref, rating, comment=None, surface="desktop"):
        import secrets
        return self._post(f"/v1/t/{_t(tenant)}/feedback", {
            "schema": 1, "key": secrets.token_hex(16), "target": {"kind": kind, "ref": ref}, "rating": rating,
            "comment": comment or None, "device": {"id": self._g.device_id(), "surface": surface}})

    def direct(self, tenant, text, surface="desktop", voice=False, key=None, device=None):
        """`key`: the same key again is the same direction (the store answers `duplicate`);
        `device`: the device id to give, else this computer's."""
        import secrets
        self._writer()
        return self._post(f"/v1/t/{_t(tenant)}/direction", {
            "schema": 1, "key": key or secrets.token_hex(16), "text": text, "voice": bool(voice),
            "device": {"id": device or self._g.device_id(), "surface": surface}})

    # the store's refusals of a choice, in the card's words (docs/sessions.md, "Choices")
    DECIDE_REFUSED = {
        "choice_not_offered": "That choice isn't on this card any more: it moved on. Look at it again.",
        "choice_pending": "A choice on this card is still being carried out. Its outcome shows here when it's done.",
        "confirm_needed": "Dropping a ticket needs a yes first.",
        "brief_needed": "Say what to narrow it to.",
        "conflict": "That choice was already made with other words.",
    }

    def decide(self, tenant, session_id, choice, brief=None, surface="board", key=None, device=None):
        import secrets
        store, G = self._writer(), self._g
        body = {"schema": 1, "key": key or secrets.token_hex(16), "choice": choice,
                "device": {"id": device or G.device_id(), "surface": surface}}
        if brief:
            body["brief"] = brief
        if choice == "drop":
            body["confirm"] = True              # the board asked once already
        try:
            got = store.send("POST", f"/v1/t/{_t(tenant)}/sessions/{urllib.parse.quote(session_id, safe='')}/decide", body)
        except G.NotFound:
            raise ShiftError("That ticket isn't in the store any more.", 3) from None
        except (G.Conflict, G.Bad) as e:
            raise ShiftError(self.DECIDE_REFUSED.get(e.reason) or "The store didn't take that choice.", 3) from None
        except G.Denied as e:
            if e.status == 403 and e.reason != "scope_missing":
                raise ShiftError("Only an owner of the company can do that.", 3) from None
            raise self._problem(e) from None
        except G.Problem as e:
            raise self._problem(e) from None
        return {"status": got.get("status") if got.get("status") in ("queued", "duplicate") else "queued",
                "choice_id": clean(got.get("choice_id"), 40)}

    def _edition_write(self, tenant, edition_id, verb):
        M = self._mail()
        if M is None:
            return getattr(super(), f"{verb}_edition")(tenant, edition_id)
        try:
            return getattr(M, verb)(self._writer(), _t(tenant), edition_id)
        except self._g.Conflict as e:
            if e.reason == "not_previewed":
                raise ShiftError("Preview it first, as its audience will see it: it's sealed exactly that way.", 4) from None
            raise self._problem(e) from None
        except self._g.Problem as e:
            raise self._problem(e) from None


def answer_words(outcome, rec, resolution=None, current_version=None, choice=None):
    """What a screen says after an answer, the same words on every surface."""
    v = W.request_view(rec)
    if outcome in ("applied", "duplicate"):
        label = next((o["label"] for o in v["options"] if o["id"] == choice), "") or W.resolution_words(
            resolution or {}, rec).split(": ", 1)[-1]
        return (f"Answered {v['short']}: {label}." if outcome == "applied"
                else f"The store already had your answer to {v['short']}: {label}.")
    if outcome == "already_answered":
        return f"Someone answered first. {W.resolution_words(resolution or {}, rec)}."
    if outcome == "stale_version":
        return (f"The question changed (it's version {current_version or '?'} now), so your answer wasn't taken. "
                "Read it again before answering.")
    if outcome == "expired":
        return f"{v['short']} expired before your answer arrived. Nothing ran."
    if outcome == "withdrawn":
        return f"{v['short']} was withdrawn. Nothing to answer."
    return "The store didn't take the answer."


class FixtureSource(Source):
    """A JSON file shaped like the store's answers, for tests and the demo flag. Times in it
    are relative ("-5m") so the demo reads the same whenever it runs:

      {"me": {...}, "tenants": {"example-co": {"sessions": [full session, …],
        "events": {"ses_…": [event, …]}, "usage": {...}}},
       "command": {"command": {...}, "calendar": {...}, "crew": {...}}}

    "command" may instead name a file beside this one that holds that object.
    """

    def __init__(self, path, now=None):
        self.path = path
        self.label = "demo"
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        cc = raw.get("command")
        if isinstance(cc, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,80}\.json", cc):
            # the Command Center's answers, in a file beside this one (example-co.command.json)
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(path)), cc), encoding="utf-8") as f:
                    raw["command"] = json.load(f)
            except (OSError, ValueError):
                raw["command"] = None
        self.data = _relative(raw, now or datetime.now(timezone.utc))
        self.now = now                  # when an edition's expiry is judged; None: the clock

    def _tenant(self, tenant):
        t = self.data.get("tenants", {}).get(tenant)
        if t is None:
            raise ShiftError("Not found, or not a company you belong to.", 3)
        return t

    def me(self):
        return self.data.get("me") or {"sub": "demo", "tenants": [{"slug": t, "role": "owner"}
                                                                  for t in self.data.get("tenants", {})]}

    def sessions(self, tenant, lane=None, kind=None, q=None, limit=50):
        rows = []
        self.last_sources = self._tenant(tenant).get("sources") or []
        for s in self._tenant(tenant).get("sessions", []):
            if lane and lane_of(s) != lane:
                continue
            if kind and s.get("kind") != kind:
                continue
            if q and q.lower() not in (s.get("title", "") + " " + s.get("short_id", "")).lower():
                continue
            row = {k: s.get(k) for k in ("session_id", "short_id", "address", "kind", "title", "snapshot", "ghost",
                                         "last_seq", "updated_at", "seen_seq", "open_requests")}
            row["capabilities_summary"] = {k: v.get("state") for k, v in (s.get("capabilities") or {}).items()}
            rows.append(row)
        rows.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
        return rows[:limit]

    def session(self, tenant, session_id):
        for s in self._tenant(tenant).get("sessions", []):
            if s.get("session_id") == session_id:
                return s
        raise ShiftError("Not found, or not a company you belong to.", 3)

    def events(self, tenant, session_id, after=0, limit=200):
        evs = [e for e in self._tenant(tenant).get("events", {}).get(session_id, []) if e.get("seq", 0) > after]
        page = evs[:limit]
        return {"schema": SCHEMA, "events": page, "next": page[-1]["seq"] if len(evs) > limit else None}

    def resolve(self, tenant, ref):
        for s in self._tenant(tenant).get("sessions", []):
            refs = [s.get("session_id"), s.get("short_id")] + [r.get("display") for r in s.get("provider_refs") or []]
            if ref in refs:
                return s["session_id"]
        raise ShiftError(f"No session matches {clean(ref, 60)!r}.", 3)

    def usage(self, tenant):
        return self._tenant(tenant).get("usage")

    def requests(self, tenant, state="open"):
        rows = [r for r in self._tenant(tenant).get("requests") or [] if isinstance(r, dict)]
        return [r for r in rows if state == "all" or r.get("state", "open") == state]

    def request(self, tenant, ref):
        for r in self._tenant(tenant).get("requests") or []:
            if ref in (r.get("request_id"), r.get("short_id")):
                return r
        raise ShiftError("Not found, or not a company you belong to.", 3)

    def inbox(self, tenant):
        t = self._tenant(tenant)
        return {"requests": [r for r in self.requests(tenant) if r.get("eligible_me") is not False],
                "unread": list(t.get("unread") or [])}

    def answer(self, tenant, rec, choice, note=None, surface="desktop", key=None, device=None):
        """A demo answer: kept in memory only, never written anywhere."""
        live = self.request(tenant, rec.get("request_id") or rec.get("short_id"))
        if live.get("state", "open") != "open":
            res = live.get("resolution") or {}
            return {"outcome": "already_answered", "resolution": res, "current_version": None,
                    "words": answer_words("already_answered", live, res)}
        if rec.get("version") != live.get("version"):
            return {"outcome": "stale_version", "resolution": None, "current_version": live.get("version"),
                    "words": answer_words("stale_version", live, None, live.get("version"))}
        res = {"choice": choice, "via": surface, "answered_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        live.update(state="answered", resolution=res)
        self.answered = getattr(self, "answered", []) + [(tenant, live.get("short_id"), choice, note)]
        return {"outcome": "applied", "resolution": res, "current_version": None,
                "words": answer_words("applied", live, res, None, choice)}

    def seen(self, tenant, session_id, seq):
        marks = self.__dict__.setdefault("marks", {})
        marks[(tenant, session_id)] = max(seq, marks.get((tenant, session_id), 0))
        return marks[(tenant, session_id)]

    def notices(self, after=0, wait=None):
        rows = [n for n in self.data.get("notices") or [] if isinstance(n, dict) and (n.get("notice_seq") or 0) > after]
        return rows, max([after] + [n.get("notice_seq") or 0 for n in rows])

    def notify_prefs(self):
        return {"tenants": dict(self.data.get("notify") or {})}

    def set_notify_prefs(self, tenants):
        self.data["notify"] = dict(tenants)
        return {"tenants": tenants}

    def set_must_see(self, tenant, kind, on):
        kinds = self.data.setdefault("must_see", {}).setdefault(tenant, {})
        was = kinds.get(kind, True)
        kinds[kind] = bool(on)
        return {"status": "unchanged" if was == bool(on) else "switched", "kind": kind, "on": bool(on),
                "changed_by": None, "changed_at": None}

    # slice 2b: kept in memory only, never written anywhere
    def local_sessions(self, tenant):
        return [dict(r) for r in self._tenant(tenant).get("local") or [] if isinstance(r, dict)]

    def mailbox(self, tenant, session_id):
        if not any(r.get("session_id") == session_id for r in self.local_sessions(tenant)):
            raise ShiftError("This session isn't registered on this computer.", 3)
        box = (self._tenant(tenant).get("mailboxes") or {}).get(session_id) or {}
        accept = box.get("accept", "off")
        # the store lists a mailbox's waiting notes only while it takes them: none when off
        return {"accept": accept, "from": list(box.get("from", MAIL_SENDERS)),
                "waiting": int(box.get("waiting") or 0) if accept != "off" else 0} if not box.get("stale") else {"stale": True}

    def set_mailbox(self, tenant, session_id, accept, senders=None):
        if accept not in MAIL_ACCEPT:
            raise ShiftError("A mailbox is off, preview or on.", 2)
        boxes = self._tenant(tenant).setdefault("mailboxes", {})
        box = boxes.setdefault(session_id, {})
        box.update(accept=accept, **({"from": list(senders)} if senders is not None else {}))
        return mailbox_words(accept, box.get("from", MAIL_SENDERS))

    def send_note(self, tenant, session_id, text, kind="note"):
        """What the store path does with a person's note (StoreSource.send_note: bromigos_ghostmail.send,
        then the store's POST /v1/t/{slug}/sessions/{id}/messages, docs/sessions.md "Messages" in the
        fleet's repository; tests/ghosts/fake_mail.py post_message): the same refusals, with the same
        words and codes, and queued, held at the cap or refused by the mailbox as the store decides."""
        t = self._tenant(tenant)
        if kind not in MAIL_KINDS:
            raise ShiftError("A message is a note or an ask", 2)
        if not clean(text, NOTE_MAX):
            raise ShiftError("A note needs some text", 2)
        if not re.fullmatch(r"ses_[0-9a-z]{26}", str(session_id or "")):
            raise ShiftError("The store didn't accept that (400) and gave no reason.", 2)
        if not any(s.get("session_id") == session_id for s in t.get("sessions") or [] if isinstance(s, dict)):
            raise ShiftError("The store refused it.", 3)
        box = (t.get("mailboxes") or {}).get(session_id)
        notes = self.__dict__.setdefault("notes", [])
        if box is not None and "person" not in box.get("from", MAIL_SENDERS):
            state = "refused"
        elif sum(1 for n in notes if n["to"] == (tenant, session_id) and n["state"] != "refused") >= NOTE_CAP:
            state = "held"
        else:
            state = "queued"
        notes.append({"to": (tenant, session_id), "kind": kind, "text": text, "state": state})
        self.__dict__.setdefault("sent", []).append((tenant, session_id, kind, text))
        if state == "queued" and box is not None:
            box["waiting"] = int(box.get("waiting") or 0) + 1
        return {"words": {"queued": "Sent. It waits in the session's mailbox and reaches it at the start of its next turn, "
                                    "if its mailbox takes notes.",
                          "held": "Sent. It's held: the session and its sender reached their cap of notes. An owner can "
                                  "release it.",
                          "refused": "Sent. The session's mailbox doesn't take notes from people: it was recorded and won't "
                                     "be delivered."}[state], "state": state}

    def _editions(self, tenant):
        return self._tenant(tenant).setdefault("editions", {})

    def _access(self, tenant, e):
        """The store's rule for who sees an edition (its Store.edition_access; recorded from the
        store in tests/ghosts/store_edition_access.json, which test_shift_shelf.py holds this to):
        who cut it, or an owner, manages it; its audience sees it once it is no longer a draft;
        nobody else sees it at all. "manage", "audience" or None, for the fixture's `me`."""
        me = self.me()
        sub = me.get("sub")
        role = next((t.get("role") for t in me.get("tenants") or [] if isinstance(t, dict) and t.get("slug") == tenant), None)
        if e.get("created_by") == sub or role == "owner":
            return "manage"
        aud = e.get("audience") if isinstance(e.get("audience"), dict) else {}
        if e.get("state") != "draft" and (sub in (aud.get("subs") or [])
                                          or (role in ("owner", "member") and role in (aud.get("roles") or []))):
            return "audience"
        return None

    def editions(self, tenant, session_id):
        return [{"edition_id": e["edition_id"], "number": e.get("number"), "state": e.get("state"), "items": len(e.get("items") or []),
                 "note": e.get("note"), "expires_at": e.get("expires_at"), "sealed_at": e.get("sealed_at"),
                 "published": bool((e.get("published") or {}).get("state") == "live")}
                for e in self._editions(tenant).get(session_id) or [] if isinstance(e, dict) and self._shown(tenant, e)]

    def _gone(self, e):
        """For its audience: withdrawn or expired (the store lists it to them no more and answers 410)."""
        exp = moment(e.get("expires_at"))
        return e.get("state") == "revoked" or (exp is not None and exp <= (self.now or datetime.now(timezone.utc)))

    def _shown(self, tenant, e):
        acc = self._access(tenant, e)
        return acc == "manage" or (acc == "audience" and not self._gone(e))

    def edition(self, tenant, edition_id):
        for rows in self._editions(tenant).values():
            for e in rows:
                if e.get("edition_id") != edition_id:
                    continue
                acc = self._access(tenant, e)
                if acc == "manage":
                    return dict(e, manage=True)
                if acc == "audience":
                    if e.get("state") == "revoked":
                        raise ShiftError("This edition was withdrawn.", 3)          # the store's 410
                    if self._gone(e):
                        raise ShiftError("This edition has expired.", 3)
                    return dict({k: v for k, v in e.items() if k not in ("audience", "created_by", "previewed_at")},
                                manage=False)
        raise ShiftError("Not found, or not an edition you can see.", 3)

    def _live_edition(self, tenant, edition_id):
        """An edition to preview, seal or revoke: only who cut it, or an owner, may (the store
        answers anyone else 404)."""
        for rows in self._editions(tenant).values():
            for e in rows:
                if e.get("edition_id") == edition_id and self._access(tenant, e) == "manage":
                    return e
        raise ShiftError("Not found, or not an edition you can see.", 3)

    def preview_edition(self, tenant, edition_id, as_):
        e = self._live_edition(tenant, edition_id)
        e["previewed_at"] = e.get("previewed_at") or "now"
        aud = e.get("audience") or {}
        visible = e.get("state") != "revoked" and (as_ in (aud.get("roles") or []) or as_ in (aud.get("subs") or [])
                                                   or as_ == "owner")
        view = {k: v for k, v in e.items() if k not in ("audience", "created_by", "previewed_at")} if visible else None
        return {"as": as_, "visible": visible, "edition": dict(view, state="sealed") if view else None,
                "says": None if visible else "not found"}

    def seal_edition(self, tenant, edition_id):
        e = self._live_edition(tenant, edition_id)
        if e.get("state") == "revoked":
            raise ShiftError("This edition was withdrawn.", 4)
        if not e.get("previewed_at"):
            raise ShiftError("Preview it first, as its audience will see it: it's sealed exactly that way.", 4)
        e.update(state="sealed", sealed_at=e.get("sealed_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        return {"status": "applied", "edition_id": edition_id, "state": "sealed"}

    def revoke_edition(self, tenant, edition_id):
        self._live_edition(tenant, edition_id)["state"] = "revoked"
        return {"status": "applied", "edition_id": edition_id, "state": "revoked"}

    # the Command Center: the fixture's "command" part ({"command", "calendar", "crew"});
    # feedback and direction are kept in memory only, never written anywhere
    def _cc(self, part):
        cc = self.data.get("command")
        if not isinstance(cc, dict) or not isinstance(cc.get(part), dict):
            raise NoCommandCenter()
        return cc[part]

    @staticmethod
    def _narrow(doc, key, companies):
        out = dict(doc)
        if companies:
            out["companies"] = [c for c in doc.get("companies") or [] if c.get("slug") in companies]
            for k in key:
                if isinstance(doc.get(k), list):
                    out[k] = [i for i in doc[k] if i.get("company") in companies]
        return out

    def command(self, companies=None, days=7):
        return self._narrow(self._cc("command"), ("needs_you", "now", "upcoming", "done"), companies)

    def calendar(self, start, end, companies=None):
        doc = self._narrow(self._cc("calendar"), ("items",), companies)
        doc["items"] = [i for i in doc.get("items") or [] if start <= (W.moment(i.get("at")) or 0) < end]
        doc["from"], doc["to"] = iso_z(start), iso_z(end)
        return doc

    def crew(self, companies=None, days=7):
        return self._narrow(self._cc("crew"), ("crew",), companies)

    def stats(self, companies=None, days=7):
        return self._cc("stats")

    def checks(self, companies=None):
        return self._narrow(self._cc("checks"), ("runs",), companies)

    def line(self, companies=None):
        doc = self._cc("line")
        return doc if not companies or doc.get("company") in companies else {"state": "unavailable"}

    def feedback(self, tenant, kind, ref, rating, comment=None, surface="desktop"):
        self.__dict__.setdefault("feedback_given", []).append((tenant, kind, ref, rating, comment))
        return {"status": "recorded", "feedback_id": "fbk_demo"}

    def direct(self, tenant, text, surface="desktop", voice=False, key=None, device=None):
        self.__dict__.setdefault("directions", []).append((tenant, text))
        return {"status": "queued", "direction_id": "dir_demo"}

    def decide(self, tenant, session_id, choice, brief=None, surface="board", key=None, device=None):
        self.__dict__.setdefault("choices", []).append((tenant, session_id, choice, brief))
        return {"status": "queued", "choice_id": "cho_demo"}


_REL = re.compile(r"^([-+])(\d+)([smhd])$")


def _relative(v, now):
    """Fixture times like "-5m" (or "+2d") become ISO times that long before (after) now."""
    if isinstance(v, dict):
        return {k: _relative(x, now) for k, x in v.items()}
    if isinstance(v, list):
        return [_relative(x, now) for x in v]
    if isinstance(v, str):
        m = _REL.match(v)
        if m:
            secs = int(m[2]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m[3]] * (-1 if m[1] == "-" else 1)
            return datetime.fromtimestamp(now.timestamp() + secs, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return v


def iso_z(t):
    """Seconds since the epoch (or an aware datetime) as the store's UTC time: 2026-11-30T15:00:00Z."""
    if isinstance(t, datetime):
        t = t.timestamp()
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _t(tenant):
    if not isinstance(tenant, str) or not _TENANT.fullmatch(tenant):
        raise ShiftError(f"Not a company name: {clean(tenant, 40)!r}.", 2)
    return tenant


def demo_path():
    """The demo fixture in a source checkout (homelab/tests/fixtures/shift/example-co.json), or None."""
    here = os.path.dirname(os.path.realpath(__file__))
    p = os.path.join(here, "..", "..", "tests", "fixtures", "shift", "example-co.json")
    return os.path.normpath(p) if os.path.exists(p) else None


def source(demo=None, cfg=None):
    """The source a surface reads: the demo fixture when asked (demo=path or True, or
    $BROMIGOS_SHIFT_DEMO), otherwise the store in the config. Raises NotSetUp when there's none."""
    demo = demo or os.environ.get(DEMO_ENV) or None
    if demo:
        path = demo if isinstance(demo, str) and demo not in ("1", "true", "yes") else demo_path()
        if not path:
            raise ShiftError("The demo needs a fixture file: BROMIGOS_SHIFT_DEMO=<file>.", 2)
        return FixtureSource(path)
    cfg = cfg or config()
    if not cfg["url"]:
        raise NotSetUp()
    return StoreSource(cfg["url"])


def company(src, cfg=None, seen=None, asked=None):
    """The company to show: the one asked for, else the config's, else the last one opened,
    else the first one this account belongs to."""
    if asked:
        return _t(asked)
    cfg = cfg or {"company": ""}
    if cfg.get("company"):
        return cfg["company"]
    if seen is not None:
        t, _ = seen.last()
        if t:
            return t
    tenants = [t.get("slug") for t in (src.me().get("tenants") or []) if isinstance(t, dict)]
    tenants = [t for t in tenants if isinstance(t, str) and _TENANT.fullmatch(t)]
    if not tenants:
        raise ShiftError("This account isn't a member of any company in the store.", 3)
    return tenants[0]


# ------------------------------------------------------------------ the picture
def lane_of(s):
    if _int(s.get("open_requests")):               # a ghost is waiting on an answer
        return "needs_you"
    snap = s.get("snapshot") or {}
    lane = str(snap.get("lane") or "").lower().replace("-", " ").replace("_", " ").strip()
    if s.get("closed_at") and lane not in ("needs you",):
        return "finished"
    if lane in ("needs you", "proposed") and snap.get("owner_level") is False:
        return "waiting"                            # someone else's to decide (an older state of the lead's lane)
    return _LANE_OF.get(lane, _LANE_OF.get(lane.replace(" ", "_"), "working" if lane else "waiting"))


def row(s, now=None, seen=None):
    """One session as a list row: {"id", "short", "title", "lane", "phrase", "next", "ghost",
    "kind", "when", "updated_at", "last_seq", "unread", "open_requests"}. `ghost` is the cast
    ghost's name ("Builder · Max"); a ghost's session whose record names none shows the ghost its
    kind implies (bromigos_ghostwords.ghost_name); "" for a person's own session."""
    snap = s.get("snapshot") or {}
    updated = moment(s.get("updated_at") or snap.get("updated_at"))
    ghost = s.get("ghost") or {}
    last = _int(s.get("last_seq")) or 0
    seen_at = (seen or {}).get(s.get("session_id"))
    store_seen = _int(s.get("seen_seq"))           # the store's read place for you, on every device
    if store_seen is not None:
        seen_at = max(store_seen, seen_at or 0)
    return {"id": str(s.get("session_id") or ""), "short": clean(s.get("short_id"), 16),
            "title": clean(s.get("title"), 120) or "(untitled)", "lane": lane_of(s),
            "phrase": clean(snap.get("phrase"), 80), "next": next_words(snap),
            "ghost": W.ghost_name(ghost, s.get("kind")), "kind": clean(s.get("kind"), 20),
            "open_requests": _int(s.get("open_requests")) or 0,
            "when": ago(updated, now), "updated_at": updated, "last_seq": last,
            "unread": bool(last and (seen_at is None or seen_at < last))}


def shift_view(sessions, seen=None, now=None):
    """The shift as every surface prints it: {"lanes": [{"id", "title", "rows"}], "counts",
    "headline", "next_unread"}. A session counts once, in its lane."""
    now = now or datetime.now(timezone.utc)
    rows = [row(s, now, seen) for s in sessions if isinstance(s, dict) and s.get("session_id")]
    lanes = [{"id": lid, "title": title, "rows": [r for r in rows if r["lane"] == lid]} for lid, title in LANES]
    counts = {lane["id"]: len(lane["rows"]) for lane in lanes}
    counts["unread"] = sum(1 for r in rows if r["unread"])
    order = [r for lane in lanes for r in lane["rows"]]
    nxt = next((r for r in order if r["unread"]), None)
    return {"lanes": lanes, "counts": counts, "headline": headline(counts), "rows": order,
            "next_unread": nxt["id"] if nxt else None}


def headline(counts):
    """'2 need you · 3 working · 1 unread', or 'Nothing needs you' when it's quiet."""
    bits = []
    n = counts.get("needs_you", 0)
    bits.append(f"{n} need{'s' if n == 1 else ''} you" if n else "Nothing needs you")
    if counts.get("working"):
        bits.append(f"{counts['working']} working")
    if counts.get("waiting"):
        bits.append(f"{counts['waiting']} waiting")
    if counts.get("unread"):
        bits.append(f"{counts['unread']} unread")
    return " · ".join(bits)


def next_unread(view, after=None):
    """The id of the next unread session after `after` (wrapping), in screen order, or None."""
    rows = [r for r in view["rows"] if r["unread"]]
    if not rows:
        return None
    ids = [r["id"] for r in view["rows"]]
    if after in ids:
        later = [r for r in rows if ids.index(r["id"]) > ids.index(after)]
        if later:
            return later[0]["id"]
    return rows[0]["id"]


def capabilities(session):
    """[{"name", "label", "icon", "state", "say", "open"}] in a fixed order. `say` is the store's
    own sentence, printed as given; a capability the store didn't name says so."""
    caps = session.get("capabilities") or {}
    out = []
    for name, label, icon in CAPS:
        c = caps.get(name) if isinstance(caps.get(name), dict) else None
        if c is None and isinstance(caps.get(CAP_FALLBACK.get(name)), dict):
            c = caps[CAP_FALLBACK[name]]
        if c is None:
            out.append({"name": name, "label": label, "icon": icon, "state": "not_enabled",
                        "say": "The store doesn't say.", "open": ""})
            continue
        state = c.get("state") if c.get("state") in CAP_STATES else "unavailable"
        out.append({"name": name, "label": label, "icon": icon, "state": state, "say": clean(c.get("say"), 200),
                    "open": link(c.get("open")) or _native(c.get("open"))})
    return out


_NATIVE = re.compile(r"(herdr|brodec):[A-Za-z0-9_./:#-]{1,200}")


def _native(v):
    return v if isinstance(v, str) and _NATIVE.fullmatch(v) else ""


def place_of(address):
    """Which native place an `open` address leads to: herdr, brodec, github, plane or web."""
    if not address:
        return ""
    if address.startswith("herdr:"):
        return "herdr"
    if address.startswith("brodec:"):
        return "brodec"
    host = urllib.parse.urlparse(address).hostname or ""
    if host == "github.com" or host.endswith(".github.com"):
        return "github"
    if "/projects/" in address and "/issues/" in address:
        return "plane"
    return "web"


def places(session):
    """The native places this session can be attached to, de-duplicated:
    [{"place", "label", "icon", "open", "why"}], from its capabilities and provider refs."""
    found = {}
    for ref in session.get("provider_refs") or []:           # the work's own issue or item first
        url = link(ref.get("url"))
        p = place_of(url)
        if p and p not in found:
            found[p] = {"place": p, "open": url, "why": clean(ref.get("display"), 80)}
    for c in capabilities(session):
        p = place_of(c["open"])
        if p and p not in found:
            found[p] = {"place": p, "open": c["open"], "why": c["say"] or c["label"]}
    order = [p for p, _label, _icon in PLACES]
    names = {p: (label, icon) for p, label, icon in PLACES}
    return [dict(found[k], label=names[k][0], icon=names[k][1]) for k in order if k in found]


def event_line(e, now=None):
    """(time words, icon, verb, text) of one event, for a timeline row."""
    typ = str(e.get("type") or "")
    verb, icon = EVENT_WORDS.get(typ, (clean(typ, 30) or "Event", "note"))
    p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
    text = ""
    if p.get("expired"):
        text = "(expired under the company's retention)"
    else:
        if typ == "review.verdict":
            text = verdict_text(p)
        for k in () if text else ("phrase", "summary", "note", "what", "delivered", "line", "outcome", "title",
                                  "quote", "display", "why", "reason"):
            if p.get(k):
                text = clean(p[k], 160)
                break
    actor = e.get("actor") if isinstance(e.get("actor"), dict) else {}
    who_ = who_of(actor.get("id"), 24)
    at = moment(e.get("occurred_at"))
    return {"seq": _int(e.get("seq")), "when": at.astimezone().strftime("%H:%M") if at else "", "ago": ago(at, now),
            "icon": icon, "verb": verb, "text": text, "who": who_, "type": typ,
            "url": link((e.get("source") or {}).get("url")) if isinstance(e.get("source"), dict) else ""}


def raw_line(e):
    """One event as compact JSON, its text cleaned: the raw stream."""
    def scrub(v):
        if isinstance(v, dict):
            return {k: scrub(x) for k, x in v.items()}
        if isinstance(v, list):
            return [scrub(x) for x in v]
        return clean(v, 400) if isinstance(v, str) else v
    return json.dumps(scrub(e), separators=(",", ":"), ensure_ascii=False)


BLOCKING = ("request_changes", "changes_requested", "blocking")   # the store's word first
APPROVED = ("approve", "approved")


def verdict_text(p):
    """A review.verdict as one line: the verdict, its risk, coverage, and the reviewer's note."""
    v = clean(p.get("verdict"), 30).replace("_", " ")
    bits = [v or "verdict"]
    risk = clean(p.get("risk"), 10)
    if risk and risk != "unknown":
        bits.append(f"risk {risk}")
    cov = p.get("coverage") if isinstance(p.get("coverage"), dict) else {}
    if _int(cov.get("checked")) is not None and _int(cov.get("total")) is not None:
        bits.append(f"coverage {cov['checked']} of {cov['total']}")
    note = clean(p.get("note") or p.get("reasons") or p.get("summary"), 160)
    return " · ".join(bits) + (f": {note}" if note else "")


def receipt_label(p):
    """A receipt's proof line, from the system's own verification records, never the agent's words."""
    ver = [v for v in p.get("verification") or [] if isinstance(v, dict)]
    passed = sum(1 for v in ver if v.get("outcome") == "passed")
    failed = sum(1 for v in ver if v.get("outcome") == "failed")
    if ver:
        return f"receipt · {passed} check{'s' if passed != 1 else ''} passed" + (f", {failed} failed" if failed else "")
    return "receipt"


def next_words(snap):
    """Who moves next, from snapshot.next_actor (and `until` for a timed wait); "" when unknown."""
    nxt = str((snap or {}).get("next_actor") or "")
    if nxt not in NEXT_WORDS:
        return clean(nxt, 40)
    until = moment((snap or {}).get("until"))
    if nxt in ("quota", "schedule") and until:
        return ("account reset at " if nxt == "quota" else "next run at ") + until.astimezone().strftime("%a %H:%M")
    return NEXT_WORDS[nxt]


def source_words(sources, now=None):
    """The writers' freshness (the session list's `sources`): words for each that stopped, so a
    screen can tell "the feed stopped" from "a read failed". [] when every one is current."""
    now = now or datetime.now(timezone.utc)
    out = []
    for src in sources or []:
        if not isinstance(src, dict):
            continue
        stale = moment(src.get("stale_after"))
        if stale and now > stale:
            last = moment(src.get("last_ok_at"))
            out.append(f"{clean(src.get('adapter'), 20) or 'a source'} stopped reporting"
                       + (f" {ago(last, now)} ago" if last else ""))
    return out


def plan(session):
    """The plan steps a session carries ([{"text", "state": done|current|todo}]), or []."""
    out = []
    for step in (session.get("plan") or [])[:8]:
        if isinstance(step, dict) and clean(step.get("text"), 120):
            st = step.get("state") if step.get("state") in ("done", "current", "todo") else "todo"
            out.append({"text": clean(step.get("text"), 120), "state": st})
    return out


def top_finding(session, events):
    """The one thing worth knowing before opening a session, from evidence: the newest review
    verdict that blocks, else the newest state change, else the snapshot's phrase. None if empty.
    {"verb", "text", "who", "seq"}"""
    evs = [e for e in events if isinstance(e, dict)]
    for e in reversed(evs):
        if e.get("type") == "review.verdict":
            p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            if str(p.get("verdict", "")).lower() in BLOCKING:
                ln = event_line(e)
                risk = clean(p.get("risk"), 10).lower()
                return {"verb": "Blocking finding" + (f" · risk {risk}" if risk and risk != "unknown" else ""),
                        "text": clean(p.get("note") or p.get("reasons") or p.get("summary"), 200) or ln["text"],
                        "who": who_of(p.get("reviewer"), 24) or ln["who"], "seq": ln["seq"]}
    for e in reversed(evs):                      # then what the last attempt, review or receipt said
        if e.get("type") in ("attempt.finished", "review.verdict", "receipt.published"):
            ln = event_line(e)
            p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            failed = e.get("type") == "attempt.finished" and str(p.get("outcome", "")).lower() in (
                "failed", "error", "timed_out", "cancelled", "review_blocked")
            if ln["text"]:
                return {"verb": "Last attempt failed" if failed else ln["verb"], "text": clean(p.get("summary"), 200)
                        or ln["text"], "who": ln["who"], "seq": ln["seq"]}
    for e in reversed(evs):
        if e.get("type") == "state.changed":
            ln = event_line(e)
            if ln["text"]:
                return {"verb": ln["verb"], "text": ln["text"], "who": ln["who"], "seq": ln["seq"]}
    snap = session.get("snapshot") or {}
    if clean(snap.get("phrase")):
        return {"verb": "Now", "text": clean(snap.get("phrase"), 200), "who": "", "seq": None}
    return None


def usage_lines(usage, now=None):
    """Account windows as lines a screen prints, never a percentage the source didn't give:
    [{"label", "words", "state", "reset", "age"}]. An unknown window says how old its source is."""
    if not isinstance(usage, dict):
        return []
    age = clean(usage.get("age"), 20)
    out = []
    for a in usage.get("accounts") or []:
        if not isinstance(a, dict):
            continue
        num = _int(a.get("number"))
        label = f"account {num}" if num is not None else "account ?"
        state = a.get("state") if a.get("state") in ("available", "resting") else "unknown"
        until = moment(a.get("until"))
        reset = until.astimezone().strftime("%a %H:%M") if until else ""
        if state == "available":
            words = "available"
        elif state == "resting":
            words = f"resting · resets {reset}" if reset else "resting"
        else:
            words = f"unknown · source {age} old" if age else "unknown · no report"
        out.append({"label": label, "words": words, "state": state, "reset": reset, "age": age})
    return out


def schedule_lines(usage):
    """Schedules with their last outcome: [{"name", "when", "next", "last", "outcome", "url"}]."""
    if not isinstance(usage, dict):
        return []
    out = []
    for s in usage.get("schedules") or []:
        if isinstance(s, dict):
            out.append({"name": clean(s.get("name") or s.get("id"), 60), "when": clean(s.get("when"), 40),
                        "next": clean(s.get("next"), 40), "last": clean(s.get("last"), 40),
                        "outcome": clean(s.get("last_words"), 80) or "no outcome reported",
                        "url": link(s.get("url"))})
    return out


def age_words(seconds):
    if seconds is None:
        return "unknown age"
    return ago(datetime.fromtimestamp(time.time() - seconds, timezone.utc)) + (" old" if seconds >= 60 else "")


# ------------------------------------------------------------------ requests, as every screen lists them
ANSWER_ELSEWHERE = "Answer on phone or CLI"


def requests_view(rows, now=None):
    """Open requests as every screen lists them (bromigos_ghostwords.request_view), the one that
    expires soonest first."""
    t = (now or datetime.now(timezone.utc)).timestamp()
    out = [W.request_view(r, t) for r in rows if isinstance(r, dict)]
    return sorted((v for v in out if v["state"] == "open"), key=lambda v: (v["expires_at"] or float("inf"), v["short"]))


def ghost_cards(rows):
    """One card per ghost on the shift: {"callsign" (None for an unlisted one), "mark", "known",
    "sessions": [short ids], "lanes": {lane: n}, "now": the newest phrase}. Unlisted ghosts share
    one card with the plain mark, so no id that isn't public reaches a screen."""
    cards = {}
    for r in rows:
        name = r.get("ghost")
        if not name:
            continue
        known = name != W.PLAIN_MARK
        c = cards.setdefault(name, {"callsign": name if known else None, "mark": W.PLAIN_MARK if not known else "",
                                    "known": known, "sessions": [], "lanes": {}, "now": ""})
        c["sessions"].append(r.get("short") or "")
        c["lanes"][r["lane"]] = c["lanes"].get(r["lane"], 0) + 1
        if not c["now"] and r["lane"] != "finished":
            c["now"] = r.get("phrase") or ""
    order = {"needs_you": 0, "working": 1, "waiting": 2, "finished": 3}
    return sorted(cards.values(), key=lambda c: (not c["known"], min(order[k] for k in c["lanes"]), c["callsign"] or ""))


# ------------------------------------------------------------------ mailboxes and proof editions (slice 2b)
MAIL_ACCEPT = ("off", "preview", "on")
MAIL_SENDERS = ("ghost", "vector", "person")
MAIL_KINDS = ("note", "ask")            # bromigos_ghostmail.KINDS
NOTE_MAX = 2000                         # bromigos_ghostmail.MAX_TEXT: a note's text, at most
NOTE_CAP = 8                            # notes between one sender and one session before the store holds the next
MAIL_TIPS = {"off": "Off: no note reaches the session. The default for your own sessions",
             "preview": "Preview: you see each note first, and it's added only when you say +note",
             "on": "On: notes are added at the start of each turn, as notes, never instructions"}


def mailbox_words(accept, senders=None):
    """What a screen says about a mailbox: "On preview: you see each note first. From ghost, vector."."""
    words = {"off": "Off: no note reaches it.", "preview": "On preview: you see each note first.",
             "on": "On: notes arrive between turns."}.get(accept, "Not known.")
    who = [s for s in senders or [] if s in MAIL_SENDERS]
    return words + (f" From {', '.join(who)}." if accept != "off" and who else "")


def audience_words(aud):
    aud = aud if isinstance(aud, dict) else {}
    roles = [{"owner": "the owners", "member": "the members"}.get(r, clean(r, 20)) for r in aud.get("roles") or []]
    subs = [clean(x, 60) for x in aud.get("subs") or []]
    return ", ".join(roles + ([f"{len(subs)} account{'' if len(subs) == 1 else 's'} ({', '.join(subs[:3])}"
                               f"{', …' if len(subs) > 3 else ''})"] if subs else [])) or "nobody"


_EDN = re.compile(r"edn_[0-9a-hjkmnp-tv-z]{26}")


def edition_row(e, now=None, tenant=None):
    """A proof edition as every screen lists it: {"id", "number", "state", "items", "label",
    "note", "audience", "published", "manage", "can_preview", "can_seal", "can_revoke",
    "preview_as", "link"}. `link` is the edition's BRODEC link (brodec://edition/<company>/<edn_…>,
    a card in BRODEC's chat; no address, and it grants nothing by itself). Its items are its
    files' names and sizes; the board gets the metadata only.

    `manage`: this reader may preview, seal and revoke it, as the store's view of the edition says
    (its `manage`, or else whether it shows the audience, which the store gives only to who cut it
    or an owner). Someone who is only in its audience, or a list row read without the edition,
    gets no action: the store would refuse each one."""
    now = now or datetime.now(timezone.utc)
    items = e.get("items")
    n = len(items) if isinstance(items, list) else (_int(items) or 0)
    state = e.get("state") if e.get("state") in ("draft", "sealed", "revoked") else "draft"
    exp = moment(e.get("expires_at"))
    label = f"Edition {_int(e.get('number')) or '?'} · {state} · {n} item{'' if n == 1 else 's'}"
    if exp:
        label += f" · {'expired' if exp <= now else 'until ' + exp.astimezone().strftime('%m-%d')}"
    aud = e.get("audience") if isinstance(e.get("audience"), dict) else None
    pub = e.get("published")
    published = (pub.get("state") == "live") if isinstance(pub, dict) else bool(pub)
    roles, subs = (aud or {}).get("roles") or [], (aud or {}).get("subs") or []
    eid = clean(e.get("edition_id"), 40)
    manage = e["manage"] if isinstance(e.get("manage"), bool) else aud is not None
    tenant = clean(e.get("tenant") or tenant, 63)
    link = f"brodec://edition/{tenant}/{eid}" if _TENANT.fullmatch(tenant or "") and _EDN.fullmatch(eid) else ""
    return {"id": eid, "number": _int(e.get("number")), "state": state, "items": n, "link": link,
            "label": label + (" · published" if published else ""), "note": clean(e.get("note"), 300),
            "audience": audience_words(aud) if aud is not None else "", "published": published,
            "manage": manage, "can_preview": manage, "can_seal": manage and state == "draft",
            "can_revoke": manage and state != "revoked",
            "preview_as": "member" if "member" in roles else (clean(subs[0], 128) if subs else "owner"),
            "files": [clean(i.get("name"), 80) for i in items if isinstance(i, dict) and i.get("name")]
            if isinstance(items, list) else []}


def preview_words(p):
    """What a preview says: who it's as, and what they'd see."""
    as_ = clean((p or {}).get("as"), 60) or "them"
    if not (p or {}).get("visible"):
        return f"As {as_}: they'd see nothing ({clean((p or {}).get('says'), 60) or 'not found'})."
    ed = p.get("edition") if isinstance(p.get("edition"), dict) else {}
    items = [i for i in ed.get("items") or [] if isinstance(i, dict)]
    names = ", ".join(clean(i.get("name"), 40) for i in items[:4] if i.get("name"))
    return (f"As {as_}: they'd see {len(items)} item{'' if len(items) == 1 else 's'}" + (f" ({names})" if names else "")
            + " and nothing else of the company.")


def has_files(events):
    return any(isinstance(e, dict) and e.get("type") == "artifact.recorded" for e in events or [])


def extras(src, tenant, sid, evs):
    """(mailbox, shelf) of a session: its mailbox when it's registered on this computer (else
    None), and its editions in full (None when it stored files and has no edition yet). What
    can't be read is simply not shown."""
    box = None
    try:
        if any(r.get("session_id") == sid for r in src.local_sessions(tenant)):
            box = src.mailbox(tenant, sid)
    except Exception as e:
        box = {"error": str(e)}
    shelf = []
    try:
        for e in src.editions(tenant, sid)[:6]:
            try:
                shelf.append(src.edition(tenant, e["edition_id"]))
            except Exception:
                shelf.append(e)
    except Exception:
        shelf = []
    return box, (None if not shelf and has_files(evs) else shelf)


# ------------------------------------------------------------------ the company room (the Lab board)
PROOF_TYPES = ("receipt.published", "review.verdict", "pr.merged", "attempt.finished")


def proof_of(events):
    """The evidence a session's events hold, newest first: [{"kind", "label", "url", "who"}].
    A review that passed, a receipt, a merge, a finished attempt's summary. Nothing a worker
    only claimed: each comes from an event the store recorded."""
    out = []
    for e in reversed([e for e in events if isinstance(e, dict)]):
        t = e.get("type")
        if t not in PROOF_TYPES:
            continue
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        ln = event_line(e)
        if t == "review.verdict":
            v = str(p.get("verdict") or "").lower()
            if v not in APPROVED:
                continue
            by = who_of(p.get("reviewer"), 24) or ln["who"]
            label = f"review approved{' · ' + by if by else ''}"
        elif t == "pr.merged":
            # "bromigos-org/bromigOS#235" reads "merged bromigOS#235": the owner is the same on
            # every chip, and a cut never takes the number
            label = f"merged {clean(str(p.get('display') or '').rsplit('/', 1)[-1], 40)}".strip()
        elif t == "receipt.published":
            label = receipt_label(p)
        else:
            if str(p.get("outcome") or "").lower() not in ("finished", "succeeded", "ok", "merged"):
                continue
            label = clean(p.get("summary"), 60)
            if not label:
                continue
        out.append({"kind": t.split(".")[0], "label": label, "url": ln["url"], "who": ln["who"]})
    return out[:6]


def answered_of(events):
    """Who answered this session's decisions, newest first: [{"who", "what", "at", "seq"}],
    from decision.recorded events a person made."""
    out = []
    for e in reversed([e for e in events if isinstance(e, dict)]):
        if e.get("type") != "decision.recorded":
            continue
        actor = e.get("actor") if isinstance(e.get("actor"), dict) else {}
        if actor.get("kind") != "person":
            continue
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        # a person's own name when the store carries one, else their id
        out.append({"who": who_of(actor.get("name"), 40) or who_of(actor.get("id"), 40) or "a person", "what": clean(p.get("what") or p.get("summary"), 120),
                    "at": e.get("occurred_at") if moment(e.get("occurred_at")) else None, "seq": _int(e.get("seq"))})
    return out


# standing sessions hold no work of their own: a scheduled job's (it lives on Schedules and the
# calendar, with its next run), a tracker project's index and VECTOR's own conversation. The room
# shows work only.
STANDING_KINDS = ("schedule", "tracker", "assistant")


def is_work(s):
    """A session the room shows: not a standing one, and with a title a person can read."""
    return isinstance(s, dict) and str(s.get("kind") or "") not in STANDING_KINDS and bool(clean(s.get("title"), 120))


# ------------------------------------------------------------------ a ticket in plain words
# The person-facing reading of a session (the board's card and ticket page; FIELDS.md in the
# readable-board notes). The ticket's own fields win when the writer sent them (work.plain_title,
# work.what, work.why, snapshot.plain, snapshot.ask, review.verdict.points); until then each is
# derived here from what the store holds, in fixed words: never a model, never the ledger's raw
# phrase, never a label or rule name.

_TICK = re.compile(r"`([^`]{0,200})`")
_LEAD_PATH = re.compile(r"^(?:in|at)\s+[^\s,]*[/.][^\s,]*,\s*", re.I)
_PATH = re.compile(r"`?([A-Za-z0-9_.~-]+(?:/[A-Za-z0-9_.-]+)+(?::\d+)?)`?")
_TAG = re.compile(r"^\[(ok|new|prior)\]\s*", re.I)
POINT_STATUS = {"ok": "fixed", "new": "new", "prior": "still_open"}
CHOICE_KINDS = ("retry", "retry_narrow", "handoff", "drop", "accept", "decline", "run_again", "pause_job", "answer")
# the ledger's working phrases, as a person says them
_PLAIN_PHRASE = (
    (re.compile(r"^queued · no free work slot", re.I), "Waiting for a free work slot."),
    (re.compile(r"^checking the change · fix round (\d+) of (\d+)", re.I), r"Checking the fix for what the review found (round \1 of \2)."),
    (re.compile(r"^writing · fix round (\d+) of (\d+)", re.I), r"Fixing what the review found (round \1 of \2)."),
    (re.compile(r"^writing", re.I), "Writing the change."),
    (re.compile(r"^reviewing", re.I), "The reviewer is checking it."),
    (re.compile(r"^starting", re.I), "Starting."),
    (re.compile(r"^opening the pull request", re.I), "Opening the pull request."),
    (re.compile(r"^checks running", re.I), "Checks are running on the change."),
    (re.compile(r"^merging", re.I), "Approved; merging now."),
    (re.compile(r"^merged", re.I), "Merged."),
    (re.compile(r"^not merged · (.+)", re.I), r"Closed without merging: \1."),
    (re.compile(r"^queued", re.I), "Queued."),
)


def untick(text):
    """Back-ticked words as plain words: `agent-ready` → agent-ready."""
    return _TICK.sub(r"\1", text or "")


def sentence(text, limit=200):
    """Text cut at a sentence or clause end inside `limit`, never mid-word, never with a dangling
    "…" after a back-tick."""
    t = " ".join(untick(clean(text, 4 * limit)).split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for mark in (". ", "; ", ": ", ", "):
        i = cut.rfind(mark)
        if i > limit // 3:
            return cut[:i].rstrip(",;: ") + "."
    return cut[:cut.rfind(" ")].rstrip(",;: ") + "…"


def plain_title(session, title):
    w = session.get("work") if isinstance(session.get("work"), dict) else {}
    own = clean(w.get("plain_title"), 80)
    return own or sentence(title, 120).rstrip(".")


def plain_phrase(phrase):
    """The ledger's phrase in a person's words, for a lane that isn't Needs you."""
    p = untick(clean(phrase, 300))
    for rx, words in _PLAIN_PHRASE:
        m = rx.match(p)
        if m:
            return m.expand(words).rstrip(".") + "."
    return sentence(p, 120)


# ------------------------------------------------------------------ where a session's work is
# The phase: one word for what a session is doing, from the store's own fields (the lane, the
# ledger's phrase, who moves next, the session's kind and its attempt's mode). The board's station
# draws a ghost at the place for its phase (board/web/lib/station/phases.ts); a phase this list
# doesn't have is never sent, and the station draws anything it doesn't know as unknown.
PHASES = ("preparing", "writing", "fixing", "checks", "review", "merging", "scheduled", "lead", "waiting", "asks",
          "stuck", "elsewhere", "done", "unknown")
# the ledger's working phrases (agents' feed.py working_words and waiting_words), first match wins
_PHASE_OF = (
    (re.compile(r"^(?:reviewing|second review)\b", re.I), "review"),
    (re.compile(r"^merging\b", re.I), "merging"),
    (re.compile(r"^(?:checks running|waiting for checks|checking the change)\b", re.I), "checks"),
    (re.compile(r"^fixing\b|\bfix round\b", re.I), "fixing"),
    (re.compile(r"^(?:writing|working|opening the pull request)\b", re.I), "writing"),
    (re.compile(r"^starting\b", re.I), "preparing"),
    (re.compile(r"^(?:queued|waiting|size check|split)\b", re.I), "waiting"),
    (re.compile(r"^(?:merged|not merged)\b", re.I), "done"),
)


def phase_of(lane=None, phrase=None, next_actor=None, kind=None, mode=None):
    """The phase of one session (PHASES) from the store's raw fields. A scheduled job's run is
    `scheduled`, VECTOR's own session `lead`, a person's own or a machine job's `elsewhere` (it
    runs on someone's computer, not on the shift); then the lane, then the phrase. Anything else
    is `unknown`, never a guess."""
    kind, lane = str(kind or ""), str(lane or "").lower()
    if kind == "schedule":
        return "scheduled"
    if kind == "assistant":
        return "lead"
    if kind in ("interactive", "machine_job"):
        return "elsewhere"
    if lane in ("needs_you", "needs you", "proposed"):
        # stopped for a decision (the feed's "Stuck · …" or "Blocked · …"), or anything else that waits on a person
        return "stuck" if re.match(r"(?:stuck|blocked)\b", untick(clean(phrase, 200)), re.I) else "asks"
    if lane in ("done", "finished", "merged", "closed"):
        return "done"
    if kind == "review" or mode == "review":
        return "review"
    p = untick(clean(phrase, 200))
    for rx, word in _PHASE_OF:
        if rx.search(p):
            return "fixing" if word == "writing" and mode == "fix" else word
    if lane == "waiting" or next_actor in ("quota", "schedule"):
        return "waiting"
    return "unknown"


def phase_steps(kind, evs, limit=40):
    """A session's phases through its events, oldest first: [{"at", "phase"}], one per change.
    From each state.changed (its lane, phrase and who moves next, with the running attempt's
    mode), and the merge or close that ended it. For a replay of the day."""
    out, mode = [], None
    for e in evs or []:
        if not isinstance(e, dict) or not moment(e.get("occurred_at")):
            continue
        t, p = e.get("type"), e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if t == "attempt.started":
            mode = str(p.get("mode") or "") or None
            continue
        if t == "state.changed":
            ph = phase_of(p.get("lane"), p.get("phrase"), p.get("next_actor"), kind, mode)
        elif t in ("pr.merged", "pr.closed"):
            ph = "done"
        else:
            continue
        if not out or out[-1]["phase"] != ph:
            out.append({"at": e["occurred_at"], "phase": ph})
    return out[-limit:]


_PLAIN_WHY = (
    (re.compile(r"^stuck\s*·\s*the reviewer (?:has )?turned (?:it )?down (\d+) (?:attempts|times)", re.I), r"The reviewer turned down \1 tries."),
    (re.compile(r"^stuck\s*·\s*no pull request", re.I), "The ghost stopped without making a change."),
    (re.compile(r"^stuck\s*·\s*", re.I), "Stuck: "),
)


def plain_why(text):
    """Why something needs a person, from the ledger's words: "Stuck · The reviewer has turned down
    2 attempts at this issue since `agent-ready` went on; …" → "The reviewer turned down 2 tries."."""
    t = untick(clean(text, 400))
    for rx, words in _PLAIN_WHY:
        m = rx.match(t)
        if m:
            if words.endswith(": "):
                out = sentence(words + t[m.end():], 160)
            else:
                return m.expand(words)
            break
    else:
        out = sentence(t, 160)
    return out if not out or out[-1] in ".?!…" else out + "."


SEVERITIES = ("blocking", "should", "nit")
OPEN_POINT = ("new", "still_open", "open")


def point_severity(status, given, blocked):
    """How serious a point is, apart from whether it's fixed: the gate's own `severity` when it sent
    one; else blocking for a point still open in a review that sent the change back, and should for
    the rest. A pass is no finding, so it has none (the store's contract: "none for a pass")."""
    if given in SEVERITIES:
        return given
    if status == "passed":
        return ""
    return "blocking" if blocked and status in OPEN_POINT else "should"


def verdict_points(p, limit=6):
    """A review's notes as readable points: [{"status": fixed|new|still_open|passed|open,
    "severity": blocking|should|nit|"", "text", "where"}]. The gate's own `points` when it sent
    them; else its Markdown `reasons` split on bullets."""
    blocked = str(p.get("verdict") or "").lower() in BLOCKING
    own = p.get("points") if isinstance(p.get("points"), list) else None
    if own:
        out = []
        for x in own[:limit]:
            if not isinstance(x, dict) or not clean(x.get("plain")):
                continue
            status = x.get("status") if x.get("status") in ("fixed", "new", "still_open", "passed") else "open"
            out.append({"status": status, "severity": point_severity(status, x.get("severity"), blocked),
                        "text": clean(x.get("plain"), 240), "where": clean(x.get("where"), 120)})
        return out
    raw = p.get("reasons") or p.get("note") or p.get("summary") or ""
    if not isinstance(raw, str):
        return []
    out = []
    for part in re.split(r"(?:^|\n)\s*[-*]\s+", raw):
        part = " ".join(part.split())
        if not part:
            continue
        m = _TAG.match(part)
        status = POINT_STATUS[m.group(1).lower()] if m else "open"
        part = _TAG.sub("", part)
        where = ""
        pm = _PATH.search(part)
        if pm:
            where = clean(pm.group(1), 120)
        text = _LEAD_PATH.sub("", untick(part))
        lead = _PATH.match(text)
        if lead:                                   # a point that opens on a path names the file only
            text = lead.group(1).rsplit("/", 1)[-1].split(":")[0] + text[lead.end():]
        else:
            text = text[:1].upper() + text[1:]
        text = sentence(text, 240)
        if text:
            out.append({"status": status, "severity": point_severity(status, None, blocked), "text": text, "where": where})
        if len(out) >= limit:
            break
    return out


def _attempt_spans(evs):
    """Each attempt's events: [(attempt number, [events])], in order. Events before the first
    attempt belong to none."""
    spans, cur = [], None
    for e in evs:
        if e.get("type") == "attempt.started":
            cur = (len(spans) + 1, [])
            spans.append(cur)
        elif cur:
            cur[1].append(e)
    return spans


def times(n):
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def review_words(counts):
    """How the reviews went, in the words the card, the summary and the facts all use (one count,
    `sent_back`: each review that sent the change back): "Reviewed 4 times and sent back 3 times"."""
    if not counts["reviews"]:
        return ""
    return f"Reviewed {times(counts['reviews'])}" + (f" and sent back {times(counts['sent_back'])}" if counts["sent_back"] else "")


def sent_back_line(last, points, lead="The last review sent it back"):
    """"The last review sent it back: <its first open point>." when the newest review sent the change
    back and left a point open; else "". The full review is the ticket page's reviewer's notes."""
    if not last or str(last.get("verdict") or "").lower() not in BLOCKING:
        return ""
    open_points = [p for p in points if p["status"] in OPEN_POINT]
    if not open_points:
        return ""
    # the problem in plain words first: a point that opens on a source file's name ("lock.rs drops…")
    # goes after one that says it as a person would; the file is on the ticket page's notes
    names_file = lambda p: bool(p["where"]) and p["text"].split(" ", 1)[0] == p["where"].rsplit("/", 1)[-1].split(":")[0]
    open_points.sort(key=names_file)
    first = sentence(open_points[0]["text"], 140).rstrip(".…")
    word = first.split(" ", 1)[0]
    if word == "A" or (word != "I" and word[1:].islower()):       # "The confirm…" → "the confirm…"; "REDLINE" stays
        first = first[:1].lower() + first[1:]
    more = len(open_points) - 1
    return f"{lead}: {first}" + (f" ({more} more point{' is' if more == 1 else 's are'} still open)." if more else ".")


def story_counts(full, evs):
    verdicts = [e.get("payload") or {} for e in evs if e.get("type") == "review.verdict"]
    turned = sum(1 for _, span in _attempt_spans(evs)
                 if any(e.get("type") == "review.verdict" and str((e.get("payload") or {}).get("verdict", "")).lower() in BLOCKING
                        for e in span))
    return {"tries": max(len(full.get("attempts") or []), sum(1 for e in evs if e.get("type") == "attempt.started")),
            "reviews": len(verdicts), "turned_down": turned,
            "sent_back": sum(1 for v in verdicts if str(v.get("verdict", "")).lower() in BLOCKING)}


def _latest_verdict(evs):
    for e in reversed(evs):
        if e.get("type") == "review.verdict":
            return e.get("payload") if isinstance(e.get("payload"), dict) else {}
    return None


def _ref(evs, typ):
    for e in reversed(evs):
        if e.get("type") == typ:
            p = e.get("payload") or {}
            if p.get("display") or p.get("url"):
                return {"display": clean(str(p.get("display") or "").rsplit("/", 1)[-1], 40), "url": link(p.get("url"))}
    return None


def ask_of(r, counts, short, points):
    """The question and the choices for a session in Needs you that the tick stopped. Each choice:
    {"id", "kind", "label", "does", "direction"}: `direction` is the plain sentence sent to VECTOR
    until the store takes the choice itself."""
    who = r.get("ghost") or W.who_words(None, r.get("kind") or "fleet_task")
    who = who if who != W.PLAIN_MARK else W.who_words(None, r.get("kind") or "fleet_task")
    ref = short or "it"
    open_points = [p for p in points if p["status"] in ("new", "still_open", "open")]
    if counts["turned_down"]:
        scope = (" scoped to the " + ("point" if len(open_points) == 1 else f"{len(open_points)} points")
                 + " the last review left open") if open_points else ", with a narrower brief"
        return {"question": "Try once more, or stop here?", "choices": [
            {"id": "retry_narrow", "kind": "retry_narrow", "label": "Try again, narrower",
             "does": f"{who} gets one more try{scope}. You can edit the brief first.",
             "direction": f"Try {ref} again with a narrower task{': only what the last review left open' if open_points else ''}."},
            {"id": "handoff", "kind": "handoff", "label": "Hand to the coordinator",
             "does": "The coordinator decides how to finish it and tells you.",
             "direction": f"Hand {ref} to the coordinator to finish."},
            {"id": "drop", "kind": "drop", "label": "Drop it",
             "does": "Closes the ticket and its branch. Nothing merges; you can reopen it later.",
             "direction": f"Drop {ref}: close the ticket and its branch."}]}
    return {"question": "Try again, or stop here?", "choices": [
        {"id": "retry", "kind": "retry", "label": "Try again", "does": f"{who} starts a fresh try.",
         "direction": f"Try {ref} again."},
        {"id": "handoff", "kind": "handoff", "label": "Hand to the coordinator",
         "does": "The coordinator decides how to finish it and tells you.", "direction": f"Hand {ref} to the coordinator to finish."},
        {"id": "drop", "kind": "drop", "label": "Drop it", "does": "Closes the ticket. Nothing merges; you can reopen it later.",
         "direction": f"Drop {ref}: close the ticket."}]}


def own_ask(a, ref=""):
    """The writer's own question and choices (the tick's snapshot.ask, a Command Center card's ask:
    each choice {id, label, does, kind}), or None, marked `by: "tick"`: the store's decide route
    takes exactly these (DECIDE_KINDS). A choice no route takes keeps its `direction`, the words
    VECTOR is told: the label and the ticket it's about."""
    if not isinstance(a, dict) or not clean(a.get("question")):
        return None
    choices = [{"id": clean(c.get("id"), 40) or clean(c.get("kind"), 20), "kind": c.get("kind") if c.get("kind") in CHOICE_KINDS else "answer",
                "label": clean(c.get("label"), 40), "does": clean(c.get("does"), 160),
                "direction": clean(c.get("direction"), 200) or f"{clean(c.get('label'), 40)}: {ref or 'this ticket'}."}
               for c in (a.get("choices") or [])[:4] if isinstance(c, dict) and clean(c.get("label"))]
    return {"question": clean(a.get("question"), 120), "choices": choices, "by": "tick"} if len(choices) >= 2 else None


# ------------------------------------------------------------------ the store's card and purpose line
# The store builds every card that asks the owner something in one shape (agents docs/sessions.md,
# "Cards"): what it is, why you, what was checked, its pick with why, then the choices. And each
# piece of work carries a purpose line ("Purpose"): its goal and state in at most six words each,
# and a stage the facts cap. Both are other people's words: cleaned here like the rest, text only.
STAGES = (10, 25, 50, 75, 90, 100)
STAGE_WORDS = {10: "asked", 25: "planned", 50: "being built", 75: "built", 90: "approved, waiting to merge", 100: "merged"}
_NOT_PLAIN = re.compile(r"`|https?:|\bses_|\b(?:GS|Q)-\d|#\d|[\w.-]+/[\w./-]+|\b[0-9a-f]{12,}\b|[{}<>\[\]]")


def short_words(text, words=6, limit=40):
    """A purpose line's goal or state as a screen may show it: one line, at most six words and
    forty characters, no id, path, link or code. "" otherwise (the store checks the same)."""
    t = " ".join(clean(text, 80).split())
    if not t or len(t) > limit or len(t.split(" ")) > words or _NOT_PLAIN.search(t):
        return ""
    return t


def purpose_of(p):
    """The store's purpose line, cleaned: {"goal", "state", "stage" (one of STAGES, or None),
    "stage_words", "by": facts | model}, or None."""
    if not isinstance(p, dict):
        return None
    goal, state = short_words(p.get("goal")), short_words(p.get("state"))
    if not goal and not state:
        return None
    stage = p.get("stage") if isinstance(p.get("stage"), int) and not isinstance(p.get("stage"), bool) and p.get("stage") in STAGES else None
    return {"goal": goal, "state": state, "stage": stage, "stage_words": STAGE_WORDS.get(stage, ""),
            "by": p.get("by") if p.get("by") in ("facts", "model") else "facts"}


def card_of(c, request=None):
    """The store's card, cleaned: {"what", "why_you", "checked", "pick": {"choice", "label", "why"}
    or None, "choices": [{"id", "kind", "label", "does"}]}, or None. Text only, in sentences.
    A session's choices keep only the kinds the board knows (CHOICE_KINDS). A request's
    (`request`: its option ids in the order the card's buttons have them) become the board's
    answers by their place ("option-0", kind `answer`: board/web/lib/choices.ts answerChoices, the
    acting path's answer_ask), so its pick names the button it marks. The pick is kept only when
    it is one of the choices."""
    if not isinstance(c, dict):
        return None
    what, why_you = sentence(c.get("what"), 200), sentence(c.get("why_you"), 300)
    if not what and not why_you:
        return None
    raw = [x for x in c.get("choices") or [] if isinstance(x, dict)] if isinstance(c.get("choices"), list) else []
    order = [clean(o, 40) for o in request or []][:4]
    choices, ids = [], {}
    for x in raw:
        label = clean(x.get("label"), 60 if request is not None else 40)
        if not label:
            continue
        if request is not None:
            if clean(x.get("id"), 40) not in order:
                continue
            cid, kind = f"option-{order.index(clean(x.get('id'), 40))}", "answer"
        elif x.get("kind") in CHOICE_KINDS:
            cid, kind = clean(x.get("id"), 40) or x["kind"], x["kind"]
        else:
            continue
        ids[clean(x.get("id"), 40)] = cid
        choices.append({"id": cid, "kind": kind, "label": label, "does": sentence(x.get("does"), 160)})
    choices = choices[:4]
    p = c.get("pick") if isinstance(c.get("pick"), dict) else {}
    wanted = ids.get(clean(p.get("choice"), 40)) if clean(p.get("choice"), 40) else None
    chosen = next((x for x in choices if x["id"] == wanted), None)
    pick = {"choice": chosen["id"], "label": clean(p.get("label"), 60) or chosen["label"], "why": sentence(p.get("why"), 200)} if chosen else None
    return {"what": what, "why_you": why_you, "checked": sentence(c.get("checked"), 300), "pick": pick, "choices": choices}


# The kinds of choice the store's decide route takes (POST /v1/t/{t}/sessions/{id}/decide): only
# on a card the tick asked (its snapshot.ask), which the store checks again
DECIDE_KINDS = ("retry", "retry_narrow", "handoff", "drop")
CHOICE_WORDS = {"retry": "Try again", "retry_narrow": "Try again, narrower", "handoff": "Hand to the coordinator", "drop": "Drop it",
                "accept": "Accept", "decline": "Decline", "run_again": "Run it again", "pause_job": "Pause the job"}


def choice_of(evs):
    """The latest choice a person made on this card, and what came of it (the store's choice.made
    and the tick's choice.outcome): {"kind", "state": queued | done | refused, "line", "at"}, or None."""
    made = next((e for e in reversed(evs) if e.get("type") == "choice.made"), None)
    if made is None:
        return None
    p = made.get("payload") if isinstance(made.get("payload"), dict) else {}
    cid = p.get("choice_id")
    out = next((e.get("payload") for e in reversed(evs) if e.get("type") == "choice.outcome"
                and isinstance(e.get("payload"), dict) and e["payload"].get("choice_id") == cid), None)
    state = out.get("state") if out and out.get("state") in ("done", "refused") else "queued"
    kind = p.get("choice") if p.get("choice") in CHOICE_WORDS else None
    return {"kind": kind, "state": state, "line": sentence(out.get("line"), 200) if out else "",
            "at": made.get("occurred_at") if moment(made.get("occurred_at")) else None}


_WAITING_ON = {"free_slot": "Waiting for a free work slot.", "reviewer": "Waiting for the reviewer.",
               "account_reset": "Waiting for an account's reset.", "owner": "Waiting for you.", "ghost": "Waiting for the ghost.",
               "schedule": "Waiting for its scheduled run."}


def state_line(r, full, evs, counts, points):
    """Where it stands, in everyday words. A change the newest review sent back says so first, in
    every lane but Finished, with the review's first open point: the ledger's "Checks running"
    alone would hide that the work is blocked."""
    snap = full.get("snapshot") if isinstance(full.get("snapshot"), dict) else {}
    own = clean(snap.get("plain"), 200)
    back = sent_back_line(_latest_verdict(evs), points)
    lane = r["lane"]
    if lane in ("working", "waiting") and back:
        now = own or _lane_line(r, snap, evs, counts)
        return f"{back} {now}" if now and now not in back else back
    if own:
        return own
    if lane == "needs_you" and counts["turned_down"]:
        head = review_words(counts) or "Sent back"
        found = sent_back_line(_latest_verdict(evs), points, "The last one found")
        return f"{head}. {found}" if found else head + "."
    return _lane_line(r, snap, evs, counts)


def _lane_line(r, snap, evs, counts):
    lane, phrase = r["lane"], r.get("phrase") or ""
    if lane == "needs_you":
        if re.search(r"no pull request", phrase, re.I):
            return f"Stopped without a change after {counts['tries']} tr{'ies' if counts['tries'] != 1 else 'y'}."
        return plain_why(phrase)
    if lane == "finished":
        pr = _ref(evs, "pr.merged")
        if pr and re.match(r"merged", phrase, re.I):
            return f"Merged as {pr['display']}."
    if lane == "waiting":
        nxt = r.get("next") or ""
        if snap.get("waiting_on") in _WAITING_ON:
            return _WAITING_ON[snap["waiting_on"]]
        if re.search(r"no free work slot", phrase, re.I):
            return "Waiting for a free work slot."
        if nxt:
            return f"Waiting for {nxt}."
    if re.match(r"editing\b", phrase, re.I):
        # who is editing, not a bare "Editing": a ghost by its callsign, or the person whose session it is
        who = r.get("ghost") or ""
        if who == W.PLAIN_MARK:
            who = W.who_words(None, r.get("kind") or "fleet_task")
        return "You are editing." if not who else f"{who} is editing."
    return plain_phrase(phrase) if phrase else ""


_TL_KEEP = ("session.opened", "attempt.started", "attempt.finished", "attempt.cancelled", "review.verdict", "pr.opened", "pr.merged",
            "pr.closed", "ticket.filed", "request.opened", "request.answered", "decision.recorded", "receipt.published",
            "artifact.recorded", "state.changed", "choice.made", "choice.outcome")


def timeline(full, evs, now=None, limit=14):
    """What happened, in plain lines: [{"at", "tone": ok|bad|wait|"", "text"}], oldest first.
    Review rounds in a row that each sent it back fold into one line."""
    w = full.get("work") if isinstance(full.get("work"), dict) else {}
    out = []

    def add(e, tone, text, kind=""):
        out.append({"at": e.get("occurred_at") if moment(e.get("occurred_at")) else None, "tone": tone, "text": text, "kind": kind,
                    "round": _int((e.get("payload") or {}).get("round"))})

    tries = 0
    for e in evs:
        t, p = e.get("type"), (e.get("payload") if isinstance(e.get("payload"), dict) else {})
        actor = (e.get("actor") or {}) if isinstance(e.get("actor"), dict) else {}
        if t not in _TL_KEEP:
            continue
        if t == "session.opened":
            add(e, "", "You asked for it." if w.get("origin") == "owner" else "The ticket was filed.")
        elif t == "state.changed":
            ph = str(p.get("phrase") or "")
            if re.search(r"no free work slot", ph, re.I):
                add(e, "wait", "It waited for a free work slot.")
            elif p.get("lane") == "needs_you" and not (out and out[-1]["kind"] == "stopped"):
                add(e, "wait", "Stopped: it needs your call.", "stopped")
        elif t == "attempt.started":
            tries += 1
            add(e, "", "Started." if tries == 1 else f"Try {tries} started.")
        elif t in ("attempt.finished", "attempt.cancelled"):
            oc = str(p.get("outcome") or "").lower().replace("_", " ")
            if oc:
                add(e, "ok" if oc in ("finished", "succeeded", "ok", "merged") else "bad", f"The try ended: {oc}.")
        elif t == "review.verdict":
            v = str(p.get("verdict") or "").lower()
            rnd = _int(p.get("round"))
            name = f"Review {rnd}" if rnd else "A review"
            if v in BLOCKING:
                n = len(verdict_points(p))
                prev = out[-1] if out else None
                if prev and prev["kind"] == "blocked" and rnd and prev["round"] is not None:
                    first = prev.get("first") or prev["round"]
                    prev.update(text=f"Reviews {first} to {rnd} each sent it back.", round=rnd, first=first, at=prev["at"])
                    continue
                add(e, "bad", f"{name} sent it back{f' ({n} point' + ('s' if n != 1 else '') + ')' if n else ''}.", "blocked")
            elif v in APPROVED:
                add(e, "ok", f"{name} approved it.")
            elif v == "unavailable" or p.get("error"):
                add(e, "wait", f"{name} couldn't run (not a judgement on the change).")
            else:
                add(e, "", f"{name}: {clean(v, 30).replace('_', ' ')}.")
        elif t == "pr.opened":
            pr = clean(str(p.get("display") or "").rsplit("/", 1)[-1], 40)
            add(e, "", f"Pull request {pr} opened." if pr else "A pull request opened.")
        elif t == "pr.merged":
            pr = clean(str(p.get("display") or "").rsplit("/", 1)[-1], 40)
            add(e, "ok", f"Merged as {pr}." if pr else "Merged.")
        elif t == "pr.closed":
            add(e, "bad", "The pull request was closed without merging.")
        elif t == "ticket.filed":
            title = sentence(p.get("title"), 100)
            add(e, "", f"A follow-up was filed: {title}" + ("" if title.endswith(".") else ".") if title else "A follow-up ticket was filed.")
        elif t == "request.opened":
            add(e, "wait", "The ghost asked a question.")
        elif t == "request.answered":
            add(e, "ok", "The question was answered.")
        elif t == "choice.made":
            word = CHOICE_WORDS.get(p.get("choice"))
            add(e, "", f"You chose: {word}." if word else "A choice was made on the card.")
        elif t == "choice.outcome":
            line = sentence(p.get("line"), 200)
            add(e, "ok" if p.get("state") == "done" else "bad", line or ("Done." if p.get("state") == "done" else "Refused."))
        elif t == "decision.recorded" and actor.get("kind") == "person":
            add(e, "", f"{who_of(actor.get('name'), 24) or who_of(actor.get('id'), 24) or 'Someone'} decided: {sentence(p.get('summary') or p.get('what'), 120)}")
        elif t == "receipt.published":
            add(e, "ok", receipt_label(p).capitalize() + ".")
        elif t == "artifact.recorded":
            add(e, "", f"Attached {clean(p.get('name'), 60) or 'a file'}.")
    for x in out:
        x.pop("first", None)
    return [{"at": x["at"], "tone": x["tone"], "text": x["text"]} for x in out][-limit:]


_GH_REPO = re.compile(r"^(https://github\.com/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100})/(?:issues|pull|tree|compare|commit)/")
_BRANCH = re.compile(r"[A-Za-z0-9._/-]{1,120}")


def change_links(full, evs):
    """(pr, branch): the change itself, so "The change" links to it and not only to its ticket. The
    pull request (merged, else opened), its address from the session's provider refs when the
    event had none; with no pull request, the branch the store names (a pr event's `branch`, or a
    ref the session holds of kind branch) as a compare page on the ticket's repository. Each
    {"display", "url"} or None."""
    refs = [x for x in full.get("provider_refs") or [] if isinstance(x, dict)]
    refs += [e.get("payload") for e in evs if e.get("type") == "ref.added" and isinstance(e.get("payload"), dict)]
    urls = [link(x.get("url")) for x in refs]
    pr = _ref(evs, "pr.merged") or _ref(evs, "pr.opened")
    if pr and not pr["url"]:
        n = pr["display"].rsplit("#", 1)[-1]
        if n.isdigit():
            pr["url"] = next((u for u in urls if re.search(rf"/pull/{n}$", u)), "")
    if pr:
        return pr, None
    base = next((m.group(1) for m in (_GH_REPO.match(u) for u in urls) if m), "")
    name, url = "", ""
    for e in reversed(evs):
        b = (e.get("payload") or {}).get("branch") if isinstance(e.get("payload"), dict) else None
        if isinstance(b, str) and _BRANCH.fullmatch(b):
            name = b
            break
    ref = next((x for x in reversed(refs) if str(x.get("native_kind") or x.get("kind") or "") == "branch"
                or re.search(r"/(?:tree|compare)/", str(x.get("url") or ""))), None)
    if ref:
        u = link(ref.get("url"))
        m = re.search(r"/(?:tree|compare)/(?:[^/.]+\.\.\.)?(.+)$", u)
        name = name or (m.group(1) if m else clean(ref.get("native_id"), 120))
        url = u if "/compare/" in u else ""
        base = base or (_GH_REPO.match(u).group(1) if _GH_REPO.match(u) else "")
    if not name or not _BRANCH.fullmatch(name):
        return None, None
    url = url or (link(f"{base}/compare/{urllib.parse.quote(name, safe='/')}") if base else "")
    return None, ({"display": name, "url": url} if url else None)


def story(r, full, evs, short="", listed=None):
    """The person-facing reading of one room row: {"plain_title", "plain", "ask", "card",
    "purpose", "counts", "points", "verdict", "timeline", "change", "checks", "files", "what",
    "why"}. `card` and `purpose` are the store's (the session's detail, else its list row
    `listed`), cleaned; null from an older store, and the board keeps its own words then."""
    full = full or {}
    listed = listed if isinstance(listed, dict) else {}
    evs = [e for e in evs or [] if isinstance(e, dict)]
    counts = story_counts(full, evs)
    last = _latest_verdict(evs)
    points = verdict_points(last) if last else []
    w = full.get("work") if isinstance(full.get("work"), dict) else {}
    snap = full.get("snapshot") if isinstance(full.get("snapshot"), dict) else {}
    ask = card = None
    if r["lane"] == "needs_you" and not _int(r.get("open_requests")):
        ask = own_ask(snap.get("ask"), short) or ask_of(r, counts, short, points)
        card = card_of(full.get("card") or listed.get("card"))
    verdict = None
    if last:
        v = str(last.get("verdict") or "").lower()
        verdict = {"round": _int(last.get("round")), "word": "sent back" if v in BLOCKING else "approved" if v in APPROVED
                   else "couldn't run" if v == "unavailable" or last.get("error") else clean(v, 30).replace("_", " "),
                   "url": link(last.get("url"))}
    receipt = next((e.get("payload") or {} for e in reversed(evs) if e.get("type") == "receipt.published"), None)
    checks = [{"name": sentence(v.get("name") or v.get("check") or v.get("what"), 80), "ok": v.get("outcome") == "passed"}
              for v in ((receipt or {}).get("verification") or [])[:12]
              if isinstance(v, dict) and v.get("outcome") in ("passed", "failed")]
    checks.sort(key=lambda c: c["ok"])
    decisions = [{"what": sentence(p.get("what"), 160), "why": sentence(p.get("why"), 160)}
                 for p in (e.get("payload") or {} for e in evs if e.get("type") == "decision.recorded"
                           and ((e.get("actor") or {}).get("kind") != "person"))
                 if isinstance(p, dict) and clean(p.get("what"))][-4:]
    issue = next(({"display": clean(x.get("display"), 60).rsplit("/", 1)[-1], "url": link(x.get("url"))}
                  for x in full.get("provider_refs") or [] if isinstance(x, dict) and "/issues/" in str(x.get("url") or "")), None)
    files = [{"name": clean(p.get("name"), 80), "kind": clean(p.get("kind"), 20), "bytes": _int(p.get("bytes"))}
             for p in (e.get("payload") or {} for e in evs if e.get("type") == "artifact.recorded") if isinstance(p, dict)][-12:]
    contract = next((e.get("payload") or {} for e in reversed(evs) if e.get("type") == "contract.recorded"), {})
    done_means = next((sentence(ln, 200) for ln in str(contract.get("text") or "").splitlines()
                       if ln.strip() and not ln.lstrip().startswith(("#", "-", "*"))), "")
    pr, branch = change_links(full, evs)
    # what changed, for the summary: the pull request's own plain summary, else what the ghost
    # decided last (and why), both as the store recorded them
    opened = next((e.get("payload") or {} for e in reversed(evs) if e.get("type") == "pr.opened"), {})
    summary = sentence(opened.get("plain_summary"), 300) if isinstance(opened, dict) else ""
    return {"plain_title": plain_title(full, r["title"]), "plain": state_line(r, full, evs, counts, points), "ask": ask,
            "card": card, "purpose": purpose_of(full.get("purpose") or listed.get("purpose")),
            "choice": choice_of(evs),
            "counts": counts, "said": review_words(counts), "points": points, "verdict": verdict, "timeline": timeline(full, evs),
            "change": {"pr": pr, "branch": branch, "issue": issue, "decisions": decisions, "done_means": done_means,
                       "what": summary or (decisions[-1]["what"] if decisions else ""),
                       "why": "" if summary else (decisions[-1]["why"] if decisions else "")},
            "checks": checks, "files": files, "what": clean(w.get("what"), 300), "why": clean(w.get("why"), 300)}


def room(src, tenant, detail=30, now=None):
    """One company's room for the Lab board: its work sessions by who moves next, each with its
    last event, top finding, proof, who answered it and (for Depth) its attempts and links; the
    proof shelf; and every answered decision with its attribution. Standing sessions (a scheduled
    job's, a tracker's, VECTOR's) and untitled ones are left out and counted in `set_aside`.
    Reads the store's sessions, then the newest `detail` work sessions' events."""
    now = now or datetime.now(timezone.utc)
    every = [s for s in src.sessions(tenant, limit=100) if isinstance(s, dict) and s.get("session_id")]
    sessions = [s for s in every if is_work(s)]
    scheduled = sum(1 for s in every if s.get("kind") == "schedule")
    set_aside = {"schedules": scheduled, "other": len(every) - len(sessions) - scheduled}
    view = shift_view(sessions, now=now)
    listed = {str(s.get("session_id")): s for s in sessions}
    full_of = {}
    for r in view["rows"][:detail]:
        try:
            full = src.session(tenant, r["id"])
            evs = src.events(tenant, r["id"]).get("events") or []
        except ShiftError:
            continue
        full_of[r["id"]] = (full, evs)
    lanes, shelf, answered = [], [], []
    for lane in view["lanes"]:
        rows = []
        for r in lane["rows"]:
            full, evs = full_of.get(r["id"], ({}, []))
            last = event_line(evs[-1], now) if evs else None
            proof = proof_of(evs)
            ans = answered_of(evs)
            row = {k: r[k] for k in ("id", "short", "title", "lane", "phrase", "next", "ghost", "kind", "last_seq")}
            row.update(updated_at=r["updated_at"].strftime("%Y-%m-%dT%H:%M:%SZ") if r["updated_at"] else None,
                       route=route(tenant, r["id"]), finding=top_finding(full, evs) if full else None,
                       last_event={k: last[k] for k in ("verb", "text", "who", "seq")} | {"at": evs[-1].get("occurred_at")}
                       if last else None, proof=proof, answered=ans[0] if ans else None,
                       attempts=[{k: a.get(k) for k in ("mode", "engine", "outcome", "started_at", "ended_at")}
                                 for a in (full.get("attempts") or [])[-5:] if isinstance(a, dict)],
                       refs=[{"display": clean(x.get("display"), 60), "url": link(x.get("url"))}
                             for x in (full.get("provider_refs") or [])[:6] if isinstance(x, dict)],
                       places=[{"label": p["label"], "open": p["open"] if p["open"].startswith("http") else ""}
                               for p in places(full)] if full else [])
            row.update(story(r, full, evs, r["short"], listed.get(r["id"])))
            # its phases through the day, for the station's replay (the events this room read)
            row["phases"] = phase_steps(r["kind"], evs)
            # the proof shelf's sealed editions: metadata only (the board's reader never gets an
            # item, an audience or a link)
            eds = []
            if (r["lane"] == "finished" and proof) or has_files(evs):
                try:
                    eds = [e for e in src.editions(tenant, r["id"]) if e.get("state") == "sealed"
                           and (moment(e.get("expires_at")) is None or moment(e.get("expires_at")) > now)]
                except ShiftError:
                    eds = []
            row["editions"] = [{"number": _int(e.get("number")), "items": _int(e.get("items")) if not isinstance(
                e.get("items"), list) else len(e["items"]), "note": clean(e.get("note"), 120),
                "sealed_at": e.get("sealed_at") if moment(e.get("sealed_at")) else None,
                "expires_at": e.get("expires_at") if moment(e.get("expires_at")) else None,
                "published": bool(e.get("published") is True or (isinstance(e.get("published"), dict)
                                                                 and e["published"].get("state") == "live"))}
                for e in eds[:6]]
            rows.append(row)
            if (r["lane"] == "finished" and proof) or row["editions"]:
                shelf.append(row)
            for a in ans:
                answered.append(dict(a, short=r["short"], title=r["title"], route=row["route"]))
        lanes.append({"id": lane["id"], "title": lane["title"], "rows": rows})
    answered.sort(key=lambda a: a.get("at") or "", reverse=True)
    try:
        reqs = src.requests(tenant, "open")
    except ShiftError:
        reqs = []                                  # an older store: the room without them
    raw_req = {clean(x.get("short_id"), 16): x for x in reqs if isinstance(x, dict)}

    def asked_at(short):
        """When it was asked: the record's own time, else its request.opened in the session's events."""
        x = raw_req.get(short) or {}
        for k in ("created_at", "opened_at"):
            if moment(x.get(k)):
                return x[k]
        for _, evs in full_of.values():
            for e in evs:
                p = e.get("payload") if isinstance(e, dict) and isinstance(e.get("payload"), dict) else {}
                if e.get("type") == "request.opened" and p.get("short_id") == short and moment(e.get("occurred_at")):
                    return e["occurred_at"]
        return None

    def card_for(v):
        """The store's card for a request: its full record has it (a list row doesn't), read once
        per open request; an older store's has none, and the card keeps its own words."""
        x = raw_req.get(v["short"]) or {}
        if "card" not in x:
            try:
                x = src.request(tenant, v["short"]) or {}
            except ShiftError:
                x = {}
        return card_of(x.get("card") if isinstance(x, dict) else None, request=[o["id"] for o in v["options"]])

    requests = [{"short": v["short"], "word": v["word"], "reserved": v["reserved"], "question": v["question"], "asked_at": asked_at(v["short"]),
                 "card": card_for(v),
                 "scope": v["scope"], "cost": v["cost"], "audience": v["audience"], "asked_by": v["asked_by"],
                 "short_session": v["short_session"], "expires_at": datetime.fromtimestamp(
                     v["expires_at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if v["expires_at"] else None,
                 "options": [o["label"] for o in v["options"]], "route": route(tenant, v["session_id"], request=v["short"])
                 if v["session_id"] else None, "answer": ANSWER_ELSEWHERE}
                for v in requests_view(reqs, now)[:12]]     # never `detail`: the board's reader can't see it
    return {"tenant": tenant, "headline": view["headline"], "stopped": source_words(src.sources(tenant), now),
            "counts": {k: v for k, v in view["counts"].items() if k != "unread"},
            "lanes": lanes, "shelf": shelf[:12], "answered": answered[:12], "requests": requests,
            "ghosts": ghost_cards(view["rows"]), "set_aside": set_aside}


# ------------------------------------------------------------------ the Command Center's picture
CC_SECTIONS = (("needs_you", "Needs you", "Requests, a job VECTOR drafted, failed jobs, stuck work and proposals: "
                                         "only you can move these on"),
               ("now", "Going on now", "Ghosts at work right now, and how long each has been at it"),
               ("upcoming", "Coming up", "Scheduled jobs and deadlines, today and this week"),
               ("done", "Done since you last looked", "Merges, digests and findings you haven't read yet"))
CC_VIEWS = ("command", "calendar", "crew")
CAL_VIEWS = ("day", "week", "month")


def command_view(doc, now=None):
    """A Command Center answer as every screen shows it: {companies (in order), needs, now,
    upcoming, today, done, counts, stale}: the items as bromigos_ghostwords' views."""
    now = time.time() if now is None else now
    cos = W.companies_of(doc)
    needs = [W.need_view(i, cos, now) for i in doc.get("needs_you") or [] if isinstance(i, dict)]
    ups = [W.calendar_view(i, cos) for i in doc.get("upcoming") or [] if isinstance(i, dict)]
    today = W.day_key(now)
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    stale = []
    for slug, rows in (doc.get("sources") or {}).items() if isinstance(doc.get("sources"), dict) else ():
        for src in rows if isinstance(rows, list) else []:
            if isinstance(src, dict) and src.get("adapter") == "feed" and (W.moment(src.get("stale_after")) or now + 1) < now:
                stale.append(slug)
    return {"companies": list(cos.values()), "by_slug": cos, "needs": needs,
            "now": [W.now_view(i, cos, now) for i in doc.get("now") or [] if isinstance(i, dict)],
            "upcoming": ups, "today": [v for v in ups if v["at"] and W.day_key(v["at"]) == today],
            "done": [W.done_view(i, cos, now) for i in doc.get("done") or [] if isinstance(i, dict)],
            "count": _int(counts.get("needs_you")) if _int(counts.get("needs_you")) is not None else len(needs),
            "stale": stale}


def command_headline(view, narrowed=False):
    """"All companies · 4 need you · 2 running"."""
    n, r = view["count"], len(view["now"])
    where = "All companies" if not narrowed else ", ".join(c["name"] for c in view["companies"]) or "No company"
    bits = [where, "nothing needs you" if not n else f"{n} need{'s' if n == 1 else ''} you"]
    if r:
        bits.append(f"{r} running")
    return " · ".join(bits)


def cal_window(view, now=None):
    """(start, end, first day of the month) on this computer's clock: today; the 7 days from
    today; or the six weeks that hold this month, Monday first."""
    now = time.time() if now is None else now
    lt = time.localtime(now)
    day = lambda d, m=lt.tm_mon: time.mktime((lt.tm_year, m, d, 0, 0, 0, 0, 0, -1))  # noqa: E731
    if view == "day":
        return day(lt.tm_mday), day(lt.tm_mday + 1), day(1)
    if view == "month":
        first = day(1)
        wd = time.localtime(first).tm_wday
        return day(1 - wd), day(1 - wd + 42), first
    return day(lt.tm_mday), day(lt.tm_mday + 7), day(1)


def cal_days(start, n):
    """n local days from `start`: [(key "2026-11-30", the day's midnight)]."""
    out = []
    lt = time.localtime(start)
    for k in range(n):
        t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + k, 0, 0, 0, 0, 0, -1))
        out.append((W.day_key(t), t))
    return out


def cal_items(doc):
    cos = W.companies_of(doc)
    return sorted((W.calendar_view(i, cos) for i in doc.get("items") or [] if isinstance(i, dict)),
                  key=lambda v: v["at"] or 0), cos


def by_day(items):
    out = {}
    for v in items:
        if v["at"]:
            out.setdefault(W.day_key(v["at"]), []).append(v)
    return out


def week_counts(items, start):
    """[{"day": "Mon", "date": 30, "key": "2026-11-30", "runs": n, "jobs": n, "failed": n,
    "deadlines": n}] for the 7 days from `start`, on this computer's clock: `runs` counts an
    hourly job's every run, `jobs` counts it once."""
    days = by_day(items)
    out = []
    for k, t in cal_days(start, 7):
        todays = days.get(k, [])
        lt = time.localtime(t)
        out.append({"day": time.strftime("%a", lt), "date": lt.tm_mday, "key": k,
                    "runs": sum((v["count"] or 1) for v in todays if v["kind"] != "deadline"),
                    "jobs": sum(1 for v in todays if v["kind"] != "deadline"),
                    "failed": sum(1 for v in todays if v["state"] in ("failed", "missed")),
                    "deadlines": sum(1 for v in todays if v["kind"] == "deadline")})
    return out
