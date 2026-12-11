"""`bromigos lab egress-ca` (labegressca.py): a company's egress CA and proxy token in Vault, by
the lab repository's own script, against a stand-in Vault (metadata only), a stand-in lab
repository and a stand-in runner that writes down what it was asked to run. Nothing reaches a
real Vault, and no value is ever shown."""
import contextlib
import io
import os
import tempfile
import unittest

from bromigos_homelab import labegressca as E

SCRIPT = """#!/usr/bin/env bash
permitted=(github.com npmjs.org anthropic.com)
"""
TOKEN = "hvs.owners-own-token-never-shown"


class Vault:
    def __init__(self, there=(), status=None):
        self.there, self.status, self.calls = set(there), status, []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if self.status:
            return self.status, {}
        return (200, {"data": {"versions": {}}}) if path.rsplit("/", 1)[-1] in self.there else (404, {})


class Runner:
    def __init__(self, vault, company, code=0):
        self.vault, self.company, self.code, self.ran = vault, company, code, []

    def __call__(self, args, cwd, env):
        self.ran.append((args, cwd, env))
        if self.code == 0:
            self.vault.there.add(self.company)
        return self.code


class EgressCa(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "scripts"))
        with open(os.path.join(self.tmp.name, "scripts", "egress-ca.sh"), "w") as f:
            f.write(SCRIPT)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, argv, vault, run=None, which=lambda tool: "/usr/bin/" + tool):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = E.egress_ca(argv + ["--homelab", self.tmp.name], vault=vault, run=run, which=which,
                                   fetch=lambda name, override, env, say: override, addr="https://vault.example", token=TOKEN)
            except E.Stop as stop:
                code = stop.code
                print(stop.words, file=err)
        text = out.getvalue() + err.getvalue()
        self.assertNotIn(TOKEN, text, "never the login")
        return code, text

    def test_without_apply_it_says_what_it_would_write_and_changes_nothing(self):
        vault = Vault()
        run = Runner(vault, "sandbox")
        code, text = self.call(["sandbox"], vault, run)
        self.assertEqual(code, E.OK)
        self.assertIn("secret/homelab/arc/egress/sandbox isn't there: would make a new CA", text)
        self.assertIn("ca_crt, ca_key and proxy_token", text)
        self.assertIn("github.com npmjs.org anthropic.com", text, "the script's own list")
        self.assertIn("run it again with --apply", text)
        self.assertEqual(run.ran, [])
        self.assertEqual([c[0] for c in vault.calls], ["GET"], "metadata only")
        self.assertEqual(vault.calls[0][1], "/v1/secret/metadata/homelab/arc/egress/sandbox")

    def test_apply_runs_the_labs_own_script_with_the_login_in_its_environment_and_checks_the_entry(self):
        vault = Vault()
        run = Runner(vault, "sandbox")
        code, text = self.call(["sandbox", "--apply"], vault, run)
        self.assertEqual(code, E.OK)
        [(args, cwd, env)] = run.ran
        self.assertEqual((args, cwd), (["bash", "scripts/egress-ca.sh", "sandbox"], self.tmp.name))
        self.assertEqual((env["VAULT_TOKEN"], env["VAULT_ADDR"]), (TOKEN, "https://vault.example"))
        self.assertIn("done: secret/homelab/arc/egress/sandbox is there", text)

    def test_an_entry_that_is_there_is_never_replaced_and_recertify_keeps_its_key(self):
        vault = Vault(there={"bromigos"})
        run = Runner(vault, "bromigos")
        code, text = self.call(["bromigos", "--apply"], vault, run)
        self.assertEqual((code, run.ran), (E.OK, []))
        self.assertIn("already there", text)
        code, text = self.call(["bromigos", "--recertify", "--apply"], vault, run)
        self.assertEqual(code, E.OK)
        self.assertEqual(run.ran[0][0], ["bash", "scripts/egress-ca.sh", "bromigos", "--recertify"])
        self.assertIn("ca_crt only; the key and the proxy token stay", text)
        code, text = self.call(["nolgia", "--recertify"], Vault(), Runner(Vault(), "nolgia"))
        self.assertEqual(code, E.MISSING)
        self.assertIn("isn't there yet", text)

    def test_a_failed_script_or_a_missing_entry_after_it_fails(self):
        vault = Vault()
        code, text = self.call(["sandbox", "--apply"], vault, Runner(vault, "sandbox", code=1))
        self.assertEqual(code, E.FAILED)
        self.assertIn("the script failed", text)
        code, text = self.call(["sandbox", "--apply"], Vault(), Runner(Vault(), "sandbox"))
        self.assertEqual(code, E.FAILED)
        self.assertIn("isn't there", text)

    def test_bad_names_options_tools_and_vault_answers_stop_before_anything_runs(self):
        for argv, code in ((["Sandbox"], E.BAD), (["../x"], E.BAD), ([], E.BAD), (["sandbox", "--rotate"], E.BAD)):
            with self.subTest(argv=argv):
                self.assertEqual(self.call(argv, Vault())[0], code)
        code, text = self.call(["sandbox"], Vault(), which=lambda tool: None if tool == "openssl" else "/x")
        self.assertEqual(code, E.MISSING)
        self.assertIn("openssl", text)
        code, text = self.call(["sandbox"], Vault(status=403))
        self.assertEqual(code, E.MISSING)
        self.assertIn("answered 403", text)

    def test_the_scripts_output_is_shown_but_never_a_value(self):
        lines = []
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "s.sh"), "w") as f:
                f.write("echo 'subject=CN = bromigos lane egress CA (sandbox)'\necho '-----BEGIN PRIVATE KEY-----'\n"
                        "echo 'proxy_token=abc'\necho 'stored at secret/homelab/arc/egress/sandbox'\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = E.run_script(["bash", "s.sh"], d, dict(os.environ))
            lines = out.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("subject=CN = bromigos lane egress CA (sandbox)", lines)
        self.assertIn("stored at secret/homelab/arc/egress/sandbox", lines)
        self.assertNotIn("BEGIN", lines)
        self.assertNotIn("abc", lines)


if __name__ == "__main__":
    unittest.main()
