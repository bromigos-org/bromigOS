"""Signing in to the board with a Bromigos account (docs/board.md, "Signing in").

The same account and the same device flow as `bromigos login` (docs/bromigos-account.md): the
account system's OpenID Connect issuer, bromigOS's public client `bromigos-cli`, RFC 8628. The
board asks for a user code, the door shows it with the account site's address and a QR code,
and the person approves it on any device where they're signed in to their account: the phone,
a desktop, a browser. Meanwhile the board asks the token endpoint, at the interval it was given,
whether it was approved. Every request goes out from the board; nothing new answers from outside.

Once approved, the board asks the issuer who the account is (`sub`, the callsign as
`preferred_username`, the name). The account gets in when root's [board] members list it
(paths.role_of), as owner or member: the same members the session store keeps for the lab's
company. Anyone else is told the lab isn't shared with that account.

It asks for `openid profile`, and for what acting from the board needs and nothing wider:
`ghosts:answer` (answering a ghost's request, and giving VECTOR a direction, which the store
lets owners only do) and `offline_access` (a refresh token, so the sign-in lasts until a manual
sign-out). For an owner the API keeps those tokens sealed in the session's own record
(acting.py); a member's are dropped, as everyone's were before.

A flow lives in the service's memory only, under a random id handed to the browser that started
it, for as long as its code lives (ten minutes at most). A restart forgets it: the person starts
again.
"""
import base64
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import paths

SCOPES = "openid profile offline_access ghosts:answer"
GRANT = "urn:ietf:params:oauth:grant-type:device_code"
# the issuer's endpoints when its discovery document can't be read (docs/bromigos-account.md)
FALLBACK = {"device_authorization_endpoint": "/oauth2/device/auth", "token_endpoint": "/oauth2/token",
            "userinfo_endpoint": "/userinfo"}
FLOWS_MAX = 32                  # flows waiting at once, from everyone
STARTS_PER_SOURCE = (5, 60.0)   # each address may start 5 a minute
FLOW_S_MAX = 900
TEXT_MAX = 40
TIMEOUT_S = 10


class Trouble(Exception):
    """The account system couldn't be asked, or answered something that isn't a flow. `code` is
    the word the page gets ("unreachable", "refused")."""

    def __init__(self, code, words):
        super().__init__(words)
        self.code, self.words = code, words


def http(url, data=None, headers=None, timeout=TIMEOUT_S):
    """(status, JSON answer) for a GET, or a form POST with `data`. An HTTP error is an answer
    too (the token endpoint says "authorization_pending" with a 400); no answer raises OSError."""
    h = {"Accept": "application/json", "User-Agent": "bromigOS-board"}
    h.update(headers or {})
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read(65536)
    except urllib.error.HTTPError as e:
        status, raw = e.code, (e.read(65536) or b"")
    try:
        doc = json.loads(raw) if raw.strip() else {}
    except ValueError:
        doc = {}
    return status, doc if isinstance(doc, dict) else {}


def _https(url):
    return isinstance(url, str) and url.startswith("https://") and len(url) <= 512


def endpoints(issuer, ask=http):
    """The issuer's device, token and userinfo endpoints: from its discovery document, else the
    fallback paths. Only https addresses are taken."""
    found = {}
    try:
        status, doc = ask(issuer + "/.well-known/openid-configuration")
        if status == 200:
            found = {k: doc[k] for k in FALLBACK if _https(doc.get(k))}
    except OSError:
        pass
    return {k: found.get(k) or issuer + path for k, path in FALLBACK.items()}


def _text(v):
    return " ".join(v.split())[:TEXT_MAX] if isinstance(v, str) else ""


def _claims(id_token):
    """The claims of an ID token the board got straight from the token endpoint, over TLS (OpenID
    Connect Core 3.1.3.7: its signature may then go unchecked). {} when it isn't one."""
    try:
        part = id_token.split(".")[1]
        doc = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (AttributeError, IndexError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def who(tokens, eps, issuer, client_id, ask=http, now_s=None):
    """{sub, callsign, name} of the account that approved, or None when the issuer won't say.
    The userinfo endpoint first; the ID token when it doesn't answer, and only when the token was
    made by this issuer, for this client, and hasn't expired."""
    now_s = time.time() if now_s is None else now_s
    info = {}
    try:
        status, doc = ask(eps["userinfo_endpoint"], headers={"Authorization": f"Bearer {tokens.get('access_token', '')}"})
        if status == 200:
            info = doc
    except OSError:
        pass
    if not isinstance(info.get("sub"), str):
        c = _claims(tokens.get("id_token"))
        aud = c.get("aud") if isinstance(c.get("aud"), list) else [c.get("aud")]
        if str(c.get("iss", "")).rstrip("/") == issuer and client_id in aud and isinstance(c.get("exp"), (int, float)) \
                and c["exp"] > now_s:
            info = c
    sub = info.get("sub")
    if not isinstance(sub, str) or not paths.SUB.match(sub):
        return None
    return {"sub": sub, "callsign": _text(info.get("preferred_username")), "name": _text(info.get("name"))}


class Flows:
    """The device flows the door has started, in the service's memory."""

    def __init__(self, ask=http, clock=time.monotonic):
        self.ask, self.clock = ask, clock
        self.flows = {}
        self.starts = {}
        self.lock = threading.Lock()

    def _sweep(self, now):
        for fid in [f for f, rec in self.flows.items() if rec["until"] <= now]:
            del self.flows[fid]
        for src in list(self.starts):
            self.starts[src] = [t for t in self.starts[src] if now - t < STARTS_PER_SOURCE[1]]
            if not self.starts[src]:
                del self.starts[src]

    def start(self, settings, src):
        """A new flow: {flow, user_code, verification_uri, verification_uri_complete, expires_in,
        interval}. Raises Trouble when it may not start, or the issuer didn't give a code."""
        acct = paths.account_of(settings)
        if not acct["on"] or not paths.members_of(settings):
            raise Trouble("account-off", "Signing in with a Bromigos account isn't set up on this lab. Use a one-time code.")
        with self.lock:
            now = self.clock()
            self._sweep(now)
            if len(self.starts.get(src, [])) >= STARTS_PER_SOURCE[0]:
                raise Trouble("too-many", "Too many sign-ins started from this device. Wait a minute, then try again.")
            if len(self.flows) >= FLOWS_MAX:
                raise Trouble("busy", "Too many sign-ins are waiting at once. Try again in a few minutes.")
            self.starts.setdefault(src, []).append(now)
        eps = endpoints(acct["issuer"], self.ask)
        try:
            status, d = self.ask(eps["device_authorization_endpoint"], {"client_id": acct["client_id"], "scope": SCOPES})
        except OSError:
            raise Trouble("unreachable", "The Bromigos account system didn't answer. Check the lab's internet, or sign in with a one-time code.") from None
        code, dc = d.get("user_code"), d.get("device_code")
        uri = d.get("verification_uri")
        if status != 200 or not isinstance(code, str) or not isinstance(dc, str) or not _https(uri) or not 4 <= len(code) <= 16:
            raise Trouble("refused", "The Bromigos account system didn't give this board a code. Try again, or sign in with a one-time code.")
        complete = d.get("verification_uri_complete")
        complete = complete if _https(complete) else uri + ("&" if "?" in uri else "?") + urllib.parse.urlencode({"user_code": code})
        life = min(float(d.get("expires_in") or 600), FLOW_S_MAX)
        interval = max(float(d.get("interval") or 5), 1.0)
        fid = secrets.token_urlsafe(24)
        with self.lock:
            now = self.clock()
            self.flows[fid] = {"device_code": dc, "user_code": code, "until": now + life, "interval": interval,
                               "next": now + interval, "busy": False, "eps": eps, "issuer": acct["issuer"],
                               "client_id": acct["client_id"]}
        return {"flow": fid, "user_code": code, "verification_uri": uri, "verification_uri_complete": complete,
                "expires_in": int(life), "interval": int(interval)}

    def cancel(self, fid):
        with self.lock:
            return self.flows.pop(str(fid), None) is not None

    def poll(self, fid):
        """What became of a flow: ("pending", seconds to wait, note), ("approved", who, tokens),
        ("denied",),
        ("expired",), ("refused",) for any other answer, or ("gone",) for one this board doesn't
        know (or forgot). The note is "unreachable" while the account system doesn't answer. The
        token endpoint is asked at most once per interval, whatever the page does. `tokens`:
        {access_token, refresh_token, expires_in, scope, token_endpoint, client_id}, for the API
        to keep sealed or drop (acting.sealer); never logged."""
        fid = str(fid)
        with self.lock:
            now = self.clock()
            self._sweep(now)
            rec = self.flows.get(fid)
            if rec is None:
                return ("gone",)
            if rec["busy"] or now < rec["next"]:
                return ("pending", max(1, int(rec["next"] - now + 0.999)), rec.get("note"))
            rec["busy"] = True
        try:
            try:
                status, tok = self.ask(rec["eps"]["token_endpoint"], {"grant_type": GRANT, "device_code": rec["device_code"],
                                                                        "client_id": rec["client_id"]})
            except OSError:
                status, tok = 0, {"error": "unreachable"}
            err = tok.get("error")
            if status == 200 and isinstance(tok.get("access_token"), str):
                account = who(tok, rec["eps"], rec["issuer"], rec["client_id"], self.ask)
                self.cancel(fid)
                tokens = {k: tok.get(k) for k in ("access_token", "refresh_token", "expires_in", "scope")}
                tokens.update(token_endpoint=rec["eps"]["token_endpoint"], client_id=rec["client_id"])
                return ("approved", account, tokens) if account else ("refused",)
            if err == "slow_down":
                rec["interval"] += 5
            if err in ("authorization_pending", "slow_down", "unreachable"):
                with self.lock:
                    rec["next"] = self.clock() + rec["interval"]
                    rec["note"] = "unreachable" if err == "unreachable" else None
                return ("pending", int(rec["interval"]), rec["note"])
            self.cancel(fid)
            if err == "access_denied":
                return ("denied",)
            if err == "expired_token":
                return ("expired",)
            return ("refused",)
        finally:
            rec["busy"] = False
