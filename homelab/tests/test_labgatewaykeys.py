"""`bromigos lab gateway-keys` (labgatewaykeys.py): the lab's own litellm-keys playbook with the
person's own Vault login, against a stand-in lab repository, a stand-in git and a stand-in runner
that writes down each playbook run and answers with Ansible's own screen. Nothing reaches a real
Vault, gateway or playbook."""
import contextlib
import io
import os
import tempfile
import unittest

from bromigos_homelab import labgatewaykeys as G
from bromigos_homelab import labvault as V

KEYS = """# comments name keys too: - alias: not-a-key
- alias: bromigo
  models: [hive, gpt-6.2-sol]
  vault: {path: homelab/bromigo, field: litellm_api_key}
- alias: bromigos-schedules
  models: [hive]
- alias: gnosis
  models: [hive, local]
  vault: {path: homelab/gnosis, field: litellm_api_key}
"""

HEAD = "a" * 40


def screen(gnosis="(no key: made with a new value, written first to Vault homelab/gnosis litellm_api_key) -> ['hive', 'local']",
           bromigo="['hive'] -> ['gpt-6.2-sol', 'hive']", leak=""):
    """What ansible-playbook prints (playbook.QUIET_ENV's format) for the keys play."""
    def item(alias, msg):
        return f'ok: [localhost] => (item={alias}) => {{\n    "msg": "{alias}: {msg}"\n}}'
    return "\n".join([
        "PLAY [LiteLLM virtual keys' model lists] ***",
        "TASK [The checkout is the current master] ***",
        "ok: [localhost]",
        "TASK [Find each managed key by its alias] ***",
        "ok: [localhost] => (item=None)",
        "TASK [What changes (alias, models now, models wanted)] ***",
        item("bromigo", bromigo),
        item("bromigos-schedules", "['hive'] -> ['hive'] (no change)"),
        item("gnosis", gnosis),
        "TASK [Set each key's models to its list] ***",
        "changed: [localhost] => (item=None)" + (f" => {{\"msg\": \"{leak}\"}}" if leak else ""),
        "PLAY RECAP ***",
    ])


AFTER = screen(gnosis="['hive', 'local'] -> ['hive', 'local'] (no change)",
               bromigo="['gpt-6.2-sol', 'hive'] -> ['gpt-6.2-sol', 'hive'] (no change)")


class Runner:
    def __init__(self, results=None):
        self.ran, self.results = [], list(results or [])

    def __call__(self, args, cwd):
        self.ran.append((args, cwd))
        return self.results.pop(0) if self.results else (0, AFTER)


class Git:
    def __init__(self, head=HEAD, remote=HEAD, changes=""):
        self.head, self.remote, self.changes, self.ran = head, remote, changes, []

    def __call__(self, args, cwd):
        self.ran.append(args)
        if args[:1] == ["rev-parse"]:
            return 0, self.head if args[1] == "HEAD" else self.remote
        if args[:1] == ["status"]:
            return 0, self.changes
        return 1, ""


class Keys(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.ansible = os.path.join(self.homelab, "ansible")
        os.makedirs(os.path.join(self.ansible, "playbooks", "services"))
        for book in (G.PLAYBOOK, G.ROTATE_PLAYBOOK):
            with open(os.path.join(self.ansible, book), "w") as handle:
                handle.write("---\n")
        os.makedirs(os.path.join(self.homelab, "helm", "litellm-wrapper", "files"))
        with open(os.path.join(self.homelab, G.KEYS_FILE), "w") as handle:
            handle.write(KEYS)
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        with open(os.path.join(self.home, ".vault-token"), "w") as handle:
            handle.write("hvs.secret-token-value\n")
        self.runner = Runner()
        self.git = Git()

    def keys(self, *argv, environ=None, which=lambda tool: "/usr/bin/" + tool, fetch=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = G.keys([*argv, *(() if fetch else ("--homelab", self.homelab))], run=self.runner, which=which,
                              fetch=fetch, environ=environ if environ is not None else {}, home=self.home, gitrun=self.git)
            except G.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_the_aliases_are_the_file_s_own(self):
        self.assertEqual(G.managed_aliases(self.homelab), ["bromigo", "bromigos-schedules", "gnosis"])

    def test_the_plan_is_read_from_the_playbook_s_report(self):
        self.assertEqual(G.plan(screen()), {"bromigo": "update", "bromigos-schedules": "same", "gnosis": "create"})
        self.assertEqual(set(G.plan(AFTER).values()), {"same"})

    def test_without_apply_only_the_check_and_which_keys(self):
        self.runner.results = [(0, screen())]
        code, said = self.keys()
        self.assertEqual(code, G.OK, said)
        self.assertEqual(self.runner.ran, [(["ansible-playbook", G.PLAYBOOK, "--check"], self.ansible)])
        self.assertIn("would make: gnosis", said)
        self.assertIn("would set the model list of: bromigo", said)
        self.assertIn("already right: bromigos-schedules", said)
        self.assertIn("ready: run it again with --apply", said)
        self.assertIn("your own Vault login, from ~/.vault-token", said)
        self.assertNotIn("hvs.secret-token-value", said, "the token is never shown")

    def test_nothing_to_do_is_said(self):
        code, said = self.keys()
        self.assertEqual(code, G.OK, said)
        self.assertIn("nothing to do", said)

    def test_apply_checks_applies_and_verifies_by_alias(self):
        self.runner.results = [(0, screen()), (0, screen()), (0, AFTER)]
        code, said = self.keys("--apply", environ={"VAULT_TOKEN": "hvs.from-env"})
        self.assertEqual(code, G.OK, said)
        self.assertEqual([args for args, _ in self.runner.ran],
                         [["ansible-playbook", G.PLAYBOOK, "--check"],
                          ["ansible-playbook", G.PLAYBOOK],
                          ["ansible-playbook", G.PLAYBOOK, "--check"]])
        self.assertIn("there, with its model list: bromigo, bromigos-schedules, gnosis", said)
        self.assertIn("done: all 3 keys are there by alias", said)
        self.assertNotIn("hvs.from-env", said)

    def test_a_key_still_missing_after_apply_fails(self):
        self.runner.results = [(0, screen()), (0, screen()), (0, screen(bromigo="['hive'] -> ['hive'] (no change)"))]
        code, said = self.keys("--apply")
        self.assertEqual(code, G.FAILED)
        self.assertIn("missing: gnosis", said)
        self.assertIn("not done", said)

    def test_a_key_the_playbook_never_reports_fails_and_applies_nothing(self):
        with open(os.path.join(self.homelab, G.KEYS_FILE), "a") as handle:
            handle.write("- alias: brand-new\n  models: [hive]\n")
        self.runner.results = [(0, screen())]
        code, said = self.keys("--apply")
        self.assertEqual(code, G.FAILED)
        self.assertIn("said nothing of: brand-new", said)
        self.assertEqual(len(self.runner.ran), 1)

    def test_a_failed_check_applies_nothing(self):
        self.runner.results = [(2, "")]
        code, said = self.keys("--apply")
        self.assertEqual(code, G.FAILED)
        self.assertEqual(len(self.runner.ran), 1)
        self.assertIn("nothing was applied", said)

    def test_a_failed_apply_is_said(self):
        self.runner.results = [(0, screen()), (1, "")]
        code, said = self.keys("--apply")
        self.assertEqual(code, G.FAILED)
        self.assertEqual(len(self.runner.ran), 2)
        self.assertIn("the playbook failed", said)

    def test_an_old_or_changed_checkout_is_refused_before_anything_runs(self):
        self.git = Git(head="b" * 40)
        code, said = self.keys("--apply")
        self.assertEqual(code, G.MISSING)
        self.assertIn("is not the current master", said)
        self.git = Git(changes=" M helm/litellm-wrapper/files/managed-keys.yaml")
        code, said = self.keys("--apply")
        self.assertEqual(code, G.MISSING)
        self.assertIn("tracked files have changes", said)
        self.assertEqual(self.runner.ran, [])

    def test_bad_options(self):
        for argv in (["--force"], ["gnosis"], ["--homelab"], ["--rotate"], ["--rotate", "--apply"], ["--rotate", "a b"], ["--now"],
                     ["--rotate", "gnosis", "--now"], ["--rotate", "gnosis", "--retire", "gnosis"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    code = G.keys(argv, run=self.runner, which=lambda t: "/usr/bin/" + t, environ={}, home=self.home,
                                  gitrun=self.git)
                except G.Stop as stop:
                    code = stop.code
            self.assertEqual(code, G.BAD, argv)
        self.assertEqual(self.runner.ran, [])

    def rotation(self, step, *more):
        return ["ansible-playbook", G.ROTATE_PLAYBOOK, "-e", "rotate_alias=gnosis", "-e", f"rotate_step={step}", *more]

    def test_rotate_checks_first_and_only_with_apply_does_it(self):
        code, said = self.keys("--rotate", "gnosis")
        self.assertEqual((code, [a for a, _ in self.runner.ran]), (G.OK, [self.rotation("new", "--check")]), said)
        self.assertIn("ready: run it again with --apply", said)
        self.runner.ran.clear()
        code, said = self.keys("--rotate", "gnosis", "--apply")
        self.assertEqual((code, [a for a, _ in self.runner.ran]), (G.OK, [self.rotation("new", "--check"), self.rotation("new")]), said)
        self.assertIn("then bromigos lab gateway-keys --retire gnosis", said)
        self.assertNotIn("hvs.secret-token-value", said)

    def test_retire_is_its_own_step_and_now_is_passed_on(self):
        code, said = self.keys("--retire", "gnosis", "--apply", "--now")
        now = ["-e", "rotate_now=true"]
        self.assertEqual((code, [a for a, _ in self.runner.ran]), (G.OK, [self.rotation("retire", *now, "--check"), self.rotation("retire", *now)]), said)
        self.assertIn("done: gnosis has one key", said)

    def test_a_refused_check_changes_nothing_and_a_stopped_run_can_go_on(self):
        self.runner.results = [(2, "")]
        code, said = self.keys("--retire", "gnosis", "--apply")
        self.assertEqual((code, len(self.runner.ran)), (G.FAILED, 1))
        self.assertIn("nothing was changed", said)
        self.runner.results = [(0, ""), (2, "")]
        code, said = self.keys("--rotate", "gnosis", "--apply")
        self.assertEqual(code, G.FAILED)
        self.assertIn("The key in Vault still works; run the same command again", said)

    def test_rotating_needs_a_named_key_and_a_lab_repository_that_can(self):
        code, said = self.keys("--rotate", "nobody")
        self.assertEqual((code, self.runner.ran), (G.BAD, []))
        self.assertIn("names no key nobody", said)
        os.remove(os.path.join(self.ansible, G.ROTATE_PLAYBOOK))
        code, said = self.keys("--rotate", "gnosis")
        self.assertEqual((code, self.runner.ran), (G.MISSING, []))
        self.assertIn("litellm-key-rotate.yml", said)

    def test_a_builders_session_says_it_signs_in_with_the_builders_token(self):
        """The playbook's group_vars sign in with the builders' token when BROMIGOS_BUILDER is set, never
        ~/.vault-token; the command says the same (2026-12-22: it said ~/.vault-token)."""
        os.makedirs(os.path.join(self.home, ".config", "bromigos"))
        with open(os.path.join(self.home, ".config", "bromigos", "builders.vault-token"), "w") as handle:
            handle.write("hvs.builders-token-value\n")
        self.runner.results = [(0, screen())]
        code, said = self.keys(environ={"BROMIGOS_BUILDER": "1"})
        self.assertEqual(code, G.OK, said)
        self.assertIn("as the builders' Vault token, from ~/.config/bromigos/builders.vault-token "
                      "(BROMIGOS_BUILDER is set, so not ~/.vault-token)", said)
        self.assertNotIn("your own Vault login", said)
        self.assertNotIn("hvs.", said, "no token is ever shown")
        code, said = self.keys(environ={"BROMIGOS_BUILDER": "1", "VAULT_TOKEN": "hvs.env"})
        self.assertIn("your own Vault login, from $VAULT_TOKEN", said, "$VAULT_TOKEN comes first, as in the playbook")

    def test_a_builders_session_without_the_builders_token_stops(self):
        self.runner.results = [(0, screen())]
        code, said = self.keys(environ={"BROMIGOS_BUILDER": "1"})
        self.assertEqual(code, G.MISSING, said)
        self.assertIn("BROMIGOS_BUILDER is set, so the playbook signs in to Vault with the builders' token", said)
        self.assertEqual(self.runner.ran, [])

    def test_no_vault_login_is_said_before_anything_runs(self):
        os.remove(os.path.join(self.home, ".vault-token"))
        code, said = self.keys("--apply")
        self.assertEqual(code, G.MISSING)
        self.assertIn("vault login", said)
        self.assertEqual(self.runner.ran, [])

    def test_ansible_missing_is_said(self):
        code, said = self.keys(which=lambda tool: None)
        self.assertEqual(code, G.MISSING)
        self.assertIn("ansible-playbook", said)

    def test_no_path_given_fetches_bromigos_s_own_copy(self):
        asked = []

        def fetch(name, override="", env="", say=print):
            asked.append((name, override, env))
            return self.homelab
        code, said = self.keys(fetch=fetch)
        self.assertEqual(code, G.OK, said)
        self.assertEqual(asked, [("homelab", "", "BROMIGOS_HOMELAB_REPO")])

    def test_a_key_is_never_shown(self):
        self.assertEqual(G.hide("made sk-1234567890abcdef and hvs.CAESIabcdefgh"), "made [hidden] and [hidden]")
        said = []

        class P:
            stdout = screen(leak="sk-live-key-value-123456")
            returncode = 0
        import bromigos_homelab.labgatewaykeys as module
        real = module.subprocess.run
        module.subprocess.run = lambda *a, **k: P()
        try:
            code, out = G.run_play(["ansible-playbook", G.PLAYBOOK], self.ansible, say=said.append)
        finally:
            module.subprocess.run = real
        self.assertEqual(code, 0)
        self.assertTrue(said, "the changed task is said")
        self.assertFalse(any("sk-live" in line for line in said), said)

    def test_a_key_in_a_failed_items_label_or_reason_is_never_shown(self):
        said = []

        class P:
            stdout = ('TASK [Each key opens] ***\nfailed: [localhost] (item=desk) => {"msg": "desk: sk-live-key-value-123456 is refused"}\n'
                      'failed: [localhost] (item=sk-live-key-value-123456) => {"msg": "no hvs.CAESIabcdefgh"}\n')
            returncode = 2
        import bromigos_homelab.labgatewaykeys as module
        real = module.subprocess.run
        module.subprocess.run = lambda *a, **k: P()
        try:
            code, _ = G.run_play(["ansible-playbook", G.PLAYBOOK], self.ansible, say=said.append)
        finally:
            module.subprocess.run = real
        self.assertEqual(code, 2)
        self.assertEqual([line.strip() for line in said], ["failed: Each key opens (desk) on localhost: desk: [hidden] is refused",
                                                           "failed: Each key opens ([hidden]) on localhost: no [hidden]"])

    def test_main_help_and_shared_stop(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(G.main(["--help"]), G.OK)
        self.assertIn("bromigos lab gateway-keys [--apply] [--homelab PATH]", out.getvalue())
        self.assertIs(G.Stop, V.Stop)


if __name__ == "__main__":
    unittest.main()
