"""Acting from the board (docs/board.md, "Acting from the board"): the owner's choice on a card,
sent under the owner's own Bromigos sign-in.

When an owner signs in with their account, the board asks for `ghosts:answer` (answering a
ghost's request, and giving VECTOR a direction; owners only) and `offline_access` (a refresh
token, so the sign-in lasts until a manual sign-out), and nothing wider. It keeps the tokens in
the session's own record, sealed with AES-GCM under a key root keeps in a file:

  /etc/bromigos/board/act.key   a regular file, root's, group bromigos-board, 0640: 32 bytes,
                                as they are, in hex or in base64. Read on each use. Without it
                                the board can't act, and says so.

The tokens are never in an answer, a log line or any other file in clear: the record holds
`act: {nonce, blob}` (auth.py), whose plaintext is {access_token, refresh_token, expires_at,
token_endpoint, client_id, device}, bound to that session's id. Within five minutes of its
expiry the access token is refreshed at the account system's token endpoint
(grant_type=refresh_token); a refused refresh drops `act`, and the page says "Sign in again to
act" while the browser stays signed in to read. Signing out removes the record, and the tokens
with it.

The API has no network to the session store, so it doesn't send anything itself: it writes one
file per action into /run/bromigos-board-acts (its own, setgid bromigos-labjobs, 0770), with the
access token sealed again under the same key and bound to the action's id. The lab follower
(bromigos_labjobs.Follower.handle_acts) takes each file once, unseals the token, sends it to the
company's store (`POST /v1/t/{t}/direction`, or `…/requests/{id}/answer`) and leaves a receipt
with no token in it, which GET /api/shift/act/<id> reads back.
"""
import base64
import binascii
import json
import os
import re
import secrets
import stat
import threading

from . import auth, paths

KEY_FILE = "/etc/bromigos/board/act.key"
# the follower's own copy of the key in a container (bromigos-board-container), which the API may
# see is there (its folder lets others pass, not list) but never read. On a server systemd keeps
# the follower's copy where only the follower sees it, so the follower says it in jobs.json
FOLLOWER_KEY_COPY = "/run/credentials/bromigos-board-lab/act-key"
ACTS = "/run/bromigos-board-acts"           # the API's, setgid bromigos-labjobs: actions waiting for the follower
SCOPE = "ghosts:answer"
REFRESH_BEFORE_MS = 5 * 60_000
LIFE_S_MAX = 24 * 3600                      # an access token's life taken as given, at most
KEY_BYTES_MAX = 256
TEXT_MAX = 500                              # the store's limit for an owner's words
NOTE_MAX = 300                              # what a person may add to a choice
ACT_ID = re.compile(r"[0-9a-f]{32}\Z")
DEVICE = re.compile(r"dev_[0-9a-f]{32}\Z")
COMPANY = re.compile(r"[a-z0-9][a-z0-9-]{0,62}\Z")
SHORT = re.compile(r"[A-Za-z]{1,8}-[0-9]{1,9}\Z")
CHOICE = re.compile(r"[A-Za-z0-9_.:-]{1,40}\Z")
SESSION = re.compile(r"(ses_[a-z0-9]{8,40}|[A-Z]{1,8}-[0-9]{1,9})\Z")
SESSION_ID = re.compile(r"ses_[0-9a-z]{26}\Z")
OPEN_SESSION = re.compile(r"/c/[a-z0-9][a-z0-9-]{0,62}/s/(ses_[0-9a-z]{26})(?:/|\Z)")
# what the store's decide route takes (POST /v1/t/{t}/sessions/{id}/decide), on a card the tick
# asked (its ask is `by: "tick"`); bromigos_homelab.shift.DECIDE_KINDS
DECIDE_KINDS = ("retry", "retry_narrow", "handoff", "drop")

NO_KEY = "This board has no key to keep a sign-in that can act (/etc/bromigos/board/act.key), so it can't act for you."
BAD_KEY = ("This board's key for acting can't be used: /etc/bromigos/board/act.key must be root's, group "
           "bromigos-board, 0640, and hold 32 bytes. It can't act for you until it does.")
NO_LIB = "This board can't act for you: python-cryptography isn't installed."
SIGN_IN_AGAIN = "Sign in again to act."
UNREACHABLE = "The Bromigos account system didn't answer, so nothing was sent. Try again in a moment."


class NoKey(Exception):
    def __init__(self, words):
        super().__init__(words)
        self.words = words


class Trouble(Exception):
    """Acting isn't possible now: `code` (sign-in-again, no-key, unreachable, signed-out) and words."""

    def __init__(self, code, words):
        super().__init__(words)
        self.code, self.words = code, words


# ---------------------------------------------------------------- the key
def parse_key(raw):
    """The 32-byte key in a key file's bytes: as they are, 64 hex digits, or base64. Else NoKey."""
    if len(raw) == 32:
        return bytes(raw)
    text = raw.strip()
    if re.fullmatch(rb"[0-9a-fA-F]{64}", text):
        return binascii.unhexlify(text)
    for decode in (lambda t: base64.b64decode(t, validate=True),
                   lambda t: base64.urlsafe_b64decode(t + b"=" * (-len(t) % 4))):
        try:
            key = decode(text)
        except (binascii.Error, ValueError):
            continue
        if len(key) == 32:
            return key
    raise NoKey(BAD_KEY)


def read_key():
    """The key, read now: the file must be a regular file (never a link), root's, with no write
    for its group and nothing for others. Raises NoKey with the words the page shows."""
    try:
        fd = os.open(paths.at(KEY_FILE), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        raise NoKey(NO_KEY) from None
    except OSError:
        raise NoKey(BAD_KEY) from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > KEY_BYTES_MAX or st.st_mode & 0o027 \
                or (not paths.stand_in() and st.st_uid != 0):
            raise NoKey(BAD_KEY)
        raw = os.read(fd, KEY_BYTES_MAX + 1)
    finally:
        os.close(fd)
    return parse_key(raw)


def _aes(key):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        raise NoKey(NO_LIB) from None
    return AESGCM(key)


def key_word():
    """The key as a word for /api/health: ok, missing or bad. Never a byte of it."""
    try:
        read_key()
    except NoKey as e:
        return "missing" if e.words == NO_KEY else "bad"
    return "ok"


def lib_ok():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
    except ImportError:
        return False
    return True


def key_trouble():
    """None when the board can seal and open tokens now; else the words that say why not."""
    try:
        _aes(read_key())
    except NoKey as e:
        return e.words
    return None


def seal(key, doc, aad):
    nonce = secrets.token_bytes(12)
    blob = _aes(key).encrypt(nonce, json.dumps(doc, separators=(",", ":")).encode(), aad.encode())
    return {"nonce": base64.b64encode(nonce).decode(), "blob": base64.b64encode(blob).decode()}


def unseal(key, sealed, aad):
    """The sealed document, or None when it isn't one this key and this binding made."""
    try:
        from cryptography.exceptions import InvalidTag
    except ImportError:
        raise NoKey(NO_LIB) from None
    try:
        nonce, blob = base64.b64decode(sealed["nonce"], validate=True), base64.b64decode(sealed["blob"], validate=True)
        doc = json.loads(_aes(key).decrypt(nonce, blob, aad.encode()))
    except (InvalidTag, KeyError, TypeError, ValueError, binascii.Error):
        return None
    return doc if isinstance(doc, dict) else None


def session_aad(sid):
    return f"bromigos-board act session {sid}"


def act_aad(aid):
    return f"bromigos-board act {aid}"


# ---------------------------------------------------------------- the session's acting sign-in
def granted(tokens):
    """Whether the account system gave what acting needs: an access token, a refresh token and
    the `ghosts:answer` scope (a token answer without `scope` granted what was asked, RFC 6749 5.1)."""
    scope = tokens.get("scope")
    return isinstance(tokens.get("access_token"), str) and isinstance(tokens.get("refresh_token"), str) \
        and (scope is None or (isinstance(scope, str) and SCOPE in scope.split()))


def _life_ms(tokens):
    try:
        life = int(tokens.get("expires_in") or 300)
    except (TypeError, ValueError):
        life = 300
    return max(0, min(life, LIFE_S_MAX)) * 1000


def sealer(tokens, token_endpoint, client_id, now):
    """What auth.new_session calls with the new session's id: the sealed acting sign-in, or None
    when there is nothing to keep (no key, no refresh token, not the scope)."""
    if not granted(tokens):
        return None
    try:
        key = read_key()
        _aes(key)
    except NoKey:
        return None
    doc = {"access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"],
           "expires_at": now + _life_ms(tokens), "token_endpoint": token_endpoint, "client_id": client_id,
           "device": "dev_" + secrets.token_hex(16)}
    return lambda sid: seal(key, doc, session_aad(sid))


_refreshing = threading.Lock()      # one refresh at a time: a refresh token is good once


def opens(sid):
    """Whether session sid's acting sign-in opens with the key as it is now. One sealed under a
    key that was changed since is of no use: it's dropped, so the page says "Sign in again to
    act" before a click, not after. Nothing is refreshed here (access_token does that)."""
    sealed = auth.read_act(sid)
    if not sealed:
        return False
    try:
        ok = unseal(read_key(), sealed, session_aad(sid)) is not None
    except NoKey:
        return False                        # (no key: key_trouble says so, and the sign-in waits for it)
    if not ok:
        auth.set_act(sid, None)
    return ok


def access_token(sid, ask, now=None):
    """(access token, device id) of session `sid`, refreshed first when it ends within five
    minutes. Raises Trouble. A refused refresh drops the acting sign-in for good."""
    now = paths.now_ms() if now is None else now
    with _refreshing:
        sealed = auth.read_act(sid)
        if not sealed:
            raise Trouble("sign-in-again", SIGN_IN_AGAIN)
        try:
            key = read_key()
            t = unseal(key, sealed, session_aad(sid))
        except NoKey as e:
            raise Trouble("no-key", e.words) from None
        if not t or not all(isinstance(t.get(k), str) for k in ("access_token", "refresh_token", "token_endpoint", "client_id")):
            auth.set_act(sid, None)                 # sealed under another key (it was changed): of no use now
            raise Trouble("sign-in-again", SIGN_IN_AGAIN)
        device = t.get("device") if isinstance(t.get("device"), str) and DEVICE.match(t["device"]) else "dev_" + "0" * 32
        if isinstance(t.get("expires_at"), int) and t["expires_at"] - now > REFRESH_BEFORE_MS:
            return t["access_token"], device
        try:
            status, doc = ask(t["token_endpoint"], {"grant_type": "refresh_token", "refresh_token": t["refresh_token"],
                                                    "client_id": t["client_id"]})
        except OSError:
            raise Trouble("unreachable", UNREACHABLE) from None
        if status == 200 and isinstance(doc.get("access_token"), str):
            t.update(access_token=doc["access_token"], expires_at=now + _life_ms(doc),
                     refresh_token=doc["refresh_token"] if isinstance(doc.get("refresh_token"), str) else t["refresh_token"])
            if not auth.set_act(sid, seal(key, t, session_aad(sid))):
                raise Trouble("signed-out", SIGN_IN_AGAIN)       # signed out meanwhile: nothing is kept
            return t["access_token"], device
        if status == 0 or status == 429 or status >= 500:
            raise Trouble("unreachable", UNREACHABLE)
        auth.set_act(sid, None)                     # refused: invalid_grant, revoked, expired
        raise Trouble("sign-in-again", SIGN_IN_AGAIN)


# ---------------------------------------------------------------- what a choice is
def clean(text, n):
    return " ".join(str(text).split())[:n] if isinstance(text, str) else ""


def answer_ask(short, options):
    """A ghost's question's options as choices: the same ids and words as the page's
    (board/web/lib/choices.ts, answerChoices)."""
    opts = [o for o in options if isinstance(o, str)][:4]
    if len(opts) < 2:
        return None
    return {"question": "", "choices": [{"id": f"option-{i}", "kind": "answer", "label": o, "option": i,
                                         "direction": f"Answer {short}: {o}."} for i, o in enumerate(opts)]}


def need_ask(n):
    """The choices on a Command Center card: the same as the page's (board/web/lib/choices.ts,
    needChoices), so a choice id means the same on both sides."""
    q = n.get("request") if isinstance(n.get("request"), dict) else None
    if q:
        return answer_ask(str(q.get("short_id") or ""), q.get("options") or [])
    if isinstance(n.get("ask"), dict):
        return n["ask"]
    ref = n.get("ref") or n.get("short_id") or "it"
    job = re.sub(r" failed$", "", str(n.get("title") or ""), flags=re.I)
    kind = n.get("kind")
    if kind == "stuck":
        return {"choices": [{"id": "retry_narrow", "direction": f"Try {ref} again with a narrower task."},
                            {"id": "handoff", "direction": f"Hand {ref} to the coordinator to finish."},
                            {"id": "drop", "direction": f"Drop {ref}: close the ticket and its branch."}]}
    if kind == "failed_run":
        return {"choices": [{"id": "run_again", "direction": f"Run the {job} job again now."},
                            {"id": "pause_job", "direction": f"Pause the {job} job."}]}
    if kind in ("intake", "proposal"):
        return {"choices": [{"id": "accept", "direction": f"Accept {ref}."}, {"id": "decline", "direction": f"Decline {ref}."}]}
    return None


class Refused(Exception):
    def __init__(self, status, code, words):
        super().__init__(words)
        self.status, self.code, self.words = status, code, words


NOT_THERE = (404, "no-card", "That card isn't there any more: it was answered, or it moved on. Look again.")
NOT_A_CHOICE = (409, "not-a-choice", "That isn't one of the card's choices now. Look again.")


def what(body, shift_doc, overview_doc):
    """What the page asked for, checked against the card as the follower last read it:
    {company, kind: decide | direction | answer, …}. A choice the store's decide route takes (a
    card the tick asked, a kind in DECIDE_KINDS) is `decide` {session, choice, brief}; a ghost's
    question is `answer`; any other choice, no route takes yet, is a `direction` in the card's
    own words. Never the page's words: only the person's note is theirs (300 characters), the
    brief of "Try again, narrower" or the note with a direction. Raises Refused."""
    company = body.get("company")
    if not isinstance(company, str) or not COMPANY.match(company):
        raise Refused(400, "bad-request", "Say which company.")
    choice = body.get("choice")
    if not isinstance(choice, str) or not CHOICE.match(choice):
        raise Refused(*NOT_A_CHOICE)
    words = body.get("words", "")
    if words is None:
        words = ""
    if not isinstance(words, str) or len(words) > NOTE_MAX:
        raise Refused(400, "too-long", f"Say it in {NOTE_MAX} characters or fewer.")
    note = clean(words, NOTE_MAX)
    if body.get("account") is not None:
        # an account card's decision (the Accounts tab): today only email's, which no engine
        # route records yet, so it goes to VECTOR as the owner's direction, in fixed words
        if body["account"] != "mail" or choice not in MAIL_CHOICES or any(body.get(k) is not None for k in ("session", "request", "need")):
            raise Refused(*NOT_A_CHOICE)
        return {"company": company, "kind": "direction", "text": MAIL_CHOICES[choice]}
    targets = [k for k in ("session", "request", "need") if body.get(k) is not None]
    if len(targets) != 1:
        raise Refused(400, "bad-request", "Say which card.")
    room = next((c for c in shift_doc.get("companies") or [] if isinstance(c, dict) and c.get("tenant") == company), None)
    needs = [n for n in (overview_doc or {}).get("needs_you") or [] if isinstance(n, dict) and n.get("company") == company]
    ask, short, session_id = None, None, None
    if targets[0] == "session":
        sid = body["session"]
        if not isinstance(sid, str) or not SESSION.match(sid) or room is None:
            raise Refused(*NOT_THERE)
        row = next((r for lane in room.get("lanes") or [] for r in lane.get("rows") or []
                    if isinstance(r, dict) and sid in (r.get("id"), r.get("short"))), None)
        if row is None:
            raise Refused(*NOT_THERE)
        ask = row.get("ask")
        session_id = row.get("id")
    elif targets[0] == "request":
        short = body["request"]
        if not isinstance(short, str) or not SHORT.match(short):
            raise Refused(*NOT_THERE)
        q = next((q for q in (room or {}).get("requests") or [] if isinstance(q, dict) and q.get("short") == short), None)
        if q is not None:
            ask = answer_ask(short, q.get("options") or [])
        else:
            n = next((n for n in needs if (n.get("request") or {}).get("short_id") == short), None)
            if n is None:
                raise Refused(*NOT_THERE)
            ask = need_ask(n)
    else:
        need = body["need"]
        kind, ref = (need.get("kind"), need.get("ref")) if isinstance(need, dict) else (None, None)
        if not isinstance(kind, str) or not isinstance(ref, str) or not ref:
            raise Refused(*NOT_THERE)
        n = next((n for n in needs if n.get("kind") == kind and ref in (n.get("ref"), n.get("short_id"))), None)
        if n is None:
            raise Refused(*NOT_THERE)
        ask = need_ask(n)
        if isinstance(n.get("request"), dict):
            short = str(n["request"].get("short_id") or "")
        m = OPEN_SESSION.match(str(n.get("open") or ""))
        session_id = m.group(1) if m else None
    picked = next((c for c in (ask or {}).get("choices") or [] if isinstance(c, dict) and c.get("id") == choice), None)
    if picked is None:
        raise Refused(*NOT_A_CHOICE)
    if "option" in picked and short:
        return {"company": company, "kind": "answer", "request": short, "option": picked["option"],
                "label": clean(picked.get("label"), 200), "note": note}
    if (ask or {}).get("by") == "tick" and picked.get("kind") in DECIDE_KINDS and isinstance(session_id, str) \
            and SESSION_ID.match(session_id):
        if picked["kind"] == "retry_narrow" and not note:
            raise Refused(400, "brief-needed", "Say what to narrow it to: it goes to the ghost with the new try.")
        # (`card`: the ticket's session in the store; `session` is the board's own, the one who asked)
        return {"company": company, "kind": "decide", "card": session_id, "choice": picked["kind"],
                "brief": note if picked["kind"] == "retry_narrow" else None}
    text = clean(picked.get("direction") or picked.get("label"), 200)
    if not text:
        raise Refused(*NOT_A_CHOICE)
    return {"company": company, "kind": "direction", "text": (f"{text} {note}" if note else text)[:TEXT_MAX]}


# What the lab may read from a company's inbox: the owner's decision before any mail scope is added
# (the engine's docs/connections.md, "Mail"). No route records it yet: it reaches VECTOR as the
# owner's direction, in these words, and the lead files it.
MAIL_CHOICES = {
    "mail_everything": "Email for the agents: I decided they may read everything in the company inbox. Add Gmail to the Google "
                       "sign-in and its mail desk, sending only while the outward switch is on.",
    "mail_labels": "Email for the agents: I decided they may read only the Gmail labels I pick. Ask me which labels, then add "
                   "Gmail to the Google sign-in for those alone.",
    "mail_not_now": "Email for the agents: not now. Leave the company inbox unconnected; ask me again later.",
}
CONNECT_ITEM = re.compile(r"[A-Za-z0-9_@.-]{1,200}\Z")
CUSTOMER_ASK = "Which folders, drives or calendars hold customers' material? They will not be read."


def connect_what(body):
    """A founder's Connect from a card: {company, connection: google, customer_data}. The
    customer-data answer is never skipped: none, or folder, drive and calendar ids. Raises Refused."""
    company = body.get("company")
    if not isinstance(company, str) or not COMPANY.match(company):
        raise Refused(400, "bad-request", "Say which company.")
    if body.get("connection") != "google":
        raise Refused(400, "bad-request", "Only Google Workspace connects from here today.")
    v = body.get("customer_data")
    if v != {"none": True}:
        if not isinstance(v, dict) or not v or set(v) - {"folders", "drives", "calendars"} or not all(
                isinstance(x, list) and 0 < len(x) <= 50 and all(isinstance(i, str) and CONNECT_ITEM.match(i) for i in x) for x in v.values()):
            raise Refused(400, "customer-data", CUSTOMER_ASK + " Answer none, or their ids.")
    return {"company": company, "kind": "connect", "connection": "google", "customer_data": v}


# ---------------------------------------------------------------- handing it to the follower
def queue(act, session_id, token, device, now=None):
    """Write the action for the follower, whole, into the API's own folder: its id. The access
    token goes sealed, bound to this action's id. Raises Trouble when there's no key."""
    now = paths.now_ms() if now is None else now
    aid = secrets.token_hex(16)
    try:
        sealed = seal(read_key(), {"access_token": token}, act_aad(aid))
    except NoKey as e:
        raise Trouble("no-key", e.words) from None
    doc = dict(act, schema=1, id=aid, at=now, session=session_id, device=device, token=sealed)
    dfd = paths.open_folder(paths.at(ACTS))
    try:
        # 0640: the follower's group reads it (the folder is setgid bromigos-labjobs)
        paths.write_at(dfd, aid + ".json", paths.dump(doc), 0o640, replace=False)
    finally:
        os.close(dfd)
    return aid


def waiting(aid):
    """Whether action `aid` is still in the queue, not yet taken."""
    return ACT_ID.match(str(aid)) is not None and os.path.lexists(os.path.join(paths.at(ACTS), aid + ".json"))
