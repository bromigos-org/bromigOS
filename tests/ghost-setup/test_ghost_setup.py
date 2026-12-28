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
if [ "$1" = setup ] || [ "$1" = tickets ]; then printf 'STDIN %s\\n' "$(cat)" >> "$log"; fi
if [ "$1" = tickets ]; then printf 'CA %s\\n' "${NODE_EXTRA_CA_CERTS:-}" >> "$log"; fi
exit "${GHOST_EXIT:-0}"
"""


class Vault(http.server.BaseHTTPRequestHandler):
    entries = {}
    seen = []
    read_only = set()

    def do_GET(self):
        Vault.seen.append((self.path, self.headers.get("X-Vault-Token")))
        if self.headers.get("X-Vault-Token") != TOKEN:
            return self.reply(403, {"errors": ["permission denied"]})
        data = Vault.entries.get(self.path)
        if data is None:
            return self.reply(404, {"errors": []})
        self.reply(200, {"data": {"data": data, "metadata": {"version": 1}}})

    def do_POST(self):
        Vault.seen.append(("POST " + self.path, self.headers.get("X-Vault-Token")))
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.headers.get("X-Vault-Token") != TOKEN or self.path in Vault.read_only:
            return self.reply(403, {"errors": ["permission denied"]})
        if self.path in Vault.entries and body.get("options", {}).get("cas") == 0:
            return self.reply(400, {"errors": ["check-and-set parameter did not match the current version"]})
        Vault.entries[self.path] = body["data"]
        self.reply(200, {"data": {"version": 1}})

    def reply(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


class Base(unittest.TestCase):
    """A stand-in Vault, a stand-in ghost, an overlay and a HOME of their own."""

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
        Vault.read_only = set()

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


class GhostSetup(Base):
    def test_the_key_goes_to_ghost_on_stdin_and_is_never_printed(self):
        p = self.run_setup()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.calls(), ["ARGS host pin",
                                        "ARGS setup --gateway https://gateway.example/v1 --key-stdin",
                                        f"STDIN {KEY}"])
        self.assertNotIn(KEY, p.stdout + p.stderr)
        self.assertIn("secret/lab/ghost/me", p.stdout)
        self.assertEqual(Vault.seen, [("/v1/secret/data/lab/ghost/me", TOKEN)])

    def test_claude_code_and_codex_get_ghosts_tools_from_a_ghost_that_has_them(self):
        lib = os.path.join(self.tmp.name, "harness")
        os.makedirs(os.path.join(lib, "bin"))
        os.makedirs(os.path.join(lib, "packages/talk/src"))
        open(os.path.join(lib, "packages/talk/src/index.js"), "w").close()
        os.rename(self.ghost, os.path.join(lib, "bin/ghost.mjs"))
        os.symlink(os.path.join(lib, "bin/ghost.mjs"), self.ghost)
        p = self.run_setup()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.calls()[-1], "ARGS mcp serve --add --once")
        p = self.run_setup(env={"GHOST_EXIT": "1"})      # a setup that failed offers nothing
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.calls().count("ARGS mcp serve --add --once"), 1)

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


TICKETS_KEY = "fixture-tickets-key"
MAP = {"schema": 1, "companies": [{"id": "acme", "name": "Acme", "orgs": ["acme-org"], "projects": [{"id": "ACME"}],
                                   "people": {"octo-cat": "octo"}}]}
FAKE_GH = """#!/bin/sh
# Your own GitHub login, as gh answers for it: `api user`, `api user/orgs`, and
# `api -H ... repos/<owner>/<repo>/contents/ghost-companies.json` (the map for GH_MAP_REPO only)
printf '%s\\n' "$*" >> "$GH_LOG"
case "$*" in
  "api user --jq .login") echo "${GH_LOGIN:-octo-cat}";;
  "api user/orgs --jq .[].login") printf 'other-org\\nacme-org\\n';;
  *"repos/$GH_MAP_REPO/contents/ghost-companies.json")
    if [ -n "$GH_FAIL" ]; then echo "$GH_FAIL" >&2; exit 1; fi
    cat "$GH_MAP";;
  *) echo "HTTP 404: Not Found" >&2; exit 1;;
esac
"""


class Service(http.server.BaseHTTPRequestHandler):
    """A ticket service: its hello asks for a key."""

    def do_GET(self):
        self.send_response(401 if self.path == "/v1/ghost/hello" else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_):
        pass


class Tickets(Base):
    """Step 4, with nothing filled in: the company map found with the person's own GitHub login
    (`gh`), their name from its `people`, their own key made in Vault when missing, both to
    `ghost tickets setup`."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=cls.service.serve_forever, daemon=True).start()
        cls.service_url = f"http://127.0.0.1:{cls.service.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.service.shutdown()
        super().tearDownClass()

    KEY_PATH = "/v1/secret/data/lab/arc/ghost-tickets/acme/octo"

    def setUp(self):
        super().setUp()
        t = self.tmp.name
        self.bin = os.path.join(t, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "gh"), "w") as f:
            f.write(FAKE_GH)
        os.chmod(os.path.join(self.bin, "gh"), 0o755)
        self.map = os.path.join(t, "map.json")
        with open(self.map, "w") as f:
            json.dump(MAP, f)
        self.gh_log = os.path.join(t, "gh.log")
        # The overlay as a lab has it: Vault, the gateway, vault.root, the LAN's domain. Nothing about tickets.
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example", "ghost_tickets": self.service_url},
                            "vault": {"root": "secret/lab", "paths": {"ghost_gateway": "secret/lab/ghost/me"}}})
        Vault.entries[self.KEY_PATH] = {"token": TICKETS_KEY}

    def run_tickets(self, *args, env=None):
        e = {"PATH": self.bin + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"), "GH_LOG": self.gh_log, "GH_MAP": self.map,
             "GH_MAP_REPO": "acme-org/agents"}
        e.update(env or {})
        return self.run_setup(*args, env=e)

    def kept_map(self, repo="acme-org-agents"):
        return os.path.join(self.home, ".config", "ghost-shift", "companies", f"{repo}.json")

    def tickets_calls(self):
        return [c for c in self.calls() if c.startswith(("ARGS tickets", "STDIN", "CA"))][-3:]

    def test_nothing_to_fill_in_the_map_found_and_the_key_handed_over(self):
        with open(os.path.join(self.home, ".config/homelab/homelab-ca.crt"), "w") as f:
            f.write("ca")
        p = self.run_tickets()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.tickets_calls(), [f"ARGS tickets setup --url {self.service_url} --companies {self.kept_map()} --key-stdin",
                                                f"STDIN {TICKETS_KEY}",
                                                f"CA {os.path.join(self.home, '.config/homelab/homelab-ca.crt')}"])
        with open(self.kept_map()) as f:
            self.assertEqual(json.load(f), MAP)
        self.assertIn("acme as octo", p.stdout)
        self.assertNotIn(TICKETS_KEY, p.stdout + p.stderr)
        self.assertIn((self.KEY_PATH, TOKEN), Vault.seen)
        self.assertFalse(any(path.startswith("POST") for path, _ in Vault.seen), "a key that exists is never replaced")

    def test_a_missing_key_is_made_with_your_own_login_and_never_shown(self):
        del Vault.entries[self.KEY_PATH]
        p = self.run_tickets()
        self.assertEqual(p.returncode, 0, p.stderr)
        made = Vault.entries[self.KEY_PATH]["token"]
        self.assertRegex(made, r"^[0-9a-f]{64}$")
        self.assertIn(f"STDIN {made}", self.calls())
        self.assertIn(("POST " + self.KEY_PATH, TOKEN), Vault.seen)
        self.assertIn("made now", p.stdout)
        self.assertNotIn(made, p.stdout + p.stderr)

    def test_a_login_that_may_not_write_its_key_says_whose_step_it_is(self):
        del Vault.entries[self.KEY_PATH]
        Vault.read_only = {self.KEY_PATH}
        p = self.run_tickets()
        self.assertEqual(p.returncode, 2)
        self.assertIn("--tags ghost-tickets", p.stderr)
        self.assertFalse(any(c.startswith("ARGS tickets") for c in self.calls()))

    def test_the_service_at_the_lans_own_name_when_the_overlay_names_none(self):
        self.write_overlay({"endpoints": {"vault": self.vault, "litellm": "https://gateway.example"},
                            "vault": {"root": "secret/lab", "paths": {"ghost_gateway": "secret/lab/ghost/me"}},
                            "lan": {"domain": "lab.invalid"}})
        p = self.run_tickets()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("no ticket service at https://ghost-tickets.lab.invalid", p.stdout)
        self.assertFalse(any(c.startswith("ARGS tickets") for c in self.calls()))
        self.assertFalse(os.path.exists(self.gh_log), "nothing asked of GitHub without a service")

    def test_options_override_what_it_finds(self):
        Vault.entries["/v1/secret/data/other/path"] = {"k": TICKETS_KEY}
        p = self.run_tickets("--tickets", self.service_url + "/", "--tickets-vault", "secret/other/path#k", "--companies", "acme-org/other",
                             "--store", "file", env={"GH_MAP_REPO": "acme-org/other"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"ARGS tickets setup --url {self.service_url} --companies {self.kept_map('acme-org-other')} --key-stdin --store file",
                      self.calls())

    def test_no_tickets_skips_them(self):
        p = self.run_tickets("--no-tickets")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(any(c.startswith("ARGS tickets") for c in self.calls()))
        self.assertFalse(os.path.exists(self.gh_log))

    def test_no_map_in_any_of_your_organisations_or_one_that_is_not_a_map(self):
        p = self.run_tickets(env={"GH_MAP_REPO": "nobody/agents"})
        self.assertEqual(p.returncode, 2)
        self.assertIn("none of your GitHub organisations has a company map", p.stderr)
        with open(self.map, "w") as f:
            f.write('{"companies": "x"}')
        p = self.run_tickets()
        self.assertEqual(p.returncode, 2)
        self.assertIn("isn't a company map", p.stderr)
        self.assertFalse(any(c.startswith("ARGS tickets") for c in self.calls()))

    def test_a_map_that_does_not_name_you(self):
        p = self.run_tickets(env={"GH_LOGIN": "stranger"})
        self.assertEqual(p.returncode, 2)
        self.assertIn("doesn't name you (stranger)", p.stderr)
        self.assertFalse(any(path.startswith("POST") for path, _ in Vault.seen))


class TicketsKey(Tickets):
    """`bromigos ghost tickets-key`: the same lookups, the key made or checked apart, never shown."""

    def key(self, *args, env=None):
        e = {"PATH": self.bin + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"), "GH_LOG": self.gh_log, "GH_MAP": self.map,
             "GH_MAP_REPO": "acme-org/agents", "HOME": self.home, "BROMIGOS_PRIVATE_CONFIG": self.overlay,
             "PYTHONPATH": os.path.join(ROOT, "lib"), "VAULT_TOKEN": TOKEN}
        e.update(env or {})
        return subprocess.run([sys.executable, os.path.join(ROOT, "bin", "bromigos-ghost-tickets-key"), *args],
                              env=e, capture_output=True, text=True, timeout=30)

    def test_check_make_and_keep(self):
        del Vault.entries[self.KEY_PATH]
        p = self.key("--check")
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "missing: secret/lab/arc/ghost-tickets/acme/octo token (acme as octo)"))
        p = self.key()
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "made: secret/lab/arc/ghost-tickets/acme/octo token (acme as octo)"))
        made = Vault.entries[self.KEY_PATH]["token"]
        self.assertNotIn(made, p.stdout + p.stderr)
        p = self.key()
        self.assertEqual(p.stdout.strip(), "kept: secret/lab/arc/ghost-tickets/acme/octo token (acme as octo)")
        self.assertEqual(Vault.entries[self.KEY_PATH]["token"], made)

    def test_bad_options(self):
        p = self.key("--nope")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown option", p.stderr)


# The step-4 tests run once, under Tickets; TicketsKey adds its own.
for _name in [n for n in vars(Tickets) if n.startswith("test_")]:
    setattr(TicketsKey, _name, None)
