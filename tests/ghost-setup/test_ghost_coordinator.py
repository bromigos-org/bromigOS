"""`bromigos ghost setup coordinator` (lib/bromigos_ghost_coordinator.py): ghost set up for the
coordinator's job, and nothing changed when it runs again.

The stand-in Vault, overlay and HOME of test_ghost_setup.py; a stand-in ghost that writes the gateway
into ghost.json as the real one does, a stand-in bromigos-mcp, and a machine.toml of the test's own.

    python -m unittest discover -s tests/ghost-setup
"""
import json
import os

from test_ghost_setup import KEY, Base

FAKE_GHOST = """#!/bin/sh
log="$GHOST_LOG"
printf 'ARGS %s\\n' "$*" >> "$log"
if [ "$1" = setup ] || [ "$1" = tickets ]; then printf 'STDIN %s\\n' "$(cat)" >> "$log"; fi
if [ "$1" = setup ]; then
  mkdir -p "$HOME/.config/ghost-shift"
  printf '{"gateway": {"url": "%s", "key": "keyring"}}\\n' "$3" > "$HOME/.config/ghost-shift/ghost.json"
fi
if [ "$1" = whoami ]; then exit "${GHOST_WHOAMI_EXIT:-1}"; fi
exit 0
"""

FAKE_MCP = """#!/bin/sh
printf 'MCP %s VAULT_CONFIG_PATH=%s\\n' "$*" "${VAULT_CONFIG_PATH:-}" >> "$GHOST_LOG"
echo "Seat $4: signed in."
"""

MACHINE = """[machine]
name = "desk"

[remote_terminal]
enabled = true
"""


class Coordinator(Base):
    def setUp(self):
        super().setUp()
        t = self.tmp.name
        with open(self.ghost, "w") as f:
            f.write(FAKE_GHOST)
        self.mcp = os.path.join(t, "bromigos-mcp")
        with open(self.mcp, "w") as f:
            f.write(FAKE_MCP)
        os.chmod(self.mcp, 0o755)
        self.folder = os.path.join(self.home, "org")
        os.makedirs(self.folder)
        self.wrapper = os.path.join(t, "push-wrapper.sh")
        with open(self.wrapper, "w") as f:
            f.write("#!/bin/sh\nexec \"$@\"\n")
        os.chmod(self.wrapper, 0o755)
        self.vault_config = os.path.join(t, "vault.hcl")
        open(self.vault_config, "w").close()
        self.machine = os.path.join(t, "machine.toml")
        with open(self.machine, "w") as f:
            f.write(MACHINE)
        self.gdir = os.path.join(self.home, ".config", "ghost-shift")
        os.makedirs(os.path.join(self.home, ".config", "bromigos"))
        with open(os.path.join(self.home, ".config", "bromigos", "ghosts.toml"), "w") as f:
            f.write('url = "https://sessions.example.org"\ncompany = "example-co"\n')

    def coordinator(self, *args, env=None):
        e = {"BROMIGOS_MCP": self.mcp, "BRODEC_MACHINE_TOML": self.machine}
        e.update(env or {})
        return self.run_setup("coordinator", "--folder", self.folder, *args, env=e)

    def files(self):
        out = {}
        for name in ("ghost.json", "coordinator-rules.md", "coordinator.json"):
            try:
                with open(os.path.join(self.gdir, name)) as f:
                    out[name] = f.read()
            except OSError:
                out[name] = None
        with open(self.machine) as f:
            out["machine.toml"] = f.read()
        return out

    def config(self):
        with open(os.path.join(self.gdir, "ghost.json")) as f:
            return json.load(f)

    def test_first_run_sets_everything_and_the_second_changes_nothing(self):
        p = self.coordinator("--wrapper", self.wrapper, "--vault-config", self.vault_config)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn(KEY, p.stdout + p.stderr)
        calls = self.calls()
        self.assertIn("ARGS setup --gateway https://gateway.example/v1 --key-stdin", calls)
        self.assertIn(f"MCP check --seat vector VAULT_CONFIG_PATH={self.vault_config}", calls)
        cfg = self.config()
        self.assertEqual(cfg["gateway"]["url"], "https://gateway.example/v1")
        server = cfg["mcp"]["servers"]["bromigos"]
        self.assertEqual(server["command"], [self.mcp, "serve", "--seat", "vector"])
        self.assertEqual(server["environment"], {"VAULT_CONFIG_PATH": self.vault_config})
        self.assertEqual(server["readOnlyTools"], ["flow", "search"])
        rules = os.path.join(self.gdir, "coordinator-rules.md")
        self.assertEqual(cfg["context"]["instructions"], [rules])
        self.assertEqual(cfg["companyFolders"], {"~/org": "example-co"})
        self.assertEqual(cfg["account"], {"store": "https://sessions.example.org"})
        self.assertEqual(cfg["jobs"], {"lead": {"shell": "full"}}, "the Lead runs the long waits itself")
        with open(rules) as f:
            text = f.read()
        self.assertIn(f"{self.wrapper} git push -u origin BRANCH", text)
        self.assertIn("Never merge a pull request from a job", text)
        self.assertIn("[ghost]\nenabled = true", self.files()["machine.toml"])
        self.assertIn("[remote_terminal]\nenabled = true", self.files()["machine.toml"])
        self.assertIn("ghost login", p.stdout)

        before = self.files()
        open(self.log, "w").close()
        again = self.coordinator()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.files(), before)
        self.assertNotIn("changed:", again.stdout)
        self.assertGreaterEqual(again.stdout.count("kept:"), 6)
        self.assertFalse([c for c in self.calls() if c.startswith("ARGS setup")], "the gateway step is not run again")

    def test_print_writes_and_runs_nothing(self):
        p = self.coordinator("--wrapper", self.wrapper, "--print")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "ghost.json")))
        self.assertEqual(self.files()["machine.toml"], MACHINE)
        self.assertIn('"bromigos"', p.stdout)
        self.assertIn("would turn on ghost sessions in BRODEC", p.stdout)
        self.assertIn("nothing was written", p.stdout)

    def test_print_hides_anything_that_sounds_secret(self):
        os.makedirs(self.gdir)
        with open(os.path.join(self.gdir, "ghost.json"), "w") as f:
            json.dump({"gateway": {"url": "https://gateway.example/v1"},
                       "mcp": {"servers": {"other": {"type": "local", "command": ["x"], "environment": {"API_TOKEN": "fixture-secret"}}}}}, f)
        p = self.coordinator("--print", "--no-machine")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("fixture-secret", p.stdout)
        self.assertIn('"API_TOKEN": "<hidden>"', p.stdout)

    def test_everything_else_in_ghost_json_is_kept(self):
        os.makedirs(self.gdir)
        mine = os.path.join(self.home, "my-rules.md")
        open(mine, "w").close()
        with open(os.path.join(self.gdir, "ghost.json"), "w") as f:
            json.dump({"gateway": {"url": "https://gateway.example/v1"}, "models": {"local": "qwen3:8b"},
                       "mcp": {"servers": {"docs": {"type": "remote", "url": "https://docs.example/mcp"},
                                           "bromigos": {"type": "local", "command": ["old"], "timeout": 30000}}},
                       "context": {"instructions": [mine], "skills": False},
                       "companyFolders": {"~/work/acme": "acme"}}, f)
        p = self.coordinator("--no-machine", "--no-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        cfg = self.config()
        self.assertEqual(cfg["models"], {"local": "qwen3:8b"})
        self.assertIn("docs", cfg["mcp"]["servers"])
        self.assertEqual(cfg["mcp"]["servers"]["bromigos"]["timeout"], 30000)
        self.assertEqual(cfg["context"]["instructions"], [mine, os.path.join(self.gdir, "coordinator-rules.md")])
        self.assertIs(cfg["context"]["skills"], False)
        self.assertEqual(cfg["companyFolders"], {"~/work/acme": "acme", "~/org": "example-co"})
        self.assertNotIn("ARGS setup --gateway https://gateway.example/v1 --key-stdin", self.calls())

    def test_the_folders_claude_code_mcp_entry_gives_the_paths(self):
        platform = os.path.join(self.home, "platform")
        os.makedirs(platform)
        with open(os.path.join(self.folder, ".mcp.json"), "w") as f:
            json.dump({"mcpServers": {"bromigos": {"command": "x", "env": {"VAULT_CONFIG_PATH": self.vault_config,
                                                                            "BROMIGOS_PLATFORM_REPO": platform,
                                                                            "SOME_TOKEN": "fixture-secret"}}}}, f)
        p = self.coordinator("--no-machine", "--no-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        env = self.config()["mcp"]["servers"]["bromigos"]["environment"]
        self.assertEqual(env, {"BROMIGOS_PLATFORM_REPO": platform, "VAULT_CONFIG_PATH": self.vault_config})
        self.assertNotIn("fixture-secret", json.dumps(self.files()))

    def test_without_a_wrapper_nothing_is_pushed(self):
        p = self.coordinator("--no-machine", "--no-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        rules = self.files()["coordinator-rules.md"]
        self.assertIn("nothing is pushed", rules)
        self.assertNotIn("git push -u", rules)

    def test_a_rules_file_dropped_later_leaves_ghost_json(self):
        extra = os.path.join(self.home, "extra.md")
        open(extra, "w").close()
        self.coordinator("--also-read", extra, "--no-machine", "--no-check")
        self.assertIn(extra, self.config()["context"]["instructions"])
        other = os.path.join(self.home, "other.md")
        open(other, "w").close()
        self.coordinator("--also-read", other, "--no-machine", "--no-check")
        listed = self.config()["context"]["instructions"]
        self.assertNotIn(extra, listed)
        self.assertIn(other, listed)

    def test_a_ghost_section_that_is_off_is_turned_on_and_the_rest_kept(self):
        with open(self.machine, "w") as f:
            f.write(MACHINE + "\n[ghost]\nenabled = false\nauto_hard_denies = true\n\n[sessions]\nenabled = true\n")
        p = self.coordinator("--no-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = self.files()["machine.toml"]
        self.assertIn("[ghost]\nenabled = true\nauto_hard_denies = true\n", text)
        self.assertIn("[sessions]\nenabled = true", text)

    def test_no_machine_agent_says_so_and_goes_on(self):
        os.unlink(self.machine)
        p = self.coordinator("--no-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("isn't set up on this computer", p.stdout)

    def test_a_wrong_option_or_company_stops_before_anything(self):
        p = self.coordinator("--nope")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown option --nope", p.stderr)
        p = self.coordinator("--company", "Not A Name")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "ghost.json")))


if __name__ == "__main__":
    import unittest
    unittest.main()
