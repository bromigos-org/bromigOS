"""The company's shared memory from a session (lib/bromigos_shared_memory.py; docs/coordinator-mcp.md, "The shared memory").

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_shared_memory.py
"""
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "lib"))

import bromigos_mcp as T  # noqa: E402
import bromigos_shared_memory as S  # noqa: E402

C = "example-co"


class SharedMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.held, self.asked, self.status = pathlib.Path(tmp.name), [], [], 200
        self.source = ("https://memory.example/gate", C, "read-token", "write-token")
        self.tools = T.Tools(None, clock=lambda: 1798700000, environ={"XDG_STATE_HOME": tmp.name}, seat="vector")
        self.tools.shared = S.Shared(lambda: self.source, self.service, lambda: 1798700000)

    def service(self, url, token, body):
        """The memory service: what one scope holds is found by exactly that scope."""
        self.asked.append((url, token, body))
        if self.status != 200:
            return self.status, b""
        key = json.dumps(body["scope"], sort_keys=True)
        if url.endswith("/v1/memories"):
            self.held.append((key, {"content": body["content"], "metadata": body["metadata"]}))
            return 200, b'{"results": []}'
        return 200, json.dumps({"results": [row for at, row in self.held if at == key][:body["limit"]]}).encode()

    def test_what_one_session_keeps_the_next_finds_with_its_source(self):
        failed, got = self.tools.call("remember", {"company": C, "text": "src/fetch.py reads the  clock twice; mock both", "repo": "widgets", "about": "EXA-7"})
        self.assertEqual((failed, got), (False, {"company": C, "status": "kept", "by": "vector"}))
        failed, got = self.tools.call("recall", {"company": C, "words": "the clock"})
        self.assertFalse(failed)
        self.assertEqual(got["lines"], [{"text": "src/fetch.py reads the clock twice; mock both", "repo": "widgets", "source": "vector's tools on a computer, EXA-7", "at": "2026-12-31T06:53:20Z"}])
        self.assertEqual([(url.rsplit("/", 1)[-1], token, body["scope"]["user_id"]) for url, token, body in self.asked],
                         [("memories", "write-token", f"crew-{C}"), ("search", "read-token", f"crew-{C}"), ("search", "read-token", f"ghosts-{C}")])

    def test_a_credential_another_company_and_a_long_line_are_never_sent(self):
        for args, why in (({"text": "the key is ghp_" + "a" * 30}, "credential"), ({"text": "x" * 400}, "330"), ({"text": "a good line", "company": "other-co"}, "of that company")):
            failed, got = self.tools.call("remember", {"company": C, **args})
            self.assertTrue(failed)
            self.assertIn(why, got["error"])
            self.assertNotIn("ghp_", got["error"])
        self.assertTrue(self.tools.call("recall", {"company": "other-co", "words": "anything"})[0])
        self.assertEqual(self.asked, [])

    def test_no_answer_is_said_and_never_reads_as_nothing_found(self):
        for status, why in ((403, "hasn't opened"), (500, "answered 500"), (0, "didn't answer")):
            self.status = status
            for name, args in (("recall", {"words": "the clock"}), ("remember", {"text": "a good line"})):
                failed, got = self.tools.call(name, {"company": C, **args})
                self.assertTrue(failed)
                self.assertIn(why, got["error"])
        self.source = ("https://memory.example/gate", C, "", "")
        self.assertIn("token isn't on this computer", self.tools.call("recall", {"company": C, "words": "the clock"})[1]["error"])

    def test_the_audit_says_that_it_was_kept_and_never_the_words(self):
        self.tools.call("remember", {"company": C, "text": "zebra crossing is slow"})
        kept = next(self.root.rglob(T.AUDIT_FILE.rsplit("/", 1)[-1])).read_text()
        self.assertIn('"tool":"remember"', kept)
        self.assertNotIn("zebra", kept)


if __name__ == "__main__":
    unittest.main()
