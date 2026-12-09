"""`bromigos mcp`, the coordinator's MCP server (docs/coordinator-mcp.md): each tool against a stand-in
session store, the seat's own sign-in against a stand-in sign-in system, the install into a project's
Claude Code settings, and the program over stdio with the SDK's own client.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_coordinator_mcp.py
"""
import asyncio
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(HERE))

import bromigos_ghosts as G  # noqa: E402
import bromigos_mcp as T  # noqa: E402
import bromigos_seat as S  # noqa: E402
import fake_seat as F  # noqa: E402


def load_bin():
    loader = importlib.machinery.SourceFileLoader("coordinator_mcp", str(REPO / "bin" / "bromigos-mcp"))
    spec = importlib.util.spec_from_loader("coordinator_mcp", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


BIN = load_bin()
try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.store_state = F.StoreState({"seat-token"})
        self.srv, self.url = F.serve(F.StoreHandler, state=self.store_state)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.tmp.cleanup)

    def tools(self, token="seat-token"):
        def make():
            s = G.Store(self.url, token=lambda: token, refresh=lambda used=None: None, cache=G.Cache(self.root / "c", self.url))
            s.offline_ok = False
            return s, {"url": self.url, "company": None}
        return T.Tools(make)

    def call(self, name, args=None, token="seat-token"):
        failed, answer = self.tools(token).call(name, args or {})
        json.dumps(answer)          # every answer is JSON as it is
        return failed, answer

    def asked(self):
        return [(m, p, q) for m, p, q, _t, _b in self.store_state.requests]


class ReadTools(Base):
    def test_every_tool_is_listed_with_a_schema_and_read_only_hints(self):
        listed = BIN.tool_list()
        self.assertEqual([t["name"] for t in listed], list(T.TOOLS))
        for t in listed:
            self.assertEqual(t["inputSchema"]["type"], "object", t["name"])
            self.assertFalse(t["inputSchema"]["additionalProperties"], t["name"])
            self.assertTrue(t["annotations"]["readOnlyHint"], t["name"])
            self.assertFalse(t["annotations"]["openWorldHint"], t["name"])

    def test_seat(self):
        failed, got = self.call("seat")
        self.assertFalse(failed)
        self.assertEqual(got, {"sub": "seat-uid-1", "companies": [{"company": "example-co", "role": "member"}]})

    def test_flow_per_company_and_day(self):
        failed, got = self.call("flow", {"companies": ["example-co"]})
        self.assertFalse(failed, got)
        days = got["companies"]["example-co"]["days"]
        self.assertEqual([(d["date"], d["started"], d["merged"], d["live"]) for d in days],
                         [("2026-12-07", 4, 2, 1), ("2026-12-08", 2, 1, 0)])
        self.assertTrue(days[1]["partial"])
        self.assertEqual(got["companies"]["example-co"]["ghost_merged"], 2)          # the merge with no ghost isn't one
        self.assertEqual(got["stuck_middle"], {"review": 1, "merge": 0, "pin": 2, "roll": 0, "publish": 0, "check": 0})
        self.assertEqual(got["held"][0], {"company": "example-co", "section": "others", "mover": "reviewer",
                                          "waits_for": "Waits for the reviewer", "count": 2})
        self.assertEqual(got["ci_queue"]["runners"][0]["queued"], 7)
        self.assertEqual(sorted((n["kind"], n["count"]) for n in got["needs_a_person"]), [("request", 1), ("stuck", 1)])
        stats = [q for m, p, q in self.asked() if p == "/v1/stats"][0]
        self.assertEqual((stats["companies"], stats["bucket"], stats["days"]), ("example-co", "day", "7"))

    def test_flow_reads_every_company_of_the_seat_by_default(self):
        self.call("flow")
        self.assertEqual([p for m, p, q in self.asked()][:2], ["/v1/me", "/v1/stats"])

    def test_runs_by_ghost_model_and_ticket(self):
        _f, got = self.call("runs", {"company": "example-co"})
        self.assertEqual([r["short_id"] for r in got["runs"]], ["GS-12", "GS-13"])
        self.assertEqual(got["runs"][0]["writer"]["model"], "Claude Opus")
        self.assertEqual([r["short_id"] for r in self.call("runs", {"company": "example-co", "ghost": "ADA"})[1]["runs"]], ["GS-13"])
        self.assertEqual([r["short_id"] for r in self.call("runs", {"company": "example-co", "model": "opus"})[1]["runs"]], ["GS-12"])
        _f, got = self.call("runs", {"company": "example-co", "ticket": "example-co/widgets#34"})
        self.assertEqual([r["short_id"] for r in got["runs"]], ["GS-12"])
        self.assertIn(("GET", "/v1/t/example-co/sessions", {"kind": "fleet_task", "limit": "20"}), self.asked())

    def test_one_run(self):
        failed, got = self.call("run", {"company": "example-co", "ref": "GS-12"})
        self.assertFalse(failed, got)
        a = got["attempts"][0]
        self.assertEqual((a["model"], a["account"], a["outcome"], a["github_run"]), ("claude-opus", "Claude account 1", "succeeded", "7000000001"))
        self.assertEqual(a["tokens"], {"writer": {"input": 1200, "output": 300}})
        self.assertIsNone(got["tokens_note"])
        self.assertEqual(got["where"]["diff"]["open"], "https://github.com/example-co/widgets/pull/35")

    def test_tickets_narrowed_by_words(self):
        _f, got = self.call("tickets", {"q": "importer"})
        self.assertEqual([i["ref"] for i in got["items"]], ["EXA-7"])
        self.assertEqual(self.call("tickets", {"q": "agent-ready"})[1]["count"], 1)
        self.assertEqual(self.call("tickets")[1]["count"], 2)

    def test_channel_general_line_or_goal(self):
        _f, got = self.call("channel", {"company": "example-co"})
        self.assertEqual(got["items"][0]["answers"][0]["text"], "On it")
        self.call("channel", {"company": "example-co", "line": "module:m1"})
        sent = [q for m, p, q in self.asked() if p.endswith("/directions")]
        self.assertEqual(sent, [{"company": "general"}, {"line": "module:m1"}])
        self.assertTrue(self.call("channel", {"company": "example-co", "line": "a", "goal": "O3"})[0])

    def test_needs_you_marks_what_the_system_may_answer(self):
        _f, got = self.call("needs_you")
        by = {r["short_id"]: r for r in got["requests"]}
        self.assertTrue(by["Q-7"]["system_may_answer"])
        self.assertFalse(by["Q-8"]["system_may_answer"])
        self.assertTrue(by["Q-8"]["reserved"])
        _f, one = self.call("request", {"company": "example-co", "ref": "Q-8"})
        self.assertFalse(one["system_may_answer"])
        self.assertEqual(len(one["request"]["options"]), 2)

    def test_sessions_session_transcript_and_notes(self):
        self.assertEqual(len(self.call("sessions", {"company": "example-co"})[1]["sessions"]), 2)
        _f, s = self.call("session", {"company": "example-co", "ref": "GS-12", "events": 2})
        self.assertEqual([e["seq"] for e in s["events"]], [2, 3])
        self.assertEqual(self.call("transcript", {"company": "example-co", "ref": "GS-12"})[1]["lines"][0]["text"], "Reading the ticket.")
        self.assertEqual(self.call("notes", {"company": "example-co", "ref": "GS-12"})[1]["messages"][0]["text"], "tests are green")

    def test_pages_and_one_page(self):
        self.assertEqual(self.call("pages", {"company": "example-co", "q": "flow"})[1]["pages"][0]["page_id"], "pg_abcd1234")
        self.assertEqual(self.call("page", {"company": "example-co", "page_id": "pg_abcd1234"})[1]["version"], 3)
        self.call("page", {"company": "example-co", "page_id": "pg_abcd1234", "live": True})
        self.assertIn("/v1/t/example-co/pages/pg_abcd1234/live", [p for m, p, q in self.asked()])

    def test_usage_says_what_the_store_cannot(self):
        _f, got = self.call("usage", {"companies": ["example-co"]})
        self.assertEqual(got["accounts"]["items"][0]["week"]["used_pct"], 41)
        self.assertEqual(got["jobs_wrote"], {"claude": 4, "gateway": 9, "local": 20})
        self.assertEqual(got["gateway"]["state"], "unavailable")

    def test_doctor_reads_its_session(self):
        _f, got = self.call("doctor", {"company": "example-co"})
        self.assertEqual(got["session"]["title"], "Shift doctor")
        self.assertEqual(got["reports"][-1]["type"], "ghost.report")

    def test_refusals_are_words_never_a_crash(self):
        self.assertEqual(self.call("nope")[1]["error"], "no tool nope")
        failed, got = self.call("runs", {"company": "Not A Slug"})
        self.assertTrue(failed)
        self.assertIn("short name", got["error"])
        failed, got = self.call("runs", {"company": "example-co", "bogus": 1})
        self.assertTrue(failed)
        failed, got = self.call("seat", token="someone-else")
        self.assertTrue(failed)
        self.assertEqual(got.get("status"), 401)


class SeatSignIn(Base):
    def setUp(self):
        super().setUp()
        self.signin = F.SignIn()
        self.auth_srv, self.auth = F.serve(F.SignInHandler, state=self.signin)
        self.addCleanup(self.auth_srv.server_close)
        self.addCleanup(self.auth_srv.shutdown)
        platform = self.root / "platform"
        defs = platform / "identity" / "kratos" / "service-identities"
        defs.mkdir(parents=True)
        (defs / "coordinator.json").write_text(json.dumps({
            "key": "coordinator", "schema_id": "service", "traits": {"email": F.IDENTIFIER, "display_name": "Coordinator"},
            "metadata_public": {}, "password_in_vault": "test/seats/coordinator password"}))
        # a stand-in `vault` that prints the password for that entry alone, and records how it was asked
        bindir = self.root / "bin"
        bindir.mkdir()
        self.vault_log = self.root / "vault.log"
        vault = bindir / "vault"
        entry = "/".join(("test", "seats", "coordinator"))
        asked = f"kv get -mount=secret -field=password {entry}"
        vault.write_text("#!/bin/sh\n"
                         f"echo \"$@\" >> '{self.vault_log}'\n"
                         f"if [ \"$*\" = '{asked}' ]; then echo '{F.PASSWORD}'; exit 0; fi\n"
                         "exit 2\n")
        vault.chmod(vault.stat().st_mode | stat.S_IEXEC)
        self.env = {"PATH": f"{bindir}:{os.environ.get('PATH', '')}", "BROMIGOS_PLATFORM_REPO": str(platform),
                    "BROMIGOS_AUTH_URL": self.auth, "BROMIGOS_ACCOUNT_URL": self.auth,
                    "BROMIGOS_TOKEN": "the-owners-own-token"}

    def test_the_seat_signs_in_with_its_own_password_never_the_owners_token(self):
        seat = S.Seat("coordinator", self.env)
        token = seat.token()
        self.assertEqual(token, self.signin.issued[-1])
        self.assertNotEqual(token, "the-owners-own-token")
        self.assertEqual(self.signin.password_tries, [F.IDENTIFIER])
        self.assertEqual(seat.token(), token)                       # kept in memory: no second sign-in
        self.assertEqual(self.signin.logins, 1)
        self.assertEqual(seat.who(), {"seat": "coordinator", "identifier": F.IDENTIFIER, "password_from": "vault",
                                      "token": "signed in by this process"})

    def test_a_refused_token_is_refreshed_then_used(self):
        seat = S.Seat("coordinator", self.env)
        first = seat.token()
        fresh = seat.refresh(first)
        self.assertNotEqual(fresh, first)
        self.assertEqual(self.signin.logins, 1)                     # refreshed, not signed in again

    def test_through_the_store(self):
        seat = S.Seat("coordinator", self.env)
        self.store_state.tokens = set()
        store = G.Store(self.url, token=seat.token, refresh=seat.refresh, cache=G.Cache(self.root / "c", self.url))
        store.offline_ok = False
        with self.assertRaises(G.Denied):
            store.get("/v1/me", cached=False)
        sent = {t for _m, _p, _q, t, _b in self.store_state.requests}
        self.assertNotIn("the-owners-own-token", sent)
        self.assertEqual(len(sent), 2)                               # its token, then one refreshed: never the owner's

    def test_a_wrong_password_is_refused_in_words(self):
        seat = S.Seat("coordinator", self.env, password=lambda: "wrong")
        with self.assertRaisesRegex(S.SeatError, "password was not taken"):
            seat.token()

    def test_no_definition_no_vault_entry(self):
        env = dict(self.env, BROMIGOS_PLATFORM_REPO=str(self.root / "nowhere"))
        with self.assertRaisesRegex(S.SeatError, "no service identity coordinator"):
            S.Seat("coordinator", env).token()
        defs = self.root / "platform" / "identity" / "kratos" / "service-identities"
        (defs / "other.json").write_text(json.dumps({"key": "other", "traits": {"email": "o@x.invalid"},
                                                     "password_in_vault": "test/seats/other password"}))
        with self.assertRaisesRegex(S.SeatError, "Vault gave no password"):
            S.Seat("other", self.env).token()

    def test_a_fixed_token_is_used_alone(self):
        seat = S.Seat("coordinator", dict(self.env, BROMIGOS_SEAT_TOKEN="fixed"))
        self.assertEqual(seat.token(), "fixed")
        self.assertIsNone(seat.refresh("fixed"))
        self.assertFalse(self.vault_log.exists())


class Install(Base):
    def test_install_keeps_every_other_entry(self):
        project = self.root / "work"
        (project / ".claude").mkdir(parents=True)
        (project / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))
        (project / ".claude" / "settings.local.json").write_text(json.dumps({"env": {"A": "1"}, "enabledMcpjsonServers": ["other"]}))
        env = {"BROMIGOS_PLATFORM_REPO": "/somewhere/platform", "VAULT_CONFIG_PATH": "/somewhere/vault.hcl"}
        self.assertEqual(BIN.install(str(project), "coordinator", None, env), 0)
        mcp_doc = json.loads((project / ".mcp.json").read_text())
        settings = json.loads((project / ".claude" / "settings.local.json").read_text())
        self.assertEqual(set(mcp_doc["mcpServers"]), {"other", "bromigos"})
        entry = mcp_doc["mcpServers"]["bromigos"]
        self.assertEqual(entry["args"], ["serve", "--seat", "coordinator"])
        self.assertEqual(entry["env"], env)
        self.assertEqual(settings["env"], {"A": "1"})
        self.assertEqual(settings["enabledMcpjsonServers"], ["other", "bromigos"])
        self.assertEqual(BIN.install(str(project), "coordinator", None, env), 0)      # again: the same files
        self.assertEqual(json.loads((project / ".mcp.json").read_text()), mcp_doc)
        self.assertEqual(json.loads((project / ".claude" / "settings.local.json").read_text())["enabledMcpjsonServers"], ["other", "bromigos"])


@unittest.skipUnless(HAVE_MCP, "python-mcp isn't installed")
class OverStdio(Base):
    def env(self):
        cfg = self.root / "cfg"
        (cfg / "bromigos").mkdir(parents=True, exist_ok=True)
        (cfg / "bromigos" / "ghosts.toml").write_text(f'url = "{self.url}"\n')
        return dict(os.environ, XDG_CONFIG_HOME=str(cfg), XDG_CACHE_HOME=str(self.root / "cache"), BROMIGOS_SEAT_TOKEN="seat-token",
                    PYTHONPATH=str(REPO / "lib"))

    def test_the_program_over_stdio(self):
        from mcp.client.session import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        async def talk():
            params = StdioServerParameters(command=sys.executable, args=[str(REPO / "bin" / "bromigos-mcp"), "serve"], env=self.env())
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    names = [t.name for t in (await s.list_tools()).tools]
                    res = await s.call_tool("flow", {"companies": ["example-co"]})
                    bad = await s.call_tool("runs", {"company": "BAD"})
                    return names, res, bad
        names, res, bad = asyncio.run(asyncio.wait_for(talk(), 60))
        self.assertEqual(names, list(T.TOOLS))
        self.assertEqual(res.structured_content["companies"]["example-co"]["days"][0]["merged"], 2)
        self.assertEqual(json.loads(res.content[0].text), res.structured_content)
        self.assertTrue(bad.is_error)

    def test_both_protocol_eras(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {},
                "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "0"}}

        def session(*requests):
            p = subprocess.Popen([sys.executable, str(REPO / "bin" / "bromigos-mcp")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, env=self.env())
            got = {}
            try:
                for r in requests:
                    p.stdin.write(json.dumps(r) + "\n")
                    p.stdin.flush()
                    while "id" in r and r["id"] not in got:
                        line = p.stdout.readline()
                        if not line:
                            break
                        m = json.loads(line)
                        if "id" in m:
                            got[m["id"]] = m
            finally:
                p.stdin.close()
                p.wait(timeout=30)
            return got

        got = session({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": meta}},
                      {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "seat", "arguments": {}, "_meta": meta}})
        self.assertIn("2026-07-28", got[1]["result"]["supportedVersions"])
        self.assertEqual(got[2]["result"]["structuredContent"]["sub"], "seat-uid-1")
        got = session({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                          "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                      {"jsonrpc": "2.0", "method": "notifications/initialized"},
                      {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        self.assertEqual(len(got[2]["result"]["tools"]), len(T.TOOLS))


if __name__ == "__main__":
    unittest.main()
