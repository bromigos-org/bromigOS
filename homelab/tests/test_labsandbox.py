"""`bromigos lab sandbox setup` (labsandbox.py): the owner's one command for the sandbox VECTOR,
against a stand-in lab repository, a stand-in Vault, a stand-in homeserver and a stand-in
Firestore. Nothing reaches a real system; no real credential is used."""
import contextlib
import io
import os
import tempfile
import json
import unittest
from unittest import mock

from bromigos_homelab import labsandbox as S

INSTANCE = """matrix:
  user: "@vector-sandbox:brodec.ai"
  deviceName: "VECTOR (sandbox)"
allow: "@bb6b7741b5830e285e96a2d46:brodec.ai"
vault:
  account: homelab/arc/sandbox/vector
  brain: homelab/arc/sandbox/vector
"""
BRIDGE = """image:
  repository: x
matrix:
  homeserver: https://matrix.example
  user: "@vector:brodec.ai"
allow: "@owner0000000000000000000:brodec.ai"
"""
STORE = """tenants:
  bromigos:
    members:
      - {sub: OwnerUid, role: owner}
  sandbox:
    name: Sandbox
    color: 7
    # a comment
    members:
      - {sub: TesterUid0000, role: owner}   # the sandbox tester
"""
BOT_PW, OWNER_PW = "bot-pw-0123456789abcdef", "owner-pw-never-shown"
HS = "https://matrix.example/_matrix/client/v3"
FS = "https://firestore.googleapis.com/v1/projects/bromigos-org/databases/(default)/documents"


class World(S.World):
    """Every outside call answered from memory, and written down."""

    def __init__(self, bot_exists=False, bot_signs_in=False, profile=False, vault_pw=True, room_encrypted=False,
                 named=False, answer="Created user with user_id: @vector-sandbox:brodec.ai",
                 accounts=("admin@example",), refused=()):
        self.calls, self.prompts, self.applied, self.keys = [], [], [], []
        fields = ("password", "recovery_key", "store_key", "api_server_key", "on")
        self.vault = {("homelab/arc/sandbox/vector", k): (BOT_PW if k == "password" else "x" * 64) for k in fields} if vault_pw else {}
        if vault_pw:
            self.vault[("homelab/arc/sandbox/tester", "matrix_recovery_key")] = "y" * 64
        self.vault_writes = []
        self.bot_exists, self.bot_signs_in, self.profile = bot_exists, bot_signs_in, profile
        self.vault_pw, self.room_encrypted, self.named, self.answer_words = vault_pw, room_encrypted, named, answer
        self.sent = None
        # gcloud: its signed-in accounts (the active first), and those bromigos-org refuses
        self.accounts, self.refused = list(accounts), set(refused)

    def http(self, method, url, body=None, token=None):
        self.calls.append((method, url, body))
        if url == f"{HS}/login":
            user, pw = body["identifier"]["user"], body["password"]
            if user == "@owner0000000000000000000:brodec.ai" and pw == OWNER_PW:
                return 200, {"access_token": "owner-token"}
            if user == "@vector-sandbox:brodec.ai" and pw == self.vault.get(("homelab/arc/sandbox/vector", "password")) and self.bot_signs_in:
                return 200, {"access_token": "bot-token"}
            return 403, {"errcode": "M_FORBIDDEN"}
        if url.endswith("/logout"):
            return 200, {}
        if "/profile/" in url and url.endswith("/displayname"):
            return (200, {"displayname": "VECTOR (sandbox)" if self.named else "vector-sandbox"}) if method == "GET" else (200, {})
        if "/profile/" in url:
            return (200, {}) if self.bot_exists else (404, {"errcode": "M_NOT_FOUND"})
        if "/directory/room/" in url:
            return 200, {"room_id": "!admins:brodec.ai"}
        if "/state/m.room.encryption/" in url:
            return (200, {}) if self.room_encrypted else (404, {})
        if "/send/m.room.message/" in url:
            self.sent = body["body"]
            assert self.sent.endswith(self.vault[("homelab/arc/sandbox/vector", "password")])
            self.bot_exists = self.bot_signs_in = True
            return 200, {"event_id": "$cmd"}
        if "/messages?" in url:
            return 200, {"chunk": [{"event_id": "$ans", "sender": "@brodec:brodec.ai", "type": "m.room.message",
                                    "content": {"body": self.answer_words}}, {"event_id": "$cmd"}]}
        if "/redact/" in url:
            return 200, {}
        if url.startswith(FS) and token and token.removeprefix("token-") in self.refused:
            return 403, {"error": {"status": "PERMISSION_DENIED"}}
        if url == f"{FS}/users/TesterUid0000":
            return (200, {"fields": {"sandboxTester": {"booleanValue": True}}}) if self.profile else (404, {})
        if url == f"{FS}/users?documentId=TesterUid0000":
            self.profile = True
            return 200, {}
        raise AssertionError(f"unexpected call {method} {url}")

    def vault_field(self, path, field):
        return self.vault.get((path, field))

    def vault_set(self, path, field, value):
        assert (path, field) not in self.vault, "a field that is there is never replaced"
        self.vault_writes.append((path, field))
        self.vault[(path, field)] = value

    def gcloud_accounts(self):
        return list(self.accounts)

    def gcloud_token(self, account):
        return f"token-{account}"

    def gcloud_account(self, account):
        return account or "admin@example"

    def password(self, prompt):
        self.prompts.append(prompt)
        return OWNER_PW

    def vault_apply(self, argv):
        self.applied.append(argv)
        return S.OK

    def gateway_keys(self, argv):
        self.keys.append(argv)
        return S.OK

    def tty(self):
        return False

    def writes(self):
        return [(m, u) for m, u, _ in self.calls if m in ("POST", "PUT") and not u.endswith(("/login", "/logout"))]


class Setup(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        for path, text in ((S.INSTANCE, INSTANCE), (S.BRIDGE_VALUES, BRIDGE), (S.STORE_VALUES, STORE)):
            os.makedirs(os.path.join(self.root, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(self.root, path), "w") as f:
                f.write(text)
        S._answer.__defaults__ = (0, S.time.sleep)   # no waiting in tests

    def run_setup(self, world, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = S.setup(["--homelab", self.root, *argv], world=world)
        said = out.getvalue()
        self.assertNotIn(BOT_PW, said, "never a password on the screen")
        self.assertNotIn(OWNER_PW, said)
        return code, said

    def test_the_facts_come_from_the_lab_repository(self):
        f = S.facts(self.root)
        self.assertEqual((f["bot"], f["owner"], f["tester"], f["entry"], f["homeserver"], f["localpart"], f["display"]),
                         ("@vector-sandbox:brodec.ai", "@owner0000000000000000000:brodec.ai", "TesterUid0000",
                          "homelab/arc/sandbox/vector", "https://matrix.example", "vector-sandbox", "VECTOR (sandbox)"))
        os.remove(os.path.join(self.root, S.INSTANCE))
        with self.assertRaises(S.Stop) as stop:
            S.facts(self.root)
        self.assertIn("homelab #1086", stop.exception.words)

    def test_without_apply_it_checks_each_step_and_changes_nothing(self):
        w = World()
        code, said = self.run_setup(w)
        self.assertEqual(code, S.OK, said)
        self.assertEqual([a[0] for a in w.applied], list(S.VAULT_TAGS))
        self.assertTrue(all("--apply" not in a for a in w.applied + w.keys), "the checks only")
        self.assertEqual(w.writes(), [])
        self.assertEqual(w.prompts, [], "no password asked for a check")
        self.assertIn("in place, kept", said)
        self.assertIn("would make it in #admins:brodec.ai", said)
        self.assertIn("would write it", said)
        self.assertIn("ready: run it again with --apply", said)

    def test_apply_does_each_step_as_the_owner_and_redacts_the_command(self):
        w = World()
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertEqual([a[0] for a in w.applied], list(S.VAULT_TAGS))
        self.assertTrue(all("--apply" in a for a in w.applied + w.keys))
        self.assertEqual(len(w.prompts), 1, "his Matrix password, once")
        self.assertEqual(w.sent, f"!admin users create-user vector-sandbox {BOT_PW}", "Vault's password, never typed")
        redacted = [u for m, u in w.writes() if "/redact/" in u]
        self.assertEqual(len(redacted), 2, "the command and the server's answer")
        self.assertTrue(any("%24cmd" in u for u in redacted) and any("%24ans" in u for u in redacted))
        self.assertIn(("POST", f"{FS}/users?documentId=TesterUid0000"), w.writes())
        body = next(b for m, u, b in w.calls if u == f"{FS}/users?documentId=TesterUid0000")
        self.assertEqual(body, {"fields": {"sandboxTester": {"booleanValue": True}}}, "one field: no callsign, no public profile")
        self.assertEqual(sum(1 for m, u, _ in w.calls if u.endswith("/logout")), 2, "both sessions signed out")
        self.assertIn("done: every step is in place", said)

    def test_a_second_run_finds_everything_in_place_and_changes_nothing(self):
        w = World(bot_exists=True, bot_signs_in=True, profile=True, named=True)
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertEqual(w.writes(), [], "nothing written")
        self.assertEqual(w.prompts, [], "no password asked")
        self.assertIn("in place, and Vault's password signs in", said)
        self.assertIn("users/TesterUid0000: in place", said)

    def test_one_run_from_an_empty_vault_entry_makes_the_password_the_account_and_the_record(self):
        w = World(vault_pw=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = S.setup(["--homelab", self.root, "--apply"], world=w)
        said = out.getvalue()
        self.assertEqual(code, S.OK, said)
        made = w.vault[("homelab/arc/sandbox/vector", "password")]
        self.assertRegex(made, r"^[0-9a-f]{64}$", "32 random bytes")
        self.assertNotIn(made, said, "never shown")
        self.assertEqual(sorted(w.vault_writes), sorted([("homelab/arc/sandbox/vector", f) for f in S.BOT_FIELDS]
                                                       + [("homelab/arc/sandbox/tester", "matrix_recovery_key")]))
        self.assertEqual(w.sent, f"!admin users create-user vector-sandbox {made}", "registered with the new password, same run")
        self.assertIn(("POST", f"{FS}/users?documentId=TesterUid0000"), w.writes())
        self.assertIn("never shown", said)
        self.assertIn("done: every step is in place", said)

    def test_a_password_that_is_there_is_kept(self):
        w = World(bot_exists=True, bot_signs_in=True, profile=True, named=True)
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertEqual(w.vault_writes, [])
        self.assertEqual(w.vault[("homelab/arc/sandbox/vector", "password")], BOT_PW)
        self.assertIn("in place, kept", said)

    def test_the_dry_run_on_an_empty_entry_writes_nothing(self):
        w = World(vault_pw=False)
        code, said = self.run_setup(w)
        self.assertEqual(code, S.OK, said)
        self.assertEqual((w.vault_writes, w.writes(), w.prompts), ([], [], []))
        self.assertIn("would make the bot's password", said)
        self.assertIn("(never shown)", said)


    def test_an_account_that_exists_with_another_password_is_left_alone(self):
        w = World(bot_exists=True, bot_signs_in=False, profile=True)
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.FAILED)
        self.assertIn("reset-password", said)
        self.assertFalse([u for m, u in w.writes() if "/send/" in u], "never made twice")

    def test_an_encrypted_admin_room_gets_one_paste_and_no_command(self):
        w = World(room_encrypted=True, profile=True)
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.FAILED)
        self.assertIn("--admin-command | wl-copy", said)
        self.assertIsNone(w.sent)

    def test_the_paste_goes_to_a_pipe_only(self):
        w = World()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(S.setup(["--homelab", self.root, "--admin-command"], world=w), S.OK)
        self.assertEqual(out.getvalue(), f"!admin users create-user vector-sandbox {BOT_PW}")
        w.tty = lambda: True
        with self.assertRaises(S.Stop):
            S.setup(["--homelab", self.root, "--admin-command"], world=w)

    def test_a_server_that_makes_nothing_is_said_and_redacted(self):
        w = World(answer="Username is already taken", profile=True)
        w.http_orig = w.http
        code, said = self.run_setup(w, "--apply")
        self.assertEqual(code, S.FAILED)
        self.assertIn("didn't make it", said)
        self.assertEqual(len([u for m, u in w.writes() if "/redact/" in u]), 2)

    def test_the_firestore_step_uses_the_gcloud_login_that_may_read_bromigos_org(self):
        """2026-12-15: gcloud's active account was NOLGIA's, and bromigos-org answered 403. Each
        signed-in account is tried in turn; the one that may read is used and named; none switched."""
        w = World(vault_pw=True, bot_exists=True, bot_signs_in=True, named=True,
                  accounts=("admin@nolgia.ai", "owner@bromigos.example"), refused=("admin@nolgia.ai",))
        code, out = self.run_setup(w, "--apply")
        self.assertEqual(code, S.OK, out)
        self.assertIn("as owner@bromigos.example, after admin@nolgia.ai (403)", out)
        self.assertIn("written as owner@bromigos.example", out)
        self.assertNotIn("FAILED", out)

    def test_no_gcloud_login_that_may_read_says_so_and_changes_nothing(self):
        w = World(vault_pw=True, bot_exists=True, bot_signs_in=True, named=True,
                  accounts=("admin@nolgia.ai",), refused=("admin@nolgia.ai",))
        code, out = self.run_setup(w, "--apply")
        self.assertNotEqual(code, S.OK)
        self.assertIn("no gcloud login here may read bromigos-org's Firestore: tried admin@nolgia.ai (403)", out)
        self.assertNotIn(("POST", f"{FS}/users?documentId=TesterUid0000"), w.writes())

    def test_a_named_gcloud_account_is_the_only_one_tried(self):
        w = World(vault_pw=True, bot_exists=True, bot_signs_in=True, named=True,
                  accounts=("admin@nolgia.ai", "owner@bromigos.example"))
        code, out = self.run_setup(w, "--apply", "--gcloud-account", "admin@nolgia.ai")
        self.assertEqual(code, S.OK, out)
        self.assertIn("as admin@nolgia.ai", out)
        self.assertNotIn("owner@bromigos.example", out)

    def test_main_says_its_one_verb(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(S.main(["remove"]), S.BAD)
        self.assertIn("the one verb is setup", err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(S.main(["--help"]), S.OK)
        self.assertIn("bromigos lab sandbox setup [--apply]", out.getvalue())

    def test_the_steps_reuse_the_lab_s_own_commands(self):
        self.assertIs(S.Stop, S.labvault.Stop)
        self.assertEqual(S.VAULT_TAGS, ("builders", "vector-delegation", "sandbox-vector-proof"))


class VaultSet(unittest.TestCase):
    """The real World's Vault calls: the value on stdin, never in the command's arguments; an entry
    not there yet put whole; a refusal said in Vault's own words (2026-12-15: a patch of a missing
    entry failed, and its refusal was swallowed)."""

    class P:
        def __init__(self, code, out="", err=""):
            self.returncode, self.stdout, self.stderr = code, out, err

    def world(self, answers):
        ran = []

        def run(argv, **kw):
            ran.append((argv, kw))
            return answers(argv)
        w = S.World()
        w.run = run
        return w, ran

    def test_an_entry_that_is_there_gets_a_patch_with_the_value_on_stdin(self):
        entry = json.dumps({"data": {"data": {"on": "1"}}})
        w, ran = self.world(lambda argv: self.P(0, entry) if argv[2] == "get" else self.P(0))
        with mock.patch.object(S.shutil, "which", return_value="/usr/bin/vault"):
            w.vault_set("homelab/arc/sandbox/vector", "password", "s3cret-value")
        (get, _), (argv, kw) = ran
        self.assertEqual(get, ["vault", "kv", "get", "-mount=secret", "-format=json", "homelab/arc/sandbox/vector"])
        self.assertEqual(argv, ["vault", "kv", "patch", "-mount=secret", "homelab/arc/sandbox/vector", "password=-"])
        self.assertEqual(kw["input"], "s3cret-value")
        self.assertNotIn("s3cret-value", " ".join(argv))

    def test_an_entry_not_there_yet_is_put_whole_as_json_on_stdin(self):
        missing = self.P(2, "", "No value found at secret/data/homelab/arc/sandbox/vector")
        w, ran = self.world(lambda argv: missing if argv[2] == "get" else self.P(0))
        with mock.patch.object(S.shutil, "which", return_value="/usr/bin/vault"):
            w.vault_set("homelab/arc/sandbox/vector", "password", "s3cret-value")
        (_, _), (argv, kw) = ran
        self.assertEqual(argv, ["vault", "kv", "put", "-mount=secret", "homelab/arc/sandbox/vector", "-"])
        self.assertEqual(json.loads(kw["input"]), {"password": "s3cret-value"})
        self.assertNotIn("s3cret-value", " ".join(argv))

    def test_a_refusal_says_vaults_own_words_and_never_the_value(self):
        entry = json.dumps({"data": {"data": {}}})
        refused = self.P(2, "", "Error writing data to secret/data/x: Error making API request.\n\nURL: PATCH https://v/x\nCode: 403. Errors:\n\n* permission denied")
        w, _ = self.world(lambda argv: self.P(0, entry) if argv[2] == "get" else refused)
        with mock.patch.object(S.shutil, "which", return_value="/usr/bin/vault"), self.assertRaises(S.Stop) as caught:
            w.vault_set("homelab/arc/sandbox/vector", "password", "s3cret-value")
        self.assertIn("Error writing data to secret/data/x: Error making API request.", str(caught.exception))
        self.assertNotIn("s3cret-value", str(caught.exception))

    def test_a_read_that_fails_is_never_taken_for_a_missing_field(self):
        down = self.P(2, "", "Error making API request.\n\nURL: GET https://v\n* dial tcp: connection refused")
        w, ran = self.world(lambda argv: down)
        with mock.patch.object(S.shutil, "which", return_value="/usr/bin/vault"), self.assertRaises(S.Stop) as caught:
            w.vault_field("homelab/arc/sandbox/vector", "password")
        self.assertIn("didn't read secret/homelab/arc/sandbox/vector", str(caught.exception))
        self.assertEqual(len(ran), 1, "nothing written after a failed read")

    def test_a_field_is_read_from_the_entry(self):
        entry = json.dumps({"data": {"data": {"password": "pw", "on": ""}}})
        w, _ = self.world(lambda argv: self.P(0, entry))
        with mock.patch.object(S.shutil, "which", return_value="/usr/bin/vault"):
            self.assertEqual(w.vault_field("p", "password"), "pw")
            self.assertIsNone(w.vault_field("p", "on"), "an empty field is missing")
            self.assertIsNone(w.vault_field("p", "nope"))


if __name__ == "__main__":
    unittest.main()
