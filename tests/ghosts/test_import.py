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

from unittest import mock

from fake import TOKEN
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
MEMBER_NAME, MEMBER_MAIL = "Jane Member", "jane@team.example.com"            # the one signed in: her connected address
OTHER_NAME, OTHER_MAIL = "Omar Other", "omar@team.example.com"              # another member of the Team
CONVERSATIONS = [
    {"uuid": "0b7c5f2e-1d2a-4c3b-9e8f-1234567890ab", "name": "Founders call: onboarding", "created_at": "2026-11-29T18:02:00Z",
     "updated_at": "2026-11-29T18:40:00Z", "account": {"uuid": "acct-1"},
     "chat_messages": [
         {"sender": "human", "created_at": "2026-11-29T18:02:00Z",
          "content": [{"type": "text", "text": f"Plan onboarding. Key {KEY}; ask a customer at buyer@shop.example or (661) 555-0134, "
                                               "ship to 4500 W Harbor Street, Springfield, IL 62701; cc ops@team.example.com."}]},
         {"sender": "assistant", "created_at": "2026-11-29T18:03:00Z",
          "content": [{"type": "text", "text": "Here is the plan."},
                      {"type": "tool_use", "name": "artifacts", "input": {"id": "plan", "command": "create", "title": "Onboarding plan",
                                                                         "content": "- [ ] Checklist screen\n- [ ] Welcome mail"}}]}]},
    {"uuid": "2a1b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d", "name": "Pricing notes", "created_at": "2026-12-02T09:00:00Z", "account": {"uuid": "acct-1"},
     "chat_messages": [{"sender": "human", "created_at": "2026-12-02T09:00:00Z", "content": [{"type": "text", "text": "Three tiers."}]}]},
    {"uuid": "1c8d6f3a-2e3b-4d4c-8f90-234567890abc", "name": "Empty", "created_at": "2026-11-29T19:00:00Z", "account": {"uuid": "acct-1"},
     "chat_messages": []},
    {"uuid": "9f8e7d6c-5b4a-4392-8170-6f5e4d3c2b1a", "name": "Omar's salary talk", "created_at": "2026-11-29T18:10:00Z", "account": {"uuid": "acct-2"},
     "chat_messages": [{"sender": "human", "created_at": "2026-11-29T18:10:00Z", "content": [{"type": "text", "text": "Private: my raise"}]}]},
    {"uuid": "8e7d6c5b-4a39-4281-9706-5f4e3d2c1b0a", "name": "Omar's hiring plan", "created_at": "2026-11-30T10:00:00Z", "account": {"uuid": "acct-2"},
     "chat_messages": [{"sender": "human", "created_at": "2026-11-30T10:00:00Z", "content": [{"type": "text", "text": "Hire two."}]}]},
]
USERS = [{"uuid": "acct-1", "full_name": MEMBER_NAME, "email_address": MEMBER_MAIL},
         {"uuid": "acct-2", "full_name": OTHER_NAME, "email_address": OTHER_MAIL}]
ARTIFACTS = [{"title": "Q1 plan", "type": "document", "description": "The plan", "created_at": "2026-11-29T18:10:00Z",
              "url": "https://claude.ai/artifact/5fbea6f3-0000-4000-8000-000000000001", "created_by": MEMBER_MAIL},
             {"title": "Omar's offer letter", "type": "document", "created_at": "2026-11-29T18:20:00Z",
              "url": "https://claude.ai/artifact/5fbea6f3-0000-4000-8000-000000000002", "created_by": OTHER_MAIL}]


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

    def checked(self):
        return [body for method, path, body in self.store.posts if path.endswith("/imports/claude/check")]

    def test_the_dry_run_comes_first_and_counts_everything(self):
        code, out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co", "--check")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Claude export for example-co, as jane@team.example.com:", out)
        self.assertIn("Yours: 3 conversations and 1 artifact.", out)
        self.assertIn("2 conversations and 1 artifact from 1 other member, not imported: each brings in their own.", out)
        self.assertIn("Matched to a call: 1 of yours:", out)
        self.assertIn("Founders call: onboarding  →  Founders call, 2026-11-29", out)
        self.assertIn("Customers' personal data taken out: 1 e-mail address, 1 phone number, 1 street address", out)
        self.assertIn("Would become 3 documents", out, "two conversations with anything said, and the artifacts list")
        self.assertIn("readme.txt (not a JSON file)", out)
        self.assertEqual(self.sent(), [], "a dry run sends no item")
        (check,) = self.checked()
        self.assertEqual(sorted(c["key"] for c in check["conversations"]), sorted([CONVERSATIONS[0]["uuid"], CONVERSATIONS[1]["uuid"]]),
                         "only her own conversations' times and names go to the lab, for the match")
        self.assertNotIn("Omar", json.dumps(check))
        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co", "--check", "--json")
        doc = json.loads(out)
        self.assertEqual(doc["not_imported"], {"other_members": 1, "conversations": 2, "artifacts": 1, "whose_not_said": {"conversations": 0, "artifacts": 0}})
        self.assertEqual((doc["yours"]["per_member"], doc["matched_to_calls"], doc["documents"]),
                         ({MEMBER_MAIL: {"conversations": 3, "artifacts": 1}}, 1, 3))

    def test_only_her_own_are_sent_once_people_unnamed_customers_redacted(self):
        code, out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Sent: 3 new, 0 changed, 0 already there.", out)
        sent = self.sent()
        self.assertEqual([(b["kind"], b["key"], b["member"]) for b in sent],
                         [("conversation", CONVERSATIONS[0]["uuid"], MEMBER_MAIL), ("conversation", CONVERSATIONS[1]["uuid"], MEMBER_MAIL),
                          ("artifacts", "list", MEMBER_MAIL)], "the empty conversation and every one of Omar's are never sent")
        everything = json.dumps(sent)
        for never in (KEY, MEMBER_NAME, OTHER_NAME, OTHER_MAIL, "buyer@shop.example", "555-0134", "4500 W Harbor", "acct-1", "my raise",
                      "Hire two", "offer letter"):
            self.assertNotIn(never, everything)
        item = sent[0]["item"]
        self.assertEqual([m["who"] for m in item["messages"]], ["person", "claude"])
        self.assertIn("[email] or [phone], ship to [address]; cc ops@team.example.com.", item["messages"][0]["text"],
                      "a customer's address, phone and street go; the company's own address stays")
        self.assertEqual(item["redacted"], {"email": 1, "phone": 1, "address": 1})
        self.assertEqual(item["pages"], [{"title": "Onboarding plan", "text": "- [ ] Checklist screen\n- [ ] Welcome mail"}])
        self.assertEqual([a["title"] for a in sent[2]["item"]["artifacts"]], ["Q1 plan"])

        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertIn("Sent: 0 new, 0 changed, 3 already there.", out, "the same export again sends nothing new")
        later = json.loads(json.dumps(CONVERSATIONS))
        later[0]["chat_messages"].append({"sender": "assistant", "created_at": "2026-12-01T10:00:00Z", "content": [{"type": "text", "text": "Shipped."}]})
        self.zip.write_bytes(export(later))
        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertIn("Sent: 0 new, 1 changed, 2 already there.", out, "a conversation that went on")

    def test_no_flag_brings_in_another_members(self):
        code, _out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co", "--member", OTHER_MAIL)
        self.assertEqual(code, G.DENIED)
        self.assertIn("omar@team.example.com isn't an address you connected for example-co", " ".join(err.split()))
        self.assertEqual(self.sent(), [])
        code, out, _err = self.run_import("claude-export", str(self.zip), "--company", "example-co", "--member", MEMBER_MAIL.upper(), "--check")
        self.assertEqual(code, 0, "her own address, named")
        self.store.claude_mine[TOKEN] = []
        code, _out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("bromigos connect google --company example-co", err)
        self.assertEqual(self.sent(), [])

    def test_the_lab_refuses_an_item_not_her_own(self):
        # A changed command can't get round it: the store checks each item's member against her connected addresses.
        self.store.claude_mine[TOKEN] = [MEMBER_MAIL]
        tampered = [dict(c, account={"uuid": "acct-1"}) for c in CONVERSATIONS]
        self.zip.write_bytes(export(tampered))
        with mock.patch.object(IMPORT.X, "member_of", lambda row, accounts: OTHER_MAIL if "account" in row else MEMBER_MAIL):
            with mock.patch.object(IMPORT.X, "by_member", lambda found, mine: {
                    "conversations": found["conversations"][:1], "artifacts": [], "per_member": {}, "others": {"members": 0, "conversations": 0, "artifacts": 0},
                    "unknown": {"conversations": 0, "artifacts": 0}}):
                code, _out, err = self.run_import("claude-export", str(self.zip), "--company", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("refused an item as not your own", err)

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
        self.assertEqual(self.run_import("claude-export", str(self.zip), "--company", "example-co", "--member", "not an address")[0], G.BAD)
        self.assertEqual(self.run_import("slack-export", str(self.zip), "--company", "example-co")[0], G.BAD)
        self.assertEqual(self.sent(), [])

    def test_the_library_matches_the_engines_rules(self):
        found = X.read_export(export())
        self.assertEqual((len(found["conversations"]), len(found["artifacts"]), found["members"]), (5, 2, 2))
        split = X.by_member(found, {MEMBER_MAIL})
        self.assertEqual((len(split["conversations"]), split["others"]), (3, {"members": 1, "conversations": 2, "artifacts": 1}))
        self.assertLessEqual(len(json.dumps(X.flatten(CONVERSATIONS[0]), separators=(",", ":"))), X.MAX_ITEM_BYTES)
        counts = {}
        self.assertEqual(X.redact("call +1 661-555-0134 on 2026-12-08, mail a@b.example or me@team.example.com", ("team.example.com",), counts),
                         "call [phone] on 2026-12-08, mail [email] or me@team.example.com")
        self.assertEqual(counts, {"phone": 1, "email": 1})
