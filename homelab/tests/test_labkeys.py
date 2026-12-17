"""`bromigos lab keys` (labkeys.py): an outside provider's key into the lab's Vault, against a
stand-in Vault and a stand-in checkout of the lab repository. Nothing reaches a real Vault."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from bromigos_homelab import labkeys as K

GIF = {"name": "gif-provider", "path": "homelab/brodec-gif", "field": "api_key",
       "what": "KLIPY's API key for BRODEC's GIF relay", "from": "partner.klipy.com",
       "used_by": "helm/brodec-matrix gifRelay", "shape": "[A-Za-z0-9_-]{16,128}",
       "lands": "The relay picks it up within the hour."}
KEY = "kl_abcdefghijklmnop1234"


class Vault:
    """KV v2 at secret/, a capabilities check, check-and-set."""

    def __init__(self, entries=None, caps=("create", "update", "read")):
        self.entries = {k: dict(v) for k, v in (entries or {}).items()}
        self.versions = {k: 1 for k in self.entries}
        self.caps, self.calls = list(caps), []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/v1/sys/capabilities-self":
            return 200, {"capabilities": self.caps, body["paths"][0]: self.caps}
        kind, _, key = path.removeprefix("/v1/secret/").partition("/")
        if kind == "metadata":
            return (200, {"data": {"current_version": self.versions[key]}}) if key in self.entries else (404, {})
        if method == "GET":
            return (200, {"data": {"data": self.entries[key]}}) if key in self.entries else (404, {})
        if body["options"]["cas"] != self.versions.get(key, 0):
            return 400, {}
        self.entries[key] = dict(body["data"])
        self.versions[key] = self.versions.get(key, 0) + 1
        return 200, {}

    def writes(self):
        return [c for c in self.calls if c[0] == "POST" and c[1].startswith("/v1/secret/data/")]


class Pipe(io.StringIO):
    def isatty(self):
        return False


class Keys(unittest.TestCase):
    def setUp(self):
        self.homelab = self.enterContext(tempfile.TemporaryDirectory())
        os.makedirs(os.path.join(self.homelab, "vault"))
        self.write_list([GIF])
        env = mock.patch.dict(os.environ, {"VAULT_TOKEN": "stand-in"})
        env.start()
        self.addCleanup(env.stop)

    def write_list(self, keys):
        with open(os.path.join(self.homelab, K.LIST), "w") as handle:
            json.dump({"keys": keys}, handle)

    def run_set(self, vault, *extra, stdin=None, name="gif-provider"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = K.set_key([name, "--homelab", self.homelab, *extra], vault=vault, stdin=stdin or Pipe(KEY + "\n"))
            except K.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_without_apply_it_checks_and_writes_nothing_or_asks(self):
        vault = Vault()
        stdin = Pipe(KEY + "\n")
        code, said = self.run_set(vault, stdin=stdin)
        self.assertEqual(code, K.OK)
        self.assertEqual(vault.writes(), [])
        self.assertEqual(stdin.tell(), 0, "the key isn't asked for")
        self.assertIn("secret/homelab/brodec-gif (api_key)", said)
        self.assertIn("run it again with --apply", said.lower())

    def test_apply_stores_the_key_reads_it_back_and_never_shows_it(self):
        vault = Vault()
        code, said = self.run_set(vault, "--apply")
        self.assertEqual(code, K.OK)
        self.assertEqual(vault.entries["homelab/brodec-gif"], {"api_key": KEY})
        self.assertEqual(vault.writes()[0][2]["options"], {"cas": 0}, "a new entry: only if there's none")
        self.assertNotIn(KEY, said)
        self.assertIn("ends …1234", said)
        self.assertIn("within the hour", said)

    def test_spaces_around_a_paste_are_dropped(self):
        vault = Vault()
        code, _ = self.run_set(vault, "--apply", stdin=Pipe("  " + KEY[:10] + " " + KEY[10:] + " \r\n"))
        self.assertEqual(code, K.OK)
        self.assertEqual(vault.entries["homelab/brodec-gif"]["api_key"], KEY)

    def test_a_key_of_the_wrong_shape_is_refused_and_nothing_written(self):
        vault = Vault()
        code, said = self.run_set(vault, "--apply", stdin=Pipe("not a key!\n"))
        self.assertEqual(code, K.BAD)
        self.assertEqual(vault.writes(), [])
        self.assertIn("Nothing was stored", said)

    def test_a_key_that_is_there_is_kept_without_replace(self):
        vault = Vault({"homelab/brodec-gif": {"api_key": "kl_oldoldoldoldold9999"}})
        code, said = self.run_set(vault, "--apply")
        self.assertEqual(code, K.OK)
        self.assertEqual(vault.writes(), [])
        self.assertIn("kept", said)
        self.assertIn("…9999", said)

    def test_replace_keeps_the_entrys_other_fields_with_check_and_set(self):
        vault = Vault({"homelab/brodec-gif": {"api_key": "kl_oldoldoldoldold9999", "note": "x"}})
        code, _ = self.run_set(vault, "--apply", "--replace")
        self.assertEqual(code, K.OK)
        self.assertEqual(vault.entries["homelab/brodec-gif"], {"api_key": KEY, "note": "x"})
        self.assertEqual(vault.writes()[0][2]["options"], {"cas": 1})

    def test_a_change_in_between_is_refused_not_overwritten(self):
        vault = Vault({"homelab/brodec-gif": {"api_key": "kl_oldoldoldoldold9999"}})
        real = vault.__call__

        def racing(method, path, body=None):
            if method == "POST" and path.startswith("/v1/secret/data/"):
                vault.versions["homelab/brodec-gif"] += 1      # someone else wrote first
            return real(method, path, body)
        code, said = self.run_set(racing, "--apply", "--replace")
        self.assertEqual(code, K.FAILED)
        self.assertIn("changed while this ran", said)
        self.assertEqual(vault.entries["homelab/brodec-gif"]["api_key"], "kl_oldoldoldoldold9999")

    def test_a_login_that_may_not_write_stops_before_asking(self):
        vault = Vault(caps=("read",))
        stdin = Pipe(KEY + "\n")
        code, said = self.run_set(vault, "--apply", stdin=stdin)
        self.assertEqual(code, K.MISSING)
        self.assertEqual(stdin.tell(), 0)
        self.assertIn("may not write", said)

    def test_only_keys_the_lab_names(self):
        code, said = self.run_set(Vault(), "--apply", name="some-key")
        self.assertEqual(code, K.BAD)
        self.assertIn("It has: gif-provider", said)

    def test_a_list_entry_outside_homelab_is_refused(self):
        self.write_list([dict(GIF, path="sys/policy/root")])
        code, said = self.run_set(Vault(), "--apply")
        self.assertEqual(code, K.BAD)
        self.assertIn("homelab/", said)

    def test_no_vault_login_stops(self):
        with mock.patch.dict(os.environ, {"VAULT_TOKEN": ""}), mock.patch.object(K.labvault, "HOME", self.homelab):
            code, said = self.run_set(Vault(), "--apply")
        self.assertEqual(code, K.MISSING)
        self.assertIn("vault login", said)

    def test_list_names_each_key_and_where_it_comes_from(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = K.list_keys(["--homelab", self.homelab])
        self.assertEqual(code, K.OK)
        self.assertIn("gif-provider", out.getvalue())
        self.assertIn("partner.klipy.com", out.getvalue())


if __name__ == "__main__":
    unittest.main()
