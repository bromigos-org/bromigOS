"""`bromigos context export --memories` and `import`: VECTOR's memories (this computer's store and his
space in the homelab's ECHOMANCER) out as org.bromigos/memories.jsonl and memories.md, and filed again
in his ECHOMANCER space through its gate.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_context_memories.py

Gate below is a stand-in for the gnosis-gate, the small proxy in front of ECHOMANCER. The gate's own
code lives in the private homelab repository, which this test can't read, and no response from the live
gate is recorded here. So each rule of the stand-in names the real callers' code it is taken from:

  routes     only what the callers use: POST /v1/memories/list and POST /v1/memories
             (homelab/lib/bromigos_homelab/adapters/misc.py:250 and :265; homelab/vector/homelab_gnosis.py:114
             and :224). A route the gate doesn't pass is refused: it passes only add, search, list, context
             and delete (homelab/vector/homelab_gnosis.py:9). Search, context and delete are real routes this
             command never calls, so the stand-in doesn't serve them.
  tokens     the read token (auth_ref) reads VECTOR's own space; the write token (write_auth_ref) adds, lists
             and deletes in it (homelab/vector/homelab_gnosis.py:9-10). A missing or wrong token, or the
             read token on a write, is refused.
  scope      VECTOR's own space only (homelab/vector/homelab_gnosis.py:9, "own space only"): the scope the
             adapter sends (adapters/misc.py:237-239: the source's tenant, space vector, agent vector, user
             operator, private_user). Any other scope is refused.
  add body   the text as messages[0].content (adapters/misc.py:265-267, homelab_gnosis.py:224-226) or as
             content (the public vector repository's holo/vector/act.py:261 and tools/kb-sync.py:317, at
             commit 7a8b4816523e, read 2026-12-25). A body with neither is refused.
  answers    list: {results: [{memory_id, content, metadata: {kind}}], total} (adapters/misc.py:250-257,
             homelab_gnosis.py:114-133); add: {results: [{memory_id}]} (homelab_gnosis.py:227).

The status codes (401, 403, 404, 422) are the stand-in's choice: the adapter treats any HTTP error the
same way (an urllib HTTPError), so the command's behaviour doesn't depend on them. The same gate's
stand-in in desktop/tests/test_memory.py:118 uses the same shapes. The live gate was not called from here.
"""
import http.server
import json
import pathlib
import sqlite3
import sys
import threading
import zipfile
from unittest import mock

import test_context as TC
from test_ghosts import REPO, G  # noqa: F401

import bromigos_context as C

sys.path.append(str(REPO / "homelab" / "lib"))
from bromigos_homelab import config as HC  # noqa: E402

KEY = "sk-ant-" + "q" * 30
READ, WRITE = "read-" + "r" * 8, "write-" + "w" * 8


class Gate(http.server.BaseHTTPRequestHandler):
    def _send(self, code, doc):
        b = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _doc(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return None

    def _own_scope(self, d):
        s = (d or {}).get("scope") or {}
        return (s.get("tenant_id"), s.get("space_id"), s.get("agent_id"), s.get("user_id"), s.get("visibility")) == \
            ("home", "vector", "vector", "operator", "private_user")

    def do_POST(self):
        srv, d = self.server, self._doc()
        srv.calls.append((self.path, self.headers.get("Authorization"), d))
        token = self.headers.get("Authorization")
        if self.path == "/v1/memories/list":
            if token not in (f"Bearer {READ}", f"Bearer {WRITE}"):
                return self._send(401, {"error": "token"})
            if not self._own_scope(d):
                return self._send(403, {"error": "scope"})
            if not isinstance(d.get("page"), int) or not isinstance(d.get("page_size"), int):
                return self._send(422, {"error": "page"})
            ids = sorted(srv.notes)
            page, size = d["page"], d["page_size"]
            rows = [{"memory_id": i, "content": srv.notes[i][0], "metadata": {"kind": srv.notes[i][1]}}
                    for i in ids[(page - 1) * size:page * size]]
            return self._send(200, {"results": rows, "total": len(ids)})
        if self.path == "/v1/memories":
            if token != f"Bearer {WRITE}":
                return self._send(401, {"error": "token"})
            if not self._own_scope(d):
                return self._send(403, {"error": "scope"})
            msgs = d.get("messages")
            text = None
            if isinstance(msgs, list) and msgs and isinstance(msgs[0], dict) and isinstance(msgs[0].get("content"), str):
                text = msgs[0]["content"]
            elif isinstance(d.get("content"), str):
                text = d["content"]
            if not text:
                return self._send(422, {"error": "messages or content"})
            if srv.refuse_writes:
                return self._send(422, {"error": "refused"})
            srv.n += 1
            srv.notes[f"m{srv.n:03d}"] = (text, (d.get("metadata") or {}).get("kind", "note"))
            return self._send(200, {"results": [{"memory_id": f"m{srv.n:03d}"}]})
        return self._send(404, {"error": "route"})

    def log_message(self, *_):
        pass


skill = TC.skill


class ContextMemoriesTest(TC.Base):
    put = TC.ContextTest.put
    cli = TC.ContextTest.cli

    def setUp(self):
        super().setUp()
        self.home = self.root / "home"
        self.gate = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gate)
        self.gate.notes = {"m001": ("the lab has 4 GPUs", "fact"), "m002": (f"his key is {KEY}", "fact")}
        self.gate.n, self.gate.calls, self.gate.refuse_writes = 100, [], False
        threading.Thread(target=self.gate.serve_forever, daemon=True).start()
        self.homelab = self.root / "config" / "bromigos" / "homelab.toml"
        self.homelab.write_text(f'[[source]]\nname = "gnosis"\ntype = "gnosis"\n'
                                f'endpoint = "http://127.0.0.1:{self.gate.server_port}"\n'
                                'auth_ref = "@env:GNOSIS_READ"\nwrite_auth_ref = "@env:GNOSIS_WRITE"\ntenant = "home"\n')
        extra = [mock.patch.object(HC, "USER", str(self.homelab)),
                 mock.patch.object(HC, "PANELS_DIR", str(self.root / "no-panels")),
                 mock.patch.dict("os.environ", {"GNOSIS_READ": READ, "GNOSIS_WRITE": WRITE})]
        for p in extra:
            p.start()
        self.patches += extra
        db = self.home / ".local" / "share" / "bromigos" / "vector-memory.sqlite"
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, content TEXT NOT NULL, kind TEXT, created REAL, emb BLOB)")
            conn.execute("INSERT INTO notes (content, kind, created) VALUES ('tea, not coffee', 'preference', 1790000000)")
        conn.close()

    def tearDown(self):
        self.gate.shutdown()
        self.gate.server_close()
        super().tearDown()

    def exported(self, out):
        lines = (out / "org.bromigos" / "memories.jsonl").read_text().splitlines()
        return [json.loads(x) for x in lines]

    def test_export_writes_memories_jsonl_and_markdown_with_secrets_masked(self):
        out = self.root / "bundle"
        code, stdout, stderr = self.cli("export", "--out", str(out), "--memories")
        self.assertEqual(code, 0, stderr)
        rows = self.exported(out)
        self.assertEqual([r["content"] for r in rows][:2], ["tea, not coffee", "the lab has 4 GPUs"])
        self.assertEqual(rows[0]["kind"], "preference")
        self.assertEqual(rows[0]["created"], "2026-09-21T14:13:20Z")
        self.assertNotIn(KEY, (out / "org.bromigos" / "memories.jsonl").read_text())
        md = (out / "memories.md").read_text()
        self.assertTrue(md.startswith("# Memories\n"))
        self.assertIn("- the lab has 4 GPUs", md)
        self.assertNotIn(KEY, md)
        ext = json.loads((out / "plugin.json").read_text())["extensions"]["org.bromigos"]
        self.assertEqual(ext["memories"], {"file": "org.bromigos/memories.jsonl", "readable": "memories.md", "count": 3})
        self.assertIn("Memories: 3 (this computer's and ECHOMANCER's)", stdout)
        listed = [c for c in self.gate.calls if c[0] == "/v1/memories/list"]
        self.assertEqual(listed[0][1], f"Bearer {READ}")          # read with the read token

    def test_export_without_the_flag_carries_no_memories(self):
        out = self.root / "bundle"
        code, stdout, _ = self.cli("export", "--out", str(out))
        self.assertEqual(code, 0)
        self.assertFalse((out / "memories.md").exists())
        self.assertFalse((out / "org.bromigos" / "memories.jsonl").exists())
        self.assertIn("add --memories", stdout)
        self.assertEqual(self.gate.calls, [])

    def test_import_files_the_memories_again_in_vectors_space_once(self):
        self.put(self.home / ".agents" / "skills" / "notes" / "SKILL.md", skill("notes"))
        bundle = self.root / "ctx.zip"
        self.assertEqual(self.cli("export", "--out", str(bundle), "--memories")[0], 0)
        self.assertIn("my-context/org.bromigos/memories.jsonl", zipfile.ZipFile(bundle).namelist())
        self.assertIn("my-context/memories.md", zipfile.ZipFile(bundle).namelist())
        # A new homelab: ECHOMANCER has nothing of VECTOR's yet.
        self.gate.notes.clear()
        code, stdout, stderr = self.cli("import", str(bundle), "--check")
        self.assertEqual(code, 0, stderr)
        self.assertIn("Memories: 3 would be filed in VECTOR's ECHOMANCER space, 0 there already", stdout)
        self.assertEqual(self.gate.notes, {})
        code, stdout, stderr = self.cli("import", str(bundle), "--json")
        self.assertEqual(code, 0, stderr)
        doc = json.loads(stdout)
        self.assertEqual((doc["memories"]["restored"], doc["memories"]["kept"]), (3, 0))
        filed = sorted(self.gate.notes.values())
        self.assertIn(("tea, not coffee", "preference"), filed)
        self.assertIn(("the lab has 4 GPUs", "fact"), filed)
        self.assertEqual(len(filed), 3)
        writes = [c for c in self.gate.calls if c[0] == "/v1/memories"]
        self.assertTrue(all(c[1] == f"Bearer {WRITE}" and c[2]["infer"] is False for c in writes))
        self.assertTrue(all(c[2]["scope"]["user_id"] == "operator" and c[2]["scope"]["space_id"] == "vector" for c in writes))
        # Again: nothing is filed twice.
        code, stdout, _ = self.cli("import", str(bundle))
        self.assertEqual(code, 0)
        self.assertIn("Memories: 0 filed in VECTOR's ECHOMANCER space, 3 there already", stdout)
        self.assertEqual(len(self.gate.notes), 3)

    def test_import_without_echomancer_leaves_the_memories_out_and_says_so(self):
        out = self.root / "bundle"
        self.assertEqual(self.cli("export", "--out", str(out), "--memories")[0], 0)
        self.homelab.write_text("")
        code, stdout, _ = self.cli("import", str(out))
        self.assertEqual(code, 1)
        self.assertIn("Memories left out: your homelab has no ECHOMANCER", stdout)

    def test_a_refusing_or_silent_gate(self):
        out = self.root / "bundle"
        self.assertEqual(self.cli("export", "--out", str(out), "--memories")[0], 0)
        self.gate.notes.clear()
        self.gate.refuse_writes = True
        code, stdout, _ = self.cli("import", str(out))
        self.assertEqual(code, 1)
        self.assertIn("ECHOMANCER refused a memory (HTTP 422) after 0", stdout)
        self.gate.shutdown()
        self.gate.server_close()
        code, _, stderr = self.cli("export", "--out", str(self.root / "again"), "--memories")
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("didn't answer", stderr)
        code, _, stderr = self.cli("import", str(out))
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("no memory was filed", stderr)
        self.gate = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gate)     # for tearDown
        threading.Thread(target=self.gate.serve_forever, daemon=True).start()

    def test_the_stand_in_refuses_what_the_gate_refuses(self):
        import urllib.error
        import urllib.request
        base = f"http://127.0.0.1:{self.gate.server_port}"

        def post(path, body, token):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                e.close()
                return e.code
        own = {"tenant_id": "home", "space_id": "vector", "agent_id": "vector", "user_id": "operator", "visibility": "private_user"}
        msg = [{"role": "user", "content": "x"}]
        self.assertEqual(post("/v1/memories", {"scope": own, "messages": msg}, READ), 401)
        self.assertEqual(post("/v1/memories", {"scope": dict(own, space_id="ops"), "messages": msg}, WRITE), 403)
        self.assertEqual(post("/v1/memories", {"scope": own}, WRITE), 422)
        self.assertEqual(post("/v1/memories", {"scope": own, "messages": []}, WRITE), 422)
        self.assertEqual(post("/v1/memories", {"scope": own, "content": ""}, WRITE), 422)
        self.assertEqual(post("/v1/memories", {"scope": dict(own, tenant_id="other"), "messages": msg}, WRITE), 403)
        self.assertEqual(post("/v1/memories/list", {"scope": dict(own, user_id="someone"), "page": 1, "page_size": 10}, READ), 403)
        self.assertEqual(post("/v1/memories/list", {"scope": own}, READ), 422)
        self.assertEqual(post("/v1/tenants", {"scope": own}, WRITE), 404)
        # what the real callers send is taken: messages (adapters/misc.py:265) and content (vector's act.py:261)
        self.assertEqual(post("/v1/memories", {"scope": own, "messages": msg, "infer": False}, WRITE), 200)
        self.assertEqual(post("/v1/memories", {"scope": own, "content": "y", "infer": False}, WRITE), 200)
        self.assertEqual(post("/v1/memories/list", {"scope": own, "page": 1, "page_size": 10}, WRITE), 200)
        self.assertEqual(post("/v1/memories/list", {"scope": own, "page": 1, "page_size": 10}, "nope"), 401)
        self.assertEqual(post("/v1/other", {"scope": own}, WRITE), 404)

    def test_bundle_memories_skips_what_is_not_a_memory(self):
        data = b'{"content": "a", "kind": "fact"}\nnot json\n{"kind": "fact"}\n{"content": "a"}\n{"content": "b", "kind": "Bad Kind"}\n'
        rows, skipped = C.bundle_memories({"files": {C.MEMORIES: data}})
        self.assertEqual(rows, [{"content": "a", "kind": "fact"}, {"content": "b", "kind": "note"}])
        self.assertEqual(skipped, 2)
        self.assertEqual(C.bundle_memories({"files": {}}), ([], 0))
