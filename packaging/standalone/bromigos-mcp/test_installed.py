"""The whole of the standalone bromigos-mcp, as a person uses it: connect, check, a ghost's MCP session, disconnect.

    BROMIGOS_MCP=~/.local/bin/bromigos-mcp python3 test_installed.py

Against a stand-in account system and session store on the loopback; the store checks every DPoP proof as the
real one does. On a Mac the grant goes into the real login keychain (mcp-standalone.yml gives the test one of
its own); elsewhere a stand-in `vault` command keeps it. Needs python-cryptography."""
import base64
import hashlib
import http.server
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
import zlib

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "lib"), str(REPO / "tests" / "ghosts")]
import bromigos_delegate as D  # noqa: E402
from test_vector_delegation import jwt, verify_proof  # noqa: E402

MCP = os.environ["BROMIGOS_MCP"]
SUB = "TestOwner00000000000000001"
MAC = sys.platform == "darwin"
FROZEN = (pathlib.Path(MCP).resolve().parent / "_internal").is_dir()
FAKE_VAULT = '''#!/usr/bin/env python3
import json, os, sys
path = os.environ["FAKE_VAULT"]
kept = json.load(open(path)) if os.path.exists(path) else None
verb = sys.argv[1:3]
if verb == ["kv", "get"]:
    if not kept:
        sys.exit(print("No value found", file=sys.stderr) or 2)
    print(json.dumps({"data": {"data": kept["entry"], "metadata": {"version": kept["version"]}}}))
elif verb == ["kv", "put"]:
    version = kept["version"] if kept else 0
    cas = [a for a in sys.argv if a.startswith("-cas=")]
    if cas and int(cas[0][5:]) != version:
        sys.exit(print("check-and-set parameter did not match", file=sys.stderr) or 2)
    json.dump({"entry": json.load(sys.stdin), "version": version + 1}, open(path, "w"))
else:
    os.remove(path)
'''


class World(http.server.BaseHTTPRequestHandler):
    """auth.<…> and the session store, on one port."""

    def log_message(self, *args):
        pass

    def answer(self, status, body, **headers):
        raw = json.dumps(body).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def tokens(self, jkt):
        w = self.server
        w.count += 1
        w.refresh, w.access = f"ory_rt_{w.count}_{'r' * 80}", jwt({"sub": SUB, "client_id": "vector", "cnf": {"jkt": jkt}, "n": w.count})
        return self.answer(200, {"access_token": w.access, "refresh_token": w.refresh, "expires_in": 900, "scope": " ".join(D.SCOPES)})

    def do_GET(self):  # noqa: N802
        w, url = self.server, urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/.well-known/openid-configuration":
            return self.answer(200, {})
        if url.path == "/oauth2/auth":
            w.asked = q
            back = {"error": "access_denied", "error_description": "not allowed"} if w.decline else {"code": "the-code"}
            return self.answer(303, {}, Location=q["redirect_uri"] + "?" + urllib.parse.urlencode({**back, "state": q["state"]}))
        if not self.person() or self.stranger():
            return None
        if url.path == "/v1/me":
            return self.answer(200, {"schema": 1, "sub": SUB, "tenants": [{"slug": "example-co", "role": "owner"}, {"slug": "other-co", "role": "member"}]})
        if url.path == "/v1/tracker":
            return self.answer(200, {"schema": 1, "items": w.items})
        if url.path.endswith("/sessions"):
            return self.answer(200, {"schema": 1, "sessions": []})
        if url.path.endswith("/directions"):
            return self.answer(200, {"schema": 1, "items": []})
        return self.answer(404, {"error": {"code": "not_found", "message": "no such thing"}})

    def stranger(self):
        """The store's answer about a company the person is no member of: as if it weren't there."""
        parts = self.path.split("/")
        if parts[2] != "t" or parts[3] in ("example-co", "other-co"):
            return False
        self.server.knocked.append(self.path)
        self.answer(404, {"error": {"code": "not_found", "message": "not found"}})
        return True

    def person(self):
        """The store's check: a DPoP token bound to the key that signed this very request."""
        w, auth = self.server, self.headers.get("Authorization") or ""
        try:
            assert auth == f"DPoP {w.access}", "not the live token"
            jkt, claims = verify_proof(self.headers["DPoP"], self.command, f"http://{self.headers['Host']}{self.path}", w.access)
            assert jkt == w.asked["dpop_jkt"] and claims["jti"] not in w.seen, "another key, or a proof used twice"
            w.seen.add(claims["jti"])
            return True
        except Exception as e:  # noqa: BLE001
            self.answer(401, {"error": {"code": "unauthorized", "message": str(e)}})
            return False

    def do_POST(self):  # noqa: N802
        w, raw = self.server, self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if self.path == "/oauth2/token":
            q = dict(urllib.parse.parse_qsl(raw))
            if q["grant_type"] == "authorization_code":
                made = base64.urlsafe_b64encode(hashlib.sha256(q["code_verifier"].encode()).digest()).rstrip(b"=").decode()
                assert made == w.asked["code_challenge"] and q["redirect_uri"] == w.asked["redirect_uri"]
            elif q["refresh_token"] != w.refresh:
                return self.answer(400, {"error": "invalid_grant"})
            return self.tokens(w.asked["dpop_jkt"])
        if self.path == "/oauth2/revoke":
            w.revoked.append(dict(urllib.parse.parse_qsl(raw))["token"])
            w.refresh = w.access = None
            return self.answer(200, {})
        if not self.person() or self.stranger():
            return None
        body = json.loads(raw)
        w.writes.append((self.path, body))
        company = self.path.split("/")[3]
        if self.path.endswith("/direction"):
            title = re.search(r"^Title: (.+)$", body["text"], re.M).group(1)
            w.items.append({"company": company, "tracker": "plane", "project": "EX", "ref": f"EX-{len(w.items) + 1}", "title": title,
                            "state": "Backlog", "url": "https://tracker.example/EX-1"})
            return self.answer(202, {"schema": 1, "status": "queued", "direction_id": "dir_1", "at": "2026-12-16T00:00:00Z"})
        return self.answer(403, {"error": {"code": "needs_person", "message": "a reserved request is the person's"}, "step": "answer it"})


class Server(http.server.ThreadingHTTPServer):
    server_bind = D._Loopback.server_bind


class Installed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config, self.state = os.path.join(tmp.name, "config"), os.path.join(tmp.name, "state")
        w = self.world = Server(("127.0.0.1", 0), World)
        w.count, w.items, w.writes, w.revoked, w.knocked, w.seen, w.decline, w.refresh, w.access = 0, [], [], [], [], set(), False, None, None
        threading.Thread(target=w.serve_forever, daemon=True).start()
        self.addCleanup(w.server_close)
        self.addCleanup(w.shutdown)
        self.url = f"http://127.0.0.1:{w.server_port}"
        tools = os.path.join(tmp.name, "tools")
        os.makedirs(tools)
        with open(os.path.join(tools, "vault"), "w") as f:
            f.write(FAKE_VAULT)
        os.chmod(os.path.join(tools, "vault"), 0o755)
        self.env = {**os.environ, "XDG_CONFIG_HOME": self.config, "XDG_STATE_HOME": self.state, "XDG_CACHE_HOME": os.path.join(tmp.name, "cache"),
                    "BROMIGOS_AUTH_URL": self.url, "BROMIGOS_STORE_URL": self.url, "PATH": tools + os.pathsep + os.environ["PATH"],
                    "FAKE_VAULT": os.path.join(tmp.name, "vault.json")}
        for name in ("http_proxy", "HTTP_PROXY", "BROMIGOS_TOKEN"):
            self.env.pop(name, None)
        self.tmp = tmp.name
        self.addCleanup(lambda: MAC and subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", D.Keychain.SERVICE, "-a", SUB], capture_output=True))

    def run_mcp(self, *args, **env):
        return subprocess.run([MCP, *args], env={**self.env, **env}, capture_output=True, text=True, timeout=90)

    def connect(self, *args):
        """`connect`, with the person's browser played here: the page it names, and Allow."""
        p = subprocess.Popen([MCP, "connect", "--no-browser", *args], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        said = ""
        for line in p.stdout:
            said += line
            if line.strip().startswith(self.url):
                with urllib.request.urlopen(line.strip(), timeout=30) as r:
                    self.page = r.read().decode()
        err = p.stderr.read()
        p.stdout.close()
        p.stderr.close()
        return p.wait(30), said, err

    def kept(self):
        if MAC:
            return D.Keychain(SUB).read()[0]
        path = pathlib.Path(self.env["FAKE_VAULT"])
        return json.loads(path.read_text())["entry"] if path.exists() else None

    def test_from_connect_to_disconnect(self):
        none = self.run_mcp("check", "--delegation")
        self.assertEqual(none.returncode, 3, none.stderr)
        self.assertIn("connect", none.stderr)

        code, said, err = self.connect()
        self.assertEqual(code, 0, said + err)
        self.assertIn("VECTOR acts as you", self.page)
        entry = self.kept()
        self.assertEqual((entry["sub"], entry["refresh_token"]), (SUB, self.world.refresh))
        # Nothing secret in what it said, nor in any file it wrote (the stand-in Vault's own apart).
        secrets = [entry["refresh_token"], json.loads(entry["dpop_key"])["d"]]
        files = "".join(p.read_text(errors="replace") for p in pathlib.Path(self.tmp).rglob("*") if p.is_file() and p.name != "vault.json")
        for secret in secrets:
            self.assertNotIn(secret, said + err + files)

        at = time.monotonic()
        again = self.run_mcp("connect")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("Connected already", again.stdout)
        self.assertLess(time.monotonic() - at, 30)

        both = self.run_mcp("check", "--delegation", "--companies", "example-co,other-co")
        self.assertEqual(both.returncode, 0, both.stdout + both.stderr)
        self.assertIn("example-co: owner, readable", both.stdout)
        self.assertIn("other-co: member, readable", both.stdout)
        self.assertEqual(self.run_mcp("check", "--delegation", "--companies", "absent-co").returncode, 1)

        self.session()

        live = self.world.refresh
        out = self.run_mcp("disconnect")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.world.revoked, [live])
        self.assertIsNone(self.kept())
        self.assertEqual(self.run_mcp("check", "--delegation").returncode, 3)

    def session(self):
        """What ghost does: start the server on stdio, list, act in one company."""
        p = subprocess.Popen([MCP, "serve", "--delegation"], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(line) for line in p.stdout], daemon=True).start()
        ids = iter(range(1, 100))

        def ask(method, **params):
            i = next(ids)
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n")
            while True:
                got = json.loads(lines.get(timeout=60))
                if got.get("id") == i:
                    self.assertNotIn("error", got, got)
                    return got["result"]

        def act(tool, **arguments):
            got = ask("tools/call", name="act", arguments={"tool": tool, "arguments": arguments})
            return got.get("isError", False), got["structuredContent"]

        try:
            hello = ask("initialize", protocolVersion="2025-11-25", capabilities={}, clientInfo={"name": "ghost", "version": "0"})
            self.assertIn("acting as the person", hello["instructions"])
            p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            tools = {t["name"]: t for t in ask("tools/list")["tools"]}
            self.assertEqual(set(tools), {"flow", "search", "read", "act"})
            self.assertTrue(tools["flow"]["annotations"]["readOnlyHint"] and tools["search"]["annotations"]["readOnlyHint"])
            allowed = tools["act"]["inputSchema"]["properties"]["tool"]["enum"]
            self.assertIn("file_ticket", allowed)
            self.assertFalse({"label_item", "set_priority", "link_issue", "meetings", "document"} & set(allowed))

            bad, got = act("file_ticket", company="other-co", title="The sign-in page names the app", why="People ask which app it is.",
                           done_when="The page shows the app's name.", size="small")
            self.assertFalse(bad, got)
            (path, body), = self.world.writes
            self.assertEqual(path, "/v1/t/other-co/direction")     # the company it named, and no other
            self.assertEqual(body["text"], "Please file this as a proposal (from VECTOR).\nTitle: The sign-in page names the app\n"
                                           "Why: People ask which app it is.\nDone when: The page shows the app's name.\nSize: small")
            task = got["answer"]["task_id"]
            for _ in range(60):
                bad, got = act("task", task_id=task)
                if got["answer"]["status"] != "working":
                    break
                time.sleep(0.5)
            self.assertEqual((got["answer"]["status"], got["answer"]["result"]["ref"], got["answer"]["result"]["company"]),
                             ("completed", "EX-1", "other-co"), got)

            # A company the person is no member of: nothing of it comes back, and nothing goes to another instead.
            for tool, more in (("pages", {}), ("sessions", {}), ("tell_lead", {"text": "hello"}),
                               ("file_ticket", {"title": "Not here", "why": "No member.", "done_when": "Never."})):
                before = len(self.world.writes)
                bad, got = act(tool, company="not-mine", **more)
                self.assertTrue(bad, (tool, got))
                self.assertEqual(got["status"], 404)
                self.assertEqual(len(self.world.writes), before)
            self.assertTrue(self.world.knocked)
            self.assertNotIn("not-mine", json.dumps(ask("tools/call", name="act", arguments={"tool": "seat", "arguments": {}})))

            bad, got = act("run_job", company="example-co", job="nightly")
            self.assertTrue(bad, got)
            self.assertIn("a reserved request is the person's", json.dumps(got))     # what the store refuses stays refused
        finally:
            p.stdin.close()
            p.wait(30)
            p.stdout.close()

    def test_it_comes_with_nobodys_addresses_companies_or_accounts(self):
        bare = {k: v for k, v in self.env.items() if not k.startswith("BROMIGOS_")}
        p = subprocess.run([MCP, "check", "--delegation"], env=bare, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(p.returncode, 0)                # no account of anyone's to fall back to
        self.connect()
        bare["BROMIGOS_AUTH_URL"] = self.url
        p = subprocess.run([MCP, "check", "--delegation"], env=bare, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("address isn't set", p.stdout + p.stderr)         # nor a session store of anyone's
        if FROZEN:
            seat = subprocess.run([MCP, "check", "--seat", "someone"], env=self.env, capture_output=True, text=True, timeout=60)
            self.assertEqual(seat.returncode, 2)
            self.assertIn("as no seat", seat.stderr)
            folder = pathlib.Path(MCP).resolve().parent
            # An address only a lab's own network knows: an internal suffix, a tailnet name, a private IPv4.
            private = re.compile(rb"https?://[a-z0-9.-]+\.(?:local|lan|internal|home)\b|\b[a-z0-9-]+\.ts\.[a-z0-9-]+\.(?:org|net)\b"
                                 rb"|https?://(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d|[a-z0-9.]+@bromigos\.org", re.I)
            for path in folder.rglob("*"):
                if path.is_file():
                    self.assertIsNone(private.search(path.read_bytes()), path)
            # The program's own modules are compressed inside it.
            raw, seen = pathlib.Path(MCP).read_bytes(), b""
            for m in re.finditer(rb"\x78[\x01\x9c\xda]", raw):
                try:
                    inside = zlib.decompressobj().decompress(raw[m.start():m.start() + 4_000_000])
                except zlib.error:
                    continue
                seen += inside if b"auth.bromigos.org" in inside else b""
                self.assertIsNone(private.search(inside), "a private address is inside the program")
            self.assertIn(b"auth.bromigos.org", seen, "the modules were really read")

    def test_declined_and_unreachable_have_their_own_codes_and_keep_nothing(self):
        self.world.decline = True
        code, said, err = self.connect()
        self.assertEqual(code, 3, said + err)
        self.assertIsNone(self.kept())
        gone = self.run_mcp("connect", "--no-browser", BROMIGOS_AUTH_URL="http://127.0.0.1:9")
        self.assertEqual(gone.returncode, 4, gone.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
