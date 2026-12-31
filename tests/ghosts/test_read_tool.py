"""`read`, the entry tool for a helper that may only read (docs/coordinator-mcp.md, "The entry set"): it uses every detailed
tool that only reads and no other, says so in `search`, and leaves a person's private space alone.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_read_tool.py
"""
import json
import unittest
import unittest.mock

import test_coordinator_mcp as C
import test_refusals as R
import bromigos_ghosts as G
import bromigos_mcp as T


class Read(C.Base):
    def person(self):
        return T.Tools(self.tools()._store_for, environ={"XDG_STATE_HOME": str(self.root / "state")}, person=True)

    def test_it_is_listed_as_reading_beside_act(self):
        listed = {t["name"]: t for t in T.listed("entry")}
        self.assertEqual(list(listed), ["flow", "search", "read", "act"])
        self.assertEqual([n for n, t in listed.items() if t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"]],
                         ["flow", "search", "read"])
        for tools in (T.TOOLS, T.PERSON_TOOLS):
            marked = {n for n, t in tools.items() if n not in T.ENTRY and t[3]["readOnlyHint"]}
            self.assertEqual(set(tools["read"][2]["properties"]["tool"]["enum"]), marked)

    def test_every_tool_that_reads_goes_through_it_and_nothing_it_sends_writes(self):
        for tool in [n for n in R.ARGS if T.only_reads(n)]:
            _failed, got = self.call("read", {"tool": tool, "arguments": R.ARGS[tool]})
            self.assertEqual(got.get("tool"), tool, got)
        sent = {(m, p.rsplit("/seat/", 1)[-1].rsplit("/tracker/", 1)[-1] if m == "POST" else "") for m, p, _q in self.asked()}
        self.assertEqual(sent, {("GET", ""), ("POST", "read"), ("POST", "search")}, "a company's calls, its documents and its tickets' texts are read by a POST; nothing else posts")

    def test_what_writes_is_refused_before_the_store_is_asked(self):
        for tool in T.WRITES:
            failed, got = self.call("read", {"tool": tool, "arguments": R.ARGS[tool]})
            self.assertTrue(failed, tool)
            self.assertIn("doesn't only read", got["error"])
            self.assertNotIn("`act`", got["error"], "a helper without it isn't sent looking for it")
        self.assertEqual(self.asked(), [])

    def test_the_tools_own_mark_decides_at_the_call(self):
        title, desc, schema, hints = T.TOOLS["runs"]
        args = {"tool": "runs", "arguments": {"company": "example-co"}}
        self.assertFalse(self.call("read", args)[0])
        for changed in ({**hints, "readOnlyHint": False}, {k: v for k, v in hints.items() if k != "readOnlyHint"}, {**hints, "readOnlyHint": "yes"}):
            with unittest.mock.patch.dict(T.TOOLS, {"runs": (title, desc, schema, changed)}):
                self.assertTrue(self.call("read", args)[0], changed)
        failed, got = self.call("read", {"tool": "nope"})
        self.assertTrue(failed)
        self.assertIn("`read` opens: seat,", got["error"], "it says what there is")
        self.assertIn("by its own name", self.call("read", {"tool": "flow"})[1]["error"])
        self.assertTrue(self.call("read", {"tool": "act", "arguments": {"tool": "tell_lead"}})[0])

    def test_search_says_which_of_the_two_to_call(self):
        _f, got = self.call("search")
        for tool in got["tools"]:
            self.assertEqual(tool["with"], "act" if tool["writes"] else "read", tool["name"])
        _f, got = self.call("search", {"query": "preview", "kinds": ["sessions", "pages"]})
        self.assertEqual(got["q"], "preview", "`query` is `q`")
        self.assertTrue(got["items"])
        for item in got["items"]:
            self.assertEqual(item["with"], "read")
        self.assertFalse(self.call(got["items"][0]["with"], got["items"][0]["use"])[0], "what it says works as it is")
        only = T.Tools(self.tools()._store_for, environ={}, only=T.READS)
        self.assertNotIn("with", only.call("search", {})[1]["tools"][0], "a named set is called by each tool's own name")

    def test_the_seats_own_reads_are_not_a_persons(self):
        failed, got = self.person().call("read", {"tool": "meetings", "arguments": {"company": "example-co", "since": "2026-12-01"}})
        self.assertTrue(failed)
        self.assertNotIn("meetings,", got["error"])
        self.assertEqual(self.asked(), [])

    def test_a_read_of_a_companys_calls_is_recorded(self):
        self.call("read", {"tool": "meetings", "arguments": {"company": "example-co", "since": "2026-12-01"}})
        line = json.loads((self.root / "state" / "bromigos" / "mcp-audit.jsonl").read_text().splitlines()[-1])
        self.assertEqual((line["tool"], line["by"]), ("meetings", "vector"))

    def test_describe_gives_the_schema(self):
        _f, got = self.call("read", {"tool": "runs", "describe": True})
        self.assertEqual(got["definition"]["inputSchema"]["required"], ["company"])


class PrivateSpace(C.Base):
    """A person who has a company and a private space of their own in the store."""

    def setUp(self):
        super().setUp()
        real = G.Store.get

        def get(store, path, params=None, **kw):
            got = real(store, path, params, **kw)
            if path == "/v1/me":
                got = {**got, "tenants": [*got["tenants"], {"slug": "personal", "role": "owner"}]}
            return got
        patch = unittest.mock.patch.object(G.Store, "get", get)
        patch.start()
        self.addCleanup(patch.stop)

    def read(self, tool, arguments, company=None):
        env = {"XDG_STATE_HOME": str(self.root / "state"), **({"BROMIGOS_MCP_COMPANY": company} if company else {})}
        return T.Tools(self.tools()._store_for, environ=env, person=True).call("read", {"tool": tool, "arguments": arguments})

    def companies(self):
        return [q.get("companies") for _m, p, q in self.asked() if p == "/v1/tracker"]

    def test_a_companys_session_never_reads_it(self):
        for tool, args in (("runs", {"company": "personal"}), ("pages", {"company": "Personal "}), ("tickets", {"companies": ["example-co", "personal"]}),
                           ("usage", {"companies": "personal"})):
            failed, got = self.read(tool, args)
            self.assertTrue(failed, tool)
            self.assertIn("private space", got["error"])
        self.assertFalse(self.read("tickets", {})[0])
        self.assertEqual(self.companies(), ["example-co"], "with no company named it is left out")
        self.assertEqual([c["company"] for c in self.read("seat", {})[1]["answer"]["companies"]], ["example-co"])

    def search(self, company=None, only=None, **args):
        env = {"XDG_STATE_HOME": str(self.root / "state"), **({"BROMIGOS_MCP_COMPANY": company} if company else {})}
        return T.Tools(self.tools()._store_for, environ=env, person=True, only=only).call("search", {"q": "importer", **args})

    def test_search_applies_the_same_space_filter_as_read(self):
        failed, got = self.search()
        self.assertFalse(failed, got)
        self.assertEqual(self.companies(), ["example-co"])
        self.assertNotIn("personal", " ".join(p for _m, p, _q in self.asked()))
        self.assertEqual({i["company"] for i in got["items"]}, {"example-co"})
        asked = len(self.asked())
        for named in (["personal"], ["example-co", "personal"], ["Personal "]):
            failed, got = self.search(companies=named)
            self.assertTrue(failed, named)
            self.assertIn("private space", got["error"])
        self.assertEqual(len(self.asked()), asked, "refused before anything is asked")

    def test_a_session_of_that_space_still_searches_it(self):
        self.assertFalse(self.search(company="personal")[0])
        self.assertEqual(self.companies(), ["example-co,personal"])
        self.assertFalse(self.search(company="personal", companies=["personal"])[0])
        self.assertEqual(self.companies()[-1], "personal")

    def test_a_named_set_is_as_before(self):
        for n, given in enumerate(({}, {"companies": None}, {"companies": []})):
            failed, got = self.search(only=T.READS, **given)
            self.assertFalse(failed, got)
            self.assertEqual(self.companies()[n:], ["example-co,personal"], "no company named is every one, an empty list too")
            self.assertIn("ticket", {i["kind"] for i in got["items"]})
        self.assertFalse(self.search(only=T.READS, companies=["personal"])[0])
        self.assertEqual(self.companies()[-1], "personal")

    def test_no_company_named_is_every_one_but_the_space(self):
        for n, given in enumerate(({}, {"companies": None}, {"companies": []})):
            self.assertFalse(self.search(**given)[0])
            self.assertEqual(self.companies()[n:], ["example-co"])

    def test_one_who_has_the_space_alone_finds_no_companys_things(self):
        with unittest.mock.patch.object(T.Tools, "_companies", lambda tools, given: list(given or ["personal"])):
            failed, got = self.search()
        self.assertEqual((failed, got["items"], got["unreadable"]), (False, [], []))
        self.assertEqual(self.asked(), [])

    def test_the_tools_alone_ask_for_no_company(self):
        asked = len(self.asked())
        self.assertTrue(self.search(kinds=["tools"], q="runs")[1]["tools"])
        self.assertEqual(len(self.asked()), asked)

    def test_its_own_session_does(self):
        self.read("tickets", {}, company="personal")
        self.assertEqual(self.companies(), ["example-co,personal"])
        self.assertNotIn("private space", json.dumps(self.read("pages", {"company": "personal"}, company="personal")))

    def test_a_task_of_it_is_refused(self):
        task = self.tools().tasks.new("file_ticket", "personal", "filed")
        failed, got = self.read("task", {"task_id": task["task_id"]})
        self.assertTrue(failed)
        self.assertIn("private space", got["error"])


if __name__ == "__main__":
    unittest.main()
