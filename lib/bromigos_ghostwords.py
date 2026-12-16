"""bromigos_ghostwords: the faces and words every ghost surface shares (docs/ghosts.md).

`bromigos ghosts`, the desktop's shift, the lab console's SHIFT tab and the Lab board all say a
ghost's name, a request's category, its cost and who answered it the same way, from here. It is
the standard library only, so the lab console (bromigos-lab) carries a copy of its own
(bromigos_homelab/ghostwords.py, the same file) and needs no bromigos-core.

Faces. A session's `ghost` is `{id, roster, assigned_by, identity_version}`. Every ghost is one of
the cast below, shown "Job · Name" ("Builder · Max") and called by its job (`@builder`). An old
lore callsign a record still carries is shown as the new ghost of its old role. A record that
names no ghost of the cast is a bug upstream: a screen shows the ghost its job or session kind
implies, and logs the gap; never "a ghost", and never an id it doesn't know.

Requests. A ghost (or the lead) can ask a person to decide something. The category is a fixed
word chosen here, never the ghost's own text; money, arming, funds, legal terms, secrets and
sending as a person are *reserved*: only the owner answers them, and no option approves one.
"""
import logging
import re
import time
from datetime import datetime

# a record that names no ghost of the cast is logged here (an app that sets up logging sees it, the
# journal for the desktop's own); a command's output is never interrupted by it
_log = logging.getLogger("bromigos.ghosts")
_log.addHandler(logging.NullHandler())

# The cast (docs/ghosts.md): every ghost is its job plus one short, normal name, shown "Job · Name"
# and called by its job (@builder). The same data as desktop/art/ghosts/cast.json (the agents
# repository's ghosts/cast.json), written here by tools/ghost-cast/sync.py; tests/ghosts/test_cast.py
# holds the two to each other.
CAST_VERSION = 1
# id -> (job, name, handle, icon, roles); icon is a Material Symbols name, shown until a portrait lands
CAST = {
    'vector': ('Lead', 'VECTOR', '@lead', 'hub', ('lead',)),
    'builder': ('Builder', 'Max', '@builder', 'construction', ('builder', 'coder')),
    'reviewer': ('Reviewer', 'Ruth', '@reviewer', 'rate_review', ('reviewer', 'review.second')),
    'gatekeeper': ('Gatekeeper', 'Grant', '@gatekeeper', 'shield', ('gatekeeper', 'review.gate')),
    'tester': ('Tester', 'Tess', '@tester', 'science', ('tester',)),
    'scout': ('Scout', 'Skye', '@scout', 'travel_explore', ('scout',)),
    'researcher': ('Researcher', 'Ian', '@researcher', 'menu_book', ('researcher',)),
    'writer': ('Writer', 'Paige', '@writer', 'edit_note', ('writer', 'scribe', 'narrator', 'publisher')),
    'analyst': ('Analyst', 'Nate', '@analyst', 'analytics', ('analyst',)),
    'triage': ('Triage', 'Tom', '@triage', 'sort', ('triage', 'support')),
    'planner': ('Planner', 'Owen', '@planner', 'event_note', ('planner', 'producer')),
    'plan_reviewer': ('Plan Reviewer', 'Lena', '@plan-reviewer', 'fact_check', ('plan_reviewer',)),
    'architect': ('Architect', 'Hugo', '@architect', 'architecture', ('architect',)),
    'risk_reviewer': ('Risk Reviewer', 'Zoe', '@risk-reviewer', 'gpp_maybe', ('risk_reviewer',)),
    'verifier': ('Verifier', 'Vera', '@verifier', 'verified', ('verifier',)),
    'judge': ('Design Judge', 'June', '@judge', 'gavel', ('judge',)),
    'designer': ('Designer', 'Diego', '@designer', 'palette', ('designer',)),
    'artist': ('Artist', 'Iris', '@artist', 'brush', ('artist',)),
    'ci_doctor': ('CI Doctor', 'Cole', '@ci-doctor', 'build_circle', ('ci_doctor',)),
    'shift_doctor': ('Shift Doctor', 'Nina', '@shift-doctor', 'monitor_heart', ('shift_doctor',)),
    'security': ('Security', 'Kai', '@security', 'security', ('security',)),
    'archivist': ('Archivist', 'Ada', '@archivist', 'inventory_2', ('archivist',)),
    'ops': ('Ops', 'Otto', '@ops', 'settings', ('ops',)),
    'release': ('Release', 'Leo', '@release', 'rocket_launch', ('release',)),
    'meeting_host': ('Meeting Host', 'Mia', '@meeting-host', 'groups', ('meeting_host',)),
    'desk': ('Desk', 'Ben', '@desk', 'support_agent', ('desk',)),
    'mail': ('Mail', 'Ellie', '@mail', 'mail', ('mail',)),
}
# An old lore callsign a record may still carry -> the new ghost of its old role.
LEGACY = {
    'bacchus_fuze': 'judge', 'baron_corbeau': 'analyst', 'chimera': 'triage', 'colonel_rourke': 'writer',
    'deepwire': 'security', 'dynamo': 'designer', 'exo_ronin': 'writer', 'failsafe': 'ci_doctor',
    'fandroid': 'builder', 'ghost_leopard': 'scout', 'governor_voss': 'release', 'jinx': 'tester',
    'koschei': 'builder', 'lin_yao': 'archivist', 'master_flint': 'verifier', 'mimic_cuttlefish': 'tester',
    'nightshade': 'planner', 'nixie': 'ops', 'president_johnson': 'writer', 'professor_arc': 'builder',
    'redline': 'builder', 'revolver_lynx': 'reviewer', 'sable': 'planner', 'sage': 'triage',
    'sibyl': 'analyst', 'sigil': 'security', 'steel_cobra': 'planner', 'storm_ronin': 'tester',
    'tsarina': 'reviewer',
}
# A session's kind -> the ghost it wears when the record names none (a bug, logged).
KINDS = {
    'fleet_task': 'builder', 'schedule': 'ci_doctor', 'review': 'gatekeeper', 'call': 'meeting_host',
    'calendar': 'meeting_host', 'tracker': 'triage', 'release': 'release', 'pages': 'writer',
    'keeper': 'ops', 'accounts': 'ops', 'connections': 'ops', 'goals': 'planner',
    'wakes': 'vector', 'events': 'shift_doctor', 'assistant': 'vector', 'mail': 'mail',
    'desk': 'desk',
}
# The old roster's callsigns as old posts still write them -> the old id (frozen; LEGACY gives the new ghost).
LEGACY_CALLSIGNS = {
    'Bacchus Fuze': 'bacchus_fuze', 'Baron Corbeau': 'baron_corbeau', 'Chimera': 'chimera', 'Colonel Rourke': 'colonel_rourke',
    'Deepwire': 'deepwire', 'DYNAMO': 'dynamo', 'EXO-RONIN': 'exo_ronin', 'Failsafe': 'failsafe',
    'FANDROID': 'fandroid', 'GHOST LEOPARD': 'ghost_leopard', 'Governor Voss': 'governor_voss', 'JINX': 'jinx',
    'KOSCHEI': 'koschei', 'Lin Yao': 'lin_yao', 'Master Flint': 'master_flint', 'Mimic Cuttlefish': 'mimic_cuttlefish',
    'NIGHTSHADE': 'nightshade', 'Nixie': 'nixie', 'President Johnson': 'president_johnson', 'Professor Arc': 'professor_arc',
    'Redline': 'redline', 'Lynx': 'revolver_lynx', 'Sable': 'sable', 'Sage': 'sage',
    'SIBYL': 'sibyl', 'SIGIL': 'sigil', 'STEEL COBRA': 'steel_cobra', 'Storm Ronin': 'storm_ronin',
    'Tsarina': 'tsarina', 'Revolver Lynx': 'revolver_lynx',
}
# What each ghost does, in a line (`bromigos ghosts cast`).
LINES = {
    'vector': 'Runs the shift: talks with you, sizes the work and hands it out.',
    'builder': 'Builds one ticket at a time in its own worktree and opens the pull request.',
    'reviewer': 'Reads every pull request a second time and names what is wrong.',
    'gatekeeper': 'The gate review: nothing merges until it passes here.',
    'tester': 'Runs the checks for real and writes the missing tests.',
    'scout': 'Looks around our code and the outside world and reports what it found.',
    'researcher': 'Reads outside docs and projects and brings back linked answers.',
    'writer': 'Writes the docs, the manual, the site and the briefs.',
    'analyst': 'Reads the numbers: cost, headroom, what worked and what to keep.',
    'triage': 'Sorts, sizes and tidies new and stale tickets.',
    'planner': 'Turns a goal into a plan with a clear done contract.',
    'plan_reviewer': 'Checks a plan and blocks it only on a real gap.',
    'architect': 'Settles the hard design calls before anyone builds.',
    'risk_reviewer': 'A second look at anything touching money, sign-in or secrets.',
    'verifier': 'Matches every claim to what really ran.',
    'judge': 'Scores renders against the approved design; never judges its own work.',
    'designer': 'Builds screens to the approved design.',
    'artist': 'Makes 3D models, technical art and renders in Blender, and turns them into the pictures and clips we ship.',
    'ci_doctor': 'Fixes red builds, one fix at a time.',
    'shift_doctor': 'Watches the shift itself and unsticks stuck runs, queues and pipelines.',
    'security': 'Watches secrets, traffic and risky dependencies.',
    'archivist': 'Keeps handoffs, decisions and briefs filed and findable.',
    'ops': 'Changes the lab through the repo and keeps the accounts and connections up.',
    'release': 'Ships releases and writes the changelog and release notes.',
    'meeting_host': 'Greets each company call, keeps the agenda and turns it into tickets.',
    'desk': "Answers at the founders' desk: pages, asks and quick lookups.",
    'mail': 'Triages the mail: labels, filters and threads that become work.',
}
ROSTER = {gid: f"{g[0]} · {g[1]}" for gid, g in CAST.items()}   # id -> "Builder · Max"
ROLE_GHOSTS = {role: gid for gid, g in CAST.items() for role in g[4]}
IDENTITY_VERSION = f"cast-{CAST_VERSION}"
PUBLIC_ROSTERS = (None, "", "public", "cast")
PLAIN_MARK = "◇"                     # a ghost of no cast id: a mark, never its id

RESERVED = ("money", "arming", "funds", "legal", "secret", "send_as_person")
# a request's category as every screen says it: fixed words, never the ghost's text
CATEGORY_WORDS = {
    "money": "Money", "arming": "Arming", "funds": "Funds", "legal": "Legal terms", "secret": "A secret",
    "send_as_person": "Sending as you", "direction": "Direction", "scope": "Scope", "design": "Design",
    "access": "Access", "release": "Release", "data": "Data",
}
OPTION_KINDS = ("choose", "decline", "alternative", "owner_does_it")
STATES = ("open", "answered", "expired", "withdrawn")
VIA_WORDS = {"phone": "on the phone", "watch": "on the watch", "desktop": "on the desktop",
             "tui": "in the lab console", "cli": "on the command line", "bridge": "through BRODEC"}
SURFACES = ("phone", "watch", "desktop", "tui", "cli")
CURRENCY = {"USD": ("$", 2), "CAD": ("CA$", 2), "AUD": ("A$", 2), "EUR": ("€", 2), "GBP": ("£", 2),
            "JPY": ("¥", 0)}
LOCK_TEXT = "A shift needs you"      # all a locked screen ever shows
STOP_WORDS = "Stop ends the run now. The work goes to checks and review. Restart the ticket manually."


def can_stop(capability):
    """A control capability with a usable destination, here or in another app."""
    return capability.get("state") in ("available", "elsewhere") and bool(stop_destination(capability.get("open")))


def stop_destination(address):
    """Accept the same web and native destinations as the Shift controls."""
    return address if isinstance(address, str) and _CONTROL_ADDRESS.fullmatch(address) else ""


_CONTROL_ADDRESS = re.compile(r"https?://[^\s<>\"'`\x00-\x1f\x7f]{1,2000}|(?:herdr|brodec):[A-Za-z0-9_./:#-]{1,200}")


_ESCAPE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[PX^_][^\x1b]*(?:\x1b\\)?|\x1b\[[0-?]*[ -/]*[@-~]"
                     r"|\x9b[0-?]*[ -/]*[@-~]|\x1b[ -/]*[0-~]")
_BREAK = re.compile(r"[\x00-\x1f\x7f-\x9f\u0085\u2028\u2029]")
_INVISIBLE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e"
                        "\u2060-\u2064\u2066-\u206f\u3164\ufeff\uffa0\ud800-\udfff\U000e0000-\U000e007f]")
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)")
_ID = re.compile(r"[a-z0-9_]{1,40}")
_REQ = re.compile(r"req_[0-9a-z]{26}")
_Q = re.compile(r"(?i)q-([0-9]{1,9})")


def clean(text, limit=200):
    """Someone else's text, safe to show: one line, no escape or control character, nothing
    invisible, at most `limit` characters ("…" marks a cut). Never markup."""
    if text is None or isinstance(text, (dict, list, bool)):
        return ""
    text = str(text)[:8 * max(1, int(limit)) + 64]
    text = unlegacy(" ".join(_INVISIBLE.sub("", _BREAK.sub(" ", _ESCAPE.sub("", text))).split()))
    return text if len(text) <= limit else text[:max(1, limit - 1)].rstrip() + "…"


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def moment(v):
    """Seconds since the epoch from an RFC 3339 time with a zone, or None."""
    if not isinstance(v, str) or not _TIME.fullmatch(v.strip()):
        return None
    try:
        return datetime.fromisoformat(v.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ------------------------------------------------------------------ faces

_CALLSIGN_IDS = {k.lower(): v for k, v in LEGACY_CALLSIGNS.items()}


def _cast_id(gid):
    """The cast id a record's ghost id stands for: a cast id, or the new ghost of an old lore id
    or callsign (LEGACY, LEGACY_CALLSIGNS: "fandroid", "FANDROID"); None for anything else."""
    if not isinstance(gid, str):
        return None
    if _ID.fullmatch(gid) and (gid in CAST or gid in LEGACY):
        return gid if gid in CAST else LEGACY[gid]
    old = _CALLSIGN_IDS.get(" ".join(gid.split()).lower())
    return LEGACY.get(old) if old else None


# Old posts, notes and comments still name the old roster: "@FANDROID I narrowed…", "Governor Voss
# picked this up". Every surface shows the new ghost there instead, at render time; what is stored
# is never changed. Only a mention (@ and the callsign) and a callsign in one of these phrases is
# read as a name: Sage, Sable and Lynx are words too.
_OLD = "|".join(re.escape(k) for k in sorted(LEGACY_CALLSIGNS, key=len, reverse=True))
_OLD_MENTION = re.compile(rf"(?<![A-Za-z0-9_./@-])@({_OLD})(?![A-Za-z0-9_/-])", re.I) if _OLD else None   # not app@redline/branch
_OLD_BARE = re.compile(rf"(?<![A-Za-z0-9@_-])({_OLD})(?= on the shift\b| picked this up\b| asks | takes it\b)", re.I) if _OLD else None
_OLD_FROM = re.compile(rf"\b(from )({_OLD})( about\b)", re.I) if _OLD else None


def _new_name(callsign):
    gid = _cast_id(callsign)
    return ROSTER.get(gid) if gid else None


def unlegacy(text):
    """Text with every old roster callsign used as a name shown as its new ghost: "@FANDROID I
    narrowed…" is "@Builder · Max I narrowed…", "from Sable about" is "from Planner · Owen about".
    Any other word is left as it is."""
    if not isinstance(text, str) or not _OLD_MENTION or not any(c.isalpha() for c in text):
        return text
    text = _OLD_MENTION.sub(lambda m: "@" + (_new_name(m.group(1)) or m.group(1)), text)
    text = _OLD_BARE.sub(lambda m: _new_name(m.group(1)) or m.group(1), text)
    return _OLD_FROM.sub(lambda m: m.group(1) + (_new_name(m.group(2)) or m.group(2)) + m.group(3), text)


def _face_of(gid, inferred=False):
    job, name, handle, icon, roles = CAST[gid]
    return {"known": True, "id": gid, "callsign": ROSTER[gid], "job": job, "name": name, "handle": handle,
            "icon": icon, "role": roles[0], "inferred": inferred}


_WARNED = set()
_UNKNOWN = {"known": False, "id": None, "callsign": None, "job": "", "name": "", "handle": "", "icon": "",
            "role": "", "inferred": False}


def face(ghost, kind=None, role=None):
    """{"known", "id", "callsign", "job", "name", "handle", "icon", "role", "inferred"} for a
    record's `ghost` (a dict, or a bare id). `callsign` is the shown name, "Builder · Max". A cast
    id, or an old lore callsign (LEGACY: the new ghost of its old role), is known. A record that
    names no ghost of the cast is a bug upstream: when the context says which job did the work
    (`role`, a role key; else the session's `kind`) it wears that job's ghost, marked
    `inferred`, and the gap is logged; otherwise it is unknown, with no id at all."""
    if isinstance(ghost, dict):
        gid, roster = ghost.get("id"), ghost.get("roster")
    else:
        gid, roster = ghost, None
    cid = _cast_id(gid) if roster in PUBLIC_ROSTERS else None
    if cid and cid != gid:
        # an old lore callsign: the new ghost of the job it did here when the record says (its
        # role, a review seat), else of its old role in the roster
        cid = (ROLE_GHOSTS.get(role) if isinstance(role, str) else None) or (KINDS["review"] if kind == "review" else cid)
    if cid:
        return _face_of(cid)
    guess = ROLE_GHOSTS.get(role) if isinstance(role, str) else None
    guess = guess or (KINDS.get(kind) if isinstance(kind, str) else None)
    if guess:
        if (kind, role, guess) not in _WARNED:
            _WARNED.add((kind, role, guess))
            _log.warning("ghost missing on a %s record (role %s): shown as %s", kind or "?", role or "?", ROSTER[guess])
        return _face_of(guess, inferred=True)
    return dict(_UNKNOWN)


def role_word(role=None, kind=None):
    """The job word for a role key or a session kind ("Reviewer"), or ""."""
    gid = ROLE_GHOSTS.get(role) if isinstance(role, str) else None
    gid = gid or (KINDS.get(kind) if isinstance(kind, str) else None)
    if gid:
        return CAST[gid][0]
    return clean(role, 20).replace("_", " ").capitalize() if isinstance(role, str) else ""


def ghost_id(word):
    """The cast id a person names a ghost by: its handle (`@builder`, `builder`, `ci-doctor`), its id,
    its shown name ("Builder · Max"), its job ("CI Doctor") or an old lore callsign; None for none."""
    if not isinstance(word, str) or len(word) > 60:
        return None
    w = word.strip()
    for gid, (job, name, handle, _icon, _roles) in CAST.items():
        if w.lower() in (gid, handle, handle[1:], job.lower(), f"{job} · {name}".lower(), name.lower()):
            return gid
    old = w.lower().replace(" ", "_").replace("-", "_")
    return old if old in CAST else LEGACY.get(old)


def has_ghost(ghost):
    """True when a record names a ghost at all (a face or a plain mark)."""
    return bool(ghost.get("id")) if isinstance(ghost, dict) else bool(ghost)


def ghost_name(ghost, kind=None, role=None):
    """What a screen prints for a record's ghost: "Builder · Max"; for a record whose ghost is
    missing or not of the cast, the ghost its job or kind implies (face), else the job word,
    else the plain mark; "" only when the record has no ghost and no ghost's context."""
    f = face(ghost, kind, role)
    if f["known"]:
        return f["callsign"]
    if not has_ghost(ghost):
        return ""
    return role_word(role, kind) or PLAIN_MARK


def who_words(ghost, kind="fleet_task", role=None):
    """Who did it, for a sentence ("Builder · Max asks"): the ghost's name, else the job word from
    the context. Never "a ghost": a ghost's work always has a job, the fleet task's by default."""
    f = face(ghost, kind, role)
    return f["callsign"] if f["known"] else (role_word(role, kind) or CAST[KINDS["fleet_task"]][0])


def asked_by(requester, short_session="", kind="fleet_task"):
    """"Security · Kai on GS-214", "the lead on GS-3": who asked, on what. A requester of no cast
    id is the ghost its session's kind implies (who_words), never "a ghost"."""
    r = requester if isinstance(requester, dict) else {}
    if r.get("kind") == "lead":
        who = ROSTER["vector"]
    else:
        who = who_words(r.get("id") if r.get("kind") == "ghost" else None, kind, r.get("role"))
    where = clean(short_session, 16)
    return who + (f" on {where}" if where else "")


# ------------------------------------------------------------------ requests

def is_reserved(category):
    return category in RESERVED


def category_word(category):
    return CATEGORY_WORDS.get(category, "Decision")


def money(cost):
    """`{amount_minor, currency}` as words: "$24", "$24.50", "1,200 SEK". "" when there's none."""
    if not isinstance(cost, dict):
        return ""
    amount, cur = _int(cost.get("amount_minor")), clean(cost.get("currency"), 3).upper()
    if amount is None or not re.fullmatch(r"[A-Z]{3}", cur or ""):
        return ""
    sym, places = CURRENCY.get(cur, ("", 2))
    whole, part = divmod(amount, 10 ** places) if places else (amount, 0)
    num = f"{whole:,}" + (f".{part:0{places}d}" if places and part else "")
    return f"{sym}{num}" if sym else f"{num} {cur}"


def audience(aud):
    """`{count, who}` as words: "3 people: the mailing list"."""
    if not isinstance(aud, dict):
        return ""
    who, n = clean(aud.get("who"), 120), _int(aud.get("count"))
    if n is None:
        return who
    head = f"{n:,} {'person' if n == 1 else 'people'}"
    return f"{head}: {who}" if who else head


def clock(t, now=None, with_day=None):
    """"09:00" today, "Sat 09:00" within a week, "2026-12-01 09:00" further: this computer's time."""
    if t is None:
        return ""
    now = time.time() if now is None else now
    lt = time.localtime(t)
    if with_day is None:
        same = time.strftime("%Y-%m-%d", lt) == time.strftime("%Y-%m-%d", time.localtime(now))
        with_day = "" if same else ("%a " if abs(t - now) < 6 * 86400 else "%Y-%m-%d ")
    return time.strftime(f"{with_day}%H:%M", lt)


def short_ref(ref):
    """("short", "Q-41") or ("id", "req_…") for a request reference, or None."""
    t = (ref or "").strip()
    if _REQ.fullmatch(t):
        return "id", t
    m = _Q.fullmatch(t)
    return ("short", f"Q-{int(m.group(1))}") if m else None


def options_of(rec):
    out = []
    for o in (rec.get("options") if isinstance(rec.get("options"), list) else [])[:5]:
        if not isinstance(o, dict) or not isinstance(o.get("id"), str):
            continue
        out.append({"id": clean(o["id"], 40), "label": clean(o.get("label"), 120) or clean(o["id"], 40),
                    "effect": clean(o.get("effect"), 200),
                    "kind": o.get("kind") if o.get("kind") in OPTION_KINDS else "choose"})
    return out


def request_view(rec, now=None):
    """A request (a list row or the full record) as every surface shows it. Other people's text
    is cleaned; the category, cost, audience and who asked are said in fixed words."""
    rec = rec if isinstance(rec, dict) else {}
    now = time.time() if now is None else now
    cat = clean(rec.get("category"), 30)
    state = rec.get("state") if rec.get("state") in STATES else "open"
    expires = moment(rec.get("expires_at"))
    opts = options_of(rec)
    rec_id = clean(rec.get("recommendation"), 40)
    rec_label = next((o["label"] for o in opts if o["id"] == rec_id), "")
    eligible = rec.get("eligible_me")
    return {
        "request_id": clean(rec.get("request_id"), 40), "short": clean(rec.get("short_id"), 16) or "Q-?",
        "session_id": clean(rec.get("session_id"), 40), "short_session": clean(rec.get("short_session"), 16),
        "category": cat, "word": category_word(cat), "reserved": is_reserved(cat),
        "question": clean(rec.get("question"), 200) or "(no question given)",
        "detail": clean(rec.get("detail"), 1000), "scope": clean(rec.get("scope"), 200),
        "cost": money(rec.get("cost")), "audience": audience(rec.get("audience")),
        "options": opts, "recommendation": rec_id, "recommendation_label": rec_label,
        "why": clean(rec.get("why"), 300), "expires_at": expires,
        "expires": clock(expires, now) if expires else "", "expired": bool(expires and expires <= now),
        "state": state, "version": _int(rec.get("version")),
        "eligible_me": eligible if isinstance(eligible, bool) else None,
        "asked_by": asked_by(rec.get("requester"), rec.get("short_session")) if rec.get("requester")
        else (f"on {clean(rec.get('short_session'), 16)}" if rec.get("short_session") else ""),
        "resolution": rec.get("resolution") if isinstance(rec.get("resolution"), dict) else None,
    }


def because(v):
    """The one line a notice or a list row says: "Q-41 needs you: music licence, $24 · expires 09:00"."""
    bits = [v["question"]] + ([v["cost"]] if v["cost"] else [])
    tail = f" · expires {v['expires']}" if v["expires"] and v["state"] == "open" else ""
    return f"{v['short']} needs you: " + ", ".join(bits) + tail


def resolution_words(res, rec=None, now=None):
    """"Answered on the phone at 08:14: House track", from a resolution (R, or the 409's
    shorter one) and the request it answers (for the option's label)."""
    res = res if isinstance(res, dict) else {}
    via = VIA_WORDS.get(res.get("via"), "")
    at = moment(res.get("answered_at"))
    label = clean(res.get("label") or res.get("choice_label"), 120)
    if not label and rec:
        label = next((o["label"] for o in options_of(rec) if o["id"] == res.get("choice")), "")
    label = label or clean(res.get("choice"), 40)
    head = "Answered" + (f" {via}" if via else "") + (f" at {clock(at, now)}" if at else "")
    return head + (f": {label}" if label else "")


def state_words(v, now=None):
    """What happened to a request that isn't open, in one line."""
    if v["state"] == "answered":
        return resolution_words(v["resolution"], {"options": v["options"]}, now) if v["resolution"] else "Answered"
    if v["state"] == "expired":
        return "Expired with no answer. Nothing ran: expiry only ever holds."
    if v["state"] == "withdrawn":
        return "Withdrawn by whoever asked."
    return "Open" + (f" until {v['expires']}" if v["expires"] else "")


# ------------------------------------------------------------------ the Command Center
#
# Every surface opens on the Command Center: across all the companies the person belongs to,
# what needs them, what's going on now, what's coming up, and what finished since they last
# looked (the store's GET /v1/command, /v1/calendar, /v1/crew; docs/shift.md "The Command
# Center"). These are the words every surface says for its items, so the terminal, the desktop
# and the lab console agree. Titles are other people's text: cleaned here, shown as text.

NEED_KINDS = ("request", "schedule_draft", "feedback_change", "failed_run", "stuck", "proposal", "tracker_due", "intake")
NEED_WORDS = {"request": "asks you", "schedule_draft": "a job to add", "feedback_change": "a change from your feedback",
              "failed_run": "a job failed", "stuck": "stuck", "proposal": "proposed", "tracker_due": "your ticket is due",
              "intake": "a proposal in intake"}
# One glyph each, for screens that show icons over words (the hint says the word).
NEED_GLYPHS = {"request": "?", "schedule_draft": "+", "feedback_change": "~", "failed_run": "!", "stuck": "■",
               "proposal": "○", "tracker_due": "◷", "intake": "▿"}
# The company's tracker in the calendar (the store's /v1/calendar): an open ticket's due date and
# a cycle's start and end, all-day items.
CALENDAR_KINDS = ("run", "ran", "deadline", "due", "cycle_start", "cycle_end")
DONE_WORDS = {"merged": "merged", "closed": "closed", "digest": "digest", "finding": "finding", "failed": "failed"}
DONE_GLYPHS = {"merged": "✓", "closed": "×", "digest": "▤", "finding": "◎", "failed": "!"}
TIER_WORDS = {"local": "Local model", "frontier": "Frontier model", "subscription": "Plan tokens"}
TIER_HINTS = {"local": "Runs on a lab model: free", "frontier": "A frontier model through the gateway: metered",
              "subscription": "Claude on the company's accounts: uses plan tokens"}
TOOL_WORDS = {"github-read": "GitHub", "web": "the web", "lab-read": "the lab's numbers", "tracker-read": "the tracker"}
RUN_STATES = ("planned", "paused", "running", "filed", "failed", "missed", "due", "overdue")
RUN_WORDS = {"planned": "planned", "paused": "paused", "running": "running", "filed": "filed", "failed": "failed",
             "missed": "missed", "due": "due", "overdue": "overdue"}
ROLE_WORDS = {role: CAST[gid][0] for role, gid in ROLE_GHOSTS.items()}   # a role key -> its job word
DIRECTION_HINT = "Tell VECTOR: do X, pause a job, tell GS-12 something"


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def companies_of(doc):
    """{slug: {"slug", "name", "role", "color"}} from a Command Center answer's `companies`, in
    its order. `color` is an index 0 to 7 into the surface's own palette (the store sends no
    colours); a company with none takes its place in the list."""
    out = {}
    rows = doc.get("companies") if isinstance(doc, dict) and isinstance(doc.get("companies"), list) else []
    for n, c in enumerate(rows):
        if not isinstance(c, dict) or not isinstance(c.get("slug"), str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", c["slug"]):
            continue
        color = _int(c.get("color"))
        out[c["slug"]] = {"slug": c["slug"], "name": clean(c.get("name"), 24) or c["slug"],
                          "role": c.get("role") if c.get("role") in ("owner", "member", "viewer") else "viewer",
                          "color": color % 8 if color is not None else n % 8}
    return out


def chip(companies, slug):
    """A company's chip: {"slug", "name", "color", "role"}. A slug the answer didn't list is
    still drawn (its own slug, the last colour), never dropped."""
    got = (companies or {}).get(slug)
    if got:
        return got
    s = clean(slug, 24) or "?"
    return {"slug": s, "name": s, "color": 7, "role": "viewer"}


def reads_words(tools):
    names = [TOOL_WORDS.get(t, clean(t, 20)) for t in (tools if isinstance(tools, list) else []) if isinstance(t, str)]
    return ", ".join(n for n in names if n) or "nothing"


def writes_words(may_file, auto_start=False):
    """"digest only", "up to 3 tickets", "up to 3 tickets, starts ghosts"."""
    n = _int(may_file) or 0
    if n <= 0:
        return "digest only"
    out = f"up to {n} ticket{'' if n == 1 else 's'}"
    return out + (", starts ghosts" if auto_start else "")


def tier_words(tier):
    return TIER_WORDS.get(tier, "Plan tokens")


def span_words(seconds):
    """"22 min", "3 h", "2 days": how long something has been going."""
    s = max(0, int(seconds or 0))
    if s < 3600:
        return f"{max(1, s // 60)} min"
    if s < 86400:
        return f"{s // 3600} h"
    return f"{s // 86400} day{'' if s // 86400 == 1 else 's'}"


def until_words(seconds):
    """"in 40 min", "in 5 h", "in 2 days", or "passed"."""
    if seconds is None:
        return ""
    if seconds <= 0:
        return "passed"
    return "in " + span_words(seconds)


_SESSION_KINDS = frozenset(KINDS) | {"machine_job", "interactive"}


def _kind_of(item):
    """A Needs-you, Now or Done item's session kind, for a ghost the record failed to name: its
    `session_kind`, its `kind` when that is a session's, a schedule's run, else a fleet task."""
    for k in (item.get("session_kind"), item.get("kind")):
        if k in _SESSION_KINDS:
            return k
    return "schedule" if item.get("schedule_id") else "fleet_task"


def need_view(item, companies=None, now=None):
    """A Needs-you item as every surface shows it."""
    item = item if isinstance(item, dict) else {}
    now = time.time() if now is None else now
    kind = item.get("kind") if item.get("kind") in NEED_KINDS else "stuck"
    req = item.get("request") if isinstance(item.get("request"), dict) else None
    due = moment(item.get("due_at"))
    sched = item.get("schedule") if isinstance(item.get("schedule"), dict) else None
    view = {
        "company": chip(companies, item.get("company")), "kind": kind, "word": NEED_WORDS[kind],
        "glyph": NEED_GLYPHS[kind], "urgency": max(0, min(3, _int(item.get("urgency")) or 0)),
        "title": clean(item.get("title"), 160) or "(no title)", "why": clean(item.get("why"), 200),
        "at": moment(item.get("at")), "due_at": due, "due": until_words(due - now) if due else "",
        "session_id": clean(item.get("session_id"), 40), "short_id": clean(item.get("short_id"), 16),
        "ghost": ghost_name(item.get("ghost"), _kind_of(item)), "ghost_face": face(item.get("ghost"), _kind_of(item)),
        "schedule_id": clean(item.get("schedule_id"), 64), "open": clean(item.get("open"), 300),
        "request": request_view(req, now) if req else None, "schedule": None,
    }
    if sched:
        view["schedule"] = {"action": clean(sched.get("action"), 12) or "add", "id": clean(sched.get("id"), 64),
                            "title": clean(sched.get("title"), 120), "when": clean(sched.get("when"), 60),
                            "timezone": clean(sched.get("timezone"), 64), "next_run": moment(sched.get("next_run")),
                            "reads": reads_words(sched.get("tools")),
                            "writes": writes_words(sched.get("may_file"), sched.get("auto_start") is True),
                            "tier": tier_words(sched.get("model_tier")), "role": clean(sched.get("ghost_role"), 30),
                            "pr": link_of(sched.get("pr")), "because": clean(sched.get("because"), 20)}
    return view


def link_of(pr):
    if isinstance(pr, dict):
        url = clean(pr.get("url"), 500)
        return url if re.fullmatch(r"https://[^\s\"'<>]{1,490}", url) else ""
    return ""


def now_view(item, companies=None, now=None):
    item = item if isinstance(item, dict) else {}
    now = time.time() if now is None else now
    since = moment(item.get("since"))
    return {"company": chip(companies, item.get("company")), "session_id": clean(item.get("session_id"), 40),
            "short_id": clean(item.get("short_id"), 16), "title": clean(item.get("title"), 160) or "(no title)",
            "ghost": ghost_name(item.get("ghost"), _kind_of(item)), "ghost_face": face(item.get("ghost"), _kind_of(item)),
            "phrase": clean(item.get("phrase"), 80) or clean(item.get("lane"), 30) or "Working",
            "next_actor": clean(item.get("next_actor"), 20), "since": since,
            "for": span_words(now - since) if since else "", "schedule_id": clean(item.get("schedule_id"), 64),
            "open": clean(item.get("open"), 300)}


def done_view(item, companies=None, now=None):
    item = item if isinstance(item, dict) else {}
    kind = item.get("kind") if item.get("kind") in DONE_WORDS else "merged"
    fb = item.get("feedback") if isinstance(item.get("feedback"), dict) else None
    return {"company": chip(companies, item.get("company")), "kind": kind, "word": DONE_WORDS[kind],
            "glyph": DONE_GLYPHS[kind], "title": clean(item.get("title"), 160) or "(no title)",
            "at": moment(item.get("at")), "session_id": clean(item.get("session_id"), 40),
            "short_id": clean(item.get("short_id"), 16), "seq": _int(item.get("seq")),
            "seen_seq": _int(item.get("seen_seq")), "ghost": ghost_name(item.get("ghost"), _kind_of(item)),
            "ghost_face": face(item.get("ghost"), _kind_of(item)), "url": link_of({"url": item.get("url")}),
            "schedule_id": clean(item.get("schedule_id"), 64),
            "rating": fb.get("rating") if fb and fb.get("rating") in ("up", "down") else None}


def calendar_view(item, companies=None):
    """A calendar item (a planned run, a run that happened, a deadline) as every surface shows it."""
    item = item if isinstance(item, dict) else {}
    kind = item.get("kind") if item.get("kind") in CALENDAR_KINDS else "run"
    state = item.get("state") if item.get("state") in RUN_STATES else ("due" if kind in ("deadline", "due") else "planned")
    count = _int(item.get("count"))
    return {"company": chip(companies, item.get("company")), "kind": kind, "state": state, "word": RUN_WORDS[state],
            "at": moment(item.get("at")), "title": clean(item.get("title"), 120) or "(no title)",
            "schedule_id": clean(item.get("schedule_id"), 64),
            "ghost": ghost_name(item.get("ghost"), "schedule" if item.get("schedule_id") or kind in ("run", "ran") else None,
                                item.get("ghost_role")),
            "ghost_face": face(item.get("ghost"), "schedule" if item.get("schedule_id") or kind in ("run", "ran") else None,
                               item.get("ghost_role")),
            "role": clean(item.get("ghost_role"), 30),
            "tier": item.get("model_tier") if item.get("model_tier") in TIER_WORDS else None,
            "reads": reads_words(item.get("tools")) if item.get("tools") is not None else "",
            "writes": writes_words(item.get("may_file")) if item.get("may_file") is not None else "",
            "count": count if count and count > 1 else None, "every": clean(item.get("every"), 30),
            "short_id": clean(item.get("short_id"), 16), "url": link_of({"url": item.get("url")}),
            "open": clean(item.get("open"), 300), "all_day": item.get("all_day") is True,
            "ref": clean(item.get("ref"), 24), "progress": progress_words(item.get("done"), item.get("total")),
            "folded": item.get("folded") is True, "yours": item.get("yours") is True,
            "refs": [clean(r, 24) for r in (item.get("refs") if isinstance(item.get("refs"), list) else [])[:5] if isinstance(r, str)],
            "tickets": _int(item.get("count")) if item.get("folded") is True else None}


def progress_words(done, total):
    """"5 of 12 done (42%)", or "" when the tracker gave no counts."""
    d, t = _int(done), _int(total)
    if d is None or not t or t <= 0:
        return ""
    return f"{d} of {t} done ({round(100 * d / t)}%)"


def plate_view(plate):
    """A ghost's plate in the tracker: its open tickets, how many are started and due soon, and
    the first few (soonest due first)."""
    p = plate if isinstance(plate, dict) else {}
    items = []
    for i in (p.get("items") if isinstance(p.get("items"), list) else [])[:5]:
        if isinstance(i, dict):
            items.append({"ref": clean(i.get("ref"), 24), "title": clean(i.get("title"), 120) or "(no title)",
                          "due": clean(i.get("due"), 10), "state": clean(i.get("state"), 30), "url": link_of({"url": i.get("url")})})
    return {"open": _int(p.get("open")) or 0, "started": _int(p.get("started")) or 0, "due_soon": _int(p.get("due_soon")) or 0, "items": items}


def plate_words(plate):
    """"3 tickets, 1 started, 1 due soon", or "" for an empty plate."""
    if not plate or not plate["open"]:
        return ""
    bits = [f"{plate['open']} ticket{'' if plate['open'] == 1 else 's'}"]
    if plate["started"]:
        bits.append(f"{plate['started']} started")
    if plate["due_soon"]:
        bits.append(f"{plate['due_soon']} due soon")
    return ", ".join(bits)


def ticket_view(item, companies=None):
    """A ticket of the company's tracker (the store's /v1/tracker and the Command Center's `yours`)."""
    i = item if isinstance(item, dict) else {}
    cycle = i.get("cycle") if isinstance(i.get("cycle"), dict) else None
    people = []
    for a in (i.get("assignees") if isinstance(i.get("assignees"), list) else [])[:10]:
        if not isinstance(a, dict):
            continue
        if a.get("kind") == "ghost":
            people.append(who_words(a.get("ghost"), "fleet_task", a.get("role")))
        elif a.get("kind") == "person" and a.get("name"):
            people.append(clean(a.get("name"), 40))
    return {"company": chip(companies, i.get("company")), "ref": clean(i.get("ref"), 24), "title": clean(i.get("title"), 160) or "(no title)",
            "state": clean(i.get("state"), 30), "group": clean(i.get("group"), 12), "priority": clean(i.get("priority"), 8),
            "due": clean(i.get("due"), 10), "cycle": clean((cycle or {}).get("name"), 60), "who": [p for p in people if p],
            "intake": clean(i.get("intake"), 12), "url": link_of({"url": i.get("url")}), "open": clean(i.get("open"), 300)}


def day_key(t):
    """This computer's calendar day of a time: "2026-11-30"."""
    return time.strftime("%Y-%m-%d", time.localtime(t))


def crew_view(member, companies=None):
    m = member if isinstance(member, dict) else {}
    week = m.get("week") if isinstance(m.get("week"), dict) else {}
    rate = _num(m.get("success_rate"))
    roles = [r for r in (m.get("roles") if isinstance(m.get("roles"), list) else []) if isinstance(r, str)]
    return {"company": chip(companies, m.get("company")),
            "ghost": ghost_name(m.get("ghost"), None, roles[0] if roles else None) or role_word(roles[0] if roles else None) or PLAIN_MARK,
            "face": face(m.get("ghost"), None, roles[0] if roles else None),
            "roles": [ROLE_WORDS.get(r) or role_word(r) for r in roles[:4]],
            "schedules": [clean(s, 64) for s in (m.get("schedules") if isinstance(m.get("schedules"), list) else [])][:12],
            "week": {k: _int(week.get(k)) or 0 for k in ("sessions", "attempts", "merged", "closed", "reviews", "runs",
                                                          "runs_failed")},
            "rate": rate if rate is not None and 0 <= rate <= 1 else None,
            "rate_words": f"{round(rate * 100)}%" if rate is not None and 0 <= rate <= 1 else "—",
            "basis": clean(m.get("success_basis"), 120), "tier": tier_words(m.get("cost_tier")),
            "tier_key": m.get("cost_tier") if m.get("cost_tier") in TIER_WORDS else "subscription",
            "now": _int(m.get("now")) or 0, "last_seen": moment(m.get("last_seen_at")), "plate": plate_view(m.get("plate"))}


def week_words(w):
    """This week's work in a few words: "6 sessions, 4 merged" or "12 runs, 1 failed"."""
    bits = []
    if w["sessions"]:
        bits.append(f"{w['sessions']} session{'' if w['sessions'] == 1 else 's'}")
    if w["merged"] or w["closed"]:
        bits.append(f"{w['merged']} merged")
    if w["reviews"]:
        bits.append(f"{w['reviews']} review{'' if w['reviews'] == 1 else 's'}")
    if w["runs"]:
        bits.append(f"{w['runs']} run{'' if w['runs'] == 1 else 's'}" + (f", {w['runs_failed']} failed" if w["runs_failed"] else ""))
    return ", ".join(bits) or "nothing this week"
