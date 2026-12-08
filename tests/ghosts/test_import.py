"""`bromigos import claude-export`: a Claude Team export read on this computer, by each file's
shape, its members dropped, secrets and contact details masked, each conversation and the
artifacts list sent to the stand-in store once, an owner's alone. Synthetic exports only.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_import.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import zipfile

from test_ghosts import REPO, Base, G  # noqa: F401

import bromigos_claude_export as X


def load_import():
    loader = importlib.machinery.SourceFileLoader("import_cli", str(REPO / "bin" / "bromigos-import"))
    spec = importlib.util.spec_from_loader("import_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


IMPORT = load_import()
KEY = "sk-ant-" + "k" * 30
MEMBER_NAME, MEMBER_MAIL = "Jane Member", "jane@team.example.com"
CONVERSATIONS = [
    {"uuid": "0b7c5f2e-1d2a-4c3b-9e8f-1234567890ab", "name": "Founders call: onboarding", "created_at": "2026-11-29T18:02:00Z",
     "updated_at": "2026-11-29T18:40:00Z", "account": {"uuid": "acct-1"},
     "chat_messages": [
         {"sender": "human", "created_at": "2026-11-29T18:02:00Z",
          "content": [{"type": "text", "text": f"Plan onboarding. Key {KEY}; ask a customer at buyer@shop.example or (661) 555-0134."}]},
         {"sender": "assistant", "created_at": "2026-11-29T18:03:00Z",
          "content": [{"type": "text", "text": "Here is the plan."},
                      {"type": "tool_use", "name": "artifacts", "input": {"id": "plan", "command": "create", "title": "Onboarding plan",
                                                                         "content": "- [ ] Checklist screen\n- [ ] Welcome mail"}}]}]},
    {"uuid": "1c8d6f3a-2e3b-4d4c-8f90-234567890abc", "name": "Empty", "created_at": "2026-11-29T19:00:00Z", "chat_messages": []},
]
USERS = [{"uuid": "acct-1", "full_name": MEMBER_NAME, "email_address": MEMBER_MAIL}]
ARTIFACTS = [{"title": "Q1 plan", "type": "document", "description": "The plan", "created_at": "2026-11-29T18:10:00Z",
              "url": "https://claude.ai/artifact/5fbea6f3-0000-4000-8000-000000000001", "created_by": MEMBER_MAIL}]


def export(conversations=CONVERSATIONS):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data-2026-12-08/conversations.json", json.dumps(conversations))
        archive.writestr("data-2026-12-08/users.json", json.dumps(USERS))
        archive.writestr("data-2026-12-08/artifacts.json", json.dumps({"artifacts": ARTIFACTS}))
        archive.writestr("data-2026-12-08/readme.txt", "not JSON")
    return buffer.getvalue()


class ImportClaudeExport(Base):
    def setUp(self):
        super().setUp()
        self.zip = self.root / "data-2026-12-08-batch-0000.zip"
        self.zip.write_bytes(export())

    def run_import(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = IMPORT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def sent(self):
        return [body for method, path, body in self.store.posts if path.endswith("/imports/claude")]

    def test_each_conversation_and_the_list_once_people_unnamed(self):
        code, out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("2 conversations, 1 artifacts listed, 0 projects (not brought in), the members' list (1) dropped.", out)
        self.assertIn("Sent: 2 new, 0 changed, 0 already there.", out)
        self.assertIn("readme.txt (not a JSON file)", out)
        sent = self.sent()
        self.assertEqual([(b["kind"], b["key"]) for b in sent], [("conversation", CONVERSATIONS[0]["uuid"]), ("artifacts", "list")],
                         "the empty conversation is not sent")
        everything = json.dumps(sent)
        for never in (KEY, MEMBER_NAME, MEMBER_MAIL, "buyer@shop.example", "555-0134", "acct-1"):
            self.assertNotIn(never, everything)
        item = sent[0]["item"]
        self.assertEqual([m["who"] for m in item["messages"]], ["person", "claude"])
        self.assertIn("[email]", item["messages"][0]["text"])
        self.assertEqual(item["pages"], [{"title": "Onboarding plan", "text": "- [ ] Checklist screen\n- [ ] Welcome mail"}])
        self.assertEqual(sent[1]["item"]["artifacts"][0]["link"], ARTIFACTS[0]["url"])

        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertIn("Sent: 0 new, 0 changed, 2 already there.", out, "the same export again sends nothing new")
        later = json.loads(json.dumps(CONVERSATIONS))
        later[0]["chat_messages"].append({"sender": "assistant", "created_at": "2026-12-01T10:00:00Z", "content": [{"type": "text", "text": "Shipped."}]})
        self.zip.write_bytes(export(later))
        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertIn("Sent: 0 new, 1 changed, 1 already there.", out, "a conversation that went on")

    def test_check_sends_nothing_and_json_says_it_all(self):
        code, out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co", "--check", "--json")
        self.assertEqual((code, err), (0, ""))
        doc = json.loads(out)
        self.assertEqual((doc["check"], doc["items"], doc["members_dropped"]), (True, 2, 1))
        self.assertEqual(self.sent(), [])

    def test_an_owners_alone(self):
        os.environ["BROMIGOS_TOKEN"] = "member-token"        # put back by Base's patch of the environment
        code, _out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("only an owner (a founder) brings the company's Claude export in", " ".join(err.split()))

    def test_not_an_export_and_bad_options(self):
        bad = self.root / "notes.zip"
        bad.write_bytes(b"PK\x03\x04 broken")
        code, _out, err = self.run_import("claude-export", str(bad), "--company", "example-co")
        self.assertEqual(code, G.BAD)
        self.assertIn("is not a Claude export", err)
        self.assertEqual(self.run_import("claude-export", str(self.zip))[0], G.BAD, "a company is named")
        self.assertEqual(self.run_import("claude-export", "--company", "example-co")[0], G.BAD, "a file is named")
        self.assertEqual(self.run_import("slack-export", str(self.zip), "--company", "example-co")[0], G.BAD)
        self.assertEqual(self.sent(), [])

    def test_the_library_matches_the_engines_shape_rules(self):
        found = X.read_export(export())
        self.assertEqual((len(found["conversations"]), len(found["artifacts"]), found["members"]), (2, 1, 1))
        self.assertLessEqual(len(json.dumps(X.flatten(CONVERSATIONS[0]), separators=(",", ":"))), X.MAX_ITEM_BYTES)
        self.assertEqual(X.mask_personal("call +1 661-555-0134 on 2026-12-08"), "call [phone] on 2026-12-08")
