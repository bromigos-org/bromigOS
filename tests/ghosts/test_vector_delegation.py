"""`bromigos vector connect | status | disconnect` (lib/bromigos_delegate.py): a person's delegation of
their Bromigos account to their own VECTOR, bound to VECTOR's key (DPoP), kept in their own Vault entry.
Against a stand-in browser, token endpoint and Vault; the store's side with a stand-in store.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_vector_delegation.py
"""
import base64
import hashlib
import http.server
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "lib"))

import bromigos_delegate as D  # noqa: E402
import bromigos_ghosts as G  # noqa: E402

SUB = "Fx9OwnerAccount000000000001"


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def jwt(claims):
    """An access token as the account system shapes it (the signature isn't checked here)."""
    return ".".join([b64(json.dumps({"alg": "RS256", "kid": "k"}).encode()), b64(json.dumps(claims).encode()), b64(b"sig")])


def verify_proof(proof, method, url, token):
    """What the store checks of a DPoP proof (RFC 9449 §4.3), enough to know ours are right."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    head, body, sig = proof.split(".")
    header, claims = json.loads(unb64(head)), json.loads(unb64(body))
    assert header["typ"] == "dpop+jwt" and header["alg"] == "ES256" and "d" not in header["jwk"], header
    jwk = header["jwk"]
    key = ec.EllipticCurvePublicNumbers(int.from_bytes(unb64(jwk["x"]), "big"), int.from_bytes(unb64(jwk["y"]), "big"),
                                        ec.SECP256R1()).public_key()
    raw = unb64(sig)
    key.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
               f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256()))
    assert claims["htm"] == method and claims["htu"] == D.htu(url), claims
    assert claims["ath"] == b64(hashlib.sha256(token.encode()).digest())
    return D.thumbprint(jwk), claims


class FakeVault:
    def __init__(self, entry=None):
        self.entry, self.version, self.deleted, self.writes = entry, (1 if entry else 0), False, []

    def read(self):
        return (dict(self.entry) if self.entry else None), self.version

    def write(self, entry, cas=None):
        if cas is not None and cas != self.version:
            return False
        self.entry, self.version = dict(entry), self.version + 1
        self.writes.append(dict(entry))
        return True

    def delete(self):
        self.entry, self.deleted = None, True


class Key(unittest.TestCase):
    def test_thumbprint_is_rfc7638_and_the_proof_is_signed_by_the_key(self):
        key = D.new_key()
        canon = json.dumps({"crv": "P-256", "kty": "EC", "x": key["x"], "y": key["y"]}, separators=(",", ":"))
        self.assertEqual(D.thumbprint(key), b64(hashlib.sha256(canon.encode()).digest()))
        self.assertRegex(D.thumbprint(key), r"^[A-Za-z0-9_-]{43}$")
        url = "https://store.test/v1/t/example-co/flow?days=7#x"
        jkt, claims = verify_proof(D.proof(key, "get", url, "tok", now=1_800_000_000), "GET", url, "tok")
        self.assertEqual(jkt, D.thumbprint(key))
        self.assertEqual(claims["htu"], "https://store.test/v1/t/example-co/flow")
        self.assertEqual(claims["iat"], 1_800_000_000)
        self.assertNotEqual(D.proof(key, "GET", url, "tok").split(".")[1], D.proof(key, "GET", url, "tok").split(".")[1], "a new jti each time")


class Connect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"XDG_CONFIG_HOME": self.tmp.name}
        self.vaults = {}
        self.revoked = []

    def tearDown(self):
        self.tmp.cleanup()

    def vault_for(self, sub):
        return self.vaults.setdefault(sub, FakeVault())

    def browser(self, allow=True, bind=True, state=None):
        """Stands in for the person: reads the authorization request, then the browser lands on the loopback."""
        self.asked = {}

        def open_url(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            self.asked = q
            back = {"state": state or q["state"], **({"code": "the-code"} if allow else {"error": "access_denied"})}

            def land():
                urllib.request.urlopen(q["redirect_uri"] + "?" + urllib.parse.urlencode(back), timeout=10).read()
            threading.Thread(target=land, daemon=True).start()
            return True

        def post_form(url, form):
            self.traded = form
            cnf = {"cnf": {"jkt": self.asked["dpop_jkt"]}} if bind else {}
            return 200, {"access_token": jwt({"sub": SUB, "client_id": "vector", "scp": ["lab:read"], **cnf}),
                         "refresh_token": "rt-1", "expires_in": 900, "scope": self.asked["scope"]}
        return open_url, post_form

    def test_connect_binds_to_the_key_and_writes_the_persons_own_vault_entry(self):
        open_url, post_form = self.browser()
        said = []
        record = D.connect(self.vault_for, auth="https://auth.test", open_url=open_url, post_form=post_form, say=said.append,
                           environ=self.env, revoke_fn=lambda *a: self.revoked.append(a))
        q = self.asked
        self.assertEqual(q["client_id"], "vector")
        self.assertEqual((q["response_type"], q["code_challenge_method"], q["prompt"]), ("code", "S256", "consent"))
        self.assertEqual(q["scope"], "openid offline_access lab:read ghosts:answer ghosts:send")
        self.assertRegex(q["redirect_uri"], r"^http://127\.0\.0\.1:\d+/vector/callback$")
        self.assertEqual(b64(hashlib.sha256(self.traded["code_verifier"].encode()).digest()), q["code_challenge"])
        entry = self.vaults[SUB].entry
        self.assertEqual(entry["refresh_token"], "rt-1")
        self.assertEqual(entry["jkt"], q["dpop_jkt"])
        self.assertEqual(D.thumbprint(json.loads(entry["dpop_key"])), q["dpop_jkt"], "the key in Vault is the bound one")
        self.assertEqual((entry["sub"], entry["client"], entry["auth"]), (SUB, "vector", "https://auth.test"))
        self.assertEqual(record["vault"], f"secret/personal/{SUB}/vector")
        kept = D.read_record(self.env)
        self.assertEqual(kept["sub"], SUB)
        self.assertNotIn("rt-1", json.dumps(kept), "no secret on this computer")
        self.assertNotIn("dpop_key", kept)
        self.assertFalse(self.revoked)

    def test_an_unbound_token_is_revoked_and_nothing_is_kept(self):
        open_url, post_form = self.browser(bind=False)
        with self.assertRaisesRegex(D.DelegateError, "didn't bind VECTOR's token to its key"):
            D.connect(self.vault_for, auth="https://auth.test", open_url=open_url, post_form=post_form, say=lambda *_: None,
                      environ=self.env, revoke_fn=lambda *a: self.revoked.append(a))
        self.assertEqual(self.revoked, [("https://auth.test", "rt-1")])
        self.assertFalse(self.vaults)
        self.assertIsNone(D.read_record(self.env))

    def test_a_refusal_or_a_foreign_state_grants_nothing(self):
        for kwargs, words in (({"allow": False}, "not granted"), ({"state": "someone-else"}, "isn't this sign-in's")):
            open_url, post_form = self.browser(**kwargs)
            with self.assertRaisesRegex(D.DelegateError, words):
                D.connect(self.vault_for, auth="https://auth.test", open_url=open_url, post_form=post_form, say=lambda *_: None,
                          environ=self.env)
        self.assertFalse(self.vaults)

    def test_scopes_are_at_most_the_clients_and_always_the_required_three(self):
        for scope in ("openid offline_access", "openid offline_access lab:read ghosts:share"):
            with self.assertRaises(D.DelegateError):
                D.connect(self.vault_for, scope=scope, open_url=None, environ=self.env)


class Using(unittest.TestCase):
    def entry(self, key=None):
        key = key or D.new_key()
        return key, {"refresh_token": "rt-1", "dpop_key": json.dumps(key), "jkt": D.thumbprint(key), "sub": SUB, "scope": "openid lab:read",
                     "client": "vector", "auth": "https://auth.test", "connected_at": "2026-12-14T16:00:00Z"}

    def refresher(self, jkt, rotate=True):
        self.refreshes = []

        def refresh(auth, rt):
            self.refreshes.append(rt)
            return {"access_token": jwt({"sub": SUB, "client_id": "vector", "cnf": {"jkt": jkt}}), "expires_in": 900,
                    **({"refresh_token": rt + "+"} if rotate else {})}
        return refresh

    def test_refresh_writes_the_rotated_token_back_and_calls_carry_dpop(self):
        key, entry = self.entry()
        vault = FakeVault(entry)
        d = D.Delegation(vault, refresh_fn=self.refresher(entry["jkt"]))
        h = d.headers("POST", "https://store.test/v1/t/example-co/messages")
        self.assertTrue(h["Authorization"].startswith("DPoP "))
        token = h["Authorization"][5:]
        jkt, _ = verify_proof(h["DPoP"], "POST", "https://store.test/v1/t/example-co/messages", token)
        self.assertEqual(jkt, entry["jkt"])
        self.assertEqual(vault.entry["refresh_token"], "rt-1+")
        d.headers("GET", "https://store.test/v1/me")
        self.assertEqual(self.refreshes, ["rt-1"], "one refresh while the token lasts")
        d.forget()
        d.token()
        self.assertEqual(self.refreshes, ["rt-1", "rt-1+"])

    def test_a_newer_token_written_by_another_holder_is_never_overwritten(self):
        _, entry = self.entry()
        vault = FakeVault(entry)
        real_read = vault.read

        def read_then_someone_rotates():
            got = real_read()
            vault.entry, vault.version = {**entry, "refresh_token": "rt-other"}, vault.version + 1
            return got
        vault.read = read_then_someone_rotates
        D.Delegation(vault, refresh_fn=self.refresher(entry["jkt"])).token()
        self.assertEqual(vault.entry["refresh_token"], "rt-other")

    def test_no_entry_is_revoked_and_a_wrong_key_or_unbound_token_is_refused(self):
        with self.assertRaises(D.Revoked):
            D.Delegation(FakeVault(None)).token()
        _, entry = self.entry()
        other = D.new_key()
        with self.assertRaisesRegex(D.DelegateError, "isn't the one its tokens are bound to"):
            D.Delegation(FakeVault({**entry, "dpop_key": json.dumps(other)}), refresh_fn=self.refresher(entry["jkt"])).token()
        with self.assertRaisesRegex(D.DelegateError, "not bound to VECTOR's key"):
            D.Delegation(FakeVault(entry), refresh_fn=self.refresher(D.thumbprint(other))).token()

    def test_disconnect_revokes_then_deletes(self):
        _, entry = self.entry()
        vault, revoked = FakeVault(entry), []
        said = D.disconnect(vault, revoke_fn=lambda auth, rt: revoked.append((auth, rt)))
        self.assertEqual(revoked, [("https://auth.test", "rt-1")])
        self.assertTrue(vault.deleted)
        self.assertIn("next call as you is refused", said)

        def fails(*_):
            raise D.DelegateError("no")
        vault = FakeVault(entry)
        with self.assertRaisesRegex(D.DelegateError, "Settings → Devices"):
            D.disconnect(vault, revoke_fn=fails)
        self.assertTrue(vault.deleted, "the entry goes either way")
        self.assertIn("nothing to disconnect", D.disconnect(FakeVault(None)))


class CliVaultNeverPutsTheSecretInArgv(unittest.TestCase):
    def test_put_reads_stdin_and_cas(self):
        calls = []

        class Out:
            returncode, stdout, stderr = 0, json.dumps({"data": {"data": {"refresh_token": "rt"}, "metadata": {"version": 4}}}), ""

        def run(args, **kw):
            calls.append((args, kw.get("input")))
            return Out()
        with unittest.mock.patch("shutil.which", return_value="/usr/bin/vault"):
            v = D.CliVault(D.vault_path(SUB), run=run, environ={"PATH": "/usr/bin"})
            self.assertEqual(v.read(), ({"refresh_token": "rt"}, 4))
            v.write({"refresh_token": "secret-rt"}, cas=4)
        args, stdin = calls[-1]
        self.assertEqual(args, ["vault", "kv", "put", "-mount=secret", "-cas=4", f"personal/{SUB}/vector", "-"])
        self.assertNotIn("secret-rt", " ".join(args))
        self.assertEqual(json.loads(stdin), {"refresh_token": "secret-rt"})


class StoreTakesTheDelegation(unittest.TestCase):
    def test_dpop_headers_and_one_retry_after_401(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                seen.append((self.headers.get("Authorization"), self.headers.get("DPoP")))
                body = json.dumps({"schema": G.STORE_SCHEMA, "sub": SUB, "tenants": [{"slug": "example-co", "role": "owner"}]}).encode()
                self.send_response(401 if len(seen) == 1 else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            class Del:
                forgot = 0

                def headers(self, method, url):
                    return {"Authorization": f"DPoP tok{self.forgot}", "DPoP": f"proof-{method}-{urllib.parse.urlsplit(url).path}"}

                def forget(self):
                    self.forgot += 1
            url = f"http://127.0.0.1:{server.server_address[1]}"
            with tempfile.TemporaryDirectory() as empty:
                me = G.Store(url, delegation=Del(), cache=G.Cache(empty, url)).get("/v1/me", cached=False)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(me["tenants"], [{"slug": "example-co", "role": "owner"}])
        self.assertEqual(seen, [("DPoP tok0", "proof-GET-/v1/me"), ("DPoP tok1", "proof-GET-/v1/me")])


class McpServesAsThePerson(unittest.TestCase):
    """`bromigos mcp serve --delegation`: VECTOR's reads in the lab as the person, from their Vault entry."""

    def load(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("bromigos_mcp_bin", str(REPO / "bin" / "bromigos-mcp"))
        spec = importlib.util.spec_from_loader("bromigos_mcp_bin", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod

    def test_the_pod_reads_the_persons_entry_with_its_own_role(self):
        mod = self.load()
        d = mod.delegation_of({"BROMIGOS_DELEGATION_VAULT_ROLE": "vector-delegation-owner", "BROMIGOS_DELEGATION_SUB": SUB,
                               "VAULT_ADDR": "http://vault.test:8200"})
        self.assertIsInstance(d.vault, D.HttpVault)
        self.assertEqual((d.vault.path, d.vault.role, d.vault.addr), (f"personal/{SUB}/vector", "vector-delegation-owner", "http://vault.test:8200"))
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaisesRegex(D.DelegateError, "bromigos vector connect"):
                mod.delegation_of({"XDG_CONFIG_HOME": home})
            D.write_record({"sub": SUB, "jkt": "x" * 43}, {"XDG_CONFIG_HOME": home})
            self.assertIsInstance(mod.delegation_of({"XDG_CONFIG_HOME": home, "PATH": ""}).vault, D.CliVault)


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
