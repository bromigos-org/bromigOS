"""bromigos_delegate: a person's delegation of their Bromigos account to their own VECTOR.

Everyone has their own VECTOR: an agent that acts as that person, with exactly that person's
membership and role in each company they belong to (orchestrator design 2026-12-12, P1-1;
platform identity docs/cli-contract.md section 14). VECTOR has no seat and no member row of its
own: the person grants it their account once, with `bromigos vector connect`.

    connect(...)            the grant: VECTOR's key, the consent page, the code traded for tokens,
                            and the refresh token and the key written to the person's own Vault
                            entry with the person's own Vault token
    Delegation(entry)       VECTOR using it: an access token (refreshed, the rotated refresh token
                            written back), and the headers of one call (`DPoP <token>` + a proof)
    disconnect(...)         the grant revoked at the authorization server, the Vault entry deleted

What is where:

  the key          EC P-256, made here, never leaves the person's Vault entry and VECTOR's
                   process. Its RFC 7638 thumbprint goes into the authorization request as
                   `dpop_jkt`, and the account system's consent puts it into every access token of
                   the grant (`cnf.jkt`), refreshes included. The session store takes such a token
                   only with a DPoP proof (RFC 9449) signed by this key, so a token that leaks, the
                   refresh token included, is useless without it.
  the Vault entry  secret/personal/<account id>/vector (KV v2, mount `secret`): refresh_token,
                   dpop_key (the private JWK), jkt, sub, scope, client, auth, connected_at.
                   Written by the person's own command, read and updated (each rotated refresh
                   token) by VECTOR's service in their personal space, under the owner's Vault
                   policy. Never printed, logged or put in argv: the CLI gets it on stdin.
  a Mac            has no Vault: there the same entry is one item of the login keychain (Keychain
                   below), a grant of that computer's own with a key of its own, so ending it there
                   (`bromigos-mcp disconnect`) ends only that computer's.
  this computer    ~/.config/bromigos/vector.json: who connected, where the entry is, the key's
                   thumbprint, the scopes and when; no secret.

Nothing here reads the person's `bromigos login`, a personal access token, a root token or a
seat's password, and nothing falls back to one.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

AUTH = "https://auth.bromigos.org"
CLIENT = "vector"
CALLBACK_PATH = "/vector/callback"
SCOPES = ("openid", "offline_access", "lab:read", "ghosts:answer", "ghosts:send")
REQUIRED = ("openid", "offline_access", "lab:read")
VAULT_MOUNT = "secret"
TIMEOUT_S = 30
CONNECT_WAIT_S = 600
EARLY_S = 60
SUB_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
JKT_RE = re.compile(r"[A-Za-z0-9_-]{43}")
# How a person connects and disconnects here, for the words of a refusal (bin/bromigos-mcp sets its own
# where there is no `bromigos` command: the standalone build on a Mac).
CONNECT = "bromigos vector connect"
DISCONNECT = "bromigos vector disconnect"
FIELDS = ("refresh_token", "dpop_key", "jkt", "sub", "scope", "client", "auth", "connected_at")


class DelegateError(Exception):
    """Why the delegation didn't work, in words. Never carries a token or a key."""


class Revoked(DelegateError):
    """The grant is gone: disconnected, revoked in Settings, or the account signed out everywhere."""


class Declined(DelegateError):
    """The person chose not to allow it."""


class NoAnswer(DelegateError):
    """Nobody answered the consent page in time."""


class Unreachable(DelegateError):
    """The account system didn't answer: nothing is known about the grant, so nothing is changed."""


def vault_path(sub) -> str:
    """The person's own entry: personal/<account id>/vector (mount `secret`)."""
    if not SUB_RE.fullmatch(sub or ""):
        raise DelegateError("that isn't an account id")
    return f"personal/{sub}/vector"


# ------------------------------------------------------------------ the key (ES256)

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _ec():
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    except ImportError:
        raise DelegateError("VECTOR's key needs python-cryptography: sudo pacman -S python-cryptography") from None
    return ec, hashes, decode_dss_signature


def new_key() -> dict:
    """A new private JWK (EC P-256): kty, crv, x, y, d."""
    ec, _, _ = _ec()
    key = ec.generate_private_key(ec.SECP256R1())
    n = key.private_numbers()
    return {"kty": "EC", "crv": "P-256", "x": _b64(n.public_numbers.x.to_bytes(32, "big")),
            "y": _b64(n.public_numbers.y.to_bytes(32, "big")), "d": _b64(n.private_value.to_bytes(32, "big"))}


def public_jwk(jwk: dict) -> dict:
    return {"kty": "EC", "crv": "P-256", "x": jwk["x"], "y": jwk["y"]}


def thumbprint(jwk: dict) -> str:
    """RFC 7638: SHA-256 of the required members in lexicographic order, no spaces."""
    canon = json.dumps({"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"], "y": jwk["y"]}, separators=(",", ":"), sort_keys=True)
    return _b64(hashlib.sha256(canon.encode("ascii")).digest())


def _sign(jwk: dict, signing_input: bytes) -> bytes:
    ec, hashes, decode_dss_signature = _ec()
    private = ec.derive_private_key(int.from_bytes(_unb64(jwk["d"]), "big"), ec.SECP256R1())
    r, s = decode_dss_signature(private.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def htu(url: str) -> str:
    """The proof's `htu`: the request's URL without its query and fragment (RFC 9449 §4.2)."""
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def proof(jwk: dict, method: str, url: str, access_token: str | None = None, now: float | None = None) -> str:
    """A DPoP proof JWT for one request, signed with VECTOR's key."""
    header = {"typ": "dpop+jwt", "alg": "ES256", "jwk": public_jwk(jwk)}
    claims = {"jti": _b64(secrets.token_bytes(18)), "htm": method.upper(), "htu": htu(url), "iat": int(now if now is not None else time.time())}
    if access_token is not None:
        claims["ath"] = _b64(hashlib.sha256(access_token.encode("ascii")).digest())
    signing_input = (_b64(json.dumps(header, separators=(",", ":")).encode()) + "." +
                     _b64(json.dumps(claims, separators=(",", ":")).encode())).encode("ascii")
    return signing_input.decode("ascii") + "." + _b64(_sign(jwk, signing_input))


def claims_of(token: str) -> dict:
    """An access token's claims, unverified: only to check what the account system just gave us
    over TLS (the store verifies every token itself)."""
    try:
        out = json.loads(_unb64(token.split(".")[1]))
    except (IndexError, ValueError):
        return {}
    return out if isinstance(out, dict) else {}


# ------------------------------------------------------------------ the authorization server

def _post_form(url: str, form: dict) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
                                          "User-Agent": "bromigos-vector/1"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            raw, status = r.read(1 << 20), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(1 << 16), e.code
        e.close()
    except (urllib.error.URLError, OSError) as e:
        raise Unreachable(f"{urllib.parse.urlsplit(url).netloc} didn't answer ({getattr(e, 'reason', e)})") from None
    try:
        body = json.loads(raw) if raw.strip() else {}
    except ValueError:
        body = {}
    return status, body if isinstance(body, dict) else {}


def reachable(auth: str) -> None:
    """Unreachable when the account system doesn't answer: asked before a person is sent to its page."""
    req = urllib.request.Request(f"{auth}/.well-known/openid-configuration", headers={"User-Agent": "bromigos-vector/1"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S):
            return
    except (urllib.error.URLError, OSError) as e:
        raise Unreachable(f"{urllib.parse.urlsplit(auth).netloc} didn't answer ({getattr(e, 'reason', None) or e})") from None


def refresh(auth: str, refresh_token: str) -> dict:
    """New tokens for the refresh token; Revoked when the grant is gone."""
    status, body = _post_form(f"{auth}/oauth2/token", {"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": CLIENT})
    if status == 200 and body.get("access_token"):
        return body
    if status in (400, 401) and body.get("error") in ("invalid_grant", "invalid_token", "unauthorized_client", "invalid_client"):
        raise Revoked("the delegation was ended (disconnected, revoked in Settings → Devices, or signed out everywhere): "
                      f"`{CONNECT}` grants it again")
    if status >= 500:
        raise Unreachable(f"the account system answered {status}")
    raise DelegateError(f"the token endpoint answered {status}")


def revoke(auth: str, refresh_token: str) -> None:
    """RFC 7009: revoking the refresh token ends the grant's tokens (Hydra revokes by request)."""
    status, _ = _post_form(f"{auth}/oauth2/revoke", {"token": refresh_token, "token_type_hint": "refresh_token", "client_id": CLIENT})
    if status != 200:
        raise DelegateError(f"the authorization server didn't revoke it ({status})")


# ------------------------------------------------------------------ Vault

class CliVault:
    """The person's own Vault entry through the `vault` command, with the Vault token they have.
    The secret goes in on stdin and comes out of the command's JSON: never argv, never printed."""

    def __init__(self, path: str, run=subprocess.run, environ=os.environ):
        self.path, self._run, self._env = path, run, dict(environ)

    def _vault(self, args, stdin=None):
        if not shutil.which("vault", path=self._env.get("PATH")):
            raise DelegateError("the `vault` command isn't installed here: the delegation is kept in your Vault")
        try:
            return self._run(["vault", *args], input=stdin, capture_output=True, text=True, env=self._env, timeout=TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise DelegateError(f"Vault didn't answer ({type(e).__name__})") from None

    def read(self) -> tuple[dict | None, int]:
        out = self._vault(["kv", "get", f"-mount={VAULT_MOUNT}", "-format=json", self.path])
        if out.returncode:
            if "No value found" in (out.stderr or "") or "not found" in (out.stderr or "").lower():
                return None, 0
            raise DelegateError("Vault refused to read your delegation's entry: is VAULT_ADDR set, and are you signed in to Vault?")
        try:
            data = json.loads(out.stdout)["data"]
            return data.get("data") or None, int((data.get("metadata") or {}).get("version") or 0)
        except (ValueError, KeyError, TypeError):
            raise DelegateError("Vault's answer wasn't the entry it should be") from None

    def write(self, entry: dict, cas: int | None = None) -> bool:
        args = ["kv", "put", f"-mount={VAULT_MOUNT}"] + ([f"-cas={cas}"] if cas is not None else []) + [self.path, "-"]
        out = self._vault(args, stdin=json.dumps(entry))
        if out.returncode and cas is not None and "check-and-set" in (out.stderr or ""):
            return False
        if out.returncode:
            raise DelegateError("Vault refused to write your delegation's entry (your Vault token may not write "
                                f"{VAULT_MOUNT}/{self.path})")
        return True

    def delete(self) -> None:
        out = self._vault(["kv", "metadata", "delete", f"-mount={VAULT_MOUNT}", self.path])
        if out.returncode:
            raise DelegateError(f"Vault refused to delete {VAULT_MOUNT}/{self.path}")


class HttpVault:
    """VECTOR's service in the person's space: Vault's HTTP API, signed in with its pod's own
    Kubernetes role (the owner's policy lets it read and update exactly this one entry)."""

    SA_TOKEN = "/var/run/secrets/kubernetes.io/serviceaccount/token"

    def __init__(self, path: str, addr: str, role: str, jwt_file: str = SA_TOKEN, opener=None):
        self.path, self.addr, self.role, self.jwt_file = path, addr.rstrip("/"), role, jwt_file
        self._open = opener or urllib.request.urlopen
        self._token = None

    def _call(self, method, url, body=None, token=None):
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Content-Type": "application/json", **({"X-Vault-Token": token} if token else {})})
        try:
            with self._open(req, timeout=TIMEOUT_S) as r:
                raw = r.read(1 << 20)
                return r.status, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as e:
            e.close()
            return e.code, {}
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise DelegateError(f"Vault didn't answer ({type(e).__name__})") from None

    def _login(self):
        if self._token is None:
            try:
                with open(self.jwt_file, encoding="ascii") as handle:
                    jwt = handle.read().strip()
            except OSError:
                raise DelegateError("this pod has no service-account token to sign in to Vault with") from None
            status, body = self._call("POST", f"{self.addr}/v1/auth/kubernetes/login", {"role": self.role, "jwt": jwt})
            token = ((body or {}).get("auth") or {}).get("client_token")
            if status != 200 or not token:
                raise DelegateError(f"Vault refused the role {self.role} ({status}): the owner's Vault play adds it")
            self._token = token
        return self._token

    def read(self) -> tuple[dict | None, int]:
        status, body = self._call("GET", f"{self.addr}/v1/{VAULT_MOUNT}/data/{self.path}", token=self._login())
        if status == 404:
            return None, 0
        if status == 403:
            self._token = None
            raise DelegateError(f"Vault refused to read {VAULT_MOUNT}/{self.path} for {self.role}")
        if status != 200:
            raise DelegateError(f"Vault answered {status}")
        data = body.get("data") or {}
        return data.get("data") or None, int((data.get("metadata") or {}).get("version") or 0)

    def write(self, entry: dict, cas: int | None = None) -> bool:
        body = {"data": entry, **({"options": {"cas": cas}} if cas is not None else {})}
        status, answer = self._call("POST", f"{self.addr}/v1/{VAULT_MOUNT}/data/{self.path}", body, token=self._login())
        if status == 400 and cas is not None:
            return False
        if status not in (200, 204):
            raise DelegateError(f"Vault refused to update {VAULT_MOUNT}/{self.path} ({status})")
        return True

    def delete(self) -> None:
        raise DelegateError("VECTOR's service never deletes a delegation: the person disconnects it")


# ------------------------------------------------------------------ a Mac's keychain

class Keychain:
    """The same entry as one item of the login keychain, where there is no Vault (macOS). Through
    Apple's own `security`: the secret goes in on its stdin (`security -i`), never in argv, where any
    process of the computer could read it, and comes out on its stdout; nothing is printed. The item
    holds {"version", "entry"} in base64, so a newer token is told from an older one."""

    TOOL = "/usr/bin/security"
    SERVICE = "org.bromigos.vector"
    MISSING = 44                   # errSecItemNotFound, as `security` exits
    MAX_LINE = 4000                # `security -i` reads at most 4096 characters a line

    def __init__(self, sub: str, run=subprocess.run, environ=os.environ, tool: str | None = None):
        if not SUB_RE.fullmatch(sub or ""):
            raise DelegateError("that isn't an account id")
        self.sub, self._run, self._env, self._tool = sub, run, environ, tool or self.TOOL
        self.where = "this Mac's login keychain"

    def _security(self, args, stdin=None):
        try:
            return self._run([self._tool, *args], input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise DelegateError(f"the keychain didn't answer ({type(e).__name__})") from None

    @staticmethod
    def _why(out) -> str:
        said = (out.stderr or "").strip().splitlines()
        return (said[-1][:160] if said else f"`security` exited {out.returncode}") + (
            ". Is the login keychain unlocked? Over SSH: security unlock-keychain" if "interaction" in (out.stderr or "").lower() else "")

    def read(self) -> tuple[dict | None, int]:
        out = self._security(["find-generic-password", "-s", self.SERVICE, "-a", self.sub, "-w"])
        if out.returncode == self.MISSING:
            return None, 0
        if out.returncode:
            raise DelegateError(f"the keychain didn't give the delegation: {self._why(out)}")
        try:
            kept = json.loads(base64.b64decode(out.stdout.strip(), validate=True))
            return kept["entry"] or None, int(kept["version"])
        except (ValueError, KeyError, TypeError):
            raise DelegateError(f"the keychain's item isn't the entry it should be: `{CONNECT}` writes it again") from None

    def write(self, entry: dict, cas: int | None = None) -> bool:
        try:
            _, version = self.read()
        except DelegateError:
            if cas is not None:
                raise
            version = 0             # a new grant replaces an item that can't be read
        if cas is not None and cas != version:
            return False
        kept = base64.b64encode(json.dumps({"version": version + 1, "entry": entry}, separators=(",", ":")).encode()).decode()
        line = f'add-generic-password -U -s {self.SERVICE} -a {self.sub} -l "Bromigos: VECTOR" -w {kept}\n'
        if len(line) > self.MAX_LINE:
            raise DelegateError("the delegation is too long for the keychain")
        out = self._security(["-i"], stdin=line)
        # `security -i` can exit 0 when its command failed: what was written is read back.
        if out.returncode or self.read() != (entry, version + 1):
            raise DelegateError(f"the keychain didn't take the delegation: {self._why(out)}")
        return True

    def delete(self) -> None:
        out = self._security(["delete-generic-password", "-s", self.SERVICE, "-a", self.sub])
        if out.returncode not in (0, self.MISSING):
            raise DelegateError(f"the keychain didn't delete the delegation: {self._why(out)}")

    @contextlib.contextmanager
    def lock(self):
        import fcntl
        path = os.path.join(os.path.expanduser("~"), ".local", "state", "bromigos", "vector.lock")
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, "a", encoding="ascii") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield


def own_entry(sub: str, environ=os.environ):
    """The person's entry from their own computer: the login keychain on a Mac, their Vault elsewhere."""
    return Keychain(sub, environ=environ) if sys.platform == "darwin" else CliVault(vault_path(sub), environ=environ)


# ------------------------------------------------------------------ using it

class Delegation:
    """VECTOR using a person's delegation: tokens in memory, the rotated refresh token written back
    to the person's entry (check-and-set, so two holders never overwrite a newer one)."""

    def __init__(self, vault, clock=time.time, refresh_fn=refresh):
        self.vault, self._clock, self._refresh = vault, clock, refresh_fn
        self._access, self._until, self._key, self.sub = None, 0.0, None, None

    def _entry(self) -> tuple[dict, int]:
        entry, version = self.vault.read()
        if not entry:
            raise Revoked(f"no delegation: the person hasn't connected VECTOR (`{CONNECT}`), or disconnected it")
        if (entry.get("client") != CLIENT or not entry.get("refresh_token") or not JKT_RE.fullmatch(str(entry.get("jkt") or ""))
                or not SUB_RE.fullmatch(str(entry.get("sub") or ""))):
            raise DelegateError(f"the delegation's entry isn't whole: `{CONNECT}` writes it again")
        return entry, version

    def token(self) -> str:
        if self._access and self._clock() < self._until:
            return self._access
        # One refresh at a time where several programs share the entry (a Mac's keychain has no
        # check-and-set); a Vault entry's `cas` does it there.
        with getattr(self.vault, "lock", contextlib.nullcontext)():
            return self._renew()

    def _renew(self) -> str:
        entry, version = self._entry()
        try:
            key = json.loads(entry["dpop_key"])
        except (ValueError, TypeError):
            raise DelegateError(f"the delegation's key isn't readable: `{CONNECT}` makes a new one") from None
        if thumbprint(key) != entry["jkt"]:
            raise DelegateError("the delegation's key isn't the one its tokens are bound to")
        tokens = self._refresh(entry.get("auth") or AUTH, entry["refresh_token"])
        if claims_of(tokens["access_token"]).get("cnf", {}).get("jkt") != entry["jkt"]:
            raise DelegateError("the account system gave a token not bound to VECTOR's key")
        if tokens.get("refresh_token") and tokens["refresh_token"] != entry["refresh_token"]:
            # Another holder may have rotated it first; then its newer token stays and ours is dropped.
            self.vault.write({**entry, "refresh_token": tokens["refresh_token"]}, cas=version)
        self._key, self.sub = key, entry["sub"]
        life = tokens.get("expires_in") if isinstance(tokens.get("expires_in"), (int, float)) else 900
        self._access, self._until = tokens["access_token"], self._clock() + max(0, life - EARLY_S)
        return self._access

    def forget(self) -> None:
        """After a 401: the next call refreshes (and so finds out whether the grant is still there)."""
        self._access, self._until = None, 0.0

    def headers(self, method: str, url: str) -> dict:
        """The headers of one call to a service that takes the delegation (the session store)."""
        token = self.token()
        return {"Authorization": f"DPoP {token}", "DPoP": proof(self._key, method, url, token)}


# ------------------------------------------------------------------ this computer's record

def record_path(environ=os.environ) -> str:
    base = environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "bromigos", "vector.json")


def read_record(environ=os.environ) -> dict | None:
    try:
        with open(record_path(environ), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and SUB_RE.fullmatch(str(data.get("sub") or "")) else None


def write_record(record: dict, environ=os.environ) -> None:
    path = record_path(environ)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
    os.replace(tmp, path)


def drop_record(environ=os.environ) -> None:
    try:
        os.remove(record_path(environ))
    except FileNotFoundError:
        pass


# ------------------------------------------------------------------ connect

def _pkce():
    verifier = _b64(secrets.token_bytes(48))
    return verifier, _b64(hashlib.sha256(verifier.encode("ascii")).digest())


class _Loopback(http.server.HTTPServer):
    """The callback's server. HTTPServer looks its own address up in the DNS as it starts, which a Mac can
    take half a minute over; nothing here needs the name."""

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class _Callback(http.server.BaseHTTPRequestHandler):
    result: dict = {}
    done: threading.Event

    def do_GET(self):  # noqa: N802 (the stdlib's name)
        url = urllib.parse.urlsplit(self.path)
        if url.path != CALLBACK_PATH:
            self.send_error(404)
            return
        q = urllib.parse.parse_qs(url.query)
        self.server.result.update({k: v[0] for k, v in q.items() if v})
        ok = "code" in self.server.result
        import bromigos_localpage
        body = (bromigos_localpage.page("VECTOR · connected", "VECTOR acts as you", label="Bromigos account · VECTOR",
                                        words=["You allowed it. Your VECTOR can now act as you in each of your companies, with "
                                               "your own role in each, and every company records it as \u201cVECTOR for you\u201d.",
                                               "You can close this tab: the terminal finishes the rest."],
                                        note=f"To end it: {DISCONNECT}, or Settings \u2192 Devices on your account.")
                if ok else
                bromigos_localpage.page("VECTOR · not connected", "Not connected", ok=False, label="Bromigos account · VECTOR",
                                        words=["Nothing was granted. The terminal says why."]))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        self.server.done.set()

    def log_message(self, *args):  # nothing from the browser in the terminal
        pass


def authorize_url(auth, port, scope, state, challenge, jkt, host="127.0.0.1") -> str:
    redirect = f"http://{host}:{port}{CALLBACK_PATH}"
    return f"{auth}/oauth2/auth?" + urllib.parse.urlencode({
        "client_id": CLIENT, "response_type": "code", "redirect_uri": redirect, "scope": scope, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256", "dpop_jkt": jkt, "prompt": "consent"})


def connect(vault_for, scope=" ".join(SCOPES), auth=AUTH, open_url=None, say=print, wait_s=CONNECT_WAIT_S, clock=time.time,
            post_form=None, revoke_fn=revoke, environ=os.environ) -> dict:
    """The grant, start to end. `vault_for(sub)` gives the person's Vault entry once the account is
    known (from the token). Returns this computer's record (no secret)."""
    words = scope.split()
    if not set(REQUIRED) <= set(words) or not set(words) <= set(SCOPES):
        raise DelegateError(f"the scopes are {' '.join(REQUIRED)} and any of {' '.join(s for s in SCOPES if s not in REQUIRED)}")
    post = post_form or _post_form
    key = new_key()
    jkt = thumbprint(key)
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(24)
    server = _Loopback(("127.0.0.1", 0), _Callback)
    server.result, server.done = {}, threading.Event()
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    try:
        url = authorize_url(auth, port, " ".join(words), state, challenge, jkt)
        opened = bool(open_url and open_url(url))
        say(("Your browser shows what VECTOR may do as you; choose Allow there." if opened else
             "Open this on this computer, sign in, and choose Allow:\n  " + url +
             f"\n(Over SSH, forward the port first: ssh -L {port}:127.0.0.1:{port} <this computer>)"))
        if not server.done.wait(wait_s):
            raise NoAnswer(f"no answer from the browser in {wait_s // 60} minutes; nothing was granted")
    finally:
        server.shutdown()
        server.server_close()
    got = server.result
    if got.get("state") != state:
        raise DelegateError("the browser's answer isn't this sign-in's (state); nothing was granted")
    if "error" in got:
        raise (Declined if got["error"] == "access_denied" else DelegateError)(
            f"not granted: {got.get('error_description') or got['error']}"[:200])
    status, tokens = post(f"{auth}/oauth2/token", {"grant_type": "authorization_code", "code": got.get("code", ""),
                                                  "redirect_uri": f"http://127.0.0.1:{port}{CALLBACK_PATH}", "client_id": CLIENT,
                                                  "code_verifier": verifier})
    if status != 200 or not tokens.get("access_token") or not tokens.get("refresh_token"):
        raise DelegateError(f"the code wasn't traded for tokens ({status}); nothing was kept")
    claims = claims_of(tokens["access_token"])
    if claims.get("client_id") != CLIENT or (claims.get("cnf") or {}).get("jkt") != jkt:
        try:
            revoke_fn(auth, tokens["refresh_token"])
        except DelegateError:
            pass
        raise DelegateError("the account system didn't bind VECTOR's token to its key (it needs platform#93 deployed); "
                            "the grant was revoked and nothing was kept")
    sub = claims.get("sub")
    if not SUB_RE.fullmatch(str(sub or "")):
        raise DelegateError("the token names no account")
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock()))
    granted = tokens.get("scope") or " ".join(words)
    entry = vault_for(sub)
    try:
        entry.write({"refresh_token": tokens["refresh_token"], "dpop_key": json.dumps(key), "jkt": jkt, "sub": sub,
                     "scope": granted, "client": CLIENT, "auth": auth, "connected_at": now})
    except DelegateError:
        # A grant nobody keeps is ended, not left open on the account.
        with contextlib.suppress(DelegateError):
            revoke_fn(auth, tokens["refresh_token"])
        raise
    record = {"sub": sub, "vault": getattr(entry, "where", None) or f"{VAULT_MOUNT}/{vault_path(sub)}", "jkt": jkt,
              "scope": granted, "auth": auth, "connected_at": now}
    write_record(record, environ)
    return record


def disconnect(vault, auth=None, revoke_fn=revoke) -> str:
    """Revoke the grant, then delete the entry. Says what was done, in words."""
    entry, _ = vault.read()
    if not entry:
        return "nothing to disconnect: no delegation is kept"
    if entry.get("refresh_token"):
        try:
            revoke_fn(auth or entry.get("auth") or AUTH, entry["refresh_token"])
        except DelegateError:
            vault.delete()
            raise DelegateError("the kept entry is deleted, but the authorization server didn't confirm the revoke: "
                                "end it in Settings → Devices (\"your VECTOR\") too") from None
    vault.delete()
    return "disconnected: the grant is revoked and its kept entry deleted; VECTOR's next call as you is refused"
