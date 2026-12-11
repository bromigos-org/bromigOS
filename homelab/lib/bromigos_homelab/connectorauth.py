"""Signing in to a lab connector: a remote MCP server that wants an OAuth sign-in in a browser.

The person signs in with their own account, in their own browser, on this computer. bromigOS does
the client's half the way MCP 2026-07-28 asks, with nothing but the standard library:

  1. Ask the server with no credentials. Its 401 names its protected-resource metadata
     (RFC 9728); otherwise the well-known address is tried, path-inserted first.
  2. The metadata names the resource (the `resource` sent from then on, RFC 8707) and the
     authorization server. That server's metadata is read (RFC 8414, then OpenID discovery, in
     the order MCP lists), and its `issuer` must be the address it was read for.
  3. The client is bromigOS lab's Client ID Metadata Document (CLIENT_ID, hosted on bromigos.org):
     the server fetches it for our name and redirect URIs. No registration per server (DCR is
     deprecated), no client secret. A server that doesn't take a document is refused, as is one
     without PKCE S256.
  4. The browser goes to the authorization endpoint with PKCE S256, a fresh `state` and the
     resource. The answer comes back to a loopback listener on one of the document's ports.
  5. The answer's `state` must match, and its `iss` (RFC 9207) must be the issuer: required when
     the server says it sends one, checked whenever it's there. Only then is the code redeemed,
     at the issuer's token endpoint, with the verifier and the resource.

What comes back is a grant: the tokens and where they're from (resource, issuer, the issuer's
metadata). A grant is bound to its issuer: Hermes never sends its refresh token anywhere else
(hermes_seed stamps the issuer). The plan keeps grants encrypted with the plan's other credentials
(agentprovision.py); nothing here writes one to disk.
"""
import base64
import hashlib
import hmac
import http.server
import json
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# bromigOS lab's OAuth client. The URL is the client_id; the document it serves (the website's
# public/oauth/lab-connectors.json) lists exactly these redirect URIs. Tests keep them in step.
CLIENT_ID = "https://bromigos.org/oauth/lab-connectors.json"
CLIENT_NAME = "bromigOS lab"
PORTS = (27960, 27961, 27962, 27963, 27964)
REDIRECT_HOSTS = ("127.0.0.1", "localhost")
PROTOCOL = "2026-07-28"
WAIT = 300                       # seconds the browser has to come back
TIMEOUT = 15                     # seconds for each request to the server
MAX_BODY = 1 << 20

# Tests serve a fake authorization server over http on 127.0.0.1. Nothing else may turn this on.
ALLOW_LOOPBACK_HTTP = False


def client_document():
    """The Client ID Metadata Document CLIENT_ID must serve, byte for byte the website's
    public/oauth/lab-connectors.json once dumped with an indent of 2 (bromigos.org repository)."""
    return {"client_id": CLIENT_ID, "client_name": CLIENT_NAME, "client_uri": "https://bromigos.org/os",
            "logo_uri": "https://bromigos.org/bromigos-logo.png", "application_type": "native",
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "redirect_uris": [f"http://{host}:{port}/callback" for port in PORTS for host in REDIRECT_HOSTS]}


class SignInError(Exception):
    """A sign-in that can't go on, as a sentence for the person."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # Metadata and tokens come from the address asked; a redirect is an answer, not a hop.
    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _checked(url, what):
    """`url` when it's an https address with no credentials or fragment (else SignInError)."""
    parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
    loopback = ALLOW_LOOPBACK_HTTP and parts.scheme == "http" and parts.hostname == "127.0.0.1"
    if not (parts.scheme == "https" or loopback) or not parts.hostname or parts.username or parts.password \
            or parts.fragment:
        raise SignInError(f"The {what} isn't a plain https address ({str(url)[:120]!r}).")
    return url


def _request(url, what, data=None, headers=None):
    """(status, headers, body bytes) for one request, never following a redirect."""
    _checked(url, what)
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"User-Agent": "bromigos-lab", "Accept": "application/json", **(headers or {})})
    try:
        with _OPENER.open(req, timeout=TIMEOUT) as r:
            return r.status, r.headers, r.read(MAX_BODY)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(MAX_BODY)
    except (urllib.error.URLError, OSError) as e:
        raise SignInError(f"The {what} didn't answer ({getattr(e, 'reason', e)}).") from None


def _json(url, what):
    """The JSON object at `url` (None: not there)."""
    status, _, body = _request(url, what)
    if status != 200:
        return None
    try:
        doc = json.loads(body)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def _well_known(url, name):
    """RFC 8615 addresses for `url`: path-inserted first, then the root (MCP's order)."""
    p = urllib.parse.urlsplit(url)
    path = p.path.rstrip("/")
    root = f"{p.scheme}://{p.netloc}/.well-known/{name}"
    return [root + path, root] if path else [root]


def challenge(header):
    """The parameters of a Bearer WWW-Authenticate challenge ({} when there's none)."""
    header = header or ""
    at = header.lower().find("bearer")
    if at < 0:
        return {}
    out, rest = {}, header[at + 6:]
    i = 0
    while i < len(rest):
        while i < len(rest) and rest[i] in " ,":
            i += 1
        eq = rest.find("=", i)
        if eq < 0:
            break
        key = rest[i:eq].strip().lower()
        if " " in key:                     # the next scheme starts: this challenge is done
            break
        i = eq + 1
        if i < len(rest) and rest[i] == '"':
            j, val = i + 1, []
            while j < len(rest) and rest[j] != '"':
                if rest[j] == "\\" and j + 1 < len(rest):
                    j += 1
                val.append(rest[j])
                j += 1
            out[key], i = "".join(val), j + 1
        else:
            j = rest.find(",", i)
            j = len(rest) if j < 0 else j
            out[key], i = rest[i:j].strip(), j
    return out


def _same(a, b):
    """Two resource addresses are the same one, the trailing slash of an empty path aside."""
    def norm(u):
        p = urllib.parse.urlsplit(u)
        return (p.scheme.lower(), (p.hostname or "").lower(), p.port, p.path.rstrip("/"), p.query)
    return norm(a) == norm(b)


def discover(url):
    """Everything a sign-in to the MCP server at `url` needs, read from the server itself:
    {resource, scope, issuer, metadata}. Raises SignInError for a server that can't be signed in
    to the way this module does it."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "server/discover",
                       "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": PROTOCOL}}}).encode()
    status, headers, _ = _request(url, "connector's address", body,
                                  {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                                   "Mcp-Method": "server/discover"})
    if status != 401:
        raise SignInError(f"The server answered {status} without a sign-in, not 401: it doesn't ask for one.")
    params = challenge(headers.get("WWW-Authenticate"))
    named = params.get("resource_metadata")
    tried = [named] if named else _well_known(url, "oauth-protected-resource")
    prm = None
    for where in tried:
        prm = _json(where, "server's protected-resource metadata")
        if prm:
            break
    if not prm:
        raise SignInError("The server has no protected-resource metadata (RFC 9728), so there's nothing to say "
                          "where to sign in.")
    resource = prm.get("resource")
    if not isinstance(resource, str) or not _same(resource, url):
        raise SignInError(f"The server's metadata names another resource ({str(resource)[:120]!r}), not {url}.")
    servers = prm.get("authorization_servers")
    if not isinstance(servers, list) or not servers or not isinstance(servers[0], str):
        raise SignInError("The server's metadata names no authorization server.")
    issuer_url = _checked(servers[0], "authorization server")
    p = urllib.parse.urlsplit(issuer_url)
    if p.path.strip("/"):
        candidates = _well_known(issuer_url, "oauth-authorization-server")[:1] + \
            _well_known(issuer_url, "openid-configuration")[:1] + [issuer_url.rstrip("/") + "/.well-known/openid-configuration"]
    else:
        candidates = _well_known(issuer_url, "oauth-authorization-server") + _well_known(issuer_url, "openid-configuration")
    meta = None
    for where in candidates:
        meta = _json(where, "authorization server's metadata")
        if meta:
            break
    if not meta:
        raise SignInError(f"The authorization server {issuer_url} publishes no metadata (RFC 8414 or OpenID).")
    issuer = meta.get("issuer")
    if not isinstance(issuer, str) or issuer.rstrip("/") != issuer_url.rstrip("/"):
        raise SignInError(f"The authorization server's metadata says it's {str(issuer)[:120]!r}, not {issuer_url}: "
                          "it can't be trusted to sign you in.")
    for key in ("authorization_endpoint", "token_endpoint"):
        _checked(meta.get(key), f"authorization server's {key.replace('_', ' ')}")
    if "S256" not in (meta.get("code_challenge_methods_supported") or []):
        raise SignInError("The authorization server doesn't offer PKCE S256, which MCP requires.")
    if meta.get("client_id_metadata_document_supported") is not True:
        raise SignInError("The authorization server doesn't take a client metadata document (CIMD), and bromigOS "
                          "doesn't register a client with each server.")
    if "code" not in (meta.get("response_types_supported") or ["code"]):
        raise SignInError("The authorization server doesn't offer the authorization-code flow.")
    scope = params.get("scope") or " ".join(s for s in prm.get("scopes_supported") or [] if isinstance(s, str))
    return {"resource": resource, "scope": scope, "issuer": issuer, "metadata": meta}


def pkce():
    """(verifier, S256 challenge): RFC 7636, 86 unreserved characters."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _listener():
    """(server socket, redirect URI) on the first free port the client document lists."""
    for port in PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # a sign-in just before leaves TIME_WAIT
        try:
            s.bind(("127.0.0.1", port))
            s.listen(8)                    # before the browser opens: its answer may come back at once
        except OSError:
            s.close()
            continue
        return s, f"http://127.0.0.1:{port}/callback"
    raise SignInError(f"Ports {PORTS[0]}-{PORTS[-1]} on this computer are all in use: close what holds them and "
                      "try again.")


def _wait(sock, wait):
    """The query of the browser's request to /callback (other paths get a 404)."""
    got = {}
    done = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                      # noqa: N802  the stdlib's name
            path, _, query = self.path.partition("?")
            if path != "/callback" or not query:
                self.send_error(404)
                return
            if not done.is_set():
                got.update({k: v[0] for k, v in urllib.parse.parse_qs(query).items()})
                done.set()
            page = b"<!doctype html><title>bromigOS lab</title><p>Done. You can close this tab and go back to the terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args):                          # the query holds the code: never log it
            pass

    server = http.server.HTTPServer(("127.0.0.1", sock.getsockname()[1]), Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = sock
    server.timeout = 1
    end = time.monotonic() + wait
    try:
        while not done.is_set() and time.monotonic() < end:
            server.handle_request()
    finally:
        server.server_close()
    if not done.is_set():
        raise SignInError(f"The browser didn't come back within {wait} seconds.")
    return got


def check_answer(answer, state, found):
    """The code from the browser's answer, once its state and issuer are right (else SignInError)."""
    if answer.get("error"):
        why = answer.get("error_description") or answer["error"]
        raise SignInError(f"The sign-in was refused: {str(why)[:200]}.")
    if not hmac.compare_digest(str(answer.get("state", "")), state):
        raise SignInError("The browser's answer doesn't carry this sign-in's state, so it isn't used.")
    iss = answer.get("iss")
    if iss is None and found["metadata"].get("authorization_response_iss_parameter_supported") is True:
        raise SignInError("The answer doesn't say which server sent it (no iss), though that server always says.")
    if iss is not None and iss != found["issuer"]:
        raise SignInError(f"The answer came from {str(iss)[:120]!r}, not {found['issuer']}: it isn't used.")
    if not answer.get("code"):
        raise SignInError("The browser's answer has no authorization code.")
    return answer["code"]


def redeem(found, code, verifier, redirect_uri):
    """The token response for `code` (a dict with access_token), from the issuer's token endpoint."""
    form = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
                                   "client_id": CLIENT_ID, "code_verifier": verifier,
                                   "resource": found["resource"]}).encode()
    status, _, body = _request(found["metadata"]["token_endpoint"], "token endpoint", form,
                               {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        tokens = json.loads(body)
    except ValueError:
        tokens = None
    if status != 200 or not isinstance(tokens, dict):
        error = tokens.get("error") if isinstance(tokens, dict) else None
        raise SignInError(f"The token endpoint answered {status}" + (f" ({str(error)[:80]})" if error else "") + ".")
    if not isinstance(tokens.get("access_token"), str) or str(tokens.get("token_type", "")).lower() != "bearer":
        raise SignInError("The token endpoint didn't give a Bearer access token.")
    return {k: tokens[k] for k in ("access_token", "token_type", "expires_in", "refresh_token", "scope") if k in tokens}


def sign_in(row, say=print, browser=None, wait=WAIT):
    """Sign in to the connector `row` (a catalogue row with a `url`). Returns the grant."""
    found = discover(row["url"])
    verifier, challenge_ = pkce()
    state = secrets.token_urlsafe(32)
    sock, redirect_uri = _listener()
    try:
        query = {"response_type": "code", "client_id": CLIENT_ID, "redirect_uri": redirect_uri,
                 "code_challenge": challenge_, "code_challenge_method": "S256", "state": state,
                 "resource": found["resource"], **({"scope": found["scope"]} if found["scope"] else {})}
        endpoint = found["metadata"]["authorization_endpoint"]
        address = endpoint + ("&" if urllib.parse.urlsplit(endpoint).query else "?") + urllib.parse.urlencode(query)
        say(f"Sign in to {row['name']} with your own account in the browser. If it doesn't open, open this:\n  {address}")
        if browser is None:
            from . import opener               # nothing from the browser in this terminal
            browser = opener.launch
        browser(address)
        code = check_answer(_wait(sock, wait), state, found)
    finally:
        sock.close()
    tokens = redeem(found, code, verifier, redirect_uri)
    say(f"Signed in to {row['name']}.")
    keep = ("issuer", "authorization_endpoint", "token_endpoint", "revocation_endpoint", "response_types_supported",
            "grant_types_supported", "code_challenge_methods_supported", "token_endpoint_auth_methods_supported",
            "scopes_supported", "authorization_response_iss_parameter_supported",
            "client_id_metadata_document_supported")
    return {"connector": row["id"], "url": row["url"], "resource": found["resource"], "issuer": found["issuer"],
            "client_id": CLIENT_ID, "redirect_uri": redirect_uri, "scope": found["scope"],
            "metadata": {k: found["metadata"][k] for k in keep if k in found["metadata"]},
            "tokens": tokens, "obtained_at": int(time.time())}


def hermes_seed(grant, server):
    """The grant as Hermes keeps an MCP server's sign-in (tools/mcp_oauth.py HermesTokenStorage, v0.21):
    <server>.json the tokens, stamped with the issuer that granted them; <server>.client.json
    our client (the document's URL, public, no secret); <server>.meta.json the issuer's metadata,
    so Hermes refreshes at the right token endpoint without a new discovery."""
    tokens = dict(grant["tokens"], token_type="Bearer", hermes_issuer=grant["issuer"])
    if isinstance(tokens.get("expires_in"), (int, float)):
        tokens["expires_at"] = grant["obtained_at"] + int(tokens["expires_in"])
    client = {"client_id": grant["client_id"], "client_name": CLIENT_NAME, "redirect_uris": [grant["redirect_uri"]],
              "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"],
              "response_types": ["code"], **({"scope": grant["scope"]} if grant.get("scope") else {})}
    return {"server": server, "tokens": tokens, "client": client, "meta": grant["metadata"]}


def valid_grant(grant, row):
    """True when `grant` is a sign-in to `row`'s address (a saved one may be for an older address)."""
    return isinstance(grant, dict) and grant.get("url") == row.get("url") and isinstance(grant.get("tokens"), dict) \
        and isinstance(grant["tokens"].get("access_token"), str) and isinstance(grant.get("issuer"), str) \
        and isinstance(grant.get("metadata"), dict) and grant.get("client_id") == CLIENT_ID
