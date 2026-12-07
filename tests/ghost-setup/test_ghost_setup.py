"""`bromigos ghost setup` (bin/bromigos-ghost-setup): the key from Vault to ghost.

A stand-in Vault on 127.0.0.1, a stand-in `ghost` that writes down what it was given, and a
private overlay and HOME in a temporary folder. Nothing reaches a real Vault or gateway.

    python -m unittest discover -s tests/ghost-setup
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "bin", "bromigos-ghost-setup")
KEY = "fixture-gateway-key"
TOKEN = "fixture-users-own-login"

FAKE_GHOST = """#!/bin/sh
# writes down each call: its arguments, then what came on stdin for `setup`
log="$GHOST_LOG"
printf 'ARGS %s\\n' "$*" >> "$log"
if [ "$1" = setup ]; then printf 'STDIN %s\\n' "$(cat)" >> "$log"; fi
exit "${GHOST_EXIT:-0}"
"""


class Vault(http.server.BaseHTTPRequestHandler):
    entries = {}
    seen = []

    def do_GET(self):
        Vault.seen.append((self.path, self.headers.get("X-Vault-Token")))
        if self.headers.get("X-Vault-Token") != TOKEN:
            return self.reply(403, {"errors": ["permission denied"]})
        data = Vault.entries.get(self.path)
        if data is None:
            return self.reply(404, {"errors": []})
        self.reply(200, {"data": {"data": data, "metadata": {"version": 1}}})

    def reply(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


class GhostSetup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Vault)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.vault = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.home = os.path.join(t, "home")
        os.makedirs(os.path.join(self.home, ".config/homelab"))
        self.ghost = os.path.join(t, "ghost")
        with open(self.ghost, "w") as f:
            f.write(FAKE_GHOST)
        os.chmod(self.ghost, 0o755)
        self.log = os.path.join(t, "ghost.log")
        self.overlay = os.path.join(t, "private.json")
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example"},
                            "vault": {"paths": {"ghost_gateway": "secret/lab/ghost/me"}}})
        Vault.entries = {"/v1/secret/data/lab/ghost/me": {"gateway_key": KEY, "other": "x"}}
        Vault.seen = []

    def write_overlay(self, data):
        with open(self.overlay, "w") as f:
            json.dump(data, f)

    def run_setup(self, *args, token=TOKEN, token_file=None, env=None):
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home, "BROMIGOS_GHOST": self.ghost,
             "GHOST_LOG": self.log, "BROMIGOS_PRIVATE_CONFIG": self.overlay,
             "PYTHONPATH": os.path.join(ROOT, "lib")}
        if token is not None:
            e["VAULT_TOKEN"] = token
        if token_file is not None:
            with open(os.path.join(self.home, ".vault-token"), "w") as f:
                f.write(token_file + "\n")
        e.update(env or {})
        p = subprocess.run([sys.executable, SCRIPT, *args], env=e, capture_output=True, text=True, timeout=30)
        return p

    def calls(self):
        try:
            with open(self.log) as f:
                return f.read().splitlines()
        except OSError:
            return []

    def test_the_key_goes_to_ghost_on_stdin_and_is_never_printed(self):
        p = self.run_setup()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.calls(), ["ARGS host pin",
                                        "ARGS setup --gateway https://gateway.example/v1 --key-stdin",
                                        f"STDIN {KEY}"])
        self.assertNotIn(KEY, p.stdout + p.stderr)
        self.assertIn("secret/lab/ghost/me", p.stdout)
        self.assertEqual(Vault.seen, [("/v1/secret/data/lab/ghost/me", TOKEN)])

    def test_the_users_own_login_file_when_no_token_in_the_environment(self):
        p = self.run_setup(token=None, token_file=TOKEN)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"STDIN {KEY}", self.calls())

    def test_no_login_says_so_and_runs_nothing(self):
        p = self.run_setup(token=None)
        self.assertEqual(p.returncode, 2)
        self.assertIn("vault login", p.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(Vault.seen, [])

    def test_a_login_that_may_not_read_it(self):
        p = self.run_setup(token="fixture-someone-else")
        self.assertEqual(p.returncode, 2)
        self.assertIn("may not read secret/lab/ghost/me", p.stderr)
        self.assertEqual(self.calls(), [])

    def test_nothing_there_yet_or_no_such_field(self):
        Vault.entries = {}
        p = self.run_setup()
        self.assertIn("nothing in Vault at secret/lab/ghost/me yet", p.stderr)
        Vault.entries = {"/v1/secret/data/lab/ghost/me": {"other": "x"}}
        p = self.run_setup()
        self.assertIn("has no field gateway_key", p.stderr)
        self.assertEqual(self.calls(), [])

    def test_options_override_the_overlay_and_pass_through(self):
        Vault.entries["/v1/secret/data/elsewhere"] = {"k": "fixture-other"}
        ca = os.path.join(self.home, ".config/homelab/homelab-ca.crt")
        open(ca, "w").close()
        p = self.run_setup("--gateway", "https://other.example/v1/", "--vault=secret/elsewhere#k", "--store", "file", "--no-doctor")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.calls()[1:], [f"ARGS setup --gateway https://other.example/v1 --key-stdin --ca {ca} --store file --no-doctor",
                                            "STDIN fixture-other"])

    def test_an_endpoint_already_ending_in_v1_is_kept(self):
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example/v1/"},
                            "vault": {"paths": {"ghost_gateway": "secret/lab/ghost/me#gateway_key"}}})
        self.run_setup()
        self.assertIn("ARGS setup --gateway https://gateway.example/v1 --key-stdin", self.calls())

    def test_the_default_path_is_under_the_overlays_vault_root(self):
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example"},
                            "vault": {"root": "secret/lab/"}})
        Vault.entries["/v1/secret/data/lab/ghost/gateway"] = {"gateway_key": "fixture-default"}
        p = self.run_setup()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("STDIN fixture-default", self.calls())
        self.assertEqual(Vault.seen, [("/v1/secret/data/lab/ghost/gateway", TOKEN)])

    def test_without_the_overlay_it_says_what_to_add(self):
        self.write_overlay({})
        p = self.run_setup()
        self.assertEqual(p.returncode, 2)
        self.assertIn("endpoints.litellm", p.stderr)
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example"}})
        p = self.run_setup()
        self.assertIn("vault.paths.ghost_gateway", p.stderr)
        self.assertEqual(self.calls(), [])

    def test_ghosts_failure_is_its_exit_code(self):
        p = self.run_setup(env={"GHOST_EXIT": "3"})
        self.assertEqual(p.returncode, 3)
        self.assertEqual(self.calls(), ["ARGS host pin"], "setup isn't tried when OpenCode couldn't be fetched")

    def test_bad_options(self):
        for args, said in ((["--store", "vault"], "keyring or file"), (["--gateway"], "needs a value"), (["--key", "x"], "unknown option")):
            p = self.run_setup(*args)
            self.assertEqual(p.returncode, 2, args)
            self.assertIn(said, p.stderr)
        self.assertEqual(Vault.seen, [])


if __name__ == "__main__":
    unittest.main()
