"""bromigos_ghostwords: the faces and words every ghost surface shares (docs/ghosts.md).

`bromigos ghosts`, the desktop's shift, the lab console's SHIFT tab and the Lab board all say a
ghost's name, a request's category, its cost and who answered it the same way, from here. It is
the standard library only, so the lab console (bromigos-lab) carries a copy of its own
(bromigos_homelab/ghostwords.py, the same file) and needs no bromigos-core.

Faces. A session's `ghost` is `{id, roster, assigned_by, identity_version}`. A surface shows a
callsign only for an id in the public roster below (the ghosts on bromigos.org/ghosts). Any
other id, from any roster, is drawn as a plain mark and its id is never printed: a name that
isn't public can't reach a screen through a typo or a bad record.

Requests. A ghost (or the lead) can ask a person to decide something. The category is a fixed
word chosen here, never the ghost's own text; money, arming, funds, legal terms, secrets and
sending as a person are *reserved*: only the owner answers them, and no option approves one.
"""
import re
import time
from datetime import datetime

# The public roster: id -> callsign as screens print it. Public data, the same ids and
# callsigns bromigos.org/ghosts shows. VECTOR is always the lead.
IDENTITY_VERSION = "public-2026-11-28"
ROSTER = {
    "vector": "VECTOR",
    "bacchus_fuze": "BACCHUS FUZE", "baron_corbeau": "BARON CORBEAU", "chimera": "CHIMERA",
    "colonel_rourke": "COLONEL ROURKE", "deepwire": "DEEPWIRE", "dynamo": "DYNAMO", "exo_ronin": "EXO-RONIN",
    "failsafe": "FAILSAFE", "fandroid": "FANDROID", "ghost_leopard": "GHOST LEOPARD",
    "governor_voss": "GOVERNOR VOSS", "jinx": "JINX", "koschei": "KOSCHEI", "lin_yao": "LIN YAO",
    "master_flint": "MASTER FLINT", "mimic_cuttlefish": "MIMIC CUTTLEFISH", "nightshade": "NIGHTSHADE",
    "nixie": "NIXIE", "president_johnson": "PRESIDENT JOHNSON", "professor_arc": "PROFESSOR ARC",
    "redline": "REDLINE", "revolver_lynx": "LYNX", "sable": "SABLE", "sage": "SAGE", "sibyl": "SIBYL",
    "sigil": "SIGIL", "steel_cobra": "STEEL COBRA", "storm_ronin": "STORM RONIN", "tsarina": "TSARINA",
}
PUBLIC_ROSTERS = (None, "", "public")
PLAIN_MARK = "◇"                     # an unlisted ghost: a mark, never its id
PLAIN_WORDS = "a ghost"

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
    text = " ".join(_INVISIBLE.sub("", _BREAK.sub(" ", _ESCAPE.sub("", text))).split())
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

def face(ghost):
    """{"known", "id", "callsign"} for a session's `ghost` (a dict, or a bare id). Only an id
    in the public roster has a callsign; anything else is unknown, with no id at all."""
    if isinstance(ghost, dict):
        gid, roster = ghost.get("id"), ghost.get("roster")
    else:
        gid, roster = ghost, None
    if isinstance(gid, str) and _ID.fullmatch(gid) and gid in ROSTER and roster in PUBLIC_ROSTERS:
        return {"known": True, "id": gid, "callsign": ROSTER[gid]}
    return {"known": False, "id": None, "callsign": None}


def has_ghost(ghost):
    """True when a record names a ghost at all (a face or a plain mark)."""
    return bool(ghost.get("id")) if isinstance(ghost, dict) else bool(ghost)


def ghost_name(ghost):
    """What a screen prints for a record's ghost: its callsign, the plain mark for an unlisted
    one, or "" when the record has no ghost."""
    if not has_ghost(ghost):
        return ""
    f = face(ghost)
    return f["callsign"] if f["known"] else PLAIN_MARK


def asked_by(requester, short_session=""):
    """"DEEPWIRE on GS-214", "the lead on GS-3", or "a ghost on GS-9": who asked, on what."""
    r = requester if isinstance(requester, dict) else {}
    if r.get("kind") == "lead":
        who = "the lead"
    elif r.get("kind") == "ghost":
        f = face(r.get("id"))
        who = f["callsign"] if f["known"] else PLAIN_WORDS
    else:
        who = PLAIN_WORDS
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
