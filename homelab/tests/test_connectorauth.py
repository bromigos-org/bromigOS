"""A connector sign-in against a made-up MCP server and authorization server on 127.0.0.1: discovery,
the client document, PKCE, the resource, state and iss checks, and the seed Hermes is given."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import http.server
import unittest
import urllib.parse
import urllib.request
from unittest import mock

from bromigos_homelab import agentprovision as A, connectorauth as O


class FakeServers:
    """One HTTP server on 127.0.0.1 playing the MCP server (/mcp) and its authorization server (/as)."""

    def __init__(self, **changes):
        self.changes = changes
        self.codes, self.redeemed, self.challenges = {}, [], {}
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status, body=None, headers=()):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):                                          # noqa: N802
                path = self.path.split("?")[0]
                if path == "/.well-known/oauth-protected-resource/mcp":
                    self.send(200, test.prm())
                elif path == "/.well-known/oauth-authorization-server/as":
                    self.send(200, test.meta())
                else:
                    self.send(404)

            def do_POST(self):                                         # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                if self.path == "/mcp":
                    test.discover_method = self.headers.get("Mcp-Method")
                    header = f'Bearer error="invalid_token", resource_metadata="{test.base}/.well-known/oauth-protected-resource/mcp", scope="notes.read notes.write"'
                    self.send(test.changes.get("mcp_status", 401), {"error": "unauthorized"}, [("WWW-Authenticate", header)])
                elif self.path == "/as/token":
                    form = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()}
                    test.redeemed.append(form)
                    want = test.codes.get(form.get("code"))
                    digest = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
                    ok = want and form.get("grant_type") == "authorization_code" and digest == want["code_challenge"] \
                        and form.get("client_id") == want["client_id"] == O.CLIENT_ID and form.get("redirect_uri") == want["redirect_uri"] \
                        and form.get("resource") == want["resource"]
                    if not ok:
                        self.send(400, {"error": "invalid_grant"})
                        return
                    self.send(200, {"access_token": "made-up-access", "token_type": "bearer", "expires_in": 3600,
                                    "refresh_token": "made-up-refresh", "scope": "notes.read notes.write"})
                else:
                    self.send(404)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def prm(self):
        return {"resource": self.changes.get("resource", self.base + "/mcp"), "authorization_servers": [self.base + "/as"],
                "scopes_supported": ["notes.read"]}

    def meta(self):
        meta = {"issuer": self.changes.get("issuer", self.base + "/as"), "authorization_endpoint": self.base + "/as/authorize",
                "token_endpoint": self.base + "/as/token", "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"], "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"], "authorization_response_iss_parameter_supported": True,
                "client_id_metadata_document_supported": True, "registration_endpoint": self.base + "/as/register"}
        meta.update(self.changes.get("meta", {}))
        return meta

    def browser(self, answer=None):
        """A person's browser: approves the request and is sent back to the redirect URI."""
        def go(address):
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(address).query).items()}
            self.asked = q
            code = "code-" + q["state"][:6]
            self.codes[code] = q
            back = {"code": code, "state": q["state"], "iss": self.base + "/as"}
            back.update(answer or {})
            back = {k: v for k, v in back.items() if v is not None}
            threading.Thread(target=lambda: urllib.request.urlopen(q["redirect_uri"] + "?" + urllib.parse.urlencode(back), timeout=10).read(),
                             daemon=True).start()
        return go

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class SignIn(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(O, "ALLOW_LOOPBACK_HTTP", True)
        patch.start()
        self.addCleanup(patch.stop)

    def servers(self, **changes):
        fake = FakeServers(**changes)
        self.addCleanup(fake.close)
        return fake, {"id": "notes", "name": "Example Notes", "url": fake.base + "/mcp"}

    def sign_in(self, fake, row, **answer):
        return O.sign_in(row, say=lambda *_: None, browser=fake.browser(answer), wait=10)

    def refused(self, fake, row, **answer):
        with self.assertRaises(O.SignInError) as error:
            self.sign_in(fake, row, **answer)
        return str(error.exception)

    def test_a_sign_in_end_to_end(self):
        fake, row = self.servers()
        grant = self.sign_in(fake, row)
        asked = fake.asked
        self.assertEqual("server/discover", fake.discover_method)
        self.assertEqual((O.CLIENT_ID, "code", "S256"), (asked["client_id"], asked["response_type"], asked["code_challenge_method"]))
        self.assertEqual(fake.base + "/mcp", asked["resource"])                  # RFC 8707: the server's own resource
        self.assertEqual("notes.read notes.write", asked["scope"])              # the 401's scope before the metadata's
        self.assertIn(asked["redirect_uri"], O.client_document()["redirect_uris"])
        self.assertGreaterEqual(len(asked["state"]), 32)
        self.assertEqual(1, len(fake.redeemed))
        self.assertEqual(fake.base + "/mcp", fake.redeemed[0]["resource"])
        self.assertEqual({"connector": "notes", "url": row["url"], "resource": fake.base + "/mcp", "issuer": fake.base + "/as",
                          "client_id": O.CLIENT_ID, "redirect_uri": asked["redirect_uri"], "scope": "notes.read notes.write"},
                         {k: grant[k] for k in ("connector", "url", "resource", "issuer", "client_id", "redirect_uri", "scope")})
        self.assertEqual("made-up-refresh", grant["tokens"]["refresh_token"])
        self.assertNotIn("registration_endpoint", grant["metadata"])          # no registration: the document is the client
        self.assertTrue(O.valid_grant(grant, row))
        self.assertFalse(O.valid_grant(grant, dict(row, url=row["url"] + "/v2")))

    def test_the_answer_must_come_from_the_issuer(self):
        fake, row = self.servers()
        self.assertIn("came from 'https://evil.example.org'", self.refused(fake, row, iss="https://evil.example.org"))
        self.assertIn("no iss", self.refused(fake, row, iss=None))
        self.assertEqual([], fake.redeemed)                                     # the code is never redeemed
        # A server that doesn't say it sends iss may leave it out.
        quiet, row = self.servers(meta={"authorization_response_iss_parameter_supported": False})
        self.assertEqual("made-up-access", self.sign_in(quiet, row, iss=None)["tokens"]["access_token"])

    def test_the_answer_must_carry_this_sign_ins_state(self):
        fake, row = self.servers()
        self.assertIn("doesn't carry this sign-in's state", self.refused(fake, row, state="someone-elses"))
        self.assertIn("refused: access_denied", self.refused(fake, row, error="access_denied", code=None))
        self.assertEqual([], fake.redeemed)

    def test_servers_that_cannot_be_signed_in_to_this_way(self):
        for changes, words in (({"issuer": "https://other.example.org"}, "it can't be trusted"),
                               ({"meta": {"client_id_metadata_document_supported": False}}, "client metadata document"),
                               ({"meta": {"code_challenge_methods_supported": ["plain"]}}, "PKCE S256"),
                               ({"resource": "https://other.example.org/mcp"}, "names another resource"),
                               ({"mcp_status": 200}, "doesn't ask for one"),
                               ({"meta": {"token_endpoint": "http://example.org/token"}}, "isn't a plain https address")):
            with self.subTest(changes=changes):
                fake, row = self.servers(**changes)
                self.assertIn(words, self.refused(fake, row))

    def test_http_is_refused_outside_tests(self):
        with mock.patch.object(O, "ALLOW_LOOPBACK_HTTP", False):
            with self.assertRaises(O.SignInError):
                O.discover("http://127.0.0.1:9/mcp")
            for bad in ("https://user:pw@example.org/mcp", "https://example.org/mcp#x", "ftp://example.org/"):
                with self.assertRaises(O.SignInError):
                    O._checked(bad, "test")

    def test_challenges(self):
        self.assertEqual({"realm": "x", "resource_metadata": "https://a.example/.well-known/oauth-protected-resource", "scope": "a b"},
                         O.challenge('Bearer realm="x", resource_metadata="https://a.example/.well-known/oauth-protected-resource", scope="a b"'))
        self.assertEqual({"error": "invalid_token"}, O.challenge('Basic realm="y", Bearer error=invalid_token'))
        self.assertEqual({}, O.challenge(None))

    def test_pkce(self):
        verifier, challenge = O.pkce()
        self.assertTrue(43 <= len(verifier) <= 128)
        self.assertEqual(challenge, base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode())

    def test_the_client_document(self):
        doc = O.client_document()
        self.assertEqual(O.CLIENT_ID, doc["client_id"])
        self.assertEqual("none", doc["token_endpoint_auth_method"])
        self.assertEqual(len(O.PORTS) * 2, len(doc["redirect_uris"]))
        self.assertTrue(all(urllib.parse.urlsplit(u).hostname in O.REDIRECT_HOSTS for u in doc["redirect_uris"]))
        # Hermes's own document uses 27890-27894: a sign-in here never takes a port Hermes pins.
        self.assertFalse(set(O.PORTS) & set(range(27890, 27895)))


GRANT = {"connector": "notes", "url": "https://notes.example.org/mcp", "resource": "https://notes.example.org/mcp",
         "issuer": "https://auth.example.org", "client_id": O.CLIENT_ID, "redirect_uri": "http://127.0.0.1:27960/callback",
         "scope": "notes.read", "obtained_at": 1_800_000_000,
         "metadata": {"issuer": "https://auth.example.org", "authorization_endpoint": "https://auth.example.org/authorize",
                      "token_endpoint": "https://auth.example.org/token", "response_types_supported": ["code"],
                      "code_challenge_methods_supported": ["S256"]},
         "tokens": {"access_token": "made-up-access", "token_type": "bearer", "expires_in": 3600, "refresh_token": "made-up-refresh"}}


class HermesSeed(unittest.TestCase):
    def test_the_seed_is_what_hermes_keeps(self):
        seed = O.hermes_seed(GRANT, "connector_notes")
        self.assertEqual("connector_notes", seed["server"])
        self.assertEqual("https://auth.example.org", seed["tokens"]["hermes_issuer"])   # the refresh token's issuer
        self.assertEqual(1_800_003_600, seed["tokens"]["expires_at"])
        self.assertEqual("Bearer", seed["tokens"]["token_type"])
        self.assertEqual({"client_id": O.CLIENT_ID, "token_endpoint_auth_method": "none"},
                         {k: seed["client"][k] for k in ("client_id", "token_endpoint_auth_method")})
        self.assertNotIn("client_secret", seed["client"])
        try:
            from mcp.shared.auth import OAuthClientInformationFull, OAuthMetadata, OAuthToken
        except ImportError:
            self.skipTest("the mcp SDK (python-mcp) isn't installed")
        tokens = {k: v for k, v in seed["tokens"].items() if k not in ("hermes_issuer", "expires_at")}
        self.assertEqual("made-up-refresh", OAuthToken.model_validate(tokens).refresh_token)
        self.assertEqual(O.CLIENT_ID, OAuthClientInformationFull.model_validate(seed["client"]).client_id)
        self.assertEqual("https://auth.example.org/token", str(OAuthMetadata.model_validate(seed["meta"]).token_endpoint))

    def run_seed(self, home, seed, argv=("true",)):
        env = {k: v for k, v in os.environ.items() if not k.endswith("_SIGNIN")}
        env.update(HERMES_HOME=str(home), CONNECTOR_NOTES_SIGNIN=json.dumps(seed))
        return subprocess.run([sys.executable, "-c", A.HERMES_SEED, *argv], env=env, capture_output=True, text=True, timeout=30)

    def test_the_seed_lands_once_and_hermes_starts_without_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            seed = O.hermes_seed(GRANT, "connector_notes")
            self.assertEqual(0, self.run_seed(home, seed).returncode)
            store = home / "mcp-tokens"
            self.assertEqual(0o700, stat.S_IMODE(store.stat().st_mode))
            for suffix in (".json", ".client.json", ".meta.json"):
                self.assertEqual(0o600, stat.S_IMODE((store / ("connector_notes" + suffix)).stat().st_mode))
            self.assertEqual(seed["tokens"], json.loads((store / "connector_notes.json").read_text()))
            # Hermes rotates its refresh token; a restart with the same seed leaves the newer one alone.
            rotated = dict(seed["tokens"], refresh_token="rotated-by-hermes")
            (store / "connector_notes.json").write_text(json.dumps(rotated))
            self.assertEqual(0, self.run_seed(home, seed).returncode)
            self.assertEqual("rotated-by-hermes", json.loads((store / "connector_notes.json").read_text())["refresh_token"])
            # Signing in again is a new seed: it replaces what's there.
            again = O.hermes_seed(dict(GRANT, tokens=dict(GRANT["tokens"], refresh_token="signed-in-again")), "connector_notes")
            self.assertEqual(0, self.run_seed(home, again).returncode)
            self.assertEqual("signed-in-again", json.loads((store / "connector_notes.json").read_text())["refresh_token"])
            # The command after the seed runs without the sign-in in its environment.
            check = [sys.executable, "-c", "import os, sys; sys.exit(3 if any(k.endswith('_SIGNIN') for k in os.environ) else 0)"]
            self.assertEqual(0, self.run_seed(home, again, check).returncode)
            self.assertEqual(3, subprocess.run(check, env=dict(os.environ, X_SIGNIN="1")).returncode)

    def test_a_bad_server_name_stops_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_seed(Path(tmp), dict(O.hermes_seed(GRANT, "connector_notes"), server="../escape"))
            self.assertNotEqual(0, result.returncode)
            self.assertFalse((Path(tmp) / "escape.json").exists())


if __name__ == "__main__":
    unittest.main()
