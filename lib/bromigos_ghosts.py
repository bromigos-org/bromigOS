"""bromigos_ghosts: what your ghosts are doing (docs/ghosts.md).

A ghost is an AI coding agent that works for you. Its work happens in shells (the sandboxes it
runs in) and in shifts (the runs VECTOR hands out). Two places say what they are doing:

- The *session store*: a service in your lab that keeps one record per piece of work (a
  session) and an append-only log of what happened to it, numbered 1, 2, 3, … per session.
  This module reads it over HTTP with your `bromigos login` token. It never writes to it.
  The store's address comes from your own config, ~/.config/bromigos/ghosts.toml (`url =`);
  bromigOS ships none.
- This computer: BRODEC's machine jobs, asked of your own brodecd over its socket, and
  Claude Code's sessions under ~/.claude/projects (their title, project and last activity,
  never what was said). Nothing read here is sent anywhere.

The command line is bin/bromigos-ghosts. Exit codes: 0 ok, 2 bad input, 3 denied (signed
out, refused, or no such session for you), 4 the store didn't answer (the last answer kept
on this computer is shown, with its age).
"""
import contextlib
import glob
import hashlib
import json
import os
import re
import secrets
import signal
import socket
import sys
import threading
import time
import tomllib
from typing import NamedTuple
import urllib.error
import urllib.parse
import urllib.request

_HERE = os.path.dirname(os.path.realpath(__file__))
if _HERE not in sys.path:                       # its sibling, the words every ghost surface shares
    sys.path.append(_HERE)
import bromigos_ghostwords as W  # noqa: E402

SCHEMA = 1                        # this module's --json
STORE_SCHEMA = 1                  # the store's read API (`{"schema": 1, …}`)
WIDTH = 80
OK, BAD, DENIED, UNREACHABLE = 0, 2, 3, 4
TIMEOUT_S = 10                    # one request to the store
STREAM_IDLE_S = 45                # the store sends a heartbeat every 15 s: three missed is a drop
RECONNECTS = 6                    # failed reconnects in a row before watch gives up
WATCH_BACKLOG = 10                # events watch shows from before now, without --after
EVENT_PAGE = 200
EVENT_PAGES = 25                  # show reads at most this many pages (5000 events)
LIVE_S = 180                      # a Claude Code transcript written this recently is live
BRODEC_TIMEOUT_S = 5
BUSY = (502, 503, 504)            # the store (or the proxy before it) couldn't take the request: nothing was done
RETRY_WAIT_S = 4.0                # longest wait before one more try, whatever Retry-After asks
BRODEC_MAX = 64 << 20             # longest brodecd answer read
BRODEC_API = 1                    # brodec_proto::API_VERSION
TAIL_SCAN = 64 << 20              # how far back a transcript is searched for its title

UUID_RE = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_SES = re.compile(r"ses_[0-9a-z]{26}")
_GS = re.compile(r"(?i)gs-([0-9]{1,9})")
_GITHUB = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}#[0-9]{1,9}")
_PLANE = re.compile(r"plane:[A-Za-z][A-Za-z0-9]{0,19}-[0-9]{1,9}")
_LEAD = re.compile(r"lead:[A-Za-z0-9_.:$=+-]{1,255}")
_BRODEC = re.compile(r"brodec:([0-9a-f-]{8,64})")          # brodec_proto::machine::valid_job_id
_URL = re.compile(r"https?://[^\s\"'<>]{1,500}")
_ESCAPE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[PX^_][^\x1b]*(?:\x1b\\)?|\x1b\[[0-?]*[ -/]*[@-~]"
                     r"|\x9b[0-?]*[ -/]*[@-~]|\x1b[ -/]*[0-~]")
_BREAK = re.compile("[\t\n\u000b\u000c\r\u001c-\u001f\u0085  ]")
_INVISIBLE = re.compile("[\u0000-\u0008\u000e-\u001b\u007f-\u009f­͏؜ᅟᅠ឴឵"
                        "᠋-᠎​-‏‪-‮⁠-⁤⁦-⁯ㅤ﻿ﾠ"
                        "\ud800-\udfff\U000e0000-\U000e007f]")

REF_FORMS = "GS-12, my-org/repo#34, plane:PROJ-5, lead:<id>, brodec:<job id> or ses_<id>"

# The capabilities, in the order they're shown, and what each is called here.
CAPABILITIES = [("events", "Events"), ("transcript", "Transcript"), ("diff", "Diff"), ("receipt", "Receipt"),
                ("terminal", "Terminal"), ("screen", "Screen"), ("steer", "Stop"), ("control", "Stop"),
                ("message", "Message")]
_STATE_WORDS = {"available": "Available.", "elsewhere": "Somewhere else.", "unavailable": "Not available.",
                "not_enabled": "Not enabled."}
KINDS = {"fleet_task": "fleet task", "schedule": "scheduled shift", "review": "review", "machine_job": "machine job",
         "interactive": "interactive session", "assistant": "VECTOR"}
REF_LABELS = {("github", "issue"): "GitHub issue", ("github", "pr"): "GitHub PR", ("github", "run"): "GitHub run",
              ("plane", "item"): "Plane item", ("lead", "request"): "Lead request", ("lead", "intake"): "Lead intake",
              ("lead", "ref"): "Chat message", ("brodec", "job"): "BRODEC job", ("herdr", "pane"): "Herdr pane",
              ("claude", "session"): "Claude Code", ("codex", "session"): "Codex", ("matrix", "event"): "Chat event"}



class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect: the answer is the 3xx itself, an HTTPError."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECTS = urllib.request.build_opener(_NoRedirect)

class Problem(Exception):
    """Something to say to the person at the terminal, and the exit code it ends with."""
    code = 1

    def __init__(self, words, status=None, body=None):
        super().__init__(words)
        self.words = words
        self.status = status       # the store's HTTP status, for a refusal
        self.body = body or {}     # the store's JSON answer to it

    @property
    def reason(self):
        """The store's error code (`already_answered`, `stale_version`, …), or ""."""
        e = self.body.get("error") if isinstance(self.body, dict) else None
        return e.get("code") if isinstance(e, dict) and isinstance(e.get("code"), str) else ""


class Bad(Problem):
    code = BAD


class Denied(Problem):
    code = DENIED


class NotFound(Denied):
    pass


class SignedOut(Denied):
    """No usable sign-in on this computer: never signed in, signed out, or the sign-in expired
    (its refresh was refused for good). A screen says "Sign in again"; only `bromigos login`
    mends it."""


SIGNED_OUT = "you're not signed in. Run `bromigos login` first."
SIGN_IN_EXPIRED = "your Bromigos sign-in expired. Run `bromigos login` to sign in again."
ENV_TOKEN_REFUSED = ("the store refused your sign-in: the token in BROMIGOS_TOKEN. Make a new one, or unset "
                     "BROMIGOS_TOKEN to use `bromigos login`'s.")


def _env_token():
    """BROMIGOS_TOKEN, when it's set: the only token used then, never refreshed."""
    try:
        import bromigos_account
        return bromigos_account._env_token("bromigos")
    except Exception:
        return os.environ.get("BROMIGOS_TOKEN", "").strip() or None


def _signed_out_words():
    try:
        import bromigos_account
        if bromigos_account.status("bromigos").get("expired"):
            return SIGN_IN_EXPIRED
    except Exception:
        pass
    return SIGNED_OUT


class Unreachable(Problem):
    code = UNREACHABLE


class Conflict(Problem):
    """409: already answered, a newer version, expired or withdrawn. The outcome is printed."""
    code = UNREACHABLE


def now():
    return time.time()


sleep = time.sleep


# ------------------------------------------------------------------ text

def clean(text, limit=200, renamed=True):
    """Text someone else wrote, safe to print: one line, no escape sequence or control
    character, nothing invisible, at most `limit` characters ("…" marks a cut). `renamed`: a ghost's
    old callsign as its new name; not where the name is a person's or a record's."""
    if text is None or isinstance(text, (dict, list, bool)):
        return ""
    text = str(text)[:8 * max(1, int(limit)) + 64]
    text = " ".join(_INVISIBLE.sub("", _BREAK.sub(" ", _ESCAPE.sub("", text))).split())
    return cut(W.unlegacy(text) if renamed else text, limit)


def cut(text, n):
    return text if len(text) <= n else text[:max(1, n - 1)].rstrip() + "…"


def link(v):
    """A plain http(s) address from a record, or "" for anything else."""
    v = clean(v, 500)
    return v if _URL.fullmatch(v) else ""


def wrap(text, indent, width=WIDTH, first=None):
    """`text` in lines of at most `width`, each after `indent` (the first after `first`).
    A word longer than a line (an address) has a line of its own, never cut."""
    lead, lines, line = first if first is not None else indent, [], ""
    for word in text.split():
        cand = f"{line} {word}" if line else word
        if line and len(lead) + len(cand) > width:
            lines.append(lead + line)
            lead, line = indent, word
        else:
            line = cand
    lines.append(lead + line)
    return lines


def moment(v):
    """Seconds since the epoch from an RFC 3339 time or a number (seconds, or milliseconds), or None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        if not abs(v) < 1e15:           # no time there is, nor a number a clock takes
            return None
        return v / 1000 if v > 1e11 else float(v)
    if not isinstance(v, str):
        return None
    s = v.strip().replace("Z", "+00:00").replace("z", "+00:00")
    try:
        from datetime import datetime
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        return None
    return d.timestamp()


def ago(seconds):
    s = max(0, int(seconds))
    if s < 60:
        return "just now"
    for n, unit in ((86400, "day"), (3600, "h"), (60, "min")):
        if s >= n:
            k = s // n
            return f"{k} {unit}{'s' if unit == 'day' and k != 1 else ''} ago"
    return "just now"


def age_words(seconds):
    s = max(0, int(seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        return f"{s // 3600} h {s % 3600 // 60} min"
    return f"{s // 86400} days {s % 86400 // 3600} h"


def clock(t, with_date=True):
    """A time on this computer's clock: 2026-11-28 14:02, or 11-28 14:02 when short."""
    if t is None:
        return "?"
    return time.strftime("%Y-%m-%d %H:%M" if with_date else "%m-%d %H:%M", time.localtime(t))


def home_short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path and (path == home or path.startswith(home + os.sep)) else path


# ------------------------------------------------------------------ config and cache

def config_path(environ=os.environ):
    base = environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "bromigos", "ghosts.toml")


def cache_dir(environ=os.environ):
    base = environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "bromigos", "ghosts")


def load_config(environ=os.environ, need_url=True):
    """{"url": the store's address or None, "company": a default company or None}."""
    path = config_path(environ)
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        data = {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise Bad(f"can't read {home_short(path)}: {e}")
    url = data.get("url")
    company = data.get("company")
    if url is not None:
        parts = urllib.parse.urlsplit(url) if isinstance(url, str) else None
        if (not parts or parts.scheme not in ("http", "https") or not parts.hostname or parts.username
                or parts.password or parts.query or parts.fragment):
            raise Bad(f"`url` in {home_short(path)} must be the store's http(s) address, such as "
                      "https://sessions.example.org")
        url = url.rstrip("/")
    if company is not None and not (isinstance(company, str) and _SLUG.fullmatch(company)):
        raise Bad(f"`company` in {home_short(path)} must be a company's short name, such as example-co")
    if need_url and not url:
        raise Bad("the session store's address isn't set. Put it in "
                  f"{home_short(path)}:\n\n  url = \"https://sessions.example.org\"\n\n"
                  "Use your own lab's address. bromigOS doesn't ship one.")
    return {"url": url, "company": company}


class Cache:
    """The store's last answers, kept per request: what `ghosts` shows when the store doesn't answer."""

    def __init__(self, folder, base):
        self.folder, self.base = folder, base

    def _file(self, path):
        return os.path.join(self.folder, hashlib.sha256(f"{self.base}\n{path}".encode()).hexdigest()[:40] + ".json")

    def get(self, path):
        try:
            with open(self._file(path)) as f:
                rec = json.load(f)
            return rec["body"], float(rec["fetched_at"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def put(self, path, body, at):
        try:
            os.makedirs(self.folder, mode=0o700, exist_ok=True)
            name = self._file(path)
            tmp = f"{name}.{os.getpid()}.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump({"fetched_at": at, "body": body}, f)
            os.replace(tmp, name)
        except OSError:
            pass                                   # a cache that can't be written is only a slower next time


# ------------------------------------------------------------------ the store

def _default_token():
    import bromigos_login
    return bromigos_login.token()


def _default_refresh(used=None):
    try:
        import bromigos_account
        return bromigos_account.refresh("bromigos", used=used)
    except Exception:                              # a refresh that fails is a sign-in to do again
        return None


def _refusal(status, said, raw, headers):
    """The Problem for an HTTP refusal, with the store's body kept for whoever needs its fields."""
    try:
        body = json.loads(raw) if raw else {}
    except (ValueError, TypeError):
        body = {}
    body = body if isinstance(body, dict) else {}
    if status == 401:
        return Denied("the store refused your sign-in. Run `bromigos login` again.", status, body)
    said = said if store_reason(body) else ""          # "bad request" alone is no reason
    if status == 403:
        return Denied("the store says you may not do this" + (f": {said}" if said else ", and gave no reason."), status, body)
    if status == 404:
        return NotFound(said or "not found", status, body)
    if status == 409:
        return Conflict(said or "the store refused it (409) and gave no reason", status, body)
    if status == 410:                              # an edition withdrawn or expired, for its audience
        return Denied(said or "withdrawn", status, body)
    if status in (400, 413, 422):
        return Bad("the store didn't accept that" + (f": {said}" if said else f" ({status}) and gave no reason."), status, body)
    retry = headers.get("Retry-After") if headers else None
    return Unreachable(f"error {status}" + (f": {said}" if said and status < 500 else "") + (f", it asks to try again in {clean(retry, 20)} s" if retry else ""),
                       status, body)


def retry_after(value):
    """Retry-After in seconds (delta-seconds or an HTTP date), or None when absent or unreadable."""
    if not value:
        return None
    value = str(value).strip()
    if value.isdigit():
        return float(value)
    try:
        import email.utils
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    return max(0.0, when.timestamp() - now()) if when is not None else None


# Messages that only repeat the status. The store's fixed answers (BAD_REQUEST, FORBIDDEN, NOT_FOUND, TOO_LARGE)
# say no more than that, so they are no reason a person can act on.
NO_REASON = {"bad request", "forbidden", "not found", "body too large", "too large", "payload too large", "unauthorized", "conflict",
             "gone", "refused", "error", "unprocessable", "unprocessable entity", "too many requests", "too many", "denied", "invalid"}


def store_reason(body):
    """Why the store refused, in its own words, or "": its `say` (words for a person), else its error's message when
    that says more than the status does."""
    if not isinstance(body, dict):
        return ""
    if isinstance(body.get("say"), str) and body["say"].strip():
        return clean(body["say"], 300)
    e = body.get("error")
    said = clean((e.get("message") if isinstance(e, dict) else e) or "", 300) if isinstance(e, (dict, str)) else ""
    code = str(e.get("code") or "") if isinstance(e, dict) else ""
    plain = said.lower().rstrip(". ")
    return "" if plain in NO_REASON or plain in (code.lower(), code.lower().replace("_", " ")) else said


def refused_for_good(e):
    """Did the store say no (a 4xx), rather than not answer? Then nothing was taken, and the Problem is said as it is."""
    return isinstance(e.status, int) and 400 <= e.status < 500


def _error_words(body):
    try:
        d = json.loads(body)
    except (ValueError, TypeError):
        return ""
    if store_reason(d):
        return store_reason(d)
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, dict):
        return clean(e.get("message") or e.get("code"), 200)
    return clean(e, 200) if isinstance(e, str) else ""


class Store:
    """The session store's read API (port 8092): GET with the bearer token, JSON back."""

    def __init__(self, url, token=None, refresh=None, cache=None, timeout=TIMEOUT_S, delegation=None):
        self.url = url
        # A person's delegation to VECTOR (lib/bromigos_delegate.py): each call carries `DPoP <token>`
        # and a proof signed by VECTOR's key, never a bearer token.
        self.delegation = delegation
        self._token_fn = token or (lambda: _default_token())
        self._refresh_fn = refresh or (lambda used=None: _default_refresh(used))
        self._own_sign_in = refresh is None       # the person's own `bromigos login`, not a service token
        self.cache = cache if cache is not None else Cache(cache_dir(), url)
        self.timeout = timeout
        self._token = None
        self.down = None           # why the store didn't answer, once it hasn't
        self.asked = 0             # requests sent, each try counted
        self.stale = None          # the oldest cached answer shown instead: its time
        self.offline_ok = True     # answer from the cache when the store doesn't (not while watching)
        # A long-lived client (the coordinator's MCP server) turns these on; a one-shot command keeps them off:
        self.retries = 0           # more tries after a 502/503/504, or (a GET's) a dropped or refused connection
        self.refresh_on = (401,)   # statuses that get one try with a fresh token
        self.sleep = sleep

    @property
    def host(self):
        return urllib.parse.urlsplit(self.url).netloc

    def fresh(self):
        """Forget what one command keeps: that the store didn't answer, how stale the cache was, and the
        token (its source is asked again, and a seat's signs in again once its token is near expiry)."""
        self.down = None
        self.stale = None
        self._token = None

    def token(self):
        if self._token is None:
            t = self._token_fn()
            if not t:
                raise SignedOut(_signed_out_words())
            self._token = t
        return self._token

    def _request(self, path, headers=None, timeout=None, method="GET", body=None):
        """An open response for METHOD path, after one refresh on 401 (and on each status in
        self.refresh_on). With self.retries, a 502/503/504 and a GET's lost connection are tried
        again, each on a new connection, after Retry-After (at most RETRY_WAIT_S) or a short backoff.
        Raises Problem; a refusal carries the HTTP status and the store's JSON body (`.status`, `.body`)."""
        data = json.dumps(body).encode() if body is not None else None
        refreshed, tries = False, 0
        while True:
            self.asked += 1
            auth = (self.delegation.headers(method, self.url + path) if self.delegation is not None
                    else {"Authorization": f"Bearer {self.token()}"})
            req = urllib.request.Request(self.url + path, data=data, method=method, headers={
                **auth, "Accept": "application/json",
                "User-Agent": "bromigos-ghosts/1", **({"Content-Type": "application/json"} if data else {}),
                **(headers or {})})
            try:
                # A request with a proof of the owner's (Vector-Evidence, Ghost-Owner) follows no redirect: urllib would
                # copy its headers to wherever the redirect points.
                opener = _NO_REDIRECTS.open if headers else urllib.request.urlopen
                return opener(req, timeout=timeout or self.timeout)
            except urllib.error.HTTPError as e:
                raw = e.read(64 << 10)
                e.close()
                said = _error_words(raw)
                if self.delegation is not None and e.code == 401 and not refreshed:
                    refreshed = True
                    self.delegation.forget()     # the next try refreshes, and finds a revoked grant out
                    continue
                if self.delegation is None and e.code in self.refresh_on and not refreshed:
                    refreshed = True
                    used, self._token = self._token, None
                    # (with BROMIGOS_TOKEN set the default refresh is None: that token is used
                    # alone, and the keyring isn't read)
                    fresh = self._refresh_fn(used) if self._own_sign_in else self._refresh_fn()
                    if fresh:
                        self._token = fresh
                        continue
                    if e.code == 401 and self._own_sign_in and used and used == _env_token():
                        raise Denied(ENV_TOKEN_REFUSED, 401, _refusal(e.code, said, raw, e.headers).body)
                    if e.code == 401 and self._own_sign_in and _signed_out_words() == SIGN_IN_EXPIRED:
                        raise SignedOut(SIGN_IN_EXPIRED, 401, {})
                if e.code in BUSY and tries < self.retries:
                    self.sleep(self._wait(tries, e.headers))
                    tries += 1
                    continue
                raise _refusal(e.code, said, raw, e.headers)
            except (urllib.error.URLError, OSError, ValueError) as e:
                reason = getattr(e, "reason", None) or e
                # A dropped, reset or refused connection is tried again on a new one; a timeout isn't
                # (the store took the time already), nor a write that may have arrived.
                if (method == "GET" and isinstance(reason, OSError) and not isinstance(reason, TimeoutError)
                        and tries < self.retries):
                    self.sleep(self._wait(tries, None))
                    tries += 1
                    continue
                raise Unreachable(clean(str(reason), 120) or "no answer")

    @staticmethod
    def _wait(tries, headers):
        """Seconds before the next try: the store's Retry-After (seconds or a date), else 0.5, 1, 2 …;
        never more than RETRY_WAIT_S."""
        asked = retry_after(headers.get("Retry-After") if headers else None)
        return min(RETRY_WAIT_S, asked if asked is not None else 0.5 * (2 ** tries))

    def send(self, method, path, body, params=None, timeout=None, headers=None):
        """The JSON answer to a write (POST or PUT with a JSON body), or to a read the store answers
        only to a POST (the coordinator's seat's reads, which wait for the company's broker: a longer
        `timeout`). Never cached, never from the cache: a request the store didn't answer is Unreachable. `headers`: sent, never kept."""
        with self._request(self._path(path, params), method=method, body=body, timeout=timeout, headers=headers) as r:
            raw = r.read(1 << 20)
        try:
            out = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise Unreachable("it answered with something that isn't JSON")
        if not isinstance(out, dict):
            raise Unreachable("it answered with something that isn't a JSON object")
        return out

    @staticmethod
    def _path(path, params):
        q = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        return path + ("?" + urllib.parse.urlencode(q) if q else "")

    def get(self, path, params=None, cached=True, timeout=None):
        """The JSON answer to GET path?params. When the store doesn't answer, the last answer
        kept for it (self.stale says how old), else Unreachable. `timeout`: for a route that holds
        the request (a long poll), its hold plus the usual time."""
        full = self._path(path, params)
        missed = None
        if self.down is None:
            try:
                with self._request(full, timeout=timeout) as r:
                    raw = r.read(16 << 20)
                try:
                    body = json.loads(raw)
                except ValueError:
                    raise Unreachable("it answered with something that isn't JSON")
                if not isinstance(body, dict):
                    raise Unreachable("it answered with something that isn't a JSON object")
                if body.get("schema") not in (None, STORE_SCHEMA):
                    raise Unreachable(f"it speaks schema {clean(body.get('schema'), 10)}, and this bromigos "
                                      f"reads {STORE_SCHEMA}. Update bromigOS.")
                if cached:
                    self.cache.put(full, body, now())
                return body
            except Unreachable as e:
                self.down, missed = e.words, e
        if not self.offline_ok:
            raise missed or Unreachable(self.down)        # this request's own, with its status
        hit = self.cache.get(full) if cached else None
        if hit is None:
            raise Unreachable(f"the session store at {self.host} didn't answer: {self.down}. "
                              "Nothing from it is kept on this computer yet.")
        body, at = hit
        self.stale = at if self.stale is None else min(self.stale, at)
        return body

    def stream(self, path, after):
        """The SSE stream at path, resuming after seq `after`: an open response."""
        return self._request(self._path(path, {"after": after}),
                             headers={"Accept": "text/event-stream", "Last-Event-ID": str(after),
                                      "Cache-Control": "no-cache"}, timeout=STREAM_IDLE_S)


def q(part):
    return urllib.parse.quote(str(part), safe="")


def companies(store, cfg, given):
    """The companies to read: --company, else the config's, else every one you're a member of."""
    if given:
        if not _SLUG.fullmatch(given):
            raise Bad(f"{clean(given, 40)!r} isn't a company's short name (lower case, digits and dashes)")
        return [given]
    if cfg.get("company"):
        return [cfg["company"]]
    me = store.get("/v1/me")
    slugs = [t.get("slug") for t in me.get("tenants") or [] if isinstance(t, dict)]
    slugs = [s for s in slugs if isinstance(s, str) and _SLUG.fullmatch(s)]
    if not slugs:
        raise Denied("your account isn't a member of any company in this store.")
    return slugs


def parse_ref(text):
    """(kind, value) for a REF: session, gs, github, plane, lead or brodec."""
    t = (text or "").strip()
    if _SES.fullmatch(t):
        return "session", t
    m = _GS.fullmatch(t)
    if m:
        return "gs", f"GS-{int(m.group(1))}"
    if _GITHUB.fullmatch(t):
        return "github", t
    if _PLANE.fullmatch(t):
        proj, n = t[6:].rsplit("-", 1)
        return "plane", f"plane:{proj.upper()}-{n}"
    if _LEAD.fullmatch(t):
        return "lead", t
    m = _BRODEC.fullmatch(t)
    if m:
        return "brodec", t
    raise Bad(f"{clean(t, 60)!r} isn't a session reference. Give one of: {REF_FORMS}.")


def find_session(store, slugs, ref):
    """(company, session id) for a parsed REF, asking each company's store in turn."""
    kind, value = ref
    if kind == "session" and len(slugs) == 1:
        return slugs[0], value
    hits = []
    for slug in slugs:
        try:
            if kind == "session":
                store.get(f"/v1/t/{q(slug)}/sessions/{q(value)}")
                hits.append((slug, value))
                continue
            got = store.get(f"/v1/t/{q(slug)}/resolve", {"ref": value})
        except NotFound:
            continue
        sid = got.get("session_id")
        if isinstance(sid, str) and _SES.fullmatch(sid):
            hits.append((slug, sid))
    if not hits:
        raise NotFound(f"no session {value} that you can see"
                       + (f" in {slugs[0]}" if len(slugs) == 1 else "") + ".")
    if len(hits) > 1:
        raise Bad(f"{value} matches a session in more than one company ({', '.join(h[0] for h in hits)}). "
                  "Say which with --company.")
    return hits[0]


def rows_of(page):
    for key in ("sessions", "rows", "items"):
        if isinstance(page.get(key), list):
            return [r for r in page[key] if isinstance(r, dict)]
    return []


def cursor_of(page):
    for key in ("next", "cursor", "next_cursor"):
        if page.get(key):
            return page[key]
    return None


def list_sessions(store, slug, limit=None, every=False):
    """(rows, more) for one company: newest change first."""
    rows, cursor = [], None
    for _ in range(50 if every else 1):
        page = store.get(f"/v1/t/{q(slug)}/sessions", {"limit": limit, "cursor": cursor})
        rows += rows_of(page)
        cursor = cursor_of(page)
        if not cursor:
            break
    return rows, bool(cursor)


def detail(store, slug, sid):
    """The session with its work, attempts, provider refs and capabilities, flattened."""
    d = store.get(f"/v1/t/{q(slug)}/sessions/{q(sid)}")
    s = dict(d.get("session") if isinstance(d.get("session"), dict) else d)
    for key in ("work", "attempts", "provider_refs", "capabilities", "edges", "children"):
        if key not in s or s.get(key) is None:
            s[key] = d.get(key)
    s.pop("schema", None)
    return s


def _link_row(s):
    """What a linked session's line needs, from its session detail."""
    w = s.get("work") if isinstance(s.get("work"), dict) else {}
    snap = s.get("snapshot") if isinstance(s.get("snapshot"), dict) else {}
    sid = s.get("session_id")
    return {"session_id": sid if isinstance(sid, str) and _SES.fullmatch(sid) else None,
            "short_id": s.get("short_id") if isinstance(s.get("short_id"), str) and _GS.fullmatch(s.get("short_id")) else None,
            "title": s.get("title") or w.get("title"), "kind": s.get("kind"), "ghost": s.get("ghost"),
            "phrase": snap.get("phrase") or snap.get("lane"), "closed_at": s.get("closed_at")}


MAX_CHILDREN = 10                   # a page reads at most this many child sessions


def _linked_row(store, slug, sid):
    """One linked session read once more from the store: its row with the `bromigos-shift:`
    link that opens its page in BRODEC, {"hidden": True} when this account can't open it,
    or {"unread": True} when the store didn't answer for it."""
    try:
        row = _link_row(detail(store, slug, sid))
    except (Denied, Bad):                           # 404 or 403: gone, or not this account's to see;
        return {"hidden": True}                     # 400: an id the store doesn't take
    except Unreachable:                             # the store went quiet and kept nothing for it
        return {"unread": True}
    ref = row["short_id"] or row["session_id"]
    row["link"] = f"bromigos-shift:/c/{slug}/s/{ref}" if ref and isinstance(slug, str) and _SLUG.fullmatch(slug) else None
    return row


def _child_ids(s):
    """The session ids the detail's `children` names, in its order, each once: an id, or an
    object with `session_id`. Anything else, the session itself and its parent are left out."""
    out = []
    kids = s.get("children")
    for k in kids if isinstance(kids, list) else []:
        cid = k.get("session_id") if isinstance(k, dict) else k
        if isinstance(cid, str) and _SES.fullmatch(cid) and cid not in out \
                and cid not in (s.get("session_id"), s.get("parent_session_id")):
            out.append(cid)
    return out


def linked(store, slug, s):
    """The sessions linked to this one, ready for a page: {"parent": row or None, "children":
    [row, ...], "more": n}. The store names the parent in the detail's `parent_session_id` and
    the sessions that came from this one in `children`; each is read once more from the store
    (see `_linked_row`), at most MAX_CHILDREN children, and `more` counts the rest."""
    pid = s.get("parent_session_id")
    parent = None
    if isinstance(pid, str) and _SES.fullmatch(pid) and pid != s.get("session_id"):
        parent = _linked_row(store, slug, pid)
    kids = _child_ids(s)
    return {"parent": parent, "children": [_linked_row(store, slug, c) for c in kids[:MAX_CHILDREN]],
            "more": max(0, len(kids) - MAX_CHILDREN)}


def events_after(store, slug, sid, after, pages=EVENT_PAGES):
    """Events after seq `after`, in seq order, paging until the store says there are no more."""
    out = []
    for _ in range(pages):
        page = store.get(f"/v1/t/{q(slug)}/sessions/{q(sid)}/events", {"after": after, "limit": EVENT_PAGE})
        evs = sorted((e for e in page.get("events") or [] if isinstance(e, dict) and _seq(e) is not None), key=_seq)
        evs = [e for e in evs if _seq(e) > after]
        out += evs
        if not evs or ("next" in page and not page.get("next")):
            break
        after = _seq(evs[-1])
    return out


def _seq(e):
    s = e.get("seq")
    return s if isinstance(s, int) and not isinstance(s, bool) and s > 0 else None


# ------------------------------------------------------------------ how things are said

def capability_lines(caps, keys=None):
    """The store's capability guidance and what an offered Stop does."""
    caps = caps if isinstance(caps, dict) else {}
    known = [k for k, _ in CAPABILITIES]
    order = [(k, label) for k, label in CAPABILITIES if k in caps] + \
            [(k, clean(k, 20).replace("_", " ").capitalize()) for k in sorted(caps) if k not in known]
    lines = []
    control = "control" if isinstance(caps.get("control"), dict) else "steer"
    for key, label in order:
        if keys is not None and key not in keys:
            continue
        indent, first = " " * 15, f"  {label + ':':<13}"
        cap = caps[key]
        if key == control and isinstance(cap, dict) and W.can_stop(cap):
            lines += wrap(W.STOP_WORDS, indent, first=first)
            address = W.stop_destination(cap["open"])
            say = capability_say(cap).replace(address, "").strip()
            if say:
                lines += wrap(say, indent)
            lines.append(indent + address)
        else:
            lines += wrap(cap_words(cap), indent, first=first)
    return lines


def capability_say(c):
    return clean(c.get("say"), 300) or _STATE_WORDS.get(c.get("state"), "Not said.")


def cap_words(c):
    if not isinstance(c, dict):
        return clean(c, 200) or "Not said."
    say = capability_say(c)
    url = link(c.get("open"))
    other = clean(c.get("open"), 200) if c.get("open") and not url else ""
    where = url or other
    return say + (f" {where}" if where and where not in say else "")


def cap_summary(caps, keys):
    """`Diff, Stop, Terminal: In BRODEC.`: the chosen capabilities, those that say the same together."""
    groups = {}
    labels = dict(CAPABILITIES)
    for key in keys:
        if key in (caps or {}):
            c = caps[key]
            say = clean(c.get("say"), 120) or _STATE_WORDS.get(c.get("state"), "Not said.")
            groups.setdefault(say, []).append(labels.get(key, key))
    return " ".join(f"{', '.join(names)}: {say}" for say, names in groups.items())


def ref_label(r):
    key = (clean(r.get("provider"), 20), clean(r.get("native_kind"), 20))
    return REF_LABELS.get(key, " ".join(x for x in key if x) or "Reference")


def event_words(e):
    """One event in plain words, from its type and payload; None for a type this bromigos doesn't know."""
    t = e.get("type")
    p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
    g = lambda k, n=120: clean(p.get(k), n)  # noqa: E731
    if p.get("expired"):
        return f"{clean(t, 30)} (its words have expired)"
    if t == "session.opened":
        return "Opened" + (f": {g('title')}" if g("title") else "")
    if t == "ref.added":
        r = {"provider": p.get("provider"), "native_kind": p.get("native_kind")}
        return f"Linked {ref_label(r)} {g('display') or g('native_id')}".rstrip()
    if t == "intake.received":
        return "You asked" + (f": “{g('quote', 160)}”" if g("quote") else "")
    if t == "intake.outcome":
        return "The lead answered" + (f": {g('outcome')}" if g("outcome") else "")
    if t == "ticket.filed":
        return "Ticket filed" + (f": {g('display') or g('ref')}" if g("display") or g("ref") else "")
    if t == "attempt.started":
        bits = [b for b in (g("mode", 20), g("engine", 40)) if b]
        return "Attempt started" + (f" ({', '.join(bits)})" if bits else "")
    if t == "attempt.cancelled":
        return "Attempt cancelled" + (f": {g('reason')}" if g("reason") else "")
    if t == "attempt.finished":
        return "Attempt finished" + (f": {g('outcome', 60)}" if g("outcome") else "")
    if t == "state.changed":
        return g("phrase") or g("lane") or "State changed"
    if t == "review.verdict":
        return "Review: " + verdict_words(p)
    if t == "contract.recorded":
        return "Acceptance contract recorded" + (f": {g('summary')}" if g("summary") else "")
    if t == "decision.recorded":
        return "Decision recorded" + (f": {g('summary')}" if g("summary") else "")
    if t == "receipt.published":
        return "Receipt published" + (f" {link(p.get('url'))}" if link(p.get("url")) else "")
    if t in ("pr.opened", "pr.merged", "pr.closed"):
        verb = {"pr.opened": "opened", "pr.merged": "merged", "pr.closed": "closed unmerged"}[t]
        return f"Pull request {g('display') or ''} {verb}".replace("  ", " ")
    if t == "correction":
        return f"Correction to {clean(e.get('parent_seq'), 12) or '?'}" + (f": {g('note')}" if g("note") else "")
    return None


def verdict_words(p):
    who = clean(p.get("reviewer"), 40)
    words = clean(p.get("verdict"), 40) or "?"
    cov = p.get("coverage")
    if isinstance(cov, dict) and isinstance(cov.get("checked"), int) and isinstance(cov.get("total"), int):
        words += f", coverage {cov['checked']} of {cov['total']}"
    elif isinstance(cov, dict) and cov:
        words += ", coverage " + ", ".join(f"{clean(k, 20)} {clean(v, 20)}" for k, v in list(cov.items())[:6])
    elif isinstance(cov, (int, float, str)) and not isinstance(cov, bool) and str(cov):
        words += f", coverage {clean(cov, 40)}"
    if who:
        words += f" ({who})"
    return words


def event_line(e, width=WIDTH):
    """`  14  11-28 14:02  words`, or None for a type this bromigos doesn't know (readers skip them)."""
    words = event_words(e)
    if words is None:
        return None
    head = f"{_seq(e):>5}  {clock(moment(e.get('occurred_at')) or moment(e.get('recorded_at')), False)}  "
    return wrap(words, " " * len(head), width, first=head)


def session_title(s):
    w = s.get("work") if isinstance(s.get("work"), dict) else {}
    return clean(s.get("title") or w.get("title"), 120) or "(no title)"


def short_of(s):
    return clean(s.get("short_id"), 12) or clean(s.get("session_id"), 40)


def ghost_of(s):
    """The session's ghost as a screen says it: "Builder · Max"; a ghost's session whose record
    names none shows the ghost its kind implies; "" for a person's own session."""
    return W.ghost_name(s.get("ghost"), s.get("kind"))


def render_list(blocks, t):
    """`bromigos ghosts`: each company's sessions, two lines each, newest change first."""
    out = []
    for slug, rows, more in blocks:
        out.append(f"{slug}: {len(rows)} session{'' if len(rows) == 1 else 's'}" + (" (more: --all)" if more else ""))
        if not rows:
            out += ["  Nothing yet: your ghosts haven't started any work here.", ""]
            continue
        idw = max([7] + [len(short_of(s)) + 2 for s in rows])
        for s in rows:
            sid = short_of(s)
            when = moment(s.get("updated_at")) or moment((s.get("snapshot") or {}).get("updated_at"))
            right = ago(t - when) if when else ""
            room = WIDTH - 2 - idw - len(right) - 2
            out.append(f"  {sid:<{idw}}{cut(session_title(s), room):<{room}}  {right}".rstrip())
            snap = s.get("snapshot") if isinstance(s.get("snapshot"), dict) else {}
            bits = [clean(snap.get("phrase"), 60) or clean(snap.get("lane"), 30) or "No state yet",
                    KINDS.get(s.get("kind"), clean(s.get("kind"), 30))]
            if ghost_of(s):
                bits.append(ghost_of(s))
            out.append(cut(" " * (2 + idw) + " · ".join(b for b in bits if b), WIDTH))
        out.append("")
    return "\n".join(out).rstrip()


def _link_entry(label, slug, row, company_flag):
    """One linked session's lines under its label. One this account can't open is said in
    words, never by id."""
    lead = f"  {label:<12}"
    pad = " " * len(lead)
    if row.get("hidden"):
        return [lead + "a session you can't open"]
    if row.get("unread"):
        return [lead + "a session the store didn't send"]
    out = []
    ref = row.get("short_id") or row.get("session_id")
    title = clean(row.get("title"), 120) or "Unnamed session"
    bits = [KINDS.get(row.get("kind"), clean(row.get("kind"), 30)),
            W.ghost_name(row.get("ghost"), row.get("kind")),
            "closed" if moment(row.get("closed_at")) else clean(row.get("phrase"), 40)]
    head = f"{row.get('short_id')}  " if row.get("short_id") else ""
    out.extend(wrap(title, " " * (len(lead) + len(head)), first=lead + head))
    tail = " · ".join(b for b in bits if b)
    if tail:
        out.extend(wrap(tail, pad))
    if ref:
        out.append(pad + f"bromigos ghosts show {ref}" + (f" --company {slug}" if company_flag else ""))
    if row.get("link"):                             # a click opens it in BRODEC (docs/shift.md)
        out.append(pad + row["link"])
    return out


def link_lines(slug, links, company_flag=False):
    """The "Linked sessions" section: the session this one came from ("Came from") and the
    sessions that came from it ("Went to"), each with the command that opens it."""
    if not isinstance(links, dict):
        return []
    out = []
    if links.get("parent"):
        out += _link_entry("Came from", slug, links["parent"], company_flag)
    for i, row in enumerate(links.get("children") or []):
        out += _link_entry("Went to" if i == 0 else "", slug, row, company_flag)
    if links.get("more"):
        out.append(" " * 14 + f"and {links['more']} more")
    return ["", "Linked sessions"] + out if out else []


def render_show(slug, s, events, t, links=None, company_flag=False):
    """`bromigos ghosts show REF`: what the session is, where it lives, and what happened."""
    out = []
    sid = short_of(s)
    out += wrap(session_title(s), " " * (len(sid) + 2), first=f"{sid}  ")
    bits = [slug, KINDS.get(s.get("kind"), clean(s.get("kind"), 30))]
    if moment(s.get("opened_at")):
        bits.append(f"opened {clock(moment(s.get('opened_at')))}")
    if moment(s.get("closed_at")):
        bits.append(f"closed {clock(moment(s.get('closed_at')))}")
    out.append(" · ".join(b for b in bits if b))
    snap = s.get("snapshot") if isinstance(s.get("snapshot"), dict) else {}
    when = moment(snap.get("updated_at")) or moment(s.get("updated_at"))
    now_line = clean(snap.get("phrase"), 100) or clean(snap.get("lane"), 40) or "No state yet"
    if snap.get("next_actor"):
        now_line += f" · next: {clean(snap.get('next_actor'), 30)}"
    if when:
        now_line += f" · updated {ago(t - when)}"
    out.append(f"Now: {now_line}")
    if ghost_of(s):
        out.append(f"Ghost: {ghost_of(s)}")
    addr = clean(s.get("address"), 120)
    if addr:
        out.append(f"Address: {addr}")
    work = s.get("work") if isinstance(s.get("work"), dict) else {}
    if work.get("goal_quote"):
        out += wrap(f"“{clean(work.get('goal_quote'), 500)}”", "      ", first="Goal: ")

    out += link_lines(slug, links, company_flag)

    refs = [r for r in s.get("provider_refs") or [] if isinstance(r, dict)]
    if refs:
        out += ["", "Where it lives"]
        for r in refs:
            name = clean(r.get("display") or r.get("native_id"), 60)
            text = f"{name}" + (" (proposed, not joined)" if r.get("confidence") == "proposed" else "")
            url = link(r.get("url"))
            out += wrap(text + (f" {url}" if url else ""), " " * 17, first=f"  {ref_label(r):<14} ")

    attempts = [a for a in s.get("attempts") or [] if isinstance(a, dict)]
    if attempts:
        out += ["", "Attempts"]
        for k, a in enumerate(attempts, 1):
            started = moment(a.get("started_at"))
            outcome = clean(a.get("outcome"), 30) or ("running" if not a.get("ended_at") else "ended")
            extra = [b for b in (clean(a.get("engine"), 20), clean(a.get("model"), 30)) if b]
            native = clean(a.get("native"), 60)
            if native.startswith("ghrun:"):
                extra.append("run " + native[6:])
            elif native:
                extra.append(native)
            head = f"  {k:<3}{clean(a.get('mode'), 8) or '?':<8}{clock(started)}  {outcome:<10}"
            tail = " · ".join(extra)
            if tail and len(head) + 3 + len(tail) <= WIDTH:
                out.append(f"{head}   {tail}")
            else:
                out.append(cut(head, WIDTH))
                if tail:
                    out += wrap(tail, " " * 13)

    verdicts = [e for e in events if e.get("type") == "review.verdict"]
    if verdicts:
        out += ["", "Reviews"]
        for e in verdicts:
            p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            out += wrap(verdict_words(p), "    ", first="  ")

    caps = s.get("capabilities")
    if isinstance(caps, dict) and caps:
        out += ["", "What you can do, and where"]
        out += capability_lines(caps)

    lines = [ln for ln in (event_line(e) for e in events) if ln]
    if lines:
        shown = lines[-WATCH_BACKLOG:]
        head = "Events" if len(shown) == len(lines) else f"Events (the last {len(shown)} of {len(lines)})"
        out += ["", head]
        for ln in shown:
            out += ln
    elif not events:
        out += ["", "No events yet."]
    return "\n".join(out)


def stale_banner(store, t):
    return (f"The session store at {store.host} isn't answering ({store.down}). "
            f"This is what it said {age_words(t - store.stale)} ago.")


def stale_head(store, t):
    """The first lines of a view the cache answered."""
    return "\n".join(wrap("STALE: " + stale_banner(store, t), "       ", first="")) + "\n"


# ------------------------------------------------------------------ watch

def sse_events(resp):
    """(id, event, data) for each event of an SSE response; comments (the heartbeat) skipped."""
    eid, etype, data = None, None, []
    while True:
        raw = resp.readline(1 << 20)
        if not raw:
            return
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line == "":
            if data:
                yield eid, etype, "\n".join(data)
            eid, etype, data = None, None, []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "id":
            eid = value
        elif field == "event":
            etype = value
        elif field == "data":
            data.append(value)


class Watch:
    """Follow one session's events in seq order: page what's missing, then stream; on a drop,
    resume after the last seq shown; on a gap, page it before going on. Each seq shows once."""

    def __init__(self, store, slug, sid, after, emit, note):
        self.store, self.slug, self.sid = store, slug, sid
        self.after, self.emit, self.note = after, emit, note
        self.base = f"/v1/t/{q(slug)}/sessions/{q(sid)}"
        self.session = None

    def take(self, e):
        s = _seq(e)
        if s is None or s <= self.after:
            return                                 # already shown: a replay after a resume
        self.emit(e)
        self.after = s

    def catch_up(self):
        """Page everything after self.after; True when the session is closed and all of it shown."""
        s = self.session = detail(self.store, self.slug, self.sid)
        for e in events_after(self.store, self.slug, self.sid, self.after):
            if _seq(e) != self.after + 1:
                raise Unreachable(f"the store's events skip from {self.after} to {_seq(e)}")
            self.take(e)
        last = s.get("last_seq") if isinstance(s.get("last_seq"), int) else self.after
        return bool(s.get("closed_at")) and self.after >= last

    def run(self):
        failures, ended = 0, False
        self.store.offline_ok = False              # live or nothing: a cached page could hide a gap
        while True:
            try:
                if self.catch_up():
                    return OK
                if ended:
                    self.note(f"the stream ended; resuming after {self.after}.")
                    ended = False
                with self.store.stream(self.base + "/stream", self.after) as resp:
                    failures = 0
                    for eid, etype, data in sse_events(resp):
                        try:
                            e = json.loads(data)
                        except ValueError:
                            continue
                        if not isinstance(e, dict):
                            continue
                        if _seq(e) is None and eid and eid.isdigit():
                            e["seq"] = int(eid)
                        e.setdefault("type", etype)
                        s = _seq(e)
                        if s is None or s <= self.after:
                            continue
                        if s > self.after + 1:
                            self.note(f"missed {self.after + 1}" + (f"–{s - 1}" if s - 1 > self.after + 1 else "")
                                      + "; reading them from the store.")
                            break                  # page the gap (catch_up), then stream again
                        self.take(e)
                    else:
                        ended = True               # said once the store says the session goes on
            except (Denied, Bad):
                raise
            except Unreachable as e:
                self.store.down = None             # a new try each time, not the cache
                failures += 1
                if failures > RECONNECTS:
                    raise Unreachable(f"the session store at {self.store.host} stopped answering "
                                      f"({e.words}). The last event shown was {self.after}.")
                self.note(f"the store didn't answer ({e.words}); trying again after {self.after}.")
                sleep(min(15, 2 ** (failures - 1)))
            except (OSError, ValueError) as e:     # a drop mid-stream: resume after what was shown
                failures += 1
                if failures > RECONNECTS:
                    raise Unreachable(f"the stream from {self.store.host} kept dropping. "
                                      f"The last event shown was {self.after}.")
                self.note(f"the stream dropped ({clean(str(e), 60) or 'no reason given'}); "
                          f"resuming after {self.after}.")
                sleep(min(15, 2 ** (failures - 1)))


# ------------------------------------------------------------------ this computer: BRODEC

def brodecd_socket(environ=os.environ):
    """brodec_proto::default_socket_path: $XDG_RUNTIME_DIR/brodec/brodecd.sock."""
    run = environ.get("XDG_RUNTIME_DIR")
    return os.path.join(run, "brodec", "brodecd.sock") if run else None


def brodecd_machines(path, timeout=BRODEC_TIMEOUT_S):
    """Ask your own brodecd for its machines (protocol v1, command `machines`): a JSON line
    `{"v":1,"id":…,"cmd":"machines"}` out, one `{"v":1,"id":…,"ok":…,"result"|"error":…}` back.
    (state, machines or None, words): state ok, not_running, not_signed_in or error."""
    if not path or not os.path.exists(path):
        return "not_running", None, "BRODEC isn't running on this computer."
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall(json.dumps({"v": BRODEC_API, "id": "ghosts", "cmd": "machines"}).encode() + b"\n")
            buf = bytearray()
            while b"\n" not in buf:
                chunk = s.recv(1 << 16)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > BRODEC_MAX:
                    return "error", None, "brodecd's answer was too long."
    except (ConnectionRefusedError, FileNotFoundError):
        return "not_running", None, "BRODEC isn't running on this computer."
    except OSError as e:
        return "error", None, f"couldn't ask brodecd: {clean(str(e), 80)}."
    try:
        answer = json.loads(bytes(buf).split(b"\n", 1)[0])
    except ValueError:
        return "error", None, "brodecd answered with something that isn't JSON."
    if not isinstance(answer, dict):
        return "error", None, "brodecd answered with something unexpected."
    if not answer.get("ok"):
        err = answer.get("error") if isinstance(answer.get("error"), dict) else {}
        code = err.get("code")
        if code == "not_logged_in":
            return "not_signed_in", None, "BRODEC isn't signed in on this computer."
        if code == "unsupported_version":
            return "error", None, "this brodecd speaks another protocol version. Update BRODEC or bromigOS."
        return "error", None, f"brodecd said: {clean(err.get('message') or code, 100) or 'no reason'}."
    machines = answer.get("result")
    if not isinstance(machines, list):
        return "error", None, "brodecd's machine list wasn't a list."
    return "ok", [m for m in machines if isinstance(m, dict)], ""


BRODEC_CAPS = {
    "events": {"state": "elsewhere", "say": "In BRODEC.", "open": None},
    "transcript": {"state": "elsewhere", "say": "In BRODEC, on the job's page.", "open": None},
    "diff": {"state": "elsewhere", "say": "In BRODEC.", "open": None},
    "receipt": {"state": "elsewhere", "say": "In BRODEC, in the job's result.", "open": None},
    "terminal": {"state": "elsewhere", "say": "In BRODEC.", "open": None},
    "screen": {"state": "elsewhere", "say": "In BRODEC, from the machine's terminal.", "open": None},
    "steer": {"state": "elsewhere", "say": "In BRODEC.", "open": None},
    "message": {"state": "not_enabled", "say": "Not enabled yet.", "open": None},
}
LIVE_JOB = ("sent", "queued", "running", "waiting_reply", "finishing", "pushing")    # JobView::is_live
JOB_WORDS = {"sent": "sent", "queued": "queued", "running": "running", "waiting_reply": "needs you",
             "finishing": "finishing", "pushing": "pushing", "done": "done", "failed": "failed",
             "stopped": "stopped", "refused": "refused", "pushed": "pushed"}


def brodec_jobs(machines, ended=5):
    """The jobs worth listing: every live one, then the newest `ended` that aren't."""
    jobs = []
    for m in machines:
        owned = m.get("machine") if isinstance(m.get("machine"), dict) else {}
        name = clean(owned.get("name"), 40) or clean(owned.get("machine_id"), 12) or "?"
        for j in m.get("jobs") or []:
            if isinstance(j, dict) and isinstance(j.get("job_id"), str):
                jobs.append(local_job(j, name))
    live = [j for j in jobs if j["live"]]
    done = sorted((j for j in jobs if not j["live"]), key=lambda j: -(j["updated_at"] or 0))[:ended]
    return sorted(live, key=lambda j: -(j["started_at"] or j["requested_at"] or 0)) + done


def local_job(j, machine):
    pushed = j.get("pushed") if isinstance(j.get("pushed"), dict) else {}
    result = j.get("result") if isinstance(j.get("result"), dict) else {}
    ms = lambda k: (j.get(k) / 1000) if isinstance(j.get(k), (int, float)) and j.get(k) > 0 else None  # noqa: E731
    return {"job_id": clean(j.get("job_id"), 64), "machine": machine, "machine_id": clean(j.get("machine_id"), 64),
            "state": clean(j.get("state"), 20), "live": j.get("state") in LIVE_JOB,
            "repo": clean(j.get("repo"), 100), "task": clean(j.get("task"), 200), "engine": clean(j.get("engine"), 30),
            "mode": clean(j.get("mode"), 20), "branch": clean(j.get("branch") or result.get("branch"), 100),
            "requested_at": ms("requested_at"), "started_at": ms("started_at"), "updated_at": ms("updated_at"),
            "seq": j.get("seq") if isinstance(j.get("seq"), int) else None,
            "files": len(result.get("files") or []) if isinstance(result.get("files"), list) else None,
            "insertions": result.get("insertions") if isinstance(result.get("insertions"), int) else None,
            "deletions": result.get("deletions") if isinstance(result.get("deletions"), int) else None,
            "pr_url": link(pushed.get("pr_url")), "capabilities": BRODEC_CAPS}


# ------------------------------------------------------------------ this computer: Claude Code

CLAUDE_CAPS = {
    "events": {"state": "not_enabled", "say": "Not in the session store.", "open": None},
    "transcript": {"state": "available", "say": "Available on this computer.", "open": None},
    "diff": {"state": "unavailable", "say": "Not kept.", "open": None},
    "receipt": {"state": "unavailable", "say": "No receipt for local sessions.", "open": None},
    "terminal": {"state": "unavailable", "say": "Not available from here.", "open": None},
    "screen": {"state": "unavailable", "say": "Unavailable: not recorded.", "open": None},
    "steer": {"state": "not_enabled", "say": "Not enabled.", "open": None},
    "message": {"state": "not_enabled", "say": "Not enabled.", "open": None},
}
_CLAUDE_FILE = re.compile(r"projects/[^/]+/" + UUID_RE + r"\.jsonl")


def claude_root(environ=os.environ):
    return os.path.realpath(environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))


def _readable(root, path):
    """Only a session transcript, projects/<project>/<uuid>.jsonl, under the root: never Claude
    Code's login, keys, settings or anything else there."""
    try:
        rp = os.path.realpath(path)
    except (OSError, ValueError):
        return False
    return rp.startswith(root + os.sep) and bool(_CLAUDE_FILE.fullmatch(rp[len(root) + 1:]))


def _last_record(f, size, prefix):
    """The last line of the file that starts with `prefix`, parsed, searching back from the end."""
    end = size
    while end > 0 and size - end < TAIL_SCAN:
        start = max(0, end - (1 << 20))
        f.seek(start)
        block = f.read(end - start + len(prefix) + 1)       # the overlap: a match across the edge
        at = block.rfind(b"\n" + prefix)
        pos = start + at + 1 if at >= 0 else 0 if start == 0 and block.startswith(prefix) else None
        if pos is not None:
            f.seek(pos)
            try:
                rec = json.loads(f.readline(1 << 20))
            except ValueError:
                return None
            return rec if isinstance(rec, dict) else None
        end = start
    return None


def claude_meta(root, path):
    """A session's metadata, read from its transcript: its project (the folder it ran in) and its
    title (Claude Code's own one-line title). Never what was said."""
    if not _readable(root, path):
        return None
    try:
        st = os.stat(path)
        with open(path, "rb") as f:
            head = f.read(256 << 10)
            cwd = None
            for line in head.split(b"\n")[:400]:
                if b'"cwd"' in line:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(rec, dict) and isinstance(rec.get("cwd"), str):
                        cwd = rec["cwd"]
                        break
            title = _last_record(f, st.st_size, b'{"type":"ai-title"') or {}
            title = title.get("aiTitle")
            if not title:
                title = (_last_record(f, st.st_size, b'{"type":"summary"') or {}).get("summary")
    except OSError:
        return None
    sid = os.path.basename(path)[:-6]
    return {"session_id": sid, "project": home_short(cwd) if cwd else None, "title": clean(title, 120) or None,
            "last_activity": st.st_mtime, "path": home_short(path), "capabilities": dict(
                CLAUDE_CAPS, transcript=dict(CLAUDE_CAPS["transcript"], open=home_short(path)))}


def claude_sessions(root, limit=10, t=None):
    t = now() if t is None else t
    files = []
    for f in glob.glob(os.path.join(glob.escape(root), "projects", "*", "*.jsonl")):
        if re.fullmatch(UUID_RE, os.path.basename(f)[:-6]) and _readable(root, f):
            try:
                files.append((os.stat(f).st_mtime, f))
            except OSError:
                pass
    out = []
    for _, f in sorted(files, reverse=True)[:limit]:
        m = claude_meta(root, f)
        if m:
            m["live"] = t - m["last_activity"] < LIVE_S
            out.append(m)
    return out, len(files)


def render_local(brodec, claude, t):
    state, words, jobs = brodec["state"], brodec.get("words") or "", brodec.get("jobs") or []
    out = ["On this computer. Read here, nothing uploaded.", "", "BRODEC machine jobs"]
    if state != "ok":
        out.append(f"  {words}")
    elif not jobs:
        out.append("  No jobs on your machines.")
    for j in jobs:
        when = j["started_at"] or j["requested_at"]
        out.append(f"  {j['job_id']}  {JOB_WORDS.get(j['state'], j['state'] or '?')}")
        bits = [j["machine"]] + [b for b in (j["repo"], f"started {ago(t - when)}" if when else "") if b]
        out.append(cut("    " + " · ".join(bits), WIDTH))
        if j["task"]:
            out.append(cut(f"    {j['task']}", WIDTH))
        if j["pr_url"]:
            out.append(f"    {j['pr_url']}")
        out += wrap(cap_summary(j["capabilities"], ("diff", "steer", "terminal")), "    ")
    out += ["", "Claude Code sessions"]
    if not claude["sessions"]:
        out.append("  None on this computer.")
    for c in claude["sessions"]:
        out.append(f"  {c['session_id']}  " + ("live" if c["live"] else ago(t - c["last_activity"])))
        if c["project"]:
            out.append(cut(f"    {c['project']}", WIDTH))
        out.append(cut(f"    {c['title'] or '(no title yet)'}", WIDTH))
        out += wrap(cap_summary(c["capabilities"], ("transcript", "screen", "message")), "    ")
    if claude.get("more"):
        out.append(f"  … and {claude['more']} older (--limit N)")
    return "\n".join(out)


def render_local_job(j, t):
    out = [f"BRODEC job {j['job_id']}", f"On {j['machine']} · {JOB_WORDS.get(j['state'], j['state'] or '?')}"]
    if j["task"]:
        out += wrap(j["task"], "      ", first="Task: ")
    for label, v in (("Repo", j["repo"]), ("Branch", j["branch"]), ("Engine", " · ".join(
            b for b in (j["engine"], j["mode"]) if b)), ("Pull request", j["pr_url"])):
        if v:
            out.append(f"{label}: {v}")
    if j["files"] is not None:
        out.append(f"Changed: {j['files']} files, +{j['insertions'] or 0} −{j['deletions'] or 0}")
    for label, k in (("Started", "started_at"), ("Updated", "updated_at")):
        if j[k]:
            out.append(f"{label}: {clock(j[k])} ({ago(t - j[k])})")
    out += ["", "The session store has no record of it: BRODEC jobs stay on your devices.",
            "", "What you can do, and where"]
    out += capability_lines(j["capabilities"])
    return "\n".join(out)


# ------------------------------------------------------------------ requests, the inbox, seen, notices
#
# A ghost (or the lead) can ask a person to decide something: a *request*, Q-n in its company.
# Reading them needs `lab:read`; answering, moving your read place and your notification
# settings need `ghosts:answer`, a scope `bromigos login` asks for and a personal access token
# never has. Nothing here approves money, arming, funds, legal terms, secrets or sending in
# someone's name: the store refuses any option that would, and only the owner answers them.

ANSWER_TRIES = 3                  # an answer the store didn't answer is sent again, with the same key
NOTICE_WAIT = 25                  # seconds the store holds a notices read open when nothing's new
NOTICE_BACKLOG = 10               # notices --follow shows from before now, without --after


def device_id(environ=os.environ):
    """This computer's device id for the store (answers, read places, presence): random, made
    once, kept in $XDG_STATE_HOME/bromigos/device-id. It names no person and no machine."""
    base = environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    path = os.path.join(base, "bromigos", "device-id")
    try:
        with open(path) as f:
            got = f.read(64).strip()
        if re.fullmatch(r"dev_[0-9a-f]{32}", got):
            return got
    except OSError:
        pass
    new = "dev_" + secrets.token_hex(16)
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(new + "\n")
    except FileExistsError:
        return device_id(environ)                  # another process made it first: use theirs
    except OSError:
        pass                                       # read-only home: a new id each time, still no name
    return new


def requests_of(page):
    return [r for r in page.get("requests") or [] if isinstance(r, dict)] if isinstance(page, dict) else []


def list_requests(store, slug, state="open", session=None, limit=None, every=False):
    """(rows, more) of one company's requests: the store's list rows, newest first."""
    rows, cursor = [], None
    for _ in range(50 if every else 1):
        page = store.get(f"/v1/t/{q(slug)}/requests", {"state": state, "session": session, "limit": limit,
                                                       "cursor": cursor})
        rows += requests_of(page)
        cursor = cursor_of(page)
        if not cursor:
            break
    return rows, bool(cursor)


def get_request(store, slug, ref, cached=True):
    """One request in full (with `resolution` and `sig` once answered), by Q-n or req_…."""
    d = store.get(f"/v1/t/{q(slug)}/requests/{q(ref)}", cached=cached)
    return dict(d.get("request")) if isinstance(d.get("request"), dict) else {k: v for k, v in d.items()
                                                                              if k != "schema"}


def find_request(store, slugs, text, cached=True):
    """(company, the full request) for Q-n or req_…, asking each company in turn."""
    ref = W.short_ref(text)
    if not ref:
        raise Bad(f"{clean(text, 40)!r} isn't a request. Give its short id, such as Q-41, or its req_ id.")
    hits = []
    for slug in slugs:
        try:
            hits.append((slug, get_request(store, slug, ref[1], cached)))
        except NotFound:
            continue
    if not hits:
        raise NotFound(f"no request {ref[1]} that you can see" + (f" in {slugs[0]}" if len(slugs) == 1 else "") + ".")
    if len(hits) > 1:
        raise Bad(f"{ref[1]} is a request in more than one company ({', '.join(h[0] for h in hits)}). "
                  "Say which with --company.")
    return hits[0]


def answer_body(rec, choice, note, key, device):
    return {"schema": 1, "version": rec.get("version"), "choice": choice, "note": note or None,
            "answer_key": key, "device": {"id": device, "surface": "cli"}}


def answer(store, slug, rec, choice, note=None, key=None, device=None, tries=ANSWER_TRIES, surface="cli"):
    """Send one answer: {"status": "applied"|"duplicate", "resolution", "sig"}. The answer key
    is made once, so an answer the store took but didn't confirm (a timeout, a dropped link, a
    503) comes back as the first receipt when it's sent again. Raises Conflict (409), Denied
    (403, 404) or Bad (400) as the store says; Unreachable after `tries` sends."""
    key = key or secrets.token_hex(16)
    body = answer_body(rec, choice, note, key, device or device_id())
    body["device"]["surface"] = surface if surface in W.SURFACES else "cli"
    rid = rec.get("request_id") or rec.get("short_id")
    last = None
    for n in range(max(1, tries)):
        try:
            got = store.send("POST", f"/v1/t/{q(slug)}/requests/{q(rid)}/answer", body)
        except Unreachable as e:
            last = e
            if n + 1 < tries:
                sleep(min(4, 2 ** n))
            continue
        status = got.get("status") if got.get("status") in ("applied", "duplicate") else "applied"
        return {"status": status, "resolution": got.get("resolution") if isinstance(got.get("resolution"), dict)
                else {}, "sig": clean(got.get("sig"), 200), "answer_key": key}
    if refused_for_good(last):
        raise last
    raise Unreachable(f"the session store at {store.host} didn't confirm the answer ({last.words}). "
                      f"It may have been taken: run the same command again and the store keeps the first.")


def conflict_view(e):
    """The fields of a 409 refusal, wherever the store put them (beside `error` or in it)."""
    body = e.body if isinstance(e.body, dict) else {}
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    pick = lambda k: body.get(k) if body.get(k) is not None else err.get(k)  # noqa: E731
    cur = pick("current_version")
    return {"reason": e.reason, "resolution": pick("resolution") if isinstance(pick("resolution"), dict) else None,
            "current_version": cur if isinstance(cur, int) and not isinstance(cur, bool) else None}


def inbox(store, slug):
    """{"requests": open ones you may answer, "unread": sessions with news since your read place}."""
    d = store.get(f"/v1/t/{q(slug)}/inbox")
    return {"requests": requests_of(d),
            "unread": [u for u in d.get("unread") or [] if isinstance(u, dict)]}


def mark_seen(store, slug, sid, seq, device=None):
    """Move your read place in a session forward to `seq` (the store never moves it back): the
    seen_seq it keeps."""
    got = store.send("PUT", f"/v1/t/{q(slug)}/sessions/{q(sid)}/seen", {"seq": int(seq), "device": device or device_id()})
    v = got.get("seen_seq")
    return v if isinstance(v, int) and not isinstance(v, bool) else int(seq)


def notices(store, after=0, wait=None):
    """(notices, next) after notice_seq `after`. With `wait`, the store holds the read open up
    to that many seconds when there's nothing new."""
    params = {"after": int(after)}
    if wait:
        params["wait"] = int(wait)
    timeout = (wait or 0) + TIMEOUT_S
    full = store._path("/v1/me/notices", params)
    with store._request(full, timeout=timeout) as r:
        raw = r.read(4 << 20)
    try:
        d = json.loads(raw)
    except ValueError:
        raise Unreachable("it answered with something that isn't JSON")
    rows = [n for n in (d.get("notices") if isinstance(d, dict) else None) or [] if isinstance(n, dict)]
    nxt = d.get("next") if isinstance(d, dict) else None
    seqs = [n.get("notice_seq") for n in rows if isinstance(n.get("notice_seq"), int)]
    if not isinstance(nxt, int) or isinstance(nxt, bool):
        nxt = max(seqs + [int(after)])
    return rows, nxt


def presence(store, surface, active=True, device=None):
    """Tell the store you're at this surface now (it turns banners into in-app cards for two
    minutes): the time it keeps you active until, or None."""
    got = store.send("POST", "/v1/me/presence", {"device": device or device_id(),
                                                 "surface": surface if surface in W.SURFACES else "desktop",
                                                 "active": bool(active)})
    return got.get("active_until")


def notify_prefs(store):
    """Your notification settings per company: {"tenants": {slug: {quiet, completions, …}}}."""
    d = store.get("/v1/me/notify", cached=False)
    return {"tenants": d.get("tenants") if isinstance(d.get("tenants"), dict) else {}}


def set_notify_prefs(store, tenants):
    return store.send("PUT", "/v1/me/notify", {"tenants": tenants})


# ------------------------------------------------------------------ how requests are said

def request_lines(v, t=None):
    """A request in full, every field in its own place: what's asked, by whom, its exact
    operation, cost and audience, the options, and when it expires. The question is the
    ghost's own text, shown as text and never as a heading for an action."""
    out = [f"{v['short']}  {v['word']}" + (" · reserved: only the owner answers" if v["reserved"] else "")]
    if v["asked_by"]:
        out.append(f"Asked by {v['asked_by']}" if not v["asked_by"].startswith("on ") else f"Asked {v['asked_by']}")
    out += wrap(v["question"], " " * 10, first="Question  ")
    if v["detail"]:
        out += wrap(v["detail"], " " * 10, first="Detail    ")
    out += wrap(v["scope"] or "(not given)", " " * 10, first="Scope     ")
    out += wrap(v["cost"] or "none given", " " * 10, first="Cost      ")
    if v["audience"]:
        out += wrap(v["audience"], " " * 10, first="Audience  ")
    if v["expires"]:
        out.append(f"Expires   {v['expires']}" + (" (passed)" if v["expired"] else "")
                   + " · with no answer, the work holds")
    if v["version"] is not None and v["version"] > 1:
        out.append(f"Version   {v['version']} (the question was revised)")
    out += ["", "Options"]
    idw = max([3] + [len(o["id"]) for o in v["options"]])
    for o in v["options"]:
        tag = "  (recommended)" if o["id"] == v["recommendation"] else ""
        kind = {"decline": " · declines", "alternative": " · an alternative",
                "owner_does_it": " · you do it yourself"}.get(o["kind"], "")
        out += wrap(f"{o['label']}{kind}{tag}", " " * (idw + 4), first=f"  {o['id']:<{idw}}  ")
        if o["effect"]:
            out += wrap(o["effect"], " " * (idw + 4))
    if v["why"]:
        out += [""] + wrap(v["why"], " " * 6, first="Why:  ")
    if v["state"] != "open":
        out += ["", W.state_words(v, t)]
    return out


def render_requests(blocks, t):
    """`bromigos ghosts requests`: each company's requests, two lines each."""
    out = []
    for slug, rows, more, state in blocks:
        words = {"open": "open request", "answered": "answered request", "expired": "expired request",
                 "all": "request"}.get(state, "request")
        n = len(rows)
        out.append(f"{slug}: {n} {words}{'' if n == 1 else 's'}" + (" (more: --all)" if more else ""))
        if not rows:
            out += ["  Nothing open: no ghost is waiting on you here." if state == "open" else "  None.", ""]
            continue
        for r in rows:
            v = W.request_view(r, t)
            mine = "" if v["eligible_me"] is not False else " · not yours to answer"
            head = f"  {v['short']:<7}{v['word']:<15}"
            out.append(cut(head + v["question"], WIDTH))
            bits = [b for b in (v["short_session"], v["cost"], f"expires {v['expires']}" if v["expires"]
                                and v["state"] == "open" else "", "reserved" if v["reserved"] else "") if b]
            if v["state"] != "open":
                bits.append(W.state_words(v, t))
            out.append(cut(" " * 9 + " · ".join(bits) + mine, WIDTH))
        out.append("")
    return "\n".join(out).rstrip()


def render_inbox(blocks, t):
    """`bromigos ghosts inbox`: what needs you, then what's new since you last read."""
    out = []
    for slug, box in blocks:
        reqs, unread = box["requests"], box["unread"]
        out.append(f"{slug}: {len(reqs)} need{'s' if len(reqs) == 1 else ''} you · {len(unread)} unread")
        for r in reqs:
            v = W.request_view(r, t)
            out.append(cut(f"  {v['short']:<7}{v['word']:<15}{v['question']}", WIDTH))
            bits = [b for b in (v["short_session"], v["cost"], f"expires {v['expires']}" if v["expires"] else "") if b]
            if bits:
                out.append(cut(" " * 9 + " · ".join(bits), WIDTH))
        for u in unread:
            sid = clean(u.get("short_id"), 12) or clean(u.get("session_id"), 40)
            last, seen = u.get("last_seq"), u.get("seen_seq")
            new = last - (seen or 0) if isinstance(last, int) and isinstance(seen, (int, type(None))) else None
            name = W.ghost_name(u.get("ghost"), u.get("kind"))
            out.append(cut(f"  {sid:<7}{clean(u.get('title'), 120) or '(no title)'}", WIDTH))
            bits = [b for b in (clean(u.get("because"), 160), f"{new} new" if new and new > 0 else "",
                                name) if b]
            if bits:
                out.append(cut(" " * 9 + " · ".join(bits), WIDTH))
        if not reqs and not unread:
            out.append("  You're up to date.")
        out.append("")
    return "\n".join(out).rstrip()


NOTICE_WORDS = {"show": "", "update": "updated", "retract": "withdrawn"}


def notice_line(n):
    """One notice as a line: `  12  example-co  Q-41 needs you: …`. The because line is for an
    unlocked screen; a terminal is one."""
    seq = n.get("notice_seq") if isinstance(n.get("notice_seq"), int) else "?"
    act = NOTICE_WORDS.get(n.get("action"), clean(n.get("action"), 12))
    words = clean(n.get("because"), 160) or W.LOCK_TEXT
    held = " (held for quiet hours)" if n.get("deliver") == "held" else ""
    return cut(f"{seq:>5}  {clean(n.get('tenant'), 24)}  " + (f"[{act}] " if act else "") + words + held, WIDTH)


# ------------------------------------------------------------------ the Command Center (all companies)
#
# GET /v1/command, /v1/calendar, /v1/crew, /v1/schedules: one answer across every company the
# account is a member of (docs/ghosts.md "The Command Center"). `--company` narrows; it never
# gates. A store from before these routes answers 404: the caller says so and shows the list.

class NoCommandCenter(Problem):
    code = 3

    def __init__(self, words="the session store has no Command Center yet (it's older than this bromigos)."):
        super().__init__(words, 404)


def _across(store, path, params, slugs):
    p = dict(params or {})
    if slugs:
        p["companies"] = ",".join(slugs)
    try:
        return store.get(path, p)
    except NotFound:
        raise NoCommandCenter()


def command_center(store, slugs=None, days=7, done_limit=30):
    """The Command Center: {"companies", "needs_you", "now", "upcoming", "done", "counts", "sources"}."""
    return _across(store, "/v1/command", {"days": days, "done_limit": done_limit}, slugs)


def calendar(store, start, end, slugs=None):
    """Every company's calendar items between two times (seconds): planned runs, runs that
    happened, deadlines."""
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))  # noqa: E731
    return _across(store, "/v1/calendar", {"from": iso(start), "to": iso(end)}, slugs)


def crew(store, slugs=None, days=7):
    return _across(store, "/v1/crew", {"days": days}, slugs)


def tracker(store, slugs=None, assignee=None, open_only=True):
    """The company's tracker as the store holds it (GET /v1/tracker): tickets with who has them,
    due dates and cycles; cycles and modules with their progress. `assignee`: "me",
    "ghost:<id>" or a person's display name."""
    params = {"open": "true" if open_only else "false"}
    if assignee:
        params["assignee"] = assignee
    try:
        return _across(store, "/v1/tracker", params, slugs)
    except NoCommandCenter:
        raise NoCommandCenter("the session store has no tracker yet (it's older than this bromigos).")


def schedules(store, slugs=None):
    return _across(store, "/v1/schedules", None, slugs)


def calendar_window(view, t):
    """(start, end, first day) in seconds for a day, week or month view, on this computer's clock.
    A week starts today; a month view covers the weeks that hold this month (Monday first)."""
    lt = time.localtime(t)
    midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    if view == "day":
        return midnight, time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 0, 0, 0, 0, 0, -1)), midnight
    if view == "month":
        first = time.mktime((lt.tm_year, lt.tm_mon, 1, 0, 0, 0, 0, 0, -1))
        wd = time.localtime(first).tm_wday
        start = time.mktime((lt.tm_year, lt.tm_mon, 1 - wd, 0, 0, 0, 0, 0, -1))
        return start, time.mktime((lt.tm_year, lt.tm_mon, 1 - wd + 42, 0, 0, 0, 0, 0, -1)), first
    return midnight, time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 7, 0, 0, 0, 0, 0, -1)), midnight


def feedback(store, slug, target_kind, ref, rating, comment=None, key=None, device=None):
    """Thumbs up or down (and a few words) on a session, a job or a ghost. Owners only; it
    changes nothing by itself."""
    body = {"schema": 1, "key": key or secrets.token_hex(16), "target": {"kind": target_kind, "ref": ref},
            "rating": rating, "comment": comment or None, "device": {"id": device or device_id(), "surface": "cli"}}
    try:
        return store.send("POST", f"/v1/t/{q(slug)}/feedback", body)
    except NotFound:
        raise NotFound(f"nothing to give feedback on there, or the store at {store.host} takes no feedback yet.")


def direct(store, slug, text, key=None, device=None):
    """The owner's words to VECTOR, through the company's lead, as from the BRODEC chat."""
    body = {"schema": 1, "key": key or secrets.token_hex(16), "text": text, "voice": False,
            "device": {"id": device or device_id(), "surface": "cli"}}
    try:
        return store.send("POST", f"/v1/t/{q(slug)}/direction", body)
    except NotFound:
        raise NotFound(f"no company {slug} that you can see, or the store at {store.host} takes no direction yet.")


YES_WHAT = re.compile(r"(?:act|google|mail):[a-z][a-z0-9_]{0,63}")
# Whom a yes covers: one job, one ghost, the mail keeper, or the whole lab, which is only ever said by name.
YES_FOR = re.compile(r"mail|everyone|schedule:[a-z0-9][a-z0-9-]{0,62}|ghost:[a-z0-9][a-z0-9_-]{0,62}")


def yeses(store, slug):
    """What an owner let the lab do outside the company until taken back, and what goes outside
    with nothing to cover it: {"yeses": [...], "wanted": [...]}."""
    try:
        return store.get(f"/v1/t/{q(slug)}/yeses", cached=False)
    except NotFound:
        raise NotFound(f"no company {slug} that you can see, or the store at {store.host} keeps no lasting yeses yet.")


def yes_give(store, slug, what, holder):
    return store.send("POST", f"/v1/t/{q(slug)}/yeses", {"what": what, "for": holder})


def yes_back(store, slug, yes_id):
    return store.send("POST", f"/v1/t/{q(slug)}/yeses/{q(yes_id)}/revoke", {})


# What one company's lead may ask another's (the engine's docs/lead-questions.md), as an owner reads it.
LEAD_FACTS = {"engine": "which version of the ghosts' engine you run, and since when",
              "fleet": "whether your ghosts are on, and when they last looked for work",
              "flow": "how many pieces of work your ghosts started, merged, and have stuck or blocked, today and over seven days"}
LEAD_FACTS_ENDED = {"asked": "not ended yet", "given": "given", "not_open": "refused: not allowed", "stale": "not given: the facts were too old", "cap": "refused: too many that day"}


_FACT = re.compile(r"[a-z][a-z0-9_]{0,31}")


def lead_facts(store, slug):
    """Which facts each other company may ask this one for, the changes of that, and the questions of either side.
    A list this version cannot read is an error, never "nothing": a change is made from it."""
    try:
        doc = store.get(f"/v1/t/{q(slug)}/lead-questions", cached=False)
    except NotFound:
        raise NotFound(f"{slug} takes no part in facts between companies, or the store at {store.host} has them off.")
    return _lead_facts_read(store, doc)


def _lead_facts_read(store, doc):
    def named(value):
        return isinstance(value, str) and _SLUG.fullmatch(value)

    def facts(value):
        return isinstance(value, list) and all(isinstance(f, str) and _FACT.fullmatch(f) for f in value)
    rows = [doc.get(k) for k in ("companies", "changes", "questions")] if isinstance(doc, dict) else [None]
    if not all(isinstance(r, list) and all(isinstance(x, dict) and named(x.get("company")) and facts(x.get("facts")) for x in r) for r in rows) \
            or len({x["company"] for x in rows[0]}) != len(rows[0]):
        raise Unreachable(f"the store at {store.host} answered with something this version can't read. `bromigos ghosts facts` says how it stands.")
    return doc


def lead_facts_set(store, slug, other, facts, was):
    """`was`: what this change was made from. The store refuses it when another owner changed it since (Conflict).
    Said to be done only when the store's own list then says so."""
    doc = _lead_facts_read(store, store.send("PUT", f"/v1/t/{q(slug)}/lead-questions", {"schema": STORE_SCHEMA, "company": other, "facts": list(facts), "was": list(was)}))
    if [sorted(c["facts"]) for c in doc["companies"] if c["company"] == other] != [sorted(facts)]:
        raise Unreachable(f"the store at {store.host} did not say it changed this. `bromigos ghosts facts --company {slug}` says how it stands.")
    return doc


def facts_named(facts):
    """The facts by name; one this version does not know says so, whatever word it is."""
    return ", ".join(f if f in LEAD_FACTS else f"`{f}` (a fact this version doesn't know)" for f in facts)


def render_lead_facts(companies, t):
    """`bromigos ghosts facts`: per company you own, what each other one may ask, then what was asked. `companies`: [(name, slug, the store's answer)]."""
    out = []
    for name, slug, doc in companies:
        out.append(f"{slug}:" if name == slug else f"{clean(name, 40, renamed=False)} ({slug}):")
        for c in doc["companies"]:
            out += wrap(f"{c['company']} may ask for " + (facts_named(c["facts"]) if c["facts"] else "nothing") + ".", "    ", first="  ")
            changed = max((x for x in doc["changes"] if x["company"] == c["company"]), key=lambda x: moment(x.get("at")) or 0, default=None)
            if changed and sorted(changed["facts"]) == sorted(c["facts"]):          # the newest one, and it is what stands
                out += wrap(f"Set by {clean(changed.get('by'), 60, renamed=False)} {_since(changed.get('at'), t)}.", "    ")
            if not c["facts"]:
                out.append(f"    bromigos ghosts facts allow {c['company']} engine --company {slug}")
        for row in sorted(doc["questions"], key=lambda x: moment(x.get("at")) or 0, reverse=True)[:10]:
            asked = {"in": f"{row['company']} asked you", "out": f"you asked {row['company']}"}.get(str(row.get("side")), f"a question with {row['company']}")
            out += wrap(f"{asked} for {facts_named(row['facts'])}, {_since(row.get('at'), t)}: "
                        f"{LEAD_FACTS_ENDED.get(str(row.get('state')), 'how it ended is not known here')}.", "    ", first="  - ")
        if len(doc["questions"]) > 10:
            out += wrap("Older questions are there too: add --json.", "    ", first="  ")
        out.append("")
    return "\n".join(out).rstrip()


def _times(n):
    return {0: "never used yet", 1: "used once", 2: "used twice"}.get(n, f"used {n} times")


def _since(stamp, t):
    at = moment(stamp)
    return ago(t - at) if at else "some time ago"


def _command(words, verb, row, slug):
    """The one command for this row, whom it is for included, on two lines that paste as one."""
    return [f"    {words}:", f"      bromigos ghosts yes {verb} {clean(row.get('what'), 72)} \\", f"        --for {clean(row.get('for'), 80)} --company {slug}"]


def render_yeses(companies, t):
    """`bromigos ghosts yes`: per company, each yes in force, then what needs one. `companies`:
    [(name, slug, the store's answer)]."""
    out = []
    for name, slug, doc in companies:
        standing = [y for y in doc.get("yeses") or [] if isinstance(y, dict) and y.get("stands")]
        wanted = [w for w in doc.get("wanted") or [] if isinstance(w, dict)]
        out.append(f"{clean(name, 40)}: " + (f"{len(standing)} standing approval{'s' if len(standing) != 1 else ''} in force" if standing else "no standing approval in force"))
        for y in standing:
            out.append("")
            out += wrap(clean(y.get("says"), 200), "    ", first="  + ")
            out += wrap(clean(y.get("covers"), 300), "    ")
            used = _times(int(y.get("uses") or 0)) + (f", last {_since(y.get('last_used_at'), t)} by {clean(y.get('last_used_by'), 60)}" if y.get("last_used_at") else "")
            out += wrap(f"Given by {clean(y.get('given_by'), 40)} {_since(y.get('given_at'), t)}, {used}.", "    ")
            out += _command("Take it back", "back", y, slug)
        if wanted:
            out += ["", "  Goes outside the company with no standing approval:"]
        for w in wanted:
            out += wrap(f"{clean(w.get('says'), 200)} ({clean(w.get('by_words'), 80)}, {_times(int(w.get('times') or 0)).replace('used', 'done')}"
                        + (f", {int(w['refused'])} refused" if w.get("refused") else "") + ")", "    ", first="  - ")
            out += (_command("Give it", "give", w, slug) if w.get("can_give")
                    else [f"    Asked every time: {clean(w.get('asked_every_time'), 80)}."] if w.get("asked_every_time")
                    else ["    It asks you on a card when it needs one."])
        out.append("")
    return "\n".join(out).rstrip()


def chip_text(c, width=13):
    """A company's chip in a terminal: "[Example Co] ", the same width on every line."""
    return f"[{cut(c['name'], width - 3)}]".ljust(width)


def render_command(doc, t, narrowed=False, week=None):
    """`bromigos ghosts`: the Command Center summary, every company, a company chip a line.
    `week`: the calendar of the 7 days from today, for the week strip (else what's upcoming)."""
    cos = W.companies_of(doc)
    names = ", ".join(c["name"] for c in cos.values()) or "none"
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    needs = [W.need_view(i, cos, t) for i in doc.get("needs_you") or [] if isinstance(i, dict)]
    nows = [W.now_view(i, cos, t) for i in doc.get("now") or [] if isinstance(i, dict)]
    ups = [W.calendar_view(i, cos) for i in doc.get("upcoming") or [] if isinstance(i, dict)]
    dones = [W.done_view(i, cos, t) for i in doc.get("done") or [] if isinstance(i, dict)]
    n_need = counts.get("needs_you") if isinstance(counts.get("needs_you"), int) else len(needs)
    out = [f"Command Center · {'' if narrowed else 'all companies: '}{names}",
           ("Nothing needs you." if not n_need else f"{n_need} thing{'' if n_need == 1 else 's'} need{'s' if n_need == 1 else ''} you."), ""]
    out.append(f"Needs you ({n_need})")
    if not needs:
        out.append("  You're clear.")
    for v in needs:
        mark = "!!" if v["urgency"] >= 3 else ("! " if v["urgency"] == 2 else "  ")
        ref = (v["request"]["short"] if v["request"] else v["short_id"]) or ""
        right = v["due"] and f"due {v['due']}"
        room = WIDTH - 2 - 3 - 13 - 7 - len(right) - 1
        out.append(f"  {mark} {chip_text(v['company'])}{ref:<7}{cut(v['title'], room):<{room}} {right}".rstrip())
        bits = [v["word"]]
        if v["request"]:
            r = v["request"]
            bits = [r["word"]] + ([r["cost"]] if r["cost"] else []) + (["reserved: only the owner"] if r["reserved"] else [])
        elif v["why"]:
            bits.append(v["why"])
        if v["schedule"]:
            s = v["schedule"]
            zone = s["timezone"].rsplit("/", 1)[-1].replace("_", " ") if s["timezone"] else ""
            bits = [f"{s['when']} {zone}".strip(), f"reads {s['reads']}", s["writes"], s["tier"]]
        if v["ghost"]:
            bits.append(v["ghost"])
        if v["short_id"] and v["request"]:
            bits.append(v["short_id"])
        out.append(cut(" " * 7 + " · ".join(b for b in bits if b), WIDTH))
        if v["request"] and v["request"]["eligible_me"] is not False and not v["request"]["reserved"]:
            choice = v["request"]["recommendation"] or (v["request"]["options"][0]["id"] if v["request"]["options"] else "ID")
            out.append(" " * 7 + f"bromigos ghosts answer {v['request']['short']} --choice {choice} --company {v['company']['slug']}")
    yours = [W.ticket_view(i, cos) for i in doc.get("yours") or [] if isinstance(i, dict)]
    if yours:
        n_yours = counts.get("yours") if isinstance(counts.get("yours"), int) else len(yours)
        out += ["", f"Your tickets ({n_yours})"]
        for v in yours[:5]:
            right = f"due {v['due']}" if v["due"] else ""
            room = WIDTH - 5 - 13 - 10 - len(right) - 1
            out.append(f"     {chip_text(v['company'])}{v['ref']:<10}{cut(v['title'], room):<{room}} {right}".rstrip())
        if len(yours) > 5 or n_yours > 5:
            out.append("     … all of them: bromigos ghosts tracker --mine")
    out += ["", f"Going on now ({len(nows)})"]
    if not nows:
        out.append("  Nothing running right now.")
    for v in nows:
        right = v["for"]
        room = WIDTH - 5 - 13 - 7 - len(right) - 1
        out.append(f"     {chip_text(v['company'])}{v['short_id']:<7}{cut(v['title'], room):<{room}} {right}".rstrip())
        out.append(cut(" " * 7 + " · ".join(b for b in (v["phrase"], v["ghost"]) if b), WIDTH))
    today = W.day_key(t)
    todays = [v for v in ups if v["at"] and W.day_key(v["at"]) == today]
    out += ["", f"Coming up today ({len(todays)})"]
    if not todays:
        out.append("  Nothing else today.")
    for v in todays[:12]:
        extra = f" · every {v['every'].removeprefix('hourly ')} ({v['count']} more today)" if v["count"] else ""
        out.append(cut(f"  {W.clock(v['at'], t, with_day=''):<6} {chip_text(v['company'])}{v['title']}"
                       + (f" · {v['ghost']}" if v["ghost"] else "") + extra, WIDTH))
    if len(todays) > 12:
        out.append(f"  … and {len(todays) - 12} more: bromigos ghosts calendar --day")
    week_items = [W.calendar_view(i, cos) for i in (week or {}).get("items") or [] if isinstance(i, dict)] if week else ups
    out.append(week_strip(week_items, t))
    out += ["", f"Done since you last looked ({len(dones)})"]
    if not dones:
        out.append("  You're up to date.")
    for v in dones:
        right = ago(t - v["at"]) if v["at"] else ""
        tag = {"up": " +1", "down": " -1"}.get(v["rating"], "")
        glyph = v["glyph"]
        room = WIDTH - 5 - 13 - 7 - 9 - len(right) - len(tag) - 1
        out.append(cut(f"  {glyph}  {chip_text(v['company'])}{v['short_id']:<7}{v['word']:<9}{cut(v['title'], room):<{room}}{tag} {right}", WIDTH).rstrip())
    stale = stale_companies(doc, t)
    if stale:
        out += [""] + wrap("Not reporting: " + ", ".join(W.chip(cos, s)["name"] for s in stale)
                           + " (its tick has gone quiet, so what it shows may be out of date).", "  ")
    out += ["", "Tell VECTOR: bromigos ghosts direct \"pause the research job\" --company NAME",
            "Rate a result: bromigos ghosts feedback GS-n up|down [--comment TEXT]"]
    return "\n".join(out).rstrip()


def week_strip(items, t):
    """"This week: Sat 28 ▇5 · Sun 29 ▂2 · …": the 7 days from today, each with its own date and
    its scheduled jobs (an hourly job counts once), today marked with *."""
    start, _end, _ = calendar_window("week", t)
    bars = " ▁▂▃▄▅▆▇█"
    days = []
    for n in range(7):
        lt = time.localtime(start + n * 86400 + 3600 * 3)
        key = time.strftime("%Y-%m-%d", lt)
        k = sum(1 for v in items if v["at"] and W.day_key(v["at"]) == key and v["kind"] in ("run", "ran"))
        days.append((time.strftime("%a", lt), lt.tm_mday, k, key == W.day_key(t)))
    top = max([1] + [k for _, _, k, _ in days])
    cells = [f"{d} {date}{'*' if on else ''} {bars[max(1, round(8 * k / top))] if k else ' '}{k}"
             for d, date, k, on in days]
    return "  This week (jobs a day, * today)\n" + cut("  " + "  ".join(cells), WIDTH)


def stale_companies(doc, t):
    out = []
    src = doc.get("sources") if isinstance(doc.get("sources"), dict) else {}
    for slug, rows in src.items():
        for s in rows if isinstance(rows, list) else []:
            if isinstance(s, dict) and s.get("adapter") == "feed":
                after = moment(s.get("stale_after"))
                if after and after < t:
                    out.append(slug)
    return out


def render_calendar(doc, view, t):
    """`bromigos ghosts calendar`: a day or a week as lines by day, or a month as a grid."""
    cos = W.companies_of(doc)
    items = sorted((W.calendar_view(i, cos) for i in doc.get("items") or [] if isinstance(i, dict)),
                   key=lambda v: v["at"] or 0)
    start, end, first = calendar_window(view, t)
    names = ", ".join(c["name"] for c in cos.values()) or "none"
    if view == "month":
        return render_month(items, start, first, t, names)
    head = time.strftime("%A %d %B", time.localtime(start)) if view == "day" else \
        f"Week of {time.strftime('%a %d %b', time.localtime(start))}"
    out = [f"{head} · {names}", ""]
    days = (end - start) // 86400 if view != "day" else 1
    for n in range(int(round(days))):
        lt = time.localtime(start + n * 86400 + 3600 * 3)
        key = time.strftime("%Y-%m-%d", lt)
        todays = [v for v in items if v["at"] and W.day_key(v["at"]) == key]
        out.append(time.strftime("%a %d %b", lt) + (" · today" if key == W.day_key(t) else ""))
        if not todays:
            out.append("  Nothing.")
        for v in todays:
            when = W.clock(v["at"], t, with_day="")
            if v["kind"] == "deadline":
                line = f"  {when:<6} {chip_text(v['company'])}due  {v['title']}"
            elif v["kind"] == "due" and v["folded"]:
                more = ", …" if (v["tickets"] or 0) > len(v["refs"]) else ""
                line = f"  {'all day':<6} {chip_text(v['company'])}{v['title']}" + (f" · {', '.join(v['refs'])}{more}" if v["refs"] else "")
            elif v["kind"] == "due":
                line = f"  {'all day':<6} {chip_text(v['company'])}{v['ref'] or 'ticket'} {v['word']}: {v['title']}"
            elif v["kind"] in ("cycle_start", "cycle_end"):
                line = f"  {'all day':<6} {chip_text(v['company'])}{v['title']}" + (f" · {v['progress']}" if v["progress"] else "")
            else:
                tag = {"ran": v["word"], "run": "" if v["state"] == "planned" else v["word"]}[v["kind"]]
                line = f"  {when:<6} {chip_text(v['company'])}{v['title']}"
                bits = [b for b in (f"every {v['every'].removeprefix('hourly ')}, {v['count']} runs" if v["count"] else "",
                                    v["ghost"], tag) if b]
                line += (" · " + " · ".join(bits)) if bits else ""
            out.append(cut(line, WIDTH))
            if v["kind"] == "due" and not v["folded"] and v["url"]:
                out.append(f"{'':<9}{v['url']}")              # the ticket in its tracker, whole, so it can be opened
        out.append("")
    out.append("Times are this computer's. --day, --week or --month; --company narrows.")
    return "\n".join(out).rstrip()


def render_month(items, start, first, t, names):
    month = time.localtime(first).tm_mon
    out = [f"{time.strftime('%B %Y', time.localtime(first))} · {names}", "",
           "  " + "".join(f"{d:<10}" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")).rstrip()]
    for week in range(6):
        cells = []
        for d in range(7):
            lt = time.localtime(start + (week * 7 + d) * 86400 + 3600 * 3)
            key = time.strftime("%Y-%m-%d", lt)
            todays = [v for v in items if v["at"] and W.day_key(v["at"]) == key]
            runs = sum((v["count"] or 1) for v in todays if v["kind"] in ("run", "ran"))
            due = sum(1 for v in todays if v["kind"] in ("deadline", "due", "cycle_end"))
            failed = any(v["state"] in ("failed", "missed") for v in todays)
            day = f"{lt.tm_mday:>2}" if lt.tm_mon == month else "  "
            mark = ("*" if key == W.day_key(t) else " ")
            cell = f"{day}{mark}" + (f"{runs:>3}" if runs and lt.tm_mon == month else "") + ("!" if failed and lt.tm_mon == month else "") + (f"⧗{due}" if due and lt.tm_mon == month else "")
            cells.append(f"{cell:<10}")
        out.append("  " + "".join(cells).rstrip())
    out += ["", "A day: its date, the runs planned or done, ! a failed run, ⧗ deadlines, * today."]
    return "\n".join(out)


def render_crew(doc, t):
    """`bromigos ghosts crew`: each company's ghosts, what they own and how this week went."""
    cos = W.companies_of(doc)
    rows = [W.crew_view(m, cos) for m in doc.get("crew") or [] if isinstance(m, dict)]
    pools = {p.get("company"): W.plate_view(p) for p in doc.get("any_ghost") or [] if isinstance(p, dict)}
    out = []
    for slug, c in cos.items():
        mine = [r for r in rows if r["company"]["slug"] == slug]
        pool = pools.get(slug)
        out.append(f"{c['name']}: {len(mine)} ghost{'' if len(mine) == 1 else 's'} on the shift")
        if not mine and not (pool and pool["open"]):
            out += ["  No ghost has worked here in the last 30 days.", ""]
            continue
        for r in mine:
            role = ", ".join(r["roles"]) or "Ghost"
            live = " · on it now" if r["now"] else ""
            out.append(cut(f"  {r['ghost']:<18}{role:<14}{r['rate_words']:>5} success · {r['tier']}{live}", WIDTH))
            bits = [W.week_words(r["week"])]
            if r["schedules"]:
                bits.append("owns " + ", ".join(r["schedules"]))
            out.append(cut("    " + " · ".join(bits), WIDTH))
            if r["basis"]:
                out.append(cut("    " + r["basis"], WIDTH))
            plate = W.plate_words(r["plate"])
            if plate:
                firsts = ", ".join(i["ref"] for i in r["plate"]["items"][:3] if i["ref"])
                out.append(cut(f"    on its plate: {plate}" + (f" ({firsts})" if firsts else ""), WIDTH))
        if pool and pool["open"]:
            firsts = ", ".join(i["ref"] for i in pool["items"][:3] if i["ref"])
            out.append(cut(f"  Any ghost: {W.plate_words(pool)}" + (f" ({firsts})" if firsts else ""), WIDTH))
        out.append("")
    return "\n".join(out).rstrip()


def render_tracker(doc, t, title="Tracker"):
    """`bromigos ghosts tracker`: each company's modules and cycles with their progress, then its
    open tickets with who has them and when they are due."""
    cos = W.companies_of(doc)
    tickets = [W.ticket_view(i, cos) for i in doc.get("items") or [] if isinstance(i, dict)]
    out = []
    for slug, c in cos.items():
        mods = [m for m in doc.get("modules") or [] if isinstance(m, dict) and m.get("company") == slug]
        cycles = [m for m in doc.get("cycles") or [] if isinstance(m, dict) and m.get("company") == slug]
        mine = [v for v in tickets if v["company"]["slug"] == slug]
        out.append(f"{c['name']}: {len(mine)} ticket{'' if len(mine) == 1 else 's'}")
        if not (mods or cycles or mine):
            out += ["  Nothing from its tracker yet.", ""]
            continue
        # How old the list is, in the store's own words, once it calls it stale (over 30 minutes).
        for p in doc.get("projects") or []:
            if isinstance(p, dict) and p.get("company") == slug and p.get("stale") is True and p.get("age"):
                out.append(cut(f"  {W.clean(p.get('project'), 12)} as of {W.clock(moment(p.get('synced_at')), t)}, {W.clean(p.get('age'), 20)} old: "
                               "what changed since isn't here.", WIDTH))
        for cyc in cycles:
            words = W.progress_words(cyc.get("done"), cyc.get("total"))
            out.append(cut(f"  cycle  {W.clean(cyc.get('name'), 40):<30} ends {W.clean(cyc.get('end'), 10) or '?':<10} {words}".rstrip(), WIDTH))
        for m in mods:
            words = W.progress_words(m.get("done"), m.get("total"))
            target = W.clean(m.get("target"), 10)
            out.append(cut(f"  module {W.clean(m.get('name'), 40):<30} {('by ' + target) if target else '':<13} {words}".rstrip(), WIDTH))
        if mods or cycles:
            out.append("")
        for v in mine:
            right = f"due {v['due']}" if v["due"] else ""
            room = WIDTH - 2 - 10 - 14 - len(right) - 1
            out.append(f"  {v['ref']:<10}{cut(v['state'], 13):<14}{cut(v['title'], room):<{room}} {right}".rstrip())
            who = ", ".join(v["who"]) or "nobody"
            extra = [f"cycle {v['cycle']}"] if v["cycle"] else []
            if v["intake"] == "pending":
                extra.append("waiting in intake")
            out.append(cut(" " * 12 + " · ".join([who] + extra), WIDTH))
        out.append("")
    out.append("--mine, --ghost ID or --assignee NAME narrows; --all adds what closed lately and proposals.")
    return "\n".join(out).rstrip()


# ------------------------------------------------------------------ connections
# GET /v1/connections: what each company has connected for its agents, and how each stands (the
# engine's docs/connections.md). One row for everything the agents can use, connected or not.

CONN_GROUPS = ("workspace", "mail", "tracker", "code", "models", "tools", "budgets", "social")
CONN_GROUP_WORDS = {"workspace": "Workspace", "mail": "Mail", "tracker": "Tracker", "code": "Code", "models": "Models",
                    "tools": "Its own tools", "budgets": "Making things", "social": "Social"}
CONN_STATE_WORDS = {"connected": "connected", "not_connected": "not connected", "needs_signin": "needs signing in again",
                    "refused": "refused", "expiring": "expires soon", "not_available": "not available yet", "on": "on", "off": "off",
                    "stopped": "stopped", "benched": "benched", "stored": "stored, not in use yet"}
CONN_MARK = {"connected": "●", "on": "●", "benched": "◐", "expiring": "▲", "needs_signin": "✕", "refused": "✕", "stopped": "✕",
             "not_connected": "○", "not_available": "·", "off": "○", "stored": "◌"}
CONN_GAPS = ("not_connected", "needs_signin", "refused", "expiring")


def connections(store, slugs=None):
    """Each company's connections (GET /v1/connections): {"companies", "connections": [{company,
    role, can_change, synced_at, heard_at, stale, says, entries}]}."""
    try:
        return _across(store, "/v1/connections", None, slugs)
    except NoCommandCenter:
        raise NoCommandCenter("the session store has no connections yet (it's older than this bromigos).")


def connection_line(e, t):
    """The one line a row says after its state: as whom, use, budget, switches, or what it takes."""
    state = e.get("state")
    usage = e.get("usage") if isinstance(e.get("usage"), dict) else {}
    budget = e.get("budget") if isinstance(e.get("budget"), dict) else None
    switches = e.get("switches") if isinstance(e.get("switches"), dict) else None
    if state == "benched":
        back = moment(usage.get("until") or usage.get("resets_at"))
        return (f"until {clock(back)}" if back else "until its window resets") + (
            f" · {usage.get('used_pct')}% used" if usage.get("used_pct") is not None else "")
    if budget:
        return (f"{clean(budget.get('spent'), 20) or '?'} of {clean(budget.get('budget'), 20) or '?'} {clean(budget.get('unit'), 10) or ''}"
                f" this {clean(budget.get('period'), 10) or 'period'}")
    if switches:
        return (f"acts {clean(switches.get('acts'), 3)} · outward {clean(switches.get('outward'), 3)}"
                + (" · stopped" if switches.get("stop") is True else ""))
    bits = []
    if e.get("borrowed_from"):
        bits.append(f"borrowed from {clean(e['borrowed_from'], 40)}")
    if e.get("as_whom"):
        bits.append(("" if is_pool_row(e) else "as ") + clean(e["as_whom"], 120))   # a pool account's as_whom is its label
    refused, used = moment(e.get("last_refused")), moment(e.get("last_ok"))
    if state == "needs_signin" and refused:
        bits.append(f"refused {ago(t - refused)}")
    elif used:
        bits.append(f"used {ago(t - used)}")
    if usage.get("used_pct") is not None and state != "benched":
        bits.append(f"{usage['used_pct']}% used")
    if not bits and state in CONN_GAPS + ("not_available",) and e.get("needs"):
        bits.append(clean(e["needs"], 300))
    return " · ".join(bits)


def is_pool_row(e):
    """A Claude account of the Claude pool every company shares (the engine's docs/accounts.md):
    shown once, apart from the companies (render_pool)."""
    return e.get("group") == "models" and (str(e.get("id") or "") == "claude" or str(e.get("id") or "").startswith("claude_"))


def pool_line(e, t):
    """An account's line in the pool: its label, when its token was made and when it expires, then
    its use."""
    bits = []
    if e.get("as_whom"):
        bits.append(clean(e["as_whom"], 40))
    made, ends = moment(e.get("since")), moment(e.get("expires_at"))
    if made:
        bits.append("issued " + time.strftime("%Y-%m-%d", time.gmtime(made)))
    if ends:
        bits.append("expires " + time.strftime("%Y-%m-%d", time.gmtime(ends)))
    rest = connection_line(dict(e, as_whom=None, borrowed_from=None), t)
    return " · ".join(bits + ([rest] if rest else []))


def render_pool(doc, t):
    """The Claude pool, once: every company's broker reports the same subscriptions, so each
    account is listed by its number with its label, its issued and expiry dates and its state,
    and the companies that use it."""
    cos = {c.get("slug"): c for c in doc.get("companies") or [] if isinstance(c, dict)}
    accounts, users, gap = {}, {}, None
    for c in doc.get("connections") or []:
        if not isinstance(c, dict):
            continue
        name = clean((cos.get(c.get("company")) or {}).get("name"), 40) or clean(c.get("company"), 40)
        for e in c.get("entries") or []:
            if not isinstance(e, dict) or not is_pool_row(e):
                continue
            if e.get("id") == "claude":
                gap = gap or e
                continue
            number = str(e.get("account") or e.get("id", "")[len("claude_"):])
            users.setdefault(number, [])
            if name not in users[number]:
                users[number].append(name)
            if number not in accounts or (accounts[number].get("borrowed_from") and not e.get("borrowed_from")):
                accounts[number] = e
    if not accounts and gap is None:
        return []
    every = sorted({u for names in users.values() for u in names})
    out = ["The Claude pool" + (f": every company's ({', '.join(every)})" if every else "")]
    if not accounts:
        out += wrap("No subscription in it yet: bromigos connect claude", "    ")
    for number in sorted(accounts, key=lambda n: int(n) if n.isdigit() else 0):
        e = accounts[number]
        state = e.get("state")
        out.append(cut(f"    {CONN_MARK.get(state, '?')} {('Claude account ' + number):<29} {CONN_STATE_WORDS.get(state, clean(state, 20))}", WIDTH))
        detail = pool_line(e, t)
        if sorted(users.get(number) or []) != every:
            detail += (" · " if detail else "") + "used by " + ", ".join(users.get(number) or [])
        if detail:
            out += wrap(detail, "        ")
    out += wrap("Add one for every company: bromigos connect claude --label NAME. A new token for one: "
                "bromigos connect claude --rotate N.", "")
    return out + [""]


def render_connections(doc, t):
    """`bromigos connect`: each company's connections, grouped, one line a row: a mark, the name,
    its state in words, and as whom or what it takes. The Claude pool, shared by every company,
    comes once at the end (render_pool)."""
    cos = {c.get("slug"): c for c in doc.get("companies") or [] if isinstance(c, dict)}
    out = []
    for c in doc.get("connections") or []:
        if not isinstance(c, dict):
            continue
        name = clean((cos.get(c.get("company")) or {}).get("name"), 40) or clean(c.get("company"), 40)
        rows = [e for e in c.get("entries") or [] if isinstance(e, dict) and not is_pool_row(e)]
        gaps = sum(1 for e in rows if e.get("state") in CONN_GAPS)
        head = f"{name}: " + (f"{gaps} need{'s' if gaps == 1 else ''} you" if gaps else "all connected")
        if c.get("stale"):
            head += " · may be old: the lab hasn't reported in half an hour"
        out.append(head)
        if not rows:
            out += ["  " + (clean(c.get("says"), 200) or "Nothing reported yet."), ""]
            continue
        for group in CONN_GROUPS:
            mine = [e for e in rows if e.get("group") == group]
            if not mine:
                continue
            out.append(f"  {CONN_GROUP_WORDS[group]}")
            for e in mine:
                state = e.get("state")
                words = CONN_STATE_WORDS.get(state, clean(state, 20))
                detail = connection_line(e, t)
                out.append(cut(f"    {CONN_MARK.get(state, '?')} {clean(e.get('name'), 40):<29} {words}", WIDTH))
                if detail:
                    out += wrap(detail, "        ")
        out.append("")
    out += render_pool(doc, t)
    if any(c.get("can_change") for c in doc.get("connections") or [] if isinstance(c, dict)):
        out += wrap("To connect a company's Google Workspace: bromigos connect google --company NAME. Every other row that isn't "
                    "connected says what it takes.", "")
    return "\n".join(out).rstrip()


# ------------------------------------------------------------------ status: is everything on
# `bromigos ghosts status`: one screen per company, from the person's own sign-in and the store's
# people's routes only (connections, schedules, the Command Center). `bromigos lab doctor`'s
# ghosts checks read the same gaps (`status_view`), so both say the same thing. What only the
# lab's operator can see is named, never guessed.

# The receiver promises a founder's new sign-in reaches the broker within `synced_within_s`
# (420 s: the lab's secret store copies it, then the broker reports every two minutes). A change
# still not picked up after PICKUP_S is a finding.
SYNC_S = 420
PICKUP_S = 600
STALE_S = 1800                    # the store's own `stale` (no report from the broker in 30 minutes)
NOT_SEEN = ("the stop-all switch and the timer that starts the fleet",
            "the egress mode of its shells",
            "which engine version its control repository carries")
NOT_SEEN_WORDS = ("Not visible with your sign-in: " + "; ".join(NOT_SEEN) +
                  ". Your lab's operator sees them with `bromigos lab doctor`.")
JOB_TIER_WORDS = {"local": "the lab's model", "frontier": "the lab's gateway", "subscription": "Claude"}
JOBS_SHOWN = 6


def _gap(company, ident, severity, words, fix=""):
    return {"company": company, "id": ident, "severity": severity, "words": words, "fix": fix}


def _jobs(jobs):
    return f"{len(jobs)} job{'s run' if len(jobs) != 1 else ' runs'}"


def gaps_of(c, jobs, t):
    """What needs a look in one company (its connections block `c` and its jobs): a list of
    {"company", "id", "severity": "fail"|"warn", "words", "fix"}. A row that is simply not
    connected is not a gap here (a business may not use it); it is listed apart."""
    slug = clean(c.get("company"), 63)
    out = []
    heard = moment(c.get("heard_at"))
    rows = [e for e in c.get("entries") or [] if isinstance(e, dict)]
    if c.get("stale"):
        since = f"for {age_words(t - heard)}" if heard else "yet"
        out.append(_gap(slug, "feed", "warn", f"The lab hasn't reported this company's connections {since} (it reports every two "
                        "minutes), so what follows may be old.",
                        "Ask your lab's operator to run `bromigos lab doctor`: the account broker may be down."))
    if not rows and c.get("says"):
        out.append(_gap(slug, "feed", "warn", clean(c.get("says"), 200), "Ask your lab's operator to run `bromigos lab doctor`."))
    by_id = {e.get("id"): e for e in rows}
    for e in rows:
        ident, state, name = clean(e.get("id"), 60), e.get("state"), clean(e.get("name"), 60)
        if e.get("pending"):
            at = moment((e.get("changed") or {}).get("at"))
            if at is not None and t - at > PICKUP_S:
                out.append(_gap(slug, f"pickup.{ident}", "warn",
                                f"{name} was connected {ago(t - at)} and the lab still hasn't picked it up: that takes about "
                                f"{SYNC_S // 60} minutes.",
                                "Ask your lab's operator to run `bromigos lab doctor`: the secret store may not be copying it."))
            continue
        if state == "needs_signin":
            fix = (f"bromigos connect google --company {slug}" if ident == "google"
                   else clean(e.get("needs"), 300) or "Sign in to it again.")
            out.append(_gap(slug, f"signin.{ident}", "fail", f"{name} needs signing in again"
                            + (f" (refused: {clean(e.get('refused_reason'), 60)})" if e.get("refused_reason") else "") + ".", fix))
        elif state == "refused":
            out.append(_gap(slug, f"refused.{ident}", "fail", f"{name} is refused"
                            + (f": {clean(e.get('refused_reason'), 80)}" if e.get("refused_reason") else "") + ".",
                            clean(e.get("needs"), 300)))
        elif state == "expiring":
            when = moment(e.get("expires_at"))
            out.append(_gap(slug, f"expiring.{ident}", "warn", f"{name} expires {('on ' + clock(when)) if when else 'soon'}.",
                            clean(e.get("needs"), 300) or "Renew it before then."))
        elif state == "stopped":
            out.append(_gap(slug, f"stopped.{ident}", "warn", f"{name} is stopped: every act is refused until the stop is lifted.", ""))
        if ident == "google" and state in ("connected", "expiring") and e.get("customer_data") == "not_marked":
            out.append(_gap(slug, "marking.google", "fail", "Google Workspace is connected, but nobody has said which folders, drives "
                            "or calendars hold customers' material, so every Google read is refused.",
                            f"bromigos connect google --company {slug} (it asks, then signs in again)"))
    claude = [e for e in rows if e.get("group") == "models" and str(e.get("id") or "").startswith("claude_")]
    usable = [e for e in claude if e.get("state") == "connected"]
    if claude and not usable and all(e.get("state") == "benched" for e in claude):
        backs = [moment((e.get("usage") or {}).get("until")) for e in claude]
        backs = [b for b in backs if b]
        out.append(_gap(slug, "accounts.benched", "warn", "Every Claude account is resting"
                        + (f" until {clock(min(backs))}" if backs else "") + ": work and Claude jobs wait for one.", ""))
    on = [j for j in jobs if j.get("enabled") and not j.get("removed_at")]
    gateway = by_id.get("gateway_key") or {}
    needs_gateway = [j for j in on if j.get("model_tier") in ("local", "frontier")]
    if needs_gateway and gateway.get("state") != "connected":
        out.append(_gap(slug, "gateway", "fail", f"{_jobs(needs_gateway)} on the lab's own models, but the lab's model gateway isn't connected for this company: "
                        + ", ".join(clean(j.get("title") or j.get("id"), 40) for j in needs_gateway[:3]) + ".",
                        clean(gateway.get("needs"), 300) or "Ask your lab's operator for this company's gateway key."))
    needs_claude = [j for j in on if (j.get("model_tier") or "subscription") == "subscription"]
    if needs_claude and not claude:
        out.append(_gap(slug, "accounts.none", "fail", f"{_jobs(needs_claude)} on Claude, but no Claude account is connected for this company.",
                        clean((by_id.get("claude") or {}).get("needs"), 300) or "Ask your lab's operator to add an account."))
    return out


def _counts(command, slug):
    if not isinstance(command, dict):
        return None
    mine = lambda key: sum(1 for i in command.get(key) or [] if isinstance(i, dict) and i.get("company") == slug)  # noqa: E731
    return {"needs_you": mine("needs_you"), "now": mine("now"), "upcoming": mine("upcoming")}


def status_view(store, slugs=None):
    """Every company's answer to "is everything on": {"companies": [{"company", "name", "role", "on",
    "gaps", "not_connected", "connections", "jobs", "work", "heard_at", "stale", "not_seen"}]}.
    Reads /v1/connections and /v1/schedules (both needed), and /v1/command when the store has it."""
    t = now()
    conns = connections(store, slugs)
    try:
        jobs = schedules(store, slugs).get("schedules") or []
    except NoCommandCenter:
        jobs = []
    try:
        command = command_center(store, slugs, days=1)
    except NoCommandCenter:
        command = None
    names = {c.get("slug"): c for c in conns.get("companies") or [] if isinstance(c, dict)}
    out = []
    for c in conns.get("connections") or []:
        if not isinstance(c, dict):
            continue
        slug = c.get("company")
        mine = [j for j in jobs if isinstance(j, dict) and j.get("company") == slug]
        gaps = gaps_of(c, mine, t)
        rows = [e for e in c.get("entries") or [] if isinstance(e, dict)]
        out.append({"company": slug, "name": clean((names.get(slug) or {}).get("name"), 60) or clean(slug, 63), "role": c.get("role"),
                    "on": not gaps, "gaps": gaps,
                    "not_connected": [{"id": e.get("id"), "name": e.get("name"), "needs": e.get("needs")} for e in rows
                                      if e.get("state") == "not_connected" and not e.get("pending")],
                    "connections": rows, "jobs": mine, "work": _counts(command, slug),
                    "heard_at": c.get("heard_at"), "stale": bool(c.get("stale")),
                    # the fleet row (the broker reports it: on or off, the last tick, what starts it, the
                    # timer, the shells' egress, the engine commit); an older broker's company has none, and
                    # then what the sign-in can't see is said
                    "fleet": _fleet_of(rows),
                    "not_seen": [] if _fleet_of(rows) else list(NOT_SEEN)})
    return {"companies": out, "generated_at": t}


def _fleet_of(rows):
    """The fleet row's facts ({"state", "detail", "enabled", "heard_at", "driver", "timer", "egress",
    "engine", "review_waits"}), or None when the broker reports no fleet row."""
    e = next((e for e in rows if e.get("id") == "fleet"), None)
    if e is None:
        return None
    f = e.get("fleet") if isinstance(e.get("fleet"), dict) else {}
    engine = f.get("engine") if isinstance(f.get("engine"), str) and re.fullmatch(r"[0-9a-f]{40}", f["engine"]) else None
    return {"state": e.get("state"), "detail": clean(e.get("detail"), 200), "enabled": f.get("enabled"),
            "heard_at": f.get("heard_at"), "driver": f.get("driver") if f.get("driver") in ("heartbeat", "schedule", "event") else None,
            "timer": f.get("timer") if isinstance(f.get("timer"), bool) else None,
            "egress": f.get("egress") if f.get("egress") in ("observe", "enforce") else None, "engine": engine,
            "review_waits": _review_waits(f.get("review_waits"))}


def _review_waits(raw):
    """The reviews waiting for their reviewers' plan to reset (the engine's BROMI-1541: the fleet
    row's `review_waits`): [{"repo", "issue", "until"}], soonest first; anything else left out."""
    out = [{"repo": w["repo"], "issue": w["issue"], "until": w["until"]} for w in (raw if isinstance(raw, list) else [])[:20]
           if isinstance(w, dict) and isinstance(w.get("repo"), str) and re.fullmatch(r"[A-Za-z0-9._-]{1,100}", w["repo"])
           and isinstance(w.get("issue"), int) and not isinstance(w.get("issue"), bool) and w["issue"] > 0 and moment(w.get("until"))]
    return sorted(out, key=lambda w: moment(w["until"]))


def _review_waits_line(waits):
    """`2 wait for their reviewers' plan reset · app#7 at 12-11 00:13, …`, or ''."""
    if not waits:
        return ""
    shown = ", ".join(f"{clean(w['repo'], 40)}#{w['issue']} at {clock(moment(w['until']))}" for w in waits[:4])
    more = f", {len(waits) - 4} more" if len(waits) > 4 else ""
    return f"{len(waits)} wait{'s' if len(waits) == 1 else ''} for their reviewers' plan reset · {shown}{more}"


FLEET_DRIVER_WORDS = {"heartbeat": "its own clock", "schedule": "GitHub's schedule", "event": "an event"}
FLEET_EGRESS_WORDS = {"observe": "shells' traffic watched", "enforce": "shells' traffic held to the allowed sites"}


def _fleet_line(f, t):
    """The fleet in one line: on or off (the switch), the last tick, what starts it, the timer, the
    shells' egress, the engine commit."""
    parts = ["on" if f.get("enabled") else "switched off" if f.get("enabled") is False else "not heard from"]
    heard = moment(f.get("heard_at"))
    if heard:
        parts.append("last tick " + ago(t - heard))
    if f.get("driver"):
        parts.append("started by " + FLEET_DRIVER_WORDS[f["driver"]])
    if f.get("timer") is not None:
        parts.append("timer pool " + ("on" if f["timer"] else "off"))
    if f.get("egress"):
        parts.append(FLEET_EGRESS_WORDS[f["egress"]])
    if f.get("engine"):
        parts.append("engine " + f["engine"][:7])
    return " · ".join(parts)


def _job_line(j, t):
    title = clean(j.get("title") or j.get("id"), 40)
    tier = JOB_TIER_WORDS.get(j.get("model_tier") or "subscription", clean(j.get("model_tier"), 20))
    if not j.get("enabled"):
        return f"{title} · paused"
    nxt = moment(j.get("next_run"))
    return f"{title} · {tier} · " + (f"next {clock(nxt, with_date=False)}" if nxt else "no run planned")


def render_status(doc, t):
    """`bromigos ghosts status`: per company, what needs a look (with its fix), then what is on,
    off and not connected, the model accounts, the jobs, the work, and what the sign-in can't see."""
    out = []
    for co in doc.get("companies") or []:
        gaps, rows = co["gaps"], co["connections"]
        role = {"owner": "you own it", "member": "you're a member"}.get(co.get("role"), "")
        head = f"{co['name']}" + (f" ({role})" if role else "") + ": "
        head += "everything is on" if not gaps else f"{len(gaps)} thing{'s' if len(gaps) != 1 else ''} need{'s' if len(gaps) == 1 else ''} a look"
        out.append(head)
        for g in gaps:
            out += wrap(g["words"], "    ", first=f"  {'✕' if g['severity'] == 'fail' else '▲'} ")
            if g.get("fix"):
                out += wrap(g["fix"], "         ", first="    Fix: ")
        # the fleet has a line of its own (below), not a name in On or Off
        listed = [e for e in rows if e.get("id") != "fleet"]
        on = [e for e in listed if e.get("state") in ("connected", "on", "expiring") and e.get("group") != "models"]
        off = [e for e in listed if e.get("state") in ("off", "stopped")]
        if on:
            out += wrap(", ".join(clean(e.get("name"), 40) + (f" as {clean(e['as_whom'], 60)}" if e.get("as_whom") else "") for e in on),
                        "                ", first="  On            ")
        if off:
            out += wrap(", ".join(clean(e.get("name"), 40) for e in off), "                ", first="  Off           ")
        if co["not_connected"]:
            out += wrap(", ".join(clean(n.get("name"), 40) for n in co["not_connected"]), "                ",
                        first="  Not connected ")
        models = [e for e in rows if e.get("group") == "models" and e.get("state") != "not_connected"]
        if models:
            first = True
            for e in models:
                line = f"{CONN_MARK.get(e.get('state'), '?')} {clean(e.get('name'), 40)}"
                detail = connection_line(e, t)
                out.append(("  Models        " if first else "                ") + cut(line + (f" · {detail}" if detail else ""), WIDTH - 16))
                first = False
        on_jobs = sorted((j for j in co["jobs"] if j.get("enabled")), key=lambda j: moment(j.get("next_run")) or float("inf"))
        paused = [j for j in co["jobs"] if not j.get("enabled")]
        if not co["jobs"]:
            out.append("  Jobs          none scheduled")
        else:
            shown = on_jobs[:JOBS_SHOWN]
            for i, j in enumerate(shown):
                out.append(("  Jobs          " if i == 0 else "                ") + cut(_job_line(j, t), WIDTH - 16))
            rest = len(on_jobs) - len(shown)
            tail = ([f"{rest} more on"] if rest > 0 else []) + ([f"{len(paused)} paused"] if paused else [])
            if tail:
                out.append(("  Jobs          " if not shown else "                ") + " · ".join(tail))
        w = co.get("work")
        if w:
            out.append(f"  Work          {w['needs_you']} need{'s' if w['needs_you'] == 1 else ''} you · {w['now']} going on · "
                       f"{w['upcoming']} coming up within a day")
        heard = moment(co.get("heard_at"))
        out.append("  Lab report    " + (ago(t - heard) if heard else "none yet"))
        if co.get("fleet"):
            out += wrap(_fleet_line(co["fleet"], t), "                ", first="  Fleet         ")
            if co["fleet"].get("state") != "on" and co["fleet"].get("detail"):
                out += wrap(co["fleet"]["detail"], "                ", first="                ")
            if co["fleet"].get("review_waits"):
                out += wrap(_review_waits_line(co["fleet"]["review_waits"]), "                ", first="  Reviews       ")
        out.append("")
    if any(co.get("not_seen") for co in doc.get("companies") or []):
        out += wrap(NOT_SEEN_WORDS, "")
    if doc.get("companies"):
        if any(co["not_connected"] for co in doc["companies"]):
            out += wrap("`bromigos connect --company NAME` says what each row that isn't connected takes.", "")
    else:
        out.append("Your account isn't a member of any company in this lab.")
    return "\n".join(out).rstrip()


# ------------------------------------------------------------------ jobs and acts: run now, stop
# `bromigos ghosts schedule` and `bromigos ghosts acts`. A run now is an owner's choice on the job
# (the same as the card's Run now): the tick carries it out with every guard a planned run has,
# on a Claude account that has room, so no one picks an account by hand. The acts switch and the
# budgets are rows of the company's connections; the stop is the lab receiver's to write.

TICK_WAIT_S = 15 * 60             # a tick comes by every 10 minutes; one may be running when the choice lands
ROW_WAIT_S = PICKUP_S             # a founder's change: the time the lab takes, with room (status, above)
JOB_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def schedule_run(store, slug, job_id, key=None, device=None):
    """Ask the tick to run `job_id` now: {"status": queued|duplicate, "choice_id", "session_id", "at"}."""
    body = {"schema": 1, "key": key or secrets.token_hex(16), "device": {"id": device or device_id(), "surface": "cli"}}
    try:
        return store.send("POST", f"/v1/t/{q(slug)}/schedules/{q(job_id)}/run", body)
    except NotFound:
        raise NotFound(f"no job {job_id} in {slug} that you can see (`bromigos ghosts schedule --company {slug}` lists them).")


def choice_state(store, slug, choice_id):
    """{"state": queued|done|refused, "line", ...} of a choice made here."""
    return store.get(f"/v1/t/{q(slug)}/choices/{q(choice_id)}", cached=False)


def wait_for_choice(store, slug, choice_id, budget=TICK_WAIT_S, every=10, say=None):
    """The choice's state once it is final, or its last state when `budget` seconds ran out."""
    deadline, last = now() + budget, None
    while True:
        last = choice_state(store, slug, choice_id)
        if last.get("state") in ("done", "refused") or now() >= deadline:
            return last
        if say:
            say(last)
        sleep(every)


def render_schedules(doc, t):
    """`bromigos ghosts schedule`: each company's jobs, on first, by their next run."""
    jobs = [j for j in doc.get("schedules") or [] if isinstance(j, dict)]
    names = {c.get("slug"): clean(c.get("name"), 40) for c in doc.get("companies") or [] if isinstance(c, dict)}
    out = []
    for slug in dict.fromkeys(j.get("company") for j in jobs):
        mine = sorted((j for j in jobs if j.get("company") == slug),
                      key=lambda j: (not j.get("enabled"), moment(j.get("next_run")) or float("inf"), clean(j.get("id"), 63)))
        out.append(f"{names.get(slug) or clean(slug, 63)}: {sum(1 for j in mine if j.get('enabled'))} on, "
                   f"{sum(1 for j in mine if not j.get('enabled'))} paused")
        for j in mine:
            tier = JOB_TIER_WORDS.get(j.get("model_tier") or "subscription", clean(j.get("model_tier"), 20))
            nxt = moment(j.get("next_run"))
            when = ("paused" if not j.get("enabled") else (f"next {clock(nxt)}" if nxt else "no run planned"))
            out.append(cut(f"  {clean(j.get('id'), 22):<22} {clean(j.get('title'), 28):<28} {when}", WIDTH))
            out.append(cut(f"  {'':<22} {tier}" + (f" · {clean(j.get('when'), 46)}" if j.get("when") else ""), WIDTH))
        out.append("")
    if not jobs:
        out.append("No scheduled jobs in the companies you can see.")
    else:
        out += wrap("Run one now: bromigos ghosts schedule run ID --company NAME (an owner's choice; the next tick starts it "
                    "on an account with room).", "")
    return "\n".join(out).rstrip()


def acts_view(conns):
    """Per company: the acts switch, the stop, and every budget, from its connections rows."""
    out = []
    for c in conns.get("connections") or []:
        if not isinstance(c, dict):
            continue
        rows = [e for e in c.get("entries") or [] if isinstance(e, dict)]
        switch = next((e for e in rows if e.get("id") == "switches"), None)
        budgets = [e for e in rows if str(e.get("id") or "").startswith("budget.")]
        out.append({"company": c.get("company"), "role": c.get("role"), "can_change": bool(c.get("can_change")),
                    "state": (switch or {}).get("state") or "not_reported", "switches": (switch or {}).get("switches"),
                    "budgets": [{"connection": clean(e.get("id"), 80).removeprefix("budget."), **(e.get("budget") or {})} for e in budgets],
                    "stale": bool(c.get("stale")), "heard_at": c.get("heard_at")})
    return out


ACTS_STATE_WORDS = {"on": "on: the ghosts may make things within the budgets", "off": "off: nothing is made",
                    "stopped": "stopped: every act is refused until the stop is lifted", "not_reported": "not reported by the lab yet"}


def render_acts(view, names, t):
    out = []
    for co in view:
        out.append(f"{names.get(co['company']) or clean(co['company'], 63)}: making things is "
                   f"{ACTS_STATE_WORDS.get(co['state'], clean(co['state'], 20))}")
        sw = co.get("switches") or {}
        if sw:
            out.append(f"  Outward (posting, scheduling, boosting): {clean(sw.get('outward'), 5) or '?'}")
        for b in co["budgets"]:
            out.append(cut(f"  {clean(b.get('connection'), 24):<24} {clean(b.get('spent'), 12) or '?'} of {clean(b.get('budget'), 12) or '?'} "
                           f"{clean(b.get('unit'), 10)} this {clean(b.get('period'), 8) or 'period'} · "
                           f"{clean(b.get('left'), 12) or '?'} left", WIDTH))
            caps = [f"per act {clean(b.get('per_act'), 12)}" if b.get("per_act") else "", f"per run {clean(b.get('per_run'), 12)}" if b.get("per_run") else "",
                    f"{b.get('refused_24h')} refused today" if b.get("refused_24h") else "", f"{b.get('held')} held" if b.get("held") else ""]
            caps = [c for c in caps if c]
            if caps:
                out.append("  " + " " * 24 + " " + " · ".join(caps))
        if not co["budgets"]:
            out.append("  No budget set: nothing can be made until the lab's settings give one.")
        if co.get("stale"):
            out.append("  May be old: the lab hasn't reported in half an hour.")
        out.append("")
    if any(co["can_change"] for co in view):
        out += wrap("Stop every act at once: bromigos ghosts acts stop --company NAME; start again with acts start.", "")
    return "\n".join(out).rstrip()


def acts_stop(store, slug, stopped, check=False):
    """The company's stop switch, through the lab's receiver (a founder only): every act of the
    company refused within about two minutes of it landing; lifted the same way. `check`: the
    receiver meets every refusal a stop would and says what it would do, changing nothing; a
    receiver from before the check refuses the word (Bad, `bad_request`)."""
    body = {"company": slug, "stopped": bool(stopped), "surface": "cli"}
    if check:
        body["check"] = True
    try:
        return store.send("POST", "/v1/connect/acts/stop", body)
    except NotFound as e:
        body = getattr(e, "body", None) or {}
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict) and err.get("code") == "unknown_company":
            raise
        raise NotFound("your lab's receiver doesn't take the stop switch yet (it is older than this bromigos). "
                       "Your lab's operator can stop every act from the lab's settings meanwhile.")


def wait_for_row(store, slug, row_id, done, budget=ROW_WAIT_S, every=10, say=None):
    """Wait until the company's connections row `row_id` satisfies `done(row)` as the lab reports
    it: (True, row) or (False, the last row seen) after `budget` seconds. Every connect and switch
    ends here: it says what the lab itself now reports, not what was sent."""
    deadline, row = now() + budget, None
    while True:
        conns = store.get("/v1/connections", {"companies": slug}, cached=False)
        block = next((c for c in conns.get("connections") or [] if isinstance(c, dict) and c.get("company") == slug), {})
        row = next((e for e in block.get("entries") or [] if isinstance(e, dict) and e.get("id") == row_id), None)
        if row is not None and done(row):
            return True, row
        if now() >= deadline:
            return False, row
        if say:
            say(row)
        sleep(every)


# ------------------------------------------------------------------ the business's own tools
# `bromigos connect admin` and `bromigos connect token`: a client or a token for a business's own
# tools, read hidden on this computer, handed to the lab's receiver (POST /v1/connect/tools/store),
# which writes it where the broker reads it. Then the command waits for the lab's own report.

TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{0,47}")
TOOL_ID = re.compile(r"[A-Za-z0-9._@:/+=-]{1,512}")
TOOL_SECRET = re.compile(r"[!-~]{8,2048}")
PROJECT_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def read_secret(prompt, ask=None, stdin=None):
    """A secret from this terminal without showing it, or one line from a pipe; never an argument."""
    stdin = stdin or sys.stdin
    if stdin.isatty():
        import getpass
        value = (ask or getpass.getpass)(prompt)
    else:
        value = stdin.readline()
    value = "".join(value.split())        # a paste that wrapped brings line breaks and spaces with it
    if not TOOL_SECRET.fullmatch(value):
        raise Bad("that isn't one: a secret is one line of at least 8 characters, no spaces. Nothing was stored.")
    return value


def store_tool(store, company, connection, fields):
    body = dict({"company": company, "connection": connection or "", "surface": "cli"}, **fields)
    try:
        return store.send("POST", "/v1/connect/tools/store", body)
    except NotFound as e:
        b = getattr(e, "body", None) or {}
        err = b.get("error") if isinstance(b, dict) else None
        if isinstance(err, dict) and err.get("code") in ("unknown_company", "unknown_connection"):
            raise NotFound(clean(err.get("message"), 300) or e.words)
        raise NotFound("your lab's receiver doesn't take tools' credentials yet (it is older than this bromigos).")


class WaitOver(Exception):
    """The wall clock passed a wait's limit (`limited`)."""


@contextlib.contextmanager
def limited(seconds):
    """Raise WaitOver in the main thread once `seconds` of wall time have passed, whatever the code
    inside is doing (a request the lab doesn't answer, a sign-in being renewed): a wait that says
    "up to N minutes" ends then. Outside the main thread, or without SIGALRM, it adds nothing and
    the caller's own deadline checks are the limit."""
    if seconds <= 0:
        raise WaitOver()
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "setitimer"):
        yield
        return

    def ring(_signum, _frame):
        raise WaitOver()
    before = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def wait_for_report(store, company, row_id, since, settle, budget=ROW_WAIT_S, every=15, say=None):
    """(state words, row): wait until the lab reports the row after `since + settle` (the time it takes
    the lab to use what was stored), or the row says it was refused, or the lab says it holds it
    with nothing using it yet ("stored": the store's row for a connection no part of the lab
    reports, the engine's connection_feed.py). ("timeout", row) at `budget + settle` seconds of
    wall time, whatever was in flight then."""
    deadline, row = now() + budget + settle, None
    try:
        with limited(deadline - now()):
            while True:
                conns = store.get("/v1/connections", {"companies": company}, cached=False)
                block = next((c for c in conns.get("connections") or [] if isinstance(c, dict) and c.get("company") == company), {})
                row = next((e for e in block.get("entries") or [] if isinstance(e, dict) and e.get("id") == row_id), None)
                synced = moment(block.get("synced_at")) or 0
                if row is not None and row.get("state") in ("refused", "needs_signin") and synced >= since:
                    return "refused", row
                if row is not None and row.get("state") == "connected" and not row.get("pending") and synced >= since + settle:
                    return "connected", row
                if row is not None and row.get("state") == "stored":
                    return "stored", row
                left = deadline - now()
                if left <= 0:
                    return "timeout", row
                if say:
                    say(row)
                sleep(min(every, left))
    except WaitOver:
        return "timeout", row


# ------------------------------------------------------------------ connecting
# The lab's connections receiver, behind the same name as the store (/v1/connect/; the engine's
# docs/connections.md, "Connecting"): a founder connects a company's Google Workspace with their
# own sign-in. Nothing secret comes back: a state, a consent address, then who it connected as.

CUSTOMER_ASK = ("Which folders, drives or calendars hold customers' material? They will not be read. "
                "Answer `none`, or their ids.")
_ITEM = re.compile(r"[A-Za-z0-9_@.-]{1,200}")
# A further Google account of a company (a founder's own), by a short name, beside its default one.
CONNECTION = re.compile(r"[a-z][a-z0-9-]{0,30}")
def another_account_words(name):
    """Said before the customer-material question for another Google account of a company: the
    company's own (an agent's address) as much as a founder's, so it is called what it is."""
    return f"This is the company's {name} account: name what in it holds customers' material, if anything."
USES = {"all": "every agent of this company", "meeting": "only the meeting agent"}


def customer_marking(text):
    """--customer-data: `none`, or folders/drives/calendars, as `folders=ID,ID calendars=ID` or JSON."""
    text = (text or "").strip()
    if not text:
        raise Bad("--customer-data is needed. " + CUSTOMER_ASK)
    if text.lower() == "none":
        return {"none": True}
    try:
        doc = json.loads(text)
    except ValueError:
        doc = {}
        for part in text.split():
            key, _, ids = part.partition("=")
            doc[key] = [i for i in ids.split(",") if i]
    if not isinstance(doc, dict) or not doc or set(doc) - {"folders", "drives", "calendars", "labels"} or not all(
            isinstance(v, list) and v and all(isinstance(i, str) and _ITEM.fullmatch(i) for i in v) for v in doc.values()):
        raise Bad("--customer-data is `none`, or folders=ID,ID drives=ID calendars=ID (ids only). " + CUSTOMER_ASK)
    return doc


# Mail is an opt-in on a Google sign-in (`--mail`): the lab then also asks Google for the mailbox,
# and needs to know whose mail is customers' (it will not be read): by sender domain, sender
# address or Gmail label, or none.
MAIL_ASK = ("Whose mail is customers'? It will not be read. Answer `none`, or "
            "domains=example.com addresses=name@example.com labels=Customers (comma-separated lists).")
MAIL_MARK = {"domains": re.compile(r"(?=.{3,253}$)[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+"),
             "addresses": re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+"),
             "labels": re.compile(r"[A-Za-z0-9_@.&()+/-]([A-Za-z0-9 _@.&()+/-]{0,98}[A-Za-z0-9_@.&()+/-])?")}


def mail_marking(text):
    """--customer-mail: `none`, or `domains=A,B addresses=X labels=L` or JSON, as the lab takes it:
    {"domains": [...], "addresses": [...], "labels": [...]} with empty lists for none."""
    text = (text or "").strip()
    if not text:
        raise Bad("--customer-mail is needed with --mail. " + MAIL_ASK)
    doc = {key: [] for key in MAIL_MARK}
    if text.lower() == "none":
        return doc
    try:
        given = json.loads(text)
    except ValueError:
        given = {}
        for part in text.split():
            key, _, items = part.partition("=")
            given.setdefault(key, []).extend(i for i in items.split(",") if i)
    if not isinstance(given, dict) or not given or set(given) - set(MAIL_MARK):
        raise Bad("--customer-mail is `none`, or domains=…, addresses=…, labels=…. " + MAIL_ASK)
    for key, items in given.items():
        items = [i.strip().lower() if key != "labels" else i.strip() for i in items] if isinstance(items, list) else None
        if items is None or len(items) > 50 or not all(isinstance(i, str) and MAIL_MARK[key].fullmatch(i) for i in items):
            raise Bad(f"--customer-mail: {key} must be a list of at most 50 {key} the lab can read. " + MAIL_ASK)
        doc[key] = items
    return doc


# The customer-material answers typed for a sign-in, kept on this computer (mode 600) by company and
# connection, so they are asked once: `pending` from a try that then stopped (no clients in the
# lab yet, Google refused, no answer in time), `sent` once the lab took the sign-in. The lab
# lists only whether an account is marked (`customer_data`: marked | not_marked), never the
# answer, so a sent answer is reused only while the lab still says marked.
ANSWERS = "connect-answers.json"


def answers_path(environ=os.environ):
    return os.path.join(cache_dir(environ), ANSWERS)


def _answers(environ=os.environ):
    try:
        with open(answers_path(environ), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def kept_answer(company, connection, environ=os.environ):
    """{"customer_data": {...}, "mail"?: {...}, "state": pending|sent, "at": YYYY-MM-DD}, or {}."""
    item = _answers(environ).get(f"{company}/{connection or 'default'}")
    if not isinstance(item, dict) or not isinstance(item.get("customer_data"), dict) or item.get("state") not in ("pending", "sent"):
        return {}
    try:
        if item["customer_data"] != {"none": True}:
            customer_marking(json.dumps(item["customer_data"]))
        if "mail" in item:
            mail_marking(json.dumps(item["mail"]))
    except Problem:
        return {}
    return item


def keep_answer(company, connection, customer, state, environ=os.environ):
    """Keep the answers sent with a sign-in (`customer`, the lab's marking with mail under `mail`),
    only readable by this account. Best effort: a computer that can't write it just asks again."""
    doc = _answers(environ)
    doc[f"{company}/{connection or 'default'}"] = {
        "customer_data": {k: v for k, v in customer.items() if k != "mail"},
        **({"mail": customer["mail"]} if "mail" in customer else {}),
        "state": state, "at": time.strftime("%Y-%m-%d")}
    path = answers_path(environ)
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        pass


def marking_words(customer):
    """`none`, or `folders=A,B calendars=C`: an answer to the customer-material question, as typed."""
    if customer.get("none"):
        return "none"
    return " ".join(f"{k}={','.join(v)}" for k, v in sorted(customer.items()) if k != "mail" and isinstance(v, list)) or "none"


def mail_words(mail):
    """`none`, or `domains=A addresses=B labels=C`: an answer to whose mail is customers'."""
    return " ".join(f"{k}={','.join(mail.get(k) or [])}" for k in MAIL_MARK if mail.get(k)) or "none"


def client_file(path):
    """(kind, {client_id, client_secret}) from a client file Google offered when the client was made:
    `web` for a Web application client, `desktop` for a Desktop app client."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        raise Bad(f"{clean(path, 80)} isn't a client file Google offered ({type(e).__name__})")
    for key, kind in (("web", "web"), ("installed", "desktop")):
        part = doc.get(key) if isinstance(doc, dict) else None
        if isinstance(part, dict) and isinstance(part.get("client_id"), str) and isinstance(part.get("client_secret"), str):
            return kind, {"client_id": part["client_id"], "client_secret": part["client_secret"]}
    raise Bad(f"{clean(path, 80)} isn't a web or desktop client file (Google Cloud > Clients > Download JSON)")


def connect_error(e):
    """A receiver's refusal in its own words (its `error.message`), or the Problem's."""
    body = getattr(e, "body", None) or {}
    err = body.get("error") if isinstance(body, dict) else None
    return clean(err.get("message"), 300) if isinstance(err, dict) and err.get("message") else e.words


def connect_clients(store, company, files):
    body = {"company": company, "surface": "cli"}
    for path in files:
        kind, client = client_file(path)
        body[kind] = client
    return store.send("POST", "/v1/connect/google/clients", body)


def connect_start(store, company, customer, redirect="web", connection="", use="all", replace=False, mail=False):
    """Start a Google sign-in at the lab's receiver. `web`: Google sends the browser back to the
    lab on its private network. `loopback`: back to this computer (127.0.0.1, the port the lab
    picked), for when the lab's private-network names don't resolve here. `connection` names a
    further account of the company (its default one without), `use` who may use it, `replace`
    that the person said yes to replacing an account of that name. `mail`: the sign-in asks for the
    mailbox too (`customer` then carries whose mail is customers', under `mail`); left out without
    it, so a lab from before mail takes the request as it always did."""
    body = {"company": company, "customer_data": customer, "redirect": redirect, "surface": "cli"}
    if connection:
        body.update(connection=connection, use=use, replace=bool(replace))
    if mail:
        body["mail"] = True
    return store.send("POST", "/v1/connect/google/start", body)


def connect_ready(store, company):
    """{"web": bool, "desktop": bool, "words"}: whether the company's Google sign-in clients are in
    the lab (GET /v1/connect/google/ready; a founder; two booleans, nothing of a client), asked
    before the customer questions. None from a receiver from before it (404): go on as before."""
    try:
        doc = store.send("GET", "/v1/connect/google/ready", None, params={"company": company})
    except Problem as e:
        if e.status == 404 and e.reason in ("not_found", ""):
            return None
        raise
    if not isinstance(doc.get("web"), bool) or not isinstance(doc.get("desktop"), bool):
        return None
    return doc


def connect_probe(store, company, connection="", use="all", replace=False, mail=False):
    """Every refusal the lab's receiver can give before the customer question, with no typing:
    a start sent without `customer_data`, which the receiver refuses (`customer_data_needed`)
    only once it has checked the founder, the company and the account. Any other refusal is
    raised. (The receiver checks its clients after the answer, so `no_client` can still come at
    the real start; the answers typed for it are kept, keep_answer.)"""
    body = {"company": company, "redirect": "web", "surface": "cli"}
    if connection:
        body.update(connection=connection, use=use, replace=bool(replace))
    if mail:
        body["mail"] = True
    try:
        store.send("POST", "/v1/connect/google/start", body)
    except Problem as e:
        if e.reason not in ("customer_data_needed", "customer_mail_needed"):
            raise


def connect_remove(store, company, connection):
    """Remove a further Google account of the company (the default one is disconnected, not removed)."""
    return store.send("POST", "/v1/connect/google/remove", {"company": company, "connection": connection, "surface": "cli"})


def connect_use(store, company, connection, use):
    """Who may use a further Google account: `all` (every agent of the company) or `meeting`."""
    return store.send("POST", "/v1/connect/google/use", {"company": company, "connection": connection, "use": use, "surface": "cli"})


def connect_site(store, act, body):
    """A website's sign-in of the company's agents' account (`store`, `remove`); nothing of it comes back."""
    try:
        return store.send("POST", f"/v1/connect/site/{act}", dict(body, surface="cli"))
    except NotFound as e:
        b = getattr(e, "body", None) or {}
        err = b.get("error") if isinstance(b, dict) else None
        if isinstance(err, dict) and err.get("code") in ("unknown_company", "unknown_site"):
            raise NotFound(clean(err.get("message"), 300) or e.words)
        raise NotFound("your lab's receiver doesn't take websites' sign-ins yet (it is older than this bromigos).")


def google_row(store, company, connection):
    """The company's row for that Google account in the list (`google.<name>`, or `google` for its
    main one when `connection` is empty), or None."""
    doc = connections(store, [company])
    want = f"google.{connection}" if connection else "google"
    for c in doc.get("connections") or []:
        if c.get("company") == company:
            return next((e for e in c.get("entries") or [] if e.get("id") == want), None)
    return None


def connect_finish(store, state, code):
    """Hand the lab the one-time code Google gave this computer's loopback: the lab redeems it with
    the sign-in's verifier, which never left the lab."""
    return store.send("POST", "/v1/connect/google/finish", {"state": state, "code": code})


def redirect_of(auth_url):
    """(scheme, host, port) of the redirect Google's address names, or None."""
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(auth_url).query))
    r = urllib.parse.urlsplit(q.get("redirect_uri", ""))
    return (r.scheme, r.hostname, r.port) if r.hostname else None


def resolves(host):
    """Whether this computer can look `host` up (the lab's private-network name, for Google's redirect back)."""
    import socket
    try:
        socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        return True
    except (OSError, UnicodeError):
        return False


REACH_TIMEOUT = 4.0


def reachable(host, port=443, timeout=None):
    """Whether Google's redirect back to `host` can land: the name resolves here AND it takes a TLS
    connection (TCP, then the handshake; no request) within REACH_TIMEOUT seconds. 2026-12-08: the
    lab's tailnet name resolved through MagicDNS but port 443 hung, and the browser span for ever
    after Allow. The certificate isn't judged here (the browser does that); only that it answers."""
    import socket
    import ssl
    if not resolves(host):
        return False
    timeout = REACH_TIMEOUT if timeout is None else timeout
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, int(port or 443)), timeout=timeout) as raw:
            raw.settimeout(timeout)
            with ctx.wrap_socket(raw, server_hostname=host):
                return True
    except (OSError, ValueError, UnicodeError):
        return False


PRIVATE_NAMES = ("Your lab's private-network names don't resolve on this computer, so Google can't send your browser "
                 "back to the lab. Turn on the lab's private network (Tailscale) and let it set this computer's name "
                 "lookups, then run this again.")


def catch_loopback(port, state, wait_s=600):
    """Listen on 127.0.0.1:`port` for Google's redirect (GET /callback?state=&code=, or error=), once:
    (code, None) or (None, why). Answers the browser with a short page; only a request with this
    sign-in's state counts."""
    import http.server
    import threading
    got = {}
    done = threading.Event()

    class Catch(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass                                   # never the query: it holds the code

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            ok = u.path == "/callback" and q.get("state") == state
            if ok:
                got.update(code=q.get("code"), error=q.get("error"))
                done.set()
            import bromigos_localpage
            done_ok = bool(ok and q.get("code"))
            body = bromigos_localpage.page("bromigos connect · " + ("done" if done_ok else "not connected"),
                                           "Connected" if done_ok else "Not connected", ok=done_ok, label="Bromigos · connect",
                                           words=["Done. Go back to the terminal: it finishes the rest." if done_ok
                                                  else "Nothing was connected. Go back to the terminal: it says why."])
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    try:
        srv = http.server.HTTPServer(("127.0.0.1", port), Catch)
    except OSError:
        return None, f"port {port} on this computer is busy: run this again for another"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        if not done.wait(wait_s):
            return None, "no answer from Google within 10 minutes; nothing was connected. Run this again."
    finally:
        srv.shutdown()
        srv.server_close()
    if got.get("error"):
        return None, ("you chose not to allow access: nothing was connected" if got["error"] == "access_denied"
                      else "Google stopped the sign-in: run this again")
    return (got.get("code"), None) if got.get("code") else (None, "Google sent no sign-in code: run this again")


def connect_flow(store, flow):
    return store.get(f"/v1/connect/flows/{q(flow)}", cached=False)


# ------------------------------------------------------------------ company setup
# `bromigos company setup`: the secrets a company needs that nobody has to choose (a signing key,
# a webhook's shared secret), made by the lab's own code on an owner's word (the engine's
# docs/connections.md, "Company setup"). Which ones, and what the lab can't make, come from the
# lab's answer: nothing about them is in this repository. The answer never holds a value.

SETUP_STATES = {"made": ("●", "made"), "already": ("●", "already there"), "would_make": ("○", "would be made"),
                "failed": ("✕", "failed")}


def company_setup(store, company, check):
    """POST /v1/connect/company/setup {"company", "check"}: {"schema", "company", "check",
    "secrets": [{"name", "state", "why"?}], "remains": [lines], "words"}. Raises Problem with
    plain words for an owner check that fails (403), a company the lab doesn't know as yours
    (404), one with nothing to make yet (409), and a receiver older than the route (404)."""
    try:
        return store.send("POST", "/v1/connect/company/setup", {"company": company, "check": bool(check), "surface": "cli"})
    except Problem as e:
        if e.status == 403:
            if e.reason == "not_company_owner" or not e.reason:
                raise Denied(f"you're not an owner of {company}: only an owner (a founder) of a company can have its "
                             "secrets made.", e.status, e.body)
            raise Denied(connect_error(e), e.status, e.body)
        if e.status == 404:
            if e.reason == "unknown_company":
                raise NotFound(f"your lab doesn't know {company} as one of your companies. `bromigos connect` lists yours "
                               "by their short names.", e.status, e.body)
            raise NotFound("your lab's receiver doesn't make companies' secrets yet (it is older than this bromigos).",
                           e.status, e.body)
        if e.status == 409:
            raise Denied(f"the lab has nothing set up to make for {company} yet: its settings name no secrets for this "
                         "company. Nothing was made.", e.status, e.body)
        raise


def setup_failed(doc):
    """Whether any secret in the lab's answer failed."""
    return any(isinstance(s, dict) and s.get("state") == "failed" for s in doc.get("secrets") or [])


def render_setup(doc, company):
    """`bromigos company setup`: one line per secret by name, what remains outside the command,
    then the lab's own words. Names, reasons and lines are the lab's, cleaned for the terminal."""
    check = bool(doc.get("check"))
    out = wrap(f"Checked {company}: nothing was written. This only checks whether each secret could be made; the "
               "lab can't tell which are there already." if check else f"Secrets for {company}:", "")
    rows = [s for s in doc.get("secrets") or [] if isinstance(s, dict)]
    width = min(32, max([len(clean(s.get("name"), 32)) for s in rows] + [4]))
    for s in rows:
        state = s.get("state")
        mark, words = SETUP_STATES.get(state, ("·", clean(state, 20) or "no answer"))
        line = f"  {mark} {clean(s.get('name'), 32):<{width}}  {words}"
        why = clean(s.get("why"), 300)
        out += wrap(why, " " * (width + 6), first=f"{line}: ") if why else [line]
    if not rows:
        out.append("  The lab named no secrets to make.")
    remains = [clean(r, 300) for r in doc.get("remains") or [] if clean(r, 300)]
    if remains:
        out += ["", "Still to do, outside this command:"]
        for r in remains:
            out += wrap(r, "    ", first="  - ")
    words = clean(doc.get("words"), 400)
    if words:
        out += [""] + wrap(words, "")
    return "\n".join(out)


# ------------------------------------------------------------------ the egress App
# `bromigos connect github`: the company's egress App, the GitHub App the lab reads the company's
# private repositories with (the engine's docs/connections.md, "The egress App"). GitHub's
# App-manifest flow: this computer's own page posts the App's description to GitHub, the owner
# presses Create, then Install, and the lab keeps the App's id, key and installation, each once.
# The organisation, the App's description and every address come from the lab's answer: nothing
# about any lab is in this repository. No key ever reaches this computer.

GITHUB_ENTRIES = {"github-app-id": "the App's id", "github-app-key": "the App's private key",
                  "github-app-installation": "the App's installation",
                  # The events App (`--events`): the engine's docs/events.md, "The events App".
                  "github-events-app-id": "the events App's id", "github-events-app-key": "the events App's private key",
                  "github-events-webhook-secret": "its webhook secret", "github-events-app-installation": "the events App's installation",
                  "event-relay-key": "the company's relay key",
                  # The lab's pin bot's App (`--lab-pins`): the engine's docs/lab-pins.md.
                  "github-lab-pins-app-id": "the pin bot App's id", "github-lab-pins-app-key": "the pin bot App's private key",
                  "github-lab-pins-app-installation": "the pin bot App's installation",
                  # The scheduled jobs' App (`--schedule`): the engine's docs/schedules.md, "The scheduled jobs' own budget".
                  "github-schedule-app-id": "the scheduled jobs' App's id", "github-schedule-app-key": "the scheduled jobs' App's private key",
                  "github-schedule-app-installation": "the scheduled jobs' App's installation",
                  # The merge queue's App (`--merge-queue`): the engine's docs/merge-queue.md.
                  "github-merge-queue-app-id": "the merge queue's App's id", "github-merge-queue-app-key": "the merge queue's App's private key",
                  "github-merge-queue-app-installation": "the merge queue's App's installation"}
GITHUB_STATES = {"made": ("●", "made"), "already": ("●", "already there"), "would_make": ("○", "would be made"),
                 "failed": ("✕", "failed")}
GITHUB_WORKS = ("What works now: the lead reads the company's files when it answers a ghost's question, and each ghost's "
                "shell gets a read-only token for its own repository through the lab's egress proxy.")
GITHUB_EVENTS_WORKS = ("What works now: GitHub sends the company's events (checks finished, merges, labels, new issues) to the "
                       "lab's relay, and once the lab has picked up the App (about ten minutes) its planner wakes on them within "
                       "seconds instead of waiting for its next beat. If the planner's heartbeat ever stops, the lab starts it "
                       "again by itself. Besides that one start, the App can only read.")
# What the events App may do beyond reading, in words (`--events`; the engine's docs/events.md): start
# the planner's heartbeat workflow when it has stopped, and read whether the company's agents are
# switched on. Only in the repositories the App is installed on.
GITHUB_EVENTS_WRITES = {"actions": "write", "variables": "read"}
GITHUB_EVENTS_WHY = ("Actions: read and write lets the lab start the planner's heartbeat workflow again when it has stopped, "
                     "and Variables: read lets it read whether the company's agents are switched on; both only in the "
                     "repositories the App is installed on. Every other permission is read-only.")
GITHUB_EVENTS_INSTALL = ("Now install it: choose Only select repositories, tick the same repositories as the company's GitHub App "
                         "(the ones its ghosts work in) and also the company's control repository (the one the lab's planner "
                         "runs in), and press Install. Not All repositories.")
# The lab's pin bot's App (`--lab-pins`; the engine's docs/lab-pins.md): it pushes the lab's "Lab
# follows main" branch and writes its pull request, on the lab's infrastructure repository alone.
GITHUB_LAB_PINS_PERMISSIONS = {"contents": "write", "metadata": "read", "pull_requests": "write"}
GITHUB_LAB_PINS_WORKS = ("What works now: once the lab has picked up the App (about ten minutes), its pin bot opens or updates "
                         "one \"Lab follows main\" pull request that moves the lab's images to their newest builds. A person "
                         "merges it; the App never merges, and writes nowhere but that one repository.")


def lab_pins_install_words(repository):
    return (f"Now install it: choose Only select repositories, tick {repository} alone, and press Install. Not All "
            "repositories.")


# The scheduled jobs' App (`--schedule`; the engine's docs/schedules.md, "The scheduled jobs' own
# budget"): the company's scheduled jobs mint their GitHub tokens from it, so they spend an hourly
# allowance of their own instead of the one the planner's tick and the work runs share. Exactly
# the permissions they mint with today.
GITHUB_SCHEDULE_PERMISSIONS = {"actions": "write", "checks": "read", "contents": "read", "issues": "write", "metadata": "read",
                               "pull_requests": "write", "statuses": "read"}
GITHUB_SCHEDULE_WORKS = ("What works now: once the lab has picked up the App (about ten minutes), the company's scheduled jobs "
                         "mint their GitHub tokens from it, so they spend a GitHub allowance of their own and no longer starve the "
                         "planner's tick, or get starved by it. Without it, or whenever it can't be used, they mint from the "
                         "company's GitHub App as before.")


# The merge queue's App (`--merge-queue`; the engine's docs/merge-queue.md): the lab's merge queue
# pushes its queue commits, merges on green, and labels and comments under it, with no person's
# sign-in. Exactly what the queue does today.
GITHUB_MERGE_QUEUE_PERMISSIONS = {"actions": "write", "checks": "read", "contents": "write", "issues": "write", "metadata": "read",
                                  "pull_requests": "write", "statuses": "read"}
GITHUB_MERGE_QUEUE_WORKS = ("What works now: once the lab has picked up the App (about ten minutes), the merge queue in the lab "
                            "signs in with it: it pushes its queue commits, merges on green and comments as the App, never as a "
                            "person. Until the lab's queue drives a repository, it only watches it.")


class AppKind(NamedTuple):
    """One single-job App the lab makes by the same two clicks (the engine's sessions/connect.py
    APP_KINDS): its flag, Start's field, its name in words, its permissions and what it changes."""
    kind: str
    flag: str
    body: str
    noun: str            # "scheduled jobs' App"
    permissions: dict
    works: str
    making: str          # what Create makes, with {company} and {org}
    install_to: str      # where to install it when the lab lists no repositories
    holds: str           # its permissions in words, as they should be
    does: str            # what it does with its writes
    older: str           # an older receiver's refusal, after "Nothing was started; "


APP_KINDS = {
    "schedule": AppKind(
        "schedule", "--schedule", "schedule", "scheduled jobs' App", GITHUB_SCHEDULE_PERMISSIONS, GITHUB_SCHEDULE_WORKS,
        "Making {company}'s scheduled jobs' App in {org}. Its scheduled jobs mint their GitHub tokens from it, so they spend a "
        "GitHub allowance of their own, not the planner's. It may file their tickets and digests (issues: write) and rerun a "
        "failed job (actions and pull requests: write); everything else it reads.",
        "the same repositories as the fleet's App: the control repository and every work repository",
        "actions, issues and pull requests, write, and checks, commit statuses, contents and metadata, read, nothing else",
        "It files the scheduled jobs' tickets and digests and reruns a failed job; everything else it only reads.",
        "the scheduled jobs go on minting from the company's GitHub App."),
    "merge-queue": AppKind(
        "merge-queue", "--merge-queue", "merge_queue", "merge queue's App", GITHUB_MERGE_QUEUE_PERMISSIONS, GITHUB_MERGE_QUEUE_WORKS,
        "Making {company}'s merge queue's App in {org}. The lab's merge queue pushes its queue commits and merges on green with "
        "it (contents and pull requests: write), labels and comments on queued pull requests (issues: write) and reruns a "
        "failed job once (actions: write); checks and statuses it reads.",
        "the repositories the merge queue serves (the lab's helm/merge-queue `repos`)",
        "actions, contents, issues and pull requests, write, and checks, commit statuses and metadata, read, nothing else",
        "It pushes the queue's commits, merges on green, labels, comments and reruns a failed job; checks and statuses it reads.",
        "the merge queue goes on running on the workstation."),
}


def kind_install_words(spec, to_tick):
    """Where to install a single-job App: the repositories the lab lists, or in words when it lists none."""
    names = [n for n in (to_tick if isinstance(to_tick, list) else []) if isinstance(n, str) and _REPO_NAME.fullmatch(n)][:50]
    if names:
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        return f"Now install it: choose Only select repositories, then {listed}, and press Install. Not All repositories."
    return f"Now install it: choose Only select repositories, tick {spec.install_to}, and press Install. Not All repositories."


def schedule_install_words(to_tick):
    """Where to install the scheduled jobs' App (`kind_install_words`)."""
    return kind_install_words(APP_KINDS["schedule"], to_tick)


_REPO_NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")
_ORG_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
# A GitHub App's slug, and an organisation's installation page (the events App made before).
_APP_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
_INSTALLATION_URL = re.compile(r"https://github\.com/(?:organizations/[A-Za-z0-9][A-Za-z0-9-]{0,38}/)?settings/installations/[1-9][0-9]{0,14}")


def return_base(url):
    """The address this computer reaches the lab on (`https://host`, from the store's own address):
    where GitHub sends the browser back, so it is one this computer can open."""
    parts = urllib.parse.urlsplit(url or "")
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


def github_start(store, company, check, events=False, lab_pins=False, schedule=False, kind=""):
    """POST /v1/connect/github/start {"company", "check", "base", "events"}: the App's description
    (`manifest`) and where this computer's page posts it (`post_url`, with the lab's one-use
    state), or `already` with what the App reads, or with `check` each entry's would_make|failed.
    `base` is the address this computer reaches the lab on, so GitHub sends the browser back to
    one it can open; a receiver from before `base` refuses the field, and is asked again without
    it. Raises Problem in plain words for an owner check that fails, a company the lab doesn't
    know as yours, one the lab isn't set up for, a return address the lab isn't served at, and a
    receiver older than the route. With `events`, the company's events App (the engine's
    docs/events.md): a receiver from before it refuses the field, and says so in plain words, as
    does one whose settings have no relay address for the company."""
    body = {"company": company, "check": bool(check), "surface": "cli"}
    if events:
        body["events"] = True
    if lab_pins:
        body["lab_pins"] = True
    spec = APP_KINDS.get(kind or ("schedule" if schedule else ""))
    if spec:
        body[spec.body] = True
    base = return_base(store.url)
    try:
        try:
            return store.send("POST", "/v1/connect/github/start", dict(body, base=base) if base else body)
        except Problem as e:
            if not (base and e.status == 400 and e.reason == "bad_request"):
                raise
            return store.send("POST", "/v1/connect/github/start", body)
    except Problem as e:
        if lab_pins and e.status == 400 and e.reason == "bad_request":
            raise NotFound("your lab's receiver doesn't make the pin bot's App yet (it is older than this bromigos). Nothing was "
                           "started.", 404, e.body)
        if lab_pins and e.status == 409 and e.reason == "no_lab_pins_repository":
            raise Denied(f"your lab's settings name no repository for {company}'s pin bot yet, so nothing was started. The lab's "
                         "operator adds it first.", e.status, e.body)
        if lab_pins and e.reason == "lab_pins_app_unusable":
            raise Denied(connect_error(e), e.status, e.body)
        if spec and e.status == 400 and e.reason == "bad_request":
            raise NotFound(f"your lab's receiver doesn't make the {spec.noun} yet (it is older than this bromigos). Nothing "
                           f"was started; {spec.older}", 404, e.body)
        if spec and e.reason == spec.body + "_app_unusable":
            raise Denied(connect_error(e), e.status, e.body)
        if events and e.status == 400 and e.reason == "bad_request":
            raise NotFound("your lab's receiver doesn't make the events App yet (it is older than this bromigos). Nothing was "
                           "started.", 404, e.body)
        if events and e.status == 409 and e.reason == "no_events_hook":
            raise Denied(f"your lab's settings have no relay address for {company}'s GitHub events yet, so nothing was started. "
                         "The lab's operator adds it first.", e.status, e.body)
        if e.status == 403:
            if e.reason == "not_company_owner" or not e.reason:
                raise Denied(f"you're not an owner of {company}: only an owner (a founder) of a company can connect its "
                             "GitHub App.", e.status, e.body)
            raise Denied(connect_error(e), e.status, e.body)
        if e.status == 404:
            if e.reason == "unknown_company":
                raise NotFound(f"your lab doesn't know {company} as one of your companies. `bromigos connect` lists yours "
                               "by their short names.", e.status, e.body)
            raise NotFound("your lab's receiver doesn't make GitHub Apps yet (it is older than this bromigos).", e.status, e.body)
        if e.reason in ("picking_up", "github_unchecked", "retire_unproven", "retire_refused", "app_unreadable", "unknown_base"):
            # The lab's own words: wait and run again, try again, or what its operator does
            # (app_unreadable: the lab's copy of the App's id or key can't be read; nothing changed).
            p = Problem(connect_error(e), e.status, e.body)
            p.code = DENIED if e.reason in ("unknown_base", "retire_refused", "app_unreadable") else UNREACHABLE
            raise p
        if e.status == 409:
            raise Denied(f"your lab isn't set up to make a GitHub App for {company} yet: its settings name the company's "
                         "GitHub organisation and site first. Nothing was started.", e.status, e.body)
        raise


def github_flow(store, flow):
    return store.get(f"/v1/connect/github/flows/{q(flow)}", cached=False)


def browser_back_words(store):
    """What to do when the browser can't open the lab's page after GitHub's Create or Install."""
    host = urllib.parse.urlsplit(store.url or "").netloc or "your store's address"
    return (f"If your browser can't open the lab's page after GitHub, change the address's host to {host} and "
            "load it again; the code in it is good for an hour.")


SIGN_IN_RENEWING = ("Your Bromigos sign-in didn't renew just now. Still waiting: GitHub's pages keep working. If "
                    "this lasts, run `bromigos login` in another terminal, and this goes on with it.")
LAB_QUIET = "The lab didn't answer just now ({why}). Still waiting."


def keep_asking(store, ask, deadline, tell, pause=5):
    """ask(store) through what a long wait meets, until `deadline`: the sign-in is read again before
    every ask, so an access token is renewed before it ends (they last minutes, a wait can last an
    hour), and a renewal made elsewhere (another program, `bromigos login`) counts at once. A sign-in
    that doesn't renew, or a lab that doesn't answer, is said once (`tell`) and asked again, never
    the end of the wait; only the deadline is. Other refusals end it as before."""
    said = set()
    while True:
        store._token = None                     # read again: renewed ahead of its end
        store.down = None                       # one answer missed isn't the lab gone
        try:
            return ask(store)
        except (SignedOut, Unreachable, Denied) as e:
            if isinstance(e, Denied) and not isinstance(e, SignedOut) and e.status != 401:
                raise
            kind = "lab" if isinstance(e, Unreachable) else "sign-in"
            if now() + pause >= deadline:
                raise
            if kind not in said:
                said.add(kind)
                tell(LAB_QUIET.format(why=clean(e.words, 120)) if kind == "lab" else SIGN_IN_RENEWING)
            sleep(pause)


def github_reads(store, company):
    """POST /v1/connect/github/reads {"company"}: what the App can read, by GitHub's own answer through
    the company's broker: {"listed": true, "repositories", "missing", "compared", "permissions"}, or
    {"listed": false, "why", "words"} until the lab has the App."""
    return store.send("POST", "/v1/connect/github/reads", {"company": company, "surface": "cli"})


def manifest_page(post_url, manifest):
    """This computer's page that posts the App's description to GitHub (a browser form post, as
    GitHub's manifest flow requires): it sends itself, and has a button for a browser that runs
    no script."""
    import html
    import urllib.parse as _up
    import bromigos_localpage
    action = html.escape(post_url, quote=True)
    value = html.escape(json.dumps(manifest, separators=(",", ":")), quote=True)
    target = _up.urlsplit(post_url)
    origin = f"{target.scheme}://{target.netloc}"
    form = (f"<form id=manifest method=post action=\"{action}\"><input type=hidden name=manifest value=\"{value}\">"
            "<p><button type=submit>Continue to GitHub</button></p></form>"
            "<script>document.getElementById('manifest').submit()</script>")
    # This page alone posts out, to GitHub, and runs its one inline line that sends the form.
    csp = ("default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
           f"base-uri 'none'; form-action {origin}")
    return bromigos_localpage.page("bromigos connect github", "Sending it to GitHub", label="Bromigos · connect github",
                                   words=["Sending the App's description to GitHub. On GitHub, press Create GitHub App."],
                                   form=form, csp=csp, face=False)


def serve_page(body):
    """Serve `body` once per request at a random path on 127.0.0.1 (a port the system picks), until
    the returned stop() is called: (address, stop)."""
    import http.server
    import secrets as _secrets
    import threading
    path = "/" + _secrets.token_urlsafe(16)

    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def do_GET(self):  # noqa: N802
            ok = self.path == path
            data = body if ok else b"not found"
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8" if ok else "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

    srv = http.server.HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def stop():
        srv.shutdown()
        srv.server_close()
    return f"http://127.0.0.1:{srv.server_address[1]}{path}", stop


def github_failed(doc):
    """Whether any entry in the lab's answer failed."""
    return any(isinstance(e, dict) and e.get("state") == "failed" for e in doc.get("entries") or [])


def render_github_entries(doc, company):
    """One line per entry the lab keeps (made, already there, would be made, failed), by what it is."""
    rows = [e for e in doc.get("entries") or [] if isinstance(e, dict)]
    out = []
    for e in rows:
        name = clean(e.get("name"), 40)
        mark, words = GITHUB_STATES.get(e.get("state"), ("·", clean(e.get("state"), 20) or "no answer"))
        what = GITHUB_ENTRIES.get(name, name)
        line = f"  {mark} {what:<28}  {words}"
        why = clean(e.get("why"), 300)
        out += wrap(why, " " * 32, first=f"{line}: ") if why else [line]
    return out


def permissions_line(permissions):
    """The App's permissions in words, and whether any can write."""
    pairs = [(clean(k, 40).replace("_", " "), clean(v, 10)) for k, v in sorted((permissions or {}).items())]
    if not pairs:
        return "GitHub didn't say the App's permissions."
    said = ", ".join(f"{k}: {v}" for k, v in pairs)
    if any(v != "read" for _k, v in pairs):
        return f"Its permissions: {said}. Not every one is read-only: it should be contents and metadata, read, and nothing else."
    return f"Its permissions: {said}. None of them can write."


def lab_pins_permissions_line(permissions):
    """The pin bot App's permissions in words: exactly contents and pull requests, write, and
    metadata, read; anything more is said, never passed over."""
    pairs = [(clean(k, 40), clean(v, 10)) for k, v in sorted((permissions or {}).items())]
    if not pairs:
        return "GitHub didn't say the App's permissions."
    said = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in pairs)
    if dict(pairs) != GITHUB_LAB_PINS_PERMISSIONS:
        return f"Its permissions: {said}. Not what it should hold: contents and pull requests, write, and metadata, read, nothing else."
    return (f"Its permissions: {said}. It pushes one branch and writes one pull request, on the one repository it is installed "
            "on, and never merges.")


def kind_permissions_line(spec, permissions):
    """A single-job App's permissions in words: exactly its kind's; anything more or less is said,
    never passed over."""
    pairs = [(clean(k, 40), clean(v, 10)) for k, v in sorted((permissions or {}).items())]
    if not pairs:
        return "GitHub didn't say the App's permissions."
    said = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in pairs)
    if dict(pairs) != spec.permissions:
        return f"Its permissions: {said}. Not what it should hold: {spec.holds}."
    return f"Its permissions: {said}. {spec.does}"


def schedule_permissions_line(permissions):
    """The scheduled jobs' App's permissions in words (`kind_permissions_line`)."""
    return kind_permissions_line(APP_KINDS["schedule"], permissions)


def events_permissions_line(permissions):
    """The events App's permissions in words: reads, plus the two it holds for the planner's
    heartbeat (GITHUB_EVENTS_WRITES); any other write is said, never passed over."""
    pairs = [(clean(k, 40), clean(v, 10)) for k, v in sorted((permissions or {}).items())]
    if not pairs:
        return "GitHub didn't say the App's permissions."
    said = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in pairs)
    other = [k.replace("_", " ") for k, v in pairs if v != "read" and GITHUB_EVENTS_WRITES.get(k) != v]
    if other:
        return (f"Its permissions: {said}. More than it should hold: {', '.join(other)}. It should be actions: write and "
                "variables: read, and every other one read.")
    return f"Its permissions: {said}. " + GITHUB_EVENTS_WHY


def render_github_check(doc, company):
    out = wrap(f"Checked {company}: nothing was written and nothing was started. This only checks whether the lab could keep "
               "each part of the App; it can't tell which are there already.", "")
    out += render_github_entries(doc, company)
    line = {"events": events_permissions_line, "lab-pins": lab_pins_permissions_line,
            **{k: (lambda p, spec=spec: kind_permissions_line(spec, p)) for k, spec in APP_KINDS.items()}}.get(doc.get("kind"), permissions_line)
    asks = line(doc.get("permissions")).replace("Its permissions:", "The App would ask for:")
    out += [""] + wrap(asks, "")
    words = clean(doc.get("words"), 400)
    if words:
        out += [""] + wrap(words, "")
    return "\n".join(out)


def render_github_reads(reads, company, org="", app=""):
    """The last lines: the repositories the App can read (GitHub's own answer), a warning by name for
    each of the company's repositories it can't, its permissions, and what works now."""
    names = [clean(n, 100) for n in reads.get("repositories") or [] if isinstance(n, str) and _REPO_NAME.fullmatch(n)]
    missing = [clean(n, 100) for n in reads.get("missing") or [] if isinstance(n, str) and _REPO_NAME.fullmatch(n)]
    who = app or "The App"
    where = f" of {org}" if org else ""
    if names:
        out = wrap(f"{who} can read {len(names)} repositor{'y' if len(names) == 1 else 'ies'}{where}: {', '.join(names)}.", "")
    else:
        out = wrap(f"{who} can read no repository{where} yet.", "")
    for name in missing:
        out += wrap(f"{company}'s ghosts work on {name}, and the App can't read it. Add it to the App's installation "
                    f"(the organisation's settings, GitHub Apps, Configure), then run this again to check.", "    ", first="  ⚠ ")
    tick = [clean(n, 100) for n in reads.get("to_tick") or [] if isinstance(n, str) and _REPO_NAME.fullmatch(n)]
    control = clean(reads.get("control"), 100) if isinstance(reads.get("control"), str) and _REPO_NAME.fullmatch(reads["control"]) else ""
    if reads.get("selection") == "all":
        out += wrap(f"The App is installed on ALL repositories of {org or 'the organisation'}: that covers every repository it will "
                    "ever have, including ones the company's ghosts don't work in. Fix it on GitHub: the organisation's settings, "
                    "GitHub Apps, the App, Configure, then Only select repositories"
                    + (f", and tick exactly: {', '.join(tick)}." if tick else "."), "    ", first="  ⚠ ")
    if control and reads.get("control_readable") and not reads.get("control_work"):
        out += wrap(f"The App can read {control}, the company's control repository, which isn't one its ghosts work in. Its "
                    "ghosts never get a token for it, but the App shouldn't hold it: Configure, Only select repositories, "
                    f"and untick {control}.", "    ", first="  ⚠ ")
    if not reads.get("compared"):
        out += wrap("The lab had no list of the company's repositories to compare with (its status feed), so nothing was "
                    "checked against it.", "    ", first="  · ")
    out += wrap(permissions_line(reads.get("permissions")), "")
    return out


def lab_unreachable(e):
    """The words for a lab whose receiver didn't answer, as `bromigos connect` says them: the reason,
    and how to fix a private-network name this computer can't look up."""
    words = connect_error(e)
    if "resolv" in str(e.words).lower() or "Name or service" in str(e.words):
        words += " " + PRIVATE_NAMES
    return words


# ------------------------------------------------------------------ notices to Slack or Discord
# A company's notice channels: an incoming webhook stored with `bromigos connect token --name
# notify_slack` (or notify_discord, or notify_slack_<name> …). The lab posts to it and nothing
# calls in. Three things go there: the company's must-see notices (money, stuck, alert; on once a
# channel is connected, an owner may turn one off), and each founder's own kinds, off unless they
# turn them on (`bromigos shift notify set COMPANY --outside …`). Two of the lab's routes say
# what will and won't go, and post one fixed test message (the engine's docs/sessions.md, "Out to
# Slack or Discord"). Every word about a channel comes from the lab's answer.

NOTIFY_CHANNEL = re.compile(r"notify_(slack|discord)(_[a-z0-9_]{1,40})?")
MUST_SEE = ("money", "stuck", "alert")
MUST_SEE_WORDS = {"money": "every model account of an engine resting, or a budget spent",
                  "stuck": "work that reached a person after the retries and the lead both failed",
                  "alert": "a connection its service refused, or one that expires soon"}
OUTSIDE_KINDS = ("reserved", "tags", "lead_decided", "digest")
TEST_WAIT_S = 90               # how long `--test` follows a message still on its way
TEST_EVERY_S = 3


def channel_provider(channel):
    """Slack or Discord, from a notice channel's connection name."""
    return "Discord" if str(channel or "").startswith("notify_discord") else "Slack"


# A webhook address by its shape, as the lab's sender takes it (the engine's broker/notify.py:
# https, the provider's host, a plain path): anything else it never posts to, so the command
# refuses it before it reaches the lab. Discord's also starts /api/webhooks/.
WEBHOOK_HOSTS = {"Slack": ("hooks.slack.com",), "Discord": ("discord.com", "discordapp.com")}
WEBHOOK_LOOKS = {"Slack": "https://hooks.slack.com/services/…", "Discord": "https://discord.com/api/webhooks/…"}
_WEBHOOK_URL = re.compile(r"https://[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?/[A-Za-z0-9._~/%-]{1,400}")


def is_webhook(channel, value):
    """Whether `value` has the shape of the webhook address `channel` (notify_slack…, notify_discord…) takes."""
    provider = channel_provider(channel)
    value = str(value or "").strip()
    if not _WEBHOOK_URL.fullmatch(value):
        return False
    parts = urllib.parse.urlsplit(value)
    if parts.hostname not in WEBHOOK_HOSTS[provider]:
        return False
    return provider != "Discord" or parts.path.startswith("/api/webhooks/")


def not_a_webhook(channel):
    """The refusal of a value that isn't a webhook address: what one looks like, never the value."""
    provider = channel_provider(channel)
    where = ("Slack: your app's Incoming Webhooks, Copy" if provider == "Slack"
             else "Discord: the channel's Integrations, Webhooks, Copy Webhook URL")
    return (f"that isn't a {provider} webhook address: one starts {WEBHOOK_LOOKS[provider]} ({where}). "
            "Nothing was stored.")


def test_why(why, provider, company, channel):
    """A failed or unsent test's reason in plain words."""
    why = clean(why, 40)
    if why == "http_404":
        return (f"{provider} answered that the webhook doesn't exist (404): it was deleted, or copied wrong. Make a new "
                f"one in {provider} and store it again with `bromigos connect token --company {company} --name {channel}`.")
    if why == "http_403":
        return (f"{provider} refused the webhook (403): it was turned off, or the app that made it was removed. Make a "
                f"new one and store it again with `bromigos connect token --company {company} --name {channel}`.")
    if why == "rate_limited":
        return f"{provider} is taking messages more slowly right now (rate limited). Try the test again in a minute."
    if why == "unreachable":
        return f"the lab couldn't reach {provider} from its network. Try again; `bromigos lab doctor` checks the lab."
    if why == "not_a_webhook":
        return (f"what is stored is not a webhook address: a {provider} one starts {WEBHOOK_LOOKS[provider]}. Store the "
                f"channel's webhook again with `bromigos connect token --company {company} --name {channel}`.")
    if why == "no_webhook_stored":
        # The lab's sender says the same (`no_address`) for no value and for a value that isn't a
        # webhook address, so both are said.
        return (f"the lab holds no webhook address it can use for {channel}: none is stored, or what is stored is not "
                f"a webhook address (a {provider} one starts {WEBHOOK_LOOKS[provider]}). Store it with "
                f"`bromigos connect token --company {company} --name {channel}`.")
    if why == "not_yet_in_broker":
        return "the lab hasn't picked up the address yet; it takes about seven minutes after storing. Try the test again then."
    if why == "not_configured":
        return f"the lab's settings don't send {company}'s notices to {channel} yet: the lab's operator adds it."
    if why == "broker_not_taking":
        return "the part of the lab that sends notices isn't taking messages right now. `bromigos lab doctor` checks why."
    if re.fullmatch(r"http_[0-9]{3}", why):
        return f"{provider} answered with an error ({why[5:]}). Try again in a few minutes."
    return f"the lab says: {why}." if why else "the lab gave no reason."


def _notify_refusal(e, company, channel, what):
    """The receiver's refusal of a notice route in plain words, as the same kind of Problem."""
    words = connect_error(e)
    if e.status == 403:
        if e.reason == "scope_missing":
            return Denied(words, e.status, e.body)
        return Denied(f"only an owner (a founder) of {company} can {what}.", e.status, e.body)
    if e.status == 404:
        if e.reason == "unknown_company":
            return NotFound(f"your lab doesn't know {company} as one of your companies. `bromigos connect` lists yours.",
                            e.status, e.body)
        if e.reason == "unknown_connection":
            return NotFound(f"the lab's settings name no notice channel {channel} for {company}." +
                            (f" The lab says: {words}" if words and words != "not found" else ""), e.status, e.body)
        if e.reason == "unknown_test":
            return NotFound("the lab no longer knows that test message. Run the test again.", e.status, e.body)
        return NotFound(f"your lab can't {what} yet (it is older than this bromigos).", e.status, e.body)
    if e.status == 502 and e.reason == "store_too_old":
        return Unreachable(f"your lab's session store is older than this command, so it can't {what} yet. "
                           "Update the lab, then try again.", e.status, e.body)
    if e.status == 400:
        return Bad(words, e.status, e.body)
    return e


def notify_test(store, company, channel, wait=TEST_WAIT_S, every=TEST_EVERY_S):
    """POST /v1/connect/notify/test {"company", "channel"}, then its `poll` while the message is on
    its way, for at most `wait` seconds: the last answer {state, took, why, channel_state, words …}."""
    try:
        doc = store.send("POST", "/v1/connect/notify/test", {"company": company, "channel": channel, "surface": "cli"})
        deadline = now() + wait
        while doc.get("state") not in ("sent", "failed") and isinstance(doc.get("poll"), dict) and now() < deadline:
            sleep(every)
            poll = doc["poll"]
            path = poll.get("path") if isinstance(poll.get("path"), str) else ""
            if not path.startswith("/v1/connect/notify/test"):
                break
            body = poll.get("body") if isinstance(poll.get("body"), dict) else {"company": company, "test_id": doc.get("test_id")}
            doc = store.send("POST", path, body)
        return doc
    except Problem as e:
        if e.status:
            raise _notify_refusal(e, company, channel, "send a test message") from None
        raise


def render_test(doc, company, channel):
    """(words, exit code) for a test message's answer."""
    provider = channel_provider(channel)
    state = doc.get("state")
    if state == "sent" and doc.get("took") is not False:
        return (f"{provider} took the test message for {company} ({channel}): look for it in the channel."), OK
    if state == "failed" or doc.get("took") is False:
        return f"{provider} did not take the test message for {company} ({channel}): " + test_why(
            doc.get("why"), provider, company, channel), DENIED
    return (f"The test message for {company} is still on its way ({clean(state, 20) or 'no state'}) after "
            f"{TEST_WAIT_S} seconds: nothing has said whether {provider} took it. Run the test again in a few minutes; "
            "`bromigos lab doctor` checks the lab."), 5


def notify_outside(store, company):
    """GET /v1/t/{company}/notify/outside: what will and won't go to the company's channels, for you."""
    try:
        return store.get(f"/v1/t/{urllib.parse.quote(company, safe='')}/notify/outside", cached=False)
    except Problem as e:
        if e.status == 403:
            raise Denied(f"a viewer of {company} can't see what goes to its Slack or Discord.", e.status, e.body)
        if e.status == 404:
            raise NotFound(f"your lab can't say yet what goes to {company}'s Slack or Discord (it is older than this "
                           "bromigos).", e.status, e.body)
        raise


def set_must_see(store, company, kind, on):
    """POST /v1/t/{company}/notify/company {"kind", "on"}: an owner turns a must-see kind on or off."""
    try:
        return store.send("POST", f"/v1/t/{urllib.parse.quote(company, safe='')}/notify/company",
                          {"kind": kind, "on": bool(on), "surface": "cli"})
    except Problem as e:
        if e.status:
            raise _notify_refusal(e, company, "", "turn the company's must-see notices on or off") from None
        raise


def _at(t):
    """A time on this computer's clock with its zone's short name: 2026-11-28 03:00 PST."""
    zone = time.strftime("%Z", time.localtime(t))
    return clock(t) + (f" {zone}" if zone else "")


def _who_when(changed_by, changed_at):
    who = changed_by.get("name") if isinstance(changed_by, dict) else None
    # a store that sends no name (only the person's id) says "an owner": only an owner switches one
    who = clean(who, 60) or ("an owner" if isinstance(changed_by, dict) else "")
    at = moment(changed_at)
    return (f" by {who}" if who else "") + (f" on {_at(at)}" if at else "")


# What never goes to Slack or Discord, whatever is turned on: the store's payload rule (the
# engine's docs/sessions.md, "What a message holds"). Fixed words, never the lab's.
NEVER_SENT = "a call's words, customer details, secrets, or anyone's free text"


def render_outside(doc, company):
    """What will and will not go to a company's Slack or Discord, each said once: the channels,
    then the kinds that will be sent, then what will not (a must-see kind turned off, by whom and
    when; your own kinds that are off; what never goes). Built from the answer's fields; its
    `says` repeats them in sentences, so it isn't printed. Names, never an account id."""
    out = [f"What will and will not be sent to {company}'s Slack or Discord:"]
    channels = [c for c in doc.get("channels") or [] if isinstance(c, dict)]
    if not channels:
        out.append("  ○ No notice channel is connected: nothing goes out.")
    for c in channels:
        name = clean(c.get("connection"), 60)
        provider = clean(c.get("provider"), 20).capitalize() or channel_provider(name)
        whose = "the company's channel" if c.get("company") is not False else "your own"
        if not c.get("connected"):
            mark, state = "○", "not connected: nothing goes there"
        elif c.get("delivering") is False:
            n = c.get("failures") if isinstance(c.get("failures"), int) else 0
            mark, state = "✕", "not delivering" + (f": the last {n} messages failed" if n else "") + (
                f" ({clean(c.get('why'), 40)})" if c.get("why") else "")
        elif c.get("delivering"):
            ok = moment(c.get("last_ok"))
            mark, state = "●", "connected, delivering" + (f" (last delivered {_at(ok)})" if ok else "")
        else:
            mark, state = "◐", "connected; nothing sent yet, so not known to deliver"
        out += wrap(state, "      ", first=f"  {mark} {provider} ({name}, {whose}): ")
    if channels and doc.get("channels_heard") is False:
        out += wrap("The lab's sender hasn't reported on these channels yet.", "    ", first="    ")
    silent = "on, but nothing goes out: no channel delivers"
    will, wont = [], []
    kinds = {k.get("kind"): k for k in doc.get("company_kinds") or [] if isinstance(k, dict)}
    for kind in MUST_SEE:
        k = kinds.get(kind)
        ww = _who_when(k.get("changed_by"), k.get("changed_at")) if k and k.get("changed_by") else ""
        if k is None:
            wont.append(("·", f"{kind} (must-see): the lab didn't say whether it's on"))
        elif not k.get("on"):
            wont.append(("○", f"{kind} (must-see), turned off{ww}: {MUST_SEE_WORDS[kind]}"))
        elif k.get("will_send") is False:
            wont.append(("○", f"{kind} (must-see), {silent}"))
        else:
            will.append(("●", f"{kind} (must-see, for every founder{', turned back on' + ww if ww else ''}): "
                              f"{MUST_SEE_WORDS[kind]}"))
    mine = doc.get("mine") if isinstance(doc.get("mine"), dict) else {}
    mine_on = [k for k in OUTSIDE_KINDS if k in (mine.get("what") or [])]
    mine_off = [k for k in OUTSIDE_KINDS if k not in mine_on]
    if mine_on:
        line = f"your own: {', '.join(mine_on)} ({clean(mine.get('cadence'), 10) or 'now'})"
        if mine.get("will_send") is False:
            wont.append(("○", f"{line}: {silent}"))
        else:
            will.append(("●", line))
    if mine_off and mine_on:
        wont.append(("○", f"your own, off: {', '.join(mine_off)}"))
    elif mine_off:
        wont.append(("○", f"your own, all off: {', '.join(mine_off)}. Turn them on with `bromigos shift notify set "
                          f"{company} --outside reserved,lead_decided` (or all)"))
    wont.append(("✕", f"never, whatever is on: {NEVER_SENT}"))
    out.append("  Will be sent:" if will else "  Will be sent: nothing.")
    for mark, line in will:
        out += wrap(line, "        ", first=f"    {mark} ")
    out.append("  Will not be sent:")
    for mark, line in wont:
        out += wrap(line, "        ", first=f"    {mark} ")
    return "\n".join(out)
