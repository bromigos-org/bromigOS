"""bromigos_seat: a service seat's own sign-in, for `bromigos mcp` (docs/coordinator-mcp.md).

A seat is a service identity of the platform, never a person: its definition is in the platform
repository (identity/kratos/service-identities/<name>.json), and `bromigos lab identity add <name>
--apply` makes it (its password in Vault, the identity, and the Vault policy that lets its reader
read that password). VECTOR's seat is `vector`: VECTOR's own account, the one agent above the
companies (owner's decision 2026-12-12). It was the coordinator's seat, renamed in place, so the
name `coordinator` still means it (ALIASES) while the move lasts. A seat never uses the owner's
`bromigos login`, a personal access token or a root token, and nothing here falls back to one.

    S.Seat(name).token()        a valid access token for the seat, signing in when it has none
    S.Seat(name).refresh(used)  a new one after the store refused `used`
    S.Seat(name).who()          {"seat", "identifier", "password_from"}: no secret

Where each part comes from:

  the definition   $BROMIGOS_PLATFORM_REPO/identity/kratos/service-identities/<name>.json (or
                   repos.platform in the private overlay): its traits.email is the sign-in
                   identifier, its password_in_vault ("<path> <field>") where the password is.
  the password     read with the `vault` CLI, as this process's Vault token allows (for the
                   vector: the builders' narrow token, through VAULT_CONFIG_PATH's token
                   helper), into memory for one sign-in, never printed, logged or written.
  the sign-in      the BRODEC phone's authorization-code flow with PKCE, through the account
                   site's own password login, as the lab's own checks sign in; scopes openid,
                   offline_access, lab:read, ghosts:answer and ghosts:send.
  the token        kept in this process's memory; refreshed with its refresh token; when that
                   fails, signed in again.

In the lab (a pod has no checkout of the platform and no `vault` command): BROMIGOS_SEAT_IDENTIFIER
(the seat's sign-in identifier) and BROMIGOS_SEAT_PASSWORD_FILE (a file holding its password, mounted
from the seat's Vault entry by the chart's ExternalSecret) say both instead. The file is read for each
sign-in, never printed, logged or kept; until it exists the seat says so and signs in to nothing.

BROMIGOS_SEAT_TOKEN, when set, is a token used alone (a test's stand-in, or one made elsewhere):
never refreshed, and nothing is read from Vault.

The sign-in system's addresses: BROMIGOS_AUTH_URL and BROMIGOS_ACCOUNT_URL, else the public
Bromigos ones (as `bromigos login`).
"""
from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

AUTH = "https://auth.bromigos.org"
ACCOUNT = "https://account.bromigos.org"
CLIENT = "brodec-mobile"
REDIRECT = "org.bromigos.brodec:/oauth2redirect"
SCOPES = "openid offline_access lab:read ghosts:answer ghosts:send"
DEFINITIONS = os.path.join("identity", "kratos", "service-identities")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
VAULT_REF = re.compile(r"([A-Za-z0-9/_-]{1,200}) ([A-Za-z0-9_-]{1,64})")
MAX_HOPS = 20
TIMEOUT_S = 30
EARLY_S = 60          # a token this close to its end is refreshed first
DEFAULT = "vector"
# Earlier names of a seat, during a move: the coordinator's seat is VECTOR's now (2026-12-12).
ALIASES = {"coordinator": "vector"}


def seat_name(name) -> str:
    """The seat's name today: an earlier one (`coordinator`) is the seat it became."""
    return ALIASES.get(name, name)


class SeatError(Exception):
    """Why the seat could not sign in, in words. Never carries a password or a token."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _overlay(key):
    try:
        import bromigos_private
    except ImportError:
        return ""
    return str(bromigos_private.get(key, "") or "")


def platform_repo(environ=os.environ) -> str:
    return environ.get("BROMIGOS_PLATFORM_REPO", "") or _overlay("repos.platform")


def definition(name, platform) -> dict:
    """{identifier, path, field} from the seat's definition in the platform repository."""
    if not NAME.fullmatch(name or ""):
        raise SeatError(f"{name!r} isn't a seat's name (lower case, digits and dashes)")
    if not platform:
        raise SeatError("where is your checkout of the platform repository? Set BROMIGOS_PLATFORM_REPO "
                        "(or repos.platform in your private overlay)")
    path = os.path.join(platform, DEFINITIONS, f"{name}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise SeatError(f"the platform has no service identity {name} ({os.path.join(DEFINITIONS, name + '.json')} "
                        "isn't in your checkout: pull it, or its definition is a pull request to the platform first)") from None
    except (OSError, ValueError) as error:
        raise SeatError(f"the definition of {name} could not be read ({type(error).__name__})") from None
    email = ((data.get("traits") or {}) if isinstance(data, dict) else {}).get("email")
    ref = VAULT_REF.fullmatch(str(data.get("password_in_vault") or "")) if isinstance(data, dict) else None
    if data.get("key") != name or not isinstance(email, str) or "@" not in email or not ref:
        raise SeatError(f"the definition of {name} doesn't say its sign-in and where its password is")
    return {"identifier": email, "path": ref.group(1), "field": ref.group(2)}


def vault_password(path, field, run=subprocess.run, environ=os.environ) -> str:
    """The password, read with the `vault` CLI as this process's Vault token allows."""
    if not shutil.which("vault", path=environ.get("PATH")):
        raise SeatError("the `vault` command isn't installed here, so the seat's password can't be read")
    env = dict(environ)
    if not env.get("VAULT_ADDR"):
        addr = _overlay("endpoints.vault")
        if addr:
            env["VAULT_ADDR"] = addr
    try:
        out = run(["vault", "kv", "get", "-mount=secret", f"-field={field}", path], capture_output=True, text=True, env=env,
                  timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SeatError(f"Vault didn't answer ({type(error).__name__})") from None
    if out.returncode or not out.stdout.strip():
        raise SeatError("Vault gave no password for the seat: it has none yet (the owner's `bromigos lab identity add` "
                        "makes it), or this Vault token may not read it")
    return out.stdout.strip()


def file_password(path, name) -> str:
    """The password from the file the lab mounts (the seat's Vault entry, through an ExternalSecret)."""
    try:
        with open(path, encoding="utf-8") as handle:
            secret = handle.read(4096).strip()
    except FileNotFoundError:
        raise SeatError(f"the seat {name} has no password here yet (its Vault entry isn't written, or the lab hasn't "
                        "synced it): its reads answer nothing until it has") from None
    except OSError as error:
        raise SeatError(f"the seat's password file could not be read ({type(error).__name__})") from None
    if not secret:
        raise SeatError(f"the seat {name}'s password file is empty")
    return secret


def _pkce():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _words(body: bytes) -> str:
    text = re.sub(r"<[^>]+>", " ", (body or b"").decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", text).strip()[:160]


class _Browser:
    """Just enough of a browser: a cookie jar, every redirect stepped by hand."""

    def __init__(self, account):
        self.account = account
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), _NoRedirect())

    def request(self, url, data=None, accept="text/html"):
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, headers={"Accept": accept, "User-Agent": "bromigos-seat/1"})
        if body is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
            req.add_header("Origin", self.account)
        try:
            with self.opener.open(req, timeout=TIMEOUT_S) as r:
                return r.status, dict(r.headers), r.read(1 << 20)
        except urllib.error.HTTPError as e:      # 3xx (no redirect handler) and errors
            try:
                return e.code, dict(e.headers), e.read(1 << 20)
            finally:
                e.close()
        except (urllib.error.URLError, OSError) as e:
            raise SeatError(f"{urllib.parse.urlsplit(url).netloc} didn't answer ({getattr(e, 'reason', e)})") from None

    def follow(self, url, stop):
        for _ in range(MAX_HOPS):
            if stop(url):
                return url
            status, headers, body = self.request(url)
            location = headers.get("Location") or headers.get("location")
            if status in (301, 302, 303, 307, 308) and location:
                url = urllib.parse.urljoin(url, location)
                continue
            raise SeatError(f"{urllib.parse.urlsplit(url).path} answered {status} where a redirect was expected: {_words(body)}")
        raise SeatError("too many redirects")


def sign_in(identifier, password, auth=AUTH, account=ACCOUNT) -> dict:
    """The seat's tokens: {access_token, refresh_token, expires_in, ...}."""
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(16)
    start = f"{auth}/oauth2/auth?" + urllib.parse.urlencode({
        "client_id": CLIENT, "response_type": "code", "redirect_uri": REDIRECT, "scope": SCOPES, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "login"})
    b = _Browser(account)
    page = b.follow(start, lambda u: urllib.parse.urlsplit(u).path == "/login" and "flow=" in u)
    flow = urllib.parse.parse_qs(urllib.parse.urlsplit(page).query)["flow"][0]
    status, _, raw = b.request(f"{account}/self-service/login/flows?id={urllib.parse.quote(flow)}", accept="application/json")
    if status != 200:
        raise SeatError(f"the login flow answered {status}")
    try:
        ui = json.loads(raw)["ui"]
        csrf = next((n["attributes"]["value"] for n in ui["nodes"] if n["attributes"].get("name") == "csrf_token"), "")
    except (ValueError, KeyError, TypeError):
        raise SeatError("the login flow isn't one this sign-in knows") from None
    status, headers, body = b.request(ui["action"], {"method": "password", "identifier": identifier, "password": password,
                                                     "csrf_token": csrf})
    location = headers.get("Location") or headers.get("location")
    if status not in (302, 303) or not location:
        raise SeatError(f"the password was not taken ({status}): {_words(body)}")
    if urllib.parse.urlsplit(urllib.parse.urljoin(ui["action"], location)).path == "/login":
        raise SeatError("the password was not taken: the account site sent the sign-in back to its form")
    done = b.follow(urllib.parse.urljoin(ui["action"], location), lambda u: u.startswith(REDIRECT))
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(done).query)
    if query.get("state", [""])[0] != state:
        raise SeatError("the redirect's state is not this sign-in's")
    if "error" in query:
        raise SeatError(f"refused: {query['error'][0][:80]}")
    status, _, raw = b.request(f"{auth}/oauth2/token", {"grant_type": "authorization_code", "code": query["code"][0],
                                                        "redirect_uri": REDIRECT, "client_id": CLIENT, "code_verifier": verifier},
                               accept="application/json")
    if status != 200:
        raise SeatError(f"the token endpoint answered {status}")
    return json.loads(raw)


def refresh_tokens(refresh_token, auth=AUTH) -> dict | None:
    b = _Browser(auth)
    status, _, raw = b.request(f"{auth}/oauth2/token", {"grant_type": "refresh_token", "refresh_token": refresh_token,
                                                        "client_id": CLIENT}, accept="application/json")
    if status != 200:
        return None
    try:
        out = json.loads(raw)
    except ValueError:
        return None
    return out if isinstance(out, dict) and out.get("access_token") else None


class Seat:
    """One seat's sign-in, in this process's memory."""

    def __init__(self, name=DEFAULT, environ=os.environ, password=None, run=subprocess.run, clock=time.time):
        self.name = seat_name(name)
        self.environ = environ
        self.auth = (environ.get("BROMIGOS_AUTH_URL") or AUTH).rstrip("/")
        self.account = (environ.get("BROMIGOS_ACCOUNT_URL") or ACCOUNT).rstrip("/")
        self._password = password          # a callable (tests); else Vault
        self._run = run
        self._clock = clock
        self._tokens = None
        self._until = 0.0
        self.fixed = environ.get("BROMIGOS_SEAT_TOKEN", "").strip() or None

    def _definition(self):
        identifier = self.environ.get("BROMIGOS_SEAT_IDENTIFIER", "").strip()
        password_file = self.environ.get("BROMIGOS_SEAT_PASSWORD_FILE", "").strip()
        if identifier or password_file:
            # In the lab: both are given, or the seat says which is missing.
            if not (identifier and "@" in identifier and password_file):
                raise SeatError("in the lab both BROMIGOS_SEAT_IDENTIFIER (an address) and BROMIGOS_SEAT_PASSWORD_FILE are set, "
                                "or neither")
            return {"identifier": identifier, "file": password_file}
        return definition(self.name, platform_repo(self.environ))

    def who(self) -> dict:
        if self.fixed:
            return {"seat": self.name, "identifier": None, "password_from": None, "token": "BROMIGOS_SEAT_TOKEN"}
        d = self._definition()
        return {"seat": self.name, "identifier": d["identifier"], "password_from": "file" if d.get("file") else "vault",
                "token": "signed in by this process"}

    def _keep(self, tokens):
        self._tokens = tokens
        life = tokens.get("expires_in") if isinstance(tokens.get("expires_in"), (int, float)) else 3600
        self._until = self._clock() + max(0, life - EARLY_S)
        return tokens["access_token"]

    def _sign_in(self):
        d = self._definition()
        if self._password:
            secret = self._password()
        elif d.get("file"):
            secret = file_password(d["file"], self.name)
        else:
            secret = vault_password(d["path"], d["field"], self._run, self.environ)
        try:
            return self._keep(sign_in(d["identifier"], secret, self.auth, self.account))
        finally:
            secret = None   # noqa: F841  (the only reference this function held)

    def token(self):
        if self.fixed:
            return self.fixed
        if self._tokens and self._clock() < self._until:
            return self._tokens["access_token"]
        if self._tokens and self._tokens.get("refresh_token"):
            fresh = refresh_tokens(self._tokens["refresh_token"], self.auth)
            if fresh:
                return self._keep(fresh)
        return self._sign_in()

    def refresh(self, used=None):
        """A new token after the store refused one: refreshed, else signed in again. None for a
        fixed token (it's used alone)."""
        if self.fixed:
            return None
        self._until = 0.0
        try:
            return self.token()
        except SeatError:
            return None
