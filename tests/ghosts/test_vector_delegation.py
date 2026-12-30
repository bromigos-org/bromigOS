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
sys.path[:0] = [str(REPO / "lib"), str(HERE), str(REPO / "tools" / "privacy"), str(REPO / "tools" / "release")]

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


class FakeSecurity:
    """Apple's `security`, as far as the keychain store uses it: argv is kept for the test."""

    def __init__(self, deaf=False):
        self.items, self.argv, self.deaf = {}, [], deaf

    def __call__(self, argv, input=None, **_):
        import shlex
        import subprocess
        self.argv.append(argv)

        def done(code, out="", err=""):
            return subprocess.CompletedProcess(argv, code, out, err)
        args = argv[1:]
        if args == ["-i"]:
            if not self.deaf:                   # (it exits 0 either way)
                a = shlex.split(input)
                self.items[a[a.index("-s") + 1], a[a.index("-a") + 1]] = a[a.index("-w") + 1]
            return done(0)
        key = args[args.index("-s") + 1], args[args.index("-a") + 1]
        if key not in self.items:
            return done(44, err="The specified item could not be found in the keychain.")
        if args[0] == "delete-generic-password":
            del self.items[key]
            return done(0)
        return done(0, self.items[key] + "\n")


class OnAMac(unittest.TestCase):
    ENTRY = {"refresh_token": "ory_rt_secret", "dpop_key": '{"d": "private"}', "sub": SUB}

    def test_the_keychain_keeps_the_entry_and_argv_never_holds_it(self):
        security = FakeSecurity()
        kept = D.Keychain(SUB, run=security)
        self.assertEqual(kept.read(), (None, 0))
        self.assertTrue(kept.write(self.ENTRY))
        self.assertEqual(kept.read(), (self.ENTRY, 1))
        self.assertFalse(kept.write({**self.ENTRY, "refresh_token": "older"}, cas=0), "a newer one is never overwritten")
        self.assertTrue(kept.write({**self.ENTRY, "refresh_token": "ory_rt_next"}, cas=1))
        self.assertEqual(kept.read()[0]["refresh_token"], "ory_rt_next")
        (item,) = security.items.values()
        said = json.dumps(security.argv)
        for secret in ("ory_rt_secret", "ory_rt_next", "private", item):
            self.assertNotIn(secret, said)
        kept.delete()
        kept.delete()                           # already gone is fine
        self.assertEqual(kept.read(), (None, 0))

    def test_a_write_the_keychain_did_not_take_is_said(self):
        with self.assertRaisesRegex(D.DelegateError, "didn't take"):
            D.Keychain(SUB, run=FakeSecurity(deaf=True)).write(self.ENTRY)

    def test_a_grant_that_could_not_be_kept_is_revoked(self):
        ended, asked = [], {}

        class Full(FakeVault):
            def write(self, entry, cas=None):
                raise D.DelegateError("no room")

        def post(url, form):
            return 200, {"access_token": jwt({"sub": SUB, "client_id": "vector", "cnf": {"jkt": asked["dpop_jkt"]}}), "refresh_token": "rt-new"}

        def browser(url):
            asked.update(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)))
            back = asked["redirect_uri"] + "?" + urllib.parse.urlencode({"code": "c", "state": asked["state"]})
            threading.Thread(target=lambda: urllib.request.urlopen(back, timeout=10).close(), daemon=True).start()
            return True
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(D.DelegateError, "no room"):
            D.connect(lambda sub: Full(), open_url=browser, say=lambda _: None, post_form=post,
                      revoke_fn=lambda auth, token: ended.append(token), environ={"XDG_CONFIG_HOME": tmp})
        self.assertEqual(ended, ["rt-new"])


class AsThePerson(unittest.TestCase):
    """The tools over a person's delegation (lib/bromigos_mcp.py, `person=True`)."""

    def setUp(self):
        import bromigos_mcp as T
        self.T = T
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        case = self

        class Store:
            host, retries = "store.test", 0

            def __init__(self):
                self.items, self.sent, self.outcome, self.line = [], [], None, None

            def fresh(self):
                pass

            def get(self, path, params=None, cached=True):
                if path == "/v1/tracker":
                    return {"items": list(self.items)}
                return {"items": [{"id": "dir_1", "outcome": self.outcome, "answers": [{"text": "the fleet did not take it"}],
                                   **({"line": self.line} if self.line else {})}] if self.outcome else []}

            def send(self, method, path, body, timeout=None, headers=None):
                self.sent.append((path, body))
                if path.endswith("/direction"):
                    case.filed(body)
                return {"status": "queued", "direction_id": "dir_1"}
        self.store = Store()
        self.filed = lambda body: None
        self.tools = T.Tools(lambda: (self.store, {}), environ={"XDG_STATE_HOME": tmp.name}, spawn=lambda work: work(),
                             sleep=lambda s: self.fail("the task should have ended"), person=True, seat="delegation")

    def file(self, **more):
        return self.tools.call("file_ticket", {"company": "example-co", "title": "Name the app", "why": "It is not named.",
                                               "done_when": "It is named.", **more})

    def row(self, ref, **more):
        return {"company": "example-co", "ref": ref, "title": "Name the app", "url": "https://tracker.example/" + ref, **more}

    def task(self, answer):
        return self.tools.call("task", {"task_id": answer["task_id"]})[1]

    def test_a_ticket_goes_through_the_lead_and_is_followed_to_its_item(self):
        self.store.items = [self.row("EX-1")]                                   # an older one of that title
        self.filed = lambda body: self.store.items.extend([dict(self.row("EX-2"), company="other-co"), self.row("EX-3")])
        failed, answer = self.file()
        self.assertFalse(failed, answer)
        self.assertEqual([p for p, _ in self.store.sent], ["/v1/t/example-co/direction"])
        task = self.task(answer)
        self.assertEqual((task["status"], task["result"]["ref"]), ("completed", "EX-3"))

    def test_one_waiting_in_the_intake_is_accepted(self):
        self.filed = lambda body: self.store.items.append(self.row("EX-4", intake=True))
        task = self.task(self.file()[1])
        self.assertEqual(self.store.sent[-1][0], "/v1/t/example-co/intake/EX-4/decide")
        self.assertIn("accepted", task["result"]["intake"])

    def test_what_the_lead_did_not_file_is_said(self):
        self.store.outcome = "kept"
        task = self.task(self.file()[1])
        self.assertEqual(task["status"], "failed")
        self.assertIn("did not take it", task["error"])

    def test_the_stores_own_word_on_it_is_taken(self):
        self.store.outcome, self.store.line = "filed", "Filed EX-12: Name the app."        # before the tracker's copy has it
        task = self.task(self.file()[1])
        self.assertEqual((task["status"], task["result"]["ref"]), ("completed", "EX-12"))
        self.store.outcome, self.store.line = "not_filed", "Not filed: Name the app. Why: tickets are off. Next: no ticket exists."
        task = self.task(self.file(key="another-one")[1])
        self.assertEqual(task["status"], "failed")
        self.assertIn("tickets are off", task["error"])

    def test_one_that_never_reaches_the_tracker_is_not_left_as_queued(self):
        self.store.outcome = "proposing"                    # the lead took it; the company's rules then refused it
        now = [1_800_000_000.0]
        self.tools.clock = self.tools.tasks.clock = lambda: now[0]
        self.tools.sleep = lambda s: now.__setitem__(0, now[0] + s)
        task = self.task(self.file()[1])
        self.assertEqual(task["status"], "failed")
        self.assertIn("not filed", task["error"])

    def test_no_tool_has_a_company_of_its_own(self):
        import private_words
        import privacy_guard
        from test_hygiene import SHAPES, findings
        said = json.dumps(self.T.listed("all", person=True), indent=1)
        self.assertEqual(findings(said, privacy_guard.rules() + SHAPES, private_words.Finder()), [], "a private name in what a client is told")
        self.assertNotIn("such as bromigos", said)
        failed, answer = self.tools.call("file_ticket", {"title": "Name the app", "why": "It is not.", "done_when": "It is."})
        self.assertTrue(failed, "a write names its company")
        self.assertIn("company", answer["error"])
        self.assertEqual(self.store.sent, [])

    def test_the_seats_own_tools_are_neither_listed_nor_answered(self):
        names = {t["name"] for t in self.T.listed("all", person=True)}
        self.assertFalse(names & set(self.T.SEAT_ONLY))
        act = next(t for t in self.T.listed("entry", person=True) if t["name"] == "act")
        self.assertFalse(set(act["inputSchema"]["properties"]["tool"]["enum"]) & set(self.T.SEAT_ONLY))
        for name in self.T.SEAT_ONLY:
            for asked in ({"arguments": {"company": "example-co"}}, {"describe": True}):
                failed, answer = self.tools.call("act", {"tool": name, **asked})
                self.assertEqual((failed, "definition" in answer), (True, False), (name, asked))
        for whole in (("lab", {"company": "example-co", "what": "apps"}), ("documents", {"company": "example-co"})):       # nothing missing: refused for whose it is
            self.assertTrue(self.tools.call(*whole)[0])
            self.assertTrue(self.tools.call("act", {"tool": whole[0], "arguments": whole[1]})[0])
        self.assertFalse(self.tools.call("act", {"tool": "file_ticket", "describe": True})[0], "one a person has is described")
        self.assertEqual(self.store.sent, [])
        self.assertEqual({"meetings", "meeting", "documents", "document", "files_report", "archive_plan", "ticket", "lab", "label_item", "set_priority",
                          "link_issue", "comment", "reword_ticket", "remember", "recall"},
                         set(self.T.SEAT_ONLY), "every tool on a seat's route: a new one is added here on purpose")
        source = (REPO / "lib" / "bromigos_mcp.py").read_text()
        self.assertEqual(source.count("/seat/"), source.count("/seat/read") + source.count("/seat/tracker") + source.count("/seat/memory"), "a new kind of seat route")
        self.assertTrue(set(self.T.SEAT_ONLY) <= {t["name"] for t in self.T.listed("all")}, "the seat still has them")

    def test_a_delegation_asks_for_a_builder_and_the_store_decides(self):
        """Since the owner's decision of 17 December: served, with `evidence` from a verified device the store's to judge
        (tests/ghosts/test_builders.py, Evidence)."""
        asks = {"start_builder", "steer_builder", "stop_builder", "queue_pr"}
        self.assertEqual(set(self.T.BUILDER_ASKS), asks)
        names = {t["name"] for t in self.T.listed("all", person=True)}
        act = next(t for t in self.T.listed("entry", person=True) if t["name"] == "act")
        self.assertTrue(asks <= names and asks <= set(act["inputSchema"]["properties"]["tool"]["enum"]))
        for name in asks:
            self.assertIn("evidence", self.T.PERSON_TOOLS[name][2]["properties"])
        failed, _ = self.tools.call("start_builder", {"company": "example-co", "card": "EXA-7",
                                                      "evidence": {"room": "!r00m:chat.example.org", "event_id": "$ev"}})
        self.assertFalse(failed)
        self.assertEqual([p for p, _ in self.store.sent], ["/v1/t/example-co/builders"])

if __name__ == "__main__":
    unittest.main()
